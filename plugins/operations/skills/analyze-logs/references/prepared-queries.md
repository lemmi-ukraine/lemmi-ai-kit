# Prepared Queries — reads of a live system that a person runs

**Open this page when only a live system holds the answer and you have no yes to read it, no access, or nobody to ask.
Leave it when an export, or a system that a project rule opens, answers the question: read that instead.**

You ask for no login. You write one file, and a person runs it from top to bottom without filling in anything. The
sections stand in the order of the work.

## 1. Settle the question and the place

- Write the question in one sentence, and what each possible answer would decide. A query that decides nothing stays out.
- Take the project, the database and the job's name from the deploy manifests or the docs. "Yesterday" becomes two
  timestamps with their time zone.
- Take each field from the code that writes it: the log line, the migration. A field from a migration that production
  has not run yet is missing there.

## 2. Write the file

Put it beside the task's documents (`.specs/<slug>/queries.md`, or next to your question), never into the chat alone.

- **Only reads:** `SELECT`, `logging read`, `list`, `describe`. In front of SQL stand a read-only transaction and a time
  limit, so that a slip changes nothing and blocks nobody: in PostgreSQL `BEGIN TRANSACTION READ ONLY;` and
  `SET LOCAL statement_timeout = '60s';`.
- **Nothing to fill in.** Each project, id, path and time is written out. Read the file once for `<`, `{` and "replace". What
  only an earlier query can tell is asked inside the later one (a subquery), or waits for a second file.
- **It runs in a fresh checkout.** The top of the file names the shell and the folder it starts in, and its first command
  makes the folder for the results, one that git ignores (`git check-ignore <file>` prints the path). Write for bash (on
  Windows: Git Bash): Windows PowerShell 5.1 drops the quotes inside a filter and saves a result as UTF-16, which a JSON
  reader refuses.
- **No answer is cut without a word.** Where the time window bounds the answer, set no row limit and ask for the oldest row
  first: a limit on newest-first rows cuts off the start. Where you need a limit, say beside the query that as many rows
  as the limit are a cut answer.
- **Numbered, and the first failure ends the batch,** because a later answer can rest on the failed one:
  `\set ON_ERROR_STOP on` for `psql`, `set -e` in a shell script.
- **Four lines above each query:** the question it answers, the system and its database, the answer you expect and what
  another one would mean, and the file that takes the result.
- **Each returned field names its question** (`q3_stays_without_invoice`). A column called `count` means nothing next week.
- **No field that names a person.** An id is enough to follow a case. When the question is about a name or a message, the
  file says so on its first line.
- **SQL has run once before you hand it over,** on a trial database: a check of its form proves nothing. The row on SQL for
  another person says how, in `reading-gate-output.md` of the `post-task-review` skill, section 7. Where you cannot make
  one, the file says at its top that nobody has run it.

## 3. The first three queries test the file itself

1. A record that surely exists, one that the request or the docs name. When it does not come back, the place is wrong; it
   does not mean "no data".
2. A count with the range you expect, "30 to 60 invoices on a weekday".
3. The fields that the later queries use, asked of the system: `information_schema.columns`, or one log entry in full.

Which environment answered is told by the data: a record that only this one holds, the newest time in it. The name of the
database does not tell it, because two environments often use the same one.

## 4. When something failed

- Find out what a bare number is. `5121` in an error can be a booking, an invoice or a line of a file, so ask each table
  that has such numbers.
- Then take every item of the window, also those that went well, with the fields in which they can differ. The failed
  one alone shows the symptom; beside the others it shows the cause.

## 5. What one looks like

```markdown
# Why did the night import stop on 3 March? Reads only.
For bash (on Windows: Git Bash), in the project's top folder. Run from top to bottom, stop at the first error.

mkdir -p .ai/tmp/night-import

## 1. Is this the right place? The night of 2 March, which went well
Project `tern-live`, log of the job `night-import`, 02:00 to 03:00 UTC. Expected: a start line, at the end "done".
No line at all: the project or the job's name is wrong. Stop here. It does not mean that the job did not run.
Result: `.ai/tmp/night-import/1-place.json`

gcloud logging read 'resource.labels.project_id="tern-live" AND resource.labels.job_name="night-import" AND timestamp>="2027-03-02T02:00:00Z" AND timestamp<"2027-03-02T03:00:00Z"' --project tern-live --order asc --format json > .ai/tmp/night-import/1-place.json

## 2. Did it start on 3 March, and where did it stop?
The same project, job and hour, one day later. Expected: a start line, then an error as the last line.
No line at all: the job was never started, so look at its schedule and leave out the rest.
Result: `.ai/tmp/night-import/2-log.json`

gcloud logging read 'resource.labels.project_id="tern-live" AND resource.labels.job_name="night-import" AND timestamp>="2027-03-03T02:00:00Z" AND timestamp<"2027-03-03T03:00:00Z"' --project tern-live --order asc --format json > .ai/tmp/night-import/2-log.json
```

## 6. When the results are there

- Keep them as they came, in that ignored folder, with the day on which they are deleted written beside them: four weeks
  after the read, unless the project names another.
- Before you read on, search them for people: addresses, phone numbers, names in a message. A hit stops the work. Delete
  that file and ask for the same query without the field.
- Let one more query of the file check the sums of the others: the rows, the total, the first and the last time. When a
  saved result disagrees, it was cut or mixed up: it is exported again, never repaired.

## 7. When nobody has run it

Then the file is the open item of the session. The closing message and the hand-off name it first: its path, who can run
it, and what waits for the answer. "Could not verify" alone leaves the next session where you stood.
