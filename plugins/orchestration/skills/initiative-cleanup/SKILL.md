---
name: initiative-cleanup
description: >
  End-of-initiative cleanup workflow: settle every roadmap row against git, write the forward plan
  the next session inherits, partition deletion targets into tracked vs untracked BEFORE removing
  anything, retire specs by status transition rather than deletion, and run a comment-reduction pass
  over the code the initiative added. Destructive steps are approval-gated. Use when the user says
  "clean up the initiative", "we're done with this epic", "retire these specs", or "tidy up the
  tasks and specs".
when_to_use: >
  "clean up the initiative", "we're done with this epic", "retire these specs and tasks", "tidy up
  after this work", "settle the roadmap", "clean up the comments we added".
metadata:
  type: workflow
---

# Initiative Cleanup — settle, preserve, retire, trim — [pack prerequisites](../../README.md)

## When this skill activates

- An initiative or epic has shipped (or been parked) and its scaffolding is still on disk
- The board carries rows that no longer describe reality
- Specs, task docs and temp artifacts have accumulated across sessions
- New code from the initiative is comment-heavy and the operator has asked for a trim

**Destructive by nature — so it is gated.** The plan is presented and approved *before* anything is
removed. It never touches another session's uncommitted work.

**Two files, one per purpose — do not conflate them.** `.specs/{initiative}/cleanup.md` = **phase
state**, so an interrupted or compacted run resumes from the right step. `cleanup-plan.md` = **the
plan presented at Step 6**, the file `coverage` is pointed at, and the artifact the operator approves.

## The gates are a script, not this document

**The prose in this file has already failed in production.** The 2026-08-09 run violated *"partition
per FILE, never per directory"* — stated **four times below** — caught only by a later self-review.
Same shape as a rule written in three places, where the first
session after out-violated the whole pre-rule window. A hook fixed that one; a script fixes this.

So the decisions that determine whether a file is deleted are **executable and exit non-zero**:

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" census     --root .specs                       # Step 3 — per-file partition + exhaustiveness
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" kinds      --root .specs/<initiative>          # Step 3b — per-file ARTIFACT KIND + completeness
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" evidence   --symbol <SymbolTheWorkIntroduced> --ref origin/dev  # Step 4a — CODE vs DOC-ONLY vs ABSENT, on the ref Step 1 verified; in a fork's clone, read `dev` as `branch-diff-review` step 1 does
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" extraction --target <scaffolding file>         # Step 4a-bis — is the reasoning elsewhere?
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" fundep     --target <path being moved>         # Step 4b-bis — does a PROGRAM read this?
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" refs       --target .specs/<name>              # Step 4b — inbound refs; never exclude the target's OWN dir
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" coverage   --root .specs --plan <plan.md>      # Step 6 — every folder of .specs dispositioned? By name only: it looks into none
```

All are read-only. **A non-zero exit is a stop, not a warning** — if `evidence` says DOC-ONLY,
the spec is not implemented, whatever its header claims. Each gate exists because it caught a real
error on 2026-08-09, in a run that had this whole document in context; per-gate evidence and
**Step 4a-ter** (no probe: does work still owed READ it?): [references/self-review-gate.md](references/self-review-gate.md). **Start each in the project root:** what keeps a file counts in every repository around it and around the target, up to the outermost, and the answer lists what it read and what it did not. What lets a file go (code, a settled record) counts only in the project.

**`coverage --root <one initiative>` must be run with `--per-file`.** Without it the gate counts
*directories* by name, says nothing of one that it cannot open, and measured 2026-08-19 a plan containing the single string
one initiative's spec directory dispositioned all 157 files inside it and exited 0.

## Step 0 — Establish what is actually true right now

Run first, every time. Three sessions share this checkout and things move under you.

```bash
git rev-parse --short HEAD && git log --oneline -3
git status --porcelain --untracked-files=no
git stash list
git diff HEAD --stat
```

**Re-verify every target named in the initiative's own docs against the tree before planning
anything.** A task doc is a claim, and claims age. The close records and hand-offs of the
initiative's earlier coordinators list the scratch paths and worktrees each left: those listed for
you join the scratch sweep, removed after Step 6 under [scratch-cleanup](../orchestrate/references/scratch-cleanup.md) section 7.

**Then run the census before dispositioning anything** — deriving the population from whatever the
initiative's own docs happen to mention is circular. It flags nothing for a git-ignored file in a
`node_modules` or `__pycache__` folder. `kinds` and `coverage --per-file` leave out those two, which they name, and `.git`; what lies in a `backups` or `.ai/tmp` folder below the initiative is counted, so give it a row in the plan. It names each repository below `.specs` and fails: look into those yourself before you delete.
It fails when `.specs` is itself a repository, worktree or submodule. Then run it, here and in Step 5.5a, as `(cd .specs && <command> census --root <initiative>)`, in brackets, so that every other command still runs in the project root:

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" census --root .specs
```

### Ask the operator two things now, not after the plan is written

Both are intent that is nowhere in the tree, and either one wrong invalidates the plan's
**structure**, not a row — a plan on the wrong branch base is re-derived, not edited.

1. **Where does the cleanup land relative to open PRs?** Before, after, or **with** them as the top
   of the stack? This decides the branch base. (2026-08-09: reasoned to "after" from conflict risk;
   the operator was merging 16 approved PRs as one cascade and wanted the cleanup inside it.)
2. **Which tiers are in scope?** Board/reference repair · spec retirement · artifact rescue ·
   scratch sweep. Very different blast radii; the operator may want only the first.

**If `gh` is unauthenticated, PR state is retrievable, not unknown** — say what would retrieve it
(`gh auth login`, `GH_TOKEN`) and ask. Never substitute `git merge-base --is-ancestor`: under
squash-merge it reports "not merged" for work that is in `dev`, and three consecutive passes in this
repo drew exactly that wrong conclusion.

> Live proof: a requirements brief named a service package as the comment-pass target at 45 %
> comment share. By cleanup time the package was **gone** — reverted, 14 files, 1,609 deletions. A
> cleanup that trusted the doc would have planned a pass over files that no longer exist.

## Step 1 — Settle the roadmap

Every board row reaches a **terminal state**. No row is left mid-sentence.

**The board is whatever file the initiative's spec names.** For sample-initiative that is
`tasks/BACKLOG-sample-initiative.md`; `tasks/BACKLOG.md` is the repo-wide index that points to it.
Resolve it before step 1 and name it in the plan — do not assume.

Whatever board it is, **it already owns its status vocabulary. Do not redefine it.** One initiative's board
uses `open · in progress · spec ready · on a branch · parked · delegated · deployed—verify · done`.
Add only the two retirement states this workflow needs:

- `superseded (→ <pointer>)` — a later decision replaced this one; the record stays. **This one is
  ADR practice.**
- `retired (→ <where the artifact went>)` — the work is closed and the artifact was relocated. **This
  one is a local coinage, not ADR** — ADR's nearest standard state is `deprecated`.

**Adding a state changes a vocabulary two boards share** — update both in the same edit, or record
the divergence.

**Do not "fix" the difference you will notice between them.** `tasks/BACKLOG.md` lists six states and
omits `deployed—verify` and `done`; that is a documented division of labour, not drift — it prunes
done items to a *Recently shipped* section and names the initiative board as the authoritative status
home ("don't duplicate statuses across the two"). Reconciling it would be exactly the redefinition
this step forbids.

Nygard's rule for decision records is the one to follow: *"If a decision is reversed, we will keep the
old one around, but mark it as superseded. (It's still relevant to know that it* was *the decision,
but is* no longer *the decision.)"* ADR practice does not say delete.

**Every settled row cites the command that settled it.**

Two board rows once read `UNCOMMITTED` after their work was committed, and the error survived until a
later review pass. Worse, three successive passes concluded "nothing is merged" from
`git merge-base --is-ancestor` when all twelve stack PRs had merged — under squash-merge the original
SHAs are not ancestors while the content *is* in `dev`.

```bash
git fetch --prune origin                              # REQUIRED FIRST — nothing else refreshes origin/*
git rev-parse --verify origin/dev                     # the ref must resolve, or the next line lies
git grep -l '<symbol the work introduced>' origin/dev  # "did it land?" — ask content, not ancestry; in a fork's clone, read `dev` as `branch-diff-review` step 1 does, and keep a ref made for it until Step 5.5a has run
```

**A status cell is a claim with a date.** Write the date next to it.

## Step 2 — Write the forward plan BEFORE deleting anything

This is what makes deletion safe. It goes in a file this step **writes and stages, then hands to the
operator to commit** — committing here would be an outward action before the workflow's only approval
gate, and a one-time "go ahead" does not generalize —
`.specs/{initiative}/forward-plan.md` — not in `.ai/handoffs/` (gitignored, single copy) and not in
`.ai/tmp/` (deleted mid-initiative once, taking both the raw exports and every derived artifact,
unrecoverable). **Writing under `.specs/` does not track it:** the directory is not ignored, but a new
file there is untracked until `git add`.

Contents:
- **Open decisions** — what was deliberately not decided, and what would decide it
- **Pending verifications, each with its date** — "deployed, verify after 2026-08-11"
- **Watch-list items** — things expected to break or drift
- **Revival triggers** for anything parked — the condition under which it comes back

Then check every path this plan cites is actually durable — **in that order, because the second
command alone proves the wrong property**:

```bash
git ls-files --error-unmatch <file>   # exit 0 = it is IN GIT. This is the durability test.
git check-ignore -q <file>; echo $?   # 0 = ignored ⇒ it can never be committed as-is
```

**Always pass a FILE, never a directory, and never a trailing slash.** Measured: for one gitignored
directory, `git check-ignore -q <dir>` → exit 1 ("durable") while `<dir>/` → exit 0 ("can never be
committed") — the same directory, opposite verdicts, decided by one character. Other pairs in the
same tree agreed, so this is not a general rule you can reason around: whether the trailing slash
flips the verdict depends on which ignore pattern matches. The file-level form is unambiguous.

`check-ignore` answers "could this ever be tracked?", not "is it tracked?". It returns "durable" for a
file that does not exist, and for an untracked single copy. Verified while writing this skill: its own
research brief passed `check-ignore` while asserting "this file is the DURABLE copy" — and
`ls-files --error-unmatch` reported it untracked. **That is F7 passing this step's own gate.**

## Step 3 — Partition before removing (the load-bearing step)

**Run this before touching anything. "Git history recovers it" is true only for the tracked half.**

**Partition per FILE, never per directory.** `git ls-files --error-unmatch` takes a *pathspec*:
handed a directory it exits 0 if **any** file under it is indexed. Verified here — a `.specs/`
subdirectory returned exit 0 ("tracked, recoverable") while a file inside it was untracked and
recoverable by nothing: the mixed set this step exists to catch, passing its own gate.

```bash
git ls-files -- <target>                              # 1. the tracked set
git ls-files --others --exclude-standard -- <target>  # 2. the untracked set
git ls-files --others --ignored --exclude-standard -- <target>  # 3. the IGNORED set
# all THREE lists must account for EVERY file on disk under <target> before anything is removed
```

**Three lists, not two — `--exclude-standard` alone hides the least recoverable population.** It
suppresses gitignored paths, so everything under a gitignored scratch root appears in *neither* of
the first two lists while sitting on disk: a partition built from those two reports complete coverage
over a set it cannot see, and that hidden set is exactly the one with **no history and no recovery
path** (§4c — corpora have been lost this way twice). **List inside the target's repository and read each
exit code:** an outer one ignoring it names only its folder, or exits 128 with no list for a target two or more levels inside, so its files read as unclaimed. Verify exhaustiveness, do not assume it:

```bash
diff <(find <target> -type f | sed 's|^\./||' | sort) \
     <({ git -c core.quotePath=false ls-files -- <target>; \
         git -c core.quotePath=false ls-files --others --exclude-standard -- <target>; \
         git -c core.quotePath=false ls-files --others --ignored --exclude-standard -- <target>; } | sort) 2>/dev/null
# any line only in the left column is a file no partition claimed — resolve it before removing anything
# (a name with a quote, or on macOS one that keeps its accents apart, shows here though git may hold it)
```

`tasks/` and `.specs/` are routinely half-untracked — docs are authored across sessions and land with
their own commits. `git rm` **refuses** on untracked paths, and a plain delete of one is permanent.

| Partition | Action | Recovery |
|---|---|---|
| Tracked | `git rm` | `git log --diff-filter=D --name-only --no-renames` |
| **Untracked** | **Preserve FIRST**, then remove | see below — the copy is not enough |

Copy to a dated backup directory (`<backup-root>/<date>-<initiative>/`), then remove, and say so in
the report. **But a copy is not preservation if it lands somewhere gitignored** — that is a single
local copy with no history, which one `rm` erases. Check the destination before trusting it
(`git check-ignore -q <backup-root>/.keep; echo $?`). So preserving means: copy there **and
`git add` it on the retirement branch** — and if the destination turns out to be ignored, choose a
tracked one rather than reaching for `-f`. Otherwise *state in the report* that the artifact now has
exactly one copy and no history. If it is worth keeping, it is worth committing. **Never let a
blanket "git can recover this" cover a mixed set** — state the partition explicitly in the plan.

**Before deleting any doc, apply the doc-retirement gate** (defined in `post-task-review` step 7 —
read it there; **do not invoke it**, it is a `workflow` skill and so is this): grep the doc for fenced
code blocks and "Reproduce" / "How to find" / query sections, and relocate each **verbatim** next to
the step that needs it, never into a summary. A relocation pass captures claims and obligations and
systematically misses queries — "the checklist survived" and "the means of executing it survived" are
two separate gates.

**Never delete another session's uncommitted work.** Anything in `git status` that this initiative did
not produce is out of scope — list it, do not touch it.

## Step 3b - Classify by artifact KIND

Run the artifact-kind gate before dispositioning specs, briefs, instruments, captures, or results:

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" kinds --root .specs/<initiative> --list
```

Each file gets exactly one kind and a life-ending condition. Kind is not disposition: pending instruments,
rollback anchors and result corpora stay though they look like scratch, and a hand-off goes only when no
open task and no newer note names it and what it says stands elsewhere. The taxonomy and the required
`extraction` / `fundep` sub-gates: [references/artifact-kinds.md](references/artifact-kinds.md).

## Step 4 - Retire, don't just delete
**Four preconditions gate EVERY deletion. All must pass, or the file stays:** **4a** it is actually implemented · **4b** every inbound reference is repointed · **4c** it is not an
irreplaceable input misfiled under a scratch path: read 4c *before* applying the disposition table, since it decides whether a `.ai/tmp/` target is a deletion candidate at all ·
**4d** no stash, hidden ref or other branch holds a copy that says more: from the repository root, `git log --all --reflog --full-history --format="%h %cs %s" -- <target>`, then `git diff <commit> -- <target>` for **every** row that this branch's
own `git log` lacks, whatever its date, a stash's rows (`WIP on`, `index on`, `untracked files on`, `On <branch>:`) included. Reading them, and what to do with a line found: [references/retirement-sweep.md](references/retirement-sweep.md#another-copy-that-says-more).

### 4a. The work must actually be implemented — verified, not assumed

**Scope: this gate governs the `slice-spec` kind only.** It is the *implementation* axis, and it is
structurally unable to speak about scaffolding, rollback anchors, instruments or results — those are
dispositioned by their own life-ending condition in Step 3b, not here. Applying 4a to a dispatch
brief is not a strict reading; it is a category error that permanently protects every brief, and it
is exactly what made a whole cleanup run retire nothing.

A **spec or task** is deletable **only** because the thing it describes now exists in code. If it is
not implemented, it is not "done" — it is `parked` and keeps its revival trigger. Never delete a spec
to tidy up.

Prove it by **content, not by ancestry** — squash-merge makes the original SHAs non-ancestors while
the code is in `dev`:

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" evidence --symbol <Symbol> --ref origin/dev  # in a fork's clone, read `dev` as `branch-diff-review` step 1 does
```

**Use the script, not a bare `git grep`.** An earlier revision of this step recommended
`git grep -l '<symbol>' origin/dev` (in a fork's clone, read `dev` as `branch-diff-review` step 1 does) — and that command is itself the defect: unscoped, it matches
`README.md`, and on 2026-08-09 it produced **14 false "implemented" verdicts out of 34**, every one
a doc hit. The script classifies by file type and refuses to score documentation as code. `--ref` is the ref Step 1 verified (default `HEAD` answers about your checkout, not the branch). A hit only in a type it does not count, such as `.cs`, is NO VERDICT until `--code-suffix .cs` names it; one only in a spec folder, such as its `openapi.yaml`, is SPEC-ONLY.

Pick the symbol from the spec's own acceptance criteria (a class, a route, a migration id, a settings
field). **No symbol you can grep for is itself the finding**: a spec whose deliverable cannot be
named in code did not ship, whatever the board says.

**Three rules the script enforces, each from a measured failure** (cases:
[references/self-review-gate.md](references/self-review-gate.md)):

1. **A `.md` hit is DOC-ONLY, never implemented.** One class name appears in two specs and a task
   doc and in **no** code — the package had been reverted. An unscoped grep would have
   called it shipped and deleted the record of a deliberate removal.
2. **A symbol shared across spec dirs proves nothing about any one.** One shared helper is
   real landed code belonging to a single spec's work, and it also matched
   a second spec whose own header reads *"no code written"*. On SHARED: find a
   unique symbol, or **record no verdict**. In a monorepo only the specs of the folder you ask in and of the folders around it count for that. For those of other services ask at the project's root and read the `docs` and `spec` lines: they name the committed files, at most five of each kind. Search for the rest, and for specs that are not committed, with 4b's command.
3. **A spec's self-reported status is inadmissible — in both directions.** Measured across all 55
   spec dirs, tick-counts of 6/70, 0/14 **and** 42/42 all described **shipped** work, so neither a
   high nor a low count carries information. Gate on the code, never on a checkbox or a header.

**No verdict is a valid verdict.** If no unique symbol identifies the deliverable, the spec stays.
Keeping a stale spec costs a stale file; a wrong delete costs the design.

**ABSENT is not a negative verdict — it usually means the symbol was wrong.** Try ≥3 symbols from
the spec's own acceptance criteria before concluding anything. **Two evidence sources outrank the
gate and must be recorded as overrides:** the **operator** (they know what shipped; mark the row
*operator-confirmed* and still record whether code corroborates — an uncorroborated confirmation is
the one to re-check, not to hide), and **deliverables outside this checkout** (a kit, a fork,
another repo — ABSENT there means nothing). Measured cases:
[references/self-review-gate.md](references/self-review-gate.md).

### 4b. Every inbound reference must be repointed BEFORE the file is removed

Deleting a tracked file is cheap; leaving the citations behind is what costs. **A dead reference is
silent** — no build fails over a dead pointer, and the citing doc still reads as maintained.

```bash
# find every inbound reference across the WORKING TREE, by basename AND by path, in files of every type
command grep -rIn --exclude-dir=.git '<basename>' . | grep -v '/\.ai/tmp/'
```

> **`git grep` is the wrong tool here and will report a clean sweep when it is not.** It reads the
> **index**, so it cannot see untracked files, and step 3's premise is that `tasks/` and `.specs/`
> are routinely half-untracked — measured 2026-08-04, `git grep` returned **0** where a working-tree
> `grep -rn` returned **10+**. Use that command, with the word `command`, since the `grep` of an agent's shell may be a function that skips the files git ignores, or `git grep --untracked --no-exclude-standard -I -n '<basename>' -- ':!.ai/tmp'` (plain `--untracked` skips ignored files),
> and re-sweep with the same command and scope: a narrower re-sweep proves nothing.

Repoint each hit to whichever is true:

| The content… | Repoint to |
|---|---|
| moved to a code-adjacent home | that README / test / code comment |
| survives only in history | the recovery command: `git show <deleting-commit>^:<path>` |
| is superseded | the superseding doc, by path |

Then **re-run the grep and require zero hits** outside recovery commands. Deletion is not done when
the file is gone; it is done when nothing points at a hole. **A path grep cannot see ids:** after relocating content, grep the destination for the retired file's id prefixes and write what each id means where it now stands — [references/retirement-sweep.md](references/retirement-sweep.md).

> **Measured live, 2026-08-04:** deleting one shipped-work spec created three dead references in the
> same minute and **every gate stayed green**. Only a post-task reference sweep caught it. Full case:
> [references/self-review-gate.md](references/self-review-gate.md) § *A dead reference passes every gate*.

Only once 4a, 4b and 4d all pass:

| Artifact | Disposition |
|---|---|
| Spec for work that **shipped** | **Read the project's recorded choice first**: a line `Shipped specs: <label>` below `### Project rules` in its AGENTS.md; the plan and the report name the choice that decided. How to read it: [references/retirement-sweep.md](references/retirement-sweep.md#shipped-specs-the-recorded-choice); what to copy out before a delete, its D and CH rows and any diagram or domain table that exists only in the spec: [the next section](references/retirement-sweep.md#before-a-shipped-spec-is-deleted). `commit with the code` or `keep untracked`: **KEEP it**. `separate specs repository`: **delete nothing** and report the spec. Any other text after `Shipped specs:`, or two such lines: **ask the operator and delete nothing**. `delete`, or no such line: **DELETE it** after relocating anything durable to the **code-adjacent home** — feature README, test name, code comment — and leaving a changelog pointer to the landing commit (`git log --diff-filter=D` recovers it only if it was ever committed; an untracked spec is preserved first, Step 3). Once code ships, the code + tests are the truth and a retained spec is a second source that drifts. *Measured:* a shipped spec was 242 lines, of which ~10 (alternatives-rejected) were not already in the code, its 19 tests, the README or the task doc. Relocate those 10, delete the file. |
| Spec for work that was **parked** | **Keeps its revival trigger.** Deleting it destroys the decision *not* to build — exactly what stops the next initiative re-deriving it |
| Genuine scratch under `.ai/tmp/` | Go — **only after 4c below**. Gate captures, one-off scripts, intermediate JSON. Never the folder's own `.gitignore`: kit-setup manages it |
| **Anything under `.ai/tmp/` that is an INPUT, not an output** | **KEEP — never swept.** See 4c: `.ai/tmp/` is not one class |
| Hand-offs in `.ai/handoffs/` | Go, once Step 3b's condition holds: search the open tasks and the newer notes for the file's name, and read it for a fact that git holds nowhere else. Never the folder's own `.gitignore`: kit-setup manages it |
| Every other kind — decision record, scaffolding, rollback anchor, instrument, result | **Step 3b owns these.** Disposition is that kind's life-ending condition, not this table. Measurement corpora and raw exports in particular: keep, and move somewhere durable — they have been lost once with no copy anywhere |

### 4c. `.ai/tmp/` is NOT one class — classify by content, never by directory

`.ai/tmp/` is gitignored, so **no file a session puts in it has history and none is
recoverable** — a sweep there is final. It holds two populations that look identical from the path:
**scratch** (this session made it and could remake it → sweep) and **INPUT / corpus** (production
exports, log downloads, anything a report's numbers were computed from → **never** sweep; upstream
retention rolls, so it is not regenerable). Two checks per file — the path never decides:

```bash
git grep -l '<the path or its parent dir>'   # cited by a TRACKED file? then it is not scratch
# and: could you regenerate it? production query / log export / retention-bound API call => NO
```

**Both populations have been lost this way.** A blanket delete took the raw inputs and every
artifact derived from them — nothing gitignored is in the recycle bin, and the inputs were past
their retention window, so they were not regenerable. A separate sweep was proposed against a tree
tracked files were actively citing. What must never be swept grows over time; the hazard does not.
Tables, the two checks, and the structural fix: [references/tmp-classification.md](references/tmp-classification.md).
**Until that lands, the scratch tree is swept per file, never wholesale.**

## Step 5 — Comment-reduction pass over the code the initiative added

**Runs only if the operator asked for a trim.** Full method, scoping commands and the
KEEP/CUT/SHORTEN/RELOCATE table: [references/comment-pass.md](references/comment-pass.md).

Two things that must not be lost to a summary:

- **Scope the pathspec, or the pass edits what Step 3 just preserved.** Unscoped, the untracked arm
  returns everything: measured 2026-08-04, **30 untracked `.py` files of which 26 were under
  `.ai/`** — 22 of them backup copies made minutes earlier by Step 3.
- **There is no evidence-based comment-density target, and this skill does not invent one.** Judge
  per comment and *report the delta*; never work toward a percentage. The cut criterion is
  duplication, not length — a long comment carrying a measurement that exists nowhere else is a KEEP.

## Step 5.5 — Self-review. MANDATORY, and it runs before the operator sees anything

**This step exists because its absence was the single most expensive gap in the 2026-08-09 run.**
Every finding below was eventually found — but by the *operator*, after the plan had been presented
as finished, across four correction rounds. None of them needed a human; all were derivable from the
tree. The purpose of this step is that the operator's first read is of a plan that has already
survived its own audit.

### 5.5a — Run every gate. Each must exit 0, but for the three exceptions below, or the plan is not ready

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" census   --root .specs                                 # a .specs that is a repository of its own, as in Step 0: (cd .specs && <command> census --root <initiative>); exit 2 = not measured (git or a folder gave no list), never a pass
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" kinds    --root .specs/<initiative> --list             # exit 1 = an unclassified file; exit 2 = not measured, for `coverage --per-file` too: a folder that cannot be opened
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" coverage --root .specs/<initiative> --per-file \
                   --plan .specs/<initiative>/cleanup-plan.md    # --per-file is NOT optional here; the plan writes each path, or a bare name that only one file has
for name in <every deletion candidate>; do
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" refs   --target ".specs/$name" --plan .specs/<initiative>/cleanup-plan.md  # exit 1 = live refs or an authority cite; exit 2 = not measured: no such target, something that cannot be opened, or a folder around the project too large to search; the text says how to go on
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" fundep --target ".specs/$name"          # exit 1 = a PROGRAM reads it — stop; exit 2 as for refs
done
for brief in <every scaffolding file proposed for archive>; do
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" extraction --target "$brief"            # exit 1 = NOT SPENT, it stays; exit 2 as for refs
done
for sym in <every 4a symbol>; do
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" evidence --symbol "$sym" --ref origin/dev  # in a fork's clone, read `dev` as `branch-diff-review` step 1 does; exit 1 = SPEC-ONLY, DOC-ONLY, NO VERDICT, ABSENT, or SHARED; exit 2 = a git failure (the ref or git grep), never ABSENT, or a spec that cannot be opened
done
```

A non-zero exit is not something to explain in the plan's prose. It means a row is wrong. `refs` prints the lines of the plan that `--plan` names as expected and does not count them. **Three exceptions.** Write them without the name of the page or of another file, since `coverage` takes each name in the plan for a row of that file. *A line that may mean another file:* the line of its own below it says `[the page may mean <file> instead: ...]`, because the page names another initiative that holds a file of that path, or lies in one, or a `.specs` folder around the page holds a copy; or, with no such line, the page means a copy in a `.specs` folder elsewhere, a longer path (`CI/briefs/T4.md`) or any other file. Open the page: only where the line means the other file and not this one, write `expected, lines that mean another file: <n>` in the row; where it means both, or you cannot tell, the row is stopped. *A reader that goes too:* the files of one initiative name each other, so `design.md` stops `refs` for `requirements.md`, `cleanup-kinds.txt` for each file that it names without a pattern, and a script stops `fundep` for the data beside it. Where such a file has a delete row of its own in this plan, write `expected, goes too: <file>` in the row that it stops, and remove both in one step (here the name is needed, so look that the file has its own row). A `cleanup-kinds.txt` that stays loses its line for the file in that step. If that file stays after all, whatever stopped it, this row is stopped too, and so is each row that rests on this one. *A brief:* the settled record that `extraction` requires stops `refs`. Read that line, since "First run briefs/x.md" reads as settled too: only where it says that the work is done, write `expected, settled lines: <n>` in the row, and repoint the record once the brief is gone (4b). Every other line stops the row, and so does "+N more" until the search of 4b, run in each folder that the answer lists under "searched in", has shown you those lines. In a worktree that lies inside its main checkout, `refs`, `fundep`, `extraction` and `evidence` read that checkout too: open each file they name there, and only where it speaks of that checkout's own copy run that gate again with `--within .`.
**Record each gate's exit code in the plan.** Where a gate exits 2 because something cannot be opened, run it as a user who may open that, or read it yourself and write in the plan what it holds. A gate whose output you did not read is UNRUN, and
"it looked fine" is how the 34-verdict / 14-false-positive pass reported itself as complete.

**And a gate that passed over a population it could not see is also UNRUN.** Before quoting any
exit 0, state what that instrument cannot look at: `census` cannot see kind, `kinds` cannot see
whether a condition is met, `refs` cannot see an executable's arguments, and every one of them was
blind to something that mattered here. Establishing an instrument's blind spot is part of running it. **A PASS of `refs` or `fundep` is no proof that nothing reads the file:** they read one line after the other, and miss a path that a program puts together so that no line shows it; `refs` also misses `bash x.sh` in a line below the one that changes to its folder, and, in a page outside the initiative, a file's bare name (`T4.md`, `S/T4.md`), a file by its path from the initiative (`briefs/T4.md`) where the page does not name the initiative or puts another stand-in before it than a name in capitals or in angle brackets (`Spec/briefs/T4.md`), the rest of a path where the page names a deeper folder (`.specs/<initiative>/eval/`, and further down `W4/x.md`), and a folder behind such a sign (`S/eval`) or two levels down (`eval/W4`): search for the name with 4b's command, in each folder under "searched in" too. A path behind a variable (`"$HERE/x.json"`) is for `fundep` alone, which opens only the types it prints. Open the scripts beside the file yourself. No sweep reads a worktree or a clone beside the project unless a searched folder lies around both: the answer names those it finds. The script's `--help` lists the limits under "What a pass does not prove".

### 5.5b — Invoke `plan-critic`, and actually walk its reference files

`plan-critic` is a `review` skill, so a workflow may invoke it (not the forbidden
workflow-in-workflow nesting). **Read its three `references/*.md` files — do not recall them.** The
2026-08-09 run reviewed from memory and found 2 Blockers; walking the same tables afterwards found
**4 more Majors and 1 more Blocker**. **State in the plan which reference files were read** — that is
the only thing distinguishing a walked review from a remembered one.

### 5.5c - Answer S-1 ... S-8 in the plan, before presenting

Use the eight questions in [references/self-review-gate.md](references/self-review-gate.md). They
cover per-file disposition, refs/fundep gates, code-backed evidence, branch sequencing, unavailable
facts, kind coverage, life-ending conditions, and executable dependencies.
### 5.5d — Where the plan is uncertain, say so in the plan

Not in the chat message: a caveat that lives only in conversation is lost the moment anyone else
reads the plan. **No verdict is a valid verdict** — keeping a stale spec costs a stale file, a wrong
delete costs the design, and for an untracked spec it costs it permanently.

## Step 6 — Approval gate · Step 7 — Execute, then report the deltas

Present, then wait. Nothing is removed before Step 6 returns. **The plan must open with the gate exit
codes, the plan-critic reference files read, and the S-1..S-5 answers** — a plan that leads with its
deletion table is asking to be trusted rather than checked. The Step 7 report must state **what was
preserved and where**, not just what was removed; one that lists only deletions is unauditable.

Both templates: [references/output-templates.md](references/output-templates.md).

## Step 8 — Hand knowledge off; do not absorb it

- **Invoke `task-learnings`** to extract findings into the learnings store's intake, `.ai/learnings/`.
- **Ask the operator to run `/lemmi-ai-kit-learning:learning-consolidator`** — do **not** invoke it. It is a workflow, and
  a workflow skill may not invoke another workflow skill (max one level of nesting).
- AI-infrastructure changes go to `.ai/ai-changelog.md` via `ai-changelog`, with a hypothesis via
  `ai-improvement-tracker` where one is warranted.

## Anti-patterns

**Seven of these are now gated mechanically** — "git can recover it" over a mixed set (`census`),
removing a file before fixing its citations (`refs`), scoring a doc hit as implementation and
trusting a shared symbol (`evidence`), leaving a file in no category at all (`kinds`), archiving
scaffolding whose reasoning has no other home (`extraction`), and moving a path a program reads
(`fundep`). A non-zero exit stops them; prose did not.

The remaining anti-patterns are judgment checks whose details live in the references. Before any
cleanup plan is presented, review the relevant reference instead of relying on memory:

- [references/artifact-kinds.md](references/artifact-kinds.md) for kind vs disposition mistakes.
- [references/tmp-classification.md](references/tmp-classification.md) for `.ai/tmp/` scratch vs input handling.
- [references/comment-pass.md](references/comment-pass.md) for scoped comment trimming.
- [references/self-review-gate.md](references/self-review-gate.md) for the measured cleanup failure cases.

## Cross-cutting rules
Secrets, durable-vs-ephemeral artifacts, authorization scope, branch hygiene, own-hunks staging and
gate-verdict discipline are shared across these skills — see
[stacked-pr-planner](../stacked-pr-planner/SKILL.md) § Cross-cutting rules. The one that binds
hardest here: **anything another session must act on lives in git, or is reconstructible from
something in git.**

## Related

- `scripts/audit_cleanup_targets.py` — the gates (`census` · `kinds` · `extraction` · `fundep` ·
  `evidence` · `refs` · `coverage`). `kinds`/`extraction`/`fundep` are the artifact-kind axis added
  2026-08-19; `.specs/{initiative}/cleanup-kinds.txt` is where an initiative declares its own kinds
- `references/self-review-gate.md` — Step 5.5 detail and the measured failures behind each gate · `references/settle-lessons.md` — six measured Step 1–3 lessons (Status lines over-report openness, id-shaped orphan sweeps, handed lists as claims sheets, the tracked-but-uncommitted third state, channel-path citations, per-citation staleness)
- `references/tmp-classification.md` · `references/comment-pass.md` — Step 4c and Step 5 detail
- `plan-critic` (invoke at Step 5.5b — read its `references/`, do not recall them)
- `AGENTS.md` — the learnings-system routing that Step 8 follows
- `post-task-review` — the doc-retirement gate and the `git check-ignore` durable-path check
- `task-learnings` (invoke) · `learning-consolidator` (ask the operator to run) · `ai-changelog`
- `stacked-pr-planner` — the topology table this settles at the end
- `parallel-session-safety` — why the tree may not be what the docs say it is
