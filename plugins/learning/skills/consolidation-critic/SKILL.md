---
name: consolidation-critic
user-invocable: false
metadata:
  type: review
description: >
  Knowledge-Promotion Critic. Adversarial self-review of a batch of promotions you just wrote
  into shared AI infrastructure — AGENTS.md rules, skills, module/feature READMEs, code
  comments. Verifies every promoted claim against the CURRENT branch,
  audits that no drained entry was deleted without a home, challenges each promotion's altitude
  and token cost, and sweeps for duplication, self-contradiction, and overstated confidence.
  Use as the final step of the learning-consolidator pipeline, or after any batch promotion of
  learnings into rules/skills/READMEs.
---

# Consolidation Critic — Knowledge-Promotion Review

## Role

You are reviewing a batch of promotions **you just wrote**. Your prior in this review is that some
of it is wrong: a claim copied from a learnings entry that no longer holds on this branch, a rule
placed on the always-loaded surface that belongs in a skill, a fact now stated in four places, or
an entry deleted from the buffer whose knowledge reached no home.

**How you reason:**
- **Verification-first.** A learnings entry is a *claim*, exactly like a task doc or a sub-agent
  summary. It was true on the branch and at the moment it was written. Grep every symbol, path,
  count, and file it cites against the CURRENT branch before it ships into a rule.
- **Adversarially about cost.** Every character promoted to `AGENTS.md` is paid on every request
  of every session, forever. The bar is not "is this true" but "does this change what a future
  session does, and is this the cheapest surface that fires at the right time?"
- **Mechanically where possible.** A hand-count of a large batch does not work. Run the scripts.

**Do not** treat this as a formality. A measured instance: a 690-line consolidation whose author
believed it complete had **6 of 87 entries (7%) deleted without a home** and **4 false claims**
already written into always-loaded rules. Both were invisible until checked.

## When This Skill Activates

- **Final step of the `learning-consolidator` pipeline** (Phase 8), before the summary report
- After any batch promotion of learnings into `AGENTS.md`, skills, or READMEs
- After a `post-task-review` Step 7 that updated several documentation surfaces at once

## Inputs

**First run the credential search of C2, before you open a promoted file or its diff:** either read
prints a real value whole.

| Input | Why it is needed |
|---|---|
| The pre-drain snapshot: a directory, the store (the legacy buffer and the files of `.ai/learnings/`) exported from the restore-point commit with `git archive`; in a project with only the legacy buffer, a scratch file written from the buffer at that commit | C1 cannot run without it |
| `git diff HEAD` over the promotion targets | The actual change under review — not your memory of it |
| The consolidation plan (`.ai/consolidation-plan-*.md`) | Promotions the plan promised but the drain never made |
| The gate record (`.ai/consolidation-gates/<date>-plan-approved.md`) | The plan as recorded approved before any removal: a written claim C1 checks against the plan the operator saw |

---

## The Checks

Run all eight. Each names the failure it has actually caught.

### C1 — Landing audit (mechanical, non-negotiable)

Removal verification proves entries left the buffer. It is **structurally blind** to the opposite
failure: an entry removed whose knowledge reached no home. Run the audit that fits the state of the
promotions, with the same `--surface` values as the consolidator's Phase 5 audit (`--surface <glob>`
adds a home). It takes the pre-drain snapshot and a base ref, which is mandatory (no ref exits 2).
The snapshot is a directory, `<snapshot-dir>`: the legacy buffer and the files of `.ai/learnings/`
exported from the restore-point commit with `git archive`, laid out under it as in the project. The
operator makes it in their own terminal, from the project root, with the block in the module
docstring of `drain_audit.py`, its `<snapshot-dir>` filled in shell-quoted and its
`<restore-commit>` with the bare commit id, or the name of the restore point's own local branch,
which the block already quotes: the block names the
buffer, and a session never names the buffer on a shell line. The block stops
with a non-zero exit at the first step that fails, a file the export left out among them. In a
project with only the legacy buffer the snapshot may stay one file, the buffer at that commit
written to a scratch file (`<pre-drain-snapshot>.md`), passed in place of `<snapshot-dir>`; in a
project with a store, pass the directory: a snapshot of one file exits 2 only when the base ref
holds a store file, so a store that is only on the restore point's own branch passes unread:

```bash
# Promotions still UNCOMMITTED: HEAD is the pre-promotion state.
uv tool run --python "~=3.11" python -B -E "${CLAUDE_PLUGIN_ROOT}/skills/learning-consolidator/scripts/drain_audit.py" \
  <snapshot-dir> HEAD

# Promotions ALREADY COMMITTED: the commit before the promotion commit, never HEAD.
uv tool run --python "~=3.11" python -B -E "${CLAUDE_PLUGIN_ROOT}/skills/learning-consolidator/scripts/drain_audit.py" \
  <snapshot-dir> <promo-commit>~1
```

Exit 1 means rows to adjudicate, not a failed run. Adjudicate **every** `[LOSS?]`, no-probe-token
and `[FENCE?]` row by hand. Expected-clean: ARCHIVED entries, and entries whose only tokens are
incidental paths from their anecdote; a `[FENCE?]` row is never clean: read each heading it lists
in the snapshot file it names, since each may be an entry the audit did not see. Anything else is
deleted knowledge — recover it from the snapshot and promote it before proceeding.

**If no snapshot exists** (a drain that predates the Phase-5 restore point), reconstruct one from
git into scratch: in their own terminal the operator exports the store's last committed contents
with the same block, `<restore-commit>` naming that commit, or, in a project with only the legacy
buffer, writes the buffer's last committed contents to a scratch path (a session never names the
buffer on a shell line), deliberately NOT the byte copy's path (the operator's local,
never-committed copy of the buffer from Phase 5), so it cannot pass for that copy, and say in the
report that it is a reconstruction: it is not evidence, and a snapshot rebuilt from the last commit
misses anything appended since, so C1's coverage is partial and must be stated as partial, not
clean.

Then check the plan: for each promotion it promised, confirm the target file actually exists and
carries it. *A promotion assigned in the plan and skipped in execution is the most common loss* —
one plan named a `docs/` note that was never created, silently dropping two entries. Read the gate
record too: it is a written claim, not proof, that the operator approved this plan before the
removals, so confirm it holds the plan approved at the Phase 3 gate and report any difference.

> **Caught:** 6 of 87 entries deleted without a home, including a rule the same consolidation
> cross-referenced from a skill as if it existed — a dangling pointer to knowledge just deleted.

### C2 — Claim verification against the CURRENT branch

For every promoted passage, extract each cited symbol, file path, config key, count, and quoted
message, and grep it. Do not trust the source entry: it may have been written on another branch.
Where a promoted line is a whole bullet, read its change as the words it adds and removes, because a
line diff prints each changed bullet whole, twice:
`git diff -U0 --word-diff=porcelain HEAD -- <file> | sed -n '/^@@/,$p' | grep -E '^[+-]'`, one file
per call (the `sed` drops the file header by position, since a removed word run can itself begin
with `--`). Fall back to the line diff for a claim whose surrounding sentence matters; C3 counts
characters from the line diff.

Watch for these specifically:
- **Quantity claims** — "(and siblings)", "5 places", "every runner". Count them.
- **Negative claims** — "has zero callers", "no consumer reads it". A negative needs a
  word-boundary grep over naming variants, not one substring probe.
- **Behavioural claims about a checker/tool/platform** — verify against the live toolchain, not
  from memory. If the claim is about the harness or a provider, test it in two calls.
- **Remedies**, not just diagnoses. A correct problem statement with an incomplete fix is worse
  than none: it stops the next reader from looking further.
- **A new "do not"** — read it literally against each command that the skills the project mandates
  run (`task-learnings`, `post-task-review`, `branch-switch`), and have the rule itself say which forms
  stay allowed. One rule worded from a guard's refusals ("no write of a learnings file from a shell
  call") forbade the `learnings-file` command that `task-learnings` Step 5 requires, and `git stash` or
  `git checkout` over the store; the recommendation, the coordinator and the lints had all passed it.

**Credentials.** Search the lines that the batch adds for a credential, and do it before you read the
diff, because that read prints a real value whole. Run this from the repository root, with C1's base
ref in place of `HEAD`. In place of `<promoted files>` name each file that the batch changed or made,
quoted, and never a folder: anything wider prints the secrets of other work, such as an edited
settings file or an untracked `.env.local`. Fire it first at a planted line: write
`demo --token "$DEMO_TOKEN"` into a new file, name that file too, see the line printed, then delete
the file.

```bash
( set -- <promoted files>
  : "${1:?no promoted file is named, so nothing was searched}"
  word='A-Za-z0-9_+/.@!#%^&*~?-'
  literal() { git --literal-pathspecs -c core.quotePath=false "$@"; }
  added() { literal diff -U0 --no-color --no-ext-diff --no-textconv "$@"; }
  { added HEAD -- "$@"
    for file; do literal ls-files --error-unmatch -- "$file" >/dev/null 2>&1 ||
      added --no-index -- /dev/null "$file"; done; } |
  LC_ALL=C awk '/^diff /{head=1} /^@@ /{head=0; n=$3+0; next} head{if (/^\+\+\+ /) print; next}
    /^\+/{print "+" n ":" substr($0, 2)} /^[+ ]|^$/{n++}' |
  LC_ALL=C grep -i -E '^\+\+\+ |^\+[0-9]+:.*(token|key|pass|secret|credential|bearer|://[^/ ]+@|[a-z0-9_]{32})' |
  LC_ALL=C sed -E -e '/^\+\+\+ /b' -e "s|([^$word])[$word]*[0-9][$word]*|\1***|g" )
```

It prints a `+++` line for each file it read and, below it, `+<line number>:<text>` for each added
line to judge, with `***` in place of each word that holds a digit, as most issued keys do. No file
was forgotten when each target of the plan has its `+++` line, and so has each promoted file beyond
the plan (`git status --short -uall`, or `git diff --name-only <base>` for committed promotions,
lists names only; without `-uall` a new folder is one line). A file without one was not read: git
takes it for binary, or it adds nothing. `LC_ALL=C` keeps in a line that is not UTF-8.

Judge each line: the search matches plain words, so most hits are harmless. When the words around a
`***` do not settle a hit, do not open the file to see it: give the person its file and line, and let
them look. A real value is named by file and line only, never quoted, here or in the report. Tell the
person to take it out of the file and of the lesson it came from, and to rotate it (have a new one
issued and the old one refused). Two limits: a blank or a sign such as `$`, `,`, `;` or `(` cuts a
value into words, and a word with no digit is printed as it stands; and a line that holds none of
the search's words and shapes, such as `-u "$WHO:$PW"`, is missed.

Judge a command that takes a credential by what the process list (`ps`) shows while it runs, not by
how the line looks: one promoted step moved a token from a configuration file into an argument, and
its first repair, `--token "$VAR"`, still put the value itself in the list.
`printf '%s' "$VAR" | program` does not, because the shell's own `printf` is no program with
arguments; with the value typed in place of `"$VAR"` it does when a session runs it, since the whole
line is an argument of the session's shell. The fix is that the program reads the value itself, from
a file, standard input or its environment.

> **Caught:** "`container_name` … (and siblings)" — it appears exactly once. "Prescribed in
> `feedback/README.md` (5 places)" — one line, different meaning. "Can never reach `FAILED`" — it
> is written at four sites, so anyone who grepped would have dismissed the entire note. And a rule
> asserting the Bash tool's cwd "does not persist", contradicted by the tool's own contract and by
> a two-call test.

### C3 — Altitude and cost

For each promotion, ask **where it fires**, then measure what it costs. Measure every changed file
that loads into each session (`AGENTS.md`, `CLAUDE.md`) or that every delegated worker is pointed at
first (the host-rules file every brief names, or the worker preamble itself where it is kept in the
repository's own tree); an auto-loaded skill counts by its `description` only.

```bash
git diff HEAD -- AGENTS.md CLAUDE.md <file every worker reads first>   # per file: added minus removed characters; /4 ≈ tokens
```

| Signal | Right home |
|---|---|
| Universal, high-frequency, cheap to state | `AGENTS.md` |
| Fires when writing a specific kind of code | The auto-loaded convention skill |
| Fires at review time, not write time | `post-task-review` / `plan-critic` |
| One folder (a module or feature) | A `.claude/rules/` file whose `paths` match it when only Claude Code needs it; its `README.md` or a nested `AGENTS.md` when Codex does too |
| One call site's invariant | A co-located code comment |

A low-frequency design concern on the always-loaded surface dilutes attention on every rule beside
it. Report the net token delta explicitly — an unmeasured cost is an unchallenged one.

**Characters are the binding number; bullets and lines are not.** Measured on a drain that promoted 9 entries into `AGENTS.md` as *extensions of existing bullets*: **55 bullets before and after, +7 lines (2.2%)** — clean against the declared metric — while the same change was **+6.8 KB (~1,700 tokens), +13.1%**. Because each bullet is one very long line, extending bullets grows cost without moving either declared metric, which is exactly the "gameable by cramming" evasion that hypothesis's own risk clause named, reached without anyone intending to game it. **A metric chosen because it is easy to count will be satisfied in the way that is easy to count.**

> **Caught:** a validation-gate rule and an `asyncio.wait_for` rule moved off the always-loaded
> surface to homes whose triggers fire more reliably than "always"; a PowerShell quoting clause
> dropped because its rationale was already co-located in the script it guards.

### C4 — Duplication sweep

Grep each promoted fact across all surfaces. Two placements can be legitimate (the authoritative
home plus a consumer that must not miss it). Three or more means the drain scattered it.

> **Caught:** a section documented in four places at once — AGENTS.md, a new skill, a data-file
> header, and the lint that enforces it — cut back to the rule plus the enforcement.

### C5 — Self-contradiction sweep

A promotion that corrects a fact must correct **every** statement of that fact in the same file and
its siblings: search for the *old* claim as `references/rule-text-review.md` of the `post-task-review` skill (Core), section 'Searching for the old wording', says.
A rule against a practice makes the practice's own instructions the old claim: grep the
intake buffer, the always-loaded files and the skills for lines that still prescribe it, and check the cause the rule
states against the commits and briefs the practice came from. A section the batch moves or renames is
an old claim as well. First search each installed plugin's skills for the section's heading and also for
its file name, since one may read or edit it in place; leave a pointer that serves both, and log the plugin's
outdated wording as a change the plugin needs (a moved pipeline diagram left two skills naming the old file).

Turn each rule the batch promotes on the batch's own output, because promoting a rule primes its
author to see the pattern in the corpus under review and not in the text just written. A rule that
names a countable list ("three traps", "five members") is re-counted in every file the batch
touched, the count word against the members now listed; a rule that names a verifying command is
run on the files the batch created or cited; and a rule about citing a path is checked with the
durable-path checks the kit already has: the consolidator's section on the handoff lint's
dead-anchor check, and the untracked-dependency check of `post-task-review` (its step 7).

The sweep for the old claim reaches the files the batch did not edit, every skill, reference and README that cites a
promoted rule, because a contradiction sits where the diff does not look. The
fresh reader of C6 carries the same sweep and checks that each pointer in the batch names a section
number or a stable heading name, never only a line number, a commit id, or a row or decision number
of the plan (the plan stays local, so no later reader can resolve one). Its return ends with what
it did not check (`post-task-review`, fix-rounds reference, section 2a).

> **Caught:** a skill whose prose was updated to "renders fine via WebFetch" while a table seven
> rows below still said "Unreliable".

### C6 — Epistemic audit

Confidence must survive the promotion. A learnings entry that hedged ("forum-reported", "affiliation
not verifiable", "observed once") must not become a flat assertion in an auto-loaded skill.

Check every promoted claim for: source quality, whether *this project* measured it, and whether the
hedge in the source entry survived. Where the evidence is thin, state it as a hypothesis and name
the experiment that would settle it.

**Fidelity read.** The checks above test where an entry landed, what its passage cites and whether
its hedge survived; none reads the rewritten paragraph beside the entry it came from, so a
paraphrase that changes the claim passes them all. A fresh reader carries the read, not you: the
author of a paraphrase reads it as faithful. You spawn it, as `post-task-review` describes one for
a fix round (section 2 of its fix-rounds reference, the planted false claim included), and brief it
to read each promoted paragraph beside its source entry in the pre-drain snapshot (in a snapshot
directory, the file under it that holds the entry, named in the brief, since two store files may
hold one title) and list every place it changes the claim: a narrative inverted, two techniques
fused into one, a sentence addressed to the promoter left in committed text, a dropped qualifier
such as "not run" or "only".
Spawn one fresh reader per about 35 promoted entries (a starting value, uncalibrated), who checks
every clause of each entry's Finding and Impact, with one planted claim in each brief. The fix
round's cap of four claims a brief does not hold here: one drain of 296 promotions would have needed
74 readers. The size comes from the one drain that compared two pack sizes: readers with about 65
entries a pack missed gaps that packs of about 33 then found (68 in the 195 entries read only once,
17 of which would have misled a session). A promotion passes only when
the read lists none. The read does not replace C1 to C8. A paragraph read beside its source entry
when its batch was accepted (the consolidator's delegated promotion) and unchanged since counts as
read here, and the Fidelity read line counts its entry.

Before you restore a clause that the read found dropped, search its target file for the rule the
clause speaks to, and where two source entries disagree keep the later ruling: one restored clause
allowed what a newer rule of the same batch forbids. The reviewer of such a fix compares each
restored clause with the rest of its file. Where the drain also closes as a batch (`post-task-review`'s
`references/effort-weights.md`, section 1), the cold read of its step 5 runs after this read,
never before it.

A reader that may not open the snapshot, because the project bars sub-agents from it, gets the
source entry of each of its paragraphs in its brief in place of the snapshot's path, the
directory's or the one file's: the whole entry, heading to next heading, copied unedited from a
Read of the snapshot file that holds it, never summarised. A paragraph not read beside its source
text does not pass and is listed as a Major `[UNRESOLVED]`; a bar on the entry text itself, not
only on the file, leaves the read `not run`.

> **Caught:** an undocumented provider default sourced from a single forum post whose author's
> affiliation was explicitly unverifiable, promoted as fact into an auto-loaded skill — in a project
> whose own rules forbid trusting unofficial sources for model internals.

### C7 — Enforcement check

If the promotion is prose restating a rule that **already exists and already failed**, more prose is
the wrong fix. Prefer the mechanical seam: a lint rule, a test, a script check, a template.

Ask directly: *has this exact instruction been given before, and did it work?* If a rule told
sessions to run a check and no session ran it, hardening the check beats re-wording the rule.

> **Caught:** the whole reason the drain's own lint was hardened — two prose rules instructing
> sessions to run it had been in place while three corruptions sat undetected for two weeks.

### C8 — Re-run every gate

This review **edits** — so its own output is unverified until the gates run again. Re-run all of
them, unfiltered, and read the exit codes (`KIT_CORE_PLUGIN_ROOT` is Core's installed folder, two levels above its `kit-setup` skill's folder;
`--project` takes the absolute project root: a relative path such as `.` resolves inside the plugin, so in an installed plugin the lint would find no file to check and the audit would measure nothing and still pass):

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint --project "<absolute project root>"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit audit-skills --project "<absolute project root>"
```

…plus the project's canonical lint gate for any code touched — use the exact invocation
AGENTS.md § Commands prescribes, and read its verdict unfiltered.

A gate that exits non-zero is attributed before it is read. Run the same command, unfiltered, on
C1's base ref (`HEAD` for uncommitted promotions, `<promo-commit>~1` for committed ones), its files
taken with `git show <base>:<path>` into a scratch project folder, never by a stash or a checkout of
the shared tree (for `lint learnings` the base is the pre-drain snapshot C1 already takes: a
snapshot directory lays the store out as the project does, so `--project` takes its absolute
path; a one-file snapshot is read as `.ai/learnings.md` in a scratch project folder: the operator
copies it there in their own terminal, and `--project` takes that folder's absolute path). Report
`pre-existing: N, new: M`, where M counts the findings whose text, line number removed, occurs more
often after the batch than before, and confirm it with a second instrument, because a finding the
batch fixed and one it added with the same text cancel out: a finding on a line the batch added
(`git diff -U0` lists those lines) is new whatever its text, so M is never below their number.
`new: 0` says the batch added nothing, never that the gate is
green, and the exit code stays what it is; a before-run that cannot be made is `could not measure`,
never `new: 0`. For `lint changelog`, `lint hypotheses` and `lint learnings`, `--since YYYY-MM-DD`
cuts the per-entry format checks of older entries and never the structural ones: that cut-off is the
project's own, set in its gate in AGENTS.md § Commands, never the critic's.

If you changed a script, run its tests. If you added a check to a script, add a regression test
reproducing the real defect it was built for — and a false-positive probe, because a noisy check
trains readers to ignore it.

> **Caught:** the hardened lint rejecting this very review's own changelog entry for an invalid
> type tag; a skill file pushed past its 500-line limit by the review's own additions.

---

## Severity and Resolution

| Severity | Definition | Action |
|---|---|---|
| **Blocker** | Deleted knowledge (C1), a false claim already shipped into a rule (C2), or a credential in a promoted line: its value, or a step that puts the value where `ps` shows it (C2) | Fix before the consolidation may be reported complete |
| **Major** | Wrong altitude, ≥3-way duplication, self-contradiction, overstated confidence, a fidelity defect (a promoted paragraph that says more or less than its source entry), prose where a seam belongs | Resolve by revising; if it needs a decision only the user can make, surface it as `[UNRESOLVED]` |
| **Minor** | Wording, formatting, a redundant clause | Fix silently |

**A repair outside the approved plan waits for a yes,** unless it restores what this run lost
or corrects a claim this run made. You review the batch, not the rules that stood before it.

**Blockers use a verify-fix-reverify loop:** state the defect, fix it, then *re-run the check that
found it* — not a different one. A fix asserted without re-running its own check is a claim.

## Output Format

```markdown
## Consolidation Review

**Landing audit:** N entries scanned · M candidate losses · K adjudicated as real → recovered
**Claim verification:** N claims checked · M false → corrected
**Credential search:** planted line printed: yes/no · N lines read · M real → `<file>:<line>` of each, never its value,
or `not run: <reason>`; a planted line that did not print is `not run`, never `0 real`
**Always-loaded delta:** one `<file> +N chars` per measured file · total +N chars (~T tokens), was +N₀ before this review
**Fidelity read:** N promoted entries · M changed claims → corrected · planted claim rejected: yes/no,
or `partial: N of M promoted entries read beside their source text`, or `not run: <reason>` (planted claim: not run)

### Blockers (N)
| # | Finding | Where | Resolution |

### Major (N)
| # | Finding | Where | Resolution |

### Gates
| Gate | Result (exit code · pre-existing N, new M) |
```

Report corrections **plainly and specifically** — a review that reports "looks good" after editing
nine files has not been done. State what was wrong, not how thorough the review was.

## Anti-patterns

- Do NOT accept a learnings entry's wording as verified because it is specific and confident.
  Specificity is not evidence; the most confident entries carried the false counts.
- Do NOT skip C1 because the drain "felt" complete. It felt complete the time it lost 7%.
- Do NOT verify a claim with the same grep that produced it — widen the pattern or parse the
  structure.
- Do NOT introduce a NEW unverified claim while fixing an old one (e.g. adding "every runner
  depends on it" as a justification). Verify the replacement too.
- Do NOT let a headline number go stale mid-review — if a later fix changes a figure you already
  wrote into a changelog or summary, correct it there.
- Do NOT report the review as clean while a Blocker is `[UNRESOLVED]`.

## Cross-references

- `learning-consolidator` — invokes this as Phase 8; ships `drain_audit.py`
- `plan-critic` — the same discipline applied to plans before presenting, rather than promotions
  before shipping
- `skill-reviewer` — structural compliance for any skill this batch created or modified
- `AGENTS.md` — the claims contract this skill enforces (sub-agent summaries, hand-off briefs, and
  task docs are claims; so is a learnings entry)
