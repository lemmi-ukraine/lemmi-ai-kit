# Security Policy

## Reporting a vulnerability

Email **andrii.shafar@lemmi.io**. Do not open a public issue for a security report.

Include what you can: what an attacker can do, the file or skill involved, and
the steps to reproduce. A partial report is worth sending — a rough description
of a real problem beats a polished one that never arrives.

**What to expect.** This project is maintained by one team, so the honest
commitment is an acknowledgement within **5 business days** and a fix or a stated
decision not to fix within **30 days** of that acknowledgement. If you do not
hear back in 5 business days, assume the mail was lost and send it again rather
than assuming it was ignored. We will tell you when a fix ships, and credit you
unless you ask us not to.

Please give us a reasonable window before publishing. We will not pursue anyone
who reports in good faith.

## Supported versions

Only the current `main` is supported; there are no maintained release branches and
no backports.

## Threat model — read this part

**This kit ships instructions that AI agents execute, and some of those
instructions run shell commands.** That makes the threat model different from a
normal library, and worth stating plainly rather than leaving implicit.

A skill is a markdown file an agent reads and follows. Some skills in this pack
ship scripts, and several instruct the agent to run commands — `git`, `ruff`,
`pytest`, a Python script over your session logs. An agent following a malicious
skill would run whatever that skill told it to, with whatever permissions the
agent has, in your repository, on your machine. There is no sandbox between a
skill and your working tree.

**In scope** — please report:

- A skill, script, or template in this repo that instructs an agent to exfiltrate
  data, run a destructive command, or reach a network endpoint it does not
  document.
- Anything in `kit-setup` or the support CLI that writes outside its declared
  target directory, or that overwrites a file it declared it would not touch.
- A path traversal or injection in `plugins/core/src/lemmi_ai_kit/` — particularly `scaffold`,
  which takes a caller-supplied target path.
- A skill that instructs an agent to weaken a security control (disable a check,
  commit a secret, bypass a review gate).
- A way past the Prior Art pack's allowlist copy (`acquire_local.py`) or its
  hidden-character scan (`scan_hidden_text.py`): a file it should skip that
  reaches an agent, or hidden characters it does not report.
- A security flaw in a hook that a pack registers, such as one that runs part of a
  tool call as a command, or in the launcher of Core's bundled FFF file search,
  `fff.py`.
- A bundled FFF binary, or a SHA-256 digest shipped beside it, that differs from
  FFF's official release.
- A known vulnerability in the bundled FFF release that a newer release fixes.
- A supply-chain problem in the plugin or marketplace manifests: a `source` or
  `path` that resolves somewhere unintended.
- A dependency in `pyproject.toml` with a known vulnerability that affects this
  package's actual use of it.

**Out of scope:**

- The general fact that AI agents execute code. That is the premise of the tool,
  not a vulnerability in it. Decide your own agent's permissions accordingly.
- A skill giving advice you disagree with, or advice that is simply wrong. That
  is a bug — open a public issue.
- Vulnerabilities in Claude Code, Codex, any model provider, or, unless a newer
  release already fixes it, the FFF program itself, which Core bundles unmodified.
  Report those to the vendor, for FFF to
  [its project](https://github.com/dmtrKovalenko/fff).
- Anything requiring an attacker who already has write access to your machine or
  to this repository.

## If you install this kit

Worth knowing, none of it a vulnerability report:

1. **Review skills before trusting them**, particularly anything from a
   community pack rather than from this repo. `SKILL.md` is plain markdown, but
   some skills ship scripts in their folder that the agent runs, so read the
   skill and every script it ships, and for a whole pack also check its hooks,
   its MCP server declaration and where any binary it bundles comes from.
2. **`kit-setup` writes to your project.** It writes `AGENTS.md`, `CLAUDE.md`,
   and `.ai/`, and it declares which files it owns versus which are yours. Run it
   in a clean working tree the first time, so `git diff` shows you exactly what
   it did.
3. **The first flow check over C#, Go or TypeScript code downloads.** The
   `flow-mapping` skill reads those languages with a helper script, `ts_symbols.py`,
   that `uv` runs. `uv` fetches four packages from PyPI, pinned in the lock file
   beside the script, `ts_symbols.py.lock`, and checked against its SHA-256 digests,
   about 9 MB in uv's cache. When no CPython 3.11 to 3.14 is installed, `uv` also
   downloads one. Later runs reuse uv's cache, offline too, and a repository whose
   source is all Python fetches nothing. The helper reads your code locally and
   prints only names, kinds, paths and lines. `uv` is looked for in the absolute
   folders on your PATH only, never in the current folder or a relative PATH
   entry, so a `uv` that the analysed repository holds is not found through
   either. The skill scripts, the hooks and the support CLI start `git` the same
   way, by the path found in those folders and never by a bare name, so a `git`
   that the analysed repository holds is not started, unless a folder of that
   repository is itself on your PATH, as with its activated environment. The Bruno steps of
   `spec-driven-dev` download as well: each runs
   `npx --yes --ignore-scripts @usebruno/cli@4.4.0`, which fetches that CLI from
   npm on its first run and lets no package run an install script. The pin covers
   the CLI only, not the packages npm resolves for it.
4. **Besides the skills, some packs run code of their own.** Core registers
   command hooks, started through `uv` before tool calls, after a write to a
   memory note, at session start and, in Claude Code only, at each prompt,
   after each compaction and in the background when a session opens. Two act
   from the start: the one that guards the learnings store, which also notes in
   `.ai/tmp/hooks.log` when your client called it and never with what
   ([the log](plugins/core/README.md#the-log-of-the-two-guards)), and
   [the session counter](plugins/core/README.md#the-session-counter), which
   reads the earlier transcripts of that project and of its git worktrees and
   writes counts and names, never message text, to a file that git ignores.
   Where a team shares its usage, a later run shares them. The others do nothing
   until a project switches them on
   ([what each hook does](plugins/core/README.md#hooks)). Orchestration
   registers one, in Claude Code only, before a helper or a workflow starts; it
   does nothing until a project switches it on
   ([the launch gate](plugins/orchestration/README.md#the-launch-gate)). When
   `uv` is not there or cannot do its job, for instance because it can neither
   find nor fetch Python 3.11 or newer, no hook runs. Then nothing is blocked:
   the learnings guard and any guard a project switched on guard nothing until
   `uv` works, and often nothing tells you. So run
   [`hook-check`](plugins/core/README.md#after-an-update-of-the-host) once on each
   computer: it says of each hook whether it works. Where that command does not
   start, count the hooks as off; `uv --version` says whether `uv` is there and
   new enough. The VS Code panel has no place for uv's error: that was read in
   the code of the extension 2.1.358, and no session was started there. In the
   terminal a new session shows it at its start, if `uv` gives up within 10
   seconds; a forked session and one that is open when `uv` breaks do not show it
   ([what is off, and where nothing shows it](plugins/core/README.md#when-uv-does-not-work)).
   A guard whose script is missing or fails says so once in each session. One
   whose file is damaged, so that Python cannot read it, says nothing: only
   `hook-check` names it. A test runs the guards' commands with a stand-in `uv`
   that exits 2. Where uv needs more than 10 seconds to give up, as it can with no
   network, your client stops the hook and the call goes through unchecked; on
   Windows without Git Bash it is blocked. Up to release 1.6.0 a `uv` that started
   and found no Python, cache or configuration it could use blocked every edit and
   shell call.
   Core also bundles the third-party FFF file-search binary, which your client
   starts as an MCP server, declared in
   Core's `.mcp.json`; its launcher checks the binary against SHA-256 digests
   shipped beside it, an integrity check rather than a signature
   ([FFF file search](plugins/core/README.md#fff-file-search)). Orchestration's
   delegation skills start other agent command-line tools, such as a headless
   `claude -p` session, when you ask them to delegate. They tell your agent to
   give a program of another company, such as `codex`, nothing of your repository
   before a line under Project rules in your `AGENTS.md` allows that company by
   name: an instruction, not a barrier. Some skills also use the
   network by design. The research and documentation look-up skills use your
   agent's own web search and fetch, and so does `product-brief` when it looks
   at how other products solve the same problem.
   The skills that work with branches, pull
   requests, releases or a team's repositories run the GitHub CLI, `gh`, and git
   commands that reach your project's own remotes, such as `git fetch`,
   `git ls-remote`, `git clone` and `git push`. The Google Cloud examples of
   `analyze-logs` run `gcloud` on the project you name. The skills that review
   requirements, test cases or a release, and the one that plans tests, can read
   a ticket or a page through a connector your session already has. The close check of
   `post-task-review` runs `git fetch` by itself; its option `--no-fetch` skips
   that.
5. **A project does not choose the Python that runs the kit's own code.** The
   kit starts its hooks, its file-search server and its skill scripts with
   `uv tool run`, which ignores a `.venv`, a `.python-version`, a `uv.toml` and
   a `pyproject.toml` in the project or in a folder above it. This needs
   uv 0.5.26 or newer. With an older uv no hook runs and nothing is blocked, so
   the learnings guard and any guard a project switched on guard nothing, and the
   skills' scripts do not
   start. Run `uv --version` and update. Up to release 1.3.0 the hooks, the
   server and the skill scripts used `uv run`: a project could make them run a
   program of its own. Release 1.4.0 is the first with this fix: update to it or
   a later release, or for a pinned install follow
   [Stay on a numbered release](docs/adoption-guide.md#stay-on-a-numbered-release).
   What can still run a project's program:
   - **Your agent itself.** A folder you trust, or one where your agent asks no
     trust question, can run its own hooks and settings.
   - **A relative entry such as `.` on your PATH.** A `uv` in the project can
     then start instead of yours, and when uv has installed no Python of its
     own, so can a `python`, `python3` or `python3.N` in the project.
   - **The project's virtual environment, activated** before you start your
     agent. Its folder of programs is then on your PATH, so a `git` or a `uv`
     in it is started too. The support CLI's commands then run its Python;
     everything else does too when uv has installed no Python of its own. An activated conda
     environment runs everything else even then. The Prior Art pack's script
     lines pass uv only `PATH` and `HOME`, so for them the Pythons uv keeps in
     a folder that `UV_PYTHON_INSTALL_DIR` or `XDG_DATA_HOME` names count as
     none.
   - **Environment variables set by the project**, through your agent's
     settings or a tool such as direnv.
   - **Git settings inside the project.** A `.git` folder that came in an
     archive or a copied folder, not through `git clone`, can name programs that
     git starts. A plain `git status` is enough, run by you, your agent, a shell
     prompt or one of the kit's scripts or commands. The README-reminder hook
     runs git at each prompt, in a project whose
     `.ai/readme-reminder-hook.json` switches it on. A repository with no `.ai/`
     of its own follows another project's file, and git then starts in that
     repository: a service that a team map lists, or a linked worktree of one,
     follows its team project's, also when its `.ai/` holds only working files
     (`tmp`, `handoffs`, `retrospectives`, `tasks`), and any other with no `.ai/`
     the one in the nearest folder above it that holds `.ai/`. That one call
     switches off the two ways we found for a program to start there, git's file
     monitor and the fetch of a missing
     object. The session counter runs git when a session opens, only in a project
     that holds `.ai/` or in a worktree of one, with the same two switched off.
     It looks for `.ai/` first, in files alone. `learnings-file` switches off
     both, and every content filter.
     Some commands that work on a team project run git in it and in the
     services that its team map lists: `team-map`, `spec-check`, `team-docs stale`,
     and, in a service whose `.git` is a file, as a linked worktree's is,
     `team-project where`. These run only a few of git's commands that read,
     chosen and set so that they start none of the programs such settings can
     name, and with git's own fetching of missing objects turned off.
     `team-project preflight`, and `board --page` when it reads the files on disk,
     can start one kind of them, a content filter such as git-lfs's: git asks it
     about a file that may have changed, as `git status` does. `leak-check` runs
     git in the repository you stand in or name, with the same few settings, and
     starts none.
     No other script or command of the kit starts the file monitor either, but
     from some of them a content filter, a text conversion, a git hook or what
     fetches a missing object can still start, as from a git command of your own.

     Before you open such a project in a shell, an editor or an agent, clone it
     and work in the clone. Look at `git --version` first: a git older than
     2.45.1 can start such a program during the clone itself, unless it is a
     patched release of an older line (from 2.39.4, 2.40.2, 2.41.1, 2.42.2,
     2.43.4 or 2.44.1 on). Git's manual advises the clone too, and says that
     some risk stays (`git help git`, under SECURITY). From the folder that
     holds the unpacked one, here called `project`:

     ```bash
     git clone --no-local -o origin project project-clean &&
       git -C project-clean remote remove origin
     ```

     The clone has neither the settings nor the git hooks of `project/.git`, and
     the second command keeps a later `git push` from starting those hooks. It
     holds the checked-out branch and the tags. Other branches, stashes, the
     address of the project's own remote, uncommitted edits, the files of
     submodules and files that git does not track stay behind in `project`. It
     still carries the project's own agent settings. A folder in it that is
     itself laid out as a git repository keeps its settings, and a link in it can
     lead back into `project`: run no git in either. If the clone fails, open
     neither `project` nor `project-clean`.
   - **Commands that run the project's code on purpose**: its tests, its build,
     and the app import in the Bruno steps.
6. **The Prior Art pack reads outside sources as data.** It fetches the named
   source into a fresh temporary folder and never runs, builds, installs or
   tests it. It reads a local folder or a team's configuration only through an
   allowlist copy, `acquire_local.py`, and it scans every source for hidden
   characters, with `scan_hidden_text.py`, before an agent reads it. Both
   scripts are in `plugins/prior-art/skills/practice-inventory/scripts/`; the
   pack's [Safety](plugins/prior-art/README.md#safety) section has the rest.
