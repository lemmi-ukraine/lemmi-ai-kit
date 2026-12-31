# Update the installed packs

One `claude plugin update` moves one install of one pack. It says nothing of the pack's other
installs, of a pack the marketplace has gained, or of a step that a change asks of the project, so
"the kit is updated" takes all six steps. They are for Claude Code; on Codex,
`codex plugin add <pack>@lemmi` refreshes a pack.

## 1. Say which build the user will get

With a marketplace added from GitHub, an update installs the tip of its `main`, whether or not that is
a release. Look, and tell the user which it is:

```sh
git -c credential.helper= -c credential.interactive=false \
  ls-remote --heads --tags https://github.com/lemmi-ukraine/lemmi-ai-kit.git
```

It is a release when `refs/heads/main` stands on the newest tag's commit (of a tag that prints two
lines, the id on the `^{}` line), else work that no release holds yet. The version does not show it:
`<release>+codex.<UTC build time>` keeps the last release's number until the next one. The
marketplace's `source` in `~/.claude/plugins/known_marketplaces.json` can say otherwise: a `ref` pins
it to that branch or tag, and a `directory` is a local clone, which serves what it holds until
somebody pulls it.

The kit's repository is public: no step here needs a GitHub sign-in. The command above asks no
credential helper, and `credential.interactive=false` keeps git from asking anybody else, an editor's
`GIT_ASKPASS` program included (tried on Git 2.55; a Git too old for the setting ignores it). It fails
where git would want a login. If it fails that way, the repository has stopped being public: stop and
ask the user.

## 2. Refresh, then list every install

First copy `CHANGELOG.md` out of the marketplace's folder, `~/.claude/plugins/marketplaces/lemmi`,
for step 6. Then save this script in a temporary folder. It compares every install in Claude Code's
registry, `~/.claude/plugins/installed_plugins.json`, with the marketplace.

```python
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
plugins = Path.home() / ".claude" / "plugins"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


market = Path(read(plugins / "known_marketplaces.json")["lemmi"]["installLocation"])
registry = read(plugins / "installed_plugins.json")["plugins"]
for pack in read(market / ".claude-plugin" / "marketplace.json")["plugins"]:
    fetched = read(market / pack["source"] / ".claude-plugin" / "plugin.json")["version"]
    rows = registry.get(pack["name"] + "@lemmi", [])
    if not rows:
        print("NOT INSTALLED", pack["name"], fetched)
    for row in rows:
        state = "current" if row["version"] == fetched else "UPDATE"
        print(state, pack["name"], row["scope"], row["version"], "->", fetched, row.get("projectPath", ""))
```

Run it, refresh, and run it again:

```sh
uv tool run --python "~=3.11" python -B -E "<folder>/kit_installs.py"
claude plugin marketplace update lemmi
uv tool run --python "~=3.11" python -B -E "<folder>/kit_installs.py"
```

Keep the second run's output, which has the old versions. An `UPDATE` in the first run means that the
marketplace's folder was already newer than that install, so your copy holds new entries too: step 6
then reads by date. The refresh replaces the folder with a shallow clone, so git cannot say afterwards
what changed: `git log <old commit>..HEAD` ends in `unknown revision`.

## 3. Update every row marked `UPDATE`, Core first

Core goes first because every other pack but Python and Research loads only beside a Core as new as
it asks for.

- **A `user` row:** `claude plugin update <pack>@lemmi --scope user`. It leaves every project row as
  it is.
- **A `project` or `local` row:** the same command with that scope, run in the folder the row names,
  letter for letter. The command updates the row whose path equals its working directory as text, and
  its answer, `already at the latest version` too, speaks for that path only.

On Windows one folder can stand there twice, under `C:` and under `c:`: on one host five packs in two
folders made 20 project rows. Windows PowerShell starts a program under `C:` whichever you typed;
`cmd` passes the path on as typed and leaves your own folder alone (from Git Bash, `cmd //c`):

```bat
cmd /c "cd /d <path from the row> && claude plugin update <pack>@lemmi --scope project"
```

When the shell finds no `claude`, call the newest copy on the machine. The VS Code extension ships its
own, in `~/.vscode/extensions/anthropic.claude-code-<version>-<platform>/resources/native-binary/`;
one in `~/.local/bin` can be older.

## 4. Offer every pack marked `NOT INSTALLED`

Only an update of Core adds packs: on Claude Code 2.1.331 or newer, and where Core is on, it brings
Planning, QA, Operations, Team and Learning along, but none that the user has switched off or
uninstalled. So run the script again first. For each pack it still marks, say what the pack gives
([packs and hosts](packs-and-hosts.md)) and, on the user's yes, run
`claude plugin install <pack>@lemmi --scope user`: it then loads in every project and changes no
repository's settings file.

## 5. Check the installs, then a fresh session

Run the script again: every row reads `current`, but one whose project folder is gone stays `UPDATE`:
name it to the user. The updates' own answers do not show a row that was
missed, and a row's `gitCommitSha` misleads: a pack whose version did not change keeps the commit of
its last move (15 of 25 rows in one run, all of them current). The kit's commit is the `HEAD` of the
marketplace's folder, and its release, if it is one, the tag that step 1 shows on that commit.
The script and the update compare versions only, so compare the files too, once per `installPath`:
`diff -rq <installPath> <marketplace folder>/plugins/<pack folder>` (in PowerShell,
`git diff --no-index --stat`) may show only `.in_use`, the host's marker, and Python's `__pycache__`.

An open session keeps the build it loaded, so ask a fresh one:

```sh
claude -p "Reply with OK." --output-format stream-json --verbose --tools "" --no-session-persistence
```

Its `init` event lists `plugins`, `plugin_errors`, `skills` and `mcp_servers` for the price of one
short turn (seen on Claude Code 2.1.358; Windows PowerShell 5.1 drops the empty argument, so write
`--tools '""'` there). `skills` leaves out every skill with `user-invocable: false`, so read a skill's
frontmatter before you call it missing: one run listed 36 of 48, and all 12 absent ones were hidden.
Then ask the user to restart the sessions that are open.

## 6. Report what came and what it asks

When step 2's first run read `current` on every installed row, a project whose folder is gone apart,
the entries that your copy lacks are what came. Else read the new `CHANGELOG.md` from a few days before
the oldest old build in step 2's output on: the UTC time after `+codex.` in a version is the build's
time, and an entry can land later than its date, so one that your copy lacks came too, however old.
`main` can hold work that no entry names (one update found none for any commit after the newest tag),
so when a pack moved and no entry says why, compare its old and new build folders the same way as in
step 5. They stand side by side in `~/.claude/plugins/cache/lemmi/<pack>/`, each named like its
version with `-` for `+`; the old one also holds the host's `.orphaned_at`. Do not delete it: open
sessions still read it, and documents can cite it by path.

When a pack moved, record it with `ai-changelog`: one `INFRA-MODIFIED` entry that names each moved
pack's old and new version from step 2's output.

The update carries out no entry's `Adopter action` (a field since 2026-12-16). List each one that asks
for something, a condition after `none` included, as an open step. These steps touch the project's
files or the user's settings and tools, so they wait for the user's word.

An update can also bring what an exception of the project waited for: hold each waiting one against the new
text of its skill before anybody deletes it ([project-overrides.md](project-overrides.md#when-it-goes)).
