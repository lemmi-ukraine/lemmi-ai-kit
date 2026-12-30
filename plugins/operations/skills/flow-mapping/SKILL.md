---
name: flow-mapping
description: >
  Map a subsystem's runtime behavior into scenario-based flow documentation,
  with callers, invariants, cross-flow links, evidence and a risk register.
  Use for "map this flow", "document this subsystem for agents", revising
  docs/flows, or diagnosing flow-validator findings, including NOT CHECKED.
  Bundles symbol validation for Python, C#, Go and TypeScript, projection
  generation, cross-flow checks and a hop form for flows that cross
  repositories. Not for PR review or incident log analysis.
metadata:
  type: task
---

# Flow mapping

Needs the Core plugin. `KIT_CORE_PLUGIN_ROOT` is its installed folder: in Claude Code the `installPath` of the enabled
`lemmi-ai-kit-core@lemmi` in `claude plugin list --json`, from the entry without `projectPath`, else from this project's; in
Codex the path of the `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end.
Write that folder into each command in place of `${KIT_CORE_PLUGIN_ROOT}`. A page "in the `x` skill" lies in that skill's own folder.

**A skill or a page you are sent to is not there?** Its plugin is off or not installed. Write `Not run: <step>. It needs the plugin
<plugin>: claude plugin install <plugin>@lemmi` (Codex: `codex plugin add <plugin>@lemmi`) in your report and go on. Skip
nothing silently. `spec-driven-dev` is in `lemmi-ai-kit-planning`.

Produce a flow document an agent can query by file or symbol before changing code.
The output is a project-owned `docs/flows/<slug>.md` and, when findings exist, a
companion `tasks/BUG-register-flow-<slug>.md`. One scenario follows one trigger
through one linear path, including its caller-visible outcome.

## Host and project contract

Read the target project's AGENTS.md, relevant module documentation and any local
flow schema first. Existing project policy takes precedence. The bundled
[schema and skeletons](assets/flow-map-template.md) are the default; an existing
project template can add requirements. Report incompatible schemas rather than
silently dropping fields or weakening a validator.

Resolve `scripts/`, `references/` and `assets/` from this installed skill directory.
On Claude use `${CLAUDE_SKILL_DIR}`; on Codex substitute the actual directory
supplied by the host. All project paths belong to the consuming project, never
the plugin cache. Quote paths. Use `uv tool run --python "~=3.11" python -B -E` for these
stdlib tools. Take task arguments from the request on hosts without `$ARGUMENTS`.

Set `FLOW_SKILL` below to that resolved skill directory and `PROJECT` to the
absolute target root. Select `CODE` as the project-relative directory containing
the Python, C#, Go or TypeScript source the document cites (for example `src`,
`backend`, or `.`). These are command examples, not an instruction to use POSIX
assignment syntax in PowerShell.

```sh
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/validate_flow_map.py" --project-root "$PROJECT" --code-root "$CODE" docs/flows/<slug>.md
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/validate_register.py" --project-root "$PROJECT" --code-root "$CODE" tasks/BUG-register-flow-<slug>.md
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/generate_flow_projections.py" --project-root "$PROJECT" --code-root "$CODE" docs/flows/<slug>.md --section all
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/generate_flow_projections.py" --project-root "$PROJECT" --code-root "$CODE" docs/flows/<slug>.md --certify
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/find_absent_cross_flow_seams.py" --project-root "$PROJECT" --list-residue --registers tasks
```

The default project root is the current directory; pass it explicitly when running
from a nested directory. Code paths default to the project root, and flow paths
to `docs/flows`. `--code-root`, `--flows-root` and `--root` customize these without
copying a skill. A missing input is an unmet prerequisite, never a clean check.

**Scope of automation:** the code index reads Python, C#, Go and TypeScript, each
through its own parser, and the validators and the projection generator ask it. Code
it cannot read (a language with no parser, a parser that did not load, a file its
parser rejects) is never skipped silently. A check that depends on it prints
`NOT CHECKED <subject> (<what was unread>)` where its finding would stand and the run
exits 2, which is neither a pass nor a missing symbol; unread code that no finding
depends on is named in a `note: not checked` line and the exit code stays. While any
code is unread, a PascalCase word in a diagram that resolves nowhere may name a symbol
in that code, so the diagram gets one NOT CHECKED line and exit 2 even where it held no
finding before; where the unread files are no code the map cites, `--languages python`
reads Python only. A file of any language but Python in a virtual environment, an
installed package or a coverage report (`venv/`, `site-packages/`, `htmlcov/`, a folder
holding `pyvenv.cfg`) is no part of the project's code: only Python reads files there, as
before. State what stayed unread in the document's evidence limits. The
comment token check reads Python only: a file of another language is NOT CHECKED, exit 2.
The documentation method applies to every language, but claim automated symbol coverage
only for the four above. The code index cannot establish dynamic dispatch, instance
attributes, runtime configuration or whether a cited test proves a claim.

The first check over C#, Go or TypeScript code needs the network: uv fetches four pinned
packages from PyPI, about 9 MB in uv's cache, and a CPython 3.11 to 3.14 when none is
installed, kept in uv's own Python folder; later runs reuse both, offline too. A
Python-only repository fetches nothing. `--languages python` makes the flow validator,
the register validator and the projection generator read Python only, as they did before
the other parsers, and look for no other language. A NOT CHECKED reason that cites uv
holds the first line uv printed, which names the package and not always the cause; the
docstring of `$FLOW_SKILL/scripts/ts_symbols.py` says how to see uv's whole message.

## A. Establish the boundary

1. Pin the current commit and record dirty files separately. Inspect prior flow
   documents and risk registers by symbol before assuming a subsystem is unmapped.
2. Declare owned output paths and source-read scope. Identify entry events,
   callers, persistence boundaries and neighboring flows. Record available code,
   tests, logs, configuration and event-capture evidence; name unavailable sources.
3. Trace scenarios from triggers through callers and branches. A directory inventory
   alone cannot reveal recovery, cancellation, stale data, retries or cached paths.
   Classify the trigger as main, alternative or edge, not the handler it reaches.
4. If the user requests parallel work, load
   `lemmi-ai-kit-orchestration:parallel-session-safety`, assign disjoint write sets
   and include host rules, read-only review rules and evidence requirements in every
   delegation brief. Otherwise work within the current session.

   When the writers split flow documents, no writer holds both sides of a cross-flow
   row, so name one seam owner: an assembly step that runs after the writers return,
   with the registers of every document the work changes in its write set. It runs
   the seam detector over the whole change, before against after as section D says,
   writes each new pair's rows on both sides in one edit, and writes a section D
   marker bullet for each remaining candidate before the work closes.

## B. Author judgments

Use local scenario IDs, stable dotted symbols and repository-relative file paths.
For each row, capture trigger, path, outcome and evidence. Mark PASS only for the
specific claim supported by available evidence. FAIL needs a concrete consequence;
UNKNOWN names the missing evidence and how to obtain it. Expand each UNKNOWN path
with precondition, per-step behavior, outcome and unresolved question.

Cite each symbol as a dotted spelling its language's parser emits, never as a bare
name:

| Language | Citation forms |
|---|---|
| Python | `module.name`, `Class.member`, `module.Class.member`; `module` is the file name without `.py` |
| C# | `Type.Member`, `Namespace.Type`, `Namespace.Type.Member`, `Outer.Inner`; write the namespace in full |
| Go | `pkg.Func`, `pkg.Type`, `Type.Method`, `pkg.Type.Method`; `pkg` is the `package` name, not an import path |
| TypeScript | `module.name`, `Class.member`, `module.Class.member`; `module` is the file name without its last extension |

Type arguments (`Repo<T>.Save`), an overload signature or parameter list
(`add(a: number)`) and Go's receiver form `(*T).M` are not citation forms: cite the
declared name, as `Repo.Save`, `Cart.add` and `T.M`. Each parser leaves some
declarations out; the pitfalls reference named below lists them.

Read both ends of every call edge and every cited test assertion. Record real
read status per file. Never generate "read in full" from a list of filenames.
Map runtime profiles from their actual configuration sources, not assumptions
about what a setting's default implies after deployment.

A universal word (every, only, always, never, no) in a scenario, invariant or register
claim covers a whole set: write its enumeration beside it or narrow the word, and
search your text for these words before review. The validator's `quantifiers` check
reports such a word in a row that cites a file whose Coverage note does not start
`read in full`. The default run prints it without failing; `--check quantifiers`
makes it block.

Read [evidence and closing rules](references/evidence-and-close.md) for citation
durability, cross-flow ownership, completeness sweeps and safe document retirement.
Before closing an edit, read [register and validator pitfalls](references/register-and-validator-pitfalls.md).

**A pointer names the document and the row:** `billing.md` INV-04, never INV-04 alone or "row 12",
in a register, a README, a code comment and another flow document. Invariants and steps are numbered
anew in each document, so a bare number found elsewhere leads to a wrong row that exists. Never point at
a line of a file: it moves with the next edit.

**What an outside service does is UNKNOWN** without its own document or a captured event; the reference
on evidence says what such a capture has to show.

## Cross-repository hops

The validator has one project root, so a scenario that leaves this repository never
cites the other repository's symbol. Write the hop as
`contract: <id> <version> -> <service>`, for example `contract: C1 v2 -> billing`,
with the id and version from the spec's contract table.

- **Where:** the last step of a scenario path, an expansion step, a call-graph caller
  or callee, a Symbol index `called by` cell and a legend row's symbol (its file cell
  is `—`). Nothing in a hop is resolved.
- **Diagram:** label the message with the id and version only (`C1 v2`). A
  capital-led dotted label such as `C1.v2` reads as a code symbol and draws a diagram
  finding, as does a PascalCase word that names an indexed symbol, or any while code is unread.
- **Both sides:** map each repository in its own flow document with the same hop
  text, whatever language each is in, and validate each with `--project-root` set to
  that repository alone.
- **The id:** `spec-check`, given this document with `--flows`, reports a `contract:`
  id that no row of the spec's contract table defines; `references/multi-service.md`
  in the `spec-driven-dev` skill says how to run it.

## C. Generate projections

Author scenarios, call edges, row order, evidence, read-status and invariants first.
Run `generate_flow_projections.py --section all` and apply its stdout selectively
to the corresponding tables. It has no write mode. Then run `--certify`.

| Column | Contract |
|---|---|
| Symbol index `scenarios`, `called by` | Derived set equality |
| Coverage `scenarios`, verdict distribution | Derived set equality |
| Runtime `unreachable scenarios` | Complement of authored `reachable scenarios` |
| Call graph `scenarios` | Authored subset of the applicable scenario closure; narrower subsets are legal |
| Symbol index `invariants`, legend `scenarios` | Authored; never overwrite with a guessed derivation |

A call-graph `scenarios` cell is credited by hand: `--section all` prints it back as
authored, and `--certify` prints the closure beside a narrower credit. The closure
holds every scenario whose path names both ends of the edge, including one that only
spans it, and certify accepts any subset, so a credit it passes can still be wrong.
Credit an edge with a scenario only after reading the caller's code on that path.

Preserve authored invariant associations even when they exceed the invariant's
single anchor symbol. Keep same-named symbols in different files distinct. A
generator refusal requires fixing missing inputs, never fabricating read status.

## D. Reconcile neighbors and register findings

Resolve each cross-flow ID against the actual target row and read its trigger.
Check the return link; a document-level backpointer is weaker than an exact row
reference. Reconcile verdicts for the same mechanism across both documents: make
them agree, or explicitly assign verdict ownership in a row or register entry.
State the full symbol, both documents and the reason for that ownership.

Use the bundled register skeleton. Capture evidence and severity, then reconcile
by symbol against existing findings. Mapping does not authorize implementing fixes.
Run the register validator and, for a corpus, `--join docs/flows tasks` to check
that FAIL/UNKNOWN scenarios have a register destination.

Run the seam detector. It certifies itself against immutable synthetic fixtures
before scanning the project. Review every absent-link candidate, verdict
disagreement and suppressed-link candidate; a count is not a disposition. Put each
result in the owning register with one of these markers:

```markdown
- **Residue verdict:** seamed-at-row-level | real-gap-row-written | shared-entry-no-seam — <pair, full symbol and reason>
- **Verdict ownership:** <owning document> owns the verdict — <full symbol, both documents and reason>
```

With `--registers` the detector counts an absent-link candidate, verdict disagreement or
blind spot as disposed only when one register bullet with either marker names its full
symbol and both documents by file name, and exits 1 listing the rest. Ownership stated
only in a row is not counted: write the bullet too. Suppressed-link candidates stay a
reading obligation.

A bullet disposes every candidate whose full symbol and both documents it names, so a
bullet written for one candidate that names a second in passing disposes that one too,
and the run says nothing. Write one bullet per candidate, and compare the `UNDISPOSED`
lines of a run before and after each edit, the earlier run over an export of the
corpus and registers at the base (scratch copies only): the candidates that left the
list must be exactly the ones you meant to dispose.

**An edit owes the pairs that it made, and no others.** Settle each candidate that the later run has and
the earlier one had not. Those that stood there before belong to whoever takes up that debt: give their
number in your report, and neither settle them in passing nor call the run clean.

The detector's disagreement predicate is deliberately narrow (FAIL versus UNKNOWN);
it separately reports FAIL-versus-PASS blind spots. Its candidates do not establish
runtime reachability or require inventing a cross-flow link.

## E. Optional comment pass and onboarding trim

Perform these only when included in the user's scope. Comment cleanup uses
`lemmi-ai-kit-orchestration:initiative-cleanup` and its comment-pass reference;
report that prerequisite if absent. Retain ownership, invariant, consequence and
non-obvious intent comments. Remove narration only with a source-backed reason.

Run the token check from the project root (paths are root-relative):

```sh
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/verify_no_code_change.py" HEAD src/example.py
```

Missing-at-ref, parse errors and executable-token differences fail the check, and a
file that is not Python is NOT CHECKED with exit 2. It is a token comparison, not
proof of complete runtime equivalence; docstrings can be runtime metadata. Run
project checks appropriate to any edited source.

Before you trim a how-to, count who uses what it teaches: search the code, the scripts and the
other pages for the command, setting or helper it explains. As long as anybody does, a flow document
does not replace it, because a flow says what the program does and not how a person does it.

Before trimming old documentation, map every claim, identifier and number to a
surviving destination or an evidenced retirement. Resolve missing string matches
by concept before treating them as missing knowledge. Preserve untracked work
with a durable backup before removing it. Update inbound links too.

## F. Validate and close

Run these self-checks from any directory; they create disposable fixture projects
and never require the original repository. They start a script of Core: without its folder
they say "Not run" and exit 2:

```sh
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/validate_flow_map.py" --probe-stamps --core-root "${KIT_CORE_PLUGIN_ROOT}"
uv tool run --python "~=3.11" python -B -E "$FLOW_SKILL/scripts/validate_register.py" --probe-stamps --core-root "${KIT_CORE_PLUGIN_ROOT}"
```

Then validate the real document, register and projections. Flow validation succeeds
with exit 0 and no blocking findings; a `[quantifiers]` line is printed without
changing the exit code, so read it, or run `--check quantifiers` to make it block.
Register exit 0 can include informational `[symbols]` notes, which require manual
resolution. Certify exit 0 permits legal subset notes. Nonzero exits are unmet
checks; capture the whole output and preserve the code.

Complete the evidence/coverage self-challenge in the reference. Re-read every
published claim against the final tree. Snapshot the relevant input set before and
after a check and rerun if it changed. A fresh shared-corpus edit can invalidate an
otherwise correct reconciliation within the same session.

Link the map from the README of each module that owns its files, one line naming the map and its
triggers: an agent draws on that README before a task in the module. When the README is outside
the declared output paths, propose the line in the report instead.

Return output paths, pinned revision, evidence limits, actual gate results and
outstanding register IDs. Run Core's post-task-review at every completion event of
mapping work, whatever its size, at the weight its `review_weight.py` prints.
Do not claim a structural pass proves runtime truth, commit/push without user
authorization, or leave actionable findings only in temporary session notes.
