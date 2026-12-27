# The artifact-kind axis — Step 3b detail

Read this when running Step 3b. SKILL.md carries the kind table and the commands; this file carries
the reasoning, the two sub-gates in full, and the measured cases behind them.

## Why a second axis was needed at all

The skill shipped with **one** question: *is the work this file describes implemented?* (Step 4a).
That question is right for a spec and **structurally unanswerable** for session scaffolding — a
dispatch brief describes no code, so no symbol exists to prove, so 4a can never be satisfied, so
every brief is permanently undeletable.

Measured on one initiative's spec directory (2026-08-19): **51 briefs +
85 capture files = 136 of 157 tracked files** sat outside the only gate the skill had. The run
passed every gate it ran and retired nothing. Full incident, including the two instrument
blindnesses that let it read as success: [self-review-gate.md](self-review-gate.md).

The rule was right. The axis was missing.

## Disposition = kind ∧ life-ending condition

**A kind is never an authorisation.** This is the part that fails silently, because the naive
taxonomy reads perfectly well on its own: *"measurement scripts never needed to be in git — archive
them."* Applied to that initiative it would have moved **26 instruments, every one load-bearing.**

| Instrument | Why it is not spent | Evidence |
|---|---|---|
| two measurement scripts | Invoked by repo-root-relative path from a brief headed *"DO NOT RUN THIS YET … scheduled ~2 weeks after the prompt upload"* | the brief's own header |
| a baseline-classification script | Named `Instrument`, invoked under *"How to re-read this after deploy"*. The deploy has not happened | the measurement doc's "how to re-read" section |
| 8 × scripts in one measurement folder | A blanket *"every script behind the numbers above, rerunnable from the repo root"* — a promise that is **repo-root-relative**, and an off-repo move falsifies it | a findings doc's blanket rerunnability promise |
| two edit-applying scripts | An **open, unresolved** sequencing question: *"The §5 edit must be sequenced against those"* | an open spec's sequencing note |
| a replay script | *"Replay of the shipped state"* — for an upload that has not shipped | the post-upload verification doc |
| a fix-applying script | Kept explicitly as a **rollback point** | the change log |

Their kind said *measurement*. Their condition said *pending*. **Pending wins**, and a taxonomy that
cannot express that is a licence to delete.

The same trap in the other direction: **rollback anchors under an un-shipped change are the entire
revert path.** Where `git ls-files <dir> | wc -l` → **0** the tree is untracked
deployment artifact — so byte captures under a capture directory are the *only* copy of any prompt
bytes in version control. They are archivable the day the upload is validated, and not before.

## The extraction check — before ANY scaffolding is archived

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" extraction --target <the brief>      # exit 1 = NOT SPENT, it stays; exit 2 = not measured, never a pass
```

**"The session returned" is not the test.** A returned session whose traps were never written down
anywhere else leaves its brief as the sole copy of that reasoning. The test is whether the reasoning
has **another home**. Two independent failure modes, either of which keeps the file:

1. **The file's own text says its work has not happened.** `DO NOT RUN THIS YET`, `must be
   sequenced`, `after deploy`, `scheduled for`. Scaffolding for a session that has not run is not
   spent — and this is not hypothetical: one brief in that initiative is a *future* session's
   instructions that invokes two scripts by path.
2. **No decision record cites it.** Then archiving removes the only copy from the repo. Extract the
   reasoning into a decision record *first*, or keep the file.

A record settles a brief only where it names it in full, by its path from the project or from a folder that
holds the record, or, in a line that changes no folder (`cd`, `pushd`, `git -C`), by a path with `./` or `../`
that leads there from the record's own folder. The other forms settle behind a `cd` too, so look where such a
line goes. The bare name settles only in a record beside the brief; a web address and a path with backslashes
settle nothing. An OPEN line counts in each of these forms, the bare name in any record too. The script knows
a line as open by its words alone: "First run briefs/x.md" holds none and settles the brief, so read each line
that it prints. A record in a worktree or a clone inside the project counts as the project's. Beside a file or
a folder that it cannot open the script calls no brief spent: it exits 2, since an OPEN line may stand there.

**Measured case worth internalising:** a brief describing an archiving operation that
**is finished** — the intuitive case for archiving the brief. `extraction` returns
**NOT SPENT**, because zero decision records carry its reasoning. Finished work and spent scaffolding
are different properties.

What counts as a decision record is configurable (`--records`); the default set is
`topology.md`, `roadmap.md`, `execution-plan.md`, `forward-plan.md`, `*changelog*.md`, `*DECISION*.md`.

## The functional-dependency guard — derived vs load-bearing

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/audit_cleanup_targets.py" fundep --target <path you are about to move>   # exit 1 = STOP; exit 2 = not measured, never a pass
```

A path inside a shell array or a python literal is an **argument to a running program**, not a
reference in prose. The two fail differently and only one is repairable after the fact:

| | Goes stale | Repaired by |
|---|---|---|
| **Citation** in a doc | silently — nothing fails a build | an edit, any time |
| **Functional dependency** in an executable | the program *breaks* | nothing; re-annotation does not help |

Live instance: a regeneration script holds **9** capture paths in a `FILES=()` array. A sweep
that treats those like citations has silently become a code change. If `fundep` flags a path, either
repoint the executable **in the same commit** or do not move the file. A program that the same plan deletes is
the one exception: Step 5.5a of the skill says how the plan writes it.

Comment lines are excluded deliberately — a `#` line naming the path is a citation, not a dependency.

**A PASS is no proof that nothing reads the file.** The guard reads one line after the other, in the file types
that its answer lists, and in files without an ending that start with `#!`. It sees a path behind a variable
(`"$HERE/x.json"`), one made of parts in one line (`os.path.join("billing", "x.json")`), one with
backslashes, and an import of the file. It misses a name that the program takes from a list or an argument, a
folder whose path stands in parts in several lines, an import through a changed `sys.path`, and a program of
any other type; `--help` has the whole list. Open the scripts beside the file yourself.

## Declaring kinds for an initiative

Defaults cover unambiguous shapes only; **everything else is UNCLASSIFIED and fails the gate.** That
is the point — a default bucket is how 136 files got a disposition nobody chose. An initiative
declares its own kinds in a committed manifest:

```
# .specs/{initiative}/cleanup-kinds.txt      lines are `kind: glob`, # comments ignored
decision-record: verification-*.md
scaffolding:     share/*
rollback-anchor: <capture-dir>/prompts/**
```

Valid kinds: `decision-record` · `slice-spec` · `scaffolding` · `rollback-anchor` · `instrument` ·
`result`. The manifest is a **committed artifact**, not a convenience: which kind an artifact belongs
to is a decision, and a decision that lives only in a session's head is what this gate exists to stop.

**Doc-shaped rules are pinned to doc extensions on purpose.** While building this gate an unpinned
`*changelog*` claimed an edit-applying script in a pending-edits folder as a decision-record, hiding a script
from the instrument checks. A name pattern must never outrank what the file actually is.
