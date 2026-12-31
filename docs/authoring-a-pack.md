# Authoring a pack

A **pack** is a plugin: its own directory under `plugins/`, its own manifest for
each host, its own `skills/` tree. Every pack of the kit has this shape.

This document is the **mechanics** — the command, the files, the verification.
Two policy questions are settled elsewhere and are not restated here, because a
rule written down twice drifts:

- **Should this be a pack at all?** Almost always no.
  [You probably do not need to author a pack](adoption-guide.md#2-you-probably-do-not-need-to-author-a-pack).
  Most people reaching for one want a `### Project rules` section in their own
  repository, which costs nothing and ships nothing.
- **Naming, authorship, and what a merge does and does not certify.**
  [CONTRIBUTING.md, Contributing a pack](../CONTRIBUTING.md#contributing-a-pack).
  Open a pack-contribution issue before writing one.

## 1. Scaffold it

```sh
PYTHONDONTWRITEBYTECODE=1 uv run python -B -m lemmi_ai_kit new-pack rust --skill rust-conventions
```

Four files, in `plugins/rust/`:

```
plugins/rust/.claude-plugin/plugin.json
plugins/rust/.codex-plugin/plugin.json
plugins/rust/README.md
plugins/rust/skills/rust-conventions/SKILL.md
```

The pack's `README.md` is written from the template's `PACK_README.md`: the suite
requires the file in every pack, and the template's own `README.md` documents the
template and is not copied.

Add `--dry-run` to see that list without writing it. `--help` shows the rest;
the two that matter are `--plugin-name` and `--author`, and **a pack this
repository's owner did not write needs both** — the plugin name and the `author`
field are the only provenance an adopter has, per CONTRIBUTING.md.

Everything else is derived from `pyproject.toml`: version, repository, license,
and the author when you do not override it. Those are derived rather than asked
for because the suite asserts each of them against `pyproject.toml` or `LICENSE`,
so a value typed into the template would be a test failure waiting on the next
release bump. The full placeholder table is in
[`plugins/_template/README.md`](../plugins/_template/README.md).

**`--skill` takes one name and is not repeatable.** It names the pack's *first*
skill. A multi-skill pack is one `new-pack` run plus a directory per additional
skill, each registered by hand in step 4 below — there is no repeat form, and
passing `--skill` twice is refused with exit 2. `--author` is a bare string
(`--author "Some Team"`), paired with `--author-url`.

**Keep the pack name to 15 letters.** `new-pack` takes a longer one, but the process map's
command in step 4 stops on it: the map gives the pack's name a column of that width. Choose a
shorter name, or raise `_LABEL_WIDTH` in `tests/process_map.py`, which widens that column in
every box of the map.

### What the two manifests actually contain

You will read both files in step 1 of registration, and they do **not** share a
schema — so here they are rather than a pointer to them.

`plugins/<pack>/.claude-plugin/plugin.json` — the common identity keys and
`skills` as an **array**:

```json
{
  "name": "...", "displayName": "...", "version": "...", "description": "...",
  "author": { "name": "...", "url": "..." },
  "repository": "...", "license": "...",
  "keywords": ["claude-code", "codex", "agent-skills", "<the pack's own terms>"],
  "skills": ["./skills/"]
}
```

`keywords` are Claude Code's discovery tags; give both manifests the same list and the same
`description`, and state no count in either (`tests/test_readme_counts.py`).

A workflow pack that requires Core also declares a versioned dependency in
this manifest, for example
`"dependencies": [{"name": "lemmi-ai-kit-core", "version": ">=0.2.0"}]`.
Skill Authoring (`>=0.2.0`), Orchestration and Prior Art (both `>=1.4.0`) are
the current examples. Research and Python have no such dependency. Fresh Claude
installs of Orchestration or Skill Authoring installed Core automatically in the
2026-09-14 local check. Tell existing Core users to update to the version the
range names, or newer, first. Codex users must add or refresh Core before
installing a dependent pack.

`plugins/<pack>/.codex-plugin/plugin.json` — same identity keys and `keywords`, then two
things this repository's Claude manifests do not carry: `homepage` and an `interface` block.
`skills` here is a **bare string, not an array** — the one difference that will not
announce itself:

```json
{
  "name": "...", "version": "...", "description": "...",
  "author": { "name": "...", "url": "..." },
  "homepage": "...", "repository": "...", "license": "...",
  "keywords": ["claude-code", "codex", "agent-skills", "<the pack's own terms>"],
  "skills": "./skills/",
  "interface": {
    "displayName": "...", "shortDescription": "...", "longDescription": "...",
    "developerName": "...", "category": "Developer Tools",
    "capabilities": ["Interactive"], "websiteURL": "...",
    "defaultPrompt": ["...", "..."]
  }
}
```

`new-pack` fills every one of these from the template. They are written out here
because the failure mode is editing them later — by hand, from memory of the other
host's shape.

## 2. Register it — the edits `new-pack` does not make

The command prints steps 1 to 9 of this list and performs none of them; step 10 is one it
does not print. That is deliberate: adding a
plugin to a published marketplace listing is a decision somebody reviews, not a side
effect of scaffolding. The pack's own `README.md`, which the suite also requires, is
not on the list because `new-pack` writes that one itself (§1). **A pack is not real
until every step that applies to it is done**; until then it is a directory the
tooling cannot see.

| # | File | What to add |
|---|---|---|
| 1 | `.claude-plugin/marketplace.json` | an entry with `"source": "./plugins/<pack>"` — a bare string |
| 2 | `.agents/plugins/marketplace.json` | the same pack with `"source": {"source": "local", "path": "./plugins/<pack>"}`, plus `policy` and `category` |
| 3 | `plugins/core/src/lemmi_ai_kit/manifest.py` | the pack name in `Pack`, `PACKS` and `PACK_PLUGIN_NAMES`; and the pack's **profile**, which is its own name, in `PROFILES` (`pack_for_profile()` needs no edit) |
| 4 | `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` | one `[[skills]]` entry per skill, each with `name`, `id` (the next free `LAK-S` number, never reused), `aliases` (a list, empty for a new skill), the profile from step 3, `phase` (one of the `[[phases]]` ids; a workflow also gets `runs`), `invocation` and `summary`; then run `uv run python -B tests/process_map.py`, which puts the skills on the process map, `docs/process-map.md` |
| 5 | `docs/upstream-sync.toml` | one row per skill, **sorted by name**, each with an explicit `upstream` (`""` when there is no counterpart) and a `direction` (`"kit-origin"` when `upstream` is empty) |
| 6 | `README.md` | the skill counts |
| 7 | `tests/test_upstream_sync.py` | each `kit-origin` skill: one line in the pinned set of `test_the_kit_origin_set_is_the_measured_one` |
| 8 | `plugins/<pack>/.claude-plugin/plugin.json` and `tests/test_plugin.py` | only for a pack that needs Core: its `dependencies` entry, as skill-authoring's manifest has it, and the pack in the set of `test_claude_native_pack_dependencies` |
| 9 | `plugins/core/.claude-plugin/plugin.json` and `plugins/core/.codex-plugin/plugin.json` | a restamp: steps 3 and 4 change Core's payload, and `publish-check` blocks until both manifests carry one new version |
| 10 | `pyproject.toml` | only for a pack that ships Python scripts: `plugins/<pack>/skills` in `[tool.basedpyright] include`, as `plugins/prior-art/skills` is; `tests/test_type_check_surface.py` fails on a tracked Python file that no list covers. It is outside every pack's payload, so it needs no restamp |

Five of these have a trap that costs a debugging cycle if you meet it cold, and
each was met rather than imagined:

- **Step 3's `PROFILES` is separate from `PACKS`.** A profile missing from it makes
  `load_manifest()` reject the skill entry you just added in step 4 — with an error
  about the profile, not about the pack. `pack_for_profile()` needs no edit: it
  accepts any profile that is a pack.
- **Step 5's rows must be sorted**, and `upstream` is required rather than
  optional. The record refuses an unsorted table on the grounds that it makes
  every future diff unreviewable, and refuses a missing `upstream` because an
  absent field cannot be told from an unanswered question.
- **Step 7 is a chokepoint by design, not an oversight.** A **kit-origin** skill is
  one this repository wrote, as opposed to one carried in from the upstream project
  the kit was extracted from — that is what step 5's `upstream` field records, and
  `upstream = ""` is what makes a skill kit-origin. A pack you author is kit-origin
  by definition, so **step 7 applies to every skill in it.** The `kit-origin` set is
  pinned as a literal so that a future edit quietly flipping a direction has to
  argue with a test. A genuinely new kit-origin skill costs one deliberate line.
- **Step 8's two edits stand or fall together.** `test_claude_native_pack_dependencies`
  asserts that the packs in its set declare Core in `dependencies` and no other pack
  does: a pack that declares it and is not in the set fails, and so does a pack that
  is in the set and does not declare it. A pack that does not need Core makes neither
  edit.
- **Step 9 is a restamp, and it comes last.** Steps 3 and 4 edit files inside Core's
  payload, so `publish-check`, a CI gate, blocks a registered pack that passes
  `pytest` until both of Core's manifests carry one new version, written in one
  commit after the last edit to Core's payload: a new build suffix on the same
  release, `<release>+codex.<UTC time>`.

**When several builders write one pack, register it first.** Land one commit with the steps
above that apply, the pack's `README.md` and a stub `SKILL.md` per skill, and start each builder
from it: a pack folder missing from `PACKS` turns two tests red (`tests/test_registry_ids.py` and
`tests/test_content_safety.py`); in a registered pack a skill folder with no row, or a row with no
folder, makes `load_manifest()` raise and much of the suite fail; and without the README
`tests/test_pack_isolation.py` stays red. Step 9 waits for the batch's last commit, so expect
`publish-check` to block until then.
A link to a sibling skill's file that is not written yet goes in a file under `references/`,
never in `SKILL.md`, where `audit-skills` reports it as MAJOR in each builder's own worktree:
two of six builders dropped links the design asked for. On the integrated tree
`tests/test_pack_isolation.py` reads the reference files too, and so shows whether the builders
used the design's file names.

The registration files are the reason there is no `--register` flag. Each is a
place a reviewer looks; automating them would move the decision to the moment
somebody was scaffolding rather than the moment somebody was reviewing.

## 3. Verify it

```sh
PYTHONDONTWRITEBYTECODE=1 uv run pytest
PYTHONDONTWRITEBYTECODE=1 uv run python -B -m lemmi_ai_kit audit-skills --fail-on major
PYTHONDONTWRITEBYTECODE=1 uv run python -B -m lemmi_ai_kit publish-check
```

`pytest` is the check that matters — it is what tells you the pack is real rather
than merely present. `audit-skills` holds the new skills to the fleet's rules
(frontmatter, the 500-line cap, resolvable links). Under `--fail-on`, a run that
found no skill folder to audit exits 2 (could not measure), unless a finding at
the threshold has already made it exit 1. Both it and `publish-check` walk the
registered packs only, so before §2 is done they exit 0 without reading yours:
check that the `skill fleet audit:` line names `plugins/<pack>/skills` before you
read the 0 as a pass. `tests/test_registry_ids.py` and
`tests/test_content_safety.py` are the two that notice an unregistered folder.
`publish-check` refuses while
the payload carries anything git does not track, and your new pack is now part of
that payload.

**Use `-B` for every command that touches this package, not just this one.** Any
import of `lemmi_ai_kit` writes `__pycache__/*.pyc` under `plugins/core/src/` —
which is untracked bytecode inside the payload, exactly what `publish-check`
refuses on. Measured: a bare `python -c "import lemmi_ai_kit"` run from *outside*
the repository still deposited a `.pyc` inside it. So an author who follows steps 1
and 2 without `-B` poisons the check before ever reaching step 3, and the failure
names files they never wrote. `PYTHONDONTWRITEBYTECODE=1` in your shell does the
same job for a whole session.

### Three pack enumerations were hardcoded. All three are now derived.

Measured 2026-08-24 by generating `plugins/rust` and registering it in a throwaway
clone. Two of them failed **by construction** — no correct third pack could satisfy
either — and a third failed more quietly. All three were fixed in `671ee40b`, so
**you should not need to touch them.** They are kept here because the shape recurs
and the next one will look just like them:

| Was | Failed how |
|---|---|
| `tests/test_plugin.py` asserted a sentinel skill per existing pack | A third pack ships neither, so its author met a red suite for a reason unrelated to their work |
| `tests/test_publish.py` wrote out the payload pair | The very next test in the same file already derived it from `PACKS`, so the literal added no coverage and cost every future pack a red suite |
| `tests/test_readme_counts.py` hand-listed six manifest paths | Quieter and worse: it did not fail a new pack, it silently **stopped checking** one |

The fix in every case was derivation from `PACKS` or from what the marketplaces
declare — the pattern `tests/test_license.py` and `publish.payload_roots()` already
used. **If your pack makes a test fail for a reason that has nothing to do with your
pack, suspect a hardcoded enumeration before you suspect your work.**

**Establish your own baseline before you start** — run `pytest` on a clean checkout
and write the number down: a figure printed in a guide rots on the next test anyone
adds.
Measured on 2026-12-10 at `fd67fe4`: a pack registered by exactly the steps `new-pack` prints, with
the README it writes, left the full suite with 0 failures, `publish-check` passed and
`audit-skills --fail-on major` reported 0 findings.

## 4. What goes in the pack

The template's example skill is a skeleton with `TODO` markers, and the skeleton
encodes one rule worth repeating: **a core skill must never name a skill in your
language pack.** Core routes by role — "the installed coding-conventions skill" — so a
project that installs a different language pack still resolves. This is enforced;
`tests/test_pack_boundaries.py` fails a core asset that hardcodes a pack skill's
name.

Core may name a skill of the kit's own workflow packs, such as Planning or QA, with its full
name, because such a pack can be off: the text then says what happens without it. No pack links
into another pack's folder. It names the page, `references/x.md` in the `y` skill, and a page or
script that two packs need lives in Core; `tests/test_pack_links.py` fails otherwise.

The reverse direction is fine for packs that require Core: their skills may
name core skills. Keep a standalone Research or Python skill independent of
Core unless you deliberately add and document a Core dependency.

**Outside Core, a pack's root holds `.claude-plugin/`, `.codex-plugin/`, `README.md` and
`skills/`, beside them at most `evals/` with the trigger tests of its skills, and nothing else.**
`tests/test_pack_isolation.py` refuses hooks (but for those of Orchestration, which it names), agent
definitions, `src/` and an MCP configuration there, although a plugin can carry them, as
[CONTRIBUTING.md](../CONTRIBUTING.md#contributing-a-pack) warns. So a workflow pack starts
general-purpose sub-agents and gives each one its `SKILL.md`, pasted or pointed at. Read this
limit before you approve the pack's design. A pack declares at most one dependency, Core. Give
its skills names of two words or more: a second one-word name beside `orchestrate` fails
`tests/test_doc_references.py`. `new-pack` writes a conventions pack's text, so a workflow
pack rewrites the description, the keywords, `defaultPrompt` and the skill's "Not this pack's
job" section, which gives workflow to Core.

A script a skill ships is printed in the form `tests/script_form.py` holds,
`uv tool run --python "~=3.11" python -B -E "<script path>"`; see "Adding a skill" in
[CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-skill) for its tests' pytest line.

### The `SKILL.md` frontmatter contract

`audit-skills` checks these, and §3's `--fail-on major` is what turns them into a
gate, except that a pack of two or more skills that all lack a type passes with one
NOTE. The template's skeleton already satisfies every one; this is the list so a
failure is readable rather than a surprise.

| Rule | Failure if broken |
|---|---|
| Opening **and** closing `---` delimiters | frontmatter unparseable — and the body then loads with *empty* metadata, so `/name` still works while auto-matching dies silently |
| `name` equals the skill's **directory** name | name/directory mismatch |
| `name` matches `^[a-z0-9]+(-[a-z0-9]+)*$` | charset or length violation |
| `description` ≤ **1024** characters | over the per-skill spec cap; rejected |
| `description` + `when_to_use` ≤ **1536** | over the listing cap — silently truncated in the menu, which is why it is checked |
| `metadata.type` ∈ `reference · review · task · workflow` | missing or unknown type |
| `SKILL.md` ≤ **500** lines | past this, detail belongs in `references/` |

### A profile identifies its native pack

Step 3 of registration asks for a **profile**. The manifest records a skill's
profile and `pack_for_profile()` resolves it to the native plugin that ships the
skill. The approved families map one-to-one: each profile has its pack's name. Keep this mapping explicit so
the manifest remains the source of truth for skill ownership.

For a new pack, **add one profile named after your pack** to `PROFILES`:
`pack_for_profile()` accepts any profile that is a pack, so it needs no edit.
Unknown profiles must fail validation; do not let them fall through to Core.

This kit now permits shared workflow families as well as language conventions
packs. A proposed family should have a clear optional capability and a native
installation boundary. Keep framework rules in project-owned files unless reuse
across repositories justifies a pack; settle that scope in the contribution issue
before registration. Rules that one team or one company shares do not go in a pack:
[the adoption guide](adoption-guide.md#2-you-probably-do-not-need-to-author-a-pack)
names the place for each. Python's auto-loaded conventions remain optional and do
not require Core.
