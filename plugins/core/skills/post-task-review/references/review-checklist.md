# Post-Task Review Checklist

Quick-reference checklist for the review process, Step 0 through Step 9. Use this to verify
completeness. **It is the whole pipeline or it is not a review** (the light stop of `effort-weights.md` § 3 is the one exception; a Small task owes the six checks of the first page of SKILL.md instead, and a tiny change owes no review).

## Step 0: Dependency & Blast Radius

- [ ] Ran BEFORE steps 1–6 (ideally before the change itself)
- [ ] Produced a LIST of affected callers/callees/tests — not an opinion
- [ ] Every item in that list either reviewed or explicitly excluded with a reason
- [ ] Every sweep for readers of a symbol, a claim or an old name counted untracked files (`git grep -n --untracked`, with `git ls-files --others --exclude-standard` for new files) and says which form ran next to its count
- [ ] When an output gained a line, an input a table, or a section or a cell a new form, the whole tree (docs, docstrings, test comments, example rows, output templates) was searched for ordinals and counts of it ("first", "both", "five") and for words of the old form ("diagram", "ASCII"): a sweep by the section's name left a report template asking for the removed drawing; a printed line is named by its label, never by its place
- [ ] The old wording of each removed, corrected or reworded text was searched for as [rule-text-review.md, Searching for the old wording](rule-text-review.md#searching-for-the-old-wording) says
- [ ] A corrected claim about behaviour, or one that a change of behaviour made false, was also searched before the fix, unchanged lines and the change log included, by its subject, the identifiers every statement of it must name (the config key, the switch file, the flag, the hook), the ruling lists the places found, the section around each hit was read (where the fix narrowed or widened a rule, every place that opens like the rule; where it deleted a qualifier, every sentence that carried it: each is now an unconditional claim), and one reader (`effort-weights.md` § 2 says who) got the finished pages whole, not the diff: two phrase sweeps, 76 lines classified, missed "`false`, or no file, and it does nothing" in the very file that was edited; one accepted finding named one file of two, and the second cost the rebuild of five branches
- [ ] A reader census ran twice, by the file's path and by the words files use for the thing (a skill that reads the buffer may call it the snapshot or the intake), every concept-only hit opened, both commands written beside the count
- [ ] When the change gives a path's presence or absence a meaning, every script and instruction that creates that path was listed before the patch review; when it stops a skill writing or checking a place, everything that still reads the place was listed, with a decision for each on whether a file nobody maintains still counts (a decision out of scope becomes an open question that names the readers). A rule held only while a service had no `.ai/` folder, and the start record every task writes created one, silently
- [ ] `review_core.py` was given with `--symbol` every changed constant or function its list does not name, and every changed name that a document, a configuration file or another non-code file may hold (the list reads code files only), and run with `--tests` globs that match only the project's test files, in every place it keeps them (the default reads every file under `tests/` as a test); the folders the project's git ignores (often `.specs/`, `tasks/` or `.ai/handoffs/`) were searched by hand with a control when its `not searched` line counts more than virtual environments, installed packages and caches, since the script's zero covers none of them
- [ ] When the change adds or rewords a rule, grants a permission, sets a number or adds a kind of user, the always-loaded rules, sibling skills and docs were searched for the nearest rule on its subject and for what it or one of its examples collides with, which never holds the replaced words: the rule that forbids the act (`never create a worktree`), another limit on the same act or in the same unit (`[0-9.]+ ?GB`: 3 and 10 GB gave opposite orders), sentences about everyone (`adopters`: each qualified, or true for both kinds); the new text carries the other rule's condition or links it, and says which wins; where two texts set one limit, one holds the number and the other points at it
- [ ] A closed list that stands in two places (states, kinds, allowed values) counts as one symbol, and each member was searched: a copy holds the old members and lacks the new one. A new required field has a neutral value for what is there already. A new prefix, a new series of ids or a new row shape was first searched in the whole folder, in case it is taken
- [ ] For a removed part, what it alone used is listed (a helper, a message, a setting, a fixture, a style): each goes along, or stays with a reason
- [ ] A changed file with twins for other environments (a deploy or compose file, a settings file) has the same change in each, in that file's own form, or a reason for the difference; a reason that already stands beside a difference settles it. A new setting stands in every place that fills an environment, the example file too

## Steps 1–6: Code Review

### Step 1: High-Level Conceptual Review
- [ ] One list of what was asked: each point of the person's own messages, and each part of an offer or of a table they said yes to. Each line gets one of six words: **met**; **met with something easier**, with what that lacks; **not met**; **added unasked**; **superseded**, by their own later word; **the person's own**, a step that only they can take. What their answer changed in an agreed table stands apart from what the session chose to change
- [ ] Where a list of screens was approved, each row that shipped otherwise without the person's agreement is a finding
- [ ] What was left out on purpose, and each rule that was bent, stands in the report with the reason, or the word "none"
- [ ] Solution aligns with original requirements
- [ ] Architecture is appropriate for the problem
- [ ] No obvious design flaws or anti-patterns
- [ ] Integrates well with existing system components
- [ ] No missing pieces that prevent end-to-end functionality
- [ ] The tests that already exist for the touched area and for two neighbouring areas are listed before the change's own tests are judged (the script's test-changes section prints how many test paths changed and how many the repository holds)

### Step 2: Detailed File-by-File Review
- [ ] Every function reviewed for correctness
- [ ] Input validation and error handling verified
- [ ] Return types and edge cases checked
- [ ] No potential null/None reference issues
- [ ] Proper resource cleanup (connections, files, sessions)
- [ ] No potential memory leaks or performance issues
- [ ] Async/await usage correct (no missing awaits)
- [ ] Every removed or changed assertion in an edited test or shared test helper (the script's test-changes section lists them) has what covers it now and a broken version that passes the old test and fails the new one, or the word "none"; a "none" is a finding (see `claim-boundaries.md`, the paragraph on a mutant that survives)
- [ ] Default values that the change pins were tried together, where one check joins them, and an effect is put down to a setting only after its value was read from the running process
- [ ] A changed deploy file was tried once before the merge, outside production, on the person's word and with the old form beside it as the control; not tried stands in the report
- [ ] For each package, MCP server and tool of a CI step that the change adds, the report says who publishes it, since when, where its maker names it, and the exact version ([code-from-outside.md](code-from-outside.md)). Where it does not, nobody looked before the install: look now, and little history that nobody agreed to is a finding. For a package raised to a new major release, and for any raised one that runs something at its install, the report says what changed between the two releases, read without installing either: a new install script, a new outside address, code that unpacks and runs itself, another publisher, or none of them. Nobody compared them: it says that
- [ ] Each check that the change skips, silences, narrows or loosens stands in the report at its own line: a test, a lint, type or build rule, a limit, an exception for a path. Beside it: the reason, who agreed, and what now covers what it guarded. With nothing in its place it is a finding, and so is an exemption for a whole file. The script's test-changes section prints the tests that are gone or renamed, the added marks that switch a test off and the added comments that silence a check; limits, settings and exceptions are read in the diff
- [ ] A stored expected result that was written anew (a snapshot, a golden file) was opened, called meant, and is named in the report
- [ ] The test files that changed match the plan's list of test files that may change: each changed test path the plan does not list, and each listed one left alone, is explained

### Step 3: Convention Compliance
- [ ] The project's own conventions were read before the change was judged: its rules file with the pages it names, the rules of the changed folders, its own skills, and the skill on coding conventions for the language of the change, where a language pack is installed. The report names what was read
- [ ] Each finding names the written rule that the change breaks and where it stands. Where nothing is written, the measure is how the code around the change does the same thing, shown by a search and its count. What another language, framework or project does is no finding
- [ ] The change was held against those conventions on each of these points (a sample: a list of the project's own replaces it, or extends it where that list says so): how a file declares what it uses; where a new file goes and what it is called; which layer may call which; how an error reaches the caller; what a log line holds; how an outside service is called
- [ ] A new file that is no code stands where a project rule puts it; with no such rule the person was asked
- [ ] Tests replace only what the project's testing rules let a test replace, and wait for a condition up to a limit, never for a fixed time; with no testing rule written, the tests beside the changed ones are the measure
- [ ] A fault whose severity the project has set carries that severity; where that is lower than the kit's Blocker or Major, the report shows both
- [ ] A hook that the change adds to the project: its command finds the script through the project folder that the host fills in, never by a relative path; it stands in the tracked settings file in the same commit, with a test; each way out that its refusal names was run once; and the project's own instructions were searched for the shape that it refuses, since a rule that asks for what a hook refuses stops every session

### Step 4: Self-Challenge
- [ ] "What could go wrong here?"
- [ ] "What if input is empty/null/malformed?"
- [ ] "Is there a race condition possible?"
- [ ] "What if the external service is unavailable?"
- [ ] "Did I handle all error cases?"
- [ ] "Is this the simplest solution that works?"
- [ ] Each question below was asked where the change holds what stands before the colon, and skipped where it does not:
  - A guard that reads a stored value standing for another fact: who sets it, and which states leave it standing?
  - A value computed later than before, or a decision put off: what did the old moment guarantee?
  - A replaced assertion: does a broken version that failed the old test fail the new one too?
  - A changed endpoint: which guard do the router, the class and the method give together?
  - A new kind of row, or a new status: what does each reader that is there already do with it, also outside the diff?
  - A changed limit, timeout, retry count or status: was its old value searched for?
  - A changed rule, comment or message: do the lines beside it still hold, and do log fields still name what is in them?
  - A new comment: is it one or two lines, and only on what the code cannot show?
  - A new client error: which status is really served, what does the user read, and does it stand where the answers are documented?
  - Branches that run side by side: has each its own database session?

### Step 5: Fixes
- [ ] Every identified issue ended or named as open, on the change's list ([open-faults.md](open-faults.md)). A written-down fault ends in one of three ways: **fixed** in the commit that will be merged; **no fault**, by a proof that it is none or cannot be reached; or **left** by the person's own word on that one fault
- [ ] Each fix has clear reasoning documented
- [ ] Work put off until something happens names who will bring that about, else it is recorded as dropped. A fault of older code that was met on the way stands where [open-faults.md](open-faults.md), section 2, puts it

### Step 6: Linting
- [ ] `read_lints` run on ALL modified files
- [ ] Each command of AGENTS.md § Commands run once, after the last fix, on the tree the review reads (none on a close with no change, as full-review.md's Step 6 defines it; inside a batch, the batch's two gate runs cited instead: `effort-weights.md` § 1), or listed as not run with the reason; each run recorded as [recording-checks.md](recording-checks.md) says. Decided in this order:
  - Is it marked as a check? The section's words must say that it is one, or which kind (a linter, a type check, a format check, a test suite, a CI gate): a heading or a sentence above it, a label (`Test command:`, `Lint:`) or a comment (`# type check`). The command alone, even `uv run ruff check .`, marks nothing, and neither does the kit's example that still stands under its `TODO(project)` line. Not marked: not run. The lines `Checks:` of the close see only a comment (lint, type check, format check, tests, test suite or CI gate; one above the command counts until the next comment or empty line) and a label with its command: a check that a heading or a sentence marks stands there as not marked, or is missing
  - What does it do? When it only names a script or a target (`npm run lint`, `make check`), read what that runs, down to the tools. For a test suite, search the tests and their set-up for containers, compose files and outside addresses
  - Does it write to the tree (a formatter outside its check mode, a `--fix`; a cache or a report that git ignores does not count)? Does it start containers or reach a network or a paid service, without the section's word that this is safe unattended? Can you still not tell what it does? One yes: not run. The environment sync a tool makes itself (`uv run`) counts neither as writing nor as reaching a network
  - Every other one: run, a test suite as far as the change reaches
- [ ] Of the tests the affected area ran, taken from the real diff and through every file between; the whole suite only where [tests-by-area.md](tests-by-area.md) asks for it. The report says what ran here and which check runs the rest, and nowhere "all tests pass" for a part
- [ ] "No new warnings" in a compiled project: the warnings of a full build of the change against those of a full build of the base, because a build that compiles nothing says 0 as well; matched by file, code and message, with how often each stands ([reading-gate-output.md](reading-gate-output.md), section 9)
- [ ] All remaining issues resolved; a gate that stays red is reported as red, with what fails, never left out

## Step 7: Documentation Impact

- [ ] All modified files listed
- [ ] When the work implements a spec: each row of the spec's Documentation Impact table is ticked in its Done column or reported as a finding, before the doc impact matrix is consulted; an unticked row is never skipped, because its update was approved with the spec (`references/human-docs.md` in the `post-task-review` skill, "When: the five moments")
- [ ] Doc impact matrix consulted for each modified path
- [ ] Each potentially affected doc read and evaluated
- [ ] Stale information corrected
- [ ] When the change alters what a command, a message or a page promises: the docs, help texts and messages searched for the old promise as [rule-text-review.md, Searching for the old wording](rule-text-review.md#searching-for-the-old-wording) says; each reworded page compared with its base word by word
- [ ] Each command or example the change adds or edits in a doc run as printed, in a setup like its reader's and not an empty project, with the question what it can lose, switch off or publish; one that cannot be run is marked not run
- [ ] A file added to a folder put that folder's README under review. A text copied from a neighbour was searched for the original's names, figures and platform. A table rearranged on a page that stays was compared with the committed version row by row
- [ ] A header that says "generated" is a claim: the generator was looked for before the file was trusted or edited. With none, the file now says so, and its list was compared with the tree
- [ ] Missing information added
- [ ] Broken references fixed
- [ ] New feature has README.md if applicable
- [ ] The task changed a service that a team map lists (a `## Team map` heading is among the loaded instructions): its row compared with the change, and each value that differs shown with the offer to update it, or named in the report as left until the merge ("When a service changes" in `references/workspace-mode.md` of the kit-setup skill). No write of the map runs by itself
- [ ] The task changed such a service and the team project has a task for the work: the pull request offered as a link in that task, with the words to say after the merge: "finish the <name> task"
- [ ] The task made commits: each looked through for keys, private files and lines that point to them before a push takes it along, with the commands of [Commits that are made already](../../commit-message/SKILL.md#commits-that-are-made-already), because a commit made on a plain word never opened that page. A hit is named to the person, a key's value never
- [ ] When the work closes a spec that has an overview: the overview's Changes after approval is complete, so every CH row has its Kind, its Agreed cell (`none needed` for a `detail`) and what was Updated, and the closing report lists the CH rows; a spec that was already under way has no overview and keeps its Deviations Log in `tasks.md` (`references/overview-and-changes.md` in the spec-driven-dev skill, "The close")
- [ ] Results reported (updated / no change needed)

### 7c-extra: checks 4 and 5

Checks 4 and 5 of the prompt cross-reference sweep (full-review.md, step 7c-extra, run when prompt files
or prompt text in code were modified, or prompt text was drafted). Checks 1 to 3 are in full-review.md and cover a feature removed or added.

4. When a rule is added or strengthened, re-read its own exceptions and every example that speaks its phrasing: sharpening a rule can turn a tolerated exception into a contradiction, and examples outweigh instructions. Then name the decision that the rule governs (what comes first, when to stop), search the whole prompt and its parts for every other rule on that decision, and have the prompt say which one wins: in August 2026 a new order of steps passed two readers while a rule 130 lines away put the same items in another order.
5. A pointer from one prompt part to another must contain the rule it names, not only resolve to a heading, and that rule must have the scope of the text the pointer replaces, exceptions included. `AGENTS.md` and skill text are prompt files, so before a rule's text in either becomes a pointer, compare the scope of the two texts word by word: a pointer to a narrower rule is a rule change, not a trim, and a byte budget never justifies one.

### 7c-extra: checks of a product's prompt

Checks 6 to 10 are for text that a product sends to a model; [prompt-review.md](prompt-review.md) says how to read it. One that cannot be run is named in the report with the reason.

6. A rule that has to stand in a second place: open that place and compare what it says, because a search for the words also finds a text that says the opposite. The descriptions of the answer's fields and of the tools, which ship with the code, are such places: the model reads them too.
7. Fill the template through the code that really builds it, with made-up values, and search the result for a name that was never filled and for a part that came in twice. This needs no call to a model. Run the same search on the prompt as it was before the change, to learn what it says of text that works.
8. A prompt made from a copy of another: hold every term of the subject and every sentence on the answer's form against the new use. A comparison of the two files shows nothing here, because the wrong word was right where it came from.
9. An example obeys the prompt it stands in: its banned words, the lengths stated beside it (count them), the order and the names of the fields, and the values that the parser accepts. One that shows what is wrong says so beside it, and breaks only the rule that it is there to show.
10. The line that tells the model which passages are data names every tag that stands around a user's text: list the tags of the template and compare. It says nothing about a tag that it leaves out.

## Step 8: Learnings Extraction

- [ ] Task reviewed for discoveries and surprises
- [ ] Review findings (steps 1–7) also considered as learnings
- [ ] Findings classified (project-level vs task-specific)
- [ ] Project-level findings written to the task's own file in `.ai/learnings/` (the path `learnings-file` prints)
- [ ] Rules updated if convention gaps found
- [ ] AI-infrastructure files modified: changelog entry appended to `.ai/ai-changelog.md`
- [ ] Changelog entry written: hypothesis evaluated, and appended to `.ai/improvement-hypotheses.md` if warranted (appends only; a Status or marker edit stays with the validator's run)
- [ ] A drafted changelog line marks each file it names as tracked, untracked or ignored (`git ls-files --error-unmatch <path>` exits 0 only for a tracked file, `git check-ignore -q <path>` exits 0 for an ignored one) and gives the tracked part of each count ("6 files, 4 tracked")
- [ ] Brief or the routine that runs the review names another writer for these entries or for rule changes: the learnings entry, the changelog entry, the hypothesis and the rule change drafted in the return, that writer named, each listed as not done, none appended or edited
- [ ] Results reported: each lesson on its own line, and each one left out with the reason

## Step 9: Close Self-Challenge (MANDATORY — runs LAST)

- [ ] Run AFTER steps 0–8, and NOT instead of step 4's self-challenge — different passes
- [ ] Asked: is it detailed enough? what was missed? what would a reviewer object to?
- [ ] Stated what the challenge CHANGED, including "nothing" — silence is not a result
- [ ] Ran BEFORE the handoff is written, never after
- [ ] What people should see (a screen, a message, a mail, a printed page) was looked at on the running app, with `lemmi-ai-kit-qa:change-walk` where that pack is installed, and the report says who looked (or "its author only"), how many places, at which commit, with which account (its role, never the login) and in which state of the browser, and where the record lies. A "no" is the person's to let pass; with nobody to ask, "nobody looked" is written down and is enough. "Nothing to see" rests on a search of the diff, not on a feeling
- [ ] A step that the release needs and no merge does (a setting set by hand, a script over stored data, a queue that has to run empty, the order of two services) stands in `.ai/release-steps.md` and is named in the report; one that this task did was taken out there. Where the project has no such file, the report alone names it
- [ ] What is still open was sorted into the person's and this session's own, and the session's own was done before the report. Only open points of this task: no leave to widen it (a fault ends by the change's list, [open-faults.md](open-faults.md))
- [ ] What the close would lose was saved, or named with its place: a file that lies only in a scratch folder, text taken out of a file that no commit holds, a lesson that stands only in private notes, knowledge moved from a file that git holds into one that it does not
- [ ] This session's own texts were searched for each step it left out, since one may say that the step ran. A file was opened before "recorded there" was written of it; a comment copied from a neighbour was read against the code below it; a generated page was built again and looked at under the path that the person opens, and the report names that path
- [ ] Each claim taken over from a helper or a reviewer says whether it was run again, and by which command
- [ ] When this session received a hand-off: right after this step, the task's last note was written (`<date>-<slug>--close.md`, or over the successor stub when this session holds one) and the received note's Status points at it: after a close with every step done, a received note still said `in-progress`, with a prompt that restarts finished steps
- [ ] The `close_state.py` line printed above the Step Inventory, or one sentence naming which mandated steps ran and which did not: in 24 sessions of one retrospective the line alone was read as "the review ran"
- [ ] `pushed` in the `close_state.py` line was taken only from a run in the checkout whose HEAD is the task's tip, with the branch named beside it, and the lesson count from where the lessons were written. In a clone of a local checkout `pushed` speaks of that checkout: `origin`'s address was read (masked, because an address can hold a token), and the server asked with `git ls-remote --heads <server URL> <branch>`
- [ ] A task that changed several repositories (a team project and its services) printed one line over all of them, each repository its own group: `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <slug> --repo "<absolute team project folder>" --paths <its task paths> [--base <commit before the work>] --repo "<absolute service folder>" --paths <its task paths> [--base <commit before the work>] --finished [--running "<what still runs>"] [--scratch "<your scratch folder>"]`, `--finished` at the task's own close only, never at a stop before it. Each `--paths` takes plain file or folder names, no patterns, relative to the `--repo` before it, and none stands before the first `--repo` (exit 2). The line names each repository by its folder name, or by its path from the working folder where two share a name; no fetch runs, so each push note reads `(cached, not fetched)`; a repository git cannot read is `state unknown` and makes the line `no`; the lesson count is the store of the working folder's kit project
- [ ] A `Reader:` line of the `--finished` close was acted on, also where a `Size:` line asked for this full review: the reader's verdict, or a person's waiver, stands in the report beside the line. Where that line says that the report names none of the changed files, the reader is asked what was read and writes it in; the session adds nothing to that file. Each file that a line `Not in --paths, changed since …` names was this task's, and then named and the command run again, or the report says whose it is; where the line ends with `and <n> more`, the command ran once more with `--base <commit before this task>` first
- [ ] The `Faults:` line of the `--finished` close was acted on: with `no list`, the list was drawn ([open-faults.md](open-faults.md)) and the command run again; each open row stands in the report, so does each row `no fault` with its proof, and so does the line `Read by:` with every commit that will be merged
- [ ] The `Checks:` lines of the `--finished` close were acted on ([recording-checks.md](recording-checks.md)): a check that failed, has no result or passed before a later change was run again, or stands in the report as it is; one with `no record` was run, or the report says why not; the last line of each passing one was read, because a tool that found nothing to read ends with 0 too
- [ ] When the task's status changed, its slug was searched in task files, docs, specs and hand-offs, ignored folders included: what this session may write is corrected, the owner of another session's note is told, a dated record stays as it is. Before a push is reported, each acceptance box has its word from Step 1
- [ ] Before a spec-driven task is called closed, a blind reader ticked the tasks' acceptance lines, file lists and the test-case table by name against the tip, and the spec's statuses were updated from it; after the lists the same reader read each commit that only its author had read
- [ ] A coordinator ran this review as the last step of its per-task loop, after the commit; a review deferred to a phase's end is named in the progress note with the events it covers
- [ ] A page the operator decides from got a claim check at the coordinator's close: for each claim a command that could show it false, one planted false claim, every number a peer sent recounted, and each count behind a recommendation made to cover everything the recommendation names. Eleven builds had passed their reviews while the page and its hand-off note held six errors, two of them Major
- [ ] Finished artifact read end to end: the document, plan or report as it now stands, after the last edit (not its diff, not a checker's verdict); yes or no, with what was read

## Common Mistakes Caught in Past Reviews

A sample from past reviews. A list of the project's own (its rules file, its review rules) replaces or extends it:

- A missing `await` on an asynchronous write: the data is lost and no error says so
- No error handling around a call to an outside service (an AI provider, cloud storage)
- A test that replaces the very code it is there to prove
