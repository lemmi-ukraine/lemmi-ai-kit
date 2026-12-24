## Common Pitfalls

### [2026-12-23] `git stash push -- <path>` writes no HEAD reflog entry, so a check that dates work by the HEAD reflog misses work put aside by path
- **Context**: nested-repository-weight-check: `review_weight.py check` dated the work in a repository by its HEAD reflog and its uncommitted files; the patch review stashed one edited file by path.
- **Finding**: a plain `git stash` resets HEAD and leaves a reflog entry; `git stash push -- <path>` leaves none (1 entry before and after, git 2.54.0), the tree is clean again, and the work sits in the stash list alone, so the check printed `light`. The stash list belongs to the repository: every linked worktree prints the same one, so a check built on it names them all.
- **Impact**: a check that asks "was there work here since T" reads `git stash list --since=@<T>` beside the HEAD reflog and git status, and its tests plant the by-path form, not only the plain one.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py `worked_on`
- **Scope**: durable

### [2026-12-23] In a folder whose `.git` folder is broken, git can answer for the repository around it with exit 0, so resolve that folder's own `.git` first
- **Context**: nested-repository-weight-check: the prototype asked each folder inside a workspace which repository it belongs to and skipped the ones the record already held.
- **Finding**: when the `.git` folder is empty, holds no HEAD or is closed to the user, `git rev-parse --show-toplevel` climbs and prints the outer repository, exit 0; over a `.git` file that is empty or points nowhere, or a config git cannot parse, it fails, exit 128 (git 2.54.0). The prototype read a service with no HEAD as already known and printed `light` for it. `git rev-parse --resolve-git-dir <folder>/.git` never climbs: it exits 128 for each of these but the config, where it exits 0 and the next git call fails.
- **Impact**: before any other git call in a folder that should be a repository of its own, run `rev-parse --resolve-git-dir` on its `.git`, and treat a failure as "could not measure", never as the outer repository.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_review_weight.py `test_an_unrecorded_repository_git_cannot_read_is_never_light`
- **Scope**: durable

### [2026-12-23] `git worktree list` names the main worktree from the git folder's path, which for a git folder kept elsewhere is not where the files are
- **Context**: nested-repository-weight-check: `check` walks `git worktree list` in each repository it finds and judges every path the list prints.
- **Finding**: git derives the main worktree's path from the git folder. For a repository whose `.git` is a link or a `gitdir:` file to `<elsewhere>/.git`, the list names `<elsewhere>`, a folder that may hold no files; for a submodule it names the git folder itself. The check judged that folder and never the one with the files, so an edit there read `light`. The first test covered a git folder named `kept` and missed the one named `.git`.
- **Impact**: when the listed main path is the git folder, or `<path>/.git` is, and the folder you came from is no linked worktree, judge the folder you came from; test a submodule, a git folder under another name and one named `.git`, each with an edit.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py `unrecorded_work`
- **Scope**: durable

### [2026-12-23] A commit hook hands every git call the commit's own index, so a script that reads another repository from a hook must drop `GIT_INDEX_FILE` as well as `GIT_DIR`
- **Context**: nested-repository-weight-check: `review_weight.py check` run from a real `pre-commit` hook over a workspace whose inner repository nobody had touched.
- **Finding**: `git commit -a` and `git commit -- <path>` set `GIT_INDEX_FILE` to an absolute temporary index, while a plain commit in a main worktree sets the relative `.git/index`, so the same script works under one form and reads the wrong index under the other two: `git status` in the inner repository failed with "unable to read <sha>" or listed files that had not changed. With this one variable left in, 40 of 60 hook cases gave another verdict than outside the hook. A fixture whose two repositories hold the same files hides it from the check: git status there then lists only the few paths in which the two differ, none of them newer than the start.
- **Impact**: a script that runs git in a repository it was not started in removes `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` and `GIT_INDEX_FILE` from git's environment; test it from a real hook under all three commit forms, with different files in the two repositories.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py `PINNED`
- **Scope**: durable

### [2026-12-23] `git ls-files -oi` with one path deep inside a git-ignored repository fails, and a fix tried one level down left the usual deeper path broken
- **Context**: nested-repository-weight-check: `review_core.py --roots <path>` ended in a traceback for a path in a repository inside this one; the first fix round closed one of the two listings that take the path.
- **Finding**: with a single pathspec two or more levels below the root of a repository in a git-ignored folder, `git ls-files --others --ignored --exclude-standard` exits 128 with "internal error - directory entry not superset of prefix", with and without `--directory` (git 2.54.0). One level down it passes without `--directory`, unless the path ends in a slash, and with it fails when the ignored folder is above the repository, not when it is the repository itself. A submodule, a clone git does not ignore and one behind a link do not fail. The round's test asked for a path one level down, so it was green while the path of an ordinary source file still crashed. A second pathspec with no common prefix avoids the error: the script passes `.git`, which git never lists.
- **Impact**: when a git call fails on a caller's path, grep for every call that takes the same path and fix them together, and plant the depth a real file has, not the shortest path that shows the error.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: tests/test_review_core.py `test_a_repository_in_a_git_ignored_folder_is_named_as_not_read`
- **Scope**: durable

### [2026-12-23] A path that git lists can be a folder: a clone or a submodule crashes code that opens it, and an ignored link to a folder has no trailing slash
- **Context**: nested-repository-weight-check: `review_core.py` stopped with `IsADirectoryError` on a clone git does not ignore and on an edited submodule.
- **Finding**: `git ls-files --others` prints a clone it will not enter as one entry with a trailing slash, and git diff prints an edited submodule as one path with none, so code that opens every changed path as a file stops there. In an ignored listing with `--directory`, a folder ends in a slash and a link to a folder does not, so a rule that reads the slash misses the link. The folder's date says nothing of an edit inside it.
- **Impact**: ask what a listed path is (`is_dir`, `is_symlink`, a `.git` inside), never how it is spelled, and never date a repository by its folder's modification time.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: tests/test_review_core.py `test_a_repository_git_lists_as_one_changed_path_is_not_checked`
- **Scope**: durable

### [2026-12-23] `--no-optional-locks` keeps `git status` from rewriting an index, but not `git diff`, and it does not stop a file-system monitor
- **Context**: nested-repository-weight-check: `check` now reads repositories the task may not own, so it must write nothing there.
- **Finding**: over an index with stale dates, `git --no-optional-locks status` left the index file byte-equal, and `git --no-optional-locks diff` (with `--stat`, `--quiet` or `--name-only HEAD`) rewrote it each time (git 2.54.0). With `core.fsmonitor=true` in the repository's settings, a status starts a daemon that writes into the git folder; `-c core.fsmonitor=` stops that. A clean filter that the settings name still runs for a touched file.
- **Impact**: in a repository another session or person owns, read with `status`, `rev-parse`, `reflog` and `ls-files` under both options, never with `git diff`, and prove it with a listing of the git folder before and after, beside a plain `git status` as the control that does write.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: skill:parallel-session-safety
- **Enforce-via**: test
- **Verify-at**: tests/test_review_weight.py `test_a_check_writes_nothing_into_an_unrecorded_repository`
- **Scope**: durable

### [2026-12-23] `subprocess.run` raises `FileNotFoundError` for a missing `cwd` too, so "git is not installed" was printed for a folder that is gone
- **Context**: nested-repository-weight-check: a locked worktree on a drive that is not attached; git does not mark a locked worktree prunable, so the script still ran git in its folder.
- **Finding**: a missing program and a missing working folder raise the same exception class, and the handler named the program. The person is sent to install git, which changes nothing, at every stop.
- **Impact**: in a handler for a failed start, check that the working folder exists before naming the program, and test both causes.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_review_weight.py `test_a_locked_worktree_that_is_not_there_is_named`
- **Scope**: durable
