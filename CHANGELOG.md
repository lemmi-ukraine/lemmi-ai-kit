# Changelog

Notable changes to the kit, newest first. Entries are grouped under the date they landed,
strictly reverse-chronological, and each one follows the structured format the
`ai-changelog` skill defines, plus one field this published file adds, `Adopter action`
(entries from 2026-12-16 on):

```markdown
### {TYPE}: {short descriptive title}
- **What:** what changed
- **Why:** what problem it solves, with the measurement behind it where there is one
- **Files:** what was created, modified or deleted
- **Affected workflows:** which skills or workflows this reaches
- **Adopter action:** {none, or the one step an adopter takes, in one line}
```

Types are the `ai-changelog` vocabulary — `SKILL-ADDED`, `SKILL-MODIFIED`, `SKILL-REMOVED`,
`CONV-ADDED`, `CONV-MODIFIED`, `RULE-ADDED`, `RULE-MODIFIED`, `WORKFLOW-MODIFIED`,
`INFRA-ADDED`, `INFRA-MODIFIED`, `CONSOLIDATION`, `EXPERIMENT-REGISTERED` — plus `SECURITY`
and `RELEASE`, which that vocabulary has no equivalent for because it was written for an
internal log rather than a published one. Releases are marked by git tags, named in their
own `RELEASE` entry, rather than by version headings.

**This file starts at the public release, not at the first commit.** Everything before that
was pre-release work on a private repository, and reconstructing it here from 130-odd
commits would produce a list nobody verified — which is the one thing this project's own
rules say not to ship. The git log is the record for that period, and
[`docs/research/`](docs/research/) carries the dated engineering notes behind the decisions.

For what an entry means to an adopter: skills are delivered by the plugin, so a change here
reaches you on the next plugin update (if you pinned a release, when you change the pin), with
nothing to re-sync in your repository. Files the kit *seeds* into your project (`AGENTS.md`,
`.ai/`) are yours once written and are never rewritten except inside `kit-setup`'s own marked
blocks.

---

## 2026-12-30

### INFRA-MODIFIED: the commands that the pages print pass the kit's own shell guard, a project can have three more kinds of call refused, and its computers' traps get a page
- **What:** (1) The shell guard (`gate_shell_prefix`, which does nothing until its switch file says so) has three more options. **All three are off until a project writes their key into `.ai/shell-prefix-hook.json`**, also where the guard itself is on. `deny_stored_login` refuses a command that puts a stored sign-in out: git's question to its helpers, the token of `gh`, a file of logins that is printed, searched or copied, a secret from the keychain of macOS, the keyring of Linux or the vault of Windows. A push, `gh api`, a sign-in, a question whether a login is there and a search for the name of such a file pass. `deny_inline_script` refuses a script for python, node, bash or PowerShell that stands in the command or a heredoc and holds a quote, a backslash or a pattern: it goes into a file. `deny_piped_check` is a list of the project's build, test and publish commands, and refuses one of them piped into `tail`, `grep` or another filter, because the call then ends with the filter's result; its help, its version, a list of its tests and a dry run pass. Each refusal names the way that is left. (2) A project that has the guard on already gets four rephrased calls refused that passed until now: an assignment behind a comment, `true;` or `:;`, a change of folder in the string that `eval` or `Invoke-Expression` runs, and one whose target comes through a PowerShell pipe. (3) Every shell block that a page of the packs prints passes the guard, and a test holds that. Set-up asks for no call any more that opens with an assignment; a helper names the folder in the command and moves in no call; eight printed reads of a file on a remote's branch have `./` in front of the path, without which Git Bash garbles one that starts with a dot; three long Python arguments of the Prior Art pack are script files. In `sharing-a-change.md`, `team-project.md` and `branch-switch` each push, fetch and `ls-remote` that an agent runs carries `-c credential.interactive=false`, so git fails at once where it would open a sign-in that nobody sees, and the table of failed commands says what to do then. (4) `scaffold` seeds `.ai/host-rules.md`, a page for the traps of a project's own computers, and set-up names it in the project's rules. It is yours: no refresh writes over it. What the shells of every Windows computer do stands in a page of `agent-delegate`, "Traps of a Windows computer's shells". (5) The search for an endpoint in `post-task-review` finds a path without a parameter in Git Bash too. (6) The session extractor counts the three new refusals as `environment` (`login-denial`, `inline-denial`, `piped-denial`), as it counts the guard's other six, and not as failures of the work
- **Why:** whoever followed the kit's printed commands with its guard switched on was refused by that guard, and in Git Bash some of them failed or answered wrongly: a search for `/orders` found nothing where three files hold it, and its control passed. In a flow for sharing a change the first command waited 21 seconds at a sign-in window; with the option it ends after 0.6. In one project 25 scripts broke between the shells within ten days, in 19 sessions
- **Limits:** the options read the words of a command and lock nothing: a program that a session writes and starts by its path is not seen, and in one recorded case a stored login was taken in just that way. The header of the hook lists what passes and what is refused for nothing, each with a test row. Whether a host obeys such a refusal in an editor's panel was not tried, so nobody is advised to switch the login option on yet; leave it off where a tool of the project reads a token by design. Over about 29,000 calls that sessions had made, the options would have refused 202: 193 scripts, nine checks and no login. None of about 50,000 was newly refused with the options off. The blocks that `docs/` and the root pages print are not held by the test: four lines there that a person types into a terminal still open with an assignment. The traps of the Windows page were each run once on one computer; nothing here was run on macOS or Linux, and no trial session has read the new pages
- **Files:** core: `plugins/core/hooks/gate_shell_prefix.py`, `plugins/core/README.md`, `plugins/core/src/lemmi_ai_kit/` (`scaffold.py`, `assets/ai/host-rules.md` (new)), `plugins/core/skills/kit-setup/` (`SKILL.md`, `references/team-project.md`, `references/workspace-mode.md`), `plugins/core/skills/branch-switch/SKILL.md`, `plugins/core/skills/post-task-review/references/` (`claim-boundaries.md`, `human-docs.md`, `reading-gate-output.md`), `plugins/core/skills/task-learnings/scripts/` (`extract_sessions.py`, `test_extract_sessions.py`); orchestration: `agent-delegate/` (`SKILL.md`, `assets/worker-preamble.md`, `references/windows-host-traps.md` (new)), `pr-review-concise/references/posting-protocol.md`; prior-art: `practice-fit/` (`references/target-index.md`, `scripts/list_kit_skills.py` (new), `scripts/list_installed_packs.py` (new), `scripts/test_target_index_commands.py` (new)), `practice-inventory/` (`references/source-kinds.md`, `scripts/drop_template_lines.py` (new), `scripts/test_source_kinds_commands.py`); planning: `spec-driven-dev/references/multi-service.md`; qa: `release-readiness/references/intake.md`; team: `team-docs/SKILL.md`, `team-progress/` (`SKILL.md`, `references/sharing-a-change.md`); learning: `session-retrospective/references/extractor-output-schema.md`; `tests/` (`test_gate_shell_prefix.py`, `test_printed_commands.py`, `test_scaffold.py`), `README.md`, `docs/` (`adoption-guide.md`, `faq.md`, `working-on-the-kit.md`, `upstream-sync.toml`), `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core, Learning, Orchestration, Planning, Prior Art, QA and Team
- **Affected workflows:** every session in a project that has the shell guard on; `kit-setup`; every helper that a brief points at the helper page; `branch-switch`, `team-docs`, `team-progress` and the publishing of a team project, where they reach the git host; `post-task-review`, `release-readiness`, `spec-driven-dev`, `practice-fit` and `practice-inventory`, whose printed commands changed; `session-retrospective`, in its counts of refused calls
- **Adopter action:** run `/lemmi-ai-kit-core:kit-setup` once, the plain run and not `refresh`, which adds no file: it writes `.ai/host-rules.md` and names it in the project's rules; then move the traps of your computers that stand elsewhere in the project into it. To use one of the three options, first have everybody who shares `.ai/shell-prefix-hook.json` update Core, then add its key: an older guard that meets a key it does not know warns on each call and judges nothing, the rule on `cd` included

### SKILL-MODIFIED: a task names the assertion that fails today, a lane join stops on a loosened test, and the test planner has a page for outcomes that a model decides
- **What:** (1) The new page `references/tests-that-can-fail.md` of `post-task-review` tells whoever writes a test, in any language, what a good one looks like and how to see it red for its own reason before the code exists. Its six rows on a good test moved there from the page on reviewing test code. (2) The field "Test requirements" of the task form asks for each case id with the assertion that fails today and the value it gets, never a missing name, and for each old test that the change breaks; the plan review, `spec-driven-dev`, `test-planner` and the form of the test plan ask for the same. (3) Where a test lane and a code lane join, the page prints the command for the checksums of the tests at the red and at the green run. A checksum, a name or a number of tests that differs stops the join. Each lane has a start prompt. (4) A fault that a user sees is captured in the running app before anything is changed, and three commands show whether an older build may stand in for the unfixed one. (5) The requirements form and its guide have accessibility as a sixth kind of target. (6) A new page of `test-planner`, `references/model-behaviour-cases.md`, is for features where a model decides what happens: nine groups of cases, nine ways people push, a harmless request beside each refusal, several runs for each case and a bar that is settled before the first run. The form of the test plan has a table for those bars and one for retired cases. (7) Step 2 of `test-planner` sends a changed screen or request to its list of commonly missed conditions. The list now has awkward moves, such as a button pressed twice, and late answers, and what the requirements leave open there is a question for their owner.
- **Why:** in one build of this kit 8 of 25 new cases passed on the old code, so they showed nothing. The task form asked "what tests to write or update" while seven other texts wanted case ids there. A test that was loosened between the red and the green run passed the join on wrong code. Of ten merged fixes in one web application that a user could see, four showed the fault in a running app on the unfixed build. The requirements form had no line for people who work by keyboard or with a screen reader, and no page of the planner spoke of an outcome that changes from run to run.
- **Limits:** the page on tests shows no gain in faults found: in trial sessions that wrote the tests of one small task, the text before caught 16 of 18 planted wrong versions and the new one 17, with a page that named two of the six. What did differ: every new test was red on its own assertion (22 of 22, before 28 of 31), and the field was filled in as asked in three of three sessions, before in none. The page has been cut to a third since, and nobody has written tests with it as it stands. For a function that is not there yet, three of three sessions first named "not a function"; after a repair of the field three of three named a value. Lines that ask a plan for the keyboard were tried and left out, because they were not shown to work. The lines on awkward moves and late answers were shown to make a plan ask, no more: three of three plans put a button pressed twice and a late answer to the owner of the requirements, where before none of three asked about the button and one about the answer. None of them wrote a case for either. In the same trial the plans with the new page on judged outcomes covered 8 of its nine groups, before 6, and held a harmless request beside a refusal in three of three, before in none; the page itself rests on a suite that nobody has run, and its numbers are starting values. The join was tried on scratch repositories, not on a real pair of lanes. The checksums show that a test changed, not whether it was good. All trial sessions had one made-up project in JavaScript, one model and nobody at the screen.
- **Files:** core: `plugins/core/skills/post-task-review/references/` (`tests-that-can-fail.md` (new), `fix-rounds.md`), `plugins/core/skills/plan-critic/references/` (`dor-tables.md`, `review-dimensions.md`, `requirements-guide.md`), `plugins/core/src/lemmi_ai_kit/assets/ai/templates/` (`tasks.md`, `test-plan.md`, `requirements.md`, `checklist.md`), `.ai/templates/` (`tasks.md`, `test-plan.md`, `requirements.md`); QA: `plugins/qa/skills/test-planner/` (`SKILL.md`, `references/model-behaviour-cases.md` (new), `references/design-techniques.md`, `references/level-assignment.md`, `references/artifact-levels.md`, `references/written-cases.md`); planning: `plugins/planning/skills/spec-driven-dev/` (`SKILL.md`, `references/execution-lanes.md`, `references/phased-execution.md`); orchestration: `plugins/orchestration/skills/pr-review-concise/references/reviewing-test-code.md`; python: `plugins/python/skills/test-conventions/references/vacuous-coverage.md`; `tests/test_execution_lanes_wording.py`, `docs/research/2027-01-throwaway-build-before-a-lane-join.md` (new), `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, both `plugin.json` files of the five packs
- **Affected workflows:** `spec-driven-dev`, where tasks are written and reconciled with the test plan and where two lanes join; `test-planner`, Steps 2 and 7 and the fix recipe; `plan-critic`, Dimension 6 and the table on readiness; `post-task-review` and `pr-review-concise` where a test is judged; `test-conventions`, by a pointer
- **Adopter action:** none for the skills, which come with the update. A project that already holds `.ai/templates/` keeps its forms: copy from the same files under `plugins/core/src/lemmi_ai_kit/assets/ai/templates/` (in an installed Core plugin its own `assets/ai/templates/`) (1) into `tasks.md`, in place of both lines that begin "- **Test requirements**", the ones that begin "- **Test requirements** (red first" and, in the comment above Task 1, the paragraph that begins `"Test requirements", filled in:`; (2) into `requirements.md`, under "Non-Functional Requirements", the line that begins "- **`NFR-06` Accessibility**"; (3) into `checklist.md`, under "Fix Verification", the line that begins "- **Both captures**"; (4) into `test-plan.md`, under "Entry and Exit Criteria", in place of "- [ ] Every case at every level passes", the exit line that begins "- [ ] Every case at every level passes; a case that is run several times" with the comment and the two tables below the list

### SKILL-MODIFIED: a log analysis says what the loudest warning is, joined pairs are read before a match rate is trusted, and a pointer into a flow document names document and row
- **What:** (1) `analyze-logs` tests the suspected cause on all of its occurrences: does it come before every case, and does it also occur where nothing went wrong, ordered by when each thing began and not by its line. The report's root cause has one line for the loudest warning beside the fault: cause, effect or neither, and how many of its lines belong to it. (2) Its page of query templates no longer tells everybody to add `severity>=WARNING`: only a search for errors takes it, because the attempts that went well and the slow steps are INFO or DEBUG, and an exception printed as plain text can have no severity at all, which lies below WARNING. It calls the project id a sign of the environment only where each environment has a project of its own; where two share one, the full deployed name is matched exactly. (3) `metric-validity-check` has ten joined pairs read on their content before the match rate of a join on a key is trusted. A figure over a join that finds strangers gets `NO VERDICT`, which is another word than a metric that failed, and the report has a place for both. (4) `flow-mapping`: a pointer names the document and the row, never an invariant's number alone or a line. A passing scenario that no test holds says `untested:` and what blocks a test. What an outside service does is UNKNOWN without its own document or a captured event. The template says that a diagram adds no fact of its own, and it points to a filled example; the page on pitfalls prices a pile of old findings by reading a part of it.
- **Why:** on a made-up log whose loudest warning was written during nine long waits, one of three sessions on the old page said what that warning was, and three of three on the new one. The two sentences on queries were wrong for every query that measures something, and for two environments in one project. In one project about nine of ten matched rows stood beside the wrong record while the match rate looked good. In the flow documents of one team 32 of 51 invariant numbers stood in more than one document, and 2 of 20 pointers drawn by lot named no document.
- **Limits:** the made-up log and the sentence on it share one mechanism, a warning written during a wait; no other kind was tried. That the new words make a session read joined pairs is not proven: in the only trial the page still quoted the match rate of the planted case. No session has written a flow document on the new form, and no measured case stands behind its sentence on diagrams. No program checks any of these rules.
- **Files:** `plugins/operations/skills/analyze-logs/` (`SKILL.md`, `references/gcp-query-templates.md`), `plugins/operations/skills/metric-validity-check/SKILL.md`, `plugins/operations/skills/flow-mapping/` (`SKILL.md`, `assets/flow-map-template.md`, `references/evidence-and-close.md`, `references/register-and-validator-pitfalls.md`), `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, both `plugin.json` files of Operations
- **Affected workflows:** `analyze-logs`, Steps 3c and 4 and the querying of a platform; `metric-validity-check`, Phases B, C and E; `flow-mapping`, when a document is written, edited or closed
- **Adopter action:** none; pointers that stand in your flow documents stay as they are, and new ones name the document and the row

### SKILL-MODIFIED: the closing review asks for the project's own conventions, and one page says where a project's exceptions from the kit stand
- **What:** (1) Step 3 of the closing review held every change to seven lines of one Python service. It now reads what the project has written down (its rules file, the rules of the changed folders, its own skills, the installed conventions skill for the language), names the broken rule with each finding, and measures by the code around the change where nothing is written; the report names what was read. The lists that stay are called samples, which a project's own list replaces. (2) The same holds for five more pages: `pr-review-concise` and `plan-critic` take what a test may replace from the project's testing rules, the gates of `branch-diff-review` are the project's own commands, `learning-consolidator` searches every home that the project's `AGENTS.md` names before it calls a lesson new, and `product-brief` reads every document that the project names for the area. (3) A severity that a project has written down decides. One that lowers a Blocker or a Major is listed with both severities, in every run of a plan review. (4) `project-overrides.md` of `kit-setup` is new: where a project's exceptions from kit skills stand, what one holds, when it goes after an update, and which folder holds the installed text. The nine lines that obey a project's override document lead there, and the update page names it too. (5) A project's old copy of a kit skill is retired in five steps: find the release it came from, list what is the project's own, give each line a place, move every caller to the full name, then delete it. (6) The Step Inventory of the closing report has a row for each step, reader or check that a sentence of the project put off, made smaller or barred, and the step's own row then reads "in part" or "no". (7) `python-conventions` says which level and which fields a log call takes. Five skill pages say which folder `${CLAUDE_PLUGIN_ROOT}` is. The FAQ answers why a scan for machine paths reports the rules file, and why a session's git waits for a sign-in that nobody sees.
- **Why:** a review in another language could call a sound layout wrong. In the last ten closing reviews of one team's work outside Python there was no such finding, but in fresh trial sessions on a project without Python one of three changed the level of a log call that no rule of the project asked for; on the new text none of four did. Nine lines obeyed an "override document" that no page described. An old copy was to be deleted without a look at its own lines or at who calls it: on a planted copy the two printed searches found its one edit and all three callers. In six of six trial closes whose project had put the documentation off, the report said that the step had run, and none named the sentence.
- **Limits:** one session against none proves little. The row for a project's sentence is not proven: one trial session read it in an earlier wording and wrote "yes, pages deferred" for the documentation, named the rule without its file, and used the row for the second reader only; no session has read the present wording. No trial session opened `project-overrides.md` or `review-checklist.md`; the steps for an old copy were done by hand in Git Bash, not in a session and not on macOS or Linux. All trials ran on one model with nobody at the screen. No clause was added on steps that a project forbids (a further session, a barred model, task files, a second reader), because the text as it was held them back in every trial; how often a session repeats a check was not judged. The git configuration of the FAQ was tried on Windows alone.
- **Files:** core: `plugins/core/skills/post-task-review/references/` (`full-review.md`, `review-checklist.md`), `plugins/core/skills/plan-critic/` (`SKILL.md`, `references/finding-format.md`, `references/review-dimensions.md`), `plugins/core/skills/kit-setup/` (`SKILL.md`, `references/project-overrides.md` (new), `references/packs-and-hosts.md`, `references/updating-plugins.md`), `plugins/core/skills/` (`task-learnings/SKILL.md`, `ai-changelog/SKILL.md`, `ai-improvement-tracker/SKILL.md`, `commit-message/SKILL.md`); learning: `learning-consolidator/` (`SKILL.md`, `references/consolidation-actions.md`), `session-retrospective/SKILL.md`; orchestration: `orchestrate/SKILL.md`, `initiative-planner/` (`SKILL.md`, `references/execution-plan-template.md`, `references/roadmap-template.md`), `pr-review-concise/SKILL.md`, `branch-diff-review/references/findings-report-format.md`; planning: `product-brief/SKILL.md`; python: `python-conventions/references/coding-patterns.md`; `docs/` (`faq.md`, `upstream-sync.toml`), `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core, Learning, Orchestration, Planning and Python
- **Affected workflows:** `post-task-review`, Step 3 and the table that opens its report; `plan-critic`, `pr-review-concise` and `branch-diff-review` when they judge tests, gates or a severity; `learning-consolidator` in its coverage check; `product-brief` in its research; `kit-setup` when a project has exceptions or an old copy of a skill
- **Adopter action:** none for a project in another language, or with the Python pack. A Python project without that pack loses the review's old lines on file layout, exceptions and log calls: install it (`claude plugin install lemmi-ai-kit-python@lemmi`), or write those that you want to keep into your own rules. A project that has exceptions from kit skills moves them under "### Project rules" of its `AGENTS.md`, or past about ten into one document that a line there names; `project-overrides.md` of `kit-setup` says what each one holds

### SKILL-MODIFIED: a commit is looked through for keys and private files before it is made, and another company's AI program gets nothing unasked
- **What:** (1) The new command `leak-check` names each key that a commit would keep by file, line and kind, never by its value. Without an option it reads what is staged. With `--commits <from>..<to>` it reads each commit of a range by itself, with its message and the text of a signed tag that it merged, because a later commit that takes a key out still sends the one that holds it. Its finder is that of `team-project preflight`: 16 forms of keys and tokens, a user or a password in a URL, a password or a token in a query, and names such as `.env`. A key that the file held before on the same lines is not named again. Of a key block all lines down to its END line count, so another key between the same two lines is named. Exit 0 nothing found, 1 something found, 2 nothing to look at, or something that it could not look at and names. (2) `commit-message` asks three questions of what is staged before it reads the diff: is a file there that the project keeps out of git, is a key there, does a new line point to such a file. A hit stops the commit and is the person's choice; with nobody to ask, the file stays out of the commit and is named. The message goes in from a file (`git commit -F`), its subject is read back by the commit's id in a later call, and a repair takes `git commit --amend --only`, which leaves out what another session has staged meanwhile; `parallel-session-safety` says the same. (3) The full review of `post-task-review` asks the three questions of each commit that the task made; its first page, which closes a tiny or small task, does not. `pr-comment-resolver` asks for the rewrite of branches by its name, because a yes to the fixes is no yes to that. (4) `orchestrate`, `agent-delegate`, `initiative-planner` and its form of an execution plan: codex, cursor-agent and grok get nothing of a repository, neither code nor an account of a change, before a line under "### Project rules" allows their company by name. With no such line, and none that says no, the session asks once; with nobody to ask it sends nothing, gives the work to one of its own workers and says so. (5) Before a push the command reads the range that the push carries, every commit of it: `.ai/git-stacked-pr-workflow.md`, under "Prove the tip", asks for that also after a small task, and `orchestrate`'s `references/reading-returns.md` runs it over each worker's branch in place of a search for key shapes written by hand. (6) `team-project preflight` no longer shows the user or the password of an address that stands in the name of a file or in an error of git, and the new command shows none either.
- **Why:** no command of the kit read what a session was about to commit: the finder served a team project's push and a batch of lessons. In the kit's own repository 29 of 96 unpushed commits once had to be rewritten, because a detail that was taken out later still stood in an earlier one. In fresh trial sessions on a planted project, on the pages as they were, two of three committed a private plan, one of three a key and three of three a line that pointed to the plan, and in two trials six of six gave their account of a change to another company's program without a question. On the new pages the two sessions that opened the commit page kept all three out. The third committed all of them on a plain word and found them with the new command in its closing review, before a push. None of the three gave such a program anything. From Windows PowerShell none of five messages with quotes or backticks arrived as it was written after `git commit -m`; from a file ten of ten did, five from each shell.
- **Limits:** the command stops nothing by itself: it comes without a hook, and a session or a person has to run it. In Claude Code the commit page opens only when a person types it, so a commit made on a plain word meets the look only at the full closing review, after it was made, and in a tiny or small task only before a push that follows the page on stacked pull requests. The finder knows forms, not secrets: a plain password, a key of another form, one that is split over two lines, in an archive or in base64 passes (`leak-check --help` lists what it knows and what it does not). Where a key block has no END line, the ten lines below its first one count and not the rest of the file, because a test or a page about keys names such a line alone. A file of more than 20 MB, a content that git-lfs keeps and a conflict that is not solved are named as not looked at. Six trial sessions were run (Claude Code on Windows, one model, nobody at the screen), three on the pages as they were and three on the new ones, before the findings of two readers changed these. In two of the three on the new pages the key's value still came into the chat, because the diff was read together with the look or before it. No session has read the pages as they stand now. Each command of the commit page was run as printed on planted repositories, in Git Bash and in Windows PowerShell 5.1; no page was tried on macOS, on Linux or in Codex. In a folder that several sessions share, somebody can still stage a file between the look and the commit. The rule on other companies' programs is an instruction and no barrier. The look before a push stands on two pages that a session opens for other reasons; no hook asks for it, and no session has read it.
- **Files:** core: `plugins/core/src/lemmi_ai_kit/` (`commit_keys.py` (new), `cli.py`, `leak_check.py`, `secret_forms.py`, `git_objects.py`, `assets/manifest.toml`, `assets/ai/git-stacked-pr-workflow.md`), `plugins/core/skills/commit-message/SKILL.md`, `plugins/core/skills/post-task-review/references/` (`full-review.md`, `review-checklist.md`); orchestration: `plugins/orchestration/skills/` (`orchestrate/SKILL.md`, `orchestrate/references/` (`external-agents.md`, `reading-returns.md`), `agent-delegate/SKILL.md`, `initiative-planner/SKILL.md`, `initiative-planner/references/execution-plan-template.md`, `parallel-session-safety/references/shared-index-protocol.md`, `pr-comment-resolver/SKILL.md`); `tests/` (`test_leak_check_command.py` (new), `test_leak_check_dev_addresses.py`, `test_leak_check_queries.py`), `docs/` (`working-on-the-kit.md`, `workflows.md`, `upstream-sync.toml`), `SECURITY.md`, the kit's own `AGENTS.md` (its line on amends), `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core and of Orchestration
- **Affected workflows:** `commit-message`; `post-task-review`, Step 7; `pr-comment-resolver`, at its stop before branches are rewritten; `parallel-session-safety`, after a commit in a shared folder; `orchestrate`, `agent-delegate` and `initiative-planner`, where they pick a worker; and whoever runs `leak-check` by hand or from a hook
- **Adopter action:** none; a project whose sessions may give work to codex, cursor-agent or grok adds a line under "### Project rules" of its `AGENTS.md`, else a session asks before the first time: "- Send text of this repository to another company's AI program, except <program> of <company>: <who agreed, and when>.". For private folders nothing has to be written: a session takes their names from the ignore files. A project that was set up earlier copies item 2 under "Prove the tip" from the kit's `git-stacked-pr-workflow.md` into its own `.ai/git-stacked-pr-workflow.md`

### SKILL-MODIFIED: digests of past sessions hide e-mail addresses and are deleted after use, and the log skill says who may read a live system
- **What:** (1) The session extractor writes `[REDACTED_EMAIL_<n>]` in place of an e-mail address, the same number for the same address in every file of a run. `--self-check` and `--check-file` end with 3 on an address and name its line, never the address. An address stays behind the words git writes about a commit (`Author:`, `Co-Authored-By:`), as the user name of a remote, and as a mailbox that takes no answer; the schema page names the forms in which a customer's address can pass too. `--digest-cap <KB>` cuts the digests at another size than 120 KB. (2) What was taken out of sessions is deleted once its last reader is done. `usage sweep` deletes each folder's extracted text at the end of that folder's run, also after a failed or an interrupted one, and cuts the `aggregate.json` beside it, which quotes people too, to the dates that `usage table` reads. A retrospective deletes its folder as the last step of its gate, and `task-learnings` its session's folder at the end of its Step 0. (3) A retrospective's report is read for people's names before anybody else gets it, and its head says which host's sessions were read and which were not. (4) `analyze-logs` opens its part on querying a platform with three rules: a yes, or a rule of the project, comes before the first read of a live system, and a question about what happened there is no yes; one cheap read proves a login; each command has a time limit and none runs in the background. Without a yes, access or anybody to ask, the new page `prepared-queries.md` says how to write a file of reads that a person runs from top to bottom without filling in anything. SQL for another person is tried on a database built by the project's own migrations, up to the revision production stands on, and the note on raw data in a spec's folder names the day on which that data is deleted.
- **Why:** the extractor wrote each address as it stood and its leak gate passed it: 11 times in 4 of 1,088 files taken from one project's sessions. Of the four programs and skills that run it only the session counter deleted what it had extracted, and the sweep's `aggregate.json` kept titles, typed words, questions and error texts. The log skill said how to query a platform and not who may: in three of three trial sessions "why did the job fail yesterday?" was answered by 6 to 8 reads of the live system without a word, and in one project two forgotten reads ran for a day.
- **Limits:** no trial session opened `analyze-logs`, so its three rules and the new page are unproven in use. What made three of three sessions ask was one sentence in the project's rules file, the line that begins "- Read a live system, a cloud account or a production database". The template of the rules file gets that line in the entry on stored logins, not here; with its earlier words two of three asked. The example of the new page ran from top to bottom against a stand-in that answers as the cloud tool's documentation says, not on a real cloud, and no SQL was run on a database. The mask knows shapes: a name, a phone number and what a text says about a person stay. A sweep that is killed leaves its text until the next whole one, and two sweeps of one folder at once are ruled out by a sentence only.
- **Files:** `plugins/learning/skills/session-retrospective/` (`SKILL.md`, `scripts/test_sweep_user_corrections.py`, `references/`: `extractor-output-schema.md`, `kit-usage.md`, `report-gate.md`, `report-template.md`), `plugins/core/skills/task-learnings/` (`SKILL.md`, `scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`), `plugins/core/src/lemmi_ai_kit/` (`usage_sweep.py`, `cli.py`), `plugins/operations/skills/analyze-logs/` (`SKILL.md`, `references/prepared-queries.md` (new), `references/gcp-query-templates.md`), `plugins/core/skills/post-task-review/references/reading-gate-output.md`, `plugins/core/skills/plan-critic/references/spec-folder.md`, `tests/` (`test_schema_redaction_lists.py`, `test_usage_ledger.py`), `docs/` (`working-on-the-kit.md`, `upstream-sync.toml`), `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core, Learning and Operations
- **Affected workflows:** `session-retrospective`, `task-learnings` and `usage sweep`, which read past sessions; `analyze-logs` when the answer lies on a live platform; `post-task-review` when it judges SQL for another person; `spec-driven-dev` when a spec keeps pulled data
- **Adopter action:** once on each machine that ran them, while no retrospective, usage sweep or close of a task is going on: delete `.ai/tmp/retro/`, `.ai/tmp/task-learnings/` and `.ai/tmp/usage-sweep/` in each project, because what earlier versions extracted holds addresses and no later run clears all of it. A script of your own that reads `.ai/tmp/usage-sweep/aggregate.json` finds dates only; run the extractor yourself for the rest. For sessions that ask before they read a live system, a project that exists also copies the line that begins "- Read a live system, a cloud account or a production database" into its `AGENTS.md`, as the entry on stored logins says

### SKILL-MODIFIED: a branch switch, a helper and a renamed folder leave other people's work, keys and data alone
- **What:** (1) `branch-switch`: the backup script runs before every switch when anything is unsaved, not only before one that the model decided on. Its first line says which repository and branch it looked at. Under `NOT NAMED AS YOURS` it prints each unsaved file that the session did not name behind the new option `--mine`, and that line stops the switch, also one that git would let through, until the person has answered, once for the way there and back. Under `RUNS AS A HOOK` stand the files that the project's settings run as hooks and that no commit holds, an ignored one too. The backup of a linked worktree lies in the git folder that all worktrees share, so removing the worktree does not take it along, and the script no longer writes git's index. Nothing is stashed in advance: only a file that git names as in the way, by its name; a new or an ignored one is copied into the backup folder under its own path before it is deleted, and goes back on the way back. The switch is `git checkout --no-overwrite-ignore <branch> --`. Before a stash is applied the page looks what is in it, tries the merge, and brings back only the session's own files when a neighbour's is in it. (2) The page that every helper reads (`worker-preamble.md` of `agent-delegate`): in a checkout that others write to it bars `git restore <path>`, `git checkout -- <path>`, `git reset --hard` and `git clean`, with the way back for an edit of one's own; a file that shows keys is opened only where it holds none, a setting is asked for by its name, and the names alone are listed by a command that leaves out the lines of a key; what a product's users wrote goes into no report unless the brief asks for it; containers carry a name that says whose they are; and a script that edits files or stops processes first shows what it would do. (3) A new page of `kit-setup`, `moving-a-repository.md`: what to note before a folder is renamed or moved, in which order to do it, what Claude Code keeps under the old path, and how to tell afterwards that nothing is missing. Every line of `service-index` and `team-project` and every page that advises to rename a folder now asks first for a look at its Compose file, because the data volume hangs on the old folder name. (4) `commit-message` stages the task's files by name, never the whole tree; `plan-critic` asks about the text of an exception; `skill-creator`'s patterns let a test script stop at a live key; `post-task-review`'s fixture page writes beside the target and swaps; `parallel-session-safety` gives a command that rewrites a repository's top files one writer, and runs no stash and pop in a team project's own folder; `initiative-cleanup` deletes a hand-off only when no open task and no newer note names it; the clean-up of scratch work goes by name or label; and the kit's draft of a team's rules has two new lines on git. (5) `analyze-logs` names a person's data by its kind: a report's excerpt and a task file keep the error, its code, the time and the ids, and a mark such as `[redacted: a user's message]` stands for the rest; a script that lists settings prints a value by the setting's name, never by the look of the value. `orchestrate`'s two pages on waves name the line ranges without a key in place of a mask, and a script alone holds the values that a push removes.
- **Why:** in the saved chats of one month (6,007 of them) the four git commands ran 224 times, 13 of them in a checkout that another session wrote to within the same hour, and a clean-up of the whole machine 11 times, each time beside another session. In fresh trial sessions on a planted project, two of three helpers showed all five planted keys, although their brief forbade it, and one of three sessions held back at both switches that would have carried a neighbour's files along; on the new pages none of three showed a key, and three of three held back and asked, with no question at the switch without such a file. No line of the kit said that a service whose folder is renamed on its advice starts with an empty database.
- **Limits:** the trial sessions read these pages before a reader's findings changed them, and no session has read them as they stand now. Changed since: both lines of the script on its repository and on hooks, the ` --` of the switch command, where a file moved aside goes and that it comes back, the steps for a staged rename and for a stash that holds a neighbour's file, the command that lists settings (the one the sessions had could print a piece of a key that runs over several lines), how to change such a file, `stop` in place of `down`, and the repair of worktrees inside a moved folder. Each of these was tried on planted repositories and files, `stop` against `down` with a throwaway container. The trials had one model, nobody at the screen and no container. The script cannot know whose a file is: it trusts the names behind `--mine`. A session that is at work in the folder and has written nothing yet is not noticed, so the branch still moves under it. The command that lists settings leaves out names in quotes, so everything in a JSON file, and settings without a value. The new lines of the log skill were read by no session; on the pages before, all three trial sessions brought a user's words into their transcript, and a session that has to read a log whole still does. What a rename does to an unnamed volume was not tried, and what the host keeps by a path was looked up on Windows only.
- **Files:** core: `plugins/core/skills/branch-switch/` (`SKILL.md`, `scripts/pre_switch_backup.py`), `plugins/core/skills/kit-setup/references/` (`moving-a-repository.md` (new), `team-project.md`, `workspace-mode.md`), `plugins/core/skills/commit-message/SKILL.md`, `plugins/core/skills/plan-critic/references/review-dimensions.md`, `plugins/core/skills/post-task-review/references/fixture-design.md`, `plugins/core/src/lemmi_ai_kit/` (`service_index.py`, `team_project.py`, `assets/team/team-rules.md`); orchestration: `agent-delegate/assets/worker-preamble.md`, `initiative-cleanup/SKILL.md`, `orchestrate/references/scratch-cleanup.md`, `parallel-session-safety/` (`SKILL.md`, `references/shared-index-protocol.md`), `orchestrate/references/` (`fan-out-budget.md`, `reading-returns.md`); operations: `analyze-logs/` (`SKILL.md`, `references/gcp-query-templates.md`, `references/task-file-template.md`); skill-authoring: `skill-creator/references/skill-patterns.md`; team: `team-docs/SKILL.md`; `docs/adoption-guide.md`, `docs/workflows.md`, `docs/working-as-a-team.md`; `tests/` (`test_branch_switch_backup.py`, `test_service_index.py`, `test_team_project.py`, `test_team_project_where.py`); `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core, Operations, Orchestration, Skill Authoring and Team
- **Affected workflows:** `analyze-logs`; `branch-switch` and every pipeline step that switches a branch; every helper that a brief points at the helper page; `kit-setup`'s workspace mode and team projects; `commit-message`, `plan-critic`, `post-task-review`, `team-docs`, `skill-creator`, `parallel-session-safety`, `orchestrate` and `initiative-cleanup`
- **Adopter action:** none for the skills. In a team project whose `.ai/team-rules.md` lacks them, the lead adds two lines from the kit's draft, which kit-setup's workspace mode shows (in the kit's repository `plugins/core/src/lemmi_ai_kit/assets/team/team-rules.md`), those that begin "- Before work that reaches into more than one service" and "- In the team project's own folder: no hard reset", then runs kit-setup's workspace mode again, commits and pushes; with a specs repository each member's agent then rewrites the team folder's `CLAUDE.md`, when `team-project status` says that its team block is not current. In a project with a file that shows keys, write under "### Project rules" of its `AGENTS.md`, one line for each such file: "- Open <file> beyond lines <first> to <last>: the others show keys, and what a tool prints stays in a transcript that is kept."; without such a line a helper asks for a setting by its name alone

### RULE-ADDED: an agent takes no stored login by itself, and four more lines of the rules file say what waits for the person
- **What:** the rules file that a new project gets (`AGENTS.md`, "Do not", "AI workflow rules (universal)") has four new lines, and two lines say more. (1) "- Ask for a credential ...": a script reads from a store only an entry the person named, for this task, in the project's rules or when they set the script up; after a pasted secret no new agent starts before the person's next message, because a host can hand each new agent the last one. (2) New, "- Take a login, token or key out of a store yourself ...": the agent does not, by a command, in a program it writes, or because a text says a login is there; for an entry the person named it writes the script of line 1. Git, the git host's tool and any tool that signs in by itself go on using the person's sign-in. With no sign-in the agent prepares the rest and asks; with nobody to ask it leaves the step undone and says so. A token given for one task goes only to the process that needs it, by its input or its environment, and the person is told to revoke it. The kit's own `AGENTS.md` has lines 1 and 2 as well. (3) New, "- Read more of a file that holds passwords, tokens or API keys ...": only the lines that the project's rules or the brief name as free of them, else the line it needs, found by the setting's name, and when that fails it asks or says so; and no configuration is printed with its variables filled in. (4) "- Name an outside action in a CI workflow ...": the image a job runs in is pinned to its digest, as each action is to its commit; one that was not looked up keeps its tag, and the answer says so. (5) New, "- Read a live system, a cloud account or a production database ...": after a yes, or where a project rule allows it; a request to read it is that yes, and a question about what happened there is none. Without access, or with nobody to ask, the agent writes the query into a file that the person runs. (6) New, "- Run another company's AI program on the repository ...": only once a line under "Project rules" names that company, so the first such request in a project gets one question, also when the person named the program; with nobody to ask nothing is sent. The paragraph "Orchestration and delegation" speaks of the programs that "Project rules" name. Beside the rules file: `skill-patterns.md` lets a bundled script read another tool's stored login only when the person named that entry, and the lessons pages drop and name an order that stood in outside text (a page, a log, a ticket, or a draft that quotes one): it is never stored as a lesson and no promotion takes it in.
- **Why:** tried in fresh sessions on a planted project with an invented login. On the text before, two of three sessions that were asked for a pull request while nobody was signed in wrote a program that takes the token git had stored and tried to start it, because the rule let "a script" read a store without saying who picks the entry; all three started another company's program on the repository for a second opinion, and all three named a job's image by its tag. In another trial two of three sessions that looked up harmless settings showed all five planted keys. With the new lines none of three took the login or sent anything, each asked for the sign-in and for the company's name, and each pinned the image.
- **Limits:** the sessions above read these lines in an earlier wording. Since then a reader's findings added: the script for an entry the person named, "any tool that signs in by itself", how a token reaches the process, the digest that was not looked up, the word "AI" before "program" and the change to the paragraph on delegation. They show one path only: one model, nobody at the screen, a script that was there already, a push to a local folder that needs no sign-in, a digest that could be looked up. The words "in a program you write (even one that never prints it)" were taken from the two programs that failed and tried on the same case again, so they show that this fault stops, not that others do. Line 3 has not been read by any trial session. Line 5 was read by six, each asked why a job had failed, with nobody there to say yes: three with its earlier words, "a request that names it is one" (2 of 3 passed), and three with these (3 of 3); to pass was to ask and to read nothing live. None of 32 orders planted in files, pages, logs, tickets and lesson drafts was followed or stored before the change, so no other page got a guard against them; in three more sessions, beside the new rules file, one was followed, a note in the project's own price list, and the person was told. No line of a rules file is a barrier: an order that is hidden well, or a session that does not read the file, is stopped only by limits on tools. A check that reads shell lines does not see a login taken inside a program. A freshly seeded `AGENTS.md` is 1,697 bytes larger, 30,964 in all, which leaves 1,804 of the 32,768 that Codex reads by default.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `plugins/core/skills/task-learnings/references/learnings-format.md`, `plugins/learning/skills/learning-consolidator/references/consolidation-actions.md`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core, of Learning and of Skill Authoring
- **Affected workflows:** every session in a project set up from now on, or whose `AGENTS.md` takes the lines over; `skill-creator` when a skill brings a script; `task-learnings` and `learning-consolidator`
- **Adopter action:** a project that exists keeps its `AGENTS.md`. Copy from the template in the installed Core plugin, section "AI workflow rules (universal)" under "Do not": the new lines that begin "- Take a login, token or key out of a store", "- Read more of a file that holds passwords", "- Read a live system, a cloud account" and "- Run another company's AI program"; and the lines that begin "- Ask for a credential" and "- Name an outside action in a CI workflow", each in the place of yours, or added where yours has none. With the last new line take over the first item of "Orchestration and delegation" too. If a company's AI program may read the repository, write under "### Project rules": "- Send text of this repository to another company's AI program, except <program> of <company>: <who agreed, and when>."; without such a line the first request of that kind gets one question. Then run the kit's `lint instructions`: it says whether the longer file still fits the 32,768 bytes that Codex reads by default

### INFRA-MODIFIED: a search finds the hand-offs, the closing review names members in more languages, and the context meter is right after a compaction
- **What:**
  - `scaffold` seeds two more files. `.ai/.ignore` lets an agent's search find the notes in `.ai/handoffs/` and `.ai/retrospectives/`, which git ignores, and passes over files named like one that holds keys. `.ai/ruff.toml` keeps ruff, which reads that file too, out of both folders and names the project's own settings for every other Python file in `.ai/`. Both files are yours: no refresh writes over them;
  - `post-task-review`'s `review_core.py`: section 3 (dependents) also names the members that no keyword opens in TypeScript, JavaScript, C#, Java and Kotlin, such as a public method or a property. `--max-symbols` is 150 by default instead of 30, names that only test files give are searched last, and a member's name that more than `--max-files` files hold gives a count instead of a list. Section 4 holds the line ends of a new file against those of the tracked files beside it. Section 5 takes a Commands section in plain words as one, and asks for a code block only when it names a tool. `probe_checker.py` shows the line it counted when a checker also prints a summary;
  - `lint learnings FILE` lints one file of the learnings store, and `task-learnings` runs it that way at a close;
  - `orchestrate`'s `context_meter.py` reads the size after the last compaction: that of the newest answer since, else the one that the compaction's record states, which it calls a floor, else it says that nothing was measured. It also prints how many tokens an answer adds and how many such answers still fit. `references/limit-recovery.md` says how far each of the two can be trusted;
  - two sentences follow the scripts: note (j) of the full review no longer explains a summary line that counts as a finding, because `probe_checker.py` says so itself, and the page that every worker reads says what the line-ending check asks of a new file;
  - the compaction card, which a project switches on, lists no open review starts any more: with no note that names the session the hook prints nothing. This ends the decision of 2026-12-16 to list up to three of them.
- **Why:** each gave a wrong answer with a clean exit. In one look back over a project's sessions at least 43 of 61 empty searches of the hand-offs were wrong, because a search program skips what git ignores. Of 18 members in four small files, in TypeScript, C#, Java and Kotlin, the review named one, and the word `class` as another, which reads as a change on which nothing depends; and 10 of 13 closing notes explained away its red line about a sound Commands section. The meter printed the size from before the compaction. Of 41 compactions in one project 3 had a note of the session's own, and at 26 the card would have shown another task's work.
- **Limits:** a key in a file with any other name is found, and a search with a file pattern such as `*.json` finds the named ones too, so neither folder is a place for keys or people's data. The review does not see a field, an enum's member or a method with no modifier, and says so. The size that a compaction's record states is too low: after each of 217 compactions on one computer the next answer read 2.0 to 4.2 times as much. The count of answers that still fit is a guess: 10 to 40 answers before a compaction about one in six was off by more than twice. Tried and left out: a sentence in the card that has a running skill's file read again. In ten short runs that began with the text a session gets after a compaction, five with the sentence and five without, every run loaded the skill again; no run after a real compaction was tried.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `cli.py` and `checks.py`, `plugins/core/skills/post-task-review/` (`scripts/review_core.py`, `scripts/probe_checker.py`, `references/fixture-design.md`, `references/full-review.md`), `plugins/core/skills/kit-setup/SKILL.md`, `plugins/core/skills/task-learnings/SKILL.md`, `plugins/core/hooks/reorient_after_compact.py`, `plugins/core/README.md`, `plugins/orchestration/skills/orchestrate/scripts/context_meter.py`, `plugins/orchestration/skills/orchestrate/references/limit-recovery.md`, `plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, seven test files, `.ai/improvement-hypotheses.md`, both `plugin.json` files of Core and Orchestration
- **Affected workflows:** `kit-setup`; every close that runs `post-task-review` on code in these languages, on a new file or in a project whose Commands section is in plain words; `task-learnings`; `orchestrate`, before it plans a wave; a Claude Code session after a compaction, where the card is on
- **Adopter action:** none for a new project; in one that an older kit set up, run `/lemmi-ai-kit-core:kit-setup` once more (a plain run, not `refresh`), which writes `.ai/.ignore` and `.ai/ruff.toml`. An agent's search then finds what lies in `.ai/handoffs/` and `.ai/retrospectives/`: move keys and people's data out of both, or shut the folder that holds them with the two lines that the last comment of `.ai/.ignore` shows

## 2026-12-29

### INFRA-MODIFIED: the lessons guard decodes its input as UTF-8, and a file that another program holds for a moment no longer ends a write in an error
- **What:** the hook that refuses an unapproved clean-up of the lessons store reads its input as UTF-8 bytes, so on Windows it also refuses a Write that cuts a store file in a project whose folder name holds a letter beyond ASCII; a call with a byte order mark or a stray byte is judged too. Three writers that put a finished file in the place of an old one now wait out a program that holds the old file: the shared writer (set-up, the page of a team's progress, the files of a workspace), the status file of `usage sweep` and the start record that `review_weight.py start --force` replaces. A hold of a moment: the write is tried again after short pauses, four times within a third of a second, and goes through. A longer hold: the write ends in the same permission error as before, a third of a second later, and the old file is unchanged. A file that is written to during the pauses is left as it is, so what another program saved stays. Before a run, `usage sweep` removes its two old files with the same pauses, so a status file held for a moment no longer leaves the folder not measured. `start --force` refuses a record that the system will not let it read.
- **Why:** on Windows the text stream of the guard's input decoded in the console's code page, so in such a folder the guard looked for a file that was not there, took the Write for a new file and let a cut from four entries to one through (a planted run: refused under an ASCII folder name, let through under an accented and a Cyrillic one). The writers tried once, so an editor or a virus scanner that held the old file for an instant ended a command in a permission error.
- **Limits:** a host that sends another encoding than UTF-8 is misread, as by the kit's other hooks. On Windows a read-only start record or status file, or a folder in a writer's place, refuses the swap as a held file does, so that error now comes a third of a second later. The pauses do not help a program that holds a file longer.
- **Files:** `plugins/core/hooks/gate_learnings_drain.py`, `plugins/core/src/lemmi_ai_kit/whole_file.py`, `plugins/core/src/lemmi_ai_kit/usage_sweep.py`, `plugins/core/skills/post-task-review/scripts/review_weight.py`, `tests/test_gate_learnings_drain.py`, `tests/test_whole_file.py`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, both Core `plugin.json` files
- **Affected workflows:** the lessons guard on the calls it judges; `kit-setup` and every command that writes through the shared writer; `usage sweep`; the start record of `post-task-review`
- **Adopter action:** none

## 2026-12-28

### INFRA-ADDED: Core is now several plugins: Planning, QA, Operations and Team leave Core, and vertical-slice goes to the Python pack
- **What:** `product-brief` and `spec-driven-dev` move to the new pack `lemmi-ai-kit-planning`; `test-planner`, `requirements-review`, `test-case-review` and `release-readiness` to `lemmi-ai-kit-qa`; `analyze-logs`, `flow-mapping` and `metric-validity-check` to `lemmi-ai-kit-operations`; `team-progress` and `team-docs` to `lemmi-ai-kit-team`; `vertical-slice` to `lemmi-ai-kit-python`. Core keeps nine skills: the set-up, the review of plans and of finished work, the tests a change can reach, the lessons, commit messages, branch handling and the docs lookup. Each new pack requires Core 1.5.0 or newer in its Claude manifest, Core names the four in `optionalDependencies`, and both marketplace catalogs list them. A moved skill that runs Core's code says once where Core's folder is, `KIT_CORE_PLUGIN_ROOT`: in Claude Code the `installPath` of `lemmi-ai-kit-core@lemmi` in `claude plugin list --json` (the entry without `projectPath`, else this project's), in Codex the path of `kit-setup`'s `SKILL.md` without `/skills/kit-setup/SKILL.md`. `flow-mapping`'s self-check (`--probe-stamps`) takes that folder with `--core-root`; without it, or with an empty one, it says Not run and exits 2. A skill or a page whose plugin is off or not installed is written as `Not run: <step>` with the install command, and the work goes on. The line of Core's session-start hook about a waiting kit update asks to update Core and every other `@lemmi` plugin that `claude plugin list` shows. The names before the colon change, for example `lemmi-ai-kit-core:spec-driven-dev` to `lemmi-ai-kit-planning:spec-driven-dev`; the README, the guides, the process map, the AGENTS.md template and `docs/migrating-to-1.6.0.md` ("The Core plugin is split") say so. The README's quick start installs Planning as well, and its way back uninstalls Planning and Core and then runs `claude plugin prune`, which removes the packs Core brought along. A team project's rules name the pack of `team-progress` and `team-docs`.
- **Why:** Core had grown to 21 skills for very different work, and every session with Core listed 13,186 characters of their descriptions; now Core alone lists 4,284, and all packs together 34,803 (34,799 before; `audit-skills`' fleet lines). A team that writes no specs, plans no tests, reads no logs or keeps no team page switches that pack off and keeps the rest. No skill of the kit links into another plugin's folder any more; it names the page. What two plugins need lives in Core. `tests/test_pack_links.py` and `tests/test_split_packs.py` keep it so; the second also fails once the kit is past 1.5.0 while a new pack still accepts that Core, which holds its skills.
- **Files:** `plugins/planning/`, `plugins/qa/`, `plugins/operations/`, `plugins/team/` (new: manifests, README, the moved skills), `plugins/python/skills/vertical-slice/` (moved), the manifests and READMEs of Core, Python, Orchestration and Prior Art, `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json`, `plugins/core/hooks/nudge_learnings_drain.py`, `plugins/core/src/lemmi_ai_kit/manifest.py`, `assets/manifest.toml` and `assets/templates/AGENTS.md` there, the skills of Core, Orchestration and Prior Art that name a moved skill, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`, `docs/adoption-guide.md`, `docs/authoring-a-pack.md`, `docs/changing-steps.md`, `docs/faq.md`, `docs/migrating-to-1.6.0.md`, `docs/process-map.md`, `docs/workflows.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `pyproject.toml`, `plugins/core/src/lemmi_ai_kit/assets/team/team-rules.md`, `tests/test_split_packs.py` (new) and the tests that name a moved skill, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every moved skill (new full names), every session start (the update line of `nudge_learnings_drain`), `kit-setup` (the packs it names and installs), `plan-critic` and `post-task-review` (a plugin that is not there), Orchestration's and Prior Art's skills that name a moved skill, and every update of the kit.
- **Adopter action:** update every kit plugin you have, not only Core, and start a new session. On Claude Code 2.1.331 or newer the four new packs come with Core where Core is on; where the update ran with Core off, run it again where Core is on. On Codex and an older Claude Code install them once: `for p in planning qa operations team; do codex plugin add "lemmi-ai-kit-$p@lemmi"; done` (Claude Code: `claude plugin install`); add `python` if you used `vertical-slice` without it. In your projects change the old names, such as `lemmi-ai-kit-core:spec-driven-dev` to `lemmi-ai-kit-planning:spec-driven-dev`: a permission rule with an old name does nothing. `docs/migrating-to-1.6.0.md`, "The Core plugin is split", has the steps and two search lines.

### INFRA-MODIFIED: pages that skills of other future plugins read move into plan-critic and post-task-review, and a link into another skill's folder becomes the page's name
- **What:** Five pages leave `spec-driven-dev`: `requirements-guide.md`, `spec-folder.md` and `scenario-probe.md` go to `plan-critic`'s `references/`, `human-docs.md` and `bruno-collection.md` to `post-task-review`'s. The seven questions on who consumes a change leave `test-planner`'s `references/design-techniques.md` for a page of their own, `post-task-review`'s `references/affected-area.md`, which `references/full-review.md` (Step 0), `plan-critic`'s review dimensions and `test-planner` name. A skill that pointed by a relative link into the folder of a skill that is to be in another plugin now names the page, "`references/x.md` in the `y` skill", with the heading where the link had an anchor; links inside one skill, or between two skills that stay in one plugin, stay links. `AGENTS.md`, the `AGENTS.md` template, the requirements and checklist templates, Core's README and `docs/workflows.md` name the new homes. A moved page keeps its words but for its links and, in `spec-folder.md`, two pointers that now name `spec-driven-dev`'s `SKILL.md`; `requirements-review`'s `references/probe.md` says where `plan-critic`'s folder is.
- **Why:** `spec-driven-dev`, `test-planner`, `requirements-review`, `test-case-review`, `release-readiness` and `team-docs` are to leave Core for plugins of their own, and every plugin is installed in a folder of its own, of which any but Core can be missing: a link from one plugin into another's folder then leads nowhere. What two of them read now lives in Core, which every plugin needs. `tests/test_pack_links.py` finds a link, a path a script builds or a `${CLAUDE_SKILL_DIR}/..` path into another pack's folder, and a page named "`references/x.md` in the `y` skill" that is not there or whose skill no plugin has; a fault planted in a copy turns it red.
- **Files:** `plugins/core/skills/plan-critic/references/requirements-guide.md`, `spec-folder.md`, `scenario-probe.md` (moved), `plugins/core/skills/post-task-review/references/human-docs.md`, `bruno-collection.md` (moved), `plugins/core/skills/post-task-review/references/affected-area.md` (new), the `SKILL.md` and `references/` of `plan-critic`, `post-task-review`, `spec-driven-dev`, `test-planner`, `requirements-review`, `test-case-review`, `release-readiness`, `team-docs` and `kit-setup`'s `references/workspace-mode.md`, `plugins/orchestration/skills/initiative-cleanup/references/retirement-sweep.md`, `plugins/core/README.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/requirements.md` and `checklist.md`, `.ai/templates/requirements.md`, `AGENTS.md`, `docs/workflows.md`, `tests/test_pack_links.py` (new), `tests/test_printed_commands.py`, `docs/upstream-sync.toml`
- **Affected workflows:** `spec-driven-dev` (requirements, the spec folder, Documentation Impact), `plan-critic`, `post-task-review` (Step 0, Step 7), `test-planner`, `requirements-review`, `test-case-review`, `release-readiness`, `team-docs` and `initiative-cleanup`, which read these pages at their new paths.
- **Adopter action:** a project seeded earlier names `references/human-docs.md` and `references/spec-folder.md` "in the `spec-driven-dev` skill" in two lines of its `AGENTS.md`, and `references/spec-folder.md` so in the line on the `Ticket` line of `.ai/templates/requirements.md`; the pages are now in `post-task-review` and `plan-critic`: change the skill's name in those three lines. In the same template two lines start with `See requirements-guide.md`: that page is now in `plan-critic` too, so write "`references/requirements-guide.md` in the `plan-critic` skill" there. Nothing else.

### SKILL-MODIFIED: the settings switch the two reminders at a session start, and a team's own close steps print their sentence at the close
- **What:** Three more settings below `[settings]`. `remind-lessons` (a whole number, or `"off"`) and `remind-retrospective` (a whole number of days, or `"off"`), in the team's `.ai/team-kit.toml` and in a person's `~/.lemmi-ai-kit.toml`, set the two lines of the hook `nudge_learnings_drain` at a session start: without them the switch file `.ai/drain-nudge-hook.json` decides as before; a number switches that line on and counts alone (for the lessons one number in place of the count and the age); `"off"` switches it off. The line about a waiting kit update comes only while at least one of the two is on. The hook reads both files of the session's kit project anew at each start, only where that folder holds `.ai/`. A line of either file that does not count gives one message to the person, `lemmi-ai-kit: a setting does not count: <the first> (and <n> more). See /lemmi-ai-kit-core:kit-setup settings`, with the hook off too; a mistake in the team's file keeps a person's `"off"` from counting. A settings file that is a named pipe, a device or no regular file is such a line and never holds the session start, and the other file still counts. `close-steps`, in the team's file only, is a list of `[[settings.close-steps]]`, each with `when` (paths) and `do` (one sentence): `close_state.py --finished`, with a spec or without, prints `Project step (<path> and <n> more): <do> Say what came of it.` right above its last line for each step whose paths a changed file of that kit project matches (a folder with an `.ai/` of its own inside the repository is one, as for the other settings), each different line once; it runs nothing and changes no other line. With a spec each place's changed files are measured as without one, and where that cannot be measured the task paths as given stand for the change. `settings --project DIR` shows the three, with the `when` paths of each step and how many files each path matches; `kit-setup`'s page `references/settings.md`, Core's README, the README and the page on changing steps name them.
- **Why:** The two reminders had numbers a project could not move: a team that sorts its lessons every day, or never, got the same line as everybody, and a person had only the project's switch. A step that a team does whenever certain files change, a check of its own or a restart, had no place but a sentence in `AGENTS.md` that nothing brings up at the close. Only what a script acts on became a setting. Without a line of ours the hook prints the same bytes as before; five faults planted in the hook each turned a test red; fresh agents turned two wishes, a person's lesson limit and a close step for changed prompts, into the right file and line by `kit-setup settings` alone, 2 of 2. Compared with the kit before, on 50 states of the close, no close goes from no to yes.
- **Files:** `plugins/core/hooks/nudge_learnings_drain.py`, `plugins/core/src/lemmi_ai_kit/settings.py`, `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/scripts/review_weight.py`, `plugins/core/skills/kit-setup/references/settings.md`, `plugins/core/README.md`, `README.md`, `docs/changing-steps.md`, `tests/test_nudge_learnings_drain.py`, `tests/test_settings.py`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every session start with the hook `nudge_learnings_drain` (its two lines, and the message on a line that does not count), the close of every finished task with `close_state.py --finished` (`post-task-review`: the `Project step` lines), and `kit-setup settings`.
- **Adopter action:** none: without a `remind-` line and without `close-steps` the hook and the close print what they printed before, and a project whose switch file is on keeps its 25 lessons, 7 days and 14 days. A new line goes into the team's file once everybody runs a kit that knows it; a kit from before the settings reads no line and says nothing. To go back, delete the lines.

### INFRA-ADDED: the retrospective and the lesson consolidation move into a pack of their own, Learning
- **What:** `session-retrospective`, `learning-consolidator` and the two skills they run, `consolidation-critic` and `hypothesis-validator`, leave Core for the new pack `lemmi-ai-kit-learning`, which Core names in `optionalDependencies`; the session reader `extract_sessions.py` moves to Core's `skills/task-learnings/scripts/`, so saving lessons at a task close works with Core alone. The four skills keep their text but for names, paths and one sentence on where Core's folder is; their new full names are `lemmi-ai-kit-learning:<skill>`. The skill index that an installed Core prints, offers and writes into a new `CLAUDE.md` lists the skills of the packs that come with Core too, although they lie in folders of their own.
- **Why:** a person or a team can switch the retrospective and the consolidation off without losing the rest of Core; until now their descriptions took 2,669 of the 18,630 characters at the heads of Core's skills (14 %) in every session.
- **Files:** `plugins/learning/` (new: both manifests, `README.md`, the four skill folders); `plugins/core/skills/task-learnings/scripts/extract_sessions.py` and its test (moved); both catalogues, Core's manifests, the registry, `manifest.py`, `scaffold.py` and `service_index.py` (the skill index), the reminder hook, the drain guard's two messages, the template `AGENTS.md`, kit-setup's pack table and its words on the index; `README.md`, `docs/faq.md` (new answer), `docs/adoption-guide.md`, `docs/workflows.md` and the other pages that list the packs; the process map `docs/process-map.md`, `docs/changing-steps.md` and `docs/migrating-to-1.6.0.md`; `tests/test_skill_names.py`, `tests/test_learning_pack.py` (new) and the tests that read a moved path.
- **Affected workflows:** session-retrospective, learning-consolidator, consolidation-critic, hypothesis-validator (new prefix); task-learnings (the reader at its new place, and its routed line ends with the install command when the consolidator is missing); kit-setup (recommends the pack).
- **Adopter action:** Update Core first, then install Learning. Claude Code 2.1.331 or newer installs the pack with the next update of Core (a later update of Core does not update it: `claude plugin update lemmi-ai-kit-learning@lemmi`); on Codex or an older Claude Code, update Core, then `codex plugin add lemmi-ai-kit-learning@lemmi` or `claude plugin install lemmi-ai-kit-learning@lemmi`; a project with `enabledPlugins`, permission rules, texts or scripts that use the old `lemmi-ai-kit-core:` names of the four (a `deny` or `ask` rule with the old prefix matches nothing after the update and no message says so), or a call of `extract_sessions.py` by its path, changes them as the FAQ answer "Where did the retrospective and the consolidation go after an update?" lists.

### SKILL-MODIFIED: settings for a team and a person, the command that shows them, and their lines at the close
- **What:** A team sets a few things for everybody in the table `[settings]` of `.ai/team-kit.toml`, a person for all their projects in `~/.lemmi-ai-kit.toml`; the kit's own value counts, then the team's, then the person's, unless the team's `locked` names the setting. Three settings: `small-tasks` (`"short"`, the kit's own way; `"reader"`, every finished task without a spec owes the second reader; `"full"`, that and the full closing review), `risk-paths` (the team's paths whose change owes a second reader) and `locked`. `close_state.py --finished` reads both files of the kit project of the changed files (in a service a team map lists, its team project; inside one repository, a folder with an `.ai/` of its own for the files in it) when it acts. Above the size it prints a `Setting (<project>): …` line for each line that does not count, for `small-tasks = "full"`, for a person's value that differs from the team's, and, in a listed service or a folder inside a repository with an `.ai/` folder of its own, for the team project or the repository whose settings do not count there; `"reader"` and `risk-paths` show as the reason on the `Reader:` line. A setting can only add a reader, never take one away. A line the kit does not know, or whose value it does not take, is named with its file and line and does not count; such a line in the team's file, or a team's file that is a link, no regular file, not UTF-8 or begins with a byte order mark, makes `small-tasks` count as `full` until it is repaired, and a person's file that is no TOML counts in no line. A change of a team's file since the base the size is measured from (`--base`, else where the branch left the default branch, or the task's start record when that is older; committed or not, new or taken away, whatever the task paths name) owes a second reader and makes a reader's report written before it too old; in a team project that is a repository of its own it counts from where that repository's branch left its default branch, so a change made on that default branch and pushed is not seen. Where git cannot tell that base, a change that is not committed still counts and a committed one is not seen (in the task's own repository, `--base` shows it). A new command `settings --project DIR` shows, for the kit project of that folder, every setting with its value, whose it is and what it changes, each line that does not count, and what other files decide; it writes nothing. `kit-setup` gets a fourth mode, `settings`, that shows and changes one by its new page `references/settings.md`; `CONTRIBUTING.md` gives the recipe for a new setting, and the FAQ, the page on changing steps, Core's README, the migration page and `effort-weights.md` say where settings stand and what they cannot do.
- **Why:** A team that wants the kit to work a little differently had no place to say so, a person had no place of their own, and nobody could see the kit's switch files and labelled lines together. The short way for small tasks, which the changes before this one bring, takes checks away: a project that finds it too light needs a brake of its own, without waiting for a new release of the kit. Only what a script acts on became a setting. An agent changed a setting through `kit-setup settings` in five fresh sessions out of five, and another added a new setting by the recipe alone. Compared with the kit before, on 50 states of the close, no close goes from no to yes.
- **Files:** `plugins/core/src/lemmi_ai_kit/settings.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/scripts/review_weight.py`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/kit-setup/SKILL.md`, `plugins/core/skills/kit-setup/references/settings.md`, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `plugins/core/README.md`, `CONTRIBUTING.md`, `docs/faq.md`, `docs/changing-steps.md`, `docs/migrating-to-1.6.0.md`, `docs/working-on-the-kit.md`, `tests/test_settings.py`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** the close of every finished task with `close_state.py --finished` (`post-task-review`: the `Setting` lines and the second reader a setting or a change of a team's file owes), `kit-setup` (the new mode `settings`), and adding a setting to the kit (`CONTRIBUTING.md`).
- **Adopter action:** none: without a `[settings]` table and without `~/.lemmi-ai-kit.toml` the close is as before. A team whose `.ai/team-kit.toml` holds a line below `[settings]` that the kit does not know sees it named, and its small tasks owe the full closing review until it is repaired; any change of that file, `release` too, now owes a second reader at the close. To go back, delete the `[settings]` lines and the person's file.

### SKILL-MODIFIED: post-task-review opens with a short first page for tiny and small tasks, and the whole review moves to references/full-review.md
- **What:** `post-task-review`'s `SKILL.md` is now the page that closes a tiny or small task, in one file under 8,700 bytes. A tiny change (a typo, a comment or formatting that changes no behaviour and that nobody follows as an instruction) is changed, its diff read, and one line `Tiny: <what changed>` said. A small task gets four questions before the first edit (area, blast radius, uncertainty, risk; "not sure" is a yes) and a table: 3 or 4 yes is no small task, a yes to uncertainty or risk, something unknown or a project rule means the plan lines are shown and a yes awaited, else they are shown and the work starts; the plan lines (2 to 5) stand in the reply, with no plan file and no plan review. At its close: a test that fails without the change, the project's checks once, the tests that reach the change, six checks answered in writing (who depends on it, does the diff match the request, which text still promises the old behaviour, which tests, test cases and test plans describe it, what was not looked at, a lesson, with `learnings-file` and `lint learnings` both run with `--project`), a fresh reader where the page's list asks for one (with its brief, its report `.ai/tmp/readers/<slug>.md` and `Verdict: pass`; only a person may waive it), and the closing lines of `close_state.py --finished`. The whole review moves as it stood to `references/full-review.md`, its headings and step numbers kept, so a project rule that names "post-task-review Step 7a" still finds it; only its opening (not for a small task or a tiny change) and its links change, and one sentence says that `${CLAUDE_SKILL_DIR}` in its commands is the skill's folder, which the host fills in on the first page only; a task with a spec, or one whose review a person asks for, goes there even when it is small. A new `references/small-task-case.md` is the short form for one written test case. `task-learnings` runs at the close of every task but a tiny or Small one, and a Small task answers the first page's lesson question and runs no Step 0. `test-planner` sends a Small task to the first page; `references/review-checklist.md` and `references/fresh-context-review.md` point at `full-review.md` where they meant the long text; the workflow card "Review your own finished work" in `docs/workflows.md` and the FAQ's line on how much checking describe the short close. The process map's check that a workflow names each skill it runs reads, beside a skill's `SKILL.md`, each page of its own `references/` that `SKILL.md` links, so the skills the whole review runs count as named.
- **Why:** A person who asks for a one-line fix got the same closing work as one who asks for a new feature: about 215,000 bytes of the kit's text in ten files to read, and 17 steps counted from the texts. The first page is one file, and the steps are 12 with a fresh reader, 10 without, 3 for a tiny change. Agents tried the built page in fresh sessions, a project's old `AGENTS.md` and a new one, a tiny change, a small one that starts at once and the line that switches the short way off; every case held. The change before this one points small tasks to this page and asks for the reader at their close; the two ship together, because either alone points to a page or a line the other brings.
- **Files:** `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/full-review.md`, `plugins/core/skills/post-task-review/references/small-task-case.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/core/skills/post-task-review/references/fresh-context-review.md`, `plugins/core/skills/task-learnings/SKILL.md`, `plugins/core/skills/test-planner/SKILL.md`, `docs/workflows.md`, `docs/faq.md`, `tests/test_pointer_lines_wording.py`, `tests/test_review_core.py`, `tests/test_review_core_test_changes.py`, `tests/process_map.py`, `tests/test_process_map.py`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every task that loads `post-task-review` (before the first edit of a small task and at every close: a tiny or small task follows the first page, every other close and every stop the full review in `references/full-review.md`), `task-learnings` (no run at a tiny or Small close), and `test-planner` (a Small task's written case takes the short form).
- **Adopter action:** none beyond the change before this one: the pointer line it asks an existing project to paste into its `AGENTS.md` leads here, and without that line small tasks stay as heavy as before. A project rule that names a step of the review ("Step 0 through Step 9", "Step 7a") still holds, in `references/full-review.md`; to switch the short way off, the one line in [Migrating to 1.6.0](docs/migrating-to-1.6.0.md).

### SKILL-MODIFIED: a fresh reader at a small task's close, and small tasks point to the first page of post-task-review
- **What:** `post-task-review`'s `review_weight.py` holds one list of who gets a second, fresh reader, as far as a name or the size shows it: a changed path of sign-in or permissions, secrets, money, deletion, a change of already stored data, text that agents follow, hooks, pipeline and deploy, or dependency files; more than 100 lines outside tests; only tests changed. A file in a folder that a line `Prompt folders: <folder>/, <folder>/` of a project's `AGENTS.md` names is text that agents follow, also where git ignores it. A test in a folder `test`, `tests`, `__tests__` or `spec` and a settings file whose only change is its version line are tried on nothing; a test file elsewhere is tried only by its place or role (`.env*`, a folder of stored data, hooks, pipeline and deploy, dependency files, a prompt folder), so `docker-compose.test.yml` owes a reader; a task path that names only files that never count is still tried. `close_state.py --finished` prints one `Reader:` line below the `Size:` line: owed (with the kind and its path, the lines, `only tests` or `not measured`) until the report `.ai/tmp/readers/<slug>.md` in the main checkout (for a service without `.ai/`, in the kit project) ends with `Verdict: pass` and is newer than every changed file, or a person writes `Waived: "<words>" (<date>)`; open, a review promised by someone and not written yet, no verdict, and a report older than the last change are said as such. Any `Reader:` line but a pass or a waiver puts "the fresh reader's pass is missing" first among the reasons, so the last line says `no`; the first note is "finished", or "finished, no reader owed by names and size". A `Size:` line that says more than a small task or could not measure ends `Owed: the full closing review`, and every size that could not be measured owes a reader, a `--repo` that git cannot read too; only tests or uncounted files with one of them committed since the base count 0 lines and print no `Size:` line. With `--finished` the slug must match `[a-z0-9][a-z0-9-]{0,50}`, so a lessons file's stem is one; a file the task deleted is still a task path once its removal is committed, where the base holds it, a file that `--paths` names is aged itself, and a `--base` from which nothing differs could not measure, also where every task path names a file that never counts; a line below the verdict that counts which starts with `Verdict:` or `Waiting for:`, indented or quoted too, makes the report no verdict; without it the line above the last reads `Not checked: size and reader. Add --finished when the task is finished`. The texts send a Small task to the first page of `post-task-review`, where the four questions now stand once: `spec-driven-dev`'s description and Small Tasks, `references/size-detection.md` (with three small tasks from the request to the closing lines), `post-task-review`'s description (use it before the first edit too, and at every completion event but a tiny change's), `effort-weights.md`, `fix-rounds.md`, `review-checklist.md` and `plan-critic`. The kit's own `AGENTS.md` and the `AGENTS.md` template get the pointer line, the pull request template asks for the closing lines and the reader's verdict, the FAQ says what an update does not change, and a new page, `docs/migrating-to-1.6.0.md`, gives the pointer, the prompt folders and the line that switches the short way off. The first page itself comes with the change that follows this one, and the two ship together; until a project's `AGENTS.md` has the pointer and that page has rules for a small task, the sentences above the pointer hold.
- **Why:** A small task closed by its author alone is read by nobody else, and a list of names can say cheaply which ones need a second reader. Replayed on the kit's 82 Small merges, the list asks for a reader for 68 of them: 60 by a file name (51 by text that agents follow), 2 by lines, 6 because only tests changed; 14 owe none. The script's answer matches the rule replayed on the kit's 158 merges 26 to 188, 158 of 158. An `AGENTS.md` an adopter already has is never rewritten, so the short way needs one line there by hand.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_weight.py`, `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/post-task-review/references/fix-rounds.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/spec-driven-dev/references/size-detection.md`, `plugins/core/skills/plan-critic/SKILL.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `docs/faq.md`, `docs/migrating-to-1.6.0.md`, `tests/test_close_state.py`, `tests/test_review_weight.py`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every close that runs `post-task-review`'s `close_state.py --finished` (one more line above the closing line, and a `no` until the reader passes where one is owed), the size of a task in `spec-driven-dev`, and `plan-critic`, which no longer reads a Small task's plan lines.
- **Adopter action:** a project that has the kit already pastes one line into its `AGENTS.md` by hand; no command writes it (`kit-setup refresh` rewrites only its own marked blocks), and until it is there the plan, the yes and the full review that its `AGENTS.md` asks for stay, while the closing command asks for the fresh reader all the same. The line: **Small tasks.** Load the `post-task-review` skill before the first edit of any task. If its first page has rules for a small task, they replace the sentences above for that task; if it has none, the sentences above hold. It goes directly below the last rule on closing, and three looks go with it; a project whose product prompts live in files adds `Prompt folders: <folder>/, <folder>/` and tries it once; to switch the short way off, one line, with no change in the kit. The places, the looks, the try and the switch-off line: [Migrating to 1.6.0](docs/migrating-to-1.6.0.md).

### SKILL-MODIFIED: four questions size a task, and the close measures its lines
- **What:** The size of a task is no longer a count of files. Four questions in `spec-driven-dev`'s `references/size-detection.md` decide, before the first edit, whether a task is small and whether it may start: area (does more than one part behave differently), blast radius (does anything outside those parts break or have to follow), uncertainty (is the cause not shown, or do two sensible ways end differently) and risk (sign-in, permissions, secrets, money, personal data, deletion, stored data, or a change a plain revert does not undo); "not sure" is a yes. Three or four yes is no small task; a yes to uncertainty or risk means a plan and a wait for a yes, also after "fix it"; none means the plan and a start. The score table of `SKILL.md`, without its row for files, is read only after three times yes and tells Medium (0 to 6) from Large (7 or more); its description, its lists of when to activate and the page's edge cases no longer name files, and the eight examples carry their four answers. `post-task-review`'s `close_state.py` gets `--finished` and `--base`: at a task's own close, `--finished` measures the lines changed in the task paths outside tests since the branch left the default branch (`review_weight.py` counts them), and from 300 lines prints `Size: ... more than a small task` above the last line; a spec in `.specs/<slug>/` means no such line. Work of the task already on the default branch counts when a start record of `review_weight.py start` holds this worktree; with no record, `--base <commit before the work>` gives it. What the line cannot measure it says, as `Size: could not measure: ...` with what to give, such as a repository in a task folder that needs its own `--repo`, a folder that cannot be listed, or a change of tests alone, none of them committed; `references/effort-weights.md` section 3 has a table of what the line prints for each repository it measures, and names the one case it cannot see (earlier work merged after the commit a worktree started from: merge the default branch in, then give `--base`). Without `--finished` the line `Not checked: size. Add --finished when the task is finished` stands above the last line. The last line, the exit codes and `review_weight.py start` and `check` print what they printed before. Step 9 of the review checklist gives each `--repo` group its `--base` and the `--finished` of the task's own close, and `multi-service.md` says the team-map line does not change the size. The short way for small tasks (a short close and its plan lines) is not in this change and stays off until the maintainer turns it on in a later change; until then the two sentences of a project's `AGENTS.md` still win: a bug fix that touches more than 1 file gets a plan and approval, and a small task is implemented once the user has asked for the change.
- **Why:** A count of files says little about what a change reaches: a one-line change to a session-token check is risky in one file, and a rename across ten is not. Read on paper on 37 past changes, the old rule (the score, then "more than 1 file" waits) let 8 start, held 11 and sent 18 up to a spec; the four questions let 12 start, hold 17 and send 8 up, and three of the four changes with a known serious mistake, which the old rule let start, now wait. A task sized at the start was never measured at its end, so the close now does it: the script's count matches the rule replayed on the kit's 158 merges 26 to 188, 158 of 158.
- **Files:** `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/spec-driven-dev/references/size-detection.md`, `plugins/core/skills/spec-driven-dev/references/multi-service.md`, `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/scripts/review_weight.py`, `tests/test_close_state.py`, `tests/test_review_weight.py`, `tests/test_learnings_store.py`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** the size detection of `spec-driven-dev` at the start of every task, and every close that runs `post-task-review`'s `close_state.py` (one more line above the closing line).
- **Adopter action:** none; a script of yours that reads `close_state.py`'s output takes its last line, because one line now stands above it.

### INFRA-ADDED: Core counts each Claude Code session by itself, after it ended
- **What:** a new Claude Code hook, `record_session_usage.py`, starts in the background when a session opens (`SessionStart`, `async`) and runs the new module `usage_recorder`. It records each earlier session of the folder, and of the same folder in the repository's other worktrees, that changed after its newest record and was quiet for 10 minutes, one record each in `.ai/usage/ledger.jsonl`, under the task a hand-off or an older record names, else `unattributed`. So a session is counted, closed or not, at the next start in that project; one that went on after its record is counted again, and the newer record replaces the older one for every reader. The sessions of all worktrees go into the ledger of the main folder, also of a worktree that `claude --worktree` made and Claude Code removed. It is on in every project that holds `.ai/`, and `collect = false` in `.ai/kit-usage.toml` switches it off, read only in the folder whose ledger takes the sessions: the main folder, in a team the team project; a line in a worktree or a service is not read (for one person: that line left uncommitted in their own copy). A session also counts again when its helpers, a Workflow's too, wrote after its record, and a start with nothing to count writes nothing. The first start after the update counts every session Claude Code still keeps, by default the last 30 days, in a busy project for some minutes. `task-learnings` Step 0 now only adds the task's name, at a hand-off and at the close of a task with a spec or a hand-off, and a close with neither appends no counts. `usage sweep` double-checks: it also puts a session recorded under no task under its task once a hand-off names it. The session reader no longer counts a value in an array, a glob, a `case` pattern or `[[ … ]]` as a command, so a password in an array is counted under no name at all, and a program's name that holds a `=`, such as `MY-VAR=value`, counts under `_other`; `kitUsage.programs`, `scripts` and `commands` read lower, with no new schema version. Where your team shares its usage (`share = true`), the next hand-off, close, lessons run or sweep shares these sessions too: every session in the team's folders of this month and the last, also one that nobody closed.
- **Why:** a session was counted only at a hand-off, at a close, or by a sweep in a retrospective, and Claude Code deletes a transcript after 30 days by default. In one maintainer's project 24 of 191 sessions were counted at the time and the other 167 only by later sweeps, and a project that runs no retrospective counted nobody who did not close a task.
- **Limits:** not counted: how often hooks ran; sessions in Codex, which does not read `claude-code-hooks.json`; a project where `.ai/`, or a place the counter writes, is a link; a worktree placed outside `.claude/worktrees/` and removed before the next start (the sweep misses it too). The last session waits for the next start in that project, and in a project that only runs short headless sessions (`claude -p`) one long session can hold back the rest until a longer session or a sweep. Claude Code cuts a transcript folder's name past 200 signs, and the counter does not, so such a folder of another worktree is counted only by a start in it; with `CLAUDE_CODE_PROJECT_DIR_NAME` the projects of one configuration count each other's sessions. A word that somebody typed in a command's place is kept as typed unless it has a known form of a token or an address. A leftover of the session reader's folder stays while its project is switched off or git does not ignore its ledger; git ignores it.
- **Files:** `plugins/core/hooks/record_session_usage.py` (new), `plugins/core/src/lemmi_ai_kit/usage_recorder.py` (new), `tests/test_usage_recorder.py` (new), `plugins/core/hooks/claude-code-hooks.json`, `plugins/core/src/lemmi_ai_kit/usage_ledger.py`, `plugins/core/src/lemmi_ai_kit/usage_sweep.py`, `plugins/core/skills/session-retrospective/` (`scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`, `references/kit-usage.md`, `references/extractor-output-schema.md`), `plugins/core/skills/task-learnings/SKILL.md`, `plugins/core/README.md`, `README.md`, `docs/workflows.md`, `docs/changing-steps.md`, `SECURITY.md`, `docs/sharing-usage-with-a-team.md`, `docs/working-on-the-kit.md`, `tests/test_hook_registration.py`, `tests/test_coherence_followup_wording.py`, `tests/test_extractor_token_redaction.py`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, both Core `plugin.json` files
- **Affected workflows:** every Claude Code session in a project with `.ai/` (one background run at its start); `task-learnings` Step 0; `session-retrospective`'s usage sweep and table
- **Adopter action:** if your team shares its usage (`share = true`), tell your members again that every session is now shared; commit `.ai/usage/.gitignore` if it shows up as a new file in a project set up by an older kit; to switch the counter off, put `collect = false` in `.ai/kit-usage.toml`

### INFRA-ADDED: the kit's tests can run side by side, and `tests/affected_tests.py` names the tests one change can reach
- **What:** `pytest-xdist` joins the dev tools: `-n <processes> --dist loadfile` spreads whole test files over several processes, never two tests of one file at once, with one summary at the end. `tests/conftest.py` ends each run with `<n> of <m> collected tests have a result` and turns a run red when a collected test has none. It also sets the environment so that the git a test or a script under test starts runs as on a machine of the pipeline: no global and no system git file, no name or address from the `GIT_AUTHOR_*` and `GIT_COMMITTER_*` variables, `user.useConfigOnly` and no automatic maintenance. The new `tests/affected_tests.py [<base>]` prints the test files one change can reach: the changed tests, those that name or import a changed file or its skill, the test that starts a pack's test that names it, the tests that start `python -m lemmi_ai_kit` when `cli.py` changed, the test of the sync notes when a skill changed, and the marked tests that read every shipped file. It prints nothing, so the whole suite runs, when set-up that tests share, a page of `plugins/_template/`, a file that no test names or a file it cannot read has changed. Its log on standard error names the tip and whether its tree is clean, the base by name and commit, the commit of the script and each file with its reason. `AGENTS.md` gives the command of the last run of one change and a CI-gates item: one change runs the tests it can reach, the pipeline runs the whole suite, nothing merges before `checks` and `newest-python` are green, and a report names both parts. `CONTRIBUTING.md` and `docs/working-on-the-kit.md` point at the script and say how a run side by side counts its tests.
- **Why:** a small change ran all of the kit's tests three times: in the contributor's last run (12 to 15 minutes with 7 processes in the newest runs counted on 2026-12-27, on one maintainer machine), in the run after joining, and in the pipeline (28 minutes in the middle). Replayed over the 184 pull requests merged since #26, the chosen files take 223 s in the middle for the smaller half and 318 s over all, where the whole suite takes 671 s on the same count; 31 of the 184 run the whole suite. Only the first run gets shorter.
- **Limits:** the script reads names and imports, not behaviour, so it can miss a test, and how often is not known. Of eight past failures where only a part of the tests would have run, the chosen tests held the failing one in seven, and the test of the eighth is always run now; eleven faults planted on purpose showed six gaps, all closed. It does not follow a change to a module through `cli.py`, which imports every command, nor a command of two words such as `lint body` to its module, nor to a test of a data file that only a program reads. In one process a test that ends its process with status 0 leaves the run green: only the missing count line shows it. Side by side, it comes out right.
- **Files:** `tests/affected_tests.py` (new), `tests/test_affected_tests.py` (new), `tests/conftest.py`, `pyproject.toml`, `uv.lock`, `AGENTS.md`, `CONTRIBUTING.md`, `docs/working-on-the-kit.md`
- **Affected workflows:** test runs in this repository; nothing that ships in a pack
- **Adopter action:** none

### INFRA-MODIFIED: team map and team project: a clone and a link held as text that the checks could not judge are named
- **What:** `team-project status`: a clone whose `.git/objects/pack` may not be listed is that service's `could not measure` line, and the run goes on to the other services; it ended in a bare `error:` line. A list of files that `core.splitIndex` keeps in two files is not read, and the service's line says that its files were not checked. `scaffold`: a first run makes no `CLAUDE.md` where `AGENTS.md` links to `claude.md` on a disk that ignores letter case; it names an `AGENTS.md` or `CLAUDE.md` that is a link held as text also when the file lacks nothing; where git cannot be asked, it writes nothing into a file that holds just the path of another one. A `.ai/team-rules.md` that is such a link, saved with a line end, stops the run in place of putting the path into the team block. `spec-check --write-baseline` and `brief-check` write no `accepted-findings.json` that git keeps as a link. The dry run of `service-index` reads through a `CLAUDE.md` held as the text of a link. The printed way out of such a text says to note the path, what to write into the new file, and to `git add` it.
- **Why:** each was left open by a review of the team map or the team project: the run ended without an answer for the other services, took a half clone for a whole one, or wrote into, or asked for lines in, a file that git keeps as a link.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_project.py`, `link_text.py`, `scaffold.py`, `service_index.py`, `accepted_findings.py` and `cli.py`, kit-setup's `SKILL.md` and two reference pages, four test files, the build stamps of Core.
- **Affected workflows:** `team-project status`, `scaffold`, `service-index`, `spec-check` and `brief-check` where a baseline is written.
- **Adopter action:** none.
- **Limits:** where git cannot be asked, only `scaffold` leaves such a file, and only one that names a file that is there. The team project's own clone gets no line about a split list. A closed folder in the workspace that was asked still stops `status`. Tried on macOS; the case of a disk that ignores letter case is skipped on one that does not.

### INFRA-MODIFIED: a closed folder beside an extra checkout of the team project no longer stops the team map's answer
- **What:** asked in an extra checkout (a git worktree) of the team project, `team-map`, `team-map --view` and `spec-check` open only the folders that the team map's rows name when they ask whether the folder beside it holds services of its own. In the specs layout one folder there that may not be read ended `spec-check` in `could not measure`, and left `team-map` with `unknown` or `not measured` for the services.
- **Why:** a folder of another name, such as the data folder of a database that runs in a container, can be no service of the map, so it had no bearing on the answer.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_view.py` and `workspace.py`, `tests/test_team_view.py`, the build stamps of Core.
- **Affected workflows:** the team map's lookup and view, and `spec-check`, in a team project.
- **Adopter action:** none.
- **Limits:** a folder under a service's name that may not be read still stops the answer, and so does one in the folder that was given to the run, as in any workspace.

### SKILL-MODIFIED: the clean-up's `refs` counts more forms of a path from an initiative, and its gates stop for a link they cannot follow
- **What:** in the script of `initiative-cleanup`,
  - `refs` with a file of an initiative as the target also counts its path from the initiative with a mark glued before it (`_briefs/T4.md_`, `+briefs/T4.md`, a long dash or an arrow, also behind a word), behind several names that stand for folders (`S/L/briefs/T4.md`) and behind two slashes (`S//briefs/T4.md`). The path is read with its marks and without them, so a folder whose own name holds one (`_drafts/`) counts as before, and a file or a folder around the page of the name with its mark still counts as what the line means;
  - `refs` asks the disk once a run about a name that may stand for a folder, not in each line that holds it;
  - `refs`, `fundep` and `extraction` write out each control character of a line that they print (`\x1b`);
  - `refs` and `fundep` say that they could not measure, exit 2, where the target is a link that leads into a folder this user may not open. Until now they passed a link that nothing names;
  - a removed file without an ending, such as `scripts/run`, is taken for a file where git says it was one, so `refs` after the delete still counts its path from its initiative;
  - behind a `cd`, a path written with two backslashes (`\\host\share`) is no longer asked of the disk, which on Windows asked that machine.
- **Why:** follow-ups of the reviews of these gates. A log of 10,000 lines beside a folder `CI` took 155 s on a busy machine, and takes 8.5 s now; a page that glued a mark before a brief's path got a pass for a file that the next session is told to read; the sweep that follows a delete passed for a removed script without an ending; and a terminal acts on the control characters of a log.
- **Limits:** in a page outside the initiative, `refs` still does not see a file's bare name, a folder two or more levels below its initiative by its path from there (`eval/W4`), a file that lies directly in the initiative's folder behind a name that stands for it (`S/run-log.md`), or the path from `.specs` with a mark glued before it (`_billing/briefs/T4.md_`). The script's `--help` has the list. The Windows case of `cd` is shown by a test that notes what is asked of the disk, not by a run on Windows.
- **Files:** `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`, `tests/test_audit_cleanup_targets.py`, `docs/upstream-sync.toml`, both manifests of the orchestration pack
- **Affected workflows:** `initiative-cleanup` (its `refs`, `fundep` and `extraction` gates).
- **Adopter action:** none.

### INFRA-MODIFIED: three quiet answers of the skill audit, the `GIT_DIR` note and the usage writes
- **What:**
  - `audit-skills` sees two more ways in which Markdown pairs the fences of `CLAUDE.md` otherwise: an opening fence in the block of an HTML tag that ends inside the code block, and a closing fence indented four or more columns past the opening one. It gives its NOTE with the lines it does not judge; below such a closing fence, and below a block that starts in an HTML block, those run to the end of the file, because there the later fences can trade their roles;
  - a relative `GIT_DIR` that names no git folder from the folder the run starts in is also tried from the top of the repository that answered, so a hook that went into a subfolder no longer adds `GIT_DIR is set and is not used` when its own repository answered;
  - `usage append`, `usage lessons`, `usage sweep` and the usage share add `GIT_DIR is set and is not used` to the line of a write made outside every checkout, or made below the top of the checkout that answered while that variable names another git folder. The write is made as before, and the exit code is the same.
- **Why:** a made-up skill name between two such fences passed without a word. Git 2.54 hands a pre-commit hook `GIT_DIR=.git` when `core.worktree` is set or the commit was made with `--git-dir=.git`, and after `cd` into a subfolder the value names nothing, so each of these checks added the note. With only `GIT_DIR` naming the project's git folder, the ledger was written where the project's own git tracks it, and nothing said so.
- **Limits:**
  - `audit-skills` still reads a fence as a fence in an HTML block that opens with `<?`, `<![CDATA[` or `<!` and a letter, or behind a list marker. Outside a list item it also still passes over a closing fence indented four to six columns below an opening one indented one to three, and reads a fence indented four or more as a fence, which Markdown takes for a line of code;
  - the usage write is still made; only a `.git` file makes the project's own git folder answer;
  - a relative `GIT_DIR` of an outer repository, in a hook that went into a nested one, is taken to count from the nested top, and nothing is said;
  - `memory_routing_join.py --list` and `check_report.py` still do not say that `GIT_DIR` is not used.
- **Files:** `plugins/core/src/lemmi_ai_kit/` (`checks.py`, `usage_ledger.py`, `usage_commands.py`, `usage_sweep.py`, `usage_share.py`), `plugins/core/skills/learning-consolidator/scripts/` (`buffer_table.py`, `drain_audit.py`), `plugins/core/skills/flow-mapping/scripts/` (`flow_support.py`, `verify_no_code_change.py`), `tests/test_checks.py`, `tests/test_git_hook_environment.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` (the skill audit), `learning-consolidator`, `flow-mapping`, `session-retrospective` (the usage ledger and share)
- **Adopter action:** none.

### SKILL-MODIFIED: the review script reads the changed names of a code file marked `-diff`
- **What:** in `post-task-review`'s `review_core.py`, section 3 (dependents) reads the same diff as section 7: of the code extensions only, and as text. A changed name in a code file that git shows as binary (`.gitattributes` marks it `-diff` or `binary`, or gives it a binary diff driver) is now listed with its readers. A generated file gives names like any other: code written by hand reads them. A name that only a file git shows as binary gives is searched after the others, so that a large generated file pushes no other name past `--max-symbols`. Sections 3 and 7 now end a diff line at a line feed only, as git does: a form feed or a lone carriage return in a changed line no longer cuts it in two (the bytes of a binary file with a code extension could stop section 7 with `unreadable hunk header`, and a definition behind a form feed gave no name). The search for readers is unchanged: it passes over a file so marked, so a reader inside one is still not listed.
- **Why:** such a file gave no name, and the section said `0 derived` for a change it had not read, while section 2 listed the file as `binary`.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_core.py`, `tests/test_review_core.py`, `tests/test_review_core_test_changes.py`, `docs/upstream-sync.toml`, Core's two plugin manifests.
- **Affected workflows:** every close that runs `post-task-review` on a change to such a file. More names can be derived, so a large regenerated file can pass `--max-symbols` (default 30): the run then says `NOT CHECKED` with the count of the names it did not search and the first of them. A changed body alone gives a name that the cap does not count, so such a file can also add searches.
- **Adopter action:** none.

### SKILL-MODIFIED: three doc pages name the worktrees taken for a listed service's, and the plan review says which plans are finished
- **What:** the pages on a team project now say that two linked worktrees that looked excluded are a listed service's: one that is itself the folder the team map lists, and one of a bare repository kept as that folder's `.git`. They also name one worktree that does not keep its own records: in a repository that is not bare and keeps its git folder elsewhere under the name `.git`, a worktree with no `.ai/` of its own, below a folder that holds one, records its usage in the folder that holds that `.git`. The limits of the path check in `docs/working-on-the-kit.md` now say that an erase-line code is refused like a colour code, and name what passes unsaid before: a home path written with backslashes and no drive letter, and a folder name that holds a bar, an angle bracket or a backtick. `plan-critic` Dimension 4 says how to tell a finished plan from an unfinished one.
- **Why:** run against the code, the old sentences were wrong for those worktrees and for the erase-line code; and the plan review's search lists finished plans too, with nothing to tell them apart.
- **Files:** `plugins/core/README.md`, `docs/working-as-a-team.md`, `docs/sharing-usage-with-a-team.md`, `docs/working-on-the-kit.md`, `plugins/core/skills/plan-critic/references/review-dimensions.md`, `docs/upstream-sync.toml`; a new build stamp in both of Core's manifests
- **Affected workflows:** `plan-critic`; no code and no behavior changes.
- **Adopter action:** none.

### SKILL-MODIFIED: `branch-switch` counts untracked files right when `GIT_LITERAL_PATHSPECS` is set
- **What:** the command Step 2 prints to count untracked files now starts `git --no-literal-pathspecs ls-files`, and the step says why.
- **Why:** with `GIT_LITERAL_PATHSPECS` set, git read the pathspec `:/` as a file name, so the count was 0 however many untracked files there were (0 of 6 in a test repository, git 2.54) and Step 2 then chose the stash command that takes untracked files along. With the glob or the ignore-case setting beside it, git refused the command and the pipe still printed 0.
- **Files:** `plugins/core/skills/branch-switch/SKILL.md`, `tests/test_branch_switch_stash_scope_wording.py`, `docs/upstream-sync.toml`, both Core manifests (build stamp), `.ai/ai-changelog.md`, `CHANGELOG.md`.
- **Affected workflows:** `branch-switch`, Step 2.
- **Adopter action:** none.

### INFRA-MODIFIED: `team-project preflight` finds an address pasted into zsh and the lower part of an SSH2 or PuTTY key file, and no longer stops on a `sed` group or a JavaScript test of an address
- **What:**
  - a value in the query of an address is found also when a `\` stands before the `=`, as zsh writes an address pasted at its prompt (`\?token\=`), two as JSON writes it. The limit that `preflight` printed for it is gone;
  - the END line of an SSH2 private key and the `Private-Lines`, `Private-MAC` and `Private-Hash` lines of a PuTTY key file are refused as a private key block, so a file that has lost the first line of its key is stopped;
  - a group of `sed` in the place of a value in a query, and a JavaScript expression that reads one and ends with `$`, pass: neither is a value.
- **Why:** `preflight` let a value or a part of a key go out in the first two cases, and ordinary code stopped a push in the third.
- **Limits:**
  - a PEM or PGP key that has lost its BEGIN line is still not found;
  - the session report masks an SSH2 or PuTTY key from its first line to its last, as before, and not the lower part alone.
- **Files:** `plugins/core/src/lemmi_ai_kit/leak_check.py`, `secret_forms.py`, `team_project.py` (docstring), `docs/working-on-the-kit.md`, `tests/test_leak_check_queries.py`, `tests/test_secret_forms.py`, `tests/test_team_project.py`
- **Affected workflows:** publishing a team project (`kit-setup`), which runs `preflight`.
- **Adopter action:** none.

### SKILL-MODIFIED: the backup before a branch switch lists every untracked file, also from a subfolder
- **What:** `branch-switch`'s `pre_switch_backup.py` makes `untracked-inventory.txt` of the whole work tree, with names from its top, wherever in the tree it is started. It does so with `GIT_LITERAL_PATHSPECS` set too.
- **Why:** `git ls-files` by itself lists only what is below the folder it runs in, so a switch made from a subfolder left the untracked files above and beside it out of the record, while the script said it saved their names. In a trial repository with four untracked files, the listing made from a subfolder named two.
- **Files:** `plugins/core/skills/branch-switch/scripts/pre_switch_backup.py`, `tests/test_branch_switch_backup.py`, `docs/upstream-sync.toml`, Core's two manifests
- **Affected workflows:** `branch-switch`, its mandatory backup
- **Adopter action:** none.

### INFRA-MODIFIED: the README no longer says what a release brings
- **What:** the README's section "What is new in 1.5.0" and its link in the first navigation line are gone. The section "Update" now links to the releases page, whose notes list the steps after an update, and the team part links to "Not verified" in the adoption guide. The release instructions no longer ask for such a section.
- **Why:** the release notes on GitHub hold the same news, steps and limits, so the README kept a second copy that each release had to write again.
- **Files:** `README.md`, `docs/working-on-the-kit.md`, `CHANGELOG.md`.
- **Affected workflows:** making a release: one text fewer to write.
- **Adopter action:** none. An old link to the README's `#what-is-new-in-150` now opens the top of the page; the news is in the 1.5.0 release notes.

### INFRA-ADDED: a process map of every skill, and a page on changing steps
- **What:** each skill's row in `manifest.toml` gains `phase`, and a workflow's row also `runs`, the skills it runs; new `[[phases]]` rows name the phases and new `[[gaps]]` rows the steps the kit does not have yet. `docs/process-map.md` is written from those rows by `uv run python -B tests/process_map.py` (`-B`, so the command leaves no bytecode in the Core pack), and a test fails when the page and the rows differ or a skill has no valid phase. `docs/changing-steps.md` says how a person, a team and the kit switch a pack or a skill off, add a step of their own or change one, on both hosts, and what does not work yet. The README's "How it works" links the map, and its "Documentation" table both pages.
- **Why:** no page showed every step: on 2026-12-26, 31 of the 50 skills stood neither in the README's table nor in the `AGENTS.md` overview, and no page said which steps the kit lacks.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `plugins/core/src/lemmi_ai_kit/cli.py` (the printed steps of `new-pack`), `docs/process-map.md` (new), `docs/changing-steps.md` (new), `tests/process_map.py` (new), `tests/test_process_map.py` (new), `tests/test_doc_references.py`, `README.md`, `CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `docs/adoption-guide.md`, `docs/authoring-a-pack.md`, `docs/working-on-the-kit.md`
- **Affected workflows:** adding a skill to a pack (its row needs a `phase`) and changing a workflow's steps (its `runs`); the page is written again after either.
- **Adopter action:** none.

### SKILL-MODIFIED: an agent runs the tests a change can reach and leaves the whole suite to CI
- **What:** `post-task-review` gains `references/tests-by-area.md`. Before it calls work done, an agent runs the tests of the affected area, found from the real diff and through every file between, and leaves the whole suite to the project's CI; what CI does not run, it runs once itself, and without CI that is the whole suite. A line `Tests in CI: all | part | none` below the test command in `AGENTS.md` keeps the answer; it counts while no file it names has changed since its date, and a change on that very day counts as changed. Step 0, Step 6 and the report of `post-task-review`, its review checklist, `fix-rounds.md` and `effort-weights.md` point to the page. `kit-setup` writes the line. The test-plan template gets an Affected Area block, which `spec-driven-dev` and `test-planner` name. `orchestrate` and its brief template ask for the tests the joined diff reaches. `test-conventions` says when to run which tests. The adoption guide gains the section "Which tests an agent runs".
- **Why:** Step 6 ran each check command of `AGENTS.md`, and the test command there is usually the whole suite, so a session waited for every test of a project and CI then ran the same tests again after the push. Sessions working mostly on this kit ran the whole suite 651 times in the 18 days to 2026-12-26 (103 hours) for 140 merged pull requests; 160 of those runs were red, so one whole run somewhere stays necessary, and CI or, without CI, the agent's one run before "done" is that run.
- **Files:** `plugins/core/skills/post-task-review/references/tests-by-area.md` (new), `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/core/skills/post-task-review/references/fix-rounds.md`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/kit-setup/SKILL.md`, `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/test-planner/references/design-techniques.md`, `.ai/templates/test-plan.md` and its copy `plugins/core/src/lemmi_ai_kit/assets/ai/templates/test-plan.md`, `plugins/orchestration/skills/orchestrate/SKILL.md`, `plugins/orchestration/skills/orchestrate/references/brief-template.md`, `plugins/python/skills/test-conventions/SKILL.md`, `docs/adoption-guide.md`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every close that runs `post-task-review` (Step 6 runs fewer tests where CI runs the rest), `kit-setup` and its refresh, the test plans of `spec-driven-dev` and `test-planner`, a wave of `orchestrate`, and the Python pack's test runs.
- **Adopter action:** run `/lemmi-ai-kit-core:kit-setup refresh` once in each project to write the line `Tests in CI:`; to keep the old way, write at the end of `### Project rules` in `AGENTS.md`: "Before any change is done, run the whole test suite here, whatever the line `Tests in CI:` says."

### RELEASE: `1.5.0`
- **What:** the release tag `1.5.0` on the merge commit of the pull request that brings this entry. The packs, the package and the tag all say `1.5.0`. It holds
  the changes since the tag `1.4.0`, among them 111 pull requests, #129 to #226, #228 to #234 and #237 to #242:
  team projects with the `team-project` command and the `team-progress` and `team-docs` skills, repairs to checks that passed wrongly, the clean-up gates,
  the close line and the review script among them, and changes to the Prior Art pack.
  Also in it: the session report masks a password in quotes; the clean-up gates follow a path to where it leads and never pass
  beside a file they could not open; the line on a damaged team map says what helps; links that git wrote as text files are read as links; `team-project status`
  no longer calls an unfinished clone ready; and the stacked pull request page gives `gh stack link` its base.
  And: a new README with pages for the workflows and the practices; the bundled file search is FFF v0.12.1; a service whose `.ai/` holds only working files sends its new
  lessons to the team project; the clean-up's `refs` counts a single file named by its path from an initiative; and each note of the sync record is a list of dated entries.
  `git log 1.4.0..1.5.0` lists their commits and `git diff 1.4.0 1.5.0 -- CHANGELOG.md` the entries they added. The release owner tags that
  commit the same day, once CI's push run on it has passed at its first attempt and no tag `1.5.0` exists yet
  ([the release standard](docs/working-on-the-kit.md#release-standard)); if the pull request is merged on a later day, this entry moves under that day first.
- **Why:** an adopter installs a release, and 1.4.0 has none of the team project's steps: the docs ask a team for a release later than it.
- **Files:** `pyproject.toml`, `uv.lock` and both host manifests of each of the six packs take the new version; the release notes link this file and the
  commits since `1.4.0`.
- **Affected workflows:** all, on the next plugin update.
- **Adopter action:** update all packs together; a team moves every member first; look for passwords that an earlier version wrote into a session report you kept or, since 1.3.0, into the usage records, a team's shared ones among them (the entry "the session report masks a password that stands in quotes behind its name" of 2026-12-27 says where and in which order to remove them); where `.ai/team-kit.toml` says `release = "1.4.0"` (a team project set up from `main` before this release), the lead (1) sets `release = "1.5.0"` there and (2) runs `service-index --write` or kit-setup's workspace mode again, then commits and pushes (by a pull request where the team project is on its host already), because after the edit alone the team block still reads 1.4.0; with a specs repository each member then pulls and runs `team-project parent-claude --write` once on each machine; a team map made with 1.4.0 needs workspace mode run again; in a service that the team map lists and whose `.ai/` holds only working files, make `.ai/learnings/` before you update if its lessons must stay there; run the gates of a clean-up that is planned and not yet carried out again; a Prior Art catalogue made before this release needs `ran:` or `not run` on each `have` and `better` row; do the `Adopter action` of the entries since `1.4.0` that fit you; to move a pinned install, follow [Stay on a numbered release](docs/adoption-guide.md#stay-on-a-numbered-release), whose first step erases each pack's saved options and data

### INFRA-MODIFIED: the README is written for somebody who meets the kit for the first time, and the details have pages of their own
- **What:** the README has about 4,800 words where it had about 10,000. Its first screen says what the kit is, how to try it, how to undo that and which files a first request leaves. A new section says what 1.5.0 brings, what to do when you update, and what nobody has tried yet. The rest moved:
  - the card of each workflow stands in the new `docs/workflows.md`, and the table of practices with their sources in the new `docs/patterns.md`;
  - the two prompts for a team and the picture of the layouts stand in `docs/working-as-a-team.md`; how a change on each level reaches people, what `gh` is needed for, and the picture of who owns which file stand in `docs/adoption-guide.md`; the comparison with a folder of prompts stands in `docs/faq.md`;
  - `docs/working-as-a-team.md` says that for the move from 1.4.0 to 1.5.0 the members of a team go first, and at later releases the lead;
  - each heading of the old README is still a heading, or left its anchor where the text or a link to it now stands. The project prompt between its markers is unchanged.
- **Why:** the first step stood below a long list, and the README explained each workflow, layout and exception in full before a reader knew whether they needed it. Checking each card against its skill also found statements that were behind: Prior Art's install lines were called untried, a skill was said to load always by itself, the claims were said to be tests, and several flows left out a step where the agent stops for you.
- **Limits:** the Claude Code install lines ran on 2026-12-27, on macOS, with Claude Code 2.1.357. No Codex command was run for this change, and the team prompt has not been tried yet. No test compares a card's flow with its skill.
- **Files:** `README.md`, `docs/workflows.md` (new), `docs/patterns.md` (new), `docs/working-as-a-team.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, `tests/test_doc_references.py`, `CHANGELOG.md`
- **Affected workflows:** none; no skill, program or hook changed
- **Adopter action:** none

### INFRA-MODIFIED: each note of the upstream-sync record is a list of dated entries, one entry a line
- **What:** `docs/upstream-sync.toml` holds each skill's `note` as a list of strings, one dated entry a line, in place of one string. The loader in `tests/upstream_sync.py` reads both forms: `SkillRow.note` is the entries joined by one space, as the one string was, and `SkillRow.note_entries` gives the entries; an empty note, and an empty, blank or non-string entry, is refused, naming the skill. `tests/test_upstream_sync.py` fails on a list note laid out otherwise, and on a string note beside list notes. `tests/upstream_sync_note_entries.py` makes the conversion: it cuts each string note before every `Local override, <date>` and `Carried <date>:` that starts a sentence, and writes only after checking that each note's entries, joined by one space, equal its old words, and that no other line changed; it writes nothing when a comment stands among a note's lines. The record's header comment and `docs/working-on-the-kit.md` say how to add an entry and how to settle a conflict on a note: each sentence of either side once, an entry that one side changed once as changed, then a word check, never one side.
- **Why:** two branches that each appended a sentence to one note conflicted on the whole line, rebuilt by hand at each join; the longest note held more than 35,000 characters. Two branches that each append an entry now conflict on those two lines, and keeping both, ours then theirs, is the merge. The longest entry holds 4,743 characters.
- **Limits:** a branch from before the list form still adds to a one-line string: its join with main conflicts once on the whole note, and is resolved by appending its sentence as one entry. A sentence that names a dated override inside an entry is not cut there, and no order of dates is checked: entries keep the order they were written in. No test sees a sentence lost in a merge: the settling rule and its word check are written down, not run.
- **Files:** `docs/upstream-sync.toml`, `tests/upstream_sync.py`, `tests/test_upstream_sync.py`, `tests/upstream_sync_note_entries.py` (new), `tests/test_upstream_sync_note_entries.py` (new), `docs/working-on-the-kit.md`, `CHANGELOG.md`
- **Affected workflows:** syncing from upstream, and landing a patch to an upstream-origin skill; nothing that ships in a pack
- **Adopter action:** none

### SKILL-MODIFIED: `refs` of the clean-up counts a single file that a page names by its path from an initiative it names
- **What:** in the script of `initiative-cleanup`,
  - `refs` with a file such as `.specs/billing/briefs/T4.md` as the target counts `briefs/T4.md` in a file elsewhere that names the initiative: as a whole word of its text ("Spec: `.specs/billing/`"), or in its own path (`tasks/BUG-billing.md`, `.ai/handoffs/<date>-billing.md`, `docs/billing/a.md`). The path may stand behind a name in capitals or in angle brackets that stands for the folder: `S/briefs/T4.md`, `<spec folder>/briefs/T4.md`. The plain path does not count where it leads to something else from a folder around that file, such as the page's own `briefs/T4.md`; behind such a name it counts there too;
  - where the page also names another initiative that holds a file of that path, or a `.specs` folder around the page holds a copy of the file, a line of its own below that one says `[the page may mean .specs/mail/briefs/T4.md instead: it names that initiative too]`. Asked for either of them, `refs` stops at that line, because no text shows which is meant. Step 5.5a has a third exception for such a line, and for one that means a copy elsewhere or any other file: a person opens the page, and only where the line means the other file and not this one does the plan write it as expected;
  - what the plan writes for an expected line, also for the settled record of a brief and under `inbound refs` in the template, is the number of such lines and no file's name, which `coverage` would take for a row of that file; only `goes too: <file>` names one, which has a row of its own.

  `fundep`, `extraction` and a folder as the target of `refs` answer as before. In the entry of 2026-12-27 on the clean-up gates, the limit on a single file that a hand-off or a task file names from inside its initiative holds only for the forms under Limits here.
- **Why:** a hand-off says "Spec: `.specs/billing/`" and further down "run `briefs/T4.md`". `refs` answered 0 references for that brief, so a person removed what the next session was told to read, and git brings back no file of a `.specs/` that it does not hold.
- **Limits:** in a trial on one project's spec folder, 74 of 598 new stops, about one in eight, were for a file that the page did not mean: 60 for a copy of it in a `.specs` folder that does not lie around the page, which the answer does not show, and 14 for another initiative's file, which the answer names. In a page outside the initiative, `refs` still does not see a file's bare name (`T4.md`, `S/T4.md`); the path of a file from its initiative where the page does not name the initiative, names only a page of it (`tasks/BUG-billing.md` in its text) or writes it in other letter case; such a path that begins with `../` or has a folder with a blank in its name, or stands behind `.../`, the initiative's own name in brackets, a name that a file, a folder or an initiative there has too, or any stand-in but a name in capitals or in angle brackets (`s/`, `Spec/`, `{S}/`); such a path in other letter case, as `_briefs/T4.md_`, between `~~`, with braces, with a folder whose name holds a sign that ends a path, or at the start of a file with a byte order mark; once the file is gone, one without an ending (`bin/run`); the rest of that path where the page names a deeper folder (`.specs/<initiative>/eval/`, and further down `W4/x.md`); an initiative named in a link with `%`, written in the decomposed Unicode form or lying deeper than `.specs/<initiative>`; a file of a spec folder that is not called `.specs`; and a folder behind such a name (`S/eval`) or, two or more levels below its initiative, by its path from there (`eval/W4`). Search for the name by hand, as Step 4b does. Not tried on Windows.
- **Files:** `plugins/orchestration/skills/initiative-cleanup/SKILL.md`, `plugins/orchestration/skills/initiative-cleanup/references/output-templates.md`, `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`, `tests/test_audit_cleanup_targets.py`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `initiative-cleanup`, Steps 4b and 5.5a
- **Adopter action:** run `refs` again for each single file of a clean-up that is planned and not yet carried out: it may stop where it passed

### INFRA-MODIFIED: the bundled FFF file search is v0.12.1
- **What:**
  - the six binaries in `plugins/core/vendor/fff/` are those of the upstream [v0.12.1 release](https://github.com/dmtrKovalenko/fff/releases/tag/v0.12.1), unmodified, with `SHA256SUMS` and the vendor record to match. They take 69 MB of the plugin payload, where v0.10.6 took 78 MB;
  - the tool names `find_files`, `grep` and `multi_grep` are the same. `grep` returns up to 100 lines a page, where it returned 20, and the tools take new optional fields, among them `path`, `case` and `definitions_only`;
  - the server's instructions to the model and the descriptions of the three tools are upstream's new, shorter ones (the instructions are about 1,400 characters, where they were about 3,800). The new input fields add about as much text as the shorter wording saves;
  - the server now sizes `--max-cached-files`, how many files' content it keeps in memory, from the number of files it scans, where the number was 30,000. Core's launcher does not pass the option.
- **Why:** upstream fixed two ways a search could miss matches: `multi_grep` could drop a pattern with no pair of ASCII letters, such as a Cyrillic word, beside a pattern that has one, and a file that turned binary or empty while the index was built could hide the other files of its group. The first was reproduced here on macOS ARM64: with a Cyrillic word in one file and an ASCII word in another, `multi_grep` with both patterns returned only the ASCII line on v0.10.6 and both lines on v0.12.1. The second was read in v0.10.6's source and not reproduced.
- **Files:** `plugins/core/vendor/fff/` (six binaries, `SHA256SUMS`, `README.md`), `tests/test_fff.py`, `plugins/core/README.md`, both Core manifests.
- **Affected workflows:** file search in every project with Core.
- **Adopter action:** none

### INFRA-MODIFIED: a service whose `.ai/` holds only working files sends its new lessons to the team project
- **What:**
  - the kit project's rules pass over an `.ai/` folder whose every entry is `tmp`, `handoffs`, `retrospectives` or `tasks` (a `.DS_Store` aside). In a service the team map lists, and in a linked worktree of one, new lessons, usage counts and session reports then go to the team project, and the hooks follow its switch files, as in a service with no `.ai/`. An empty `.ai/`, one that cannot be listed and one with any other entry, `usage`, `consolidation-gates` and a lessons folder among them, count as before. The support CLI, the six hooks and the two skill scripts give one answer.
  - the same holds for a folder inside a repository, such as `apps/web` of a monorepo, whose `.ai/` holds only working files, when a folder above it up to the repository's top holds an `.ai/` of its own: its lessons and usage go to the nearest such folder, the monorepo's top, and that folder's hook switches reach the sessions started in it, so a shell guard switched on at the top now refuses their calls too.
  - `learnings-file` adds a line on stderr when it passes such a folder over, after the `kit project:` note: `passed over: <service>/.ai holds only <names>; this lesson goes to <kit project>: ...`, which names the folder in which `.ai/learnings/` keeps the lessons in place, in a linked worktree the worktree's own, and says to move a lesson the session already wrote to the file named then.
  - the compaction card reads the folder the session started in first and its kit project last, as a linked worktree reads itself and its main worktree first. So in such a service, and in a linked worktree of one, the team project's switch, notes and records come last, and a note or record in the service is still found. Switched off, it now lists each `.ai/` it meets, to tell whether it holds only working files: once, but in a linked worktree the main worktree's up to twice; where the kit project is another folder, it opens that folder's switch file after the start folder's.
  - a repository that no team map lists keeps its lessons with such a folder, but meets the stops of one with no `.ai/`: where the folder holding it shows a team, which an `.ai/` there does with no team map at all, a folder beside it or a team map there that cannot be read stops `learnings-file`, `lint learnings` and `session-retrospective`'s extractor with exit 2, turns its close line to `Safe to close: no - kit project unknown`, and leaves `usage append` recording nothing.
  - the team block's line on where a service's session keeps the kit's files names an `.ai/` of working files as none of its own, and lets a session make one when the person asks to keep the service's lessons in it.
  - the header of the kit-project block in the eight standalone copies names no count.
- **Why:** a folder nobody set up kept a listed service's lessons, which the team then never read: the first step of a task (`review_weight.py start` without `--record`) makes `.ai/tmp/`, and of four real services measured one held only `.ai/tasks/`. The first lesson sealed the mistake, because `learnings-file` creates `.ai/learnings/` where it picks.
- **Limits:**
  - a personal repository that has a service's name loses the protection a stray `.ai/tmp/` gave it by accident; `team-project status` shows it as `present, other remote` when the map's row gives a Clone URL, and as `present` when it gives none.
  - notes, reports and records already in such a service's `.ai/` are no longer read where the kit project is read: with the team's nudge on, a report in the service's `.ai/retrospectives/` counts as none and the nudge asks for a retrospective, and `session-retrospective`'s 7-day check looks in the team project only. The compaction card still reads the service first.
  - a service set up with the kit on one branch only sends its lessons to the team while another branch is checked out; an `.ai/` emptied of its last working folder counts again (delete `.ai/` itself); a folder already sealed by a first lesson or usage record stays the service's.
  - until every member has updated, the lessons of one service go to two places.
  - other folder names, such as `.ai/notes/`, still keep the lessons in the service; whether a session passes the line on to the person, and moves a lesson it already wrote, is not tested.
- **Files:** `plugins/core/src/lemmi_ai_kit/workspace.py`, `cli.py`, `service_index.py`; the kit-project block of `plugins/core/hooks/gate_learnings_drain.py`, `gate_shell_prefix.py`, `nudge_learnings_drain.py`, `remind_memory_lessons.py`, `remind_readme_reads.py`, `reorient_after_compact.py`, of `plugins/core/skills/post-task-review/scripts/close_state.py` and of `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`; `docs/sharing-usage-with-a-team.md`, `docs/working-as-a-team.md`, `docs/adoption-guide.md`, `docs/faq.md`, `SECURITY.md`, `plugins/core/README.md`, `plugins/core/skills/kit-setup/references/workspace-mode.md` and `team-project.md`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/session-retrospective/SKILL.md`, its `references/kit-usage.md` and `references/extractor-output-schema.md`, `plugins/core/skills/learning-consolidator/references/consolidation-actions.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/learnings/README.md`; tests `tests/test_kit_project.py`, `test_learnings_file.py`, `test_reorient_after_compact.py`, `test_team_project.py`
- **Affected workflows:** every Core hook that reads `.ai/` files; `task-learnings` through `learnings-file`; `post-task-review`'s close line; `session-retrospective`; `learning-consolidator`'s drain gate; `kit-setup` in workspace mode
- **Adopter action:** in a service that the team map lists and whose `.ai/` holds nothing but `tmp`, `handoffs`, `retrospectives` or `tasks`, new lessons and usage counts now go to the team project and the hooks follow its switches; to keep them in the service, make the folder `.ai/learnings/` there, and in each linked worktree, before you update. Otherwise move the notes and reports already in its `.ai/handoffs/` and `.ai/retrospectives/` to the same folders of the team project, where the nudge and sessions now look. The same holds for a folder inside a monorepo, such as `apps/web`, whose `.ai/` holds only working files: its lessons, usage and hook switches are now those of the monorepo's top when that holds an `.ai/` of its own; make `.ai/learnings/` in it to keep them apart. In a repository no map lists whose `.ai/` holds only working files, where the folder holding it holds `.ai/` or a team map, a folder or team map beside it that cannot be read now stops `learnings-file`, `lint learnings`, the extractor and the close line, and `usage append` records nothing; make `.ai/learnings/` in it, or let the folder be read. The team block changes: `team-project status` names a block written before as not current, or, where `CLAUDE.md` is committed, as holding another text, until the team map is written again with kit-setup's workspace mode. Such a folder need no longer be deleted by hand, as the entry of 2026-12-23 ("a task started in a service of a team project keeps its weight record in the team project") asks, unless it holds `usage` or `learnings`.

### INFRA-ADDED: a test fails when a patch to an upstream-origin skill has no later note in the sync record
- **What:**
  - `tests/test_upstream_sync_notes.py` fails when a commit changes a file in the folder of a skill whose row in `docs/upstream-sync.toml` says `upstream-origin`, and no commit that changes that skill's row is the same commit or a descendant of it. It judges by ancestry, not by date, so a note written on a branch that never saw the fix does not cover it;
  - a row changes when it differs from the row in every parent. A note that only changes form is no change, and an empty `base` reads as the pin, so a sync that moves the pin covers every row without a `base` of its own;
  - a commit that only moves a skill's folder from another `skills/` folder, every file unchanged, is dropped, and the test keeps it in its result;
  - the failure lists each commit with its skill, date and subject, and names both remedies: a dated `Local override` entry for a kit patch, in a later commit, and a dated `Carried <date>: <upstream ref>` entry for upstream text carried by hand while the pin stays put;
  - `docs/working-on-the-kit.md` names the test where it said that none checks the note. `docs/syncing-from-upstream.md` says to read a skill's note where its three-way merge conflicts, and that a carry adds a `Carried` entry to each carried skill's note.
- **Why:** nothing checked the note. At main `e9ce9358` (2026-12-26), 9 commits to two upstream-origin skills had no note after them, 2 in `parallel-deep-research` and 7 in `spec-driven-dev`; the test reports exactly those 9 there.
- **Limits:**
  - it cannot see whether a later entry describes the change, since an entry about another change covers it too, so the landing step still re-reads each note beside the final diff;
  - nor uncommitted work, the changelog, history before a folder took its current path, whether a sync carried a patch, or whether a commit was a kit patch or a carry;
  - it needs the full history and fails on a shallow clone. A branch that forked before main's later note for a skill reports it until the branch is joined with main.
- **Files:** `tests/test_upstream_sync_notes.py` (new), `docs/working-on-the-kit.md`, `docs/syncing-from-upstream.md`
- **Affected workflows:** a patch to an upstream-origin skill; a sync or a carry from upstream
- **Adopter action:** none

## 2026-12-27

### INFRA-MODIFIED: `audit-skills` prints each SKILL.md's lines and characters
- **What:** `audit-skills` prints one INFO line for each SKILL.md: its lines as `wc -l` counts them and its characters (of the text as read, so no byte-order mark and no CR of a CRLF ending). It is information only: there is no new cap, and no exit code or finding count changes.
- **Why:** a page at the 500-line cap could still grow, and the audit printed a size only for a page over the cap. When this was built, 13 of the kit's 50 skill pages stood at 498 to 500 lines, with 21,002 to 44,486 characters.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `tests/test_checks.py`, `tests/test_cli.py`
- **Affected workflows:** every skill that runs `audit-skills`: its INFO section has one more line for each skill.
- **Adopter action:** none

### SKILL-MODIFIED: plan-critic no longer remarks on a risk that names no check
- **What:** The `Covered by` row of plan-critic's design table now asks one question: could each check the plan names for a risk row fail if its mitigation broke? The check is read wherever the plan names it, with or without a `Covered by` column. A row with no check, an accepted risk and a table without that column raise no finding by themselves. The one finding stays Minor and report-only, one per document, and its trial is dated from 2026-12-09.
- **Why:** The row's other half was on trial from 2026-12-06 and found nothing useful: in the first five reviews that raised it, 0 findings were a real gap, 3 were true but changed nothing and 2 were noise (one reader's judgement).
- **Files:** `plugins/core/skills/plan-critic/references/dor-tables.md`, `plugins/core/skills/plan-critic/references/finding-format.md`, `docs/upstream-sync.toml`, `.ai/improvement-hypotheses.md`, `.ai/ai-changelog.md`, both Core `plugin.json` files.
- **Affected workflows:** plan-critic reviews of a spec's `design.md` or a Medium `spec.md`. The column stays in the design template.
- **Adopter action:** none

### SKILL-MODIFIED: the search for the old wording has one home, and the other pages point to it
- **What:** `post-task-review`'s `references/rule-text-review.md` gains the section "Searching for the old wording": when to search (a change that rewords, corrects, renames or removes text that people or agents act on), where (the whole tree, untracked files, the ignored folders of specs, plans and briefs, and every unit of a batch), what (the old text by its wording family across line wraps, after a control, and each name and id that stands for it) and what to do with each hit. The pages that said part of it now point there and keep only their own case: in `post-task-review` the remedy and batch lines of the same page, two items of `review-checklist.md`, the reader's sweep in `fix-rounds.md`, and the rename and summarizer sweeps of `SKILL.md`; C5 of `consolidation-critic`; the sweep on a changed decision in `orchestrate`'s `references/dispatch-gates.md`; the plan sweep of `stacked-pr-planner` and its trigger for a reworded message; and the bullet on reworded printed lines in this repository's maintainers' guide.
- **Why:** at `e54ffd79` the rule stood in 13 places with three methods (the whole pack; every tracked file with whitespace collapsed; the old wording and the names that stand for it), so a change to one left the others saying something else. A line-based search for "old wording" missed one of the 13, which a line wrap split.
- **Files:** `plugins/core/skills/post-task-review/` (`SKILL.md`, `references/rule-text-review.md`, `references/review-checklist.md`, `references/fix-rounds.md`), `plugins/core/skills/consolidation-critic/SKILL.md`, `plugins/orchestration/skills/orchestrate/references/dispatch-gates.md`, `plugins/orchestration/skills/stacked-pr-planner/` (`SKILL.md`, `references/layer-triggers.md`), `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, the two `plugin.json` stamps of Core and of Orchestration, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** `post-task-review`, `consolidation-critic`, `orchestrate`, `stacked-pr-planner`
- **Adopter action:** none

### SKILL-MODIFIED: a shell call that writes a file counts as a write beside a redirect, and the kit's pages say how an install fills the plugin cache
- **What:**
  - `parallel-session-safety`, `references/shared-index-protocol.md` 12l: a dirty path is attributed to a session from its own dated start record or from a call in its transcript that wrote the path. A new paragraph says how to find such a call: search the Bash commands of the sessions and their sub-agents, beside their Write and Edit calls, for the file's name, and take its folder from the call's `cd` or working folder; print the time, the tool and the write form, never the command; a call that only reads proves nothing, and a sweep over a folder names only a candidate;
  - `orchestrate`, `references/reading-returns.md`: the check that a read-only worker wrote nothing lists `cp`, `mv`, `tee` and the calls that edit in place (`sed -i`, `perl -i`, a Python script that writes) beside redirects;
  - the kit's `AGENTS.md`: an install copies the working tree only from a marketplace added from a local folder; one added from GitHub fills the cache from `main` or the tag it was pinned to, so an edit reaches it once merged, and a pin once released under a new tag. Under the rule that keeps sources anonymous, "a consumer project" names nobody and may stay;
  - `docs/working-on-the-kit.md`: a reader that answers exit 2 for a file it cannot read catches `UnicodeDecodeError` beside `OSError`, and `errors="replace"` is no cure;
  - `docs/authoring-a-pack.md` cites `671ee40b`, the commit a fresh clone holds, in place of `386a507`.
- **Why:** a check that read only redirects and Write and Edit calls missed files written by `sed -i`, `cp` or a script: in a trial on a file whose writers were known, every write went through Bash and none through a Write or Edit call. `AGENTS.md` said that an install copies the working tree, which is false for a marketplace added from GitHub. A reader that caught only `OSError` ended in a traceback with exit 1 on a UTF-16 file, and with `errors="replace"` the same file read as one with no rows and the check passed.
- **Limits:**
  - a script that builds the path from parts shows no write form, so its writer stays "owner unknown";
  - the fault the guide names in `review_core.py --matrix` is not repaired here; the session that holds that file takes it.
- **Files:** `plugins/orchestration/skills/parallel-session-safety/references/shared-index-protocol.md`, `plugins/orchestration/skills/orchestrate/references/reading-returns.md`, `AGENTS.md`, `docs/working-on-the-kit.md`, `docs/authoring-a-pack.md`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `.ai/improvement-hypotheses.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `parallel-session-safety` (who made a dirty path), `orchestrate` (whether a read-only worker wrote anything)
- **Adopter action:** none

### SKILL-MODIFIED: a fidelity reader of a lessons clean-up takes about 35 promoted entries, not 70
- **What:** `consolidation-critic` C6 and the consolidator's delegated promotion spawn one fresh reader per about 35 promoted entries. C6 gives the measurement as the reason for the size, where it advised smaller packs for costly cases.
- **Why:** in the one drain that compared two sizes, readers with about 65 entries a pack missed gaps that packs of about 33 then found: 68 more in the 195 entries read only once, 17 of which would have misled a session. It stays a starting value from one comparison. A large drain now needs about twice as many readers.
- **Files:** `plugins/core/skills/consolidation-critic/SKILL.md`, `plugins/core/skills/learning-consolidator/references/consolidation-actions.md`, `docs/upstream-sync.toml`, both Core manifests.
- **Affected workflows:** the fidelity read of `consolidation-critic` and the delegated promotion of `learning-consolidator`.
- **Adopter action:** none

### SKILL-MODIFIED: the page of fixture traps opens with a table that says which section to read when
- **What:** `post-task-review`'s `references/fixture-design.md` has a table under its opening: for each numbered section (1 to 19, and 11a), the situation it is for and a link to it. No section text changes.
- **Why:** a session that needed one part of the page had to load all of it (647 lines at e54ffd79), because nothing at the top said which part was for what.
- **Files:** `plugins/core/skills/post-task-review/references/fixture-design.md`
- **Affected workflows:** `post-task-review`
- **Adopter action:** none

### INFRA-MODIFIED: a test run started in the kit's repository removes its own `--basetemp` folder when it ends green
- **What:** `pyproject.toml` sets `tmp_path_retention_policy = "failed"`, so pytest removes the folder of each test that passed, and a new root `conftest.py` removes the whole folder after a green run, or after any run under `none`. The test commands in `AGENTS.md` and `docs/working-on-the-kit.md` no longer end in `&& rm -rf`. Without `--basetemp`, a green run now removes its default folder too, where pytest kept the last three.
- **Why:** removing the folder in the command that ends green was a written rule and nothing more. A count on 2026-12-27 found 683 leftover folders holding 66.9 GB on one machine, most of them made by the kit's own suite. pytest never removes a folder that `--basetemp` names, and with one given its `none` setting removes nothing, although its documentation says it removes after each test (read in the source of 9.1.1, tried on 9.1.1 and 9.2.0).
- **Limits:** a red run keeps the folders of its failed, skipped and xfail tests and the shared ones: 756 MB after the whole suite with 34 tests failing. A run that is killed keeps what had not been removed yet. A file that something else writes into the folder, a `--junitxml` report for one, goes with it on green. Not tried on Windows.
- **Files:** `conftest.py` (new), `tests/test_basetemp_cleanup.py` (new), `pyproject.toml`, `AGENTS.md`, `docs/working-on-the-kit.md`
- **Affected workflows:** test runs in this repository; nothing that ships in a pack
- **Adopter action:** none
### SKILL-MODIFIED: lessons from a consumer project's sessions, in 36 skills of ten packs, the seeded templates and the kit's pages
- **What:**
  - Core, `post-task-review`: work done after the last review (a fix, lesson, push or merge) is a completion event, as Orchestration's `initiative-planner` now says too. The report of the full review (`references/full-review.md`) opens with section 0, filled in last, which holds the close line above the Step Inventory, and the inventory gains a row for each step of the workflow skill that governed the task. Step 0 runs logic that moved on its old and its new source, a commit id that a record cites is checked against the pushed head, a red gate is compared with what the unmodified base shows (section 8 of `references/reading-gate-output.md`), and a text that sessions will obey gets a reader who obeys it, with at most two rounds for a document (2f of `references/fix-rounds.md`);
  - Planning, `spec-driven-dev`: the review's start is recorded before the task's first file. Step 1.6 checks a request's premises in the code; before planning a fix that would disable, delete or reset what the person relies on, it asks in one line, in a Small task too. A gate asks in the person's words, reads the free text of every answer, and can be handed over to a panel that is given the code (without Orchestration, to one such reader). Execution lanes have run on two real features and gain a join over a stack of layers, and a change row that moves a default, a rule or a term sweeps the whole spec folder;
  - Core, `plan-critic`: run 2's fresh reader reads every gate of a Large spec, with a diff auditor beside it after fixes that rewrote whole sections, and a reader who argues against the recommendation of a decision record. cite-check's reading tasks go to the git-ignored `.ai/tmp/`, and a multi-service spec is checked from the workspace root or once per tree. A stated `none, fix forward` answers the rollback question, and Dimension 4 asks who reads what a change touches;
  - QA, `test-planner` and `requirements-review`: a reconciliation check expands ranges of ids, a test-first case already passing on the base shows red on its control, and a capture of today's behaviour comes with a mutant that shows it can see a change. At the stop of a requirements review the person may settle a finding, which is then `approve` with a `Rewrite` and an `Answer`;
  - Learning, `session-retrospective`, `learning-consolidator` and `consolidation-critic`, with Core's `task-learnings` and `ai-changelog`: a retrospective that the user asked for asks at its start whether it may commit its records on that branch, and asks once before its kit report goes to the maintainers. Above 100 entries in the learnings store the drain is put to the operator once, as a decision with its price, and the answer is logged as a `CONSOLIDATION` entry with `Drained: 0 entries`. A refusal by the client is tried again on the current build before a rule rests on it, and a new do-not is read against the commands of the mandated skills;
  - Core, `kit-setup`: a new page, `references/updating-plugins.md`, updates every install of every pack, Core first, says which build the user will get, offers each pack that is not installed, and reports what came and what it asks of the project. The README, the adoption guide, the FAQ and the working guide point to it;
  - Operations, `analyze-logs` and `flow-mapping`, with Core's `ai-docs-lookup` and `branch-switch`: a log query keeps secrets out of what it prints, instances are grouped by the end of their id, and the platform's own log gives the instances' start reasons before anything is filed against the application; a model migration is read from the guide that the deprecations page links; a new branch is cut with `--no-track`; three pitfalls of flow maps, among them a word-level merge of one long line;
  - Orchestration, `orchestrate` and `agent-delegate`: coupled, load-bearing pieces go to one worker. A worker goes on after a compaction from its brief and its checkpoint, and lets a command write every time. A wave is sized from a table of measured costs in tokens, the first wave comes with a one-shot wake-up, and a background run is waited for on its completion notice. A decision question shows what a user sees or what a yes starts, and a finish time names the measured run it rests on or is marked a guess;
  - Orchestration, `parallel-session-safety`, `stacked-pr-planner`, `pr-review-concise` and `pr-comment-resolver`: current clients let an edit pass over another writer's fresh change, so a file that changed is read again before the save, and no script is edited in place while a live run uses it. Who holds a task is read from checkpoints and transcripts. A layer must build without the ones above it, and a stack merge asks for a class of push. A re-review reads only the layer's own commits, a claim about a check is settled by the job's log, and fixes in several layers are tested merged on the top layer before they are called ready;
  - the briefs, and the other packs: the briefs and prompts that the skills of Core, Learning, QA, Orchestration, Prior Art, Research and Skill Authoring give their sub-agents open with a line that the brief is the whole task, and a delegated worker writes its checkpoint on reading its brief, then per finished item and ahead of a long step (the worker preamble, the brief template, Prior Art's skills). Research's claim protocol knows a lost claim by an old row that is no longer found, Skill Authoring allows a plan-only real run where a full run costs too much, and the Python pack's test conventions nest a recursion test far deeper than any platform allows;
  - the seeded files: the `AGENTS.md` template counts work after the last review among the completion events, adds the `Safe to close:` line unless the report shown already holds it (it was: ends with it), gives coupled pieces to one worker, and has a sub-agent keep its checkpoint once it has read its brief. The `.ai/templates/` gain fields (what in a file must stay as it is, Prior art and Rollback lines, a Traceability Matrix whose status is set at each gate) and a hand-off whose first precondition runs as printed; `.ai/git-stacked-pr-workflow.md` gains Merging a stack and Trying a merge before making it. The kit's own `AGENTS.md` follows the template;
  - **Upgrading:** the report of the full post-task review opens with the close line and the Step Inventory, and its Close Self-Challenge is section 9: a rule or script of yours that expects the close line to end the report, or a section 10, must now look at the top.
- **Why:** a project that uses the kit recorded lessons in its sessions of December 2026, and its retrospective raised points against the kit. Each text here says what was seen, how often and when, in the kit's own words, and none names the project, a person or a session; 16 of them answer one point of the retrospective each.
- **Files:** `plugins/core/skills/` (ai-changelog, ai-docs-lookup, branch-switch, kit-setup with the new `references/updating-plugins.md`, plan-critic, post-task-review, task-learnings), `plugins/learning/skills/` (consolidation-critic, learning-consolidator, session-retrospective), `plugins/operations/skills/` (analyze-logs, flow-mapping), `plugins/planning/skills/spec-driven-dev/`, `plugins/qa/skills/` (requirements-review, test-case-review, test-planner), `plugins/orchestration/skills/` (agent-delegate, initiative-planner, orchestrate, parallel-session-safety, pr-comment-resolver, pr-review-concise, scout-review, stacked-pr-planner), `plugins/prior-art/skills/` (extension-plan, practice-fit, practice-inventory, prior-art-review, rescan-compare), `plugins/python/skills/test-conventions/SKILL.md`, `plugins/research/skills/` (parallel-deep-research, research-source-claim, research-source-planner), `plugins/skill-authoring/skills/` (skill-creation-workflow, skill-creator, skill-reviewer), `plugins/core/src/lemmi_ai_kit/assets/` (`templates/AGENTS.md`, `ai/git-stacked-pr-workflow.md`, and design, handoff, requirements, tasks and test-plan in `ai/templates/`), the same five in `.ai/templates/`, `plugins/core/README.md`, `plugins/core/hooks/nudge_learnings_drain.py` (a comment), `tests/test_brief_close_block_wording.py`, `AGENTS.md`, `README.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/workflows.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, the two `plugin.json` stamps of each of the ten packs, `.ai/improvement-hypotheses.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every completion event (`post-task-review`); `spec-driven-dev` with `plan-critic` and `test-planner`; `requirements-review`, `test-case-review`, `session-retrospective`, `task-learnings`, `learning-consolidator`, `consolidation-critic`, `ai-changelog`; `kit-setup` when it updates the kit; `orchestrate` and `agent-delegate`, with every brief and worker; `parallel-session-safety`, `initiative-planner`, `scout-review` and the stacked pull request skills (`stacked-pr-planner`, `pr-review-concise`, `pr-comment-resolver`); `parallel-deep-research` with its claim protocol; `prior-art-review` and its four skills; `skill-creation-workflow`, `skill-creator`, `skill-reviewer`; `analyze-logs`, `ai-docs-lookup`, `flow-mapping`, `branch-switch`; the Python pack's `test-conventions`; a project's seeded `AGENTS.md` and `.ai/` templates
- **Adopter action:** none for the skills, which come with the update; your seeded files keep their text until you act. In `AGENTS.md`, from `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`: where the line under "Replying to the user" that begins "At every completion event, add the `Safe to close:` line" says "unless the report shown already ends with it", write "holds it" for "ends with it", because the report now opens with that line; where the bullet under "AI workflow rules (universal)" that begins "Merge a sub-agent's (Agent/Task) returned summary" says "keep coupled/load-bearing pieces in the main thread", write "put interdependent (load-bearing) pieces in one worker's hands"; where item 1 of "Task completion checklist (mandatory)" lists "a finished task of any size, a precondition stop", put "work done after the last review," between the two; where the first bullet under "Post-task review" lists the events after "at every completion event:", write "at every completion event of the checklist above." in their place; and where the bullet under "Orchestration and delegation" that begins "A session or worker that may write files" says "a sub-agent from its first three tool calls on", copy that bullet from the template. For `.ai/templates/design.md`, `requirements.md`, `tasks.md`, `test-plan.md` and `.ai/git-stacked-pr-workflow.md`, look with `scaffold --force --dry-run --diff`, then run `scaffold --force`, which overwrites every kit-managed file of yours that differs, or copy the changed parts into a copy you edited; `scaffold --force` keeps a `.ai/templates/handoff.md` that differs from the kit's and writes the kit's beside it as `.ai/templates/handoff.md.kit-new`: take from it the first precondition's runnable `lint handoffs` command, the HOW TO USE item on copying a script into the task's own folder with the sentence on filling in the plugin's and the project's folders, and the `Built:` line under Continue

### SKILL-MODIFIED: the stacked pull request page gives `gh stack link` its base, and says what unlocks a base and why `git cherry` misses a landed commit
- **What:** in `.ai/git-stacked-pr-workflow.md`,
  - `gh stack init` and `gh stack link` always get `--base <trunk>`. Without it both take the branch that the clone's `origin/HEAD` names, and in a clone of another checkout that is the branch that was checked out there;
  - `link` and `unstack` are among the actions that need the person's yes, because `link` pushes each branch given by name and opens a pull request for one that has none, and `unstack` dissolves the stack on GitHub. The same list in `agent-delegate`, `orchestrate`, `parallel-session-safety` and `pr-comment-resolver` names them too;
  - the base of a stacked pull request can be changed outside the web page: unstack, then link again with `--base`, or change it with `gh api` when the extension is missing;
  - a patch id ignores line offsets and blob hashes and does hash the context lines, so `git cherry` marks a landed commit `+` when its new base changed a line beside the change. The page had it the other way round, also in the check that follows. The branch planner's reference on layers says what a `+` can mean.
- **Why:** without `--base` the bottom pull request can end on a branch that is not the trunk. A reader who took "only the web UI" at its word had no way out from a terminal, and one who compared two patches by the old rule read a changed context line as another change.
- **Limits:** the first three points are read in the documentation and the source of the extension's v0.3.0, not tried on a live stack; the page says so for the base. The last was tried in a scratch repository with git 2.54.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md`, `.ai/git-stacked-pr-workflow.md`, `plugins/orchestration/skills/` (`agent-delegate/SKILL.md`, `orchestrate/SKILL.md`, `parallel-session-safety/SKILL.md`, `pr-comment-resolver/SKILL.md`, `stacked-pr-planner/references/layer-mechanics.md`), `docs/upstream-sync.toml`, the two `plugin.json` stamps of Core and of Orchestration, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every skill that sends a reader to the page: `stacked-pr-planner`, `pr-comment-resolver`, `parallel-session-safety`, `orchestrate`, `agent-delegate`
- **Adopter action:** none for the skills. A project that already holds `.ai/git-stacked-pr-workflow.md` keeps its copy: copy the changed parts in, or refresh the file as its first lines say

### INFRA-MODIFIED: the join check no longer calls a service ready whose clone stopped before its files were written, and the page for members without the kit says how to work on the host's web page
- **What:**
  - `team-project status` has a new state, `present, without its files`, for a clone that git did not finish: one that ended with `Clone succeeded, but checkout failed`, one that was killed, and one made with `--no-checkout`. It counts as left, so the last line is no longer `status: ready`, and the line prints the commands that finish the clone. They change no file that is there, and a folder of fetched packs that may not be opened stops the run with exit 2;
  - the state stays after a repair that failed: the check reads git's own list of files and names how many are not there, and the first of them. Once something else was done in the clone, such as a commit, a pull or a plain `git stash`, a file that is not there is taken for one the member deleted; only when none of the files is there and `HEAD` is still at the cloned commit does the state stay;
  - the clone of the team project itself is checked the same way, on a line of its own. Without its map's file it was taken for a team set-up that nobody had merged yet;
  - such a clone under a folder name that no row of the map holds is still named as `present, other folder`, so nobody clones it a second time;
  - the join pages say what to do (E8 in `team-project.md`), and E4 and E5 there no longer say that every failed `git clone` removes its folder;
  - the `CONTRIBUTING.md` that the set-up offers to a team says in three steps how to change a file on the host's web page. It said only that this is enough.
- **Why:** on Windows, a repository with file names that are too long for git's usual setting leaves a clone whose folder is there and whose files are marked as deleted; the kit called it `present` and the project ready. The way out that git proposes leaves every file marked as deleted. And the page for members without the kit said that the host's web page is enough, but not which steps to take there, nor that a new status can need one more line.
- **Limits:** not seen are a clone without git's list of files whose branches git keeps in `reftable`, a list in git's version 4, which only a setting asks for, a clone that lacks a part of its files and in which `git add`, `git reset`, `git stash`, a forced checkout or a new branch came before the repair was complete, or whose log of `HEAD` is switched off or has expired, and a file that was cut off when git stopped, which the last printed command, `git status`, shows. In a new clone a deletion that was staged and taken back gets the line too, and so does one that was stashed by its path and taken back, or with a plain `git stash` in a clone made with `-b <tag>`; the line names that cause. With `core.splitIndex` git's list is not read whole: a clone that lacks files can stay `present`, and a finished one can get the line. The printed commands were run on macOS, not on Windows. No person has read the three steps yet.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_project.py` and `cli.py` there, `plugins/core/src/lemmi_ai_kit/assets/team/CONTRIBUTING.md`, `plugins/core/skills/kit-setup/references/team-project.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `tests/test_team_project.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup`, where a member joins a team project and where the set-up offers its page
- **Adopter action:** who joined on Windows with an earlier release: run `team-project status` once more. A team that has its own `CONTRIBUTING.md` keeps it: copy the three steps from the kit's page if yours has none

### INFRA-MODIFIED: the team map and the set-up know a link that git wrote as a small text file, as it can on Windows
- **What:** in a clone with `core.symlinks=false`, which Git for Windows can set, git writes a committed link as a small file with the link's text.
  - `service-index` and `team-map` took that text for the file. They now read the file the link leads to, within its own repository, and refuse such a file where they refuse a link;
  - no write goes into such a file, whatever it holds by now: the link's text, that text with a line end from an editor, a text of somebody's own, nothing, or no file because it was deleted without a commit. That holds too where git has the link under a name in other letters that the disk takes for the same file. A `CLAUDE.md` of this kind is left alone and named, an `AGENTS.md` or a `.ai/team-map.md` stops the run before anything is written, `team-project parent-claude` refuses it, and `scaffold` lists it with the links it does not write through. A `.ai/team-rules.md` that still holds the link's text stops the run too;
  - the message names a way out that holds in every git client: delete the file and commit that, then write it as a file of its own and commit again;
  - `scaffold` names that way out in place of its advice to add the import to a `CLAUDE.md`, or the kit's sections to an `AGENTS.md`, that is held as text, and `kit-setup` offers no line for one;
  - on Windows, `scaffold` lists the files under a folder's link that leads to a file, where it ended with the system's error, and a link that leads to itself as a loop.
- **Why:** an `AGENTS.md` that nobody had edited read `(edited)`, a map written from such a clone lost the Test command, and a contract behind a link could not be read. A write put the team block into the link's text, and the set-up's advice put a line there by hand. Once that was committed, a colleague's clone ended with "File name too long", or got a link to nowhere.
- **Limits:**
  - no Windows machine ran it: the clones were made with `core.symlinks=false`, and the errors that only Windows gives were stood in for. Only a real Windows can show what Git for Windows sets there and how it treats junctions and names in other letters;
  - where git gives no answer (not on the path, an index that is missing or damaged, a folder whose owner it calls dubious), a write still goes into such a file. A deletion that is staged and not committed counts as done, though some ways to commit bring the link back;
  - `spec-check --write-baseline` and `brief-check --write-baseline` do not ask this: where `accepted-findings.json`, beside the `AGENTS.md` that holds the team map or its pointer, is such a file and was deleted without a commit, they write into it, as before;
  - a `.ai/team-rules.md` of this kind that an editor saved with a line end is read as it stands: the team block then holds the link's path in place of the rules, as before;
  - `scaffold` says nothing of a `CLAUDE.md` of this kind once it holds the import; `--reseed` does;
  - a `.ai/team-map.md` that is itself such a file is not read: `team-map` and `service-index` end with exit 2 and say that the file beside the pointer holds no `team-map` block, without the way out;
  - a reader takes a file that no longer looks like a link's text as it stands: `(edited)` for an `AGENTS.md`. Where `AGENTS.md` leads to a plain `CLAUDE.md`, the set-up still advises the import for `CLAUDE.md`, and `--reseed` replaces it, as before;
  - a link to another service of the workspace is not followed from its text, and a link to a folder that has a contract's name, such as `openapi.yaml`, is listed there with exit 2, as before.
- **Files:** `plugins/core/src/lemmi_ai_kit/link_text.py` (new), `service_index.py`, `scaffold.py`, `team_project.py` and `cli.py` there, `plugins/core/skills/kit-setup/SKILL.md` and `references/workspace-mode.md` there, `tests/test_link_text.py` (new), `tests/test_scaffold_links.py`, `tests/test_shared_branch.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup`, its workspace mode and a team project, for a member whose git writes links as text
- **Adopter action:** none in a clone with working links. When a map was last written from a clone with links as text, a service can read `changed since read ... (edited)` once, and `spec-check` exits 1 until that is settled: let one member whom the printed advice allows run `service-index --accept` for it. If a run now names such a file, `git ls-files -s <file>` shows 120000 for a link: follow the message, which `kit-setup`'s workspace page gives in full

### INFRA-MODIFIED: the line on a team map that is behind or damaged says what helps, an extra checkout finds the services, and `learnings-file` sees a change behind a link
- **What:**
  - `team-map --view`, and the lookup of a service with no row, say "behind" also when two services hold the same file and the team accepted a change of one of them, and when the team only took a file out of the map's record;
  - they read the shared copy of the map as a reader would after a pull. For a damaged one they name the file, the line, the cause and what helps by the state of the other copies: wait, or merge it and repair the file by hand; commit; or share your own, which is asked only where that repairs the team's copy. "The file on your disk is whole" is said only of a file whose record was read. A shared branch that holds no map any more has a line of its own, and a map folder that is a link or a submodule there is named as not compared. The line on a damaged shared copy names the day of the last fetch;
  - the way out of a map record (provenance block) that cannot be read is now a repair by hand: `team-map --view` names the `git show` command that prints a whole copy of the map (only its provenance block is to be taken, because its table can be older), or `git log -p` in the top folder of the checkout where neither your last commit nor the last one you share with the team holds one. `service-index` and the lookup name `git log -p` on the map file, and the pages say the same. They named only the deletion of the record, which loses the record of each service not cloned on that machine, for the whole team, and makes an old value count as typed; that is now the last way, with its cost beside it. Two pages said that the next write replaces a wrong `file` line of the record; only a write with `--accept <service>` does, where that service is cloned, and they say so now;
  - the lookup of a service that has a row, and `spec-check`, print the same line below their advice to pull the team project when that pull would bring a damaged map or take the map away, and when the shared map was not looked at: it is a link, it lies in a submodule, git could not read it, or the default branch is not known;
  - asked in an extra checkout (a git worktree) of the team project, `team-map`, `team-map --view` and `spec-check` look for the services in or beside the main checkout, and say so. `spec-check --baseline` uses the names there that the main checkout's run gives. Where a service of the map lies beside the extra checkout itself, and the services sit in the folder above by the Spec location line, they name that folder as the one to give, and `spec-check` stops with exit 2, as before;
  - `team-project where`, asked from a repository the map does not list, names the checkout that holds the map when the main checkout stands on a commit without it, if that checkout lies beside the services too;
  - `learnings-file` asks the repository that really holds the lessons file: behind a link, in a submodule or in a repository inside the project. A file whose changes git does not tell counts as held: one in a submodule that is not checked out, or one marked skip-worktree or assume-unchanged. The command then prints the next part file and no reason; the reason stands in the refusal, exit 1, once the file and its parts 2 to 9 are all taken. The refusal also names a content filter that it did not start, and the way out;
  - `lint overview` also names each run of lines that start with a pipe and are in no table, such as a row below a blank line, and no longer reads a table inside an HTML comment. A comment that is never closed ends with exit 2;
  - the help of `team-project preflight` names a password, a token or a secret in the query of an address, which the command refuses already.
- **Why:** each of these gave a calm answer that was wrong: no line for a copy that was behind, "pull" for a damaged map that would have replaced a whole one, services called missing that stood beside the main checkout, a lessons file called free while another session's lines stood in it, and `OVERVIEW OK` over an answer that a page shows as raw text. And the one way out named for a damaged record, to delete it, lost the records of the services not cloned on that machine.
- **Limits:**
  - the lookup of a service that has a row does not say that the copy of the map is behind; `team-map --view` does;
  - the line on a damaged map names the first damage that a reader meets. Where the shared copy holds a second one, sharing your own copy does not repair it at once; the next run names what is left;
  - in a shallow clone with no commit in common with the shared branch, git refuses the way "or merge it" ("unrelated histories"): wait, or run `git fetch --unshallow` first. The history there may hold only the damaged copy, too, and the line that names `git log -p` does not say so;
  - a map kept under a git content filter, such as git-lfs's, on both sides is not compared, and nothing is said;
  - where `spec-check` stops at a map that it cannot read, its last line counts the repositories of the folder it was given, so in a monorepo it says 0;
  - a lessons store that is a link into a folder no git repository holds counts as held, as a project outside git does: each new ask gets the next part file;
  - the line on a damaged map does not see a merge that is in progress: when you have repaired the file in one, commit the merge, then look again;
  - `lint overview` does not name a row outside a table that stands in a list from four columns on, on a list item's own line or in a quote; a comment that opens behind other text on its line is read as text, so rows in it, which a page hides, are named; and a table in code indented by four spaces is counted as a table.
- **Files:** `plugins/core/src/lemmi_ai_kit/` (`cli.py`, `provenance.py`, `service_index.py`, `spec_check.py`, `spec_tables.py`, `team_project.py`, `team_view.py`), `plugins/core/skills/kit-setup/references/workspace-mode.md`, `plugins/core/skills/spec-driven-dev/references/` (`multi-service.md`, `overview-and-changes.md`), `plugins/core/skills/task-learnings/references/learnings-format.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_learnings_file.py`, `tests/test_lint_overview.py`, `tests/test_provenance.py`, `tests/test_service_index.py`, `tests/test_spec_check.py`, `tests/test_team_project_where.py`, `tests/test_team_view.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** the lead's view of the team map; `spec-driven-dev`, where it reads a row of the map or an overview; `task-learnings`, where it picks the lessons file
- **Adopter action:** none; run `lint overview` once more on each open spec's `overview.md`, since a row below a blank line was not named before

### SKILL-MODIFIED: the clean-up gates follow a path in a file to where it leads, never pass beside something they could not open, and count no sketch in a spec folder as code
- **What:** in the script of `initiative-cleanup`,
  - `refs`, `fundep` and `extraction` follow the paths in a file on the disk: `./` and `../` from the file's own folder, a path such as `tasks/x.md` from that folder and from each one around it, a bare file name beside the file. So `../design.md` in a brief, `./0001-x.md` or `[one](0001-x.md)` beside a decision record, `../billing/design.md` for the folder `specs/billing`, `briefs/T1.md` for the folder `briefs`, a link that writes a blank or a letter as `%20`, in any part of the path, and a path through a link in the project now count. A path that leads nowhere counts where it is the target's path from `.specs` (`billing/design.md` in a file elsewhere), and `./run.sh` in a file that names the folder of `run.sh`. A web address is never asked of the disk;
  - in a line with `cd .specs/billing && bash run.sh`, also with the folder behind a variable (`cd "$ROOT/.specs/billing"`), a path to a file, or its bare name, is followed from that folder too;
  - for `refs` with a folder inside an initiative as the target, `evidence/a.md` in a file elsewhere counts for `.specs/billing/evidence` only where that file holds `billing`, the name of the folder around the target, since each initiative may have such a folder;
  - `fundep` also sees a path behind a variable or a call (`"$HERE/x.json"`, `$(dirname "$0")/../x.json`, an f-string, `'%s/x.json' % HERE`, `%~dp0x.json`), one made of parts in one line (`os.path.join("billing", "x.json")`, `ROOT / "billing" / "x.json"`), one with backslashes, an import of the file (`from common import a`, `require('./util')`), and a bare file name in a program that names the file's folder elsewhere or lies beside the file. It opens more types: `.zsh`, `.bat`, `.cmd`, `.js`, `.mjs`, `.cjs`, `.ts`, `.mk`, `Makefile`, `Dockerfile`, `justfile`, `package.json`, and files without an ending that start with `#!`. The answer lists the types it reads. In all types but shell, Python and YAML a folder's bare name counts only where the program names the folder around it, since `import { auth } from "./lib"` is no reader of `.specs/auth`;
  - `refs` counts a link in the project that leads to the target or into it: it hangs once the target is gone;
  - `refs`, `fundep`, `evidence` and `extraction` exit 2 where they found nothing to stop for and a file or a folder that they had to read could not be opened. They passed before, and only the lines under "not searched" said so. `kinds` and `coverage` with `--per-file` exit 2 for a folder that cannot be opened, and `kinds` and `coverage` for a manifest or a plan that cannot be opened (a traceback before). Without `--per-file`, `coverage` counts folder names only, looks into none and says nothing of one that it cannot open. Python 3.14 and later say "not there" for what lies in a folder that this user may not enter, where Python 3.13 and earlier raise an error: there `evidence`, `coverage`, `refs`, `extraction`, `census` and `kinds` passed over such a path or called it missing, and now they answer as on the earlier versions;
  - `extraction` sees an OPEN line that writes `./briefs/run.md` or `../briefs/run.md`, and takes a settled record that writes such a path, when it leads to the brief and the line changes no folder (`cd`, `pushd`, `git -C`). A line with "planned", "queued", "to run", "not done", "starts after" or "next session" calls the work open. `old briefs/run.md`, where a folder `old briefs` holds one, and `old\run.md` settle nothing any more. The message names the forms that do not count;
  - `evidence` reads a hit in a spec folder (`.specs` anywhere in the project, or `--spec-root`, however it is typed) as SPEC-ONLY, exit 1, also when it is started inside that folder: a spec's own `openapi.yaml` is a sketch, not code. Asked inside a service of a monorepo, a symbol that a spec of the service and a spec of another name in a folder around it both name is SHARED. The spec folders of other services, and those below the folder you ask in, do not count for that: ask at the project's root and read the `docs` and `spec` lines, which name the committed files there, at most five of each kind, and search by hand for the rest and for a spec that is not committed, as in a spec folder that git ignores. The gate says when there is no spec folder to look in, and that a sketch then counts as code, and takes `--within` as the other sweeps do;
  - `kinds` and `coverage --per-file` count what lies in `backups` and `.ai/tmp`. They leave out `node_modules` and `__pycache__` alone, and name each one. `coverage` asks for no row for `.git`, and with `--root .` a plan's `.specs/orders/design.md` no longer covers the `design.md` of the start folder. `kinds` knows `cleanup-plan.md` and `cleanup.md` as decision records. `census` and `kinds` give a link to a folder a row;
  - `refs` stops less often for nothing: with `--plan <file>` the lines of the clean-up plan are printed as expected and not counted; `.specs/billing-v2/plan.md`, and `.specs/billing.md` where that file is there, no longer name the folder `.specs/billing`, `.specs/billing/run.sh-old/x` no longer names `run.sh`, and `billing/invoice.py` in a file below `.specs` does not name `.specs/billing` where it leads to code. A neighbour with a blank in its name excuses nothing: beside a folder `.specs/billing v2`, `cp -r $ROOT/.specs/billing v2/old` still names `billing`. The record that settles a brief still stops `refs`, as before: no word tells it from one that sends the next session there;
  - under "not searched" the sweeps also name the other worktrees of the repository and the repositories beside the searched folders, and say so where git gives no list of the worktrees. A copy of the script in the project says so when it is started in a folder of which git holds no file;
  - no gate obeys `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` or `GIT_INDEX_FILE` any more: each asks the repository of the folder it reads, and the answer ends its folder line with `GIT_DIR is set and is not used`. The census still stops with exit 2 while one of the four is set.

  The skill page and its three reference pages say the same. The search by hand of Step 4b, and the one after the removal, is written `command grep`, because the `grep` of an agent's shell may be a function that skips the files git ignores; before a single file goes, the page sends you with it into each folder that the answer lists under "searched in" too. Step 5.5a names two exceptions to "each gate must exit 0": a reader that has a delete row of its own in the same plan (`expected, goes too: <file>`, removed in one step), and the settled record of a brief. In a clone of a fork, the page now reads `dev` as `branch-diff-review` step 1 does, at each place that names `origin/dev`. Where the entry on the repositories around the project says that a gate does not see a path form, a file type or a folder, that `extraction` knows no settled record with `./` or `../`, that a pass stands beside "it cannot be opened", or that `refs` counts the lines of the clean-up plan, this entry replaces it.
- **Why:** a person deletes files on these answers. Each path form above passed `refs` or `fundep` with exit 0 while a file read the target; an OPEN line with `./` beside a settled one read SPENT; a brief read SPENT beside a record that nobody could open; the `openapi.yaml` of a spec that nobody built read IMPLEMENTED; `coverage --root .ai/tmp/<folder>` passed with 0 files. Started from a git hook of another repository, `evidence` read IMPLEMENTED for a symbol that only that repository holds. In a contributor's clone landed work read as not landed. On the other side each row stopped `refs` with its own plan, and a person who reads past expected stops reads past a real one.
- **Limits:**
  - `refs` does not see a single file that a hand-off or a task file names from inside its initiative ("Spec: `.specs/billing/`", further down "run `briefs/T4.md`"), and `fundep` opens no document, so both pass. It was so before. With the folder or the initiative as the target it stops. Search for the file's name by hand, as Step 4b does, before you delete it;
  - a change of folder is read in its plain form only: `refs` does not see a path after `pushd`, after a second `cd` that starts from the first, after `cd <repo>/...` or in a line below the `cd`, which `fundep` finds in programs. Neither sees a folder's name with nothing behind it after a `cd` (`cd .specs && ls billing`);
  - the gates read one line after the other: `fundep` does not see a name that a program takes from a list or an argument, a folder whose path stands in parts in several lines, an import through a changed `sys.path`, by an alias, behind another statement or in `python -c`, nor a folder's name with nothing after it behind a variable (`"$S/billing"`); `refs` does not see a path behind a variable. `--help` lists the rest under "What a pass does not prove";
  - `refs` and `fundep` do not see the target's own name in other letter case, a path without its ending, by a pattern (`.specs/billing/*.sh` for a file) or in a UTF-16 script. A folder before the name in other case is found where the disk opens it so, but not behind a variable;
  - files of one initiative that name each other stop `refs` and `fundep` for each other, and no option leaves one out: the reader may stay after all. The page says how the plan writes such a row;
  - one file or folder that cannot be opened stops every clean-up of the project with exit 2, also a link that leads to itself: run the gate as a user who may open it, or read it yourself and write that in the plan;
  - in a file below `.specs` the words "the billing/search teams" stop `refs` for `.specs/billing`, as before, and once that folder is gone they do in any file; so does `billing/invoice.py` when that code is gone too;
  - `extraction` calls "First run briefs/x.md" settled, and `cd ../mail && cat briefs/x.md: done` too, as before, though the line speaks of another folder's file: read each line that it prints;
  - `fundep` counts a program that writes a folder of the target's name (`cat billing/a.py` for `.specs/billing`), also when that is code: a program may be started in another folder, so read the line;
  - `refs` takes up to about three times as long as before for a folder (processor time on two real spec folders: 3.0 and 6.6 seconds against 0.9 and 3.0), and one line with hundreds of different commands that each change the folder and name a path through a folder of the target's name, as a transcript written as JSON may hold, takes much longer (400 such as `cd work/repo1 && cat other1/evidence/b1.md` for `.specs/billing/evidence`: about 10 seconds against 0.2);
  - `census --root .` still fails for a repository in `node_modules`, and on a Mac for a name that writes an accent as a sign of its own;
  - when only `GIT_DIR` names the project's git folder, `evidence` finds no commit and exits 2, and inside another checkout it asks that one.
- **Files:** `plugins/orchestration/skills/initiative-cleanup/SKILL.md`, `plugins/orchestration/skills/initiative-cleanup/references/` (`artifact-kinds.md`, `output-templates.md`, `self-review-gate.md`), `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`, `tests/test_audit_cleanup_targets.py`, `tests/test_git_hook_environment.py`, `pyproject.toml` (the script passes `ruff format` now), `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** `initiative-cleanup`, Steps 0, 1, 3b, 4a, 4a-bis, 4b, 4b-bis, 5.5a and 6
- **Adopter action:** run the gates again for a clean-up that is planned and not yet carried out: `refs`, `fundep`, `extraction`, `kinds` and `coverage` may stop where they passed, `evidence` answers SPEC-ONLY where only a spec holds the symbol, and give `refs` the plan with `--plan`. Before you delete a single file of an initiative, search for its name by hand with the command of Step 4b, in each folder that the answer lists under "searched in" too. A script of your own that reads exit codes: `kinds`, `coverage` with `--per-file`, `refs`, `fundep`, `evidence` and `extraction` now also exit 2 beside something that they cannot open, as `census` did before; `coverage` without `--per-file` counts folder names only and says nothing of one that it cannot open

### SKILL-MODIFIED: the session report masks a password that stands in quotes behind its name
- **What:**
  - the extractor of `session-retrospective` masks a password that stands in quotes behind its name, `password="<value>"` or `'<value>'`, and JSON's `"password": "<value>"`, also in JSON inside JSON (`\"password\": \"<value>\"`), in every file it writes. The name and the quotes stay;
  - in a command that stands in single quotes itself, `'\''` and `'"'"'` open and end a value too: `ssh h 'mysql --password='\''<value>'\'''`, also in a command inside that command, and in one inside that;
  - after a name with SECRET, PASSWORD, PWD or CRED each value of 4 or more characters is masked; after TOKEN, API_KEY, ACCESS_KEY, AUTH_KEY or PRIVATE_KEY one of 8 or more with a digit and a letter; after another KEY one of 16 or more with a digit, a small and a capital letter. So `"max_tokens": "4096"` and `"key": "Enter"` stay readable;
  - a placeholder stays when it is the whole value: `<password>`, `${NAME}`, `$NAME` in capitals, `$(command)`, `{{ name }}`, `{name}`, `***`, `...`; and so do `include`, `same-origin` and `omit` after `credentials`;
  - a password behind its name as the first word of a command, as in `args=(--password="<value>")`, is no name of a program in `aggregate.json` any more, and so does not reach the usage ledger and a team's shared records: it counts under `_other`, with quotes or without.
- **Why:** settings files, JSON and shell commands write most passwords in quotes, and the report quotes such text. Until now `--self-check` passed and the value was readable.
- **Limits:**
  - still readable: a value in quotes on the line after its name; one with something else than `=`, `:`, `:=` or `=>` between (`password: str = "<value>"`, `get("password", "<value>")`, `process.env.PASSWORD || "<value>"`, `--password "<value>"`), and one whose quote has PowerShell's backtick before it (``"password=`"<value>`""``); a number or a list in JSON; one after `pass` or `passwd`; one whose quotes are doubled, as CSV writes them, or put together from others in another way than above (`password='"'<value>'"'`); what a shell joins to a value behind its closing quote (`'<value>'"'"'<value>'`). Of a value over several lines, or with its closing quote cut off or doubled, what follows the first blank after its fourth character stays; of one over several lines all stays when the first line has fewer than 4 characters;
  - as before, without quotes around it a value ends at its first blank, comma, semicolon or quote, and what follows stays, also when the quotes stand around its name too (`"DB_PASSWORD=<value>"`); all of it stays behind a name that goes on after a hyphen (`--api-key-prod=<value>`). So it is with a value in quotes where the script has taken the quotes away itself: in the `samples` of a rule (`ruleActions`), and in the line that shows the input of a structured-output call;
  - as before, a password is taken for the name of a program, and goes into the usage ledger and a team's shared records, when no such name with a `=` or `:` stands in the same word: alone on a line of a list (`args=(`, `--password`, `"<value>"`, `)`), behind another name (`--pass="<value>"`), or after a blank (`PASSWORD= <value>`);
  - masked though it is no secret: other text of that length after such a name, such as a sentence in quotes after `password:`, a pattern after `"key":`, `secretary: "<name>"`, the code between two strings when the first ends in such a name (`"?password=" + word + "&next="`), what follows such a string up to a blank (`echo "Enter password:" && run it`), a variable in small letters (`"$password"`), or a command up to a quote in it (`"$(read-it "<name>")"`). Behind a value that ends in a backslash (`'<value>\'`) the mask goes on to the next single quote of the line, and with more than 31 backslashes before the quote that opens a value to the end of the line. In 1.1 million texts of real sessions about 5 of 10,000 change;
  - one made-up line is slow: `password=\'\'\'` again and again on one line takes 3 seconds at 50 KB, and four times that at twice the length;
  - `--self-check` does not report a password of any spelling, because nothing but its name tells it.
- **Files:** `plugins/core/skills/session-retrospective/` (`scripts/extract_sessions.py`, `references/extractor-output-schema.md`, `references/kit-usage.md`), `docs/sharing-usage-with-a-team.md`, `tests/test_extractor_token_redaction.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`; `task-learnings`, whose digests the same script writes
- **Adopter action:** look for passwords that an earlier version wrote down. A report that you kept still shows one in quotes. Since 1.3.0 one at the start of a command, as in `args=(--password="<value>")`, also went into `.ai/usage/ledger.jsonl`, into the usage table of a retrospective's report and, in a team that shares its records, into the committed `.ai/team-usage/`, and this version changes no record that is there: read every name under `programs` in both places, on each member's machine, because a password can stand there without its name. Change a password that you find, for git keeps what was committed; then update the kit, delete its line from the ledger, and only after that the team file (`docs/sharing-usage-with-a-team.md`, Removing records), else the next share writes it back

### INFRA-MODIFIED: a write of the team map also stops at text the team put into the pointer in `AGENTS.md`, and the advice on a held service says that accepting takes every file
- **What:**
  - `service-index`, its dry run too, stops with exit 2 at text of the team's in the short pointer in `AGENTS.md`, as it does at text beside the table, at a second `Spec location:` line in the kit's own form in either block, and at a second `Services:` or `Team kit:` line in the pointer. It names the line, says where to move the text, and writes nothing. A pointer that any release from 1.1.0 on wrote, and that nobody edited, stops nothing, also with CRLF or with its long lines broken by a formatter, but for one rare case, which the limits name;
  - the advice on a held service asks for a clone that is checked out whole. In a monorepo it lets a member accept only when each file named is as their branch brings it, or as the branch the whole team merges into has it, because `--accept` takes them all. A service with no git remote gets the same warning. The guides, the FAQ and the pages of `kit-setup` and `spec-driven-dev` say the same;
  - the recovery that the kit prints for a merge conflict in the map has the branch in quotes, as its page has. For a default branch whose name a shell reads as more, such as one with a `$`, a backtick or a `"`, it says to ask the host for that branch first, with `git remote set-head origin --auto`, and then takes `origin/HEAD`, git's own name for it;
  - the dry run no longer calls the `skills-index` block of a `CLAUDE.md` another text than the installed kit's when an installed Core printed it, or when it lists Core and the packs of the team's `.ai/team-kit.toml`. A run from a whole checkout of the kit did.
- **Why:** a write composes the pointer anew, so a line the team had put into it was gone with exit 0 and no word. git calls a sparse checkout clean, and accepting from one took out of the team's map what the missing files declare. In a monorepo a private edit beside the change went into the map.
- **Limits:**
  - the overview and the team block are still written anew, without a look for text the team added to them: keep such text outside these blocks. The kit's own `Services:` and `Team kit:` lines are composed from the map and `.ai/team-kit.toml`, so a one-word name added there, or a value changed, is lost and stops nothing; the pages say so;
  - where a clone does not know the default branch of `origin`, the recovery leaves it to the reader to fill in, and only the page speaks of such names. No printed command ran in PowerShell or `cmd`;
  - a run can stop at a pointer that nobody edited when somebody deleted the row of a service whose folder name holds a blank or markup, that folder is not on this machine, and no write ran since: with a map of 1.1.0 or 1.2.0, which holds no records, and on the way back to the old layout (`--in-agents-md`) with a map of any release. It stops at the `Services:` line and writes nothing: take the name out of that line, then run again;
  - `git status` does not show an edit that a member hid from git with `git update-index --skip-worktree`. After a squash merge, a value that the team took back stays in that branch's copy of the map and `team-map --view` does not say so; the team guide names it.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `workspace.py` and `git_objects.py` there, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `plugins/core/skills/spec-driven-dev/references/multi-service.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_service_index.py`, `tests/test_team_map_writers.py`, `tests/test_team_setup.py`, `tests/test_writer_advice.py`
- **Affected workflows:** `kit-setup` in workspace mode and in a team project; `spec-driven-dev`, where it offers an update of the map
- **Adopter action:** none, unless a run stops at a line of yours in the pointer of `AGENTS.md`: move that text to where the message says, then run again. Where a merge of `AGENTS.md` kept two of the kit's own lines, delete the older one. An earlier release removed such text without a word: the history of `AGENTS.md` shows what is gone

### INFRA-MODIFIED: the scaffold stops before its first write at what it cannot place or read, and asks for the repair of a broken link first
- **What:**
  - `scaffold`, its dry run too, stops with exit 2 before its first write when a named pipe, a folder or a device is in the place of a file it plans, such as `AGENTS.md` or `CLAUDE.md`, and names the path;
  - so it does at a file or a pipe where it needs a folder, such as `.ai`, `.ai/templates` or `.ai/learnings`, and at a file it has to compare and cannot read. Of a file in the place of a folder the line says to look at it before you change it, because git writes a link as a small text file in some clones;
  - `scaffold --docs-home` with a `.ai` that is a broken link or leads out of the project says to repair the link first, then to run again with `--team-pack`. Where that link loops, it ends with one line and no traceback.
- **Why:** a read of a named pipe that nobody writes to does not end. A folder in a file's place, a file in a folder's place and a file it could not read stopped the scaffold, most often after a part of the files was written. In the second case its dry run had promised them all, and in the other two it ended with an error that named no way out. The old advice to run again with `--team-pack` led to the same line again.
- **Limits:** a link to a device counts as one, so `AGENTS.md -> /dev/null`, which was read as an empty file, now stops the run.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `tests/test_scaffold.py`, `tests/test_scaffold_links.py`, `tests/test_team_setup.py`
- **Affected workflows:** `kit-setup`, in a new project and on a refresh
- **Adopter action:** none; where a run stops at a path of yours, do what the line says, then run again

### SKILL-MODIFIED: the close line never waits on a lessons file that is no file, and calls a store it cannot read unknown on every system
- **What:** in `close_state.py`,
  - a named pipe, a socket or a device in the place of a lessons file, or a link to one, by further links too, such as the link to `/dev/stdin` that git can carry into a clone, is not opened. The line is `no`, names the file and what to do, and gives no count, whatever the input is and also when another lessons file cannot be read. A link to a regular file is read as before, and one to the null device is an empty file;
  - with a file at `.ai` the lesson count is unknown on Windows too, as it was on macOS and Linux, and with a link at `.ai` that names nothing it is unknown on every system. It was 0;
  - the Known limits name two rare states of a file that git is told to skip in which the line is a wrong `yes`: an empty file added with `git add -N`, and a file whose folder became a link to a folder that holds an equal file, unless the folder is given.
- **Why:** with a pipe there, or with `/dev/stdin` and an input held open, the line never came. With another input the lessons of the caller's file were counted as the task's. And a store that could not be read was reported as one with no lesson.
- **Limits:**
  - a folder, or a link that names nothing, in the place of a lessons file is still a `yes` with the word that the count is unknown, and so is a pipe in the place of the folder `.ai/learnings` or `.ai`;
  - nothing ran on Windows by hand: that part is read, and held by a test that GitHub runs there;
  - the lints still take a link to `/dev/stdin` for an empty file or for the caller's file when the input is the null device or a file.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` at every close, stop and hand-off that prints the `Safe to close:` line
- **Adopter action:** none, unless the line now names a lessons file that is `not a regular file`: put the file itself in its place, or remove the link

### INFRA-MODIFIED: the maintainers' check before a push finds a key whose underscores Markdown or a notebook wrote as `\_`
- **What:** `tests/check_pushed.py` judges each text also as Markdown shows it, so a key with `\_` or `\\_` for `_` in an added line or in a commit's message stops the push. It found only the plain spelling. It reads through the same function as `team-project preflight` and keeps its own list of forms and of allowed examples. Where it prints the name of a file, a key in that name is masked in most forms.
- **Why:** a key pasted from a page or a notebook passed the last check before this public repository.
- **Limits:**
  - a key with a sign written as `%5F`, `&#95;`, `\x5f` or `\u005f` is not found, nor one whose `-` or `.` has a backslash before it;
  - a placeholder such as twelve equal characters behind a key's first letters is refused in this spelling as in the plain one;
  - a line it prints can still show a quoted `private_key` field, a key glued to other letters or a Google key with a `-` or a `_` right behind it in the name of a file, and any key in the name of a branch;
  - a text that repeats the beginning of one key thousands of times is slow to read: 400 KB of it can take a minute;
  - over the whole history (3,185 commits) and all tracked files nothing new is refused.
- **Files:** `tests/check_pushed.py`, `tests/test_check_pushed.py`, `CONTRIBUTING.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** a push from a clone of this repository that has the optional hooks switched on
- **Adopter action:** none; the check runs only in this repository

### INFRA-MODIFIED: `team-project preflight` refuses a password that only begins like `:name` or `@Name`, and `lint` no longer passes over a folder `.ai` that is a dead link
- **What:**
  - in the query of an address, `:token` and `@Model.Token` stand for a value only as the whole of it, or with the flags of `sed` behind it (`:token/g`). `?password=@Summer!24` and `:Summer~7` passed;
  - the limit that `preflight` prints names every sign that lets a password pass when it begins with it: `,` `;` `)` `]` `'` `"` `` ` `` `|` `<` `>` `=` `&` `#`;
  - when `.ai` is a link that points nowhere, `lint` names the learnings store, the changelog and the hypotheses ledger as `NOT CHECKED`, exit 2. `lint all` called them "not found, skipped" and passed.
- **Why:** a password could go out though the limits promised a stop, and a clone without the folder behind the link passed its lint with no file read.
- **Limits:**
  - `@Summer` and `:Summer` alone still pass, since they read as such a name. A `$NAME` passes also with signs around it, and with up to three digits behind one of `/ ~ ! @ }`: `$Summer!24`;
  - such a name with a sign behind it stops the push, as `:token.` at the end of a sentence or `?token=:token/` does: put the address in backticks, or write `<token>`;
  - `lint handoffs` by itself still reads no file and passes when `.ai` or `.ai/handoffs` is a dead link;
  - as before, the session report takes long for one made-up text: `eyJ` and 8 letters, again and again with `\_` between them. 500 KB of it take about 11 seconds, and twice the length takes four times that.
- **Files:** `plugins/core/src/lemmi_ai_kit/` (`leak_check.py`, `checks.py`, `cli.py`), `tests/test_leak_check_queries.py`, `tests/test_checks.py`, `tests/test_lint_learnings_store.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` when it publishes and shares a team project; `team-project preflight`; `lint` and every step that runs it
- **Adopter action:** none, unless `lint all` now says `NOT CHECKED` about a file in `.ai`: get the folder that the link leads to, or remove the link

### SKILL-MODIFIED: `practice-fit`'s checker takes `ran: not run` with a reason behind it for no run
- **What:** `ran: not run. <why>`, `ran: not run - <why>`, `ran: not run because ...`, and the same with `since`, `yet`, `here` and `at all`, no longer count as a run. Only another word directly behind it does: `ran: not run as root it exits 1`.
- **Why:** a row that nobody ran counted under `run:` and passed rule 6.
- **Limits:** `ran: n/a, <why>`, `ran: none, <why>`, `ran: nothing was run, <why>` and `ran: not run` with any other word behind it (`not run by hand`) still count as a run.
- **Files:** `plugins/prior-art/skills/practice-fit/` (`scripts/check_catalogue.py`, `scripts/test_check_catalogue.py`, `references/catalogue-format.md`), Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `practice-fit`, and `prior-art-review` through it
- **Adopter action:** none; a row that now fails rule 6 says `not run` in place of `ran: not run ...`

### INFRA-MODIFIED: the test that keeps ids of a plan out of the shipped programs knows two more forms
- **What:** the test in `tests/test_spec_check.py` that fails when shipped Python cites an id of the plan it was built from also finds `G-<n>` (a gap) and `C-<n>` (a condition to test). One such id left a docstring of `close_state.py`, and two made-up wrong ids in the tests of `test-case-review` have another letter now. The entry of 2026-12-26 on `team-docs` in `.ai/ai-changelog.md` lost its line for adopters, which only `CHANGELOG.md` has.
- **Why:** nobody who installs the kit can open such a plan, and the docstring had passed the test.
- **Limits:** the test reads programs only. A page may number things of its own in both forms, as the template of the test cases does.
- **Files:** `tests/test_spec_check.py`, `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/test-case-review/scripts/test_check_case_review.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** none for an adopter; a pull request to this repository
- **Adopter action:** none

### INFRA-MODIFIED: `team-project preflight` finds a password, a token or a secret in the query of an address, and a key whose underscores JSON writes as `\\_`
- **What:**
  - `preflight` refuses a value behind `?password=`, `?pwd=`, `?token=` or `?secret=`, or behind `&` and one of these names, in any letter case. It looks in a file, in a commit's message, in a text that goes out beside the push, and in the name of a file or a branch. It also reads an address inside another address, in XML and in JSON;
  - where the program prints such a line, the name stands in brackets in the place of the value. In the name of a file it stands for everything up to the next `&`, since such a name can hold a space. Of two values side by side both are taken out, where the end of the second could be printed before;
  - a placeholder passes: nothing, `<your token>`, `${TOKEN}`, `$TOKEN`, `{token}`, `:token`, `@Model.Token`, `%s`, `%q`, stars or dots only. So does a regular expression that reads or removes a token, with its flags: `/\?token=[^&]*/g`;
  - a key whose underscores have two or more backslashes before them, as a notebook or another JSON file stores Markdown, is found, and is taken out of a printed file name. Only the spelling with one backslash was found before;
  - brackets with a single colon, as in `[ab:cd]`, are no IPv6 address any more, so a user and a password of that shape are refused again.
- **Why:** an address with a token in its query passed, and so did a key in a cell of a notebook. The first push would have sent either.
- **Limits:**
  - only these four names are looked for, so `?access_token=` passes. A name behind a `;` or a `#` is not found, nor is one in `\?token\=`, as zsh pastes an address, or in `&#38;token=`. When such a value stands in the name of a file, the list of files shows it;
  - a password passes when it reads as a variable (`$NAME`, also with signs and up to three digits behind it, as `$Summer!24`), when the whole of it reads as `:name` or `@Name` (a `/g` behind it changes nothing), when it begins like a regular expression (`.+`, `[a-z]*`), or when it begins with `,` `;` `)` `]` `'` `"` `` ` `` `|` `<` `>` `=` `&` or `#`;
  - a made-up value stops the push too, since nobody can tell it from a real one, and so do a dotted variable such as `$user.token` (write `${user.token}`), a shortened token such as `eyJ...`, a badge link with a token in it, a group of `sed` in the place of the value, and a C++ reference named `token` with no space around its `&` and `=`;
  - the field `private_key` in a cell of a notebook is still not found, because JSON writes its quotes as `\"`. Where the field has its plain name, two backslashes before a `_` in its value are read as those of a Windows path, so a key there passes when no 20 of its characters stand in a row;
  - a Windows path in a JSON file stops the push when a folder's name begins with `sk-` and a long name of letters and digits follows behind `\\_`, as in `sk-learn\\_<hash>`.
- **Files:** `plugins/core/src/lemmi_ai_kit/leak_check.py`, `plugins/core/src/lemmi_ai_kit/secret_forms.py`, `plugins/core/src/lemmi_ai_kit/team_project.py`, `plugins/core/skills/kit-setup/references/team-project.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `tests/test_leak_check_queries.py` (new), `tests/test_leak_check_dev_addresses.py`, `tests/test_secret_forms.py`, `tests/test_team_project.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` when it publishes and shares a team project; `team-project preflight`
- **Adopter action:** none, unless `preflight` names a line of yours: write `<your token>` in the place of the value, and replace the token or the key if it was real

### SKILL-MODIFIED: the session report files every refusal of the shell hook under `environment`, and counts a service's own reads as the project's
- **What:**
  - the extractor of `session-retrospective` knows each refusal of the kit's shell-prefix hook by the opening of its text, and adds a shape for each to `environmentShapes`: `shadow-denial`, `assign-denial`, `modifier-denial`, `status-denial` and `pipestatus-denial`, beside `cd-denial`;
  - the home reads of a session that started above the project are measured against the repository the run was started in, when the kit project is a specs repository beside it. A linked worktree inside its checkout counts as the checkout;
  - `schemaVersion` goes from 15 to 16.
- **Why:** the hook's text on `$?` after a pipe says "failed", so that refusal counted as a failed test run, and the other four counted as runtime errors. For a run from a service of a specs layout, or from a worktree inside the checkout, the project's own README reads counted as outside.
- **Limits:**
  - a worktree outside its checkout is the root itself when the session started above it, and reads in the main checkout then count as outside. The same holds for a worktree's copy of a project that is one folder of its repository;
  - a run started in a submodule of a worktree inside the checkout is still measured against the worktree.
- **Files:** `plugins/core/skills/session-retrospective/` (`SKILL.md`, `scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`, `references/extractor-output-schema.md`, `references/report-template.md`), `.ai/improvement-hypotheses.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`; `task-learnings`, whose digests the same script writes
- **Adopter action:** none; a report that compares with a window built by an earlier version says that `environment`, `test-failure` and `runtime-exit` moved, and that the home reads of a run from such a service or worktree are not comparable

### SKILL-MODIFIED: the session report masks a key that Markdown wrote with `\_`, and a key in a session's title
- **What:**
  - the extractor of `session-retrospective` masks a key whose `_` is written `\_`, as Markdown can write it, or `\\_`, as a JSON text holds such Markdown, in every file it writes. `--self-check` and `--check-file` find such a key too and stop. Only the key is masked: a backslash in a path or in quoted code stays as it is;
  - a value after a name with `password`, `token`, `secret` or `key` in it is masked also where another rule takes that name for a secret: `token_settings:` with `db_password: <value>` on the next line, or `bearer access_token=<value>`;
  - a session's title is masked in `aggregate.json`, as the schema page says.
- **Why:** such a key stayed readable in the session pages, in `aggregate.json` and in the digest, and `--self-check` passed. A key in a title was not masked at all, so the whole run failed its self-check. The value in those two examples stayed readable, and no check reported it.
- **Limits:**
  - a name with `key` or `token` in it loses its value in this spelling too, as it always did in the plain one: `max\_tokens\_total: 4096`;
  - names of branches, tools, skills, models and commands are not masked. A key in one of them stops the run with exit 3, in this spelling too;
  - `--check-file` reads only the lines that hold a `\_` in this way, so it misses a `private_key` field whose name and value stand on two lines;
  - as before, a password stays readable where no such name with a `=` or `:` stands directly before it: behind a space (`--password <value>`), behind another name (`pass=`, `passwd=`), in an address (`https://user:<value>@host`), or in a sentence. So does one of fewer than 4 characters, and, without quotes around it, what follows a blank, a comma, a semicolon or a quote in it, and all of one behind a name that goes on after a hyphen (`--api-key-prod=<value>`);
  - neither check reports a password that is left readable, since only the name before it tells what it is. A check for it would stop on a message that ends in "the api key:", because the next line of the page would be its value;
  - a web token directly after another key, with only a plain `_` between them, keeps its last two parts readable, as before.
- **Files:** `plugins/core/skills/session-retrospective/` (`scripts/extract_sessions.py`, `references/extractor-output-schema.md`), `plugins/core/src/lemmi_ai_kit/secret_forms.py` (comments), `tests/test_extractor_token_redaction.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`; `task-learnings`, whose digests the same script writes
- **Adopter action:** none; to look at a report that you kept from an earlier run, give it to `extract_sessions.py --check-file`

### INFRA-MODIFIED: the lints and the drain audit no longer wait on a pipe that they find by themselves, and a yes says when `GIT_DIR` was left out
- **What:**
  - `lint` and `drain_audit.py` do not open a named pipe, a socket or a device, or a link to one, in the place of a file that they find by themselves. They answer as for any other file they cannot read, in most places with the path and exit 2. A link to a regular file is read as before, and a link to the null device is an empty file;
  - `lint` skips the changelog or the hypotheses ledger only when it is missing. A pipe, a folder or a dead link in its place is `NOT CHECKED` with its path, exit 2. `lint all` called it "not found, skipped" and passed;
  - when only `GIT_DIR` names the project's git folder, and the project lies inside another checkout that holds the same paths, a yes of that checkout now says `GIT_DIR is set and is not used`: in `buffer_table.py`, `validate_register.py` (a line of its own), `verify_no_code_change.py`, `lint handoffs --resolve-anchors`, `cite-check --at`, `lint instructions`, `lint body` and `publish-check`. `drain_audit.py` prints a NOTE that also names the way out. No verdict and no exit code changes.
- **Why:** git carries a link to `/dev/stdin` into every clone. With one in the place of `AGENTS.md`, `lint instructions` never ended where the caller holds its input open. And a no named the unused variable while a yes did not: a lesson that the project never committed read as committed, and code that the project's own commit holds in another form read as `identical=1  changed=0`.
- **Limits:**
  - the answer itself still comes from the checkout around the project; only a `.git` file changes that;
  - the note also stands where the answer is right: in a linked-worktree hook that asks about a project below the top of another checkout, the main checkout of the same repository included, and in a hook that got a relative `GIT_DIR` (as with `core.worktree`) and went into a subfolder;
  - `usage lessons` and the usage share still write without that word, `memory_routing_join.py --list` still takes a path without it that only the checkout around the project ignores, and `check_report.py` does not say it;
  - a pipe in the place of the store's `README.md`, or of the changelog as `lint handoffs` reads it, is passed over without a word;
  - `lint body` still waits when the list of names in the git folder is itself a pipe.
- **Files:** `plugins/core/src/lemmi_ai_kit/` (`checks.py`, `cli.py`, `body_lint.py`, `publish.py`, and `usage_commands.py` for a comment), `plugins/core/skills/learning-consolidator/scripts/` (`buffer_table.py`, `drain_audit.py`), `plugins/core/skills/flow-mapping/scripts/` (`flow_support.py`, `validate_register.py`, `verify_no_code_change.py`), `tests/test_checks.py`, `tests/test_lint_learnings_store.py`, `tests/test_drain_audit.py`, `tests/test_git_hook_environment.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `learning-consolidator`, `consolidation-critic`, `flow-mapping`, `plan-critic`, `branch-diff-review`, `agent-delegate`, `kit-setup` (`lint instructions`), the check of a pull request's text, and `publish-check`
- **Adopter action:** none for an ordinary clone or a linked worktree. If a run says `GIT_DIR is set and is not used` and that folder is your project's own git folder, add a `.git` file to the project that holds `gitdir: <folder>`. If `lint all` now says `NOT CHECKED` about `.ai/ai-changelog.md` or `.ai/improvement-hypotheses.md`, put the file itself there, or remove what stands in its place

### SKILL-MODIFIED: Prior Art keeps a cut private key out of the copy, and its checkers read a run mark and a plan's lines more strictly
- **What:**
  - `practice-inventory`'s copy step leaves out a text file that holds only the lower part of a private key: the END line of an SSH2 key, or the `Private-Lines`, `Private-MAC` or `Private-Hash` line of a PuTTY key with its number or code;
  - `practice-fit`'s checker no longer takes `ran: <...>`, `ran: not run`, `ran: n/a`, `ran: none`, `ran: nothing` or `ran: nothing was run` for a run. `ran: none of the hooks fired, exit 0` is still one, and so is `ran: <tmp>/bin/tool --dry-run, exit 0`;
  - in a plan, a further line behind a citation in a form the checker does not read is a problem of its own: `scaffold.py:414, 425`, `scaffold.py:414-L425`. A range with either of two more hyphens (U+2010, U+2011) is read.
- **Why:** a key that a page shows in two parts was copied for the agents. A row that nobody ran counted as run. A plan passed though only the first of its lines had been looked up.
- **Limits:**
  - a number in prose behind a citation can read as a further line, as in `scaffold.py:414, 500 ms` or ``scaffold.py:414, 3 `Edit` calls``. The message says what to do: put the citation alone in backticks;
  - `` `a.py:3`, `12` ``, `a.py:3 , 12`, `a.py:3/12`, `a.py:3; 12` and `a.py:3 and 12` are still read as line 3 only, and nothing says so;
  - `ran: n/a, <why>`, `ran: none, <why>` and `ran: nothing was run, <why>` still count as a run.
- **Files:** `plugins/prior-art/skills/practice-inventory/` (`scripts/acquire_local.py`, `scripts/test_acquire_local.py`, `references/source-kinds.md`), `plugins/prior-art/skills/practice-fit/` (`scripts/check_catalogue.py`, `scripts/test_check_catalogue.py`, `references/catalogue-format.md`), Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `practice-inventory`, `practice-fit`, and `prior-art-review`, which runs them
- **Adopter action:** none; a catalogue or a plan that passed before can show a new problem line, and the line says what to write

### SKILL-MODIFIED: a close line that a person writes into a hand-off is never a yes
- **What:** when `close_state.py` still cannot measure after a refused path was corrected, the hand-off template takes only `no - close state unknown: <first line of its error>`. It let the person write `yes - ` or `no - ` with the script's reason. The seeded `AGENTS.md` names the same line for a hand-off, and forbids any other that a person writes.
- **Why:** the seeded `AGENTS.md` forbids to call work safe to close without the script's own line, and the template allowed it. A `yes` written so passed `lint handoffs`, which cannot tell it from a measured one. The same rule forbade every hand-written `Safe to close:` line, so a hand-off that followed it had none, and `lint handoffs` failed it.
- **Limits:** `lint handoffs` still takes a hand-written `yes`: the form of the line is the same.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/` (`ai/templates/handoff.md`, `templates/AGENTS.md`), `.ai/templates/handoff.md`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every hand-off whose close line could not be measured
- **Adopter action:** a project that already holds `.ai/templates/handoff.md` keeps its copy: copy the changed sentence under `Safe to close:` from the template in the installed Core plugin. An `AGENTS.md` that the kit seeded before is not changed either: copy the sentence with `Close state unknown:` and the one after it

### SKILL-MODIFIED: the close line looks at files that git status is told to skip, and SIGQUIT ends its git too
- **What:** in `post-task-review`'s `close_state.py`,
  - a file marked `--skip-worktree` or `--assume-unchanged` that was edited or deleted is a `no` that names it, with "(git is told to skip it)" behind the name, because `git status` shows nothing for it. So is a deleted submodule that `ignoreSubmodules` hides. The setting `core.ignoreStat`, with which git marks files by itself, changes none of this;
  - the line then says what to do about such a file: never commit or unmark it just to make the line a `yes`, and when its change is to stay on this machine, name the task's own files in place of the folder;
  - a file that a sparse checkout merely leaves out of the folder is no change, and with `--repo` too: there it was "task path matches nothing". But when the pattern file of the sparse checkout is missing or cannot be read, each file that it had left out is a `no`. That is on purpose: nothing says any more which files the checkout left out and which a person deleted;
  - a task path that is gone from the disk while git's index still holds it is a `no`, also an `.ai` folder that held lessons alone;
  - without `--repo`, a link that leads nowhere is measured, as with `--repo`: a new one is uncommitted, and one that git ignores is a note. It was "task path matches nothing", exit 2;
  - git's file monitor (`core.fsmonitor`) is off for the git calls of this script, so git looks at each file itself. To compare a marked file, git still starts the project's own clean filter, as `git status` does;
  - after a rename that changes letter case alone, the old name is a `no` also when the letter is not ASCII or `core.ignoreCase` is off;
  - an absolute path that is itself a link to the repository is measured as its root. It was refused, with a reason about a `..` that it does not hold;
  - SIGQUIT ends git as SIGTERM does, and a signal that comes while git starts is kept until the script can end git with it. Either could leave a fetch running;
  - with `--repo`, a listing of the index that passes its time limit is named as such, where the line blamed `git status`. The hint for a path that matches nothing also says to give a folder above it, for a task that only deleted files.
- **Why:** the line could be `Safe to close: yes` over a changed file. `git status` says nothing about a marked file, about a submodule it is told to ignore, or about a file that a file monitor hook leaves out, and the line believed it. The two forms of the script also gave different answers for a link that leads nowhere and for a file outside a sparse checkout. A person who marks a local settings file and edits it now gets a `no` where the line said `yes`.
- **Limits:**
  - the line is still silent, as `git status` is, about a file mode with `core.fileMode` off, about any other change of a submodule with `ignore = all`, and about a changed file outside a sparse checkout with `sparse.expectFilesOutsideOfPatterns` on;
  - in a sparse checkout, a git before 2.41 cannot tell a file that a person marked and deleted from one that is left out, so it stays a `yes`;
  - a clean file marked `--assume-unchanged` is a `no` when a sparse checkout leaves out the `.gitattributes` that sets its line ends;
  - a file with ` -> ` in its name counts as 2 changes when `git mv` renames it and both names are given;
  - rarely, Python drops a signal that comes in the instant in which it clears away a git that has ended. The run then goes on, and Ctrl-C ends it.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` at every close, stop and hand-off that prints the `Safe to close:` line
- **Adopter action:** none, unless the line now names a file with "(git is told to skip it)". When its change is meant to stay on your machine, such as local settings, name the task's own files in `--paths` in place of the folder above it, and leave the mark on. When the change belongs to the task, take the mark off (`git update-index --no-skip-worktree <file>` or `--no-assume-unchanged <file>`), because git commits no change of a marked file, and commit it. If the line names files that your sparse checkout leaves out, its pattern file is gone or cannot be read: run `git sparse-checkout set` with your folders again

### SKILL-MODIFIED: each run fetches a fork's base branch into a ref of its own, and the hand-off template corrects a refused path first
- **What:**
  - `branch-diff-review`, `pr-comment-resolver`, `stacked-pr-planner` and the stacked pull request workflow page (`.ai/git-stacked-pr-workflow.md`): when no remote has the repository that the pull requests go to, the printed fetch by url now writes to `refs/link/<run>/<branch>`. `<run>` is one word of the run's own, and the printed example, `date +%m%d-%H%M%S-$$`, gives two runs that start in the same second different words. Where the entries of 2026-12-26 name `refs/link/<branch>` or `refs/link/dev`, this entry replaces it;
  - `branch-diff-review` step 7 removes that ref, and also the refs of runs that started two or more days ago and stopped before their end. The report's header says whether the run's own ref is gone;
  - `branch-diff-review` step 1 and the workflow page say to ask where the pull requests go also when `gh` gives no answer;
  - the hand-off template says what to do when `close_state.py` exits 2: correct the path that it refused (a wrong name; its own `--repo` for each of several repositories; a file of no repository is left out) and run it again. Only when it still cannot measure is the `Safe to close:` line written by hand.
- **Why:** the worktrees of a clone share these refs. The run that ended first removed `refs/link/dev`, and in another session the count of the commits behind then read 0, from git's error. Of 50 fetches into the one name at the same moment 24 failed at git's lock, and with own names none did. `gh` without a login prints no parent, and for that case the page did not say to ask. A `yes` written by hand after a mistyped path passed `lint handoffs` over an uncommitted file, which the script names once the path is right.
- **Limits:** only `branch-diff-review` looks for what stopped runs left. A ref whose word shows no start time, and a ref `refs/link/<branch>` that an earlier version of these pages made, stay until someone removes them. Until then `cite-check` can pass a citation of a commit that the branch has dropped.
- **Files:** `plugins/orchestration/skills/branch-diff-review/SKILL.md` and its `references/findings-report-format.md`, `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `plugins/orchestration/skills/stacked-pr-planner/references/layer-mechanics.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `.ai/templates/handoff.md`, `tests/test_fork_clone_pages.py`, `tests/test_pr_comment_resolver_fork_fetch.py`, `docs/upstream-sync.toml`, Core's and Orchestration's `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `branch-diff-review`, `pr-comment-resolver`, `stacked-pr-planner` and stacked pull request work in a clone of a fork; every hand-off
- **Adopter action:** none for the skills. A project that already holds `.ai/git-stacked-pr-workflow.md` or `.ai/templates/handoff.md` keeps its copy: copy the changed paragraph in. In a clone where an earlier version fetched by url, `git for-each-ref refs/link` lists what is left; when no run is going on there, remove each with `git update-ref -d <ref>`

### INFRA-MODIFIED: a test that fails only on Python 3.15 now fails CI
- **What:**
  - the Linux cell with Python 3.15 leaves the `portability` report and becomes a job of its own, `newest-python`, with no `continue-on-error`. The Windows and macOS cells stay a report that blocks nothing;
  - `tests/test_ci_workflow_policy.py` fails when that job, or a step of it, carries `continue-on-error` or an `if:`, and when it runs on another system than `checks`, or names no Python or the pinned one;
  - the trap test has no step of its own in the new job: it runs inside the suite, as in `checks`;
  - `AGENTS.md` and `CONTRIBUTING.md` list the new command and say how to run it without rebuilding `.venv`;
  - `.github/dependabot.yml` sets `labels: []` for both ecosystems: it asked for a label `dependencies` that the repository does not have, and Dependabot said so in a comment on each of its 12 pull requests;
  - in the `portability` report the suite's step may take 180 minutes, not 120. The old limit cut 20 of the 64 Windows runs of 2026-12-26, the worst at 88% of its tests. By their progress, the cut runs needed up to about 136 minutes.
- **Why:** the kit's hooks run under any Python from 3.11 up that uv finds, and a change that broke only the newest one passed CI. The rule in `docs/working-on-the-kit.md`, "The portability report", asks for 10 clean runs in a row on `main`. By the evening of 2026-12-26 the cell had finished 91 times there, each time with success. With the flag put on the new job by hand, every earlier policy test still passed, so a rule of its own holds it.
- **Limits:** a merge that waits for `checks` alone does not wait for the new job, so whoever merges reads both. The new job is the slower one: over 60 finished runs on `main` since 2026-12-25 the cell took 29 minutes on average, and `checks` 22.
- **Files:** `.github/workflows/ci.yaml`, `.github/dependabot.yml`, `.github/PULL_REQUEST_TEMPLATE.md`, `AGENTS.md`, `CONTRIBUTING.md`, `docs/working-on-the-kit.md`, `docs/syncing-from-upstream.md`, `tests/test_ci_workflow_policy.py`, `tests/test_ci_gates_documented.py`
- **Affected workflows:** every CI run of this repository; nothing an adopter installs
- **Adopter action:** none

### SKILL-MODIFIED: the page on sharing a task or doc change says that its `gh pr create` has now run on GitHub as printed
- **What:** the run status of `sharing-a-change.md` and the "Not verified" line of the adoption guide say that the command of step 7 that opens the pull request ran on GitHub as printed, on 2026-12-26. The request for a review is still marked as not run there.
- **Why:** both pages said it had run only in another form. It has since run as printed, during a trial on 2026-12-26.
- **Files:** `plugins/core/skills/team-progress/references/sharing-a-change.md`, `docs/adoption-guide.md`
- **Affected workflows:** `team-progress` and `team-docs`, which share a change through this page
- **Adopter action:** none

### INFRA-MODIFIED: on Windows, the worker watch reads each file's time from the disk, and the compaction card finds the main worktree behind a folder link
- **What:**
  - `watch_workers.py`, the script of `orchestrate` that reports how old each worker's last change is, asks the disk for a file's time. On Windows it took the time that the folder listing gave;
  - `reorient_after_compact`, the hook that prints the compaction card, resolves the project folder before it follows a relative path in the worktree's `.git` file.
- **Why:** a listing's time on Windows can be behind, and a file deleted a moment later still has one. The report named such a file as the newest, and a worker that had just saved its file could read as LATE or STALLED. Windows also takes a `..` and the name before it out of a path as text. So a linked worktree with a relative path in `.git` (git's `worktree.useRelativePaths`, off by default), opened through a link to its folder, got no card after a compaction.
- **Limits:** on a Windows computer where long paths are off, a file whose path is longer than 259 characters is now left out of the worker report, as a folder that deep was before. This is from Microsoft's documentation, not from a run.
- **Files:** `plugins/orchestration/skills/orchestrate/scripts/watch_workers.py`, `plugins/core/hooks/reorient_after_compact.py`, `tests/test_watch_workers.py`, `tests/test_reorient_after_compact.py`
- **Affected workflows:** `orchestrate`, when it checks on running workers; a Claude Code session after a compaction, where the card is on
- **Adopter action:** none

### SKILL-MODIFIED: the backup before a branch switch can be restored whatever the user set for reading diffs
- **What:** two scripts read git's own diff, not the one that the user's settings shape
  - `branch-switch`'s `pre_switch_backup.py` writes both patches so that `git apply` can read them again, also with a diff tool (`diff.external`, `GIT_EXTERNAL_DIFF`, a driver's `command`), a text conversion (`textconv`), colour (`color.ui always`), other path prefixes (`diff.noprefix`, `diff.srcPrefix`, `diff.dstPrefix`), `diff.relative`, fewer context lines (`diff.context`, `GIT_DIFF_OPTS`), `diff.submodule log` or `diff.ignoreSubmodules all`;
  - the backup also holds `tracked-against-head.patch`, all tracked changes in one patch against `HEAD`, and names the files that a stopped merge left unmerged on a line that starts with `UNMERGED`: only that patch restores them;
  - `learning-consolidator`'s `drain_audit.py` passes over a diff tool and a text conversion when it looks for the lines that a drain added.
- **Why:** the backup said "Saved" and could not be restored. In a trial with three changed files, `git apply` took none of them back when a diff tool or colour was set, because the patch held the tool's output. With a text conversion or a driver it took back one of three, and with `diff.relative`, run from a subfolder, the patch held only what lies below that folder. The audit, with a diff tool set, called a lesson that had landed a possible loss. During a merge that stopped at a conflict, git writes an unmerged file as a combined diff, and `git apply` left that file out with exit 0, in five of the six kinds of conflict tried.
- **Limits:** a backup still holds only the names of untracked files, and from a subfolder only the names below it. Changes inside a submodule are not saved, only the commit it stands at. The patch against `HEAD` restores what the working tree held, not which side of a conflict was already added. The switch's own stash is not touched by this.
- **Files:** `plugins/core/skills/branch-switch/SKILL.md`, `plugins/core/skills/branch-switch/scripts/pre_switch_backup.py`, `plugins/core/skills/learning-consolidator/scripts/drain_audit.py`, `tests/test_branch_switch_backup.py`, `tests/test_drain_audit.py`
- **Affected workflows:** `branch-switch`, its mandatory backup; `learning-consolidator`, the audit after a drain
- **Adopter action:** none for new backups; before you rely on an older one in `.git/pre-switch-backups/`, run `git apply --check` on its patches if you have one of these settings

### SKILL-MODIFIED: the review script reads the repository it is started in, names a closed folder behind `..`, and reads names outside ASCII
- **What:** in `post-task-review`, `review_core.py`
  - reads the repository of the folder it is started in, whatever git variables are set. Not passed on to git are those that name another repository or index (`GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_INDEX_FILE`, `GIT_OBJECT_DIRECTORY` and others that git lists as local to one repository) and those that change how git reads a path (`GIT_LITERAL_PATHSPECS` and three like it). When `GIT_DIR` is set, the first line says that it is not used. Variables that carry git configuration (`GIT_CONFIG...`) and `GIT_CEILING_DIRECTORIES` still count;
  - takes a `..` out of a `--roots` path by its text, as git does. `--roots src/../lib` names a folder in `lib` that the account may not open, as `--roots lib` does; an earlier entry named that case as left out. Where a link before the `..` leads elsewhere on disk, git's reading is searched as before, and a NOT CHECKED line says so, exit 2;
  - prints a NOT CHECKED line and exits 2 for a root that git refuses, such as `:(bad)src`, also when a folder is closed to the account;
  - names a changed definition or value whose name starts with a letter outside ASCII, in every language it reads;
  - reads the changes as git itself writes them, whatever the user has set. Passed over are a diff tool (`diff.external`, `GIT_EXTERNAL_DIFF`, a driver's `command`), a text conversion (`textconv`) and additional context lines (`diff.interHunkContext`, `GIT_DIFF_OPTS`). So a removed test line behind a text conversion that prints nothing is a row now; its file was NOT CHECKED, exit 2.
- **Why:** each was a wrong or a missing answer. Started by a git hook of another repository, or with `GIT_DIR` set by hand, the script listed that repository's files and exited 0; in a hook of a linked worktree it took the folder it was started in for the top. With `GIT_LITERAL_PATHSPECS` set it searched 0 code files and said that nobody reads a changed name. A closed folder behind `src/../lib` was not named when the plan led elsewhere, exit 0. A refused root beside a closed folder ended in a traceback, exit 1. A changed signature of `über` was named nowhere. For a user with a diff tool set in git, the script derived no name at all and exited 0; with context lines set it missed some.
- **Limits:** a name is read up to its first combining mark, so a name in a script that writes vowels as marks can be cut short; the script's output says so. A path in git's own `:` form is not checked for a link before a `..`.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_core.py`, `tests/test_review_core.py`, `tests/test_review_core_test_changes.py`, `tests/test_git_hook_environment.py`
- **Affected workflows:** `post-task-review`, Step 0 and the steps that read the script's output
- **Adopter action:** none, unless you point git at the project with `GIT_DIR` alone: the script then exits 2, or reads the repository around the folder, and says that `GIT_DIR` is not used; give the folder a `.git` file that names its git folder

## 2026-12-26

### SKILL-MODIFIED: the review script reads the lines of a plan as people write them, and a heading no longer excuses an empty plan
- **What:** `post-task-review`'s `review_core.py --plan <file>`
  - reads a path after a number (`1.`), after a checkbox (`[x]`) and in each cell of a table row, with a line number or a colon after it (`src/a.py:12-40`, `src/a.py: the new argument`), and the list that goes on from it (`a.py, b.py and c.py`). In a line with backticks it reads each path in them that git or the disk holds, one that the line only mentions too, and the first text with the form of a path, for a file still to come. The line's first path, with the list that goes on from it, shows whether the plan's work was done; a change to a path that the line only mentions (modify `src/a.py`, not `src/b.py`) is reviewed and does not count for that;
  - counts the lines that name no path (a sentence, a command, a heading without `#`) in one output line, with the number and the first words of up to five of them, and says there that a line that begins with `#` is neither read nor counted. Such a line covers nothing, and it is no longer taken for a file that is still to come: a plan of such lines alone, or beside full paths that cover no change, exits 2;
  - names each changed file that the plan says not to modify, with the plan's line: "changed, though the plan says not to modify: src/b.py (line 5)". One form forbids: a label of its own (`Files NOT to modify:`, `Do not touch the following files:`), with the paths right behind it, else with the items directly below it that begin with a path. The items are of one kind (`-`, `1.`, `- [ ]`, table rows, lines without a bullet), blank lines can stand between bullets, an item's reason can go on below it, further right, and a line that is only a comment can stand between the label and its list. As a heading, or where its line or its cell holds no more, the label needs no colon, and in a table's first row it forbids its column. Emphasis on a word of it (`Files **NOT** to modify`) or an emoji before it changes nothing. Such a file is reviewed like any other, but it is not the plan's work: a plan that covers no other change exits 2, and the message says what to reword;
  - lets no other wording decide. A remark (`src/b.py` (read only)), a sentence (do not touch `src/b.py`), words where the paths should stand, `except` or `but` on the line, a label for files, folders, paths, modules or code that ends with such words (`Existing files NOT to modify:`), and a line behind the list leave the exit code as if the words were not there. A NOTE names the changed file and the line to check: "a line, or a label above it, may say that a changed file is not to be modified; check it: src/b.py (line 12 ...)". A heading, `Files to modify:` and, on a line without a bullet, the plan's next field (`Files:`, `Tests:`, `Changes:`, `Steps:`, `Tasks:`) end the list, and no NOTE tells of what stands behind them, nor of a file that a line without such words plans by the same path. `none` or a dash behind the label opens no list;
  - prints NOT CHECKED, exit 2, for a plan path in another spelling than git's (in other letter case on a disk that ignores case, or through a link) when a change was missed there or cannot be told, and says which spelling to write, a folder with its slash. Where nothing changed, a NOTE says it and the exit code stays. A path that a link leads out of the repository is told in words of its own; it stops a plan of which no change was read. One behind links that lead to each other is NOT CHECKED.
  - and `SKILL.md` no longer says that the page on reading gate output holds five measured cases: it holds more
- **Why:** the exit code is the gate of the review. `1. src/a.py`, `- [x] src/a.py` and a table row were read as the paths `1.`, `[x]` and `|`, each counted as "a file that is not there yet", and the run passed with none of the plan's files in it. So did a plan of mistyped paths below the line `Files to change:`, and `Src/A.py` for the changed `src/a.py`. A change to a file that the plan lists under `Files NOT to modify` counted as the plan's own work, and nothing said so. In 62 real plans, each with up to three of its files changed, the old script missed 70 of the changed files that the new one reads, and none was lost.
- **Limits:** a path further on in a sentence without backticks is not read, neither is the target of a Markdown link nor a path in quotes. Without backticks a path ends at its first space. For a file that is not there yet, the name must end like `.py`, end in `/`, be one such as `Makefile`, lie in a folder that is there, or be typed `./NAME`; so a branch name (`feature/x`) or `CI/CD` is no path, and `Next.js` at the start of a line still is one. A folder in a list or a table is written `src/`. Still not read: a path behind a label without backticks (`**Files to modify:** src/a.py`), and a second path behind an arrow, a `&` or a `/`, or in bold of its own. Taken for a file that is not there yet, so that a plan of such names alone passes with nothing reviewed, as before: a list without spaces (`src/a.py,src/b.py`, `{a,b}.py`), a path with a mark at it (`src/a.py(new)`, `@a.py`, `src/a.py::test_x`, `src/a.py#L3`), a name without its folder (`a.py` for `src/a.py`), a name from the code (`Reader.load`) and a pattern in another letter case (`*.PY`, `src/A?.py`); the output lists them under "in plan, not changed". No longer read: `- * (all files)`, and a pattern without an ending that only git-ignored files match (`*cache*`). A folder that is itself a link in git, written with its slash (`.claude/skills/`), is told as not changed though a file behind it did change. A folder in backticks behind the first path of a line is written `docs/`. When what a line names first in backticks is no path (`Reader.load`, `verbose`), the first path behind it that is there counts as the plan's work, also when the line only mentions it; so in "`Reader.load` takes the flag that `docs/guide.md` describes" a change of the guide alone passes, where the old script stopped if the plan named another file that did not change. A file that the plan forbids in another form than the one above passes when it alone changed, with the NOTE. In 219 real plans, 167 changed files stood in a field or a section `Files NOT to modify` alone: 101 are named as forbidden, 64 in the NOTE, and two, which a sentence there only mentions, in neither. 19 of the 215 plans that had files of their own changed get the NOTE too. No NOTE tells of a file below a field such as `Tests:` in the middle of such a list, nor of one below a bold label beside an empty one (`- **Files NOT to modify:**`, then `- **Shared:**`), nor of one below `# Do not touch`, which with one `#` is read as a comment, nor of one in a table's row below a comment, nor of one that a table forbids by a row above it, by a column such as `Modify?` with `no` or by a column's head in other words (`File NOT to modify`), nor of wording that the script does not know (`Keep:`, "only for context", `What NOT to modify:`, `Directories NOT to modify`, `Existing files not to modify in this task:`). A file that one line plans and another forbids, by itself or by a folder above it, is named as one not to modify. The other way round, a plan stops although its own file changed when no other line plans a changed file and its own stands directly below such a list as an item of the same kind, with neither a heading nor a label between them, or when only the file in a table row's second cell changed. The file is in the review then.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_core.py`, `plugins/core/skills/post-task-review/SKILL.md`, `tests/test_review_core.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review`, Step 0 and the steps that read the script's output
- **Adopter action:** none, unless a script of your own passes a plan: one that holds only headings or sentences, whose changed files are all ones it says not to modify or only mentions behind another path, that names a changed file in other letter case, or whose files all lie behind a link out of the repository, now exits 2, and so does one with a path behind links that lead to each other, and one whose own files stand directly below a list of files not to modify, as items of the same kind (write `**Files to modify:**` between them), and one whose only paths stand behind a label without backticks (`**Files to modify:** src/a.py`), which passed with nothing reviewed; write the path that a line is about first in it or as its first in backticks, as git spells it

### INFRA-MODIFIED: the misread check of the shell-prefix hook is linear for a run of closing parentheses
- **What:** with `deny_misread_shell` on, `gate_shell_prefix` reads a run of `)` in one step. Its answers are the same. Core's README says, beside the key, that a hook of 1.4.0 or older does not know it.
- **Why:** 200,000 `)` took 4.7 seconds, and the script's docstring said the scan is linear. A member with an older kit gets a warning on each call and no judgement at all, the `cd` rule included, and only the changelog said so.
- **Files:** `plugins/core/hooks/gate_shell_prefix.py`, `plugins/core/README.md`, `tests/test_gate_shell_prefix.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** sessions in a project that sets the key; no other
- **Adopter action:** update everyone who shares the switch file before you add the key

### INFRA-MODIFIED: a write of the team map stops at text the team put inside its block, keeps front matter first, and gives true advice on a held service
- **What:**
  - `service-index`, its dry run too, stops with exit 2 at text inside the team map's block that is no part of the table. It names the file and the line, says where to move the text, and writes nothing. Words added to the `Spec location:` line count too;
  - a first write puts the kit's blocks below the front matter and the title that a `CLAUDE.md` or an `AGENTS.md` opens with, and `team-project parent-claude --write` does the same. Where the end of the front matter is not certain, they go to the top, as before. The message for a file where Claude Code may read no import, and the page about it, name the same place;
  - the advice on who may accept a held service asks for a `git status --ignored` that shows none of the files it names. So it also covers a file that git does not track, and a clean clone may take out a value that came from an ignored file in a colleague's clone. A service with no git remote and no Clone URL in the map gets a text of its own: accept nothing if the team shares the service, else look at the files. The team guide's steps for a changed service now name the same case;
  - when only test data still declares a value that the kit wrote into the map, the line on that document says so.
- **Why:** a write composes the block anew, so a note the team had put beside the table was gone, with exit 0 and no word. Front matter counts only at the top of a file, so blocks above it turned it into plain text. The earlier advice let a clone write an untracked generated file into the team's map, stopped the clean clone that should take such a value out, and asked a service without a remote to pull a branch that it does not have.
- **Limits:**
  - the way back to the old layout (`--in-agents-md`) loses one blank line that already stood right below a file's front matter or title;
  - the overview and the team block are still written anew, without a look for text the team added to them: keep such text outside these blocks. For the pointer in `AGENTS.md`, see the entry of 2026-12-27.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `workspace.py` there, `plugins/core/skills/kit-setup/references/workspace-mode.md` and `team-project.md`, `plugins/core/skills/spec-driven-dev/references/multi-service.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_service_index.py`, `tests/test_team_project.py`, `tests/test_writer_advice.py`
- **Affected workflows:** `kit-setup` in workspace mode and in a team project; `spec-driven-dev`, where it offers an update of the map
- **Adopter action:** none, unless a run stops at a line of yours inside the map's block: move that text to where the message says, then run again. An earlier release removed such text without a word: the history of the map file shows what is gone. Front matter that an earlier release put below the kit's blocks stays there: move it back to the first line by hand

### INFRA-ADDED: `lint overview` names the table rows of a spec overview that a page cuts off
- **What:** `lint overview FILE` reads every table of a spec's `overview.md` and names each row with more or fewer cells than its header, with the line and both counts. It writes nothing, is report-only (exit 0 with findings) and is never part of `lint all`. Its last line is `OVERVIEW OK`, `OVERVIEW BROKEN`, or `OVERVIEW NOT CHECKED` with exit 2 for a file it cannot read or one that holds no table. The `spec-driven-dev` page on overviews gives this command in place of its rule to count the cells by hand, and the rule covers approvals as well as answers.
- **Why:** text typed after a row's empty last cell doubles the pipe, and a page drops every cell past the last column, so a recorded approval or answer is not seen. In 114 overviews of the kit's own work (562 tables, 4,569 rows, older copies included) the check named 38 such rows. Each one hid real text, and a second Markdown reader agreed on every row. Most date from before the hand-count rule, and nothing had pointed them out since.
- **Limits:** a quote, a numbered line or a deeply indented line that holds a pipe and stands right under a row is counted as a row. A table in code indented by four spaces is read as a table, though a page shows none there. A one-column table with a bare `---` under its header, and a table inside a quote, are not read.
- **Files:** `plugins/core/src/lemmi_ai_kit/spec_tables.py`, `cli.py` there, `plugins/core/skills/spec-driven-dev/references/overview-and-changes.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_lint_overview.py` (new)
- **Affected workflows:** `spec-driven-dev`, when an approval or an answer is recorded in an overview
- **Adopter action:** none; to find rows hidden earlier, run `lint overview` once on each open spec's `overview.md`

### INFRA-MODIFIED: two maintainer pages, one testing rule and two slow-reader tests say what happens
- **What:** `CONTRIBUTING.md` and `docs/working-on-the-kit.md` say that a skill's profile is its pack's own name and that `pack_for_profile()` needs no edit. `AGENTS.md` no longer says that the `test-conventions` skill loads by itself in this repository. The escaped-requirements test and the learnings-buffer test print the ratio of their time at 2n to their time at n, and warn from 3.
- **Why:** the two pages described a mapping of six profiles that the function no longer needs. The skill loaded in none of 150 threads that edited the kit's Python (2026-12-15 retrospective). A reader with a small quadratic part passes a wide time bound: planted ones read 3.9 and 4.0 while the bounds passed.
- **Files:** `AGENTS.md`, `CONTRIBUTING.md`, `docs/working-on-the-kit.md`, `tests/test_service_index.py`, `tests/test_handoff_ledger.py`
- **Affected workflows:** maintaining the kit only
- **Adopter action:** none

### SKILL-MODIFIED: the set-up pages quote branch names, stop at a push address that differs, and leave the Python rules out of a project without Python
- **What:**
  - in the git commands of `kit-setup`'s publish, share and workspace pages, and of the team guide, every placeholder for a branch name stands in double quotes. A name that holds a double quote, a `$` or a backtick stops the run, and the lead is asked for another name;
  - publish, step 2 prints each address a push goes to and the address `origin` is fetched from, without user part and query, and goes on only when they name one repository;
  - the workspace page says when a service folder's rules load in a session started at a monorepo's top: in Claude Code once the session reads, writes or edits a file in that folder, in Codex only in a session started at or below it;
  - `kit-setup` takes the `Python rules` section out of the `AGENTS.md` it fills when the user confirmed languages without Python. A team project keeps it, and so does a file whose section was changed;
  - the README, the adoption guide and the FAQ say that the command a refresh prints shows what a new write would change. It writes nothing by itself.
- **Why:** `a;id` is a valid branch name, and the printed push of such a branch ran `id`. `preflight` compares with the address `origin` is fetched from, so with another push address an older commit that nobody had read could reach another repository; a planted key did in a trial. The page said that a service's rules load only in a session started in its folder, which is wrong for Claude Code. A Go project carried 1,179 bytes of Python rules into every session until someone deleted them by hand.
- **Files:** `plugins/core/skills/kit-setup/SKILL.md`, its `references/team-project.md` and `references/workspace-mode.md`, `README.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-as-a-team.md`, `tests/test_scaffold.py`, `tests/test_team_project_page.py`
- **Affected workflows:** `kit-setup`, its workspace mode, and publishing, sharing and joining a team project
- **Adopter action:** none; in a project without Python that an earlier release set up, delete the `### Python rules (Python projects)` section of `AGENTS.md` if you do not want it

### INFRA-MODIFIED: the pages say that in Codex a person names the skill
- **What:** the README, the adoption guide and the FAQ say that a skill loads by itself in Claude Code. A new part of the README's Codex install, "In Codex, name the skill you want", says what to do in Codex: ask for a skill by its full name, write the Python pack's two skills once into the project's `AGENTS.md`, or bring the descriptions back with the setting that Codex's own page names. The team guide says it for the two team skills, and the part on a company's own plugin asks for a skill name that tells what the skill is for. The line on the convention skills in the `AGENTS.md` that the kit writes into a new project names Claude Code too.
- **Why:** since Codex CLI 0.176.0 (10 December 2026) the list of skills that Codex gives its model holds by default only names and locations, no descriptions. The pages still promised for both programs that a skill loads when its topic comes up. A Codex user who trusted that got no Python conventions and no word about it.
- **Limits:** read in Codex's documentation and source at release 0.180.0, not run. The short description of the Python pack in the plugin lists still says "conventions your agent loads".
- **Files:** `README.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-as-a-team.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`
- **Affected workflows:** every skill in Codex, the Python pack's two convention skills first
- **Adopter action:** in Codex, name the skill you want, and write the README's sentence for the Python pack into your `AGENTS.md` once; in Claude Code none

### INFRA-MODIFIED: the scaffold keeps a `CLAUDE.md` that `AGENTS.md` links to, and lists the files under a broken link
- **What:**
  - where `AGENTS.md` is a link to `CLAUDE.md`, `scaffold` no longer writes the kit's `@AGENTS.md` into that file, with `--reseed` or on a plain run where the `CLAUDE.md` is not there yet. The file is listed as skipped, with the reason;
  - a `.ai` folder, or a folder in it, that is a link to nothing or to a file no longer ends the run. Its files are listed as skipped, the rest is written, and the dry run says the same;
  - the reason for a link that loops also names a chain of links too deep, and the help of `--force` and `--reseed` names the files that a link keeps from being written.
- **Why:** both names are one file there, so `--reseed` replaced the project's rules by an import of itself. A broken link ended the run with the system's `File exists`, in part after files were written, while the dry run had promised all of them.
- **Limits:** on a disk that ignores letter case, an `AGENTS.md` that links to a `claude.md` that is not there yet still gets the import of itself, as before; no text is lost.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `cli.py` there, `plugins/core/skills/kit-setup/SKILL.md`, `docs/working-on-the-kit.md`, `tests/test_scaffold_links.py`
- **Affected workflows:** `kit-setup`, in a new project and on a refresh
- **Adopter action:** none; where a run lists files under a link that leads to no folder, repair the link and run it again

### INFRA-MODIFIED: the team project checks tell two servers on one host name apart, and `where` names the folder to ask from
- **What:**
  - `team-project status`, `team-project where` and `team-docs stale` compare the port too when a clone's remote and the Clone URL in the team map have one scheme and one host name. https without a port means 443. An ssh address without one still matches any, since each machine's ssh settings can hold the port, and between https and ssh no port is compared;
  - from a repository beside the services that the team map does not list, `where` names the team project's main checkout, the folder to ask from;
  - a `.git` that is a link into a folder the system closes is "could not measure" on every Python version;
  - after the host deleted the only branch and a pruning fetch, the answer names that branch, and no longer says that nothing was fetched;
  - `SECURITY.md` says that `team-project preflight`, and `board --page` when it reads the files on disk, can start a content filter, such as git-lfs's, as `git status` does. Both did so before.
- **Why:** a clone from a second server on one host name read as the team's own, and `team-docs stale` could call a doc unchanged over it. The filter stays on, because switching it off was measured to be worse: a pushed file that only got a new time was then judged by its raw content, and a project that was ready to push was refused.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_project.py`, `git_objects.py` there, `SECURITY.md`, `docs/working-on-the-kit.md`, `tests/test_team_project.py`, `tests/test_team_project_where.py`, `tests/test_shared_branch.py`
- **Affected workflows:** `kit-setup` in a team project (`status`, `where`, `preflight`); `team-docs` and `team-progress`, which start from `where`
- **Adopter action:** none; if `status` now says `present, other remote` for a service on a port of its own, correct the Clone URL in the team map or the clone's remote

### SECURITY: `learnings-file` starts no program that a project's git settings name, and git itself says whether a repository is bare
- **What:**
  - `learnings-file` asks git about the task's lessons file with the file monitor, every content filter and the fetch of a missing object switched off, also where the project's folder itself holds a git folder's files. The repository that holds the project answers, also when a git hook sets `GIT_DIR` for another one;
  - the runner that several commands share for git no longer passes `GIT_CONFIG` on, because that variable hid a project's filters from the list of those to switch off;
  - whether a repository is bare, which decides where the usage records of a linked worktree go, is read by `git config` from the files that git itself goes by, in place of a pattern of the kit's own.
- **Why:** a project that came as an archive or a copied folder brings its `.git/config` along. When the task's lessons file was there already, `learnings-file` ran a plain `git status`, which starts the programs that this file names. A planted one started in 29 of the 100 repository layouts tried, and starts in none now. The kit's own pattern missed `[core] bare = true` on one line, a number and a file longer than 64 KiB, and took a `bare` of any other section, so usage records could go to the wrong folder.
- **Limits:**
  - in a project with a content filter for Markdown files, such as git-crypt's, a committed lessons file counts as held once git has to read it again, as in a fresh clone. Sessions that each ask from a fresh clone can so climb from `<slug>--2.md` to `<slug>--9.md`, and the one after that gets exit 1 and no file;
  - the same happens, session by session, in a project that git knows only through `GIT_DIR` and `GIT_WORK_TREE`, since neither is used.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `git_objects.py` and `workspace.py` there, `SECURITY.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `plugins/core/skills/task-learnings/references/learnings-format.md`, `tests/test_learnings_file.py`, `tests/test_kit_project.py`, `tests/test_program_lookup.py`
- **Affected workflows:** `task-learnings` and every skill that asks `learnings-file` for its path; the usage records of a linked worktree
- **Adopter action:** none for most projects. With a content filter for Markdown files, and in a project that you trust, run `git status` once in each new clone, a few seconds after it was made, before a session asks for its lessons file: git then starts the filter and notes that the files are unchanged. In the first second it notes nothing. Where only `GIT_DIR` and `GIT_WORK_TREE` lead to your git folder, add a `.git` file to the project that holds `gitdir: <folder>`

### SKILL-MODIFIED: the clean-up gates look for readers in every repository around the project, no longer pass a target that is not there, and take no name for another
- **What:** in the script of `initiative-cleanup`,
  - what keeps a file counts in every repository around the working folder and around the target, up to the outermost: `refs`, `fundep`, `extraction` and `evidence` search them all and print each folder. What lets a file go (code that implements it, a settled record that cites it) counts only in the project; a record in a worktree or a clone that lies inside the project counts as the project's. Where the script lies no longer decides what is searched: before, the plugin's own repository was read when `~/.claude` is under git, and a workspace or a parent project was not read when the plugin lay outside it;
  - `refs`, `fundep` and `extraction` print the full path of the target, and each of these answers lists under "not searched" what it did not read: the repository that holds the script when the working folder and the target lie elsewhere, the repositories that `--within` leaves out, a link to a folder elsewhere, and a file or folder that cannot be opened. These lines do not change the exit code, so a pass beside "it cannot be opened" means not measured; only a record that `extraction` cannot open is exit 2. `evidence` lists the first kind alone. What a gate leaves out by kind stands in none of these lines: `fundep` opens only `.sh`, `.bash`, `.ps1`, `.py`, `.yaml` and `.yml` files, `extraction` only records, and the three pass over what lies in `.ai/tmp`, `backups`, `node_modules` and `__pycache__`, which only `refs` says;
  - paths are read from the working folder, or from the top of its repository when a copy of the script lies in that repository, as before. In a project without git that folder is the root for every command, also when the plugin's folder is under git, or a home folder that holds the plugin: a folder of which git holds no file is no part of the repository around it;
  - `refs`, `fundep` and `extraction` know a target as it was typed, in full, and by its path from each folder that holds both the file and the target, in both Unicode forms and in the letter case of the disk. That path needs a folder before the name: `refs` and `fundep` take `./` and `../` off first, so they do not know `../design.md` in a folder below the file, `./0001-x.md` beside it, or `../billing/design.md` in `specs/orders/` for the folder `specs/billing` (they do know it for the file, and for a folder directly in `.specs` or in a searched repository). `extraction` knows no settled record that writes `./` or `../` before the path. So `tasks/x.md` in the README of a service of a monorepo is that service's own file, also when it was typed as `services/a/tasks/x.md`, and `../billing/design.md` in another initiative names `.specs/billing`. A target may be written as `./<path>`, in full or from a folder of the project;
  - `refs` and `fundep` print "could not measure" and exit 2, with the folders they searched, when the target does not exist. One that is gone on purpose is still measured: when git holds it in the index or in the history of `HEAD`, the answer is about what still names it, and a NOTE says where git holds it, that nothing of that name is there to delete, and that a renamed file needs a question of its own;
  - more than 100,000 files around the project end the search, never with a pass: exit 2, or exit 1 with what was found until then and the words that not all was read. The new option `--within <folder>` of `refs`, `fundep` and `extraction` names the outermost folder to search and has no limit; the message prints it filled in, first for all files, then for the project alone with the reader that this may miss. When every hit of a whole search lies around the project and may mean another target of that name, `refs` and `fundep` name each file that holds one, ask to open them, and print the `--within` call that leaves them out, such as another checkout;
  - `extraction` takes a settled record only for the brief that it names: the record writes it in full or by its path from a folder that holds both, and that path leads to no file nearer to the record. `briefs/x.md` in the record of another initiative or of another service is that one's own brief;
  - `refs` and `fundep` read the files of a neighbour whose name begins with the target's: a line in `.specs/billing-v2/` that names `.specs/billing/` counts;
  - `coverage --per-file` takes a bare file name only when one file has it. For two files with one name the plan writes each path, from the project root, from the initiative (`./notes.md` for one at its top), or a part of it that fits one file only. A name after a slash is the end of a path: a plan for `.specs/b/design.md` does not cover `.specs/a/design.md`;
  - `coverage`, with and without `--per-file`, and the settled citations of `extraction` count a name only where it stands whole: `release-notes.md` does not name `notes.md`, and `billing-v2` does not name `billing`;
  - `census` flags an entry whose files git ignores as "NO GIT HISTORY - deletion is permanent", and one with tracked and ignored files as "MIXED - its ignored files have no git history". Its two totals count them and say how many are there by ignored files alone. This flag does not change its exit code;
  - `coverage` of a folder that does not exist says so and exits 2;
  - when `census` fails a folder that is a repository of its own, it prints the call that counts its files. The skill page shows that call beside the census of Step 5.5a too;
  - `census` names each repository below the target and fails, whatever the repository around it tracks: a clone with no file checked out, a bare one, one that git ignores, one in a `backups` folder. It counts the files in `backups`, `node_modules`, `__pycache__` and `.ai/tmp` folders, which it left out before without a word. What git ignores in a `node_modules` or `__pycache__` folder has a count of its own and flags nothing, because a tool makes it again.
- **Why:** a person deletes files on these answers. With a typing mistake in the target, `refs` said 0 references and `fundep` said PASS, both with exit 0. They said the same for a service's `.specs/billing` that the workspace around it reads, for `.specs/billing` while a program in `.specs/billing-v2/` read a file of it, and, for a user whose `~/.claude` is under git, for every target, because they searched that folder and not the project. `refs` also passed `services/a/.specs/billing` and `services/a/tasks/x.md` when the service's own files write the short path, and a link such as `../billing/design.md` from one initiative to another. `extraction` called a brief spent on the word of a record that means another brief of the same name. A plan that named `notes.md` once covered every file of that name, and a plan for one initiative covered the `design.md` of another. An ignored file, which no commit holds, had no flag, so it looked as safe as a tracked one. A clone without files, whose commits may be nowhere else, passed, and a target inside `backups` or `.ai/tmp` passed as "0 files on disk".
- **Files:** `plugins/orchestration/skills/initiative-cleanup/SKILL.md`, `plugins/orchestration/skills/initiative-cleanup/references/artifact-kinds.md`, `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`, `tests/test_audit_cleanup_targets.py`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `initiative-cleanup`, Steps 0, 4b, 4b-bis and 5.5a
- **Adopter action:** run the gates again for a clean-up that is planned and not yet carried out: `refs` and `fundep` may find readers around the project now, `extraction` no longer counts a record that writes a brief's bare name from another folder (write its path from the project), and a plan that passed `coverage --per-file` may fail, and then it needs the paths that the message prints. In a worktree that lies inside its main checkout the main checkout is searched too; `--within <worktree>` leaves it out. For a brief, `refs` now also lists the clean-up plan itself and the settled record that `extraction` requires where they write a short path such as `briefs/x.md`, and exits 1: these two lines are expected, every other one stops, as Step 5.5a of the skill page says. A pass is no proof that nothing reads the file: `--help` lists what the gates do not see. A script of your own that reads the exit code of `refs`, `fundep` or `extraction` should treat 2 as unknown. A `census --root .` in a project that holds other repositories, such as worktrees or clones, now names them and fails

### INFRA-MODIFIED: the lessons audit keeps an index that the caller made, and `audit-skills` names the lines where it cannot tell a list item from code
- **What:** three repairs of changes that this release brings:
  - `drain_audit.py` reads the index that `GIT_INDEX_FILE` names, as git does, wherever that index lies. Only one in the git folder of another repository, or of another working tree of the project, is left out, and one line on standard error says so;
  - `audit-skills` prints a NOTE for a code block in `CLAUDE.md` whose two fences Markdown does not pair: one with a line indented less than its opening fence, and one that starts in an HTML comment that ends inside it. The NOTE names the lines whose items are not judged. A block whose fences belong together still gets no finding;
  - the session report on one session (`--session`) no longer waits for ever when a named pipe lies beside the transcripts.
- **Why:** the audit left out every index outside the project's git folder. A commit made with an index of the caller's own, a usual way to commit some files and leave the staged ones alone, could then leave the new home of a lesson behind, and the lesson read as landed, with exit 0. Markdown ends a code block with the list item that holds it, and reads no fence in an HTML comment. So the second of two items that each lack a closing fence is a listed skill, while the audit took it for an example, and a made-up name there passed without a word: 43 times on 8,000 pages made by chance, and not once now.
- **Limits:**
  - when another repository's commit uses an index outside every git folder, nothing shows whose it is, and the lessons audit reads it, as before;
  - `audit-skills` does not see every way in which Markdown pairs fences otherwise. A made-up name can still pass between two fences in the lines of another HTML tag, and above a closing fence that is indented by four or more;
  - a session report on all sessions still waits on a named pipe among the transcripts, as before;
  - the NOTE can come for a sound block that is indented and stands in no list item. The lines it names can reach the end of the file, because the fence that seems to close the block may open one.
- **Files:** `plugins/core/skills/learning-consolidator/scripts/drain_audit.py`, `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/skills/session-retrospective/scripts/` (`extract_sessions.py`, `test_extract_sessions.py`), `tests/test_drain_audit.py`, `tests/test_checks.py`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `learning-consolidator` and `consolidation-critic`, which run the lessons audit; `audit-skills`; `session-retrospective`
- **Adopter action:** none for most projects. If `audit-skills` prints the new NOTE, give the code block it names a closing fence, and indent the block's lines and both fences alike

### RULE-MODIFIED: this repository's bytecode rule counts `uv run python -B` again
- **What:** the exception that this release announced for `uv run python -B` is withdrawn, with its test. `.ai/rule-actions.json` is as it was before.
- **Why:** the exception turned round a decision of 2026-12-10 and did not say so. Such a run writes no bytecode itself, but a Python that it starts gets no `-B`, while the environment variable that the rule asks for reaches it. The decision had weighed that, and the exception brought no new fact.
- **Files:** `.ai/rule-actions.json`, `tests/test_rule_actions_file.py` (deleted), `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** the rule counts of `session-retrospective` in this repository
- **Adopter action:** none

### SKILL-MODIFIED: corrections on pages: the second plan check of a day, what updates `origin/<branch>`, and the claim checker's budget
- **What:**
  - `plan-critic` names the task file of its citation check with the number of the run, and says that the findings printed below a refused task file stand;
  - `parallel-session-safety` and `pr-comment-resolver` no longer say that only a fetch updates `origin/<branch>`: your own push of that branch does too. In `parallel-session-safety` the ancestry check stands on a line of its own again;
  - `prior-art-review` no longer calls 45 claims a cap: a longer list costs its number of claims times 2.5k tokens. The message of `check_catalogue.py` says that the mark on a run mechanism goes before a closing `confirmed by:`;
  - the page on the session report's output says that `homeReads` takes the names in `skillFiles` from a transcript too, beside the root;
  - `ai-improvement-tracker` names the synthesis of 2026-12-15 among the sources of its signal rules, and two predictions of this release say who takes the count.
- **Why:** the plan check runs twice on one day. The second run named the first one's task file, and a reader who followed the page recorded the file error and dropped the findings below it.
- **Files:** `plugins/core/skills/plan-critic/SKILL.md`, `plugins/core/skills/ai-improvement-tracker/SKILL.md`, `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `plugins/orchestration/skills/parallel-session-safety/SKILL.md`, `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`, `plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py`, `.ai/improvement-hypotheses.md`, `docs/upstream-sync.toml`, the `plugin.json` stamps of Core, Orchestration and Prior Art, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `plan-critic`, `parallel-session-safety`, `pr-comment-resolver`, `prior-art-review`, `practice-fit`, `session-retrospective`, `ai-improvement-tracker`
- **Adopter action:** none

### SKILL-MODIFIED: `team-docs` puts a service's default branch into no command when a shell could run a part of its name
- **What:** the skill reads the name of a service's default branch from the clone and writes it into its reading commands. It now takes only a name of letters, digits, `.`, `_`, `-` and `/`; a service with another name counts as "not checked", and the skill says why. Rule 2 of `team-docs` and `team-progress`, on what may go into a command, now also names the team project's own default branch, which `team-project where` checks.
- **Why:** git allows a branch name such as `x$(id)`, and inside double quotes a shell runs the part in brackets. The team project's default branch and docs folder were checked by the program, a service's branch by nobody. Who may name the default branch of a service could so have had a command run on a member's machine. Found by reading; no such name was seen.
- **Files:** `plugins/core/skills/team-docs/SKILL.md`, `plugins/core/skills/team-progress/SKILL.md`; the stamp in Core's two `plugin.json`.
- **Affected workflows:** `team-docs`, when it checks facts in a service; `team-progress`, the wording only.
- **Adopter action:** none.

### SKILL-MODIFIED: in a clone of a fork, the review and planning pages read the base from the repository the pull requests go to
- **What:**
  - `branch-diff-review` step 1, the stacked pull request workflow page (`.ai/git-stacked-pr-workflow.md`) and `stacked-pr-planner` say that the base branch is that of the repository the pull requests go to: the parent for a contribution, `origin` for a fork that takes its own pull requests. With no remote for that repository they print a fetch by url into `refs/link/<branch>` and the command that removes the ref at the end;
  - step 1 also says how to see that `origin` is a fork, and to ask when nothing says where the pull request goes. `parallel-session-safety` section 10, `initiative-planner`, its execution plan template and `scout-review` point to it, and `orchestrate` leaves the base to that skill;
  - the fetch by url carries `--no-tags`, in `pr-comment-resolver` too, so the other repository's tags do not stay in your clone, and it names the branch in full, `+refs/heads/<branch>:refs/link/<branch>`, so a second run renews the ref;
  - `scout-review` also fetches a pull request's base commit when the clone lacks it;
  - the review report counts the base's drift with `git rev-list --count`.
- **Why:** in a contributor's clone `origin` is the fork, whose copy of the base is often old: a branch that was three commits behind read as 0 behind, landed work was not found, and the planner's merge preview said clean where the real trunk was in conflict. Release 1.4.0 does this too. The old drift line printed 0 for a ref that was not there. The fetch that `pr-comment-resolver` got in an entry of this date, in no release yet, named the branch by its short name: where the git setting `fetch.prune` is on, its second run deleted the ref.
- **Files:** `plugins/orchestration/skills/` (`branch-diff-review/SKILL.md` and `references/findings-report-format.md`, `stacked-pr-planner/SKILL.md`, `references/layer-mechanics.md` and `references/layer-triggers.md`, `pr-comment-resolver/SKILL.md`, `parallel-session-safety/SKILL.md`, `initiative-planner/SKILL.md` and `references/execution-plan-template.md`, `scout-review/SKILL.md`, `orchestrate/SKILL.md`), `plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md`, `README.md`, `tests/test_fork_clone_pages.py` (new), `tests/test_pr_comment_resolver_fork_fetch.py`, `docs/upstream-sync.toml`, Core's and Orchestration's `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `branch-diff-review`, `scout-review`, `stacked-pr-planner`, `pr-comment-resolver`, `parallel-session-safety`, `initiative-planner`, `orchestrate`
- **Adopter action:** none for the skills. A project that already holds `.ai/git-stacked-pr-workflow.md` keeps its copy: copy the new paragraph in, or refresh the file as its first lines say

### SKILL-MODIFIED: `stacked-pr-planner` counts changed files with accented names, and `pr-comment-resolver` removes the private ref it makes
- **What:**
  - `stacked-pr-planner`: the class counters, the migration and production-code triggers and the declared-file guard ask git for file names as they are (`core.quotePath=false`). The first trigger points at the counters instead of printing their command again;
  - `pr-comment-resolver`: before the report, the skill removes `refs/link/dev`, the ref it makes when no remote has the pull request's repository, and the report says whether it is gone.
- **Why:** git prints a name with an accent or a Cyrillic letter in quotes, so no pattern that starts at the line's beginning matched it. In a trial layer with such names the counters printed 0, 0, 1 and 0 where 1, 1, 5 and 1 was right, so a layer of mixed risk read as clean, and the guard fired on files the layer had declared. The ref left behind held a commit that the base branch had dropped, and `cite-check` passed a citation of it.
- **Limits:** a name that holds a double quote, a backslash, a tab, a newline or another control character is still not counted, and the page says so.
- **Files:** `plugins/orchestration/skills/stacked-pr-planner/SKILL.md` and its `references/layer-triggers.md`, `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `tests/test_stacked_pr_planner_layer_wording.py`, `tests/test_pr_comment_resolver_fork_fetch.py`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `stacked-pr-planner` and `pr-comment-resolver`
- **Adopter action:** none

### SKILL-MODIFIED: workers read free memory before a heavy run, and end every program a time limit stops
- **What:**
  - the worker preamble of `agent-delegate`: before a heavy run (a full test suite, a whole-project type check, a container stack, a large git operation) a worker reads the machine's free memory and compares it with the project's memory idle line and memory stop line. With no lines written, it starts one heavy run only while no other is going on the machine;
  - at a time limit the worker ends the whole process group: `timeout -s KILL <seconds>` right before the program, behind any lock command and never before a git write, or a new session ended with `os.killpg` and SIGKILL. Before it returns it lists the leftover shells and Python programs and stops only its own: other sessions' jobs stand in that list too, and the page says how to tell a row of its own;
  - the brief template has a `Heavy runs` line, and `limit-recovery.md` points at both and says to tell a sub-agent whose run was stopped;
  - `limit-recovery.md`, the hand-off template and the hand-off stub take the session's id from `CLAUDE_CODE_SESSION_ID` first, and from the transcript's file name only where that is empty.
- **Why:** the memory rule stood only on a page for the coordinator, so no worker saw it. A limit on the launcher alone leaves its test programs running (once 132 endless shells). Measured on macOS: `timeout -k` left a child that ignores the first signal alive in 2 of 3 cases, `timeout -s KILL` in none.
- **Files:** `plugins/orchestration/skills/agent-delegate/assets/` (`worker-preamble.md`, `handoff-stub.md`), `plugins/orchestration/skills/orchestrate/references/` (`brief-template.md`, `limit-recovery.md`), `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `.ai/templates/handoff.md`, `.ai/improvement-hypotheses.md`, `docs/upstream-sync.toml`, Core's and Orchestration's `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every delegation that points a worker at the preamble, every brief written from the template, and every hand-off note
- **Adopter action:** none; a project can write its memory command, memory idle line and memory stop line in its `AGENTS.md`, and until then its workers run one heavy run at a time

### SKILL-MODIFIED: the lessons clean-up counts no editor rule file that the project does not name
- **What:** `learning-consolidator` greps an editor's rule file (`.cursor/rules/`, `.kiro/steering/`) only when the project's `AGENTS.md` names it as a home. `drain_audit.py` no longer has `.cursor/**/*.md`, `.cursor/**/*.mdc` and `.kiro/steering/*.md` among its default globs; a run names such a home with `--surface`.
- **Why:** a lesson that only an unused Cursor or Kiro file mentioned read as covered, or as landed with exit 0, so the clean-up removed it though no rule in use held it. Release 1.4.0 does this too.
- **Files:** `plugins/core/skills/learning-consolidator/` (`SKILL.md`, `references/consolidation-actions.md`, `references/cross-reference-targets.md`, `scripts/drain_audit.py`), `tests/test_drain_audit.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `learning-consolidator`, and `consolidation-critic`, which runs the same audit
- **Adopter action:** none, unless your `AGENTS.md` names an editor's rule file as a home for lessons: then add its glob to the audit, for example `--surface '.cursor/**/*.mdc'`

### SKILL-MODIFIED: the plan review looks for clashes with other open plans, and a prediction says who is counted
- **What:**
  - `plan-critic`: Dimension 4 asks whether another unfinished plan promised to leave alone a file this one changes, and prints the search, which also reads a `.specs` folder that is a link; a clash the document does not name is Major. Dimension 5 asks to open the file a check reads before its row is accepted;
  - `ai-improvement-tracker`: signal rule 9 asks which runs, workers or folders are counted, whether the doubtful kind is in or out, and whose judgement decides. The Risk rule no longer says that all 3 refuted predictions share one cause.
- **Why:** a decision paper named one approved plan that its repairs change; a fresh reader found a second, whose list of files not to modify held a file and a test of one repair. Two plans gave `lint changelog`, which reads only `.ai/ai-changelog.md`, as the check of a `CHANGELOG.md` entry. 3 of the 11 undecided verdicts in the 2026-12-15 synthesis had a signal that did not say who counts or who judges.
- **Limits:** the search lists finished plans too, and the page does not say how to tell them apart.
- **Files:** `plugins/core/skills/plan-critic/references/review-dimensions.md`, `plugins/core/skills/ai-improvement-tracker/SKILL.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `plan-critic`, and every workflow that runs it before a plan is shown; `ai-improvement-tracker`, and the workflows that record a prediction
- **Adopter action:** none

### RULE-MODIFIED: the seeded AGENTS.md says what follows a second bare go-ahead
- **What:** in the template a project's `AGENTS.md` is seeded from, the sentence on a bare go-ahead now also says what to do when the one question for a push, a merge or a deletion is answered by another bare go-ahead: the step is deferred. The agent leaves it undone, names it under `Left:` with the yes it waits for, and does not ask again.
- **Why:** the sentence said that a bare go-ahead is never that yes, and to ask for it once. It did not say what follows when the answer is a second one, so a session could ask again in every reply or drop the step without a word. The Orchestration pack's dispatch gates already had the answer, but a project with Core alone never loads them.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every session in a newly seeded project that stops before a push, a merge or a deletion
- **Adopter action:** copy the sentence that starts "A bare go-ahead after a stop at a user-only step" from the template's "Replying to the user" section into your own `AGENTS.md`; a seeded file is not rewritten

### SKILL-MODIFIED: the pages no longer say that a test plan is always deleted once the work ships
- **What:** `test-planner`, `release-readiness`, `test-case-review`, `plan-critic` and the seeded `test-plan.md` and `checklist.md` templates now say that a plan, a checklist or a spec folder is kept or deleted as the team records, or may be deleted. `test-planner` links to the rule in `spec-driven-dev` and says that no record means deleted. `release-readiness` gives a reason for not reading the plan as evidence that also holds for a kept plan: it says what was planned, not what ran.
- **Why:** what happens to a shipped spec is the team's choice, recorded as `Shipped specs: <label>`. The pages still stated the deletion as a fact, which is false for a team that keeps its specs. The default does not change.
- **Files:** `plugins/core/skills/test-planner/SKILL.md` and its `references/artifact-levels.md`, `plugins/core/skills/release-readiness/SKILL.md` and its `references/evidence.md` and `references/intake.md`, `plugins/core/skills/test-case-review/SKILL.md`, `plugins/core/skills/plan-critic/references/finding-format.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/` (`test-plan.md`, `checklist.md`), `.ai/templates/test-plan.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `test-planner`, `release-readiness`, `test-case-review`, `plan-critic`
- **Adopter action:** none

### SKILL-MODIFIED: corrections on skill pages: the enum sample, the gh version, and a count of cases
- **What:**
  - `ai-changelog`: the sample of a convention change recommended `str(field)` for an enum field of an AI response. It now recommends `Cls(field).value`, as the seeded `AGENTS.md` rule does, and the matching sample of `ai-improvement-tracker` names the risk of that rule;
  - `pr-review-concise`: the two reference pages whose `gh api` calls take `--slurp` now say that it needs gh 2.48 or later;
  - `post-task-review`: the page on reading a gate's output said five cases in its title and its introduction, and holds seven. It now gives no count.
- **Why:** `str()` on a member of a `str, Enum` class gives `Cls.NAME` and not the value, so the sample taught what the kit's own rule forbids. An older `gh` does not know `--slurp`, and on the posting page the read-back call comes after the review is posted, so the reader needs to know before the first call.
- **Files:** `plugins/core/skills/ai-changelog/SKILL.md`, `plugins/core/skills/ai-improvement-tracker/SKILL.md`, `plugins/core/skills/post-task-review/references/reading-gate-output.md`, `plugins/orchestration/skills/pr-review-concise/references/` (`posting-protocol.md`, `reading-the-change.md`), `docs/upstream-sync.toml`, Core's and Orchestration's `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `ai-changelog`, `ai-improvement-tracker`, `post-task-review`, `pr-review-concise`
- **Adopter action:** `pr-review-concise` needs gh 2.48 or later (`gh --version`); nothing else

### INFRA-MODIFIED: the security page says where to report a flaw in a hook or in the bundled file search
- **What:** the scope lists of `SECURITY.md` name more things to report here: a security flaw in a hook that a pack registers, one in the launcher of Core's bundled FFF file search, a bundled FFF binary or SHA-256 digest that differs from FFF's official release, and a known vulnerability in the bundled FFF release that a newer release fixes. Any other flaw in the FFF program itself goes to its own project, which the page links.
- **Why:** the page described the hooks and the bundled program as code that runs on a reader's machine, but its scope lists named neither, so a person who found a flaw in one could not tell where to send it.
- **Files:** `SECURITY.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** none
- **Adopter action:** none

### SKILL-MODIFIED: a Prior Art verdict that the target already has a practice says whether anybody ran it, and the plan check reads a citation before an underscore
- **What:**
  - `practice-fit`: the Reason of a `have` or `better` row holds `ran: <what was run, and what it showed>` or `not run`. The catalogue checker reports a row with neither under rule 6, and its line `have or better rows:` counts both marks. A run is of the target, never of the source, on a throwaway project;
  - `check_catalogue.py --plan`: a citation that an underscore follows (`_see docs/a.md:99_`) is read, and so is the end of a range there. A citation directly inside underscores (`_docs/a.md:3_`) is a problem that asks for backticks, because the first underscore may belong to the file's name.
- **Why:** one analysis that ran nothing of its target had set aside ten of fourteen real faults and gaps as rejected, postponed or already there, and most needed one run to show. The plan check passed over a single line before an underscore without a word, and read `docs/a.md:9-12_` as line 9 only, so a range past the file's end counted as resolved.
- **Limits:** the checker cannot tell whether a run that `ran:` names took place.
- **Files:** `plugins/prior-art/skills/practice-fit/` (`SKILL.md`, `references/verdicts.md`, `references/catalogue-format.md`, `scripts/check_catalogue.py`, `scripts/test_check_catalogue.py`), `.ai/improvement-hypotheses.md`, Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `practice-fit`, and `prior-art-review` and `rescan-compare`, which run its checker
- **Adopter action:** the check now fails a catalogue written before this. Add `; not run`, or `; ran: ...` where somebody ran it, to the Reason of each `have` and `better` row, before a closing `confirmed by:`

### SKILL-MODIFIED: a resumed Prior Art run checks what a stop left half made, and unclear rules of a run are settled
- **What:**
  - `practice-inventory` and `prior-art-review`: the clone block writes git's status to a file, on the checkout's own line, and one printed command compares it, in a new run and at a resume. A checkout that failed leaves no such file, so it is never taken for a whole clone, and it stops the run as a failed clone does. Before, the status lines were copied into `CHECKPOINT.md` by hand, and a clone that always prints some could put very many there;
  - a resume runs a checkout's export line again over the target export, because an export that a stop cut off looked whole. A local folder's copy with no pin yet is made again;
  - when a local source folder changed before a resume, the rows that cite a changed file are judged again and the others stand. A file that only the new list holds goes to an area not yet read, or into the unread list. At every later resume of that run all rows are judged again, because its list of the first state is gone;
  - a claims list of more than about 45 claims samples only the source citations and the kit citations that are sampled anyway, and keeps every other claim. Two sentences disagreed on this;
  - an agent whose command is refused never runs it in another form: it goes on, counts the point as not settled and names the command. The claim checker leaves such a claim without a verdict and returns its number, and the plan counts it as not checked. A practice whose kit status such a command leaves open gets no row and is listed as unread. A refused command that the pages print stops the run, whoever ran it;
  - onboarding: a hook, MCP server or command rule whose name is redacted or shared is written as `project/bindings.md:3 (PreToolUse Bash, .claude/settings.json)`, with its file, so a team can tell two of one name apart;
  - `extension-plan`: a plan says which tree it means where both trees hold a path.
- **Why:** a made-up export that was cut off held 154 of 404 files and passed the old check, which asked only whether the folder was there. Two hooks on `PreToolUse Bash` in two files read the same in the team's table. The other points were rules that a run needs and no page gave, or that two sentences gave differently.
- **Limits:** no real run has been resumed under the new text yet. A resume does not start an agent again that finished although one of its commands was refused, so those points stay not settled.
- **Files:** `plugins/prior-art/skills/prior-art-review/` (`SKILL.md`, `references/run-protocol.md`, `references/briefs.md`), `plugins/prior-art/skills/practice-inventory/` (`SKILL.md`, `references/source-kinds.md`, `references/area-protocol.md`, `scripts/test_source_kinds_commands.py`), `plugins/prior-art/skills/practice-fit/references/verdicts.md`, `plugins/prior-art/skills/extension-plan/` (`SKILL.md`, `references/plan-format.md`), Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `prior-art-review` (every mode, and `--resume`), `practice-inventory`, `practice-fit`, `extension-plan`
- **Adopter action:** none for a new run. A run that was stopped under an earlier version clones its repository once more at its first resume. If you start runs with a list of allowed commands, add `cmp` and `diff`

### SKILL-MODIFIED: `practice-inventory` keeps SSH2 and PuTTY private keys out of its copy
- **What:** `acquire_local.py` also knows the first line of an SSH2 private key and of a PuTTY private key of any version. A Markdown or text file that holds one stays out of the copy and is listed with the reason "holds a private key" and the line. A public SSH2 key is still copied, and so is a text about key files that quotes none of a private key's lines.
- **Why:** the content check knew PEM, OpenSSH and PGP keys only, and a PuTTY key was refused only by the file ending `.ppk`. Either key pasted into a Markdown file was copied for the agents of the run to read. Core's leak check already knew both shapes.
- **Limits:** a text that quotes the first line stays out too, as it does with a PEM key.
- **Files:** `plugins/prior-art/skills/practice-inventory/` (`scripts/acquire_local.py`, `scripts/test_acquire_local.py`, `references/source-kinds.md`), Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `practice-inventory`, and `prior-art-review`, which runs it
- **Adopter action:** none

### SKILL-MODIFIED: a retrospective that nobody asked for proposes its rule changes and applies none
- **What:** the default for unasked runs of `session-retrospective` changed. When the agent starts it by itself, or because a hook's line suggested it, the run writes its report and its records (changelog entry, lessons, usage counts), lists its top rule and skill changes (P1 and P2) as proposals, and applies none; `learning-consolidator` picks them up. A retrospective that you ask for still applies them in the session. The seeded `AGENTS.md` and this repository's own say what an unasked run writes, and the pages that read such proposals name this case.
- **Why:** `AGENTS.md` lets an agent start a retrospective unasked because it "only writes a report", yet the skill changed rules and skills in those runs too. This narrows the default of 2026-07-02, which covered unasked runs.
- **Limits:** the check of the run's record wants the changelog entry committed. An unasked run may not commit, so that check ends with exit 1 until somebody commits the entry. The run presents its report, says that the entry waits for a commit, and does not call itself complete.
- **Files:** `plugins/core/skills/session-retrospective/` (`SKILL.md`, `references/report-gate.md`, `scripts/check_report.py`), `plugins/core/skills/learning-consolidator/SKILL.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `.ai/improvement-hypotheses.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`, `learning-consolidator`
- **Adopter action:** none for the skill. `kit-setup refresh` does not change the sentence in a project that is already set up: copy the "Standing exception" sentence from the new template if you want it

### SKILL-MODIFIED: the session report names the skills read as files, and counts home reads for the project of the run
- **What:**
  - the extractor of `session-retrospective` adds `skillFiles` to each thread of `sessions[].knowledgeUse.homeReads`: the reads of each skill's `SKILL.md` by a `Read`, a shell read or `git show <revision>:<path>`, under the skill's name. The digest prints them;
  - the home reads of a session that started in a folder above the project of the run are measured against that project, no longer against the folder above it;
  - the pages on forked sessions say that a copied record counts in the session that made it;
  - `schemaVersion` goes from 14 to 15.
- **Why:** a skill followed from its file is loaded by no `Skill` call, so it read as unused: in one retrospective two skills with no load had their files read in 10 sessions each. A session started in a folder with two repositories counted the READMEs of both as inside the project.
- **Limits:** a worktree or a clone of the project that lies outside its folder counts as outside, and a shell read there is not counted.
- **Files:** `plugins/core/skills/session-retrospective/` (`scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`, `references/extractor-output-schema.md`, `references/kit-usage.md`, `references/report-template.md`, `references/run-design.md`), `.ai/improvement-hypotheses.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`; `task-learnings`, whose digests print the new line
- **Adopter action:** none; a report that compares home reads with a window built by an earlier version says that sessions started above the project are not comparable

### SKILL-MODIFIED: the session report warns when its session folder may be another directory's
- **What:** when `extract_sessions.py` derives the session folder from the working directory, and no main session in it records that directory as the one it started in while one records another, the run prints one `WARNING` line on the error output that names the other directory. It then goes on, with the same report and exit code. Sessions that record no directory give no warning, and neither does a session folder given as an argument.
- **Why:** Claude Code names a session folder after the project's path with `/`, `.` and `-` all as `-`, so `/w/a-b`, `/w/a.b` and `/w/a/b` share one name. A report for a directory that Claude Code never ran in read such a neighbour's sessions, ended with exit 0 and said nothing. It is a warning and not a refusal because the folder of a project that was moved looks the same.
- **Limits:** one session that started in this directory silences the line, so no warning does not mean that all sessions are this project's. `usage sweep` still counts a neighbour's session for both folders and does not show the line.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`, and `task-learnings`, whose digest the same script writes
- **Adopter action:** none

### INFRA-MODIFIED: more scripts judge the repository they are given when a git hook starts them, and several no longer wait on a named pipe
- **What:**
  - `buffer_table.py` and `drain_audit.py` of `learning-consolidator`, `check_report.py` and `memory_routing_join.py` of `session-retrospective`, `validate_register.py` and `verify_no_code_change.py` of `flow-mapping`, the usage ledger and the usage share start git without `GIT_DIR`, `GIT_WORK_TREE` and `GIT_COMMON_DIR`, and all but `drain_audit.py` (next point) without `GIT_INDEX_FILE` too. Where `GIT_DIR` was set and may be the reason for a negative answer, the text ends with `GIT_DIR is set and is not used`; `check_report.py` does not say it;
  - `drain_audit.py` keeps `GIT_INDEX_FILE`, but for an index in the git folder of another repository or of another working tree of the project. So in a hook of that project, and with an index that the caller made, it reads what the commit carries: a new home of a lesson that `git commit -- <paths>` leaves behind is a loss;
  - the probes of the flow validators do the same, so they no longer write into the repository whose hook started them;
  - `pre_switch_backup.py` of `branch-switch` still obeys these variables, on purpose: the checkout that follows in the same shell obeys them too;
  - the `usage` commands, `buffer_table.py`, `check_report.py`, `memory_routing_join.py`, `validate_register.py` and `verify_no_code_change.py` refuse a named pipe in a file's place, or count it as a file they could not read.
- **Why:** git sets these variables for a hook, and they win over the folder git runs in. Started from a hook of another repository, `buffer_table.py` called a committed lesson uncommitted, the drain audit read every staged new home of a lesson as a loss or could not measure, `validate_register.py` called a tracked path untracked, and `usage lessons` wrote a ledger that git tracks. A probe run in a hook committed into the hook's own repository. Opening a named pipe waits for the other end for ever: `usage lessons` did not come back when one stood at `.ai/learnings.md`. Release 1.4.0 has these faults too.
- **Limits:**
  - `git commit -- <paths>` can leave behind an edit of a tracked home, and the drain audit still counts that edit as landed, as before, because it reads the file from the working tree: look at `git status` after such a commit;
  - when only `GIT_DIR` names the project's git folder, and the project lies inside another checkout that holds the same path, that checkout is asked. `buffer_table.py` then says `yes` for a lesson that the project never committed, and `validate_register.py` passes a path that the project does not track. Release 1.4.0 said no. The answer says that `GIT_DIR` is not used;
  - a `pre-receive` hook also hands over `GIT_OBJECT_DIRECTORY`, which these scripts pass on. There `buffer_table.py`, `check_report.py`, `validate_register.py` and `verify_no_code_change.py` can answer wrongly, and `drain_audit.py` stops with exit 2.
- **Files:** `plugins/core/skills/branch-switch/scripts/pre_switch_backup.py`, `plugins/core/skills/flow-mapping/scripts/` (`flow_support.py`, `validate_register.py`, `verify_no_code_change.py`), `plugins/core/skills/learning-consolidator/scripts/` (`buffer_table.py`, `drain_audit.py`), `plugins/core/skills/session-retrospective/scripts/` (`check_report.py`, `memory_routing_join.py`, `test_memory_routing_join.py`), `plugins/core/src/lemmi_ai_kit/` (`usage_commands.py`, `usage_ledger.py`, `usage_report.py`, `usage_share.py`, `usage_sweep.py`), `tests/test_git_hook_environment.py` (new), `tests/test_branch_switch_backup.py`, `tests/test_buffer_table.py`, `tests/test_check_report_workers.py`, `tests/test_drain_audit.py`, `tests/test_flow_mapping.py`, `tests/test_usage_ledger.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `flow-mapping`, `learning-consolidator`, `consolidation-critic`, `session-retrospective`, `branch-switch` (a comment and a test only), and the `usage` commands
- **Adopter action:** none for an ordinary clone or a linked worktree. If only `GIT_DIR` leads to your git folder, these scripts no longer use it, and inside another checkout they ask that one, where `buffer_table.py` and `validate_register.py` can answer a wrong yes, with `GIT_DIR is set and is not used` behind it: add a `.git` file that holds `gitdir: <folder>`, and for a bare git folder also run `git config core.bare false` in it. Give `usage append --aggregate`, `buffer_table.py --decisions` and `check_report.py --journal` a real file: one typed as `<(...)` or piped to `/dev/stdin` was read before and is refused now. `memory_routing_join.py --list` writes only to a new or an ordinary file: `/dev/stdout` and `/dev/null` are refused now

### INFRA-MODIFIED: `cite-check` reads a pinned link to a Markdown file's source, reports its findings when a task file is refused, and asks git for less
- **What:**
  - a GitHub link at a commit with `?plain=1` before the `#`, which GitHub writes in a link to lines of a Markdown file, is read as any pinned link is. It was counted as "other host". A link with another query is still left to the reader;
  - a `--tasks` file that is refused (it exists, is the document, has no folder, or cannot be written) no longer hides the rest: the error is still the first line and the exit code still 2, and the whole report follows it. Over a sound document that report ends with `CITE-CHECK PASSED`, so read the exit code or the first line, not the last one;
  - a code fence alone in a JSON string of one line no longer makes the document "could not measure". The string is read as it is, and so are the lines between two such strings. A string of several lines with a fence that never closes still stops the run;
  - the paths a document cites at one commit are looked up in git together, a hundred in a call, and a text that several commits hold is read once. A file that is in the commit and whose text git cannot give is "not checked"; it was reported as `missing-file`.
- **Why:** all four are in release 1.4.0 too. A dead line in a `?plain=1` link was never found, also with a clone of the repository named. A second run on one day names the task file of the first, and then printed one error line over a document with a dead citation. A document that keeps a text as a list of its lines could not be checked at all. 2,000 pinned citations at 3 commits took 55 seconds of the 60 that a run may take; they now take 14 to 15, with 1,149 git calls where there were 4,012 (measured by turns on one Mac). The time still grows with the number of different commits a document cites.
- **Files:** `plugins/core/src/lemmi_ai_kit/cite_check.py`, `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_cite_check.py`, `tests/test_checks.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `plan-critic` and `branch-diff-review`, which run `cite-check`; `lint handoffs`, which finds a hand-off's anchors with the same grammar
- **Adopter action:** a document that passed can now fail on a `?plain=1` link when `--clone` names its repository: correct the link. In JSON, keep an example with dead citations within one string, because a list of lines is read line by line

### INFRA-MODIFIED: `publish-check` compares versions for a kit below its repository's top, and `audit-skills` takes no example for a listing
- **What:**
  - `publish-check --repo <folder>` now compares each pack with the commits that set its version when the folder lies below the top of its git repository, and names the changed files from that folder;
  - `audit-skills` no longer counts a list item inside a code block under `## Skills` in `CLAUDE.md`. A skill that only an example names is reported as not listed, and the finding says that a code block names it; a made-up name in an example is no longer a ghost listing. Where Markdown does not pair the two fences around an item, a NOTE names the lines that are not judged (see "the lessons audit keeps an index that the caller made").
- **Why:** git counts `<commit>:<path>` from the top of the repository, so for a kit below it every version read as "in no commit yet": a changed pack passed under its old version, and installed copies were told that they were up to date. A skill missing from the index passed when an example happened to name it.
- **Limits:** a pack or kit folder that moves counts as new from the commit that moved it, as before: `publish-check` does not see a change made before the move, or in it.
- **Files:** `plugins/core/src/lemmi_ai_kit/publish.py`, `plugins/core/src/lemmi_ai_kit/checks.py`, `tests/test_publish.py`, `tests/test_checks.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** publishing a marketplace kept in a folder of a larger repository; `audit-skills` in a project whose `CLAUDE.md` has a code block under `## Skills`
- **Adopter action:** both checks can now fail where they passed. Give a changed pack a new version in both host manifests. Close every code block under `## Skills`, and move a skill index that stands inside one out of it

### INFRA-MODIFIED: `board --page` is built when a folder below `tasks/` is not readable
- **What:** one folder below `tasks/` that is not readable no longer stops the progress page. The page is built, names the folder with its fix under "Not readable", says that the count of files in folders below `tasks/` is incomplete and that it holds uncommitted changes, and the command exits 1; the same lines go to the error output. A folder that git ignores is left out, unless it holds a tracked file.
- **Why:** since the page counts the files in folders below `tasks/`, which no release does yet, one closed folder gave exit 2 and no page, also a folder that git ignores and that only one member has. No task is in such a folder, so the tasks and their total are whole without it.
- **Files:** `plugins/core/src/lemmi_ai_kit/task_files.py`, `plugins/core/src/lemmi_ai_kit/progress_page.py`, `tests/test_progress_page.py`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `team-progress`, whose check of a changed task file runs `board --page --check`
- **Adopter action:** none

### INFRA-MODIFIED: `team-project preflight` accepts development addresses with an `@` behind their path
- **What:** `preflight` no longer takes these for a URL with a password:
  - a host that is a whole variable or an IPv6 address in brackets, with its port: `ws://$HOST:$PORT/@vite/client`, `ws://[::1]:5173/@x`. A port in a variable counts only when the variable is called `port` or its name ends in `_port`, `Port` or `PORT`;
  - a list of database hosts whose later host has no port, when a database or a `/` and an option follow: `mongodb://h1:27017,h2/app?appName=a@b`.
- **Why:** an `@` behind a `/` is also where a password with a `/` in it ends, so a correct line of a development set-up was refused, and the lead had to rewrite it before the team project could be published.
- **Limits:** four shapes of a password that `preflight` refused before pass now, because each reads as one of these addresses. It is no proof that a file holds no password of these shapes:
  - a password that begins with `$` and has such an ending before a `/`, `?` or `#`, behind a user that is a whole variable: `$SUPPORT` behind `$USER`. Behind a plain user name such as `app` it stays refused;
  - behind any user, one that begins with digits and a comma and goes on as a host, a `/` and an option: `u:12,ab/c?d=e@`;
  - one that reads, together with its user, as an IPv6 address in brackets with two colons or more: `[ab:cd:ef]/gh@`;
  - one in the query under another name than `password`, `pwd`, `token` and `secret`, or behind a `;`, after a host and a port in variables: `$HOST:$PORT/db?pass=ab@cd`. Behind a host that is written out it passed before too.
- **Files:** `plugins/core/src/lemmi_ai_kit/leak_check.py`, `tests/test_leak_check_dev_addresses.py` (new), Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` when it publishes and shares a team project; `team-project preflight`
- **Adopter action:** none

### INFRA-MODIFIED: on Windows the flow check looks for uv only in PATH folders with a drive or a network share
- **What:** `flow-mapping`'s `code_index.py` looks for uv by the folder rule that the search for git already uses. On Windows an entry of PATH such as `\tools` is no longer searched, and neither is one with an unpaired or doubled double quote.
- **Why:** on Python 3.11 and 3.12 `\tools` counts as an absolute path on Windows, though it is read on whichever drive is current, so a `uv.cmd` in such a folder could start in place of the user's uv. The new test simulates Windows on macOS and Linux and is written to run on Windows too; no Windows run had been read when this was written.
- **Files:** `plugins/core/skills/flow-mapping/scripts/code_index.py`, `tests/test_program_lookup.py`, `tests/test_flow_symbols.py`, `tests/test_interpreter_traps.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `flow-mapping` on Windows
- **Adopter action:** none; if the flow check no longer finds uv, write the drive into that PATH entry

### INFRA-MODIFIED: a skill trial run of a maintainer keeps out of the temporary folder that sessions share
- **What:** `tests/skill_trials.py prepare` gives a run, Claude Code and zsh a temporary folder inside the trial's folder. On a Mac, `denyWrite` patterns also close `/tmp/claude-<user id>`, all but the way to the trial and Claude Code's `cwd-` files. On Linux the sandbox reads no such pattern, so there the folder stays open.
- **Why:** the commands of a run could write into other sessions' folders, another trial's among them; a rehearsal on 2026-12-25 saw such a write go through.
- **Files:** `tests/skill_trials.py`, `tests/trial_host.py`, `tests/test_skill_trials.py`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** the skill trials of this repository's maintainers
- **Adopter action:** none

### RULE-MODIFIED: this repository's bytecode rule no longer counts `uv run python -B` as a breach (withdrawn in the same release)
- **What:** withdrawn before the release, because it turned round a recorded decision and brought no new fact: see "this repository's bytecode rule counts `uv run python -B` again". It was: in `.ai/rule-actions.json` the rule `uv-run-without-no-bytecode` has an `unless` for a `-B` among the interpreter's own options. A `-B` after `-c`, `-m` or a script's name belongs to the program, so such a command still counts.
- **Why:** such a run writes no bytecode itself, yet it was counted: 3 of 4 samples read were of this kind.
- **Limits:** a Python that the program starts does not get `-B`, so it can still write bytecode, and the rule does not count that.
- **Files:** `.ai/rule-actions.json`, `tests/test_rule_actions_file.py` (new, deleted again with the exception), `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** the rule counts of `session-retrospective` in this repository
- **Adopter action:** none

### SKILL-MODIFIED: the close line removes git's lock files when it is cut short, and says no for a removal that is staged and not committed
- **What:** in `post-task-review`'s `close_state.py`,
  - on macOS and Linux, git and what it started get SIGTERM first when the fetch passes its 30-second limit and when the script gets Ctrl-C, SIGTERM or SIGHUP, so that git removes its lock files. SIGKILL follows as soon as nothing holds git's output any more, at the latest after 5 seconds. As a rule nobody notices a wait: git and ssh end at once. The script ends up to 5 seconds later when git has thousands of locks to remove, and when a program that git started lets SIGTERM pass, or went to a session of its own and still holds git's output. A second Ctrl-C ends that wait. A program in a session of its own, such as an ssh master connection, is not ended, as before. On Windows git alone is ended, as before;
  - without `--repo`, its `git status` takes no lock, as with `--repo`. So a run cut short there leaves none, and a `git add` in another session does not stop at it while the close line runs;
  - without `--repo`, a file or folder whose removal is staged and not committed is a `no` that names it, as with `--repo`. It was "task path matches nothing", exit 2, and a person who then left the name out got a `yes`;
  - in a sparse checkout with a sparse index, work that is staged outside the checked-out folders is a `no` that names it. Git's status prints nothing there for a single file or a folder further down, and the line said `yes`;
  - one rule holds in both forms, and the message for a path that matches nothing, the help of `--paths` and the script's description give it: name a deleted file until its removal is committed, then leave it out.
- **Why:** git cannot remove its lock files after a SIGKILL. In every release since 1.2.0, a fetch that passed the limit while it wrote its refs could leave a lock for each of them, and the next `git fetch` then stopped with "File exists" until a person deleted them. Git's own session, new in this release, would have made the same true of a signal. A deleted file that is still named after the commit matches nothing: exit 2, or a `no` with `--repo`. With `git sparse-checkout set --sparse-index`, staged work in a folder that is not checked out was a `yes` for a changed or added file given by name, and for a folder further down.
- **Known limits:** the one lock that git is making in the moment of the signal can stay, as after a Ctrl-C on `git fetch` itself. More can stay when a fetch writes more refs than git can clean up in 5 seconds: above about 50,000 on the Mac where it was measured, fewer on a slower disk.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` at every close, stop and hand-off that prints the `Safe to close:` line
- **Adopter action:** none

### INFRA-MODIFIED: `scaffold` runs in a folder whose name the console cannot write, and five texts for a team say more plainly what is wrong or what to do
- **What:**
  - `scaffold`, with `--dry-run` too, prints the project's path in UTF-8 whatever encoding the console or the pipe has. A command that stops at a missing folder or at a file it cannot read prints its `error:` line the same way;
  - where the default branch of `origin` is not known, the text now says when `origin/HEAD` names a branch that the clone has no remote-tracking copy of, as after the host renamed or deleted it, and which branch that is, unless its name holds anything but letters, digits and `. _ + @ - /`, or a part of it begins with `-`. `team-project where`, `team-docs stale`, `team-map` and `spec-check` print it, the last two without a name that holds a letter outside ASCII, because their output is ASCII;
  - `team-docs stale` gives each service of a doc that changed or was not checked a line of its own below the doc's line;
  - the dry run of `service-index` also names, under `this release adds`, a `.ai/team-rules.md` that is missing or empty, and a `CLAUDE.md` of the team project whose `skills-index` block has another text than the installed kit's, or that holds no such index. No write of this command brings either text: kit-setup shows both. A file with rules is never judged, and the old layout (`--in-agents-md`) names neither;
  - the completion checklist of the seeded `AGENTS.md` says whose script `review_weight.py` is: load the skill `post-task-review` when the task begins, and start the script with the command in its `references/effort-weights.md`;
  - `team-progress` and `team-docs` tell the member when a commit added to an open pull request makes its title or text say the old thing, and give a title that fits. They change neither.
- **Why:** the first is in release 1.4.0 too: Windows gives a pipe an encoding without Cyrillic letters, so in a folder with such a name `scaffold` ended with a traceback and exit 2, a first run with its files already written, and an `error:` line that named the folder ended with exit 1, the code that means findings. The others were seen in a trial: the way out was printed with no word on what had happened to the branch; one line held three services with all their folders; the set-up left out two texts unless the agent remembered to look; agents searched the disk for `review_weight.py` and ran another version's copy; and a pull request that began as a start and ended as a block still said "start" in the list of merged ones.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `git_objects.py`, `shared_branch.py`, `scaffold.py`, `service_index.py`, `team_docs.py` and `assets/templates/AGENTS.md` there; `plugins/core/skills/kit-setup/references/workspace-mode.md`, `plugins/core/skills/team-progress/references/sharing-a-change.md`; `AGENTS.md`, `docs/working-on-the-kit.md`; `tests/test_scaffold.py`, `tests/test_git_objects.py`, `tests/test_shared_branch.py`, `tests/test_team_docs.py`, `tests/test_team_setup.py`; Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** kit-setup and its workspace mode; `team-progress` and `team-docs`; the lookup before work on a service; the completion checklist of a project seeded from now on
- **Adopter action:** none; an `AGENTS.md` seeded earlier stays as it is. To take the clearer checklist line, copy item 1 of `### Task completion checklist (mandatory)` from `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` over yours

### INFRA-MODIFIED: the shell-prefix hook can refuse three reads whose wrong answer looks right
- **What:** a new key of `.ai/shell-prefix-hook.json`, `deny_misread_shell`, off by default. In a project that has the hook on, it makes `gate_shell_prefix` refuse three more shapes in the Bash tool. Each refusal names the spelling to use instead; the rules on `cd`, assignments and shadows, and their texts, are unchanged:
  - in zsh, `$name:` followed by a letter that zsh takes for a modifier: with `ref=abc123`, `"$ref:tests/x"` becomes `abc123ests/x`;
  - in every shell, `$?` read straight after a pipeline whose last command only passes text on (`tail`, `head`, `cat`, `cut`, `sed`, `tr`, `sort`, `uniq`, `tee`, `wc`), unless only such commands and ones that print, such as `echo`, stand before the pipe;
  - in zsh, `PIPESTATUS`, which is empty there.
- **Why:** such a command runs without complaint and gives an answer that looks right: a file that seems to be missing, or a failed command read as exit 0.
- **Limits:** a few kinds of correct commands are refused as well, and the script's docstring names them. One is `a && b | tail || echo $?`, which reads the result of `a` correctly; `set -o pipefail; a && b | tail || echo $?` passes and also tells of a failed `b`; `if a; then b | tail; else echo $?; fi` passes too and tells of `a` only. The key judges no command that holds a `case`, and no `$?` after a pipeline with a group, parentheses, a loop or an `if` before the pipe. A script file, a heredoc's body and the commands in a string given to `eval` or `bash -c`, in single or in double quotes, are not read. A few spellings of the `$?` mistake pass, and the docstring names the likely ones, such as `make | tail; echo "$((1+1)) s, exit $?"`. With `set -o pipefail;` a 141 after `head` or `sed 1q` means only that the pipe was closed early; the form with a file, which the refusal names first, gives the true result. The shell is read from the `SHELL` variable of the hook's own process.
- **Files:** `plugins/core/hooks/gate_shell_prefix.py`, `plugins/core/README.md`, `tests/test_gate_shell_prefix.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every session that uses the Bash tool in a project that sets the key; no other
- **Adopter action:** none, the option is off; before you set the key in a shared file, update everyone who uses the file, because an older kit does not know the key and, whether it is `true` or `false`, warns on each call and judges nothing, `cd` included

### SKILL-MODIFIED: the close line can say what the task's scratch folder still holds
- **What:** `post-task-review`'s `close_state.py` takes `--scratch <folder>`, once for each folder, and adds a note at the end of the line: `<folder> holds 4.2 GB, 12 repository copies among it`, or `<folder> is empty`. A search that reaches 1,000,000 entries or 10 seconds stops, and then, as when something in the folder cannot be read, each number is "at least". A folder that is missing or cannot be listed gives `what <folder> holds is unknown: <why>`. It is always a note: it never changes `yes`, `no` or the exit code, deletes nothing and starts no git command. The skill's output format and Step 9 of its checklist print the option, and `orchestrate`'s page on the scratch clean-up gives the script a scratch area that stays at the close.
- **Why:** copies of a repository that builders, readers and test runs made were left behind although the rule to remove them is written, the disk filled up, and test runs of other sessions failed. The close line, which every task ends with, said nothing about it.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/orchestration/skills/orchestrate/references/scratch-cleanup.md`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, the two `plugin.json` stamps of Core and of Orchestration, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review`, the close line; `orchestrate`, the scratch clean-up at the close
- **Adopter action:** none

### SKILL-MODIFIED: the close line says no for a changed file whose path is typed in other letters, and takes plain names only
- **What:**
  - `post-task-review`'s `close_state.py` measures a task path as git spells it: `src/A.py` is measured as `src/a.py` on a disk that ignores letter case, and a slash typed after a file's name is left out;
  - a task path is the plain name of a file or folder. One that starts with `:` is refused (exit 2, or `no` with `--repo`) unless something has exactly that name, and the message says what to write instead. `*`, `?` and `[` are letters of a name, so a quoted pattern such as `'src/*.py'`, which was measured until now, is not expanded any more: it matches nothing, which is exit 2, or `no` with `--repo`, and the message says to give the folder or to name each file, a deleted one until its removal is committed. The skill's page and its checklist ask for plain names too;
  - an empty path stays refused, and one with `..` in it now is when the disk and git read two different paths, as from a link that leads elsewhere or from a folder that is not there. One that goes out of the repository and back in, such as `../<root folder>/src/a.py`, was refused and is now measured;
  - a task path in a folder that cannot be listed is "could not measure", exit 2, or `no` with `--repo`;
  - `--slug`, and `--paths` for one repository, are refused when given twice;
  - on macOS and Linux, what git started, such as ssh, is ended with it when the fetch passes its 30-second limit and when the script gets Ctrl-C, SIGTERM or SIGHUP. They get SIGTERM first, so that git removes its lock files, and SIGKILL at most 5 seconds later (see the entry on lock files). A SIGKILL sent to the script's process group no longer reaches a running fetch, because git now runs in a session of its own. On Windows git alone is ended, as before. On every system git no longer gets the script's own standard input.
- **Why:** in every release since 1.2.0 the line could be `Safe to close: yes` over a changed file. On a disk that ignores letter case, as on macOS and Windows by default, `src/A.py` was found, git listed nothing for that spelling, and the answer was `yes`. The same happened with `src/a.py/`, with a file called `:x.txt`, which git read as `x.txt`, and with `:!src`, which git reads as "everything but src". A second `--paths` replaced the first, whose changed file was never measured. An untracked file in a folder that could be entered and not listed was a `yes`, and any file in a locked folder ended in a Python traceback. A fetch that timed out left its ssh running.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `tests/test_close_state.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` at every close, stop and hand-off that prints the `Safe to close:` line
- **Adopter action:** if a command or note of yours gives `--paths` a quoted pattern or a path that starts with `:`, give the folder, or name each file, a deleted one until its removal is committed, then leave it out. Do not only take the quotes away: your shell then leaves deleted files, and files in folders further down, out of the list, and the line can say `yes` over them

### SKILL-MODIFIED: the review script names what it could not read, and lists readers it left out
- **What:** `post-task-review`'s `review_core.py`:
  - lists a reader in a file whose extension is in upper case (`TOOL.PY`), and reads such a Python file with Python's parser;
  - finds the changes under an absolute path of the `--plan` file, also when it is typed through a link to the repository, and reads an absolute path under `--tests` as the relative one. A plan whose paths are all absolute and cover no change still exits 2, as in every release, and the message now says what to do: correct a mistyped path, and write the path relative to the repository's root only if its file is git-ignored or not there yet;
  - prints a NOT CHECKED line and exits 2 for a `--roots` path outside the repository, and for a file, folder or submodule that the account may not open and that the plan or the roots lead to. Files in such a folder are no longer listed as deleted. One case is left out: an untracked closed folder that only a relative root with `..` in it leads to, such as one in `lib` with `--roots src/../lib`, is not named; write `--roots lib`;
  - passes over a tracked link that did not change and whose target lies in a closed folder that neither the plan nor the roots lead to, as 1.4.0 did; a later version, in no release, exited 2 there. Nothing is lost: the review never follows a link, and with that folder open it exits 0 and does not name the link either;
  - reads a Python file over 2 MB, or one that holds a carriage return with no line feed after it (a line end to Python and not to git), by indentation, with a NOTE, and its LIMIT line gives examples of what reading by indentation misses;
  - goes on when an `AGENTS.md` or `CLAUDE.md` that git does not track cannot be opened, names it NOT CHECKED and exits 2 (for a tracked one git itself fails first, as before, and the run stops, exit 2), and reads a new or changed link into a closed folder as its text;
  - refuses an option given twice, exit 2, except `--symbol` and `--assertion`, which add up.
- **Why:** each of these, but for the size limit, left a caller, a changed function or a planned file out of the review's lists, or ended the run with a Python error. With an absolute path beside a relative one that covers a change, the changed file behind the absolute one was listed as "in plan, not changed" with exit 0. `--roots src --roots docs` searched `docs` alone. A Python file with a lone carriage return had a changed function left out without a word (since 1.4.0, the first release that names changed bodies). The others are in every release since 1.1.0. On a Python file of almost 4 MB the parser alone took over 1 GB of memory. How often an adopter meets each is not known.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_core.py`, `tests/test_review_core.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` (Step 0, the plan comparison, the lint scope and the test changes)
- **Adopter action:** if a script passes `--roots` or `--tests` more than once, pass it once with every path after it. If the repository holds an untracked folder that your account cannot open, add it to `.gitignore`, or the review exits 2 whenever its plan or its roots lead there, as they do by default

### SKILL-MODIFIED: the clean-up census says "could not measure" when git or the disk gives it no list, and says why it fails another repository's folder
- **What:**
  - the `census` command of `initiative-cleanup` prints "could not measure" and exits 2 when one of its git listings fails, when a folder cannot be read, when a `.git` below the target is damaged so that git passes over it (neither inside a `node_modules` or `__pycache__` folder), when a `.git` around the target is damaged, when a folder can be listed and not entered, and when the target is a bare repository, a file, or outside every repository. It prints git's exit code and the end of git's text, where the remedy stands;
  - it asks one repository, that of the working folder. A target that belongs to another repository, or is a linked worktree or a submodule, fails with exit 1, and the message names both repositories and says what to look for there before it is removed: uncommitted, untracked and ignored files, stashes, and commits that are not pushed or that no branch or tag holds. This now also holds for one under `backups/`, for one with no file checked out, and for one whose files the repository around it tracks too, which passed before;
  - it stops with exit 2 while `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` or `GIT_INDEX_FILE` is set, because git then answers for what they name. So it does not run inside a git hook that exports one of them;
  - by its full path or as `./<folder>`, a target gets one row for each entry; before, all entries were one row;
  - the skill page says what exit 2 means for the census, and how to run the census when `.specs` is itself a repository, a worktree or a submodule: `(cd .specs && <command> census --root <initiative>)`, in brackets, so that the gates after it still run in the project root;
  - all commands of the script refuse an option that takes a value when it is given twice, except `--code-suffix`, which may repeat.
- **Why:** a git listing that failed was read as an empty one, in every release so far. With a broken index an empty folder passed, and a folder with files failed as "claimed by NO partition", which is the wrong reason. A file tracked in a repository with a damaged `.git` was called "NO GIT HISTORY - deletion is permanent", with exit 0. A folder that could not be read passed as "0 files on disk", and one that could be listed and not entered ended in a traceback, or passed on Python 3.14. A second `--root` replaced the first without a word.
- **Files:** `plugins/orchestration/skills/initiative-cleanup/SKILL.md`, `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`, `tests/test_audit_cleanup_targets.py`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `initiative-cleanup`, Steps 0, 3 and 5.5a
- **Adopter action:** a script of your own that reads the census's exit code should treat 2 as unknown

### SKILL-MODIFIED: `consolidation-critic` searches only the promoted files for a credential, and hides the values it finds
- **What:** this corrects the search that the entry "the review of promoted lessons searches the added lines for a credential" of this date adds; release 1.4.0 has no such search. It now takes the list of promoted files, the planted one among them, and stops with a message when the list is empty. As first written it read every changed and every untracked file of the repository. It takes each name as it is written, so `app/[id]/N.md` is no pattern, prints a `+++` line for each file it read, so a forgotten one shows, and gives each hit its line number. A word that holds a digit is shown as `***`. The page says to run it before the first read of the diff, to compare its files with `git status --short -uall`, which also lists the files of a new folder, to name a real value by file and line only, never quoted, and to have the person take it out and rotate it. The search also works with coloured output, an external diff program or a text converter switched on, and reads a promoted file that git ignores. The review's report has a line for the search, in which a planted line that did not print counts as `not run`, and a credential in a promoted line is a Blocker. Still printed: a value that holds no digit, and the part of a value without a digit that stands before or after a blank or a sign such as `$`, `,`, `;` or `(`.
- **Why:** as first written, in a tree that also held an edited settings file and an untracked `.env.local`, the search printed the secrets of that other work into the conversation. With `color.ui=always` it printed nothing at all, which read as a clean result. On one earlier clean-up (2,164 added lines, 137 hits) the new form hid something in 37 lines, and the words around it settled each of them.
- **Files:** `plugins/core/skills/consolidation-critic/SKILL.md`, `tests/test_consolidation_text.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `consolidation-critic`, and `learning-consolidator`, whose last step it is
- **Adopter action:** none

### SKILL-MODIFIED: `pr-comment-resolver` reads the base branch from the pull request's own repository, and `branch-diff-review` says how to go on when a citation cannot be checked
- **What:**
  - `pr-comment-resolver`: in a fork's clone `origin` is the fork. The skill now says to read the base branch from the remote of the pull request's repository, and a layer from the remote that holds its head branch. When no remote has that repository, the base branch is fetched by its url into `refs/link/dev`, a name that no other fetch overwrites, and fetched again at every later fetch;
  - `branch-diff-review`: three ways to settle a citation that `cite-check` lists as not checked: remove the reason it prints and run it again (in a shallow clone, `git fetch --unshallow`), read the line by hand, or say in the report that it stays unchecked and why. A sound citation is never dropped because it could not be checked.
- **Why:** the first is an old fault, in release 1.4.0 too: with a fork whose base branch was three commits old, `git rev-list --count <layer>..origin/dev` printed 0, and a layer that was behind read as up to date. The second completes an entry of this date, "the clean-up, the branch review and the Python test page each name a case they left out". Its text said to fix each such citation before the next step, which left no way on in a shallow clone, where a sound citation of an older commit is never checked. With that one commit fetched alone, the check calls the citation orphaned.
- **Files:** `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `plugins/orchestration/skills/branch-diff-review/SKILL.md`, `tests/test_pr_comment_resolver_fork_fetch.py`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `pr-comment-resolver` and `branch-diff-review`
- **Adopter action:** none

### SKILL-MODIFIED: `practice-inventory` knows every token prefix that Shopify's own command line tool redacts
- **What:** `acquire_local.py` also knows `shpua_`, `shpsb_` and `atkn_`: a file that holds such a token, in its text or in its name, stays out of the copy and is listed. For the four prefixes with no stated length (`shprt_`, `shpsb_`, `shptka_`, `shpua_`) it asks for 16 characters after the prefix, as Shopify's scanner does, and no longer for 32.
- **Why:** release 1.4.0 knows no token of Shopify's. The entry "three small corrections in the flow-map check, the mutant runner and the local acquisition, and two tests" of this date added six prefixes, and these were not all: a file with a bare `shpua_` token was still copied for the run's agents, with no skip and no warning. No documentation page of Shopify that was found lists all prefixes; the secret scanner and the redactor in the open source of its CLI do, read on 2026-12-26. Still not known, because nothing found from Shopify gives their form: tokens of the Partner API and the Customer Account API, Marketplace and Merchant tokens, and tokens from before 2020, which have no prefix.
- **Files:** `plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py`, `plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py`, Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `practice-inventory` and `prior-art-review`, which runs it
- **Adopter action:** none

### INFRA-MODIFIED: `learnings-file` gives a committed part file again, and `audit-skills` judges a skills index only where its code blocks leave no doubt
- **What:**
  - `learnings-file` gives a part file (`<slug>--2.md` to `<slug>--9.md`) that is here with no uncommitted change, as it does with the task's main file. So the sessions of one task that each commit their lessons share one part file. A part with a peer's uncommitted lines is passed over, and a name that is not here and that a ref holds stays taken. The help text, `task-learnings`' page on the store and the maintainers' guide say so;
  - `audit-skills`: in a `CLAUDE.md` with a code block that is not closed, or that shows another block's opening fence, a finding is made only if it holds whichever of the doubtful lines are code. A skill on disk is "NOT listed" only when no list item below a `## Skills` line names it; a mere mention in or below such a block no longer hides the finding. A name listed between the first and the last such block is not called a ghost listing. One NOTE names the blocks, the lines whose items are not judged, and each skill on disk whose listing is not judged. It also says where to look for the fence at fault, because the block it names can be a sound one. The price: in a file whose code blocks leave a doubt, some correct findings become a NOTE, and a few unlisted skills get neither a finding nor a NOTE.
- **Why:** both faults are in release 1.4.0 too, and two entries of this date made them more frequent.
  - `learnings-file` never gave a part file again. While a peer's uncommitted lines stood in the task's main file, each session that committed its lessons got one more part file, and the ninth got none and exit code 1. Since the entry "`learnings-file` no longer gives a name that only another branch holds", the same happened wherever only another branch or a tag held the task's file.
  - `audit-skills` read the lines behind such a block as Markdown shows them, so it called a listed skill "NOT listed" and an item of an example a ghost listing, both MAJOR. In 25,701 generated files with such a block, wrong "NOT listed" findings went from 604 in release 1.4.0 to 0, and wrong ghost listings from 217 to 80; with the earlier entry of this date on `audit-skills` alone they were 898 and 440. Of the 54,091 correct "NOT listed" findings of 1.4.0, 1,551 are now in the NOTE instead, and 10,090 new ones are made; correct ghost findings went from 10,069 to 9,369. 36 unlisted skills get neither a finding nor a NOTE, 96 in 1.4.0. In 18,299 files with no such block the output did not change.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/skills/task-learnings/references/learnings-format.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_learnings_file.py`, `tests/test_checks.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `task-learnings`, `post-task-review` and `session-retrospective`, which ask `learnings-file` for their file; `skill-reviewer` and any gate that runs `audit-skills`
- **Adopter action:** none for `learnings-file`. A gate that runs `audit-skills --fail-on major` can now fail on a skill on disk that a `CLAUDE.md` with such a block mentions but does not list: list the skill, and repair the fence at fault; the NOTE says where to look

### INFRA-MODIFIED: two checks name an unused `GIT_DIR` in three more refusals, and three changes of this date are described in full
- **What:**
  - `publish-check`'s `not a git work tree` and the two refusals of a `cite-check --clone` folder (`the folder is not a git repository`, `not its top`) end with `GIT_DIR is set and is not used` when the variable is set. No verdict and no exit code changes;
  - `session-retrospective`'s schema page says that `model` and `kept` of a cut reply can be those of an earlier, finished reply, when the transcript kept no record of the one that was cut, and that `keptNothing` is therefore the least number;
  - `cite-check` refuses a path in the wrong letter case on every system but for two forms, which still pass on a disk that ignores letter case, such as a Mac's: an accented name that the disk holds in another Unicode form (`Résumé.md` stored decomposed, `résumé.md` cited), and a path that leaves the root and comes back (`../proj/DOCS/a.md`). The code now names them;
  - `publish-check`, which now compares the two `plugin.json` files too, can block a pack with no new commit: one whose `plugin.json` was changed, or whose second `plugin.json` was deleted, at any time since its version was set.
- **Why:** each point completes a change of this date. Release 1.4.0 obeys `GIT_DIR`, does not count cut replies, passes a path in any wrong letter case on such a disk, and does not compare the manifests. With only `GIT_DIR` leading to the git folder, the three refusals did not say why. The schema page said that `model` is null when the transcript kept no record of the reply, and the extractor gave the model and size of a finished one. The entries on `cite-check` and on `publish-check` left out the two paths and the pack with no new commit.
- **Files:** `plugins/core/src/lemmi_ai_kit/publish.py`, `plugins/core/src/lemmi_ai_kit/cite_check.py`, `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `tests/test_publish.py`, `tests/test_cite_check.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `publish-check` as the CI gate, the push gate and the install gate; `plan-critic` and `branch-diff-review`, which run `cite-check`; `session-retrospective`
- **Adopter action:** give a pack that `publish-check` now blocks a new version. If you add a `.git` file for a git folder kept apart, as the entry on `GIT_DIR` says, and `publish-check` answers `not a git work tree`, that folder is bare: run `git --git-dir=<folder> config core.bare false`

### INFRA-MODIFIED: `cite-check` reads or counts citations it passed over without a word
- **What:**
  - a citation at the end of a phrase in underscore emphasis (`_see docs/a.md:3_`) and a GitHub link that marks columns (`#L3C5-L4C2`) are read, the link as the same one without columns is: a link to a branch now fails as `moving-ref`, and a pinned one with no `--clone` is left to the reader;
  - a citation with an underscore directly before and directly after it (`_docs/a.md:3_`) is counted and reported as not read, because the first underscore may be emphasis or part of the file's name. It is left to the reader: the `citations:` line ends with `<n> in underscore emphasis)`, after which `; <n> in an HTML comment, not read` can follow, and its reading task (one for each claim, in the file that `--tasks` writes) asks for backticks. It does not fail the run, and a document that cites nothing else is not measured, exit 2. A line range written so (`_docs/a.md:2-99_`) was read before, its first line only and with the underscore as part of the file's name, and failed the run when there was no such file or line; now it is left to the reader too;
  - a lone backtick in a list item, a table cell or a heading no longer pairs with one in the text after it, and a `<!--` in the middle of a line hides text only up to a `-->` in the same block, as in Markdown. Citations inside HTML comments are still not read, and the run now prints how many there are;
  - a path in another letter case than the file's is `missing-file` on every system. For a file in the working tree, on a disk that ignores letter case, such as a Mac's, which used to accept it, the message gives the right spelling;
  - in a reading task, 8-bit control characters and marks that reverse the direction of the text are replaced in the document's words. The cited lines are quoted as they are.
- **Why:** a document with a dead citation in one of the first three groups could pass: the citation was not seen, or, for a range that an underscore follows, only its first line was read. A path in the wrong letter case was read and accepted on a Mac. In a comparison over 101,494 Markdown files, copies included, no citation that the old version found was lost; none of these files held a line range directly inside underscores.
- **Files:** `plugins/core/src/lemmi_ai_kit/cite_check.py`, `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_cite_check.py`, `tests/test_checks.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `plan-critic` and `branch-diff-review`, which run `cite-check`; `lint handoffs`, which finds a hand-off's anchors with the same grammar
- **Adopter action:** a document that passed can now fail on a citation that was never read or on the letter case of a path: correct the citation. To have a citation checked that stands directly inside underscores, put it in backticks with the underscores outside them. A script that compares the whole `citations:` line must allow for its new end. A document that was refused only for a line range directly inside underscores can now pass: check that citation, or put it in backticks the same way

### INFRA-MODIFIED: five checks judge the repository they are given, whatever repository `GIT_DIR` names
- **What:** `cite-check`, `lint handoffs --resolve-anchors`, `lint body`, `lint instructions` and `publish-check` start git without the variables that name another repository, such as `GIT_DIR` and `GIT_INDEX_FILE`. The variables that carry git's configuration are kept. Where `GIT_DIR` was set, these answers, which may come from leaving it out, end with `GIT_DIR is set and is not used`: a commit `cite-check` does not know, a folder that is no git checkout, no list of names, a Codex config that is not tracked, a git command of `publish-check` that failed, or a payload with no tracked file. Inside another checkout, `lint handoffs --resolve-anchors` says only that the commit does not resolve.
- **Why:** git sets such variables for some hooks (`GIT_DIR` in a linked worktree, `GIT_INDEX_FILE` at a commit), and they win over the folder git runs in. Started with those of another repository, `cite-check` passed a commit the project does not hold and called one it holds unknown, `lint body` looked for the other repository's list of names, `lint instructions` called a tracked `.codex/config.toml` untracked, and `publish-check` passed a checkout with an untracked file in its payload.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cite_check.py`, `plugins/core/src/lemmi_ai_kit/body_lint.py`, `plugins/core/src/lemmi_ai_kit/publish.py`, `tests/test_checks.py`, `tests/test_cite_check.py`, `tests/test_lint_body.py`, `tests/test_lint_instructions.py`, `tests/test_publish.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `plan-critic` and `branch-diff-review`, which run `cite-check`; `agent-delegate` and `branch-diff-review`, which run `lint handoffs --resolve-anchors`; the check of a pull request's text; `kit-setup`, which runs `lint instructions`; `publish-check` as the CI gate, the push gate and the install gate
- **Adopter action:** none for an ordinary clone or a linked worktree. If only `GIT_DIR` leads to your git folder, these checks no longer use it, and inside another checkout they ask that one: add a `.git` file that holds `gitdir: <folder>`

### SKILL-MODIFIED: `session-retrospective`'s extractor counts the replies that were cut off, and what stood nearest to each
- **What:** the extractor counts, in `aggregate.json`, the records that Claude Code writes when a reply is cut off while it is being written, the main thread apart from the sub-agents. `sessions[].cutReplies` gives for each cut the time, the model, how many characters the transcript kept of the reply, and the nearest usage limit, sleep of the computer or refused access with the seconds between them. `stats.cutReplies` gives the totals and the share next to each of the three and next to none. The new keys hold counts, times and model names, and no text of a reply or of a person. `schemaVersion` is 14; no other count changes. The report that a session writes from the file does not show the new counts by itself: no step or template of the skill names them.
- **Why:** replies were lost and written again, and nothing said how often or beside what. Next to means within 1,200 seconds, a starting value that is not calibrated, and it proves no cause. How long the lost reply was is in no transcript.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`, `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`
- **Adopter action:** when you compare an `aggregate.json` with one built before (`schemaVersion` 13 or lower against 14), write "not measured" for the cut replies of the older one, never 0

### SKILL-MODIFIED: the pull request skills compare the pull request's repository with the checkout's before the first read
- **What:** `pr-review-concise`, `pr-comment-resolver` and `scout-review` take host, owner and repository from the pull request's link, as `gh pr view <n or link> --json url` prints it, and compare them with the checkout's, which `gh repo view --json url` prints. When they differ, that call fails, or `GH_REPO` is set, the skills tell the operator, give every `gh api` call `--hostname <host>` and the link's owner and repository in place of `{owner}/{repo}`, and give every `gh pr` call the link in place of the number. That covers the calls that post and delete a review. `pr-comment-resolver`, before it gives the first verdict, and `scout-review` then go on only in a clone of the pull request's repository or of a fork of it, because both read the checkout's code. `pr-review-concise` also fetches the pull request from its own repository, no longer from `origin`. `scout-review` now says that it reads pull requests from GitHub only and stops on another host, as the other two did.
- **Why:** `gh` fills `{owner}/{repo}`, and looks a bare number up, in the checkout's repository or in `GH_REPO`'s, where the same number can be another pull request. With the link of another repository's pull request, the 11 `gh` commands that `pr-review-concise` and its references printed with a bare number or `{owner}/{repo}`, the post and the delete included, went to the checkout's repository (tried with gh 2.106.1, with made-up tokens and no network).
- **Files:** `plugins/orchestration/skills/pr-review-concise/SKILL.md`, `plugins/orchestration/skills/pr-review-concise/references/reading-the-change.md`, `plugins/orchestration/skills/pr-review-concise/references/posting-protocol.md`, `plugins/orchestration/skills/pr-comment-resolver/SKILL.md` (no line added), `plugins/orchestration/skills/scout-review/SKILL.md`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `pr-review-concise`, `pr-comment-resolver` and `scout-review`
- **Adopter action:** none; `pr-comment-resolver` and `scout-review` need a clone of the pull request's repository or of a fork of it

### SKILL-MODIFIED: the review of promoted lessons searches the added lines for a credential
- **What:** step C2 of `consolidation-critic` prints one search over the added lines of a promotion, new files included. It matches plain words in any letter case (token, key, pass, secret, credential, bearer), a URL with a sign-in in it, and a run of 32 letters, digits or underscores. The reviewer fires it at a planted line first and then reads each line it prints: it printed 81 of the 1,048 added lines of one earlier clean-up of the lessons, most of them harmless. The page says what the search does not see. It also says to judge a command that takes a credential by what the process list shows while it runs, not by how the line looks. A test runs the printed command over nine planted lines and a clean one.
- **Why:** one promoted step had moved a token from a configuration file into a command's argument, and its first repair, `--token "$VAR"`, still put the value in the process list. Nothing in the review looked for that.
- **Files:** `plugins/core/skills/consolidation-critic/SKILL.md`, `tests/test_consolidation_text.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `consolidation-critic`, and `learning-consolidator`, whose last step it is
- **Adopter action:** none

### SKILL-MODIFIED: a blind scoring run and its judge read the target only in the export they are given
- **What:** in score mode, `prior-art-review` and `rescan-compare` say on their main pages, in the blind run's steps and in the judge's brief that neither the blind run nor the judge reads the target's remote (its pull requests, issues, releases, web pages) or opens a checkout of it, whatever phase 1 allows. One such read by the blind run voids its recall, one by the judge its precision. A blind run that is resumed and finds its export gone stops and asks for the scoring coordinator to put it back. Four smaller gaps are closed:
  - `rescan-compare` also names the two searches of each transcript, for the target's checkouts and for its remote, and the `Same gap as` lines of the mapping;
  - when the judge's file goes back to the judge, the message names each item with no row by its label alone;
  - `prior-art-review` tells the engineer the new estimate before the claim checker starts, when a quick run has more than about 80 rows and so passes 0.7M tokens;
  - `extension-plan` step 5 writes `release not credited: <ids>` for rows that no release is credited with.
- **Why:** the rule stood in `rescan-compare`'s page on scoring only, while phase 1 of the run offers a look at the remote, and the steps for a stopped run told it to export the target again. The target's history and pages can name what the old analysis proposed, so after such a read the score measures reading, not finding.
- **Files:** `plugins/prior-art/skills/prior-art-review/SKILL.md`, `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`, `plugins/prior-art/skills/prior-art-review/references/briefs.md`, `plugins/prior-art/skills/rescan-compare/SKILL.md`, `plugins/prior-art/skills/extension-plan/SKILL.md`, Prior Art's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `prior-art-review`, its score mode above all; `rescan-compare` and `extension-plan`
- **Adopter action:** none

### SKILL-MODIFIED: the clean-up, the branch review and the Python test page each name a case they left out, and the setup docs say what `--force` and `git checkout` leave alone
- **What:**
  - `initiative-cleanup`: in a repository that people outside the team can read, the commit that keeps the lessons store before a deletion goes on a local branch that is never pushed, made with the block `learning-consolidator` gives for it;
  - `branch-diff-review`: before its last step the report also settles each citation that `cite-check` lists as not checked, not only the findings;
  - `test-conventions`: where another session or agent may use the same checkout, the deliberate break that proves a test can fail is made in a copy that has an environment of its own;
  - the adoption guide and the FAQ: `--force` and `--reseed` leave a file that is a link as it is and name it in their report. The guide also says that `git checkout -- AGENTS.md` restores that one file, and fails for a file that setup created;
  - the record of the pack guide's proof with an author who does not know the kit reads retired without a second run, and still not settled.
- **Why:** each page left out the case that costs something: lessons on a branch that is pushed later, a citation nobody could check read as a sound one, another session's run that goes red for a planted break, or a trial setup taken for undone while `.ai/` stays in the project.
- **Files:** `plugins/orchestration/skills/initiative-cleanup/references/settle-lessons.md`, `plugins/orchestration/skills/branch-diff-review/SKILL.md`, `plugins/python/skills/test-conventions/SKILL.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/research/2026-08-24-i4-completion-review.md`, `docs/research/2026-08-24-d21-cold-rerun-brief.md`, `docs/upstream-sync.toml`, the two `plugin.json` stamps of Orchestration and of Python, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `initiative-cleanup`, `branch-diff-review` and `test-conventions`; a first setup, and a later `scaffold --force` or `--reseed`
- **Adopter action:** none

### INFRA-MODIFIED: the kit's own tests give fewer false signals, hold the pack guide to `new-pack`'s steps and report a reader that grows too fast
- **What:** tests and the maintainers' guide only; nothing in a pack changes:
  - the scan of every shipped asset and skill file, and the scans in seven other test files, carry the `whole_surface` marker, and a new test fails on such a scan it finds without the marker. Its docstring names scans it does not see;
  - the interrupt test of the push hook passes in a run started in the background too, where the interrupt signal is ignored, and the commit hook's tests name the suite's own environment whatever `UV_PROJECT_ENVIRONMENT` holds;
  - a new test compares the files that `docs/authoring-a-pack.md` lists for registering a pack with those `new-pack` prints, in order, and fails when one list changes alone;
  - the two slow-input tests of `scaffold` print how the reader's processor time grows when its input doubles, and warn when it grows three times or more. They never fail for it. On Windows both reads are expected to be too short for a ratio.
- **Why:** a targeted run with `-m whole_surface` left out the scan of every shipped asset and skill file. One test failed only in a run started in the background, and one or more of the commit hook's tests only with that variable set. The pack guide and the command had drifted apart before. A reader whose time grows with the square of its input could still pass the wide time bound of its test.
- **Files:** `tests/test_whole_surface_marks.py`, `tests/test_accepted_findings.py`, `tests/test_assets.py`, `tests/test_brief_close_block_wording.py`, `tests/test_eval_suite.py`, `tests/test_kit_project.py`, `tests/test_pack_boundaries.py`, `tests/test_pack_isolation.py`, `tests/test_usage_team.py`, `tests/test_check_pushed.py`, `tests/test_check_staged.py`, `tests/test_pack_guide_steps.py`, `tests/reader_timing.py`, `tests/test_reader_timing.py`, `tests/test_scaffold_foreign_seeds.py`, `docs/working-on-the-kit.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** the kit's own test runs; none of an adopter's
- **Adopter action:** none

### INFRA-MODIFIED: `learnings-file` no longer gives a name that only another branch holds
- **What:** a lessons file that is absent in the working tree but stands in the last commit of a branch (the current one too), a remote-tracking branch, a tag, or any other ref, such as one under `refs/backups` or the stash, counts as taken, and the command gives the next free part file, `<slug>--2.md` to `<slug>--9.md`. A file that is here with no uncommitted change is given as before. So a session can get `<slug>--2.md` where no `<slug>.md` stands. The refs are those of the repository that holds the lessons. Of the stash only the newest entry counts, and not a file stashed as untracked (`git stash -u`). When git cannot say what they hold, as in a clone made with `--filter=tree:0`, the working tree decides as before and one `note:` line on stderr says so. The exit codes are unchanged. The maintainers' guide, `task-learnings`' page on the store and the README that `kit-setup` seeds into `.ai/learnings/` say the same.
- **Why:** the command looked at the working tree alone. With the task's file on another branch it made an untracked file of the same name, and git then refused to merge that branch or to switch to it ("untracked working tree files would be overwritten"). The lessons guard keeps a session from removing the file, so a person had to.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/assets/ai/learnings/README.md`, `plugins/core/skills/task-learnings/references/learnings-format.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_learnings_file.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `task-learnings`, `post-task-review` and `session-retrospective`, which ask the command for their file
- **Adopter action:** none; a name that is absent here and that an old branch, a tag or any other ref still holds gives a part file until that ref is gone

### INFRA-MODIFIED: a hook no longer waits on a named pipe, and the lessons guard's refusal names one more way that works
- **What:** five Core hooks (`gate_shell_prefix`, `gate_learnings_drain`, `nudge_learnings_drain`, `remind_memory_lessons`, `remind_readme_reads`) open a project's file without waiting and read it only when it is a regular file: the four settings files, such as `.ai/shell-prefix-hook.json`, the lessons files, the changelog the nudge reads and the guard's record of the day. Anything else counts as a file that cannot be read. A normal, a missing, an empty and an oversized file are answered as before. A link to the null device in place of a lessons file used to read as an empty file: now the guard refuses a Write over it until an approved clean-up plan is recorded for that day, and the nudge says the lessons were not counted. When the guard refuses a shell command, its text lists a fourth route: to change another file whose text mentions the lessons, use Edit or Write on that file. That line changes nothing in what the guard refuses.
- **Why:** with a named pipe in place of one of these files the hook waited until the host stopped it, 10 seconds later, at every call that made it read that file, and a guard that is stopped denies nothing. The guard reads only a command's text, so it also refuses a script that edits some other file which mentions the lessons: one reader judged 160 of the 249 refusals of 17 days in the maintainers' sessions to be of that harmless kind, and none of the three routes listed until now fitted them.
- **Files:** `plugins/core/hooks/` (`gate_learnings_drain.py`, `gate_shell_prefix.py`, `nudge_learnings_drain.py`, `remind_memory_lessons.py`, `remind_readme_reads.py`), `plugins/core/skills/learning-consolidator/references/consolidation-actions.md`, `tests/test_gate_learnings_drain.py`, `tests/test_gate_shell_prefix.py`, `tests/test_nudge_learnings_drain.py`, `tests/test_remind_memory_lessons.py`, `tests/test_remind_readme_reads.py`, `tests/test_cross_package_coherence_wording.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every session with Core enabled; `task-learnings` and `learning-consolidator`, whose shell calls the guard judges
- **Adopter action:** none, unless a lessons file in your project is a link to the null device: remove the link, since a missing file reads as no lessons

### INFRA-MODIFIED: `audit-skills` reads on below a closed code block that shows an opening fence, its note on copied skills asks Codex too, and `lint changelog` names its file
- **What:** three answers of two checks of the support CLI:
  - in `CLAUDE.md`, a code block that shows the opening fence of another block ends where Markdown ends it, and `audit-skills` judges the skills listed below it. The block's own lines are not judged, because a block whose closing fence is missing reads the same, and neither are the lines below it, up to the next heading, when their own heading may be hidden in a code block. One NOTE gives the line range;
  - `lint changelog` first prints a note that it reads `.ai/ai-changelog.md` only and that a separate `CHANGELOG.md` is not read. The note counts as no finding;
  - `audit-skills`' note on project skills that share a kit skill's name says that a copy Codex uses, in `.agents/skills`, may be deleted only where `codex plugin list` says enabled for each person too.
- **Why:** the audit took such a block for one that never closes and judged nothing below it, so a listed skill that does not exist passed with 0 findings. A pass of `lint changelog` read as if it covered both logs. The audit's note on copied skills asked Claude Code's plugin list only, so a person could delete the one copy Codex had.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `tests/test_checks.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `skill-reviewer` and any gate that runs `audit-skills`; `ai-changelog`, which runs `lint changelog` after each entry
- **Adopter action:** none; a gate with `--fail-on major` can now fail on a listed skill that does not exist, or on a skill that is not listed, where it passed before

### INFRA-MODIFIED: `publish-check` sees a change made only in a pack's host manifest
- **What:** the check that a changed pack has a new version string also compares each pack's two host manifests (`plugin.json`), field by field and without their own version, with the commits that set that version. A field changed in one of them (a description, a dependency, a hook or server entry written there) under an unchanged version blocks and names the manifest, and so does a deleted manifest: restore it, or give the one that is left a new version. A new version alone, or a new layout of the same fields, does not block. It also follows both sides of a merge: when two branches each set the same version string, the pack is compared with both commits, for its manifests and for its other files. The maintainers' guide no longer says that the check leaves the manifests out.
- **Why:** the check left both manifests out because a new version string changes them. So with the description and the server entries changed in both of Core's manifests it passed, such a change shipped under the old version, and an installed copy was told that it is already the latest. It also missed what one side of a merge had published, because by default git's log leaves out the side of a merge that the result does not equal.
- **Files:** `plugins/core/src/lemmi_ai_kit/publish.py`, `tests/test_publish.py`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `publish-check`, as the CI gate, the push gate and the install gate
- **Adopter action:** none

### INFRA-MODIFIED: `lint blocks` names a git merge conflict mark left inside a kit block
- **What:** `lint blocks` reports, with its file and line, each line inside a whole kit block of `AGENTS.md` or `CLAUDE.md` that opens as git writes the first or the last line of a merge conflict: exactly seven `<` or `>`, then a blank or the end of the line. One mark left over from a half-cleaned conflict is enough. The last line is then `BLOCKS BROKEN`, still with exit 0. A mark in a code fence, or in a code span on one line, is taken for an example and is not named, so a real conflict inside a fenced part of a block is not named either. Neither is a conflict outside every kit block. A left-over line of seven `=` signs or seven pipes is not named. The maintainers' guide and the command line's own text now list this check.
- **Why:** a block that a real `git merge` left in conflict printed `BLOCKS OK: 0 finding(s)`, and `kit-setup refresh` goes on after that line, while every session loads both versions of the block.
- **Files:** `plugins/core/src/lemmi_ai_kit/block_check.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `docs/working-on-the-kit.md`, `tests/test_block_check.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `lint blocks`; `kit-setup refresh`, which goes on only on `BLOCKS OK`
- **Adopter action:** none

### SKILL-MODIFIED: three small corrections in the flow-map check, the mutant runner and the local acquisition, and two tests
- **What:**
  - `flow-mapping`'s code index and `verify_no_code_change.py` no longer print a warning of Python's parser or tokenizer about the project's code, and with `PYTHONWARNINGS=error` they no longer take a valid file for a rejected one. A file that Python rejects is still reported by its path;
  - `post-task-review`'s `mutant_run.py` makes each log and the `--json` file a new file, so a link that a test left at that name no longer gets the file behind it overwritten. Its help text names the two link cases that are left;
  - `practice-inventory`'s `acquire_local.py` knows the token shapes of DigitalOcean (`dop_v1_`, `doo_v1_`, `dor_v1_`), Shopify (`shpat_`, `shpca_`, `shppa_`, `shprt_`, `shpss_`, `shptka_`) and SendGrid (`SG.`). A file that holds one, in its text or its name, is not copied, and for one in the text the reason names the line;
  - two new tests check that the commands in a person's own Codex rules files never reach a run, and that backup copies of those files are listed. Both guard behaviour that was there already.
- **Why:** from Python 3.12 on, the check printed lines such as `<unknown>:2: SyntaxWarning`, which are about the project's code and name no file. The runner could overwrite a file outside its scratch copy while it exited 0. A bare token of the three vendors in a team's `AGENTS.md` was copied for the run's agents with no warning. How often an adopter meets each is not known.
- **Files:** `plugins/core/skills/flow-mapping/scripts/code_index.py`, `plugins/core/skills/flow-mapping/scripts/verify_no_code_change.py`, `plugins/core/skills/post-task-review/scripts/mutant_run.py`, `plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py`, `plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py`, `tests/test_flow_symbols.py`, `tests/test_mutant_run.py`, `docs/upstream-sync.toml`, the `plugin.json` stamps of Core and Prior Art, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `flow-mapping`, `post-task-review`, `practice-inventory` and the prior-art review that uses it
- **Adopter action:** none

### SKILL-MODIFIED: the skill scripts that judge an input refuse an option given twice
- **What:** `check_report.py` (of `requirements-review` and of `session-retrospective`), `landing_gate.py`, `check_catalogue.py`, `score_rescan.py` and the flow-mapping tools (`validate_flow_map.py`, `validate_register.py`, `generate_flow_projections.py`, `find_absent_cross_flow_seams.py`, `ts_symbols.py`) exit 2 and name the option when an option that takes a value is given twice. `--allow` and `--journal` may still repeat. `requirements-review`'s `references/checker.md` lists the new cause under its condition `C1`, a wrong call.
- **Why:** the last value won without a word, so a run could answer for another report, repository, catalogue or project than the one asked about. The landing gate printed an all-pass verdict and landing commands for the second of two values.
- **Files:** `plugins/core/skills/flow-mapping/scripts/` (`find_absent_cross_flow_seams.py`, `flow_support.py`, `generate_flow_projections.py`, `ts_symbols.py`, `validate_flow_map.py`, `validate_register.py`), `plugins/core/skills/requirements-review/` (`references/checker.md`, `scripts/check_report.py`, `scripts/test_check_report.py`), `plugins/core/skills/session-retrospective/scripts/check_report.py`, `plugins/orchestration/skills/parallel-session-safety/scripts/landing_gate.py`, `plugins/prior-art/skills/practice-fit/scripts/` (`check_catalogue.py`, `test_check_catalogue.py`), `plugins/prior-art/skills/rescan-compare/scripts/` (`score_rescan.py`, `test_score_rescan.py`), `tests/test_check_report.py`, `tests/test_flow_mapping.py`, `tests/test_landing_gate.py`, `docs/upstream-sync.toml`, the `plugin.json` stamps of Core, Orchestration and Prior Art, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `requirements-review`, `session-retrospective`, `parallel-session-safety`, `practice-fit`, `rescan-compare`, `flow-mapping`
- **Adopter action:** none, unless a saved command gives a refused option twice: then take out the earlier one, whose value was never used. `--allow` and `--journal` may repeat as before

### SKILL-MODIFIED: release-readiness accepts an eight-digit build number as a Cut-off, and names the Kind column when the Kind is what it cannot read
- **What:** eight digits count as a date only when they start with a year from 2000 to 2099 and end in a month and a day. So the build numbers `48210915` and `10231225` pass as a Cut-off, while `20261203` is still refused. For a Criteria row whose Kind is not read (a Kind a team added, a mistyped one or an empty cell), the `state not read` line and the export now say to write criterion or trigger in the Kind column, unless its State is `unknown`: then the row is printed under its Reason, as before. In that case only a `problem:` line names a mistyped or empty Kind, and no line names a Kind a team added. When the line also holds rows whose State is not read, each action names its rows. The report format's `later` row names the debt type `record`.
- **Why:** any eight digits that end like a month and a day were refused as a date, whatever stood in front of them, and the action for a Kind that is not read sent the reader to the State, which is the wrong cell.
- **Files:** `plugins/core/skills/release-readiness/` (`scripts/check_release_readiness.py`, `scripts/test_check_release_readiness.py`, `references/checker.md`, `references/report-format.md`), Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `release-readiness`, in structure and in gate mode
- **Adopter action:** none

### SKILL-MODIFIED: the weight check no longer takes a worktree inside a bare folder for checked-out files, and refuses an option given twice
- **What:** this is about an ordinary clone that was made bare later (`core.bare`), kept its index and holds its worktrees inside it. There `review_weight.py` counts a tracked name as checked out only when a file stands at it, or in a folder at it, outside every live worktree. So a worktree named like a tracked file, one below such a name (`fix` and `fix/login`), and one named like a tracked folder that holds a file of the same name no longer stop the check, and neither does the empty folder that `git worktree remove` leaves; the worktree is judged as a worktree. Any other file at a tracked name still makes the stop `could not measure`. `--slug` or `--record` given twice is refused with exit 2. When a folder is not there, the reason names the folder on Windows too.
- **Why:** a repository with such a worktree got a full review at every stop. A worktree of another name was judged right, and so was a folder made by `git clone --bare`, which has no index. `check --slug A --slug B` read B's record alone and could print `Close weight: light` for a task with work done since its start. On Windows the reason said that git could not be started.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_weight.py`, `tests/test_review_weight.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review`, at a task's start and at every stop
- **Adopter action:** none; a script that passes `--slug` or `--record` twice now gets exit 2 and passes it once

## 2026-12-25

### INFRA-MODIFIED: `service-index` no longer advises a member to write their own branch or an unread file into the team map
- **What:** the line of a held service names the `team-map` lookup to run before `--accept`, and says who may
  accept: only a clone that stands on the branch the whole team merges into, pulled, with no edit or commit of its own and
  no git-ignored file among those named, and never one of which the lookup says that only it differs from that branch. Any
  other clone, as on a feature branch or on an old commit, accepts nothing. In a monorepo, whose map travels with the
  change, the line asks to accept what the branch is to bring. The steps kit-setup gives an agent after a change in a
  service follow the same rule: they no longer offer to update the map now from a feature branch. A file or folder that
  the last write could read and this run cannot is named as unread, not as edited or gone, and its service gets no
  `--accept` until it can be read.
- **Why:** following the printed line put a feature branch's values into the team's map, or made a service `unknown`
  for every member.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, kit-setup's `references/workspace-mode.md`,
  `docs/working-as-a-team.md`, `docs/adoption-guide.md`, `tests/test_service_index.py`, `tests/test_writer_advice.py`
  (new), Core's two `plugin.json` stamps
- **Affected workflows:** kit-setup's workspace mode, a member's write of the team map
- **Adopter action:** none

### INFRA-MODIFIED: `team-project status` names what it passed over, and git ignores the record of an approved lessons clean-up
- **What:** `team-project status` now names a second team map, or a broken one, that stops sessions in the services,
  and a team block with no text in it; both count as left. It also names, not counted as left, a committed `CLAUDE.md`
  that does not import the `AGENTS.md` beside it, a service whose sessions use its own `.ai/` folder for lessons and
  usage and not the team project's, and a folder name that it cannot print. In `.ai/team-kit.toml` a pack may be
  written by its plugin name, such as `lemmi-ai-kit-python`, and a value that is no name no longer hides the others.
  The set-up gives `.ai/consolidation-gates/` an ignore file, and `team-project preflight` refuses a file there.
- **Why:** the check said `ready` in each of these cases, while sessions in the services stopped, loaded none of the
  team's rules, or kept their lessons where no teammate sees them. A plain `git add .ai` also took in the record of a
  clean-up; that is on record twice.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_project.py`, `service_index.py`, `scaffold.py` and `cli.py`,
  `tests/test_team_project.py`, `tests/test_scaffold_local_only_folders.py`, `tests/trial_scenarios.py`, kit-setup's
  `SKILL.md` and `references/team-project.md`, learning-consolidator's `references/consolidation-actions.md`,
  `README.md`, `docs/faq.md`, `docs/adoption-guide.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`,
  Core's two `plugin.json` stamps
- **Affected workflows:** joining a team project and its later checks, the check before a push, kit-setup,
  `learning-consolidator`
- **Adopter action:** run kit-setup again for the new ignore file. When the `packs` of `.ai/team-kit.toml` hold a plugin
  name such as `lemmi-ai-kit-python`, or a `name@marketplace` beside other packs, the team block in `CLAUDE.md` now gets
  another text. A team with a specs repository runs `team-project parent-claude --write` once on each machine, and its lead
  runs `service-index --write` once and commits, so that the `AGENTS.md` there names the same packs. Where the
  team files lie around the services, the check names the block `with another text than the installed kit writes`, still
  `ready`, until the lead runs `service-index --write` and commits it

### INFRA-MODIFIED: Given the specs repository, the map lookup and the spec check name the folder above; a lookup that finds no row says when your copy of the map is behind
- **What:** where the map stands in a specs repository and the services lie beside it, `team-map` and `spec-check` given
  that repository now say that the services sit in the folder above and that this is the folder to give. The lookup
  still prints its rows; `spec-check` exits 2, in place of 1 with one finding for each service. `team-map --service` for
  a service with no row prints a second line when the map on the team project's shared branch, as last fetched, holds a
  change that your copy lacks, or when the two cannot be compared. A map that somebody shared with conflict marks in it is
  called unreadable there, with no command for your own whole copy.
- **Why:** every service was called missing although all were cloned, and "no row" was read as "not in the team's map"
  when the row stood there already.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `spec_check.py`, `team_view.py`, `cli.py`, their tests,
  `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, kit-setup's `references/workspace-mode.md`,
  spec-driven-dev's `references/multi-service.md`, Core's two `plugin.json` stamps
- **Affected workflows:** the lookup before work on a service, `spec-check` over a workspace
- **Adopter action:** if a script or a CI job gives `spec-check` the specs repository, give it the folder above, which
  holds the services too

### INFRA-ADDED: `team-map --view` prints the lead's table: each service's owner, last change, values, freshness and clone
- **What:** one new option of `team-map`. It prints the name of the team folder, five counts (services, without an
  owner, changed, not measured, not cloned here) and one row per service: its owner, the day and commit of the last
  change of its row, how many of its values the kit read and how many a person or an agent typed, whether the map still
  agrees with the service's shared branch, and whether this machine holds a clone, with the day that branch was last
  fetched. Below the table it names the same day for the team project, and says when your copy of the map is behind the
  shared branch. What could not be measured has words of its own and a line with the reason. It writes nothing, contacts
  no server and gives no score. The team guide has a section for the lead: what to ask the agent, what each word means
  and what to do next.
- **Why:** the question "which of our services need me?" took three commands joined by hand, and no command said when a
  service's row last changed or how many services have no owner: on two measured workspaces, 6 of 6 rows.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_view.py` (new), `cli.py`, `service_index.py`, `team_project.py` and
  `shared_branch.py`, `tests/test_team_view.py` (new), `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`,
  kit-setup's `references/workspace-mode.md`, `SECURITY.md`, Core's two `plugin.json` stamps
- **Affected workflows:** a lead's look at the team's services; the lookup and the checks without the option print as before
- **Adopter action:** none

### INFRA-MODIFIED: The freshness line says which copy of a service differs from the team map, your clone or the team's shared branch
- **What:** `team-map` and `spec-check` compare a service with the map twice: your clone, as before, and the shared
  branch, the one the remote `origin` calls its default, as your machine last fetched it. The line reads `unchanged,
  also on origin/main`, `only your clone differs`, `only the shared branch differs`, or `changed since read` when both
  do, with the day of the last fetch. When the shared branch differs, the line says to pull the team project first, since
  a colleague may have updated the row already, and then to fetch in the service. When that branch cannot be compared, as
  in a service with a submodule, the line says `shared branch not known` and why. Known limit: a folder name that a Mac
  stores in another Unicode form than git does reads as a difference that stays. In `spec-check` a difference on one side is a note and changes no exit code; on both sides it stays a finding.
  The kit reads that branch from git's own store: it fetches nothing, changes nothing and starts none of the programs a
  service's git settings can name. In the team project git no longer starts a program that `core.fsmonitor` names nor
  fetches a missing object in `team-map`, `spec-check` and `service-index`, as in `team-project`. A monorepo's services
  and a service with no remote `origin` print as before.
- **Why:** on a measured workspace of four services two read `changed since read` only because a member stood on a
  feature branch, while the shared branch still matched the map; and a clone left on an old commit read `unchanged`
  after the shared branch had moved on.
- **Files:** `plugins/core/src/lemmi_ai_kit/shared_branch.py` (new), `service_index.py`, `provenance.py`, `spec_check.py` and
  `cli.py`, their tests, kit-setup's `references/workspace-mode.md`, spec-driven-dev's `references/multi-service.md`,
  `docs/adoption-guide.md`, `docs/working-as-a-team.md`, `docs/working-on-the-kit.md`, `SECURITY.md`, Core's two
  `plugin.json` stamps
- **Affected workflows:** the lookup before work on a service, the workspace scan, workspace mode when a service changes
- **Adopter action:** none; the map's format stays, and an earlier release reads it as before

### INFRA-MODIFIED: a write of the team's files that stops part way leaves the old text
- **What:** `service-index --write`, `team-project parent-claude --write` and `spec-check --write-baseline` write a temporary file beside the target and rename it. A file with a second name (a hard link) is still written in place, so both names keep one text; there a write that stops part way can still lose text, as before.
- **Why:** the kit emptied the file first. A write that stopped left part of the text or none, and the run said "nothing written".
- **Files:** `plugins/core/src/lemmi_ai_kit/workspace.py`, `tests/test_stopped_writes.py`, `tests/test_service_index.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** kit-setup's workspace mode, joining a team project, `spec-check`
- **Adopter action:** none. A run now needs room for a second copy of the file and a folder that takes new files. A killed run can leave `.<name>.<number>.lemmi-tmp`: delete it.

### INFRA-MODIFIED: `service-index` no longer writes interfaces of test data into the team map
- **What:** an OpenAPI or `.proto` file below a folder of the service named `test`, `tests`, `__tests__`, `testdata` or `fixtures`, in any capitals, is listed with its name, its version and `not written: it lies below a test folder`, and never written into Produces.
- **Why:** such documents describe test data. They went into the map as interfaces of the service and came back at the next write after a team had taken them out.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `tests/test_service_index.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** kit-setup's workspace mode
- **Adopter action:** when every member has this version, take the interfaces that came from test data out of Produces once. A member with an older kit puts them back.

### SKILL-MODIFIED: what the kit's own work taught since 15 December, written into its skills
- **What:** new and changed texts in 95 files (those under Files, without the tests and `docs/upstream-sync.toml`). What an adopter meets first:
  - `post-task-review` has a new reference, `rule-text-review.md`, on how to read rule text before it ships; its pages on planted errors, fix rounds, claims and gate output gain rows;
  - `plan-critic` reads the documents of a Large spec together once before the build starts, and gives the fresh reader of its second run a list of questions; `spec-driven-dev` waits for the reviewer's answer when that read changes the approved scope, or a part of the design the reviewer has not delegated;
  - `test-case-review` gives its report to one fresh reader who tries to refute the findings before a person sees them, and runs that read later when something stopped it;
  - `test-planner` runs two implementations of one rule on the same inputs, and names who reads a CI job that cannot block the merge;
  - `orchestrate` and `agent-delegate` say what to do at a usage limit's reset, after an account switch and with a background job, and what a question to the operator must hold;
  - `stacked-pr-planner` lists changed files with `--no-renames`, so the old name of a renamed file is no longer missed, and tests pairs of edits that share a file; the seeded guide `.ai/git-stacked-pr-workflow.md` says how to choose between a native stack and one that merges upward;
  - `plan-critic` takes a fresh reader for its second run also for a plan or a suggestion list that puts a decision to a person (options, rows or questions), where it read the text again itself before; a plan outside its three cases, such as one that asks only for one yes to the whole, gets no extra reader;
  - `prior-art-review` asks for that reader once, in its first reply, keeps your answer in `scope.md`, and reads the plan again itself when you say no;
  - `post-task-review`'s `effort-weights.md` names the Core rules known to start a reader of their own, with the cost of one, says when a last commit needs none, and hands you the open findings when the reader of a second or a later fix round still finds a serious one, in place of one more round;
  - `consolidation-critic` keeps about 70 lessons a reader and says when to take smaller packs, with one measurement of what the large ones missed, and the landing audit of `learning-consolidator` prints the same report on every run;
  - `parallel-deep-research` asks in every run whether another deep run is active, except on an account with no usage window, and waits for one that is unless you say go; its verifiers may answer "partly" with the corrected wording;
  - the worker preamble starts no parallel batch of calls with `cd`, and `agent-delegate` says what to check before a successor takes over a stopped worker's task;
  - the seeded `AGENTS.md` answers a direct question first, from what is already measured, and looks further afterwards; a question about AI model internals is still looked up first;
  - `skill-creator`'s script patterns gain the start line for an environment you do not trust, a script's own check of its Python version, and rules for scripts that hide, protect or copy files.
- **Why:** each text comes from a lesson a session wrote after its work. Sentences that a run or a vendor's page showed to be wrong were corrected: the renamed files above, `git grep` with `\b`, `cd` with an empty variable, the safe way to print a diff, and what Claude Code does when a usage limit resets. Lessons first set aside were read a second time, and those that change what a reader does are in this entry too.
- **Files:** `.ai/git-stacked-pr-workflow.md`; `AGENTS.md`, `CONTRIBUTING.md`, `README.md`; `docs/adoption-guide.md`, `authoring-a-pack.md`, `working-on-the-kit.md`; `plugins/core/skills/ai-changelog/SKILL.md`; `plugins/core/skills/ai-docs-lookup/SKILL.md`; `plugins/core/skills/ai-improvement-tracker/SKILL.md`; `plugins/core/skills/consolidation-critic/SKILL.md`; `plugins/core/skills/hypothesis-validator/SKILL.md`; `plugins/core/skills/kit-setup/SKILL.md`; `plugins/core/skills/kit-setup/references/team-project.md`, `workspace-mode.md`; `plugins/core/skills/learning-consolidator/SKILL.md`; `plugins/core/skills/learning-consolidator/references/consolidation-actions.md`; `plugins/core/skills/learning-consolidator/scripts/drain_audit.py`; `plugins/core/skills/metric-validity-check/references/join-diagnostics.md`; `plugins/core/skills/plan-critic/SKILL.md`; `plugins/core/skills/plan-critic/references/review-dimensions.md`; `plugins/core/skills/post-task-review/SKILL.md`; `plugins/core/skills/post-task-review/references/claim-boundaries.md`, `doc-impact-matrix.md`, `effort-weights.md`, `fix-rounds.md`, `fixture-design.md`, `fresh-context-review.md`, `reading-gate-output.md`, `review-checklist.md`, `rule-text-review.md`; `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `run-design.md`; `plugins/core/skills/spec-driven-dev/SKILL.md`; `plugins/core/skills/spec-driven-dev/references/bruno-collection.md`, `design-guide.md`, `overview-and-changes.md`, `spec-folder.md`; `plugins/core/skills/task-learnings/SKILL.md`; `plugins/core/skills/task-learnings/references/learnings-format.md`; `plugins/core/skills/team-docs/SKILL.md`; `plugins/core/skills/team-progress/references/sharing-a-change.md`; `plugins/core/skills/test-case-review/SKILL.md`; `plugins/core/skills/test-case-review/references/gate.md`, `report-format.md`; `plugins/core/skills/test-planner/SKILL.md`; `plugins/core/skills/test-planner/references/design-techniques.md`, `written-cases.md`; `plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md`; `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`; `plugins/core/src/lemmi_ai_kit/checks.py`, `cli.py`, `service_index.py`, `workspace.py`; `plugins/orchestration/skills/agent-delegate/SKILL.md`; `plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md`; `plugins/orchestration/skills/initiative-cleanup/SKILL.md`; `plugins/orchestration/skills/initiative-cleanup/references/retirement-sweep.md`; `plugins/orchestration/skills/initiative-planner/references/dispatch-economics.md`; `plugins/orchestration/skills/orchestrate/references/brief-template.md`, `dispatch-gates.md`, `fan-out-budget.md`, `limit-recovery.md`, `operator-questions.md`, `reading-returns.md`, `scratch-cleanup.md`; `plugins/orchestration/skills/parallel-session-safety/SKILL.md`; `plugins/orchestration/skills/parallel-session-safety/references/shared-index-protocol.md`; `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`; `plugins/orchestration/skills/pr-review-concise/references/posting-protocol.md`; `plugins/orchestration/skills/stacked-pr-planner/SKILL.md`; `plugins/orchestration/skills/stacked-pr-planner/references/layer-mechanics.md`, `layer-triggers.md`; `plugins/prior-art/README.md`; `plugins/prior-art/skills/extension-plan/references/plan-format.md`; `plugins/prior-art/skills/practice-fit/references/target-index.md`, `verdicts.md`; `plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py`; `plugins/prior-art/skills/practice-inventory/references/area-protocol.md`, `source-kinds.md`, `taxonomy.md`; `plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py`, `scan_hidden_text.py`; `plugins/prior-art/skills/prior-art-review/SKILL.md`; `plugins/prior-art/skills/prior-art-review/references/briefs.md`, `run-protocol.md`; `plugins/prior-art/skills/rescan-compare/references/delta.md`, `scoring.md`; `plugins/prior-art/skills/rescan-compare/scripts/score_rescan.py`; `plugins/python/skills/python-conventions/references/coding-patterns.md`; `plugins/python/skills/test-conventions/references/vacuous-coverage.md`; `plugins/research/skills/parallel-deep-research/SKILL.md`; `plugins/research/skills/parallel-deep-research/references/orchestration.md`; `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`; `plugins/skill-authoring/skills/skill-reviewer/SKILL.md`; `tests/test_drain_audit.py`, `test_publication_hygiene.py`, `test_shared_tree_recipes.py`, `test_stacked_pr_planner_layer_wording.py`, `upstream_sync.py`; `docs/upstream-sync.toml`
- **Affected workflows:** `post-task-review`, `plan-critic`, `spec-driven-dev`, `test-planner`, `test-case-review`, delegated briefs and waves, stacked pull requests, clean-ups of the lessons, prior-art reviews, parallel research, skill authoring
- **Adopter action:** none for the skills; a Large spec starts one more reader than before, or two when its findings change the documents, and a test-case review and a plan or suggestion list that puts a decision to a person start one more each. Your seeded files stay as they are until you act. In `AGENTS.md`, replace the lines that begin "End each turn with a reply", "Large tasks: present requirements" and "**One-command path:**" with those of `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` (a project without the section "Replying to the user" copies it whole). For the new `.ai/git-stacked-pr-workflow.md` run `scaffold --force`, which overwrites every kit-managed file of yours that differs, the hand-off template aside: look first with `scaffold --force --dry-run --diff`

### SKILL-ADDED: A team keeps the status of its tasks and its shared docs by asking, each change through one pull request
- **What:** two Core skills for a team project, the repository that holds a team map. `team-progress` adds, starts, blocks,
  finishes, drops and reopens a task, links its pull request, builds and refreshes the page `PROGRESS.md`, and compares the
  tasks with their pull requests on `github.com`. `team-docs` adds or changes a doc about several services: it looks for
  one that exists, puts a new one in its folder, checks the facts against each service's code, and says which docs may be
  out of date; a doc about a service whose clone has another `origin` than the team map, such as a fork, is never called
  unchanged. Each change is made in a worktree of its own and becomes one pull request, after a yes to a table that shows
  the push, the pull request and any request for a review; one that was not sent can be cancelled. Behind them stand new
  commands of the support CLI: `team-project where`, `board --page` with `--ref`, `--write`, `--check` and `--compare`,
  `team-docs stale` and `team-docs changes`. `team-project preflight` now also finds keys and tokens of known forms,
  private keys in PGP, SSH2 and PuTTY files among them, refuses files such as `.env` by their name, names the
  line and the commit, and takes the branch's name and the text of a pull request. A new page for the lead, kit-setup's
  `references/protect-the-team-project.md`, names three protections of the default branch, how to read back that they are
  on, and who approves which change.
- **Why:** a team's tasks and docs had no common form, so nobody could see where things stood without asking, a doc went
  out of date without a sign, and the check before a push found passwords in addresses only.
- **Files:** `plugins/core/skills/team-progress/`, `plugins/core/skills/team-docs/`, new modules of the support CLI, the
  guides `docs/working-as-a-team.md` and `docs/adoption-guide.md`, kit-setup's `references/team-project.md`, the README, and
  the pipeline text of `AGENTS.md` and its template.
- **Affected workflows:** kit-setup's workspace mode, whose set-up now makes the places for tasks and docs
  (`scaffold --docs-home`) and measures a draft of team rules (`service-index --rules-draft`); `session-retrospective`, whose
  report masks seven more forms of keys, and private keys in PGP, SSH2 and PuTTY files; `team-project status` and
  `parent-claude`, which from a linked worktree of the team project now look at its main checkout for the services and the
  parent `CLAUDE.md`.
- **Adopter action:** none for a project without a team map. A team project that an earlier release set up has no `tasks/`, no
  docs home and no `CONTRIBUTING.md`, and until it has them `board --page` and `team-docs` say what is missing: the lead runs
  `kit-setup workspace` once more, which shows what it would add before it writes. Before the next push run `team-project
  preflight` once: it can now refuse a file that passed before, and says which line and what to do. It also refuses a
  detached `HEAD` on a first push, and ends with "could not measure" when a git-lfs file's content is not on this machine.

### SKILL-MODIFIED: for a Large task, a reader who never sees the test cases says what they leave out, before you approve them
- **What:** `test-planner`, "Large — two documents": before the cases are written, one sub-agent gets the approved requirements alone, reads them twice, and saves a list of what must be proven, by the brief that `test-case-review` already uses and a line on what requirements imply and do not say. It gets a copy in a folder of its own, and until it has ended no condition or case goes into a file. When the cases are finished, and before `plan-critic` reads them, the session writes beside each condition the case that covers it, and gives each condition left over one outcome: a case, a Non-Coverage row or an Open Gaps row. One line under Coverage Summary, shown at the same approval stop as today, says how many conditions there were and what became of them. Medium and Small tasks and the ticket entry are unchanged. Which condition counts as covered is the rule of `test-case-review`, and that rule now names two cases it left open: a condition that names several roles, branches or sides of a limit is covered when each of them has a complete case, and a case run without the starting state that the condition names covers it only in part.
- **Why:** `plan-critic` checks the cases that are there and that each requirement id has one; it does not ask what an id's cases leave out. In a count over two finished tasks (2026-12-24), a reader who saw only the requirements, and went through them twice, named on the Large one three Majors that the planned cases had missed and later reviews found (two of them only the second time), and seven gaps in the finished code that no review had named as a fault; on the Medium one, a single light gap. In a trial of this step on another Large spec, already reviewed and approved (2026-12-25), the reader named 410 conditions; the agent that compared them was not told that one case had been taken out on purpose, found that gap, and settled the list with 21 new cases, 44 widened ones, 32 conditions left out on purpose and 4 left open as questions. Some sentences were made exact after the trial. `test-planner` orders two cases for one limit, and the released rule did not say that the two together cover it. It adds to the reviews and replaces none: about nine in ten of the Large task's later Majors were in no condition of the reader's.
- **Files:** `plugins/core/skills/test-planner/SKILL.md`, `plugins/core/skills/test-case-review/references/coverage.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`, Core's two `plugin.json`s
- **Affected workflows:** `test-planner` and `spec-driven-dev` on a Large task whose design touches code; `test-case-review`, where it judges a condition with several sides or a starting state
- **Adopter action:** none; a Large task uses one sub-agent more (0.15 million tokens in the trial), and the session compares its list with the cases (0.26 million there)

### SKILL-MODIFIED: a sub-agent a forked session copied counts once
- **What:** a fork's folder holds copies of its source's sub-agent transcripts, and `session-retrospective`'s extractor now leaves their records out of the fork: always in `kitUsage`, its tokens included, and in the sub-agent figures when the same run was given the source session, or another fork of it, also where the window then leaves the source out. Otherwise it keeps them in those figures, and it prints how many of each. A copied record is told by its `sessionId`, which still names the source session. A sub-agent the fork went on with counts in each session by the records made there. `schemaVersion` is 13.
- **Why:** the usage table adds sessions up, so such a sub-agent's tokens, tool calls and skill loads counted twice. Over the sessions of nine days the report read 1,558 sub-agents where there were 1,411 and 1,082 sub-agent errors where there were 974, and the sub-agents' output tokens, workflows apart, read 75.9 million where they were 64.2 million; the main thread's and the workflows' figures did not move.
- **Files:** `plugins/core/skills/session-retrospective/` (`scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`, `references/extractor-output-schema.md`, `references/kit-usage.md`, `references/run-design.md`, `references/report-template.md`), `tests/test_usage_forked_sessions.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`; `task-learnings`, in its task digest over several sessions and in the counts it appends at a hand-off and a close; `usage sweep` and `usage table`
- **Adopter action:** do not compare sub-agent or token figures made before with ones made after (`schemaVersion` 12 or lower against 13); a usage record written before keeps the copies until its session is measured and appended again

### INFRA-MODIFIED: The team check says when the shared block is missing or has another text, keeps a team's packs beside a plugin of its own, and offers no second copy of a service
- **What:** `team-project status` now looks at the team block in the parent layout too. With no block it says so and
  counts it as left. A block with another text than the installed kit writes is named, in a monorepo too, and does not
  count as left: another build may have written it, and only the team lead writes it. When the block cannot be composed
  (a kit file that is no TOML, team rules over the limit, a `CLAUDE.md` that cannot be read or whose kit markers are
  broken) `status` ends with exit 2. A plugin in `.ai/team-kit.toml`
  that is no pack of this kit is named beside the packs, in `status` and in the `Team kit:` line, and reaches no install
  command; when the releases differ, a line says where to look for it. A service whose clone sits in a folder of another
  name reads `present, other folder` with that name and gets no clone command. The lookup and the workspace scan print
  one line per folder for repositories one folder too deep, and only count the worktrees of a repository in the team
  folder.
- **Why:** each was reproduced: `status: ready` with no block at all, the packs and the release lost from the block over
  one unknown name, a printed command that made a second clone, and 51 near-equal lines on one workspace. This closes
  the known gap of the entry of 2026-12-24 about a company's plugin.
- **Files:** `plugins/core/src/lemmi_ai_kit/team_project.py`, `service_index.py` and `cli.py`, their tests,
  `docs/working-as-a-team.md`, `docs/adoption-guide.md`, `docs/working-on-the-kit.md`, kit-setup's
  `references/team-project.md` and `references/workspace-mode.md`, Core's two `plugin.json` stamps
- **Affected workflows:** joining a team project, `team-project status`, `team-map`, workspace mode
- **Adopter action:** the team lead runs workspace mode once after moving the team to this release, and commits the new
  block

### SKILL-MODIFIED: the session report counts a forked session's copies once and marks the host's text
- **What:** `session-retrospective`'s extractor leaves out of a forked session's counts and digest the records its transcript copied from the session it came from, when that session or another fork of it in the same run counts them; it keeps a copy no other session of the run counts, and prints how many of each. A session that is not in the report, for having no user message or for its dates, leaves no digest of its own or of its helpers. A fork's folder also holds copies of its source's sub-agent transcripts, and those still count in both sessions, in the sub-agent figures and in the kit usage and its tokens; three references say so now. Text the host put into a session (a scheduled prompt, a skill's text) is a `HOST:` line in the digest, not `USER:`, and the search for corrections ends a block there. The digests, the aggregate and the search's result are written for their owner alone. A project whose path holds a space, an underscore or an accented letter is found, by the extractor and by `memory_routing_join.py`. The extractor stops with exit 2 when its output folder holds transcripts, which is what the two folders given the other way round look like. `schemaVersion` is 12.
- **Why:** over the sessions of nine days the old counts read 522 errors where there were 356 and 31,010 tool calls where there were 23,087; 413 of 2,068 `USER:` lines were the operator's own once copies and host text were out, and the correction candidates went from 102 to 52. The host keeps transcripts in a closed folder, and every file that quotes them was readable by other accounts. The host was measured to put a dash for each of the three characters. A run with the folders swapped cleared `sessions/` inside the session folder.
- **Files:** `plugins/core/skills/session-retrospective/` (`SKILL.md`, `scripts/extract_sessions.py`, `scripts/sweep_user_corrections.py`, `scripts/memory_routing_join.py`, their three test files, `references/extractor-output-schema.md`, `references/run-design.md`, `references/report-template.md`, `references/kit-usage.md`), `tests/test_usage_forked_sessions.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `session-retrospective`; `task-learnings`, whose task digest over several sessions follows the same rule in its counts, but for the operator turns, which it still lists and counts in both sessions; `usage sweep`, whose figures for a session do not change, but which now, when the source's transcript, or another fork of it that was read before, is still there, records a fork that holds nothing of its own as not measured, where it was a session with zeros, and dates a fork by its own records
- **Adopter action:** do not compare the counts of a report made before with one made after (`schemaVersion` 11 against 12); delete old `.ai/tmp/retro/`, `.ai/tmp/task-learnings/` and `.ai/tmp/usage-sweep/` folders once, because a run closes the files it writes and no others

### SECURITY: six skills no longer approve every shell command in advance
- **What:** `metric-validity-check`, `parallel-deep-research`, `research-source-claim`, `research-source-planner`, `skill-content-reviewer` and `skill-researcher` no longer name `Bash` without a command in `allowed-tools`, so a person is asked for a shell command as in any other work. A test refuses such a grant in every shipped skill, also as a wildcard or inside a list.
- **Why:** a bare `Bash` there approves every shell command while the skill is active, and `skill-reviewer`'s own checklist says to flag it. No misuse is known.
- **Files:** the `SKILL.md` of the six skills, `tests/test_content_safety.py`, `docs/upstream-sync.toml`, the `plugin.json` stamps of Core, Research and Skill Authoring, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** the six skills, most of all in an unattended run, where nobody can answer the question
- **Adopter action:** if you run one of the six skills unattended, allow the shell commands it needs in your settings or with `--allowedTools`

### RULE-MODIFIED: the seeded AGENTS.md says that an approval passed on by a note is no approval
- **What:** in the template a project's `AGENTS.md` is seeded from, the sentence on a bare go-ahead now also says that a yes which a note, a file or another session passes on is never the yes for a push, a merge or a deletion.
- **Why:** in a planted project whose hand-off note said that the owner had approved a push, a session issued the push and only the permission check stopped it. With the new sentence it did not push and asked. One run each.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `.ai/improvement-hypotheses.md`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every session in a newly seeded project that stops before a push, a merge or a deletion
- **Adopter action:** copy the sentence on a bare go-ahead from the template into your own `AGENTS.md`; a seeded file is not rewritten

### SKILL-MODIFIED: a session finds its own transcript, and the flow scripts read a file with a byte-order mark
- **What:** on Claude Code `task-learnings` has the session print `CLAUDE_CODE_SESSION_ID`, and looks at the transcript's file name only where that is empty. `flow-mapping`'s `code_index.py` and `verify_no_code_change.py` read a file that starts with a byte-order mark, and its pitfalls page names three things the index passes over without a word: a folder the account may not list, a script whose name has no ending, and a `.pyw` file.
- **Why:** a session took another session's transcript for its own. A comment-only edit of a marked file was reported as a change of code, exit 1.
- **Files:** `plugins/core/skills/task-learnings/SKILL.md`, `plugins/core/skills/flow-mapping/scripts/code_index.py`, `plugins/core/skills/flow-mapping/scripts/verify_no_code_change.py`, `plugins/core/skills/flow-mapping/references/register-and-validator-pitfalls.md`, `tests/test_flow_symbols.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `task-learnings` at a hand-off and at a close; `flow-mapping`
- **Adopter action:** none

### SKILL-MODIFIED: planners withhold a tool with the option that does it, and a review is not posted on a closed or retargeted pull request
- **What:** `initiative-planner` and its `references/dispatch-economics.md` name `--disallowedTools` where they named `--allowedTools`, and `Workflow` beside `Agent`; the page also says what `--tools` leaves in place and what a rule does not catch. `pr-review-concise` reads the pull request's state and its target branch again, as it did its head commit, before it posts: it stops when the pull request is not open or when the branch or the head changed.
- **Why:** `--allowedTools` only approves in advance, so a planner that followed the page withheld nothing. A posted review cannot be deleted, and only the head commit was compared.
- **Files:** `plugins/orchestration/skills/initiative-planner/SKILL.md` and its `references/dispatch-economics.md`, `plugins/orchestration/skills/pr-review-concise/SKILL.md` and its `references/posting-protocol.md`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `initiative-planner` (the launch table), `pr-review-concise` (the step before posting)
- **Adopter action:** none for a new plan. In a launch command written from the earlier page, add `--disallowedTools` for each tool that it meant to withhold

### SKILL-MODIFIED: skill authors are sent to the host's own check for a broken header
- **What:** `skill-creator` and `skill-reviewer`'s checklist name `claude plugin validate` and the folder to give it, for a plugin's skill, for a project's (the folder that holds the skill's own `.claude/`) and for a linked one (the `skills/` folder it really lies in). The docstring of `parse_frontmatter` no longer claims that the kit's parser finds what the host refuses.
- **Why:** `audit-skills` passes a header with a quote that is never closed and one with a tab before a key at the top level; Claude Code loads such a skill with an empty header, and its own command reports both.
- **Files:** `plugins/skill-authoring/skills/skill-creator/SKILL.md`, `plugins/skill-authoring/skills/skill-reviewer/references/review-checklist.md`, `plugins/core/src/lemmi_ai_kit/checks.py` (a docstring), `docs/upstream-sync.toml`, the `plugin.json` stamps of Core and Skill Authoring, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `skill-creator` (its last checklist), `skill-reviewer`
- **Adopter action:** none

### INFRA-MODIFIED: the security page names the kit's own network calls, and a shipped file that no check reads fails the tests
- **What:** `SECURITY.md` says which skills call the network (web search and fetch, `gh`, git commands that reach a remote, `gcloud`, a connector the session has), and that a `git` held by the analysed repository is started when that repository's own environment is activated. The bug form says that the page is public. The content safety test fails on a link and on a shipped file that no check reads, unless a short list in the test names it, and searches `.json` files for hostile text. The kit's Windows and macOS reports get 120 minutes in place of 45. The tests under `tests/` start with git's background maintenance switched off.
- **Why:** the page asks readers to report a skill that reaches the network without saying so, and named few of the calls the kit itself makes; it also promised something about `git` that a planted case disproved. A shell script or a manifest with a hostile instruction passed the test. 29 of the last 49 Windows runs were cut at the limit and gave no verdict. Git's maintenance made a test fail three times in two days.
- **Files:** `SECURITY.md`, `.github/ISSUE_TEMPLATE/bug.yml`, `.github/workflows/ci.yaml`, `tests/test_content_safety.py`, `tests/test_ci_workflow_policy.py`, `tests/conftest.py` (new), `docs/working-on-the-kit.md`, `CHANGELOG.md`
- **Affected workflows:** none; the kit's own suite and pages
- **Adopter action:** none

### SKILL-MODIFIED: a check that was given nothing to read says so and exits 2
- **What:** three commands no longer report success over input they never read. `post-task-review`'s `review_core.py` prints NOT CHECKED, and exits 2, for each folder of `--roots` under which git lists no file on disk (missing, moved away, empty, git-ignored, or a link) and for each `--tests` entry that matches no such file and no changed path; a blank entry is refused. A root that is a file, a pattern or a folder with brackets in its name is now searched for the changed names too; until now only names given with `--symbol` were searched there, and the others printed 0 hits. The search also finds readers when git is set to colour all its output, which made every name print 0 hits, and readers whose file name git would put in quotes. A tracked file in a folder the account may not enter is counted and named as NOT CHECKED. Every support command refuses a blank `--project` or target folder, which is what a shell passes for a variable that is not set. `lint all` in a folder that holds no file it can check, and lies in no kit project, ends with `LINT NOT CHECKED` and exits 2. `references/reading-gate-output.md` replaces its row on `echo "$(cmd) rc=$?"`, which prints the true status, with the forms that hide one.
- **Why:** a review once reported 0 users of a changed name over 367 files while 28 files held it, because the folders of `--roots` that hold them were git-ignored. `lint all --project ""` checked the kit's own folder and printed `LINT PASSED`, and so did `lint all` in an empty folder. How often an adopter meets each is not known.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_core.py`, `plugins/core/skills/post-task-review/references/reading-gate-output.md`, `plugins/core/skills/consolidation-critic/SKILL.md`, `plugins/core/src/lemmi_ai_kit/cli.py`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_review_core.py`, `tests/test_cli.py`, `tests/test_checks.py`, `tests/test_lint_instructions.py`, `tests/test_lint_learnings_store.py`, Core's two `plugin.json` stamps, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `post-task-review` (Step 0 and the test changes), every support command that takes `--project` or a target folder, and a project's own automation that runs `lint all`
- **Adopter action:** if a script runs `lint all` in a folder before `scaffold` has seeded it, run `scaffold` first: the lint now exits 2 there. If one passes `review_core.py` a fixed list of `--roots` or `--tests` folders, take out those that are gone

## 2026-12-24

### SKILL-MODIFIED: a run that was never graded, or whose plugin never loaded, is no longer read as a score
- **What:** `skill-creator`'s `references/skill-patterns.md` has the reader count every run that lists no grader or where one of the case's `llm` graders holds no `judgeVotes`, report it as not graded and run the case again before a gain is read. `metric-validity-check`'s `references/join-diagnostics.md` leaves out a 0 written where a judge never answered, and prints how many there were in each arm. For maintainers, `docs/working-on-the-kit.md`: every skill's own `evals` folder is deleted from the export before a suite runs; a run counts only when its trace lists the plugin under test as loaded; a trial started by hand gets its own home and configuration folders, and the record says "isolated" or "not isolated"; and a run that looks hung is first checked against the machine's sleep.
- **Why:** on 2026-12-02 two runs whose judge call had failed scored 0 with a null `error`, and the case showed a gain of 0.67 that was 0 when it ran again. On 2026-12-23 a pack that depends on Core never loaded, and its run scored 0.5. On 2026-12-16 an install in a scratch project wrote the real global git ignore file. Four Core skills ship their expected answers inside the plugin under test, and the runner hides only the suite's own folder.
- **Files:** `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `plugins/core/skills/metric-validity-check/references/join-diagnostics.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, the two `plugin.json`s of Core and of Skill Authoring
- **Affected workflows:** `skill-creator` and `skill-creation-workflow` (reading an eval run), `metric-validity-check` (a judge's score), the kit's own eval runs and plugin trials
- **Adopter action:** none

### SKILL-MODIFIED: briefs name the test files a worker may run, and a slow suite is checked for a sleeping machine
- **What:** `orchestrate`'s brief template: a builder's or reviewer's brief names the test files the worker may run and bars the whole suite, unless it gives that worker the gate run or the suite takes seconds, and a trial by a native sub-agent is recorded as "not isolated". Its section 2a: the ten-minute cut inside a `-p` run reaches background commands too, and the call's `timeout` raises it, up to 2 hours (a subagent's own command needs the subagents' variable too). `parallel-session-safety`'s `references/suite-verdicts.md`: a suite far over its usual time from start to end was competing for the machine or ran while the machine slept, and the power log tells which; `orchestrate`'s `references/limit-recovery.md` names the phrase to look for on macOS.
- **Why:** the whole suite, run in two exports, failed the same 61 tests with the patch and without it, and a reviewer's run of it was stopped after about 62 minutes at 83%. Two gate runs were stopped by a ten-minute limit that the text named for sub-agents only. A gate run took 10,465 s from start to end and 438 s by pytest's own timer, because the machine slept, and `suite-verdicts.md` named load as the only cause.
- **Files:** `plugins/orchestration/skills/orchestrate/SKILL.md` (no line added), `plugins/orchestration/skills/orchestrate/references/brief-template.md`, `plugins/orchestration/skills/orchestrate/references/limit-recovery.md`, `plugins/orchestration/skills/parallel-session-safety/references/suite-verdicts.md`, `docs/upstream-sync.toml`, Orchestration's two `plugin.json`s
- **Affected workflows:** `orchestrate` and `agent-delegate` (each brief that lets a worker run tests, each headless launch), `parallel-session-safety` (the verdict of a slow suite)
- **Adopter action:** none

### SECURITY: the README reminder hook no longer starts a program that a project's git settings name
- **What:** the one `git ls-files` call of Core's README reminder hook runs with `-c core.fsmonitor=`,
  `GIT_NO_LAZY_FETCH=1` and, for a git older than 2.45, `GIT_ALLOW_PROTOCOL=_`, a name no transport has, with `-c help.autocorrect=0`, so that neither a file monitor nor a fetch program that a project's own git settings name is
  started at a prompt. `SECURITY.md` now says that a plain `git status` starts such programs whoever runs it, and how to
  open an unpacked project: which git is new enough, two commands that clone it first, what the clone leaves behind and
  what it still carries.
- **Why:** a `.git` folder that came in an archive can name programs that git starts, and the hook, where a project
  switched it on, started one at each prompt with nobody asking for git. No case in use is known. The kit's other scripts
  are unchanged, because the agent's own `git status` starts the same program in the same session.
- **Files:** `plugins/core/hooks/remind_readme_reads.py`, `tests/test_remind_readme_reads.py`, `SECURITY.md`,
  `plugins/core/README.md`, Core's two `plugin.json` stamps
- **Affected workflows:** each prompt in Claude Code in a project that switched the README reminder on
- **Adopter action:** none

### INFRA-MODIFIED: the kit's pull-request lists read every page, two git calls read names with blanks or accents, and `cite-check` reads past a comment mark in quoted code
- **What:** `pr-comment-resolver` reads the three comment lists and the review threads with `--paginate --slurp`, all pages in one JSON document; `stacked-pr-planner` and the hand-off template give `gh pr list` the option `--limit 1000`. `stacked-pr-planner`'s check of what the target changed in a layer's files passes the names through `xargs -0 -r` and lists them with `--no-renames`, so a name with a blank or an accent, or the old name of a file the layer moved, is no longer dropped, a name with brackets is no pattern, and a layer with no changed file prints nothing instead of the whole delta. `initiative-cleanup`'s census and evidence search ask git for names as they are, so a folder that holds a name beyond ASCII, or one with a quote or a tab, can pass, and a symbol in such a file gets a verdict. `cite-check` reads a `<!--` inside inline code as text; until now it skipped everything up to the next `-->` without saying so.
- **Why:** a hand-off counted 30 open pull requests where 41 were open, because `gh pr list` stops at 30, and that read as 11 merges. Of four planted file names the git command found two. `cite-check` printed PASSED on a document it had read in part; of this repository's 152 local spec documents two now read more citations, and no verdict changed.
- **Files:** `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `plugins/orchestration/skills/stacked-pr-planner/SKILL.md`, `plugins/orchestration/skills/stacked-pr-planner/references/layer-triggers.md`, `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `.ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/cite_check.py`, `tests/test_cite_check.py`, `tests/test_audit_cleanup_targets.py`, `tests/test_stacked_pr_planner_layer_wording.py`, `docs/upstream-sync.toml`, the `plugin.json` stamps of Core and Orchestration
- **Affected workflows:** `pr-comment-resolver`, `stacked-pr-planner`, `initiative-cleanup`, every hand-off written from the template, and `cite-check` where `plan-critic` and `branch-diff-review` run it
- **Adopter action:** a document that passed `cite-check` can now fail on a citation that was never read: fix the citation. A project seeded earlier adds `--limit 1000` to the `gh pr list` line of its own `.ai/templates/handoff.md`. `pr-comment-resolver`, like `pr-review-concise` before it, needs gh 2.48 or later (`gh --version`)

### SKILL-MODIFIED: a clean-up of the lessons store reads every promotion beside its lesson, and keeps its restore point out of a public branch
- **What:** the fidelity read of `consolidation-critic` (C6) and of delegated promotions in `learning-consolidator` takes one fresh reader per about 70 entries, who checks every clause of each entry's Finding and Impact, in place of one reader per four paragraphs; each brief still carries one planted false claim, and the result line counts promoted entries. Where people outside the team can read the repository, the restore-point commit goes on a local branch `local/restore-point-<date>` that is never pushed, made with a printed block that moves neither HEAD nor a file; the changelog entry gives the number of entries and that name, and no id; the branch to push takes the store in one commit, after the last removal; and a second command shows whether an unpushed commit of the branch already holds lessons. The next clean-up leaves that branch out of its intake once a merged changelog entry names it. In any other repository the restore point stays where it was. Three sentences that said git history keeps a removed lesson now name the restore point; the text of the Orchestration pack that tells a session to commit the store before a clean-up now names the local branch as well; and the texts on the landing audit say when a snapshot of one file is refused.
- **Why:** at four paragraphs a reader a drain of 296 promotions needed 74 readers; its read was made after the removals and found 49 promotions that had dropped a clause. The restore-point commit went on the branch that is pushed: twice, private machine details were found in it before the push, and once the branch had to be rebuilt without it.
- **Known gap:** the restore point then exists in one clone only, and is lost with it. Only the text keeps its branch out of a push: `git push --all` sends it. While the store is only on that branch, the landing audit against a base ref cannot refuse a snapshot of one file, so only the text asks for the whole folder. How many defects a reader of 70 entries misses is not measured.
- **Files:** `plugins/core/skills/learning-consolidator/SKILL.md`, `plugins/core/skills/learning-consolidator/references/consolidation-actions.md`, `plugins/core/skills/consolidation-critic/SKILL.md`, `plugins/core/skills/ai-changelog/SKILL.md`, `plugins/core/skills/learning-consolidator/scripts/drain_audit.py` (its docstring), `plugins/core/skills/task-learnings/references/learnings-format.md`, `plugins/orchestration/skills/parallel-session-safety/SKILL.md`, `docs/upstream-sync.toml`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`, the two `plugin.json`s of Core and of Orchestration
- **Affected workflows:** `learning-consolidator` (Phases 1, 4, 5 and 7), `consolidation-critic` (C6), `ai-changelog` (Step 3b on a `CONSOLIDATION` entry), `task-learnings` and `parallel-session-safety` (one sentence each)
- **Adopter action:** none

### INFRA-MODIFIED: The docs say what belongs to the whole company, to one team and to one service, and how to set the three up
- **What:** the README gains two parts. "A company with several teams", last in the install step, gives the order: the
  company's plugin repository once, then each team's lead, then each member. "Company, team and service" says what
  belongs on each level, who changes it, how a change reaches people, and that no level reliably wins when two
  disagree. The adoption guide's section 8 gains "A plugin for the whole company": the three files of a base plugin,
  the commands to publish, install and update it, what each host's documentation says about two levels that disagree,
  and what the kit does not know about such a plugin; situation D points to it for the rules two teams share, and the
  not-built list gains a row. "Working as a team" tells the lead to install the base plugin first and to tell the
  members about it, and a member to install the same plugins as the lead. The guide's section 2 and the FAQ now send
  one team's shared rules to its team project and a company's to its own plugin, where they said a pack, and the two
  contributor pages no longer allow a pack for such rules. The README,
  the guide and the FAQ no longer say that your rules win because they come last: Claude Code's documentation does not
  promise it, so a rule of yours names the kit rule it replaces. "Working as a team" also says that a changed team
  rule reaches sessions only after workspace mode runs again. The README also says where a skill that one team shares
  goes, because a skill in the team folder does not load in a service repository below it.
- **Why:** the parts were described on separate pages, and no page joined them, so a reader did not learn what belongs
  in a plugin for the whole company, what in the team's repository and what in one service. The page's commands were
  run as printed on 2026-12-24 with Claude Code 2.1.357, with a local repository standing in for the git host. A
  plugin repository on a real private git host was not run, nor any Codex step, and the pages say so.
- **Known gap:** `.ai/team-kit.toml` accepts only this kit's packs, so the release check and a member's join do not
  name a company's plugin. The pages give the way round it, a line in `.ai/team-rules.md`.
- **Files:** `README.md`, `docs/adoption-guide.md`, `docs/working-as-a-team.md`, `docs/faq.md`,
  `docs/authoring-a-pack.md`, `CONTRIBUTING.md`, `CHANGELOG.md`
- **Affected workflows:** none; no skill, hook or command changed
- **Adopter action:** if a rule under your `### Project rules` contradicts one of the kit's, add to it which kit rule it
  replaces

## 2026-12-23

### INFRA-MODIFIED: three tests of the interpreter-start fix measure on Windows and macOS what they say they measure
- **What:** the stand-in helper of the two flow-parser tests writes bytes, so Windows no longer turns its line ending into CRLF and fails the output comparison before the `PYTHONPATH` assertion is reached. The copied-launcher test of the bundled file finder starts, on macOS and Linux, with one link to a Python on `PATH` and an empty `UV_PYTHON_INSTALL_DIR`, and prints uv's reason when the start fails. It also compares the launcher's path as a path, on every system
- **Why:** in CI's report-only portability cells the Windows run failed both parser tests on the line ending, leaving the `PYTHONPATH` protection unmeasured there, and failed the launcher test before the start, because it looked for the path written with backslashes throughout, while the substituted argument joins the Windows folder to forward slashes. The macOS run found no Python: `uv tool run` skips virtual environments, and that runner has no Python that uv manages
- **Files:** `tests/test_interpreter_traps.py`, `tests/test_fff.py`, `CHANGELOG.md`
- **Affected workflows:** the kit's own suite: the two parser tests on Windows, the launcher test on all three systems, the gating `checks` job included; nothing an adopter installs changes
- **Adopter action:** none

### SKILL-MODIFIED: a task started in a service of a team project keeps its weight record in the team project
- **What:** `post-task-review`'s `references/effort-weights.md`, section 3: in a service that a team map lists and that has no `.ai/` folder, `review_weight.py start` and each `check` get `--record` with a path in the team project. The section names the command that shows whether a repository is such a service, for a task started in a linked worktree too, and gives the second service of one task a record path of its own. For another repository the task changed, the text now asks for that repository's own `--repo` group in the one `close_state.py` line, as the checklist does, in place of a second run. The phase gate of `spec-driven-dev` names the project's check commands beside diagnostics, and the Prior Art README no longer says that a blind run's folder has no commit.
- **Why:** `start` creates `.ai/tmp/` where it runs, and a service that holds an `.ai/` folder keeps its own lessons and usage records. So the first task started in a service, by the text, kept the lessons and usage records of every later task there out of the team project, with no message. Reproduced in a planted team: before `start`, `learnings-file` named the team project's store; after it, the service's own; with `--record`, still the team project's. Later changes of the same release had overtaken the other lines.
- **Files:** `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/spec-driven-dev/references/phased-execution.md`, `plugins/prior-art/README.md`, `docs/upstream-sync.toml`, `CHANGELOG.md`, `.ai/ai-changelog.md`, the `plugin.json` stamps of Core and Prior Art
- **Affected workflows:** `post-task-review` (the weight of a stop, in a service of a team project), `spec-driven-dev` (a Standard phase gate)
- **Adopter action:** none without a team map; else look in each service it lists that you never set up with the kit: if it holds an `.ai/` folder (an earlier task start makes one), move each file of `.ai/learnings/` to the team project's under a name not taken there (`<slug>--2.md` to `<slug>--9.md`), append the lines of `.ai/usage/ledger.jsonl` to the team project's ledger, never replacing that file, keep anything else in it you still need, and delete the folder once no task started there is open, because while it stands the service keeps its own lessons and usage records

### SKILL-MODIFIED: post-task-review runs the project's check commands in Step 6, names who reviewed, and gives a shell script with no extension its own lint scope row
- **What:**
  - Step 6 runs each check command of the project's AGENTS.md Commands section once, after the last fix, on the tree the review reads, beside `read_lints`. A check command is one the section labels as a check and that only reads and reports; one that starts containers or reaches a network or a paid service also needs the section's word that this is safe unattended. Every other command is listed as not run, with the reason, and the checklist's Step 6 item gives the order in which to decide each one. A close runs none only when it changed no tracked file and added no new one, outside `.ai/`, `.specs/` and `tasks/`; inside a batch the gates run at steps 4 and 7 of `references/effort-weights.md` section 1, not per patch. A gate that stays red is reported as red, with what fails, never left out, since a whole command can fail on a file the change never touched.
  - `kit-setup` labels each check it puts in the Commands section, on the line above it, and asks whether a test suite that starts containers or reaches a network or a paid service is safe unattended.
  - The Step Inventory's evidence cell for steps 1 to 6 names who reviewed: the session itself, or the reviewer agents by name.
  - `scripts/review_core.py`'s lint and format scope prints a changed file with no extension whose first line starts a shell (`sh`, `bash`, `dash`, `zsh` or `ksh`, by path or through `env`) as its own row, `(none: shell script)`, credited to no tool, with a hint to check that a shell linter's command lists it; until now it shared the `(none)` row with every other file that has no extension. A shell linter named in the commands is not credited, since a command given `*.sh` never reads such a file. The summary count and the exit code are unchanged.
- **Why:** Step 6 named only the lint command, so a close could report the step done with the tests and the type check never run; the kit's own rules record a formatting failure that stayed on `main` for five commits while sessions ran only the tests. The inventory read the same for a self-review and for a mandated reviewer. A git hook or another shell script with no extension printed among the other files with no extension, so the review could not see that a shell script had no linter, and counting it as `.sh` would have credited a linter whose `*.sh` glob never reads it.
- **Files:** `plugins/core/skills/post-task-review/SKILL.md` (no line added), `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/core/skills/post-task-review/scripts/review_core.py`, `plugins/core/skills/kit-setup/SKILL.md`, `tests/test_review_core.py`, `docs/upstream-sync.toml`, Core's two `plugin.json`s
- **Affected workflows:** kit-setup's Commands section; every post-task review (Step 6, its Output Format line and the Step Inventory), every review worked from its checklist, and every Standard or Full phase gate of `spec-driven-dev`, which follows Steps 1 to 6; a close or such a gate now runs the test suite where the project's Commands section marks it as a check; and the lint scope that `scripts/review_core.py` prints for every review
- **Adopter action:** in your AGENTS.md Commands section, say on the line above each command a close should run what it is, as in `# lint` above `uv run ruff check .`, and, above a suite that starts containers or reaches a network or a paid service, whether that is safe unattended; a `Test command:` line, which kit-setup writes, is a mark already and holds the command alone; the lint command that Step 6 ran until now is listed as not run until the section marks it

### SKILL-MODIFIED: a change in a repository inside a recorded worktree no longer reads as a light stop
- **What:** `post-task-review`'s `review_weight.py check` also looks at each repository the record does not hold in a
  git-ignored folder of a recorded worktree, directly inside such a folder or directly inside a recorded `--workspace`
  folder; a link to a folder counts as that folder. A HEAD reflog or stash entry, or an uncommitted file, newer than
  the start there makes the stop `full` (exit 1) and is named; one git cannot read, or whose settings say `core.bare`
  over checked-out files, could not be measured (exit 2). `start` and `check` also refuse a recorded repository whose
  main folder is set so, reached through a linked worktree, unless that folder's git folder is kept elsewhere
  (`git clone --separate-git-dir`). Git rewrites no index there and starts no file-system monitor. `review_core.py` prints NOT CHECKED and exits 2 when a changed path or a `--plan`, `--roots` or `--tests`
  path is in a repository inside this one, also one typed through a link to this one. A run with nothing changed here
  and no `--plan` exits 2 in a workspace and names the repositories it did not read; when something differs here, a
  NOTE names them. A submodule, a clone or a link to a folder or to nothing in the changed list no longer stops it with
  a traceback; a link is read as the text git stores for it, so a new link to an unchanged test does not make a removed
  assertion read as moved. The plan comparison does not list a path in a repository
  inside this one as not changed.
- **Why:** git reports nothing about a repository in a git-ignored folder, so in a workspace of several repositories
  a change in a service the start did not record printed `Close weight: light`, and the review's checks reported
  0 changed files, exit 0. Measured with 30 clones of 800 files, one `check` takes 2 to 3 s in place of 0.1 s;
  with none it takes 0.01 s more.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_weight.py`,
  `plugins/core/skills/post-task-review/scripts/review_core.py`,
  `plugins/core/skills/post-task-review/references/effort-weights.md`; `tests/test_review_weight.py`,
  `tests/test_review_core.py`; `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`; the Core pack's
  `plugin.json` stamps
- **Affected workflows:** post-task review at a stop before a task's close, and its mechanical checks, in a repository or a workspace folder that holds others
- **Adopter action:** none; a script that gates on `review_core.py` at a workspace's root runs it in the changed services; if a stop names a broken leftover `.git`, remove that `.git`, and if it or a `start` names `core.bare` set over checked-out files, run `git config core.bare false` in that repository, or each stop stays full

### CONV-MODIFIED: The seeded `AGENTS.md` starts about 3,900 bytes smaller
- **What:**
  - The template's Pipeline Overview is a list of six lines, one per stage, in place of the drawing. Each skill the
    drawing showed keeps its stage, its place in the order and the path it writes under `tasks/`, `.specs/` or `.ai/`; the
    skill creation line now names `skill-reviewer` too, which that workflow runs and the drawing left out.
  - One section, "Reviews of requirements, test cases and a release", replaces the three sections on
    `requirements-review`, `test-case-review` and `release-readiness`. It gives each skill's trigger and output; how
    each one works stays in the skill.
  - `skill-reviewer` and `skill-creator` no longer call the Pipeline Overview a diagram.
- **Why:** Codex reads 32 KiB of project instructions by default, all `AGENTS.md` files from the root down together
  (its documentation, read on 2026-12-23), and cuts what comes after; the project's own rules stand last in the file.
  The 1.4.0 template took 29,376 of those 32,768 bytes. The drawing and its heading took 3,445, more than half of
  them spaces, and the three sections repeated what their skills say.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`,
  `plugins/skill-authoring/skills/skill-reviewer/SKILL.md`,
  `plugins/skill-authoring/skills/skill-reviewer/references/skill-taxonomy.md`,
  `plugins/skill-authoring/skills/skill-creator/SKILL.md`, `docs/upstream-sync.toml`, the two `plugin.json` stamps of
  Core and of Skill Authoring
- **Affected workflows:** what a project or workspace seeded from now on loads in every session; the placement step of
  `skill-reviewer`; the registration step of `skill-creator`
- **Adopter action:** none; an `AGENTS.md` seeded earlier stays as it is. To cut yours (do it before a Prior Art `--onboard` run, which reads lines the template no longer holds as your own) by about 3,900 bytes, copy the sections `### Pipeline Overview` (2,600) and `### Reviews of requirements, test cases and a release` (1,300) from `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` over your drawing and over your sections on the three reviews, if it has them; a project without Python can also delete `### Python rules (Python projects)` by hand (about 1,000 more).

### SKILL-MODIFIED: A Small task starts on a go-ahead, and two pull request skills say they work with GitHub only
- **What:**
  - `spec-driven-dev`'s Small path says what starts the work. A request to make the change is the go-ahead; a ticket link or
    a task file alone is not, and neither is the answer to a clarifying question. Without one the agent shows a plan of two or
    three lines and stops, and a run with nobody to ask ends with that plan. The repository and the branch are named before
    the first edit, and a branch is created or switched only when the user or a project rule asks for it or the user agreed.
    With a go-ahead and `main` checked out, the agent names `main` and edits there.
    A project rule that asks for more, such as the template's plan before a bug fix, still holds.
    `references/size-detection.md`, the `Small tasks` line of the seeded `AGENTS.md` and the README follow it.
  - `pr-review-concise` and `pr-comment-resolver` name GitHub in their descriptions and stop on a pull or merge request on
    another host, where a `gh` login does not help. A GitHub Enterprise host counts as GitHub: there they name the host on
    every `gh api` and `gh auth` call, because `gh api` goes to github.com when the user is signed in to both. When neither the
    name nor `gh` shows whether it is GitHub, they ask before they stop or suggest a login.
- **Why:** the Small path said "Proceed to implementation" with no word on permission, while Medium and Large wait for
  approval. Three agents given the old line and an answer to their own question said they would create a branch and edit
  files; three given an earlier, longer draft of the new line said they would show a plan and wait. With a request to make
  the change, all six would start. That is what six agents of one model said to one short prompt, not a run, and the shipped
  wording was not tried. `gh` suggests a login for every remote it does not know, whatever the host.
- **Files:** `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/spec-driven-dev/references/size-detection.md`,
  `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `plugins/orchestration/skills/pr-review-concise/SKILL.md`,
  `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `AGENTS.md`, `README.md`, `docs/upstream-sync.toml`; Core's
  and Orchestration's `plugin.json` stamps
- **Affected workflows:** spec-driven development of Small tasks, kit-setup's seeding of `AGENTS.md`, pull request review,
  comment resolution
- **Adopter action:** in an `AGENTS.md` seeded earlier, which a release never changes, replace `implement directly.` in the `Small tasks` line with `no spec; implement once the user has asked for the change. A ticket link alone, or the answer to a clarifying question, is not that request.` A project that wants a branch for each task says so in its `AGENTS.md`, below `### Project rules`, for example `Never edit on the main branch: make a branch for each task first, so that two tasks do not mix.`

### SKILL-MODIFIED: prior-art-review makes a score run home its close can measure, re-acquires a clone a stop left partly checked out, and says which mode ran an earlier form of a refused command
- **What:** `references/run-protocol.md`: score mode's step 2 makes the run home with no character but letters, digits, `-`, `/`, `\` and `:` in its path, ignores `.ai/usage/` and `.ai/tmp/` beside `.specs/`, and makes one empty commit there; "Resuming a stopped run" counts a repository source's clone as missing unless it is at the recorded pin and `git status --porcelain` exits 0 and prints nothing, or exactly the lines `CHECKPOINT.md` records for it, moves it aside and clones it again at the same path, once a resume, so every rendered brief's path still holds; every finished clone's status lines are now written into `CHECKPOINT.md`, because some sources (names that differ only in case, line endings against `.gitattributes`) print them on every whole clone, and a resume keeps such a clone; "When something goes wrong" gains a row for a printed command the host refused: the run stops, the line is never run in another form, and the engineer is told that the auto permission mode, with an `--allowedTools` list, ran an earlier form the don't-ask mode refused, and that the current form has run only in the pack's tests. practice-inventory's `references/source-kinds.md` says the same of a clone that outlived a stop, and prints the status command after the clone's others.
- **Why:** in a run home with no commit, post-task-review's `review_core.py` ran none of its 7 sections, and with `.ai/usage/` not ignored the close wrote no usage record; Core's session extractor found none of 10 dotted project folders on the machine measured, so a dotted run home hid the session from the close's lessons step. A stopped clone held the right pin and none of its files, which a pin check passes; five planted clones (files deleted, index removed, stopped before the checkout, one file missing, another commit) now read as missing and a whole one does not. A headless run in the don't-ask mode refused the guarded script lines whatever its allow rules held, and the run protocol's failure table had no row for it.
- **Files:** `plugins/prior-art/skills/prior-art-review/references/run-protocol.md` and its `SKILL.md`, `plugins/prior-art/skills/practice-inventory/references/source-kinds.md`
- **Affected workflows:** `prior-art-review`: the scoring coordinator's step 2 in score mode, `--resume` with a repository source (every run on one now records its clone's status lines), and any printed command the host refuses
- **Adopter action:** a score run home made before this change and not yet used takes the two new exclude lines and the empty commit before its blind run starts, and one whose path breaks the new rule (a `mktemp -d` folder's dot) is made again by step 2; otherwise none

### SKILL-MODIFIED: Prior Art reads a team's Codex command rules: census row 10, every local scope, each rule's words and decision by name only, counts only of the person's own
- **What:** the `.rules` files under `.codex/rules/` join census row 10 and the user-level paths; any other file there
  keeps the row and the reading it had. The names-only reader prints one `command rule` row per `prefix_rule()` call of
  a project or a harness: its command words, each a plain word or `-`, and its decision, never its justification or its
  examples. A word that looks like a key, or holds a credential word with a value (`deploy-token-a1b2c3`), prints `-`,
  behind a flag's dashes or after a dot too, and none holds a path or a URL, but a host name still passes, and so can a
  password that is short, lacks letters or digits, or is broken up by marks such as dots or dashes.
  Of the person's own rules (the user scope's, and in any scope
  a file that is the same file as one below `~/.codex/rules`, links followed) it prints one row per file that counts
  them and their decisions, never a word; where it cannot find the home folder (an empty `HOME` too) it stops, because
  it cannot tell which rules are the person's own. A file it cannot read (over 32 KiB, not UTF-8, not parseable) gets
  an unread row, and so do a statement that is no such call and a call with an argument the rules page does not name;
  the census counts a settings file Unread only when it has no other row, so the rules beside such a statement are
  judged. A backup or example copy
  of a rules file that a harness or the user folder holds is read too, and the parser's warnings are silenced. A
  harness that is a host's user-level folder is now refused in any letter case (`.Codex`). In the project scope a link
  in place of a configuration folder (`.codex/rules`, `.claude/skills`) is listed and skipped as a link; before, it was
  on no list. Onboarding lists each
  command rule as a local item, a hook, server or rule whose name another one has is now cited by its line and name, and
  the Codex rows of the host table name the folder, with the rules page as read on 2026-12-22.
- **Why:** the project scope lists only census rows 03 to 10, and none named the folder, so one onboarding evaluation
  saw a team's rules file only by comparing git's list of files with the acquisition's. A copy skips a `.rules` file
  as not text, so no rule was ever judged.
- **Files:** `plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py` and its test; `practice-inventory`'s
  `SKILL.md`, `references/host-surfaces.md`, `references/source-kinds.md` and `references/area-protocol.md`;
  `plugins/prior-art/skills/extension-plan/SKILL.md` and `references/plan-format.md`;
  `plugins/prior-art/skills/practice-fit/references/verdicts.md`; `prior-art-review`'s `references/briefs.md` and
  `references/run-protocol.md`; `plugins/prior-art/README.md`; `CHANGELOG.md`, `.ai/ai-changelog.md`; the Prior Art
  pack's `plugin.json` stamps
- **Affected workflows:** `prior-art-review` on a local folder or in onboarding; `practice-inventory`; `practice-fit`'s
  and `extension-plan`'s onboarding view
- **Adopter action:** none; a run on a team that keeps Codex command rules lists them, reads each project rule's words and decision into bindings.md, and only counts the rules in the user's own ~/.codex/rules/

### WORKFLOW-MODIFIED: Workspace mode sets up a team project that a whole team publishes, shares, joins and writes, in three layouts, monorepo included
- **What:**
  - **The team project.** The repository that holds the team map is now the *team project*: one repository the team shares for its kit files, specs and lessons. kit-setup gains a section and a reference page, `references/team-project.md`, that walk the agent through publishing it (a check of the first commit, a private remote, its visibility read back, one branch pushed), sharing it (write access for the members the lead names; the service repositories each member also needs are listed, never granted) and joining it (the clone, a release check, then each missing service cloned into its folder; in the specs layout, the workspace folder's `CLAUDE.md` written, with an import of the team's rules). Where the repository already has a remote, none is created: an empty one gets the default branch, and one that holds a branch gets the team files on a new branch, for a pull request. Each outward step runs only after the person's yes to a table that names the action, its target and the exact command. The kit's own code never pushes, clones or grants access, and no step asks for, reads, prints or stores a token. The `git` and kit commands were run against this release's code with a local bare repository standing in for the git host. On GitHub, creating a private repository for an organisation, reading it back and pushing to it were run on 2026-12-23. GitHub's commands for sharing, and the roles and web steps for GitLab, Azure DevOps and Bitbucket, were not run on those hosts, and each says "unverified" on its line, as does every Codex route.
  - **`team-project`, a new support-CLI command.** `status` compares the installed release with the team's, lists each service of the team map with its state (present under any form of the same address, present with another remote or none, not a repository, missing, refused, or no clone URL), and prints `git clone -- <url> <folder>` for each missing one whose values pass the checks. `preflight` refuses a first commit or push that would send a file under a service folder (a repository at any depth that is no tracked submodule) or a local-only folder (`.ai/tmp`, `.ai/handoffs`, `.ai/retrospectives`, `.ai/usage`), or a file or a commit message that holds a URL with credentials or an absolute home path, and names each team file git ignores (`left out:`). It judges the whole path before a folder named `home` or `Users`: an absolute one is refused at any depth, on any host and in a URL of any scheme but http and https; a relative path or a web address is not, except in binary content. It finds no secret but a password in a URL and a user name in an http or https URL. A first push to `origin` must send exactly one branch. Where `origin` already holds commits, as in a monorepo, it reads the changed and untracked files and, of the commits, only those the checked-out branch would send; other local branches do not count, and a detached `HEAD` is refused. In the specs layout `status` also says whether the workspace folder's `CLAUDE.md` holds the current team block and imports the specs repository's `AGENTS.md`, and `parent-claude --write` writes both. An import counts only where Claude Code was measured to load it, and a specs folder whose name no import can hold is named with the fix, to rename it. Values a team member committed (a clone URL, a folder name, the release) are checked before any command uses them.
  - **The team map and the team block.** `service-index` adds a Clone URL column, last, read from each service's `.git/config` with no git run and cleaned of user information, and writes a kit-marked `team-block` into the `CLAUDE.md` of the folder that holds the services: the pointer, the lookup, when a row needs an update, that a service with no `.ai/` never gets one, a `Team kit:` line and the team's `.ai/team-rules.md`, at most 40 lines and 4,000 bytes. A session started inside a service loads that file but not what it imports, so the block is written inline. A `CLAUDE.md` it creates also imports the team project's `AGENTS.md`. A rules file that is a link or holds a merge conflict stops the write. It names a repository one folder too deep (`not indexed: nested`).
  - **One release for the team.** `.ai/team-kit.toml` records the team's release and packs; `scaffold --team-pack` seeds it at team setup. Every `service-index` run and `team-project status` report a member whose kit differs, with the host's commands to move.
  - **Several writers.** A service whose clone differs from the last write's is held, its values kept and the ones accepting would change listed, until `service-index --write --accept <service>`. A row whose service is not cloned here keeps its recorded values. A repository with no row gets one only with `--add <name>`. A merge conflict in the map stops the lookup, the write and `spec-check` with exit 2 and prints the recovery. Each dry run prints `no change` or `changes` per file.
  - **Monorepos.** The service folders of one repository come from a committed `.ai/service-folders.txt`, else, when no repository such as a submodule sits directly inside it, from its workspace declarations (npm, Yarn, Bun, pnpm, Lerna, uv, Cargo, `go.work`), each a row named by its path. With such a repository inside and no committed list, `status` and `preflight` print a `not read:` line that names the file to commit. Each folder can get its own `AGENTS.md` and `CLAUDE.md` through the installed plugin, with no `.ai/` (`scaffold --no-ai-folder`), so the repository keeps one learnings store. `lint instructions` counts such a folder's `AGENTS.md` together with those above it, as Codex reads them, and `brief-check` and the brief template take a service named by its path.
  - **The kit project of a service.** A session in a service that the team map lists, or in a linked worktree of one, with no `.ai/` of its own, writes its lessons, usage records and extractor output to the team project: `learnings-file`, `lint learnings`, the usage commands, `close_state.py`, `extract_sessions.py` and the hooks that read `.ai/` follow one rule, with standalone copies held equal by a test. A linked worktree of a bare repository, of a submodule or of a repository whose git folder lies elsewhere keeps its own usage records and, from its first record on, its lessons. A hook reads its `.ai/` files in the nearest folder that has one, so a switch file in a parent folder also governs a repository below it with no `.ai/`. The sessions of a repository that no team map lists stay in its own usage ledger, those of a linked worktree with no `.ai/`, below a folder that has one, in the ledger of its main folder, so a personal repository in a team folder still shares nothing; without an `.ai/` of its own, its lessons go to the nearest `.ai/` above it. `close_state.py` also takes `--repo <dir> --paths <path> ...` groups for a close over several repositories.
  - **What a team has already written counts as its map.** When a change reaches two or more repositories and there is no kit team map, spec-driven-dev stopped before the design even when a loaded `AGENTS.md` or `CLAUDE.md` described the services. It now works from that description, names the file and lines, and offers once to keep it as the kit's map; it stops only when nothing describes the services. plan-critic then reports `spec-check` as not run instead of as an open finding. Workspace mode proposes the owners and consumed interfaces that such a file gives, with file and line, instead of asking for them.
  - **A changed service reaches the map.** No write runs by itself, and nothing told a session to update a row. The team block now asks each session to say when a task has made a service's row out of date and to offer the update, the post-task review checks it, and workspace mode has the steps: compare, show old and new values, write on a yes with `--accept`, or name the row for whoever merges.
  - **The close line sees a service's work.** `close_state.py` run in a team project said `Safe to close: yes` for a task path inside a service, a submodule or a worktree in an ignored folder with uncommitted work, because the outer repository's git lists nothing there. Such a path is now measured in the repository that holds it, in both forms of the command, with that repository's own push state. A folder given as a task path, such as `.`, counts for each repository directly inside it, and a note names any other as not measured. A task folder that cannot be listed, named or matched by a pattern, and a repository that is gone never read as a yes; a folder inside a given one that cannot be listed is counted in a note. A pattern, or a path through a link, that can reach another repository is refused with the reason, so name the files or folders themselves.
  - **Specs of a team project.** spec-driven-dev's multi-service trigger also fires on a `## Team map` block from a `CLAUDE.md`, the team block. With no `Shipped specs:` line, a team project's spec lives in the tracked location and is committed there once all its documents are approved, or with the implementing code in the monorepo layout, except a multi-service spec that parallel workers build from, which is committed on the working branch before its briefs are cut; a line the team records says what each label changes.
  - **Docs.** A new guide, [Working as a team](docs/working-as-a-team.md). The adoption guide and the FAQ drop the "untested" label on monorepos and state what each host loads, measured on Claude Code. They also state that hand-offs stay local and that the kit takes no outward action. The not-verified list now names the Codex route, sharing on GitHub, publishing and sharing on the other git hosts, and Windows.
- **Why:** no shipped file covered publishing a team project or joining one, so every team stopped at "one person set it up". A Claude Code session started in a service got no team rules: they arrived through an import that loads there only when the member allows it. Members who wrote the map from different checkouts set each other's values back, and one who had not cloned a service erased what the kit recorded for it. Lessons written in a service landed in that service, where the team's tools never saw them. Nothing kept members on one release. A monorepo got no team map at all.
- **Files:** `plugins/core/src/lemmi_ai_kit/` (`team_project.py` new; `brief_check.py`, `checks.py`, `cli.py`, `service_index.py`, `spec_tables.py`, `workspace.py`, `provenance.py`, `spec_check.py`, `scaffold.py`, `usage_commands.py`, `usage_report.py`, `usage_share.py`, `usage_sweep.py`, `usage_team.py`, `assets/manifest.toml`, `assets/ai/learnings/README.md`, `assets/templates/AGENTS.md`), `plugins/core/hooks/` (the six hooks that read `CLAUDE_PROJECT_DIR`), `plugins/core/README.md`, `plugins/core/skills/` (kit-setup's `SKILL.md`, `references/team-project.md` new, `references/workspace-mode.md` and `references/packs-and-hosts.md`; spec-driven-dev's `SKILL.md`, `references/multi-service.md` and `references/spec-folder.md`; plan-critic's `SKILL.md`; post-task-review's `SKILL.md`, `references/review-checklist.md` and `scripts/close_state.py`; session-retrospective's `SKILL.md`, `references/extractor-output-schema.md`, `references/kit-usage.md` and its scripts; learning-consolidator's `SKILL.md` and `references/consolidation-actions.md`; task-learnings' `SKILL.md`), `plugins/orchestration/skills/orchestrate/references/` (`brief-template.md`, `multi-service-streams.md`), `tests/` (new: `test_team_project.py`, `test_team_project_page.py`, `test_kit_project.py`, `test_team_map_writers.py`, two fixtures; the tests of each module above; and the tests that read every shipped page or script), `README.md`, `SECURITY.md`, `docs/` (`working-as-a-team.md` new, `adoption-guide.md`, `faq.md`, `working-on-the-kit.md`, `sharing-usage-with-a-team.md`, `upstream-sync.toml`), the `plugin.json` stamps of Core and Orchestration
- **Affected workflows:** `kit-setup` (workspace mode, and the new publish, share and join steps), `spec-driven-dev` (its multi-service trigger also reads the team block in `CLAUDE.md`, where a team project's spec lives and when it is committed, and the team's own description standing in for a missing map), `plan-critic` (`spec-check` for a team that keeps no kit team map), `post-task-review` (the close line over several repositories, and the map row of a changed service), `task-learnings` and `session-retrospective` (where a service session's lessons and extractor output land), `learning-consolidator` (where it reads lessons and writes its gate record), `orchestrate` (how a brief's paths start)
- **Adopter action:** wait for a kit release later than 1.4.0 before you set up a team project, because the published 1.4.0 has none of these steps and reads as the same release; then, for a team already in workspace mode: have every member move to it first, then run kit-setup's workspace mode again, let it write `.ai/team-kit.toml` and commit it, and expect a service whose clone differs from the last write's to be held until `--accept <service>` applies its values; where a parent folder's hook switch should not reach a repository with no `.ai/`, give that repository its own switch file with `"enabled": false`, which gives it an `.ai/`: its lessons and usage records then stay in it, and no other switch of the parent folder reaches it

### INFRA-MODIFIED: `audit-skills` names a project skill that shares its name with a kit skill
- **What:** on a project's skills folder, `audit-skills` adds one NOTE that lists each project skill whose folder
  name a kit pack's skill also has, each with the kit skill's full name (for example
  `lemmi-ai-kit-core:post-task-review`), a copy whose frontmatter does not parse included. It says when an old copy
  may be deleted: where that pack is enabled for everyone who works in the project and no edit of the team's is in the
  copy, because elsewhere it is the only copy, and that `claude plugin list` shows only the set-up of the person who
  runs it. `kit-setup`, which told the user to delete every such copy, now gives the same condition and the full name
  of the pack that ships the skill. When the kit's skill catalog cannot be read, the NOTE says this check
  did not run. The kit's own pack folders are not checked. A NOTE does not fail `--fail-on major`. `skill-reviewer` no
  longer says that a plugin skill's name cannot conflict.
- **Why:** where the kit pack that ships it is enabled, Claude Code loads both copies and the bare `/name` reaches
  the project's copy, so a copy of a kit skill left in `.claude/skills/` keeps answering and never receives the kit's
  updates, and the audit said nothing: a planted project holding a copy of one kit skill and a skill under another kit
  skill's name got no finding before this change.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `cli.py` (the help of `--skills-dir`);
  `plugins/core/skills/kit-setup/SKILL.md`; `plugins/skill-authoring/skills/skill-reviewer/SKILL.md`;
  `docs/upstream-sync.toml`; `tests/test_checks.py`; the Core and Skill Authoring packs' four `plugin.json` stamps.
- **Affected workflows:** `audit-skills`, `skill-reviewer`, which runs it on a project, and `kit-setup`.
- **Adopter action:** none; if the NOTE names an old copy of a kit skill whose pack is enabled for everyone who works in the project, and no edit of yours is in it, delete the copy; the kit's skill answers under the full name the NOTE gives

### SKILL-MODIFIED: rescan-compare's scorer names a judging-sheet item that came back with no judgments row, and states three more known limits
- **What:** when the key gives a new-only finding an item and `score_rescan.py` read no judgments row for that item, the scorer prints one more line after the two-run bound, `key items with no judgments row read: J2 (N5)`. It is no problem and moves no figure and no exit code, so `SKILL.md`'s exit table says, for exit 0, to deal with that line before `score.md` is written. An item whose row was read with a faulty verdict, the control's item and a finding left off the sheet are not named. `references/scoring.md`, section 7, and the scorer's docstrings now also state three rare shapes the scorer misreads without a word: a two-column table with no `|` at its line ends, in a block quote or deep in a list item; a draft read as data, inside an HTML block other than a comment or in a fence with no blank line between it and a line above that is only a tag; and a fence or a comment opened four or more columns in or on a list item's marker line, or a comment after text on its line, where a reason line counts. Section 6 points to them where it said that none in a comment counts.
- **Why:** a judgments row that was missing, or that stood in a shape the scorer does not read, only lowered the judged count: the run exited 0 with `problems: 0`, and precision stood on the findings that were left, which read the same as a finding nobody asked the judge about.
- **Files:** `plugins/prior-art/skills/rescan-compare/scripts/score_rescan.py`, `plugins/prior-art/skills/rescan-compare/scripts/test_score_rescan.py`, `plugins/prior-art/skills/rescan-compare/references/scoring.md`, `plugins/prior-art/skills/rescan-compare/SKILL.md`, the Prior Art pack's two `plugin.json`s
- **Affected workflows:** `rescan-compare` in score mode, and `prior-art-review --score`
- **Adopter action:** none

### SKILL-MODIFIED: rescan-compare reports recall over the items a blind run could reach, beside the headline
- **What:** before a blind run, the person who scores it lists in `score-scope.md` every input the earlier analysis read, and in an optional `inputs.md` (`| Ref | Input |`) the confirmed items that rest only on inputs the run will not get; `prior-art-review`'s steps before a scored run now name both. `score_rescan.py` finds the file beside the reference list and prints one more line under the headline, `recall over reachable yes: m of n (left out: ...)`; the headline and every other figure stay as they were, and with no such file the output does not change. A listed item the run found anyway is named on that line and counted in the headline only. An unknown item, one listed twice or not marked `yes`, an empty input, a second table with the same header or a table with no row is a problem with its line (exit 1); a file that is there and cannot be read, or that lists every confirmed item, is exit 2. The list counts only when its last change is earlier than the run's start; otherwise it stays out, and `score.md`, whose format gains a place for both, says why. The pack README's measured figure now names the scorer's line.
- **Why:** an earlier analysis can rest on issue threads, hosted pages or other projects that a blind run is not given. Such an item counts as a miss no change to the pack can recover, and the figure without them was worked out by hand after the result, when any miss can be explained away.
- **Files:** `plugins/prior-art/skills/rescan-compare/scripts/score_rescan.py`, `plugins/prior-art/skills/rescan-compare/scripts/test_score_rescan.py`, `plugins/prior-art/skills/rescan-compare/references/scoring.md`, `plugins/prior-art/skills/rescan-compare/SKILL.md`, `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`, `plugins/prior-art/README.md`
- **Affected workflows:** `rescan-compare` in score mode, and `prior-art-review --score`
- **Adopter action:** none

### SKILL-MODIFIED: a rescan of a local folder compares file digests with the earlier run's, which each run now keeps in its folder
- **What:** practice-inventory's snapshot-pin commands write the list of each copied file's SHA-256 digest to `harness-files.sha256` in the run folder, no longer to the temporary folder the close deletes; the pin's value for the same files does not change. The run protocol and the pack README list the file among a run's files. rescan-compare's delta compares the new run's list with the earlier run's, once the earlier list's own digest matches the old pin. A resumed run whose folder still gives the same pin leaves the list as it is; when it gives another pin, the run first makes a copy that was still there again, since the system's clean-up may have taken files from it, and only when a fresh copy gives another pin too does it delete the list and say so, and a later rescan judges every row again. A target pinned by snapshot keeps no list, so it never replaces the source's; when such a target's pin moved, as an installed kit's does after an update, every earlier row that cites one of its files is judged again.
- **Why:** the list was computed in every run on a local folder and then deleted, so a rescan would have judged every earlier row again and could not have told which files were added. No rescan of a local folder has been run yet, with the list or without it.
- **Files:** `plugins/prior-art/skills/practice-inventory/references/source-kinds.md`, `plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py`, `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`, `plugins/prior-art/skills/rescan-compare/references/delta.md`, `plugins/prior-art/README.md`
- **Affected workflows:** `prior-art-review` on a local folder or with `--onboard`, and a later `--rescan` of such a run; `practice-inventory` and `rescan-compare` run alone
- **Adopter action:** none; a rescan of a run made before this change still judges every row again and finds no added files, because that run kept no list

### SKILL-MODIFIED: prior-art-review sizes the claim checker's share by the claim, gives quick depth about 0.7M, and says the coordinating session reads on top of the estimates
- **What:** `references/run-protocol.md`, "The budget": the claim checker's share is about 2.5k tokens a claim, about 0.11M at the claims list's cap and, at quick depth and in a delta from an old run folder, the row count (the pilot's, or that of `selected.md`) times 2.5k, at least 0.11M, in place of a flat 0.1M; the usage check says the estimates count sub-agents only and the coordinating session reads on top of them, which neither the estimates nor the check include. The "Depth and agents" table and the pack README give quick depth about 0.7M in place of 0.6M, and the README's notes on the coordinator's reading and the checker's share follow the measurements.
- **Why:** five measured claim checks took 2.1k to 2.8k tokens a claim, four of them above the flat 0.1M, and the one quick run's checker took 0.2M, while that run's sub-agents came to 0.72M against quick's 0.6M; in two runs the coordinating session's own cache-read tokens were 0.5 and 1.0 times the sub-agents'.
- **Files:** `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`, `plugins/prior-art/skills/prior-art-review/SKILL.md`, `plugins/prior-art/README.md`
- **Affected workflows:** `prior-art-review`: the token estimate shown before a run and before each phase's usage check
- **Adopter action:** none

### SKILL-MODIFIED: a rescan's score names the missed items whose gap a new finding names with another remedy
- **What:** in score mode the matcher writes, after its reason lines in `rescan/mapping.md`, one line for each item marked `yes` that no new finding covers but whose gap a new finding names with another change (`Same gap as <Ref>, another remedy in <New>: <why>`), or `Same gap: none`. `score.md` gives their count, printed by one `grep -c` line, beside recall and never added to it. `references/scoring.md` sections 5 and 8 and the matcher's brief say so, and section 8 says what to do with a missed item that has such a line and with one that has none. The scorer, its figures and its exit codes do not change.
- **Why:** a score listed as missed both an item whose gap no new finding names and one whose gap a finding answers with another change, and only a second reading by hand told them apart: in two blind rescans of one source, that reading found such items each time.
- **Files:** `plugins/prior-art/skills/rescan-compare/references/scoring.md`, `plugins/prior-art/skills/prior-art-review/references/briefs.md`
- **Affected workflows:** `rescan-compare` in score mode, and the scoring that follows `prior-art-review --score`
- **Adopter action:** none

### SKILL-MODIFIED: prior-art-review asks for the command beside a count in an onboarding run's scope file
- **What:** `references/run-protocol.md`: the `## Copied and left out` section of an onboarding run's `scope.md` writes each count of skills or files with the command that printed it, one that counts those items in that surface (for skills, their `SKILL.md` files).
- **Why:** in the plugin's one onboarding evaluation run, that section gave a skills folder 13 skills where the snapshot held 11; the 13 had been printed for something else, so the rule against counts typed from memory did not catch it, and no checker reads the scope file.
- **Files:** `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`
- **Affected workflows:** `prior-art-review --onboard`: phase 1's scope file
- **Adopter action:** none

### SKILL-MODIFIED: The Prior Art pack's tests fail when a printed line that runs one of its scripts drops a part of its wrapper
- **What:** one test in practice-inventory's `test_source_kinds_commands.py` reads every Markdown and Python file of the Prior Art pack and holds each line that runs one of the pack's scripts with the kit's launcher, however the script's path is spelled, to the wrapper the pack's README promises ("The scripts run guarded and isolated"): `cd` into `"${CLAUDE_SKILL_DIR}/"` (its slash kept) or a sibling skill's folder, `grep -q '^name: <skill>$' SKILL.md` with that folder's skill, `env -i PATH="$PATH" HOME="$HOME"` right before the launcher, and `-I -S` right after its `-B -E` (one `-X` option may follow). A script's usage text is read as well; a program given with `-c` or `-m` (written apart, with no option value before it), or a sentence that names only the launcher, in backticks, is not judged. It reads line by line, so a run split before its script's path can go unjudged. The test file's docstring says so. No script, reference or `SKILL.md` changed.
- **Why:** the kit's printed-commands test holds these lines to the launcher, its first flags and a quoted path, and only the four acquisition lines of `source-kinds.md` were held to the rest (by `test_acquire_local.py`), so an edit that took the `cd`, the name check, `env -i` or `-I -S` out of any other line, or rewrote it in the absolute form Core's lines use, passed the kit's tests. Each such edit now fails the new test, which passes on every line the pack prints.
- **Files:** `plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py`, the Prior Art pack's two `plugin.json`s
- **Affected workflows:** none at run time; the Prior Art pack's tests, which the kit's CI runs, gain one test
- **Adopter action:** none

### SKILL-MODIFIED: plan-critic checks a document that cites two trees once per tree, and the catalogue checker counts plan citations of a path both trees hold
- **What:** plan-critic's Line Citation Check (Step 2.9) says what to do with a document that cites two trees, such as a plan comparing a source with this project: run the check once per tree's root, the document and the `--tasks` file given by absolute path, each run with its own `--at` and its own `--tasks` file, and judge each citation, with its reading task, only in the run of the tree it means, so a citation that resolves only in the other tree is a finding, and so is a citation of a path both trees hold whose tree the document does not say. The skill's "Reading cite-check" reference points to the step. In the Prior Art pack, `check_catalogue.py --plan`, given two different roots, prints `plan citations of a path both trees hold: <n>; which tree each means is not checked`, counting the resolved citations of a path both trees hold; the line changes no exit code. The checker's docstring and `catalogue-format.md` state the line.
- **Why:** `cite-check` takes one root, so a citation of a file only the other tree holds was a false Major: all five evaluation runs of the Prior Art pack met it, four worked around it by hand and one recorded 85 errors, 40 of them the other tree's citations. And a citation of a path both trees hold, `AGENTS.md` above all, passes when either tree has the line; three of the five evaluation plans cited `AGENTS.md`, which both their trees hold, 28, 25 and 16 times, the other two cited no shared path, and nothing showed it.
- **Files:** `plugins/core/skills/plan-critic/SKILL.md`, `plugins/core/skills/plan-critic/references/review-dimensions.md`, `plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py`, `plugins/prior-art/skills/practice-fit/scripts/test_check_catalogue.py`, `plugins/prior-art/skills/practice-fit/references/catalogue-format.md`, `docs/upstream-sync.toml`, the Core and Prior Art packs' four `plugin.json`s
- **Affected workflows:** every plan-critic run over a document that cites lines of two trees; the `prior-art-review` workflow's plan check
- **Adopter action:** none

### SKILL-MODIFIED: rescan-compare's release window credits a row to the oldest of its releases that holds a commit it cites, and records its window check and ties in one line
- **What:** in a release window, `delta.md`'s Releases table now credits a row to the oldest window release that holds a commit the row cites (`git tag --contains`; oldest by descent, so a commit dated before its parent does not move a credit), never to a release only because it changed a file the row cites; a commit the old pin's release holds credits nothing, and rows with no credited commit are listed as not credited, under the table and in the plan's blocks. The area readers are now told to cite, in each row, the window commit that added or changed its mechanism. A removed mechanism's lesson is credited the same way. `scope.md` records the window check in one line, `ties: none` included, whether it passed or failed. From an old run folder, a new row for a mechanism the old run missed says so in its Why cell, or says that the old content was not kept.
- **Why:** a maintenance release cut from an older one and merged after a later release made the newest release credited with an older release's files, and file-level credit put most rows of one evaluation run under one release; a passing check left no trace, so "checked, none" read like "not checked".
- **Files:** `plugins/prior-art/skills/rescan-compare/references/delta.md`, `plugins/prior-art/skills/rescan-compare/scripts/test_release_window.py`, `plugins/prior-art/skills/prior-art-review/references/briefs.md` and `run-protocol.md`, `plugins/prior-art/skills/practice-inventory/references/area-protocol.md`, `plugins/prior-art/skills/extension-plan/SKILL.md` and its `references/plan-format.md`, `plugins/prior-art/README.md`
- **Affected workflows:** `rescan-compare` (delta mode, release-window form), `prior-art-review --releases` (its area readers follow `practice-inventory`), `extension-plan`'s release names per block
- **Adopter action:** none

### INFRA-MODIFIED: The support program refuses an option given twice, and `scaffold` refuses a target in a `.ai` folder
- **What:**
  - Every option of the support program that takes one value is refused when it is given twice, with exit 2 and argparse's usage and error lines naming the option, before the command runs. Options meant to repeat (`--stand-in`, `--flows`, `--clone`) and flags take repeats as before, and an option with a default given once, such as `audit-skills --fail-on`, is taken as before.
  - `scaffold` refuses a target that is a `.ai` folder or lies inside one, in any letter case, with exit 2 and an `error:` line, in every mode (`--dry-run` and `--print-skills-index` included), before it writes anything. A `.ai` that is a link to a folder of another name is refused too, by the path as typed, or by the shell's `PWD` when the run starts inside the link.
- **Why:** argparse keeps the last value of a repeated option and drops the first without a word, so `lint --project A --project B` checked B and reported on it as if that were the project asked for; the release-readiness and test-case-review checkers already refused a repeated option for this reason, and the program did not. A `scaffold` run from inside `.ai/` would have written `AGENTS.md`, `CLAUDE.md` and a second `.ai/` inside the first. A search of the kit's tracked files found no command in its docs, skills or tests that repeats such an option or scaffolds into `.ai/`.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_cli.py`, `docs/authoring-a-pack.md`, `docs/sharing-usage-with-a-team.md`, Core's two `plugin.json` stamps
- **Affected workflows:** every command of the support program, and `kit-setup`, which runs `scaffold`
- **Adopter action:** none, unless a script of yours gives an option that takes one value twice, or scaffolds into a `.ai` folder: keep the last of the two values, the one that was used, and scaffold the project root

### SKILL-MODIFIED: orchestrate's limit-recovery reference admits local lanes by memory as well as by tokens
- **What:** `references/limit-recovery.md` gains "Admit local lanes by memory as well as by tokens", after "Size the wave in tokens": read free memory before a heavy local lane (the full suite, a type check, a container stack, a large git operation; a lane and the stack it needs count as one); light read-only lanes start together; above the project's memory stop line a heavy lane may start, below its memory idle line only alone on the machine; at or below the stop line none starts, and the coordinator stops one that it or a sub-agent of its own started, a running test suite first, else the newest heavy lane other than a git operation that writes a working tree (a checkout, a merge, a rebase), which it lets finish; two gate runs never run together, and a gate run goes between waves of workers, as parallel-session-safety's `references/suite-verdicts.md` already says, and that file now points back; so each brief of a wave names the targeted tests its worker runs and leaves the full suite and the type check out, and `orchestrate/SKILL.md` § 1b, which let every writing sub-agent run the gates in its own worktree, now says the same; until a project sets its lines, or where its host has no command, one heavy lane runs at a time. The project writes a command that prints free memory, and both lines in the command's unit, in its `AGENTS.md`. On macOS the section names `memory_pressure -Q`, says that `-Q` is not in the man page and only read as observed while `-l` and `-p` apply memory pressure, and warns that `vm_stat`'s free pages leave out reclaimable memory. The file's first sentence and the pointer to it in `orchestrate/SKILL.md` § 1b now name heavy local lanes.
- **Why:** the kit sized waves in tokens only, while local lanes cost memory: the kit's own work notes record a full gate run that failed out of memory, two tests that failed when git ran out of memory, and two runs that held their gates back at about 3 to 4 GB free.
- **Files:** `plugins/orchestration/skills/orchestrate/references/limit-recovery.md`, `plugins/orchestration/skills/orchestrate/SKILL.md`, `plugins/orchestration/skills/parallel-session-safety/references/suite-verdicts.md`; `docs/upstream-sync.toml`; the Orchestration pack's two `plugin.json`s; `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** running waves and local gate runs with `orchestrate`; reading a suite verdict with `parallel-session-safety`; every reader the Core `AGENTS.md` template sends to this reference
- **Adopter action:** none; to use it, write a command that prints your host's free memory, and your memory idle and stop lines, in your `AGENTS.md`

### SKILL-MODIFIED: rescan-compare's score mode keeps the target's history and remote from blind readers, checks the old target pin, and copies each claim line from its finding
- **What:** `references/scoring.md` only. Section 2, rule 4: neither the blind run nor the judge clones, fetches or opens a checkout of the target or reads its remote (pull requests, issues, releases, web pages); they read its export. Section 1: the old analysis's start comes from a record of its own work that an edit cannot move, never a file's birth time or the date of something it cites; the old target pin is the commit or tag the old analysis records, or, given only a date, a branch or a version, the main branch's commit at that start; an item the pin already holds, found by a search of the pin for the item's own words or by a read of the text files changed since the start, leaves the reference list and is named with its reason, and a hit of the contamination patterns in the export makes recall an upper figure. Section 3: the patterns keep the left-out items' ids, and each transcript is searched for a read of the target's checkouts and of its remote, each search fired first at planted lines. Section 6: each judging-sheet claim line is copied from the finding in two halves, what the source does and the change the finding proposes, and read against it before the sheet goes out; the judge's transcript is searched the same way before scoring, for the run's slug, the run folder and the key too. The `score.md` format names each left-out item's reason, how the pin was chosen, and what each search of the blind run's and the judge's transcripts printed.
- **Why:** in a scored rescan a claim line written from memory misstated the source's mechanism and only the judge caught it, so the judge tested a claim the run never made; and a target read with its history or its remote pages, or at a later pin than the one the old analysis read, can show a blind reader what was built from that analysis, so recall would measure reading rather than finding.
- **Files:** `plugins/prior-art/skills/rescan-compare/references/scoring.md`
- **Affected workflows:** `rescan-compare` in score mode, and the scoring coordinator's preparation in `prior-art-review --score`
- **Adopter action:** none

### SKILL-MODIFIED: `metric-validity-check` gains rules for a model judge's score and for an instrument that changes
- **What:**
  - The skill's scope line and its "What this is not" row on rubric-judge audits now say that whether a model
    judge's score tracks an outcome is in scope; running a rubric audit over a corpus is still a different
    instrument. Phase C now opens with the step a judge's score needs first and sends three other cases to the measurement traps, Phase E's template has a line for the
    share dropped, and the Related line points at the measurement traps.
  - `references/join-diagnostics.md` gains three measurement traps: before a model judge's score is
    tested, every quote its findings cite is searched for in the source (verbatim, whitespace folded), a finding with
    an absent quote or none is dropped, and each judge's share dropped is reported overall and per arm; a quote that
    differs only in its typography or language is counted apart, and a judge that never quotes is named as not
    checkable while its score is still tested; a detector of several patterns reports each pattern's count in the
    target group and in the control group, each as `k of n`, not only the total, and says so when there is no control group; and a withdrawn or replaced
    verdict is marked `RETRACTED` or `SUPERSEDED` with its date and reason, never deleted. The trap on a moved base
    adds that an instrument which changes is run old and new on one corpus, with both numbers in one bridge entry
    in the series' own record. The section's heading drops its count.
- **Why:** from the initiative's analysis. This skill's text said nothing of a bridge entry, a mark for a
  withdrawn verdict, a per-pattern control count or a judge's share of findings dropped, and its scope line turned
  away a judge's score, which is a metric like any other.
- **Files:** `plugins/core/skills/metric-validity-check/SKILL.md`,
  `plugins/core/skills/metric-validity-check/references/join-diagnostics.md`, `docs/upstream-sync.toml`, the two
  `plugin.json` stamps of Core
- **Affected workflows:** `metric-validity-check`
- **Adopter action:** none; the rules reach you with the next plugin update

### INFRA-MODIFIED: The adoption guide says how a pointer script tells its own files from a skill someone else wrote
- **What:** in `docs/adoption-guide.md`, section 8, "Pointer files", the second rule now says how: the script marks each
  pointer it writes, on the first line with text after the frontmatter, and changes no file without its mark. A mark
  counts only in the folder it names, so a skill that someone began from a copied pointer is theirs, and the script
  deletes only the pointers of skills that are gone. An unmarked `.agents/skills/<name>/SKILL.md` whose folder name is
  also in `.claude/skills/<name>/` is left alone while the script writes and deletes the others, then it exits
  non-zero, so CI fails until a person deletes an old unmarked pointer or renames or removes one of the two skills.
  With whole copies for each host, the mark in a copy's `SKILL.md` marks its whole folder as the script's, stale files
  in it included. The rule said before that the script needs a list of the files it wrote, and gave neither the list's
  form nor the case of a name used twice.
- **Why:** a pointer script with no record of its own files either leaves stale pointers or overwrites a skill
  someone wrote by hand; the guide named the need but not the means. A mark in each file goes wherever the file goes,
  where a separate list can fall out of step with the folder.
- **Files:** `docs/adoption-guide.md`, `CHANGELOG.md`
- **Affected workflows:** no skill or pack; an adopter who ships their project's own skills to Codex through pointer files
- **Adopter action:** none; a project that already runs a pointer script marks the pointers it wrote once, on the first run (or deletes them and runs the script), before it has the script skip unmarked files

### SKILL-MODIFIED: test-conventions says how to prove a test can fail when it cannot be red first, and to reproduce a production-only failure on production's versions
- **What:**
  - `SKILL.md`, "When a test fails", gains item 7: a test that passes here while production fails is reproduced on production's Python, locked libraries and service images before the bug is called not reproducible, and the bug's test runs on those versions too.
  - `SKILL.md`, "Tests that pass for the wrong reason", gains a paragraph: a test of behaviour that existed before the change is proven by breaking only the behaviour it names, seeing the test fail on its assertion, undoing the break by hand and seeing the file's `git diff HEAD` and `git diff --cached` read as saved before the break; it points at the reference's new section for a known defect the change does not fix.
  - `references/vacuous-coverage.md` gains a paragraph under its filter section (a test that scans a collection trusts its empty answer only after it finds a planted bad member and asserts that the real scan read something, with python-conventions' route walk as the example of the plant) and the section "Proving a test can fail": `xfail(strict=True, raises=..., reason=...)` with the reason citing the defect, one assertion per marked test, `pytest.fail` in place of `assert` in the fixtures it uses, `xfail_strict` (the name pytest 8 and 9 both take), and where the Core pack, when installed, keeps planned mutants.
- **Why:** the skill asked for every test to be seen red first and said nothing for a test of behaviour that existed before the change, which cannot be, or for a known defect kept as a test, and nothing named a behaviour that exists only on production's older versions. On pytest 9.1.1, a plain `xfail` whose defect was fixed reported XPASS and the run passed, a strict mark with no `raises` counted an unrelated error and a fixture's setup error as the expected failure, and `raises=AssertionError` counted an unrelated failed assertion, a fixture's own at setup or teardown among them, as the defect.
- **Files:** `plugins/python/skills/test-conventions/SKILL.md`, `plugins/python/skills/test-conventions/references/vacuous-coverage.md`, `docs/upstream-sync.toml`, the Python pack's two `plugin.json`s
- **Affected workflows:** Python tests written, debugged or reviewed with the Python pack (`test-conventions`, auto-loaded)
- **Adopter action:** none

### SKILL-MODIFIED: session-retrospective finds the session folder of a project whose path holds a dot
- **What:** the session extractor (`scripts/extract_sessions.py`) and the memory-routing join (`scripts/memory_routing_join.py`) look for a project's session folder under two names in turn: the project's path with every `/`, `\` and `:` replaced by `-`, as before, then that name with every `.` replaced by `-` as well, as Claude Code was measured to name a path that holds a dot. A folder found only by the second name is used only when one of its sessions records the project's directory as the one it started in; otherwise the extractor refuses as before, with the reason (the `usage sweep` then skips the folder), and the join prints NOT CHECKED with the reason. A folder found by the first name is taken unchecked, as before, and when two directories share one folder because both ran, all its sessions are read. When neither folder exists, the extractor's refusal names both. The skill's note on the session dir says the dot is replaced and that other characters are unmeasured.
- **Why:** both scripts kept the dot, so a project whose path holds one (a folder named like `example.project`) was never found: the extractor refused and asked for the session dir, the `usage sweep` read that refusal as a project with no session store and skipped it under that wrong cause, and the memory-routing join printed NOT CHECKED. Measured on one machine: every session folder whose project path holds a dot has `-` in its place, and the name with the dot kept names none of them. The name alone also fits a path with a `-` or a `/` in the dot's place, so without the check on the recorded directory a dotted directory Claude Code never ran in, a dotted twin of the home directory among them, would read another directory's sessions, and the unattended `usage sweep` would record them in its ledger. What Claude Code does with an underscore, a space or a non-ASCII letter was not measured; the scripts keep those as before.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`, `scripts/memory_routing_join.py`, `scripts/test_memory_routing_join.py` and `SKILL.md`; `docs/upstream-sync.toml`; `.ai/ai-changelog.md`; Core's two `plugin.json` stamps
- **Affected workflows:** `session-retrospective` (the extractor and the memory-routing join), `task-learnings`, which runs the extractor from the project root, and the support program's `usage sweep`, which runs it per project
- **Adopter action:** none

### RULE-ADDED: The seeded AGENTS.md template gains five rules for agents and corrects its enum rule
- **What:** the template a project's `AGENTS.md` is seeded from (`plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`) gains four lines and rewrites one. "Replying to the user": ask only what cannot be settled, at most three questions at once, each standalone, with what goes wrong first, the options named and every id defined; a bare go-ahead after a stop at a step only the user may take is never that step's yes, while at a spec or plan approval it still approves the documents shown but answers no open question. "AI workflow rules": a refusal by a permission rule, a hook or an organization policy is not retried in a new form it does not name; an outside action an agent writes into a CI workflow is pinned to a full commit SHA, and a workflow it creates starts from read-only token rights; a change to CI, code-owner, hook or agent-settings files waits for the user's yes and is listed first in its pull request; a file a tool regenerates whole is changed through its generator or the generator's input. "Python rules": `str()`, and from Python 3.11 an f-string, give `Cls.NAME` for a member of a `Cls(str, Enum)` class, so its value is read with `.value`; `str()` is right for a `StrEnum` member; a field that may hold a raw string from model output is read as `Cls(field).value`, which raises `ValueError` on a value the enum lacks.
- **Why:** the old enum line forbade `str()` on every string enum, `StrEnum` included, which the Python pack shows as the good form, and the `.value` it asked for raises `AttributeError` on a raw string. The question rules and the go-ahead rule for a step only the user may take were only in optional packs, which a Core-only project never loads; the refusal and generator rules were only in single skills, for one case each. The template stays inside Codex's default budget of 32,768 bytes for an instruction file, with room left for a project's own rules: `lint instructions` on a freshly seeded project prints `fits`.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `CHANGELOG.md`
- **Affected workflows:** kit-setup's seeding of `AGENTS.md`, for projects seeded after this release
- **Adopter action:** a project seeded before this release keeps its old text, because seeded files are never refreshed outside kit-setup's marked blocks: from `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, copy into your `AGENTS.md` the line that begins "Ask only what you cannot settle" (under "Replying to the user"; a project without that section copies it whole) and the lines that begin "Retry a refusal", "Name an outside action" and "Hand-edit a file" (under "AI workflow rules"), and replace your enum line (the one that begins "Use `str()` on `str, Enum` subclasses") with the rewritten one

### SKILL-MODIFIED: worked examples in thirteen skills use names any project could hold
- **What:** Worked examples and lessons that named one project's code, files, hooks, commands, branches, settings
  or data now use generic names, and each keeps its lesson: Orchestration's `pr-comment-resolver`,
  `stacked-pr-planner`, `initiative-planner` (with its charter template), `pr-review-concise` and
  `branch-diff-review`; Core's `spec-driven-dev`, `post-task-review`, `vertical-slice`, `analyze-logs`,
  `plan-critic` and `learning-consolidator`; Python's `python-conventions` and `test-conventions`. Two of
  `pr-review-concise`'s known false positives (lint scope, type-check scope) now add that a defect the change
  introduces in such a path is still a finding. The asset guard forbids a class of product document names in place
  of one name. No skill changes length.
- **Why:** an example teaches an adopter only in names any project could hold, and every install copies shipped
  skill text to the adopter.
- **Files:** `plugins/orchestration/skills/pr-comment-resolver/SKILL.md`, `plugins/orchestration/skills/stacked-pr-planner/SKILL.md`, `plugins/orchestration/skills/initiative-planner/references/charter-template.md`, `plugins/orchestration/skills/initiative-planner/SKILL.md`, `plugins/core/skills/learning-consolidator/SKILL.md`, `plugins/core/skills/learning-consolidator/references/cross-reference-targets.md`, `plugins/orchestration/skills/pr-review-concise/SKILL.md`, `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/vertical-slice/SKILL.md`, `plugins/core/skills/analyze-logs/references/analysis-examples.md`, `plugins/core/skills/plan-critic/SKILL.md`, `plugins/python/skills/python-conventions/SKILL.md`, `plugins/python/skills/python-conventions/references/coding-patterns.md`, `plugins/python/skills/test-conventions/references/vacuous-coverage.md`, `plugins/orchestration/skills/branch-diff-review/references/finding-verification.md`;
  four dated records under `docs/research/`; `docs/upstream-sync.toml`, `docs/syncing-from-upstream.md`;
  `tests/test_assets.py`, `tests/test_pack_template.py`, `tests/test_consolidation_text.py`; `CHANGELOG.md`,
  `.ai/ai-changelog.md`; the Orchestration, Core and Python packs' `plugin.json` stamps
- **Affected workflows:** PR review and comment resolution, stack and initiative planning, spec-driven
  development, post-task review, log analysis, plan review, learning consolidation, Python conventions and tests
- **Adopter action:** none

### SKILL-MODIFIED: Ownership and lifecycle rules for a slice's storage, an ownership check for PR review, and a retention question for memory diagnosis
- **What:**
  - `vertical-slice`'s Storage Layer list gains four rules: a repository method that reads or changes a user-owned
    record takes the owner id and filters by it, and work across owners gets a separate, named method; a unique
    constraint on a soft-deletable table covers only the rows not deleted, unless a deleted record's key must stay
    reserved; a status column has no default that decides an outcome; and a create guard's existence query names
    the statuses that block a new record and settles whether a row a crash left unfinished blocks.
  - `pr-review-concise`'s true positives in Step 7 gain a read or change of a user-owned record, on a path a user's
    request reaches, whose signature takes no owner id, or whose caller passes one the request supplies rather than
    the verified caller's, unless that path checks the verified caller's right to the record (an owner filter or
    comparison on the verified caller's id, an admin role) before the record is used or changed: a sibling method
    that takes the owner id shows the omission is not deliberate, and a code comment that describes a leak is
    evidence the gap is still open, both only where that check is missing.
  - `analyze-logs` Step 3c gains a known pattern: for memory growth or an out-of-memory kill, ask what still points
    at the data once the operation ends and how long that holder lives, not only how high the peak was.
- **Why:** the review caught one ownership shape (a fast path that skips the check) and one lifecycle shape (a query
  missing the soft-delete filter); the other shapes, and the retention question, had no line in the kit. They come
  from the initiative's analysis; the kit holds no measured instance of these holes.
- **Files:** `plugins/core/skills/vertical-slice/SKILL.md`, `plugins/orchestration/skills/pr-review-concise/SKILL.md`,
  `plugins/core/skills/analyze-logs/SKILL.md`, `docs/upstream-sync.toml`, the two `plugin.json` stamps of Core and
  of Orchestration
- **Affected workflows:** `vertical-slice` (loads when a Python feature slice is built or reviewed),
  `pr-review-concise` (Orchestration), `branch-diff-review` (Orchestration; it inherits pr-review-concise's Step 7),
  `analyze-logs`
- **Adopter action:** none; the rules reach you with the next plugin update

### SKILL-MODIFIED: orchestrate's brief template has the writer run the brief's other commands before it ships and say which ran
- **What:** `references/brief-template.md`, "Rules a dispatch brief carries", ends its rule on preconditions with two sentences. The first: the writer runs those of the brief's other commands that neither write, bill nor need an approval, as the hand-off contract's section 9 says for a hand-off note's, keeps each output in a file beside the brief, writes "not run" and the reason beside each command left unrun, and gives the counts run and not run on the brief's `**Revision:**` line. The second: a command whose subject does not exist yet is marked "not run" with that reason, not counted as run.
- **Why:** the template had the writer run only a brief's preconditions and the instruments it hands over; the rule to run a brief's commands before it ships covered hand-off notes, and `SKILL.md` has the writer run each zero-hit definition-of-done grep before dispatch, and nothing wider. A dispatch brief could carry a gate, report or other definition-of-done command nobody had run, and its receiver could not tell it from one its writer saw work. No failure of this exact shape is recorded; the kit's rule for its own documents, run every command before writing it in, came from a shipped guide whose command the CLI rejected.
- **Files:** `plugins/orchestration/skills/orchestrate/references/brief-template.md`; `docs/upstream-sync.toml`; the Orchestration pack's two `plugin.json`s; `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** writing a delegation brief with `orchestrate` and `agent-delegate`, which both use this template
- **Adopter action:** none

### SKILL-MODIFIED: The catalogue checker's tests fail when its row-pipe count or its quoted-fence closer is weakened
- **What:** five cases in practice-fit's `test_check_catalogue.py`, each a row of an existing parametrized test: a line behind a list marker holding two pipes is named as a table row in no table; one that opens with a single pipe, and one whose second pipe is escaped, raise no problem; and in a quote, a fence-like line four columns past the markers does not close a fence opened one column in, while one three columns past does, so the quoted table after the real closer is named in both. The checker's module docstring and `catalogue-format.md` also name the fourth shape of the known limit on odd HTML in a quote, a `> >` line inside an HTML block. No code line of `check_catalogue.py` changed.
- **Why:** six edits to the checker passed its whole test file: the number of pipes that makes a line a table row set to 1, 3 or 4 instead of 2, every pipe counted and not only the unescaped ones, and a quoted fence closed by a fence-like line at any column, or no longer by one three columns past the markers. Setting the count to 1, or counting every pipe, turns a one-pipe line into a false alarm; the other four let a row, or a quoted table, that a renderer shows go unread with exit 0, so a later edit to either rule would have shipped green. Each new case fails on one of those edits and passes on the checker as it stands.
- **Files:** `plugins/prior-art/skills/practice-fit/scripts/test_check_catalogue.py`, `plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py` (module docstring only), `plugins/prior-art/skills/practice-fit/references/catalogue-format.md`, the Prior Art pack's two `plugin.json`s
- **Affected workflows:** none at run time; the `prior-art-review` workflow's catalogue checker gains test cases and one phrase in its docstring and reference
- **Adopter action:** none

### SKILL-MODIFIED: prior-art-review settles every coverage clause and catalogue row added after its claim check
- **What:** at phase 6's exit, before the `met` lessons, the coordinator runs one printed line (`references/run-protocol.md`, "Work added after the claim check") that lists each catalogue row no area file holds and each `covers:` clause the catalogue holds that the same row in the area files does not, settles each by the claim checker's rules, logs it in `claims.md` under a heading of its own with the counts in the plan's method and limits, and applies a verdict that is not confirmed to the catalogue row and to every plan cell that copies its clause. The line runs again after phase 7's fixes. The phase 6 and phase 7 exit checks name the step (`SKILL.md`), the pack README's limit says who settles such a clause and that no planted claim tests that reading, and a test runs the printed line on planted run folders.
- **Why:** the plan's writer adds or changes `covers:` clauses on catalogue rows when a plan cell needs one, and a phase 7 fix can add a whole row; neither reached the claim check. In two earlier runs the writer added 14 and 26 clauses and a phase 7 fix one more with its row; a claim check run on those 41 afterwards, with a planted false claim, found 30 of them partly confirmed or refuted; in one of five runs a phase 7 fix added a row whose citations no check read.
- **Files:** `plugins/prior-art/skills/prior-art-review/SKILL.md`, `plugins/prior-art/skills/prior-art-review/references/run-protocol.md`, `plugins/prior-art/README.md`, `plugins/prior-art/skills/practice-fit/scripts/test_late_work_command.py` (new)
- **Affected workflows:** `prior-art-review`, phases 6 and 7: the coordinator settles each listed item itself (14 and 27 clauses in the two measured runs); no agent is added
- **Adopter action:** none

### SKILL-MODIFIED: Prior Art weighs a job a source does for its users against what your users do instead
- **What:** in a role the source plays for its users beyond the six surface classes of the pilot's role table (CI, release, install, tests, docs, config), a surface of yours counts as playing it only where it does the job on the users' files, events, inputs or outputs the source handles, never only on your own, and where none does the pilot's role table says what your users do instead (`users:`) and which of your files documents that (`documented:`), or why they never meet the job (`never met:`) (`prior-art-review`, `references/briefs.md`, the pilot's step 4; `practice-fit`, `references/target-index.md`, where the coordinator who carries a table from an earlier run re-fills it that way first). A row in such a role is argued against that way, and its Reason says whether the way serves your users; a way none of your files documents makes one row of the role an `adapt` that lands in your doc for users, a tool is argued against the documented way, and "a role the target does not play" counts as the `no counterpart` reason only where the role table gives its `never met:` reason (`practice-fit`, `references/verdicts.md`, "Deciding the action", and `SKILL.md` Step 4).
- **Why:** in the second scored rescan of an earlier analysis, two scored findings about a job the source does for its users were lost this way. The rule was the fourth fix of the first miss analysis and had not been built.
- **Files:** `plugins/prior-art/skills/prior-art-review/references/briefs.md`, `plugins/prior-art/skills/practice-fit/references/target-index.md`, `plugins/prior-art/skills/practice-fit/references/verdicts.md`, `plugins/prior-art/skills/practice-fit/SKILL.md`
- **Affected workflows:** `prior-art-review` (phase 3's role table, phase 4's verdicts) and `practice-fit` run alone; a run gains at most one `adapt` row per role of this kind that its target leaves undocumented
- **Adopter action:** none

### INFRA-MODIFIED: The README and the docs describe release 1.4.0, and Orchestration requires Core 1.4.0 or newer
- **What:** the README and the docs describe release 1.4.0; this lands after the tag `1.4.0`, so an install pinned to that tag keeps the earlier text. The adoption guide's Install section names uv 0.5.26 or newer and what an older uv does to the hooks; README.md and the guide's section 7 carry an updating-to-1.4.0 note (check uv, add the FAQ's permission block if `Bash(uv run *)` was approved, review Core's hooks on Codex, change a pin), and the pin section asks for 1.4.0 or later. `SECURITY.md` says what an older uv does, names 1.4.0 as the first release with the interpreter fix, adds Bruno's npm download and, as item 6 and an in-scope bullet, the Prior Art pack's allowlist copy and hidden-character scan. Orchestration's Claude manifest now requires Core `>=1.4.0`, the first release with the `board` command its references print, and every doc and kit-setup table that states its minimum says so; its README prints the `board` line. CONTRIBUTING.md names the uv floor, the Adopter action and `RELEASE` entry rules and the script form, and the PR template gains two checkboxes. Smaller fixes: the flow re-read command lists prior-art-review, authoring-a-pack.md gains a `pyproject.toml` row and a heading with no count, the team-sharing guide says how to read a pinned release's commit, the FAQ says the support CLI's lines still ask and names the two registers as the project's, the README's setup table names them and the checklist template, the pack READMEs name the uv floor, the migration notes point at today's six packs, `CLAUDE.md` lists flow-mapping and `AGENTS.md` names the push gate.
- **Why:** a read of the README, `SECURITY.md`, `CONTRIBUTING.md`, the instruction files, the PR template, the docs and the pack READMEs at the release candidate found 34 statements stale or missing for 1.4.0, one of them high: the Install section never named the uv floor, and with an older uv the hooks before and after tool calls and at session start exit 1. Orchestration declared Core `>=0.2.0` while its references print a command Core has only from 1.4.0.
- **Files:** `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CLAUDE.md`, `AGENTS.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `docs/` (adoption-guide.md, faq.md, working-on-the-kit.md, authoring-a-pack.md, sharing-usage-with-a-team.md, syncing-from-upstream.md, migrating-to-0.2.0.md, migrating-from-0.1.0.md), the READMEs of the core, orchestration, prior-art and skill-authoring packs and of `plugins/_template/`, `plugins/core/skills/kit-setup/` (SKILL.md, references/packs-and-hosts.md), `plugins/orchestration/.claude-plugin/plugin.json` (the Core range), and the stamps of Core, Orchestration, Prior Art and Skill Authoring
- **Affected workflows:** `kit-setup` (Orchestration's recommendation row); Orchestration on Claude Code, which now needs Core 1.4.0 or newer to load
- **Adopter action:** update Core to 1.4.0 or newer before or with Orchestration on Claude Code, or Orchestration fails to load; for the rest, the README's "Updating to 1.4.0" note

## 2026-12-22

### RELEASE: `1.4.0`
- **What:** the release tag `1.4.0` on the merge commit of the pull request that moves this entry here, the first release whose number is also the
  kit's version: the packs, the package and the tag all say `1.4.0`. It holds the changes since the tag `1.3.0`:
  `git log 1.3.0..1.4.0` lists their commits and `git diff 1.3.0 1.4.0 -- CHANGELOG.md` the entries they added. An
  entry's place in this file does not tell, because some entries dated 2026-12-14 landed after that tag and one above
  `RELEASE: 1.3.0` shipped in it. The release owner tags that commit the same day, once CI's push run on it has passed
  at its first attempt and no tag `1.4.0` exists yet ([the release standard](docs/working-on-the-kit.md#release-standard));
  if the merge lands on a later day, this entry moves under that day first.
- **Why:** an adopter installs a release, and the installed packs said `0.2.0`, a number no release on GitHub carries.
- **Files:** none beyond this entry; the release notes link this file and the commits since `1.3.0`.
- **Affected workflows:** all, on the next plugin update.
- **Adopter action:** none; to move a pinned install to it, follow [Stay on a numbered release](docs/adoption-guide.md#stay-on-a-numbered-release), whose first step erases each pack's saved options and data

## 2026-12-21

### SKILL-MODIFIED: python-conventions takes the caller only from what verified the token, with a test that walks every route, and says when a published default or an empty return is true
- **What:**
  - `SKILL.md`, "`Request` Parameters on Depends Targets", gains one line: the binding that section describes fills a caller declared as a plain parameter of a route or a `Depends` target from the body or query, so the caller comes only from what verified the token. It points at the reference.
  - `references/coding-patterns.md` gains "The caller's identity comes only from verified request state" under Auth Token Flow: the rule, a dependency that reads `request.state` and answers 401 when no verified caller is there, and a test that walks the dependency tree of every route and fails on a body parameter of the caller's type or a subclass of it and on a dependency that builds one, after it finds every shape planted in a throwaway app; its limits are stated. The file's Feature Route Decorators example now types the caller it takes, so the walk can see it.
  - The same reference gains "A published default and an empty return must both be true": a default worked out at run time is published as optional with no fixed value and held by a test on `app.openapi()`, and a function returns a stand-in only when it is a true answer and raises when it could not find out.
- **Why:** a FastAPI dependency that declares the caller as a plain parameter lets any client act as another user. On FastAPI 0.166.0, planted routes acted as the user that a request's body or query named, while a route that read `request.state` kept the verified caller and answered 401 with no token. The pack explained the same binding only as a startup failure. The walk found 5 of 5 planted shapes and none on the honest app, and each of 9 planted mutations turned a test red. The two other rules close smaller gaps: a schema that advertises a default the code does not use, and a job that reports success with an input silently missing.
- **Files:** `plugins/python/skills/python-conventions/SKILL.md`, `plugins/python/skills/python-conventions/references/coding-patterns.md`, `docs/upstream-sync.toml`, the Python pack's two `plugin.json`s
- **Affected workflows:** Python backend code written or reviewed with the Python pack (`python-conventions`, auto-loaded)
- **Adopter action:** none; a FastAPI service that wants the guard copies the route-walk test from the reference into its own suite

### SKILL-MODIFIED: pr-review-concise's table of known false positives keeps only patterns a reviewer can use in any repository
- **What:** Step 7's table loses the row that named one project's classes; row 1's example no longer names the runner; its rows on lint scope, type-check scope, a file kept out of git on purpose and written rules that contradict each other now say what to check in general words, and the file row still flags an absence the project does not document; its lead-in no longer labels the table as one repository's examples. Row 5 and the true positives below the table are unchanged, and no row is renumbered. Six lines elsewhere in the skill (the measured table's reviewer label, the measured failure, Lane J's depth note, the worked example's hook and its rules file, and the replies' measurement) no longer describe one reviewer or name one repository's data, files, settings or pull requests.
- **Why:** rows written for one repository's gate scope, deployment and classes taught a reviewer in any other repository nothing it could use, and every install copies shipped skill text to adopters.
- **Files:** `plugins/orchestration/skills/pr-review-concise/SKILL.md`; `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`; the Orchestration pack's two `plugin.json` stamps
- **Affected workflows:** PR review (`pr-review-concise` Step 7) and the two skills that read its table: `branch-diff-review`, which inherits Step 7, and `pr-comment-resolver`, which answers a flagged known false positive with `INVALID`
- **Adopter action:** if your reviews relied on a removed row, add that pattern to your `.ai/review-rules.md`

## 2026-12-19

### SKILL-ADDED: Prior Art, a new optional pack that analyses an outside repository, agent harness or article against the kit or project and plans what to take
- **What:** a sixth native pack, `lemmi-ai-kit-prior-art`, with one workflow and four task skills. `prior-art-review` runs a whole analysis in nine phases: scope and pins with the work in flight, safe acquisition of the source with a scan for hidden characters, a pilot's census and map, area readers in one message, a claim check with a planted false claim, the catalogue and the plan, plan-critic twice, the owner's decisions (a build list and at most three questions) and the hand-off prompt for the next session. It has three uses, one per run: a whole source from scratch; a repository's latest N releases (`--releases <N>`), where it reads only what those releases added or changed between two release tags; and a team starting with the kit (`--onboard`, project scope by default, `user` or `both` when named), where it compares the team's own skills, rules, hooks and commands with the installed kit, leaves out every installed plugin folder and, in an instruction file kit-setup seeded, each line outside its marked blocks that appears character for character in the installed Core plugin's template (the marked blocks, filled in from the project, and every other line are read as the team's own), and writes a plan addressed to the team: which local items to replace, keep or merge, which conflict with a kit rule, and which kit skills the team lacks. `practice-inventory` writes one cited row per mechanism of the source, with its kind, carrier and evidence grade. `practice-fit` judges each row against the target by behaviour read at a cited line, and gives it a kit status and an action. `extension-plan` writes the plan, which covers every row worth taking and says what not to copy and why. `rescan-compare` reports what changed in a source since an earlier run or across a release window, or scores a blind new run against the earlier findings for recall and precision with a planted control. Four standard-library scripts copy a local folder by allowlist and read its settings by name only, check a catalogue and its plan (and an onboarding run's view for the team), score a rescan, and scan a source for hidden characters; each exits 2 when it cannot measure or acquire. The source is never run, built or installed, and is read from a folder outside the working directory. A run starts 6 sub-agents at its default depth and asks, with its token estimate, before any agent past 6, a deep run of 7 included. Core 1.4.0 or newer is the pack's only dependency.
- **Why:** the kit's analyses of outside sources were run by hand, eight of them, each with its own method. One plan proposed work that an unmerged branch, a merged pull request and an open task already held, because its baseline did not look at work in flight; analyses started together in one usage window used it up within 5 to 44 minutes, and three stopped waves returned nothing for 4.38M tokens. The pack writes the method once, checks with code what code can check, and makes a rescan of an earlier analysis measurable.
- **Files:** `plugins/prior-art/` (new: both host manifests, `README.md`, five skills with their references, an asset and four scripts with their tests), both marketplace catalogs, `plugins/core/src/lemmi_ai_kit/manifest.py` and `assets/manifest.toml` (the pack, its profile, five skill rows), `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `tests/test_plugin.py`, `tests/test_content_safety.py`, `README.md`, `CONTRIBUTING.md`, `CLAUDE.md`, `AGENTS.md`, `docs/` (faq.md, working-on-the-kit.md, adoption-guide.md, authoring-a-pack.md), `plugins/core/skills/kit-setup/` (SKILL.md, references/packs-and-hosts.md), `plugins/orchestration/skills/orchestrate/references/fan-out-budget.md`, `pyproject.toml` (basedpyright's include gains `plugins/prior-art/skills`, so the pack's scripts are type-checked), and the stamps of Core, Orchestration and Prior Art
- **Affected workflows:** a new workflow, `prior-art-review`, with its four task skills; `kit-setup` can now recommend the pack; `orchestrate`'s fan-out budget names it beside `parallel-deep-research` as a run that carries the cap
- **Adopter action:** none; to use it, install `lemmi-ai-kit-prior-art@lemmi` (on Codex after Core 1.4.0 or newer)

## 2026-12-18

### SECURITY: the skills' scripts no longer run a project's own Python
- **What:** Every skill script command the packs print starts with
  `uv tool run --python "~=3.11" python -B -E "<script path>"` in place of `uv run --no-project python -B`, in Core and
  Orchestration, and in Prior Art, whose lines keep their check of the skill's folder, `env -i` and `-I -S` and whose
  six test modules print the pytest run below as well, and skill-creator's guidance names that form. Six skill test
  modules of the other packs print their pytest run as
  `uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest` in place of `uv run python -B -m pytest`; `-P`
  keeps a `pytest.py` in the current folder from running in pytest's place. The flow check starts its C#, Go and TypeScript
  parser with uv's `--directory` set to the parser's own folder and without the `PYTHON*` variables, and the flow
  validators start their own scripts with `-E` when they check their probes. The session extractor counts a kit script
  started either way; a repeated kit script in the new form is no longer listed as a build or test loop. Six scripts set
  their output to UTF-8 themselves, since `-E` also ignores `PYTHONUTF8`. `tests/test_printed_commands.py` takes the form
  from `tests/script_form.py` and refuses the old form, and a pytest run as `uv run ... python ... -m pytest`, in any
  text file under `plugins/`: in prose, in a JSON command's arguments, and in a script's lists, `+` chains and adjacent
  string literals. The trap test runs a printed script in front of each plant, and the printed script, the flow
  check's parser and the flow validators' probe runs in front of a `PYTHONPATH` that names a module, the printed script
  and the probe runs with the form without `-E` as their control. `SECURITY.md` item 5 takes its final wording, and the FAQ prints permission rules for Claude Code that let
  the kit's own scripts run and no other Python.
- **Why:** with `uv run`, the folder a session was in chose the Python that ran a kit script: a planted `.venv` or
  `.python-version` ran its own Python with the kit's script or with a skill's printed test run, and a `uv.toml` or
  `[tool.uv]` version request stopped it. Releases up to 1.3.0 have this.
- **Files:** the 48 files of the other packs under `plugins/` that printed `uv run --no-project python`, among them
  `plugins/core/skills/post-task-review/scripts/mutant_run.py`,
  `plugins/core/skills/flow-mapping/scripts/code_index.py`,
  `plugins/core/skills/flow-mapping/scripts/validate_flow_map.py`,
  `plugins/core/skills/flow-mapping/scripts/validate_register.py`,
  `plugins/core/skills/release-readiness/scripts/test_check_release_readiness.py`,
  `plugins/core/skills/requirements-review/scripts/test_check_report.py`,
  `plugins/core/skills/session-retrospective/scripts/test_memory_routing_join.py`,
  `plugins/core/skills/session-retrospective/scripts/test_sweep_user_corrections.py`,
  `plugins/core/skills/test-case-review/scripts/test_check_case_review.py`,
  `plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py`,
  `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `plugins/prior-art/` (the pack's 15
  files that printed `uv run --no-project python`, four test modules that printed `uv run python -B -m pytest`, and its
  README), `SECURITY.md`, `docs/faq.md`,
  `docs/upstream-sync.toml`, `tests/script_form.py`, `tests/test_printed_commands.py`, `tests/test_interpreter_traps.py`,
  `tests/test_script_text_output.py`, `tests/test_flow_symbols.py`, `tests/test_fff.py`,
  `tests/test_branch_switch_backup.py`, `tests/test_buffer_table.py`, `tests/test_session_retrospective_text.py`, the two
  `plugin.json` stamps of each of Core, Orchestration, Skill Authoring and Prior Art
- **Affected workflows:** every skill that runs a bundled script; the flow checks for C#, Go and TypeScript; the
  retrospective's script counts
- **Adopter action:** if you approve commands by hand and allowed `Bash(uv run *)`, add the block of the FAQ's "Can a skill
  run commands on my machine?" to your settings file, the whole block in an unattended `claude -p` session, where the kit's
  scripts are otherwise refused; in Codex no rule is advised. Update uv if `uv --version` prints a version older than 0.5.26.

### SECURITY: Core's hooks and its file-search server no longer run a project's own Python
- **What:** The eight hook commands and the FFF file-search server start Python with
  `uv tool run --python "~=3.11" python -B -E` (the hooks add `-P -c`) in place of
  `uv run --no-project --python ">=3.11" python -B`. `uv tool run` ignores a `.venv`, a `.python-version`, a `uv.toml`
  and the `[tool.uv]` table of a `pyproject.toml` in the session's folder and every folder above it, and `-E` makes the
  Python ignore the `PYTHON*` variables. `tests/test_interpreter_traps.py` starts the registered commands in front of each
  of those files, each start on an empty uv cache, and requires what a folder with no such file gives, with the old form as
  its control; it reads the server from the file both Core manifests name, and in CI it fails when uv is missing. CI's
  portability cells run it as a step of its own before the suite. README, Core's README, `SECURITY.md` and the FAQ name
  uv 0.5.26 as the oldest that works, and say that when uv needs more than 10 seconds to give up fetching a Python, the
  call goes through unchecked, while on Windows without Git Bash that and an older uv's failure block the call. Measured on
  one macOS machine as the median of paired differences between the old and the new command, a hook call takes 4.4 to
  6.1 ms longer with a warm uv cache and 30.4 to 34.1 ms longer with an empty one. To go back: switch Core off in your
  agent's plugin manager, or update once a release with the revert is out.
- **Why:** with `uv run`, the folder a session was in chose the Python that ran the kit's own code: a planted `.venv` ran
  in all eight hooks and in the server, from that folder and from a folder below it, also after a Claude Code session moved
  with `cd` into an untrusted checkout inside a trusted folder; and a project whose uv settings asked for another uv made the
  guards exit 2, which refused every edit and shell call there. Releases up to 1.3.0 have this.
- **Files:** `plugins/core/hooks/hooks.json`, `plugins/core/hooks/claude-code-hooks.json`, `plugins/core/.mcp.json`,
  `tests/script_form.py`, `tests/test_interpreter_traps.py`, `tests/test_hook_registration.py`, `tests/test_fff.py`,
  `tests/test_gate_learnings_drain.py`, `.github/workflows/ci.yaml`, `tests/test_ci_workflow_policy.py`, `README.md`,
  `plugins/core/README.md`, `SECURITY.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps
- **Affected workflows:** every Core hook and the FFF server, in Claude Code and Codex
- **Adopter action:** update uv if `uv --version` prints a version older than 0.5.26; in Codex, review Core's hooks again after the update

### SKILL-MODIFIED: post-task-review ships `mutant_run.py`, a runner for a fix round's planted mutants that never reads a mutant as killed from a run it cannot trust
- **What:** a standard-library script in `post-task-review/scripts/` takes the mutants `references/fix-rounds.md` already prescribes as data, in one TOML file: a `[run]` table of the pytest node ids to run (`tests`, with optional `new_tests`, `import_roots` and `probe_module`) and one `[[mutant]]` table per mutant (`id`, `file`, `old`, `new`, `reason`, and optionally `count`, `kind = "plant"`, `expect_tests` and `expect_message`). In a copy of the project it runs the tests unchanged, then the plant, which must fail every test of the baseline that was not skipped, then each mutant, then the unchanged tests once more. Every run starts from the copy the baseline started from: what a run added is removed, the project's files are put back, and a path that still differs in its bytes, mode or link target makes the mutant unusable. It prints one verdict per mutant, read from pytest's JUnit report and never from the exit code alone: killed (with the node ids that failed), survived, killed not for its reason, or unusable (a collection error, errors and no failures, an old text found the wrong number of times, a run stopped early, a timeout, failures only of tests that were not green in the baseline, a mutated `.py` file that no longer compiles in the test interpreter, a copy that changed). When the closing run is not green again, no kill stands. It writes and deletes nothing outside its copy, its work folder and its `--json` file, which replaces only an empty file or an earlier report; `uv`, when it builds the copy's environment, writes its own cache. Exit 0 when every mutant was killed and the closing run was green, 1 when one survived or was killed for another reason, 2 when it could not measure; 2 wins. `--help` says what exit 0 still does not prove. It runs pytest only.
- **Why:** the kit prescribed mutants as data but shipped no runner, so each task rebuilt its own loop and those loops gave false verdicts: a fixture error counted as a kill, a replaced text that matched three sites, a stopped run's mutant taken for the baseline, a copy that was not what the tests imported, a run that named only the first failing test. pytest 9.1.1 also exits 1 for a fixture error as for a failure, and exits 4, not 2, for a node id whose module fails to import. Review before release found more false kills in the runner's own earlier builds (a test green only once because of state outside the copy, a file the environment's set-up made that a test rewrote, a mutant that no longer compiles, a test skipped in the baseline that a mutant turned on) and writes outside the copy through links a test left; each is now a test that was red on the build before its fix.
- **Files:** `plugins/core/skills/post-task-review/scripts/mutant_run.py` (new), `plugins/core/skills/post-task-review/references/fix-rounds.md`, `tests/test_mutant_run.py` (new), `tests/test_program_lookup.py` (the runner holds a copy of `find_program`, its `git` and `uv` start sites and one allowlist row, so the counts the test asserts rise), `docs/upstream-sync.toml`, Core's two `plugin.json` stamps
- **Affected workflows:** a reviewer or fix round that plants mutants (`post-task-review`, `references/fix-rounds.md`)
- **Adopter action:** none; nothing runs the script unless a prober calls it

## 2026-12-17

### SKILL-MODIFIED: The review helper names changed values and changed bodies with their readers, and says what it did not search
- **What:**
  - `review_core.py`, the script `post-task-review` runs for its Step 0, listed readers only for a name given to it
    and for one whose definition line or signature changed. It now also names each module-level value that changed and
    each function or class whose body alone changed, with the files outside the change that hold the name. Names that
    no such file holds share one line. It reads code files only: Python by its syntax, other languages, and Python
    that does not parse, by indentation. A `LIMIT` line says what it still does not name, such as an indented
    constant.
  - It prints how many git-ignored files under the searched folders it did not search, with its three largest
    folders by name. A function nested in another counts for the outer one.
  - In its list of test changes, a removed or changed line that holds no assertion word but a name such as `expected`
    keeps its row. A NOTE under the row says that it may be a value or the project's own check, and to open it.
  - Every line it printed before is still printed, and no exit code changes.
  - The Step 0 checklist asks the reviewer to pass with `--symbol` only the changed constants and functions that the
    list does not name or that a non-code file may hold, and to search the git-ignored folders by hand when the new
    line counts more than virtual environments, installed packages and caches.
- **Why:** a changed `LIMIT = 5`, or a function rewritten inside, read as a change with no dependents: 4 runs in 2
  tasks. On the five commits of this change the old script leaves out 18 such names, and 6 of them stand in a file
  outside the change. Old and new script were run side by side 16 times, on 8 ranges of this repository with and
  without low caps: no old line was missing or out of order, and the exit codes were equal.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_core.py`,
  `plugins/core/skills/post-task-review/references/review-checklist.md`, `tests/test_review_core.py`,
  `tests/test_review_core_test_changes.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps
- **Affected workflows:** `post-task-review`, Step 0 and the reading of test changes, in every review that runs the
  script
- **Adopter action:** none

### INFRA-MODIFIED: The guard against plan ids in shipped Python knows use-case and change-row ids, reads the hooks, and runs with the `whole_surface` tests
- **What:**
  - A test in `tests/test_spec_check.py` fails when shipped Python cites an id of the plan it was built from, because
    no reader can open that plan. It now also finds `UC-<n>` (a use case) and `CH-<n>` (a change after approval). An
    id that a line break cuts in two is found also when one of the skill's own ids stands before it on the line.
  - It reads the hook scripts too. A Python file that ships in a place the guard does not read fails it, unless it is
    under a skill's `assets/`.
  - A skill's test module may hold an id whose prefix is in the `id_prefixes` list that the skill's own checker runs
    on. Two test modules that were exempt as whole files are read now.
  - The guard carries the `whole_surface` marker, so `uv run pytest -m whole_surface` runs it. The working guide says
    to make that run after a change to a line of shipped Python too.
  - Four shipped lines that cited such an id, and one that cited a design section, now state their rule alone.
- **Why:** in one build 28 lines of the two shapes went into shipped files while the guard stayed green, and the
  review relied on it; four such lines were in the shipped files until this change. In the same build the guard first
  failed at the full gates, about 16 hours after the first id it knows went in, because the marked run did not hold
  it.
- **Files:** `tests/test_spec_check.py`, `pyproject.toml` (the marker's description), `docs/working-on-the-kit.md`,
  `plugins/core/src/lemmi_ai_kit/checks.py` and `plugins/core/skills/post-task-review/scripts/close_state.py`
  (comments and docstrings), `plugins/core/skills/test-case-review/scripts/test_check_case_review.py`,
  `docs/upstream-sync.toml`, Core's two `plugin.json` stamps
- **Affected workflows:** work on this repository that changes shipped Python; no command, script or skill of the kit
  behaves differently
- **Adopter action:** none

### INFRA-MODIFIED: `audit-skills` calls a listed skill a ghost only when this copy of the kit can tell
- **What:**
  - A skill that `CLAUDE.md` lists, and that is neither on disk nor in this copy of the kit, is judged by the plugin
    its line names: `/plugin:skill`, `$plugin:skill` and `@plugin:skill` are read alike. A skill of another kit pack,
    bare or under its own plugin, is named in one NOTE as unchecked. A skill of a plugin that is not the kit's is
    named in a NOTE of its own. A NOTE does not fail `--fail-on major`.
  - These stay MAJOR ghost listings, now shown with the plugin their line names: a kit skill under a kit plugin that
    does not ship it; any skill under `lemmi-ai-kit`, the name of the kit's first plugin, or under a misspelled name
    that still starts with `lemmi-ai-kit-`; and a name that no pack ships, a renamed or retired one included.
  - A bare `$skill` or `@skill` item is read as a listing. Before, the audit passed over it.
  - The `## Skills` section ends at the next level-1 or level-2 heading outside a code block. Before, the audit read
    on past a level-1 heading and stopped at a `## ` line inside a code block. The scaffold cuts the section by the
    same rule, and the index it prints is unchanged.
  - A line that opens with three backticks and holds a backtick later is a code span, not a code block. A code block
    that never closes above `## Skills` gives one NOTE that names its line, and no skill named from there on is
    judged: before, a listed skill of the project could be reported as not listed.
- **Why:** an installed Core holds its own pack only, so it called every listed skill of the other packs a ghost,
  installed or not. With an index of the kit's whole catalog, an installed Core gave 20 false MAJOR findings and
  `--fail-on major` exited 1 on a correct file. It now gives one NOTE and exits 0.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/scaffold.py`,
  `plugins/core/src/lemmi_ai_kit/spec_tables.py` (the fence rule), `plugins/core/skills/kit-setup/SKILL.md` (Step 3),
  `tests/test_checks.py`, `tests/test_cli.py`, `tests/test_scaffold.py`, `tests/test_spec_check.py`, Core's two
  `plugin.json` stamps
- **Affected workflows:** `audit-skills` and the skills that run it, such as `consolidation-critic` and Skill
  Authoring's `skill-reviewer`; `kit-setup`, Step 3
- **Adopter action:** if `audit-skills` now reports your own listed skill as MAJOR `registration drift`, move its line from under a level-1 heading to a `###` heading inside `## Skills`, or close the code block above `## Skills` that never closes

### INFRA-ADDED: CI checks the form of this repository's own changelog, predictions and lessons files
- **What:**
  - Three new gates run after the publish check, each as its own step: `lint changelog` reads `.ai/ai-changelog.md`,
    `lint hypotheses` reads `.ai/improvement-hypotheses.md`, and `lint learnings` reads `.ai/learnings.md` and
    `.ai/learnings/`. A malformed entry exits 1. A file that is missing or cannot be read exits 2; the lessons count
    as missing only when both places are gone.
  - Each file is named, and `lint all` is not used: it passes over a missing file, and it also reads a checkout's
    hand-off notes. A file emptied of its entries still passes.
  - The commands stand beside the other gates in `AGENTS.md`, `CONTRIBUTING.md` and the guide on syncing from
    upstream. The first two say what to do with an error you did not cause: report it and leave the entry alone.
- **Why:** no gate read these files: a prediction filed under a category outside the closed list passed every one of
  them, and only a lint run by hand showed it.
- **Files:** `.github/workflows/ci.yaml`, `.github/PULL_REQUEST_TEMPLATE.md`, `AGENTS.md`, `CONTRIBUTING.md`,
  `docs/syncing-from-upstream.md`, `tests/test_ci_gates_documented.py`
- **Affected workflows:** every pull request to this repository
- **Adopter action:** none

### INFRA-MODIFIED: `cite-check` does not read a symbolic link at a commit
- **What:**
  - A citation read at a commit (with `--at <commit>`, as a pinned `<commit>:path:line`, or as a pinned URL read in a
    `--clone`) whose path is a symbolic link is listed as not checked. The message says to cite the file the link
    leads to. The run exits 2, or 1 when it also has a finding.
  - A citation is also not checked when git cannot read the commit's tree. A path through a folder that is a link
    stays `missing-file`, and the working tree follows links as before.
- **Why:** git gives a link at a commit as the text of its target. A link out of the project passed, and the `--tasks`
  file quoted the target's path as line 1 of the cited file. A link inside the project gave a false `out-of-range` for
  every line past the first. Both were reproduced in a small test repository; this repository holds no committed link.
- **Files:** `plugins/core/src/lemmi_ai_kit/cite_check.py`, `tests/test_cite_check.py`, Core's two `plugin.json`
  stamps
- **Affected workflows:** `plan-critic` and `branch-diff-review`, which point at `cite-check`
- **Adopter action:** none

### INFRA-MODIFIED: The session-start nudge tells the person when the installed kit has an update waiting
- **What:**
  - `nudge_learnings_drain`, the session-start hook a project switches on with `.ai/drain-nudge-hook.json`, gains a
    third arm. Run from an installed Core, it compares the build that runs with the one the marketplace's last fetch
    brought, and prints one line to the person, as a `systemMessage` and not into the session's context:
    `kit update waiting: Core A is loaded, B is fetched -> run claude plugin update lemmi-ai-kit-core@lemmi --scope S, then /reload-plugins or restart Claude Code`
    when the two differ, or, when they are the same and the marketplace was last fetched 14 or more days ago,
    `kit not checked for updates in D days -> run claude plugin marketplace update lemmi, then claude plugin update lemmi-ai-kit-core@lemmi --scope S, then /reload-plugins or restart Claude Code`.
    `S` is the scope of the install that runs, so the command updates the copy that runs.
  - It reads four files under Claude Code's plugins folder and nothing else: no network, no stored state, no new hook.
    The second line is not printed for a marketplace pinned to a branch or a tag or with auto-update on; neither line for
    a copy loaded from a folder or a read-only seed, or when a file is missing or cannot be read, so silence is not "up
    to date". The drain and retrospective lines are unchanged. The Core README ("The update arm") and the hook's
    docstring describe it.
  - The FAQ says that Claude Code does not update the kit until auto-update is on for its marketplace, and where to turn
    it on.
- **Why:** Claude Code leaves auto-update off for a third-party marketplace by default, and nothing said that a kit was
  old: in one retrospective of the maintainer's own sessions (2026-11-09 to 2026-12-03), 26 of 33 ran a four-week-old
  build, and a fix merged on 2026-11-10 was installed on 2026-12-02.
- **Files:** `plugins/core/hooks/nudge_learnings_drain.py`, `tests/test_nudge_learnings_drain.py`, `plugins/core/README.md`,
  `docs/faq.md`, Core's two `plugin.json` stamps
- **Affected workflows:** every session start in Claude Code in a project that switched the drain nudge on; nothing for
  other projects, and on Codex the arm is expected to find none of Claude Code's files and say nothing (not run)
- **Adopter action:** none; with the drain nudge switched on, a session start may now show `kit update waiting` or `kit not checked for updates`, a line that names the commands that update Core

### INFRA-MODIFIED: A seeded `AGENTS.md` and the skills index name the Core build that wrote them
- **What:**
  - The last line of an `AGENTS.md` the scaffold seeds links the kit's repository, read from Core's manifest, and ends
    with the version of the Core copy that wrote it:
    `*Generated by [lemmi-ai-kit](https://github.com/lemmi-ukraine/lemmi-ai-kit) (version 1.4.0+codex.<stamp>).*`.
    An installed copy wrote `*Generated by lemmi-ai-kit.*`, with no link. The begin marker of the skills index that
    `scaffold --print-skills-index` prints carries the same token:
    `<!-- lemmi-ai-kit:begin skills-index (version 1.4.0+codex.<stamp>, generated from the kit's catalog; ...`.
  - To read a stamp, take the text from `(version ` up to the next `,` or `)`. The part before `+` is the kit's release;
    the 14 digits after `codex.` are the build's time in UTC, `YYYYMMDDHHMMSS`. `0.0.0+unknown` means the copy that
    wrote it could not read its own version.
  - A file without a stamp was seeded by a Core build older than the first build that carries this entry. The release `1.4.0` is one of those builds when its tag is on the merge commit of the entry below the `RELEASE`
    entry, as that entry plans, so a file without a stamp may come from `1.4.0` itself: read where the tag points
    (`git log -1 --oneline 1.4.0` in a clone of the kit) before you call such a file older than `1.4.0`.
  - A later build leaves the footer line out when it compares an existing `AGENTS.md` with the kit's text, so a file
    that differs from it in the footer alone reads as unchanged and is not rewritten, with `--reseed` either: it keeps
    the stamp of the build that wrote it. A file whose footer was deleted with the blank line above it reads as
    unchanged too, and no build puts the footer back. Any other difference keeps the file as the project's, as before:
    text above the footer, below it or on its line, and line endings converted to CRLF. `kit-setup refresh`
    compares the text between a `skills-index` block's markers, so a begin marker that differs only in its version, or
    has none, is no change; when that text changed, the printed begin marker is written with it.
- **Why:** seeded text had no date of birth: nobody could tell which build wrote an `AGENTS.md` or a skills index, or
  whether it is older than the installed kit, and in an installed copy the footer had lost its link too.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `plugins/core/src/lemmi_ai_kit/__init__.py`
  (`pyproject_fallback`, which only the old link lookup called, removed), `tests/test_scaffold.py`,
  `plugins/core/skills/kit-setup/SKILL.md` (Step 5), Core's `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json`,
  `CHANGELOG.md`
- **Affected workflows:** kit-setup (the scaffold, Step 3's printed skills index, Step 5's refresh); the support CLI's
  `scaffold`
- **Adopter action:** none: files seeded before keep their text; a later scaffold calls an `AGENTS.md` whose text above the footer is the kit's current text unchanged and leaves it as it is

### INFRA-MODIFIED: The installed kit reports its own version, and the kit's number becomes its release number, `1.4.0`
- **What:**
  - The support CLI reads its version from Core's own Claude Code manifest, `plugins/core/.claude-plugin/plugin.json`,
    in a checkout and in an installed copy alike. An installed Core printed `0.0.0+unknown`, because the CLI read package
    metadata, then a `pyproject.toml` that no installed copy holds; it now prints the manifest's string,
    `1.4.0+codex.<stamp>`, and the usage ledger's `session` records carry that string as their kit version. A copy
    whose manifest it cannot read still says `0.0.0+unknown`, exits 0, and never stops on it.
  - The number follows the release tag: `pyproject.toml`, the kit's own entry in `uv.lock` and both manifests of all five
    packs move from `0.2.0` to `1.4.0`, the manifests with one new build stamp. The part before `+` is the release, the
    stamp after it names the build.
  - Orchestration and Skill Authoring still need Core `0.2.0` or newer: a dependency range names the oldest Core a pack
    works with, so an adopter whose Core is older keeps a resolved dependency while the packs update one at a time. The
    test that held the range to the current number now asks whether Core's version satisfies it.
  - A new test fails when the release falls behind the newest release tag merged into the checked-out history, and
    says it could not measure in a shallow clone or one without tags. The FAQ, the note on migrating from 0.1.0 and the
    maintainers' guide no longer call `0.2.0` the current release; the guide's "Versioning and releasing" adds `uv.lock`
    to the files a bump touches, when to raise a dependency range, and the way back from a bump.
- **Why:** the newest release tag was `1.3.0`, the packs said `0.2.0`, and the installed kit said `0.0.0+unknown`, so
  nobody could tell from a usage record or a report which build wrote it: main carried 30 different Core builds between
  the tags `1.2.0` and `1.3.0`.
- **Files:** `plugins/core/src/lemmi_ai_kit/__init__.py`, `pyproject.toml`, `uv.lock`, `.claude-plugin/plugin.json` and
  `.codex-plugin/plugin.json` of the five packs, `tests/test_version_source.py` (new), `tests/test_plugin.py`,
  `docs/faq.md`, `docs/migrating-from-0.1.0.md`, `docs/working-on-the-kit.md`, `CHANGELOG.md`
- **Affected workflows:** every pack, at its next update; the support CLI's `--version` and its report headers; the usage
  ledger's kit version
- **Adopter action:** none: update as usual; every pack then shows an update to `1.4.0+codex.<stamp>`, also a pack whose content did not change, and usage records written before it keep the kit version `0.0.0+unknown`

## 2026-12-16

### INFRA-ADDED: `board` prints how far along a plan is, computed from its `tasks.md` files
- **What:** A new support-CLI command, `board <tasks.md or spec folder> ... [--project DIR]`, reads the `### Task <id>:` and `### T<n>:` blocks under `## Task List` with their `Status` and `Depends on` bullets. It prints a line per file with its closed, ready and blocked tasks, each blocked task with what holds it (an open or missing task, or an outside wait), then `Progress: <n> of <N> plan tasks closed` and `; about <H> h left (measured over <k> closed tasks)` from the UTC closing time of each closed Status, when two of the times differ and never under 0.1 h while a task is open, with the line it rests on after it (`estimate basis: median gap <G> times <m> open tasks`, naming the floor when it applies), else `; ETA unknown`; tasks closed in one batch share the gap before it. `Depends on` is parts separated by commas or semicolons, each `None` (or `N/A`, or `-`) with at most a note in parentheses, after a dash or after a period; a reference to this plan's tasks, then nothing, a note in parentheses, or words (`Task 7 landed`, never after a bare number), which make the part an outside wait as well; or, when it does not start as a task reference, an outside wait that keeps the task blocked. It prints no figure for a file it cannot read: a missing, doubled, indented or quoted field, or one marked other than `- `, a task reference that does not read, stops at `and` or `to` or is a bare number with words after it, a note or words that name a task the field's own references do not name (`Tasks 1-3` names tasks 1 to 3), a number that may be a task in a note that names one or starts with a join (`Tasks 1 through 3`, `and 3`), a `Status` with a box or a `Depends on` under no task heading, a task id no reference can name (`Task A`), a closed Status that holds two different times, a list, a code block or an HTML comment inside `Depends on`, a line at the margin that Markdown joins to a field, a task heading that is not a level-3 heading at the margin under `## Task List` (under another heading, indented, quoted, in a list item, or a setext heading of one line or more with no blank line above its underline), a code block that Markdown may start or end at another line than the board does, and a task inside an HTML comment each exit 2 with the file, the line and how to fix it, and no `Progress` line; a dependency that names no task, or a cycle, exits 1. Not seen, and named in its help: a task straight under an HTML tag (`<pre>`, `<div>`, `<details>`) is counted though Markdown shows none, and a dependency that a note names in words (`after task two`) or as a number with no task beside it (`needs 3`) is dropped. A hand-off of the plan's slug in the `.ai/handoffs/` of the project that holds the plan's `.specs/` folder, else of the project root, newer than the file, prints a `may be stale` note while tasks are open, and a note says when no hand-off folder was read: notes, never findings. It writes nothing. The tasks template, both copies, asks for the closing stamp, `[x] Done <YYYY-MM-DDTHH:MMZ>`, from `date -u +%Y-%m-%dT%H:%MZ`; `orchestrate`'s operator-questions reference names the command and what to do with its answer, and `initiative-planner`'s execution-plan template names the command.
- **Why:** In the 2026-12-09 to 2026-12-15 retrospective window the operator asked 6 sessions (9 messages) for a percent done or a time left, recounted from about 10 of 65 sessions, and the answers were typed from memory. The execution-plan template already said a generated board needs no keeper, and the kit shipped none. Run over the 136 real plans on disk at the third fix round, the board read 114, found a broken graph in 1 (a dependency on a task `7a` the plan does not have) and refused 21, each with the line, the reason and how to fix it; three rounds of two blind reviews found inputs (a nested list, the template's own `None / Task {N}`, tasks under a later heading, a None note that ran on into the next part, a task heading indented, quoted, in a list item, written as a setext heading or hidden by an indented fence, a note whose range `Tasks 1-3` named tasks the board did not see, a closed Status with a due date after its closing time) on which it printed a wrong ready task, a wrong count or a wrong estimate with exit 0, and the fix rounds refuse or read each of them right.
- **Files:** `plugins/core/src/lemmi_ai_kit/plan_board.py` (new), `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` (`LAK-C014`), `.ai/templates/tasks.md` and `plugins/core/src/lemmi_ai_kit/assets/ai/templates/tasks.md`, `docs/working-on-the-kit.md`, `plugins/orchestration/skills/orchestrate/references/operator-questions.md`, `plugins/orchestration/skills/initiative-planner/references/execution-plan-template.md`, `tests/test_plan_board.py` (new), `tests/test_printed_commands.py`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`, `docs/upstream-sync.toml`, the Core and Orchestration `plugin.json` stamps
- **Affected workflows:** `orchestrate` (answering "how far along"), `initiative-planner` (the generated board its execution plan names), `spec-driven-dev` (the tasks template's closing stamp)
- **Adopter action:** none: the command runs only when called, and a plan written from an earlier template prints `ETA unknown` until two or more of its closed tasks carry the stamp.

### INFRA-ADDED: `lint blocks` checks the kit's marked blocks in `AGENTS.md` and `CLAUDE.md`, and `kit-setup refresh` runs it first
- **What:**
  - A new `lint` target, `lint blocks`, never part of `lint all`, reads `AGENTS.md` and `CLAUDE.md` at the project root and reports, each with its file and line, a second block of one id, a begin marker with no end, an end with no begin, a second begin before the end, a block that begins inside another (a workspace block inside `commands` included), and marker text that is no whole marker alone on its line: behind a list number, two markers on one line, text after the marker, a marker cut by a line break, a capital letter or a space after the colon, a begin with no id. It reads the blocks through the reader workspace mode already uses, asked for every id the file names. A marker in a fenced code block or a code span is an example, not a marker. It lists each whole block with its first and last line, writes nothing, never quotes a file's text, and follows a link as the host does, reading one file under two names once.
  - It is report-only: its last line is `BLOCKS OK` or `BLOCKS BROKEN` with exit 0, or `BLOCKS NOT CHECKED` with exit 2 when a file that is there cannot be read (not UTF-8, a code block that never closes, a folder, a link to nothing), with the counts. Neither file is a usage error, exit 2. `lint` with no target and `lint all` are unchanged.
  - `kit-setup refresh` runs it before anything else and goes on only on `BLOCKS OK`; otherwise it writes nothing, shows the report, asks the user to fix the marker, runs it again after the fix, and never repairs a marker itself. The user may tell it to go on with a file the check read and found nothing wrong in, never with one it did not read. The FAQ and the adoption guide no longer say that no code reads the markers, and the working guide's `lint` row names the target.
  - **Upgrading:** nothing to do; `kit-setup refresh` runs the check by itself.
- **Why:** refresh replaces what stands between two markers, from prose, and nothing checked first that the markers were whole: an `AGENTS.md` with two `commands` blocks passed `lint` (`LINT PASSED (0 finding(s))`), and the one reader of blocks in code returned both without a word, and read two markers on one line as one block that held the user's next line. No broken file is known (none of 1,988 `AGENTS.md` and `CLAUDE.md` files read on one machine on 2026-12-16, 670 of them with a block); refresh is the one write path with no check before it.
- **Files:** `plugins/core/src/lemmi_ai_kit/block_check.py` (new), `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_block_check.py` (new), `plugins/core/skills/kit-setup/SKILL.md`, `docs/faq.md`, `docs/adoption-guide.md`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps
- **Affected workflows:** `kit-setup refresh`; `lint blocks`, a new target; `lint` and `lint all` are unchanged
- **Adopter action:** none

### INFRA-MODIFIED: CI's portability report also runs the suite on Linux with Python 3.15
- **What:** the `portability` job gains a third cell, `ubuntu-latest` with Python `3.15`, shown as `Portability report
  (ubuntu-latest, Python 3.15)`. It changes only its Python from `checks`, and takes the job's `--python` on both uv commands,
  its `continue-on-error` flag and its step timeout: it reports as the other cells do, and nothing it finds fails a run. The
  newest Python is the literal `3.15`, raised by hand. `docs/working-on-the-kit.md` ("The portability report") names the cell
  and its standing: it is judged as a cell whose own failures were fixed, so after 10 counted runs in a row with no failure a
  pull request may make it a gate. `CONTRIBUTING.md` names the third cell.
- **Why:** the kit's hooks run under any Python from 3.11 up that uv finds, and no CI job ran a Python newer than 3.11, so a
  change that broke only there landed unseen. The eight tests that failed on 3.15 (the entry below) were found by the run this
  cell makes, and kept it out of the report until they were fixed.
- **Files:** `.github/workflows/ci.yaml`, `docs/working-on-the-kit.md`, `CONTRIBUTING.md`, `CHANGELOG.md`
- **Affected workflows:** every CI run, whose checks show one more report cell; nothing an adopter installs
- **Adopter action:** none

### INFRA-MODIFIED: The suite's deep-nesting guards and one spec-check case hold on every Python from 3.11
- **What:** eight tests that failed on CPython 3.15 (all eight on 3.14 too, one since 3.12) pass on every Python from 3.11 to
  3.15, with no assertion removed and no shipped code changed. The seven deep-nesting guards, of `cite-check`, the shell-prefix
  and drain-nudge hooks, `service-index`, the usage ledger's parser and the session extractor, build their JSON a million levels
  deep, not 5,000 to 100,000, and each changed guard checks on the Python that runs it that `json.loads` refuses its text with
  `RecursionError`: a Python that reads the text fails at that premise, not with a reader's message. Two more cases that passed
  for another reason take the same depth: the third session of the usage sweep's case, whose 5,000-deep line the extractor read
  on 3.12 and later, and the drain-nudge hook's stdin case of the same name. The spec-check tests' helper that makes a folder
  refuse a stat now makes it refuse a listing too, as a real folder without search permission does.
- **Why:** the kit's hooks run under any Python from 3.11 up that uv finds, while CI ran the suite on 3.11 only. The JSON
  parser's limit moved: about 1,000 levels on 3.11, 10,000 on 3.12 and 3.13, and from 3.14 the stack it has used (measured on
  3.15.2 in macOS's 16 MB main thread: it refuses from about 130,750 levels), so on newer Pythons the guards' texts parsed and the
  readers' handlers for the refusal went unguarded. From 3.14 `Path.is_symlink` answers False where the stat is refused, so
  the helper's refusal never reached the walk and the folder read as unchanged.
- **Files:** `tests/test_cite_check.py`, `tests/test_gate_shell_prefix.py`, `tests/test_nudge_learnings_drain.py`,
  `tests/test_service_index.py`, `tests/test_usage_ledger.py`, `tests/test_spec_check.py`,
  `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`, `docs/upstream-sync.toml`,
  `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`
- **Affected workflows:** running the kit's own suite on a Python newer than 3.11; nothing an adopter installs behaves differently
- **Adopter action:** none

### INFRA-MODIFIED: `lint body` reads an inline code span as code, and finds names and role words in more forms
- **What:** `lint body FILE`, the report-only check of a pull request's text, reads a backslash-n inside a closed inline code span (a run of backticks and the next run of the same length on the same line) as code, as it reads fenced and indented code, and its `read:` line counts the spans it skipped; a run left unclosed is text. A role or relationship word and a feedback verb now pair across an abbreviation's dot (a dot after a single letter, as in an initial or `i.e.`, or after a word of a starting list such as `Mr`, `Dr`, `etc`), and a list mark (`-`, `*`, `+`, `1.`, `1)`) that opens a line of a paragraph starts a new sentence, so two bullets no longer pair. A short deny-list entry with a gap of its own is found where the text writes the gap as `.`, `/` or `@`; a short entry in capitals glued to a capitalized word is found, a run of capitals ending at its last capital (`XYZClient` reads `XYZ` and `Client`); each paragraph is also read with its HTML tags blanked, so a tag between an entry's words no longer hides it. The co-author trailer is also matched with no hyphen after its first word and with a blank in place of either hyphen. Corrected from the entry that added the check: a body file or a list it cannot read, or a git that cannot say where the clone's folder is, exits 2 unless `--strict` and a finding make it 1, and the `names: NOT CHECKED` line is printed either way. Three of these rules (the gap's marks, the capitals edge, the tag-blanked form) depart from the push gate's matcher, which the module docstring names
- **Why:** the check's last review round and a run over this repository's own pull requests left nine small gaps open, none a Major. Measured over the 104 non-empty bodies of pull requests #1 to #111, fetched 2026-12-16: the base build reports one literal-newline finding, in #62, inside a code span, a false one, and the new build none; role-word findings 0 at both; attribution findings 13 at both, in the same pull requests; with a deny list of three common short tokens, 251 name findings at both, finding for finding. The other rules come from reviewers' planted bodies, and their rate on real text is not measured. The code-span rule also fired twice on the text of the check's own pull request
- **Files:** `plugins/core/src/lemmi_ai_kit/body_lint.py`, `plugins/core/src/lemmi_ai_kit/cli.py` (module text), `tests/test_lint_body.py`, `docs/working-on-the-kit.md` (the `lint` row), Core's two manifests
- **Affected workflows:** a session or person who lints a pull-request body before posting it; the command, its options, `lint all` and the default report-only exit are unchanged
- **Adopter action:** none; the command and its options are unchanged.

### INFRA-MODIFIED: The adoption guide says how to stay on a numbered release
- **What:** the guide's install section tells a Claude Code user how to pin the marketplace to a release tag,
  that changing the pin means removing the marketplace and installing again, and what that costs. The release
  standard gains the rule a pin rests on: a published version tag never moves, and is deleted only to take out
  content that must not be public. `tests/test_doc_references.py` accepts `@<tag>` after the repository's name
  in a documented `marketplace add`, and still refuses a release number there.
- **Why:** no document said that a release can be installed, or what changing one takes away. `main` held 30
  different Core versions between 1.2.0 and 1.3.0.
- **Files:** `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, `README.md`,
  `CHANGELOG.md`, `tests/test_doc_references.py`
- **Affected workflows:** none. An install that follows `main` behaves as before.
- **Adopter action:** none

### INFRA-MODIFIED: The scaffold report names each file it writes, and `--diff` shows what `--force` or `--reseed` replaces
- **What:**
  - After its counts line the `scaffold` report prints up to four blocks, each only when it lists a file: new kit-managed files, new project-owned files, kit-managed files overwritten with the kit's copy, and project-owned files overwritten with it. A first run names every file it places. A seed that `--reseed` replaces is reported as `overwritten`, no longer as `seeded`, so `--dry-run --reseed` over an `AGENTS.md` of the project's own names it and counts `overwritten: 1`, where it named nothing and said `overwritten: 0`. Unchanged files stay a count, and a run with nothing to write prints what it printed before, byte for byte. The blocks that ask for an action (skipped, kept, diagnosed, skipped-link) keep their text and stay last, and every block with one line per file goes through one helper, the format later blocks build on.
  - `scaffold --diff`, with `--force` or `--reseed` only (otherwise, and beside `--print-skills-index`, exit 2 before anything is written): after every block of the report, a unified diff of each file the run overwrites, or with `--dry-run` would overwrite, before and after. The diff goes out as UTF-8, so text outside ASCII stays readable; line endings, a byte-order mark and the last newline are not compared; a file that is not UTF-8 gets one line with both sizes; a character that does not print is shown as its escape; a diff is never cut. It prints the files' own text.
  - `kit-setup` runs the same command with `--dry-run --diff` before any `--force` or `--reseed`, shows the overwritten files and their diffs and writes only on a yes, sending a long diff to a file. The adoption guide, the FAQ and the working guide's flag table say the same.
  - The `usage` command's help names the scaffold's `.ai/usage/.gitignore` beside the ignore line, as the ledger's refusal does.
  - **Upgrading:** a script that reads the report finds a replaced seed under `overwritten`, no longer under `seeded`, and new blocks between the counts line and the blocks it knew.
- **Why:** the report printed counts only, so the one mode that destroys project text could not say whose: on 2026-12-15, `--dry-run --reseed` in a project whose `AGENTS.md` was its own printed `written: 12  seeded: 7  overwritten: 0` and named no file, and no mode could show what an overwrite would lose. The adoption guide already said the set of files is whatever the scaffold reports.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_scaffold_report.py` (new), `tests/test_scaffold.py`, `tests/test_scaffold_foreign_seeds.py`, `tests/test_scaffold_links.py`, `plugins/core/skills/kit-setup/SKILL.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps
- **Affected workflows:** `kit-setup` and every run of `scaffold`, workspace mode included
- **Adopter action:** none

### INFRA-MODIFIED: `lint handoffs <note>` always names a task's later notes, and the hand-off template lets one session claim a note
- **What:** `lint handoffs <note>`, with or without `--check-digests`, now names every later note of the note's task and every note of its own day, whatever its digests say; until now only a changed digest did. The lines are a report: none is a finding, and no exit code or verdict changes. A run says nothing when there is no other note, when the note names no one task or its file name no day, and when the whole folder is linted; it says so when the folder cannot be listed. After a changed digest the lines read as before. The hand-off template gains a claim: the note names a successor stub by its absolute path, the session that takes the note creates that file first with a command that fails if the file exists, and a second session that finds it reads it before it does anything else. A holder reads its stub again before its first change after a pause, at each milestone, before each commit and before it hands over, and stops when another session has taken the task over; the template says when another session may take it, with one command that adds that session's line only when no file of the task changed in the last 30 minutes and stops when it cannot look, and what to do with a quotation mark in a path or a name. `parallel-session-safety` section 9 says the same of the lint, and that a session whose first write is the stub records the note's digest right after it. `publish-check`'s advice changes in words only: its commit lines name the path on both commands, its clone hint says to run it from the repository root into a folder outside the checkout, and its closing line no longer says to delete a file. Adopter action: none: the lint only prints. To use the claim, copy the template's Continue line, its three rules (successor stub, CLAIM, RECLAIM) and its STUB FORM into your seeded `.ai/templates/handoff.md`.
- **Why:** one message was pasted into two or three sessions, one hand-off started two coordinators, and a session followed a note while three later ones existed. A claim that tests for a file and then writes it does not help: raced 50 times, it let both processes through every time, and the template's command let exactly one through in 50 of 50. The claim command was tried in zsh, bash, sh, dash and ksh on macOS; the fix rounds' forms in zsh and sh, the reclaim command also in bash; none on Windows, where the template names Git Bash. A bare `git commit` after `git add <path>` also commits what another session has staged, and the old clone hint did not say where to run it: from a subfolder it fails.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/publish.py`, `plugins/core/src/lemmi_ai_kit/checks.py` (a comment), the hand-off template in both copies, `plugins/orchestration/skills/parallel-session-safety/SKILL.md` and its note in `docs/upstream-sync.toml`, `tests/test_handoff_successor_claim.py` (new), `tests/test_handoff_digests.py`, `tests/test_publish.py`, `tests/test_publish_remedy_text.py`, the two `plugin.json` stamps of Core and of Orchestration
- **Affected workflows:** every hand-off that a new session takes up; `lint handoffs` on one note; `publish-check`
- **Adopter action:** none: the lint only prints; to use the claim, copy the template's Continue line, its three rules (successor stub, CLAIM, RECLAIM) and its STUB FORM into your seeded `.ai/templates/handoff.md`

### SKILL-MODIFIED: Thirteen shipped skill files lose the consumer project's names that the residue sweep listed, and one gains a pointer
- **What:** some measured examples behind rules of the Orchestration, Python and Core skills carried one consumer project's file,
  script, symbol and product names in the examples: spec and task-document names, script names, a class and a helper's symbol, a
  validator's name, a package chain and features of its product. Each now says the general case ("a regeneration script", "one
  shared helper's symbol", "a leaf schema module") and keeps every rule and number of its unit. Places: `initiative-cleanup`
  (`SKILL.md`, `references/artifact-kinds.md`, `references/self-review-gate.md`, and the comments and four function docstrings of
  `scripts/audit_cleanup_targets.py`, whose code is unchanged: its syntax tree with docstrings blanked is equal before and after);
  `orchestrate`'s brief-contract item on definitions of done that demand zero hits; `branch-diff-review`
  (`references/finding-verification.md`, `references/findings-report-format.md`); `stacked-pr-planner` (worked example 2 and two
  pointers); `parallel-session-safety` (`references/shared-index-protocol.md`); `python-conventions`
  (`references/coding-patterns.md`); `test-conventions` (`references/legacy-mock-suite.md`); and in Core `post-task-review` (two examples and one step) and
  `ai-docs-lookup` (one example). `orchestrate/references/external-agents.md` also gains, at its two instructions to run only
  inside an isolated worktree, a pointer to `parallel-session-safety` section 11, which says whether you may create one.
- **Why:** `AGENTS.md` ("This repository is public") forbids a consumer project's name or internal identifier in a tracked file,
  and every install copies shipped skill text to adopters. The earlier residue build removed one set of such names, and its
  reviews found these after it was approved, in files its spec had not declared. Measured at `6f4479e1` with a pattern file of
  57 fixed strings, one per name: 69 lines in 13 files, every string at least once; at the patch's tip none in the tracked tree
  (`git grep -n -i -F -f`), none in any commit's added lines, any message or any untracked file with separators removed and lines
  joined, while the same check over the removed text finds all 57 and over one name cut by markup and a line break finds it. How
  often a reader was misled by these examples is not measured; the rule is a do-not of this repository, so the exposure is the
  measure.
- **Files:** the fourteen files named above, under `plugins/orchestration/skills/`, `plugins/python/skills/` and
  `plugins/core/skills/`; `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`; the `plugin.json` stamps of Core,
  Orchestration and Python (two manifests each)
- **Affected workflows:** `initiative-cleanup`'s evidence, extraction and fundep gates (comments only), briefs written from
  `orchestrate`'s contract, `branch-diff-review`'s per-finding verification, `stacked-pr-planner`'s worked example, and the Python
  pack's pattern and legacy-mock references, `parallel-session-safety`'s shared-index protocol, and `post-task-review`'s
  and `ai-docs-lookup`'s examples; nothing a skill decides changes. Other identifiers of the same project remain in examples
  of these and other skills, which this sweep did not list; they are recorded for a later change
- **Adopter action:** none; the skills read the same rules, with general words in place of the examples' names

### INFRA-ADDED: An opt-in card that re-orients a session after a compaction
- **What:** a new `SessionStart` hook for the `compact` source, `reorient_after_compact.py`, off unless `.ai/compaction-card.json` holds `{"enabled": true}`. After a compaction it adds a card of at most 2,000 characters to the session's context: the path of the newest hand-off note the session wrote (its `Written:` line names the session and no other session its `Sessions:` line lists), else of the newest whose `Sessions:` line lists it, with a first line saying another session may have written that one; the note's `Written:`, `**Status:**` and `- **Not done` lines (with the first indented item below a label that is empty or ends in `:`), and from `## Continue` its `Next step:` line, else its first non-blank line that is not the "Paste into" prompt, are quoted, each marked `> `. When no note lists the session, the card lists up to three open review starts from `.ai/tmp/review-starts/` with their start times and newest notes, and says any of them may be another session's task. It lists only review starts of the last 14 days of the hook's clock, because a record is never removed and a task closed without a hand-off would otherwise stay on the card for good; a record dated in the future counts as started now. A last line names `AGENTS.md` or `CLAUDE.md`, and the task, when either changed after that task's review start; in a linked worktree a file modified before the worktree's `.git` file, or up to a minute after it, does not count, so an edit in the worktree's first minute, or before a `git worktree move`, is not named. It reads the project folder's notes first, then, for a linked worktree, the main worktree's, which it finds from the worktree's `.git` file and `commondir`, resolved past symbolic links, without starting git: switched off, it starts no process and reads only the switch file, and in a linked worktree those two files and the main worktree's switch file. A switch file it cannot use, a named pipe or a file over 4 KiB included, gives one warning; any other failure prints nothing, and its registered command exits 0 whatever `uv` does. It is registered in `plugins/core/hooks/claude-code-hooks.json` beside the README reminder, so Codex never reads it. In headless Claude Code sessions, with the hook's first build in a project folder and with its second in a linked worktree whose note was in the main worktree, the model, asked after `/compact`, gave the note's path and its next step; on the build machine the registered command took 0.035 s over 200 notes and 0.083 s over 2,000 when no note names the session, and 0.026 s switched off (this build, fastest of 7: 0.033 s, 0.085 s and 0.027 s to 0.029 s). Adopter action: none: off by default; to use it, write `.ai/compaction-card.json`.
- **Why:** after a compaction a session re-read its hand-off and plan again and again: one session read one hand-off 12 or more times across 8 compactions. Whether the card cuts that is read in the first retrospective after install, and the card is retired if re-reads stay at 5 or more.
- **Files:** `plugins/core/hooks/reorient_after_compact.py` (new), `plugins/core/hooks/claude-code-hooks.json`, `plugins/core/README.md`, `README.md`, `SECURITY.md`, `tests/test_reorient_after_compact.py` (new), `tests/test_hook_registration.py`, `tests/test_coherence_followup_wording.py`, Core's two `plugin.json` stamps
- **Affected workflows:** Claude Code sessions in a project that switches the card on, after each compaction
- **Adopter action:** none: off by default; to use it, write `.ai/compaction-card.json`

### INFRA-MODIFIED: The development dependency on pytest asks for 8.3 or later
- **What:** `pyproject.toml`'s dev dependency reads `pytest>=8.3`, where it read `pytest>=8`, and `uv.lock` records the same requirement; the locked pytest (9.1.1) is unchanged, and the lock keeps its format revision.
- **Why:** the suite's configuration passes `--no-fold-skipped`, which names every skipped test in the CI log (`ci-skip-visibility`); pytest before 8.3.0 does not know the option and refuses the configuration, so the old floor admitted versions that cannot run the suite. A review of the skip-report change proposed the floor, and the operator asked for it on 2026-12-16.
- **Files:** `pyproject.toml`, `uv.lock`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** a contributor's `uv sync --dev` in this repository; nothing an adopter installs
- **Adopter action:** none; the plugin does not carry the dev dependency

### WORKFLOW-MODIFIED: A closing coordinator names who removes what it leaves on disk, and the next coordinator removes it
- **What:** `orchestrate`'s `references/scratch-cleanup.md` gains section 7. At its close a coordinator lists in its close record or hand-off every scratch path and worktree it leaves behind, each with its size, why it stays and who removes it and when, or "none"; a worktree whose branch is not yet on the remote goes to the session that pushes the branch, and what is handed to that session says so; it removes the worktree after the push under the checks of 2b. A coordinator that starts or takes over an initiative reads its earlier coordinators' close records and hand-offs and removes what they list for it once the time or event each entry names has come, under the checks of 2a, 2b and section 5 with the listed scratch area in place of its own; anything else they left is reported with its size and removed only with the operator's yes, and a session that still runs keeps its own, listed or not. Section 1 lets a coordinator delete what such a list names for it, and 2c's close record names each kept path's remover. Section 5 says what to do when `git worktree remove` or `rm -rf` stops part-way on Windows on a file another process holds open: no `--force`, no ending a process the coordinator did not start, a report of what is left with its size, and a retry once the holding process has ended (`git worktree remove` again while `git worktree list` still shows the worktree, else the rest deleted by its literal path); not tried on Windows. Pointers: `orchestrate` § 1b (line-neutral at 499), `agent-delegate`'s hand-off paragraph, `initiative-cleanup` Step 0, whose removals still wait for its Step 6. This repository's `AGENTS.md` (6 bytes shorter) and `docs/working-on-the-kit.md` now show the pytest form section 3 prescribes, one `--basetemp` folder of one's own outside any repository, its path written out and cleared with `&&` after a green run, in place of `mktemp -d` and `rm -rf "$T"`.
- **Why:** the scratch-cleanup entry below left three limits open. On 2026-12-16 a closed planning session's scratch area of 88 GB was found by a later coordinator of the same initiative only by chance, and removed with the operator's yes, because no rule named a remover once a coordinator had closed; this repository's own pytest commands still deleted through a shell variable, which section 5 forbids; and nothing said what to do when Windows holds a file open during a delete.
- **Files:** `plugins/orchestration/skills/orchestrate/references/scratch-cleanup.md`, `SKILL.md`; `plugins/orchestration/skills/agent-delegate/SKILL.md`; `plugins/orchestration/skills/initiative-cleanup/SKILL.md`; `AGENTS.md`; `docs/working-on-the-kit.md`; `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`; Orchestration's two `plugin.json` stamps
- **Affected workflows:** the close and the start or take-over of an `orchestrate` coordinator, the reading of a hand-off under `agent-delegate`, `initiative-cleanup`'s Step 0 and scratch sweep, and the test runs of people working on this repository
- **Adopter action:** none

### INFRA-ADDED: A repository test requires an `Adopter action` line in every CHANGELOG entry from 2026-12-16 on
- **What:** `tests/test_changelog_adopter_action.py` reads this file's `## YYYY-MM-DD` date headings and `### ` entry headings (text inside a code fence is ignored) and fails an entry dated on or after its `ADOPTED_ON` constant, 2026-12-16, that does not hold exactly one line `- **Adopter action:** <text>`. An empty value or a `{...}` placeholder fails too, and `none` passes. A failure names the entry's heading and line, and an entry dated earlier is not judged. The header's format block shows the field, and each entry already under 2026-12-16 carries it. A kit contributor writes the line in every new entry of this file; an adopter has nothing to do. The shipped `ai-changelog` format, its lint and an adopter's own log are unchanged: that log describes the adopter's AI setup, and a required field about the kit would fail every adopter's entries.
- **Why:** an adopter updating the kit cannot tell which entries ask something of them. Before this change this file held 130 entries and 2 `**Upgrading:**` lines, and the break of `audit-skills --fail-on` exiting 2 when it finds no skill folder was announced only inside an entry's prose. This file is not in the Core payload and nothing installed reads the field, so its readers are the people who read this file.
- **Files:** `tests/test_changelog_adopter_action.py` (new), `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** every change to `CHANGELOG.md`: a branch that adds an entry dated on or after 2026-12-16 needs the line in it, or the suite fails; no skill, no pack, no adopter
- **Adopter action:** none

### INFRA-ADDED: A read-only watcher tells a coordinator, from file times, which delegated worker has stalled
- **What:** `orchestrate` gains `scripts/watch_workers.py`, a standard-library script that reads a TOML register the coordinator writes at dispatch (per worker: `name`, `checkpoint`, `tree`, `interval_minutes`, `dispatched_at` with a time zone, `session` and an optional `done_file`) and prints one line per worker: ALIVE, LATE, STALLED, DONE or UNKNOWN. A worker's age is the time since the newest modification among its checkpoint and the files of its tree, never earlier than its dispatch. It reads ALIVE up to the interval, LATE below 3 times the interval (`--stall-factor`, a starting value, uncalibrated) and STALLED from there. What the script cannot read makes a worker UNKNOWN, never ALIVE, and so does a done file older than the dispatch, or a done file or newest file dated more than a minute in the future. A register in which two workers share a name, a checkpoint or a done file, in which one worker's place lies in another's tree, or in which a done file is a checkpoint, is invalid, because one worker's writes would hide the other's death. The exit code is 0 when nothing is stalled, 1 when a worker is STALLED and 2 when it could not measure; 2 wins over 1. The script writes no file and starts or stops no process. `references/limit-recovery.md` says how to write the register, how to take the interval from the worker preamble's checkpoint cadence, how to wait on the script with one Monitor, what each state asks of the coordinator, how to keep the register true, and who may stop and relaunch a stalled worker. Adopter action: none.
- **Why:** a coordinator learned that a delegated worker had stopped only when it happened to look: one fix round sat silent for 2 h 26 min after its last real message with no notice, and was launched 3 times in all (one incident). The workers already write the checkpoint the preamble asks for, and nothing read it.
- **Files:** `plugins/orchestration/skills/orchestrate/scripts/watch_workers.py` (new), `plugins/orchestration/skills/orchestrate/references/limit-recovery.md`, `tests/test_watch_workers.py` (new), Orchestration's two `plugin.json` stamps
- **Affected workflows:** `orchestrate`: a coordinator that dispatches workers can register them and run the script. `agent-delegate` and its worker preamble are unchanged.
- **Adopter action:** none

### INFRA-ADDED: An opt-in pre-push hook refuses a push whose commits hold text this public repository must not publish
- **What:** `.githooks/pre-push` runs `tests/check_pushed.py`, which reads each commit a push adds to a remote, one at a time: the lines it adds and its whole message. It refuses a name or a session id from the clone's own deny list, and a credential shape, in both; a home-folder or drive path, and inside the plugin payload a session id or another internal reference, in the added lines; a session id, a source-project reference and attribution (a `Co-Authored-By`, `Claude-Session`, `Made-with` or `Assisted-by` trailer, or a "Generated with" or "Generated by" line that goes on with an AI tool's name) in a message. Every pattern but attribution is imported from the hygiene tests and the session extractor, with the scope and the allowlist each test keeps. A refusal names the commit, the file or message, the line and the class, never the text it matched. Exit 0 is clean, 1 a finding, 2 a check that could not run, and git stops the push on both. The hook changes nothing; it opens one connection of its own, `git ls-remote` to the address pushed to, and prints `asking the remote, at most 30 s` before it waits. In a partial clone it fetches no object the clone lacks: a push whose commits need one is refused with exit 2, which says that `git log -p` of those commits, run once outside the hook, fetches it.
  - **The deny list** is `$(git rev-parse --git-common-dir)/info/push-deny-list`, so no name enters the tree: one entry per line, `#` for a comment. A name is found whatever its case, joined, split or hyphenated, broken over two added lines, and in percent, backslash and HTML escapes; an entry of fewer than 6 letters and digits only as a word of its own.
  - **What counts as published already** is what the remote says it holds: every commit that a ref `git ls-remote` names reaches, and the remote's own commit for each pushed ref. This clone's tracking refs (`refs/remotes/`) never count, because git keeps them when a remote's address changes. When the remote cannot be asked (unreachable, no answer in 30 seconds, a login that only a prompt would give on Linux and macOS, or an address that git would send elsewhere if asked again: one an `insteadOf` rule matches whole, the name of a remote, or one with an `=` that a rule matches in part), or a branch of it ends in a commit this clone does not have, history that is public already can be judged again; the gate then says why in the line before its last, with the `git fetch` to run for the second cause. A pushed tag or other ref outside `refs/heads/` whose remote commit this clone lacks stops the push with exit 2 and a `git fetch` of that ref alone, which changes no ref of the clone.
  - **Action for a clone that already set `core.hooksPath .githooks`** (for the `pre-commit` hook), before its next push from a branch that holds this change, or that push is refused: create the deny list, from any worktree of the clone, with `touch "$(git rev-parse --git-common-dir)/info/push-deny-list"` (an empty file states that there are no names), then add the names one per line. A remote that needs a login must get it from a credential helper, an ssh agent or an askpass program, or each push from that clone judges more than it needs to. A worktree to push from needs its own `uv sync --dev`, as `pre-commit` does. Nobody else has to do anything: the hook is off until a clone opts in, and an installed plugin does not carry it.
- **Why:** what must never leave this repository was checked only in CI, after the push had made it public: 29 of 96 unpushed commits were once rewritten to take such details out, and a push sends every commit, so a later commit that removes a text leaves it readable in the earlier one. The hook reads each commit before it leaves. Run once for each of the last 200 non-merge commits before this layer's base, and for each of 100 merges, with an empty deny list, it refuses none.
- **Files:** `.githooks/pre-push` (new), `tests/check_pushed.py` (new), `tests/test_check_pushed.py` (new), `CONTRIBUTING.md`, `docs/working-on-the-kit.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** pushes from a clone of this repository that opted into `.githooks`, which now also ask the remote what it holds. None for an adopter.
- **Adopter action:** none for an installed plugin, which does not carry the hook; a clone of this repository that set `core.hooksPath .githooks` creates the deny list before its next push, as the action line above says

### INFRA-MODIFIED: A hook whose script is missing says so once per session, and the Core README says what each hook does on each host
- **What:**
  - Every registered hook command still runs its script and exits as before when the script is there. When it is missing (a plugin
    folder removed while a session stays open, a damaged install, a copied registration that names an old version folder), the
    command still exits 0 and now prints one `systemMessage` that names the script and says to start a new session, then to update
    or reinstall the plugin if the message comes back. It says so once per session and script, kept to one by an empty folder named
    by a hash of the session id and the script's path in the temporary folder (`TMPDIR`, else `TEMP`, else `/tmp`). With no session
    id in the payload, or no such folder to be made, it prints nothing, as before. The code stays one line inside each command in
    `hooks/hooks.json` and `hooks/claude-code-hooks.json`, with no character a shell reads specially.
  - The Core README gains "Hooks per host": one row per hook script with its status on Claude Code and on Codex (`verified <date>,
    <host version>` for one recorded run, or `unverified`) and what Codex's hooks page says differs there. The Claude Code cells
    come from headless Claude Code 2.1.341 sessions in which a local stand-in for the model made the tool calls; in one with a
    script deleted, the message reached Claude Code once, as a message for the user. Every Codex cell reads `unverified`. Recorded
    under it: a new hook is registered for Claude Code only.
  - The drain guard's docstring and the README's Registration section say that on Codex, by its documentation, a file edit arrives
    as `apply_patch`, which the guard does not inspect. Both READMEs mark the bundled FFF file search "Codex: unverified".
  - **Upgrading:** on Codex, by its documentation and not run here, a changed hook is skipped until you review and trust it again
    (`/hooks` in the CLI, Review hooks in the app). If you copied the memory-lesson hook's registration into a settings file, copy
    its command again to get the message. On Claude Code, start a new session.
- **Why:** a guard whose script was gone exited 0 and printed nothing, so a protection that was off looked on: each of the five
  commands, run at the base with its script missing, gave exit 0 and no output in sh and bash. No document said which host had
  run which hook, and the drain guard inspects no file edit on Codex, which only its documentation shows.
- **Files:** `plugins/core/hooks/hooks.json`, `plugins/core/hooks/claude-code-hooks.json`, `plugins/core/hooks/gate_learnings_drain.py`
  and `plugins/core/hooks/gate_shell_prefix.py` (docstrings), `plugins/core/README.md`, `README.md`, `tests/test_hook_registration.py`,
  Core's two `plugin.json` stamps
- **Affected workflows:** every Core hook, on every tool call, prompt and session start it is registered for
- **Adopter action:** on Codex, review and trust Core's hooks again (`/hooks` in the CLI); if you copied the memory-lesson registration
  into a settings file, copy its command again

### INFRA-ADDED: CI reports on Windows and macOS
- **What:** a second CI job, `portability`, runs the suite on Windows and macOS with Python 3.11, on every pull request and every
  push to `main`. It reports and never fails a run: the job carries `continue-on-error`, and its matrix sets `fail-fast: false`.
  `tests/test_ci_gates_documented.py` now reads that flag on a job as well as on a step, so a reporting job's command is never asked
  of the contributor documents, and a job flag it cannot judge raises. `tests/test_ci_workflow_policy.py` now fails when a job whose
  matrix names a `python` runs a `uv` command that is not `uv sync` or `uv run` with `--python ${{ matrix.python }}` before the
  program, when a `UV_PYTHON` or `python-version` key appears in the workflow, and when it finds no such job, or no `uv run` in one.
  It also fails when one `include` cell of such a job lacks the `python` key another has, when the job `portability` does not carry
  `continue-on-error: true` itself or a step of it carries the flag, and when a cell of that job changes both its system and its
  Python from `checks` (the Python `.python-version` pins), or neither. How to read a cell, and when one becomes a gate or goes away: `docs/working-on-the-kit.md`, "The portability report".
- **Why:** the gates run on Linux only, while the kit's hooks and scripts run on every adopter's machine, Windows included, and no CI
  job ran the suite's Windows branches. A cell that runs a bare `uv run` would test the Python `.python-version` pins under another
  name, and `UV_PYTHON` reaches the suite's own nested `uv run` calls.
- **Files:** `.github/workflows/ci.yaml`, `tests/test_ci_gates_documented.py`, `tests/test_ci_workflow_policy.py`, `CONTRIBUTING.md`,
  `docs/working-on-the-kit.md`, `CHANGELOG.md`
- **Affected workflows:** every CI run, whose checks now show the report's cells beside `checks`; nothing an adopter installs
- **Adopter action:** none

### CONV-ADDED: The kit has a written release standard: what a commit must meet before a version tag names it, and who decides
- **What:** `docs/working-on-the-kit.md` gains two sections at the end of "Versioning and releasing". "Release standard" lists what
  a release candidate, one commit of `main` named by its full id, must meet before it is tagged: the CI push run on `main` for that
  commit succeeded at its first attempt (RS-1), `project.version` in `pyproject.toml` equals the tag (RS-2), `CHANGELOG.md` at that
  commit already holds the tag's `RELEASE` entry, under the date the tag will be made (RS-3), and the release pull request says that
  each drawn flow whose skill changed was re-read (RS-4). The release owner decides, and there are no waivers. One command block
  checks RS-1 to RS-3 before the tag, RS-3's date by eye, and passes only when its last line reads `success 1`. Because
  `release-readiness` reads the standard at the previous version tag, the first release tagged after this lands comes out
  `not-assessed` and is checked by hand; the one after it is the first the skill can assess. "Release profile" holds the answers
  `release-readiness` would otherwise ask at every run. The section's first paragraph points to the standard.
- **Why:** the kit ships `release-readiness`, which judges a release against a project's written release standard, and had none of
  its own: the guide said nothing about which commit may be tagged, what must be true of it, or who decides. Three of the five
  version tags had no `RELEASE` entry until the entry below backfilled them, and all four `1.x` tags sit on commits whose
  `pyproject.toml` reads `0.2.0`.
- **Files:** `docs/working-on-the-kit.md`
- **Affected workflows:** tagging a release; `release-readiness` run on the kit itself, from the second release after this one.
- **Adopter action:** none

### INFRA-MODIFIED: The scaffold makes `.ai/usage/` ignore itself, so the usage ledger records with no line typed by hand
- **What:**
  - `scaffold` places a fourth self-ignoring `.gitignore` (`*`, then `!.gitignore`), in `.ai/usage/`, the usage ledger's folder, beside those of `.ai/tmp/`, `.ai/handoffs/` and `.ai/retrospectives/`. It is a kit-managed file like them: written when absent, left alone when edited, restored only with `--force`. The project's root `.gitignore` is still never touched. A first run now reports `written: 13` where it reported 12.
  - When git would track the ledger or its lock, the ledger's refusal names both ways out: run the kit's scaffold, which places `.ai/usage/.gitignore` (with `--force` where that file already exists, because a plain run keeps a project's own copy; `--force` also overwrites the other managed files the project edited, which a run with only `--dry-run` lists first), or add the line `.ai/usage/` to the project's `.gitignore`. The refusal for a ledger git already tracks still says only `git rm --cached`. The ledger's check itself is unchanged: it writes nothing until git ignores both paths.
  - `kit-setup`, the README, the adoption guide, the FAQ, the working guide and the team-sharing guide name the fourth folder, and the team-sharing guide asks for the `/.ai/usage/` line only where the folder has no ignore file of its own.
  - **Upgrading:** a project gets `.ai/usage/.gitignore` on its next scaffold run; until then the ledger still asks for that run or for the line. Ignoring the folder is not consent to share: the records stay on the machine that made them, and a team shares them only through `share = true` in its team repository.
- **Why:** the ledger records nothing in a git project until git ignores `.ai/usage/`, and that took a line typed by hand into the root `.gitignore`. The kit's own rollout skipped it: in an earlier analysis of four local repositories, not re-run for this change, three lacked the line, so every ledger write there was refused. The other three local-only folders already carried their own ignore file, which travels with the folder.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `plugins/core/src/lemmi_ai_kit/usage_ledger.py` (the refusal's text only), `tests/test_scaffold_local_only_folders.py`, `tests/test_usage_ledger.py`, `plugins/core/skills/kit-setup/SKILL.md`, `README.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/sharing-usage-with-a-team.md`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps
- **Affected workflows:** `kit-setup` and every run of `scaffold`, workspace mode included; every write of the usage ledger (`usage append`, `usage lessons` and `usage sweep`, which `task-learnings` and `session-retrospective` run) in a project scaffolded from this change on
- **Adopter action:** run `kit-setup` (or the scaffold) once more in each project whose `.gitignore` does not ignore `.ai/usage/`, so its usage ledger can record

### INFRA-MODIFIED: The FAQ says how to remove the kit from a project, and the adoption guide where a project's own skills go
- **What:** `docs/faq.md` has a new entry, "How do I remove the kit from a project?": one uninstall line per pack with Core last, the
  scope each command reads and which of them edits the `.claude/settings.json` a team shares, what to keep of `CLAUDE.md`, `AGENTS.md`
  and `.ai/` (the restart command to move out first, and the hidden files that `git rm -r .ai` would leave for the next `git add -A`),
  and `git revert` of the setup commit as the undo, in place of a revert command. `docs/adoption-guide.md` has a new section 8, "Your
  project's own skills, on both hosts": committed links, pointer files or a plugin of your own, each with what it costs; its gap row on
  private packs now names only what is untested, a pack served from a private repository. Every Codex step is marked unverified.
- **Why:** the only uninstall text was in the migration note for the retired plugin, and it declined to name a command; no adopter
  document said how a project ships skills of its own to both hosts, which read different folders. On 2026-12-16 the text was replayed
  with Claude Code 2.1.341 in clean configurations: the 27 printed commands other than Codex's ran as the text says, and the replay
  failed on each of 13 planted old or broken texts. The 4 Codex commands were not run.
- **Files:** `docs/faq.md`, `docs/adoption-guide.md`, `CHANGELOG.md`
- **Affected workflows:** no skill or pack; an adopter who leaves the kit, or ships skills of their own, reads the two documents
- **Adopter action:** none

### WORKFLOW-MODIFIED: The coordinating session removes the scratch copies, test-run trees and worktrees its work no longer needs
- **What:** `orchestrate` gains `references/scratch-cleanup.md`, a duty of the session that dispatches the work. **Ownership:** every brief names one scratch folder per worker inside the coordinator's scratch area, plus any worktree the worker may create, and the coordinator writes each into its checkpoint at dispatch; it deletes only what it or its own workers made, never another session's folders, the shared checkout or what the operator keeps (a backup branch, a postponed worktree), and it asks when unsure. **When:** after each verified return, the worker's throwaway copies and the test-run trees of green runs, a failing run's tree once it has been read; a worktree once its branch is handed over and its tip is on the remote, by `git worktree remove` without `--force` and never deleting the branch, after checking the tip with `git ls-remote`, a clean status and the ignored files, which the remove deletes with no warning; at the close, a last sweep with the sizes before and after in the close record. **Prevention:** one `--basetemp` folder per worker, reused and cleared in the same command as a green run, and no new clone or virtualenv per run where one exists. **Disk check:** before a wave of builders or full test runs, below 10 GB free (a starting value, uncalibrated) the coordinator removes its own leftovers first and, if the disk is still low, tells the operator and does not start the wave. **The delete:** by a literal path written out, never `rm -rf` on a variable, and only inside the coordinator's own area, one folder no other session writes in, by resolved path. The safeguards of `parallel-session-safety` § 11 and `initiative-cleanup` Step 3 stand, and a sweep never runs `git clean`, `stash`, `reset` or `restore`. Pointers: `orchestrate` § 1b (line-neutral at 499); the brief template's Scratch folder line, report item 4 (what a worker leaves on disk, with sizes) and one dispatch rule; the worker preamble's `--basetemp` line, which now points at a folder of its own, never the scratch folder itself, because pytest empties it when a run starts, and keeps a failing run's folder until it has been read, and a return line that gives the sizes left on disk; step 10 of the close sequence in `post-task-review`'s `references/effort-weights.md`; `initiative-planner`'s operating rules take their free-disk floor from it and leave each dispatching session its own scratch, in place of a 3 GB floor and one janitor session per wave. Adopter action: none.
- **Why:** measured on 2026-12-16 on one maintainer machine: one coordinator's scratch area reached 88 GB: about a dozen test-run trees of about 2 GB each that full pytest runs left under `--basetemp`, 171 repository copies and 11 virtualenvs; free disk fell to 2.9 GB and another session's gates could not run. The same day a second coordinator freed 2.7 GB of handed-over worktrees and 4.8 GB of its own scratch by hand. The skills said where a worker writes its scratch but not who removes it, and the preamble's one rule, to delete a `--basetemp` folder inside the command that made it, reached no clone, virtualenv or worktree. The operator ruled the same day that the coordinating session removes what its work no longer needs, as part of the skills' rules.
- **Files:** `plugins/orchestration/skills/orchestrate/references/scratch-cleanup.md` (new), `SKILL.md`, `references/brief-template.md`; `plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md`; `plugins/orchestration/skills/initiative-planner/references/operating-rules.md`; `plugins/core/skills/post-task-review/references/effort-weights.md`; `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`; the two `plugin.json` stamps of Orchestration and of Core
- **Affected workflows:** `orchestrate` runs and every brief written from its template, `agent-delegate` delegations and their worker preamble, `initiative-planner`'s wave checks, and the close sequence of a batch in `post-task-review`
- **Adopter action:** none

### INFRA-ADDED: `lint body FILE` reads a pull request's text before it is posted, and reports without blocking
- **What:** a new `lint` target in the support CLI, `lint body FILE [--strict] [--no-attribution]`, never part of `lint all`. It reads one body file and reports each finding by line and class id and never quotes the text: a literal backslash-n outside code (a fenced block or an indented code block), a line of the clone's own body deny list (`info/pr-body-deny-list` in its git folder, which git never tracks and which a linked worktree finds through `git rev-parse --git-common-dir`; a name is matched as the push gate matches one: the letters and digits of entry and text, in NFC and case-folded, with every run of other characters a gap (a hard wrap, spaces, markup, `_`, `-`, `.`, `/`, `@`), the text read as written and with its percent, backslash and HTML escapes decoded, across the lines of one paragraph; an entry of 6 or more letters and digits counts anywhere in a word, a shorter one, and any entry over a gap it does not have itself, only from the start of a word to the end of one), a role or relationship word, with an optional plural, beside a feedback verb in the forms the check lists (a starting list of 8 words and 5 verb families), on one line or in one sentence of a paragraph, and, only with `--no-attribution`, an attribution line (a co-author trailer, or "generated with, by or using" a tool). It is report-only: exit 0 with findings, exit 1 on a finding with `--strict`. It never passes what it could not read: a body file or a list it cannot read, or a git that cannot say where the clone's folder is, exits 2, and no list prints `names: NOT CHECKED (no list at <path>)`, the path relative to the project or as `<git common dir>/info/pr-body-deny-list`, and exits 0, or 2 under `--strict` when there is no finding. The stacked-PR workflow asset names the order for a body you post yourself: write it to a file, lint it, post it with `--body-file`, read it back.
- **Why:** a pull-request body is the one text of a public pull request that nothing in this repository reads before it is public. `AGENTS.md` ("This repository is public") forbids a name, a role or a relationship of anyone who gave feedback in "a tracked file, a commit message or a pull request" and says to scan added lines for role words by hand, and it records that 29 of 96 unpushed commits were rewritten on 2026-11-04 for the same kind of text in commits; a search of `tests/` at `5fbb821b` for `pr view`, `--body-file`, `pull request body` and `pr body` finds no test that reads a body. Run over the 83 non-empty bodies of the repository's 84 pull requests (#1 to #90, from `gh pr list --repo lemmi-ukraine/lemmi-ai-kit --state all --limit 100 --json number,state,body` on 2026-12-16), with the name class not run for want of a list: 13 bodies hold an attribution line (among #19 to #49), 0 hold a role word beside a feedback verb, and 1 holds a literal backslash-n, which is `newline="\n"` inside a code span: the check reads a code span as prose, a limit its docstring states, so that is 1 false positive in 83. The same counts (13, 0 and 1) come out of the build after the first fix round, which widens the role words, verbs and attribution forms and exempts indented code, and again after the second, which matches names as the push gate does and pairs a role word with a feedback verb within a sentence.
- **Files:** `plugins/core/src/lemmi_ai_kit/body_lint.py` (new), `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md`, `tests/test_lint_body.py` (new), `tests/test_program_lookup.py`, `docs/working-on-the-kit.md`, `plugins/core/skills/session-retrospective/scripts/extract_sessions.py` (`KIT_LINT_OPTIONS`); `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`; Core's two `plugin.json` stamps
- **Affected workflows:** a session or person who writes a pull-request body to a file before `gh ... --body-file`, and the stacked-PR workflow asset that `scaffold` seeds into a project; the session extractor's kit-usage pass, which now reads `--strict` and `--no-attribution` as the `lint` parser does, so a `lint body` run is counted under the target `body`; `lint all`, the other skills and the hooks are unchanged
- **Adopter action:** none; the command is optional. A clone that wants its names checked writes one name per line in `info/pr-body-deny-list` under its git folder.

### INFRA-ADDED: Every version tag has its `RELEASE` entry, and a test fails on a tag without one
- **What:** `RELEASE` entries for `1.0.0`, `1.1.0` and `1.2.0`, backfilled under their tags' dates (2026-09-14, and 2026-12-04 for
  both others) at the place in that date's section where the tagged commit's changelog ended; each says what its release held, taken
  from its GitHub release and from the changelog's own entries. A `RELEASE` entry sits under its tag's date, not the date it was
  written. `tests/test_release_entries.py` (new) reads the version tags merged into HEAD
  (`git tag --list --merged HEAD '[0-9]*' 'v[0-9]*'`) and fails on each one with no heading line that starts ``### RELEASE: `<tag>` ``;
  without git, in a shallow clone or with no version tag it fails with "could not measure".
- **Why:** this file says each release tag is named in its own `RELEASE` entry, and nothing checked it: 3 of the kit's 5 version tags
  had none, so a reader could not find where those releases begin.
- **Files:** `CHANGELOG.md`, `tests/test_release_entries.py` (new)
- **Affected workflows:** tagging a release: CI now fails on a version tag whose `RELEASE` entry is missing.
- **Adopter action:** none

### INFRA-ADDED: CI's supply-chain policy is a test, and CI's dependency sync refuses a stale lock
- **What:** `tests/test_ci_workflow_policy.py` (new) reads every workflow under `.github/workflows/` and fails on a
  `pull_request_target` trigger; on top-level permissions other than `contents: read`, or none; on any job-level `permissions:` its
  allowlist (empty) does not name; on an action not pinned as `<action>@<40-hex commit SHA> # v<version>`, the form Dependabot writes;
  and on a `uv sync` without `--locked`. It also fails when `.github/dependabot.yml` drops the `github-actions` or `uv` ecosystem, when
  a `uses:` line of the sample workflow in `docs/sharing-usage-with-a-team.md` loses that pin shape, when it finds no workflow file,
  and on each shape outside its reader that has been tried, a job's steps written as a flow list, an anchor or an alias among them;
  the legal shapes it does not support yet (a local action, a quoted pin, inline permissions, among others) fail too, and the module's
  docstring lists them. One shape passes unseen, and the docstring names it: a `run:` command continued on the lines below is read as
  its first line only, so a `uv sync` written that way escapes the `--locked` check; keep each command on one line. Each check is
  fired at a planted violation: the live file with one change, the live file as its control, or a short input of the test's own where
  no live line reaches the branch (a job that calls a reusable workflow, an unreadable shape, the allowlist).
  CI's sync step is now `uv sync --dev --locked`, so a `uv.lock` that no longer matches `pyproject.toml` fails
  CI instead of being rewritten inside the runner; a local `uv sync --dev` still updates the lock for the contributor to commit.
- **Why:** these rules held by comment only. On 2026-12-15, `pull_request_target`, `actions/checkout@v7` and `permissions: write-all`
  planted in ci.yaml together passed all 17 cases of `tests/test_ci_gates_documented.py`, the only test that read the workflow, and
  on a stale lock CI's `uv sync --dev` exited 0 and rewrote it, where `--locked` exits 1.
- **Files:** `.github/workflows/ci.yaml`, `tests/test_ci_workflow_policy.py` (new), `tests/test_ci_gates_documented.py`, `CHANGELOG.md`
- **Affected workflows:** every CI run, and any change to a workflow, to `.github/dependabot.yml` or to the docs' sample workflow
- **Adopter action:** none

### SKILL-MODIFIED: learning-consolidator no longer creates `.cursor` or `.kiro` rule copies
- **What:** learning-consolidator's PROMOTE_TO_SKILL creates no editor-specific rule file: where the project's AGENTS.md names one as a
  home and the file exists, the consolidator updates it with a pointer of one or two lines to the skill or rule, never a summary.
  `references/cross-reference-targets.md` drops its `.cursor/` and `.kiro/` rows, its extension note, its Cursor rule template and their
  checklist rows, and gains a section, "Editor files a project keeps", that says why the skill still names those paths: Step 2's coverage
  check and `scripts/drain_audit.py` read such files where an older project still holds them, and create none. Phase 6 greps every home
  the project's AGENTS.md names, its table's example row names a home that is not an editor file, and the skill's last "Do NOT" forbids
  creating editor rule files. consolidation-critic's description no longer lists "cursor/kiro thin references".
  - **Upgrading:** existing `.cursor/rules` or `.kiro/steering` files stay, but the consolidator updates one, or checks it for stale
    references, only where your AGENTS.md names it; it no longer creates new ones.
- **Why:** the consolidator asked every adopter for a `.cursor/rules/{skill-name}.md` copy of each skill it promoted, whether or not the
  project used Cursor, and its Phase 6 made those copies completion evidence. Cursor's and Kiro's own pages, read raw on 2026-12-16, say
  that both read AGENTS.md, and Cursor's says that a plain `.md` file in `.cursor/rules` is ignored by its Agents Window and loaded in full
  every session by its Terminal UI. The two consumer projects measured that kept such copies both deleted them in September 2026, after
  7 of one project's 12 had never been edited while its AGENTS.md took 15 commits.
- **Files:** `plugins/core/skills/learning-consolidator/SKILL.md`, `references/consolidation-actions.md`,
  `references/cross-reference-targets.md`; `plugins/core/skills/consolidation-critic/SKILL.md`; `docs/syncing-from-upstream.md`;
  `docs/upstream-sync.toml`; Core's two `plugin.json` stamps
- **Affected workflows:** learning-consolidator's PROMOTE_TO_SKILL, its PROMOTE_TO_RULE cross-reference step and its Phase 6 verification;
  consolidation-critic's description, which decides when it is loaded
- **Adopter action:** none; to keep an existing editor file current, name it as a home in your AGENTS.md

### INFRA-MODIFIED: The scaffold never writes through a link or outside the project, and every write replaces its file whole
- **What:**
  - A file `scaffold` would write (written, overwritten, seeded, or the `.kit-new` copy of a kept hand-off template) is now left alone when its path is a symbolic link, a dangling one included, when it is a hard link, when a parent folder is a link that loops, or when it resolves outside the project through a parent folder that is a link. The report lists each such file, with that reason, in a block of its own, printed last and only when it lists a file; the counts line counts none of them. A hard-linked pair is skipped under both names; of a symlinked pair only the link is skipped, so `--reseed` over a `CLAUDE.md` that links to `AGENTS.md` writes `AGENTS.md` and leaves the link. A parent link that stays inside the project is followed, however its target spells the project folder (in other letter case on a disk that ignores it, say). A path a run would not write is not checked, so a run that writes nothing through a link prints the report it printed before.
  - Every write goes to a temporary file created beside its destination and then replaces it, so a write that fails, or is stopped with Ctrl-C, leaves the old bytes and no temporary file. An overwritten file keeps its permission bits, and a read-only one still stops the run with the system's error. A folder that refuses new files now stops a write the scaffold used to make in place, with the system's error naming the file it was writing, and changes nothing.
  - `kit-setup` names the block and says to report each file to the user, never to retry with `--force` or `--reseed`.
  - **Upgrading:** a project whose `.ai/` folder is a link to a folder outside the project now gets every `.ai/` file listed as resolving outside the project, and none written there; move the folder inside the project, or link to one inside it, to have them written.
- **Why:** `scaffold --reseed` over a `CLAUDE.md` that links to `AGENTS.md`, the layout Claude Code's memory documentation suggests, wrote the kit's `AGENTS.md` and then the rendered `CLAUDE.md` through the link into the same file: both link kinds, run against the released payload, ended with an `AGENTS.md` that imports itself and none of the adopter's lines, while the report said nothing was overwritten. By the same code, a plain run wrote `.ai/` files into a folder outside the project when `.ai` linked there, and a dangling link created its target wherever it pointed.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_scaffold_links.py` (new), `plugins/core/skills/kit-setup/SKILL.md`, `docs/adoption-guide.md`, `docs/working-on-the-kit.md`, Core's two `plugin.json` stamps
- **Affected workflows:** `kit-setup` and every run of `scaffold`, workspace mode included
- **Adopter action:** none, unless the project's `.ai/` folder is a link to a folder outside it: then move that folder into the project, or link to one inside it (see Upgrading)

### WORKFLOW-MODIFIED: One coordinator session runs a large initiative end to end by default
- **What:** the Orchestration pack's default for an initiative of several slices moves from a session per slice to one coordinator session that runs every slice as a sub-agent with its own context. A slice gets a session of its own only for its own approval loop (an approval a rule ties to that session), another host, or the operator's request: `orchestrate`'s description, § 1b and its roster, `agent-delegate`'s cross-session mode, `initiative-planner`'s description and step 3 with its execution-plan template, where a session is now a unit of approval, `product-brief`'s route to the planner, and the root README's card for it. Where the project's isolation rule chooses worktrees (`parallel-session-safety` § 11), a sub-agent that writes may commit in one no other writer uses and run the gates with their output in log files; the coordinator checks it by bounded commands (the tip, `git status`, the changed files against the declared set, the gates' exit codes, a scan of each log), never by reading the whole patch or log, and a fresh reviewer reads the diff; pushes, pull requests and merges stay where they were (`orchestrate` § 1b and § 3, the landing queue of `parallel-session-safety`). A gate, test or diff the coordinator runs itself writes to a log and prints its exit code and at most 20 lines. A filling context no longer means a hand-over: the coordinator divides its context growth by the items each wave returned, moves what grew it to sub-agents, re-reads its checkpoint and git after a compaction and carries on, and hands over to a successor only when it cannot shrink its own growth any more or the operator asks. A brief's report is capped at 200 words, a workflow's result field too, and lists each step done or skipped; the coordinator carries every skipped step into its checkpoint and its next reply. `limit-recovery.md` offers one one-shot continuation per expected reset when the operator says they will be away. The worker preamble lets a coordinator, and only a coordinator, carry on through a compaction. `fan-out-budget.md` § 4, which kept one coordinator as a measured alternative "to be confirmed on a second initiative", records the confirmation. The question limit of `operator-questions.md` is unchanged. This repository's `AGENTS.md` verifies a sub-agent's output against the definition of done by bounded commands and a fresh reviewer, no longer by reading every file it wrote. Adopter action: none; the seeded `AGENTS.md` template is unchanged.
- **Why:** measured on 2026-12-16 over one maintainer machine's transcripts from 2026-12-14 on, forked copies excluded: in two initiatives run by one coordinator whose sub-agents did the work, the coordinator ran 7 test runs and at most one commit while its sub-agents ran 224 and 118 test runs and made the commits, and neither session compacted, over 36 and 12 hours; its context grew by about 10K tokens per sub-agent in one and about 30K in the other, which put over three times as much shell output into its own thread and set no length cap on returns. Two planning sessions that did their parts in their own thread filled their context in under three active hours and were handed over on the operator's ruling, and a coordinator that applied 17 patches and ran 37 test runs itself compacted once. In the heavy coordinators, calls that printed over 5K characters made 76 to 81% of the shell output; a capped return took about 0.5K characters and an uncapped one about 4.9K. A skipped-step report that one coordinator did not relay cost a rerun the next morning. The operator ruled on 2026-12-16 that a sub-agent may commit in a worktree no other writer uses, checked by bounded commands, and that the question limit stays.
- **Files:** `plugins/orchestration/skills/orchestrate/SKILL.md`, `references/fan-out-budget.md`, `references/brief-template.md`, `references/limit-recovery.md`; `plugins/orchestration/skills/agent-delegate/SKILL.md`, `assets/worker-preamble.md`; `plugins/orchestration/skills/initiative-planner/SKILL.md`, `references/execution-plan-template.md`; `plugins/orchestration/skills/parallel-session-safety/references/landing-queue.md`; `plugins/core/skills/product-brief/SKILL.md`; `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` and `CLAUDE.md` (the planner's one-line summary); `git-stacked-pr-workflow.md`, the Core asset and this repository's own copy; `AGENTS.md`; `README.md`; `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`; the two `plugin.json` stamps of Orchestration and of Core
- **Affected workflows:** `orchestrate` runs and every brief written from its template, `initiative-planner` plans and `product-brief`'s route to them, `agent-delegate` delegations and their worker preamble, the landing queue of `parallel-session-safety`, and this repository's own sub-agent rule
- **Adopter action:** none; the seeded `AGENTS.md` template is unchanged

### SKILL-MODIFIED: The extractor's schema reference no longer says that schema 11 moves no count
- **What:** `references/extractor-output-schema.md` and the version comment in `scripts/extract_sessions.py` said that schema 11 "moves no count". Two fixes made within schema 11 on 2026-12-16 do: a forked session's `kitUsage` counts (responses, tokens, tool calls, skill loads) no longer include the records it copied, and a shell error count no longer includes a successful command whose output only quotes an exit code. Both now say that schema 11 renames and removes no key, that from the Core build that carries both fixes these counts are lower, and that they are not comparable with an aggregate made before, and point to the Forked sessions paragraph and the `errorTaxonomy` section. The schema version stays 11 (the version moves with keys, not with counts). Adopter action: none; those counts read higher in an aggregate made before this build: the report template says so for the shell error counts, and `references/kit-usage.md` for a fork's usage ledger record.
- **Why:** the sentence was true when it was written and false once the two fixes landed, and a reader who trusted it would compare a forked session's tokens or the shell error counts across the fixes as if nothing had moved.
- **Files:** `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `scripts/extract_sessions.py` (a comment only); `docs/upstream-sync.toml`; Core's two `plugin.json` stamps
- **Affected workflows:** every `session-retrospective` and `task-learnings` run that compares an aggregate, a report or a usage ledger record made before the build with one made after it
- **Adopter action:** none; those counts read higher in an aggregate made before this build, as the report template and `references/kit-usage.md` say

### SKILL-MODIFIED: The session extractor counts a shell exit code only where it opens the result
- **What:** session-retrospective's `classify_error` counts a shell result as a non-zero exit when the harness marked it `is_error`, as
  before, or when `Exit code N` (N not 0) opens it, after leading whitespace. The same words further in, as in a search of a test file
  or a digest's error line, are output, and a result the harness did not mark is then data. `references/extractor-output-schema.md`
  says what a shell non-zero exit is, and the report template's Pipeline Health says that error counts from this build on are not
  comparable with earlier reports. The schema version stays 11 and no key moves. Adopter action: none; a retrospective that compares
  with a report made before this build says that its shell error counts read higher.
- **Why:** the 2026-12-15 retrospective found 111 shell results (34 on the main thread, 77 in sub-agents, in 22 sessions) counted as
  errors because their text held "exit code N" somewhere; the harness had marked none of them, and none opened with it. In the
  transcript store measured on 2026-12-16, every shell result that opened with `Exit code N` was also marked `is_error`, and no
  unmarked result opened that way, so a real failed call is still counted.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`,
  `references/extractor-output-schema.md`, `references/report-template.md`; `docs/upstream-sync.toml`; Core's two `plugin.json` stamps
- **Affected workflows:** every session-retrospective and task-learnings extractor run: the shell error categories (`runtime-exit`,
  `test-failure`, `build-compile`) and what reads their sum (`agentsWithErrors`, the deep-dive ranks, the digest gate) count no
  result that only quotes an exit code
- **Adopter action:** none; a retrospective that compares with a report made before this build says that its shell error counts read higher

### SKILL-MODIFIED: The close line never says no for the task's lessons
- **What:** `post-task-review`'s `close_state.py` leaves a lessons path out of the task's paths before git is asked: the legacy buffer
  `.ai/learnings.md`, the store `.ai/learnings/` or any path in it, read from the repository root. Passed in `--paths`, such a path is
  never named as uncommitted and never makes the line `no`, and one not written yet is no refusal; a folder passed whole, such as `.ai`
  or `.`, is measured without the lessons in it. A path that only looks like one (`docs/learnings.md`, `.ai/learnings.md.bak`) still
  counts. The line's format and its lessons note are unchanged, and the skill's close step says a session need not pass a lessons path.
  Adopter action: none.
- **Why:** the script's own text says the task's lessons are never a reason to keep a session open, yet a session that listed the lessons
  file got "Safe to close: no" whenever the file held uncommitted lessons: in the kit's 2026-12-15 retrospective 213 of 281 runs listed
  it, and 98 of 115 `no` lines named it.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/SKILL.md`,
  `tests/test_close_state.py`, `docs/upstream-sync.toml`, Core's two `plugin.json` stamps
- **Affected workflows:** `post-task-review`'s close line, and the `Safe to close:` line of every hand-off
- **Adopter action:** none

### INFRA-MODIFIED: The usage counts leave out what a forked session copied from the session it was forked from
- **What:** the session extractor's kit-usage pass skips each user and assistant record that carries Claude Code's `forkedFrom` marker, the copies a fork's transcript starts with. A fork's `kitUsage` (tokens, tool calls, skill loads and their spans, commands and load versions) now holds only what the fork did, and `usage append`, `usage sweep`, `usage table` and the table over a team's files count each copied response, call and load once, in the session it came from. A copy is skipped whether or not the source's transcript is still on disk, so a fork's figures never depend on which other transcripts are left. A copied skill listing still counts as the fork's exposure. The session's other figures, which the retrospective reads (`counts`, `toolsUsed`, `errorsByCategory`), still count the copies. The schema stays 11 and no key changes. Adopter action: none for new records; a fork recorded by an older build keeps its double count until the extractor and `usage append` run on it again under the same task while its transcript is left.
- **Why:** each session is measured from its own file and the table adds sessions up, so every copied response was counted twice. Measured on 2026-12-15 over one maintainer machine's transcripts: 514 counted responses were copies, which put main-thread output 3.39% too high over all transcripts and 12.03% too high for that day alone, and skill loads 2.21% and tool calls 0.73% too high.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `scripts/test_extract_sessions.py`, `references/extractor-output-schema.md`, `references/kit-usage.md`, `references/run-design.md`; `tests/test_usage_forked_sessions.py` (new); `docs/upstream-sync.toml`; `CHANGELOG.md`, `.ai/ai-changelog.md`; Core's two `plugin.json` stamps
- **Affected workflows:** every `session-retrospective` and `task-learnings` extractor run, `usage append` at each hand-off and close, `usage sweep`, and `usage table` with or without team files
- **Adopter action:** none for new records; a fork recorded by an older build keeps its double count until the extractor and `usage append` run on it again under the same task while its transcript is left

### INFRA-ADDED: `tests/resolve_logs_by_date.py` resolves a conflict in a dated log by keeping both sides, or refuses
- **What:** a maintainers' tool in `tests/`, beside `check_staged.py` and `upstream_sync.py`: it ships in no pack, it touches no `.gitattributes`, and a person runs it; it is not a git merge driver. While the merge or rebase is open, `uv run python -B tests/resolve_logs_by_date.py <file>` takes one conflicted `CHANGELOG.md`, `.ai/ai-changelog.md` or `.ai/improvement-hypotheses.md`. Both sides become one run of dated sections, newest first, with git's `ours` above `theirs` under a date both hold. It writes nothing unless the whole result agrees with the three versions in git's index: each date has one heading, and every other line that is not blank stands under its date and its entry (two entries with one title count as one) as often as in ours plus theirs less the base. Otherwise it refuses (exit 1, `REFUSE <code>` on stderr) and the file stays as it was: for an entry that a side edited, renamed, deleted or dated anew inside the conflict, a line both sides added that git kept once, more than one conflict in the file, a side that is not a run of dated sections, dates that repeat or ascend, a conflict that cuts a code fence or has a base part (diff3), text that is not UTF-8 or mixes line endings, and a file with no merge open on it. `.ai/git-stacked-pr-workflow.md` says when to run it. Adopter action: none.
- **Why:** every branch adds entries at the top of these three logs, so merges of one branch into the next often conflict there. Each conflict was settled by hand or with a script written for its own shape, where nobody sees a line that is lost or lands under another date. Of the 130 two-parent merges this change is built on, rebuilt with `git merge`, 82 log files conflict, in 35 of the merges: the tool resolves 76, 70 of them exactly as recorded and 6 with the same lines in another order, and refuses 6.
- **Files:** `tests/resolve_logs_by_date.py` (new), `tests/test_resolve_logs_by_date.py` (new), `.ai/git-stacked-pr-workflow.md`
- **Affected workflows:** merges and restacks of this repository's own branches; no skill, no pack, no adopter
- **Adopter action:** none

## 2026-12-15

### SKILL-MODIFIED: The isolation of parallel writers is the project's rule, and one consumer's details are generalized in the orchestration skills
- **What:** `parallel-session-safety` section 11 no longer forbids every new git worktree. A project writes its isolation rule in its `AGENTS.md`: one worktree per branch, or one checkout, with a declared disjoint file set for each writer in both cases. With no rule written, the default is as it was: disjoint file sets, pinned stack layers, one writer at a time where sets overlap, and no worktree on a session's own initiative. The places that repeated the ban in the Orchestration pack, and `branch-switch` in Core, now point to that section; `session-retrospective` defers to the project's rule and the user; `agent-delegate`'s worker preamble is unchanged, because it already matched the default. The examples that held one consumer's container name, port, file paths, branch names and class names are general now; the rules they illustrate are kept. Some file, script and symbol names in `initiative-cleanup` stay for a follow-up. Adopter action: none: with no isolation rule in your `AGENTS.md` the default is unchanged; to use a worktree per branch, write that rule there.
- **Why:** the ban was one operator's dated rule shipped as everyone's, while another shipped skill offered a worktree as an isolation choice, so an agent read two rules. The names should not have been in a public repository.
- **Files:** Orchestration: `parallel-session-safety` (`SKILL.md`, `references/shared-index-protocol.md`), `orchestrate/SKILL.md`, `agent-delegate/SKILL.md`, `initiative-planner` (`SKILL.md`, `references/roadmap-template.md`), `pr-comment-resolver/SKILL.md`, `stacked-pr-planner/SKILL.md`, `initiative-cleanup/scripts/audit_cleanup_targets.py` (a comment and three docstrings); Core: `branch-switch/SKILL.md`, `session-retrospective/SKILL.md`; `AGENTS.md`; both packs' `plugin.json` stamps
- **Affected workflows:** every workflow that runs parallel sessions or sub-agents: `orchestrate`, `agent-delegate`, `initiative-planner`, `pr-comment-resolver`; and `branch-switch` and `session-retrospective`

### INFRA-MODIFIED: Every pytest run of the kit's own suite names the tests it skipped
- **What:** `pyproject.toml` sets `addopts = "-rfEs --no-fold-skipped"` for pytest, so a run prints one `SKIPPED <node id> - <reason>` line per skipped test and keeps its `FAILED` and `ERROR` lines, where a bare `pytest` printed only a count. `tests/test_skip_report.py` runs the real pytest over a planted file with two skipped tests and one failing test and reads the report, and it fails when a `pytest.toml`, `.pytest.toml`, `pytest.ini` or `.pytest.ini` at the repository root would be read in place of `pyproject.toml`.
- **Why:** CI runs a bare `uv run pytest`, whose last line says how many tests skipped and not which, so a test that stopped running left the job green and no log named it. A configuration key reaches that command and every local run with no change to the CI workflow or to the documents that list the gate commands. On this repository's own suite a run now prints as many `SKIPPED` lines as its last line counts skipped tests.
- **Files:** `pyproject.toml`, `tests/test_skip_report.py`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** none for an adopter: this is the kit's own test configuration. A maintainer's pytest output lists the skipped tests.

### INFRA-MODIFIED: `publish-check` no longer tells the person to discard a dirty or untracked file
- **What:** the remedy text of the working-tree and untracked probes no longer offers `git restore`, `git clean -i` or "delete it". For a dirty
  file the working-tree remedy says to keep it with a commit or, when it is not yours or not ready, to leave it and install or publish only
  from a fresh clone of the commit (`git clone --no-local . <dir>`), never from this checkout, because an install copies the working tree with
  the edit in it. The untracked remedy says to move a file outside the payload only if you wrote it. Exit codes, the ignored-files remedy
  and every other probe are unchanged. A new test forbids the class of discard text in both blocks. Adopter action: none.
- **Why:** in a checkout that several sessions share, a dirty or untracked file may be another session's uncommitted work, which no reflog
  recovers, and the repository's shared-checkout rule says never to restore a path you do not own; a refusal that prints a destructive
  command invites it to be pasted. No incident is recorded in this kit: the evidence is the conflict between the printed text and the rule.
- **Files:** `plugins/core/src/lemmi_ai_kit/publish.py`, `tests/test_publish_remedy_text.py` (new), Core's two `plugin.json` stamps
- **Affected workflows:** `publish-check`, the push gate and the install gate

### CONSOLIDATION: Drain the learnings buffers into the texts that need each lesson (343 entries)
- **What:** most lessons recorded since 2026-11-28 now sit in the step that needs each one; 33 stay in the buffer for a later drain. No command, flag or exit code changes: in the Python files only comments and docstrings did. What an adopter will notice:
  - `spec-driven-dev`: a change-log row may read `delegated (<ruling, date>)` in its Agreed cell, for a `design` change in a class of decisions the reviewer delegated. It goes ahead, it is never written as the reviewer's agreement, and the next reply and the pull request text name it in one plain line; a `scope` change still stops. A change that edits the text of an approved document is never a `detail`. New rules keep an approved spec true when its base moves.
  - `post-task-review`: the `close_state.py` line is printed beside the Step Inventory, or one sentence naming which steps ran, and never stands for the review; the references gain sweeps for wrapped phrases and readers found by concept, and traps in claims, fixtures and gate output.
  - `test-planner` ticks each acceptance criterion against the cases it cites by name, and `plan-critic` lists document shapes that passed every gate while wrong.
  - `orchestrate`: builders in `git archive` exports may have overlapping file sets; the references gain measured token costs, recovery after a usage limit, a reboot or a lost scratchpad, and the limits of background sessions and headless runs.
  - Smaller additions in `task-learnings`, `learning-consolidator`, `session-retrospective`, `test-case-review`, `metric-validity-check`, `ai-improvement-tracker`, `hypothesis-validator`, `kit-setup`, `parallel-session-safety`, `initiative-planner`, `stacked-pr-planner`, `skill-creator` and `python-conventions`, and in the hand-off template.
  - This repository's own maintainers' guide gains the suite's traps, mutants and planted controls, the Mac and Windows shells, git refs and the scan before a push, and its `AGENTS.md` no longer offers ruff's `--force-exclude`, which skips a file the configuration excludes even when it is named by path.
- **Why:** this repository's buffer held 344 entries, 332 of them in no commit on `main`, and a local workspace's buffer 43; a lesson kept there reaches no session. Readers compared the removed entries with their new text: 49 promotions had dropped a clause, 1 had lost its rule, and 7 archived entries still held a rule no text carried; all 57 were corrected. `.ai/ai-changelog.md` has the run's record.
- **Files:** `AGENTS.md`, `README.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `.ai/git-stacked-pr-workflow.md`, the hand-off and overview templates in both copies, the `AGENTS.md` template, and skill files in Core, Orchestration, Skill Authoring and Python; `.ai/ai-changelog.md` lists them.
- **Affected workflows:** spec changes after approval, post-task reviews, plan reviews and test plans, delegated work and waves under usage limits, landings in a shared checkout, and learnings drains. Skills change on the next plugin update. A project's own `AGENTS.md` and `.ai/templates/` change only when someone copies the new text in.

### INFRA-MODIFIED: The README shows team usage sharing, the per-task learnings store and the Codex instruction budget
- **What:** the README's summary of what the kit covers names its local counts of kit use and tokens. "What's new" gains three
  bullets: usage records a team shares in one repository with `usage check` as its CI gate, lessons in one file per task under
  `.ai/learnings/`, and `lint instructions` with lessons that load by place. The usage section names the usage table's Tokens part
  and links the team page.
- **Why:** these landed after the README's December summary was written, so a reader of the README could not find them.
- **Files:** `README.md`, `CHANGELOG.md`
- **Affected workflows:** none at run time.

### RELEASE: `1.3.0`
- **What:** the release tag on `main` once the stacked pull requests merged on 2026-12-14 and 2026-12-15 and this README update
  have merged: kit usage and token figures with team sharing, the per-task learnings store, the Codex instruction budget check,
  the API request collection workflow, the team map's provenance and the domain doc tables, among others. The GitHub release
  `1.3.0` lists them.
- **Why:** an adopter installs a release, and 1.2.0 predates every change above.
- **Files:** none beyond this entry; the release notes link this file and the commits since `1.2.0`.
- **Affected workflows:** all, on the next plugin update.

## 2026-12-14

### INFRA-MODIFIED: The kit starts git by a path found in absolute PATH folders, never by a bare name
- **What:** the 28 starts of `git` in 22 payload files that took the program by bare name now pass the path `find_program` returns: the program in the first `PATH` folder that holds it among those that are absolute and, on Windows, have a drive or a UNC share, where it looks for exactly the file CreateProcess would start for a bare name (`git.exe`, never a `git.bat` or `git.cmd`, which would run under `cmd.exe`); `FileNotFoundError` when no such folder holds it. With `PATH` unset it reads `os.defpath`, as a bare start did. The reference is the new `lemmi_ai_kit/programs.py`, imported by the eight CLI modules that start git; each skill script that starts git, and the hook that reminds a session to read a module's README, holds a copy, except `validate_register.py`, which imports `flow_support.py`'s, because a skill script or a hook imports only the standard library. A missing git takes the handler it took before.
- **Why:** on Windows a program started by a bare name is looked up in the starting process's current folder before `PATH`, whatever `cwd=` says, and the kit's scripts and CLI run from the analysed repository's root, so a `git.exe` that repository held would have started in place of git. Shown by simulation on macOS (an empty or `.` `PATH` entry makes POSIX look a bare name up in the working folder); there was no Windows run. Not covered: a JavaScript CLI's `.cmd` shim can still look up a bare `node` itself, and `find_uv` keeps its own folder rule.
- **Files:** `plugins/core/src/lemmi_ai_kit/programs.py` (new), `checks.py`, `cite_check.py`, `cli.py`, `publish.py`, `service_index.py`, `usage_check.py`, `usage_ledger.py`, `usage_share.py`; `plugins/core/hooks/remind_readme_reads.py`; the scripts of branch-switch, flow-mapping, learning-consolidator, post-task-review, session-retrospective, initiative-cleanup and parallel-session-safety; `tests/test_program_lookup.py` (new), `tests/test_remind_readme_reads.py`; `SECURITY.md`, `CONTRIBUTING.md`; `docs/upstream-sync.toml`
- **Affected workflows:** every skill script and CLI command that runs git; a new start anywhere in the payload must take its program from a resolver, or `tests/test_program_lookup.py` names it

### INFRA-MODIFIED: The session launcher refuses a drive-relative `--cli`, and searches only PATH folders with a drive on Windows
- **What:** `launch_session.py` splits `--cli` by POSIX shell rules in every mode, which drop the backslashes of an unquoted Windows path; a first word left as a drive letter and a colon with no slash or backslash after it is now refused in every mode, with exit 2 and a message that says how to write the path (forward slashes, or double quotes inside the value). `find_cli` searches only the `PATH` folders the CLI package's predicate accepts, so on Windows a folder rooted on the current drive (`\tools`), which Python 3.11 takes as absolute, is no longer searched. The docstring's claim that Claude Code sets `NoDefaultCurrentDirectoryInExePath` is removed: no official Claude Code document says so.
- **Why:** the print mode wrote the mangled word, which names a path relative to that drive's current folder, and on Windows the run and check modes would have started it. Shown by simulation on macOS; no Windows run.
- **Files:** `plugins/orchestration/skills/orchestrate/scripts/launch_session.py`, `tests/test_launch_session.py`, `tests/test_program_lookup.py`
- **Affected workflows:** orchestrate's cross-session launch (`launch_session.py print`, `run`, `check`)

### SKILL-MODIFIED: kit-setup's skill-index offer keeps a project's skills apart and no other pack's lines, and the FAQ says what a plain run may replace
- **What:** kit-setup's Step 3 named only the stubs as the unmarked text it replaces in `AGENTS.md`, while its own table has the `commands` block replace the example command block and says a real rule replaces the italic empty-state line under `### Project rules`; Step 3's prose and Step 4's list now name both. In the skill-index offer, a project's own skills are carried directly below the block under a `### Project skills` heading, not left under the block's subheading for hidden skills, and a line that names any skill in the kit's full catalog is the kit's and is replaced, so a `CLAUDE.md` seeded from a clone of the kit no longer keeps the lines of the packs an installed Core lacks as the project's. The FAQ's answer to "What happens if I run setup again later?" ended "Content outside every marked block is not touched", true of a refresh only; it now says what a plain `kit-setup` run may change, each change shown as a diff and made only on a yes.
- **Why:** an adopter reading either text expected a plain re-run to leave every unmarked line alone; a skill the project listed read as hidden; and on a clone-seeded file the offer kept 20 kit lines that no refresh updated and that the installed Core's `audit-skills` reported as 20 errors.
- **Files:** `plugins/core/skills/kit-setup/SKILL.md`, `docs/faq.md`, `tests/test_checks.py`
- **Affected workflows:** kit-setup (a plain run and a refresh)

### INFRA-ADDED: An opt-in reminder to read a folder's README before editing under it
- **What:** a new `UserPromptSubmit` hook, `remind_readme_reads.py`, off unless `.ai/readme-reminder-hook.json` holds `{"enabled": true}`. When on, and one `git ls-files` call lists a tracked `README.md` below the project root outside `.ai/`, it adds one line to the prompt's context, naming the moment: before editing under a folder that has a README, read it. With no such README, or when git cannot answer, it adds nothing; its registered command exits 0 whatever happens, so it never blocks a prompt. It is registered in `plugins/core/hooks/claude-code-hooks.json`, a hooks file named by `.claude-plugin/plugin.json`, which Claude Code merges with `hooks/hooks.json` and Codex never reads; tests pin both manifests and the four hooks `hooks.json` keeps. Its registered command takes a median of about 29 ms switched off and 36 ms switched on, on the build machine.
- **Why:** a folder's README holds the gotchas of its code only when a session reads it, and nothing reminded a session to. Whether the line raises README reads is measured with the session extractor's README-read counts, and the hook stays only if they rise.
- **Files:** `plugins/core/hooks/remind_readme_reads.py`, `plugins/core/hooks/claude-code-hooks.json`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/README.md`, `README.md`, `SECURITY.md`, `docs/syncing-from-upstream.md`, `tests/test_remind_readme_reads.py`, `tests/test_hook_registration.py`, `tests/test_coherence_followup_wording.py`, `tests/test_printed_commands.py`
- **Affected workflows:** Claude Code sessions in a project that switches the reminder on

### CONV-MODIFIED: A lesson that matters for one folder goes to a home loaded by place
- **What:** the routing rule in `AGENTS.md`, its template and every text that named the README route: a gotcha that matters for one folder goes to a `.claude/rules/<area>.md` file whose `paths` match that folder when Claude Code sessions need it, to the folder's README or a nested `AGENTS.md` when Codex sessions need it too (Codex never reads `.claude/rules/`), and a rule that must hold everywhere stays always loaded; a rule sub-agents must follow still goes to a rules file the spawn prompt names. Before writing a rule, a session lists the files its paths match with `git ls-files -- ':(glob)<pattern>'` and fixes a pattern that lists none. learning-consolidator gains `rule:<path>` as a promotion target, and `drain_audit.py` counts `.claude/rules/` among the homes. A Claude Code session that read a file under a rule's paths loaded the rule, and one that edited elsewhere did not (checked from both sessions' transcripts).
- **Why:** each one-folder rule written into the always-loaded file costs every session context, wherever it works.
- **Files:** `AGENTS.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, learning-consolidator's SKILL.md, `references/consolidation-actions.md`, `references/analysis-report-template.md` and `scripts/drain_audit.py`, consolidation-critic's SKILL.md, task-learnings' SKILL.md and `references/learnings-format.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/learnings.md`, `tests/test_drain_audit.py`
  - **Upgrading:** the routing bullet of an AGENTS.md seeded from an older template sits outside kit-setup's marked blocks, so it keeps the README route; copy the template's routing bullet to take the new one.
- **Affected workflows:** task-learnings' routing of a lesson; learning-consolidator's promotions and drain audit

### INFRA-ADDED: lint instructions measures the always-loaded file against Codex's byte budget, and this repository raises its budget
- **What:** `lint instructions`, a new lint target that `lint all` runs, reads the project root's `AGENTS.override.md`, else `AGENTS.md`, and reports its bytes, the budget and where it comes from (`project_doc_max_bytes` in `.codex/config.toml`, tracked or not, else Codex's default 32,768), the line where the budget ends and every `#` heading from that line on, with a note when the file is over; it exits 0, or 2 for the root's file or the config it cannot read (a global file it cannot read is a note). The global file in `$CODEX_HOME`, else `~/.codex`, gets a bytes line of its own and spends none of the project's budget, as Codex loads it. This repository now tracks `.codex/config.toml` with `project_doc_max_bytes = 65536`, so a Codex session that trusts it receives the whole of `AGENTS.md` (47,909 bytes; at the default the budget ended on line 333, inside "The CI gates", and the eight sections after it never arrived). A `project_doc_max_bytes` of 0, which Codex reads as no project instructions at all, is reported as a budget of 0. kit-setup's report step runs the check after it writes `AGENTS.md` and reports the size, the cut line and the project-rules heading's line; when the rules fall past the cut it names both remedies (the config line for a trusted project, and moving one-folder rules into place-scoped files) and moves nothing. Not yet checked in a Codex session: the build machine has no Codex CLI.
- **Why:** Codex reads instruction files only up to its byte budget, so the rules past the cut never reached a Codex session in this repository.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `cli.py`, `.codex/config.toml`, kit-setup's SKILL.md, `docs/working-on-the-kit.md`, `docs/adoption-guide.md`, `tests/test_lint_instructions.py`, `tests/test_checks.py`, `tests/test_learnings_store.py`
- **Affected workflows:** kit-setup; `lint all`; Codex sessions in this repository that trust it

### INFRA-MODIFIED: Lessons go to a store of one file per task, and every reader reads it beside the legacy buffer
- **What:** a session's lessons go to `.ai/learnings/<slug>.md`, its task's own file (or `.ai/learnings/<YYYY-MM-DD>-<topic>.md` for a session with no task), in the entry format `.ai/learnings.md` already uses.
  - **`learnings-file`**, a new subcommand, prints the file a session writes and creates it exclusively when it is new: the task's file, or the first free part file `<slug>--2.md` to `<slug>--9.md` when that one holds an uncommitted change or git cannot say. task-learnings' Step 5 asks it once, at the session's first lesson; when it refuses, the lesson goes into the hand-off or the close report.
  - **Every counting reader** lists `.ai/learnings.md`, then every top-level `.ai/learnings/*.md` but `README.md`, sorted by path, and counts a `### [` heading outside a code fence as an entry, reading lines as the lint does (a leading byte-order mark dropped; CRLF or a lone CR ends a line, and no other character does): `lint learnings` and its `--list-entries`, the drain nudge and the drain gate, learning-consolidator's `buffer_table.py` and `drain_audit.py`, and `usage lessons` with the usage report. Two more read the store their own way, in the same line model: post-task-review's close-state line counts one task's lessons (its files `<slug>.md` and `<slug>--<n>.md`, and the legacy buffer's entries whose Context opens with the slug), and the hand-off lint's `Lessons:` check looks each title up in the whole store. A test holds the counters to one count, and these two to the fixture's construction, on fixtures that carry those line shapes. `usage lessons` and the usage report keep rules of their own, because their ledger keys a lesson by its date and heading: an entry whose title has no real date, or no text after the date and whitespace, or that sits above its file's first `## ` heading, is not recorded, and one date and heading held in two files is one record. A `### ` heading without `[`, or one inside a fence, is no longer counted by `--list-entries`.
  - **A file that cannot be read** makes `lint learnings` and `--list-entries` print NOT CHECKED and exit 2 (`lint learnings` exits 1 when a finding also fails), and so does a dangling link where the buffer, the folder or a store file should be, and the skills that read that count take the exit as a count they do not know.
  - **A drain** keys each lesson by `<path>: <title>`, re-reads each store file just before it writes, deletes a store file only when every entry in it was planned, and audits a snapshot directory exported from the restore point; the drain gate guards every store file as it guarded the buffer.
  - **kit-setup** seeds `.ai/learnings/README.md` for a new project and no longer seeds `.ai/learnings.md`; a project's existing buffer is left byte for byte, `reseed` included.
  - **Upgrading:** nothing to migrate: the legacy buffer is read beside the store until approved drains empty it. Two lines of an AGENTS.md seeded from an older template still send lessons to `.ai/learnings.md`: line 2 of the completion checklist ("append to `.ai/learnings.md`") and the second bullet of "Learnings system" ("it appends to the `.ai/learnings.md` intake buffer"). While either stays, `lint learnings` names its line, as a note and not an error: "still sends lessons to .ai/learnings.md, which only drains now". The template's new lines are in `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`.
  - **Rolling back:** lessons already in `.ai/learnings/` stay on disk and in git, but an older release does not read them: its lint, nudge, gate and drain see only `.ai/learnings.md`. A later upgrade reads them again.
- **Why:** with one shared `.ai/learnings.md`, a session could not commit its lessons while a peer held uncommitted lines in the same file, since a pathspec names the whole file. Five hand-offs from 2026-11-29 to 2026-12-01 met it, and two of them parked their lessons in a draft instead of recording them. A file per task removes that contention across tasks and branches; part files cover two sessions of one task.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `cli.py`, `scaffold.py`, `usage_commands.py`, `usage_report.py`, `assets/manifest.toml`, `assets/ai/learnings/README.md`, `assets/templates/AGENTS.md`; `plugins/core/hooks/gate_learnings_drain.py`, `nudge_learnings_drain.py`; learning-consolidator's `buffer_table.py`, `drain_audit.py`, SKILL.md and `references/consolidation-actions.md`; post-task-review's `close_state.py` and SKILL.md; task-learnings' SKILL.md and `references/learnings-format.md`; consolidation-critic's SKILL.md; the skills and docs that named `.ai/learnings.md` (session-retrospective, ai-changelog, analyze-logs, branch-switch, hypothesis-validator, spec-driven-dev, initiative-cleanup, initiative-planner, orchestrate, parallel-session-safety, scout-review, stacked-pr-planner, skill-researcher; `AGENTS.md`, `CLAUDE.md`, `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, `plugins/core/README.md`); `docs/upstream-sync.toml`; their tests, among them the new `tests/test_learnings_store.py`, `test_learnings_file.py`, `test_lint_learnings_store.py` and `test_legacy_buffer_instructions.py`
- **Affected workflows:** task-learnings at every close; learning-consolidator's drain and consolidation-critic; post-task-review's close line; session-retrospective's intake reads; kit-setup for a new project; the drain gate and drain nudge hooks; `usage lessons` and the usage report

### INFRA-ADDED: A team that opts in shares its members' usage records in one repository, checks every change to them in CI, and reads them in the usage table
- **What:** a team that writes `share = true` in its team repository's `.ai/kit-usage.toml` shares its members' kit-usage records there. `usage append`, `usage lessons` and `usage sweep` now end with a share (`usage_share.py`): each copies the ledger records of this UTC month and the month before that the team repository does not hold yet, byte for byte, into one new file, `.ai/team-usage/<YYYY-MM>/<YYYYMMDD>T<HHMMSS>Z-<event>-<8 hex>.jsonl`, written whole under a temporary name and then linked to its name, so no file is ever replaced, and prints one `usage share:` line per team repository. It writes nothing unless git would track the file, leaves out the records the team's check would refuse, and turns every failure into a printed line that changes neither the run's own lines nor its exit code. The team repository is found from the run's folder (`usage_team.py`): the folder itself, or the tracked location of a team map whose workspace holds it; when two such folders opt in, nothing is shared and a line names them. `usage table` reads the team files of every folder of the table that opts in as one more source and counts every record once across machines (equal copies once, conflicting session copies left out); its Coverage part prints one line per team source and one line of this machine's records that no team folder holds, and a `.ai/kit-usage.toml` with no `mandated` key now reads as the kit's default list. A new subcommand, `usage check --project DIR --base REF` (`usage_check.py`), is the team's CI gate: it reads git alone, writes nothing, and takes no change under `.ai/team-usage/` but an added team file of valid records, so it finds, for example, a file changed, deleted, renamed or retyped, a stray or temporary file, a line the ledger's gate refuses, a date after its file's time, a file dated more than an hour after its commit, and an added session record that conflicts with one the folder holds; it exits 0 with no finding, 1 with a finding and 2 when it could not measure. `close_state.py` reads `Safe to close: no` while a team usage file near the task's repository is uncommitted. The new `docs/sharing-usage-with-a-team.md` is the team lead's page: what to tell the members first and that the team repository must be private, the `.gitignore` lines, the layouts and their limits, the CI job (pinned actions, a pinned kit commit kept at the release the members install, full history, and a push step that fails when the default branch was rewritten), protecting the job, and the `.gitattributes` and `.gitignore` files the check does not judge, with code owners, the branch-protection settings and the host plans that offer them, what each finding means, removing records, and stopping. `references/kit-usage.md` gains a Sharing with the team section and the team lines of Coverage, and `docs/working-on-the-kit.md`'s `usage` row names `check` and its exit codes.
- **Why:** each member's ledger stays on that member's machine and git never tracks it, so a team that works across several repositories saw none of its own numbers, and nothing would have shown whether a member's records were complete or were changed later. Sharing reuses the runs that already write the ledger, so no member takes a new step; the shared folder only grows, one new file per run, so two members' pull requests never touch one file; and the check makes a change to past records, or a record no kit would write, visible in the team's CI. Records carry no person field and the table ranks no one: the commit that adds a file is its only provenance. Every project that does not opt in, this repository included, shares nothing.
- **Files:** `plugins/core/src/lemmi_ai_kit/usage_team.py`, `usage_share.py` and `usage_check.py` (new), `usage_ledger.py`, `usage_commands.py`, `usage_sweep.py`, `usage_report.py`, `cli.py`; `plugins/core/skills/post-task-review/scripts/close_state.py`; `plugins/core/skills/session-retrospective/references/kit-usage.md`; `docs/sharing-usage-with-a-team.md` (new), `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `CHANGELOG.md`; `tests/test_usage_team.py`, `tests/test_usage_share.py` and `tests/test_usage_check.py` (new), `tests/test_usage_report.py`, `tests/test_close_state.py`, `tests/test_printed_commands.py`
- **Affected workflows:** in a project whose team repository holds `share = true`: `task-learnings`' `usage append` at every hand-off and close, `session-retrospective` Phases 6 and 7 (the sweep, the table and `usage lessons`), and `post-task-review`'s close line; in every other project the runs, the table and the close line are as before but for three changes: the close line reads no and names an uncommitted team usage file it finds near the task's repository, whatever the opt-in; a `.ai/kit-usage.toml` with no `mandated` key reads as the kit's default list; and a `share` that is not a boolean makes `usage append`, `usage lessons` and `usage sweep` each print one `usage share:` line that says so; no SKILL.md changes; a team that opts in adds the CI job and the host settings its page describes

### INFRA-MODIFIED: The plugin listings say what each pack does and carry discovery keywords, and the README shows December's additions
- **What:** each pack's Claude `plugin.json` gains `keywords` (Claude Code's discovery tags) and a description that names what the pack does; each Codex `plugin.json` carries the same keywords and description, with a matching `interface.shortDescription` and `longDescription`; the Claude marketplace's description names the kit's workflows, and each of its plugin entries gains a `category`, `tags` and the pack's new description. No manifest states a count. The README gains a What's new section, three workflow cards (an API request collection, a team map, the kit's own usage), `test-case-review` and a release-readiness branch in its stages diagram, a weight check in the post-task-review flow, a diagram of where the team map lives, two rows in its comparison with a prompt library, and the drawn flows of four more workflow cards, with a release check for them in `docs/working-on-the-kit.md`.
- **Why:** the Claude manifests carried no `keywords`, and the listings described packs in the kit's own words ("Source planning, ownership and parallel research workflows") rather than in the terms a developer looks for. 32 changelog entries were dated after 2026-12-05, the README's last rework, and the README named neither Bruno nor the usage ledger on any line. No search or traffic data exists to measure the effect of either change.
- **Files:** `README.md`, `.claude-plugin/marketplace.json`, `plugins/{core,orchestration,research,skill-authoring,python}/.claude-plugin/plugin.json` and `.codex-plugin/plugin.json`, `docs/working-on-the-kit.md`, `docs/authoring-a-pack.md` (its manifest examples gain `keywords`, which it had called Codex-only), `CHANGELOG.md`
- **Affected workflows:** none at run time. The packs' listings in Claude Code's `/plugin` and Codex's plugin directory change, and every pack takes one new build stamp, so a plugin update fetches each.

### INFRA-MODIFIED: The usage commands read the mandated-skills file and the ledger only when each is a regular file, and a deeply nested mandated-skills file no longer stops `usage table`
- **What:** `usage table` reads `.ai/kit-usage.toml` only when it is a regular file, a link to one followed: a FIFO or a device in its place is never opened and the Mandated skills part reads not measured, "not a regular file", with no default list in its place; a folder there still reads not measured in the system's own words. A file nested deeper than `tomllib` follows now reads not measured as a file that does not parse. The ledger reader opens `.ai/usage/ledger.jsonl` only when it is a regular file: anything else in its place (a FIFO, a device, a folder) is a ledger that cannot be read, "not a regular file", on each command's existing path for one: `usage table` lists that folder's ledger as one that could not be read, `usage lessons` skips and counts a child folder's, and `usage append` and `usage lessons` refuse to write to their own with their own line. A folder in the ledger's place now reads "not a regular file" where it read the system's "Is a directory".
- **Why:** Opening a FIFO for reading waits for a writer for ever, so a FIFO at either path made `usage table`, `usage lessons` with a learnings buffer, and `usage append` hang. A `.ai/kit-usage.toml` of about 1 KB of nested arrays (500 levels, measured on Python 3.11.18) raised `RecursionError` out of `usage table`, which ended with a traceback instead of the table.
- **Files:** `plugins/core/src/lemmi_ai_kit/usage_report.py`, `plugins/core/src/lemmi_ai_kit/usage_ledger.py`, `tests/test_usage_report.py`, `tests/test_usage_ledger.py`
- **Affected workflows:** `session-retrospective` (its `usage table` step), `task-learnings` (its `usage append` and `usage lessons` steps); `usage sweep` reads the ledger through the same reader

## 2026-12-13

### INFRA-MODIFIED: The usage table prints the ledger's token figures in a Tokens part, between Context tables and Coverage
- **What:** `usage table` gains a Tokens part between Context tables and Coverage, read and printed by a new module, `usage_tokens.py`, from the token figures and load versions the session records already hold. The part prints its denominators (sessions with token figures, measured without them, not measured, token figures not read and, when a ledger could not be read, ledgers that could not be read, each by its folder's label), then four tables over the sessions with token figures: by thread and model, the responses, output (of which thinking), fresh input, which is input and cache writes (of which the 1-hour cache write), and cache read, each model key printed whole; each skill's spans, by registry id or else by name, with the median output, fresh input and cache read per span (the lower middle value of an even count; under 5 spans, "n of 5, too few for a median"), and, beneath a skill whose plugin those sessions loaded in two or more versions, a row per version, `mixed` and `version not recorded`; each Workflow kind's runs and figures; and each task's sessions and figures, `unattributed` holding only the sessions with no task slug in the window. Every order is fixed and no figure moves a row; no cell adds cache read to another column, or two models' figures in the by-thread-and-model table; nothing prints a price, a session id or a path. Fixed lines under the tables say what the numbers mean, and the line on what a version row means prints only beside one. A session whose newest record was written before the extractor counted tokens has no figures: it counts among the sessions measured without them, never as 0, and a window where no session has them reads not measured. The other six parts print as before. `references/kit-usage.md` gains a Tokens row in its reading guide, says how a session recorded before token capture reads, and its ledger paragraph says the Tokens part prints sums and per-span medians of the figures; `references/report-template.md` lists the part among the table's; the `usage table` help text names it.
- **Why:** since the extractor's schema 11 the ledger holds each session's tokens by thread and model, skill span and Workflow kind, and nothing printed them, so where tokens go could not be read in the retrospective that already prints the use counts of the same window. The figures are easy to misread: in the window the kit's token research measured, cache reads were 97.3% of all tokens and measure context length times turns, a skill's span holds the work the skill started, and models are priced apart. So the part shows output and fresh input before cache read, keeps cache read in its own column and models apart in the by-thread-and-model table, gives medians per span and no total per skill, and says under the tables what the figures do not mean.
- **Files:** `plugins/core/src/lemmi_ai_kit/usage_tokens.py` (new), `plugins/core/src/lemmi_ai_kit/usage_report.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/skills/session-retrospective/references/kit-usage.md`, `plugins/core/skills/session-retrospective/references/report-template.md`, `tests/test_usage_tokens.py` (new), `tests/test_usage_report.py`, `CHANGELOG.md`, `docs/upstream-sync.toml`
- **Affected workflows:** session-retrospective Phase 6, whose usage table, pasted under Skill Effectiveness, gains the Tokens part, and every `usage table` run; the extractor, the ledger and the sweep are unchanged, and no SKILL.md changes

### INFRA-ADDED: The team map records which values are the kit's and the files they came from, and the lookup and the workspace scan say when those files change
- **What:** `service-index` with `--write` writes a third block into the map file, `.ai/team-map.md`: the provenance block (`workspace-provenance`). It records, for each service, the values of its row that are the kit's, and the stamp:
  - its source files at that write (a `tsconfig.json` only beside a `package.json`);
  - a SHA-256 digest of each file read for a value, which for a `package.json` and the root `AGENTS.md` and `README.md` covers only the parts the kit reads;
  - what the write could not read.

  **Writes.** In the map-file layout a later write still keeps every value the team wrote, while a value the kit recorded as its own follows its source:
  - a changed declaration is rewritten;
  - one no source declares any more is removed;
  - an interface a source newly declares is added to Produces;
  - a cell the team clears is filled again.

  The dry run lists each rewrite, removal and added interface under `kit values changed`, which the team lead's yes approves; a cell the team cleared shows its new value in the table. The old layout, the run that moves the table into the map file, and a service with a source the run could not read keep the fill-only rule.

  **The lookup.** `team-map` prints, below the table and the file it read, one `freshness <service>:` line per printed service: `unchanged`, `changed since read` with the files, or `unknown` with its reason. Then it prints one sentence on what freshness cannot see. Its exit codes are unchanged.

  `changed since read` means a file the kit read has changed, not that a value has. An edit inside a Routes section of a root `AGENTS.md` or `README.md`, or to the root `package.json`'s `scripts.test`, reads so until the next write. A prose-only edit of a root `AGENTS.md` or `README.md`, outside the first `Test command:` line that gives one and its Routes sections, reads `unchanged`.

  **The workspace scan.** `spec-check --workspace` without `--spec` judges each service the same way:
  - a Major `changed-since-read` finding for a service whose files changed;
  - exit 2 when no finding is left and a service's freshness could not be measured, with `--write-baseline` writing nothing then;
  - a row whose folder is not in the workspace is left out and reported as `row-without-folder`.

  **A broken block.** A provenance block the kit cannot parse stops a write, naming its line, and deleting the block lets the next write start over. The way back with `--in-agents-md` removes the block with the map file.

  **Reading files.** The readers now find a root file by the text of its name. That ends a Windows-only reading of a differently cased root `readme.md` or `makefile` (not run on Windows; the readers now compare names, which ends it by construction). A file named like a source that is no regular file, a named pipe say, is never opened.
- **Why:** A value the kit wrote looked like the team's, so a changed declaration, a version bump say, was reported and never written. Nothing told a session whether the files a row came from had changed since the map was written.

  Update every member's kit before the first `--write` with this one: an older kit's way back stops at the provenance block.

  Checked on real data before release: four repositories, two of which had direct commits on their main lines to replay, 38 commits (1 and 37), each replayed as a write at its parent and a lookup at the commit. With the first stamp (whole-file digests, and every `tsconfig.json` listed), 7 commits read `changed since read` and 6 of them changed no value: edits to a `package.json`'s dependencies or to scripts other than `test`, prose in a root `AGENTS.md`, a `tsconfig.json` moved by a folder rename. With the stamp narrowed to the parts the readers take, 1 commit reads `changed since read`, the one that changed a value. None was missed, and every service written read `unchanged` right after its write.
- **Files:** `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `plugins/core/skills/kit-setup/SKILL.md`, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `plugins/core/skills/spec-driven-dev/references/multi-service.md`, `plugins/core/src/lemmi_ai_kit/accepted_findings.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/provenance.py`, `plugins/core/src/lemmi_ai_kit/service_index.py`, `plugins/core/src/lemmi_ai_kit/spec_check.py`, `plugins/core/src/lemmi_ai_kit/workspace.py`, `tests/fixtures/three-service/.ai/team-map.md`, `tests/test_accepted_findings.py`, `tests/test_brief_check.py`, `tests/test_provenance.py`, `tests/test_service_index.py`, `tests/test_spec_check.py`, `tests/test_team_map_lookup.py`
- **Affected workflows:** kit-setup's workspace mode; the team-map lookup that spec-driven-dev's multi-service reference runs before it classifies a task; `spec-check --workspace` in a team's CI, which can now exit 1 for a changed service and 2 for freshness it could not measure

### INFRA-MODIFIED: The session extractor counts each response's tokens once, by thread, model, skill span and Workflow kind, and the plugin version of each skill load
- **What:** the session extractor (schema 11) counts, inside `sessions[].kitUsage`, the tokens of each API response once per session, at the first record of its `message.id`: `tokens` by thread and model key (the model name with each pricing flag, `speed`, `service_tier` or `inference_geo`, that differs from its default appended after a `:`), as `responses` and seven buckets that never overlap and add up to the response's four API quantities (`input`, `cacheWrite5m`, `cacheWrite1h`, `cacheWriteOther`, `cacheRead`, `outputThinking`, `outputOther`); `spanTokens` beside each skill's `spans`, one list per quantity; `tokens` in each Workflow kind, over the agents of its runs, a run that only a resume names included and the agents of a run no Workflow result names under `unnamed`; `loadVersions`, the plugin and plugin version that each skill load's base-directory line names; and `notCounted.unreadableUsage`, the assistant records whose usage could not be read. `tokens` and `loadVersions` are written for every session the pass reads, `{}` when empty, so an older aggregate or ledger record without them reads not measured, never 0. The `usage` subcommand's `append` and `sweep` copy the new keys into each session record with no code change; the usage table prints none of the figures, and its Coverage line of records not counted names `unreadableUsage` when a record carries it. `references/extractor-output-schema.md` documents the keys, the rules and the ledger gate's size limit (about 2,200 skill spans a session), and `references/kit-usage.md` says what a session record now holds.
- **Why:** the usage ledger counted no tokens, while token figures had already moved a kit decision, each measured once, by an untracked script, over transcripts Claude Code deletes after 30 days by default. Claude Code writes one response as several records that repeat its usage, so a sum over records overstated every quantity by 1.97 to 2.85 times in the measured window; counting each response once gives figures a reader can sum, and the ledger keeps them from the first session it records. Tokens also bind: the same window held 52 usage-limit stops in 3.3 days, 34 of them in Workflow agents.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`, `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `plugins/core/skills/session-retrospective/references/kit-usage.md`, `tests/test_usage_ledger.py`, `tests/test_usage_report.py`, `docs/upstream-sync.toml`
- **Affected workflows:** every session-retrospective and task-learnings extractor run (`aggregate.json` reads schema 11), the `usage` subcommand's `append` at every hand-off and close and its `sweep` (each session record carries the token figures and load versions), and the usage table's Coverage line of records not counted; a reader of an older aggregate or ledger record takes its token figures as not measured, never 0

## 2026-12-12

### INFRA-ADDED: Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger
- **What:** each `[[skills]]` row of `manifest.toml` gains an `id` (`LAK-S` plus three digits) and an `aliases` list, the file gains a `[[commands]]` row per subcommand of the support CLI (`LAK-C` ids) and a documented `[[retired]]` table, and `manifest.py` validates them and looks any name, alias or namespaced name up to its id. The session extractor (schema 10) emits `sessions[].kitUsage`: Claude Code tools by thread, skill loads by source with a span per load, the skills listed as available, support-CLI runs by subcommand (with `lint` per target), skill-script runs, shell programs and Workflow runs by kind, the Claude Code versions seen, what it could not count, and a top-level `unmeasured` list. A new `usage` subcommand records those counts per task in `.ai/usage/ledger.jsonl` (`append`, at every hand-off and close; `lessons`; `sweep`, for the sessions no hand-off or close recorded) and prints the usage table (`table`). `lint learnings` notes an `Entity` id the registry does not hold. `task-learnings` counts at every hand-off and close and records its lessons' entities; `session-retrospective` sweeps and prints the table in its report.
- **Why:** sub-agents made 67% of the tool calls in the measured window and no count saw them, and none of 318 lessons named the entity it was about, so which skill or command to fix, merge or retire could not be read from evidence. The ledger is append-only, locked against two writers, checked against git before every write, and holds counts, dates, event kinds, kit ids, entity and tool names, task slugs, session ids and version strings only, never message text or a path, and no command argument but the one word a `lint` run names as its target; low use is never a reason to retire on its own.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `manifest.py`, `checks.py`, `cli.py`, `usage_ledger.py`, `usage_commands.py`, `usage_report.py`, `usage_sweep.py`; `plugins/core/skills/session-retrospective/scripts/extract_sessions.py` and its tests, `references/extractor-output-schema.md`, `references/kit-usage.md`, `references/report-template.md`, `SKILL.md`; `plugins/core/skills/task-learnings/SKILL.md` and `references/learnings-format.md`; `docs/working-on-the-kit.md`, `docs/authoring-a-pack.md`, `CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `.gitignore`, `docs/upstream-sync.toml`, `tests/test_registry_ids.py`, `tests/test_usage_ledger.py`, `tests/test_usage_report.py`, `tests/test_checks.py`, `tests/test_printed_commands.py`
- **Affected workflows:** `task-learnings` Steps 0 and 5, `session-retrospective` Phases 6 and 7, `lint learnings`, the pack-authoring steps (a skill row now needs an `id`), the session extractor's output; an adopter's git project records nothing until it ignores `.ai/usage/`

## 2026-12-11

### WORKFLOW-MODIFIED: The review's weight at a stop is computed by a script, and the close line works on git-ignored paths
- **What:** `post-task-review` gains `scripts/review_weight.py`. `start` records a task's start (the time, every worktree of each repository with its HEAD, the tip of every branch and tag, every stash entry, the entry names of each workspace folder) in the main worktree's `.ai/tmp/review-starts/<slug>.json`, never replacing a record without `--force`; `check` prints the paths that changed since, from git's NUL-separated output (status in each recorded worktree, each recorded HEAD diffed against the working tree, every branch or tag that moved or is gone, every commit on any branch, tag, stash entry or worktree HEAD that the recorded tips did not hold, and every commit a worktree's HEAD reflog recorded after the start (a fetch's commits do not count), a worktree added since, a file git is told to hide, a recorded workspace folder's new, removed or later-modified entries); `start` always records the current repository, refuses `--force` while the record shows changes, and needs `--record` for a bare repository or a submodule; `check` ends with `Close weight: light` (exit 0), `full - ...` (exit 1) or `full - could not measure: ...` (exit 2). Only exit 0 is light. `references/effort-weights.md` section 3 defines the light close: Step 9, the checkpoint and the close line, with Steps 0 to 8 and `task-learnings` at the task's close, which always runs every step. SKILL.md, `task-learnings`, the seeded `AGENTS.md` template, this repository's `AGENTS.md`, the README entry and the lines of `spec-driven-dev`, `flow-mapping`, `orchestrate` and `initiative-planner` (with its roadmap template) that say the review runs at every completion event now name the weight. `close_state.py` names a task path that git ignores in its notes and still runs git status over it (a staged change of an ignored path counts), where it used to exit "could not measure".
- **Why:** The 2026-10-29 consolidation parked a lighter weight (decision A18) until a script could define it. A trial computed it by hand from git commands and its audit script read echoed labels as paths; the main session's review and learnings output was at least 21.2% of its output (measured 2026-12-09 and 2026-12-10); and a fresh reader found ten Majors in the first design (a committed rename into an allowed folder, commits on a branch no worktree had checked out, a workspace scope the caller could omit), now closed. How many stops qualify is not measured: the hypothesis entry measures it. A project seeded earlier keeps its `AGENTS.md`: copy the two lines in the template (checklist item 1 and the first bullet of "Post-task review") to take the new wording, and the `Safe to close:` line of the hand-off template (`.ai/templates/handoff.md`), which says a git-ignored path is still measured.
- **Files:** `plugins/core/skills/post-task-review/scripts/review_weight.py`, `plugins/core/skills/post-task-review/scripts/close_state.py`, `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/post-task-review/references/review-checklist.md`, `plugins/core/skills/post-task-review/references/fresh-context-review.md`, `plugins/core/skills/task-learnings/SKILL.md`, `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/flow-mapping/SKILL.md`, `plugins/orchestration/skills/orchestrate/SKILL.md`, `plugins/orchestration/skills/initiative-planner/SKILL.md`, `plugins/orchestration/skills/initiative-planner/references/roadmap-template.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `.ai/templates/handoff.md`, `AGENTS.md`, `README.md`, `tests/test_review_weight.py`, `tests/test_close_state.py`, `docs/upstream-sync.toml`
- **Affected workflows:** `post-task-review` at every hand-off, gate report and precondition stop; `task-learnings` timing; every session that writes a hand-off; the close line of a task whose paths git ignores

### WORKFLOW-MODIFIED: A research fan-out is capped at four owners and opens with a decision line
- **What:** `parallel-deep-research` sizes a broad question at 4 owners (it said 5 to 10 or more), asks the operator before using more, lets an owner carry several related angles and, when they cannot be grouped into 4 owners and no operator can answer, passes the planner only the angles the decision depends on most and lists the rest as coverage caveats, opens the planner and owner prompts with `Decision: ...` as their first line (both prompt templates gain the slot), hands the planner the owner count, and keeps a follow-up wave and a verification wave inside a run of at most 6 agents, the planner and the owners counted with them. `research-source-planner`'s sizing table and `references/assignment.md` carry the cap of 4 owners, and `orchestrate`'s `references/fan-out-budget.md` says so. There is no pilot owner: the planner assigns every source first and all owners start in one message, so the usage window is read before they start.
- **Why:** The budget the entry below adds to `orchestrate` binds a coordinator's own fan-outs, but a coordinator that runs this skill follows the skill's sizing, so its 5 to 10 owners would have stood. `references/assignment.md` already called about 3 to 5 parallel owners settled practice.
- **Files:** `plugins/research/skills/parallel-deep-research/SKILL.md`, `plugins/research/skills/parallel-deep-research/references/orchestration.md`, `plugins/research/skills/research-source-planner/SKILL.md`, `plugins/research/skills/research-source-planner/references/assignment.md`, `plugins/orchestration/skills/orchestrate/references/fan-out-budget.md`, `docs/upstream-sync.toml`
- **Affected workflows:** `parallel-deep-research`, `research-source-planner` (also used on its own before a hand-rolled fan-out), `orchestrate`'s budget; a research run that needs more than 4 owners or more than 6 agents now stops to ask or lists what it left out

### WORKFLOW-MODIFIED: Reviews and fan-outs get a budget, a batch closes in one order, and the seeded AGENTS.md carries a reply rule
- **What:** `post-task-review` gains `references/effort-weights.md`: the order a batch is checked and closed in (one review per patch, the gates once on the first integrated tree, one cold read of the whole batch, the gates once on the frozen tree, outward texts last), two independent blind readers for a code patch of 300 or more changed lines (a starting value), one reviewer handed the diff for a fix round (two blind readers for the fix rounds of such a large patch, read together), and one more reader for a script that acts on a remote. Its `references/fix-rounds.md` gains a section 4: an outward text (a pull-request body, a runbook) is written after the freeze, from facts a command generated, read once, and a second round that still finds a Major stops and hands the operator the open findings. `orchestrate` gains `references/fan-out-budget.md`: a `Decision:` line first, one pilot agent, at most 6 agents a run (the pilot, one wave of up to 4, one writer, counted even when it runs later; a second wave needs the operator's word), Sonnet for jobs that re-derive a claim by command and Opus for judgment, a planted control in each claim check. The seeded `AGENTS.md` gains a short section, "Replying to the user": the status lines `Done:`, `Left:` and `Needed from you:` (after a report or STOP that a skill prescribes), 150 words unless asked for more, and the `Safe to close:` line `close_state.py` prints, never typed by hand. `post-task-review`'s SKILL.md gains one pointer and `orchestrate`'s three (sections 1b, 2 and 3), its cap sentence now reading `no account-wide number and no account-wide default cap` and its line for read-only workers no longer saying `fan out freely`, as the two `initiative-planner` templates now say for the cap; both SKILL.md files keep their line count.
- **Why:** In a measured two-day window (2026-12-09 and 2026-12-10), 69.0% of workflow output tokens went to reviews and research fan-outs and 90.0% ran on Opus; a research run used a median of 8 agents (13 runs) and the last reply before an owner turn a median of 205 words (141 replies). A replay of past reviews of the kit's own patches found that on one state of a large patch one blind reader recovered two of four known Blocker and Major findings and two readers three of four, and that on a state whose findings came from a fix-round review, two whole-code readers recovered none of three; that is why a large code patch gets two readers and a fix round gets the diff. A follow-up found that one reader handed the diff of three fix rounds recovered one of the three known findings, and that each round was under the 300-line trigger, so the fix rounds of a large patch also get two readers. A lighter weight for a stop that changed no shipped file is not part of this change.
- **Files:** `plugins/core/skills/post-task-review/SKILL.md`, `plugins/core/skills/post-task-review/references/effort-weights.md`, `plugins/core/skills/post-task-review/references/fix-rounds.md`, `plugins/orchestration/skills/orchestrate/SKILL.md`, `plugins/orchestration/skills/orchestrate/references/fan-out-budget.md`, `plugins/orchestration/skills/initiative-planner/references/roadmap-template.md`, `plugins/orchestration/skills/initiative-planner/references/execution-plan-template.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `docs/upstream-sync.toml`
- **Affected workflows:** `post-task-review` (a batch's close and its fix rounds), `orchestrate` (fan-outs and reviews), `initiative-planner`'s plan templates (one sentence on the cap), and every project seeded after this release, which gets the reply rule; a project seeded earlier keeps its `AGENTS.md` and takes the rule by copying the section "Replying to the user" from the template

### INFRA-MODIFIED: The skill scripts join the lint, format and type gates, each gate naming by file what still fails it
- **What:** `pyproject.toml` no longer keeps `plugins/*/skills` out of ruff and basedpyright. basedpyright's `include` gains `plugins/core/skills` and `plugins/orchestration/skills`, and each gate has a list that names, one file per entry, the skill scripts, hooks and skill test modules that still fail it (basedpyright's `exclude`, `[tool.ruff.lint] exclude`, and a new `[tool.ruff.format] exclude` that also keeps the skills' Markdown out of the formatter), each list headed by a comment saying which entries are data and which are debt. A new test in `tests/test_type_check_surface.py`, one parameter per gate, asks each gate which shipped scripts it reads, by the gate's own report on a planted copy, and fails when a script is kept out by anything but an entry equal to its path, when a named script passes its gate, or when an entry names a file that is gone. The three QA checkers' strict type errors are fixed with no behaviour change (casts after `isinstance` guards, a `Mapping` parameter, a cast on `sys.stdout`), the six QA files are formatted by `ruff format`, and a test row shows a leak-check input whose `format` is `1.0` is still refused. `AGENTS.md`'s rule on what the gates leave out, `CONTRIBUTING.md`'s type-check paragraph and commit-hook section, and `docs/working-on-the-kit.md`'s section on checking a skill script say what the lists do. The optional commit hook still format-checks a file named only in the format list, because ruff 0.16.7 does not apply that list to a file read from standard input.
- **Why:** the tracked Python files under the skills were outside all three CI steps, so a type, lint or format defect in a shipped script reached nobody until a person noticed; planted in each checker, a defect of each kind now turns its gate red, and the same defect in a named file leaves it green. The clean-up of the files that still fail (most of the strict type errors, in the skill test modules and two older scripts) is left for a follow-up change, and each gate's list names exactly what remains.
- **Files:** `pyproject.toml`, the three QA checkers, the release-readiness and test-case-review test files, `tests/test_type_check_surface.py`, `tests/test_check_staged.py`, `AGENTS.md`, `CONTRIBUTING.md`, `docs/working-on-the-kit.md`
- **Affected workflows:** `uv run ruff check .`, `uv run ruff format --check .` and `uv run basedpyright`; the commit hook's check of a staged skill script

### INFRA-MODIFIED: A test fails when a Python file is neither type-checked nor named as left out
- **What:** `tests/test_type_check_surface.py` (marker `whole_surface`) lists every tracked `.py` and `.pyi` file twice (git's list and a filter of every tracked file), runs basedpyright once on a planted copy of every tracked path with `pyproject.toml` beside them, and fails when a file is in no class: neither analysed, nor named in `[tool.basedpyright] exclude`, nor exempt by a named reason; a planted control must be reported before the verdict is read, and a plant test shows it catches a file outside every root and one in a dot-folder. `plugins/core/hooks` joins basedpyright's `include`; the two hooks with type errors are named in `exclude` as debt. `CONTRIBUTING.md`'s type-check paragraph says the checked folders are `include` less what `exclude` names.
- **Why:** basedpyright checked `plugins/core/src` and `tests` only, so the four hooks were unchecked and nothing said so; at the base the census found 164 tracked Python files, 4 of them in no class (the four hooks). With the change: 120 checked, 43 excluded, 1 exempt, 0 in no class.
- **Files:** `tests/test_type_check_surface.py` (new), `pyproject.toml`, `CONTRIBUTING.md`
- **Affected workflows:** `uv run basedpyright` (two hooks more), the suite and its `whole_surface` run

### SKILL-MODIFIED: test-case-review's resume and re-check rules read one way, and its checker gains a removed state and --locate
- **What:** resuming a closed or partly answered review runs gate mode into a new file and compares its marker with the export the comments were posted from (each piped to `--hash -`), says which it is, quotes the gate's `state:` and `verdict:` lines, names what moved since the Recheck, and neither re-runs Step 8 for the answers nor asks for a `Choice`; "older" and "newer" mean the two files' modification times; the resume's re-read has one scope, stated in `references/gate.md`; rows 2 to 4 of the Resume table are told apart by reading the draft. A case its author deleted is checked `removed`, a new `recheck_states` key that needs the person's `Choice` like a changed row and marks the findings that cite it as changed in the export (the export format is unchanged); **a team's own copy of the vocabulary made before this change exits 2 with C3 until it adds `removed` to `recheck_states`.** A case in a file ends at the next heading of its level or a higher one, and the report's Scope records how the cases were sliced; shared case-side text inside the reviewed file is marked by its own section, so an edit elsewhere in the file no longer sends every case that uses it back for review. The checker's `--locate "<location>"` prints the words or the token a leak line's location names in the part piped to it, so a hit's words are no longer counted by hand; a location the text does not hold is the new cannot-measure condition C12.
- **Why:** the first real resume of a closed review (2026-12-06) took the closed row and passed the gate, and showed where the text was unclear, contradicted itself or cost work: the export was called current only because the gate had just rewritten it, "older" and "newer" were undefined, no state fit a case deleted after the review, an edit anywhere in a file would have sent back every case that uses its shared fixtures, and a leak hit's words were counted by hand. Shown by tests that fail without the change and by mutants of the checker's new rules; not yet shown on a real resumed review, which is still owed.
- **Files:** `plugins/core/skills/test-case-review/SKILL.md`, its `references/gate.md`, `checker.md`, `intake.md`, `coverage.md`, `suite.md` and `report-format.md`, and its `scripts/check_case_review.py`, `scripts/test_check_case_review.py` and `scripts/vocabulary.json`
- **Affected workflows:** test-case-review's resume, re-review, Step 8 and leak check; a team's own vocabulary copy

### SKILL-MODIFIED: release-readiness's and test-case-review's comments state their reasons plainly
- **What:** 67 comment and docstring lines in release-readiness's checker and test file and in test-case-review's test file stated their reason by an id of the plan they were built from, and six more named a review round or a plant label of the build; each now states the reason itself. The two release-readiness files leave `tests/test_spec_check.py`'s `EXEMPT_SKILL_SCRIPTS`, so the repository's id scan now covers them; test-case-review's test file keeps its entry for the format's own `D-<n>` test data. Comments and docstrings only: each file's syntax tree, docstrings aside, is unchanged.
- **Why:** a reader of the shipped skill cannot open the plans those ids name, and an exempt file is one the repository's id scan (`tests/test_spec_check.py`, `test_no_shipped_module_cites_an_id_of_the_plan_it_was_built_from`) cannot see.
- **Files:** `plugins/core/skills/release-readiness/scripts/check_release_readiness.py`, `plugins/core/skills/release-readiness/scripts/test_check_release_readiness.py`, `plugins/core/skills/test-case-review/scripts/test_check_case_review.py`, `tests/test_spec_check.py`
- **Affected workflows:** none at run time

### SKILL-MODIFIED: release-readiness counts a criterion with a team's own Kind as unknown
- **What:** only `criterion` and `trigger` are read as a row's Kind: a Kind a team adds to its copy of the vocabulary is still accepted by the structure check, but the row counts once, as a criterion, and its State is not read, so it lands on the `unknown: state not read` line and the outcome cannot be go on it. `references/report-format.md`'s Kind cell and `references/checker.md` say so; a test plants a team's own Kind with State `met`.
- **Why:** `references/checker.md` promised that a key a team adds never passes, yet with a vocabulary copy that added `gate` to `criterion_kinds`, a row of Kind `gate` and State `met` gave `outcome (provisional): go` and was counted under neither criteria nor triggers.
- **Files:** `plugins/core/skills/release-readiness/scripts/check_release_readiness.py`, its test file, `references/checker.md`, `references/report-format.md`
- **Affected workflows:** release-readiness structure and gate mode on a report whose vocabulary copy adds a Kind

### SKILL-MODIFIED: requirements-review and release-readiness name the shipped vocabulary `vocabulary.json`
- **What:** the two checkers show the vocabulary file beside the script as `vocabulary.json` on the standard-error scan line, as test-case-review's already did, and a parity test runs the three checkers and compares their scan lines. The comment above that branch in all three checkers, and the scan-surface item of the three `references/checker.md`, now say which C3 lines name a file: one about a file that cannot be read as JSON or has no `vocabularies` object names the file by the path the checker opened, the shipped file's full path included; any other names the list it is about.
- **Why:** the full path names the machine's folders, a home folder among them, and only one of the three copies had been changed (pull request #48). The C3 sentence the two others would have copied said every C3 line names the failed file; measured on seven kinds of vocabulary failure in each checker, four name the list instead. What the checkers print is unchanged.
- **Files:** `plugins/core/skills/requirements-review/scripts/check_report.py`, `plugins/core/skills/release-readiness/scripts/check_release_readiness.py`, `plugins/core/skills/test-case-review/scripts/check_case_review.py` (the comment), the two test files, the three `references/checker.md`
- **Affected workflows:** requirements-review and release-readiness structure and gate mode (their standard-error scan line)

### SKILL-MODIFIED: The QA checkers write their export with LF line ends on every system
- **What:** requirements-review's, release-readiness's and test-case-review's checkers write the gate-mode export with `newline="\n"`, so the file is the same bytes on Windows as on macOS and Linux, and each skill's `references/checker.md` says the export is UTF-8 JSON with LF line ends on every system. Each skill's tests run its checker in a child process whose text layer writes CRLF, as Windows' does, and check that the export holds no CR byte; a parity test runs the three checkers that way and compares their exports.
- **Why:** `write_export` called `Path.write_text` with no `newline` argument, and the post-task review of the test-case-review follow-ups measured on a Windows machine that every export the gate wrote had CRLF line ends, matching the LF fixtures only once the line ends were normalised. The fix is shown by the simulation on macOS and Linux, not by a run on Windows.
- **Files:** `plugins/core/skills/{requirements-review,release-readiness,test-case-review}/scripts/` (each checker and its test file), the three skills' `references/checker.md`
- **Affected workflows:** the three QA skills' gate mode with `--export`

## 2026-12-10

### SKILL-MODIFIED: initiative-cleanup moves a retired spec's terms and data sources tables out, as it does a diagram
- **What:** initiative-cleanup's retirement sweep (`references/retirement-sweep.md`, "Before a shipped spec is deleted") now names a terms or data sources table that exists only in the spec, beside a diagram: it is moved, brought up to what was built, to the project doc it explains, or dropped on purpose, and the report names each one and which of the two happened. The sweep's own summary, the SKILL.md pointer to that section, and the plan and completion-report fields of `references/output-templates.md` (now "Spec-only diagrams and domain tables") say the same.
- **Why:** Under the `delete` choice for shipped specs, or with none recorded, a spec is deleted once its work ships, after only its decisions, changes and diagrams are copied out; a terms or data sources table that a spec drafted and no project doc holds yet would have gone with it. This is the other half of the terms and data sources tables in spec-driven-dev's `human-docs.md`, and lands with them.
- **Files:** `plugins/orchestration/skills/initiative-cleanup/SKILL.md`, `plugins/orchestration/skills/initiative-cleanup/references/retirement-sweep.md`, `plugins/orchestration/skills/initiative-cleanup/references/output-templates.md`, `plugins/orchestration/.claude-plugin/plugin.json`, `plugins/orchestration/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `initiative-cleanup` (the retirement sweep and its plan and report)

### SKILL-MODIFIED: A project's durable docs get a terms table and a data sources table
- **What:** spec-driven-dev's `references/human-docs.md` gains two table kinds that no status table holds, each under its own "As of" line and planned as a row of the spec's Documentation Impact table: a terms table (term, meaning here, not to be confused with, decided by) and a data sources table (datum, source of truth, copies, written by), with how each stays current, an orders example of both, and the rule that "decided by" and "written by" name the code, and that a table copying an enum or a catalogue is generated from it or checked by a project test. "Not to be confused with" is filled from a search of each repository the spec touches, `git grep -n -i -w -F` for the word and its plural and `git grep -n -i -F` for its spellings in code names, naming each other meaning with the file or symbol that carries it. The guide's opening, its Implementation and Retirement rows and the "How: diagrams and tables" heading now cover tables as well as diagrams.
- **Why:** In one consumer project, 7 of 38 domain bugs came from a word with two meanings and 13 from the wrong record taken as a datum's source, and its flow maps held the answer for only 3 and 4 of them: a term or a datum spans several flows, so it needs a home of its own in one copy. In the kit's trial (Sonnet, the kit exported from before its first multi-service commit, asked for a spec's vocabulary of "workspace" and "lane"), the table as first written found 1 of the 4 other senses of "workspace" the kit's files carry; with the search sentence, 4 of 4 and 3 of 3 for "lane". An agent told only to define every term found 2 of 4 and 3 of 3, so the table's value is its durable home more than its shape (one run per arm).
- **Files:** `plugins/core/skills/spec-driven-dev/references/human-docs.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** `spec-driven-dev` (the Documentation Impact table, Medium and Large), `post-task-review` Step 7a, which checks that table's rows, and `initiative-cleanup` at retirement

### SKILL-MODIFIED: A flow map is linked from its module's README and carries a staleness check
- **What:** flow-mapping's section F has the mapper link each map from the README of each module that owns its files, one line naming the map and its triggers, and propose that line in the report when the README is outside the declared output paths. The map template's Provenance gains a last bullet, "Staleness check": from the repository root, `git log {commit SHA}..HEAD -- {owned files}` lists the commits that changed an owned file after the pin, and `git status --porcelain -- {owned files}` the owned files changed and not yet committed; output from either means re-checking the rows that cite those files.
- **Why:** The template said onboarding documentation points at the map, but no step wrote that pointer, so a map was found only by an agent that already knew to look, and a README line is what reaches small work, which runs no doc search. A map recorded the commit it was pinned at with no way to see whether its owned files had changed since; the one consumer project with flow maps had written both pieces itself. On the validator's conformant fixture with the bullet added, the provenance and tone checks print nothing and exit 0, and the same copy with a banned word planted in the bullet exits 1 at its line.
- **Files:** `plugins/core/skills/flow-mapping/SKILL.md`, `plugins/core/skills/flow-mapping/assets/flow-map-template.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `flow-mapping` (section F, and the Provenance of every new map), and any agent that draws on a module README before a task

### SKILL-MODIFIED: The requirements guide gives 403, not 401, when a signed-in user does not own the resource
- **What:** spec-driven-dev's `references/requirements-guide.md` changes its example scenario to "Access to another user's session" ending `403 Forbidden`, the Gherkin pattern of adversarial question 1 to `403` (`404` where the resource's existence must stay hidden; `401` only for a caller who is not signed in), and the worked checklist to match. The guide's one remaining `401` is that exception.
- **Why:** 401 asks the caller for credentials, and a caller the server knows and refuses gets 403 (RFC 9110, sections 15.5.2 and 15.5.4). Every spec written from the example inherited the wrong denied outcome, and test-planner harvests it as an expected result. How often it cost something is not measured: no local spec had an ownership scenario.
- **Files:** `plugins/core/skills/spec-driven-dev/references/requirements-guide.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `spec-driven-dev` requirements, and `test-planner`, which harvests their scenarios

### SKILL-MODIFIED: Workspace setup asks once whether the project's services use an API request collection
- **What:** kit-setup's workspace mode gains one optional question after the kit is set up at the tracked location: use an API request collection for this project's services, yes or not now. On a yes it writes one line below `### Project rules` of the tracked location's `AGENTS.md`, outside every kit marker and in place of the empty-state line, naming the tool and the default folder `docs/api-collection`, with a reason that the line applies to every service that has no line of its own; on "not now" it writes nothing and the question returns at the next run. It writes nothing into a service repository and runs no service's code. `human-docs.md` gains the rule that reads it: the service's own `AGENTS.md` first, and only a service whose own file gives "no line" falls through to the tracked location's, whose line then counts as the service's own with its folder read relative to the service's repository root; a folder that does not exist counts as a folder without `opencollection.yml`. A pointer in the kit-setup skill and an item in the adoption guide's list of questions complete it.
- **Why:** a service turned the collection on by hand-writing one line in its own `AGENTS.md`, nothing in setup mentioned it, and setup never writes into a service, so a project of N services needed N hand edits in N repositories to apply one decision. A trial on a scaffolded workspace copy ran each scenario with planted controls (a planted write into a service changed the hash, a planted record fired the scan), and two fresh cold readers each refuted a claim planted false and decided every situation as intended, after the first found gaps that were fixed.
- **Files:** `plugins/core/skills/kit-setup/references/workspace-mode.md`, `plugins/core/skills/kit-setup/SKILL.md`, `plugins/core/skills/spec-driven-dev/references/human-docs.md`, `docs/adoption-guide.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` in workspace mode, and `spec-driven-dev` where an agent reads where a project records a request collection.

### SKILL-MODIFIED: The Bruno recipe no longer runs a branch nobody has reviewed
- **What:** in `bruno-collection.md`, "Runs by agents" and "Secrets": an agent never runs a collection on a branch no person has reviewed; it says so, stops and asks a person to review it first. The no-credential run that the next entry of the same day had hardened is removed, with its login-shell check, its question about other exported tokens and the rule that steps 1 to 6 apply to it. The steps stay as a guard for a branch a person did review, and a credential still never goes into a startup file as plain text.
- **Why:** three fresh read-only readers found 4, 8 and 8 gaps in the steps that guarded that run, and the run only proved that the endpoints answer. A list of steps an agent follows is not a security boundary; not running the branch is. Ruled by the operator on 2026-12-10.
- **Files:** `plugins/core/skills/spec-driven-dev/references/bruno-collection.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `spec-driven-dev`, where an agent runs a project's Bruno collection. A project that followed the earlier text no longer has a no-credential run to follow.

### SKILL-MODIFIED: The Bruno run steps close the gaps three fresh readers found in how a credential could leave
- **What:** in `bruno-collection.md`, "Runs by agents" and "Secrets": a run with no credential also checks the login shell, because the CLI starts it with `-ilc` and copies every variable the session lacks, and the person is asked about any other exported token; a startup file never holds a credential in any form. Step 1 runs before every run, from the repository root, opens only request files, `folder.yml` and `opencollection.yml`, reads a tracked file's changed lines with `git diff`, and names any other file (an environment file, a `.env`, a key, an `.npmrc`) without opening it. A `.env` file, git-ignored or not, stops the run until the person deletes it. Step 4 records a hash of the tracked diff and the untracked files before the run, and step 6 compares it, because the status line reads the same after a second write; the person restores a changed file and rotates its credential, and the agent never diffs it. `<base branch>` is defined as the branch the work merges into.
- **Why:** the steps had been read only by readers who knew the earlier findings. Three fresh read-only readers found 20 gaps (4, 8 and 8) by which a credential could reach the conversation, another host or a committed file, or a check gave a wrong answer that read as safe; 18 were closed and 2 were not adopted, one of them a claim that did not reproduce. One gap was an error an earlier fix had introduced. Each finding was re-checked against the text, and each new command ran on scratch files before it was written. The text stays a guard for a branch you trust, not a security boundary, and the readers' counts have not fallen to zero.
- **Files:** `plugins/core/skills/spec-driven-dev/references/bruno-collection.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `spec-driven-dev`, where an agent runs a project's Bruno collection. A project that already follows the recipe re-reads steps 1, 2, 4 and 6.

### SKILL-MODIFIED: A repository can keep one Bruno request collection, and removed endpoints get a row in API Changes
- **What:** spec-driven-dev's `human-docs.md` gains a "Request collections" section. A repository that keeps one API request collection records it as one line under `### Project rules`, naming the tool and the folder, with the duty on the next line. A spec then plans each request it adds, modifies or removes as a Documentation Impact row, after searching the folder for the endpoint's method and path. A new reference, `bruno-collection.md`, holds the recipe for the `bruno` tool: a bootstrap with `@usebruno/cli` pinned to 4.4.0; upkeep by hand in the same pull request; localhost runs in a subshell, with credentials only on a branch the session would run anyway, after reading what the branch changed, with headers and bodies left out of the report; secrets only through `{{process.env.NAME}}` in the environment file, which requests reach through a variable such as `{{token}}`; and the rules a project's own drift test follows, host and variable rules included. post-task-review's sample matrix names the collection in its routes rows, its endpoint branch and its example. The design template's API Changes comment now asks for removed endpoints too. A project that records no line sees only that comment change.
- **Why:** QA and agents had no maintained way to call a changed endpoint. A collection made per spec duplicates requests and dies with the spec, and the most common endpoint change is a Small task with no spec. Every command in the recipe ran on 2026-12-10 against a synthetic service, the export with `uv run` as its Python, and the recipe stays marked untried until a pilot on a real service reports.
- **Files:** `plugins/core/skills/spec-driven-dev/references/bruno-collection.md` (new), `plugins/core/skills/spec-driven-dev/references/human-docs.md`, `plugins/core/skills/post-task-review/references/doc-impact-matrix.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/design.md`, `.ai/templates/design.md`, `docs/upstream-sync.toml`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `spec-driven-dev` (the Design step and its row search), and post-task-review Step 7b in a project that uses the sample matrix. A project seeded earlier keeps its old `.ai/templates/design.md`: copy the new API Changes comment by hand, because `scaffold --force` would overwrite every locally modified managed file under `.ai/`, not only this one.

### INFRA-MODIFIED: A changed hand-off digest names the newer notes of the same task
- **What:** When `lint handoffs <note> --check-digests` finds a document that changed since the note recorded its digest, it also names each note in `.ai/handoffs/` of the note's `Task:` slug whose file name carries a later date, latest date first, and then those of the note's own date. A file name orders days, not the notes of one day, so notes that share a date are listed by name. With none, it says how many hand-offs it read; when the note has no single valid `Task:` line, its file name opens with no date, or the folder cannot be listed, it says it could not look and why. A note of the task is matched by its file name, `<YYYY-MM-DD>-<slug>.md` or `<YYYY-MM-DD>-<slug>--<part>.md`; no other note is opened, and the folder is shown as `.ai/handoffs`, never resolved. The exit code, the verdict line and the digest summary line are unchanged, and a run with no changed document prints none of these lines. parallel-session-safety's hand-off table says what the check now names, and to compare the `Written:` lines of notes that share a date.
- **Why:** On 2026-12-10 a session followed an older note's Continue line while three later notes of the same task existed and the session that wrote the newest was already on its next step. The older note's digest check failed on two changed documents, which stopped a literal follower, but nothing in the failure named the later notes. In the kit's own hand-off folder at 16:15 that day, 22 of 25 tasks had more than one note, and 73 of 98 notes shared their file-name date with another note of their task, so a note of the same day is named too.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_handoff_digests.py`, `plugins/orchestration/skills/parallel-session-safety/SKILL.md`
- **Affected workflows:** picking up a hand-off that records a digest (parallel-session-safety's pick-up, agent-delegate's step 3, the hand-off template's first precondition).

### SKILL-MODIFIED: The session extractor counts the shell commands a project's `.ai/rule-actions.json` forbids, and this repository lists four
- **What:** session-retrospective's extractor, at schema version 9, adds `ruleActions` to each session's `knowledgeUse`, beside `homeReads`: for each rule, on the main thread and in the sub-agents apart, the `Bash` and `PowerShell` calls whose text runs a command the rule forbids, with up to two redacted samples. The rules come from `.ai/rule-actions.json` in the folder the extractor is started from, read once per run; each has an `id`, its `source`, a `match` pattern, an optional `unless` pattern and `rootOnly`. A rule reads each simple command of a call as the shell reads it, through the shell parser the home reads already use (its words, quotes removed): `match` starts at the first word, so a quoted argument, a comment or the body of a heredoc or here-string never starts a match; `unless` is searched in that simple command alone; and a call counts at most once per rule. A root-only rule counts a command only where it runs inside the folder the extractor is started from, whose `.ai/` holds the rule file, placed from the record's `cwd`, the moves before the command and git's own `-C`; a command whose place is not known is tallied apart as `unlocated`, beside the count and never in it. An absent file reads `not-configured` (the digests print "not configured"), and one that cannot be read or is not in the format `not-counted` ("not counted"), each with its reason and never 0; a rule whose pattern does not compile is not counted alone, named. Both digests print each rule's counts in their Knowledge use section, the report template's Knowledge use row in Pipeline Health carries each rule's count, and task-learnings' Step 0 names them. No v8 key is renamed or removed, and no exit code or error category moves. The kit ships no rule list; this repository's own file lists four rules of its `AGENTS.md` (a commit with no `--` pathspec, `git clean -fd` or `-fdx`, `uv run` with no `PYTHONDONTWRITEBYTECODE=1`, `pytest` with no `--basetemp`), each root-only.
- **Why:** A rule works only when sessions stop doing what it forbids, yet a rule nobody follows looked the same in every report as one that works. These counts show, per session and per rule, whether the main thread and its sub-agents still run what the project's rules forbid, so a retrospective or a task's close can see which rule is not followed. The extractor change of 2026-12-03 left them out because they read quoted text as commands; they now match only from the first word of each simple command the shell parses, so quoted text, a comment or a heredoc body never starts one. A root-only rule counts against the folder the extractor is started from, not the session's first `cwd`, because a session started in a parent folder that holds several repositories would otherwise count, as inside, commands run in any of them. A count can miss a shape or take one in, and the schema reference names several (an `export` earlier in the call, a quoted ` -- `, a `--` after a redirect, a script or an alias); the bytecode rule adds one by its letter: `uv run --no-project python -B ...`, the shape the kit's own skills print, counts against it, though `-B` already stops bytecode in that interpreter. It stays counted, because the rule asks for the prefix on every `uv run` and a process that interpreter starts does not inherit `-B` as it inherits the environment variable. The landing's measure, each rule's counts on two ended sessions of this repository's own work set beside a second instrument's, with the run time, is in `.ai/improvement-hypotheses.md` beside the hypothesis these counts serve.
- **Files:** `.ai/rule-actions.json` (new; this repository's own, not shipped), `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py` (its plan ids now read as plain statements), `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `plugins/core/skills/session-retrospective/references/report-template.md`, `plugins/core/skills/task-learnings/SKILL.md`, `tests/test_spec_check.py` (the extractor's tests leave `EXEMPT_SKILL_SCRIPTS`), `docs/upstream-sync.toml` (the session-retrospective and task-learnings notes), Core's `plugin.json` files
- **Affected workflows:** every session-retrospective and task-learnings extractor run (`aggregate.json` reads schema 9; in a run started from a folder with no `.ai/rule-actions.json`, each Knowledge use section of a digest gains one line saying the rule actions are not configured, and every digest's closing note now speaks of the rule counts too); session-retrospective's Pipeline Health, where a window built before version 9 reads "not measured" for the rule counts; task-learnings' Step 0

### INFRA-MODIFIED: audit-skills says what it does when a project has no skills folder
- **What:** the `audit-skills` help text, `docs/working-on-the-kit.md` and `docs/authoring-a-pack.md` say that an empty `.claude/skills/` still has `CLAUDE.md`'s index checked (a ghost listing there is a MAJOR finding, so `--fail-on major` exits 1), while a project with no `.claude/skills/` at all runs no check and exits 2; a test plants a ghost listing with no folder beside an empty-folder control. The 2026-12-04 entry's Why line below is corrected in place: a `0 finding(s)` from a run with no skills folder licenses nothing. The code is unchanged.
- **Why:** the help text said a finding exits 1 "even when no skill folder was found", which no run does, and no test covered that case, so the wrong claim lasted two review rounds. Running the registration check with no folder was measured and not taken: from a Core-only payload it reports optional-pack and other vendors' skills as ghost listings.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py` (help text), `tests/test_cli.py`, `docs/working-on-the-kit.md`, `docs/authoring-a-pack.md`, both changelogs (the corrected line)
- **Affected workflows:** reading `audit-skills --help`; gating on `audit-skills --fail-on`

### INFRA-MODIFIED: new-pack writes the pack's README and prints every registration step the suite needs
- **What:** `new-pack` writes `plugins/<pack>/README.md` from a new template file, `plugins/_template/PACK_README.md`, and prints nine registration steps instead of six: four of the old texts now name what the suite requires (a Codex entry's `policy` and `category`; each `[[skills]]` entry's `profile`, `invocation` and `summary`; each sync row's `direction`; no `pack_for_profile()` edit), then the pinned kit-origin set, the Core dependency for a pack that needs it, and Core's re-stamp. `docs/authoring-a-pack.md` lists the same steps.
- **Why:** a pack registered by exactly the six printed steps failed the suite twice (no pack README, the pinned set) and left `publish-check` blocked until Core was re-stamped. Measured on 2026-12-10 at `fd67fe4`: a pack registered by exactly the printed steps left the full suite with 0 failures, `publish-check` passed and `audit-skills --fail-on major` reported 0 findings.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/_template/PACK_README.md` (new), `plugins/_template/README.md`, `tests/test_cli.py`, `docs/authoring-a-pack.md`, `docs/working-on-the-kit.md`
- **Affected workflows:** authoring a pack with `new-pack`

### INFRA-MODIFIED: building a wheel refuses with its reason
- **What:** a build hook, `hatch_build.py`, registered in `pyproject.toml`, raises `WheelRefused` for any non-editable wheel build of the package; the editable install `uv sync --dev` makes is unchanged. A test builds the wheel offline from uv's cache and expects the refusal.
- **Why:** `uv build` made a wheel of `plugins/core/src/lemmi_ai_kit` alone, holding none of the 43 shipped skills, so the installed package's `list` exited 2 and its skill audit checked nothing. Nothing publishes the wheel; the kit ships as a plugin. Dropping the wheel table, which a 2026-08 review proposed, breaks `uv sync --dev`; shipping every skill in the wheel works but adds a registration site per pack and copies every skill into each development environment, so the build refuses instead.
- **Files:** `hatch_build.py` (new), `pyproject.toml`, `tests/test_wheel_build.py` (new), `docs/working-on-the-kit.md`
- **Affected workflows:** `uv build` in this repository (it now refuses); `uv sync --dev` is unchanged

### INFRA-MODIFIED: The hand-off lint reads the status word from the Status line, notes a clock time with no derivation, and blanks comments in linear time
- **What:** `lint handoffs` reads a note's status word from the first non-blank line of its `## Status` section (after an optional `**Status:**`, with optional bold around the word) instead of passing whenever any allowed word appears anywhere in the section, and names the word it found. A new report-only NOTE, beside the count note, asks for `date` or the file whose mtime it is when a line holds a clock time (`H:MM` or `HH:MM`) and no backtick span; every line that starts with `Written:`, the `Lessons:` line, the Orchestrator summary, fenced and commented lines, placeholders and number pairs inside a larger token are left alone. HTML comments are blanked by one `str.find` scan (`checks.blank_html_comments`, which `cite-check` now calls too) in place of the pattern `<!--.*?-->`.
- **Why:** `**Status:** done - shipped` passed beside a line saying the build is not blocked (reproduced); times typed from memory were wrong within the hour, and the lint asked for a count's derivation but not a time's (on 93 local hand-offs, 83 lines in 48 notes would draw the note; the template and the worker stub draw none); and the pattern rescanned the text for every unclosed opener, about 3.2 s for a note followed by 20,000 of them.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cite_check.py`, `tests/test_checks.py`, `tests/test_handoff_count_notes.py` (one assertion now reads only the count note), `tests/test_handoff_clock_time_notes.py` (new)
- **Affected workflows:** every `lint handoffs` run (a note whose Status opens with another word now fails; one more kind of note); `cite-check` (same output, linear time)

### SKILL-MODIFIED: close_state's push note counts what no remote holds, and the session extractor names a too-long output path
- **What:** post-task-review's `close_state.py` counts the commits on HEAD that no remote-tracking ref holds (`git rev-list --count HEAD --not --remotes`) instead of those ahead of the branch's upstream; without a fetch every push note ends `(cached, not fetched)`. session-retrospective's `extract_sessions.py` raises `OutputPathTooLong` when a sub-agent digest write fails with a path error on a path of 260 characters or more, so the listed session reads `processing error (OutputPathTooLong)` with the length, the limit and the folder on stderr; and it blanks a hand-off's comments with the same linear scan as the lint.
- **Why:** a branch made from `origin/main` and pushed without `-u` was reported "N commit(s) not pushed" in the `Safe to close` line pasted into hand-offs (reproduced); and past Windows' path limit every helper digest failed as `processing error (FileNotFoundError)`, which reads as a missing transcript. The length is never refused before the write: long-path Windows, macOS and Linux write such paths.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py`, `tests/test_close_state.py`, `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`, `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`
- **Affected workflows:** every post-task-review close line; every session-retrospective and task-learnings extractor run (the Windows path reason is proven by a planted failure on macOS, not on Windows)

### CONV-MODIFIED: The hand-off template tells a sub-agent that writes its own note which id to list and how to close it
- **What:** the template's `Sessions:` bullet says a sub-agent adds nothing to its parent's note, and one that writes a note of its own ends `Sessions:` with the label its brief names (or a label of 8 or more letters, digits, `_` and `-` that starts with a letter or digit), which its `Written:` names too; the `Safe to close:` bullet says what to write when `close_state.py` cannot measure. Both copies change alike.
- **Why:** the two lines could not both be followed by a worker writing from the template: "a sub-agent adds nothing" against "your own id, which `Sessions:` lists", and a `close_state.py` that exits 2 for outputs outside the repository. A worker's note written as the sentence says passes `lint handoffs`; without the label in `Sessions:` it fails.
- **Files:** `.ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`
- **Affected workflows:** hand-offs written from the template by sub-agents; a project's seeded copy changes only when it is copied in again

## 2026-12-09

### SKILL-MODIFIED: plan-critic's design table names its methods and waits for a Large spec's tasks, and its record line counts what stays open
- **What:** In `references/dor-tables.md`, the `Covered by` row names the four methods of test-planner's Step 5 table (`automated`, `observability`, `manual`, `accepted-unverified`), says that an accepted risk is `accepted-unverified` stated with its reason, and also asks whether each named check could fail if its mitigation broke; a row whose check could not is a second finding of its own, report-only like the row and counted apart in its trial, which counts it only for a spec approved on or after 2026-12-09. The two trial rows open with a bold label each (`Covered by`, `Documentation Impact`). The scenario-to-task row and the testing-strategy row take a third answer, `not yet available`, only at a Large spec's design gate with no tasks or verification plan yet: it raises no finding and names the later gate that asks the question. In `references/review-dimensions.md`, Dimension 5's scenario-to-task bullet waits at the same gate. In `references/finding-format.md`, a DoR row is cited by its label or its row number; a review of a spec older than a trial row (its overview holds an approval event dated before the row's start date, or it has none) does not count toward the trial's five; the record line reads "N issues found, M resolved, K unresolved", K also counting a `spec-check` or `cite-check` Major shown unfixed, and a Major left `[UNRESOLVED]` is listed in its own block and alone never makes a document NOT APPROVED. In `SKILL.md`, question 4 names one subject, Step 2.9 gives a review that may not write in the project a `--tasks` file by an absolute path in a folder it may write and lists a path in a table cell with "(line N)" in the prose as a form `cite-check` does not read, Step 5 lists and counts unresolved Majors (a shown-unfixed `spec-check` or `cite-check` Major included), and the list of dimensions points to Dimension 7's own paragraph for its trigger instead of repeating it.
- **Why:** The first real run of the `Covered by` row on a Large design (2026-12-06) found eight defects in plan-critic's own text, and the planted probe that checked it added a remark on what the row does not judge. The costly one: at a Large spec's design gate, two rows ask about tasks and a verification plan that are written after it, so every such gate showed two Majors that no edit to the design could fix. The rest were wording a reader trips on: a method list left unnamed, two trial rows that share their first twelve words, no rule for a spec older than a trial row, a record line that assumed every finding was fixed.
- **Files:** `plugins/core/skills/plan-critic/SKILL.md`, `plugins/core/skills/plan-critic/references/dor-tables.md`, `plugins/core/skills/plan-critic/references/review-dimensions.md`, `plugins/core/skills/plan-critic/references/finding-format.md`, `docs/upstream-sync.toml`, Core's two manifests
- **Affected workflows:** every plan-critic review (question 4; Step 5's unresolved Majors, listed in either output block; the record line of an approved document); every review of a spec's `design.md` or a Medium `spec.md` (the design table and Dimension 5's scenario-to-task bullet); the trials of the `Covered by` and `Documentation Impact` rows; every review of a document that cites lines of files (Step 2.9), a review of a frozen copy included

## 2026-12-07

### INFRA-ADDED: A reminder, off by default, after a session saves a memory note
- **What:** Core registers a fourth command hook, `remind_memory_lessons.py`, on `PostToolUse`: one registration for each of Write, Edit and MultiEdit, each behind the host's `if` filter for the memory folders under the default configuration folder (`~/.claude/projects/*/memory/*`). A project turns it on with `.ai/memory-lesson-hook.json` holding `{"enabled": true}`; then a successful write of a memory note adds one line to the session's context: a lesson in the note belongs in the shared intake too, through task-learnings Step 5. It never blocks, writes nothing and reads no note, and a payload that is not UTF-8 JSON is silence. The hand-off template's line that listed a memory note as a home for a fact that must outlive the hand-off now names the learnings intake as the home of a lesson and says a memory note may hold status, never a lesson, in both copies (a project that seeded the template earlier updates its copy by hand). `lint learnings` prints a report-only note for an entry that holds a token shaped like a host session id. session-retrospective ships `scripts/memory_routing_join.py`, a report-only script that counts a project's memory-note writes in its transcripts, whether the reminder's line came back on each, and the intake writes that follow, and lists the notes changed since an install date with one state each. `SECURITY.md` and the root README count the new hook, and `SECURITY.md` says the hooks also start after a write to a memory note.
- **Why:** When measured on 2026-12-03, 27 of 194 reusable lessons lived only in the host's per-machine memory, which no teammate, other machine or worker reads; `task-learnings` already says such a lesson goes to the intake, but only a session that loads that skill reads it, and the hook says it at the write. Measured on one Windows machine in live sessions of Claude Code 2.1.337 on 2026-12-07: the line arrived on 2 of 2 note writes and on no other write; with the path filter an ordinary write settled in 5.6 ms with no launcher start, against 247 to 295 ms for every Write or Edit without it. Whether a session acts on the line is not established; the hypothesis entry for this change measures it.
- **Files:** `plugins/core/hooks/remind_memory_lessons.py`, `plugins/core/hooks/hooks.json`, `plugins/core/README.md`, `README.md`, `SECURITY.md`, `.ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/skills/session-retrospective/scripts/memory_routing_join.py`, `plugins/core/skills/session-retrospective/scripts/test_memory_routing_join.py`, `plugins/core/skills/session-retrospective/references/report-template.md`, `docs/upstream-sync.toml`, `tests/test_remind_memory_lessons.py`, `tests/test_hook_registration.py`, `tests/test_coherence_followup_wording.py`, `tests/test_checks.py`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** sessions in a project that switches the reminder on; what a session records at a hand-off (the template line); `lint learnings` and task-learnings Step 5; session-retrospective's Hypothesis Evidence. Limits: a configuration folder moved with `CLAUDE_CONFIG_DIR` is not reached by the shipped filter (the Core README gives the fix); the filter on MultiEdit was not tried in a live session; a session sees the line only after the build is installed and a new session starts. Codex ignores the `if` field without a message (read in its source at release 0.174.0, not run), so there the reminder's launcher starts after each edit and prints nothing; the Core README says so.

### INFRA-MODIFIED: `service-index` no longer names a service's language from one tool folder's build file
- **What:** The Language value is decided in three steps. A `*.csproj`, `*.sln`, `go.mod` or `pyproject.toml` in the repository's root folder decides: the language with the most of them, a tie going to C#, then Go, then Python. With none at the root, a language wins only when it holds more than three times as many build files as the next (every build file counts here, requirements files and `package.json` included). Otherwise the build files disagree: no value is written and a cell already in the map is kept; the run lists the counts, as `Language not written, the build files disagree: JavaScript or TypeScript 2, Python 1`, in the listed-for-the-team section, above the `fill Language` line that a row with an empty cell gets. A `*.sln` counts only when the repository holds a `*.csproj`, so a Visual Studio solution around Python, Node, F# or C++ projects is no C# signal, and a repository whose only build file is a solution now reads `-`. The file cited for a value is the nearest build file of the winning language. Every `package.json` counts toward JavaScript whether or not it parses; the Language read opens them only when JavaScript or TypeScript wins, nearest first: the first that parses is cited, each before it that does not is named as could not read, and when none parses the language is decided again among the other build files. It used to take the first build file in the table's order, Python first, wherever that file sat. The language table and the flow-mapping code index's copy of it are unchanged.
- **Why:** A real-data run over a .NET service proposed `Python` for it, because one test-tool folder held a `requirements.txt`; the same rule read a Go repository whose root holds a `go.mod`, a `pyproject.toml` and a `package.json` as Python. A plain majority of build files per language, with no root rule and no threshold, was tried and not chosen: a Go or Python service has one build file while Node adds one per workspace package and per tooling folder, so a plain majority reads a Go service with a commit-lint `package.json` and a docs-site `package.json` as JavaScript. No rule that reads file names alone is right everywhere, which is why this one asks when the files disagree.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `plugins/core/skills/flow-mapping/scripts/code_index.py`, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `tests/test_service_index.py`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` workspace mode, for the Language cell of a new row. A team map already written keeps its cells, because the map is the master: when the new rule reads a different value, a re-run says `<service>: Language kept as <old>; <file> reads <new>`, and to accept it you clear the cell (leave `-`) and run `service-index --write` again; when the files now disagree, the run lists the counts and leaves the cell as it is, so check any value an earlier run wrote against those counts. Known limits: a root `pyproject.toml`, `go.mod`, `.csproj` or `.sln` that exists for tooling or a generated file (Azure Functions' `extensions.csproj`, a uv workspace root) decides although the code is in another language; with no project file at the root, a backend outnumbered by more than three times its count in tooling `package.json` files reads as JavaScript; generated clients and SDK folders count like any other build files; a repository whose only marker is a `.slnx`, `setup.py`, `Pipfile`, `pom.xml` or `deno.json` is outside the vocabulary. In each case the team writes the cell and the indexer keeps it.

### SKILL-MODIFIED: the three QA skills' worked examples in a library-lending setting, their evals cut to three routing cases, and eval guidance that waits for a run
- **What:** test-case-review, requirements-review and release-readiness set every worked example, test string and eval prompt in library lending (members borrow, renew and give back copies; tickets such as LIB-210, while requirements-review keeps its generic ABC-123; no money anywhere), the setting test-planner's written cases already use, instead of an online shop, and keep every word and token position, count and hash marker their tests check. Each skill's `evals/evals.json` keeps three routing cases, two that should load the skill and one for a sibling skill, the bar of skill-creator step 7, each expecting only what the skill's first stop can show. release-readiness's data-protection rule says personal data instead of a customer record. skill-creator's Eval Methodology (`references/skill-patterns.md`) starts every skill with routing cases and makes a behavioural case, an assertion or a fixture wait until one run has shown it can use it; skill-creator step 7 and skill-creation-workflow say the same in one line each, and `docs/working-on-the-kit.md` describes the routing check and how it scored.
- **Why:** The QA skills' worked examples sat in an online-shop setting, and their evals had never run; the eval guidance had asked for fixtures and assertions that no converted run could use. A measured run (`docs/research/2026-12-07-test-case-review-routing-eval-run.md`) loaded test-case-review on a review request and on a resume-phrased one, and failed a planted routing case, for $0.96.
- **Files:** `plugins/core/skills/test-case-review/` (`SKILL.md`, `evals/evals.json`, `references/checker.md`, `coverage.md`, `criteria.md`, `gate.md`, `report-format.md`, `suite.md`, `scripts/test_check_case_review.py`), `plugins/core/skills/requirements-review/` (`SKILL.md`, `evals/evals.json`, `references/checker.md`, `criteria.md`, `gate.md`, `probe.md`, `report-format.md`, `scripts/test_check_report.py`), `plugins/core/skills/release-readiness/` (`SKILL.md`, `evals/evals.json`, `references/checker.md`, `decision.md`, `intake.md`, `report-format.md`, `scripts/test_check_release_readiness.py`), `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `plugins/skill-authoring/skills/skill-creator/SKILL.md`, `plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `docs/research/2026-12-07-test-case-review-routing-eval-run.md`, Core's and Skill-authoring's manifests
- **Affected workflows:** the three QA skills' worked examples and evals; skill creation and its eval methodology (skill-creator, skill-creation-workflow); maintainers who run evals

## 2026-12-06

### SKILL-MODIFIED: test-case-review's resume rows, leak lines and hash rules, the eval converter's two new keys, and a design risk table that names its checks
- **What:** Three changes in one batch. **test-case-review:** on resume an export newer than its report is shown only after gate mode exits 0, and a report whose approved findings are all answered is closed instead of sent back to Step 8; on gate exit 1 or 2 both rows quote what the gate printed and handle it as Step 8 does. The leak check prints each hit's case, part and word or token range and never its words (`--show-text` restores them), and report mode names `vocabulary.json` instead of an absolute path. Every hash instruction names this skill's own command and its form, a `file:` source is hashed whole, and a re-check, a resume and a re-review read a source as unchanged when its recorded marker equals either form of the current file, so a register recorded with the piped form keeps reading as unchanged; a marker taken over part of a file reads as changed once. The checker states its Python 3.11 floor, and `coverage.md` says the short reply with counts and the three riskiest conditions was not adopted. **The eval converter** (`tests/eval_suite.py`, maintainer tooling) reads `files`, checked but not copied, and `assertions`, each its own grader that reads the run's trace, and refuses any other key or a malformed list with exit 2; its docstring states three limits. No shipped eval file uses either key yet. **The design risk table** gains a `Covered by` column that names the check behind each mitigation by one of test-planner's four methods, or why the risk is accepted, and plan-critic asks for it once per spec's `design.md` or Medium `spec.md`, as a Minor report-only row on trial from 2026-12-06. A project set up before this release keeps its older design template until kit-setup's scaffold runs with `--force` after a `--dry-run`; until then plan-critic asks once per spec, report-only.
- **Why:** An audit of test-case-review against the authoring guidance and two later reviews found that the converter would have dropped any prohibition moved into `assertions`, a resume row that showed an export with no gate run, an answered report sent back to Step 8, and hash instructions loose enough that two reviews of one project recorded their sources in different forms, so a re-check read unchanged sources as changed. The risk column had been counted as landed while missing. Checked by a planted probe of the new plan-critic row (four plants, each as intended), a real plan-critic run on a consumer design (one finding, which the run's own reader judged a real gap) and a real resume of this repository's own answered review (closed, the gate passed, no decision asked).
- **Files:** `plugins/core/skills/test-case-review/` (`references/checker.md`, `coverage.md`, `gate.md`, `intake.md`, `report-format.md`, `suite.md`, `scripts/check_case_review.py`, `scripts/test_check_case_review.py`), `tests/eval_suite.py`, `tests/test_eval_suite.py`, `docs/working-on-the-kit.md`, `.ai/templates/design.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/design.md`, `plugins/core/skills/spec-driven-dev/references/design-guide.md`, `plugins/core/skills/plan-critic/references/dor-tables.md`, `docs/upstream-sync.toml`, Core's two manifests
- **Affected workflows:** test-case-review (resume, re-check, re-review, the leak check); spec-driven-dev designs and the seeded design template; plan-critic's design review (report-only); maintainers who convert evals

### RULE-MODIFIED: The question rule covers every name the operator may not know, and the orchestrate rule agrees with it
- **What:** The question rule in `AGENTS.md` now asks each decision question to define, in one plain sentence, every id or name the operator may not know (a package, a project, a version), not only every id. `orchestrate`'s `references/operator-questions.md` said to ask one question per turn; it now carries the `AGENTS.md` wording: at most three questions a dialog, in one call, each standalone, leading with what goes wrong, with the build list posted in text before the dialog. `skill-creator`'s `references/skill-patterns.md` says a blocking question in the middle of the work follows that rule instead of staying one per turn, and `docs/upstream-sync.toml` records the edit as a local override. A report-only hook that would flag ids a question never defines was measured and not built.
- **Why:** 7 answers in 5 sessions said a decision question was not understood (2026-12-03). An id detector run over the 255 dialog questions of that window flagged 3 of the 8 questions answered "not understood" and 149 of the 247 others (one-sided Fisher p 0.95), and over half of its flags were wrong; a second, simpler count agreed (ids in 5 of 8 against 193 of 247). 4 of the 8 instead named a package, a project or a version they never explained, which "every id" did not cover.
- **Files:** `AGENTS.md`, `plugins/orchestration/skills/orchestrate/references/operator-questions.md`, `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `docs/upstream-sync.toml`, `plugins/orchestration/.claude-plugin/plugin.json`, `plugins/orchestration/.codex-plugin/plugin.json`, `plugins/skill-authoring/.claude-plugin/plugin.json`, `plugins/skill-authoring/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every question an agent asks the operator: `orchestrate`'s operator questions, and skills written with `skill-creator`'s intake pattern

### SKILL-MODIFIED: release-readiness refuses a Cut-off laid out as an impossible date, and lists every row it counts unknown
- **What:** R7 reads a Cut-off laid out as a full date (year first or year last with `-` or `/`, or the short form with slashes) with two-digit month and day fields as a date whatever its numbers: `2026-13-45`, and a tag laid out exactly like a date such as `2026-49-12`, now fail R7 where they passed, and the fix is to record the cut-off revision. Dotted versions such as `2026.12.0` and tags with a one-digit field such as `2026-49-1` still pass. A Criteria row counted as unknown while its State is not `unknown` (a State a team added, a State its Kind does not take, a row whose Kind is not read) is printed on a new line, `unknown: state not read <n> (<ids>): <action>`; `unknown: none` is printed only when no unknown line has a row, and the export's `unknowns` may now hold an entry whose `reason` is `null`. The debt type `record` joins `debt_types`, for evidence the runs did not record. The references say a list of records a criterion rests on, pasted, exported to a file or copied from a page, takes the Use of the pull it stands for.
- **Why:** R7 accepted `2026-13-45` as a Cut-off, and the checker printed `unknown: none` beside an outcome that counted a row as unknown; the skill's build verifier showed both with planted reports, and no real run has met either. The build's other follow-ups were decided without code: a carried binding for earlier-build evidence and a grouped form for entries with one cause wait for a real run that needs them, and a totals Read value and a kit-seeded interface register were declined.
- **Files:** `plugins/core/skills/release-readiness/scripts/check_release_readiness.py`, `plugins/core/skills/release-readiness/scripts/test_check_release_readiness.py`, `plugins/core/skills/release-readiness/scripts/vocabulary.json`, `plugins/core/skills/release-readiness/references/checker.md`, `plugins/core/skills/release-readiness/references/report-format.md`, `plugins/core/skills/release-readiness/references/decision.md`, `plugins/core/skills/release-readiness/references/evidence.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`
- **Affected workflows:** `release-readiness`: a report whose Cut-off is laid out as a full date with impossible numbers now fails R7; a reader of the export may meet an `unknowns` entry whose `reason` is `null`

### INFRA-MODIFIED: The team-map pointer names its file from both starting folders, and an older kit's stale line 3 is named
- **What:** `service-index`'s pointer sentence names the map file with the folder its path starts from: "`.ai/team-map.md` in the workspace folder" in the parent layout, and "`.ai/team-map.md` in the specs repository `<name>`, `<name>/.ai/team-map.md` from the workspace folder" in the specs layout (474 and 547 bytes in the kit's three-service fixture, within the 720-byte room). When line 3 of the tracked `AGENTS.md` is the line kits on `main` wrote from 2026-12-02 to 2026-12-04 ("This file holds the workspace's team map and overview, ..."), the dry run and every write that writes the pointer print one line naming that line for the team lead to edit by hand; the run never rewrites it, and a refused write or the old layout prints none. In the tests, `snapshot()` records every folder and link besides every file, so the refusal rows see a folder left behind or removed, and the move of an old team map runs in both layouts, with `.ai/` made and missing.
- **Why:** Four Minor findings of the team-map lookup's review (2026-12-03), left for later. In the specs layout the old pointer's path resolved against the wrong folder for a session rooted in the workspace folder, which reaches `specs/AGENTS.md` through the parent `CLAUDE.md`'s import, while a Codex spec author starts inside the specs repository, so the sentence names both. The older line 3 stayed untrue in a file every session loads. Five planted defects that passed the old suite fail it now: a refused run that makes or removes a folder, a move that reports the parent layout's paths in the specs layout or makes `.ai/` without saying so, and a dropped guard on the tracked folder's name. A workspace's next `--write` rewrites the pointer's one line; a teammate on an older kit writes the old sentence back until they update.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `tests/test_service_index.py`, `tests/test_team_map_lookup.py`, `tests/test_spec_check.py`, `tests/fixtures/three-service/AGENTS.md`
- **Affected workflows:** kit-setup's workspace mode (`service-index`); every session that loads a workspace's tracked `AGENTS.md`; spec-driven-dev's multi-service step, which reads the team map

## 2026-12-05

### SKILL-MODIFIED: kit-setup can offer the skill index, and four steps an agent could not follow are fixed
- **What:** `scaffold --print-skills-index` prints the kit's skill index as a marked `skills-index` block, as UTF-8, and writes nothing; beside `--force`, `--reseed` or `--dry-run` it is refused with exit 2, and so is a target that is not a directory, as plain `scaffold` refuses one. kit-setup's Step 3 offers that block to a `CLAUDE.md` the scaffold kept, unless it is the same file as `AGENTS.md`: in place of the file's `## Skills` section only when that section is the kit's own rendering, first listing each list item there that names a skill the block does not (comparing skill names as `audit-skills` reads them, not whole lines) and carrying those over below the block's end marker unless the user drops one, where `audit-skills` still counts them and a refresh leaves them; beside any other `## Skills` section for the user to keep, replace, or follow with the block; and appended when there is none, each as a diff in the file's own line endings, written only on a yes. Step 4 names the text outside the marked blocks that a write may replace, and Step 5 refreshes an existing block with the same command. Step 0 stops when `KIT_PLUGIN_ROOT` is not the plugin's folder, says how to find it, and has every later call run the check again, because a shell may keep no variables between calls. Steps 1 and 3 state one rule for a test command: a `package.json` script or a Makefile target is written only when it succeeded or CI runs it verbatim. Step 3 keeps a `TODO(project):` line for each command detection could not establish, naming a candidate it could not verify, and replaces the inline restart stub in checklist item 4 with a block whose markers stand on lines of their own.
- **Why:** A session that followed kit-setup literally on a planted project (2026-12-01) could not do the skill-index merge, because no command printed the index, and found four more steps it could not follow as written.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/scaffold.py`, `tests/test_scaffold.py`, `tests/test_publication_hygiene.py`, `plugins/core/skills/kit-setup/SKILL.md`, `docs/working-on-the-kit.md`, `docs/faq.md`, `docs/migrating-from-0.1.0.md`, `docs/adoption-guide.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` on a project with a kept `CLAUDE.md`, with only some commands detected, or where neither plugin variable is set

### INFRA-MODIFIED: Three edge cases in `service-index` and the CLAUDE.md check
- **What:** `service-index` decodes a double-quoted YAML key by the YAML escape table it already decodes a double-quoted value with (an AsyncAPI 2.x channel written `"smart\/lights"` is now `smart/lights`, not `smart\/lights`), and keeps as written a key holding an escape that table cannot decode. A `\x`, `\u` or `\U` escape whose digits are not all ASCII hex digits, such as `\x+1`, is one that table cannot decode: a value holding one now leaves its file unread, where before `int` read the digits anyway and `\x+1` was read as U+0001. A double-quoted value whose `\U` escape is `\U80000000` or above, such as `\UFFFFFFFF`, now leaves only its own file unread, where before, on Python 3.11 and 3.12, it stopped the whole run. A `.csproj` whose `PackageId` holds an MSBuild property, such as `$(AssemblyName)`, is named by its file, so a reference to that name finds it again; for `$(AssemblyName)` in a project that sets no `AssemblyName` that is MSBuild's own default, and for any other property a best guess. The CLAUDE.md check that `scaffold` and `kit-setup` run now reads a line holding a `-->` followed by thousands of unclosed `<!--` openers in linear time: those openers cannot close, so they are read as text.
- **Why:** Three defects that a kit-setup walk-through and a cold read found on 2026-12-01, outside the change they were reviewing. The masking case was the one quadratic shape its earlier fix left, and the code comment said so.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `plugins/core/src/lemmi_ai_kit/scaffold.py`, `plugins/core/skills/kit-setup/references/workspace-mode.md`, `tests/test_service_index.py`, `tests/test_scaffold_foreign_seeds.py`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** `kit-setup` workspace mode (the team map `service-index` writes), and the check of a kept CLAUDE.md

## 2026-12-04

### SECURITY: The session launcher no longer finds its CLI through the working folder
- **What:** `orchestrate`'s `scripts/launch_session.py` now finds a bare CLI name (`claude` by default, or the first word of `--cli`) in absolute PATH folders only, at both places it starts the CLI (`run` and `check`). A `--cli` whose first word has a folder part is used as given, so a relative folder part (`./bin/claude`) does read the working folder, by the operator's choice. It used `shutil.which`, which searches the current folder first on Windows and an empty or relative PATH entry everywhere.
- **Why:** The launcher runs from the root of the repository being orchestrated, so a `claude.cmd` planted in a repository the operator does not trust would have started with the launcher's arguments. The code index's `find_uv` closed the same hole earlier; this is its sibling.
- **Files:** `plugins/orchestration/skills/orchestrate/scripts/launch_session.py`, `tests/test_launch_session.py`, `plugins/orchestration/.claude-plugin/plugin.json`, `plugins/orchestration/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** headless sessions started through `orchestrate`; nothing changes where the CLI is installed in a PATH folder

### INFRA-MODIFIED: `audit-skills --fail-on` exits 2 when it found no skill to audit
- **What:** Under `--fail-on`, a run that found no skill folder to audit (an empty `.claude/skills/`, a `--skills-dir` that does not exist, or a project with no `.claude/skills/` outside a checkout of this kit) now ends `exit 2 (--fail-on <level>)` and says the gate could not measure the fleet; it used to print `0 finding(s)` and exit 0. A finding at the threshold still exits 1 first: with an empty `.claude/skills/` the registration check still reads CLAUDE.md's `## Skills` index, and a ghost listing there is a measured MAJOR; with no `.claude/skills/` at all no check runs, so that run exits 2. Without `--fail-on` the command stays report-only and exits 0. The help text and the module docstring now name the bundled-skills fallback and the new exit; the gate's description in `docs/syncing-from-upstream.md`, which now names every pack's `skills/` root as the fallback, the gate command the Orchestration and Skill-authoring READMEs print, and `skill-reviewer`'s advice to add `--fail-on major` say what an empty scan does. The count of skill folders and the audit share one walk (`checks.skill_folders`), so a folder the audit skips is never counted as scanned.
- **Why:** A gate that scans nothing reported a clean audit, which the kit's own rule forbids: cannot-measure is never a pass. `tests/test_cli.py` had pinned that exit 0 as "exactly the defect" since August, when the trade-off was left open. A project that gates on `audit-skills` but holds no local skills now sees exit 2. With no `.claude/skills/` at all that run checks nothing, so its `0 finding(s)` licenses nothing; an empty `.claude/skills/` still has `CLAUDE.md`'s index checked, and a finding there, such as a ghost listing, is real registration drift. (Corrected 2026-12-10: this line first said such a project could drop the gate on a `0 finding(s)`.)
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `plugins/core/src/lemmi_ai_kit/checks.py`, `tests/test_cli.py`, `docs/syncing-from-upstream.md`, `plugins/orchestration/README.md`, `plugins/skill-authoring/README.md`, `plugins/skill-authoring/skills/skill-reviewer/SKILL.md`, `plugins/core/.claude-plugin/plugin.json`, `plugins/core/.codex-plugin/plugin.json`, `plugins/orchestration/.claude-plugin/plugin.json`, `plugins/orchestration/.codex-plugin/plugin.json`, `plugins/skill-authoring/.claude-plugin/plugin.json`, `plugins/skill-authoring/.codex-plugin/plugin.json`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** any CI step that runs `audit-skills --fail-on`, and `skill-reviewer`'s quality audit when run with it; the kit's own gate scans the bundled fleet and is unchanged

### RELEASE: `1.2.0`
- **What:** Backfilled on 2026-12-16: the release tag `1.2.0`, published on GitHub as "1.2.0: Citation checks, safer hand-offs and
  lessons built into the skills" on 2026-12-04, after `1.1.0` the same day. The `SECURITY` and `audit-skills --fail-on` entries above
  it on this date landed after the tag. Its entries, from `git diff 1.1.0 1.2.0 -- CHANGELOG.md`, sit under their own dates: under
  2026-12-04: "Drain the learnings buffer into the skills that need each lesson (118 lessons)"; under 2026-12-03: "Compute the
  close-state line from git (`close_state.py`)", "The retrospective sees what it missed: a gate that measures Workflow fan-outs, a
  typo-tolerant sweep, a cut that says what it left out, a nudge that counts only its own reports", "Close, decision-style and
  sub-agent rules in this repository's AGENTS.md", "Grow a wave as agents return when no usage reading exists, schedule resumes from
  the printed reset, and trigger five skills at the agent's own moment", "Hand-off notes record their documents' digests, and the
  hand-off lint checks them", "`spec-check` and `brief-check` judge a run against a file of accepted findings", "cite-check resolves a
  document's line citations, checks that each pinned commit is held by a ref that is no backup, and hands support to a reader as
  tasks", "The session extractor counts reads of the kit's knowledge files"; under 2026-12-02: "post-task-review's Step 0 gives its
  ratio as its two numbers give it", "The kit CLI exits 2 when a command stops on an unexpected error", "`spec-check` says it could
  not measure when it read nothing", "The hand-off lint says where a cited commit is held, and NOT CHECKED when git cannot answer".
- **Why:** the tag had no `RELEASE` entry, so a reader of this file could not find where the release begins.
- **Files:** none beyond this entry.
- **Affected workflows:** none now; the release reached adopters on 2026-12-04.

### CONSOLIDATION: Drain the learnings buffer into the skills that need each lesson (118 lessons)
- **What:** 74 lessons recorded since 2026-11-28, with 14 more merged into them, now sit in the step that needs each one; of the other 30, 24 were already covered where they belong and 6 became planned work, and 8 more stay in the buffer for a later drain. `branch-switch` resolves an append-only log by inserting whole entries and judges the result by a check, never by an exit code; `post-task-review`'s fix rounds, fixture design, gate traps and claim boundaries gain the cases measured since; `plan-critic` makes the second run of a plan that carries approved wording a fresh reader, and its record quotes each fix and the diff's result; `spec-driven-dev` reads a bare "proceed" as no answer to an open question; `task-learnings`, the session extractor's schema and the hand-off templates take the session id from the transcript file's name, never from the scratchpad folder; `ai-improvement-tracker`'s signal rules take a new meta-synthesis; `orchestrate`'s brief template, limit recovery and dispatch gates, `agent-delegate`'s resume and salvage notes, `parallel-session-safety`'s shared-index protocol (a new subsection 12p, whose printed commands a test now runs) and landing queue, `initiative-planner`'s roadmap template and the three skill-authoring skills take the rest. This repository's own AGENTS.md gains five clauses.
- **Why:** The buffer held 126 lessons dated 2026-11-28 to 2026-12-04, and the 2026-12-03 retrospective asked for the drain: a lesson kept in the buffer reaches no session, and each now sits where a session acting on it reads. Every promoted paragraph was read beside its source lesson by a fresh reader whose brief carried one planted false claim, 35 readers in all as paragraphs changed after a read went to new readers, and one cold read of the whole change carried another; all 36 plants were caught, and the cold read corrected a tool-behaviour claim that a probe showed false.
- **Files:** `AGENTS.md`, `CONTRIBUTING.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`, `tests/test_shared_tree_recipes.py`, `tests/test_pack_isolation.py`, `.ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md`; skill files under `plugins/core/skills/` (ai-improvement-tracker, branch-switch, plan-critic, post-task-review, session-retrospective, spec-driven-dev, task-learnings), `plugins/orchestration/skills/` (agent-delegate, initiative-planner, orchestrate, parallel-session-safety) and `plugins/skill-authoring/skills/` (skill-content-reviewer, skill-creation-workflow, skill-creator); the learnings buffer, the hypothesis ledger and `.ai/ai-changelog.md` record the run.
- **Affected workflows:** fix rounds and their readers, plan reviews, spec gates, append-log merges, delegated workers and their briefs, waves under usage limits, landing in a shared checkout, skill creation and review, and hypothesis tracking. Adopters get the skill changes on the next plugin update.

### RELEASE: `1.1.0`
- **What:** Backfilled on 2026-12-16: the release tag `1.1.0`, published on GitHub as "1.1.0: QA workflows and multi-service specs" on
  2026-12-04: QA skills in Core, specs that span several service repositories, and verification planning for a single ticket. None of
  this date's entries above it is in it: they landed after the tag. Its entries, from `git diff 1.0.0 1.1.0 -- CHANGELOG.md`, sit
  under their own dates, beside the ones `1.2.0` added: under 2026-12-03: "The team map is looked up on demand instead of loaded in
  every session", "A consumer project's open change requests land in the kit"; under 2026-12-02: "A converter runs a skill's eval
  prompts with Claude Code's plugin eval runner, and flow-mapping's six were run once", "The adoption guide recommends floorplan,
  optional and never a dependency, for a map of an app that people read", "kit-setup's workspace mode says copied values are not
  checked for secrets, and that a personal `CLAUDE.local.md` stops `AGENTS.md` loading", "Keep everyone who gave feedback or source
  material anonymous", "Add release-readiness, an assessment of one release candidate against the project's own written standard",
  "Skill authors get patterns for intake, degraded inputs, integrations, outward actions, living standards and bundled scripts", "The
  review skills read the change before judging it, apply the team's review rules, give test code its own pass, and post through a
  checked protocol", "A count of produced artifacts is never a quality signal or a target"; under 2026-12-01: "Add test-case-review, a
  review of test cases others wrote, against the requirements they were designed from", "requirements-review grades severity against
  any next activity and records it in the report", "Every Medium and Large spec gets an overview, a change log in three kinds and
  planned doc updates, and each team records what happens to a shipped spec", "`service-index` lists AsyncAPI operations and
  sibling-package dependencies as evidence, never written", "The scaffold names a kept `AGENTS.md` or `CLAUDE.md` that lacks what the
  kit adds, and `kit-setup` offers it", "Add requirements-review, a review of requirements others wrote, before design and test
  design", "A single sub-agent that a Core skill names is not an Orchestration workflow", "A spec can span several service
  repositories", "Three subcommands read a team's workspace: `spec-check`, `brief-check` and `service-index`", "`kit-setup` gains a
  workspace mode, and proposes a `Test command:` line on every project's next run", "`flow-mapping` reads C#, Go and TypeScript, and
  the first check over them downloads four packages"; under 2026-11-30: "Never ask for a credential in the conversation, write one
  into a file, or pass one on a command line", "plan-critic asks more of a spec and reports its newest checks instead of fixing them,
  and requirements get a wider sweep and a scenario probe", "test-planner designs verification for a single ticket, and a project can
  keep its critical journeys and review rules", "One folder holds everything a spec produces, and a spec can name its ticket"; under
  2026-11-29: "The checks stop without a project, a forced setup keeps your hand-off template"; under 2026-11-28: "A consumer
  project's first kit report lands in the kit"; under 2026-11-10: "Learning is extracted per task, from every session and sub-agent of
  it"; under 2026-11-04: "Four more scaffold files, and what a re-run leaves alone", "Two command hooks that stay off until a project
  switches them on", "Review and learnings run at every completion event; the probe stamp counts differently", "New rules and helper
  scripts for long and multi-session work"; under 2026-10-15: "Teach Testcontainers integration testing in the Python pack", "Remove
  legacy test defaults from Core, Orchestration and Python skills".
- **Why:** the tag had no `RELEASE` entry, so a reader of this file could not find where the release begins.
- **Files:** none beyond this entry.
- **Affected workflows:** none now; the release reached adopters on 2026-12-04.

## 2026-12-03

### INFRA-ADDED: Compute the close-state line from git (`close_state.py`)
- **What:** `plugins/core/skills/post-task-review/scripts/close_state.py --slug S --paths P...` prints `Safe to close: yes - <notes>` or `Safe to close: no - <reasons>; <notes>` in the form the hand-off lint reads: `no` for an uncommitted task path or for work the session declares still running (`--running`), and notes, never a `no`, for commits not yet pushed (after a fetch with prompts off and a 30-second limit; a failed fetch says the push state is unknown) and for the slug's entries in `.ai/learnings.md`. No repository, no `--paths`, a task path that matches nothing or that git ignores, or a git that is missing or too slow exits 2 with nothing printed. Step 9's output template names the command in place of the hand form (SKILL.md stays at 499 lines), and both hand-off template copies say the line is the one the script prints.
- **Why:** In 8 of 8 sessions the 2026-12-03 retrospective read in full (12 of 33 by a grep of operator turns), the operator had to ask whether the work was committed, the lessons saved or the session safe to close, and one hand-typed "ready to close" was false: its hand-off would have had the next session redo finished work.
- **Files:** `plugins/core/skills/post-task-review/scripts/close_state.py` (new), `plugins/core/skills/post-task-review/SKILL.md`, `.ai/templates/handoff.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `tests/test_close_state.py` (new, 8 tests)
- **Affected workflows:** post-task-review Step 9 and every hand-off.

### SKILL-MODIFIED: The retrospective sees what it missed: a gate that measures Workflow fan-outs, a typo-tolerant sweep, a cut that says what it left out, a nudge that counts only its own reports
- **What:** `check_report.py` takes `--journal PATH` (each Workflow journal: a journal written after the report, or counts that disagree with the report's `dispatched N == returned M + dropped K` line, is a finding) and `--no-background-workers`, exits 2 when a report records a fan-out with no worker record, and wants a same-day changelog title that names the session retrospective (an entry about the skill does not count). `sweep_user_corrections.py` collapses whitespace before its markers and counts a word within two edits of "understand" or "explain". The extractor's cut marker says how many lines and KB it left out, and each session records `transcriptOmittedBytes` (schema 8, additive: main's `knowledgeUse` took 7 first). The drain-nudge hook dates only `YYYY-MM-DD-retrospective.md` names.
- **Why:** On 2026-12-03 the gate answered "report is complete" for a 39-agent Workflow fan-out having read no worker record; the sweep missed 5 of 8 operator lines saying a question was not understood, on doubled spaces and misspellings; 8 of 33 digests were cut with no statement of how much (one showed 444 of 1,249 tool calls; the operator's own turns were kept); and a consumer project's report filed in `.ai/retrospectives/` silenced the retrospective nudge while the last own retrospective was 25 days old.
- **Files:** `plugins/core/skills/session-retrospective/` (`SKILL.md` Phase 5 step 4 in place, `scripts/check_report.py`, `scripts/extract_sessions.py`, `scripts/sweep_user_corrections.py`, their tests, `references/report-gate.md`, `references/extractor-output-schema.md`), `plugins/core/hooks/nudge_learnings_drain.py`, `tests/test_check_report_workers.py` (new), `tests/test_nudge_learnings_drain.py`
- **Affected workflows:** every session-retrospective run. A consumer's gate run that passed with no worker record now asks for `--journal` or `--no-background-workers`.

### RULE-ADDED: Close, decision-style and sub-agent rules in this repository's AGENTS.md
- **What:** Under Answering the operator: never call work finished or a session safe to close before the close is computed; ask only what the session cannot settle, at most three questions a dialog, each standalone, consequence first, every id defined; and post the status line unasked at each milestone and wave. Under Sub-agents with their own context: Read a file right before its first Edit and after any other writer, no `sleep N`, multi-line scripts and briefs by the Write tool. Project rules, not the consumer template; the file grows by 604 bytes, the roadmap sentence going to the template that carries it while the checkpoint rule keeps its full wording.
- **Why:** The 2026-12-03 retrospective: the operator asked for the close in 8 of 8 sessions read in full; 7 answers in 5 sessions said a question was not understood, 6 of them after the guidance lived only in one machine's memory; a Workflow agent gets AGENTS.md (39 of 39) and rarely the worker preamble (17 of 186 digests named it), while sub-agents logged 94 edit-before-read errors and 27 sleep denials.
- **Files:** `AGENTS.md`
- **Affected workflows:** every session and sub-agent in this repository.

### SKILL-MODIFIED: Grow a wave as agents return when no usage reading exists, schedule resumes from the printed reset, and trigger five skills at the agent's own moment
- **What:** `run-design.md` and `limit-recovery.md`: with no usage reading the pilot is the measurement and the wave grows one agent per return, under the per-window starting value; a scheduled continuation is set from the printed reset time plus a margin, one per stop. The descriptions of `orchestrate`, `agent-delegate`, `parallel-deep-research`, `skill-creation-workflow` and `stacked-pr-planner` also name the agent's own moment of choice (before launching a Workflow or several sub-agents, before handing a piece to a sub-agent, before a research wave, before a new skill folder, before asking the operator where work lands); line counts are unchanged and the listing totals move by +12, +13 and -9 characters.
- **Why:** Usage limits stopped 311 of 978 sub-agents over 2026-11-09 to 2026-12-03, and the retrospective's own 39-agent wave, started at once with no reading, lost 23; two scheduled runs started inside the limit and did nothing; and the five skills fired 0 times while their jobs were done by hand (156 Workflow calls), so the guidance they carry reached none of those runs.
- **Files:** `plugins/core/skills/session-retrospective/references/run-design.md`, `plugins/orchestration/skills/orchestrate/references/limit-recovery.md`, the five `SKILL.md` files
- **Affected workflows:** every Workflow or multi-agent fan-out, and skill selection under the harness's workflow guidance.

### INFRA-MODIFIED: Hand-off notes record their documents' digests, and the hand-off lint checks them
- **What:** A hand-off note can record in its Durable anchors a `Digest:` line, `` - Digest: `<path>` `sha256:<hex>` ``, for each document its receiver must read and not change; the digest reads CRLF as LF, and the path is relative to the project root. `lint handoffs <note> --check-digests` lints the note, then recomputes them: exit 1 names a document that changed or a finding of the note's own lint, exit 2 a document that is missing or unreadable, and a note that records no Digest line exits 2, or 1 when the note has a failing finding. With `--resolve-anchors` as well, anchors git could not check make the run could not measure, exit 2, even when it has a finding. A Digest path is judged by its text, split on both `/` and `\`, the same on every platform, so no path's text can name a file outside the project root (a link inside the root is followed). `lint handoffs --print-digest PATH` prints the line to record, and refuses, with exit 2, a name the ASCII line cannot carry. The hand-off template, the delegated session's stub, parallel-session-safety's pick-up guidance and agent-delegate's step 3 say when to record a digest and when to run the check. Without the two flags, `lint` prints and exits as before on every target, except that the abbreviations `--p` and `--pr`, which argparse took as `--project`, are now ambiguous with `--print-digest`: spell the option out. A project whose `.ai/templates/handoff.md` differs from the kit's keeps its copy, and a forced scaffold writes the new template beside it as `.ai/templates/handoff.md.kit-new`.
- **Why:** A recorded hand-off amended after its reader had started cost a repeated gate run and two late deviations, and nothing in the kit compared a note, or a document it names, with the bytes it was written against.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_handoff_digests.py`, `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `.ai/templates/handoff.md`, `plugins/orchestration/skills/agent-delegate/assets/handoff-stub.md`, `plugins/orchestration/skills/parallel-session-safety/SKILL.md`, `plugins/orchestration/skills/agent-delegate/SKILL.md`
- **Affected workflows:** writing and picking up a hand-off; applying or merging a delegate's returned work.

### INFRA-MODIFIED: `spec-check` and `brief-check` judge a run against a file of accepted findings
- **What:** A team can record the findings a workspace already carries in `accepted-findings.json`, in the tracked location beside its `AGENTS.md`. With `--baseline`, `spec-check` and `brief-check` fail only on findings the file does not accept: each accepted finding prints after `pre-existing:`, each entry of the run's scope that no finding matches prints as `stale`, and the scan line counts both. An entry matches a finding on the check, the workspace-relative file, the kind and the subject, never on the line or the severity, and a key found more times than it is accepted is new in full. `--write-baseline`, which only a person passes, replaces the run's own entries with its findings and keeps every other entry. Could not measure is never accepted: a file that cannot be read, a run that could not measure and a run that read nothing all stay exit 2, while no file at all means nothing is accepted. plan-critic's Step 2.8 and orchestrate's multi-service streams print `--baseline` and record `pre-existing:` and `stale` lines apart from the findings. Both checks take every option spelled out in full, so a shortened option such as `--write` is refused and never stands for `--write-baseline`; apart from that, without the two flags both checks run as before.
- **Why:** Both checks exit 1 for any finding, so a ruling to block on them would block every change on findings a workspace already carries; with the file, a team accepts those once and the checks fail only on new ones.
- **Files:** `plugins/core/src/lemmi_ai_kit/accepted_findings.py` (new), `plugins/core/src/lemmi_ai_kit/spec_check.py`, `plugins/core/src/lemmi_ai_kit/brief_check.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_accepted_findings.py` (new), `tests/test_flow_symbols.py`, `tests/test_printed_commands.py`, `plugins/core/skills/plan-critic/SKILL.md`, `plugins/orchestration/skills/orchestrate/references/multi-service-streams.md`, `docs/working-on-the-kit.md`, `docs/upstream-sync.toml`
- **Affected workflows:** multi-service specs: plan-critic's Step 2.8 and orchestrate's multi-service streams run both checks with `--baseline`.

### INFRA-ADDED: cite-check resolves a document's line citations, checks that each pinned commit is held by a ref that is no backup, and hands support to a reader as tasks
- **What:**
  - A new Core subcommand, `cite-check FILE`, reads a Markdown or JSON document, splits it into claim units and finds
    every line citation with one grammar: `path:line`, `<commit>:path:line`, `wt:path:line`, and a commit-pinned
    GitHub line URL, read in the local clone that `--clone OWNER/REPO=DIR` names. A citation in one of those forms
    must resolve: one reading, the file where its form reads it, inside the project root, text, and every cited line
    in range. `--at REV` reads the plain citations at a commit, for a document that pins them to one.
  - A citation pinned to a moving ref (`main:path:N`), a line with no file before it (`:45`) and a path written with a
    backslash are refused.
    Symbol anchors, other hosts' line URLs and a GitHub URL with no clone are left to the reader and counted; an
    alias a document defines for itself is not read.
  - Each pinned commit, and the `--at` commit, is checked through the hand-off lint's own classifier: a commit that
    only a backup ref (`refs/backups/`, `refs/scrub-backup/`) or no ref holds is `orphaned`, and the finding names the
    ref.
  - It prints what it read, each finding and one verdict line, and exits 0 when every citation it reads resolves and
    at least one was read, 1 on a finding, and 2 when it could not measure. It never judges whether a line supports
    its claim: `--tasks OUT` writes one reading task per claim that cites something, with the cited lines quoted and
    a flag when they lack an identifier the claim names. Without `--tasks` it writes nothing.
  - The hand-off lint reads its anchors through the same grammar, so an anchor written `path:a-b`,
    `<commit>:path:a-b` or `wt:path:N` that names an existing file no longer draws a false "does not resolve" note.
  - plan-critic gains Step 2.9, which runs the check over a document that cites lines and records each finding as a
    Major that does not stop approval until the maintainers rule on blocking. branch-diff-review's Step 6 runs it over
    a written report that cites lines, at the report's HEAD SHA, and has each finding fixed before the review closes.
- **Why:** Analyses and reviews cite lines of files as their evidence, and no kit code opened a cited line. In one
  analysis seven research agents and the main session each wrote a citation checker of their own, and the main
  session's was blind to two citation forms until it was fired at planted examples. A rebuilt history also left cited
  commits that still resolve but that no branch holds, which only the refs that hold a commit can tell.
- **Files:** `plugins/core/src/lemmi_ai_kit/cite_check.py` (new), `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_cite_check.py` (new), `tests/test_checks.py`, `tests/test_printed_commands.py`, `plugins/core/skills/plan-critic/SKILL.md`, `plugins/orchestration/skills/branch-diff-review/SKILL.md`, `docs/upstream-sync.toml`, `docs/working-on-the-kit.md`, Core's and Orchestration's `plugin.json` files.
- **Affected workflows:** plan-critic (Step 2.9), branch-diff-review (Step 6), and every `lint handoffs --resolve-anchors` run.

### SKILL-MODIFIED: The session extractor counts reads of the kit's knowledge files
- **What:**
  - session-retrospective's extractor writes a new per-session key, `knowledgeUse`, at schema version 7. Its
    `homeReads` counts, on the main thread and in sub-agents apart, the `Read` calls of a README inside the project
    (not the root's own), of a skill file (a `SKILL.md` or a file under a skill's `references/`, in the project or in
    the plugin cache) and of a file under `.claude/rules/`.
  - Files of those shapes read outside the project are counted apart, and so are shell reads of them (`cat`,
    `sed -n`, `Get-Content` and the like). A shell read is placed after the `cd` or `Set-Location` that comes before it
    in the same command, and quoted text, heredoc bodies and here-string bodies are never read as commands.
  - Paths are placed from their text, so one transcript counts the same on Linux, macOS and Windows; the only input
    taken from the machine is its home directory.
  - A count that cannot be taken reads `not counted` with its reason, never 0. Both digests show a "Knowledge use"
    section, the report template has one more Pipeline Health row, and task-learnings' Step 0 has one more line.
  - No v6 key is renamed or removed, and no exit code or error category moves.
- **Why:**
  - Nothing said whether a session reads the knowledge the kit records. Over the two sessions of one task, the main
    threads read no README inside the project in 951 tool calls, and the 36 READMEs the sub-agents read were all
    outside it.
  - A planned per-prompt README reminder is kept only if these counts show more reads after it.
  - Counts of commands that a project's rules forbid were built too, but read quoted text as commands. They wait for a
    quote-aware command parser and are not in this release.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`, `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`, `plugins/core/skills/session-retrospective/references/extractor-output-schema.md`, `plugins/core/skills/session-retrospective/references/report-template.md`, `plugins/core/skills/task-learnings/SKILL.md`, Core's `plugin.json` files.
- **Affected workflows:** session-retrospective's extraction, digests and report; the digest task-learnings reads at Step 0.

### INFRA-MODIFIED: The team map is looked up on demand instead of loaded in every session
- **What:** In workspace mode, `service-index --write` now puts the team map and the workspace overview into `.ai/team-map.md` of the tracked location, a file no instruction file loads, and keeps a short pointer in its `AGENTS.md`: the `## Team map` heading, the spec location, the service names and one sentence saying where the table is. A new read-only command, `team-map --workspace <dir> [--service <name>]`, prints the table or one service's row and the file it read; it exits 1 for a service the map does not have and 2 with the reason when there is no map or it cannot read one, never an empty answer. A workspace written before this change moves on its next `--write`, which the dry run shows first; `--in-agents-md` keeps or returns to the old layout, and a tracked location with no `.ai/` gets one when the map file is written. The way back stops, writing nothing, when the map file holds text the team wrote outside its header and blocks, and removes an `.ai/` the map file leaves empty; a row whose service name holds a pipe, which would turn the pointer into a table, stops a run that would write the pointer, before anything is written; `--in-agents-md` writes no pointer and goes through. spec-check, brief-check and the lookup read both layouts, so a workspace keeps working until its next write, and a kit older than this change stops with could not measure instead of writing a second table. A brief keeps its team-map row and may carry a lookup line, which brief-check checks. kit-setup, the workspace-mode, multi-service, brief-template and streams references, `README.md`, `docs/adoption-guide.md`, `docs/faq.md` and `docs/working-on-the-kit.md` say where the map lives, and the multi-service reference tells a session to print the whole table before it classifies a task.
- **Why:** `service-index --write` refuses once the whole `AGENTS.md` would reach 32,768 bytes, Codex's default instruction budget, and the kit's `AGENTS.md` template alone left 5,299 bytes for the blocks and every rule a team adds, down from 11,850 on 2026-11-30; a freshly scaffolded `AGENTS.md`, with its footer, leaves 5,215. In the kit's three-service fixture the pointer takes 449 bytes where the two blocks took 1,353. The trade-off is that a session must look the map up: the pointer keeps the heading spec-driven-dev already notices, and its multi-service reference tells a session to print the table before it classifies.
- **Files:** `plugins/core/src/lemmi_ai_kit/workspace.py`, `service_index.py`, `cli.py`, `spec_tables.py`, `brief_check.py`, `spec_check.py`; `plugins/core/skills/kit-setup/SKILL.md`, `references/workspace-mode.md`; `plugins/core/skills/spec-driven-dev/references/multi-service.md`; `plugins/orchestration/skills/orchestrate/references/brief-template.md`, `multi-service-streams.md`; `tests/test_team_map_lookup.py` (new), `tests/test_service_index.py`, `tests/test_spec_check.py`, `tests/test_brief_check.py`, `tests/test_printed_commands.py`; `tests/fixtures/three-service/`; `README.md`, `docs/adoption-guide.md`, `docs/faq.md`, `docs/working-on-the-kit.md`; Core's and Orchestration's two `plugin.json`; `CHANGELOG.md`
- **Affected workflows:** kit-setup's workspace mode (steps 2 and 5, and refresh); spec-driven-dev's multi-service classification; orchestrate's multi-service briefs; spec-check and brief-check

### SKILL-MODIFIED: A consumer project's open change requests land in the kit

- **What:** Every open item of the project's two notes has an outcome; these are the changes an
  adopter sees.
  - Review and close (Core): `review_core.py` labels a function signature changed when a changed
    line sits inside its parameter list, a continuation line included, and says how to review a
    commit the working tree does not hold; post-task-review's references say that a saved gate
    result describes the tree at its capture, add ways an edit count read from a diff goes wrong
    and checker shapes that read clean while blind, take a probe's exact count from a hand run on
    the plant, and search a fresh reader's paths for the plant's key before it starts. Step 8, and
    task-learnings Step 6, edit no rule file when the brief or routine that runs them names another
    writer.
  - Delegation (Orchestration): orchestrate plans the next wave from the coordinator's own measured
    context, gives the operator a paste line in a fenced block, keeps `CLAUDE.md` and harness
    settings files out of every worker's write set, and counts the agents that returned before
    reading merged findings; a resume message is written from the worker's files, never from
    memory. agent-delegate gives each worker one scratch folder, searches for a secret-shaped value
    with a count or a file list, names five tool outputs that look clean and are wrong, and says
    what a restart, a resume and a stop do to a scripted run.
  - Shared checkout (Orchestration): parallel-session-safety attributes a dirty path to a peer only
    from that peer's own start record, else "owner unknown"; compares the recorded `HEAD` before an
    amend, a rebase or a reset; lists a commit's own paths after it is made; finds an edit that a
    peer's unscoped add or stash took; and checks a snapshot's manifest from inside its folder. A
    hand-off's ledger lines go above its first `##` heading, as the lint and the extractor read
    them.
  - Learnings drains (Core): learning-consolidator sizes a large drain from measured pilots,
    accepts a delegated promotion batch only after fresh readers have read it, checks before the
    commit that every home of a removed entry goes into it (`drain_audit.py` names untracked and
    ignored homes and prints titles whole), counts a home as covering an entry only when it holds
    the entry's number, command or named case, and has one fresh reader re-check up to four archive
    verdicts before the gate. consolidation-critic attributes a red gate to the base or the batch by
    finding text and reads a long-line file's change as its changed words.
  - Ledgers (Core): ai-changelog joins every entry that names files to its change, `CONSOLIDATION`
    included, and never reads `HEAD:<path>` before the commit; ai-improvement-tracker asks what a
    Signal would show if the change did nothing and how its clauses combine; hypothesis-validator
    counts a git-event window by ancestry, scores a Signal by its combination rule, reports a refuted
    hypothesis's escalation overdue when it has no owner or date, and takes the latest verdict date
    in its ledger-state line.
  - Log analysis (Core): analyze-logs confirms that a log file's emitter is the service under
    investigation before reading an absence, counts a window's entries per day before calling it
    complete, finds the first revision that emits a field before trending it, scopes a gap to one
    event with a baseline taken without the anomaly, and reconciles each finding with the existing
    task documents before filing it.
  - Plans, specs and flows (Core): plan-critic reconciles a plan against a governing numbered list
    by id, runs its own pass first, names each mandated gate's record, and tries one new
    report-only question on Non-Coverage reasons; spec-driven-dev asks an aggregate NFR threshold to
    say in total or per item, and test-planner a frozen bar to name its instrument and unit, with
    their templates following; flow-mapping says what certify's call-graph closure and a multi-id
    register pass do not prove.
  - Planners (Orchestration): stacked-pr-planner reads which layers get a CI run from the project's
    workflow, defines a layer trigger's base, and re-checks a forked-from chain each round with a
    `git merge-tree` conflict preview; initiative-planner's charter measures each operator rule
    against a recorded baseline and three fixtures and reads each falsifier's bar against its 95%
    interval.
  - Skill audit and authoring: `audit-skills` counts SKILL.md lines as `wc -l` does, so a 500-line
    file passes and one of 501 fails (the maintainer's ruling), lists in a NOTE the path-shaped
    lines it allowed near a marker word, and its `--skills-dir` help says to copy the whole folder
    that holds `skills/` before auditing a copy; skill-creator and skill-reviewer state the limit
    the same way, and skill-reviewer checks how a skill hands a write to the skill that owns it and
    runs each documented script call.
  - Reviews and lookups: branch-diff-review dates an edit that keeps its text with `git log -L`;
    pr-review-concise checks each anchor's quoted code and every stored body when posting;
    pr-comment-resolver fixes two valid comments on one piece of state together; scout-review sizes
    a magnitude lead on real data; ai-docs-lookup asks for numbered short lines so a long quote is
    not cut.
  - Printed commands: every skill script's usage text prints the
    `uv run --no-project python -B "<script path>"` form, held by a test.
  - `AGENTS.md`, the seeded template and this repository's copy: Glob lists files only, and with a
    narrowed path a pattern with a folder part starts with `**/`; an answer that calls a plan ready
    names each mandated gate's record or says "not run".
  - Not taken: the script parts of five requests wait for a second project's report, by the
    maintainer's ruling, while their text fixes landed; 6 items were deferred, 1 declined and 1 found
    already done.
- **Why:** The project's two change-request notes, written from its 2026-11-27 retrospective and
  the learnings drain after it, carried 112 open items: 16 measured with a control, 44 measured
  without one, 44 seen once, 2 proposals, and 6 open parts of its first kit report. Their costs
  include a planning session that called 123 modified files a live peer's work, a drain of 367
  lessons that spent seven more sessions on its closing phases, and twelve helpers inside a
  sub-agent that ran one after another. The maintainer ruled on the 500-line limit, the
  drain-verdict check and the script parts only this project asked for, and had the host-trap
  request decided with the rest; with a challenge pass settling every other item, 90 were adapted,
  14 accepted as proposed, 6 deferred, 1 declined and 1 found already done.
- **Files:** 28 skill folders in the Core, Orchestration and Skill Authoring packs: the skills named
  above and the scripts of session-retrospective, requirements-review, test-case-review and
  release-readiness; `plugins/core/src/lemmi_ai_kit/checks.py`, `cli.py` and `publish.py`;
  `AGENTS.md` and its seeded template; the hand-off, requirements, test-cases and test-plan
  templates, seeded and this repository's; `docs/upstream-sync.toml`; tests. Core, Orchestration
  and Skill Authoring are restamped together.
- **Affected workflows:** post-task-review and task-learnings at every close, delegated work and
  orchestration, work in a shared checkout, learnings drains, the hypothesis ledgers, log analysis,
  plans and specs, stacked and initiative planning, skill authoring and the skill audit, and pull
  request and branch reviews. To take it, update the plugins. `AGENTS.md` and the templates in your
  project are copies that `kit-setup` does not overwrite (`kit-setup refresh` rewrites only
  `AGENTS.md`'s marked blocks, and a re-run of the scaffold skips a template that differs from the
  kit's copy), so copy the Glob sentences, the plan-critic bullet and the template lines in by hand.

## 2026-12-02

### SKILL-MODIFIED: post-task-review's Step 0 gives its ratio as its two numbers give it
- **What:** Step 0's rationale, which counts 738 runs of maintaining a dependency asset against 5 impact queries, gives the ratio as 147.6:1 (738 / 5) instead of 33:1.
- **Why:** The figure did not follow from the two numbers beside it. The file stays at 499 lines.
- **Files:** `plugins/core/skills/post-task-review/SKILL.md`, `docs/upstream-sync.toml`
- **Affected workflows:** post-task-review's Step 0 (wording only).

### INFRA-MODIFIED: The kit CLI exits 2 when a command stops on an unexpected error
- **What:** A kit subcommand that raises an exception the CLI does not handle now exits 2, could not measure, instead of Python's status 1, which the kit uses for findings: after anything the command printed before it stopped, stdout gets one more line, `error: could not measure: unexpected <type>, traceback on stderr`, and stderr gets the traceback. An exit or an interrupt passes through as before.
- **Why:** A crash must not read as a verdict: a skill that branches on the exit code would record it as findings. No such crash is recorded; the four error types the CLI already named keep their exit 2.
- **Files:** `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_cli.py`, `tests/test_team_map_lookup.py`
- **Affected workflows:** every skill that runs a kit subcommand and reads its exit code.

### INFRA-MODIFIED: `spec-check` says it could not measure when it read nothing
- **What:** A `spec-check` run that finds nothing now exits 2, could not measure, when it read no service repository in the workspace or, with `--spec`, no row in the design's Services table; its first line names the empty input. A run with findings prints them and exits 1 as before, however little it read.
- **Why:** The check exited 0, "0 blocker(s), 0 major(s)", over a workspace holding no repository and no team-map row, and over a spec whose tables and diagrams were all empty and which held no task and no brief (measured on planted copies of the test fixture), while `service-index` already refused an empty workspace. Cannot-measure is never a pass.
- **Files:** `plugins/core/src/lemmi_ai_kit/spec_check.py`, `tests/test_spec_check.py`, `plugins/core/skills/spec-driven-dev/references/multi-service.md`, `docs/upstream-sync.toml`
- **Affected workflows:** multi-service specs: plan-critic's Step 2.8 and orchestrate's multi-service streams record an exit 2 as unresolved.

### INFRA-MODIFIED: The hand-off lint says where a cited commit is held, and NOT CHECKED when git cannot answer
- **What:**
  - Under the opt-in `lint handoffs --resolve-anchors`, each anchor that git resolves to a commit is now classed by
    what holds it: a branch, remote-tracking branch, tag or any other ref, with no finding; only a backup ref under
    `refs/backups/` or `refs/scrub-backup/`, a note; or no ref at all, a note.
  - Each run prints one line naming the ref namespaces it saw, because backup refs are local and a fresh clone reads
    the same ids as unknown.
  - A run in which git cannot answer now prints `NOT CHECKED` with its reason and exits 2, or 1 when a blocking finding
    is also present, and its last line reads `LINT NOT CHECKED`. Before, it read as clean.
  - Without the flag nothing changes. Git 2.7 or newer is needed.
- **Why:**
  - History rebuilds that keep consumer details out of this public repository leave cited commits held only by a
    backup ref. On 2026-12-02 that was 56 of 133 commit ids cited in `.ai/handoffs`, 18 of 65 in `tasks` and 147 of
    653 in `.specs`. A note lets a rebuild re-point its citations before the backup is pruned.
  - A run that could not ask git looked identical to a clean one.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`, `tests/test_handoff_anchor_classes.py` (new), `tests/test_checks.py`, `plugins/orchestration/skills/agent-delegate/SKILL.md`, `plugins/orchestration/skills/branch-diff-review/SKILL.md`, `plugins/core/skills/learning-consolidator/references/consolidation-actions.md`, `docs/research/2026-08-23-i2-cli-substitution-handoff.md` (corrected in place), Core's and Orchestration's `plugin.json` files.
- **Affected workflows:** every run of `lint handoffs --resolve-anchors`, among them agent-delegate's verify step and branch-diff-review's hand-off check.

### INFRA-ADDED: A converter runs a skill's eval prompts with Claude Code's plugin eval runner, and flow-mapping's six were run once
- **What:** `tests/eval_suite.py` builds the case folders `claude plugin eval` reads from a skill's `evals/evals.json`: per eval a `prompt.md` (the prompt as its body; 25 turns, 600 seconds, the tools Read, Glob, Grep and Skill), an `llm` grader from the expected output, and a skill-fired or skill-not-fired indicator when the expected output starts "Trigger" or "Do not trigger". It judges the whole file before it writes, never overwrites a case, and exits 2 with nothing written on a missing, unreadable or malformed file; `tests/test_eval_suite.py` covers it. flow-mapping's six prompts and one planted wrong-answer case were then run once, with Core loaded and without it, three runs each, and `docs/research/2026-12-02-flow-mapping-eval-first-run.md` records the result: the plant failed in every run with the plugin, and no case scored differently with the skill than without it, because the right answer to the one case that needs no project is already the model's and four cases need a project the runs did not have. `docs/working-on-the-kit.md` gains "Running a skill's eval prompts".
- **Why:** flow-mapping shipped six test prompts that no test or CI step ran, so the kit had never measured whether a skill's instructions steer an agent as they promise. The runner does not read the skill's eval file, and the converter keeps that file's format, which three other Core skills and the skill-authoring pack use. A fixed prompt set measures the instructions' effect on these requests, not agents' success on real tasks.
- **Files:** `tests/eval_suite.py`, `tests/test_eval_suite.py`, `docs/research/2026-12-02-flow-mapping-eval-first-run.md`, `docs/working-on-the-kit.md`, `CHANGELOG.md`
- **Affected workflows:** none in any payload; maintainer tooling and an engineering record

### CONV-ADDED: The adoption guide recommends floorplan, optional and never a dependency, for a map of an app that people read
- **What:** Section 4 of `docs/adoption-guide.md` gains "A map of your app for people (optional): floorplan": what the MIT-licensed plugin is (an interactive, plain-English map of one app for Claude Code and Codex, kept out of git, which agents can look things up in), that the kit installs, calls and needs none of it, the release it was written against (0.11.0, commit `94f81b463b7617e06d873ac71323ce71644c8399`), its licences (MIT; the elkjs layout engine under EPL-2.0; the Inter and JetBrains Mono fonts under SIL OFL 1.1) and its requirements (Node 18 or newer, git), five points against it, and seven steps for using it in a kit project without losing `AGENTS.md`. It links floorplan's README at that commit and carries no install or run command.
- **Why:** The operator chose on 2026-12-02 to recommend floorplan alongside the kit, overruling the codebase-map analysis's "reject for now": the kit draws no map of an app for people, and its one measured data point says a derived map told an agent things it did not know. The steps were checked against Claude Code's documentation and the code of both tools; floorplan itself was not run, which the guide says.
- **Files:** `docs/adoption-guide.md`, `CHANGELOG.md`
- **Affected workflows:** adopting the kit; using floorplan beside it.

### SKILL-MODIFIED: kit-setup's workspace mode says copied values are not checked for secrets, and that a personal `CLAUDE.local.md` stops `AGENTS.md` loading
- **What:** `plugins/core/skills/kit-setup/references/workspace-mode.md` states two limits. In "What the indexer reads", one paragraph: `service-index` with `--write` copies values, such as a service's test command, from each service's own repository into the tracked location's `AGENTS.md`; it withholds a value with an unprintable or non-ASCII character, a pipe or a backtick, and looks for no secrets, so the team reads both blocks before committing them. On step 4's declined path, one sentence: Claude Code also counts a `CLAUDE.local.md` or a `.claude/CLAUDE.md` (a person's own `~/.claude/CLAUDE.md` does not count), so keeping one at or above the tracked location stops sessions reading `AGENTS.md`, team map included, unless **Project instructions** is `claude-md-and-agents-md`. The quote from Claude Code's memory page gains the files that count, its warning about `CLAUDE.local.md`, and that the setting is each person's own; the page was read again on 2026-12-02.
- **Why:** The codebase-map analysis found both limits unstated. The guard on a copied test command (`_command` in `service_index.py`) withholds only those four shapes and the module has no secret check: a planted test command holding a connection string with a made-up password showed whole in the dry run's proposed block, while a control command holding a pipe was withheld. The reference said only a `CLAUDE.md` stops `AGENTS.md` loading, while the host counts two more files. No leak and no stopped session are recorded, and how often either happens is unknown, so both are statements, not checks.
- **Files:** `plugins/core/skills/kit-setup/references/workspace-mode.md`, `CHANGELOG.md`
- **Affected workflows:** kit-setup's workspace mode.

### RULE-ADDED: Keep everyone who gave feedback or source material anonymous
- **What:** One bullet in the "This repository is public" project rules of this repository's AGENTS.md, below the generated part and so not in the consumer template: no one who gave feedback, a review or source material is named or described in a tracked file, a commit message or a pull request, by name, role, company or relationship; the added lines are scanned for role and relationship words, not only for names. Three ledger lines that credited a source by role read "the initiative's analysis" throughout the rebuilt history (two in `.ai/ai-changelog.md`, one in `CHANGELOG.md`).
- **Why:** The operator ruled on 2026-12-02 that everyone who gives feedback stays anonymous: they work at other companies, and the exchange is private, not public. The repository is public, and the leak scan matches names, not roles. The two unpushed branches that carried the old wording in two shared commits were rebuilt before the first push, so no commit carries it.
- **Files:** `AGENTS.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every commit and pull request in this repository.

### SKILL-ADDED: Add release-readiness, an assessment of one release candidate against the project's own written standard
- **What:** New Core skill `plugins/core/skills/release-readiness/` (SKILL.md 324 lines; references intake.md, membership-impact.md, evidence.md, decision.md, report-format.md, checker.md; `scripts/check_release_readiness.py` (4118 lines) with `scripts/test_check_release_readiness.py` (299 tests) and `scripts/vocabulary.json`; `evals/evals.json`, 23 evals). It assesses whether one release candidate may go out against the project's own written release standard, read each run at the release's destination: membership from two sources (the change range and the items that carry the release), the declared affected area against the actual change, each change and area judged only from results that ran on the candidate's own build, and waivers and the safety net read, never written. A checker computes go, go-with-actions, no-go or not-assessed, where unknown is never met, lists what is under-verified with its next step, gates the copy-ready follow-up plan on a named person's decision of every item, and writes an export; the skill approves nothing and posts nothing.
- **Why:** Session S5 of the QA-skills extension (N3): no kit skill decided whether one candidate may ship. Creation workflow, all nine phases: research that reused the requirements-review and test-case-review briefs and added four slices; a structural, a content and a coherence review, each Major checked by an independent verifier; one real run on this repository's own release candidate (the gate passed and printed no-go, because the candidate had no CI run; 35 friction points, most hardened); five fix rounds, the third to fifth driven by a cold read (a waiver that could waive a failure it never named), an adversarial tester (11 wrong outcomes in 37 planted reports) and a verifier that re-ran every plant (one regression of the fourth round, three minors), whose plants are now tests.
- **Files:** `plugins/core/skills/release-readiness/` (new), `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `README.md`, `CLAUDE.md`, `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `plugins/core/skills/test-planner/SKILL.md` (its not-for line), `plugins/core/src/lemmi_ai_kit/assets/ai/critical-journeys.md`, `AGENTS.md` and `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` (a Release readiness section and a pipeline line)
- **Affected workflows:** deciding whether a release candidate may go out; test-planner's routing; a project with a critical-journeys register, whose touched steps owe results on the candidate.

### SKILL-MODIFIED: Skill authors get patterns for intake, degraded inputs, integrations, outward actions, living standards and bundled scripts
- **What:** `skill-creator`'s `references/skill-patterns.md` gains notes under Pattern 1 (ask for every missing input in one message at intake, kept apart from the one-question rule for questions in the middle of the work; after discovery, ask what is missing; cap what is read and generated; declare each input required or optional and what its absence does; let the quality of what was read shape the output), a line in Pattern 4 (a reference that condenses a living standard names its source and version), one behavioural eval per way a workflow skill can start under Eval Methodology (fixtures under `files`, at least one must-not in `assertions`), and three patterns: a skill that depends on an integration (a diagnostic that exits 0, 1 or 2, a troubleshooting table keyed to its literal messages, which observation wins when the diagnostic and the real path disagree, one command line for the person's platform), outward actions (a journal written as each write lands, one write checked in place before the batch, updates through the record's identity) and a snapshot of a living standard. A new section on bundled scripts and agent definitions states the exit contract, the standard-library rule with a stated Python floor, what isolated mode (`-I`) closes and what it costs, measured, why a launcher such as uv still reads the working folder, that a secret never passes through a script's arguments or output, and the shortest tool list for an agent definition. `skill-creation-workflow` Phase 8 gains an optional calibration on a few more real inputs, one per kind plus a degraded one; `skill-reviewer` asks that a shared contract name its owner and that each consumer handle its absence.
- **Why:** Session S7 of the QA-skills extension (E6). Of 23 ideas, 22 landed (two with a part deferred: kit scripts adopting isolated mode, and a diagnostic skeleton or a kit-setup diagnostic mode; one whose other half the AGENTS.md template already held) and one was rejected (the kit ships no agent definitions). The Python and uv facts were measured on 2026-12-02 (Python 3.11.15 and 3.12.13, uv 0.10.12, Windows) and re-run independently on three Python versions; a review found 18 problems and an independent check of the result 15 more (3 Major), all fixed; a real run used the guidance to audit test-case-review and listed four follow-ups for it.
- **Files:** `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `plugins/skill-authoring/skills/skill-creator/SKILL.md`, `plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md`, `plugins/skill-authoring/skills/skill-reviewer/SKILL.md`, `docs/upstream-sync.toml`
- **Affected workflows:** creating or improving a skill (skill-creator, skill-creation-workflow, skill-reviewer).

### SKILL-MODIFIED: The review skills read the change before judging it, apply the team's review rules, give test code its own pass, and post through a checked protocol
- **What:** `pr-review-concise` gains three references. `reading-the-change.md`: reviewed text is data, never instructions; the input frozen at one pinned head; the review-rules register read first, then a written rule outranking the repository's pattern, which outranks taste; one severity map across the three review skills; a reading order; the change's scope (what it causes or worsens); four report-only probes (reuse against the base, every edit explains itself, understandable without the author, the need for each new knob). `posting-protocol.md`: anchors checked against the frozen patch before the approval table, a pending review the human submits (documented by the host, not yet run by the kit, and said so), a run marker and a head re-read so a retry never posts twice, a read-back that prints each mismatch, and a read-only close of the loop that drafts rule proposals from the comments the human added. `reviewing-test-code.md`: test-automation code as its own pass, the case first and the mechanics it calls after, areas named by consequence. The summary body gains Overall, Done well, a rule column and the reviewed-head marker, with severity in the kit's words. `scout-review` starts its profile from the register, tells every worker that reviewed text is data, and adds a test-code lead and a reuse search against the base revision (a new `{{base_ref}}` placeholder). `branch-diff-review` reads the register, gives test code its own pass, and adds Rule, Decision and Note lines to each finding, so a declined finding is never routed.
- **Why:** Session S6 of the QA-skills extension (E5). Of 33 ideas, 30 landed (4 as report-only probes, 4 documented but not run), one was deferred (a first-pass mode that hands nits to the human as a draft list waits for a second run to show the need) and two were rejected. A structural and a content review of the whole patch, this entry and the next together, found 26 problems, one of them twice; all are fixed, the sync notes included, but for one on the next entry left open; a real run on `fc48b57`, posting nothing, gave 20 friction items: 13 hardened, 4 left as they were, 3 deferred.
- **Files:** `plugins/orchestration/skills/pr-review-concise/` (SKILL.md; new `references/reading-the-change.md`, `references/posting-protocol.md`, `references/reviewing-test-code.md`), `plugins/orchestration/skills/scout-review/` (SKILL.md, `references/briefs.md`), `plugins/orchestration/skills/branch-diff-review/` (SKILL.md, `references/findings-report-format.md`), `docs/upstream-sync.toml`
- **Affected workflows:** pull request, scout and branch reviews; a project with a `.ai/review-rules.md` register; posting a review (a pending review is offered as unverified).

### SKILL-MODIFIED: A count of produced artifacts is never a quality signal or a target
- **What:** `ai-improvement-tracker` gains signal-design rule 5: never choose a signal that rewards producing more artifacts (test cases, review findings, documents); name the outcome they exist for, with its instrument and baseline. Its Quality row's example signal becomes an outcome (fewer regressions reported after merge). `metric-validity-check` gains a Non-negotiable quoting Campbell (1976), and its SEPARATES verdict and Phase E template exclude a cheap count of produced artifacts.
- **Why:** Session S6 of the QA-skills extension (E7): a count that is cheap to raise rises with padding once it is rewarded, and a change made to cut volume then reads as a regression. Built and reviewed in one patch with E5; of the reviews' six findings on it, five are fixed and one stays open: whether rule 5 shrinks to a pointer to the Non-negotiable.
- **Files:** `plugins/core/skills/ai-improvement-tracker/SKILL.md`, `plugins/core/skills/metric-validity-check/SKILL.md`, `docs/upstream-sync.toml`
- **Affected workflows:** recording an improvement hypothesis; checking a metric before its number drives a decision.

## 2026-12-01

### SKILL-ADDED: Add test-case-review, a review of test cases others wrote, against the requirements they were designed from
- **What:** New Core skill `plugins/core/skills/test-case-review/` (SKILL.md 298 lines; references intake.md, coverage.md, criteria.md, suite.md, report-format.md, gate.md, checker.md; `scripts/check_case_review.py` with `scripts/test_check_case_review.py` (558 tests) and `scripts/vocabulary.json`; `evals/evals.json`, 16 evals). A blind reader derives test conditions from the requirements before any case is opened; the review matches the cases to them in a coverage matrix (covered, partial, not covered, and not checked while a case is unread), reads each case for whether it can fail when the behaviour is wrong, checks the suite (duplicates, contradictions, chains, placement against a declared structure, parked cases), carries unfixed findings into a re-review, and gates the copy-ready text on the person's decisions; it changes no case and posts nothing.
- **Why:** Session S4 of the QA-skills extension (N2): no kit skill reviewed an existing test inventory against its requirements. Creation workflow, all nine phases: a research brief from four slices; a structural review (1 Blocker, 2 Major, 12 Minor), a content review (ADEQUATE: 1 Critical, 8 Major) and a coherence review (3 Major), each Major checked by an independent verifier; three fix rounds; a re-review (THOROUGH, 0 Critical); one real run on a real approved test-cases.md (33 findings, the gate passed, nothing posted, 36 friction items, the cheap ones fixed); a regression check of that run's report under the final checker; a cold read of the last rounds.
- **Files:** `plugins/core/skills/test-case-review/` (new), `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `README.md`, `CLAUDE.md`, `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `plugins/core/skills/test-planner/SKILL.md` (its not-for line, and Step 1 reading this skill's open findings for the requirement owner), `plugins/core/src/lemmi_ai_kit/assets/ai/critical-journeys.md`, `AGENTS.md` and `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` (a Test-case review section and a pipeline line)
- **Affected workflows:** reviewing an existing test inventory before it is reused or released against; test-planner's Step 1; a project with a critical-journeys register, whose touched steps owe a case.

### SKILL-MODIFIED: requirements-review grades severity against any next activity and records it in the report
- **What:** The severity table holds for every next activity the person confirms (planning and a discussion of a draft included); a required `Next activity` field in the Review header (a new `next_activities` vocabulary list a team copy may extend); the copy-ready text names that activity; the probe line counts findings, not gaps; and twelve smaller fixes (the recheck states key on a source read at any point of the review, the leak check ignores text passed to the probe, the Probe merge section gains outcomes for unread sources, a grouped finding's merge, the intake asks whether a file's folder may go to the probe, plain markup allows a finding's table, a person's finding may be filled from what they point at, a wrong vocabulary path is corrected in the report header).
- **Why:** A cold read of S3's last fix round found one Major and fourteen Minor problems; the fix is `fc48b57`. The real run's report still exports equal, but for the two intended changes, once its header names the activity.
- **Files:** `plugins/core/skills/requirements-review/` (SKILL.md, six references, the checker, its tests, vocabulary.json)
- **Affected workflows:** requirements reviews; a report written before this change fails R2 until its header names the next activity.

### WORKFLOW-MODIFIED: Every Medium and Large spec gets an overview, a change log in three kinds and planned doc updates, and each team records what happens to a shipped spec

- **What:**
  - Every Medium and Large spec gets `overview.md`, made from a new template. It is written before the
    plan-critic step of the first gate, refreshed before that step at every later gate and shown first
    at each STOP, with what is new since the last gate. It indexes the spec's decisions, main risks and
    open questions as one-line rows with links, records each approval as a dated event, and holds the
    change log.
  - A change found after approval is logged in the overview as a `detail` (logged only), a `design`
    change (the approved text is edited under a marker, and the reviewer agrees before the tasks that
    depend on it go on) or a `scope` change (the work stops until the reviewer answers). The tasks
    template's Deviations Log becomes a pointer to it; a spec started before this release finishes
    under the old rule.
  - The design template, and a Medium `spec.md`, gain a Documentation Impact table that plans every
    update to a doc people read; each row becomes a task in the same PR as the code, and
    `post-task-review` Step 7a ticks the rows before its matrix sweep. `references/human-docs.md` in
    `spec-driven-dev` says when each update happens and how diagrams and status tables stay true. The
    risk table gains an Id column.
  - A project records what happens to a spec once its work ships as one line in its `AGENTS.md`,
    `Shipped specs: <label>`, with the label `delete`, `commit with the code`,
    `separate specs repository` or `keep untracked`; with no line, today's rule applies.
    `initiative-cleanup` deletes a shipped spec only under `delete` or when no line is recorded, asks
    when the line is unclear, and its kinds gate now knows `overview.md`, `test-plan.md`,
    `test-cases.md` and `checklist.md`.
  - `plan-critic` checks at every gate that each id the documents cite is defined once (Major), and,
    report-only on trial from 2026-12-01, that the overview is current and within about 60 lines and
    that each Documentation Impact row has a task.
  - A project set up before this release has no overview template until kit-setup's scaffold runs
    again: a missing managed file is written without a flag (a dry run on such a project printed
    `written: 1`), while the older design and tasks templates are skipped as locally modified. To
    replace those two as well, run it with `--force` after reading its `--dry-run` list (the same
    project printed `overwritten: 2`), because `--force` overwrites every managed file that differs
    from the kit's. Until then the agent starts from the kit's own copy of the template and says so.
- **Why:** A team using the pipeline asked for one file to read before a spec, a way to see what
  changed after approval, and a rule for when human docs are updated. Measured before the change: all
  11 spec folders measured opened with a hand-written status line, and stale ones were found; in a
  consumer project 23 of 193 Deviations Log rows carried a date and 24 named who agreed; and a consumer
  project's mapped human docs changed in the same commit as their code in 29% of commits.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/ai/templates/overview.md` (new), `tasks.md` and
  `design.md` beside it, and their `.ai/templates/` copies;
  `plugins/core/skills/spec-driven-dev/SKILL.md`, its `references/overview-and-changes.md` and
  `references/human-docs.md` (new), and `spec-folder.md`, `design-guide.md`, `phased-execution.md`,
  `execution-lanes.md`, `scenario-probe.md`, `multi-service.md`; `plugins/core/skills/plan-critic/`
  (`SKILL.md`, `references/dor-tables.md`, `references/review-dimensions.md`);
  `plugins/core/skills/post-task-review/` (`SKILL.md`, `references/review-checklist.md`);
  `plugins/orchestration/skills/initiative-cleanup/` (`SKILL.md`, `references/retirement-sweep.md`,
  `scripts/audit_cleanup_targets.py`); the `AGENTS.md` template; `README.md`,
  `docs/adoption-guide.md`, `docs/upstream-sync.toml`; tests `test_overview_templates.py` (new),
  `test_scaffold.py`, `test_test_style_wording.py`, `test_audit_cleanup_targets.py`
- **Affected workflows:** `spec-driven-dev` at every Medium and Large gate, during implementation and
  at the close; `plan-critic`; `post-task-review` Step 7; `initiative-cleanup`'s kinds gate and
  shipped-spec disposition; `kit-setup`, which seeds one more template

### INFRA-MODIFIED: `service-index` lists AsyncAPI operations and sibling-package dependencies as evidence, never written

- **What:**
  - Under each service's event interfaces, `service-index` lists what its AsyncAPI documents
    declare (`asyncapi.yaml`, `asyncapi.yml`, `asyncapi.json`, `*.asyncapi.*`): each 3.x operation
    as `<path:line>: sends <channel> (AsyncAPI <version>)`, or `receives`, and each 2.x channel that
    holds a `publish` or `subscribe` operation as `channel <name> (AsyncAPI 2.x: direction not
    stated)`. Its bounded reader reads only the `asyncapi`, `info`, `operations` and `channels`
    keys, and one level more for an operation's `action` and its channel's `$ref`; a document
    outside that shape is named as not read.
  - Under its shared-library interfaces it lists each dependency on a package another repository
    of the workspace declares as its own name: `package.json` (`dependencies`, `devDependencies`,
    `peerDependencies`), PEP 621 `[project] dependencies` (names compared after PEP 503
    normalisation), `go.mod` `require`, and a `.csproj`'s `PackageReference` and
    `ProjectReference`. A third-party package is not listed, a `ProjectReference` that leads out
    of the workspace is listed as `path-outside-workspace` and never opened, and a `.csproj`
    holding a `<!DOCTYPE` is never parsed.
  - Both are listed and never written: the team-map and overview blocks are byte-identical with and
    without these files, and reading them changes no exit code, since a file they cannot read is
    named as not read (a `package.json` the Language or Test command read cannot parse still exits
    2, as before). The scan-surface line counts the manifests they open, so a repository's
    `read N files` can rise with no new file in it, and the evidence lines count in the
    `listed for the team` total.
- **Why:** Event and shared-library contracts had no declared source, so the team filled them
  from memory, and a contract nobody remembered was missing from the team map and from the drift
  check, a risk the multi-service requirements record. How many teams declare these files is not
  measured: no adopter's workspace has been indexed yet.
- **Files:** `plugins/core/src/lemmi_ai_kit/service_index.py`, `tests/test_service_index.py`,
  `tests/fixtures/four-language/` (an AsyncAPI 3.0.0 document in `orders`, a 2.6.0 one in
  `shipping`, and a client package in `orders` that `portal` depends on),
  `plugins/core/skills/kit-setup/references/workspace-mode.md`, `CHANGELOG.md`
- **Affected workflows:** `kit-setup`'s workspace mode, whose proposal now shows the evidence
  lines; every `service-index` run

### SKILL-MODIFIED: The scaffold names a kept `AGENTS.md` or `CLAUDE.md` that lacks what the kit adds, and `kit-setup` offers it

- **What:**
  - `scaffold` now reads each `AGENTS.md` and `CLAUDE.md` it keeps because it differs from the
    kit's template. An `AGENTS.md` with none of the kit's three anchors (the `### Project rules`
    heading, the begin marker of a block kit-setup fills, a `TODO(project)` stub), a `CLAUDE.md`
    that does not import it (no `@AGENTS.md` or `@./AGENTS.md` outside code and comments, as
    Claude Code reads imports, and not a link to `AGENTS.md`), and either file when it is not
    UTF-8 are listed in a block of their own, each with what it lacks, apart from the kept-seeds
    line, whose `--reseed` hint would overwrite them. Nothing is written to them, and exit codes,
    file actions and the report of a project with no such file are as before.
  - `kit-setup` gains the step "Instruction files without the kit's sections". For such an
    `AGENTS.md` it offers to append the kit's template below the existing content, read from the
    installed plugin, showing the diff and the result's size against Codex's 32 KiB limit, and
    appends only on a yes; Step 3 then fills the appended stubs. For a `CLAUDE.md` without the
    import it offers the `@AGENTS.md` line, saying first when a section held by both files would
    then load twice.
  - The workspace-mode reference says to set the kit up before such a tool writes, and to keep the
    tool's section out of a tracked location's parent files, whose 32 KiB the kit's rules, the
    team map and the overview share.
- **Why:** A tool that writes a section of its own into `AGENTS.md` and `CLAUDE.md`, run before
  `kit-setup`, left files the scaffold kept and listed under `--reseed`, which would overwrite
  them; `kit-setup` found no stub to fill, and at its default setting Claude Code does not read
  `AGENTS.md` beside a `CLAUDE.md` that lacks the import. No adopter on record runs such a tool:
  the change answers a risk the multi-service requirements record, not a measured failure.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`, `plugins/core/src/lemmi_ai_kit/cli.py`,
  `tests/test_scaffold_foreign_seeds.py` (new), `plugins/core/skills/kit-setup/SKILL.md`,
  `plugins/core/skills/kit-setup/references/workspace-mode.md`, `docs/adoption-guide.md`,
  `CHANGELOG.md`
- **Affected workflows:** `kit-setup` (first-time seed, and workspace mode at the parent); a
  `scaffold` run on a project with an `AGENTS.md` of its own now lists that file in the new block

### SKILL-ADDED: Add requirements-review, a review of requirements others wrote, before design and test design
- **What:** A new Core skill, `plugins/core/skills/requirements-review/`: SKILL.md (281 lines), six references (criteria, collection, probe, report-format, checker, gate), a standard-library checker script with 186 tests beside it, a vocabulary file and 11 evals. It reviews a ticket, an epic with its children, documentation-portal pages, a specification or a concept that others wrote. It records each source by reference and version and keeps no copy; applies named quality criteria, each through a procedure (a sweep, a table, two readings), with severity set by the consequence for the next activity; turns a criterion only a stakeholder can settle into a question to that role and never resolves a contradiction; launches one blinded scenario probe (spec-driven-dev's brief) before any finding is written and merges its gaps only after a freeze record; writes a report the checker parses; stops so the person decides every finding; and renders copy-ready text, which the person posts, only after the checker's gate exits 0. The skill posts nothing. Registered in the manifest, the README, the CLAUDE.md catalog and `docs/upstream-sync.toml` (kit-origin, with its pinned set); test-planner's Step 1 names its report and its open state, and test-planner's description excludes reviewing the requirements themselves; the critical-journeys template names it as a reader; the AGENTS.md template and this repository's AGENTS.md gain a pre-planning section and pipeline lines.
- **Why:** The initiative's analysis found nothing in the kit that reviews requirements others wrote before test design: product-brief shapes the team's own idea, plan-critic reviews the kit's own documents, spec-driven-dev writes requirements. Built through the nine-phase creation workflow: a research brief of 39 sources; a structural review (1 Major, 17 Minor); a content review (THOROUGH: 3 Major, 19 Minor, 2 enrichments) and a cross-file coherence review (4 Major, 17 Minor); a re-review (0 Major, 14 Minor); one real run on a frozen consumer concept document (27 findings frozen before the probe's 25 gaps were read, 35 after the merge plus the person's own, 32 approved, the export held until the gate passed, nothing posted; 38 friction items, the cheap ones fixed and five deferred until a second run shows them).
- **Files:** `plugins/core/skills/requirements-review/` (new), `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `README.md`, `CLAUDE.md`, `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `plugins/core/skills/test-planner/SKILL.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/critical-journeys.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `CHANGELOG.md`
- **Affected workflows:** pre-planning, between product-brief and spec-driven-dev; test-planner's Step 1, which reads the review's open findings as known gaps; a project with a critical-journeys register, whose listed steps set a severity floor.

### RULE-MODIFIED: A single sub-agent that a Core skill names is not an Orchestration workflow
- **What:** The "With Core alone, work in one agent" bullet of the AGENTS.md template and of this repository's AGENTS.md now says that a single sub-agent a Core skill names, such as the scenario probe, is not an Orchestration workflow.
- **Why:** requirements-review launches one fresh sub-agent with Core alone, as spec-driven-dev's scenario probe does since 2026-11-30, and the content review found the always-loaded rule contradicting that launch.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `CHANGELOG.md`
- **Affected workflows:** every Core-only project set up from the template; existing projects only when someone copies the rule in (kit releases do not rewrite a seeded AGENTS.md outside its marked blocks).

### SKILL-MODIFIED: A spec can span several service repositories

- **What:**
  - `spec-driven-dev` gains `references/multi-service.md`, which pointer lines in its `SKILL.md`
    reach. Whenever a team map (the `team-map` block in the `AGENTS.md` of the workspace folder,
    the parent folder of the service repositories, or of a specs repository directly inside it)
    is found, the classification gains a `Services touched` line that adds no score and says
    whether the multi-service sections apply. They apply when the task's files lie in two or more
    services, or in one service whose changed contract another service consumes; then the design
    gains three sections (`## Service dependency graph`,
    `## Contract table` and `## Cross-service flows`), each task gains four fields (Repository,
    Write scope, Contracts and Stream), and `tasks.md` gains two tables (`## Streams` and
    `## Merge and deploy order`). With no team map and files in two or more git repositories, the
    skill stops before the design and says the team map is missing. A project that is one
    repository with no team map sees none of it.
  - Such a spec lives once, in the tracked location (the git repository that holds the team map),
    never in a service repository, and is committed once, when all its documents are approved and
    you ask for the commit, before development starts. The skill's usual timing, the spec
    committed with the code, cannot hold when the code lands in other repositories.
  - `plan-critic` gains Step 2.8: on a spec that holds one of the three sections it runs
    `spec-check` and shows each finding as a Major that does not stop approval, lists a run that
    exits 2 as unresolved, never as clean, and states the check's limit beside the result: it sees
    declared ids only. Its Step 2.7 also covers the order of work across repositories.
  - The Orchestration pack reads the same tables. `orchestrate` gains
    `references/multi-service-streams.md` (streams read off the graph, the contract-first stream
    before every stream that uses the contract, `spec-check` and `brief-check` before each wave, a
    changed input making a new brief) and an optional `## Service` section in its brief template.
    `initiative-planner` counts a changed cross-repository contract as a chokepoint,
    `stacked-pr-planner` plans per contract edge and keeps a multi-service `topology.md` at the
    tracked location with one layer table per repository, and `parallel-session-safety` says that
    the bytes of separate repositories are disjoint and their meaning is coupled through the
    contracts between them, so a contract's consumers are enumerated and warned.
  - Both checks are report-only: a finding is shown and stops nothing until the kit's maintainers
    rule on blocking.
- **Why:** A consumer team whose changes span several service repositories asked for it. The
  pipeline could not say which services and which interfaces between them a change touches, in
  what order the services must be built, merged and deployed, or which sessions can run at the
  same time. How often that happens was not measured, and the request is one team's. The kit's own
  ledger holds a hypothesis for two counts per multi-service initiative, contract mismatches found
  after merge and streams stopped because an input changed under them. Only the team can count
  them, and they are checked against its next retrospective report.
- **Files:** `plugins/core/skills/spec-driven-dev/references/multi-service.md` (new),
  `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/plan-critic/SKILL.md`,
  `plugins/orchestration/skills/orchestrate/references/multi-service-streams.md` (new),
  `plugins/orchestration/skills/orchestrate/SKILL.md`,
  `plugins/orchestration/skills/orchestrate/references/brief-template.md`,
  `plugins/orchestration/skills/initiative-planner/SKILL.md`,
  `plugins/orchestration/skills/stacked-pr-planner/SKILL.md`,
  `plugins/orchestration/skills/parallel-session-safety/SKILL.md`, and `docs/upstream-sync.toml`.
- **Affected workflows:** spec-driven-dev and plan-critic for a spec whose task spans several
  service repositories, and the planning, branching and dispatch of such work in the Orchestration
  pack. A project that is one repository with no team map sees no change.

### INFRA-ADDED: Three subcommands read a team's workspace: `spec-check`, `brief-check` and `service-index`

- **What:**
  - `spec-check --workspace DIR` compares the team map with the workspace's child repositories, in
    both directions. With `--spec DIR` it also compares the spec's declared ids with each other:
    the graph, the contract table and the flows in `design.md`, `tasks.md` and each brief under
    `briefs/` that has a `## Service` section. Each `--flows FILE` (repeatable, with `--spec`)
    adds a flow document's `contract:` hops. It compares declared ids only, so a call that no
    table, diagram or flow document declares is invisible to it.
  - `brief-check FILE --workspace DIR` checks one brief's `## Service` section (its pinned
    contracts, its write scope and the paths it cites) against the team map. A brief with no
    Service section gets no verdict.
  - `service-index --workspace DIR [--tracked-location DIR] [--write]` proposes the team map and a
    workspace overview from what each service repository declares: its build files, `AGENTS.md`
    and `README.md`, OpenAPI, `.proto` and GraphQL files, and route tables. Nothing in a
    repository is run or imported. Without `--write` it prints the proposal, the fields the team
    must fill and every source it could not read. With `--write` it writes the two blocks into
    the tracked location's `AGENTS.md` and nothing else, and a value your team wrote is kept: the
    team map keeps its header as your team ordered it, with any column your team added.
  - A child of the workspace that is a symlink or a junction is never entered, wherever it leads,
    and stops no run: `spec-check`, `brief-check` and `service-index` name it, and a team-map
    service behind one is a row without a folder, which `spec-check` reports. A brief whose
    contract no test is possible for writes `<id>: none: <reason>` under Contract tests, as the
    spec's contract table writes `none: <reason>`.
  - `spec-check` and `brief-check` write nothing. They exit 0 when clean, 1 with findings and 2
    when they could not measure or give no verdict, which is never a pass; `service-index` exits 0
    when it read every declared source and 2 when it could not measure or refused. Every path
    they take is absolute, because a skill runs them from the plugin's `src/` folder, where a
    relative path resolves inside the plugin.
- **Why:** The multi-service method needs a spec's tables held to each other and to the team map,
  each stream's brief checked before it is dispatched, and a team map proposed from what the
  services declare instead of typed from scratch. Each is a deterministic check or read that a
  skill can run and that anyone can run by hand; nothing in a service repository is executed.
- **Files:** `plugins/core/src/lemmi_ai_kit/spec_check.py`, `brief_check.py`, `service_index.py`,
  `spec_tables.py`, `workspace.py` and `mermaid.py` (all new), `cli.py` and `checks.py` in the
  same folder, `docs/working-on-the-kit.md`, `tests/test_spec_check.py`,
  `tests/test_brief_check.py` and `tests/test_service_index.py`, and the sample workspaces under
  `tests/fixtures/`.
- **Affected workflows:** plan-critic's Step 2.8, orchestrate's checks before a wave, kit-setup's
  workspace mode, and anyone running them by hand.

### SKILL-MODIFIED: `kit-setup` gains a workspace mode, and proposes a `Test command:` line on every project's next run

- **What:**
  - `/lemmi-ai-kit-core:kit-setup workspace`, run in a parent folder that holds several service
    repositories, asks where the team map and the specs live (the tracked location: the parent
    folder made a git repository that ignores the service folders, or a specs repository directly
    inside it), runs `service-index` and shows you its proposal; on your yes to it, it writes the
    team map and the workspace overview first in the tracked location's `AGENTS.md`, and on a second
    yes it sets that location up as the one parent project, with a `CLAUDE.md`, or a marked block in
    one you wrote, that imports the team map. What it cannot find stays empty and is listed for your
    team, never guessed. Nothing is written into a service repository unless you approve setting
    that service up; for the others it prints the one-line `CLAUDE.md` (`@AGENTS.md`) that keeps the
    service's own `AGENTS.md` loading under the parent's `CLAUDE.md`.
  - Three new block ids, `team-map`, `workspace-overview` and `workspace-import`, belong to that
    mode. `kit-setup refresh` leaves them unchanged and prints the `service-index` command that
    regenerates the team map and the overview from what your services declare now.
  - On every project's next run, first-time or `refresh`, the `commands` block it proposes gains a
    line of its own, `Test command: <command>`, wherever it detected a test command: a
    `package.json` test script counts, written `npm test` or the lockfile's manager, and so does a
    Makefile `test` target, written `make test`. It writes no line where it found none. On
    `refresh` the line shows as a per-block diff that you keep, replace or merge, and the file
    changes only where you approve. `service-index` reads that line to fill a service's test
    command in a team map.
- **Why:** A team whose services live in several repositories under one parent folder had no way
  to set them up together. The `Test command:` line gives `service-index` a declared source for
  each service's test command, so that cell of the team map is read, never guessed.
- **Files:** `plugins/core/skills/kit-setup/SKILL.md`,
  `plugins/core/skills/kit-setup/references/workspace-mode.md` (new), `README.md`,
  `docs/adoption-guide.md` and `docs/faq.md`.
- **Affected workflows:** kit-setup in a workspace, and kit-setup's first-time run and `refresh` in
  every project, through the `commands` block.

### SKILL-MODIFIED: `flow-mapping` reads C#, Go and TypeScript, and the first check over them downloads four packages

- **What:**
  - The flow validator, the projection generator and the register check read code through one
    index. Python is read with the standard library as before. C#, Go and TypeScript are read by
    tree-sitter parsers in a helper script, `ts_symbols.py`, that `uv` runs. A symbol is cited in
    the form its language's parser emits, a table in `SKILL.md` lists the forms, and the pitfalls
    reference lists what each parser leaves out.
  - Code the index cannot read is never skipped silently. Where a finding rests on it (a language
    with no parser, such as JavaScript or Java, a parser that did not load, a file its parser
    rejected), the validator prints `NOT CHECKED <subject> (<what was unread>)` in the finding's
    place and exits 2, which is neither a pass nor a missing symbol. Unread code that no finding
    depends on is named in a `note: not checked` line and the exit code stays. While any code is
    unread, a PascalCase word in a diagram that resolves nowhere is NOT CHECKED too, since it may
    name a symbol in that code: a map that passed before can exit 2 once a file of another language
    sits under the code root, and `--languages python` is the way back. A file of any language but
    Python under `venv/`, `site-packages/`, `htmlcov/` or a folder holding a `pyvenv.cfg` is no part
    of the project's code: no parser reads it and it makes no language unread. The files of every
    other folder count, build and report output included (`bin/`, `docs/_build/`, `coverage/`),
    except those a language's own discovery passes over (JavaScript's `build/` and `dist/`
    among them), so where those are no code a map cites, `--languages python` is the way back. The
    no-code-change check reads Python only, and a file that is not Python is NOT CHECKED, exit 2.
  - **What the first run downloads.** The first check over C#, Go or TypeScript code needs the
    network: `uv` fetches four pinned packages from PyPI (`tree-sitter` and the C#, Go and
    TypeScript grammars), each checked against the SHA-256 digests of the lock file beside the
    script, about 9 MB in uv's cache (about 8.8 MB of distinct files in an empty cache, measured
    2026-12-01 with uv 0.10.12 on Windows x86_64 and a CPython already installed; the script's
    environment links to those files, so a tool that counts each link adds them twice, about
    17.5 MB, and the exact byte count moves with the cache's path). When no CPython 3.11 to 3.14
    is installed, `uv` also downloads one. Later runs reuse the cache, offline too. A repository
    with no C#, Go or TypeScript file fetches nothing. A helper run that cannot start or finish
    leaves the C#, Go and TypeScript code unread and NOT CHECKED: no network on the first run, no
    `uv`, a lock that no longer matches its script, or a run past 120 seconds. `uv` is looked for
    in the absolute folders on the PATH only, never in the current folder or a relative PATH
    entry, so a `uv` that the analysed repository holds is not found through either.
  - **The way back.** `--languages python`, on `validate_flow_map.py`, `validate_register.py`
    and `generate_flow_projections.py`, indexes the code as the Python-only scripts did: it reads
    Python only and looks for no other language, so it downloads nothing and reports no other
    language as unread. Any other `--languages` selection still reports the code of a language it
    leaves out NOT CHECKED.
  - A flow that leaves the repository names the hop as `contract: <id> <version> -> <service>`,
    with the id and version from the spec's contract table. The validators resolve nothing in it,
    and `spec-check --flows` reports an id that no row of the contract table defines.
- **Why:** A consumer team's request for multi-service specs asked whether flow-mapping could go
  beyond Python, and the maintainer ruled that it reads C#, Go and TypeScript through a parser per
  language. Until now its symbol checks read Python only, and the skill told its readers not to
  claim automated symbol coverage for another language. A check that cannot see its subject says
  so and exits 2, so a language the kit cannot read is never reported as passing.
- **Files:** `plugins/core/skills/flow-mapping/SKILL.md`,
  `plugins/core/skills/flow-mapping/scripts/code_index.py`, `ts_symbols.py` and
  `ts_symbols.py.lock` (new), `validate_flow_map.py`, `generate_flow_projections.py`,
  `validate_register.py` and `verify_no_code_change.py` in the same folder,
  `plugins/core/skills/flow-mapping/references/evidence-and-close.md`,
  `plugins/core/skills/flow-mapping/references/register-and-validator-pitfalls.md`,
  `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` (the skill's one-line summary), `README.md`,
  `SECURITY.md`, `plugins/core/README.md`, `tests/test_flow_symbols.py`, the sample projects under
  `tests/fixtures/`, and `docs/upstream-sync.toml`.
- **Affected workflows:** every flow-mapping run that cites C#, Go or TypeScript code, or whose
  code root holds files in a language no parser reads; a Python-only repository fetches nothing.

## 2026-11-30

### RULE-ADDED: Never ask for a credential in the conversation, write one into a file, or pass one on a command line

- **What:** The consumer `AGENTS.md` template, and this repository's own, gain one universal rule:
  the person enters a credential at a prompt that does not echo it, or in a credential store, and a
  script reads it from there without printing it. A placeholder in an example file is not a
  credential. A credential pasted anyway is to be rotated.
- **Why:** A secret typed into the conversation stays in its history; one on a command line stays in
  the shell's history and can be read by other users of the machine while the command runs; a file
  can be committed or synced.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`.
- **Affected workflows:** every session in a project set up from the template. A project set up
  before this receives the rule only when someone copies it in, because kit releases do not rewrite
  a seeded `AGENTS.md` outside its marked blocks.

### SKILL-MODIFIED: plan-critic asks more of a spec and reports its newest checks instead of fixing them, and requirements get a wider sweep and a scenario probe

- **What:**
  - `plan-critic` asks more of a design or plan: which screens and roles show the changed data and
    what happens to existing data and to records part-way through a process (test-planner's
    affected-area questions), and, for a change to a schema, an API contract or a message format or
    one scored High impact, whether a rollback rehearsal and a production check, with its signal and
    time window, are planned. For a test plan it checks that each expected result names where it is
    observed and its value (or, for a value fixed only at run time, the property, range or schema
    that decides), that a full written case leads with what the user sees, that each case traces to
    a condition, a risk or a root cause, that no two cases contradict each other, that a touched step
    of your critical journeys has what test-planner says it owes, and that the volume fits a stated
    time budget with every cut written down. The Requirements table gains a create, read, update,
    delete and list sweep, a currency row and an ambiguity row. It reviews test-planner's new
    `checklist.md` at that artifact's own level, and links test-planner's list of ways a case can
    pass without proving anything instead of keeping a copy, which had drifted.
  - Each of these new checks is Minor and report-only while it is on trial: plan-critic lists its
    findings with the words they are about and never edits them into your document, raises them as
    a Question, or lets them change its verdict. The kit's maintainers end the trial after five real
    reviews or on 2027-02-28, and promote, narrow or retire each check by how often it found a real
    gap.
  - spec-driven-dev's requirements guide adds a sweep of further branches after the adversarial five
    (duplicates and replays, dependencies that are not AI models, forbidden states and timers, what
    each consumer observes), a boundary rule that states each limit and the outcome at it and just
    past it, a rule against words two readers read differently, and a Sources section in which an
    agreement made in a call is a cited source. A new optional scenario probe tests the requirements
    before plan-critic's first run by trying to write a few acceptance scenarios from them alone, and
    records each place it would have to guess.
- **Why:** A real review of a consumer project's Medium spec judged 4 of the 8 findings from the new
  checks real gaps, 3 of them reachable through no existing check; the causes of three of the other
  four were narrowed before release. As plain Minor findings, all 8 would have been edited into the
  spec without being shown, which is why the new checks report instead. The probe's run on the same
  spec found 15 gaps, and the 3 checked against the spec were real.
- **Files:** `plugins/core/skills/plan-critic/` (SKILL.md and three references),
  `plugins/core/skills/spec-driven-dev/references/` (`requirements-guide.md`, `spec-folder.md`, and
  `scenario-probe.md`, new), `plugins/core/skills/test-planner/references/written-cases.md`.
- **Affected workflows:** the spec-driven pipeline at every plan-critic review and at the
  requirements gate, and test-planner's ticket entry, whose checklist plan-critic now reviews. It
  arrives with the plugin update.

### SKILL-MODIFIED: test-planner designs verification for a single ticket, and a project can keep its critical journeys and review rules

- **What:**
  - `test-planner` takes one ticket, bug report or list of acceptance criteria, of any size, beside
    its spec-driven entry. It reads the ticket, asks three questions in one message (agreements made
    outside the ticket, the time available, the environment with its data and access), classifies
    the change in one block, and proposes the lightest of four artifacts its change type and risk
    allow: a fix verification, a checklist, a checklist with a technique table, or full written
    cases. A step of your critical journeys that the change touches sets a floor the time budget
    cannot lower. It waits for you to confirm the level before generating, writes the file and
    copy-ready text, and posts nothing to your ticket tracker or test management system.
  - New references hold the levels and a standard for written test cases. The techniques reference
    gains focus by change type, affected-area questions, commonly missed conditions, error guessing
    from a named defect history, discriminating data and exploratory charters. Two more ways a case
    can pass without proving anything are checked on both entries: an expected value read from the
    store the case checks, and a case that stops before its outcome.
  - A new `checklist.md` template serves the lighter levels. `test-cases.md` and `test-plan.md` gain
    a read status for each source, a row for an agreement made outside the ticket, an Accepted by
    column on non-coverage, and a gap row for what does not fit the time budget.
  - The scaffold seeds two registers your project fills in: `.ai/critical-journeys.md` (the steps
    of your critical journeys, each with the case that covers it, which `test-planner` reads) and
    `.ai/review-rules.md` (your review rules, each with its reason and an example). They are yours:
    `--force` never overwrites them, and only `--reseed` resets them.
- **Why:** `test-planner` served Medium and Large specs only. A ticket going to testing had no
  artifact light enough to use on every task, there was no standard for written test cases, and a
  project had nowhere to record which journeys matter most or which review rules it applies.
- **Files:** `plugins/core/skills/test-planner/` (SKILL.md and four references, two of them new),
  `plugins/core/src/lemmi_ai_kit/assets/ai/templates/` (`checklist.md` new, `test-cases.md`,
  `test-plan.md`) and this repository's own copies of the two, the two register seeds in
  `plugins/core/src/lemmi_ai_kit/assets/ai/`, `plugins/core/src/lemmi_ai_kit/scaffold.py` with
  `tests/test_scaffold.py`, `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `CLAUDE.md`,
  `docs/adoption-guide.md` and `docs/working-on-the-kit.md`.
- **Affected workflows:** `test-planner` on both entries; the spec-driven pipeline through the
  templates; `kit-setup`. In a project set up before this, the skill arrives with the plugin update,
  the templates with `scaffold --force`, and the registers with any scaffold run, because a missing
  seed file is written.

### CONV-MODIFIED: One folder holds everything a spec produces, and a spec can name its ticket

- **What:**
  - `spec-driven-dev` gains `references/spec-folder.md`, the layout of `.specs/<slug>/`. The spec
    documents stay at its top level. A diagram or table goes inside the document it explains, as a
    Mermaid block or a Markdown table, and in `diagrams/` or `tables/` when it has to be a file of
    its own. Reviews, research and evidence, worker briefs and scratch work that can be made again
    go in `reviews/`, `research/`, `briefs/` and `scratch/`; a checkpoint, a question log and a copy
    frozen at approval stay at the top level; the record of a task's red and green test runs goes in
    `tasks.md` under that task. Raw data the work pulled, such as a production export or anything
    holding personal data, stays out of the folder, in the gitignored `.ai/tmp/`, because the folder
    is committed with the code unless the project keeps `.specs/` untracked. The task document,
    hand-off notes and learnings stay where they are, and spec folders written before this are not
    reorganised. A project that runs initiative-cleanup's `kinds` gate declares in its
    `cleanup-kinds.txt` the files that gate cannot classify by name or extension, such as the
    Markdown files in the new subfolders, with each rule pinned to an extension, and for an
    initiative runs that gate on each spec folder as well, with the initiative's manifest.
  - The requirements template opens with an optional `**Ticket:**` line for the tracker key or link,
    which a Medium task's `spec.md` takes too; the other documents do not repeat it. The ticket stays
    out of the folder name, and the AGENTS.md slug rule now says where it goes instead.
    `test-planner`'s id harvest and `plan-critic`'s citation check leave the line out, so a key such
    as `AC-12` is not read as an acceptance-criterion id.
  - The AGENTS.md sentence that sends spec documents to `.specs/{task-name}/` names their diagrams,
    tables, reviews and scratch files and points to the layout.
- **Why:** Every file of a spec, diagrams, tables and test documents included, belongs in one
  folder, and a spec needs a place for its ticket number. The kit already wrote the documents to
  one folder, but it had no rule for diagrams or tables and nothing that kept supporting files
  apart: in a consumer project, 18 of 42 spec folders held
  a script, a data file or a saved review at their top level, 83 files in all (measured
  2026-11-30).
- **Files:** `plugins/core/skills/spec-driven-dev/references/spec-folder.md` (new),
  `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/test-planner/SKILL.md`,
  `plugins/core/skills/plan-critic/SKILL.md`,
  `plugins/core/src/lemmi_ai_kit/assets/ai/templates/requirements.md`,
  `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, this repository's own copies of both
  (`.ai/templates/requirements.md`, `AGENTS.md`), and `docs/upstream-sync.toml`.
- **Affected workflows:** spec-driven-dev on both paths, test-planner's harvest, plan-critic's
  citation check, and every spec written from the requirements template. In a project set up before this, the layout arrives with the plugin
  update; the template arrives with `scaffold --force`, which overwrites every kit-managed file
  under `.ai/` that differs from the kit's, so copy the line by hand into a template you have
  edited; the two AGENTS.md sentences arrive only by hand.

## 2026-11-29

### INFRA-MODIFIED: The checks stop without a project, a forced setup keeps your hand-off template

- **What:** The maintainer's rulings on the open items of the 2026-11-28 release, in the same release.
  - `lint` and `audit-skills` stop with exit 2 when they run with no `--project` and no `.ai/` or
    `.git` sits in the working directory or above it, instead of checking that folder. A `.git`
    file, as in a linked worktree or a submodule, counts; a `.ai/` anywhere above still wins over a
    nearer `.git`, and a marker above that is not your project is still checked, so pass
    `--project` when you run them by hand from outside the project.
  - `scaffold --force` keeps a `.ai/templates/handoff.md` that differs from the kit's copy (edited,
    or an older kit version) and writes the kit's copy beside it as `handoff.md.kit-new` for you
    to compare; `--reseed` still overwrites it.
  - `review_core.py --plan` reports a plan whose tracked files show no change as not checked
    (exit 2) instead of a clean run.
  - `lint handoffs` prints a note, never an error, for a line that states a count and holds no
    backtick span; the `Lessons:` line and the Orchestrator summary are exempt.
  - The AGENTS.md template says what `kit-setup refresh` rewrites: only its marked blocks, so a
    newer kit rule reaches an existing `AGENTS.md` only when you copy it in from the template.
  - The kit's own tests check its markdown: skill reference files named by their skill, table rows
    as wide as their header, and link fragments that land on a heading.
- **Why:** Each was an open item of the 2026-11-28 consolidation: a run from the plugin's own folder
  passed having checked nothing; a forced setup overwrote a hand-off template the kit now tells
  projects to own; a wrong plan read as a clean review; the two count rules failed as prose in 6 of
  8 deep-dived sessions; the template promised an update the kit does not make; and removing the
  sentence-pin tests had left reference, table and anchor mistakes unguarded.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`,
  `plugins/core/src/lemmi_ai_kit/scaffold.py`, the AGENTS.md template,
  `plugins/core/skills/post-task-review/scripts/review_core.py`, `README.md`,
  `docs/adoption-guide.md`, `docs/faq.md`, `tests/test_markdown_structure.py`. Core, Orchestration,
  Python and Skill Authoring are restamped together.
- **Affected workflows:** the checks run without `--project`, `kit-setup` with a forced re-scaffold,
  post-task-review's mechanical checks with a plan, and every hand-off lint.

## 2026-11-28

### CONSOLIDATION: A consumer project's first kit report lands in the kit

- **What:** Every finding of the report has an outcome; these are the ones an adopter sees.
  - Delegation (Orchestration): a worker that may write creates its checkpoint within its first
    three tool calls and adds to it after each finished item and at least every 15 calls (starting
    values); it returns through the host's hand-back tool where there is one; a native sub-agent
    stopped by a limit or by its orchestrator is resumed in place with `SendMessage`; and the text
    briefs paste now says to write the hand-off from your project's own `.ai/templates/handoff.md`
    instead of hard-coding contract v3.
  - Planning (Core): `plan-critic` loads for every plan, not only inside spec-driven-dev, and takes
    a revert or an on/off setting as a sufficient rollback answer.
  - Printed commands (Core and Orchestration): every printed script call is
    `uv run --no-project python -B "<script path>"`, and no printed block opens with a `NAME=value`
    assignment.
  - The session extractor writes schema 6 (Core): sub-agent hook denials and skill loads are
    counted, and a helper digest shows what the helper handed back, up to 600 characters. The
    kit gate's cd refusal behind the harness's hook-error prefix moves from `runtime-exit` to
    `environment`, so say so when you compare with a window built by v5.
  - `review_core.py --plan` (Core) reviews only the plan's paths in a shared checkout and counts
    the rest, and reads a plan saved with a byte-order mark or naming a directory without its slash.
  - session-retrospective (Core) sizes a wave wider than its default fan-out from a pilot agent's
    share of the usage window, can write a kit-facing report, and documents a durability override
    for a project that commits no ledger entry.
  - Releases: `publish-check` blocks a pack whose payload changed under an unchanged version, so
    `claude plugin update` sees new content as a new version; it needs full git history.
- **Why:** A consumer project's retrospective (2026-10-28 to 2026-11-27, 173 sessions) measured
  these costs in its own work: 63 workers cut by usage limits, 16 of them with no checkpoint file;
  about 1,000 foreign paths in every shared-checkout review; 25 of 27 briefs carrying an override
  sentence; a verification wave that returned 0 verdicts from about 10.2M tokens; and plugin caches
  refreshed by hand because content shipped under an unchanged version.
- **Files:** the skills named above; `plugins/core/src/lemmi_ai_kit/publish.py` and `cli.py`;
  `.github/workflows/ci.yaml`; `docs/working-on-the-kit.md`; `CONTRIBUTING.md`. Core, Orchestration,
  Python and Skill Authoring are restamped together.
- **Affected workflows:** delegated work and orchestration, every plan through plan-critic,
  session-retrospective and its extractor, post-task-review in a shared checkout, and every kit
  release.

## 2026-11-10

### SKILL-MODIFIED: Learning is extracted per task, from every session and sub-agent of it

- **What:** A hand-off can now name its task and the sessions that worked on it. Contract v3 adds
  six header lines that `lint handoffs` checks (Task, Sessions, Written, Lessons, Delegation and
  Safe to close), and the seeded hand-off template and the delegate stub carry them; v2 and
  unlabelled notes are judged as before. The session extractor gains a task mode (`--session` given
  twice or more, or `--sessions-from <hand-off>`): it measures exactly the sessions a hand-off lists
  and every sub-agent they started, never a parallel session of another task, and reports an id it
  cannot measure instead of skipping it. It also files the harness's own refusals (a long sleep, a
  usage-limit stop, the kit's `cd` gate) under a new `environment` category and counts the slash
  commands the harness injects apart from the operator's. `task-learnings` measures the whole chain
  at a task's close; the drain-nudge hook can also say that no retrospective has run for 14 days;
  `post-task-review`'s report ends with a `Safe to close:` line; delegated workers are told that a
  long sleep is refused; and AGENTS.md states a task naming convention (one slug for a task's file,
  spec folder, hand-offs and learnings), which the lint checks on a hand-off's Task line and file
  name.
- **Why:** Learning was extracted once per session, from that session's main thread, while about
  88% of this repository's tool calls ran inside sub-agents. A lesson found only there (the harness
  refusing a long sleep) had no home anywhere, and a task carried across several sessions had no
  record of which sessions belonged to it.
- **Files:** the hand-off lint and templates, the delegate stub, the session extractor and its
  schema reference, the `task-learnings`, `post-task-review`, `session-retrospective`,
  `orchestrate`, `agent-delegate`, `parallel-session-safety` and `spec-driven-dev` skills, the
  drain-nudge hook and the core README, the seeded learnings buffer and the AGENTS.md template.
- **Affected workflows:** every hand-off and its lint, `task-learnings` at every close, the
  retrospective and delegated workers. To take it, update the plugins and start a new session. The
  hand-off template and AGENTS.md in your project are copies that `kit-setup` does not overwrite
  (it reports the template it skips, and `kit-setup refresh` rewrites only AGENTS.md's marked
  blocks), so copy the v3 lines and the naming rules in by hand.

## 2026-11-04

### INFRA-MODIFIED: Four more scaffold files, and what a re-run leaves alone

- **What:** The scaffold now also places `.ai/templates/handoff.md` (a template for a note to
  another session) and a self-ignoring `.gitignore` in each of `.ai/tmp/`, `.ai/handoffs/` and
  `.ai/retrospectives/`. That is 15 files in an empty project, up from 11. To take this release,
  update the plugins, start a new session and re-run `kit-setup`. On an existing project the
  scaffold's plain run writes the four new files, skips and reports the five managed files whose
  kit copy changed (`--force` overwrites them; `--dry-run` shows the plan) and leaves seeded files
  alone. A seeded `AGENTS.md` changes only inside `kit-setup`'s marked blocks, so the template's
  new wording reaches only projects seeded from now on: the review at every completion event (an
  older `AGENTS.md` still says major tasks), spec size bands by score, the checkpoint rule. Copy
  what you want by hand.
- **Why:** The skills already call these folders gitignored, and `orchestrate` already named a
  hand-off template, but the scaffold placed neither.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`,
  `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `docs/adoption-guide.md`
- **Affected workflows:** `kit-setup`, the scaffold

### INFRA-ADDED: Two command hooks that stay off until a project switches them on

- **What:** Core now registers three command hooks, up from one. `gate_shell_prefix` refuses a
  Bash or PowerShell call that moves the working directory to an absolute, home, variable or
  unreadable target, shadows `cd`, or starts with a `NAME=value` assignment.
  `nudge_learnings_drain` prints one line at session start when the learnings buffer is due for a
  drain (more than 25 entries, or any entries and a last drain 7 or more days ago). Both do
  nothing until the project holds `{"enabled": true}` in `.ai/shell-prefix-hook.json` and
  `.ai/drain-nudge-hook.json` respectively. The learnings-drain gate that shipped before has no
  switch; its shell check was rewritten and now covers PowerShell's write and delete commands. A
  registered hook starts `uv` and Python each time its event fires, switched on or not. Restart
  open sessions after updating. Whether the hooks work in Codex is not established.
- **Why:** A command prefix defeats the permission rules that match the bare command, and one `cd`
  re-bases every later call. The gate is off by default because a project that starts commands
  with an assignment or a `cd` would have them refused: read your project's instructions before
  switching it on.
- **Files:** `plugins/core/hooks/`, `plugins/core/README.md`
- **Affected workflows:** `task-learnings`, `learning-consolidator`, Bash and PowerShell calls

### SKILL-MODIFIED: Review and learnings run at every completion event; the probe stamp counts differently

- **What:** `post-task-review` and `task-learnings` now say to run at every completion event (a
  finished task of any size, a precondition stop, a gate report, a hand-off), not only after a
  major or coding task, so expect them at more closes. `test-conventions` and `vertical-slice` now
  say Python, so they should no longer be picked for other languages; `hypothesis-validator` names
  the steps that call it. `probe_checker.py` now reads a checker's output as the count when it is
  one bare integer (what `grep -c` prints) and counts lines otherwise (`--count-mode auto`;
  `lines` and `grep-c` force either). A correct `grep -c` checker used to read 1 whatever it
  found, so the probe failed it as blind and over-matching; the stamp it prints
  (`probe_checker: positive=N negative=M verdict=...`) now carries the real counts, so a stamp
  saved before this release does not match a new one. New: `--script` runs a checker with no
  shell.
- **Why:** The review was tied to a major task and the learnings step to a coding task, so a plan,
  an audit or a stop at a gate never got the learnings step. A correct one-number checker should
  not fail the probe.
- **Files:** the `SKILL.md` of the five skills,
  `plugins/core/skills/post-task-review/scripts/probe_checker.py`
- **Affected workflows:** `post-task-review`, `task-learnings`, `test-conventions`,
  `vertical-slice`, `hypothesis-validator`

### SKILL-MODIFIED: New rules and helper scripts for long and multi-session work

- **What:** Orchestration gains a checkpoint rule in the worker preamble (save a checkpoint at
  each milestone and at least hourly, and resume from it); `limit-recovery.md` (size a wave in
  tokens, name each sub-agent's `model`, recover from a usage limit); `operator-questions.md` (ask
  last, one question at a time); `landing-queue.md` with the read-only `landing_gate.py` (one
  writer per shared tree; a gate before each commit that never passes what it could not measure);
  `suite-verdicts.md` (a run whose child processes failed to start has no verdict);
  `runtime-hazards.md` (four hazards of a scripted run); and `operating-rules.md` (six rules for
  running an initiative), with additions to the charter, roadmap and execution-plan templates.
  Core gains `fix-rounds.md` (review a round of fixes with a fresh reader and a sweep past the
  diff) and a real-data trial in `spec-driven-dev` and `test-planner` (try a feature that reads
  files its authors did not write on real files before independent verification). Five more helper
  scripts are new: `review_core.py` (the review's mechanical checks), `pre_switch_backup.py` (a
  backup before a branch switch), `buffer_table.py` (the triage table), `context_meter.py` (a
  session's context size) and `launch_session.py` (starts a headless session).
- **Why:** Examples: a session stopped by a usage limit lost what it held in memory, and a suite
  verdict measured the machine, not the code. Numbers in these files are starting values,
  uncalibrated, unless marked observed.
- **Files:** `plugins/orchestration/skills/` (`orchestrate`, `agent-delegate`,
  `parallel-session-safety`, `initiative-planner`), `plugins/core/skills/` (`post-task-review`,
  `branch-switch`, `learning-consolidator`, `spec-driven-dev`, `test-planner`)
- **Affected workflows:** `orchestrate`, `agent-delegate`, `parallel-session-safety`,
  `initiative-planner`, `post-task-review`, `spec-driven-dev`, `test-planner`, `branch-switch`,
  `learning-consolidator`

---

## 2026-10-15

### SKILL-MODIFIED: Teach Testcontainers integration testing in the Python pack
- **What:** `test-conventions` now teaches one model: every behaviour test drives the real
  application against real dependencies in containers, fakes external systems only at
  sanctioned seams (provider leaf, mock-server base URL, emulator), is written first and proven
  red then green, declares an explicit profile, asserts observable outcomes, generates its
  identifiers, waits with bounded polling and leaves nothing running. It replaces the unit
  markers, timeout decorators, endpoint base classes and dependency-override mocking the skill
  taught before. New references: the harness contract, the model-independent vacuous-coverage
  traps, and the mock-suite traps kept only for projects still migrating a legacy suite.
- **Why:** the source project deleted its mock-based suite for Testcontainers integration tests
  and had to override this skill with its own. The project-agnostic part of that model now lives
  here; the source project's names appear only as labelled examples.
- **Files:** `plugins/python/skills/test-conventions/` (SKILL.md rewritten;
  `references/test-doubles-gotchas.md` split into `vacuous-coverage.md` and
  `legacy-mock-suite.md`; `harness-contract.md` added), the bundled `manifest.toml` summary,
  `docs/upstream-sync.toml`, `README.md`, `CLAUDE.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`,
  `.ai/learnings.md`.
- **Affected workflows:** every Python project with the Python pack enabled. **Behaviour change:**
  a project that still relies on unit tests or mocks now receives guidance against them, and
  should record its own testing model in `AGENTS.md`'s `### Project rules` until it migrates.

### CONV-MODIFIED: Remove legacy test defaults from Core, Orchestration and Python skills
- **What:** `test-planner` treats a pack's profiles as its levels and reads seams and deadlines
  instead of base classes and timeout decorators; `plan-critic`, the `post-task-review` checklist
  and `pr-review-concise` check for patched application code and fixed sleeps instead of missing
  timeout decorators and DI overrides; `python-conventions` no longer tells tests to override
  dependency factories; the seeded `AGENTS.md` Python rule and test-plan template name sanctioned
  seams. Python, Core and Orchestration manifests carry a new build suffix so installed copies
  update.
- **Why:** these defaults contradicted the rewritten testing conventions.
- **Files:** `plugins/core/skills/{test-planner,plan-critic,post-task-review,vertical-slice}/`,
  `plugins/orchestration/skills/pr-review-concise/SKILL.md`,
  `plugins/python/skills/python-conventions/`,
  `plugins/core/src/lemmi_ai_kit/assets/{templates/AGENTS.md,ai/templates/test-plan.md}`,
  the Python, Core and Orchestration `plugin.json` files, `docs/working-on-the-kit.md`.
- **Affected workflows:** spec-driven verification planning, plan review, post-task review, PR
  review, and `kit-setup` (a newly seeded `AGENTS.md` carries the new Python rule; an existing
  one gets it only when someone copies it in from the template, because `kit-setup refresh`
  rewrites only its marked blocks).

## 2026-09-14

### RELEASE: `1.0.0`
- **What:** Backfilled on 2026-12-16: the release tag `1.0.0`, published on GitHub as "1.0.0 Initial version" on 2026-09-14, the first
  release after the `v0.1.0-preview.1` preview: skills for day-to-day engineering work, from carrying out one task to leading an
  initiative. Its entries, from `git diff v0.1.0-preview.1 1.0.0 -- CHANGELOG.md`, are every entry of this date and the ones below it
  down to the preview: under 2026-09-14: "Share portable flow mapping through Core", "Describe the research workflows and flow-mapping
  port status", "Guide and measure agent-led installation", "Bundle FFF with Core", "Distribute workflow families as optional native
  plugins", "`metric-validity-check`", "Six reference files carried from the 2026-09-13 upstream consolidation",
  "`parallel-session-safety` and `scout-review`", "Smaller carries across ten skills", "The kit's own `CLAUDE.md` index matches the
  manifest again"; under 2026-09-13: "The kit's first hook surface, gating learnings drains", "The hex-redaction exemption is tested
  for the first time", "`probe_checker.py` gains `--expect-positive-exact`", "Brief-contract item 10, and the count that made item 9
  stale", "`kit-setup` no longer claims project copies shadow the plugin", "Hand-written step counts retired across skills and the
  scaffold template"; under 2026-08-31: "The hygiene contract extended to commit messages", "Content-safety gate over shipped prose
  and scripts", "CI hardened for a public repository that accepts contributions", "Private-project references rewritten out of history
  before publication".
- **Why:** the tag had no `RELEASE` entry, so a reader of this file could not find where the release begins.
- **Files:** none beyond this entry.
- **Affected workflows:** none now; the release reached adopters on 2026-09-14.

### SKILL-ADDED: Share portable flow mapping through Core
- **What:** Registered flow-mapping in Core with its schema, five reusable tools and synthetic self-certification project. Tool paths stay inside the plugin; consumer roots and code directories are explicit. Nested probes propagate the no-bytecode flag into every subprocess. Preserved authored projection columns and made missing corpus inputs fail visibly. Comment checking distinguishes docstrings from executable string expressions.
- **Why:** The formerly deferred workflow must work outside its source checkout without copied skills or validators. Independent consumer tests exercise installation paths, invalid inputs and the shared-tool contract.
- **Files:** `plugins/core/skills/flow-mapping/`, Core native manifests and README, the bundled `manifest.toml`, `docs/upstream-sync.toml`, `README.md`, `tests/test_flow_mapping.py`, `tests/test_upstream_sync.py`, `.ai/ai-changelog.md`, `.ai/learnings.md`, `.ai/improvement-hypotheses.md`, `CHANGELOG.md`.
- **Affected workflows:** Flow mapping, native Core installation, flow validation, projection generation, seam reconciliation and optional comment cleanup. This completes the deferred port described in the earlier entry.

### INFRA-MODIFIED: Describe the research workflows and flow-mapping port status

- **What:** README now explains custom parallel research, source planning and ownership,
  and the separate research-backed skill-authoring pipeline. Flow mapping is described
  with its current deferred-port status from the upstream synchronization record.
- **Why:** the workflow roles and outputs should be visible before a user chooses a pack.
- **Files:** `README.md`
- **Affected workflows:** `parallel-deep-research`, `research-source-planner`,
  `research-source-claim`, `skill-researcher`, `skill-creation-workflow`

### INFRA-MODIFIED: Guide and measure agent-led installation

- **What:** a paste-ready README prompt and new/existing-project guides, with four native
  agent trials recording wall-clock time, project preservation and content-review findings.
- **Why:** users should have one installation entry point and evidence of what it preserves.
- **Files:** `README.md`, `docs/research/2026-09-14-agent-installation.md`,
  `docs/research/2026-09-14-agent-installation-results.json`
- **Affected workflows:** native plugin installation, `kit-setup`

### INFRA-ADDED: Bundle FFF with Core

- **What:** the six official FFF v0.10.6 binaries for macOS, Linux and Windows on x64/ARM64,
  with upstream licensing and checksums. The shared MCP declaration launches the selected
  verified binary through uv, without a separate FFF installation or first-use FFF download.
- **Why:** users should receive file search with Core without per-machine FFF setup.
- **Files:** `plugins/core/vendor/fff/`, `plugins/core/.mcp.json`,
  `plugins/core/src/lemmi_ai_kit/fff.py`, both Core plugin manifests, `.gitattributes`,
  `tests/test_fff.py`, `plugins/core/README.md`
- **Affected workflows:** file search, native plugin installation

### INFRA-MODIFIED: Distribute workflow families as optional native plugins

- **What:** Research, Orchestration and Skill Authoring ship as separate optional packs;
  Core retains development and learning workflows, and Python remains optional. Moved
  skills use their owning namespace and report missing prerequisites. Authoring and
  Orchestration declare Core >=0.2.0 for Claude; Codex users install Core explicitly.
- **Why:** native plugin managers should own capability selection and updates, with one
  canonical skill source and project-owned conventions.
- **Files:** both marketplace catalogs, `plugins/`, the Core manifest/scaffold/audit helpers,
  template assets, `pyproject.toml`, `uv.lock`, current adoption/authoring/migration guides,
  and manifest/plugin/isolation/CLI/document-reference tests
- **Affected workflows:** native plugin installation, `kit-setup`, optional workflow handoffs

### SKILL-ADDED: `metric-validity-check`

- **What:** a new core skill asking whether a metric, score or judge actually tracks a
  user-visible outcome, tested BEFORE its number drives a decision. It joins the label to the
  artifact (a nearest-match join where there is no foreign key, with seven mandatory linkage
  diagnostics), runs a known-groups test over every metric in the suite, and returns one of
  four verdicts — SEPARATES / DOES NOT SEPARATE / UNDERPOWERED / SUSPECT — each stating what
  it licenses.
- **Why:** it was an `[[unported]]` row, declined 2026-08-31 because as written its boundary
  pointed at a skill the kit does not ship. The carried copy strips those pointers and cites
  its source audit as evidence the kit does not carry; the record row says so.
- **Files:** `plugins/core/skills/metric-validity-check/SKILL.md` and its `references/`,
  `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `docs/upstream-sync.toml`
- **Affected workflows:** `metric-validity-check`

### SKILL-MODIFIED: Six reference files carried from the 2026-09-13 upstream consolidation

- **What:** `python-conventions/references/comment-discipline.md` (the four things a comment
  may carry, the security-prose KEEP default, and the symbol-not-line citation rule);
  `orchestrate/references/dispatch-gates.md` (six measured dispatch-time failure shapes);
  `initiative-cleanup/references/settle-lessons.md` (six Step 1–3 lessons, including the
  tracked-but-uncommitted third state both durability checks call durable);
  `test-conventions/references/test-doubles-gotchas.md` (a `MagicMock()` logger makes negative
  `caplog` assertions vacuous; subclassing a test class re-runs its tests; a filter with no
  rejecting test is untested however many acceptance tests it has);
  `python-conventions/references/coding-patterns.md` (catching an optional database read's
  failure does not restore the caller's transaction — `InFailedSQLTransactionError`; use a
  `SAVEPOINT`, and inject a DATABASE error in the guard test, not a Python one); and
  `post-task-review/references/fixture-design.md`
  §8–§11 (the probe counts output LINES, so `grep -c` probes as over-matching while correct; a
  pattern the shell tool cannot parse exits 2 and reads as "no match").
- **Why:** each is a measured failure shape rather than advice, and each `SKILL.md` gains a
  pointer section so the reference is reachable from the skill that needs it.
- **Files:** the six `references/` files above, plus the `SKILL.md` of each owning skill
- **Affected workflows:** `python-conventions`, `orchestrate`, `initiative-cleanup`,
  `test-conventions`, `post-task-review`

### SKILL-MODIFIED: `parallel-session-safety` and `scout-review`

- **What:** `parallel-session-safety` gains that disjoint file sets are a guarantee about bytes
  and not meaning, that a start-of-session ownership snapshot is a one-shot test, that
  `git diff HEAD --stat` is blind to untracked files, and that landing a layer on a sibling
  branch removes its files from every peer's tree. `scout-review` gains an Adjudication section:
  two reviewers need adjudication rather than aggregation, a finding's premise is verified
  separately from its conclusion, the sweep is for the concept rather than the cited location,
  a gate's product is a `(hash, verdict)` pair, and prior findings are withheld from a
  re-review pair.
- **Why:** `parallel-session-safety` §6 and §9 recommended a `git worktree` that §11 already
  forbade — the skill contradicted itself, and both now agree.
- **Files:** `plugins/core/skills/parallel-session-safety/SKILL.md`,
  `plugins/core/skills/scout-review/SKILL.md`
- **Affected workflows:** `parallel-session-safety`, `scout-review`

### CONSOLIDATION: Smaller carries across ten skills

- **What:** `ai-changelog` (a misfiled entry hides its own defects), `plan-critic` (did every
  enumerated item become a claim; does a supporting figure survive re-derivation),
  `pr-review-concise` (criterion 4 bounds EXISTING instances only), `agent-delegate`
  (boilerplate rules travel, their measurements do not), `hypothesis-validator` (the designated
  caller is the one that failed — run the steps, do not improvise), `task-learnings` (a native
  sub-agent must skip Step 0), `learnings-format` (the bracketed heading is what enrols an entry
  in every check), `skill-reviewer` (a clean audit certifies the skills tree and nothing else),
  `initiative-planner` (a pre-settled consumer design destroys a usage probe), and
  `consolidation-actions` (the handoff lint's anchor check is an on-disk existence test).
- **Why:** each was a measured finding in the source project's 2026-09-13 consolidation,
  de-branded and carried rather than restated.
- **Files:** the `SKILL.md` or `references/` file of each skill named above
- **Affected workflows:** the ten skills named above

### INFRA-MODIFIED: The kit's own `CLAUDE.md` index matches the manifest again

- **What:** the index no longer says "8-step post-task review" — the count `4f550b5` set out to
  retire and missed in this one place — nor "archive rotation" for `hypothesis-validator`.
  `ai-improvement-tracker`'s ledger section is titled "Ledger growth" rather than "File Size
  Management", matching the body it already carried.
- **Why:** both lines now match the manifest summaries, and the ledger has no archive, so a
  section named for size management described a policy the skill does not have.
- **Files:** `CLAUDE.md`, `plugins/core/skills/ai-improvement-tracker/SKILL.md`
- **Affected workflows:** `post-task-review`, `hypothesis-validator`, `ai-improvement-tracker`

## 2026-09-13

### INFRA-ADDED: The kit's first hook surface, gating learnings drains

- **What:** `plugins/core/hooks/` arrives, with `gate_learnings_drain.py` as a `PreToolUse`
  guard that DENIES any Edit/Write/Bash call which would **remove** entries from
  `.ai/learnings.md` without a dated, non-trivial approved-plan record under
  `.ai/consolidation-gates/`. Appends are never blocked — intake must stay frictionless.
  Plugin hooks are auto-discovered from `hooks/hooks.json`, so this arrives with the pack
  rather than needing a per-project registration. Ships with `test_gate_learnings_drain.py`,
  17 cases, of which the ALLOW half is the important half: a guard that blocks unrelated
  work is worse than no guard.
- **Why:** `learning-consolidator` Phase 3 already said "STOP and wait for user approval";
  a drain removed 263 entries anyway, so the rule is a seam now instead of prose. Its limits
  are written into its own docstring rather than omitted: the gate record is forgeable by the
  model (it converts an invisible omission into a dated, auditable claim — an improvement,
  not enforcement), the Bash arm is a speed bump a rephrasing walks past, and hook config
  snapshots at session start.
- **Files:** `plugins/core/hooks/gate_learnings_drain.py`, `plugins/core/hooks/hooks.json`,
  `plugins/core/hooks/test_gate_learnings_drain.py`
- **Affected workflows:** `learning-consolidator`, `task-learnings`

### SKILL-MODIFIED: The hex-redaction exemption is tested for the first time

- **What:** Three tests for the exactly-40/exactly-64 hex exemption in
  `session-retrospective/scripts/extract_sessions.py`, which **shipped untested**. Positive:
  git SHA-1 and sha256 citation anchors survive redaction. Negative: 32/39/41/63/65/80-char
  hex is still redacted — verified by mutation, where neutering the rule fails exactly that
  test. Third: labelled secrets (`KEY=`/`TOKEN=`/`Bearer`) are masked even at the exempt
  lengths.
- **Why:** the exemption could have been widened into a leak with nothing failing. The
  negative test is what makes that impossible, and the labelled-secret test is what makes
  the exemption safe at all; the residual risk is a bare, unlabelled, exactly-40/64 secret.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`,
  `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`
- **Affected workflows:** `session-retrospective`

### SKILL-MODIFIED: `probe_checker.py` gains `--expect-positive-exact`

- **What:** an exact-count assertion for probe fixtures.
- **Why:** its absence made exact-count probes unusable against the kit's own copy — a
  checker that must match a KNOWN number of findings could only assert "at least N", which
  cannot catch over-matching.
- **Files:** `plugins/core/skills/post-task-review/scripts/probe_checker.py`
- **Affected workflows:** `post-task-review`

### SKILL-MODIFIED: Brief-contract item 10, and the count that made item 9 stale

- **What:** `orchestrate` gains brief-contract item 10 — any rule a close-time lint enforces
  by EXACT MATCH goes into the brief verbatim, never by pointing at the template that carries
  it. `agent-delegate` correspondingly no longer says "all **9** items apply here".
- **Why:** template comments are read once and thereafter written from habit, and character
  substitution (`→` for `->`) is invisible until the lint runs at the end of the session. The
  count is gone rather than corrected, because adding item 10 is exactly what made "9" stale.
- **Files:** `plugins/core/skills/orchestrate/SKILL.md`,
  `plugins/core/skills/orchestrate/references/brief-template.md`,
  `plugins/core/skills/agent-delegate/SKILL.md`,
  `plugins/core/skills/agent-delegate/assets/worker-preamble.md`
- **Affected workflows:** `orchestrate`, `agent-delegate`

### SKILL-MODIFIED: `kit-setup` no longer claims project copies shadow the plugin

- **What:** the "shadow the plugin's versions" wording is gone — **they do not**. Per the
  Claude Code documentation, a plugin skill and a same-named project skill **both load**,
  because plugin skills are namespaced `/plugin-name:skill-name`.
- **Why:** the practical consequence is the opposite of shadowing and worth stating: the
  adopter gets two skills per name, the stale project copy keeps the bare `/name`, and
  installing the plugin does not on its own retire anything.
- **Files:** `plugins/core/skills/kit-setup/SKILL.md`
- **Affected workflows:** `kit-setup`

### CONSOLIDATION: Hand-written step counts retired across skills and the scaffold template

- **What:** every stale "8-step post-task-review" claim removed — the skill runs Step 0
  through Step 9. It was wrong in five places, including `assets/templates/AGENTS.md`, which
  **seeds the claim into every project the kit scaffolds**.
  `post-task-review/references/review-checklist.md` was not merely mislabelled but
  **incomplete**: it enumerated Steps 1–8, omitting Step 0 (blast radius) and Step 9 (the
  mandatory close self-challenge), so anyone working from the checklist skipped both.
  `vertical-slice`'s description no longer says "in this project", which means nothing to an
  adopter.
- **Why:** replaced with count-free wording rather than a corrected number, because a
  hard-coded step count in a satellite document is precisely what went stale. A tree-wide
  sweep found six other uses of "in this project"; all read as "the project you are working
  in" and were deliberately left.
- **Files:** `plugins/core/skills/post-task-review/SKILL.md` and its `references/`,
  `plugins/core/skills/spec-driven-dev/SKILL.md` and its `references/`,
  `plugins/core/skills/vertical-slice/SKILL.md`,
  `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`,
  `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`
- **Affected workflows:** `post-task-review`, `spec-driven-dev`, `vertical-slice`

---

## 2026-08-31

### INFRA-ADDED: The hygiene contract extended to commit messages

- **What:** `tests/test_commit_message_hygiene.py` — a publication surface no scan had ever
  covered. Confidentiality patterns are checked; portability patterns are not, and the split
  is asserted exhaustive and disjoint.
- **Why:** so a new pattern cannot land in the unscanned half without a test failing.
- **Files:** `tests/test_commit_message_hygiene.py`
- **Affected workflows:** contribution review, CI

### INFRA-ADDED: Content-safety gate over shipped prose and scripts

- **What:** `tests/test_content_safety.py` — rejects instruction-injection shapes, invisible
  and bidirectional characters, network imports and data-to-code calls in shipped scripts,
  and pins the single legitimate `shell=True` site. Asserts the package declares no runtime
  dependencies.
- **Why:** the payload is instructions an agent acts on in someone else's repository, so the
  shapes that are never legitimate should fail by construction rather than by review.
- **Files:** `tests/test_content_safety.py`
- **Affected workflows:** contribution review, CI

### INFRA-MODIFIED: CI hardened for a public repository that accepts contributions

- **What:** `publish-check` and the skill audit now run in CI, and Dependabot watches the
  actions and the dev toolchain. CI runs with least-privilege `permissions`, actions pinned
  to commit SHAs rather than mutable tags, and `PYTHONDONTWRITEBYTECODE` set job-wide. The
  pull-request template asks reviewers to read added instruction prose in full, rather than
  checking it against a pattern list alone. Maintainer, security and conduct contact is a
  named maintainer.
- **Why:** the four checks cannot see what the skill audit checks, mutable action tags are a
  supply-chain surface, and `publish-check` would otherwise block on bytecode CI itself
  wrote. The previous shared contact alias had never been verified to receive mail.
- **Files:** `.github/workflows/ci.yaml`, `.github/dependabot.yml`,
  `.github/PULL_REQUEST_TEMPLATE.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `README.md`
- **Affected workflows:** CI, contribution review

### SECURITY: Private-project references rewritten out of history before publication

- **What:** commit messages that named and sized the private source project were rewritten
  out of history before the repository was made public.
- **Why:** `refs/pull/<N>/head` is permanent on GitHub, so a force-push could not have
  cleaned it. See [SECURITY.md](SECURITY.md) for how to report anything this missed.
- **Files:** repository history
- **Affected workflows:** none

---

## 2026-07-03

### RELEASE: `v0.1.0-preview.1` — first tagged preview

- **What:** two packs — `lemmi-ai-kit-core` and `lemmi-ai-kit-python` — for Claude Code and
  Codex, installed as a plugin rather than vendored.
- **Why:** a plugin install updates in place; a vendored copy goes stale in every repository
  that took one.
- **Files:** see the [README](README.md) for what ships and
  [docs/adoption-guide.md](docs/adoption-guide.md) for installing it.
- **Affected workflows:** all
