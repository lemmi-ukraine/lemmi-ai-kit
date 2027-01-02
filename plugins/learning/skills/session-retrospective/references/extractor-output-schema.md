# Extractor Output Schema (`extract_sessions.py`)

This documents what `extract_sessions.py` of `lemmi-ai-kit-core:task-learnings` emits. The **machine source of truth** is the
`SCHEMA_KEYS` constant inside the extractor; the extractor's `--self-check` and the pytest assert
that the emitted `aggregate.json` matches `SCHEMA_KEYS`. **When you change the extractor's output,
update `SCHEMA_KEYS` AND this doc together** — the content-reviewer cross-checks this doc against the
constant and the SKILL.md.

`schemaVersion`: **17**. v17 renames and removes no key. It MOVES counts to `environment`: what the
host itself refused or stopped has shapes of its own in every `environmentShapes`
(`permission-denial`, `search-timeout`, `report-file-refusal`, `helper-ended`, `dialog-closed`,
`message-first`, `no-verdict`; § `errorTaxonomy`, below). v16 filed them as `tool-error` or `runtime-exit`, a closed dialog as
`userRejected`, and most helpers that ended without their return nowhere. A usage limit counts once
for each reset, where v16 counted every stop. The digests print more: how an error ends, what a
dialog asked, and short notes (§ Artifacts, below). It adds `flowDocs` to
`sessions[].knowledgeUse.homeReads`: reads of the flow documents beside their checks. **A report that compares a window with one
built by v16 or earlier must say so:** no error count of the two compares, so v17 starts a new base.

v16 renames and removes no key. It adds five shapes to every
`environmentShapes`, one for each refusal of the kit's shell-prefix gate beside `cd-denial`:
`shadow-denial`, `assign-denial`, `modifier-denial`, `status-denial` and `pipestatus-denial`. The
gate's options on commands brought five more, `login-denial`, `inline-denial`, `unfed-denial`,
`piped-denial` and, for a git hook that a commit or a push skips, `skip-denial`,
without a new version: no older gate had these texts, so no count moves. It
also MOVES their counts to `environment` (§ `errorTaxonomy`, below): v15 filed the refusal of `$?`
after a pipe as `test-failure`, because its text says "failed", and the others as `runtime-exit`.
The same build MOVES home reads, which alone would move no version: the project of a run is now the
service or the checkout it was started in, where v15 took the specs repository beside the service,
or a worktree inside the checkout, and counted the project's own reads as `outsideRoot` (§
`sessions[].knowledgeUse`, below). **A report that compares a window with one built by v15 must say
so:** those two classes read higher there, and the home reads of a run from such a service or
worktree are not comparable. A fix lowered `kitUsage.programs`, `scripts` and `commands`
without a new version: a value in an array, a glob, a `case` pattern or `[[ … ]]` is no longer counted as
a command.

v15 renames and removes no key. It adds `skillFiles` to
`sessions[].knowledgeUse.homeReads`, main thread and sub-agents apart: the reads of each skill's
`SKILL.md` by the skill's name. It also MOVES the home reads of a session that started in a folder
above the project the run is for: they are measured against that project, where v14 counted the
reads of every project in that folder as inside (§ `sessions[].knowledgeUse`, below). **A report that
compares a window with one built by v14 must say so:** that window names no skill read as a file, so
that reads "not measured" there, never 0, and the home reads of such sessions are not comparable.

v14 renames and removes no key and moves no count. It adds
`sessions[].cutReplies` and `stats.cutReplies`: the replies the harness says were cut off while they
were written, with what the transcript kept of each and the nearest record of a cause, main thread
and sub-agents apart (§ `sessions[].cutReplies`, below). **A report that compares a window with one
built by v13 must say so:** that window has no such counts, so they read "not measured" there, never 0.

v13 renames, adds and removes no key. It changes what is counted, so its
sub-agent figures and its `kitUsage`, tokens included, are not comparable with those of an aggregate
of version 12 or lower: the sub-agent transcripts a fork's folder holds as copies of its source's no
longer count in both sessions (**Forked sessions**, below).

v12 renames, adds and removes no key. It changes what is counted, so its
figures are not comparable with those of an aggregate of version 11 or lower: the records a fork's
main transcript copied from its source are left out of the session's counts and digest when the run
was given the source's transcript or another fork kept its copy (before, only the `kitUsage` pass and its tokens left them out).
v11 renames and removes no key. Two fixes of 2026-12-16 lowered some of its
counts without a new version, so from the Core build that carries both, a window's counts are not
comparable with an aggregate made before: a forked session's response, token and other `kitUsage`
counts no longer include the records it copied (**Forked sessions**, below), and the shell error
counts no longer include a successful command whose output only quotes an exit code (§
`errorTaxonomy`, below). Inside `sessions[].kitUsage` v11 adds the tokens of each API response,
counted once per response: `tokens` by thread and model, `spanTokens` beside each skill's `spans`
and `tokens` in each Workflow kind; `loadVersions`, the plugin version each skill load names; and
`notCounted.unreadableUsage`, the assistant records whose usage could not be read (§
`sessions[].kitUsage`, below). `SCHEMA_KEYS` gains no key, since the new ones sit inside `kitUsage`.
**A report that compares a window with one built by v10 must say so:** that window has no token
figures and no load versions, so they read "not measured" there, never 0.

v10 renames and removes no key and moves no count. It adds
`sessions[].kitUsage`: per session, the use of the kit's skills and of Claude Code's tools, by
registry id and by thread, with its support-CLI runs, skill-script runs, other programs and Workflow
runs (§ `sessions[].kitUsage`, below). It also adds the top-level `unmeasured`: the sessions a
task-mode run was given and could not read, those whose kit-usage pass failed, and those a window
walk dropped for having no user message, each with its reason (§ `unmeasured`, below). `SCHEMA_KEYS` gains the session key and
the top-level key. **A report that compares a window with one built by v9 must say so:** that
window has no kit-use counts and no `unmeasured` list, so they read "not measured" there, never 0.

v9 renames and removes no key and moves no count. It adds
`sessions[].knowledgeUse.ruleActions` beside `homeReads`: per session, main thread and sub-agents
apart, the shell commands that the rules of the project the run is started from forbid, read from
that project's `.ai/rule-actions.json` (§ `sessions[].knowledgeUse`, below). `SCHEMA_KEYS` gains no
key, since the new one sits inside `knowledgeUse`. **A report that compares a window with one built
by v8 must say so:** that window has no rule counts, so they read "not measured" there, never 0.

v8 renames and removes no key and moves no count. It adds
`sessions[].transcriptOmittedBytes`, the bytes of transcript lines the 120 KB cap left out of the
session digest (0 under the cap; the operator's turns, kept in the section after the marker,
are not counted), and the cut's marker now says how many lines and KB it left out:
the operator's turns are kept in the section after it, but the agent's side of a long session's
end is not, so a deep-dive that read a cut digest says it read part of the session.

v7 renames and removes no key and moves no count. It adds
`sessions[].knowledgeUse`, the reads of the kit's homes (module READMEs, skill files, rule files)
per session, main thread and sub-agents apart, counted beside the classes (§
`sessions[].knowledgeUse`, below). **A report that compares a window with one built by v6 must say
so:** that window has no such counts, so they read "not measured" there, never 0.

v6 renames and removes no key. It adds `sessions[].subAgents.hookDenials`
and `subAgentErrorTaxonomy.hookDenials`, the sub-agents' hook denials counted beside their
categories as the main thread's are, and `sessions[].subAgents.skillInvocations` and
`stats.subAgentSkillInvocations`, the Skill-tool loads inside sub-agents; and it moves one count: the kit shell-prefix gate's MOVE text
behind the harness's hook-error prefix is `environment` (`cd-denial`), no longer `runtime-exit`, so
a sub-agent whose only errors are such denials is emitted and picked after those with errors of
their own. **A report that compares a window with one built by v5 must say so.**

v5 renames and removes no key, but it MOVES counts, which is why the
version changed. The `environment` category (see `errorTaxonomy`) takes the results the harness or
a hook refused or stopped out of the behavioural categories (`runtime-exit`, `test-failure`,
`build-compile`, `tool-error`), and it counts the usage-limit stops that no category counted
before. A slash command the harness typed counts under `harness` in `stats.skillInvocationModes`,
no longer under `user`. The keys v5 adds: `errorTaxonomy.environmentShapes`,
`subAgentErrorTaxonomy.environmentShapes`, `sessions[].environmentShapes`,
`sessions[].subAgents.environmentShapes`, `sessions[].subAgents.workflowAgents`,
`sessions[].slashCommands[].by` and the `harness` mode. v5 also adds task mode and the digest's
sub-agent block (§ Session scoping); neither renames or removes a key.
**A report that compares a window with one built by v4 must say so:** the v4 window filed these
results in the behavioural categories, so those read higher there and `environment` reads 0; a
sub-agent whose only error is a usage-limit stop is error-bearing in v5 and was not in v4, which
can change `agentsWithErrors`; a sub-agent whose only errors are `environment` ones is emitted and
picked after every sub-agent with an error outside `environment`, which can change which
sub-agent digests are emitted and picked; and a command the harness typed was counted as `user`.

(v4 was ADDITIVE-ONLY: deterministic deep-dive candidate lists, slash-command capture, per-session
models + compaction counts, `errorAgentsNotEmitted`, `skillInvocationModes`, plus non-schema
behaviors — date pre-scan, stale-output clearing, `--check-file`; existing v3 keys/shapes
unchanged, so v3 consumers — the SKILL phases and any downstream analysis skill — keep working.
v3 added the sub-agent error taxonomy + emitted redacted sub-agent transcripts; v2 added
per-session transcripts + sub-agent counts; v1 was the legacy Node.js flat summary.)

## Artifacts

The extractor writes into `<output-dir>` (always repo-relative, e.g. `.ai/tmp/retro/`, gitignored):

| File | Purpose |
|------|---------|
| `aggregate.json` | Cross-session error taxonomy + per-session behavioral metrics + stats |
| `sessions/<id>.md` | Per-session readable transcript, size-capped (120 KB), fully redacted — for deep reading by sub-agents. The operator turns the cap cut off follow the capped transcript in a section of their own (see below) |
| `sessions/sub/<id>/<agent>.md` | Redacted, size-capped transcript of a HIGH-SIGNAL sub-agent (any error, or the largest few) under parent session `<id>` — for the Phase-3b sub-agent deep-dive. Up to `MAX_SUBAGENT_EMIT_PER_SESSION` per session, in this order: the sub-agents with an error outside `environment`, then those whose only errors are `environment` ones (a stop or a refusal is no measure of the agent), then the largest few |

An output folder that holds `*.jsonl` files is refused with exit 2 before anything is cleared or
written: most likely it is a session folder and the two arguments were given the other way round.
If they were not, name another output folder.

**The operator section.** A session digest stops at `TRANSCRIPT_BYTE_CAP` and drops the rest, and the
operator's last turns are in that rest. They are kept: every operator turn after the cut is appended
as a `USER: ` line (each clipped at `PER_MESSAGE_TEXT_CAP`, redacted, outside the byte cap) under a
heading line that starts with `---` and says how many there are. A turn before the cut stays where it
happened, so each operator turn is in the digest exactly once. Text the host put into the session
as a user record (a scheduled prompt, a skill's text) is a `HOST: ` line, so a search for `USER: `
finds the operator's words alone; a digest of schema 11 or lower marks both `USER: `. A text that
cannot be shown to be the operator's is `HOST: ` too: one with no `origin` stamp that starts like
text the host injects, and one typed beside a tool result in the same record. The sweep reads
a digest line by line, so a line of the operator's own message that starts with `HOST: ` ends their
block there, as one that starts with `ASSISTANT` or `---` does. The rule line also ends the `USER:`
block before it for `sweep_user_corrections.py`. A sub-agent digest has no such section, because no
operator speaks in a helper's transcript, and marks every user text `USER: `: the helper's prompt, a
skill's text.

**What a line shows.** An error stands on one line: whole up to `ERROR_HEAD` plus `ERROR_TAIL` characters
(120 and 300), else its start and its end with ` [...] ` between them, because a traceback or a test run
names the cause last. A question dialog's line carries each question with the labels of its options. A
`thinking` block of up to `NOTE_TEXT_CAP` characters (500) is a `  [note] ` line with its text, in the
digests of sessions and of sub-agents: the host shows a person such short notes. A longer block, and a
signed one without its text, stands as its length, `  [thinking N chars]`. A note is the agent's: the
corrections sweep reads `USER: ` lines alone. All of it is masked before it is cut.

**Line endings.** Every file the extractor writes (`aggregate.json`, both kinds of digest,
`interaction-digest.md`) holds LF line endings and no carriage return at all, on every OS, and
`sweep_user_corrections.py` writes its own output the same way. The sweep numbers digest lines by LF
alone, as Grep and the Read tool do, so a `[session:line]` citation is the line they show — also in a
digest an older extractor wrote on Windows, where a CRLF inside a message had become CR CR LF.

## `aggregate.json` top-level keys

```jsonc
{
  "schemaVersion": 17,
  "generatedFor": { "sessionDir": "<path>", "since": "YYYY-MM-DD|null", "until": "…|null", "generatedAt": "<iso8601>" },
  "stats": { … },                  // see below
  "errorTaxonomy": { … },          // see below
  "subAgentErrorTaxonomy": { … },  // see below — same shape as errorTaxonomy, computed over sub-agent transcripts
  "deepDiveCandidates": { … },         // v4 — deterministic Phase-3 selection (see below)
  "subAgentDeepDiveCandidates": { … }, // v4 — deterministic Phase-3b selection (see below)
  "sessions": [ { … } ],           // see below
  "unmeasured": [ { "sessionId": "…", "reason": "no transcript" } ]   // v10 — sessions asked for and not measured (see below)
}
```

### `unmeasured` (v10)

The sessions the run was asked for and could not count, so that a total over `sessions` is never
read as complete when it is not. Each item is `{ "sessionId": "…", "reason": "…" }`, and
the reason is one of three fixed words, never a path or a message:

- `no transcript`: task mode was given the id and the session folder holds no transcript of that
  name (deleted after 30 days, or made on another machine);
- `unreadable`: task mode was given the id and its transcript exists but could not be opened or
  processed (stderr and the digest give the longer reason); in any mode, a session whose
  processing raised; or, in any mode, a session whose
  kit-usage pass failed: it stays in `sessions` with every other key and no `kitUsage`
  (§ `sessions[].kitUsage`), and the run's exit code does not change;
- `no user message`: outside task mode, a session in the window that the walk drops for having
  no user message. A fork is dropped only when nothing in it is its own.
  A session that is not in the run, dropped so or outside the window, leaves no digest of its own or
  of its helpers.

The items are grouped by reason, in the order above, each group in the order given (task mode:
the order of the ids; otherwise the order of the transcripts' file names). Task mode still exits 5
when one of its ids is unmeasured (§ Task mode); a session outside `--since`/`--until` is not
asked for and is never listed. The list is empty when every session asked for was counted. In a
window walk the item of a session whose processing raised also holds `startTime` and `endTime`,
the first and last timestamp the date prescan found in its transcript (each only when found), the
keys and shape of a `sessions[]` entry, so that a reader dates the session by its own day.

### `deepDiveCandidates` / `subAgentDeepDiveCandidates` (v4)

The Phase-3/3b ranking is now computed by the extractor (LLM arithmetic/sorting is a known
error class — the 06-22 run had to hand-write an ad-hoc script for this). The SKILL consumes
these lists as-is; qualifiers beyond the cap are listed in `overCap` (never silently dropped).

```jsonc
"deepDiveCandidates": {
  "selectionRule": "toolUse>=15 OR userMsgs>=6; rank toolUse desc, transcriptBytes desc, sessionId; top 8",
  "selected": [ { "sessionId": "…", "transcriptPath": "<ABSOLUTE>", "toolUse": 88, "userMsgs": 9, "transcriptBytes": 120034 } ],
  "overCap":  [ { "sessionId": "…", "toolUse": 21 } ]
},
"subAgentDeepDiveCandidates": {
  "selectionRule": "all emitted high-signal sub-agents; rank errors outside environment desc, errorCount desc, bytes desc, file; top 6; at most 4 per parent session while others remain",
  // The rank reads a sub-agent's errors outside `environment` first (counted from its
  // `highSignal[].errorsByCategory`; they have no field here), so one the harness stopped or
  // refused, however often, follows one with an error of its own. `errorCount` counts every class.
  "selected": [ { "parentSessionId": "…", "file": "agent-x.md", "transcriptPath": "<ABSOLUTE>", "errorCount": 3, "bytes": 9001, "emittedBytes": 4200 } ],
  // `bytes` = RAW source transcript size (and the rank key). `emittedBytes` (v4, additive) = the
  // redacted, size-capped digest actually on disk — measured at 1.6–2.6% of raw. Quote
  // emittedBytes, never bytes, when telling an analyst how much file to expect: under the old
  // bare-`bytes` header 4 of 6 analysts in the 2026-08-01 retro planned reads for a 400–700 KB
  // file that was 10–13 KB.
  "overCap":  [ { "parentSessionId": "…", "file": "agent-y.md", "errorCount": 1 } ]
}
```

### `stats`
```jsonc
{
  "totalSessions": 25,
  "dateRange": { "from": "<iso>", "to": "<iso>" },
  "totalUserMessages": 0,
  "totalToolCalls": 0,
  "totalThinkingBlocks": 0,
  "subAgent": { "files": 0, "bytes": 0, "msgs": 0 },   // nested sub-agent transcripts aggregated
  "branchesWorkedOn": ["…"],
  "skillsUsed": ["…"],                                  // v4: union of model-invoked (Skill tool) AND /slash names (every `slashCommands` name, whoever typed it) — same list shape; slash entries may include built-in commands (cross-check against `ls .claude/skills/`)
  "skillInvocationModes": { "session-retrospective": { "user": 2, "model": 0, "harness": 0 }, … },  // v4 — per-skill counts by invocation mode: user = a /command the operator typed, model = the Skill tool; v5 adds harness = a /command the harness typed (see `slashCommands[].by`)
  "skillsBlocked": ["…"],                               // skills invoked via the Skill tool that errored (disable-model-invocation friction)
  "subAgentSkillInvocations": { "task-learnings": { "invoked": 3, "blocked": 0 }, … }, // v6 — the Skill tool inside sub-agent transcripts, per skill; skillsUsed, skillInvocationModes and skillsBlocked stay main-thread
  "allToolsUsed": { "Read": 344, "Edit": 456, … },
  "cutReplies": { "nextToSeconds": 1200, "main": { … }, "subAgents": { … }, "all": { … } }   // v14 — replies cut off while written: how many, and the share next to each cause (see § sessions[].cutReplies)
}
```

### `errorTaxonomy`
Errors are classified **by the ORIGIN tool** of each `tool_result` (paired via
`tool_result.tool_use_id` → `tool_use.id`). Content tools (Read/Grep/Glob/WebFetch/WebSearch/
ToolSearch/NotebookRead) are **never** errors unless the tool set `is_error` — this is why file/grep
content containing the word "Error:" is NOT counted (the false-positive fix).

```jsonc
{
  "byCategory": {
    "path-not-found":  { "count": 9,  "sessions": ["0f65932c", …], "samples": ["[id/Read] File does not exist…"] },
    "edit-stale-read": { "count": 20, "sessions": […], "samples": […] },
    "build-compile":   { "count": 0,  "sessions": [], "samples": [] },
    "test-failure":    { "count": 5,  "sessions": […], "samples": […] },
    "skill-blocked":   { "count": 5,  "sessions": […], "samples": […] },
    "runtime-exit":    { "count": 5,  "sessions": […], "samples": […] },
    "tool-error":      { "count": 5,  "sessions": […], "samples": […] },
    "environment":     { "count": 3,  "sessions": […], "samples": ["[id/Bash] <tool_use_error>Blocked: sleep 30 followed by: …", "[id/api-error] You've hit your 5-hour limit…"] },   // v5
    "other":           { "count": 0,  "sessions": [], "samples": [] }
  },
  "userRejected": { "count": 1, "sessions": ["0f65932c"], "samples": ["[id/Bash] The user doesn't want to proceed…"] },
  "hookDenials":  { "count": 2, "sessions": ["0f65932c"], "samples": ["[id/Bash] PreToolUse:Bash hook error: …"] },   // v4 (additive)
  "environmentShapes": { "sleep-denial": 2, "usage-limit": 1, "cd-denial": 0, … }   // v5 — the environment count by shape, main thread; every shape listed
}
```
- **`userRejected` is a SEPARATE bucket** — permission denials are *friction*, not agent mistakes.
  A result lands here only when it is an error whose text STARTS with the harness's own denial
  sentence (`USER_REJECTED_SENTENCE`: "The user doesn't want to proceed with this tool use."; a
  trailing note or the user's own feedback after it is fine). A phrase found ANYWHERE in the text
  does not count, nor does a question dialog the person closed (`dialog-closed` under `environment`,
  since v17): ripgrep's own usage errors ("ripgrep rejected the pattern, glob, or file type")
  and any error that merely quotes a denial phrase are ordinary `tool-error` / shell results.
  `count` is the TRUE number of hits (each session's own number is `sessions[].userRejected`);
  `samples` stay capped at 3 per session, so their length is not the count. **A report that
  compares with one built by an older extractor must say so:** the older run filed those usage
  errors here, so this bucket reads lower and `tool-error` higher, and a sub-agent whose only
  error was one is now error-bearing, which can change which sub-agent digests are emitted.
- **`hookDenials` is a count BESIDE the categories, not a category.** It is the number of error
  results whose text STARTS with the harness's hook prefix (`PreToolUse:<Tool> hook error: `),
  counted over the whole main-thread transcript while it is walked — not over the capped digest, so
  a denial after the cut is counted. `count` is the TRUE number (each session's own number is
  `sessions[].hookDenials`); `samples` stay capped at 3 per session. The result keeps the category
  it always had (`runtime-exit` for a shell tool, `tool-error` for most others): nothing in
  `byCategory` moved, so a hook-heavy window still inflates those buckets, and this count is how to
  take it back out. Output that quotes the prefix mid-text, a non-error result that starts with it,
  and a hook that did not answer in time are not denials. **Known loss:** a hook that denies by
  JSON has come back in two forms: behind the same prefix (every denial in a consumer project's
  store, 2026-11, whose hooks deny by JSON) and as its own reason alone (the store this count was
  first built on). Nothing else in the bare form's record names a hook (the harness's
  `toolDenialKind` stamp is shared with don't-ask mode, built-in safety checks and protected
  paths), so that form is NOT counted and the count is a floor. The kit's own shell-prefix gate is
  read under `environment` in both forms, and in the prefixed one it is counted here as well.
  Sub-agent denials are counted the same way, in `sessions[].subAgents.hookDenials` and
  `subAgentErrorTaxonomy.hookDenials` (v6), and keep their ordinary category there too.
- Category definitions:
  | Category | Meaning |
  |---|---|
  | `path-not-found` | Read/Edit/Write on a missing file (`does not exist` / `no such file`) |
  | `edit-stale-read` | Edit/Write rejected: file modified since read / not read yet |
  | `build-compile` | Shell non-zero exit with a lint, type-check or compile signature: ruff, basedpyright, mypy, pyright, `syntaxerror` or `compileerror` (any case); or a .NET build signature (exact case): MSBuild's `Build FAILED.` stamp, or `error MSB` or `error CS` plus four digits |
  | `test-failure` | Shell non-zero exit with a pytest/`test session starts`/`assertionerror`/`failed` signature (any case; the word `failed` alone is enough, so a .NET test summary's `Failed!` lands here) |
  | `skill-blocked` | Skill tool result errored (e.g. `disable-model-invocation`) |
  | `runtime-exit` | Shell non-zero exit, other |
  | `tool-error` | Any other non-shell tool with `is_error` — the non-shell catch-all |
  | `environment` | v5. Refused or stopped by the harness or a hook: give the rule a home, not an agent-quality count. An `is_error` result that OPENS (after leading whitespace and the harness's `<tool_use_error>` tag) with one of these shapes: `sleep-denial`, the harness's refusal of a long sleep, put in front of a command (`Blocked: sleep N followed by`, or `Blocked: Start-Sleep N followed by` in PowerShell) or with nothing after it (`Blocked: standalone sleep N.`, or `Blocked: standalone Start-Sleep N.`), one shape because it is one guard with one remedy (shell tools only); `usage-limit`, the harness's limit sentence (`You've hit your … limit`; any tool); and one for each refusal of the kit's shell-prefix gate, known by the opening of its text (`GATE_DENIAL_ANCHORS`, which a test holds equal to the hook's texts; shell tools only), at the opening or right after the harness's hook-error prefix (`PreToolUse:<Tool> hook error: `): `cd-denial` (a move of the working directory) and, since v16, `shadow-denial` (`cd` redefined), `assign-denial` (a leading variable assignment), `modifier-denial` (`$name:path` in zsh), `status-denial` (`$?` after a pipe) and `pipestatus-denial` (`PIPESTATUS` in zsh), and, where the project switched on the option that refuses it, `login-denial` (a stored sign-in read), `inline-denial` (a script as an argument or a heredoc), `unfed-denial` (`python -` with nothing to read, by the same option), `piped-denial` (a listed check piped into a filter) and `skip-denial` (a commit or a push that skips a git hook). Also a usage-limit stop: the assistant record the harness marks `isApiErrorMessage` whose text opens with the limit sentence, in the main thread and in sub-agents. Since v17 also what else the host refused or stopped, each by the opening of its text: `permission-denial`, by auto mode's classifier or the built-in safety check, with the rule it names behind it (`permission-denial (<rule>)`; any tool); `search-timeout` (Grep, Glob); `report-file-refusal`, a helper's report file (Write, Edit); `helper-ended`, a helper that ended on an API error without its return, whether the host marked the result as an error or not (Agent, Task); `dialog-closed`, a question dialog the person closed (AskUserQuestion); `message-first`, a call held back because a message for the agent had come in (any tool); and `no-verdict`, a call that did not run because auto mode's check ended without an answer, which is no denial (any tool). Counted by shape in `environmentShapes` |
  | `other` | Reserved/forward-compat bucket — always emitted, currently always 0; `classify_error()` never returns it (catch-alls are `tool-error` for non-shell, `runtime-exit` for shell) |

  Shell errors are tested `build-compile` **before** `test-failure` (a result matching both
  signatures classifies as `build-compile`). Every error result is tested for the `environment`
  shapes before any of these (only the user-rejected sentence comes first), so a refused sleep put
  in front of a test run is `environment`, not `test-failure`. The same words anywhere but the
  opening of an error record (quoted in a failed command, a log or a workflow's failure list) are
  no shape, and a result that is not an error is data. A failed shell call opens with
  `Exit code N` whoever failed, so that opening names no shape and keeps its behavioural class. No
  other hook's wording is encoded (the kit is public): a project's own hook stays in its
  behavioural class.

  **A usage limit counts once for each reset (v17).** One thread's stops with the same limit sentence
  are one event while they lie less than 12 hours apart, or 6 days for a weekly limit
  (`limit_resets`). A session's sub-agents together count a reset once, though each stopped one still
  has its stop in its own `errorsByCategory`, and so do the two taxonomies over all sessions: their
  `usage-limit` can be lower than the sum over `sessions[]`. A task digest adds its sessions up.

  **Not counted:** a denial by a deny rule of the settings (no such text was in the store the shapes were
  read from), and a helper that ran in the background and ended without its return, which the host
  reports in a notification and not in a result.

  A shell result is a non-zero exit when the harness marked it `is_error` or when `Exit code N`
  (N not 0) opens it, after leading whitespace; the same words further in (a search of a test
  file, a digest's error line) are output, and an unmarked result is then data. Before the Core
  build of 2026-12-16 they counted anywhere, so the shell categories, the totals and
  `agentsWithErrors` of an older run read higher and are not comparable with a later one. A failure
  whose status the command prints itself (`; echo "exit code: $?"`) is in no category, because the
  harness calls that call a success: a report that needs such failures counts the commands that
  print `$?` and says so beside the error rows.

### `subAgentErrorTaxonomy`
Same shape and ORIGIN-tool classifier as `errorTaxonomy`, but computed over **sub-agent** transcripts
(`<id>/subagents/**/agent-*.jsonl` nested under each session, including workflow agents). A workflow
run's `journal.jsonl` is its event log, not a transcript, and is not counted (an older extractor
counted it, so its sub-agent counts read one higher per workflow run). Sub-agent errors were invisible
before v3.

```jsonc
{
  "byCategory": {
    "path-not-found":  { "count": 4, "sessions": ["fffa4e1b", …], "samples": ["[id/sub] Read: File does not exist…"] },
    "edit-stale-read": { "count": 2, "sessions": […], "samples": […] },
    // … all ERROR_CATEGORIES, same as errorTaxonomy
  },
  "totalAgents": 246,         // total sub-agents seen across all sessions
  "agentsWithErrors": 12,     // sub-agents with >=1 classified error
  "transcriptsEmitted": 31,   // redacted sub-agent transcripts written under sessions/sub/
  "hookDenials": 9,           // v6 — sub-agent results a PreToolUse hook blocked (see errorTaxonomy.hookDenials), counted beside byCategory, which still holds them; NOT capped
  "environmentShapes": { "sleep-denial": 4, "usage-limit": 6, "cd-denial": 0, … }   // v5 — the sub-agents' environment count by shape; every shape listed
}
```
Samples carry an `[id/sub]` provenance tag so a sub-agent finding traces to its parent session. A
usage-limit stop's sample names `api-error` where a tool result's names its tool, in both
taxonomies.

### `sessions[]` (one object per session, sorted by start time)
```jsonc
{
  "sessionId": "<uuid>",
  "title": "…",                  // from ai-title, redacted
  "gitBranch": "…",
  "startTime": "<iso>", "endTime": "<iso>",
  "counts": { "userMsgs": 0, "assistantMsgs": 0, "toolUse": 0, "toolResult": 0, "thinking": 0 },
  "transcriptBytes": 0,          // size of sessions/<id>.md (use for "substantial session" ranking)
  "transcriptOmittedBytes": 0,   // v8: bytes the 120 KB cap left out of that digest (0 = all of it)
  "toolsUsed": { "Read": 12, … },
  "errorsByCategory": { "edit-stale-read": 3, … },   // per-session error counts
  "userRejected": 0,             // v4 (additive) — per-session count of user-rejected results (see `errorTaxonomy`); kept out of errorsByCategory and NOT capped like the samples
  "hookDenials": 0,              // v4 (additive) — per-session count of results a PreToolUse hook blocked (see `errorTaxonomy`); main thread, over the whole transcript, NOT capped; the result still counts in errorsByCategory
  "environmentShapes": { "sleep-denial": 2 },   // v5 — this session's errorsByCategory.environment split by shape, main thread; a shape never seen is left out
  "knowledgeUse": { "homeReads": { "main": { … }, "subAgents": { … } }, "ruleActions": { "main": { … }, "subAgents": { … } } },   // v7 — home reads by kind (v15: and the skills whose SKILL.md was read), and since v9 the rule actions, main thread and sub-agents apart, beside the classes (see § sessions[].knowledgeUse)
  "kitUsage": { "registry": "read", "tools": { "main": { … }, "agent": { … }, "workflow": { … } }, … },   // v10 — kit and tool use by registry id and thread, with what could not be counted; v11 adds the tokens of each response and the plugin version of each skill load (see § sessions[].kitUsage)
  "cutReplies": { "main": { "cuts": 1, "sleeps": 0, "replies": [ { … } ] }, "subAgents": { … } },   // v14 — replies cut off while written, main thread and sub-agents apart (see § sessions[].cutReplies)
  "behavior": {
    "reReads": [ { "file": "~/…/learnings.md", "count": 7 } ],   // file read >=3x
    "repeatedCommands": [ { "cmd": "git diff --staged", "count": 2 } ],   // identical cmd >=2x
    "buildTestLoops": [ … ],     // subset of repeatedCommands matching test/build (see below)
    "staleReadEdits": 3          // == errorsByCategory["edit-stale-read"]
  },
  "skillInvocations": [ { "skill": "plan-critic", "blocked": true }, … ],
  "askUserQuestions": [ "Which approach do you prefer?", … ],   // for repetitive-question clustering
  "subAgents": {
    "count": 4, "bytes": 12345, "msgs": 120,
    "agents": [ { "type": "Explore", "goal": "find files" } ],          // metadata list, capped at 30
    "skillInvocations": [ { "skill": "task-learnings", "blocked": false } ], // v6 — Skill-tool loads inside this session's sub-agents, the main-thread list's shape; NOT capped
    "errorsByCategory": { "path-not-found": 2 },                        // sub-agent errors, this session
    "agentsWithErrors": 1,
    "errorSamples": { "path-not-found": ["[id/sub] Read: File does not exist…"] },
    "transcriptsEmitted": 3,                                            // # redacted sub-agent .md written
    "hookDenials": 1,                                                   // v6 — this session's sub-agent results a PreToolUse hook blocked, beside errorsByCategory, which still counts them; NOT capped
    "errorAgentsNotEmitted": 0,                                         // v4 — error-bearing agents beyond the emission cap (taxonomy-only; NOT derivable from agentsWithErrors − transcriptsEmitted, since emitted includes top-by-bytes non-error agents)
    "environmentShapes": { "usage-limit": 1 },                          // v5 — the sub-agents' errorsByCategory.environment split by shape; a shape never seen is left out
    "workflowAgents": 1,                                                // v5 — of `count`, the helpers a Workflow run started (under subagents/workflows/); the rest are native
    "highSignal": [ { "file": "agent-x.md", "type": "general-purpose", "goal": "…", "bytes": 9001, "emittedBytes": 4200, "msgs": 40, "errorsByCategory": {…}, "transcriptPath": "<ABSOLUTE path to sessions/sub/<id>/agent-x.md>" } ]  // bytes = raw source; emittedBytes (v4) = the digest on disk
  },
  "transcriptPath": "<ABSOLUTE path to sessions/<id>.md>",   // functional; pass to deep-dive sub-agents (null only for 0-user sessions, which are filtered out before selection; task mode keeps a listed one, see § Session scoping)
  "backtrackingMarkers": 7,      // thinking "wait/actually/reconsider" count — TARGETING HEURISTIC ONLY, never a finding
  "slashCommands": [ { "command": "session-retrospective", "args": "--since 2026-06-01", "by": "operator" } ],  // v4 — /skill invocations (<command-name> pseudo-user messages; redacted, capped at 40; not counted as userMsgs); v5 `by` = who typed it, see below
  "models": { "claude-fable-5": 42 },  // v4 — assistant model id -> message count (segment findings by model)
  "compactions": 1               // v4 — context-compaction boundaries ({"type":"system","subtype":"compact_boundary"}) — a friction signal
}
```

`slashCommands[].by` (v5) is `operator` or `harness`, decided by the record's stamps exactly as an
operator turn is (one rule, which `operator_turn_text` reads too): `operator` for an `origin` stamp
of kind `human`, or for no `origin` stamp and none of the machine markers (`isMeta`,
`isCompactSummary`, a `turnOrigin` of a program or the harness); otherwise `harness`.
`stats.skillInvocationModes` counts the two apart, as `user` and `harness`.

`behavior.buildTestLoops` is the part of `repeatedCommands` (identical text, at least twice) that
`TEST_BUILD_RE` matches anywhere in the first 120 characters of the command, in any case: the tools
the pattern already listed (`pytest`, `ruff`, `uv run` and the rest of its alternatives) and these
.NET commands, which are the list the pattern's .NET half is built from: `dotnet build`,
`dotnet test`, `dotnet restore`, `dotnet publish`, `dotnet msbuild`, `msbuild`, `nuget restore`,
`dotnet format`. A .NET command counts as typed: the program may carry `.exe`, its words are apart
by blanks on one line, and it stands alone as a command word (no name, dot or hyphen fused to it,
no slash or backslash after it), so `msbuild.log`, `run-msbuild`, `tools/msbuild/bin` and
`dotnet build-server` do not count, and neither do `dotnet run`, `dotnet new` or `dotnet --info`.
A kit script started as the kit prints it, `uv tool run … python …`, matches none of them, so a
repeated kit script is no build or test loop; in the old printed form, which began with
`uv run --no-project`, the `uv run` alternative counted it as one.
When the pattern changes, change this paragraph with it; a test holds the two together.

**Compare like with like before reading a with-and-without contrast as an effect:** sessions that
used a skill, set against sessions that did not, can also differ in model (`models`), size
(`counts`, `transcriptBytes`) and kind of work (`toolsUsed`), so match the two groups on those
fields first.

### `sessions[].cutReplies` (v14)

The replies that were cut off while they were written, by the harness's own record of each: per
session, the main thread and the sub-agents apart, and as totals in `stats.cutReplies`. It is
report-only: no error class, other count, exit code or digest changes with it, and no text of a
reply or of a person is in it.

```jsonc
"cutReplies": {                    // in sessions[]
  "main": {
    "cuts": 1,                     // replies cut off on this thread
    "sleeps": 1,                   // records that say the computer went to sleep during a reply
    "replies": [                   // one per cut, in transcript order, NOT capped
      {
        "time": "<iso>",           // of the cut record; null when it holds none that can be read
        "model": "claude-a-1",     // of the last reply before the cut, which can be an EARLIER one (below); null = no such reply, or it names none
        "kept": { "thinking": 120, "text": 22, "toolCall": 604 },   // characters the transcript KEPT, by kind; {} = nothing readable
        "nearestCause": { "kind": "sleep", "seconds": -930 }   // however far; below 0 = before the cut; null = the thread holds none, or `time` is null
      }
    ]
  },
  "subAgents": { … }               // the same keys, over every sub-agent of the session together
}

"cutReplies": {                    // in stats
  "nextToSeconds": 1200,           // the largest distance that counts as next to a cause
  "main": {
    "cuts": 40, "sleeps": 12,
    "keptNothing": 31,             // cuts whose `kept` is {}: the least number of replies of which nothing was kept (below)
    "nextTo": { "usage-limit": 3, "sleep": 5, "access-error": 0, "none": 32, "noTime": 0 },   // each cut in one group
    "shares": { "usage-limit": 0.075, "sleep": 0.125, "access-error": 0.0, "none": 0.8, "noTime": 0.0 }   // of `cuts`; null with no cut
  },
  "subAgents": { … }, "all": { … }   // the same keys; `all` is the two together
}
```

**What counts.** A cut is a `user` record with `isMeta` true whose text starts with `Your response
above was cut off mid-stream`, in either of the two wordings the harness goes on with. A sleep is an
`assistant` record with `isApiErrorMessage` true whose text holds `Your computer went to sleep`. The
same words in a tool result, a notification, a request blob, a message or the agent's prose count as
neither. A record a fork copied counts where every other count puts it (**Forked sessions**, below);
one left out there can still be the reply or the cause beside a cut of the fork's own.

**`kept` is not the reply's size.** It is what the transcript holds of the cut reply, summed over
all records with the reply's message id: the characters of its thinking, of its text and of its tool
calls' input as JSON. The length of the lost reply is not in the transcript. Claude Code often keeps
a thinking block signed and without its text; a reply of which only that is left is `{}` and counts in
`keptNothing`, never as a size of 0. The reply is the last assistant record before the cut on the same
thread that a model wrote: the harness's own, API errors and every other record whose model is
`<synthetic>`, are passed over. When the harness cuts again before a new reply has a record, the
second cut has none: `model` is `null` and `kept` is `{}`.

**`model` and `kept` can be those of an earlier, finished reply.** When the transcript kept no record
at all of the reply that was cut, the last one before the cut is a whole reply: the answer before the
person's next prompt, or the tool call whose result came back. The cut then gets that reply's model and
characters, and counts in `keptNothing` only when that one kept nothing either. Nothing in the file tells such a cut from the others,
and how often it happens is not measured. So never report `kept` as what was saved of a lost reply
without that reservation, and read `keptNothing` as the least number, not the exact one.

**A cause next to a cut is a neighbour, not a proof.** `nearestCause` is the nearest in time of three
kinds of record on the same thread, before or after the cut: `usage-limit` (the stop that the
`environment` category counts), `sleep`, and `access-error` (an API error whose code says the
sign-in, organisation, account or cloud credential was refused, or whose text refuses to go on under
the current sign-in). `nextTo` counts a cut under it only within `nextToSeconds`, which is
`CUT_CAUSE_NEAR_S`, a starting value and not calibrated: the cut record is written minutes after the
reply's last record (up to 20 in one transcript store, mostly 15 to 18), so a close limit would miss
what ended the reply. To try another distance, count again from `seconds`. `none` means none of these
three is that near: a lost connection, a timeout or another API error is not looked at. `noTime` are
the cuts whose `time` is `null`: they have no distance to anything, so `nearestCause` is `null` too,
even when the thread holds a cause. A cause without a time is left out.

### `sessions[].knowledgeUse` (v7; `ruleActions` v9)

Whether the knowledge the kit records gets used: per session, the reads of the kit's **homes** (a
module README, a skill file, a rule file) and, since v9, the shell commands a project's own rules
forbid, on the main thread and in the sub-agents apart, the home reads beside the tool calls they
were counted over. It is report-only: the counts sit beside the classes, never in them, so no
error class, exit code or digest gate moves.

```jsonc
"knowledgeUse": {
  "homeReads": {
    "main": {
      "status": "counted",         // or "not-counted", with the reason
      "reason": null,              // "no project root", or "could not be counted (<the error's name>)"
      "root": "~/…/project",       // the first cwd the main transcript records, or the run's project below it (v15), redacted
      "toolCalls": 120,            // every tool call of the thread: what the counts were counted over
      "readme": 3, "skill": 2, "rule": 0,   // Read calls of a home, by kind
      "outsideRoot": 4,            // Read calls of a file of a home's shape outside the root
      "shellReads": { "readme": 1, "skill": 0, "rule": 0 },   // shell reads of a home, by kind
      "skillFiles": { "plan-critic": 2 },  // v15: reads of each skill's SKILL.md by the skill's name, wherever the file lies
      "flowDocs": { "reads": 2, "checks": 9 }   // v17: reads of a page under docs/flows/ beside runs of its check
    },
    "subAgents": { … }             // the same keys, over every sub-agent of the session together
  },
  "ruleActions": {                 // v9
    "main": {
      "status": "counted",         // or "not-configured" / "not-counted", with the reason
      "reason": null,
      "file": "~/…/project/.ai/rule-actions.json",   // the file the run read, redacted
      "rules": [ { "id": "no-force-push", "source": "CONTRIBUTING.md, …", "rootOnly": true, "status": "counted", "reason": null } ],
      "counts": { "no-force-push": 1 },      // per counted rule: the shell commands it counted
      "unlocated": { "no-force-push": 0 },   // per counted rootOnly rule: commands with no known place
      "samples": { "no-force-push": ["git push --force origin main"] }   // up to 2 per rule, redacted
    },
    "subAgents": { … }             // the same keys, over every sub-agent of the session together
  }
}
```

**A count only under `counted`.** Home reads are `not-counted` when the main transcript records no
`cwd` (reason `no project root`), or when counting them raised (reason `could not be counted`, with
the error's name); the session stays in the run and the exit code does not change. `root`,
`readme`, `skill`, `rule`, `outsideRoot`, `shellReads`, `skillFiles` and `flowDocs` are then `null`, and
`toolCalls` keeps its number, because counting tool calls needs no root. Write the reason, never a 0.
Both threads carry the same status: the sub-agents are measured against the main thread's root.

Rule actions are `not-configured` when the kit project of the run's working directory holds no
`.ai/rule-actions.json`, and `not-counted` when the file cannot be read, is not UTF-8 JSON or is not
in the format below, each with a reason of its own, or when counting them raised (`could not be
counted`, with the error's name); `counts`, `unlocated` and `samples` are then empty, and the home
reads stand. A rule whose `match` or `unless` does not compile (`re.error`, or `ValueError` for
flags that cannot go together) is `not-counted` in `rules`, with its reason, and has no key in
`counts`; the others are counted. Both threads carry the same status: they read one file.

**Home reads.** The project root is the first `cwd` the main transcript records; a later `cwd`, on
either thread, does not move it. Since v15 the project of the run is the root instead when it lies
below that folder: in a session started in a folder that holds several projects, the reads of the
project the run is for count, and those of the others are `outsideRoot`. A session that started
anywhere else keeps its own folder, as does every session of a run whose kit project cannot be
measured. `root` says which folder it was.

The project of the run is its kit project (`kit project: <path>` on stderr, else the run's working
directory). Since v16 it is the repository the run was started in when the kit project lies beside
that one, as the specs repository of a service does, and a linked worktree inside its checkout
counts as the checkout, but not for a run started in a submodule of that worktree. A worktree
anywhere else, and a worktree's copy of a project that is one folder of its repository, is the root
itself when the session started above it; else the same folder of the main checkout is. Where the
kit project is the team folder above the service, such a worktree is not the root. Only one folder
is the root, so reads in the other are `outsideRoot`.

- `readme`: a `Read` of a `README.md` inside the root, other than the root's own.
- `skill`: a `Read` of a `SKILL.md`, or of a file under `skills/<name>/references/`, inside the root
  or under the plugin cache (`~/.claude/plugins`). Where `CLAUDE_CONFIG_DIR` is set, Claude Code
  keeps its plugins in that folder ([variables](https://code.claude.com/docs/en/env-vars)), and the
  count does not look there: a skill read from them counts as `outsideRoot`, and a shell read of
  one is not counted, so a 0 here is then no sign that no skill was read. `skillFiles` counts both
  reads of a `SKILL.md`.
- `rule`: a `Read` of a file under `.claude/rules/` inside the root.
- `outsideRoot`: a `Read` of a file of one of those shapes anywhere else, such as another clone's
  README or a skill in another home's plugin cache. It is never a home read.
- `shellReads`: a `Bash` or `PowerShell` read of a home, by the same kinds and places as a `Read`,
  a skill file in the plugin cache included; a read outside the root and the cache is not counted.
  A read is a read verb of the command's shell (`cat`, `head`, `tail`, `sed` with `-n`, `less` and
  `more`, and in PowerShell alone `Get-Content`, `gc` and `type`) as the first word of a simple
  command, naming each word after it that is no option and holds no `$`, `%` or backtick. In Bash
  `type` says what a name is and reads no file. In PowerShell a `Get-Content` (`gc`, `cat`, `type`)
  that a pipe feeds with text, a number, a file or folder, a location or nothing reads none of the
  paths it names, and a `more` that a pipe feeds still counts; a `Get-Content` fed the lines of
  another `Get-Content` does read the paths it names, and the count misses it. `grep` and the like
  are no read.
- `skillFiles` (v15): the reads of each skill's `SKILL.md` under the skill's name, which is the name
  of the folder that holds the file, wherever that folder is: a `Read`, a shell read as above, one
  whose path starts with a variable too, and `git show <revision>:<path>`. A name the text does not
  tell (`skills/$s/SKILL.md`), or that is no key (**Keys**, below), counts under `_other`. The counts
  above hold no `git show` and no path with a variable, and they hold a skill's other files, so the
  two do not add up. A skill followed from its file is loaded by no `Skill` call, so neither
  `stats.skillsUsed` nor `kitUsage` names it. **A read is not a use:** a session that reviews or edits
  a skill reads the same file.
- `flowDocs` (v17): `reads`, how often a page under `docs/flows/` of the project was read, by a
  `Read` or a shell read as above; `checks`, how many commands ran `validate_flow_map.py`. Many
  checks beside hardly any reads say that the pages are kept true and used by nobody. A search
  over the folder is no read, and a check that a script or an alias starts is not seen.

**Where a path is.** Every path is placed from its own text, by one rule for the root, a record's
`cwd`, a path read and a move's target: separators are normalised and `.` and `..` resolved, and
every other character stays as written, `$`, `%` and a backtick included, which a folder's name may
hold. (A word of a shell command that holds one is another matter: the shell may put something else
in its place, so the word is not placed, as below.) A
drive-letter path (`C:\…` or `c:/…`), the form Git Bash writes (`/c/…`, which a POSIX path whose
first folder is one letter also takes) or a UNC share (`\\server\share\…`) is a Windows path and
compares without case; any other path compares with case. A relative `Read` path is placed against its
record's `cwd`, else the folder the session started in. The one thing asked of the machine that runs
the extractor is its home directory: `~` and the plugin cache are read from it. One transcript
therefore counts the same on Linux, macOS and Windows under the same home, but for a session whose
root is the run's project (above), and a skill read in the plugin cache of another home (another
user, another machine, a container) counts as `outsideRoot`.

**Shell reads, as the shell reads the command.** Quoted text (`'…'`, `"…"` with the shell's escape
character, Bash's `$'…'`), a `#` comment, and the body of a heredoc or of a PowerShell here-string
are data: a verb or a separator inside them starts no command and moves nothing. A command
substitution (`$(…)`, Bash's backticks) runs even inside double quotes, so a read in it counts. A
relative path names a file where the shell stands when the read runs: the record's `cwd`, then each
move before the read in the same command that still holds there. `cd`, `chdir` and `pushd` (in
PowerShell also `Set-Location`, `sl` and `Push-Location`) move to their target, placed as text
against where they are reached from, also behind a variable assignment that prefixes the move on the same command, and behind Bash's
`builtin` and `command`; `popd` and `Pop-Location` go back to where the last `pushd` or
`Push-Location` started. In Bash a move ends with the subshell or substitution it is in, with the
command of a pipeline of two or more commands it is (a compound command, `{ … }`, `if` or a loop,
is one command of its pipeline; the `|` between the patterns of a `case` is no pipe), and with the
list that `&` sends to the background; PowerShell runs a group and each command of a pipeline where
it is written. A heredoc's body ends at the line that is its mark exactly, after `<<-` has stripped
the line's leading tabs. `git -C` moves no shell. After a move whose target is not plain text (a
variable, a substitution, `cd -`, a bare `cd`) the place is unknown: a relative path read from
there is not counted, an absolute one still is. Each tool call starts at its own record's `cwd`.

Each count is a **floor** of the reads the commands' text shows: a read through another verb, a
wrapper (`sudo`, `xargs`, `command`, an assignment before the verb), a script, a variable in the
path (`$ROOT/…`, `%ROOT%\…`), a redirect (`cat < file`), or a substitution inside arithmetic or
`${…}` is not seen, and a skill outside the root and the plugin cache (`~/.claude/skills/`) counts
as `outsideRoot`.
The text cannot tell what a run did, so a read that an `&&` skipped, or one after a move that
failed, is counted where the text places it.

**Rule actions (v9).** A project lists the actions its rules forbid in `.ai/rule-actions.json`,
read once per run from the **kit project the extractor names** (`kit project: <path>` on stderr;
for a service a team map lists, with no `.ai/` of its own or one of working files only, the
team project), else from the
**working directory of the run**: the project the extractor is started from, whatever folder a
session started in. The kit ships no list: one project's rules read as
every project's would be wrong for the rest, so a project writes its own, for example:

```json
{
  "rules": [
    {
      "id": "no-force-push",
      "source": "CONTRIBUTING.md, Branches: never force-push a shared branch",
      "match": "git(?:\\s+-C\\s+\\S+)*\\s+push(?=\\s).*\\s(?:-f|--force)(?:\\s|$)",
      "rootOnly": true
    }
  ]
}
```

- Each rule has `id` (a non-empty string, used once), `source` (the rule it stands for), `match` (a
  Python `re` pattern) and `rootOnly` (`true` or `false`); `unless` (a pattern) is optional. A file
  that breaks this is not counted as a whole, with the rule and key named.
- A rule applies to `Bash` and `PowerShell` calls only, and reads each **simple command** of a call
  as the shell reads it (the parser of the shell reads above): its words, quotes removed, each word
  cut at 2,000 characters, joined by single spaces. The body of a heredoc or of a PowerShell
  here-string, a `#` comment and the words after a redirect are not in it. `match` must match from
  the first word (`re.match`), so a quoted argument (an `echo`'s, a `grep`'s, a commit message)
  never starts a match, though a quoted verb (`"git" commit`) does, and a wrapper or an assignment
  before the verb (`timeout 60` before `git …`, `X=1` before `uv run …`) is the pattern's to allow.
  `unless` is searched in the same simple command, every word of it, and in no other: a `--` in a
  `git add` before a commit does not exempt the commit, and neither does an `export` earlier in the
  call; and a quoted word that holds ` -- ` (a commit message) exempts a commit, an undercount. A
  call counts at most once per rule, however many of its simple commands match.
- The 2,000-character cut bounds the length a pattern reads, not the time it takes: a pattern with
  nested quantifiers (`(a+)+`) can still stall a run, so keep patterns linear.
- A `rootOnly` rule counts a command only where it runs inside the folder that holds the rule file
  (that kit project, else the run's working directory), not the session's root: the record's `cwd`, then each move before
  the command that still holds there, followed as for the shell reads above, and for a git command
  its own `-C` options before the subcommand, each placed against the one before. A move into that
  folder or within it keeps the command there; a command placed elsewhere counts nowhere. One
  whose place is not known (no `cwd`, a move or `-C` to a target that is not plain text, or a
  `popd` or `Pop-Location` with nothing to go back to) is tallied in `unlocated`, beside the
  count and never in it.
- `samples` keep up to two matched simple commands per rule and thread, cut at 200 characters, to
  audit what a pattern matched. A pattern can match a command that is not the action, or miss one
  that is: the words after a redirect are dropped, so a `--` written after one is not seen, and a
  command run through a script or an alias is not seen at all. Read the samples.

The root and the names in `skillFiles` are what `homeReads` takes from a transcript. The root passes
`redact()`, and a name that is no key, such as one shaped like a token, counts under `_other`. The
rule file's path, each rule's id, source and reason, and every sample pass `redact()` too, and
`--self-check` scans the aggregate and the digests they reach.

### `sessions[].kitUsage` (v10; token figures and `loadVersions` v11)

How much of the kit and of Claude Code each session used, counted by registry id and by thread, in a
pass of its own that reads the main transcript and every sub-agent and Workflow-agent transcript
once, so no key above moves. A thread is `main` (the session's own transcript), `agent` (Agent-tool
sub-agents) or `workflow` (Workflow agents under `subagents/workflows/`). Only non-zero counters
are written; a reader takes a missing one as 0, except that every token figure of a session with no
`tokens` (its `notCounted.unreadableUsage` too), and every load version of one with no `loadVersions`, reads not
measured, never 0 (**Not measured**, below). The object holds no message text, command argument,
path or user name, but for a word that the pass takes for a program though it is none (**Keys**,
below). A session whose pass failed has no `kitUsage` key, and the run says so on stderr
by the session's first 8 characters and the error's class; every other key stays, and the session
is listed in `unmeasured` as `unreadable`. Only a session listed there may lack the key: the
extractor refuses to write an aggregate with any other.

Since v11 the pass also counts the tokens of each API response, once per response, and the plugin
version each skill load names: the last five rows of the table and the paragraphs from **Tokens**
to **Size limit** below describe them.

| Key | Holds |
|---|---|
| `registry` | `"read"`, or `"not read"` when `manifest.toml` could not be read; then `registryReason` is a fixed phrase and the id-keyed keys are absent (the by-name counts remain, as `skillsByName` and `commandsByName`) |
| `ccVersions` | the sorted distinct `version` strings of the session's records that fit the ledger's version shape (1 to 64 letters, digits and `.+_-`, the first a letter or a digit); each other one is left out and counted under `notCounted.unknownShapes` |
| `tools` | `{ "main": { Tool: n }, "agent": { … }, "workflow": { … } }`: each `tool_use` id once, assistant records only; `main` equals `toolsUsed` except when a `tool_use` id is written more than once (twice in one record, or in two records with two uuids or none), a block has no non-empty string name, a name is no key (below) and counts under `_other`, or a call is in a record a fork copied and the run kept (**Forked sessions**, below) |
| `skills` | `{ "LAK-Snnn": { "loads": { "operator", "harness", "model", "agent", "workflow" }, "spans": [[calls, seconds, errors], …] } }`: one span per load, from the load to the next operator turn (a prompt the operator typed, or an answer; a task notification or a peer's message does not end it), the next load in the same thread, or the end of the file; `seconds` run from the load's own timestamp (with none, from the first stamped record after it) to the latest record in the span. A slash command is a load when the registry maps its name, or unless the next user, assistant or system record begins with a built-in's local output: a built-in that printed local output (`/context`, `/model`) is not one and does not end a span, and a command at the end of the file, or followed by an assistant record or an operator prompt, is a load |
| `exposure` | the sorted `LAK-Snnn` ids the session's `skill_listing` attachments named |
| `commands` | `{ "LAK-Cnnn": use leaf }`: support-CLI runs by subcommand id. The leaf of `lint` also holds `"targets": { target: use leaf }`, the target being the first word after `lint`'s options and the values of those that take one (`learnings`, `changelog`, `hypotheses`, `handoffs` or any other, as typed); a run with no word left, such as `lint --help`, has no target |
| `scripts` | `{ "<skill>/<file>.py": use leaf }`: skill-script runs, an interpreter (`python`, `python3`, `uv run … python`, `uv tool run … python`) or the script itself run on a path `…/skills/<skill>/scripts/<file>.py`, with either separator |
| `programs` | `{ program: use leaf }`: every other command, by the program's name with its path stripped and no argument; a wrapper is not the program (below) |
| `workflows` | `{ kind: { "main", "agent", "workflow" } }`: Workflow runs by kind (below); no run name is kept |
| `unregistered` | `{ "skills": { name: n }, "commands": { name: n } }`: a skill or a support-CLI subcommand the registry does not hold, by its bare name, with its uses over all threads, never dropped; a skill that is not the kit's, such as one Claude Code ships (`workflow-authoring`), is one too; `commands` is there only when one is; a name that is no key (below) counts under `_other` |
| `notCounted` | `unknownShapes`, `unknownTypes` (by record type name, a record with no `type` as `_no_type`, a name that is no key (below) under `_other`), `unreadableLines` (a line that is not JSON, and a JSON value that is not an object, such as `[1]`), `unparsedCommands`, `unmappedNames` (the distinct bare names under `unregistered`, skills and commands together, counted before the key rule, so two names under `_other` are two): what the pass could not count, each with its number |
| `tokens` | `{ thread: { modelKey: { quantity: n } } }`: the session's counted API responses by thread and model key (**Tokens** and **Model key**, below), each quantity being `responses` or one of the seven token buckets, non-zero ones only; a thread with no counted response is left out, so `tokens` is `{}` when the session made none; absent only in an aggregate older than v11 |
| `skills[id].spanTokens`, `skillsByName[name].spanTokens` | `{ quantity: [n, …] }` beside the entry's `spans`: one list per quantity, each as long as `spans` and in its order, each item the figures of the responses counted while that span was open (**Spans and kinds**, below); a quantity that is 0 in every span is left out, and the key is absent when every quantity is 0 in every span |
| `workflows[kind].tokens` | `{ quantity: n }` over the responses of every Workflow agent of every run of the kind, a run that only a resume names included (**Spans and kinds**, below); absent when it holds no non-zero figure, and no kind is added for an empty one; a kind can hold `tokens` and no thread count: a resume of a run the session did not count, or `unnamed` for the agents of a run no Workflow result names |
| `loadVersions` | `{ plugin: { version: loads } }`: the plugin and the plugin version that each skill load's base-directory record names (**Load versions**, below); `{}` when no load named one; absent only in an aggregate older than v11 |
| `notCounted.unreadableUsage` | the assistant records whose usage could not be read (**Unreadable usage**, below); such a record adds no token figure; in a session or record with no `tokens` (older than v11) it reads not measured, never 0 |

A **use leaf** is `{ "main": n, "agent": n, "workflow": n, "errors": n }`, the uses by thread and the
uses whose call's result was marked `is_error`.

**Commands, scripts and programs** come from the Bash calls. PowerShell calls are not read, and
neither is the Windows `py` launcher as an interpreter: a support-CLI run through it counts as the
program `py` (both decided, not defects). Each
call's text is split into its simple commands as a shell reads them: the text of a quote or of a
heredoc body is no command, so `bash -c "…"`, `echo "…"`, `eval`, `xargs` and `sudo` count as
themselves and nothing inside their quoted text counts. Bash's reserved words (`if`, `for`, `do`,
`done`, …), the patterns of a `case` branch, a function definition `name()` and an empty program
word (a lone backslash, `""`) are no command, and neither is a value in an array, such as `(a b)`, in a
glob (`*.(a|b)`) or in `[[ … ]]`; the first command of a function's body, when it
stands on the definition's line, is not read either, as with `function name {`. A command kept in an
array and run from it (`"${M[@]}"`) is not counted. An unquoted
Windows absolute path (a drive-letter path or a `\\host\share\…` path) is read with its separators, which
Bash's escape would otherwise remove: a drive-letter path ending in `python.exe` is a Python interpreter and
`C:\…\mytool.exe` the program `mytool.exe`. A wrapper is stripped to the program
it runs: leading `NAME=value` assignments, `env` with its options and assignments, `time`, `nice`,
`uv run` with its options (and the options of `uv` before `run`), and `uv tool run` with its
options (and those of `uv` before and after `tool`); `uv run -m <module>` and `uv run <file>.py`
run Python, and after `uv tool run` the first word is the program, `python` or a tool such as
`ruff`. A program or a script path written through a variable
(`$PROG`, `$DIR/run.py`) counts by the word as written, never by the value the shell would give
it, even when the same command set the variable first (a known limit, decided, not a defect). A support-CLI run is a Python interpreter (`python`, `python3`, a
version such as `python3.11`, each with or without `.exe`) running the `lemmi_ai_kit` module with
the `-m` option and a subcommand, or the console script `lemmi-ai-kit` followed by a subcommand. A call whose result is an error gives one
error to each use the call made: in `a && b` both get it. A call whose text leaves a quote, a
substitution or subshell (`$(`, a backtick, `(`), or a heredoc body open is not split at all: it
is counted once under `notCounted.unparsedCommands` and nowhere else. Braces are not matched: an
unbalanced `{` group is split and its commands are counted, and a `)` that closes nothing is read
as the end of a `case` pattern, so the commands before it in its pipeline are not counted; neither
counts as an unparsed command.

**Keys.** Every name the pass turns into a key is kept only when it fits the rule of its kind. A
skill's or a support-CLI subcommand's name (`skills`, `skillsByName`, `commandsByName`,
`unregistered`) is 1 to 80 letters, digits and `:_.-`, the first a letter or a digit, so no name
can be or merge with `_other`. A program, a `lint` target, a tool (`tools`), a record type
(`notCounted.unknownTypes`), a script and, since v11, a model key (`tokens`) and a plugin or a
version (`loadVersions`) fit the usage ledger's key pattern (1 to 80 characters,
the first a letter, a digit or one of `_[.:-`), with no blank and, outside a script's key, no
`/` and no `=`. No key holds `..` or a backslash or starts with a drive letter (`C:`). A word that looks like
a credential (a shape the leak gate looks for) or holds an `@`, as an address does, is no key of
any kind and counts under `_other`. So does any name but a skill's or a subcommand's that has KEY,
TOKEN, SECRET, PASSWORD, PWD or CRED in it and a `=` or `:` anywhere behind that: a password can
stand in the first word of a command, as in `my-secret="…" run`. A name with a `=` in it, such as
`--pass="…"`, counts under `_other` too, and a value in an array, such as `args=(--api-key="…")`, is no
command and counts under no name. A password that stands in the first word without such a name and sign in
the same word looks like a program, and is a key as it stands: one alone on a line of its own (`--password`,
then `"…"` on the next line), or one after a blank (`PASSWORD= …`). `--self-check` does not report it, and like every key it goes on into the usage ledger,
into the usage table and, in a team that shares its records, into the team repository. A program's word
is looked at whole, before its path is left out. Any other name is counted under the key `_other` of the same
map, with its uses and errors, added to those of any other name counted there. A `ccVersions`
item outside the ledger's version shape is left out and counted (above). The workflow kinds and the
token quantities are the extractor's own fixed phrases. So every key and item of `kitUsage` fits the
usage ledger's gate, nothing is lost, and the ledger never refuses the session's record for a name
the transcript holds (for its size it can: **Size limit**, below).

**Workflow runs.** Each Workflow call is a run, counted in the thread that made it. Its name is the
result record's `toolUseResult.workflowName`, else the `name` of the `meta` object of the call's
inline `script` (read as text, never run); with neither, the run is `unnamed`. The kind is the first
pattern of `WORKFLOW_KINDS`, a fixed list in the extractor, found in the name in lower case, else
`unclassified`. **The kinds are a heuristic over run names**, not a label the run carries. A resume
(`resumeFromRunId` set) and a `runId` already counted in the session are not counted again.

**Forked sessions.** A fork starts its own transcript with copies of the records of the session it
was forked from, each with a new `uuid` and a `forkedFrom` key that names the source session and
record. The session that made a record counts its response, call or load (in a fork of a fork not
the source, which copied the record too), and a sum over sessions (the usage table's) would count
it twice, so the pass skips every user and assistant record that
carries `forkedFrom` with any value but null: it adds no tool, load, span, command, token figure
or load version, and it neither ends nor times a span. It is skipped whether or not the source's
transcript is still on disk, so a fork's figures never depend on which other transcripts are
left: what the fork copied counts in the record of the session that made it, or nowhere when that
one was never recorded. The main thread of a fork's `kitUsage` therefore holds only what it did
after the fork, and a task closed in a fork shows the skills loaded before the fork only through the record of the
session that loaded them. An attachment is still read, so a copied skill listing still gives the fork its
`exposure`, and each record's `version` still counts in `ccVersions`. The
rule came on 2026-12-16 within schema 11, so an aggregate written earlier counts a fork's copies
in the fork as well. Since schema 12 the session's other keys (`counts`, `toolsUsed`,
`errorsByCategory`, `skillInvocations` and the rest) and its digest leave a copy out when another
session of the run counts that record: the source's transcript is among those the run was given,
also when the window then leaves it out, or another fork of that source, read before, kept its own
copy. Such a fork is dated by its own records, so one whose own work lies outside the window is not
in the run. A copy that no other session of the run counts stays in those keys: a run given the fork
alone, a source whose transcript was deleted, or a task whose hand-offs do not name the source. The
run prints how many copies it left out and how many it kept. A kept copy is as old as the work it
copies, so in a run over a window it can bring in calls made before the window. In a fork of a fork a
copy names one session only: when that one is missing from the run, the copy is kept although an
older session, or a fork of an older session, counts it too.

A copy keeps its source's timestamp, so when you read a fork's file yourself, date it by its first
record without `forkedFrom`. Never follow that field back: in a fork of a fork it names the middle
session, which copied the record too.

A fork's folder also holds copies of its source's sub-agent transcripts. Their records carry no
`forkedFrom`, but each still names the session that made it in its `sessionId` (in a fork of a fork
an older one than the source), where a sub-agent's own record names the session whose folder it is
in. Since schema 13 a record of a sub-agent transcript that names another session is left out under the same two rules: `kitUsage` always skips it when it is a
user or an assistant record (the others are read as above), and `subAgents`, its error taxonomy and
the sub-agents' part of `knowledgeUse` skip it when the run was given the source's transcript or
another fork kept its copy, as above, also where the source's own folder no longer holds that file.
There a sub-agent whose transcript holds such copies and no message of the fork's own is not in the
fork's `count`; one the fork went on with counts in both sessions, in each by the records made there,
and its `bytes` stay those of the whole file. A record with no `sessionId` counts.

**Copies that are still listed.** The interaction digest of a task's sessions lists the operator
turns a fork copied.

**Tokens.** Claude Code writes one API response as several assistant records (a thinking, a text
and a tool-call record, say) that share its `message.id` and repeat its `message.usage`, so a sum
over records counts a response several times. The pass counts each response once per session,
under the thread of the first record of its `message.id` in the pass's reading order (the main
transcript, then each sub-agent, then each Workflow agent); a later record of the same id adds
nothing, so a sub-agent that replays its parent's responses adds nothing. An assistant record with
neither a `message.id` nor a `message.usage` key (a `message` that is not an object has neither)
is no response and adds nothing, and nor does a record a fork copied (**Forked sessions**, above).
A response counts 1 in `responses` and gives seven token buckets that never overlap and add up to
its four API quantities, so a sum over the buckets counts each token once:

- `input`: `input_tokens`;
- `cacheWrite5m` and `cacheWrite1h`: `cache_creation.ephemeral_5m_input_tokens` and
  `cache_creation.ephemeral_1h_input_tokens`;
- `cacheWriteOther`: `cache_creation_input_tokens` less those two, so 0 when the split is complete
  and the whole when `cache_creation` is absent;
- `cacheRead`: `cache_read_input_tokens`;
- `outputThinking`: `output_tokens_details.thinking_tokens`;
- `outputOther`: `output_tokens` less the thinking tokens.

A detail object (`cache_creation`, `output_tokens_details`) or a value in it that is absent or null
reads as absent, so as 0. `iterations` is never read: it repeats the top level. A response whose
four API quantities are all 0 (Claude Code's own `<synthetic>` messages) is not counted, not even
in `responses`.

**Model key.** A response's figures are filed under its model key: `message.model` with each
pricing flag of its `usage` that differs from its default appended after a `:`, in this order:
`speed` (default `standard`), `service_tier` (`standard`) and `inference_geo` (`global`), as in
`claude-opus-5-5:fast`. A flag that is absent, null, empty or not a string reads as its default.
The whole key then takes a program's rule (**Keys**, above), so a key that fits no rule, and a
response with no model name, are counted under `_other` of the thread. A key is never split at its
`:`.

**Unreadable usage.** `notCounted.unreadableUsage` counts each assistant record whose usage cannot
be read; such a record adds no figure anywhere. A record with a `message.id` or a `message.usage`
key is unreadable when it has no non-empty string `message.id`; when its `usage` is not an object;
when one of the four API quantities (`input_tokens`, `cache_creation_input_tokens`,
`cache_read_input_tokens`, `output_tokens`) is missing or is not a count, a count being an integer
from 0 to 10^12 (a boolean is not one); when `cache_creation` or `output_tokens_details` is
neither null nor an object; when a split or thinking value is neither null nor a count; or when a
split part, the split's sum or the thinking count is larger than its whole. Only the first record
of an id is read: a later record of the same id adds nothing, here or to the figures, even when
the first was unreadable. Each record with no usable id is counted.

**Spans and kinds.** A counted response's figures also go to the skill span open in its own
transcript when it is counted, in the `spanTokens` of that load's entry. A response is counted
before its record's tool calls are read, so the response that holds the Skill call opening a span
belongs to the span open before it, if any; a response counted while no span is open goes to no
span, and a sub-agent's span holds only that sub-agent's responses. With the registry read, a load
it does not map has no entry (it is counted under `unregistered`), so neither its span nor its
span's figures are written, though its responses still count in `tokens`. A Workflow agent's run id
is its folder directly under `subagents/workflows/`, and its responses add to the `tokens` of that
run's kind: the kind the run is counted under, or, for a run id that only a resume names, the kind
of the run its `resumeFromRunId` names when the session counted that run, else the kind of the
resume's own name. The agents of a run folder whose id no Workflow result names, and an agent in no
run folder, add to `unnamed`.

**Load versions.** `loadVersions` counts each user record, in any thread, whose text (its string
content, or its first text block that begins so) begins, after leading blanks, with
`Base directory for this skill:`, as the record that follows a skill load does. The rest of that
line is read for a `plugins/cache/<marketplace>/<plugin>/<version>/skills` segment, with either
separator, and the plugin and the version are each kept by a program's rule (**Keys**, above; a
part that fits none is `_other`); nothing else of the path is kept. A skill from outside a plugin
cache, such as a project's own, counts nothing here. The version is the one the plugin's cache
folder names, not the skill's own.

**Not measured.** From v11, `tokens` and `loadVersions` are written for every session the pass
read, `{}` when empty, so `{}` is a measured nothing. An aggregate older than v11 has neither: read
every token figure and load version of its sessions as not measured, never 0. In a session that has
`tokens`, a missing `spanTokens`, a missing kind `tokens` and a missing quantity read 0. The usage
ledger copies these keys into each session record's `counts`, and `unreadableUsage` into its
`notCounted`, and a record reads as its session does: one whose `counts` holds no `tokens` reads
not measured for every token figure and for `unreadableUsage`, and one with no `loadVersions` for every load version,
never 0.

**Size limit.** The usage ledger's gate refuses a record whose `counts` holds more than 20,000
values in all, each key of an object and each item of a list being one value (a span is one).
`spanTokens` adds up to 8 values a span, one per quantity, to the one the span takes in `spans`,
so a session of about 2,200 or more skill spans would have its whole record refused, and no ledger
record of it would be written.

**Registry not read.** `commands`, like `skills`, `exposure` and `unregistered`, is absent; the
support-CLI runs are kept by subcommand name in `commandsByName` (`{ name: use leaf }`), beside
`skillsByName`. `scripts`, `programs`, `workflows`, `tools`, `ccVersions`, `notCounted`, `tokens`
and `loadVersions` are written as with the registry read, and each `skillsByName` entry holds its
`spanTokens` as a `skills` entry does.

## Redaction & privacy

- Every emitted **content** string is redacted: `sk-`/`sk-ant-` keys, JWTs, `Authorization: Bearer`,
  GCP `private_key`/service-account JSON, private keys in PEM blocks, in PGP blocks and in SSH2 and
  PuTTY key files, also where only the first or the last line is there, Google/AWS key prefixes, GitHub tokens
  (`ghp_`/`gho_`/`ghu_`/`ghs_`/`ghr_`/`github_pat_`), GitLab/Slack/npm/Hugging Face/PyPI tokens, generic
  `*(KEY|TOKEN|SECRET|PASSWORD|PWD|CRED)* = value`, long hex/base64, and home-dir paths → `~`.
  So are e-mail addresses → `[REDACTED_EMAIL_<n>]`.
- Such a value is masked in quotes too, as in `password="…"` or JSON's `"password": "…"`. The quote
  after the name and its sign always opens the value, and the next same quote that is not escaped (`\"`,
  `""`) ends it, whatever other signs stand between and whatever quotes stand before the name. In a
  command that stands in single quotes itself, a shell writes a single quote as `'\''` or `'"'"'`: each of
  these opens and ends a value too, as in `ssh h 'mysql --password='\''…'\'''`, and so it does in a command
  inside that command, and in one inside that. After SECRET, PASSWORD, PWD and CRED a value needs 4
  characters; after TOKEN and API_KEY, ACCESS_KEY, AUTH_KEY and PRIVATE_KEY 8, with a digit and a letter;
  after another KEY 16, with a digit, a small and a capital letter. Two things stay, each only as the whole
  value: a placeholder (`<password>`, `${NAME}`, `$NAME` in capitals, `$(command)`, `{{ name }}`, `{name}`,
  `***`, `...`), and after the name `credentials` the words `include`, `same-origin` and `omit`, which a
  browser's `fetch` takes there.
- Not masked, and not reported by `--self-check`: a value in quotes on the line after its name; one with
  something else than `=`, `:`, `:=` or `=>` between (`password: str = "…"`, `get("password", "…")`,
  `process.env.PASSWORD || "…"`, `--password "…"`, `**password**: "…"`, `password=\$'…'` in a command in
  double quotes, and a quote with a backtick before it, as PowerShell writes one inside quotes:
  ``"password=`"…`""``); a number or a list in JSON; a value after another name, such as `pass` or `passwd`; one
  after KEY or TOKEN that is shorter or has no digit; one whose quotes are doubled, as CSV writes them
  (`password=""…""`), or put together from others in another way than above (`password='"'…'"'`,
  `password="\""…"\""`). Of a value over several lines, or whose closing quote is cut off or doubled, what
  follows the first blank after its fourth character stays; of one over several lines all stays when the
  first line has fewer than 4 characters. What a shell joins to a value behind its closing quote stays too
  (`password='…'"'"'…'`), and that is all of a value that begins with a single quote written so. Without
  quotes around it a value ends at its first blank, comma, semicolon or quote, and what follows stays, also
  when the quotes stand around its name too (`"DB_PASSWORD=… …"`); all of it stays behind a name that goes on
  after a hyphen (`--api-key-prod=…`). In two places the script itself has taken the quotes away, so there a
  value in quotes stays from its first blank too: the `samples` of a rule (`ruleActions`), and the line that
  shows the input of a structured-output call.
- Masked though it is no secret: other text of that length after such a name, such as a sentence in
  quotes after `password:`, a word that holds one of the names (`secretary: "…"`), the code between two
  strings when the first ends in such a name (`"?password=" + word + "&next="`), and what follows such a
  string up to a blank (the `&& run` of `echo "Enter password:" && run it`). So are a variable in small
  letters (`"$password"`) and a command up to a quote in it (`"$(read-it "…")"`). A single quote behind a
  backslash, or behind two, ends no value while another single quote follows on the line: from `'…\'` or
  `'…\\'` the mask goes on to that one. With more than 31 backslashes before the quote that opens a value,
  all the rest of the line is masked.
- One address has one number in all files of a run, so two calls about two people stay two. The same
  sessions and dates give the same numbers again; between two other runs a number says nothing. Three
  kinds stay, because a check that stopped at them would stop every run, and they nearly always name who
  works on the project: an address behind a word git writes about a commit (`Author:`, `Commit:`,
  `Co-Authored-By:`, `Signed-off-by:`), the user name of a remote (`https://dana@…`, `git@…`), and a
  mailbox that takes no answer (`noreply@…`). A login at a server (`ssh dana@…`) and a service
  account are masked like a person's address. The addresses stand in `PERSONAL_REDACTIONS`, a list
  apart from `LEAK_PATTERNS`, which the check before a push reads too.
- **A customer's address can stay too, and the gate passes it.** A guest's own `Author: Maria <maria@…>`
  reads like a line of git's, what stands behind `mailto://` or `http://` like a remote's user name, and
  `noreplymaria@…` like a mailbox without an answer. Forms the pattern does not know: the sign written
  as `&#64;` or `\u0040`, a name in quotes (`"dana voss"@…`), a host without a dot (`dana@localhost`).
- **Names, phone numbers, street addresses and all else a text says about a person stay.** The script
  knows shapes, no meaning. Whoever quotes a digest in a file that others get reads the quote for them first.
- **What was extracted is deleted once its last reader is done.** The script clears only what an earlier run
  left in the same output folder; the rest is up to its callers. A retrospective deletes the folder it
  wrote into after its gate ([report-gate.md](report-gate.md)), `task-learnings` its session's folder at
  the end of its Step 0, and the usage sweep each `sessions/` folder at the end of its run. The sweep also
  cuts `aggregate.json`, whose titles, commands, questions and error texts are people's words too, to the
  dates that the usage table reads.
- `transcriptPath` is the one intentionally **unredacted absolute path** (sub-agents need it). It
  lives only in `aggregate.json` under the gitignored temp dir and never enters the report.
- Emitted sub-agent transcripts (`sessions/sub/<id>/*.md`) are redacted by the SAME `redact()` and
  `--self-check` scans them too (it rglobs `sessions/`), so they cannot leak either.
- `--self-check` greps the artifacts for high-confidence secret shapes and for e-mail addresses that
  the redaction would mask; exit code 3 on any hit, and an address is told by its line only. It and
  the redaction also find a key whose `_` is written `\_`, as Markdown can write it. It does not report
  a value that is secret only for the name before it, such as a password.
- `interaction-digest.md` (see § Session scoping) quotes **user messages verbatim** and is therefore
  the highest-risk artifact emitted. It is listed explicitly in `self_check()`, and on a leak the
  digest is **deleted** before exit 3 — a consumed artifact must not remain readable after failing
  the gate. **Any new emitted file must be added to that list**; omission is silent, because the run
  still prints `SELF-CHECK PASSED`.

## Invocation

```bash
# <session-dir> is derived from the working directory, which must be the project root — omit it.
# From anywhere else the run exits 1 and asks for it as the first argument.
# `generatedFor.sessionDir` records which dir was used.
uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/task-learnings/scripts/extract_sessions.py" \
  ".ai/tmp/retro/" [--since YYYY-MM-DD] [--until YYYY-MM-DD] --self-check
```
Pure stdlib (no third-party deps), so it needs no project environment: the printed command does
not sync or rebuild one, which a bare `uv run` may.

`--since`/`--until` filter on date **overlap** (a session straddling a boundary is included), not
strict containment. With neither flag, ALL history is processed (the 14-day default is applied by
the calling skill, not the extractor).

`--digest-cap <KB>` cuts the digests of sessions and sub-agents at that size instead of 120 KB, for a
reader who needs what lies behind the cut. What it adds is masked like the rest. Give the first run's
arguments again and add the option: the folder is written anew, and a quote taken before is still found.

### Session scoping (`--session`, `--sessions-from`, `--digest`) — consumed by `task-learnings`

```bash
uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/task-learnings/scripts/extract_sessions.py" \
  ".ai/tmp/task-learnings/<SESSION-ID>/" --session <SESSION-ID|current> --digest --self-check
```

`--session` restricts the run to ONE transcript and **overrides `--since`/`--until`** (the caller
named the session, so a stale window must not silently drop it and produce an empty digest that
reads as "no signal"). It accepts a full session id, a unique prefix, or `current`. Given twice or
more, or beside `--sessions-from`, it is task mode instead (§ Task mode, below).

**`current` fails closed.** It resolves by newest-mtime, and if any other transcript was written
within `CURRENT_AMBIGUITY_WINDOW_S` (180 s) it exits **4** and lists every candidate with its id,
last-activity, and first user message — rather than guessing. This is not defensive theatre:
verified 2026-08-14, **four** transcripts in this checkout had been written within that window and
newest-mtime pointed at an unrelated session. Callers that know their own id (on Claude Code the
value of `CLAUDE_CODE_SESSION_ID`; where it is empty, the name of their transcript file in the
project folder, the id in a task-output path, or a workflow journal's `sessionId`; never the folder that holds the Claude Code scratchpad, which in one harness was not
the session id) should pass it explicitly and skip the ambiguity entirely.

Every run prints the resolved id plus the session's first user message, so a **wrong pick is
detectable by the caller** instead of silently becoming a finding about work it never did.

`--digest` requires `--session` or `--sessions-from` and writes `interaction-digest.md`: counted
repetition signals (re-reads at or above `--rereads-min`, default `DEFAULT_REREADS_MIN` = 6), agent
error classes with ≥2 occurrences (`environment` only when one of its shapes has ≥2: its shapes are
unrelated rules, so one refused sleep and one usage-limit stop are no pattern; the line then shows
the class's whole count), the sub-agent block (below), and the session's
**operator turns**: what the operator typed, what they typed while the model was working (a `queued_command` attachment record, which no user record
duplicates), and the answers they gave the question tool. ONE function, `operator_turn_text`,
decides which records those are, by structure and not by wording — `origin.kind` human on a user
record, a human `queued_command` prompt, an `AskUserQuestion` result that carries a dict of
answers — and the operator section of a session digest shares it with this list and its header.
Harness noise (skill payloads, task-notifications, command wrappers, hand-backs, and the plain-text
notices that continue a compacted session, nudge a resume, report a classifier stop or open a
workflow-authoring reference) is not an operator turn and is not listed; neither is a slash command
the operator typed, which `sessions[].slashCommands` captures. A record with no `origin` stamp (an
older transcript) falls back to its machine markers and to `HARNESS_USER_PREFIXES`, which is
deliberately separate from `SYSTEM_PREFIXES` because that tuple feeds `counts.userMsgs` and
therefore `deepDiveCandidates` selection for the whole retrospective. `sweep_user_corrections.py`
keeps a mirror list (`SKIP_PREFIX`); a test imports both by path and fails when the two differ.

The digest's header prints `Volume: N operator turns` (the number listed, not capped at the 40
shown) and, on a line of its own, `User-channel records: M`. `M` is `counts.userMsgs`: it counts
injected text as well, so it is not the number of operator turns, and it stays as it is because it
selects the deep-dive sessions.

**The sub-agent block** (`## Sub-agents (>=2 in this session)`, between the error classes and the
operator turns) is what the session's helpers did, native and Workflow alike, read from
`sessions[].subAgents`: how many were walked (`count`, of them `workflowAgents` in Workflow runs),
how many failed (`agentsWithErrors`), `environment` by shape, and each class with ≥2 occurrences
across them (`environment` by the same rule, per shape) with up to two of its redacted samples
(`errorSamples`). Before the block those lessons
reached `aggregate.json` only, which `task-learnings` never reads. The digest's `Gate` reads
`SIGNAL` when a sub-agent class qualifies too.

**The Knowledge use block** (`## Knowledge use`, between the sub-agent block and the operator turns,
v7) prints `sessions[].knowledgeUse`: the project root, then for the main thread and for the
sub-agents the home reads by kind with the tool calls beside them, the reads outside the root, and
the shell reads by kind, and since v15, when there are any, the skills whose `SKILL.md` was read.
Since v9 a line after them names the rule file the run read and its number of rules, and each rule follows with its count on the main thread and in the sub-agents, a
root-only rule's unlocated commands beside it, and up to two redacted samples per thread; a file
that is not configured or not counted prints one line with its reason instead. A status other than
`counted` prints its reason and no number. It never moves the `Gate`.

**Re-asks are deliberately NOT detected.** Corrections have lexical markers that
`sweep_user_corrections.py` can grep; a re-ask is the same request restated in different words and
has none, so a similarity score would false-positive on shared domain vocabulary and miss terse
restatements. The digest emits the sequence and the reader classifies.

**A message that opens with "proceed" is read against the message above it.** Classify that
assistant message first, and do not file the "proceed" as feedback on the agent's claim until you
have. About 90% of such messages, in the one corpus where this was measured, followed a platform stop
or a guard wait (a session or weekly limit, an access or connector notice, a quota-guard pause): the
operator was restarting halted work, which is neither an approval nor a correction, and counting it
as either inflates the feedback tally. Another kind is a bare "proceed" after the agent's own
completion report: it marks a premature completion (a local milestone presented as the end of the
task) and belongs in the findings as such. If the message above is not in the digest, read it in the
transcript before classifying.

Threshold provenance (measured 2026-08-14, 90 sessions / 85 substantial): the extractor never
records a re-read below **3**, so a "≥2 occurrences" filter is vacuous; a count of exactly 3 is the
**mode** (63 of 137, 46%) and is most likely the AGENTS.md-mandated read→edit→re-read cycle, i.e.
compliance rather than thrash. Session yield: 73% @≥3, 54% @≥4, 42% @≥5, **31% @≥6**, 18% @≥8,
8% @≥10. The data localizes the honest cut to **4–8** without picking a value inside it — hence a
parameter, not a constant.

#### Task mode (`--sessions-from`, or `--session` given twice or more)

```bash
uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/task-learnings/scripts/extract_sessions.py" \
  ".ai/tmp/task-learnings/<SESSION-ID>/" --session <SESSION-ID> \
  --sessions-from <HAND-OFF> --digest --self-check
```

A task carried across a hand-off chain is measured as one: every session its hand-offs list, every
helper those sessions started (native and Workflow), and nothing of a task that ran beside it. Two
or more `--session`, or any `--sessions-from <hand-off>`, switch the run to task mode, and both
flags repeat (one `--sessions-from` per note of the task received). One `--session` alone is the
one-session mode above, prefixes and `current` included. The output folder stays the running
session's `.ai/tmp/task-learnings/<SESSION-ID>/`; the digest's header names the task.

- **The evidence set is named, never guessed.** The ids are the `--session` values, then each
  hand-off's `Sessions:` ids, each id once. A hand-off is read as the kit's lint reads it: the
  header block above the first `## ` heading, outside HTML comments and fences, one `Task:` and one
  `Sessions:` line (a line written twice counts as absent), the file read as UTF-8 with a
  byte-order mark dropped. Each id is matched by the exact name of a transcript in the ONE session
  folder of this run (derived, or the first argument): never by prefix, never in another
  project's folder. `--since` and `--until` are ignored, as with one `--session`.
- **Every listed id ends measured or unmeasured, with its reason:** `no transcript in this
  project's session folder`, `transcript unreadable`, or `processing error (<exception type>)`.
  `processing error (OutputPathTooLong)` means a sub-agent digest's path reached Windows' path
  limit, 260 characters, and could not be written (stderr gives its length and folder): run again
  with a shorter output folder. An output folder so long that the session's `sub` folder itself
  cannot be created still reads `processing error (FileNotFoundError)`; the cure is the same.
  An unmeasured id is printed on stderr, listed in the digest and, since v10, in the aggregate's
  `unmeasured` with a fixed reason (§ `unmeasured`), and nothing else is written about it (what a
  failed session left in `sessions/` is removed). A listed session with no operator turn,
  even one with no user message at all, is measured, because its helpers may have done the task's
  work; with no user message its `transcriptPath` is null. A session that ran in another project's
  folder is measured by a run of its own with that folder as the first argument.
- **Exit codes:** `2`, before anything is written: a hand-off that does not exist or cannot be
  read, one with no `Sessions:` line in its header block (an unlabelled, v1 or v2 note) or no id on
  it, `current` (it picks by file time), hand-offs that name different tasks (one run measures one
  task) · `3` the leak gate tripped and the digest was deleted; it wins over `5` · `5` at least one
  listed id is unmeasured, the digest kept · `0` every listed id measured.
- **The task digest** (`interaction-digest.md`): a header naming the task, the listed ids, how many
  were measured and the gate; totals across the measured sessions (operator turns, tool calls,
  compactions, helpers walked native and Workflow and how many failed, each class seen twice or more
  across the task's sessions with its split by session, main threads and helpers counted apart
  and `environment` only when one of its shapes is, and `environment` by shape); the unmeasured
  ids with their reasons; then one section per measured session, oldest first, holding the
  one-session digest's sections, sub-agent and Knowledge use blocks included, each
  listing its own session's count of a class that qualifies across the task. Its rules ask for
  `>=2 occurrences across this task's sessions`, keep `At most 2 entries per task`, and forbid
  writing anything about an unmeasured session.

### v4 run behaviors

- **Date pre-scan:** with `--since`/`--until`, each `.jsonl` gets a cheap first/last-timestamp
  scan (head lines + tail bytes) and clearly out-of-range sessions are skipped BEFORE the full
  parse (the sub-agent walk is the expensive part). Undeterminable dates → full parse; the exact
  overlap filter still applies after parsing. Skips are counted on stderr
  (`Pre-scan skipped N …`) — never silent.
- **Output hygiene:** stale `sessions/**/*.md` transcripts from previous runs are cleared at
  startup **with a stderr notice** (never silently), so Phase-5 grep verification cannot hit
  files from an earlier window.
- **`--check-file <path>`:** standalone leak gate — runs the same `LEAK_PATTERNS`, and the search for
  e-mail addresses, over ONE file (exit 3 on a hit, 0 clean). Used by the SKILL's Phase 6 to gate the draft report; no other
  arguments required in this mode.
- **Replayed events:** a session that was resumed or compacted can write earlier events into its
  transcript a second time (the same top-level `uuid` and message, a re-stamped `slug`). The
  extractor reads each `uuid` once per transcript file, the first occurrence, in the main thread and
  in sub-agent files alike; a line with no usable `uuid` (state lines, older transcripts) is always
  read. `counts`, `behavior` and both digests therefore count each event once, so a window that held
  such a session reads lower than a report built by an older extractor. The number left out is
  printed once on stderr (`Replayed events: skipped N repeated event(s) in M session(s)`), only when
  it is above zero and only for sessions in the aggregate; there is no aggregate key for it.

## Porting the extractor to another repo

- **Porting this script elsewhere** — three facts none of the docs state, each verified from code:
  (a) `from datetime import UTC` pins the extractor to **Python 3.11+**; a consumer repo on 3.10
  fails at import, so any distribution must state the floor from code evidence, not assumption.
  (b) The redaction is by **shape only** (keys/GitHub tokens/JWTs/bearer/PEM/hex/home-paths/e-mail
  addresses): names, phone numbers and free text stay. For transcripts carrying customer or research
  content, re-evaluate that scope and state it honestly rather than claiming "redacted" generically.
  (c) Root detection
  differs per script: this extractor reads the working directory, which must be the project root
  with a session folder of its own under `~/.claude/projects/` (in `projects/` of
  `CLAUDE_CONFIG_DIR` when that is set), while the kit's `lint` command
  looks for `.ai` + `.git` — so an install must create `.ai/` **before** the first lint run, and a
  repo never opened in Claude Code has no such `<encoded>` dir, so the extractor
  refuses it (exit 1) and asks for the session dir.
