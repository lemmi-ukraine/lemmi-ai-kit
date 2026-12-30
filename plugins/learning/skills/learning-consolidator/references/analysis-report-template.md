# Consolidation Summary Report Template

Use this template for the Phase 7 summary report after all changes are executed.

---

```markdown
## Learning Consolidation Report — {YYYY-MM-DD}

### Overview
- **Entries before:** {N}
- **Entries after:** {N}
- **Entries processed:** {N}
- **Categories with --category filter:** {all | specific category name}

### Actions Taken

| Action | Count | Details |
|--------|-------|---------|
| Promoted to rule | {N} | {list of target files} |
| Updated skill | {N} | {list of skills updated} |
| New skill created | {N} | {list of new skills} |
| Proposed to the kit | {N} | {ids in `.ai/kit-proposals.md`} |
| Promoted to a folder home | {N} | {list of `.claude/rules/` files, module/feature READMEs and nested AGENTS.md files} |
| Promoted to code comment | {N} | {list of `file:line` sites} |
| Merged | {N} entries → {M} merged | — |
| Archived | {N} | {N} stale, {N} superseded, {N} fully covered |
| Kept | {N} | {N} at dwell 1, {N} at dwell 2 (must resolve next run) |

### Rules Added

| Rule | Target | Source Entry |
|------|--------|-------------|
| {rule text summary} | AGENTS.md → {section} | [{date}] {entry title} |
| ... | ... | ... |

### Skills Modified

| Skill | Change | Source Entry |
|-------|--------|-------------|
| {skill-name} | {what was added/changed} | [{date}] {entry title} |
| ... | ... | ... |

### Skills Created

| Skill | Type | Source Entries |
|-------|------|---------------|
| {skill-name} | {task/reference/review/workflow} | {list of source entries} |

### Folder Homes & Code Comments Updated

| Target | Change | Source Entry |
|--------|--------|-------------|
| `.claude/rules/{area}.md` | {rule created / bullet added; its `paths` and the files they list} | [{date}] {entry title} |
| `{module}/README.md` | {bullet added / README created} | [{date}] {entry title} |
| `{path}/{file}.py:{line}` | {invariant comment added} | [{date}] {entry title} |

### Entries Kept (for next review)

| # | Entry Title | Category | Reason |
|---|-------------|----------|--------|
| 1 | [{date}] {title} | {category} | {why it was kept} |
| ... | ... | ... | ... |

### Files Modified

| File | Change |
|------|--------|
| `.ai/learnings/{file}.md`, or the legacy `.ai/learnings.md` (one row per store file the drain changed or deleted) | Removed {N} entries, merged {N} entries |
| `AGENTS.md` | Added {N} rules to {sections} |
| `{name}` skill | {description of change} |
| ... | ... |

### By hand

| File | Paste-ready edit | Why the operator makes it |
|------|------------------|---------------------------|
| `CLAUDE.md` | {the exact line to add, change or remove} | {a change to CLAUDE.md or a harness settings file is the operator's} |

### Recommendations

{Optional section — observations about patterns in the learnings that suggest
broader improvements to the development workflow, skill pipeline, or project structure.
Only include if genuinely insightful observations emerged during analysis.}
```

---

## Usage Notes

- Generate this report at the end of every consolidation run (Phase 7)
- For `--dry-run` mode, present Phase 3 consolidation plan instead of this report
- Keep the report concise — this is a summary, not a detailed analysis
- If no entries were promoted or archived, note this explicitly and suggest reviewing
  the criteria (entries may be too granular or too recent)
