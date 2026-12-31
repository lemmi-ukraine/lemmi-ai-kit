# Coding Patterns Reference — Python Backend

Implementation patterns with their reasons. Find your work in the table and read that section, not the
whole page.

| You write or review | Section |
|---|---|
| a migration on a table in use | Migrations on a Table in Use |
| work that nobody awaits, a lock, an event, a context variable | Async Task Lifecycle & Concurrency |
| a WebSocket or a stream, or a place that only so many clients can hold | Sockets and Limited Places |
| a timeout, a deadline, a health check | Timeouts That Must Bound a Response |
| a route, a response model, a status code | Published Interfaces; Feature Route Decorators; A published default and an empty return |
| who the caller is | Auth Token Flow |
| your own exceptions, or a provider's error | Error Handling Architecture |
| a client of another service, a side effect in another feature | HTTP Client Architecture; Data Modifier Pattern; Service Dependency Injection |
| an optional database read | Catching an optional database read's failure |
| work over many bytes on a hot path | Hot Paths |
| a log line with a client's text | Client Free Text at Logging Boundaries |
| an import in a schema or constants module | Leaf Packages |
| a new parameter, a check that its own caller runs | New Parameters, and Validators |
| a Pydantic validator that reads `Any` | Narrowing `Any` |
| YAML, JSON or TOML from code | Never Build YAML/JSON/TOML |
| a regex over lines, a path in a foreign folder, a value tested against an enum | Standard-library traps |

## Error Handling Architecture

The application uses **centralized error handling** via one error-handling middleware.

**Shared exceptions** (from `app.services.utils.errors`):
- `BadRequestError` (400), `UnauthorizedError` (401), `NotFoundError` (404),
  `ConflictError` (409), plus any project-specific shared exceptions
  (e.g. a 412 precondition error)

**Feature-specific exceptions** live in `features/{feature}/exceptions/` with a base class
and one exception per file. They are converted to shared exceptions at the API route boundary.

**Route exception conversion pattern:**
```python
try:
    return await service.get_resource(resource_id)
except ResourceNotFoundError as e:
    raise NotFoundError(str(e)) from e
except AccessDeniedError as e:
    raise UnauthorizedError(str(e)) from e
except YourFeatureServiceError as e:
    logger.error(f"Feature error: {str(e)}", exc_info=True)
    raise HTTPException(status_code=500, detail=str(e)) from e
```

**HTTPException is only acceptable** for non-standard status codes: 422, 410, 429, 500.

**Sort a provider's error by its class and by the broad type it sends first; a code only narrows that.**
A code you do not know falls back to the broad type and is logged, never into "try again": one large
provider raises the same class for too many requests and for an empty balance, and only the broad type
or the code tells them apart (its page on error codes, read 2026-12-30). Treat the list of codes as open:
in one project an exhausted balance came back under a new code within two months, with no new library
version, so a branch and an alert on the old code would have stayed quiet. Keep the exact error of each
outage as a case in the test of the code that sorts errors.

## Feature Route Decorators

Each feature should have a decorator in `api/decorators.py` that eliminates boilerplate:
- Exception mapping (feature → shared exceptions)
- Logging context initialization
- User ID extraction from `current_user`
- JWT token extraction (optional)

**Usage (after):**
```python
@router.get("/resources/{resource_id}")
@handle_your_feature_request(requires_auth_token=True, log_context_keys=['resource_id'])
async def get_resource(
    resource_id: UUID,
    current_user: Caller = Depends(get_current_user),  # typed: see Auth Token Flow
    service: ResourceService = Depends(get_resource_service),
    auth_token: str = None,  # Injected by decorator
):
    return await service.get_resource(resource_id, current_user.user_id, auth_token)
```

**Reference implementation:** `backend/app/features/<feature>/api/decorators.py` in any
feature that has adopted the pattern.

## Published Interfaces

- **Compare the generated schema before and after a change to routes or models:** save `app.openapi()`
  at the base and at your tip and compare the two part by part. In one project a second class of the
  same name had renamed a published schema: four reviewers could only suspect it, the comparison
  showed it. A schema file that somebody exported by hand stands for neither side; one lacked 5 of 42
  operations.
- **Choose a status by what the client does with it:** one that it may send again, one that its user can
  correct, one that is final. Before you change the status of a success, read how the client handles
  it, in its own repository: one page broke because a success came back under another number.

## HTTP Client Architecture

**Internal clients** (`BaseInternalClient`): Cross-feature communication with JWT auth.
**External clients** (`BaseExternalClient`): Third-party APIs with API key auth.
Both live in `backend/app/core/http/`.

```python
class BillingDataModifier(BaseInternalClient):
    def __init__(self, auth_token: str, logger: logging.Logger,
                 base_url: str | None = None, timeout: float = 10.0):
        super().__init__(base_url=base_url, auth_token=auth_token,
                         logger=logger, timeout=timeout)
```

**Key rules:**
- Auth token is REQUIRED (no `| None = None`)
- Logger is injected for testability
- Use enums, not magic strings
- Return Pydantic models, not raw dicts
- Use `_make_request()` and `_handle_response_status()` from base class

## Data Modifier Pattern

Data Modifiers are HTTP clients for cross-feature data updates:
- Live in the consuming feature's `services/` directory
- Non-blocking: failures should not prevent the primary operation
- Always wrap in try/except and log errors

```python
try:
    await self.billing_data_modifier.update_invoice_status(...)
except Exception as e:
    self.logger.error(f"Status update failed: {str(e)}", exc_info=True)
```

## Service Dependency Injection

Services receive dependencies through constructor injection:
- Repositories, HTTP clients, loggers, other services
- Factory functions in `features/{feature}/dependencies.py` resolve via FastAPI Depends
- Required dependencies have no default; optional use `| None = None`
- Tests never replace these factories; an external client is faked only at its sanctioned seam
  (provider leaf, mock-server base URL, emulator) — see the pack's testing conventions

```python
async def get_order_task_service(
    request: Request,
    task_repo: OrderTaskRepository = Depends(get_order_task_repository),
) -> OrderTaskService:
    auth_token = extract_token_from_request(request)
    modifier = BillingDataModifier(auth_token=auth_token, logger=logger)
    return OrderTaskService(task_repo=task_repo, billing_data_modifier=modifier, logger=logger)
```

## Auth Token Flow

1. Extract token in route (via decorator or manual `extract_token_from_request()`)
2. Pass token to client constructor
3. Base client adds token to request headers
4. Internal endpoint validates JWT and user ownership

**Rules:** Never optional, fail fast, no token storage, secure logging (`[REDACTED]`).

### The caller's identity comes only from verified request state

The caller a handler acts for (its user id, tenant or roles) comes only from what verified the
token: the value the auth middleware stores on `request.state` after its check (`Caller` below),
read by a dependency that takes the bare `Request`, or a dependency that checks the token itself.
A WebSocket route has neither a `Request` nor the HTTP middleware: its dependency takes the
`WebSocket` and checks the token. Never let FastAPI fill the caller from the request. A parameter
of a route or of a `Depends` target that has no special meaning to FastAPI is read from the
request itself (a model from the JSON body, a scalar from the query string: the binding SKILL.md's
`Request` section describes), so a client that sends `{"user_id": "<another user>"}` acts as that
user. The honest route parameter is `caller: Caller = Depends(get_caller)`; `Depends()` with no
argument on the caller's own model builds it from query parameters, the same hole.

```python
# GOOD: the one source of the caller
async def get_caller(request: Request) -> Caller:
    # the auth middleware sets request.state.caller only after it verified the token
    caller = getattr(request.state, "caller", None)
    if not isinstance(caller, Caller):
        raise UnauthorizedError("no verified caller")
    return caller

# BAD: FastAPI binds `caller` from the request body
async def get_caller(caller: Caller) -> Caller:
    return caller
```

A structural test holds the rule for every route; it sends no request, so it needs no server or
container (the pack's testing conventions call it a pure contract test: the project's `AGENTS.md`
must allow those, and it still declares the narrowest profile). It walks the dependency tree of
each route of the app, those of included routers too, and fails on a body parameter of the
caller's type or a subclass of it and on a dependency that builds one. It trusts the empty answer
on the real app only because it first finds every shape planted in a throwaway app, and because
the routes it judged hold one that you name. The length of `app.routes` proves nothing: a new app
already lists `/openapi.json`, `/docs`, `/docs/oauth2-redirect` and `/redoc` (FastAPI 0.168.4), so
an app whose routers were never included would pass a floor of one route:

```python
from typing import get_args

import fastapi.routing
from fastapi import APIRouter, Depends, FastAPI, WebSocket
from fastapi.dependencies.models import Dependant

from app.auth.caller import Caller
from app.main import app


def judged_routes(application: FastAPI) -> list[tuple[str, Dependant]]:
    # Recent FastAPI releases keep an included router nested; iter_route_contexts flattens it.
    flatten = getattr(fastapi.routing, "iter_route_contexts", iter)
    judged: list[tuple[str, Dependant]] = []
    for route in flatten(application.routes):
        dependant = getattr(route, "dependant", None)
        if isinstance(dependant, Dependant):
            judged.append((getattr(route, "path", ""), dependant))
    return judged


def callers_from_request(application: FastAPI) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    def is_caller(hint: object) -> bool:  # Caller or a subclass of it, also inside `X | None`
        # __mro__, not issubclass(): on Python 3.9 that raises on a `list[X]` annotation
        return any(Caller in getattr(t, "__mro__", ()) for t in (hint, *get_args(hint)))

    def walk(path: str, dependant: Dependant) -> None:
        if is_caller(dependant.call):  # Depends() on the model builds it from query parameters
            found.append((path, "Depends()"))
        for field in dependant.body_params:
            if is_caller(field.field_info.annotation):
                found.append((path, field.name))
        for child in dependant.dependencies:
            walk(path, child)

    for path, dependant in judged_routes(application):
        walk(path, dependant)
    return found


def test_the_walk_finds_every_planted_shape() -> None:
    planted = FastAPI()

    class AdminCaller(Caller): ...  # a subclass of the caller's model is the same hole

    async def caller_from_body(caller: Caller) -> Caller:
        return caller

    @planted.post("/route-param")
    async def route_param(caller: AdminCaller | None = None) -> None: ...

    @planted.post("/dependency-param")
    async def dependency_param(caller: Caller = Depends(caller_from_body)) -> None: ...

    @planted.get("/built-from-query")
    async def built_from_query(caller: Caller = Depends()) -> None: ...

    @planted.websocket("/socket")
    async def socket(websocket: WebSocket, caller: Caller = Depends()) -> None: ...

    router = APIRouter(dependencies=[Depends(caller_from_body)])

    @router.post("/included")
    async def included() -> None: ...

    planted.include_router(router, prefix="/router")

    assert sorted(callers_from_request(planted)) == [
        ("/built-from-query", "Depends()"),
        ("/dependency-param", "caller"),
        ("/route-param", "caller"),
        ("/router/included", "caller"),
        ("/socket", "Depends()"),
    ]


def test_no_route_takes_the_caller_from_the_request() -> None:
    # name a route of your own: an app whose routers were never included has none to judge
    assert "/orders/{order_id}" in dict(judged_routes(app))
    assert callers_from_request(app) == []
```

Limits: the walk reads FastAPI's dependency model (`fastapi.dependencies.models.Dependant`) and,
on releases that keep an included router nested, `fastapi.routing.iter_route_contexts`; the
`fastapi` package exports neither, so the planted shapes, an included router among them, are what
tell you that an upgrade moved them. It reads body parameters and `Depends()` only: a caller model
declared with `Query()`, `Header()` or `Cookie()` needs its list (`query_params`, `header_params`,
`cookie_params`) in the walk and a plant of its own. It does not look inside a body model: a
request model with a field for the caller is the same hole and a reviewer's catch. A caller passed
as a plain id or an untyped dict (`user_id: str`, `user: dict`) has no type to find, so a project
that passes one adds the parameter's names to the walk and plants that shape too. The walk does
not enter an app attached with `app.mount`: walk that app as well.

## Hot Paths: GIL-bound work and bulk rewrites

**`asyncio.to_thread` does not fix pure-Python CPU work.** Plain Python bytecode holds the GIL, so a
worker thread only timeshares the same core — and a dev container may run on one CPU, so there is no second
core to escape to. Before reaching for `to_thread`/executors on a hot path, ask whether the work
releases the GIL. If it is plain Python over bytes, make it a **strided/bulk operation** first —
cheaper AND race-free.

A byte-at-a-time PCM interleave rewritten to four extended-slice copies measured **30–114× faster**
and byte-identical:

```python
# before: per-byte loop over the whole buffer (hundreds of ms to seconds, blocking the event loop)
# after:  four strided copies
out[0::4] = left[0::2]
out[1::4] = left[1::2]
out[2::4] = right[0::2]
out[3::4] = right[1::2]
```

Prefer stdlib extended slicing over `numpy` (pinned `1.26.4`, will not build on 3.13) and `audioop`
(removed in 3.13) — no version coupling.

**Keeping such a routine synchronous is often deliberate.** Adding an `await` inside
a batcher's batch-building method would race its append and evict methods, which mutate the buffers
outside the dispatch lock. Note that in the same subsystem, and for the same reason.

**Guard the rewrite with the old implementation as an oracle.** An "obviously equivalent"
`b"".join(...)` rewrite was NOT byte-identical — caught only because the benchmark asserted equality
against the current implementation. The cause: `AudioSegment.silent(duration=ms)` defaults to
`frame_rate=11025`, so concatenating it onto a 24 kHz segment makes pydub `_sync()` resample the
silence and the stored gap is not `int(ms * 24000/1000)` frames. **Always pass an explicit
`frame_rate` to `AudioSegment.silent()`.**

## Timeouts That Must Bound a Response

`asyncio.wait_for` cancels the inner coroutine and then **awaits that cancellation to complete**.
Closing a SQLAlchemy session whose server has gone away issues *more* network I/O on the same
unresponsive socket, so the cleanup blocks and the timeout bounds nothing — `/health` hung past
20 s under a 2 s `wait_for`.

```python
# BAD: cleanup talks to the dead peer, so the timeout is not a bound
result = await asyncio.wait_for(probe(), timeout=2.0)

# GOOD: does not await cancellation — cancel, leave it to be reaped, answer now
done, _pending = await asyncio.wait({task}, timeout=2.0)
if not done:
    task.cancel()          # fire-and-forget
    return unhealthy()
```

Use this shape whenever the timeout must bound the *response* — health/liveness/readiness probes,
anything a load balancer or an on-call human reads. And **test the timeout by making the dependency
unreachable** (`docker pause`), never merely slow: a paused peer is exactly the case where cleanup
itself blocks, and exactly the case `wait_for` silently fails.

### A deadline on an event or future

On Python 3.11, `asyncio.wait_for(event.wait(), timeout)` can swallow a cancellation of the task
that awaits it: when the awaited event is set in the loop iterations just before the cancel,
`wait_for` returns the result and the `CancelledError` is lost. From 3.12 `wait_for` is built on
`asyncio.timeout`, so a suite that runs on 3.12 cannot show it. For a deadline on an event or a
future in code that may run on 3.11, use the context manager:

```python
async with asyncio.timeout(5.0):
    await event.wait()
```

This is about not losing a cancellation, not about bounding a response: `asyncio.timeout` also
waits for the cancelled work to finish, so a timeout that must bound the response still takes the
`asyncio.wait` shape at the top of this section. When a behaviour depends on interpreter internals,
reproduce it with the standard library alone under the interpreter that runs in production.

### Tasks awaited with `asyncio.wait` outlive a cancelled caller

`asyncio.wait(tasks, timeout=...)` cancels none of the tasks it awaits when the coroutine awaiting
it is itself cancelled. The `asyncio.wait` shape at the top of this section
(`done, _pending = await asyncio.wait({task}, timeout=2.0)`, then `task.cancel()` only when not
done) therefore leaves `task` running, neither cancelled nor observed, if its caller is cancelled
during the wait. Code that fans out tasks and awaits them with `asyncio.wait` cancels or signals
them when it is itself cancelled (`try`/`finally`, or `except asyncio.CancelledError`), or says
that the work continues after the caller gave up. "The teardown timed out" does not mean "nothing
is running".

## Client Free Text at Logging Boundaries

Nothing upstream bounds a hostile client string. Starlette hands a WebSocket close reason over
verbatim, so a newline inside it forges log lines and an oversized one bloats the record.

**Reuse the protocol's own size cap as the bound** where one exists — RFC 6455 §5.5.1 caps a close
reason at 123 bytes, so anything longer is a broken or hostile client and truncation loses nothing.
Then drop non-printables, in a small named helper next to the receive site:

```python
def _sanitize_close_reason(reason: str | None) -> str | None:
    if not reason:
        return None
    truncated = reason[:WS_CLOSE_REASON_MAX_BYTES]
    return "".join(ch for ch in truncated if ch.isprintable())
```

Applies to **any** new log statement carrying client-supplied free text — close reasons, headers,
message excerpts.

**Level and fields of a log call.** Take the logger from the project's own helper where it has one (often
`setup_logger(__name__)`). The level says who has to act: `error` when a person must, `warning` when the code
helped itself, `info` for a step that went as planned. The message stays the same words each time, and what
differs from call to call (ids, counts, durations) goes into `extra={...}`, where a log search can filter on it.

## Async Task Lifecycle & Concurrency

```python
# Always await fire-and-forget coroutines. An un-awaited coroutine emits a RuntimeWarning
# to stderr (NOT the app logger) and its work is silently dropped — static analysis won't flag it.
await progress_updater.update(...)     # GOOD
progress_updater.update(...)           # BAD: "coroutine ... was never awaited"

# Application-level fire-and-forget I/O (work that outlives the request) → BackgroundTaskRegistry,
# so it drains on graceful shutdown. Per-session infra loops with their own start/stop may stay raw.
get_background_task_registry().create_task(coro, name=f"feedback-{id}")   # GOOD (app-level I/O)
asyncio.create_task(coro)                                                 # BAD for app-level I/O

# A raw create_task body nobody awaits MUST self-guard, or a raise surfaces as a loop-level
# "Task exception was never retrieved". Use Exception (not BaseException) so CancelledError propagates.
async def _run() -> None:
    try:
        await do_work()
    except Exception:
        logger.exception("background task failed")

# Where somebody looks for the outcome later, a log line is not enough: the state is stored BEFORE the first
# step that can fail, and the guard spans every step, the loading and both marks too. Else a run that died
# early leaves no row, and whoever reads the table sees "never asked for" instead of "failed".
# A cancelled or killed task writes nothing: read a row that stays "running" past its time as failed.
async def _export(export_id: UUID) -> None:
    try:
        await exports.mark(export_id, "running")
        rows = await load_rows(export_id)      # BAD above the `try`: its failure would be stored nowhere
        await upload(rows)
        await exports.mark(export_id, "done")
    except Exception:
        logger.exception("export failed", extra={"export_id": str(export_id)})
        await exports.mark(export_id, "failed")

# Set a one-time/idempotency flag right AFTER the committing step, before any fallible awaited tail —
# else a mid-sequence raise leaves the action half-applied AND repeatable (e.g. a replayed "Continue").
timer.extend(...); self._extension_used = True
try:
    await reconfigure()       # fallible tail, guarded
except Exception:
    logger.exception("reconfigure failed")

# A callback that may fire as a side-effect of work done under a lock must read shared state and
# early-exit BEFORE acquiring the same lock — else the lock-holder awaiting the task deadlocks.
if self._shutdown_state is ShutdownState.SHUTTING_DOWN:
    return                    # fast path, no lock

# asyncio.Event.wait() is a GATE, not a serializer: all waiters resume at once, so a boolean
# check-then-act after it is still racy. Wrap the whole check-then-act in asyncio.Lock when idempotent.

# ContextVar payloads use default=None, never a mutable default (ruff B039) — a shared dict/list
# leaks across every context that never calls .set().
ai_meta: ContextVar[dict | None] = ContextVar("ai_meta", default=None)
```

## Sockets and Limited Places

- **A disconnect alone frees no limited place** (a stream slot, a session per user), because the
  platform may never deliver it. Give each place a bound of its own: the newest connection replaces the
  oldest, a short life, or a sweep. In one project 47 of 73 reconnects were refused, because each
  stream held its place to the end of its life; no local run shows it.

## Migrations on a Table in Use (PostgreSQL, Alembic)

A statement that changes a table waits for its lock without an end by default (`lock_timeout` is 0:
PostgreSQL's documentation, read 2026-12-30). So the migration bounds the wait first, whatever it does
about the size of the table:

```python
def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '3s'")   # for this transaction only
    op.add_column("orders", sa.Column("note", sa.Text(), nullable=True))
```

- Inside a transaction, reaching the limit ends the migration with an error and leaves the table as it
  was; the deploy runs it again. Try that once: hold `LOCK TABLE orders IN ACCESS EXCLUSIVE MODE` in a
  second session and see the upgrade give up after the limit.
- Outside a transaction (`op.get_context().autocommit_block()`) `SET LOCAL` has no effect beyond a
  warning: write `SET` there and `RESET` after it. The block also commits what came before it, so a
  statement after it needs its own `SET LOCAL`. A concurrent index build that fails leaves an invalid
  index: drop it before the next run.

## Narrowing `Any` in a Pydantic before-validator

A `model_validator(mode="before")` receives `data: Any` (Pydantic's own signature convention).
Under this project's basedpyright config, an annotated assignment does **not** narrow it — the
obvious `payload: dict[str, Any] = data` after an `isinstance(data, dict)` check still reports
`reportUnknownVariableType`. Only `typing.cast` clears it. Reach for `cast()` directly rather than
burning a basedpyright cycle discovering that the annotation form doesn't work.

```python
@model_validator(mode="before")
@classmethod
def resolve_default(cls, data: Any) -> Any:
    if not isinstance(data, dict):
        return data
    payload = cast(dict[str, Any], data)   # NOT: payload: dict[str, Any] = data
    ...
```

This is narrowing FROM `Any` for internal use inside one function. It is **not** the cross-layer
`cast(Any, ...)` that AGENTS.md bans — that rule is about smuggling objects between layers with
different models, a different operation in the opposite direction.

A declared Optional behaves the same way when the assigned value is `Any`. Given
`payload: dict[str, Any]`, after `limit: int | None = payload["limit"]` basedpyright still reads
`limit` as `int | None`, so a later `limit > 0` is reported (`reportOptionalOperand`) although the
value is an integer at run time. The variable keeps the type you declared for it, so take the value
into a separate local whose annotation is the type you mean, and compare that; if the value can
really be missing, check it first and narrow on that.

```python
raw_limit: int = payload["limit"]   # NOT: limit: int | None = payload["limit"]
if raw_limit > 0:
    ...
```

## New Parameters, and Validators Called By Their Own Caller

Two defects that a reviewer reading one function cannot see — only the call site reveals them.

- **A function that grows a parameter its only caller never passes is dead code with a passing
  gate.** A ledger check gained a `findings` parameter that its only caller, `lint_hypotheses`, never
  passed, so the corruption check it guarded (`covered > terminal` ⇒ verdicts were lost) simply never
  ran — gated behind `if findings is not None`, with its unit test failing in a suite nobody ran.
  A sibling `NameError` in the same file crashed every run and was fixed immediately; this one was
  silent for weeks. **Treat `if <new_param> is not None:` as a review flag** — it makes "nobody wired
  this" indistinguishable from "deliberately off". When a function grows a parameter, grep every call
  site in the same change and assert the argument is actually passed; where a shared script's checks
  can be disabled this way, run its test suite as part of the gate, not just the script.
- **A validator that gains a new check can start failing its own caller's in-progress state.**
  `generate()` stages output in a temp dir, calls `validate()` to recheck before the atomic rename,
  then renames. Adding "flag any abandoned staging directory" to `validate()` was correct and closed
  a real gap — and it fired on `generate()`'s **own** stage during that internal recheck, so every
  call began failing itself. Any checker invoked by its own caller mid-operation must distinguish
  *my caller's transient state, currently valid* from *the same shape, abandoned by someone else*.
  Test the self-referential call path explicitly; the fix is a caller-supplied exclusion
  (`_ignore_stage`), not a looser check.

## Never Build YAML/JSON/TOML By f-string Interpolation

`f"description: {description}\n"` is a live bug, not a style nit. A colon-space inside an unquoted
YAML scalar is a hard `ScannerError`, and **every one of the 5 real skill descriptions** the
codex-compatibility generator publishes contains a colon — while 31 synthetic tests passed because
every fixture used a placeholder with no special characters.

Use `json.dumps(value)`: its double-quoted scalar and escapes (`\"`, `\\`, `\n`) are a valid subset
of YAML's double-quoted syntax, so one stdlib call fixes both formats.

**Corollary for fixtures:** when a generator's tests use a placeholder for a free-text field
(`"d"`, `"test"`, `"x"`), add at least one fixture with real-shaped data — a colon, a quote, an
apostrophe. A placeholder that never varies cannot exercise an escaping bug, and a green suite over
unrepresentative fixtures proves nothing about the shape production data actually takes.

## Leaf Packages Must Not Import `app.core.*`

In `app/schemas/` and `app/constants/`, log with stdlib `logging.getLogger(__name__)`, **never** `log_event`.
`app/core/__init__.py` eagerly re-exports the whole core package, so importing
anything under `app.core.*` transitively pulls the whole AI client chain and `numpy`;
one log line in a leaf schema module would have coupled a leaf schema to the
heaviest package in the tree. `git grep -nE "from app\.|import app\." -- backend/app/schemas/` returns
**zero hits** today — a property worth preserving, so run it before adding the first such import.
Precedent: a leaf constants module's enum parser (stdlib logger). Rule, not gate — numpy is a
real dep so it resolves in Docker and CI; only `python -c "import app.schemas.<mod>"` in a venv
missing a transitive dep exposes it. The grep misses a relative import (`from ..helpers`) and does not
say what a helper pulls in. A fresh process does. Put these lines into a file in the folder that holds `app/`,
where Python finds the package, with your module for `orders`; run `python <that file>`, which has to print
`[]`, and delete the file:

```python
import sys

import app.schemas.orders

print([m for m in sys.modules if m.startswith("app.core")])
```

## Catching an optional database read's failure does not restore the caller's transaction

A `try/except` around an optional read makes the *builder* resilient and leaves the **session**
poisoned. Measured against disposable PostgreSQL 17: an injected SQL failure was caught and the
builder returned `applied=False`, but the very next `SELECT 1` on that same session raised
`InFailedSQLTransactionError`. Postgres aborts the whole transaction on a statement error — catching
the Python exception does not roll it back.

```python
# WRONG — swallows the error, leaves the session unusable for the caller
try:
    row = await session.execute(select(Thing).where(...))
except SQLAlchemyError:
    applied = False          # caller's next query still raises InFailedSQLTransactionError
```

Give the optional read its own `SAVEPOINT` (`async with session.begin_nested():`) so a failure rolls
back only that statement, or perform it on a separate session. Then say in the docstring which of the
two you did — the caller cannot tell from the signature.

**And the guard test for this must inject a DATABASE error, not a Python one.** A test injecting
`RuntimeError` never aborts a transaction, so it exercises the `except` branch while being
structurally incapable of reaching the failure state that matters. Assert the caller's *next* query
succeeds, not merely that `applied is False`.

## A published default and an empty return must both be true

- **A default the code works out at run time is published as optional, with no fixed value.** A
  field declared `page_size: int = 50`, whose real value the service then takes from the caller's
  plan, tells every client through the generated OpenAPI schema that it gets 50. Declare it
  `page_size: int | None = Field(None, description="Defaults to the plan's page size.")`, resolve
  it in one place, and hold it with a test that reads the field in `app.openapi()` and asserts that
  its published `default` is absent or null, so an edit that puts a number back fails.
- **Return a stand-in (`None`, an empty list, a default) only when it is a true answer.** "There is
  none" is true of a record that does not exist. When the function could not find out (the store
  failed, an input it needs was missing, a call timed out), `except StoreError: return []` lets a
  job that called it report success with a part silently missing: raise instead, or raise the
  feature's own error for the route to map. Two cases above stay as they are: a side effect the
  design makes non-blocking (the Data Modifier Pattern) returns nothing the caller reads, so it is
  logged and swallowed, and an optional read that fails (the section above) reports that it did
  not apply (`applied=False`), which is true.

## Standard-library traps

- **`value in SomeEnum` raises `TypeError` on Python 3.11 for a plain string,** a member's value too, and
  answers True or False from 3.12 (run on 3.11.15 and 3.12.13), so a suite on the newer version cannot show
  it. Hold a stored or outside value against a fixed set: `VALUES = frozenset(m.value for m in SomeEnum)`,
  after a check that it is a string.
- **A multiline regex ending in `\s*$` eats the newline** and the blank line after it, gluing the next
  line on: one substitution joined 11 headings and the file's checker then parsed 1 of 12 findings.
  For the end of one line write `[ \t]*$`, and run the file's own checker on the result.
- **`Path.exists()` and `Path.is_dir()` raise `PermissionError` for a path inside a folder the user
  cannot enter,** while `os.path.lexists` and `os.path.isdir` return False (measured on 3.11 to 3.13).
  When code looks into each child of a folder the user did not choose, test entries with those, or
  catch `OSError` per child and skip it, and plant a mode-000 sibling in the tests (skipped as root).
