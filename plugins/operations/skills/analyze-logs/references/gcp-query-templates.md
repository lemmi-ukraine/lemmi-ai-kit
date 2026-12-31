# Log Query Templates — GCP Cloud Logging Worked Example

**A worked example in one query dialect, not the required backend.** SKILL.md's *Querying the Log
Platform Directly* states the method — narrowest resource filter, explicit time bounds, the right
field for the target, validate against a downloaded sample first. This file works that method
through in GCP Cloud Logging's syntax. Every query below translates: the filter clauses map to
CloudWatch Logs Insights `filter`, to a LogQL stream selector plus line filter, or to an Elasticsearch
`bool`/`must` query. What does not translate is the *shape* of the questions, and that is the part
worth copying.

**Who may run them** stands in that section too: a yes or a rule of the project comes first. Without one,
hand a person the file that [prepared-queries.md](prepared-queries.md) describes, with every name filled in.

Replace `{SERVICE_NAME}` with the service name and `{PROJECT_ID}` with the project id of the
environment you are querying.

## Base Filters

All queries should start with the service and project filters:

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
```

Put `resource.labels.project_id` in every filter, not only when comparing environments, and pass
`--project {PROJECT_ID}` on every `gcloud logging read` and every `gcloud run services describe`.
Run each query once per environment, label each result with the environment it came from, and take the
project ids from the deploy manifests, not from memory.

With one project per environment, the project id, not `resource.labels.location`, is what tells environments apart.
**Measured: `location` does not distinguish environments** when deployments share a region — every
entry across 11 log exports spanning two environments carried the same `location`. The project id
is the reliable discriminator there:

```
resource.labels.configuration_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
```

**Where two environments run in one project, the project id tells nothing.** There the full deployed name does
(`orders`, `orders-staging`): match it with `=`, never with `=~"orders"`, which reads both, because a pattern is
[not anchored by default](https://docs.cloud.google.com/logging/docs/view/logging-query-language) (read 2026-12-30).

## Rows That Can Hold a Secret

A request URL or a service's settings can hold a token, and what a query prints stays in the
session's transcript. When the question is a count or a list of routes, never print the raw field:
let the query's own output format keep only the safe part, test the format on a harmless row (one with
`?status=all`) before any real row, and redact its output a second time. A field with a person's name,
address or words stays out of the format in the same way. The read has a time limit, as each live read has
(`timeout` comes with Linux and Git Bash; elsewhere set the limit of the tool that runs the command). Exit 124
means that the limit cut the read: its list is no answer, however short. Without `pipefail` the pipe hides that code:

```bash
set -o pipefail
timeout 120 gcloud logging read '{BASE_FILTERS} AND timestamp>="{START_TIME}" AND httpRequest.requestUrl=~"[?&]token="' \
  --project {PROJECT_ID} \
  --format="value(httpRequest.requestMethod,httpRequest.status,httpRequest.requestUrl.split('?').slice(0:1))" \
  | sed -E 's/(token=)[^&[:space:]]+/\1***/g; s/eyJ[A-Za-z0-9._-]+/***/g'
```

To list which parameters the routes carry, replace every value with a placeholder. A script that
lists settings prints a value only where the setting's name stands on a list of harmless ones, in the
project's rules or your brief, never by the look of the value (a key such as `pk_test_...` reads as an
identifier). Run any script that filters or replaces values, in log rows or in settings, first on a fake
source filled with fake keys, URLs and tokens: it must print 0 of them before it reads the live one.

## Common Queries

### Background Pipeline Traces for a Session

Track a session-scoped background job (e.g., a post-session report/feedback generation pipeline) from creation to completion:

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
jsonPayload.session_id="{SESSION_ID}"
(jsonPayload.message=~"{PIPELINE_KEYWORD}" OR jsonPayload.message=~"job" OR jsonPayload.message=~"generation")
severity>=DEFAULT
timestamp>="{START_TIME}"
timestamp<="{END_TIME}"
```

### Session Timeline

All events for a specific session (add feature-scoped ID fields with OR if the app logs them):

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
jsonPayload.session_id="{SESSION_ID}"
severity>=DEFAULT
timestamp>="{START_TIME}"
timestamp<="{END_TIME}"
```

### Errors Only (Last N Hours)

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
severity>=ERROR
timestamp>="{N_HOURS_AGO}"
```

### Specific Exception Type

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
(textPayload=~"{EXCEPTION_CLASS}" OR jsonPayload.message=~"{EXCEPTION_CLASS}")
severity>=ERROR
```

### Background Job Failures

**The most transferable entry in this file, and the least GCP-specific.** The lesson is that a job
system often has *no single* structured failure event, so a query written against the first failure
shape you find reports a clean system. In the example system below, a job's terminal outcome takes
one of FOUR shapes — verified against the job service's source AND two real incidents' logs, because
the fourth shape was missed until a second incident produced it. Enumerate the shapes in *your*
system before trusting any failure count:

1. `jsonPayload.event_type="job_completed"` — success.
2. `jsonPayload.event_type="job_expired"` — the repository's inactivity-sweep path
   (`JOB_INACTIVITY_EXPIRATION_SECONDS`), for a row that went silent for a long time.
3. `jsonPayload.event_type="job_execution_cancelled"` (`JOB_EVENT_CANCELLED`,
   `service.py::_run_registered_job`'s `CancelledError` handler) — a **graceful** cancellation
   (e.g. `background_task_registry`'s shutdown-timeout cancel that the task's own try/except got a
   chance to observe before SIGKILL) that DOES mark the row FAILED and DOES log a structured
   `job_`-prefixed event, WARNING severity.
4. An unstructured `"Exception in {job_type}"` / `"Exception in job_execution"` ERROR message with
   NO `job_`-prefixed event_type at all — an uncaught application exception inside the handler
   (e.g. a raised `ValueError`).

A row can also show **no terminal event whatsoever** — created/dispatched/execution_started with
nothing after, forever — when the process is killed too abruptly (hard SIGKILL, e.g. OOM) for even
the `CancelledError` handler in shape 3 to run. This is the genuinely silent case and the one most
likely to be missed: two same-shaped OOM-kill incidents produced BOTH outcomes (one job silently
stuck with nothing further logged, a different job in the other incident cleanly cancelled via
shape 3) — the abruptness of the kill relative to that specific task's execution point decides
which one you get, not the failure cause.

The query below covers all four terminal shapes; a query that only matches `event_type=~"job_"` or
`message=~"job.*failed"` will silently miss shapes 3 and 4, and NONE of these queries can
distinguish "still running" from "silently stuck forever" — for that, correlate by `job_id` (see
below) and check whether enough time has passed for the job type's normal duration.

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
(jsonPayload.event_type="job_expired" OR jsonPayload.event_type="job_execution_cancelled" OR jsonPayload.message=~"^Exception in " OR jsonPayload.message=~"BackgroundJobError")
severity>=WARNING
timestamp>="{START_TIME}"
```

To reconstruct a specific job's full outcome, correlate every `event_type=~"job_"` entry by
`jsonPayload.job_id` — with a **JSON parse, not `grep -A`/`-B`**, because console log exports do not
guarantee that related entries are adjacent, so a proximity-based grep silently drops the entries
that matter. Treat "created/dispatched/execution_started with no completed/expired and no Exception
message" as inconclusive rather than failed: it may simply be still running, or outside the captured
window.

### WebSocket Connection Issues

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
(jsonPayload.message=~"websocket" OR jsonPayload.message=~"WebSocket" OR jsonPayload.message=~"connection.*closed")
severity>=WARNING
timestamp>="{START_TIME}"
```

### Slow Requests (Latency > 5s)

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
httpRequest.latency>"5s"
timestamp>="{START_TIME}"
```

### Cold Start Detection

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
(textPayload=~"Started server process" OR jsonPayload.message=~"Application startup complete")
timestamp>="{START_TIME}"
```

### Instance Churn: the Application or the Platform

An export with the application's log names only (`stderr`, `requests`) cannot show why an instance
stopped. Read the platform's own log for the same window:

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
logName="projects/{PROJECT_ID}/logs/run.googleapis.com%2Fvarlog%2Fsystem"
timestamp>="{START_TIME}"
timestamp<="{END_TIME}"
```

Per instance it shows a `Starting new instance. Reason: ...` line and a startup-probe
result, and never a stop. Read the start reasons (`AUTOSCALING` is a scale-out,
`MANUAL_OR_CUSTOMER_MIN_INSTANCE` a refill of the configured minimum or somebody's manual scaling),
the probe failures and the memory or crash messages. When every start is such a refill and there is no
failure or message, the platform replaced the instances: file nothing against the application, write
that the reason of the stop is UNKNOWN, and ask what a session on a replaced instance would have seen.
Measured once: 4 of the 11 instances started in a week lived 3 to 4 seconds, the next start came 119
to 120 seconds after theirs, and all 11 starts were refills.

### Enum/Parsing Errors

Useful when AI-parsed output bypasses enum coercion (the AI returns a Python repr like `"SomeEnum.MEMBER"` instead of the value):

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
(jsonPayload.message=~"AttributeError.*value" OR jsonPayload.message=~"{ENUM_CLASS}" OR jsonPayload.message=~"enum.*parsing")
severity>=ERROR
```

### User-Specific Session Activity

```
resource.type="cloud_run_revision"
resource.labels.service_name="{SERVICE_NAME}"
resource.labels.project_id="{PROJECT_ID}"
jsonPayload.user_id="{USER_ID}"
severity>=DEFAULT
timestamp>="{START_TIME}"
timestamp<="{END_TIME}"
```

## Query Construction Tips

Tips 1, 4, 5, 6 and 7 hold on every platform; 2 and 3 are the GCP spelling of "structured payload
field vs. raw text field".

1. **Always include a time range** — an unbounded scan is slow, and on a hosted platform it is billable
2. **Use `jsonPayload.*` for structured fields** — for logs emitted as structured JSON
3. **Use `textPayload` for unstructured output** — container startup logs, uncaught exceptions
4. **Use `=~` for regex matching** — more flexible than exact match for error messages
5. **Add `severity>=WARNING` only to find errors.** Whatever is to be measured, a rate, a duration or an absence, needs
   every severity: the attempts that went well and the slow steps are INFO or DEBUG. Even a search for errors loses some:
   an exception printed as plain text can have no severity, and `DEFAULT` (0) lies
   [below WARNING (400)](https://docs.cloud.google.com/logging/docs/reference/v2/rest/v2/LogEntry) (read 2026-12-30)
6. **Quote special characters** in values — IDs with hyphens work unquoted, but strings with spaces need quotes
7. **Check both `jsonPayload.message` and `textPayload`** — different log sources use different fields

## Field Reference

The GCP column of SKILL.md Step 1a's role table, expanded.

| Field | Where | Contains |
|-------|-------|----------|
| `jsonPayload.message` | App structured logs | Log message text |
| `jsonPayload.session_id` | Session-scoped logs | WebSocket session UUID |
| `jsonPayload.<feature>_id` | Feature-scoped logs | Feature session UUID (project features add their own) |
| `jsonPayload.user_id` | Auth-scoped logs | User ID string |
| `jsonPayload.job_id` | Background job logs | Job UUID |
| `jsonPayload.event_type` | Realtime events | Event name (speech_started, etc.) |
| `textPayload` | Unstructured logs | Raw text (startup, crashes) |
| `httpRequest.requestMethod` | HTTP access logs | GET, POST, etc. |
| `httpRequest.requestUrl` | HTTP access logs | Full request URL, query string included: it can hold a token |
| `httpRequest.status` | HTTP access logs | HTTP status code |
| `httpRequest.latency` | HTTP access logs | Request duration (e.g., "0.234s") |
| `severity` | All logs | DEFAULT, INFO, WARNING, ERROR, CRITICAL |
| `timestamp` | All logs | ISO 8601 timestamp |
