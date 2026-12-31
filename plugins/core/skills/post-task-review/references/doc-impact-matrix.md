# Documentation Impact Matrix

> **A sample.** The paths and docs below are one backend's layout. Where the project keeps its own
> code-to-docs matrix, the project's own matrix replaces this one; copy the shape, not the paths.
> So a kit change that relies on this sample to route review work reaches only projects with no
> matrix of their own: tell the others to add the same row, and condition its acceptance on which
> matrix the project uses.

**Your own table is read by a script** (`_matrix_rows()` in `scripts/review_core.py`, given with `--matrix`), so write it in this form:

- Each table opens with a heading row whose first cell begins with `Code path`. The first cell of a row holds real paths, written from
  the repository's top folder, each in code marks, and nothing else in code marks; a folder ends in `/` and stands for all below it. What is not a path is plain words. A `*` is no
  pattern here.
- A name in braces stands for any one folder or name: `src/{feature}/`. The script prints the page of such a row with its braces and never
  asks whether that page is there, so the row lists the folders that have none: `src/{feature}/README.md`, none for billing.
- A row goes out in the change that deletes its code.
- A page about the seam between two parts gets a row without a path: the events after which it is read ("a new message between orders
  and billing"). The script counts it as an event row, judged by hand.

## Code Path to Documentation Mapping

Use this matrix to determine which documentation files to check when code in a given path changes.

### Backend Feature Code

| Code Path Changed | Check These Docs |
|-------------------|-----------------|
| `backend/app/features/{feature}/` (any file) | `backend/app/features/{feature}/README.md` |
| `backend/app/features/{feature}/api/routes.py` | `docs/onboarding/{feature}/` FLOW docs, and the request collection where AGENTS.md records one ([human-docs.md](human-docs.md#request-collections)) |
| `backend/app/features/{feature}/storage/entities/` | `docs/onboarding/{feature}/` data model sections |
| `backend/app/features/{feature}/services/` | `docs/onboarding/{feature}/` service docs |
| New feature created | Must create `backend/app/features/{feature}/README.md` |

### Backend Core Code

| Code Path Changed | Check These Docs |
|-------------------|-----------------|
| `backend/app/core/auth/` | `backend/app/core/auth/README.md`, related `docs/onboarding/` connection/auth docs |
| `backend/app/core/http/` | `backend/app/core/http/README.md` |
| `backend/app/core/ai/` | `backend/app/core/ai/README.md`, related `docs/onboarding/` AI-provider integration docs |
| `backend/app/core/usage_limits/` | `backend/app/core/usage_limits/README.md` |
| `backend/app/core/prompts/` | `backend/app/core/prompts/README.md` |
| `backend/app/core/websocket/` | Related `docs/onboarding/` connection docs and `FLOW-` sequence docs |
| `backend/app/core/jobs/` | Related FLOW docs that reference job processing |

### Backend Services (Cross-Cutting)

| Code Path Changed | Check These Docs |
|-------------------|-----------------|
| `backend/app/services/` (cross-cutting session/service modules) | Related `docs/onboarding/` docs and `FLOW-` sequence docs (e.g., session lifecycle, initialization flows) |
| `backend/app/api/` | The system overview doc in `docs/onboarding/`, and the request collection where AGENTS.md records one ([human-docs.md](human-docs.md#request-collections)) |

### Database and Migrations

| Code Path Changed | Check These Docs |
|-------------------|-----------------|
| `backend/app/storage/migrations/` | The data-services doc in `docs/onboarding/` |
| New entity or enum | Feature-specific onboarding data model sections |

### Testing

| Code Path Changed | Check These Docs |
|-------------------|-----------------|
| `tests/` (conventions changed) | `tests/README.md`, `tests/conventions.md` |
| New test patterns introduced | `tests/conventions.md` |

### AI Infrastructure

| Code Path Changed | Check These Docs |
|-------------------|-----------------|
| `.claude/skills/` | `CLAUDE.md` skills index |
| `.claude/skills/{skill}/SKILL.md` (its description) | that skill's line in the `CLAUDE.md` index and in every other list of skills |
| `.claude/skills/{skill}/scripts/`, `.claude/skills/{skill}/references/` (a new file) | the pages that must name it: that skill's `SKILL.md`, and each page with the step it serves |
| `.ai/` | `AGENTS.md` (if workflow sections affected) |
| `AGENTS.md` | `CLAUDE.md` (if structure changed) |

## Decision Tree: Does This Change Need a Doc Update?

```
Did you create a new feature?
  └─ YES → Create feature README.md → check if onboarding docs needed
  └─ NO ↓

Did you change an API endpoint (add/modify/remove)?
  └─ YES → Check FLOW docs, feature README, and the request collection where AGENTS.md
           records one (human-docs.md, "Request collections")
  └─ NO ↓

Did you change database schema?
  └─ YES → Check data model sections in onboarding docs
  └─ NO ↓

Did you change core infrastructure (auth, websocket, AI, HTTP)?
  └─ YES → Check core module README and related onboarding docs
  └─ NO ↓

Did you change testing conventions?
  └─ YES → Check tests/README.md and tests/conventions.md
  └─ NO ↓

Did you change only internal service logic with no external behavior change?
  └─ YES → No doc update needed
  └─ NO → Check the matrix above for the specific path
```

## Examples

### Changes That NEED Doc Updates

- Added a new WebSocket event type → update FLOW docs
- Changed the authentication flow → update auth README and onboarding
- Added a new API endpoint → update feature README, and add its request where AGENTS.md records a request collection ([human-docs.md](human-docs.md#request-collections))
- Changed job processing behavior → update relevant FLOW docs
- Created a new feature → create feature README

### Changes That DON'T Need Doc Updates

- Refactored internal service method (same external behavior)
- Fixed a bug that docs never described
- Added logging or metrics
- Changed test implementation (not conventions)
- Updated dependencies in pyproject.toml

## Before asking to push a docs change

- Check every sentence about what a skill does against that skill's description and its "Do not
  activate for" list, and give the change one cold read with a claims-checked table: a docs change
  that every gate passed carried six false or missing statements, one a README promise the skill's
  own list contradicts.
- Try a how-to with several packs, another scope, ignored files and a project file its owner has edited, not
  only in a bare project, and ask what each step can lose, switch off or publish: two how-to texts tried in a
  bare project held 9 of the 24 Majors found in ten specs. Run a git recipe in each layout a reader's
  repository can have (setup in one commit, before the first one, in pieces, an ignored folder, a file older
  than the setup, a refresh from an older version), and write which it needs and what to do in the others:
  one that finds a commit through a file's history gave three wrong answers in a row. For a page of many
  commands, keep a script that reads the harmless ones out of the text and runs them in a scratch project.
- A page for newcomers is tried once from an empty folder, by somebody without the kit, or the report says that
  nobody did. A session stands in for a person only when it has none of the kit's skills and rules.
- Sweep the added lines for number words as well as digits: count guards match digits, so "three
  hooks" passes every gate. Restate a fact one document guards without its count in another, or
  point to the guarded one.
- Before a fix deletes a warning, write down each reading of its words, run each on the patched tree, and
  keep the warning for every reading that still holds: "another `--base`" meant a second one, which the
  fix refused, and a different one, which still switched the check off.
- Where a doc quotes a rule or a command from a file that is still changing, check the quotes with a
  script, because a re-read confirms what it expects: the script finds each quoted clause in the source's
  newest commit and in the doc, with one altered clause as the control. Quote a printed line whole and
  compare it with the script's output as a whole line, because a clause search passes one cut short, and
  say what to do about any instruction in it that the doc overrides. Compare each command the doc writes
  out with the one the source prints, and name the commit the quote was read at.
