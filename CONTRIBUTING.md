# Contributing to lemmi-ai-kit

Thanks for considering a contribution. This kit is a plugin of skills — mostly
markdown, with a small Python support package — so most contributions are prose,
and the review bar is about accuracy and portability rather than cleverness.

- **Maintainer / reviewer:** andrii.shafar@lemmi.io
- **Security issues:** do not open a public issue — see [SECURITY.md](SECURITY.md)
- **Conduct concerns:** see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## Licensing of contributions

This project is [MIT licensed](LICENSE). By opening a pull request you agree
that your contribution is licensed under the same terms — inbound equals
outbound. There is no CLA to sign and no `Signed-off-by` trailer to remember.

## Reporting an issue

Open one of the three forms under
[`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE):

| Use | When |
|---|---|
| **Bug report** | A skill misbehaves, `kit-setup` scaffolds something wrong, the CLI errors, an install command fails |
| **Skill request** | You want a skill the kit does not have |
| **Pack contribution** | You want to contribute a language- or domain-specific pack |

The forms ask for structured fields because "it didn't work" reports cost more
to triage than they carry. The one field that matters most is what you ran and
what you expected — a skill behaving differently from its own SKILL.md is a
much clearer bug than a skill behaving differently from your expectation.

## Setting up

Requires [uv](https://docs.astral.sh/uv/) 0.5.26 or newer (check with `uv --version`):
the hooks and the skills' scripts start Python with `uv tool run`, which an older uv
cannot run. **You do not need to install Python yourself** — `.python-version` pins 3.11 and `uv sync` provisions it for you.

```bash
git clone https://github.com/lemmi-ukraine/lemmi-ai-kit
cd lemmi-ai-kit
uv sync --dev
```

## The CI gates

These are the gates: CI runs exactly them, in this order, the last in a job of its own,
on every pull request, and there is no `branches:` filter on the `pull_request` trigger,
so your PR gets all of them whatever it is based on. `.github/workflows/ci.yaml` is the
authority on what each one runs, and `tests/test_ci_gates_documented.py` fails if this
list falls behind it. Run them locally first:

```bash
uv run ruff check .            # lint
uv run ruff format --check .   # formatting
uv run basedpyright            # types, strict mode
uv run pytest                  # tests
uv run python -B -m lemmi_ai_kit audit-skills --fail-on major   # skill audit
uv run python -B -m lemmi_ai_kit publish-check                  # payload matches the git tree
uv run python -B -m lemmi_ai_kit lint changelog                 # .ai/ai-changelog.md
uv run python -B -m lemmi_ai_kit lint hypotheses                # .ai/improvement-hypotheses.md
uv run python -B -m lemmi_ai_kit lint learnings                 # .ai/learnings.md and .ai/learnings/
uv run --locked --python 3.15 pytest                            # tests again, on the newest Python
```

The last one rebuilds `.venv` on Python 3.15, and the next plain `uv run` builds it again on
3.11: to keep yours, set `UV_PROJECT_ENVIRONMENT` to a folder outside the repository for that
one command. It takes about as long as the first test run, so before a pull request the tests that
`uv run python -B tests/affected_tests.py` names are enough; when it names none, run them all. CI runs the
whole suite.

**A pull request that changes a pack's files restamps that pack.** `publish-check` blocks any
pack whose payload changed since the commit that set its version, so write one new version,
`<release>+codex.<UTC timestamp>`, into both `plugins/<pack>/.claude-plugin/plugin.json` and
`plugins/<pack>/.codex-plugin/plugin.json` of every pack you touched (see
`docs/working-on-the-kit.md`, "Versioning and releasing").

**A `CHANGELOG.md` entry says what an adopter must do.** Each entry under a date from
2026-12-16 on carries exactly one `- **Adopter action:**` line, where `none` is a valid value;
`tests/test_changelog_adopter_action.py` fails on an entry with none or two. Every version tag
also needs its own `### RELEASE:` entry, which `tests/test_release_entries.py` checks.

The test reads only the line's form, and passes `none` beside an `Upgrading` line that asks for a
step. So write the Adopter action after the `Upgrading` line, read the two together, and name a
conditional step too (`none; to keep X, do Y`). For a step that copies lines, give each line's first
words and its section, with a condition the adopter can see in the file ("a project without that
section copies it whole"), never the release that seeded the project: one that followed an earlier
entry may already hold the section. Try the step by hand on a project seeded by each release whose
template differs. Quote a rule meant for `### Project rules` as a whole sentence with its reason, a
ban as "Do not ...": in a project seeded before `## This project` came, that section still stands
under `## Do not`, where a positive sentence reads as a ban.

**The `lint` commands check the entries of this repository's own ledgers.** Each `ERROR`
line names the file, the line and what is wrong. If the base branch shows the same `ERROR`
without your change, say so in the pull request and leave the entry alone. An `ERROR` about a
date heading can name the heading below the wrong one.

`ruff format .` (without `--check`) fixes formatting in place. `basedpyright`
runs in strict mode over the folders its `include` list in `pyproject.toml` names (read
the list there: it grows with each pack that ships scripts), less the paths its `exclude` list names:
the asset trees and the fixtures, which are data, and each hook or skill script that
still fails the check, by its own path. It skips every dot-folder, whatever `include`
says. The hooks' checkers, `tests/check_staged.py` and `tests/check_pushed.py`, are
type-checked because they live in `tests/`; `.githooks/` holds only the shell wrappers.
Every Python file git
tracks is checked, named in `exclude`, or named with its reason in `EXEMPT` in
`tests/test_type_check_surface.py`, which fails on a file that is none of the three, so
a new script outside those folders fails it until one of the lists names it.

The skill folders are in the lint and format gates as well. The type, lint and format
gates each leave out only the data trees, the skills' Markdown (the format gate) and the
scripts the gate's own list in `pyproject.toml` names as still failing it
(basedpyright's `exclude`, `[tool.ruff.lint] exclude`, `[tool.ruff.format] exclude`),
each by its own path. The same test fails when a named script passes its gate, when a
script is left out by anything but an entry equal to its path, or when an entry names a
file that is gone, so a fix to a named script deletes its entry in the same change.

**Prefix every one of them with `PYTHONDONTWRITEBYTECODE=1`, or export it once for
the session.** Every gate imports the package, and each import writes `__pycache__/*.pyc`
under `plugins/core/src/` — inside the pack payload. `publish-check` refuses to publish
while the payload carries anything git does not track, so running the checks is enough
to block a publish afterwards, with a failure naming files you never wrote:

```bash
export PYTHONDONTWRITEBYTECODE=1          # bash / zsh
```

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"        # PowerShell
```

**Do not skip the PowerShell form if that is your shell.** `export` is not a PowerShell
command: it errors and **the variable is not set**, and nothing downstream tells you.
The gates still pass, and `git status` still reports a clean tree — the stray
bytecode is gitignored, so the usual "am I clean?" reflex answers yes while the publish
path is already blocked. Measured on a fresh clone: six `.pyc` files written, then
`PUBLISH BLOCKED` with one probe non-empty.

To check and clear that state:

```bash
uv run python -B -m lemmi_ai_kit publish-check     # exit 0 clean, 1 blocked, 2 could-not-measure
git clean -Xdn -- plugins  # preview
git clean -Xdf -- plugins  # remove
```

Gate on `!= 0`, not on `== 1`: exit 2 means the check could not measure and is **not** a pass.

In PowerShell, assign a native command's output to a variable, read `$LASTEXITCODE` on
the next line, and only then trim the output, above all for a gate: a pipe cut short
by `Select-Object -First N` came back as exit 255, and the command's last line, its
verdict, was missing.

**Run every gate, not just `pytest`.** They are separate CI steps, so a green suite says
nothing about the others — a formatting failure sat on `main` for five commits
because the sessions touching it ran only the tests.

**CI runs one more step that is not a gate.** *Upstream drift report* is marked
`continue-on-error`, so it cannot fail your PR — it reports how far the shipped skills
have drifted from the project they were extracted from. **A red X there does not mean
your change broke something**, and there is nothing for you to fix.

**The gates run on Linux only; one more job reports on Windows and macOS.**
*Portability report* runs the suite there with the Python that the `checks` job uses. It
cannot fail your pull request, and a cell of it can be red before your
change: what is yours to look at is a test that fails there, passes in the `checks` job and
touches what you changed. The review criteria below lead with whether a change works in a
fresh repo on another OS, so read those cells, and if you ran the suite on Windows or macOS
yourself, say so in the pull request: your machine is not the hosted one. How to read a
cell, and when one becomes a gate or goes away, is in `docs/working-on-the-kit.md`, "The
portability report". In a container, run the suite as an ordinary user, not as root, for
instance with `runuser` after any root-only setup: root reads a mode-000 file and
searches a mode-000 folder, so the mode-000 cases in `tests/test_spec_check.py` skip
there, while CI's runner is an ordinary user. Compare the skip list with CI's before
calling the Linux cases covered. A golden file captured on Windows can agree with itself
there and fail on Linux: six goldens held UTF-8 decoded as cp1252, because a helper read a
subprocess's output with `text=True` and no encoding. Decode such output with the encoding
the program writes (`encoding="utf-8"`), never the locale's, wherever the text is compared or
saved, capture goldens that way, and
run a new golden test on Linux before pushing, since no Windows run can see this class.
Start a program through `find_program` (`plugins/core/src/lemmi_ai_kit/programs.py`, or the
copy a skill script or a hook holds, since either imports only the standard library), never
by a bare name: Windows looks a bare name up in the current folder before PATH, and
`tests/test_program_lookup.py` fails on a start it cannot prove resolved.

**One more workflow starts when your pull request changes a lock file, the bundled search
program, the Claude marketplace or a hook's registration.** *Weekly* asks a public list for known
holes in the pinned packages, compares the program's digests with its maker's, and installs the
packs on three systems. It can be red because of something outside, so read the first red step before
you say so, and no merge waits for it by itself. What each line means is in `docs/working-on-the-kit.md`, "The weekly run".

### The commit hook

Two optional hooks live in `.githooks/`, each a shell wrapper that runs a checker from
`tests/`. The `pre-commit` hook (`.githooks/pre-commit`, which runs `tests/check_staged.py`)
runs ruff, the cheapest of the gates above, before the commit exists, so a formatting or
lint failure is caught on your machine instead of in CI. The `pre-push` hook
(`.githooks/pre-push`, which runs `tests/check_pushed.py`) reads what a push is about to
publish, because this repository is public and a pushed commit cannot be taken back; it
has its own part, "The push gate", after the `pre-commit` notes. Both are **off until a
clone turns them on**, one opt-in turns on both, and both only check:

```bash
git config core.hooksPath .githooks     # opt in, for this clone: both hooks
git config --unset core.hooksPath       # opt out
```

The first notes below describe `pre-commit`; the last two cover both hooks.

- **What it checks.** The Python files (`*.py`, `*.pyi`) the commit stages, as staged:
  it reads each one from the index git hands the hook, never from the working tree, and
  runs `ruff format --check` and `ruff check` on that content with the settings and
  exclusions of `pyproject.toml`, but one: ruff 0.17.8 does not apply `[tool.ruff.format]
  exclude` to content it reads from standard input, which is how the hook hands it a
  file, so the hook still format-checks a file named only in that list and refuses a
  commit that stages it unformatted. A ruff finding refuses the commit and names the file,
  and the rule for a lint finding. A commit that names paths (`git commit -- <paths>`)
  is judged on those paths only, so another session's staged file is neither checked
  nor committed, and a staged deletion is not checked.
- **What it never does.** It never rewrites a file and never stages one: no `--fix`, no
  `ruff format` without `--check`, no `git add`. It does not run `pytest`,
  `audit-skills`, `publish-check` or the ledger lint, so it replaces none of the gates above.
- **The type check only reports.** For a staged file under basedpyright's `include`
  roots it prints one basedpyright run under a label that calls the verdict
  *contended*: basedpyright reads the working tree, where another session's
  uncommitted files live, so it can be wrong in either direction, and you cannot fix a
  peer's file. The label names any staged file whose working-tree copy differs from
  what is staged. A type error never refuses the commit, because CI's type gate still
  runs on the pull request; if basedpyright cannot run, the hook prints
  `type check NOT CHECKED` and the reason.
- **If it cannot run, it refuses.** A staged list it cannot read, a ruff it cannot
  start, a missing `uv` or a clone with no `.venv` exits 2 and stops the commit, with a
  message that names what failed and the opt-out command: a check that cannot see its
  subject is not a pass.
- **It uses the clone's environment as it stands.** It runs
  `uv run --frozen --no-sync` against the clone's own `.venv`, so it never syncs
  anything or touches `uv.lock`. Run `uv sync --dev` after a dependency change, and
  once in each linked worktree you commit from: a worktree with no `.venv` is refused,
  not skipped.
- **Opting in covers everyone who commits or pushes in that clone.** `core.hooksPath` is
  stored in the clone's `.git/config`, so the hooks run for every session that commits or
  pushes there, including other sessions sharing the checkout, and in every worktree of
  it. It also replaces `.git/hooks`: while it is set, git runs no hook from that folder.
- **Opting in runs code from whatever branch is checked out.** The hooks are
  `.githooks/pre-commit`, `.githooks/pre-push`, `tests/check_staged.py` and
  `tests/check_pushed.py` as the checked-out branch has them, and the last one imports more
  of that branch: `test_publication_hygiene.py`, `test_assets.py`, `test_content_safety.py`
  and `test_commit_message_hygiene.py` from `tests/`, the package
  `plugins/core/src/lemmi_ai_kit/`, and
  `plugins/core/skills/task-learnings/scripts/extract_sessions.py`. Python looks in
  `tests/` first for every import, so any new file there can run too. Check out a branch you
  do not trust, a fork's pull request for example, only in a clone that has not opted in, or
  first read that branch's diff of `.githooks/`, of `tests/` and of those two places in
  `plugins/core/`. Running that branch's tests carries the same exposure.

#### The push gate

The `pre-push` hook refuses a push whose commits hold text this repository must never
publish. One opt-in turns it on with `pre-commit`, so a clone that opted in for
`pre-commit` gets the gate when it updates, and **its first push is refused until the
deny list below exists**.

- **What it reads.** The commits the push adds to that remote: what each pushed ref reaches,
  less what the remote says it holds. The gate asks it, with `git ls-remote` at the address
  pushed to (the one connection the gate makes: in a partial clone it fetches no object), and
  counts each branch, tag or other ref it names whose commit this clone has, and the remote's
  commit of each pushed ref. What this clone remembers of a remote (`refs/remotes/`) never
  counts, because git keeps it when the address changes. Each commit is
  read on its own, its message and the lines it adds with adjacent ones joined, so a text that a
  later commit of the same push removes is still refused.
- **When it reads too much.** In two cases history that is public already can be judged again.
  The gate then says so in the line before its last, and why: end the cause, as below, and push
  again before you change a commit it names.
  - A branch of the remote ends in a commit this clone does not have, as when somebody pushed
    since your last fetch. A pushed commit that only such a branch holds is judged again. The
    line counts such branches and gives the `git fetch` for them.
  - The remote could not be asked: it is unreachable, which shows within seconds; it gives no
    answer in 30 seconds (the gate prints `asking the remote, at most 30 s` before it waits);
    it wants a login that no credential helper, ssh agent or askpass program gives, because on
    Linux and macOS the gate never asks for one at the terminal; or the address git hands the
    gate would go elsewhere if asked as it stands: an `insteadOf` rule matches the whole of it,
    it is also the name of a remote, or it holds an `=` and a rule matches a part of it. A rule
    for a part of an address without `=` is overruled, and that address is asked. Then only the
    remote's commit of each pushed ref counts, so a new branch is judged from its first commit
    on, until `git ls-remote` with the address pushed to answers.
- **What it refuses.** In messages and in added lines: a name or a session id from your deny
  list, and a credential shape, also with its `_` written `\_` or `\\_`, as Markdown and a
  notebook can hold it; one with a `\-` or a `\.` in it can pass. In added lines: a home-folder
  or drive path and, inside the plugin payload, a session id or another internal reference;
  elsewhere a session id is only reported, because tests carry synthetic ones. In messages: a
  session id, a source project's name, and attribution (a `Co-Authored-By`, `Claude-Session`,
  `Made-with` or `Assisted-by` trailer, or a line that starts "Generated with" or "Generated
  by" and goes on with an AI tool's name). Each finding names the commit, the file or message,
  the line and the class, never the text it matched; a credential in a file's name is masked
  there, in most forms (the script names the others), and one in a branch name is not.
- **What it does not read.** File paths, branch and tag names, annotated-tag messages, author
  names and e-mail addresses, and the files git calls binary, which can be text files that an
  attribute (`-diff`) or `core.bigFileThreshold` hides: it prints how many and the paths of
  up to ten. Every pattern but attribution is imported with its own test's scope and
  allowlist, so paths and unlisted session ids are looked for only in the file kinds those
  tests scan (not `.sh`, `.html` or a file with no suffix), home paths never in messages, and
  the rest of "The hygiene contract" below is left to CI.
- **The deny list.** Consumer names are private, so the list is never in the tree: it is
  `$(git rev-parse --git-common-dir)/info/push-deny-list`, UTF-8, one entry per line. A line
  that starts with `#` is a comment; a note after a name is part of the name. Only letters
  and digits are compared, whatever their case, so `two-words`, `TwoWords`, `twowords` and a
  name broken over two added lines are one name. The text is searched as it stands and again
  with its percent, backslash (`\n`, `\x41`, `\u0041`) and HTML escapes read, so
  `two%20words`, `two\nwords` and `two&nbsp;words` are that name too. A form escaped twice
  (`two%2520words`), another escape (`\040`, `\u{20}`), and a name with an HTML tag or the
  prefix of a second string inside it (`two <b>words</b>`, `"two " f"words"`) are not read. An
  entry of 6 or more letters and digits is found inside a longer word too, but over a gap it
  does not have itself only from the start of a word to the end of one (`sentry` is not in
  `reports entry`). A shorter one is found only as a word of its own, with no separator but
  the one it has: `abc` in `ABC-1`, `abc01` and `myAbcClient`, not in `abcd`, `ab c` or
  `ABCClient`, and `x&y` in `X & Y` and `XY`, not in `%X:%Y`; a curly apostrophe is a straight
  one, and the `#`, `//`, `*` or `>` that begins a line is no separator. A name that is also an
  ordinary word (`linear`, `io`) is refused wherever that word stands; with a longer form of it
  in the list instead, the bare word passes. An entry that is a UUID is a session id. It is
  found whole, and in fragments when no other hexadecimal digit stands between them; with one
  between, only when each piece has 4 digits or more and no other word made of 4 or more such
  digits (`2026`, `added`) stands between them.
  **An absent list refuses the push and names the path. An empty file states that there
  are no names**: the push then goes, and the gate says that no consumer names were given.
  Create it once per clone, from any worktree of it:

  ```bash
  touch "$(git rev-parse --git-common-dir)/info/push-deny-list"    # none to forbid
  printf '%s\n' 'a-consumer-name' >> "$(git rev-parse --git-common-dir)/info/push-deny-list"
  ```

- **If it cannot run, it refuses.** No deny list or one it cannot read as UTF-8, a ref line
  it cannot parse, a pushed object that is not a commit, no `uv` or no `.venv`, a hygiene
  test module it cannot import, a pushed ref whose remote commit this clone does not have (it
  prints the `git fetch` that brings it: of every branch, or for a tag or another ref outside
  `refs/heads/`, of that ref alone), or, in a partial clone, an object that a pushed commit
  needs and the clone lacks (the gate fetches none: it says how to) exits 2 and names what it
  could not read; so does an output it cannot write to, which can then say nothing. Exit 1 is a
  finding. Either way git stops the push; `git push --no-verify` skips the gate, as it skips
  any hook, and is for a refusal you have judged to be wrong.
- **A branch without the hook pushes unscanned.** Git runs the hook as the checked-out
  branch has it: a checkout whose branch has no `.githooks/pre-push` pushes without a
  scan, and git says nothing. Push only from a branch that holds the hook. The path
  `.githooks` above is relative, so a push from inside `.git`, or from another folder with
  `--git-dir` or `GIT_DIR`, finds no hook and is not scanned either; `git -C <clone> push` is.

## The hygiene contract — why a prose-only PR can fail CI

`tests/test_assets.py` is the permanent enforcement of one promise: **assets must
work in a brand-new project on any machine.** It is the most common reason an
otherwise-good skill PR goes red, so it is worth knowing before you write.

**1. No contamination.** These patterns are rejected anywhere under
`plugins/core/src/lemmi_ai_kit/assets/`:

| Rejected | Why |
|---|---|
| `/Users/…`, `/home/…`, a Windows drive-letter path | An absolute path works for exactly one person |
| `Windows host`, `PYTHONIOENCODING` | Machine-specific workarounds |
| A private source-project name | A reference adopters cannot resolve |
| A dated `learnings.md` or `retrospectives/` citation | Points at history that does not ship |
| `.ai/backups/` | Source-project state |
| A `.claude/skills/<name>/scripts/…` path | Kit scripts ship inside the plugin, so a project-relative skills path is broken by construction — use `${CLAUDE_SKILL_DIR}/scripts/…` |

The authoritative list is `_FORBIDDEN` in `tests/test_assets.py`; the table above
is a summary of it and can fall behind. Read the tuple if you need to be certain,
and do not trust a count of it written in prose — an earlier revision of this
section said "nine patterns" for as long as there were ten.

Derive paths at runtime instead: relative to the referring file, repo-root
relative, `${CLAUDE_SKILL_DIR}`, or `Path(__file__)`. There is a small
allowlist in that file for the handful of documents that *teach* the rule and so
must quote the patterns it bans — keep it that way; adding yourself to the
allowlist to get green is not a fix.

**2. Every skill needs valid frontmatter.** `SKILL.md` must open with a YAML
block whose `name:` matches the skill's directory and its manifest entry exactly,
and it must have a `description:`.

**3. Relative references must resolve.** Any `references/…`, `assets/…` or
`scripts/…` link in a `SKILL.md` must point at a file that ships. Links inside
fenced code blocks are exempt, because skills that teach skill-authoring show
illustrative examples there.

**4. `.ai/` state files ship empty.** `ai-changelog.md`, `improvement-hypotheses.md`
and `learnings.md`, the legacy buffer's old seed that the scaffold no longer writes,
ship as headers with no dated entries — a new project starts at zero.

**Scope, stated precisely.** The checks above cover
`plugins/core/src/lemmi_ai_kit/assets/` — the tree that ships to your project. A
**second** check in `tests/test_publication_hygiene.py` applies the same patterns
to every file outside that tree that git would publish: docs, community files,
config, this file. It imports the patterns from `test_assets.py` rather than
restating them, so the two scans cannot drift apart, and it has its own small
allowlist for documents that exist to teach the rule.

"Everything git would publish" means tracked files **plus untracked files that
are not ignored** — the scan passes `--others --exclude-standard`. That is
deliberate: an unignored scratch file is one `git add .` away from being
committed, and it is cheaper to hear about it now. Ignored files are never
scanned, so that is where scratch belongs.

A third check, `tests/test_repo_path_references.py`, fails on any reference to
the support package that is missing its `plugins/<pack>/` prefix. The pack split
moved it, and a stale path in a contributor-facing document is an instruction to
a directory that does not exist.

So **a docs-only PR can go red**, and the message names which contract you tripped.
The rule of thumb: anything git would publish is published, so an absolute path or
a private-project reference is a problem wherever you put it — not only under
`assets/`.

## Adding a skill

This is an **atomic multi-file edit**. Make all of it before running anything: a
skill directory that exists without its manifest row makes `load_manifest()`
raise, which fails a large part of the suite at once rather than pointing at what
you did.

1. Create `plugins/<owning-pack>/skills/<name>/SKILL.md` with frontmatter whose
   `name:` is `<name>`. Choose the pack whose work it belongs to, and
   Core for what every task needs.
   Put anything long in `references/` and link to it, rather than growing one
   file — the loader reads `SKILL.md` first and follows links only when needed.
   A script the skill ships is printed as
   `uv tool run --python "~=3.11" python -B -E "<script path>"` (the form
   `tests/script_form.py` holds), and its own tests as
   `uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest "<test path>"`;
   `tests/test_printed_commands.py` fails on a script or pytest line in the
   older `uv run` form.
2. Register it in `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` with a
   `name`, `id` (the next free `LAK-S` number, never reused), `aliases` (a list, empty for a new skill),
   `profile`, `phase` (one of the `[[phases]]` ids in that file), `invocation` and `summary`; a workflow also gets
   `runs`, the skills it runs. Each is validated. Then run `uv run python -B tests/process_map.py`, which writes
   `docs/process-map.md` again. Change `runs` when a workflow gets or loses a step: no test sees that. The
   manifest lives in the core pack and registers the skills of **every** pack.
   - `profile` must be one of the values in `PROFILES` in
     [`plugins/core/src/lemmi_ai_kit/manifest.py`](plugins/core/src/lemmi_ai_kit/manifest.py)
     — a closed tuple. Read it rather than guessing; the set changes. It is
     validated, so a wrong value fails the suite. A profile is the name of the
     pack that ships the skill, so `pack_for_profile()` needs no edit.
     `for_profiles()` is only a catalog filter, not a plugin installer or selector.
   - `invocation` is `user` (a slash command), `auto` (loaded as background
     reference) or `internal` (called by another skill, not by a person).
3. Add a correspondence row to `docs/upstream-sync.toml`. Nothing earlier will
   remind you: two tests in `tests/test_upstream_sync.py` bind that file to the
   shipped set in both directions, so a skill with no row fails the suite even
   though the manifest and the directory agree. For a skill written here rather
   than ported, the row is `upstream = ""` with `direction = "kit-origin"` and a
   note. A kit-origin skill *also* has to be added to the pinned set in
   `test_the_kit_origin_set_is_the_measured_one` — that constant is deliberately
   not derived from the record it checks, so a new kit-origin skill is supposed
   to argue with a test. The alarm is the design, not an obstacle.
4. Update the counts in `README.md` that your change affects. Adding a skill
   moves the total and any stated count for its pack; `tests/test_readme_counts.py` checks each claim
   against the manifest, so it will name every line that is now wrong and what it
   should say.
5. Run the suite, and believe it over this list. `load_manifest()` enforces a
   bijection between manifest entries and skill directories, so a skill that is
   registered but not shipped — or shipped but not registered — raises and takes
   a large part of the suite down at once rather than pointing at what you did.
   **Two of the steps above were found by running the suite after registering a
   skill, not by reasoning about it**, so treat the run as the authority: register
   what you know about, then let the failures name whatever else moved. A list of
   registration sites is itself a hand-maintained thing, and this one has been
   wrong before.
6. Do not add a skill count anywhere that nothing checks. `uv run python -m
   lemmi_ai_kit list` prints the catalog from the manifest. The counts in
   `README.md` are allowed to exist **because** `tests/test_readme_counts.py`
   holds each one against it — including per-pack claims, whose scoping phrase
   has to be registered in `_PACK_QUALIFIERS`. A count that test cannot resolve
   fails rather than being skipped, which is the whole point: a count it could
   not see is how "35 language-agnostic skills" stayed on the landing page,
   wrong, with the suite green.

## Adding a setting

A setting costs everybody one more thing to understand, so ask first, and answer in the pull request:

- **Who would write this line this month, and for what?**
- **Which script acts on it?** Without one it is a sentence in a project's `AGENTS.md` and no setting.
- **What does the kit do without it?** Exactly what it did before.
- **Can it take a check away?** Then the closing lines must say so each time. No setting switches off a guard hook, a
  permission rule, a skill, or the second reader for a risky change.

Then, in this order:

1. **The test.** In `tests/test_settings.py`, a row in `EFFECTS`: the name, two values, and what the script that acts on it
   gives for each. The two results must differ. Put the name into `NAMES` too: that list is written by hand on purpose, so
   that a new setting is seen in the review.
2. **The name** in the block of `plugins/core/src/lemmi_ai_kit/settings.py`, between the lines `# --- kit settings: begin` and
   `# --- kit settings: end`: in `SETTINGS` with what it takes, in `SETTINGS_PERSON` when a person may set it alone, and its
   check in `_settings_fit`. Copy the block into every other file of the list `COPIES` in the test. Below the block, the kit's
   own value in `KIT_VALUES`, which the command `settings` shows.
3. **The script** asks `value, whose = load_settings(<kit project>).value("<name>", <the kit's own value>)` at the moment it
   acts, and keeps nothing. A script without the block gets a copy, with its imports, and a place in `COPIES`; never a
   `gate_*` hook.
4. **The text:** one sentence in `MEANING`, below the block in `settings.py`; the same words in a row of the table in
   `plugins/core/skills/kit-setup/references/settings.md`, and there a paragraph with what goes wrong when it is set badly.

`uv run pytest -q tests/test_settings.py` names what is missing. Then the version stamp and the changelog entry, as for every
change of a pack. To take a setting out, remove the same places; a line that a project still has is then named as unknown.

## Contributing a pack

A **pack** is a plugin: its own directory under `plugins/`, its own per-host
manifests, its own `skills/` tree. The repo serves
each row of its marketplace catalogs that way.

Read [You probably do not need to author a
pack](docs/adoption-guide.md#2-you-probably-do-not-need-to-author-a-pack) first.
Most people who reach for a pack want a `### Project rules` section in their own
repository, which costs nothing, ships nothing, and stays private.

If you do want one contributed back here, **open a pack-contribution issue before
you write it.** The axis question below is much cheaper to settle in an issue
than in a pull request.

### Where it goes

| | |
|---|---|
| Directory | `plugins/<pack>/`, a sibling of the existing families |
| Skills | `plugins/<pack>/skills/<name>/SKILL.md` — same frontmatter rules as any other skill |
| Registration | the manifest in the **core** pack registers the skills of *every* pack, so [Adding a skill](#adding-a-skill) above applies unchanged |
| Catalogs | both marketplace manifests, `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json`, list every pack |
| Scope | A reusable workflow family or language conventions pack, with a clear optional installation boundary. Keep framework rules in project-owned files unless reuse justifies a pack; a team's or a company's own rules do not go in one. See [when to author a pack instead](docs/adoption-guide.md#when-to-author-a-pack-instead) |

The mechanics — the two `plugin.json` files, the marketplace entries, the
skeleton to copy — are the subject of
[`docs/authoring-a-pack.md`](docs/authoring-a-pack.md) and the template in
[`plugins/_template/`](plugins/_template/). This section does not restate them on
purpose: a layout written down twice drifts, and the copy in the contributing
guide is the one nobody re-runs. The template and authoring guide are in this
repository; `plugins/python/` is a small worked example.

### Naming, so a reader can tell who wrote a pack

**Every pack Lemmi authors is named `lemmi-ai-kit-<something>` and declares
`"author": {"name": "lemmi-ukraine", ...}` in both of its `plugin.json` files. A
pack Lemmi did not author does neither** — it carries its author's own name in
the plugin name and its author's own identity in the `author` field. The plugin
name is the signal a person reads at a glance; the `author` field is the one a
script can read.

That is a labelling rule, not a quality judgement, and a pull request that takes
the `lemmi-ai-kit-` prefix for a pack Lemmi did not write will be asked to
rename. The reason is the next section: **nothing in this repo certifies a pack**,
so the name is the only provenance an adopter has, and a borrowed prefix destroys
it.

To check what you are looking at: in the repo, read `author` in the pack's
`plugins/<pack>/.claude-plugin/plugin.json`. On an installed pack, the plugin
name you installed is the name that carries the claim.

### What this repo checks, and what it does not

**There is no pre-merge review bar for a contributed pack, and merged does not
mean vetted.** That is a decision rather than an oversight, and it should be read
literally: a pack being in this repository is not evidence that anyone has
audited it.

[Review expectations](#review-expectations) below describes what the maintainer
actually reads on a pull request, and a pack contribution gets that reading like
anything else. It is one person's attention, not a gate: no named standard a pack
must clear, no sign-off, no audit. Nothing in that section entitles a reader to
treat a merged pack as checked.

What does run on every pull request is [the CI gates](#the-ci-gates), and
what they enforce is **shape, not substance**:

- the manifest and the skill directories agree in both directions, so nothing
  ships unregistered and nothing is registered that does not ship;
- every `SKILL.md` opens with valid frontmatter whose `name` matches its
  directory;
- every relative reference inside a skill resolves to a file that ships;
- nothing carries an absolute path, a machine-specific workaround, or a pointer
  at a repository the reader cannot open — the [hygiene
  contract](#the-hygiene-contract--why-a-prose-only-pr-can-fail-ci);
- the version agrees across every manifest, and every pack's declared source path
  resolves to a directory that exists;
- no core skill names a skill of a language pack.

Not one of those reads what a skill tells an agent to *do*. **The checks cannot
tell whether a skill's advice is correct, whether the commands it instructs are
safe to follow, or whether it does what its own description says.** A green pull
request is a well-formed pack. That is the whole of what it certifies.

So, for anyone installing rather than contributing:

> **A skill is instructions an agent executes in your repository, with your
> agent's permissions, and there is no sandbox between the two.** Read a pack
> before you install it: `SKILL.md` is plain markdown, but some skills ship
> scripts the agent runs, and a pack can carry hooks, an MCP server declaration
> and bundled binaries, so check those too.
> [SECURITY.md](SECURITY.md#threat-model--read-this-part) sets out why, and it
> says the same about first-party packs.

### If a merged pack turns out to be harmful

"No review bar" describes what happens **before** a merge. It says nothing about
after one, and after one there is a route.

**Email andrii.shafar@lemmi.io, and do not open a public issue.**
[SECURITY.md](SECURITY.md#reporting-a-vulnerability) is the procedure, and it
covers a merged community pack exactly as it covers a first-party skill: the same
address, the same acknowledgement window, and the same commitment to either a fix
or a stated decision not to fix. A rough report of a real problem is worth
sending; it does not have to be a polished one.

Two things specific to packs:

- **Removal at the source is a commit.** The marketplaces serve this repository
  directly and there is no publish pipeline, so dropping a pack from the catalogs
  takes effect as soon as it is pushed. What that does to a copy already
  installed on a machine is your client's behaviour rather than this repo's — so
  if you are the one exposed, remove it locally too instead of waiting for an
  update to reach you.
- **Tell the pack's author as well.** The `author` field names them, which is the
  second reason the naming rule above earns its keep.

## Review expectations

- **Reviewer:** andrii.shafar@lemmi.io. One maintainer, so expect days rather than
  hours.
- **What review looks for**, in this order: does it work in a fresh repo on
  another OS; does the skill's own description match what it actually does; is it
  scoped to one job; does it duplicate a skill that already exists.
- **Are the commands it tells an agent to run safe?** This is a first-class review
  criterion, not a footnote, because a skill is instructions an agent executes and
  there is no sandbox between it and your working tree — see
  [SECURITY.md](SECURITY.md#threat-model--read-this-part). Review reads every
  command a skill instructs, every script it ships, and every path it writes to,
  and asks what a careless reading of the instruction would do. Destructive
  commands, network calls the skill does not document, and writes outside a
  declared target are all rejected regardless of how good the rest is.
- **Prose gets read closely.** In a skills pack the prose *is* the product, so
  expect line-level comments on wording. That is not nitpicking — a skill is
  instructions a model follows literally.
- **Green CI is necessary, not sufficient.** The CI gates catch portability
  and structure. They cannot tell whether a skill's advice is correct.
