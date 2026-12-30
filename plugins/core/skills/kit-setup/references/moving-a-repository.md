# Moving or renaming a repository's folder

Read this before anybody renames or moves the folder of a repository, above all when a line of the kit asks
for it. A look into the folder shows you most of what hangs on its path: hooks and allow rules, a virtual
environment (make it anew, it cannot be moved), ignored files, stashes, branches that were never pushed.
This page has what such a look does not show: the database, the host's own files, and how to tell
afterwards that nothing is missing.

The person does the renaming. You look, write the steps down for this very folder, and check at the end.

## 1. Before: note what must be the same afterwards

```bash
git -C "<folder>" rev-parse HEAD
git -C "<folder>" status --porcelain -uall --ignored | wc -l
git -C "<folder>" stash list | wc -l
git -C "<folder>" for-each-ref | wc -l
git -C "<folder>" worktree list
docker volume ls --filter "label=com.docker.compose.project=<project name>"
docker inspect --format '{{.Name}}:{{range .Mounts}} {{.Name}}{{end}}' $(docker ps -aq --filter "label=com.docker.compose.project=<project name>")
```

`docker compose ls -a` shows the project name. Where nothing sets one, it is the folder's name in small
letters, without anything but letters, digits, `-` and `_`. Afterwards the first four answers are the same,
but for a tracked settings file in which the old path was replaced; look before the virtual environment is
made anew, because the second one counts each ignored file. The volumes are the same once Compose has
started: a second project with such a volume means that the database was left behind.

**Look for an unnamed volume.** The last command prints each container with its volumes, and one whose name
is 64 letters and digits is unnamed: an image such as postgres keeps its data there when the Compose file
gives it no volume. It carries no label, so the list above does not show it, and after `docker compose down`
the next `up` starts with an empty one (tried with Compose 2.32; after `stop` and `up` the data was there).
What a rename does to one was not tried: make a dump with the database's own tool first.

## 2. The move

1. **Nothing holds the folder open:** no editor window, no shell, no session
   (`"${CLAUDE_CODE_EXECPATH:-claude}" agents --json` shows none with this `cwd`). Stop the containers with
   `docker compose stop`, never with `down`.
2. **Keep the project name** when the Compose file sets none: the variable `COMPOSE_PROJECT_NAME`, set to the
   old project name in the folder's own `.env`, where git ignores that file. It is the name of section 1:
   Compose refuses a folder's name with a capital, a dot or a blank. A `name:` in a Compose file that others
   share would cut them off from their own volumes.
3. **Rename in one step, on the same disk.** Never copy file by file, and use no tool that copies and then
   deletes: when a file is held open, such a move stops half-way, and one clone came out of it without its
   `.git`. A rename that is refused means that something still holds the folder. Find it and close it;
   force nothing.
4. **Worktrees that lie inside the folder** (the kit makes them in `.ai/tmp/changes/`, Claude Code in
   `.claude/worktrees/`) are repaired only when you name each one by its new path:
   `git worktree repair "<new path>" "<new path>"`, in the folder. Without a path the command ends with 0
   and mends only those outside. Then `git worktree list` marks none as `prunable`. No `git worktree prune`
   before that: it would remove their records.
5. **Search for the old path in each way it is written,** ignored files and `.git` included, once with
   backslashes, once with doubled ones (JSON), once with `/`, and on Windows once as `/c/...`:

```bash
command grep -rIlFi -e '<old path>' "<new folder>"
```

It lists file names only, because such a file can hold a key. Without `command`, the `grep` of Claude Code's
shell on macOS and Linux skips what git ignores. A hit in `.git/logs` is a record and stays. A hook's
command is replaced before the first session opens in the new folder (next section).

## 3. What Claude Code keeps by the folder's path

Checked on 2026-12-30 with version 2.1.358 on Windows, by a look at the files and against the host's pages
on [sessions](https://code.claude.com/docs/en/sessions), [the `.claude` folder](https://code.claude.com/docs/en/claude-directory)
and [plugins](https://code.claude.com/docs/en/plugins/loading). With a newer version look again. These are
the person's own files: show each line, and change it on their yes.

| Where | What hangs on the path | What to do |
|---|---|---|
| `~/.claude/projects/<name>/`, where `<name>` is the whole path with `-` for each sign that is no letter and no digit | the past sessions, and what was remembered for the repository. Sessions that were opened in a folder below have one of their own, whose name goes on from this one. So does the name of a neighbour, `shop-tools` beside `shop`: the `cwd` in its chat files tells them apart | rename each to the new path's name, while no session runs there. When that folder exists already, move the files over and overwrite none. Left alone, the memory no longer loads, and an old session is found only by its id or in the list of all projects |
| `~/.claude.json`, below `projects` | trust, and MCP servers added for this folder alone. The key is the path with `/`; a folder can stand there twice, with a small and a capital drive letter | leave it. The host asks for trust again; such a server is added anew |
| `settings.json` and `settings.local.json`, below `~/.claude/` and below the folder's own `.claude/` | hooks, allow and deny rules, additional folders. A rule can also write the path as `//c/...` | replace it before the first session opens there. A hook whose script is not found can block every command of every session, that of the one that came to repair it too |
| `~/.claude/plugins/installed_plugins.json` | the plugins installed for this project alone | never edit it. In the new folder run `"${CLAUDE_CODE_EXECPATH:-claude}" plugin install <plugin>@<marketplace> --scope <scope>` with the scope of its entry: `project` writes into the settings that the team shares, `local` into the person's own |
| `~/.claude/plugins/known_marketplaces.json` | a marketplace that was added from this very folder | add it again from the new path |
| `~/.claude/history.jsonl` | what was typed in the old folder | leave it: it is a record |

Codex keeps a trust entry for each folder in `~/.codex/config.toml`. What it does after a rename was not tried.

## 4. To another computer

- Stop every session and container first: a chat or a database that is still being written arrives torn.
- Export once, into one archive with its checksum. Beside it goes a list of what lies outside the folder:
  the volumes (as a dump by the database's own tool) and the files of section 3. Keys do not travel; they
  are set anew over there.
- Keep the old copy until the new one gives the same answers to section 1 and its checksum agrees.
- Notes, logs and hand-offs keep the old paths they were written with. One table, old path beside new
  place, leads their readers on.
