---
name: ai-changelog
user-invocable: false
description: >
  Append structured entries to the AI infrastructure changelog (.ai/ai-changelog.md).
  Tracks skill creation, skill modification, convention changes, rule additions,
  and workflow modifications. Called automatically by other
  skills (skill-creator, learning-consolidator, post-task-review, task-learnings)
  or invoked directly for manual changelog entries. Use when AI infrastructure
  files are created, modified, or removed.
metadata:
  type: task
---

# AI Changelog — Record AI Infrastructure Changes

## When This Skill Activates

Append a changelog entry whenever any of these occur:

- A new skill is created (via skill-creator or skill-creation-workflow)
- An existing skill's SKILL.md or references are modified
- A convention is added or changed in AGENTS.md
- A rule is added to the "Do not" section of AGENTS.md
- A workflow pipeline is changed (new phase, removed phase, reordered)
- CLAUDE.md skill listings are updated
- Learnings are consolidated and promoted to rules or skills
- AI infrastructure files are deleted or deprecated

## Entry Format

Each entry follows this structure. Append under the current date heading in
`.ai/ai-changelog.md`:

```markdown
### {CHANGE-TYPE}: {Short descriptive title}
- **What:** {Concise description of the change}
- **Why:** {Motivation — what problem does this solve or what value does it add}
- **Files:** {Comma-separated list of files created, modified, or deleted}
- **Affected workflows:** {Which workflows or skills are impacted, if any}
```

### Change Type Taxonomy

| Prefix | When to use |
|--------|-------------|
| `SKILL-ADDED` | New skill directory and SKILL.md created |
| `SKILL-MODIFIED` | Existing skill instructions, references, or frontmatter changed |
| `SKILL-REMOVED` | Skill directory deleted or deprecated |
| `CONV-ADDED` | New convention added to AGENTS.md or convention skills |
| `CONV-MODIFIED` | Existing convention changed or clarified |
| `RULE-ADDED` | New entry in AGENTS.md "Do not" section |
| `RULE-MODIFIED` | Existing "Do not" rule changed |
| `WORKFLOW-MODIFIED` | Pipeline phase added, removed, or reordered in a workflow skill |
| `INFRA-ADDED` | New AI infrastructure file (changelog, templates, learnings structure) |
| `INFRA-MODIFIED` | Changes to AI infrastructure files or CLAUDE.md listings |
| `CONSOLIDATION` | Learnings promoted to rules/skills during consolidation, or the operator's answer to an offered drain (`task-learnings`, Step 5). Carries `- **Drained:** N entries`, N being the entries the run removed from the learnings store (0 allowed, and always 0 for an answer); a reader dates the last drain by the newest entry whose N is above 0, and an entry without the line counts as drained |
| `EXPERIMENT-REGISTERED` | A measurement experiment is registered: instrument/baseline built and a prediction staked. MUST pair with a dated, falsifiable `.ai/improvement-hypotheses.md` entry that includes a re-eval date |

## How to Append an Entry

### Step 1: Determine the date heading

Read the first ~30 lines of `.ai/ai-changelog.md` (after the header block) to check
if today's date heading (`## YYYY-MM-DD`) already exists at the top of the entries.

- If it exists: insert the new entry DIRECTLY UNDER the date heading — newest-first *within* the
  day, matching the file's reverse-chronological contract. Do NOT append under the day's last
  entry: a same-day append once landed between a drain entry and the self-review that reviews it,
  and the lint (`check_date_headings`) cannot catch this — it checks heading order, not entry
  order within a heading.
  After inserting, re-read the day's entry titles top-to-bottom and confirm they read newest →
  oldest.
- If it does not exist: add a new date heading immediately after the `---` separator,
  before any existing date headings, then add the entry under it.

**Ordering invariant:** date headings are strictly reverse-chronological — a new/target date
heading must sort ABOVE the current top heading. NEVER append a new heading below existing
headings or at the file end. Appending at the end is how heading disorder and misfiled
entries arise, and unwinding it costs a full-file cleanup pass.

**A misfiled entry is not one defect beside others — it is the defect that HIDES them.** An entry
appended at EOF carries no heading of its own, so it inherits the file's **oldest** heading; the lint
compares headings to each other and there is nothing out of order for it to detect. Worse, where a
validator has an **age-based grandfather clause**, inheriting an old date converts "filed under the
wrong date" into "exempt from validation" — so the entry's *other* defects (missing fields, wrong
vocabulary) go unreported too, and the loudest signal you would have got is silenced by the quietest
mistake. After writing any entry, confirm which heading it actually sits under
(`grep -n '^## \|^### ' .ai/ai-changelog.md | grep -B1 '<your title>'`), not merely that the file
still lints clean.

### Step 2: Write the entry

Use the entry format above. Rules:

- **Be specific** — name the skill, rule, or file that changed; don't say "updated a skill"
- **Include motivation** — the "Why" field is mandatory; it's what makes the changelog useful for learning
- **List all files** — every file created, modified, or deleted in this change
- **Link affected workflows** — if this change affects how other skills or workflows behave, name them
- **One entry per logical change** — if a single task creates a skill AND updates CLAUDE.md, that's one entry with both files listed. A consolidation run is one change too: if it promotes 3 different learnings to 3 different rules, that's one `CONSOLIDATION` entry with a sub-item per promotion (see Grouping Under Consolidation).

### Step 3: Verify (structural, not eyeballed)

After appending, run the data-file lint (`${CLAUDE_PLUGIN_ROOT}` is Core's installed folder, two levels above the folder of this skill's `SKILL.md`;
where the shell does not know the name, write the path itself):

```
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint changelog --project "<absolute project root>"
```

It checks date-heading order, the 12-type taxonomy, required fields, and a `Drained` count
on each `CONSOLIDATION` entry from the oldest marked one on. Fix any finding before moving
on. It also compares the log with git: a day of the last weeks whose commits touch `AGENTS.md` or
`CLAUDE.md`, but without a heading in the log, gets a note, which is no finding. `--project` takes the absolute project root: a relative path resolves inside the plugin,
so the lint exits 2 for a ledger that exists. Fallback only if the lint cannot run: manually
verify the entry is under the correct date heading, headings are reverse-chronological, no
field is missing (on a `CONSOLIDATION` entry, `Drained` too), and no duplicate exists.

**The lint checks the entry's SHAPE. It cannot check whether the entry is TRUE — and that is the
failure this file is most exposed to.**

### Step 3b: Join the claim to its artifact (required for every entry that names files, `CONSOLIDATION` included)

**Verify that each file the entry names changed and holds the described change**, read where the
change is when the check runs. `<base>` is the commit the change started from (when the entry and
its change ride one commit, the `HEAD` before it), and for a consolidation the restore-point commit
of `learning-consolidator` Phase 5: the id the entry cites, or the local branch it names (against that
branch, a kept store file that is not committed yet shows as `D`).

```bash
# Paths: before the commit (the second line lists new files), then after it
git diff --name-status <base>
git status --porcelain --untracked-files=all
git diff --name-status <base> <commit>
# Content, for each addition the entry claims: the working file, the staged copy, the commit
grep -c "<the thing the entry says you added>" <path>
git show :<path> | grep -c "<the thing the entry says you added>"
git show <commit>:<path> | grep -c "<the thing the entry says you added>"
```

A Files token matches any listed path that contains it, since the line also names bare file names
and skills; a token that matches none names a file the change never touched. The listings take no
path, so a learnings file on a consolidation's Files line never goes on a shell line. Never read
`HEAD:<path>` before the commit: it is the file before the change, where new text counts 0 and old
text passes. After the commit, name the commit id, not `HEAD`, which a peer may have moved.

A `0` means the entry is describing a change that does not exist. Fix the code or fix the entry —
do not commit the pair.

**Then read the entry clause by clause.** After the build, and again after every fix round, point
each clause at the line of the changed file that makes it true; a clause with no such line is a
finding. An entry pasted from its plan held three false clauses while the tests passed. In an entry
copied into a second changelog, name the file instead of "this file", read the copy as a reader of
that second file, and carry no count or claim about the first file's structure into it.

**An absence is a claim about the whole tree.** Before an entry says "only in X" or "no Y ships",
search the whole tree at the commit it lands on, with case ignored and every run of whitespace, line
breaks included, folded to one space, after the same pattern has found a copy you know is there, and
claim no more than you searched. One of four such claims in one entry was false: the search was
line-based and minded case.

**Why this step exists.** A changelog entry was written recording an infrastructure fix, under
`INFRA-MODIFIED`, naming the exact file. The prose was accurate about the intent, the entry was
committed, and **the code change never landed**. The grep above returns `0` against the file the
entry names. Fifteen days later the identical, still-unfixed defect blocked the pipeline that the
entry claimed was fixed — and the intervening sessions had read the entry and believed it.

This is the general failure of a completion record: **the record and the artifact were never
joined.** It matters most here because this file is designated as the reconciliation source of
record, so an entry asserting a fix that does not exist is believed by every later reader. A
changelog is a claim about the tree, and an unverified claim in the ledger is worse than no entry —
it actively suppresses the next attempt to fix the thing.

Asking sessions to be careful is exactly what failed. Run the grep.

## Integration Points

This skill is called by other skills at their completion phase. Each caller provides
the change details; this skill only handles formatting and appending.

| Caller | When called | Expected input |
|--------|-------------|----------------|
| `skill-creator` | Phase 5 (Registration) | Skill name, type, location, files created |
| `skill-creation-workflow` | Phase 9 (Present Results) | Skill name, research summary, files created |
| `learning-consolidator` | Phase 7 (Summary Report) | List of all promotions, new skills, rule additions |
| `post-task-review` | Step 8 (Learnings) | Any convention/rule updates made during review |
| `task-learnings` | Step 6 (Update Rules) | Any rule file modifications |

## Grouping Under Consolidation

When `learning-consolidator` triggers multiple changes (e.g., 3 rules promoted, 1 skill
created), group them under a single `CONSOLIDATION` entry with sub-items:

```markdown
### CONSOLIDATION: Weekly learning consolidation (N entries processed)
- **What:**
  - Promoted 3 learnings to AGENTS.md rules (enum handling, async patterns, prompt sanitization)
  - Created `vendor-api-quirks` reference skill from 4 clustered entries
  - Archived 5 stale entries
- **Drained:** 12 entries
- **Why:** Weekly cadence consolidation to keep learnings lean and promote actionable knowledge
- **Files:** AGENTS.md, .claude/skills/vendor-api-quirks/SKILL.md, .ai/learnings/<slug>.md, CLAUDE.md
- **Affected workflows:** None
```

## Calibration Examples

### Good: Single skill creation (SKILL-ADDED)

```markdown
### SKILL-ADDED: ai-changelog internal pipeline skill
- **What:** Created `.claude/skills/ai-changelog/` to track all AI infrastructure changes in a structured changelog
- **Why:** Enable historical tracking and learning from how the AI infrastructure evolves over time
- **Files:** `SKILL.md`, `.ai/ai-changelog.md`, `CLAUDE.md`
- **Affected workflows:** skill-creator, skill-creation-workflow, learning-consolidator, post-task-review, task-learnings
```

### Good: Convention change (CONV-MODIFIED)

```markdown
### CONV-MODIFIED: Clarified enum handling for AI-parsed fields
- **What:** Added guidance to read an enum-typed field of an AI response as `Cls(field).value`, not with `str(field)`
- **Why:** Python 3.11 changed str/Enum behavior; AI may return raw strings that bypass Pydantic coercion
- **Files:** `AGENTS.md`
- **Affected workflows:** None
```

### Bad: What NOT to log

- Fixing a typo in a skill's SKILL.md (too minor — not a behavioral change)
- Adding a routine learnings entry to a file of `.ai/learnings/` (that's task-learnings output, not an infrastructure change)
- Reading or reviewing files without modifying them
- Adding a code feature that doesn't touch AI infrastructure files

## Type Taxonomy Lock

The 12 change types above are a closed set (11 original plus `EXPERIMENT-REGISTERED`, which
carries the pairing rule stated in its table row). Do NOT introduce new prefixes — they cover
all AI infrastructure changes in this project. If a change does not fit any existing type,
it likely should not be logged. If you genuinely believe a new type is needed, flag it to
the user for approval before using it.

## File Size Management

The changelog is append-only and will grow over time. At the expected rate of ~10-20
entries per month, the file will reach ~200-500 lines in the first year. This is manageable.

When the file exceeds **500 entries**, archive older entries:
1. Move all entries older than 12 months to `.ai/ai-changelog-archive-YYYY.md`
2. Keep the header and last 12 months of entries in `.ai/ai-changelog.md`
3. Add a note at the bottom: `> Older entries archived in ai-changelog-archive-YYYY.md`

Do not prune or rotate before 500 entries — premature archival reduces the changelog's
value as a learning resource.

## Anti-Patterns

- Do NOT log routine task completions — only AI infrastructure changes
- Do NOT log code changes (bug fixes, features) unless they modify AI infrastructure files
- Do NOT create entries for reading or reviewing files without modifying them
- Do NOT duplicate information already in git commit messages — the changelog captures the "why" and impact, not the diff
- Do NOT backfill historical entries — start tracking from the date the changelog was created
- Do NOT log changes to product prompt content (e.g., files under `prompts/**`) — those are AI *product*
  content, not AI *development* infrastructure. A prompt change's record is its `.specs/<task>/`
  research + spec; it does NOT belong in `.ai/ai-changelog.md` or `.ai/improvement-hypotheses.md`.
