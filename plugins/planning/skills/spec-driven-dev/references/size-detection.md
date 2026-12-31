# Task Size Detection — Detailed Reference

## Is it small, and may it start?

Four questions decide it, before the first edit: area, blast radius, uncertainty and risk. They stand
once, on the first page of `post-task-review`, with their outcomes, the plan lines of a Small task,
the go-ahead and the branch; follow them there. Three times yes, or a plan that five lines cannot hold,
makes it no small task, and the score table below then tells Medium from Large.

**One kind of change is at least Medium, whatever the four answers are:** a switched default model or
provider mode. The diff can be one line and look like a value, while everything that takes the
default behaves differently afterwards. A value inside a mode that stays, such as a timeout or a
rate limit, is not of this kind: it goes by the four questions.

## Classification Criteria

The score table of `SKILL.md` is read only after three times yes, when five lines cannot hold the plan, or for the kind above, to tell Medium from Large. Each dimension is scored 0 (small), 1 (medium), or 2 (large). Sum all scores for the final classification.

| Total Score | Size | Workflow |
|-------------|------|----------|
| 0–6 | Medium | Lightweight spec (spec + tasks + test plan) |
| 7+ | Large | Full spec (requirements + design + tasks + verification plan) |

## Concrete Examples

### Small Tasks (by the four questions)

The four questions made these tasks Small; their sums are only shown.

**"Add a new field to an existing feature's response model"**
- Questions: area no, blast radius no, uncertainty no, risk yes (a plain revert leaves the column behind) → Small, wait for a yes
- Features: 1 existing → 0
- DB migration: Simple add column → 1
- New endpoints: 0 → 0
- Cross-feature: None → 0
- Architecture: None → 0
- **Total: 1 → SMALL**

**"Fix logging in a single service"**
- Questions: none is yes → Small, start
- Features: 1 existing → 0
- DB migration: No → 0
- New endpoints: 0 → 0
- Cross-feature: None → 0
- Architecture: None → 0
- **Total: 0 → SMALL**

**"Add a new API endpoint to return stats for an existing feature"**
- Questions: none is yes → Small, start
- Features: 1 existing → 0
- DB migration: No → 0
- New endpoints: 1 → 1
- Cross-feature: None → 0
- Architecture: None → 0
- **Total: 1 → SMALL**

### Medium Tasks (Score 0–6)

**"Switch an AI provider's VAD mode from semantic_vad to server_vad with explicit silence gate"**
- Questions: area, blast radius and uncertainty yes (two features and their shared protocol change) → score table
- Features: 2 existing (both features share the realtime config protocol) → 1
- DB migration: No → 0
- New endpoints: 0 → 0
- Cross-feature: Shared protocol change both features must implement → 1
- Architecture: Minor (provider mode choice + new session parameter) → 1
- **Total: 3 → MEDIUM**
- **Note**: This would be wrongly classified as "configuration change" (exempt) without the
  clarification in SKILL.md. The mode switch changes session behavior fundamentally and
  touches a shared protocol — it IS subject to spec classification.

**"Add SSE support for a background job's progress"**
- Questions: area, blast radius and uncertainty yes (a new component, its consumers, a status store to choose) → score table
- Features: 1 with new components → 1
- DB migration: Maybe (job status tracking) → 1
- New endpoints: 1 SSE endpoint → 1
- Cross-feature: None → 0
- Architecture: Minor (SSE pattern) → 1
- **Total: 4 → MEDIUM**

**"Add usage limits to an existing feature"**
- Questions: all four yes (a new component, the shared core module, the limits to choose, a usage table that a revert leaves behind) → score table
- Features: 1 with new components → 1
- DB migration: Yes (usage tracking table) → 1
- New endpoints: 1 (usage status) → 1
- Cross-feature: Reads from a shared core module → 1
- Architecture: None → 0
- **Total: 4 → MEDIUM**

### Large Tasks (Score 7+)

**"Implement a new voice-based assessment feature"**
- Questions: all four yes → score table
- Features: New feature + integration with an existing feature → 2
- DB migration: New tables → 2
- New endpoints: 4+ (CRUD + WebSocket) → 2
- Cross-feature: Integrates with 3 existing features → 2
- Architecture: Major (voice pipeline) → 2
- **Total: 10 → LARGE**

**"Migrate a core feature from polling to WebSocket"**
- Questions: area, blast radius and uncertainty yes (the core feature and all its consumers change) → score table
- Features: Core feature + all consumers → 2
- DB migration: Session state changes → 1
- New endpoints: WebSocket endpoints → 2
- Cross-feature: All features using the migrated feature → 2
- Architecture: Major paradigm shift → 2
- **Total: 9 → LARGE**

## Three Small Tasks, from the Request to the Closing Lines

The projects are invented. The rule they follow is the first page of `post-task-review`.

### A typo

The person writes: "The start page of our docs says 'recieve'."

> `Tiny: "recieve" is now "receive" in docs/index.md; not committed`

The session searched for "recieve": no program and no test reads it. It changed the word, read the diff and wrote this line: three steps. If the
word stood on a button and a test compared it, in a log line, in a command, or in a text for agents, it would not be tiny.

### A bug fix in product code

The person writes: "When I add the same label twice, the list shows it twice. Fix it, and commit it."

> - **What:** a label that is already in the list is not added again, and the page says "This label is already there".
> - **Files:** `web/src/labels/labels.ts`; its test `web/src/labels/labels.test.ts`; the branch `fix/label-twice`, which is checked out.
> - **Four questions:** no to all. The list page only; its three callers pass each label once; line 40 adds without a look at the list; no kind of risk,
>   and a revert brings all back.
> - **Could break:** two different labels must still both appear.
> - **Check:** a new test adds one label twice. It fails today: the list has 2 entries instead of 1.

Four times "no", so the session shows the lines and starts. If the same fix needed a second or a fifth file, it would be the same. The words of the
message are the session's own; they stand in the lines, and that is no open choice.

**If one of the three callers had to change with it,** question 2 would be a yes. The session has opened that caller and names it in the lines, so it
still starts. If a caller stood in a repository that it cannot open, it would wait.

**If the cause were not shown** ("sometimes the list shows it twice"), question 3 would be a yes: the same lines, and the session waits.

In both examples `AGENTS.md` has a line `Tests in CI: all, by tests …`. After the build the session says which tests ran and answers the six checks. No reader is owed: no more than 100 lines, no file on the list, and nothing the change does is
on it either: labels that are stored already stay as they are. The report:

> **For you:** push it when you want it. Look at the check `tests` before you merge: the whole suite has NOT run yet, it runs there after the push.
>
> `Safe to close: yes - finished, no reader owed by names and size; fix/label-twice has no upstream, not pushed; 0 lesson(s) for label-twice in .ai/learnings.md and .ai/learnings/`
>
> *(Here the plan lines from above, once more.)*
>
> Tests here: the affected area, 23 tests in 4 of 61 test files, 0 failed.
>
> 1. **Who depends on it:** `addLabel` has 3 callers. List page: fine. Edit page: fine. Import: fine, it passes each label once.
> 2. **Match:** the double label and the message are handled. Nothing else changed. Tried an empty label, a wrong one, and one in capitals.
> 3. **Old text:** the help page said "you can add a label again". Now it says "each label appears once".
> 4. **Tests and cases:** `labels.test.ts`: one test added. The case L-4 in `qa/labels.md` expected two entries: changed to one and the message. The plan
>    in `.specs/label-import/`, still open: right. `.specs/first-labels/`, finished in March, says two: left.
> 5. **Not looked at:** the page on a phone. The new message could be cut off there. Opening it on a small screen would settle it. Nobody looked at
>    the message in the running app; the new test reads its words.
> 6. **Lesson:** none.

No case was added, because L-4 describes this behaviour. If none did, one more would stand beside it, by the short form for a test case that the
first page of `post-task-review` links, and that is one step more.

It is committed, because the person asked for it. It is not pushed, because nobody asked for that.

**If the same few lines let a user in without a password,** question 4 would be a yes: the session waits before the edit, and a reader is owed at the
end, although the file name is ordinary and the script prints that none is: what the change does counts more.

### A text change

The person writes: "The setup guide still says `--fast`. The flag is `--quick` now. Please correct it."

> - **What:** the setup guide names the flag `--quick`.
> - **Files:** `docs/setup.md`, and a comment in `scripts/bootstrap.sh` that says `--fast` too; the branch `docs/setup-flags`, which is checked out.
> - **Four questions:** no to all. Only text; the search found no other user of it; the program's help shows `--quick`; no kind of risk, and a revert
>   brings all back.
> - **Could break:** nothing seen.
> - **Check:** a search for `--fast` over the whole repository finds nothing afterwards, and the printed command runs.

It is not tiny: people type the flag. Two files, four times "no": the session starts. At the end no kind of risk and 4 lines: no reader is owed.
Nobody spoke of a commit, so the closing line says no:

> **For you:** it is ready and not committed. Shall I commit it?
>
> `Safe to close: no - 2 uncommitted task path(s): docs/setup.md, scripts/bootstrap.sh; finished, no reader owed by names and size; docs/setup-flags has no upstream, not pushed; 0 lesson(s) for quick-flag-guide in .ai/learnings.md and .ai/learnings/`
>
> *(Here the plan lines from above, once more.)*
>
> Tests here: none, because no test reads the guide or the comment. The check `tests` runs the whole suite in CI after the push.
>
> 1. **Who depends on it:** the search found `--fast` in the guide and in the comment, nowhere else. Both updated.
> 2. **Match:** both places say `--quick`. Ran the command from the guide: it works.
> 3. **Old text:** no hit for `--fast` is left.
> 4. **Tests and cases:** none, because the flag works as before; only the guide was wrong.
> 5. **Not looked at:** the pictures in the guide. They could show the old flag. Opening the two files would settle it.
> 6. **Lesson:** none.

After "yes, commit" the session commits, runs the closing command again and pastes its line, which now says yes. That costs two steps more.

If the file were an instruction that agents follow, such as `AGENTS.md`, or a prompt of the product, a reader would be owed for the
same 2 lines.

## Edge Cases

**"I just want to try something quickly"**
→ User wants to skip spec. Respect the override: classify as Small regardless of heuristic score.

**"This looks small but I'm not sure"**
→ Answer yes to that question. Three times yes makes it no small task; one yes to uncertainty or risk means a plan and a wait for a yes before the first edit.

**"This is a prototype / spike"**
→ Classify as Small. Prototypes are exploratory and shouldn't be constrained by specs. If the prototype succeeds and becomes production work, create a spec then.

## Override Mechanism

The user can override the classification at any time:
- "This is small, skip the spec" → no spec: take the Small path, the first page of `post-task-review`, with its go-ahead rule
- "Make this a full spec" → create the four Large documents (requirements, design, tasks, verification plan) regardless of score
- "Just do a lightweight spec" → create the three Medium documents (spec, tasks, test plan)

Always accept overrides without argument.
