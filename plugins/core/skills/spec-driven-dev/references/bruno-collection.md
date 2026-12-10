# Bruno Request Collections

> Untried on a real service. Every command below ran in a trial on a synthetic FastAPI service with
> `@usebruno/cli` 4.4.0 on 2026-12-10. A fact the trial did not run is marked "(CLI source)" when it
> was read in the CLI 4.4.0 source, or "(research)". A pilot's report replaces this note.

This file applies only when the project's AGENTS.md records a request collection with the tool
`bruno`. The line, its reader and the tool-neutral rules are in
[human-docs.md](human-docs.md#request-collections). Bruno keeps one YAML file per request in the
repository. QA opens the folder in the Bruno app; agents run it with the `bru` CLI.

## The CLI and its version

Every `bru` command below runs `npx --yes @usebruno/cli@4.4.0`. The first run downloads it from npm.

- **The exact version.** Exit codes, the files the CLI reads and how it fills variables were run
  with 4.4.0. The package published on npm also differs from the repository's tag of the same
  number (research). Moving to a newer version is a new trial.
- **The pin covers the CLI only.** `npx` pins the CLI, not the packages npm resolves when it
  installs it. A project that wants every package pinned installs the CLI as a development
  dependency, with a committed lockfile.

## Bootstrap, once

1. **Export the OpenAPI document as JSON** to a temporary folder outside the repository. In
   FastAPI, `app.openapi()` returns it with no server running. Run it in a subshell that starts
   in the folder `<module>` imports from, so the session's working directory does not move. Put
   the command that starts the project's own Python where `<python>` stands. The trial used
   `uv run --no-project --with 'fastapi==0.166.0' python` there:

   ```bash
   (cd <the folder <module> imports from> && <python> -B -c "import json, <module>; print(json.dumps(<module>.app.openapi()))") > "<temporary folder>/openapi.json"
   ```

2. **Import it, from the repository root.** The CLI writes into `<output>/<collection name>`, and
   with no name it uses the document's title. So give the recorded folder's parent as `--output`
   (`.` when the folder sits at the repository root) and the folder's own name as
   `--collection-name`:

   ```bash
   npx --yes @usebruno/cli@4.4.0 import openapi --source "<temporary folder>/openapi.json" --output "<the folder's parent>" --collection-name "<the folder's name>"
   ```

   - **What it writes:** one request file per operation, named from the operation's summary,
     grouped in folders by first tag, plus `opencollection.yml`.
   - **What it leaves out:** no request file carries an assertion or an operationId.
   - **Duplicate operationIds are fine.** An operationId that FastAPI repeats for one function
     serving two methods still gives two files.
3. **Fill in path parameters.** The import writes each path parameter's `value` empty, so a run
   would call the parent path. Give each one a sample value.
4. **Write the environment file.** The import writes none when the document has no `servers`,
   which a FastAPI app leaves out unless it sets them. Write `environments/local.yml`:

   ```yaml
   name: local
   variables:
     - name: baseUrl
       value: http://127.0.0.1:8000
     - name: token
       value: "{{process.env.ORDERS_API_TOKEN}}"
   ```

   Keep it the collection's only environment file. **A request reaches a credential only through
   an environment variable such as `{{token}}`**, never through `{{process.env.NAME}}` directly:
   `process.env` belongs in this file alone, and the drift test below fails on it anywhere else. The import writes a header parameter as a disabled header with an empty
   value. For a request that needs credentials, set its value to `"Bearer {{token}}"` and delete
   its `disabled: true` line.
5. **Add the status check** once, to `opencollection.yml`. A run counts a 4xx or 5xx response as
   passed: a 500 with no check exited 0 in the trial, and the CLI source treats a 4xx the same
   way. This one script runs for every request in the
   collection, so a request added by hand later is covered too:

   ```yaml
   request:
     scripts:
       - type: tests
         code: |-
           test("no server error", function () {
             expect(res.getStatus()).to.be.below(500);
           });
   ```

   It checks only that no server error came back. Exact status codes and content types belong to
   the Endpoint / API level of the project's own tests.
6. **Run it once** against localhost, as "Runs by agents" below says. If the import failed, or
   wrote empty bodies for a schema it could not read, commit nothing and list the operations that
   failed.
7. **Commit the folder.**

## Upkeep, in the same pull request as the endpoint

**Never re-import.** `bru import` refuses a same-named folder that already holds files. Under
another name, such as the document's title when no name is given, it writes a second collection
beside the first.

- **Add.** Write one request file by hand, or copy a sibling and edit it:

  ```yaml
  info:
    name: Read Order
    type: http
    seq: 1

  http:
    method: GET
    url: "{{baseUrl}}/orders/:order_id"
    params:
      - name: order_id
        value: "1"
        type: path
  ```

  - The URL starts with `{{baseUrl}}/`, and a path parameter `{order_id}` is written `:order_id`.
  - Write the method in upper case, as the import does.
  - The file name ends in lower-case `.yml`: the CLI did not run a `.yaml` file.
  - A new folder needs no `folder.yml`.
- **Modify.** Edit the request's `http` block: method, URL, parameters, body.
- **Remove.** Delete the request's file.
- **A variant** of a request is an entry under its `examples`, never a second file.
- **Drafts** go straight to the recorded folder, never into `.specs/`.

The Bruno app's OpenAPI Sync is for people only. It runs in the app and is never part of an
agent's flow. The free edition allows 5 syncs a month (research).

## Runs by agents

A collection run is a localhost check, not a test case. It is never an owning test level and never
tagged `smoke`
([level-assignment.md](../../test-planner/references/level-assignment.md#smoke-and-sanity)).

**Whose branch.** Run a collection with credentials only on a branch whose service you would run
anyway: your own work, or a branch a person has reviewed. Every process the run starts inherits the
session's environment, credentials included: npm and its configuration, the CLI, the collection's
scripts, the drift test and the service itself. Reading the collection's files cannot make an
untrusted branch safe. Run any other branch with no credential variable set, in the session or in
the login shell: the CLI starts the login shell and copies every variable the session lacks
(Secrets). Steps 1 to 6 apply to that run too, except that step 2's exit 1 is then expected, so go
on, and its exit 0 stops the run: a variable the person did not list is set.
For each credential name the person gives you, run the login-shell check below, and run the
branch only when every name answers 1. The check covers only the names the person gives, and a
request file can name any variable, so also ask whether the session or a startup file exports any
other token, such as a code-host or cloud one, and run only when none does. Its requests then go
out without credentials, and the run shows only that the endpoints answer. The steps below catch
mistakes in a branch you trust.

```bash
"$SHELL" -ilc env </dev/null 2>/dev/null | grep -q '^NAME='; echo $?
```

It prints only an exit code: 0 means `NAME` is set in the login shell, 1 that it is not. Run it
first for `HOME`, which must answer 0: a shell that did not start prints no variables, and every
name would then answer 1 as if it were unset. The check starts the shell the way the CLI does, so
it runs the person's startup files and prints nothing of them.

1. **Read what the branch changed.** From the repository root, before every run, list its
   committed changes and anything not yet committed, and keep the second command's output: step 6
   compares it. Read each named request file, `folder.yml` and `opencollection.yml`. Never open
   any other file the commands name, such as an environment file, a `.env` file, a key or
   certificate, an `.npmrc`, or a report an earlier run left in the folder: name it to the person
   and stop the run, because its values would reach this conversation (step 2 reads
   `environments/local.yml` only when the commands did not name it):

   ```bash
   git diff --name-only <base branch>...HEAD -- <folder>
   git status --porcelain --untracked-files=all -- <folder>
   ```

   `<base branch>` is the branch the work merges into, usually the repository's default branch,
   and a person has reviewed everything on it. The diff shows the work's commits, a parent
   branch's included when the base is the default branch, but only inside `<folder>`: a parent's
   changes to npm configuration, scripts or the service stay unseen: ask the person to read them,
   or run with no credential. A parent branch that nobody has reviewed is not a base: its commits
   would not be in the diff.

   The commands give file names only. For a tracked file, read its changed lines with
   `git diff <base branch>...HEAD -- <file>` and `git diff HEAD -- <file>`; every line of an
   untracked file counts as changed. A changed line may go ahead only when it is one of these:
   - a request's `info` block, its `examples` or its `docs`;
   - its `http.method`;
   - its `http.url`, when the URL starts with `{{baseUrl}}/` and holds no other `{{variable}}`;
   - its `http.params`, when no value holds a `{{variable}}`;
   - its `http.headers` and `http.body`, where a `{{variable}}` may appear but `{{process.env.NAME}}`
     may not, because a request reaches a credential only through the environment file (Secrets);
   - `auth: inherit`;
   - a whole request file deleted.

   Any other changed line stops the run until a person has read it, for example a script, a
   variable, an `auth` block, a proxy, certificate or other setting, a change to
   `environments/local.yml`, or another file. A `.env` file is not a line to read: it stops the run
   until the person has deleted it, because the CLI loads it and it overrides the environment
   (Secrets).

   **Why.** A request file can name any host and any `{{process.env.NAME}}`, and the CLI fills
   those from its whole environment, the login shell's variables included (CLI source). Read the
   files themselves, not a `grep` over them: a YAML comment, a nested `environments/` folder or an
   ignore file can hide a line from a search.
2. **Read `environments/local.yml` whole.**
   - It holds exactly one `baseUrl`, whose value is exactly `http://127.0.0.1:<port>` or
     `http://localhost:<port>`, with nothing after the port: `http://localhost.example.com` names
     another host.
   - **No `.env` file.** `test -e <folder>/.env; echo $?` must print 1. `git status` never lists a
     git-ignored file, and the CLI loads a `.env` file all the same. On 0, stop the run and leave
     the file unopened.
   - **Check each credential is set.** For each `{{process.env.NAME}}` in the file, run
     `test -n "${NAME:+x}"` and report only its exit code. On exit 1, report that `NAME` is unset
     and do not run: the request would carry the literal placeholder text, the service would answer
     4xx, and the status check would pass it.
3. **Let the drift test pass first.** When the project has the drift test below, it passes on the
   branch before a run. It catches common mistakes on parsed files, where a comment hides nothing:
   a missing, extra or duplicate request, a URL off the base, `baseUrl` or `process.env` out of
   place, a `.env` or second environment file. It is a guard against mistakes, not a security
   boundary: that is the branch you choose to run.
4. **Record a hash, then run in a subshell, from the repository root.** First record this hash
   and keep it with step 1's status output; step 6 compares both:

   ```bash
   { git diff HEAD -- <folder>; git ls-files -o --exclude-standard -- <folder> | git hash-object --stdin-paths; } | git hash-object --stdin
   ```

   Then run:

   ```bash
   (cd <folder> && npx --yes @usebruno/cli@4.4.0 run <path in the collection> -r --env local --sandbox safe --reporter-json "<absolute temporary folder>/report.json" --reporter-skip-all-headers --reporter-skip-body)
   ```

   - **Why the subshell.** The CLI treats the current folder as the collection root and exits 4
     anywhere else. In the main session, a top-level `cd` in a command that exits 0 moves the
     session's working directory for every later call. The parentheses keep it where it was.
   - **The shell-prefix hook.** Under Core's strict configuration, the hook allowed this subshell
     form and refused a top-level `cd <folder> && npx ...`. So a project with the strict hook adds
     no allowed-form entry for it.
   - **The path.** `-r` includes the folder's subfolders. Leave out the path to run the whole
     collection.
   - **`--sandbox safe`** is passed explicitly, because collection scripts arrive through pull
     requests.
   - **The report.** It goes to an absolute path outside the repository, such as a folder
     `mktemp -d` printed. A relative path is read from inside the collection folder. Read the
     report, then delete it.
5. **Read the exit code:**

   | Exit | Meaning |
   | --- | --- |
   | 0 | every request passed |
   | 1 | a request or a test failed, or the CLI rejected the command line, in which case no report is written |
   | 4 | the run did not start in the collection root |
   | 6 | the environment named by `--env` does not exist |
   | other | a setup error; report the code, never a test result |

   **If every request errored,** with status `error`, `ECONNREFUSED`, and `errorRequests` equal to
   `totalRequests` in the report's summary, the service is not running. Report that, not a list of
   failing endpoints.
6. **Check the run wrote nothing.** From the repository root, run step 1's `git status` command and
   step 4's hash command again, and compare with what you kept. A path that was not in the first
   status output, a different hash, or a change to `environments/local.yml` stops work: a script
   wrote a value back (Secrets). Do not open, stage, commit or restore the file, and never diff
   it, which would print the value; when only the hash differs, name the paths
   `git diff --name-only HEAD -- <folder>` prints. Tell the person, who restores the file and
   rotates any credential it may hold. The hash catches a second write to a file that was already
   changed or untracked before the run, which the status line shows the same way twice.

## Secrets

- **The only way in.** A credential reaches the CLI only as `{{process.env.NAME}}`, in a plain
  variable of the environment file. Requests reach it through that variable.
- **Never `secret: true`** on that variable: the CLI reads it as empty.
- **Never a `.env` file in the collection.** The CLI loads one automatically, and it overrides the
  real environment (CLI source). The cost: the CLI masks a value wherever it appears only when it
  came from such a file. Without one, reports mask by header name only (`Authorization`,
  `X-API-Key`, `Cookie` and the like) (CLI source).
- **Never `--env-var`.** It puts the value on the command line.
- **Where a credential may go.** In a header such as `Authorization`, or in a request body. Never
  in a URL or a query string.
- **Headers and bodies stay out of the report.** The documented run passes
  `--reporter-skip-all-headers --reporter-skip-body`, because a report keeps request and response
  bodies as sent. Without them, a password in a request body or a token a response issues would
  reach the agent. With them, the trial's token appeared 0 times in the report and in the console.
- **No script sets an environment or collection variable.** A run wrote a variable set with
  `bru.setEnvVar` back into the committed environment file; a collection variable goes back into
  the collection file (CLI source). A value a later request needs goes in a runtime variable
  (`bru.setVar`), which the trial showed staying off disk.
- **Unset variables.** A variable set nowhere is sent as the literal `{{process.env.NAME}}` text.
  The CLI also starts the login shell with `-ilc`, runs `env` and copies every variable the session
  lacks, so a variable the person's shell startup files export is filled even when the session lacks
  it (CLI source). A credential therefore never goes into a startup file, as plain text or read
  from a store: it would reach a run on a branch nobody has reviewed, which "Whose branch" keeps
  free of credentials.
- **Who sets it.** The person sets each variable, typed at a prompt that does not echo it or read
  from their credential store, in the shell the agent session is started from, and then starts the
  session from that shell. A variable typed into another shell never reaches a session that is
  already running.
- **No test, assertion or script reads a credential's value.** A failing check prints the value
  it read, in the report and on the console, and `--reporter-skip-body` does not remove a message.
  Check a token a response issues only for presence; never compare, match, measure or log it.
- **An agent never sets, asks for or prints a credential.** It may ask the person for a
  credential's name, never its value. No `env`, `printenv`, `set` or `echo $NAME` whose output
  reaches the console, and no `--verbose` run. To check that one is set, an agent runs
  `test -n "${NAME:+x}"` and reports only its exit code. The login-shell check under "Whose branch"
  pipes `env` into `grep -q`, so no value is printed.

## QA

- Open the recorded folder in the Bruno app, and pull to update. There is no import, so there are
  no copies.
- Committing from inside the app is a paid feature (research). Commit with any Git client, or
  leave the change to a developer.
- Whether the app, opened from the Dock, reads `{{process.env.NAME}}` is not yet known. The pilot
  answers it.

## A drift test the project writes

Until the kit has a check of its own, a project keeps the collection one to one with a test in its
own suite, which can stop its CI. The test follows these rules.

- **Operations.** Every key of `paths` in the JSON OpenAPI document, times every method key among
  `get`, `put`, `post`, `delete`, `options`, `head`, `patch` and `trace`. A path item that is a
  `$ref` makes the test fail as unable to measure.
- **Request files.** The files the CLI itself runs:
  - every file under the collection root whose name ends in lower-case `.yml`;
  - except `opencollection.yml` and `folder.yml` at any depth, the top-level `environments/`, any
    folder named `.git`, and any folder whose path contains `node_modules` (CLI source).

  Read each with a safe YAML loader, one that builds no objects from tags. Count only files whose
  `info.type` is `http`. Read only the top-level `http.method` and `http.url`, never the copies
  under `examples`. A `.yaml` or `.YML` file is a finding, because the CLI does not run it.
- **The key.** The upper-cased method, and the path normalised:
  1. drop a leading `{{variable}}`, then a scheme and host;
  2. drop the query and the fragment;
  3. write `{name}` and an inner `{{name}}` as `:name`;
  4. collapse repeated slashes, and drop a trailing slash. An empty path is `/`.
- **Findings.**
  - An operation with no request (missing), a request with no operation (extra), and a second
    request for one operation (duplicate).
  - A top-level `http.url` that does not start with `{{baseUrl}}/`.
  - `baseUrl` anywhere but a URL value, or `process.env` anywhere, in any file outside the
    top-level `environments/` folder.
  - A script that calls `setEnvVar`, `setGlobalEnvVar` or `sendRequest`.
  - A `.env` file; any environment file but `environments/local.yml`; and a base URL that is not
    exactly one `http://127.0.0.1:<port>` or `http://localhost:<port>`.
- **Empty or unreadable input.** The test fails, never passes, on zero operations, on zero
  requests, on a file the YAML loader cannot parse (the CLI skips such a file with only a warning),
  and on a request file with no `http.method` or `http.url`.
- **Fire it first.** Before trusting a pass, run it at each of these:
  - a removed, an added and a copied request file;
  - a request naming another host;
  - a `baseUrl` variable hidden behind a YAML comment;
  - a `{{process.env.NAME}}` in a request body;
  - a script that calls `bru.setEnvVar`, and one that calls `bru.setVar("baseUrl", ...)`;
  - a `.env` file, a second environment file, and the base URL
    `http://localhost.example.invalid:<port>`;
  - a file that is not valid YAML;
  - an empty collection.

Endpoints the OpenAPI document leaves out, such as internal ones, get no request in the recorded
collection, so the test stays one to one. A project may keep their requests in a second folder
beside it. That folder is never recorded in AGENTS.md, and no rule here plans, searches or runs it.
