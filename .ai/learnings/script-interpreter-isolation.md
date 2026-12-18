## Common Pitfalls

### [2026-12-18] An inventory of how the kit starts Python, taken by grepping the old command text, missed three starts that the cold read found
- **Context**: script-interpreter-isolation: the spec's scope was the 131 lines `git grep -l "uv run --no-project python" -- plugins` printed, the 8 hooks and the server. The branch's cold read (its F1 and F3) found three more starts that a project still chose, none of them raised by the earlier reviews or the build notes, which it searched: the flow helper's `uv run --script` start, which read a `PYTHONPATH`; the flow validators' `sys.executable -B` probe children, which read it too (54 and 33 marks); and six skill test modules whose usage text printed `uv run python -B -m pytest`, which ran a planted `.venv`. They cost fix round 3 (7 commits) and a further round of four findings on its result.
- **Finding**: A grep for the old string finds only the starts written in that string. A start written another way (a `sys.executable` child, `uv run --script`, `-m pytest` with no `--no-project`) carries the same exposure and matches nothing. The kit already enumerates its process starts mechanically: `tests/test_program_lookup.py` walks every shipped script's `subprocess` calls by AST, and its ALLOWLIST names the starts it cannot prove (`_bounded_run`, `probe_checker._run`).
- **Impact**: For a change to how the kit starts a program, build the inventory from the mechanism, not the old text: the starts `tests/test_program_lookup.py` walks, `git grep -n 'sys.executable' -- plugins`, every `-m pytest` line under `plugins/`, and the printed lines. Write the inventory into the spec's scope with the command that produced each part, and give each start a test or a named Out-of-scope line before the first review.
- **Category**: pitfall
- **Entity**: LAK-S043, LAK-S008, cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_program_lookup.py
- **Scope**: durable

### [2026-12-18] A sync note written early in a branch goes stale when a later fix round changes the same upstream-origin skill, and a range-wide check cannot see it
- **Context**: script-interpreter-isolation: `docs/upstream-sync.toml` gained dated `Local override, 2026-12-18` notes for the 10 touched upstream-origin skills at 84f74f5f. Fix round 3 (9c99d1d0, 24abd3bb) then changed `flow-mapping` (the helper's start drops the `PYTHON*` variables; the validators' probe children take `-E`) and `session-retrospective` (three test modules' printed pytest line; the extractor test's `src/` import path), and neither note was extended. The completion review found it (its R1); every gate was green.
- **Finding**: The check the earlier lesson proposes, "a commit range changes an upstream-origin skill's files without changing that skill's row", passes this branch: the row did change in the range, before the later change. What goes stale is the note's content after its last edit. 2 of the 10 notes were stale after one fix round; tests hold both changes, so a sync that dropped them would turn the suite red, but the note is what tells the syncing session to re-apply them.
- **Impact**: A fix round that touches a skill whose row is `upstream-origin` extends that row's note in the same round, and its reviewer runs `git log -1 --format=%h -- docs/upstream-sync.toml` and `git diff --name-only <that commit> <tip> -- plugins/*/skills/<skill>/` for each such skill. The mechanical form compares each skill's last file change with the last change to its row, not one range against the other.
- **Category**: pitfall
- **Entity**: LAK-S043, LAK-S008
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: docs/upstream-sync.toml
- **Scope**: durable
- **Repeats**: .ai/learnings/close-line-lessons-note.md: A fix to an upstream-origin skill reached review without its sync note or changelog entries while every gate was green
