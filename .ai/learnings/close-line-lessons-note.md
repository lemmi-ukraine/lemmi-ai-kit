## Common Pitfalls

### [2026-12-16] A task path typed in the wrong case reads clean on a case-insensitive disk, so the close line says yes with the file uncommitted
- **Context**: close-line-lessons-note, the independent review: a hand reproduction in a scratch repository on the Mac's case-insensitive volume, with the old (64433af8) and the new `close_state.py` alike.
- **Finding**: `classify_paths` refuses a task path that matches nothing by asking `Path.exists()`, which ignores case on macOS and Windows volumes, while `git status -- <path>` matches a pathspec by case even with `core.ignorecase=true`. So `--paths Task.py` for a changed `task.py` passes the guard and git lists nothing: "Safe to close: yes". The guard exists for exactly a mistyped path that reads clean, and the case slips past it. It predates the lessons-path fix.
- **Impact**: Decide whether a task path exists from git's own spelling (`git ls-files --error-unmatch` for tracked files, `git ls-files --others --exclude-standard` for untracked ones), not from the disk, and add a mis-cased case to `tests/test_close_state.py` that is red on a case-insensitive run first. Until then, copy task paths from `git status`, never type them.
- **Category**: pitfall
- **Entity**: post-task-review
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/close_state.py:classify_paths
- **Scope**: durable

### [2026-12-16] A fix to an upstream-origin skill reached review without its sync note or changelog entries while every gate was green
- **Context**: close-line-lessons-note: the builder's fix (b9a3209e) and stamp (d75179d7) to `post-task-review`, whose row in `docs/upstream-sync.toml` is `upstream-origin`; all 8 gates passed and the push scan was clean, and the review added the note, both changelog entries and the hypothesis.
- **Finding**: `docs/working-on-the-kit.md` (Syncing from upstream) requires a dated `Local override` note on the skill's row in the same change, and says no test enforces it; the landing order puts the ledgers and the sync record before the stamp. A brief that names the fix, the stamp and the gates but not the landing set gets exactly those, and a green gate run says nothing about the missing records. Without the note, the next upstream sync silently drops the fix.
- **Impact**: The prose rule has now missed twice (the three-skill build the guide records, and this one), so make it mechanical: a check that fails when a commit range changes an upstream-origin skill's files without changing that skill's row in `docs/upstream-sync.toml`. Until it exists, a builder brief lists the landing set by name (CHANGELOG.md, `.ai/ai-changelog.md`, the hypothesis when the change is behavioral, the sync note, then the stamp), and a reviewer runs `git diff --name-only <base> -- docs/upstream-sync.toml CHANGELOG.md` before reading the gates.
- **Category**: pitfall
- **Entity**: post-task-review
- **Enforce-via**: test
- **Verify-at**: docs/upstream-sync.toml
- **Scope**: durable
