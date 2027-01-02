"""Support-scripting CLI for the lemmi-ai-kit Claude Code / Codex plugin.

The plugin is the only installation mechanism for the kit's skills. This CLI is
NOT a user-facing installer — it is the deterministic helper the plugin's
`kit-setup` skill shells out to (and a dev tool for this repo):

- `scaffold` — place the project-owned files (AGENTS.md, CLAUDE.md, .ai/) into a
  project, with the CLAUDE.md skill index rendered from the shipped catalog; with
  `--team-pack`, a team setup's, the team kit file `.ai/team-kit.toml` too; with
  `--docs-home`, the places of a team's tasks and docs and its CONTRIBUTING.md; with
  `--no-ai-folder`, a monorepo's service folder, AGENTS.md and CLAUDE.md alone. A target that is
  a `.ai` folder or lies inside one, in any letter case, is refused with exit 2 in every mode.
- `list` — print the skill catalog (name, profile, invocation, summary).
- `lint` — validate the project's `.ai/` pipeline data files; its `learnings` target reads
  the learnings store, the legacy buffer `.ai/learnings.md` and the files of `.ai/learnings/`,
  of the kit project as `learnings-file` resolves it (a `kit project:` note on stderr when that
  is not `--project`; exit 2 when the kit project cannot be resolved). A target that finds no
  hand-off, or no entry in its log or store, ends in `NOTHING TO CHECK` with exit 0, never in
  `LINT PASSED`, and `lint all` names each such part above its verdict.
  Its `instructions` target measures the instruction file Codex loads at the project root (its
  `AGENTS.override.md`, else `AGENTS.md`) against the byte budget, `project_doc_max_bytes` from
  `.codex/config.toml` or 32,768, and reports the bytes of the global one in `$CODEX_HOME` or
  `~/.codex`, which Codex loads whole outside that budget, on a line of their own: report-only,
  exit 0, or 2 for the root's instruction file or a config it cannot read (a global file it
  cannot read is a NOTE, and a budget of 0 puts the whole file past the cut).
  Its `body` target reads a pull request's text before it is posted (`lint body FILE`, never part
  of `lint all`): a literal backslash-n outside code (a fence, an indented block or an inline code
  span), a line of the clone's body deny list
  (`info/pr-body-deny-list` in its git folder) or, with `--names-from DIR`, a file name of that
  folder, a role or relationship word beside a feedback verb and, with `--no-attribution`, an attribution line. Report-only: exit 0 with findings,
  1 with `--strict`; 2 when it could not read the body, and when it could not read the list or
  git's folder unless `--strict` and a finding make it 1, `names: NOT CHECKED` printed either
  way; with no list it says names were not checked and exits 0, or 2 under `--strict` when there
  is no finding (see `body_lint.py`).
  Its `blocks` target, never part of `lint all`, checks that the kit's marked blocks in
  `AGENTS.md` and `CLAUDE.md` are whole before kit-setup's refresh replaces one: each begin marker
  with its end, each id once, no block inside another, each marker alone on its line, no git
  merge conflict mark inside a block (the first or the last line of a conflict as git writes it:
  exactly seven `<` or `>` signs, then a blank or the end of the line; one in a code fence is not
  named, and neither is a left-over line of seven `=` signs or seven pipes). It writes nothing and
  is report-only: its last line is `BLOCKS OK` or `BLOCKS BROKEN` with exit 0, or
  `BLOCKS NOT CHECKED` with exit 2 for a file that is there and cannot be read. Neither file, a
  FILE, `--list-entries`, `--list-commands`, `--stand-in`, `--check-digests`, `--print-digest`,
  `--strict` or `--no-attribution` is an `error:` line with exit 2; it ignores a `--since` date
  (one that is no date is that `error:` line) and `--resolve-anchors` (see `block_check.py`).
  Its `overview` target, `lint overview FILE`, never part of `lint all`, names each table row of a
  spec's overview whose cells are not as many as its header's, with both counts: a page drops a
  cell past the last column, so an answer or an approval in it is not seen. It names each run of
  lines that start with a pipe and are in no table too: a row below a blank line, or a table that
  lost its delimiter row. The lines of a comment are none of a table's. It writes nothing and
  is report-only: its last line is `OVERVIEW OK` or `OVERVIEW BROKEN` with exit 0, or
  `OVERVIEW NOT CHECKED` with exit 2 for a file that it cannot read, that holds no table or whose
  comment is never closed. It
  takes no other option than `--project`.
- `learnings-file` — print the learnings store file a session writes its lessons to:
  `.ai/learnings/<slug>.md` for `--task <slug>` (`<YYYY-MM-DD>-<topic>.md` for `--topic`), or,
  when that file holds a change no commit holds, or is absent here while the tip of a branch or
  another ref holds it, the first part file `<slug>--2.md` to `<slug>--9.md` for which neither is
  true. Its only write is the one file it prints, created empty and exclusively when it is new,
  with the folders `.ai/` and `.ai/learnings/` when they are absent. The store is the
  kit project's (`workspace.kit_project`), for a service the team map lists its team project's;
  when that is not `--project`, the path is printed absolute, with a `kit project:` note on
  stderr. Exit 0 printed, 1 the part files 2 to 9 all taken, 2 a usage error, a folder it cannot
  read or create, a kit project that cannot be resolved (a team project beside the
  service that cannot be read, two team maps that list it) or whose path stdout cannot
  print.
- `audit-skills` — audit a project's `.claude/skills/` (in a checkout of this kit,
  its bundled skills when that folder is absent) against the mechanical subset of
  the skill-review checklist; under `--fail-on`, a finding at the threshold exits 1,
  and otherwise a run that found no skill folder to audit exits 2.
- `publish-check` — the pre-publish guard: refuse to publish while the plugin
  payload carries files git does not track, or has changed since its version was
  set. Maintainer-facing, not adopter-facing.
- `new-pack` — scaffold a new plugin pack from the repo's pack template.
  Maintainer-facing: it runs in a checkout, and it registers nothing.
- `brief-check` — the multi-service brief lint: one brief's Service section against
  the workspace's team map. Read-only unless `--write-baseline`; see `brief_check.py`.
- `spec-check` — the multi-service drift check: a workspace's team map against its
  child repositories and, with a spec, the spec's declared ids against each other; without a
  spec, also each service's freshness since the last `service-index --write`. Read-only unless
  `--write-baseline`, which writes nothing and exits 2 when a service's freshness could not be
  measured. Exit 0 clean, 1 findings, 2 could not measure or no verdict, and 2 too when a
  service's freshness could not be measured and no finding is left; see `spec_check.py`.
- `spec-lists` — the lists that one spec keeps by hand, held to each other: the change rows of its
  overview, its tasks, its cases and its Traceability Matrix. Read-only. Exit 0 no finding, 1
  findings, 2 could not measure or nothing to compare; a note sets no exit code; see
  `spec_lists.py`.
- `service-index` — propose a workspace's team map and overview from what each service
  repository declares, and the provenance block that records the kit's values and the source
  files each service was read from (a dry run prints the would-be block, a write prints no
  digest); with `--write`, put the three blocks into the tracked location's `.ai/team-map.md`,
  a pointer to it into its AGENTS.md and the team block into the CLAUDE.md of the folder that
  holds the services (one it creates also imports the team project's AGENTS.md), and write
  nothing else; with `--in-agents-md`, keep or return to the old layout,
  the team map and the overview in that AGENTS.md, no provenance block and no team block.
  A service whose clone differs from the last write's is held until `--accept <service>`, and
  once a team map exists a git folder with no row gets one only with `--add <name>`. A dry run with
  `--rules-draft FILE` also says whether the team block fits its limit with that draft. In a
  monorepo its services are the service folders its declarations or `.ai/service-folders.txt`
  name. Exit 0 every declared source read, 2 could not measure or refused. See
  `service_index.py`.
- `team-map` — print a workspace's team map, or one service's row, and the file it was read
  from, found as the multi-service checks find it (`workspace.find_team_map`); then each
  printed service's freshness, one line per service, a `not indexed: nested (<path>)` line for
  the git repositories one folder too deep to be services, and a sentence on what freshness
  cannot see. With `--view` it prints the lead's table instead: counts, then for each service its
  owner, the day its row last changed, where its values came from, its freshness and whether it is
  cloned here; see `team_view.py`. Read-only. Exit 0 printed, 1 no such service, 2 could not
  measure.
- `team-project` — a team member's checks of a team project: `status` compares the installed
  kit's release with the team's, lists each service of the team map with its state and prints
  `git clone -c core.longpaths=true -- <url> <folder>` for each missing one whose values pass the
  checks, and says
  whether the CLAUDE.md of the folder the services sit in holds the current team block, and in
  the specs layout whether it imports the specs repository's AGENTS.md; `preflight` lists the
  files a first commit would hold (on a later push with `--branch` it only counts them) and
  refuses what must not be pushed, the name of the branch (`--branch`) and the text of the pull
  request (`--text`) included;
  `parent-claude` shows, and with `--write` writes, the workspace folder's CLAUDE.md with the
  team block and that import in the specs layout; `where` prints the team project that the folder
  of `--from` belongs to: its path, layout, default branch and docs home, and the folder of its
  services. Read-only but for that write: it contacts no remote and runs git only in the team
  project, and for `where` in a service whose `.git` is a file (a worktree, a submodule) to find
  its main checkout. Exit 0 ready, 1 something left or refused, or no team project found, 2 could
  not measure. See `team_project.py`.
- `cite-check` — resolve one document's line citations (`path:line`, `<commit>:path:line`,
  `wt:path:line`, a pinned GitHub URL), check that each pinned commit is held by a ref that is
  no backup, and hand each claim to a reader as a task. Read-only but for the `--tasks` file.
  With `--tree`, read a path that begins with a tree's name in that tree. With `--quotes`, also look
  for each quote in the lines cited beside it. With `--links`, follow the
  relative links of a page or a folder instead; see `cite_check.py`.
- `board` — how far along a plan is, read from its `tasks.md` files: each file's closed, ready
  and blocked tasks, then `Progress: <n> of <N> plan tasks closed` with an estimate only from
  measured closing times that names its basis, and a `may be stale` note when a newer hand-off
  of the plan exists. Read-only. Exit 0 read and sound, 1 a broken graph, 2 a file it could not
  read (no Progress line; each line says how to fix it); see `plan_board.py`. With `--page`, in
  place of the plans, one page that shows where every task of a team project stands, from the
  headers of the files in its `tasks/`, on disk or in one commit (`--ref`). The page is printed
  alone on stdout, or written to `PROGRESS.md` (`--write`, its only write), or left out
  (`--check`); problems, notes and counts go to stderr. Exit 0 good, 1 a file that is not
  readable or a spec whose tasks.md is not, 2 nothing built or not written; see
  `progress_page.py`. With `--page --compare`, in place of the page, the tasks of the default
  branch against the states of their pull requests, from a file an agent wrote: it writes
  nothing and asks no git host. Exit 0 also when tasks differ, 1 a file that is not readable,
  2 nothing compared; see `task_compare.py`.
- `team-docs` — the docs of a team project, on disk or in one commit (`--ref`): `stale` says which
  may be out of date, because the code they cover is another one on the default branch of a
  service, as last fetched, and `changes` lists the change lines of all docs since a day.
  Read-only, and it fetches nothing. The report is alone on stdout; notes go to stderr. Each
  judges the lines it prints: `stale` the header lines, `changes` the change lines. Exit 0 these
  read in each doc, also when a service could not be checked, 1 such a line or a file does not
  read, 2 nothing done; see `team_docs.py`.
- `leak-check` — the keys that a commit would keep: in what is staged in the repository of the
  current folder or of `--project`, with `--commits <from>..<to>` in each commit of a range, its
  message included, or with `--history` in every commit that a branch or a tag holds, with a line on
  stderr after each step. It names file, line and kind, never a value, and writes nothing. A `note:`
  names characters that nobody sees in a file that agents follow, and changes no exit code. Exit 0 nothing
  found, 1 something found, 2 nothing staged, no such range or a file it could not look at; see
  `commit_keys.py`.
- `usage` — record a task's kit usage in the usage ledger, and share it when a team opts in:
  `usage append` takes the counts of an extractor aggregate, `usage lessons` the entries of the
  learnings store. Appends to `.ai/usage/ledger.jsonl` and creates its lock file
  `.ai/usage/ledger.jsonl.lock` beside it; a run that shares then writes one new team file, the
  records its team repository lacks, under that repository's `.ai/team-usage/`, and nothing
  else. Exits 0 when nothing was recorded, printing why. `usage sweep` records a window's
  sessions no hand-off or close recorded (the extractor writes its output under
  `.ai/tmp/usage-sweep/`) and shares as they do, and `usage table` prints the window's usage
  table, writing nothing. `usage check`, the team's gate, judges a change to its
  `.ai/team-usage/` from git alone and writes nothing: it exits 0 with no finding, 1 with a
  finding and 2 when it could not measure. See `usage_commands.py`, `usage_ledger.py`,
  `usage_sweep.py`, `usage_share.py`, `usage_report.py`, `usage_tokens.py` and
  `usage_check.py`.
- `settings` — every setting of the kit in one project: its value, whose it is (the kit's, the
  team's in `.ai/team-kit.toml`, or the person's in `~/.lemmi-ai-kit.toml`), what it changes,
  each line that does not count, and below them what other files decide, shown only. Writes
  nothing. Exit 0 printed, 1 a line does not count; see `settings.py`.
- `hook-check` — whether Core's hooks work on this computer: it starts each registered one once,
  in a throwaway project that switches it on, with a call that it has to answer, and each guard once
  more with one that it has to let through. Below that, when the client last called the guards and the
  session counter in one project (`--project DIR`). Writes nothing outside that throwaway folder. Exit 0
  each is confirmed, 1 one is unproven, 2 the registration cannot be read; see `hook_check.py`.

`lint` and `audit-skills` exist because a skill cannot address a *sibling* skill's
script portably; see `checks.py` for why that made them subcommands instead. Both
are read-only and write nothing, so they are safe to run from parallel sessions.
`learnings-file` is safe there for another reason: a file it prints that is not there yet it
creates exclusively, so two sessions that run it at once never get the same new file.

Every option that takes one value is refused, exit 2, when it is given twice, before any command
runs (`_GivenOnce`): argparse alone would keep the last value and drop the first without a word.
A blank project or target folder is refused there too.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import sys
import tomllib
import traceback
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from functools import partial
from pathlib import Path
from typing import cast

from lemmi_ai_kit import (
    __version__,
    accepted_findings,
    block_check,
    body_lint,
    brief_check,
    checks,
    cite_check,
    clone_facts,
    commit_keys,
    hook_check,
    leak_check,
    link_text,
    plan_board,
    plans_lint,
    progress_page,
    provenance,
    publish,
    scaffold,
    service_index,
    settings,
    spec_check,
    spec_lists,
    spec_tables,
    task_files,
    team_docs,
    team_project,
    team_view,
    usage_check,
    usage_commands,
    usage_report,
    usage_sweep,
    whole_file,
    workspace,
)
from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.manifest import (
    PACKS,
    ManifestError,
    assets_root,
    load_manifest,
    repository_root,
    skills_root,
)

# The folder that holds a project's kit files. `scaffold` writes into `<target>/.ai/`, so a target
# that is a `.ai` folder, or lies inside one, would get a second kit tree inside the first.
_KIT_FOLDER = ".ai"

# A `lint` target that is a parser choice and a branch of `_cmd_lint`, never a member of
# `checks.LINT_TARGETS`: `lint all` runs every member of that.
_OVERVIEW_TARGET = "overview"

# The namespace attribute where `_GivenOnce` keeps, for one parse, the options it has stored.
_GIVEN = "_options_given"

# The options and the positional that name the folder a command reads. A blank value is what a shell
# passes for a variable that is not set, and `Path("")` is the working directory: under `uv
# --directory` that is the kit's own folder, which would be checked in the project's place.
_FOLDERS = ("project", "target")


class _GivenOnce(argparse.Action):
    """argparse's store action, except that an option given a second time is refused, exit 2,
    before any command runs: argparse alone keeps the last value and drops the first without a
    word, so `lint --project A --project B` would check B. Whether an option was given is kept
    for the parse, never read from its value, so an option with a default given once, such as
    `audit-skills --fail-on` (default `none`), is stored, not refused. A positional is consumed
    once per parse and is stored as argparse stores it."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if self.option_strings:
            given = cast("set[str]", vars(namespace).setdefault(_GIVEN, set()))
            if self.dest in given:
                raise argparse.ArgumentError(
                    self, "given twice, but it takes one value: give it once"
                )
            given.add(self.dest)
        if self.dest in _FOLDERS and isinstance(values, str) and not values.strip():
            raise argparse.ArgumentError(
                self,
                "is blank, as a variable that is not set gives it: name the folder",
            )
        setattr(namespace, self.dest, values)


class _Parser(argparse.ArgumentParser):
    """The program's parser. argparse registers its store action on each parser as it builds
    it, and builds each subcommand's parser from its parent's class; this parser registers
    `_GivenOnce` in its place, so every option added with no `action=`, under any subcommand,
    refuses a second use. An option meant to repeat says so with `action="append"`."""

    def register(self, registry_name: str, value: object, object: object) -> None:
        if registry_name == "action" and value in (None, "store"):
            object = _GivenOnce
        super().register(registry_name, value, object)


# argparse %-formats every help string when it renders one, and a subparser's own help= renders only
# in the top-level --help, which no per-command help test reads: write %% for a literal percent.
def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -m lemmi_ai_kit",
        description=(
            "Support scripts for the lemmi-ai-kit Claude Code / Codex plugin. "
            "Install via Claude: /plugin marketplace add lemmi-ukraine/lemmi-ai-kit — "
            "or Codex: codex plugin marketplace add lemmi-ukraine/lemmi-ai-kit"
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scaffold_p = sub.add_parser(
        "scaffold",
        help="place the project-owned AI config files (AGENTS.md, CLAUDE.md, .ai/) into a project",
    )
    scaffold_p.add_argument(
        "target",
        nargs="?",
        default=".",
        help="project root (default: current directory); a .ai folder, or a folder inside one, is refused",
    )
    scaffold_p.add_argument(
        "--force",
        action="store_true",
        help="overwrite locally modified managed files: everything placed under .ai/ except the state logs, the registers, .ai/.ignore and .ai/ruff.toml. Two exceptions: a template in .ai/templates/ or .ai/git-stacked-pr-workflow.md that differs from the kit's (edited, or an older kit version) is kept, and the kit's current copy is written beside it as <name>.kit-new; a file that is a link or resolves outside the project is left alone and listed",
    )
    scaffold_p.add_argument(
        "--reseed",
        action="store_true",
        help="also overwrite seed files (AGENTS.md, CLAUDE.md, .ai state logs and registers, .ai/.ignore, .ai/ruff.toml) and each template and stacked-PR page that differs from the kit's - destructive to project customizations. A file that is a link or resolves outside the project is left alone, as with --force",
    )
    scaffold_p.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change without writing",
    )
    scaffold_p.add_argument(
        "--diff",
        action="store_true",
        help=(
            "with --force or --reseed only: after the report, print a unified diff of each "
            "file the run overwrites (with --dry-run, would overwrite), before and after, in "
            "UTF-8. It prints the files' own text, never cut; line endings, a byte-order mark "
            "and the last newline are not compared"
        ),
    )
    scaffold_p.add_argument(
        "--team-pack",
        action="append",
        default=[],
        choices=PACKS,
        metavar="PACK",
        help=(
            "team setup in workspace mode: also seed .ai/team-kit.toml with the release part "
            "of the installed kit's version and each pack named (repeatable)"
        ),
    )
    scaffold_p.add_argument(
        "--docs-home",
        metavar="NAME",
        help=(
            "team setup in workspace mode: also make NAME, the folder of the team's docs, with "
            "its four folders, tasks/ and CONTRIBUTING.md; a folder or a page of the team's own is "
            "kept as it is, whatever the flags. The .ai/team-kit.toml that --team-pack makes "
            "records NAME as docs-home; one that stays, as it does but for --team-pack with "
            "--reseed, and names another folder stops the run"
        ),
    )
    scaffold_p.add_argument(
        "--no-ai-folder",
        action="store_true",
        help=(
            "place AGENTS.md and CLAUDE.md only, and no .ai/ folder: a monorepo's service "
            "folder, so the repository's top folder stays the kit project (not with "
            "--team-pack, whose file is under .ai/, nor with --docs-home)"
        ),
    )
    scaffold_p.add_argument(
        "--print-skills-index",
        action="store_true",
        help=(
            "print the kit's skill index as one marked skills-index block, in UTF-8, "
            "for a CLAUDE.md the scaffold kept, and write nothing (not with --force, "
            "--reseed, --dry-run or --diff)"
        ),
    )

    sub.add_parser("list", help="list the skills shipped by the plugin")

    learnings_file_p = sub.add_parser(
        "learnings-file",
        help="print the learnings store file a session writes its lessons to",
        description=(
            "Picks the one file under .ai/learnings/ a session writes its lessons to, and "
            "prints its path from the project root. The store is the kit project's: for a "
            "service the team map lists and that holds no .ai/ of its own, its team project's. "
            "When that is not the project root, the path printed is absolute, with a 'kit "
            "project:' line on stderr first; a kit project that cannot be resolved (a team "
            "project beside the service that cannot be read, two team maps that list it) or "
            "whose path stdout cannot print exits 2, writing nothing. Run it once, at the "
            "first lesson, and "
            "write only to that path. It picks <slug>.md when that file is absent and no ref "
            "holds it, or when it is there and holds no change a commit does not hold (an "
            "untracked or ignored file holds one, and a file git cannot answer for is taken as "
            "held); otherwise the first part file <slug>--2.md to <slug>--9.md of which the same "
            "is true, so the sessions of one task that each commit their lessons share one part "
            "file. A ref holds a file when its tip does: every branch (the "
            "current one too), remote-tracking branch as last fetched and tag of the store's "
            "repository, or any other ref, such as one under refs/backups or the stash, an old "
            "one too, because a new file of that name would stop the merge of that branch. A "
            "file that is only uncommitted in another worktree is on no ref and is not seen. When "
            "git cannot say what the refs hold, a 'note:' line on stderr says so and the working "
            "tree alone decides. A file it picks that is not there yet it creates, "
            "empty and exclusively, so two sessions never get the same new file; it writes "
            "nothing else but the folders .ai/ and .ai/learnings/ when they are absent. Exit 0 "
            "printed, 1 the part files 2 to 9 all taken (no file written: report the lesson in "
            "the hand-off), 2 a usage error or a folder it cannot read or create."
        ),
    )
    learnings_file_p.add_argument(
        "--task",
        metavar="SLUG",
        help="the task's slug: 2 to 5 lowercase words or numbers joined by hyphens, at most "
        "40 characters, and no date (give exactly one of --task and --topic)",
    )
    learnings_file_p.add_argument(
        "--topic",
        metavar="TOPIC",
        help="for a session with no task: a slug-shaped topic; the file is named "
        "<YYYY-MM-DD>-<topic>.md for today's date (give exactly one of --task and --topic)",
    )
    learnings_file_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "project root (default: from the working directory up, the nearest folder "
            "holding .ai/, else the nearest holding .git; exits 2 when there is none)"
        ),
    )

    instruction_files = (
        f"{checks.INSTRUCTIONS_FILE} or {checks.INSTRUCTIONS_OVERRIDE}, "
        f"{checks.CODEX_CONFIG} and the global Codex file"
    )
    lint_p = sub.add_parser(
        "lint",
        help=(
            "validate the project's .ai/ pipeline data files, and read the instruction "
            f"files Codex loads ({instruction_files}) to measure the root's against "
            "Codex's byte budget"
        ),
        description=(
            "Structural and format lint for the .ai/ data files. Structural checks "
            "(heading order, append damage) always run file-wide; --since gates only "
            "the per-entry format checks. The 'learnings' target reads the store of the kit "
            "project, as learnings-file picks it: for a service the team map lists that holds "
            "no .ai/ of its own, its team project's, named on stderr; every other target "
            "reads --project. The 'changelog' target also asks git when AGENTS.md or "
            "CLAUDE.md changed and notes each such day without a heading in the log, over the "
            "log's last four weeks or from --since; such a note never fails. "
            "A target that finds no hand-off, or no entry in its log or store, ends in NOTHING "
            "TO CHECK, exit 0; 'all' names each such part above its verdict. "
            "The 'body' target, never part of 'all', reads "
            "a pull request's text before it is posted. The 'blocks' target, never part of "
            "'all', checks the kit's marked blocks in AGENTS.md and CLAUDE.md before a "
            "refresh. The 'overview' target, never part of 'all', names the table rows of a "
            "spec's overview with more or fewer cells than their header, or in no table. "
            "The 'plans' target, never part of 'all', names each row of an execution plan whose "
            f"'{plans_lint.COLUMN}' cell holds none of {', '.join(plans_lint.WORDS)}. "
            "The 'instructions' target, part of 'all', "
            f"reads the instruction files Codex loads ({instruction_files}) and "
            "measures the root's file against the byte budget; in a folder of a repository, such "
            "as a monorepo's service folder, together with those of the folders above it."
        ),
    )
    lint_p.add_argument(
        "target",
        nargs="?",
        default="all",
        choices=(
            "all",
            *checks.LINT_TARGETS,
            body_lint.TARGET,
            block_check.BLOCKS_TARGET,
            _OVERVIEW_TARGET,
            plans_lint.TARGET,
        ),
        help=(
            "which data file to lint, or 'instructions' to measure the instruction file "
            "Codex loads at the root against its byte budget, or 'body' to read a pull "
            "request's text before it is posted, or 'blocks' to check that the kit's "
            "marked blocks in AGENTS.md and CLAUDE.md are whole, or 'overview' to name the "
            "table rows of a spec's overview with a wrong number of cells, or 'plans' to name "
            f"the rows of an execution plan with no allowed '{plans_lint.COLUMN}' word (the last "
            "three report-only: exit 0 with findings, 2 for a file they cannot read) (default: "
            "all; 'body', 'blocks', 'overview' and 'plans' are never part of it)"
        ),
    )
    lint_p.add_argument(
        "file",
        nargs="?",
        metavar="FILE",
        help=(
            "with 'handoffs', check only this hand-off; with 'learnings', check only this "
            "file of the store and say how many entries were read in it, its Repeats fields "
            "still looked up in the whole store; with 'body', the file that holds "
            "the pull request's text; with 'overview', the spec's overview.md; with 'plans', "
            "one plan (default: each .specs/*/execution-plan.md); write it "
            "right after the target. A relative path "
            "resolves against the project root, not the working directory (with 'learnings' "
            "against the root of the project whose store is read). With "
            "'handoffs', a README named here is checked too, and after the note's own "
            "findings it names the notes in .ai/handoffs/ of the note's 'Task:' slug dated "
            "later, latest date first, then those of its own day (a file name orders days, "
            "not the notes of one day), and says it could not look when .ai/handoffs/ "
            "cannot be listed: a report, which never changes the exit"
        ),
    )
    lint_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "project root (default: from the working directory up, the nearest folder "
            "holding .ai/, else the nearest holding .git; exits 2 when there is none)"
        ),
    )
    lint_p.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        help="apply per-entry format checks only to entries dated on or after this (default: every entry)",
    )
    lint_p.add_argument(
        "--list-entries",
        action="store_true",
        help=(
            "print the entry inventory (line, title, per-section counts) instead of linting; "
            "for 'learnings', of each file of the store under its path, or of the FILE alone, then "
            "their total, and exit 2 when a part of the store cannot be read"
        ),
    )
    lint_p.add_argument(
        "--resolve-anchors",
        action="store_true",
        help=(
            "also check that hand-off 'Durable anchors' resolve in git, and that a commit "
            "is held by a branch, remote-tracking branch, tag or HEAD and not only by a "
            "backup ref or by no ref (shells out per anchor; reported as notes). Prints the "
            "refs it judged against; when git cannot answer it prints NOT CHECKED and exits "
            "2, or 1 when a finding already fails the run, except with --check-digests, "
            "where anchors git could not check exit 2 even with a finding"
        ),
    )
    lint_p.add_argument(
        "--list-commands",
        action="store_true",
        help=(
            "with 'handoffs', print each Preconditions and Verification command with "
            "its line, section and expected result instead of linting; runs nothing"
        ),
    )
    lint_p.add_argument(
        "--stand-in",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help=(
            "with --list-commands, fill <NAME> in the listed commands with VALUE "
            "(repeatable); a command with a <NAME> left unfilled is marked UNRESOLVED. "
            "NAME may hold single spaces: quote the pair, as in 'project root=DIR'"
        ),
    )
    lint_p.add_argument(
        "--check-digests",
        action="store_true",
        help=(
            "with 'handoffs' and a FILE, also recompute the sha256 of each document the "
            "hand-off's '## Durable anchors' records in a 'Digest:' line (CRLF read as "
            "LF), after the usual lint of the note: exit 1 for a document that changed or "
            "a finding of the note's own lint, 2 for a document missing or unreadable, "
            "anchors that --resolve-anchors could not check, or a note with no Digest "
            "line and no finding. On a changed document it also says when the task has no "
            "later note and none of the same day, or why it could not look, whatever the "
            "cause; an unlisted .ai/handoffs/ is said on every named run, changed or not"
        ),
    )
    lint_p.add_argument(
        "--print-digest",
        metavar="PATH",
        help=(
            "with 'handoffs', print the 'Digest:' line that records PATH's sha256 (CRLF "
            "read as LF) for a hand-off's '## Durable anchors', instead of linting; PATH "
            "is relative to the project root"
        ),
    )
    lint_p.add_argument(
        "--strict",
        action="store_true",
        help=(
            "with 'body', exit 1 on a finding (the default is report-only, exit 0) and "
            "exit 2 when no finding is left and the clone has no body deny list; a list "
            "or a body that cannot be read exits 2 either way, unless a finding came first"
        ),
    )
    lint_p.add_argument(
        "--no-attribution",
        action="store_true",
        help=(
            "with 'body', also report an attribution line (a co-author trailer, or a line "
            "saying a tool generated the text); off by default, because that rule is the "
            "repository owner's, not every adopter's"
        ),
    )
    lint_p.add_argument(
        "--names-from",
        metavar="DIR",
        help=(
            "with 'body', look for the file names in DIR too (each without its extension), "
            "beside the clone's body deny list; nothing is written. Every file counts, so keep "
            "only pages named after a person or customer there. A relative path resolves "
            "against the project root. Exit 2 when DIR cannot be read or gives no name"
        ),
    )

    audit_p = sub.add_parser(
        "audit-skills",
        help=(
            "audit a project's .claude/skills/ (in a checkout of this kit, its bundled "
            "skills when that folder is absent) against the review checklist"
        ),
        description=(
            "The mechanical subset of the skill-review checklist. Findings are review "
            "input, not process failures, so the default exit code is 0 -- use --fail-on "
            "to gate on a severity. Under --fail-on, a finding at that severity or worse "
            "exits 1; otherwise a run that found no skill folder to audit exits 2: it "
            "could not measure the fleet, which is never a pass. An empty .claude/skills/ "
            "still has CLAUDE.md's index checked, so a ghost listing there is a MAJOR "
            "finding; with no .claude/skills/ at all (outside a checkout of this kit) no "
            "check runs, so such a listing goes unmeasured."
        ),
    )
    audit_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "project root (default: from the working directory up, the nearest folder "
            "holding .ai/, else the nearest holding .git; exits 2 when there is none)"
        ),
    )
    audit_p.add_argument(
        "--skills-dir",
        metavar="DIR",
        help=(
            "directory of skills to audit (default: <project>/.claude/skills, or the "
            "kit's own bundled skills tree when that is absent and the project is a "
            "checkout of this repo). To audit a copy, copy the folder that holds "
            "skills/ whole, so the plugin manifest (.claude-plugin/plugin.json or "
            ".codex-plugin/plugin.json) and the files a SKILL.md links outside its own "
            "folder, such as the pack README.md, come with it; otherwise the copy's "
            "location shows up as ghost listings, missing links and shared names"
        ),
    )
    audit_p.add_argument(
        "--leave-out",
        metavar="FOLDER",
        help=(
            "name of one folder in the skills directory that holds pages the skills share and "
            "is no skill; the report names it"
        ),
    )
    audit_p.add_argument(
        "--fail-on",
        choices=("none", "blocker", "major", "minor"),
        default="none",
        help=(
            "exit 1 when a finding at this severity or worse is present, otherwise 2 "
            "when no skill folder was found to audit (default: none)"
        ),
    )

    publish_p = sub.add_parser(
        "publish-check",
        help="pre-publish guard: refuse to publish while the payload carries untracked or ignored files, or changed under an unchanged version",
        description=(
            "An install from a local folder takes the WORKING tree, not the git tree, so anything "
            "sitting under a pack directory ships to whoever installs. Exit 0 clean, "
            "1 blocked, 2 could not be measured. There is deliberately no flag to "
            "excuse a path: the tree must be EMPTY, not 'only my files'. It also "
            "blocks a pack whose payload changed since its version string was set, "
            "which needs the full history: a shallow clone exits 2."
        ),
    )
    publish_p.add_argument(
        "--repo",
        metavar="DIR",
        help="checkout to inspect (default: nearest ancestor of the working directory with .git/)",
    )

    new_pack_p = sub.add_parser(
        "new-pack",
        help="scaffold a new plugin pack from plugins/_template",
        description=(
            "Copies the pack template into `plugins/<name>/`, substituting the "
            "placeholders and renaming the example skill. Maintainer-facing: it runs "
            "in a checkout of the kit. It deliberately REGISTERS NOTHING -- the "
            "marketplace manifests, the pack enum and the asset manifest are reviewed "
            "chokepoints, and it prints them as a checklist instead of editing them."
        ),
    )
    new_pack_p.add_argument(
        "name",
        help="pack directory name, e.g. `rust` (becomes plugins/<name>/)",
    )
    new_pack_p.add_argument(
        "--skill",
        metavar="NAME",
        help="name for the pack's first skill (default: <name>-conventions)",
    )
    new_pack_p.add_argument(
        "--plugin-name",
        metavar="NAME",
        help="plugin id in both marketplaces (default: lemmi-ai-kit-<name>)",
    )
    new_pack_p.add_argument(
        "--display-name",
        metavar="TEXT",
        help="human-readable name (default: derived from the plugin name)",
    )
    new_pack_p.add_argument(
        "--description",
        metavar="TEXT",
        help="one-line description for both plugin manifests",
    )
    new_pack_p.add_argument(
        "--author",
        metavar="NAME",
        help=(
            "author credited in both plugin manifests (default: the package author "
            "from pyproject.toml). REQUIRED, with --plugin-name, for a pack this "
            "repo's owner did not write: the author field is a provenance label"
        ),
    )
    new_pack_p.add_argument(
        "--author-url",
        metavar="URL",
        help="author URL (default: the repository URL with its last segment dropped)",
    )
    new_pack_p.add_argument(
        "--repo",
        metavar="DIR",
        help="checkout to write into (default: nearest ancestor of the working directory with .git/)",
    )
    new_pack_p.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would be written without writing",
    )

    # Neither check takes a shortened option: argparse would otherwise read `--write`,
    # service-index's own write flag, as `--write-baseline`, which writes the accepted-
    # findings file that only a person writes on purpose.
    brief_check_p = sub.add_parser(
        "brief-check",
        allow_abbrev=False,
        help="the multi-service brief lint: one brief's Service section against the team map",
        description=(
            "Reads one brief and the workspace's team map: the brief's Service section, "
            "its pinned contracts, its write scope and the paths it cites. A brief with no "
            "Service section gets no verdict. Read-only unless --write-baseline. Exit 0 "
            "clean, 1 findings, 2 could not measure or no verdict. Every path is absolute."
        ),
    )
    brief_check_p.add_argument(
        "brief",
        metavar="FILE",
        help="the brief file, absolute",
    )
    brief_check_p.add_argument(
        "--workspace",
        required=True,
        metavar="DIR",
        help="the workspace folder, absolute: its team map names the services",
    )
    _baseline_options(brief_check_p)

    spec_check_p = sub.add_parser(
        "spec-check",
        allow_abbrev=False,
        help=(
            "the multi-service drift check: a spec's declared ids against each other and the "
            "workspace, and without --spec each service's freshness"
        ),
        description=(
            "Reads the workspace's team map and child repositories and, with --spec, the "
            "spec's design.md, tasks.md and briefs; each --flows document adds its "
            "contract: hops. Only declared ids are compared. Without --spec it also judges "
            "each service's freshness since the last service-index --write, in your clone and "
            "on the shared branch (the default branch of the service's remote origin, as last "
            "fetched, read through git): changed since read is a finding, and a difference in "
            "only one of the two is a note and no finding. Read-only unless "
            "--write-baseline, which writes nothing and exits 2 when a service's freshness "
            "could not be measured. Exit 0 clean, 1 findings, 2 could not measure or no "
            "verdict, and 2 too when a service's freshness could not be measured and no "
            "finding is left. Every path is absolute."
        ),
    )
    spec_check_p.add_argument(
        "--workspace",
        required=True,
        metavar="DIR",
        help="the workspace folder, absolute: its child repositories are the services",
    )
    spec_check_p.add_argument(
        "--spec",
        metavar="DIR",
        help="the spec folder, absolute; without it only the workspace scan runs",
    )
    spec_check_p.add_argument(
        "--flows",
        metavar="FILE",
        action="append",
        default=[],
        help="a flow document, absolute, whose contract: ids are checked (repeatable; needs --spec)",
    )
    _baseline_options(spec_check_p)

    spec_lists_p = sub.add_parser(
        "spec-lists",
        allow_abbrev=False,
        help="hold the lists that one spec keeps by hand to each other: changes, tasks, cases, matrix",
        description=(
            "Reads a Medium or Large spec's overview.md, requirements.md (or spec.md), tasks.md, "
            "test-cases.md (or the cases in test-plan.md) and test-plan.md, and names each place "
            "where two of their lists disagree: a change whose row and whose entry in tasks.md name "
            "other tasks, a change logged as a detail that edited a document of the spec, a matrix "
            "row that misses a case, a case that no task cites, and a cited case that nobody wrote. "
            "A document that is not there yet is named with the checks it leaves out. It writes "
            "nothing and prints ids and line numbers, no other text of the spec. Exit 0 no finding, "
            "1 findings, 2 a form it could not read, or nothing to compare; a note sets no exit code."
        ),
    )
    spec_lists_p.add_argument(
        "--spec", required=True, metavar="DIR", help="the spec folder, absolute"
    )

    service_index_p = sub.add_parser(
        "service-index",
        help="propose the workspace's team map and overview from what each service declares",
        description=(
            "Walks each child git repository of the workspace and reads only declared "
            "sources: build files, AGENTS.md and README.md, OpenAPI, .proto and GraphQL "
            "files and route tables. Without --write it prints the merged team map, the "
            "overview, the provenance block that records the kit's values and the source "
            "files each service was read from, the pointer, the kit values it changed, the "
            "fields the team must fill and every source it could not read; with --write it "
            "writes the three blocks into the tracked location's .ai/team-map.md, the pointer "
            "to it into its AGENTS.md and the team block into the CLAUDE.md of the folder that "
            "holds the services, never through a link, and nothing else, and prints no digest. "
            "A CLAUDE.md it creates also imports the team project's AGENTS.md. With "
            "--in-agents-md it keeps or returns to the old layout: the team map and the overview "
            "in AGENTS.md, no provenance block and no team block, and with "
            "--write the map file removed and an earlier write's team block taken out. Exit 0 "
            "every declared source read, 2 could not measure or refused, a provenance block it "
            "cannot read included. Every path is absolute."
        ),
    )
    service_index_p.add_argument(
        "--workspace",
        required=True,
        metavar="DIR",
        help="the workspace folder, absolute: its child repositories are the services",
    )
    service_index_p.add_argument(
        "--tracked-location",
        metavar="DIR",
        help=(
            "the folder that holds the team map, absolute: the workspace folder or a "
            "repository directly inside it; required until the team map records it"
        ),
    )
    service_index_p.add_argument(
        "--write",
        action="store_true",
        help=(
            "write the team map, the overview and the provenance block into the tracked "
            "location's .ai/team-map.md, the pointer into its AGENTS.md and the team block "
            "into the CLAUDE.md of the folder that holds the services; with --in-agents-md, "
            "the old layout instead"
        ),
    )
    service_index_p.add_argument(
        "--in-agents-md",
        action="store_true",
        help=(
            "keep or return to the old layout: the team map and the overview in the tracked "
            "location's AGENTS.md, and with --write its .ai/team-map.md removed, and .ai/ "
            "with it when nothing else is in it"
        ),
    )
    service_index_p.add_argument(
        "--accept",
        action="append",
        default=[],
        metavar="SERVICE",
        help=(
            "apply the held values of SERVICE, a service whose clone differs from the last "
            "write's, and record its clone's stamp (repeatable; names a service, never a "
            "column); a name that is no service of the team map is refused"
        ),
    )
    service_index_p.add_argument(
        "--add",
        action="append",
        default=[],
        metavar="SERVICE",
        help=(
            "give SERVICE, a git folder directly inside the team project that the team map "
            "has no row for, a row (repeatable); a name that is no such folder is refused"
        ),
    )
    service_index_p.add_argument(
        "--leave-out",
        action="append",
        default=[],
        metavar="SERVICE/FOLDER",
        help=(
            "no longer report FOLDER of SERVICE, a folder that this machine cannot list, such as old "
            "test output (repeatable); needs --because and --accepted-by, which the map keeps with "
            "the day and each run prints. A folder that can be listed is refused here and read "
            "wherever it can be"
        ),
    )
    service_index_p.add_argument(
        "--because", metavar="TEXT", help="why the --leave-out folders are left out"
    )
    service_index_p.add_argument(
        "--accepted-by",
        metavar="NAME",
        help="the person who accepted that the --leave-out folders are left out",
    )
    service_index_p.add_argument(
        "--rules-draft",
        metavar="FILE",
        help=(
            "a draft of rules for .ai/team-rules.md, absolute: say whether the team block fits its "
            "limit with the whole draft at the end of that file; it writes nothing (not with "
            "--write or --in-agents-md)"
        ),
    )

    team_map_p = sub.add_parser(
        "team-map",
        help="print the workspace's team map, or one service's row, read-only",
        description=(
            "Finds the workspace's team map as the multi-service checks do: in the workspace "
            "folder, then in each child repository, its .ai/team-map.md and then its "
            "AGENTS.md. Prints the table's header, its delimiter row and every row, or with "
            "--service that service's row, then the file it read; then, for each printed "
            "service in the order of its first row, a line freshness <service>: with its state: "
            "unchanged; only your clone differs, only the shared branch differs or changed "
            "since read, each with the files; or unknown with the reason. The shared branch is "
            "the default branch of the service's remote origin, as last fetched. Last comes a "
            "sentence on what freshness cannot see. With --view it prints the lead's table "
            "instead: counts, then one row per service with its owner, the day and the commit "
            "that last changed its row, how many of its values were read from files, typed or "
            "left empty, its freshness in a word or two, whether it is cloned here and the day "
            "its shared branch was last fetched, and below it the same day for the team project. "
            "Read-only: it opens the search's files and the printed services' read files, reads "
            "the shared branch, and with --view the map's history, through git and fetches "
            "nothing. Exit 0 printed, whatever the "
            "freshness, 1 no such service, 2 could not measure; exit 1 and 2 print one line "
            "and no freshness, and exit 1 a second line when this copy of the map is behind the "
            "team's. Every path is absolute."
        ),
    )
    team_map_p.add_argument(
        "--workspace",
        required=True,
        metavar="DIR",
        help="the workspace folder, absolute: the folder whose child repositories are the services",
    )
    printed = team_map_p.add_mutually_exclusive_group()
    printed.add_argument(
        "--service",
        metavar="NAME",
        help=(
            "the service whose row and freshness to print, named as its folder is; without "
            "it, the whole table and the freshness of each of its services"
        ),
    )
    printed.add_argument(
        "--view",
        action="store_true",
        help=(
            "for the team lead: counts, then one row per service with its owner, the day its row "
            "last changed, where its values came from, its freshness and whether it is cloned here"
        ),
    )

    team_project_p = sub.add_parser(
        "team-project",
        help=(
            "a team member's checks of a team project: release, services, first commit, the "
            "parent CLAUDE.md of the specs layout, and where the project is"
        ),
        description=(
            "status compares the installed kit's release with the team's .ai/team-kit.toml, "
            "then lists each service of the team map as present, present in a folder of another "
            "name, present with another remote, "
            "present without its files, present but not a repository, missing, refused or with no clone URL, and prints "
            "git clone -c core.longpaths=true -- <url> <folder> for each missing service whose "
            "values pass the checks. "
            "preflight lists the files a first commit of the team project would hold (on a later "
            "push with --branch it only counts them) and refuses a file under a service folder (one "
            "the map names, or a repository at any depth that the .gitmodules git tracks does not "
            "name) or a local-only folder, a file "
            "whose name says that it holds keys, such as .env, a key or a token of a known form, a "
            "URL with user information or a password, a password, a token or a secret in the query of "
            "an address, and an absolute home path, each in a file, in the message of a commit the "
            "push would send or in a text that --text names, a file or branch name that holds such a "
            "key or such a query, more than one branch where nothing was "
            "pushed to origin yet, and a detached HEAD on either push. Where something was pushed it "
            "reads what HEAD's unpushed commits, those of a merge in progress and the uncommitted "
            "changes hold, and no more. A refusal names the line and the oldest commit, never the "
            "value, and each run prints the forms and names it looks for. A git-lfs file whose "
            "content is not on this machine is could not measure. A 'left out:' line names a "
            "team file git ignores and changes no exit code. "
            "From a linked worktree status and parent-claude look at the main checkout for the "
            "services and the parent CLAUDE.md; in a monorepo status takes the worktree's own. "
            "status also says whether the CLAUDE.md of the folder the services sit in holds the "
            "current team block, and whether it imports the team project's AGENTS.md. "
            "parent-claude shows that CLAUDE.md with the current team block, and with the import "
            "when it has none, and with --write writes it; it refuses in any other layout. "
            "Both say why where no line can import that file. "
            "where prints, from a folder of the team project or of a service, a line each for the "
            "team project's path, its layout (parent, specs or monorepo), its default branch, its "
            "docs home inside it and the folder of its services. When only the default branch is "
            "not known, that line says how to correct it and the exit code is 2. A note says when "
            "the remote of the service it was asked from is not the Clone URL in the map, or could not "
            "be read. A repository "
            "inside a service, a service folder that is a link and, while the team map is kept in "
            "AGENTS.md, every service that is a repository of its own are not found. "
            "Nothing else writes, nothing contacts a remote, and git runs only in the team "
            "project, and for where in a service whose .git is a file (a worktree, a submodule) "
            "to find its main checkout. Exit 0 ready, 1 something left or refused, or for where "
            "no team project found, 2 could not measure. Every path is absolute."
        ),
    )
    team_project_p.add_argument(
        "action",
        choices=team_project.ACTIONS,
        help=(
            "status: the release, the services and the clone plan; preflight: the first "
            "commit; parent-claude: the workspace folder's CLAUDE.md in the specs layout; "
            "where: the team project a folder belongs to"
        ),
    )
    team_project_folder = team_project_p.add_mutually_exclusive_group(required=True)
    team_project_folder.add_argument(
        "--project",
        metavar="DIR",
        help="the team project, absolute: the repository that holds the team map",
    )
    team_project_folder.add_argument(
        "--from",
        dest="start",
        metavar="DIR",
        help="where only, in place of --project: any folder, absolute",
    )
    team_project_p.add_argument(
        "--write",
        action="store_true",
        help="parent-claude only: write the CLAUDE.md it shows",
    )
    team_project_p.add_argument(
        "--branch",
        metavar="NAME",
        help=(
            "preflight only: the name the branch gets on the host; without it the name of the local "
            "branch is checked. On a later push the files are then counted, not listed"
        ),
    )
    team_project_p.add_argument(
        "--text",
        action="append",
        default=[],
        metavar="FILE",
        help=(
            "preflight only, any number of times: a UTF-8 text that goes out beside the push, such as "
            "the title or the text of a pull request, absolute"
        ),
    )

    cite_check_p = sub.add_parser(
        "cite-check",
        help="resolve a document's line citations and check that each pinned commit is still held",
        description=(
            "Reads one document and resolves each line citation in it (path:line, "
            "<commit>:path:line, wt:path:line, a pinned GitHub URL) against the file it names: "
            "one reading, the file where its form reads it, inside the project root, as text, "
            "the lines in range. It refuses a citation with two readings (a line with no file, "
            "a ref that moves) and checks that each pinned commit is held by a ref that is no "
            "backup, as lint --resolve-anchors judges an anchor. It proves that a citation "
            "resolves, never that the lines support the claim. It reads the bytes as they are "
            "at the start of the run; a file that changes during the run is not noticed. It sees "
            "the refs this clone has: remote-tracking refs as of the last fetch, and backup refs "
            "only where they were made, so a fresh clone reports a commit that only a backup ref "
            "held elsewhere as unknown-commit. A commit held only "
            "by a tag, by another ref that is no backup, or by HEAD passes, and a backup kept "
            "under a name other than refs/backups/ or refs/scrub-backup/ reads as held. Aliases, "
            "symbol anchors, other hosts' line URLs, citations directly inside underscore "
            "emphasis, extensionless file names and commit ids in "
            "prose are left to the reader; a host name and a port written with no scheme "
            "(example.com:443) reads as a file name, so write a host as a URL. A line number "
            "written with a thousands separator (docs/a.md:1,234) is read as its first group, "
            "line 1: write the number without one. A path that begins with @ is read as an "
            "editor mention, without the @, so a folder at the project root whose name starts "
            "with @ is cited as ./@name/... A document that "
            "quotes dead citations as examples keeps them in a code fence or an HTML comment "
            "(in JSON, within one string), where they are not read. With --tasks it writes one reading task per claim that "
            "cites something, the cited lines quoted as they are: a line that holds a credential "
            "is quoted too, so keep the task file out of git. It writes nothing else. "
            "With --links it reads the relative links of a page, or of a folder's pages, and no "
            "citation. Exit 0 every citation it reads resolves and at least one was read, 1 findings, "
            "2 could not measure."
        ),
    )
    cite_check_p.add_argument(
        "file",
        metavar="FILE",
        help=(
            "the document: Markdown, or JSON when it is named *.json; with --links a Markdown "
            "page or a folder of them. A relative path "
            "resolves against the project root, not the working directory"
        ),
    )
    cite_check_p.add_argument(
        "--tree",
        metavar="NAME=DIR[@COMMIT]",
        action="append",
        default=[],
        help=(
            "a repository or folder that the document cites beside the project (repeatable): "
            "NAME/path:line is read in DIR, at COMMIT when one is given. A plain path that names no "
            "tree but is in one is a finding (ambiguous). DIR is relative to the project root or "
            "absolute"
        ),
    )
    cite_check_p.add_argument(
        "--quotes",
        action="store_true",
        help=(
            "also look for each text in quotation marks in the lines cited in the same sentence or "
            "table row. Notation is no difference; ... and [words put in] stand for any text. Listed "
            "and not judged: a quote with no citation beside it, and one of one or two words that is "
            "not found. Not read: single quotation marks, a block of quoted lines, code. A run that "
            "read no quote is not measured (exit 2)"
        ),
    )
    cite_check_p.add_argument(
        "--texts",
        metavar="DIR",
        help=(
            "with --quotes: a folder of saved texts (.md, .txt), such as sessions or web pages. A "
            "quote is looked for in the text that its sentence names by file name, by folder or by "
            "the first eight characters of an id. DIR is relative to the project root or absolute"
        ),
    )
    cite_check_p.add_argument(
        "--links",
        action="store_true",
        help=(
            "follow the relative links of FILE, or of each Markdown page of the folder FILE that "
            "git does not ignore, and the headings they name, and read no citation. A link that only "
            "its host can judge is listed with the reason and is no finding. Exit 0 every link it can "
            "judge leads somewhere and there was at least one, 1 a dead one, 2 a page or a target it "
            "could not look at, or no link to judge"
        ),
    )
    cite_check_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "project root (default: from the working directory up, the nearest folder "
            "holding .ai/, else the nearest holding .git; exits 2 when there is none)"
        ),
    )
    cite_check_p.add_argument(
        "--at",
        metavar="REV",
        help=(
            "read plain path:line citations at this commit instead of the working tree: use "
            "it when the document says which commit its citations are lines at. It must name "
            "a commit: a value that begins with '-', or is written as a path (with a "
            "backslash, from a root or a drive letter, or with a '..' segment), is refused "
            "before git is asked. It gets the same pinned-commit check"
        ),
    )
    cite_check_p.add_argument(
        "--clone",
        metavar="OWNER/REPO=DIR",
        action="append",
        default=[],
        help=(
            "the local clone a pinned GitHub URL of OWNER/REPO is read in (repeatable; "
            "OWNER/REPO is compared without case; DIR is relative to the project root or "
            "absolute and must be the top of a git work tree, or a bare repository). A URL "
            "with no clone is left to the reader"
        ),
    )
    cite_check_p.add_argument(
        "--tasks",
        metavar="OUT",
        help=(
            "write one reading task per claim that cites something to OUT, as Markdown in "
            "UTF-8 with LF line endings. OUT is relative to the project root or absolute; it is "
            "refused (exit 2, nothing written) when it exists, is FILE, or its folder is "
            "missing, so a reader's verdicts are never overwritten; the report is still printed"
        ),
    )

    board_p = sub.add_parser(
        "board",
        allow_abbrev=False,
        help=(
            "how far along a plan is: the closed, ready and blocked tasks of its tasks.md files; "
            "with --page, one page of all tasks of a team"
        ),
        description=(
            "Reads each named tasks.md: the '### Task <id>:' or '### T<n>:' blocks under "
            "'## Task List', each with a '- **Status**:' that begins [ ] (open) or [x] (closed) "
            "and a '- **Depends on**:'. Depends on is parts separated by commas or semicolons: "
            "None, tasks of this plan (Task 2, T2, 2, Tasks 1 and 3, Tasks 1 to 4) with a note "
            "in parentheses or words after them, or an outside wait, which keeps the task "
            "blocked. A note may not name a task the field does not, nor join a number that may "
            "be one ('and 3', 'Tasks 1 through 3'). Prints a line per file with its closed, "
            "ready and blocked tasks, then 'Progress: <n> of <N> plan tasks closed' and '; about "
            "<H> h left (measured over <k> closed tasks)' from the closing times ([x] Done "
            "2026-12-15T14:00Z), else '; ETA unknown'. A file it cannot read for certain gives "
            "no Progress line: each line names the file, the line and how to fix it. Not seen: a "
            "task straight under an HTML tag (<pre>, <div>, <details>) is counted though "
            "Markdown shows none, and a dependency a note names in words ('after task two') or "
            "as a number alone ('needs 3') is dropped. A hand-off of the plan newer than the "
            "file prints a 'may be stale' note. Writes nothing. Exit 0 read and sound, 1 a "
            "broken graph (a dependency that names no task, or a cycle), 2 a file it could not "
            "read, which wins over 1. With --page and no PLAN it reads the headers of the files "
            "directly in the tasks/ of a team project instead and builds one page that shows "
            "where every task stands. The page alone goes to stdout; the problems, the notes "
            "and the counts go to stderr. Exit 0 good, 1 a file that is not readable, or a spec "
            "whose tasks.md is not (the page is still built, and its total says when it is "
            "incomplete), 2 nothing built or not written. With --page --compare it prints, in "
            "place of the page, which tasks of the default branch do not fit the states of their "
            "pull requests, and exits 0 also when some do not."
        ),
    )
    board_p.add_argument(
        "plans",
        metavar="PLAN",
        nargs="*",
        help=(
            "a tasks.md, or a spec folder meaning its tasks.md; several give one total, a "
            "file named twice counted once. A relative path resolves against the project "
            "root, not the working directory; a plan outside the root is named from its "
            ".specs/ folder"
        ),
    )
    board_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "project root, whose .ai/handoffs/ the stale note reads when the project that "
            "holds a plan's .specs/ folder has none "
            "(default: from the working directory up, the nearest folder holding .ai/, else "
            "the nearest holding .git; exits 2 when there is none). With --page it is required: "
            "the absolute path of the team project"
        ),
    )
    board_p.add_argument(
        "--page",
        action="store_true",
        help="build the page of a team's tasks; takes no PLAN",
    )
    board_p.add_argument(
        "--ref",
        metavar="REF",
        help=(
            "with --page: build it from this commit or branch, not from the files on disk; "
            f"'{task_files.DEFAULT}' means the default branch of origin, as last fetched"
        ),
    )
    board_p.add_argument(
        "--write",
        action="store_true",
        help=(
            f"with --page: write the page to {progress_page.PAGE} of the team project. A page "
            "that this command did not write, or a link, is refused; one that would differ in "
            "its commit and day alone is left as it is"
        ),
    )
    board_p.add_argument(
        "--check",
        action="store_true",
        help="with --page: print no page, only the problems, the notes and the counts",
    )
    board_p.add_argument(
        "--date",
        metavar="YYYY-MM-DD",
        type=_usage_day,
        help="with --page: the day to build the page for (default: today)",
    )
    board_p.add_argument(
        "--compare",
        metavar="FILE",
        help=(
            "with --page: compare the tasks of the default branch of origin, as last fetched, "
            "with the states of their pull requests, and write nothing. FILE, an absolute path, "
            "holds one JSON list of what 'gh pr view ADDRESS --json url,state' prints for each; "
            "with the empty list [] the output names the addresses to read"
        ),
    )

    team_docs_p = sub.add_parser(
        "team-docs",
        help="which docs of a team may be out of date, and what changed in them",
        description=(
            "Reads the team docs of a team project: the Markdown files in its docs home with the "
            "header lines '- Owner:', '- Version:' and '- As of:' under the title. Writes nothing "
            "and fetches nothing. The report goes to stdout, notes go to stderr. Each command judges "
            "the lines it prints: 'stale' the header lines, 'changes' the change lines. Exit 0 "
            "these read in each doc, also when a service could not be checked, 1 such a line or a "
            "file does not read, 2 nothing could be done."
        ),
    )
    team_docs_sub = team_docs_p.add_subparsers(dest="team_docs_command", required=True)
    stale_p = team_docs_sub.add_parser(
        "stale",
        allow_abbrev=False,
        help="which docs may be out of date, the oldest first",
        description=(
            "Compares the paths that a doc's 'As of' line names, per service, between the commit "
            "there and the default branch of the service, as its clone last fetched it. Each doc "
            "has one verdict: may be out of date, not checked, describes no code, or unchanged. "
            "Without a change found, a clone whose origin is not the Clone URL in the team map, or "
            "could not be read, leaves it not checked. "
            "The report names each service's branch and the day of its last fetch. That day may be "
            "older than the true one after a fetch in another linked worktree, and too new after a "
            "copy of the folder that did not keep the times of its files, after 'git fetch "
            "--append', and after a fetch that was refused because the host went back to an older "
            "commit. Exit 1 when a header line does not read; change lines are not judged."
        ),
    )
    stale_p.add_argument(
        "--doc",
        metavar="FILE",
        help=(
            "judge this one file, given by its absolute path or from the top of the team project, "
            "such as docs/flows/payment.md; a missing '- Owner:' or '- Version:' line is then named "
            "too, exit 1, beside the verdict"
        ),
    )
    changes_p = team_docs_sub.add_parser(
        "changes",
        allow_abbrev=False,
        help="what changed in all docs since a day, the newest first",
        description=(
            "Prints the lines of the '## Changes' list of each doc from a day on, the newest "
            "first, and names each line there that does not read, and each doc without such a list. "
            "Exit 1 in both cases; header lines are not judged."
        ),
    )
    changes_p.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        type=_usage_day,
        required=True,
        help="the first day to list, included",
    )
    for team_docs_action_p in (stale_p, changes_p):
        team_docs_action_p.add_argument(
            "--project",
            metavar="DIR",
            required=True,
            help="the absolute path of the team project",
        )
        team_docs_action_p.add_argument(
            "--ref",
            metavar="REF",
            help=(
                "read the docs and the team map of this commit or branch, not the files on disk; "
                f"'{task_files.DEFAULT}' means the default branch of origin, as last fetched"
            ),
        )

    leak_check_p = sub.add_parser(
        "leak-check",
        help="name each key in what is staged, or in commits, and never its value",
        description=(
            "Looks through what is staged, with --commits through each commit of a range and its "
            "message, or with --history through every commit that a branch or a tag holds, for keys, "
            "and names file, line and kind, never the value. A key that the file "
            "held before on the same lines is not named again. Run it before a commit is made, and "
            "over the commits of a push before they go out: a later commit that takes a key out "
            "still sends the one that holds it. A line that begins with 'note:' names characters that "
            "nobody sees in a file that agents follow, such as AGENTS.md or a skill, where they can hide "
            "an order; it changes no exit code. It writes nothing and fetches nothing. Exit 0 "
            "nothing found, 1 something found, 2 nothing staged, no commit in the range, no git "
            "repository, or something that could not be looked at, such as a file of more than "
            f"{commit_keys.MOST_BYTES // 1_000_000} MB. What the finder knows: "
            + " ".join(leak_check.looked_for(commit_keys.PASSED_OVER))
        ),
    )
    which_commits = leak_check_p.add_mutually_exclusive_group()
    which_commits.add_argument(
        "--history",
        action="store_true",
        help=(
            "read every commit that a branch or a tag here holds, the first ones too, those of other "
            "people's branches as last fetched; thousands of them take minutes, and a line on stderr "
            "says how far it is. Not read: the stash, the message of a tag itself, and what the host "
            "alone still has, such as the commits of a closed pull request"
        ),
    )
    which_commits.add_argument(
        "--commits",
        metavar="RANGE",
        help=(
            "read these commits one by one in place of what is staged: <from>..<to>, or <commit>^! "
            "for one commit"
        ),
    )
    leak_check_p.add_argument(
        "--project",
        metavar="DIR",
        help="a folder of the repository to look at (default: the current folder)",
    )

    usage_p = sub.add_parser(
        "usage",
        help=(
            "record a task's kit usage counts and its lessons in the usage ledger, share them "
            "when a team opts in, and check a change to the team's shared records"
        ),
        description=(
            "Appends to the usage ledger, .ai/usage/ledger.jsonl in the project: counts and "
            "lesson links that outlive the 30-day transcript sweep and the learnings buffer's "
            "drains. 'usage append', 'usage lessons' and 'usage sweep' run inside another step "
            "(task-learnings), so they exit 0 whenever they ran, printing 'usage not recorded: "
            "<reason>' when they wrote nothing; only a usage error exits 2. They write nothing "
            "else (but the extractor output of 'usage sweep', under .ai/tmp/usage-sweep/, and, "
            "when a team opts in, the share: one new team file under .ai/team-usage/ in each "
            "team repository a run shares with), and nothing to the ledger when git would "
            "track it (they print the two ways to make git ignore it: the kit's scaffold, which "
            "places .ai/usage/.gitignore, or the line to add to .gitignore). 'usage table' only "
            "reads and exits 0 too. 'usage check', the team's gate, only reads git: it exits 0 "
            "with no finding, 1 with a finding, and 2 when it could not measure or on a usage "
            "error. Every path is absolute."
        ),
    )
    usage_sub = usage_p.add_subparsers(dest="usage_command", required=True)

    usage_append_p = usage_sub.add_parser(
        "append",
        help="append one record per session of an extractor aggregate",
        description=(
            "Appends a session record per sessions[] entry of the aggregate that has a "
            "kitUsage, and a not-measured record per item of its unmeasured list. Prints how "
            "many sessions were appended (a new session for the slug), already present (a "
            "measured record superseding one) and not measured, then the sessions measured and "
            "not measured, the records not counted and the names unmapped. A newer measured "
            "record supersedes an older one for the same session and slug; nothing is "
            "rewritten."
        ),
    )
    usage_append_p.add_argument(
        "--aggregate",
        required=True,
        metavar="FILE",
        help=(
            "the extractor's aggregate.json, as an absolute path; a relative path is "
            "refused and nothing is written"
        ),
    )
    usage_append_p.add_argument(
        "--project",
        required=True,
        metavar="DIR",
        help=(
            "the project whose ledger the records go into (its .ai/usage/ledger.jsonl), as an "
            "absolute path; a relative path is refused and nothing is written"
        ),
    )
    usage_append_p.add_argument(
        "--slug",
        required=True,
        metavar="SLUG",
        help=(
            "the task's slug: 2 to 5 words of lowercase letters and digits joined by '-', at "
            "most 40 characters. Another value writes nothing; only its length is printed"
        ),
    )
    usage_append_p.add_argument(
        "--event",
        required=True,
        choices=usage_commands.APPEND_EVENTS,
        help="the step that records: a hand-off or the task's close",
    )

    usage_lessons_p = usage_sub.add_parser(
        "lessons",
        help="record each lesson of the learnings buffer and store the ledger does not hold yet",
        description=(
            "Reads the project's .ai/learnings.md, then each .ai/learnings/*.md but README.md, "
            "sorted by name, and appends a lesson record per entry whose key (a short hash of "
            "its date and heading, whichever file holds it) the ledger does not hold: the "
            "entry's task slug and entity ids, the ids it names or, with none, the ones found "
            "in its text. Because a record is keyed by date and heading, it records no entry "
            "whose title has no real [YYYY-MM-DD] date, or no text after the date and whitespace "
            "(text glued to its ']' is none), none above its file's first '## ' heading, and one "
            "record for one date and heading "
            "held in two files (the other counts as already recorded), so it can record fewer "
            "entries than lint learnings --list-entries lists. Prints how many entries were "
            "recorded and how many were already recorded, then how many sources it could not "
            "read, when any."
        ),
    )
    usage_lessons_p.add_argument(
        "--project",
        required=True,
        metavar="DIR",
        help=(
            "the project whose .ai/learnings.md and .ai/learnings/ are read and whose ledger "
            "the records go into, as an absolute path (a relative path is refused and nothing "
            "is written); a repository directly inside it that holds .ai/ lends its slugs"
        ),
    )

    usage_sweep_p = usage_sub.add_parser(
        "sweep",
        help="record the window's sessions that no hand-off or close recorded",
        description=(
            "For the project and each repository directly inside it, runs the session "
            "extractor over the window on that folder's own session store (output under "
            ".ai/tmp/usage-sweep/, of which only the dates that 'usage table' reads stay at the "
            "end) and appends a sweep record per session its ledger holds no "
            "measured record of: under the Task: slug of each hand-off naming it, else under "
            "'unattributed'. A folder with no session store is named and skipped; a failed "
            "extractor run is named with its reason and appends nothing."
        ),
    )
    _add_usage_window(usage_sweep_p, "whose folders are swept")
    usage_table_p = usage_sub.add_parser(
        "table",
        help="print the window's per-entity usage table as Markdown",
        description=(
            "Reads the ledgers and learnings buffers of the project and of each repository "
            "directly inside it, and prints the window's usage table: kit entities, mandated "
            "skills, never used, unregistered names, context tables, tokens and coverage. Writes "
            "nothing."
        ),
    )
    _add_usage_window(usage_table_p, "whose folders are read")
    usage_check_p = usage_sub.add_parser(
        "check",
        help="the team's gate on a change to .ai/team-usage/ (exit 0, 1 or 2)",
        description=(
            "Reads git alone and writes nothing. Judges every path under .ai/team-usage/, and "
            "the path .ai/team-usage itself, that differs between the merge base of --base and "
            "HEAD, and HEAD, with renames off and each file's content read from git's objects "
            "at HEAD: each must be an added team file (no change, deletion, rename, link, "
            "submodule or executable file) in the month folder its name's time names, not "
            "empty, every line a record the ledger's gate accepts; each record's 'at' no later "
            "than its file's time, and each session record's 'date' no later than the UTC day "
            "of its 'at'; the file's time no later than the committer time of the commit that "
            "added it, and that commit no later than this run's clock (one hour's tolerance on "
            "those two); and no session record sharing its identity with a different record of "
            "the team folder. A changed path at or under a spelling of .ai/team-usage that "
            "differs only in letter case (.ai/Team-Usage/) is a finding too, and is not read. "
            "Prints one line per finding and a note per conflict the merge base already held, "
            "then a summary line: the regular files added under .ai/team-usage/, the records "
            "read in them, the findings. Exits 0 with no finding, 1 with a finding, and 2 when "
            "it could not "
            "measure (git missing, failing or past its time limit, --base unknown, no merge "
            "base, an object unreadable) or on a usage error."
        ),
    )
    usage_check_p.add_argument(
        "--project",
        required=True,
        metavar="DIR",
        help=(
            "the team repository's top folder, as an absolute path; a relative path, or a "
            "folder that is not a repository's top folder, could not be measured"
        ),
    )
    usage_check_p.add_argument(
        "--base",
        required=True,
        metavar="REF",
        help=(
            "the commit the change is measured from, through its merge base with HEAD: a pull "
            "request's base branch, or the commit before a push"
        ),
    )

    settings_p = sub.add_parser(
        "settings",
        help="every setting of the kit in one project, its value and whose it is",
        description=(
            "Prints each setting of the kit in one project: its value, whose it is (the kit's, "
            "the team's in .ai/team-kit.toml, or yours in ~/.lemmi-ai-kit.toml), what it "
            "changes, and each line that does not count; below them what other files decide, "
            "shown only. The team's file is that of the project's kit project, in a service of "
            "a team its team project, named on the second line. Writes nothing. Exit 0 "
            "printed, 1 a line does not count, 2 a usage error or a kit project that cannot be "
            "resolved."
        ),
    )
    settings_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "the project, as an absolute path (default: discovered from the working directory)"
        ),
    )

    hook_check_p = sub.add_parser(
        "hook-check",
        help="whether Core's hooks work on this computer, and when the client last called them",
        description=(
            "Starts each registered hook of this copy of Core once, in a throwaway project that "
            "switches it on, with a call that it has to answer, and prints 'confirmed', or "
            "'unproven' with the reason; each guard also gets a call that it has to let through. "
            "That proves the scripts and their runner on this computer, not that the agent client "
            "calls them. Below it stands when the client last did, for the two guards and the session "
            "counter in one project, which changes no exit code. Writes nothing outside the "
            "throwaway folder. Exit 0 each is confirmed, 1 one is unproven, 2 the "
            "registration cannot be read, or --project is no folder."
        ),
    )
    hook_check_p.add_argument(
        "--project",
        metavar="DIR",
        help=(
            "the project whose last calls to show, as an absolute path (default: the folder the "
            "command was started in, where that is known)"
        ),
    )

    return parser


def _add_usage_window(parser: argparse.ArgumentParser, project_role: str) -> None:
    """`--project`, `--since` and `--until` of `usage sweep` and `usage table`."""
    parser.add_argument(
        "--project",
        required=True,
        metavar="DIR",
        help=f"the project {project_role}: it and each repository directly inside it",
    )
    for flag, side in (("--since", "first"), ("--until", "last")):
        parser.add_argument(
            flag,
            required=True,
            metavar="YYYY-MM-DD",
            type=_usage_day,
            help=f"the {side} day of the window, included",
        )


def _usage_day(text: str) -> date:
    try:
        return usage_report.parse_day(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"not a calendar date in the form YYYY-MM-DD: {text!r}"
        ) from None


def _project_root(raw: str | None) -> Path:
    """The project these checks run against: an explicit --project, or discovery from cwd.

    Discovery that finds no marker stops the run instead of guessing: measuring the
    working directory would check the wrong folder.
    """
    if raw is None:
        start = Path.cwd().resolve()
        found = checks.find_project_root(start)
        if found is None:
            markers = " or ".join(f"{marker}/" for marker in checks.PROJECT_MARKERS)
            raise _UsageError(
                checks.ascii_safe(
                    f"no project found: looked for {markers} in {start} and in every "
                    "folder above it. Run the command inside the project, or pass "
                    "--project <path>."
                )
            )
        return found
    root = Path(raw).resolve()
    if not root.is_dir():
        raise _UsageError(f"--project is not a directory: {root}")
    return root


def _bundled_skills_dirs(root: Path) -> tuple[Path, ...]:
    """The kit's own shipped skill roots, but only when `root` is this repo.

    Empty when the bundled assets sit outside `root`. In an adopter's project the kit is
    installed under site-packages or a plugin cache, and auditing *our* fleet instead of
    theirs would answer a question they did not ask -- so that case keeps the "nothing to
    audit" note rather than silently changing target.
    """
    try:
        checkout = repository_root().resolve()
        resolved_root = root.resolve()
    except OSError:
        return ()
    if checkout != resolved_root:
        return ()
    return tuple(path for pack in PACKS if (path := skills_root(pack)).is_dir())


def _parse_since(raw: str | None) -> date | None:
    if raw is None:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise _UsageError(f"--since must be YYYY-MM-DD, got {raw!r}") from None


class _UsageError(ValueError):
    """A bad flag combination or value, or no project to run on: reported on stdout, exit 2."""


def _parse_stand_ins(raw: list[str]) -> dict[str, str]:
    try:
        return checks.parse_stand_ins(raw)
    except ValueError as exc:
        raise _UsageError(str(exc)) from None


def _handoff_file(named: str, root: Path) -> Path:
    """The file a `lint handoffs FILE` run names.

    A relative path resolves against the PROJECT ROOT, never the working directory: the
    command form a skill prints runs with the working directory inside the plugin, where
    no hand-off lives. An absolute path is used as is.
    """
    candidate = Path(named)
    path = candidate if candidate.is_absolute() else root / candidate
    if not path.is_file():
        raise _UsageError(
            checks.ascii_safe(
                f"no such hand-off file: {checks.display_path(path, root)}"
            )
        )
    return path


@dataclass(frozen=True)
class _LintRun:
    """What one lint target hands the command: how many findings fail it, and each check it
    was asked to make that could not run, in words the final NOT CHECKED line prints. The two
    are never summed into one number, so a run that checked nothing cannot be read as a count
    of findings."""

    failing: int
    not_checked: tuple[str, ...] = ()
    # False when the target found no file at all, so that `lint all` can say it read nothing.
    read: bool = True
    # What was not found, or why nothing could be, when the target read no entry and no hand-off
    # and has no finding.
    nothing: str = ""


_ANCHORS_NOT_CHECKED = "anchor resolution did not run"


def _lint_handoffs(root: Path, named: str | None, resolve_anchors: bool) -> _LintRun:
    """One hand-off when `named`, else the whole directory; both go through one checker."""
    # One resolver for the whole run: what a run asks git once it asks once, and the run
    # reads from it afterwards whether git could answer at all.
    resolver = checks.AnchorResolver(root) if resolve_anchors else None
    if named is None:
        paths = checks.handoff_files(root)
        findings, scanned = checks.lint_handoff_dir(
            root, resolve_anchors=resolve_anchors, resolver=resolver
        )
    else:
        paths = [_handoff_file(named, root)]
        findings = checks.lint_handoff_file(
            paths[0], root, resolve_anchors, resolver=resolver
        )
        scanned = 1
        # Only for a note somebody names: a folder of older notes would draw one for each.
        remark = checks.missing_label_remark(
            checks.read_text(paths[0]), checks.display_path(paths[0], root)
        )
        if remark is not None:
            print(checks.ascii_safe(remark))
    newest = checks.NEWEST_HANDOFF_VERSION
    judged = sum(
        checks.handoff_version(checks.read_text(path)) == newest for path in paths
    )
    failing = _report_lint(
        "handoffs", findings, note=f"{scanned} file(s), {judged} under v{newest}"
    )
    nothing = ""
    if not scanned:
        # A folder that cannot be listed reads as an empty one above.
        unlisted = checks.handoff_listing_problem(root)
        nothing = unlisted or "no hand-off note found in .ai/handoffs/"
    if resolver is not None and _report_anchor_run(resolver):
        return _LintRun(
            failing, (_ANCHORS_NOT_CHECKED,), read=scanned > 0, nothing=nothing
        )
    return _LintRun(failing, read=scanned > 0, nothing=nothing)


def _store_file(named: str, root: Path, store: checks.LearningsStore) -> str:
    """The path, as the store lists it, of the file a `lint learnings FILE` run names.

    A relative path resolves against the root of the project whose store is read, as a hand-off's
    does (`_handoff_file`), and the absolute path that `learnings-file` prints for a service works
    too. A file the store does not list is a usage error: a clean run over it would say nothing,
    since no reader counts or drains it.
    """
    candidate = Path(named)
    path = candidate if candidate.is_absolute() else root / candidate
    for where, _ in (*store.texts, *store.unreadable):
        with contextlib.suppress(OSError):  # the disk knows a path in another spelling
            if os.path.samefile(root / where, path):
                return where
    raise _UsageError(
        checks.ascii_safe(
            f"no lesson file of this project's store: {checks.display_path(path, root)}"
        )
    )


def _lint_learnings(
    root: Path,
    named: bool,
    since: date | None,
    inventory_only: bool,
    file: str | None = None,
) -> _LintRun:
    """The `learnings` target: the learnings store, or the one `file` of it, linted or, under
    `--list-entries`, listed.

    The store is the legacy buffer and the files of `.ai/learnings/`, read once
    (`checks.read_learnings_store`). With neither there it is not found: skipped under `all`,
    a usage error when named. A part that cannot be read prints its NOT CHECKED line in both
    modes and is handed back as a check that did not run, so the command's one exit order
    decides the exit: 1 beside a failing finding, else 2, never the 0 a skipped file gives. A
    file standing at `.ai`, or a link there that points nowhere, is such a store, both parts NOT
    CHECKED, never one not found.

    A named file is linted alone, so what another session left in its own file fails no run of
    this one, and the last line says how many entries were read. Its `Repeats` fields name entries
    of the whole store, so a part of the store that cannot be read is NOT CHECKED here too; the
    listing of one file needs that file only.
    """
    store = checks.read_learnings_store(root)
    legacy = checks.display_path(checks.target_path("learnings", root), root)
    folder = f"{checks.LEARNINGS_STORE_DIR}/"
    if not store.found:
        if named:
            raise _UsageError(
                f"no such file: {legacy}, and no {folder} folder (run `scaffold` to create "
                "the store)"
            )
        print(checks.ascii_safe(f"{legacy} and {folder}: not found, skipped"))
        return _LintRun(0, read=False)
    only = None if file is None else _store_file(file, root, store)
    texts = [(where, text) for where, text in store.texts if only in (None, where)]
    entries = sum(len(checks.learning_entries(text)) for _, text in texts)
    unreadable = [
        (where, why)
        for where, why in store.unreadable
        if not inventory_only or only in (None, where)
    ]
    failing = 0
    if inventory_only:
        for where, text in texts:
            for line in checks.inventory(text, where):
                print(checks.ascii_safe(line))
    else:
        read = (
            f"{entries} entries read in {only}, Repeats looked up in "
            f"{len(store.texts)} file(s)"
        )
        failing = _report_lint(
            "learnings",
            checks.lint_learnings_store(store, root, since, only),
            None if only is None else read,
        )
    for where, why in unreadable:
        print(checks.ascii_safe(f"NOT CHECKED: {where} cannot be read ({why})"))
    if inventory_only:
        print(f"--- learnings: {entries} entries in {len(texts)} file(s) ---")
    if not unreadable:
        # Decided on the number that the count line prints, so that the two never disagree.
        nothing = f"no entry found in {only or f'{legacy} or {folder}'}"
        if failing or entries:
            nothing = ""
        return _LintRun(failing, read=bool(store.texts), nothing=nothing)
    parts = ", ".join(where for where, _ in unreadable)
    return _LintRun(failing, (f"the learnings store was not read in full ({parts})",))


def _report_anchor_run(resolver: checks.AnchorResolver) -> bool:
    """Print the one line a `--resolve-anchors` run owes: the refs it judged the anchors
    against, or that it could not judge them. Returns whether it could not.

    Cannot-measure is never a pass, so a run in which git did not answer says NOT CHECKED
    with the reason, whatever the hand-offs hold: an anchor skipped for want of git must not
    read as one that resolved. The reason is fixed text (see `AnchorResolver`), so no path
    of this machine is printed.
    """
    refs = resolver.census()
    reason = resolver.not_checked
    if reason is None and refs is not None:
        print(checks.ascii_safe(refs.describe()))
        return False
    print(
        checks.ascii_safe(
            f"NOT CHECKED: anchor resolution did not run -- {reason or 'git gave no answer'}"
        )
    )
    return True


def _list_handoff_commands(
    root: Path, named: str | None, stand_ins: dict[str, str]
) -> int:
    """`lint handoffs --list-commands`: print what each hand-off asks its receiver to run.

    An inventory of commands, so it exits 0 whatever it finds; `--list-entries` does not,
    since it exits 2 when a part of the learnings store cannot be read, a count others read.
    It checks no anchor and builds no subprocess: running another session's text needs a
    shell, and the one `shell=True` this repository allows is not this one.
    """
    if named is not None:
        paths = [_handoff_file(named, root)]
    else:
        paths = checks.handoff_files(root)
    listed = unresolved = 0
    for path in paths:
        commands = checks.handoff_commands(checks.read_text(path), stand_ins)
        where = checks.display_path(path, root)
        for line in checks.format_handoff_commands(where, commands):
            print(checks.ascii_safe(line))
        listed += len(commands)
        unresolved += sum(1 for command in commands if command.unresolved)
    print(
        checks.ascii_safe(
            f"--- commands: {listed} listed, {unresolved} unresolved, "
            f"{len(paths)} file(s) ---"
        )
    )
    return 0


def _digest_name_problem(relative: str) -> str | None:
    """Why a `Digest:` line cannot carry the name `relative`, or `None` when it can.

    The line is ASCII, like everything this command prints, so another character would come
    back as `?` and the line could never match its file; and it holds the path in backticks,
    so a backtick in the name would end the span early.
    """
    if not relative.isascii():
        return "the name cannot be recorded in an ASCII line: it holds a non-ASCII character"
    if "`" in relative:
        return "the name cannot be recorded in a Digest line: it holds a backtick"
    return None


def _print_digest(root: Path, raw: str) -> int:
    """`lint handoffs --print-digest PATH`: the `Digest:` line that records PATH, or why not.

    A listing like `--list-commands`, so it prints no `LINT` line. A PATH the check would
    refuse (absolute, climbing through `..`, holding an empty segment or a `:`) is a usage
    error before anything is printed. A name that no line can carry, because it is not
    ASCII or holds a backtick, is could not measure, and no line is printed for it.
    """
    if checks.digest_path_problem(raw) is not None:
        raise _UsageError(
            checks.ascii_safe(
                "--print-digest takes a path relative to the project root that stays "
                f"inside it: `{raw}`"
            )
        )
    relative = raw.replace("\\", "/")
    unrecordable = _digest_name_problem(relative)
    if unrecordable is not None:
        print(checks.ascii_safe(f"could not measure: {relative}: {unrecordable}"))
        return 2
    digest, why = checks.read_document_digest(root, relative)
    if digest is None:
        print(checks.ascii_safe(f"could not measure: {relative}: {why}"))
        return 2
    print(checks.ascii_safe(checks.format_digest_line(relative, digest)))
    return 0


_NO_DIGEST_LINE = (
    "no 'Digest:' line under '## Durable anchors', so no document was compared"
)


def _digest_verdict(
    findings: int, unmeasured: int, recorded: int, anchors_not_checked: bool = False
) -> tuple[str, int]:
    """The final line and exit of a `--check-digests` run, in their order of precedence.

    Could not measure outranks a finding, as in `spec-check`: both stop the receiver, and a
    run with an unmeasured line has no answer to give. Anchors that `--resolve-anchors` could
    not check are could not measure here too, ranked with an unmeasured line; a plain
    `lint handoffs` ranks a finding first (`_cmd_lint`). A note that records no digest is
    could not measure too, unless it fails on a finding of its own.
    """
    unknown: list[str] = []
    if unmeasured:
        unknown.append(f"{unmeasured} digest line(s) not measured")
    if anchors_not_checked:
        unknown.append("anchor resolution did not run")
    if unknown:
        return f"COULD NOT MEASURE ({findings} finding(s), {', '.join(unknown)})", 2
    if findings:
        return f"FAILED ({findings} finding(s))", 1
    if not recorded:
        return "COULD NOT MEASURE (0 finding(s), no digest line)", 2
    return "PASSED (0 finding(s))", 0


def _same_task_lines(found: checks.SameTaskNotes, changed: bool) -> list[str]:
    """What a run on one named note says about the other notes of the note's task.

    After a `changed` digest it always answers, in the words it has had since that check
    shipped: the notes, or that there is none, or that it could not look. Any other run is
    quiet when there is nothing to read: no other note, or a note that names no one task or
    no day, as an old one may. A folder that could not be listed is said in both, because
    silence would read as "no other note"; its problem is the one that opens with the
    folder's own path.
    """
    if found.problem:
        unlisted = found.problem.startswith(f"{found.folder}/")
        if not changed and not unlisted:
            return []
        return [f"could not look for a newer hand-off: {found.problem}"]
    if not found.notes:
        if not changed:
            return []
        return [
            f"no newer hand-off of task '{found.slug}' among {found.scanned} file(s) "
            f"in {found.folder}/"
        ]
    kind = "newer" if changed else "later"
    return [
        f"{kind} hand-off of task '{found.slug}': {note.path}"
        if note.order == "later"
        else f"hand-off of task '{found.slug}' from the same day, its name does not say "
        f"which is newer: {note.path}"
        for note in found.notes
    ]


def _print_same_task_notes(root: Path, named: str, changed: bool) -> None:
    """Name the other notes of the named note's task, once in a run, after its findings.

    No line here is a finding, and none changes the exit or the verdict. They point the
    receiver at the note it may need instead: a later note can replace this one, or be a
    peer's note beside it, and a reader of both can tell.
    """
    path = _handoff_file(named, root)
    found = checks.same_task_notes(checks.read_text(path), path, root)
    where = checks.display_path(path, root)
    for line in _same_task_lines(found, changed):
        print(checks.ascii_safe(f"{where}:{found.line}: {line}"))


def _check_handoff_digests(root: Path, named: str, resolve_anchors: bool) -> int:
    """`lint handoffs FILE --check-digests`: the note's own lint, unchanged, then its digests,
    then the other notes of its task."""
    run = _lint_handoffs(root, named, resolve_anchors)
    path = _handoff_file(named, root)
    where = checks.display_path(path, root)
    text = checks.read_text(path)
    results = checks.check_handoff_digests(text, where, root)
    for result in results:
        if result.state == "changed":
            line = f"{result.where}:{result.line}: ERROR {result.message}"
        elif result.state == "unmeasured":
            line = f"{result.where}:{result.line}: could not measure: {result.message}"
        else:
            continue
        print(checks.ascii_safe(line))
    if not results:
        print(checks.ascii_safe(f"{where}:1: could not measure: {_NO_DIGEST_LINE}"))
    changed = sum(1 for result in results if result.state == "changed")
    unmeasured = sum(1 for result in results if result.state == "unmeasured")
    _print_same_task_notes(root, named, changed > 0)
    print(
        checks.ascii_safe(
            f"--- digests: {len(results)} line(s): "
            f"{len(results) - changed - unmeasured} unchanged, {changed} changed, "
            f"{unmeasured} could not measure; a digest binds bytes, not meaning ---"
        )
    )
    verdict, code = _digest_verdict(
        run.failing + changed, unmeasured, len(results), bool(run.not_checked)
    )
    print(checks.ascii_safe(f"LINT {verdict}"))
    return code


def _cmd_lint(args: argparse.Namespace) -> int:
    root = _project_root(args.project)
    since = _parse_since(args.since)
    target: str = args.target
    inventory_only: bool = args.list_entries
    named_file: str | None = args.file
    list_commands: bool = args.list_commands
    stand_ins = _parse_stand_ins(args.stand_in)
    check_digests: bool = args.check_digests
    print_digest: str | None = args.print_digest

    if inventory_only and target in (
        "handoffs",
        checks.INSTRUCTIONS_TARGET,
        block_check.BLOCKS_TARGET,
    ):
        raise _UsageError(f"--list-entries needs a data file target, not '{target}'")
    # `body` reads one file it is handed and needs a git folder, so it is a parser choice and
    # this branch, and no member of `checks.LINT_TARGETS`: `lint all` runs every member of that.
    if target == body_lint.TARGET:
        return _lint_body(root, args)
    body_options = [
        flag
        for flag, given in (
            ("--strict", args.strict),
            ("--no-attribution", args.no_attribution),
            ("--names-from", args.names_from is not None),
        )
        if given
    ]
    if body_options:
        raise _UsageError(
            f"{' and '.join(body_options)} only with the 'body' target, not '{target}'"
        )
    if target == _OVERVIEW_TARGET:
        return _lint_overview(root, args)
    if target == plans_lint.TARGET:
        return _lint_plans(root, args)
    if named_file is not None and target not in ("handoffs", "learnings"):
        raise _UsageError(
            f"FILE is only valid with the 'handoffs' and 'learnings' targets, not '{target}' "
            "(the 'body', 'overview' and 'plans' targets take one too)"
        )
    if list_commands and target != "handoffs":
        raise _UsageError("--list-commands needs the 'handoffs' target")
    if stand_ins and not list_commands:
        raise _UsageError("--stand-in needs --list-commands")
    if print_digest is not None:
        if target != "handoffs" or named_file is not None:
            raise _UsageError("--print-digest needs the 'handoffs' target and no FILE")
        if check_digests or list_commands:
            raise _UsageError(
                "--print-digest cannot be combined with --check-digests or "
                "--list-commands"
            )
        return _print_digest(root, print_digest)
    if check_digests:
        if target != "handoffs" or named_file is None:
            raise _UsageError(
                "--check-digests needs the 'handoffs' target and a hand-off FILE"
            )
        if list_commands:
            raise _UsageError("--check-digests cannot be combined with --list-commands")
        return _check_handoff_digests(root, named_file, args.resolve_anchors)
    if list_commands:
        return _list_handoff_commands(root, named_file, stand_ins)
    # `blocks` is a parser choice and this branch, never a member of `checks.LINT_TARGETS`, so
    # neither `lint` with no target nor `lint all` runs it, and it ends with a verdict of its own.
    if target == block_check.BLOCKS_TARGET:
        return _lint_blocks(root)

    targets = checks.LINT_TARGETS if target == "all" else (target,)
    # The learnings store is the kit project's, as `learnings-file` picks it; every other target
    # reads `root` itself.
    store_root = root
    if "learnings" in targets:
        store_root, note, _ = _learnings_root(root)
        if note:
            print(checks.ascii_safe(note), file=sys.stderr)
    total = 0
    not_checked: tuple[str, ...] = ()
    nothing: tuple[str, ...] = ()
    read_any = checked_any = False
    for name in targets:
        if name == "handoffs":
            if inventory_only:
                continue
            run = _lint_handoffs(root, named_file, args.resolve_anchors)
            if named_file is not None:
                _print_same_task_notes(root, named_file, changed=False)
        elif name == "learnings":
            run = _lint_learnings(
                store_root, target != "all", since, inventory_only, named_file
            )
        elif name == checks.INSTRUCTIONS_TARGET:
            if inventory_only:
                continue
            run = _lint_instructions(root, target != "all")
        else:
            run = _lint_data_file(root, name, target != "all", since, inventory_only)
        total += run.failing
        not_checked += run.not_checked
        nothing += (run.nothing,) if run.nothing else ()
        read_any = read_any or run.read
        checked_any = checked_any or (run.read and not run.nothing)
    # An inventory leaves two targets out, so it cannot say that the project holds nothing.
    if target == "all" and not read_any and not inventory_only:
        not_checked += (f"no file to check in {root}",)
    return _lint_exit(total, not_checked, inventory_only, nothing, checked_any)


def _lint_blocks(root: Path) -> int:
    """`lint blocks`: the kit's marked blocks in AGENTS.md and CLAUDE.md, read by `block_check`.

    It ends with a verdict of its own and not with `_lint_exit`'s, whose last line over a
    report-only finding reads LINT PASSED (0 finding(s)), the opposite of what kit-setup's
    refresh must see. A finding exits 0 under BLOCKS BROKEN; a file that is there and was not
    read exits 2 under BLOCKS NOT CHECKED, whatever the other file holds; neither file is a
    usage error. Each printed line is ASCII and names files and lines, never their text."""
    report = block_check.read_blocks(root)
    if not report.files and not report.unread:
        names = " and no ".join(block_check.BLOCK_FILES)
        raise _UsageError(f"no such file: no {names} (run `scaffold` to create them)")
    for name in report.absent:
        print(f"{name}: not found, skipped")
    for name in report.linked:
        print(f"{name}: the same file as {block_check.BLOCK_FILES[0]}, read once")
    for file in report.files:
        listed = ", ".join(
            f"{block.id} {block.begin_line}-{block.end_line}" for block in file.blocks
        )
        print(
            checks.ascii_safe(f"blocks: {file.where}: {listed or 'no whole kit block'}")
        )
        for finding in file.findings:
            print(
                checks.ascii_safe(f"{finding.where}:{finding.line}: {finding.message}")
            )
    for error in report.unread:
        print(checks.ascii_safe(f"NOT CHECKED: {error.render(root)}"))
    found = sum(len(file.findings) for file in report.files)
    blocks = sum(len(file.blocks) for file in report.files)
    counted = f"{found} finding(s), {blocks} block(s) in {len(report.files)} file(s)"
    if report.unread:
        print(f"BLOCKS NOT CHECKED: {counted}, {len(report.unread)} file(s) not read")
        return 2
    print(f"BLOCKS {'BROKEN' if found else 'OK'}: {counted}")
    return 0


def _lint_body(root: Path, args: argparse.Namespace) -> int:
    """`lint body FILE`: the pull request's text, read for the classes `body_lint` names, and the
    clone's body deny list. A relative FILE resolves against the project root, as a hand-off's
    does, because a printed command runs with the working directory inside the plugin."""
    named = cast("str | None", args.file)
    if named is None:
        raise _UsageError(
            "the 'body' target needs a FILE: the file that holds the text"
        )
    _refuse_lint_options(args, body_lint.TARGET)
    candidate = Path(named)
    path = candidate if candidate.is_absolute() else root / candidate
    shown = checks.display_path(path, root)
    try:
        text = body_lint.read_body(path, shown)
    except body_lint.BodyUnreadable as error:
        raise _UsageError(checks.ascii_safe(str(error))) from None
    names = body_lint.read_names(root)
    folder = cast("str | None", args.names_from)
    if folder is not None:
        # An absolute DIR replaces `root` in this join.
        names = body_lint.add_folder(names, root / folder)
    report = body_lint.build_report(
        text,
        shown,
        names,
        strict=cast(bool, args.strict),
        attribution=cast(bool, args.no_attribution),
    )
    for line in report.lines:
        print(_printable(line))
    return report.exit_code


def _refuse_lint_options(args: argparse.Namespace, target: str) -> None:
    """A usage error that names each option of the other lint targets given with `target`."""
    unused = [
        flag
        for flag, given in (
            ("--since", args.since is not None),
            ("--list-entries", args.list_entries),
            ("--resolve-anchors", args.resolve_anchors),
            ("--list-commands", args.list_commands),
            ("--stand-in", bool(args.stand_in)),
            ("--check-digests", args.check_digests),
            ("--print-digest", args.print_digest is not None),
        )
        if given
    ]
    if unused:
        raise _UsageError(
            f"{' and '.join(unused)} do not apply to the '{target}' target"
        )


def _lint_overview(root: Path, args: argparse.Namespace) -> int:
    """`lint overview FILE`: each table row whose cells are not as many as its header's, and each run
    of lines that start with a pipe and are in no table.

    Report-only, with a verdict of its own for the reason `_lint_blocks` gives. A file with no
    table is not a pass: every overview has some, so it is another file or its tables are broken."""
    named = cast("str | None", args.file)
    if named is None:
        raise _UsageError("the 'overview' target needs a FILE: the spec's overview.md")
    _refuse_lint_options(args, _OVERVIEW_TARGET)
    # An absolute FILE replaces `root` in this join.
    path = root / named
    try:
        lines = spec_tables.without_comments(spec_tables.read_document(path))
        tables = spec_tables.counted_rows(lines)
        if not tables:
            raise spec_tables.CouldNotMeasure(path, None, "it holds no table")
    except spec_tables.CouldNotMeasure as error:
        print(_printable(f"OVERVIEW NOT CHECKED: {error.render(root)}"))
        return 2
    where = checks.display_path(path, root)
    found = {
        first: f"{count} line(s) in no table, though each starts with a pipe: a page shows them as "
        "text; a table ends at a blank line and needs a delimiter row under its header"
        for first, count in spec_tables.loose_rows(lines, tables)
    }
    for table in tables:
        for row in table:
            if row.cells == row.columns:
                continue
            if row is table[0]:
                shows = "no table, because this is the line under the header"
            elif row.cells > row.columns:
                shows = f"only the first {row.columns}"
            else:
                shows = "the missing ones empty"
            found[row.line] = (
                f"{row.cells} cell(s), its header {row.columns}: a page shows {shows}"
            )
    for line, what in sorted(found.items()):
        print(_printable(f"{where}:{line}: NOTE: {what}"))
    rows = sum(len(table) - 1 for table in tables)
    print(
        f"OVERVIEW {'BROKEN' if found else 'OK'}: {len(found)} finding(s), {rows} row(s) in "
        f"{len(tables)} table(s)"
    )
    return 0


def _lint_plans(root: Path, args: argparse.Namespace) -> int:
    """`lint plans [FILE]`: each row of an execution plan whose `Dispatch` cell is empty or holds
    none of the allowed words.

    Report-only, with a verdict of its own for the reason `_lint_blocks` gives. A plan it could not
    read, or one with no such row, exits 2 under PLANS NOT CHECKED, whatever the other plans hold."""
    _refuse_lint_options(args, plans_lint.TARGET)
    named = cast("str | None", args.file)
    # An absolute FILE replaces `root` in this join.
    report = plans_lint.read_plans(root, root / named if named else None)
    for finding in report.findings:
        print(_printable(f"{finding.where}:{finding.line}: {finding.message}"))
    for why in report.unread:
        print(_printable(f"NOT CHECKED: {why}"))
    found = len(report.findings)
    counted = f"{found} finding(s), {report.rows} row(s) in {report.plans} file(s)"
    if report.unread:
        unread = f", {len(report.unread)} file(s) not read" if report.plans else ""
        print(f"PLANS NOT CHECKED: {counted}{unread}")
        return 2
    print(f"PLANS {'INCOMPLETE' if found else 'OK'}: {counted}")
    return 0


def _lint_instructions(root: Path, named: bool) -> _LintRun:
    """The `instructions` target: the instruction file Codex loads at the project root, measured
    against its byte budget, with those of the folders above it in its repository, which spend the
    same budget first, and the global file's bytes beside it, outside that budget.
    Report-only: a file over the budget is a NOTE.

    With nothing at the root's `AGENTS.override.md` or `AGENTS.md` it is not found, as a
    missing data file is: skipped under `all`, a usage error when named. The root's instruction
    file or a `.codex/config.toml` that cannot be read prints its NOT CHECKED line and is handed
    back as a check that did not run, with no verdict, so the command's one exit order decides the
    exit and a file that could not be measured, or a budget that could not be read, never reads as
    a fit. A global file that cannot be read is a NOTE of the report: it spends none of the budget,
    so the verdict does not depend on it. The default budget is `service_index.SIZE_LIMIT`, passed
    in: `service_index` imports `checks`.
    """
    files = checks.read_instruction_files(root)
    if not files.found:
        target = checks.target_path(checks.INSTRUCTIONS_TARGET, root)
        where = checks.display_path(target, root)
        if named:
            raise _UsageError(f"no such file: {where} (run `scaffold` to create it)")
        print(checks.ascii_safe(f"{where}: not found, skipped"))
        return _LintRun(0, read=False)
    budget = checks.codex_budget(root, service_index.SIZE_LIMIT)
    unreadable = list(files.unreadable)
    if budget.unreadable is not None:
        unreadable.append((budget.where, budget.unreadable))
    if unreadable:
        for where, why in unreadable:
            print(checks.ascii_safe(f"NOT CHECKED: {where} cannot be read ({why})"))
        parts = ", ".join(where for where, _ in unreadable)
        return _LintRun(0, (f"the instructions were not measured ({parts} not read)",))
    lines, findings = checks.instructions_report(files, budget)
    for line in lines:
        print(checks.ascii_safe(line))
    return _LintRun(_report_lint(checks.INSTRUCTIONS_TARGET, findings))


def _lint_data_file(
    root: Path, name: str, named: bool, since: date | None, inventory_only: bool
) -> _LintRun:
    """The changelog or the hypotheses ledger, one file, linted or listed.

    Only a missing one is not found: skipped under `all`, a usage error when named. Whatever
    else stands there and cannot be read, a pipe, a folder or a link to nothing among them,
    prints its NOT CHECKED line and is handed back as a check that did not run. So does one in a
    folder that is a link to nothing."""
    path = checks.target_path(name, root)
    where = checks.display_path(path, root)
    try:
        text = checks.read_text(path)
    except OSError as error:
        missing = isinstance(error, FileNotFoundError) and not path.is_symlink()
        if missing and not checks.in_a_dead_link(path):
            # An explicitly named missing file is a user error. Under `all` it is not: a project
            # may not have scaffolded every log yet, and nothing to lint is not a lint failure.
            if named:
                raise _UsageError(
                    f"no such file: {where} (run `scaffold` to create it)"
                ) from error
            print(checks.ascii_safe(f"{where}: not found, skipped"))
            return _LintRun(0, read=False)
        # Its own place, not where a link points.
        where = path.relative_to(root).as_posix()
        why = type(error).__name__
        print(checks.ascii_safe(f"NOT CHECKED: {where} cannot be read ({why})"))
        return _LintRun(0, (f"the {name} file was not read ({where})",))
    if inventory_only:
        for line in checks.heading_inventory(text, where):
            print(checks.ascii_safe(line))
        return _LintRun(0)
    findings = checks.lint_file(name, text, where, since)
    if name == "changelog":
        findings += checks.rules_change_notes(root, text, where, since)
    failing = _report_lint(name, findings)
    if failing or checks.holds_an_entry(text):
        return _LintRun(failing)
    return _LintRun(failing, nothing=f"no entry found in {where}")


def _lint_exit(
    failing: int,
    not_checked: tuple[str, ...],
    inventory_only: bool,
    nothing: tuple[str, ...],
    checked_any: bool,
) -> int:
    """The one exit order of `lint`, its inventory included: failing 1, then not checked 2,
    then clean 0. A finding that fails the run is a fact, a check that could not run is an
    unknown, and neither is allowed to read as the other. The NOT CHECKED line names every
    check that did not run; an inventory has no finding, so it exits 2 or 0 and prints no
    lint verdict.

    `nothing` is what each target with nothing to check did not find. An empty project is
    allowed, so it changes no exit, but it is no pass: when no target checked anything it is
    the verdict, and beside one that did it is named on a line of its own above the verdict."""
    if nothing and not inventory_only:
        missing = "; ".join(nothing)
        if failing == 0 and not not_checked and not checked_any:
            print(checks.ascii_safe(f"NOTHING TO CHECK: {missing}"))
            return 0
        print(checks.ascii_safe(f"nothing to check, not counted as passed: {missing}"))
    if failing == 0 and not_checked:
        verdict = "INVENTORY NOT CHECKED" if inventory_only else "LINT NOT CHECKED"
        counted = "" if inventory_only else " (0 finding(s))"
        print(checks.ascii_safe(f"{verdict}{counted}: {'; '.join(not_checked)}"))
        return 2
    if inventory_only:
        return 0
    print(
        checks.ascii_safe(
            f"LINT {'PASSED' if failing == 0 else 'FAILED'} ({failing} finding(s))"
        )
    )
    return 0 if failing == 0 else 1


def _learnings_stem(task: str | None, topic: str | None, today: date) -> str:
    """The stem of the store file a session writes: its task's slug, or today's date and its
    topic for a session with no task. A usage error for both flags or neither, and for a value
    the store's name rule refuses or a task's slug that holds a date, before anything is
    written."""
    if (task is None) == (topic is None):
        raise _UsageError("give exactly one of --task <slug> and --topic <topic>")
    if task is not None:
        flag, value, stem = "--task", task, task
        problem = checks.learnings_task_slug_problem(task)
    else:
        flag, value, stem = "--topic", cast(str, topic), f"{today.isoformat()}-{topic}"
        problem = checks.learnings_stem_problem(stem)
    if problem is not None:
        raise _UsageError(checks.ascii_safe(f"{flag} {value[:80]}: {problem}"))
    return stem


def _create_exclusively(path: Path) -> bool:
    """Create `path` empty unless something is there: True when this call created it."""
    try:
        with path.open("x", encoding="utf-8"):
            pass
    except FileExistsError:
        return False
    return True


def _repository_top(folder: Path) -> Path | None:
    """The nearest folder from `folder`, a resolved path, up that holds `.git`; None when none does."""
    return next(
        (
            at
            for at in (folder, *folder.parents)
            if os.path.lexists(at / workspace.GIT_ENTRY)
        ),
        None,
    )


def _without_filters(top: Path, place: Path) -> tuple[str, ...]:
    """The `settings` of one git call from `place`, a folder of the repository `top`, that starts no
    content filter: each filter that git's settings name, emptied, and required no more, or git
    would stop where it needs one. A file that git reads again, because its size or time changed,
    then counts as changed when the filter gives it another form. Raises `_GitFailed` for a filter
    with `=` in its name: `-c` cuts a setting at the first one, so git would start that filter
    all the same.

    The list is asked from `place` too: git takes a folder on the way up that holds what a `.git`
    holds for the repository, and then reads the settings of that one, which `top` does not name."""
    here = ("-C", str(place))
    names = os.fsdecode(
        _git(top, "config", "--list", "--name-only", "-z", settings=here)
    )
    filters = {
        name.rpartition(".")[0]
        for name in names.split("\0")
        if name.startswith("filter.")
    }
    if any("=" in name for name in filters):
        raise _GitFailed("a filter with `=` in its name cannot be switched off")
    emptied = ("clean=", "process=", "required=false")
    return here + tuple(
        word
        for name in sorted(filters)
        for value in emptied
        for word in ("-c", f"{name}.{value}")
    )


def _through_a_filter(top: Path, held: Path, settings: Sequence[str]) -> bool:
    """Whether the attributes of the file `held` give it a content filter that `settings`, of
    `_without_filters`, switched off."""
    told = _git(top, "check-attr", "-z", "filter", "--", held.name, settings=settings)
    # The file's name, `filter` and the filter's name, each with a NUL behind it.
    named = os.fsdecode(told).split("\0")[2:3]
    return any(f"filter.{name}.clean=" in settings for name in named)


def _held(path: Path) -> str | None:
    """Why the store file `path` is held, as the words that follow its path in a refusal, or None
    when it is not: it holds a change no commit holds, so writing there could mix two sessions'
    lines (modified, staged, untracked or ignored). Anything there that is no regular file, and
    a file git cannot answer for, is held too, each with its own reason.

    The repository that holds the file answers, whatever `GIT_DIR` names: behind a link, in a
    submodule or in a repository inside the project it is another one than the project's, whose git
    says nothing of the file. A file that is a link is held by a change of the link too. No program
    is started that the settings of either name: a project may come with settings its user never
    read. So a file that a content filter turns into another form is held once git has to read it
    again, with a reason that says so and what settles it."""
    if not path.is_file():
        return "is no regular file (a folder, or a link that names no file), so no lesson can go there"
    unanswered = "could not be checked, because {}, so it is taken as held"
    listing = ("--porcelain", "--untracked-files=all", "--ignored")
    entry = Path(os.path.realpath(path.parent), path.name)
    for held in dict.fromkeys((entry, Path(os.path.realpath(path)))):
        top = _repository_top(held.parent)
        if top is None:
            nothing = "no git repository holds it"
            if unused := checks.unused_git_dir():
                nothing += (
                    f"{unused} (if that folder is this project's, a `.git` file in the project with "
                    "the line `gitdir: <that folder>` lets git find it; a bare one also needs "
                    "`git config core.bare false` in it)"
                )
            return unanswered.format(nothing)
        try:
            # From the file's own folder, so that git finds the way down to it: the path may be typed
            # in other letter case than the disk's, and such a one from the top matches nothing. The
            # name of a link's file can be any, so git takes it for no pattern.
            settings = _without_filters(top, held.parent)
            name = f":(literal){held.name}"
            changed = _git(top, "status", *listing, "--", name, settings=settings)
            watched = _git(top, "ls-files", "-v", "--", name, settings=settings)
            # Changed since the last `git add`, by git's account of a file it had to read again.
            by_filter = changed.startswith(b" M") and _through_a_filter(
                top, held, settings
            )
        except _GitFailed as problem:
            return unanswered.format(problem)
        if by_filter:
            switched_off = (
                "git keeps another form of it, made by a content filter, a program of git's settings "
                "that is not started here"
            )
            return (
                unanswered.format(switched_off)
                + "; one `git status` in that repository, by a person who trusts its settings, settles "
                "it, or names the file as changed"
            )
        if changed.strip():
            return (
                "holds a change no commit holds (modified, staged, untracked or ignored), so "
                "writing there could mix two sessions' lines"
            )
        if not watched.startswith(b"H "):  # git's mark of a file whose changes it tells
            return unanswered.format(
                "git tells no change of it (it lies in a submodule that is not here, or is marked "
                "skip-worktree or assume-unchanged)"
            )
    return None


def _names_on_refs(folder: Path) -> frozenset[str]:
    """Every name the tip of a ref holds in the store folder `folder`: a local or remote-tracking
    branch, a tag, or any other ref, such as a backup or the stash, of the repository that holds
    the folder. A file made here under such a name is untracked, so git refuses to merge that
    branch or to switch to it.

    Only the tips count: a name a clean-up removed on all of them is free again, and one that an
    old branch or a backup still holds is not. A file that is only uncommitted in another worktree
    is on no ref, nor is a commit that only a detached HEAD names, so neither is seen. Empty outside
    a git repository; empty too when git cannot answer, and then one line on stderr says so.

    It reads every folder on the way down and asks git for no path: git says `missing` for a path
    a tip does not have, and also for one it has and a clone made without file contents or folders
    does not hold. So a file whose name is known here is seen, and a folder that is not here is an
    answer git cannot give."""
    store = Path(os.path.realpath(folder))
    top = _repository_top(store)
    if top is None:
        return frozenset()
    names: set[bytes] = set()
    try:
        # The top tree of each tip; for an annotated tag, of the commit it names.
        tips = _git(top, "for-each-ref", "--format=%(tree)%(*tree)")
        trees = set(tips.decode("ascii").split())
        # The way from the top of the repository to the store, as git spells it: `.ai/learnings/`.
        way = _git(top, "-C", str(store), "rev-parse", "--show-prefix")
        # Its last step, after the closing `/`, is empty: `names` is then what the store holds.
        for step in way.removesuffix(b"\n").split(b"/"):
            names.clear()
            below: set[str] = set()
            for identity, tree in _blobs(top, sorted(trees)).items():
                # An entry is a mode, a space, the name, a NUL and the object's id in bytes.
                entry = rb"(?s)([0-7]+) ([^\0]+)\0(.{%d})" % (len(identity) // 2)
                for mode, name, held in re.findall(entry, tree):
                    names.add(name)
                    if name == step and int(mode, 8) == 0o40000:  # a folder
                        below.add(held.hex())
            trees = below
    except (_GitFailed, spec_tables.CouldNotMeasure) as problem:
        note = (
            f"note: git could not say which names the refs hold ({problem}), so a file of the "
            "same name on another branch is not seen, and the working tree alone decides"
        )
        print(checks.ascii_safe(note), file=sys.stderr)
        return frozenset()
    return frozenset(os.fsdecode(name) for name in names)


def _pick_learnings_file(root: Path, stem: str) -> tuple[str | None, str, int]:
    """The store file `learnings-file` picks for `stem`, as (path, why none, exit code).

    The default file when it is absent and no ref holds it, created here exclusively, or when it
    is there and not held; else the first part file 2 to 9 of which the same is true. What a ref
    holds counts only for a file that is not here: one that is here and not held is tracked, so
    git merges and switches it as any other, whatever another ref holds under its name. Passing
    over such a part would cost the task one name a session, until none is left. A create that
    loses a race moves on to the next file, so two callers never get one new file. With none free,
    the reason names what was found at the default path (`_held`) or that a ref holds it
    (`_names_on_refs`).
    """
    folder_name = checks.LEARNINGS_STORE_DIR
    folder = root.joinpath(*folder_name.split("/"))
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return None, f"{folder_name} cannot be created ({type(error).__name__})", 2
    default = f"{folder_name}/{stem}{checks.LEARNINGS_SUFFIX}"
    path = folder / f"{stem}{checks.LEARNINGS_SUFFIX}"
    try:
        if path.exists() or path.is_symlink():
            held = _held(path)
            if held is None:
                return default, "", 0
            on_refs = _names_on_refs(folder)
        elif path.name in (on_refs := _names_on_refs(folder)):
            held = (
                "is not here, but the tip of a branch or another ref holds it, so a file made "
                "here would stop the merge of that branch"
            )
        elif _create_exclusively(path):
            return default, "", 0
        else:
            held = (
                "was created by another call while this one ran, so it may hold that "
                "session's lines"
            )
        for part in checks.LEARNINGS_PARTS:
            name = f"{stem}{checks.LEARNINGS_PART_SEPARATOR}{part}{checks.LEARNINGS_SUFFIX}"
            relative, path = f"{folder_name}/{name}", folder / name
            if path.exists() or path.is_symlink():
                free = _held(path) is None
            else:
                free = name not in on_refs and _create_exclusively(path)
            if free:
                return relative, "", 0
    except OSError as error:
        return None, f"{folder_name}/ cannot be written ({type(error).__name__})", 2
    return (
        None,
        f"part files 2 to 9 of '{stem}' are all taken (each is here with lines no commit holds, "
        "is no regular file, could not be checked, or is not here but the tip of a branch or "
        f"another ref holds it), and {default} {held}; no file was written. Report the lesson "
        "in the hand-off",
        1,
    )


def _learnings_root(given: Path) -> tuple[Path, str, str]:
    """The folder whose learnings store a run at the project root `given` uses (`learnings-file`
    picks a file there, `lint learnings` reads it), the note to print on stderr when that is
    not `given` ("" otherwise), and the line `learnings-file` adds when a `.ai/` of working files
    only was passed over on the way (`_passed_over_line`, "" otherwise): its kit project
    (`workspace.resolve_kit_project`), a listed service's team project among them, else `given`
    when no folder holds `.ai/` or `.git`. What
    keeps the kit project unknown (an entry beside the repository, its `.ai/` or a map file that
    cannot be read, a map refused, two maps that list the service) stops the run with exit 2,
    naming it, before anything is read or written."""
    try:
        found = workspace.resolve_kit_project(given)
    except spec_tables.CouldNotMeasure as problem:
        folder = problem.path.parent
        raise _UsageError(
            checks.ascii_safe(
                f"the kit project of {given} could not be resolved: "
                f"in {folder}, {problem.render(folder)}"
            )
        ) from None
    root = found.path or given
    if workspace.same_path(root, given):
        return given, "", ""
    service = f" (team project of service {found.service})" if found.service else ""
    return root, f"kit project: {root}{service}", _passed_over_line(found)


def _passed_over_line(found: workspace.KitProject) -> str:
    """What `learnings-file` says on stderr when the kit project's rules passed over a `.ai/` that
    holds only working files (`workspace.WORKING_FOLDERS`), before the lesson is written: that
    folder and its names, where the lesson goes, the lessons folder that keeps lessons in place
    from then on, and that a lesson already written moves to the file a second run names, since
    the person may ask to keep it in place only after it was written. "" when nothing was passed
    over."""
    if found.passed_over is None or found.keep is None or found.path is None:
        return ""
    kit = found.passed_over / workspace.KIT_FOLDER
    keep = found.keep.joinpath(*checks.LEARNINGS_STORE_DIR.split("/"))
    return (
        f"passed over: {kit} holds only {', '.join(found.working)}; this lesson goes to "
        f"{found.path}: say so in your reply. To keep lessons here, make {keep}/ and ask again; "
        "then move any lesson this session wrote in the file named below to the new file, and "
        "delete the file named below if that leaves it empty"
    )


def _printable_root(root: Path) -> None:
    """Refuse, before anything is created, a kit project whose absolute path stdout cannot
    write in its encoding (`sys.stdout.encoding`, UTF-8 when it names none): the path printed
    would not be the file picked. The rest of a printed path is ASCII by the store's name rule."""
    encoding = sys.stdout.encoding or "utf-8"
    try:
        str(root).encode(encoding)
    except UnicodeEncodeError:
        raise _UsageError(
            checks.ascii_safe(
                f"the kit project's path {root} cannot be printed in stdout's encoding "
                f"{encoding}, so no file was picked; run it where stdout writes UTF-8 "
                "(python -X utf8)"
            )
        ) from None


def _cmd_learnings_file(args: argparse.Namespace) -> int:
    """`learnings-file`: print the store file a session writes its lessons to, in the kit project
    of its project root (`_learnings_root`). Stdout is one line: the path from the project root
    when the kit project is that root, else the absolute path, which a relative one would not
    name. The `kit project:` note goes to stderr first, so a pick that fails is read against the
    folder it was made in; a `passed over:` line follows it once a file was picked, so the session
    can pass on where the lesson goes, or keep lessons in place and move one it already wrote."""
    stem = _learnings_stem(args.task, args.topic, date.today())
    root, note, passed = _learnings_root(_project_root(args.project))
    if note:
        print(checks.ascii_safe(note), file=sys.stderr)
        _printable_root(root)
    picked, why, code = _pick_learnings_file(root, stem)
    if picked is None:
        prefix = "no file picked" if code == 1 else "error"
        print(checks.ascii_safe(f"{prefix}: {why}"))
        return code
    if note:
        picked = str(root.joinpath(*picked.split("/")))
    if passed:
        print(checks.ascii_safe(passed), file=sys.stderr)
    print(picked)
    return 0


def _report_lint(
    target: str, findings: list[checks.LintFinding], note: str | None = None
) -> int:
    """Print one target's findings; return how many of them actually fail the run."""
    for finding in findings:
        prefix = "" if finding.note else "ERROR "
        print(
            checks.ascii_safe(
                f"{finding.where}:{finding.line}: {prefix}{finding.message}"
            )
        )
    failing = sum(1 for finding in findings if not finding.note)
    suffix = f", {note}" if note else ""
    print(checks.ascii_safe(f"--- {target}: {failing} finding(s){suffix} ---"))
    return failing


def _skills_index(root: Path) -> Path:
    """The file whose `## Skills` list the audit reads: CLAUDE.md, or the AGENTS.md it imports
    when only that one has the list."""
    claude, rules = root / "CLAUDE.md", root / "AGENTS.md"
    if (
        claude.is_file()
        and rules.is_file()
        and not checks.has_skills_section(claude)
        and scaffold.diagnose_claude_md(claude.read_bytes()) is None
        and checks.has_skills_section(rules)
    ):
        return rules
    return claude


def _cmd_audit_skills(args: argparse.Namespace) -> int:
    root = _project_root(args.project)
    if args.skills_dir is not None:
        skills_dirs = (Path(args.skills_dir).resolve(),)
    else:
        skills_dir = root / ".claude" / "skills"
        if not skills_dir.is_dir():
            # A gate that scans nothing reports green forever, and a green detector
            # nobody can fail is worse than no detector because it is trusted. When
            # this project IS the kit, audit the fleet it ships so `--fail-on` has
            # something to fail on.
            bundled = _bundled_skills_dirs(root)
            skills_dirs = bundled or (skills_dir,)
        else:
            skills_dirs = (skills_dir,)

    # Counted with the walk checks.audit_skills itself reads, one folder per skill.
    # Under --fail-on a run that scanned none, and found nothing at the threshold, could
    # not measure the fleet, so it exits 2 instead of reporting a clean audit of nothing.
    scanned = sum(
        skill.name != args.leave_out
        for folder in skills_dirs
        for skill in checks.skill_folders(folder)
    )

    findings = [
        finding
        for skills_dir in skills_dirs
        for finding in checks.audit_skills(
            skills_dir,
            # Native plugin manifests own registration; a consumer's CLAUDE index
            # may list only the catalog available when it was scaffolded.
            # Every folder with no manifest beside it is audited as a project's, a personal
            # skill root and a pack copied without its manifest included: gate a check meant
            # for projects on `claude_md is not None`, and read its text against those two.
            claude_md=(
                None
                if any(
                    (skills_dir.parent / manifest).is_file()
                    for manifest in (
                        ".codex-plugin/plugin.json",
                        ".claude-plugin/plugin.json",
                    )
                )
                else _skills_index(root)
            ),
            shipped=checks.shipped_skill_names(),
            leave_out=args.leave_out,
        )
    ]

    print(
        checks.ascii_safe(
            "skill fleet audit: "
            + ", ".join(checks.display_path(path, root) for path in skills_dirs)
        )
    )
    counted = 0
    for severity in checks.SEVERITIES:
        at_severity = [f for f in findings if f.severity == severity]
        if not at_severity:
            continue
        if severity not in ("NOTE", "INFO"):
            counted += len(at_severity)
        print(checks.ascii_safe(f"\n{severity} ({len(at_severity)})"))
        for finding in at_severity:
            print(checks.ascii_safe(f"  - {finding.skill}: {finding.message}"))

    threshold: str = args.fail_on
    # The threshold first: a finding at it is a measured result even when no skill folder
    # was found (in an empty skills folder the registration check still reads CLAUDE.md's
    # index; a missing one runs no check), so it exits 1. Only a gate with no skill folder
    # and no finding at the threshold exits 2.
    failed = _fails_threshold(findings, threshold)
    if threshold != "none" and scanned == 0 and not failed:
        print(
            checks.ascii_safe(
                f"\n{counted} finding(s). exit 2 (--fail-on {threshold}): found no "
                "skill folder to audit under the folders named above, so the gate "
                "could not measure the fleet."
            )
        )
        return 2
    verdict = (
        f"exit 1 (--fail-on {threshold})"
        if failed
        else "Findings are review input, not failures"
    )
    print(checks.ascii_safe(f"\n{counted} finding(s). {verdict}."))
    return 1 if failed else 0


def _fails_threshold(findings: list[checks.AuditFinding], threshold: str) -> bool:
    """Is the worst finding at or above the `--fail-on` severity?"""
    if threshold == "none":
        return False
    worst = checks.worst_severity(findings)
    if worst is None:
        return False
    return checks.SEVERITIES.index(worst) <= checks.SEVERITIES.index(threshold.upper())


# How many offending paths to name per probe. A tree with hundreds of dirty files is
# already answered by the first screenful, and the count above the list is the number
# that blocks -- so truncation costs nothing, but it is announced rather than silent.
_MAX_LISTED = 25


def _print_refusal(
    consequence: str,
    context: tuple[str, ...],
    paths: tuple[str, ...],
    remedy: tuple[str, ...],
) -> None:
    """The body of one BLOCKED probe: why it matters, what it found, how to clear it."""
    print(checks.ascii_safe(f"         {consequence}"))
    for line in context:
        print(checks.ascii_safe(f"           {line}"))
    for path in paths[:_MAX_LISTED]:
        # A trailing slash means git stopped at a nested repository and cannot say
        # how many files are inside. Marked, because an unmarked directory entry
        # reads as one file.
        note = (
            " <- a whole directory git cannot look inside; all of it ships"
            if path.endswith("/")
            else ""
        )
        print(checks.ascii_safe(f"           - {path}{note}"))
    hidden = len(paths) - _MAX_LISTED
    if hidden > 0:
        print(checks.ascii_safe(f"           ... and {hidden} more"))
    # The remedy travels with the refusal. A publisher told only "no", at the moment
    # they are trying to ship, is a publisher who goes looking for a --force.
    print(checks.ascii_safe("         to clear it:"))
    for line in remedy:
        print(checks.ascii_safe(f"           {line}"))


def _cmd_publish_check(args: argparse.Namespace) -> int:
    if args.repo is None:
        root = publish.checkout_root()
    else:
        root = Path(args.repo).resolve()
        if not root.is_dir():
            raise _UsageError(f"--repo is not a directory: {root}")

    report = publish.check(root)

    # The checkout's NAME, not its path: this output gets pasted into hand-offs, and an
    # absolute path is portable to exactly one machine (and trips the hygiene scan).
    print(
        checks.ascii_safe(
            f"lemmi-ai-kit {__version__} pre-publish check -> {root.name}"
        )
    )
    print(
        checks.ascii_safe(
            f"payload: {', '.join(report.payload)} ({report.tracked} tracked file(s))\n"
        )
    )

    previous_blocked = False
    for result in report.results:
        if previous_blocked:
            print()
        previous_blocked = result.blocks
        status = "BLOCKED" if result.blocks else "ok     "
        print(checks.ascii_safe(f"{status} {result.probe.label} ({len(result.paths)})"))
        if result.blocks:
            _print_refusal(
                result.probe.consequence, (), result.paths, result.probe.remedy
            )

    # The version probe. Every pack's line prints, blocked or not: it is the scan
    # surface, so a pack the probe never measured cannot hide inside a green total.
    changed = tuple(path for record in report.drift for path in record.paths)
    if previous_blocked:
        print()
    status = "BLOCKED" if changed else "ok     "
    print(checks.ascii_safe(f"{status} {publish.DRIFT_LABEL} ({len(changed)})"))
    surface = tuple(record.summary for record in report.drift)
    if changed:
        _print_refusal(
            publish.DRIFT_CONSEQUENCE,
            surface,
            changed,
            publish.drift_remedy(report.drifted),
        )
    else:
        for line in surface:
            print(checks.ascii_safe(f"           {line}"))

    if report.extra:
        # "at least" is not hedging. When a nested repo is in the set the true number is
        # unknowable to git, and a guard about what ships must not print a floor as a total.
        floor = "at least " if report.undercounts else ""
        print(
            checks.ascii_safe(
                f"\na plugin install would copy {floor}{report.tracked + report.extra} file(s) "
                f"out of the payload: {report.tracked} tracked + {floor}{report.extra} that git does not track"
            )
        )

    files_blocking = sum(1 for result in report.results if result.blocks)
    blocking = files_blocking + (1 if report.drifted else 0)
    if blocking:
        advice = (
            "Clear each block as its remedy says, or publish from a fresh clone -- never "
            "discard a tracked or untracked file you did not write."
            if files_blocking
            else ""
        )
        if report.drifted:
            advice += (
                " Restamp the changed packs, or do not publish -- an unchanged version "
                "hides the change from every installed copy."
            )
        print(
            checks.ascii_safe(
                f"\nPUBLISH BLOCKED ({blocking} of {len(report.results) + 1} probe(s) "
                f"non-empty). {advice.strip()}"
            )
        )
        return 1
    print(
        checks.ascii_safe(
            "\nPUBLISH CHECK PASSED (the payload is exactly the git tree)"
        )
    )
    return 0


# The scaffold report's block for a kept AGENTS.md or CLAUDE.md that lacks what kit-setup
# works on (`scaffold.SeedDiagnosis`). ASCII only, like every line of this report. The
# lines name what is missing and never who wrote the file: a hand-written file lands here
# too, and the scaffold writes nothing to it.
DIAGNOSED_SEEDS_HEADING = (
    "kept {count} instruction file(s) that lack the kit's sections or import, or could "
    "not be read; --reseed would overwrite them, so follow kit-setup's "
    '"Instruction files without the kit\'s sections" instead:'
)
DIAGNOSIS_TEXTS: dict[scaffold.SeedDiagnosis, str] = {
    "agents-md-no-kit-sections": (
        'holds none of the kit\'s sections (no "### Project rules" heading, '
        "no lemmi-ai-kit:begin marker of a block kit-setup fills, no TODO(project) stub)"
    ),
    "claude-md-no-agents-import": (
        'does not import AGENTS.md (no "@AGENTS.md" import outside code), so Claude '
        "Code, at its default setting, does not read AGENTS.md while it lacks the import"
    ),
    "agents-md-not-read": (
        "could not be read as UTF-8, so whether it holds the kit's sections is not known"
    ),
    "claude-md-not-read": (
        "could not be read as UTF-8, so whether it imports AGENTS.md is not known"
    ),
    "link-held-as-text": link_text.AS_TEXT,
    "may-be-a-link-held-as-text": link_text.MAY_BE_TEXT,
}

# The scaffold report's block for a file the run would have written through a link or
# outside the project, or for the CLAUDE.md that AGENTS.md is a link to
# (`scaffold.LinkReason`). ASCII only, and every path relative to the project, like every line
# of this report after its first.
SKIPPED_LINKS_HEADING = (
    "skipped {count} file(s) the scaffold would have written through a link or outside "
    "the project; nothing was written to them, so resolve each by hand:"
)
LINK_REASON_TEXTS: dict[scaffold.LinkReason, str] = {
    "symbolic link": "is a symbolic link",
    "link held as text": link_text.AS_TEXT,
    "may be a link held as text": link_text.MAY_BE_TEXT,
    "hard link": "is a hard link",
    "outside the project": "resolves outside the project",
    "link loop": "is under a link that loops or a chain of links too deep",
    "broken link": "is under a link that leads to no folder",
    "read as AGENTS.md": "is what AGENTS.md links to, and the kit's copy would import itself",
}

# The report's four action blocks, printed right after the counts line, each only when it
# lists a file: what the run wrote, by action and by whose file it is
# (scaffold-report-names-files, Technical Approach 2). A seed `--reseed` replaces is
# `overwritten`, and an adaptable file is the project's own once its copy differs, so it
# is new under the first heading and replaced under the last. `unchanged` stays a count.
WRITTEN_HEADING = "written {count} new kit file(s):"
SEEDED_HEADING = "seeded {count} new project-owned file(s):"
OVERWRITTEN_MANAGED_HEADING = (
    "overwritten {count} kit-managed file(s) with the kit's copy:"
)
OVERWRITTEN_OWNED_HEADING = (
    "overwritten {count} project-owned file(s) with the kit's copy:"
)
# The blocks that ask for an action, with the wording they had before `_print_block`.
SKIPPED_MANAGED_HEADING = (
    "skipped {count} locally modified managed file(s) (use --force to overwrite):"
)
SKIPPED_ADAPTABLE_HEADING = (
    "skipped {count} file(s) you may adapt that differ from the kit's copy "
    "(use --force to keep yours and write the kit's copy beside it as <name>.kit-new, "
    "or --reseed to overwrite yours):"
)
REPLACED_KIT_NEW_HEADING = (
    "replacing {count} .kit-new file(s) that differ from the kit's text "
    "(an older kit copy, or one that somebody changed):"
)
KEPT_SEEDS_HEADING = (
    "kept {count} project-owned seed file(s) (use --reseed to overwrite):"
)


def _print_block(prefix: str, heading: str, items: Sequence[str]) -> None:
    """One block of the scaffold report: a blank line, the prefix and the heading, then one
    line per item, two spaces, a dash and a space before it. Nothing at all for no item.

    The contract every later block builds on (scaffold-report-names-files, Block format):
    `heading` is a module constant whose name ends in `_HEADING`, one line ending in a colon,
    whose one placeholder is `{count}`, so any other brace in it is doubled; `prefix` is
    `"[dry-run] "` or `""` and goes before the heading only; each item is a finished line of
    ASCII, `<path>` or `<path>: <note>`, in plan order, with the path relative to the project.
    Only the name of a docs home can hold more than ASCII: such a line goes out as UTF-8 bytes, as
    `team-project where` prints a path, because the reported paths are used as printed.
    """
    if not items:
        return
    print(f"\n{prefix}{heading.format(count=len(items))}")
    for item in items:
        _print_as_typed(f"  - {item}")


def _print_as_typed(line: str) -> None:
    """A line that may hold a path, as the project's, or the name of a docs home: UTF-8 bytes when it is
    not ASCII, whatever the console's encoding. `print` would end in an error on a letter that the
    encoding lacks, as cp1252, which Windows gives a pipe, lacks Cyrillic. A byte of a path that is
    not UTF-8, which Python holds as a lone surrogate, goes out as it is. `print` also gets every
    line when there is no stream of bytes: `sys.stdout` is None once it was closed at the start, and
    `print` then writes nothing."""
    if line.isascii() or not hasattr(sys.stdout, "buffer"):
        print(line)
        return
    sys.stdout.flush()
    sys.stdout.buffer.write(f"{line}\n".encode(errors="surrogateescape"))
    sys.stdout.buffer.flush()


def _print_action_blocks(report: scaffold.Report, prefix: str) -> None:
    """The four action blocks: each written, seeded or overwritten file named once."""
    _print_block(prefix, WRITTEN_HEADING, report.by_action("written"))
    _print_block(prefix, SEEDED_HEADING, report.by_action("seeded"))
    _print_block(
        prefix,
        OVERWRITTEN_MANAGED_HEADING,
        report.by_action("overwritten", kind="managed"),
    )
    _print_block(
        prefix,
        OVERWRITTEN_OWNED_HEADING,
        [
            result.relative
            for result in report.results
            if result.action == "overwritten" and result.kind != "managed"
        ],
    )


def _print_adaptable_report(report: scaffold.Report, prefix: str) -> None:
    """The templates and the stacked-PR page, which `--force` keeps where they differ; a file
    it leaves because of a link is in the last block (`_print_skipped_links_report`).

    Its own blocks rather than the managed-file list, because that list promises
    `--force` overwrites what it names, and for these it does not. Paths are the plan's
    own, relative to the project root, and every character is ASCII. The kept block has two lines
    per file, so it does not go through `_print_block`. A `.kit-new` file that the run replaces
    although somebody may have worked in it is named earlier, before the write (`_cmd_scaffold`).
    """
    _print_block(
        prefix,
        SKIPPED_ADAPTABLE_HEADING,
        report.by_action("skipped-exists", kind="adaptable"),
    )
    kept = report.by_action("kept-kit-new")
    if kept:
        print(
            f"\n{prefix}kept {len(kept)} file(s) of yours that differ from the kit's copy, "
            "as they are, with the kit's current copy beside each:"
        )
        for rel in kept:
            print(f"  - yours, kept:  {rel}")
            print(f"    kit's copy:   {scaffold.kit_new_relative(rel)}")
        print(
            "  Compare yours with the kit's copy, then merge what you want into yours "
            "or replace yours with it, and delete the .kit-new file. Merge into your own file, "
            "not into the .kit-new file: the next --force writes that one again."
        )


def _print_kept_seeds_report(report: scaffold.Report, prefix: str) -> None:
    """The seeds kept because they differ from the kit's bytes, in up to two blocks.

    The first block's `--reseed` hint overwrites the file: right for a seed the project
    wrote, wrong for an AGENTS.md or CLAUDE.md another tool wrote. So a kept instruction
    file that lacks what kit-setup works on (`scaffold.SeedDiagnosis`) is listed in a
    block of its own after the first, with what it lacks, and the first block keeps its
    wording for the rest. A block with nothing to list is not printed, so a project with
    no diagnosed file gets the report it always got.
    """
    _print_block(prefix, KEPT_SEEDS_HEADING, report.kept_seeds())
    _print_block(
        prefix,
        DIAGNOSED_SEEDS_HEADING,
        [f"{rel}: {DIAGNOSIS_TEXTS[what]}" for rel, what in report.diagnosed_seeds()],
    )


def _print_skipped_links_report(report: scaffold.Report, prefix: str) -> None:
    """The files the run would have written through a link or outside the project, and the
    CLAUDE.md that AGENTS.md is a link to.

    The last block, printed only when it lists a file, so every other block keeps its place
    and a project with no such file gets the report it always got; only `--diff`'s part,
    which is not a block, comes after it. The counts line counts none of these files. Each
    path is the one the write would have gone to.
    """
    _print_block(
        prefix,
        SKIPPED_LINKS_HEADING,
        [
            f"{result.relative}: {LINK_REASON_TEXTS[result.link_reason]}"
            for result in report.results
            if result.link_reason is not None
        ],
    )


# `--diff`'s part, after every block of the report. Not a block: what follows it is each
# file's diff, not one line per file.
OVERWRITE_DIFF_HEADING = "diff of {count} overwritten file(s), before and after:"


def _print_overwrite_diffs(report: scaffold.Report, prefix: str) -> None:
    """`scaffold --diff`: each overwritten file's diff, in plan order, after a blank line.

    The heading is ASCII and printed as the report's lines are. The diffs are not part of
    the report and are not ASCII: they go out as UTF-8 bytes after a flush, as the block of
    `--print-skills-index` does, because an escape would make text outside ASCII unreadable
    to the person who must say yes, and `checks.ascii_safe`'s `?` would make a changed dash
    look equal. A character that does not print is already escaped (`scaffold._shown`). A
    diff is never cut: a cut one hides the text that is lost. Nothing is printed when no
    file was overwritten.
    """
    changed = [
        (result, replaced)
        for result in report.results
        if (replaced := result.replaced) is not None
    ]
    if not changed:
        return
    print(f"\n{prefix}{OVERWRITE_DIFF_HEADING.format(count=len(changed))}")
    lines: list[str] = []
    for result, replaced in changed:
        lines += ["", *scaffold.overwrite_diff(result.relative, replaced)]
    text = "\n".join(lines) + "\n"
    sys.stdout.flush()
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def _print_skills_index(args: argparse.Namespace) -> int:
    """`scaffold --print-skills-index`: the kit's skill index as one marked block, and nothing
    written to disk. The block goes out as UTF-8 bytes, not through `ascii_safe`, so a
    redirect or a capture carries it byte for byte, em dashes included. The target is not
    read, but `_cmd_scaffold` has refused one that is not a directory or lies in a `.ai`
    folder, as in every mode."""
    force: bool = args.force
    reseed: bool = args.reseed
    dry_run: bool = args.dry_run
    diff: bool = args.diff
    if force or reseed or dry_run or diff:
        raise _UsageError(
            "--print-skills-index writes nothing, so it cannot be combined with "
            "--force, --reseed, --dry-run or --diff"
        )
    block = scaffold.render_skills_index(load_manifest())
    sys.stdout.flush()
    sys.stdout.buffer.write(block.encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


def _cmd_scaffold(args: argparse.Namespace) -> int:
    # Before the print mode too: a missing or mistyped target, or one in a `.ai` folder, is
    # refused there as well, rather than accepted unread with exit 0.
    target = Path(args.target).resolve()
    if not target.is_dir():
        _print_as_typed(f"error: target is not a directory: {target}")
        return 2
    # The path as typed is read beside the resolved one: a `.ai` that is a link to a folder of
    # another name shows only in the first, a link that leads into a `.ai` only in the second.
    # Any part, in any letter case: macOS and Windows file systems ignore case by default, so
    # `.AI` is the same folder there. A relative target starts at the shell's PWD while that
    # names the working directory: on Linux and macOS getcwd() has lost the link's name.
    start = os.environ.get("PWD", "")
    if not (os.path.isdir(start) and os.path.samefile(start, os.curdir)):
        start = ""
    typed = Path(os.path.abspath(os.path.join(start, args.target)))
    typed_inside, leads_inside = (
        any(part.casefold() == _KIT_FOLDER for part in path.parts)
        for path in (typed, target)
    )
    if typed_inside or leads_inside:
        shown = typed if typed_inside else f"{typed}, which leads to {target}"
        _print_as_typed(
            f"error: target is a {_KIT_FOLDER} folder or inside one: {shown}; give the "
            f"project root, the folder that holds {_KIT_FOLDER}/"
        )
        return 2
    if args.print_skills_index:
        return _print_skills_index(args)
    if args.diff and not (args.force or args.reseed):
        # Only those two overwrite a file, so a diff alone could only print nothing.
        raise _UsageError(
            "--diff shows what --force or --reseed overwrites, so it needs one of them "
            "(with --dry-run, nothing is written)"
        )
    team_packs = cast("list[str]", args.team_pack)
    ai_folder = not cast(bool, args.no_ai_folder)
    if team_packs and not ai_folder:
        # The team kit file sits under .ai/, which this option never places.
        raise _UsageError(
            "--team-pack seeds .ai/team-kit.toml, and --no-ai-folder places no .ai/ folder; "
            "use one of them"
        )
    docs_home = cast("str | None", args.docs_home)
    if docs_home is not None and not ai_folder:
        raise _UsageError(
            "--docs-home makes the places of a team project, and --no-ai-folder is for a service "
            "folder in it; use one of them"
        )
    dry_run: bool = args.dry_run
    prefix = "[dry-run] " if dry_run else ""
    run = partial(
        scaffold.scaffold,
        target,
        load_manifest(),
        force=args.force,
        reseed=args.reseed,
        team_packs=team_packs,
        ai_folder=ai_folder,
        docs_home=docs_home,
    )
    stopped: OSError | whole_file.ChangedMeanwhile | None = None
    try:
        # One question to git for both runs: the first only names what the second replaces, and a file
        # that changes between the two stops the second.
        with link_text.one_run():
            report = run(dry_run=True)
            replaced = [
                scaffold.kit_new_relative(result.relative)
                for result in report.results
                if result.replaces_other_text
            ]
            _print_block(prefix, REPLACED_KIT_NEW_HEADING, replaced)
            if not dry_run:
                first, report = report, scaffold.Report()
                try:
                    run(dry_run=False, first=first, report=report)
                except (OSError, whole_file.ChangedMeanwhile) as exc:
                    if not any(result.replaced for result in report.results):
                        raise
                    # The next run calls a file that this one replaced unchanged, so what it held is
                    # named here, and shown with --diff, or nowhere.
                    stopped = exc
    except ValueError as exc:
        # A team setup whose kit cannot read its own release, or a place that cannot be made.
        print(checks.ascii_safe(f"error: could not measure: {exc}; nothing written"))
        return 2

    _print_as_typed(f"{prefix}lemmi-ai-kit {__version__} scaffold -> {target}")
    print(
        f"{prefix}written: {report.count('written')}  seeded: {report.count('seeded')}  "
        f"overwritten: {report.count('overwritten')}  unchanged: {report.count('unchanged')}"
    )
    _print_action_blocks(report, prefix)
    _print_block(
        prefix,
        SKIPPED_MANAGED_HEADING,
        report.by_action("skipped-exists", kind="managed"),
    )
    _print_adaptable_report(report, prefix)
    _print_kept_seeds_report(report, prefix)
    _print_skipped_links_report(report, prefix)
    if report.not_recorded:
        _print_as_typed(f"\n{prefix}not recorded: {report.not_recorded}")
    if args.diff:
        _print_overwrite_diffs(report, prefix)
    if stopped is not None:
        _print_as_typed(f"error: stopped after the files above: {stopped}")
        return 2
    return 0


def _cmd_list() -> int:
    manifest = load_manifest()
    skills = manifest.skills
    width_name = max(len(s.name) for s in skills)
    width_profile = max(len(s.profile) for s in skills)
    for entry in skills:
        print(
            f"{entry.name:<{width_name}}  {entry.profile:<{width_profile}}  {entry.invocation:<8}  {entry.summary}"
        )
    print(f"\n{len(skills)} skill(s) shipped by the plugin")
    return 0


# --- `new-pack` ---------------------------------------------------------------------------

# The skeleton `new-pack` copies. Deliberately NOT a pack: neither marketplace manifest
# lists it, and every pack enumeration in this package -- `shipped_skill_dirs()`,
# `available_packs()`, and the test modules that follow them -- iterates the `PACKS`
# literal instead of globbing `plugins/*`. That is what keeps a skill directory in here
# invisible to `load_manifest()`, which raises on an unlisted skill dir and would redden
# the whole suite on the day the template was added.
PACK_TEMPLATE = "plugins/_template"

# The template's own README documents the template, not the pack, so it is the one file
# that is not copied. Matched against the relative posix path, so only the top-level one
# is skipped and a `skills/<name>/README.md` would still be copied (and still be a bug).
_TEMPLATE_ONLY: frozenset[str] = frozenset({"README.md"})

# Copied under another name: the pack's own README is written from its own template file,
# because the suite requires one in every pack and the template's README is skipped above.
# Keyed by the relative posix path in the template, valued by the one in the new pack.
_TEMPLATE_RENAMES: dict[str, str] = {"PACK_README.md": "README.md"}

# Renamed to the author's skill name on copy.
_TEMPLATE_SKILL_DIR = "example-skill"

# Substituted in these; anything else is copied byte for byte.
_TEMPLATE_TEXT_SUFFIXES: frozenset[str] = frozenset(
    {".md", ".json", ".toml", ".txt", ".yaml", ".yml"}
)

_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")

# The charset `tests/test_plugin.py` asserts every plugin name against. Refused here
# rather than at test time, because the failure it produces there names the generated
# manifest rather than the argument that caused it.
_PACK_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")

# Words a title-caser gets wrong, listed rather than guessed from length -- `ai` is an
# initialism and `go` is a language name, and both are two letters. This only produces
# the DEFAULT display name; `--display-name` overrides it.
_INITIALISMS: frozenset[str] = frozenset(
    {"ai", "ml", "cli", "api", "sdk", "sql", "db", "ui", "ux", "os", "io", "js", "ts"}
)


def _project_metadata(repo: Path) -> dict[str, object]:
    """`[project]` from the checkout's `pyproject.toml`, or a usage error naming why not."""
    path = repo / "pyproject.toml"
    try:
        data = cast(
            "dict[str, object]", tomllib.loads(path.read_text(encoding="utf-8"))
        )
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise _UsageError(
            f"could not read pyproject.toml under {repo.name}: {exc}"
        ) from None
    project = data.get("project")
    if not isinstance(project, dict):
        raise _UsageError(
            "pyproject.toml has no [project] table, so a pack's version, repository "
            "and license cannot be derived -- and every one of those is asserted "
            "against it by the suite"
        )
    return cast("dict[str, object]", project)


def _required_string(table: dict[str, object], key: str, where: str) -> str:
    value = table.get(key)
    if not isinstance(value, str) or not value:
        raise _UsageError(f"pyproject.toml [project] has no usable {where}")
    return value


def _owner_url(repository: str) -> str:
    """The owner page for a repository URL: the same URL with its last segment dropped."""
    head, _, tail = repository.rstrip("/").rpartition("/")
    return head if head and tail else repository


def _default_display_name(plugin_name: str) -> str:
    """`lemmi-ai-kit-rust` -> `Lemmi AI Kit Rust`. A default, not a rule."""
    return " ".join(
        word.upper() if word in _INITIALISMS else word.capitalize()
        for word in plugin_name.split("-")
        if word
    )


def _pack_substitutions(
    repo: Path,
    *,
    pack: str,
    skill: str,
    plugin_name: str,
    display_name: str,
    description: str,
    author: str | None,
    author_url: str | None,
) -> dict[str, str]:
    """Every `{{KEY}}` the template may use, with the derivable half derived.

    Version, repository and license come from `pyproject.toml` rather than from flags
    on purpose: `test_plugin.py` asserts a pack's version and repository against that
    file and `test_license.py` asserts its license against `LICENSE`, so a value typed
    in here would be a test failure waiting on the next release bump -- and the wrong
    value the first time somebody authors a pack in a fork.

    The AUTHOR defaults to the same file and is overridable, which the others are not.
    CONTRIBUTING.md makes the `author` field a provenance label rather than metadata:
    a pack this repo's owner did not write must carry its own author in both manifests,
    and a default that silently claimed otherwise would produce exactly the mislabelling
    the rule exists to prevent -- on the path of least resistance.
    """
    project = _project_metadata(repo)
    urls = project.get("urls")
    repository = _required_string(
        cast("dict[str, object]", urls) if isinstance(urls, dict) else {},
        "Repository",
        "urls.Repository",
    )
    author_name = author or ""
    if not author_name:
        authors = project.get("authors")
        if isinstance(authors, list) and authors:
            first = cast("list[object]", authors)[0]
            if isinstance(first, dict):
                raw = cast("dict[str, object]", first).get("name")
                author_name = raw if isinstance(raw, str) else ""
    if not author_name:
        raise _UsageError(
            "pyproject.toml [project] names no author and --author was not given, so "
            "the pack cannot credit one"
        )

    return {
        "PACK": pack,
        "SKILL_NAME": skill,
        "PLUGIN_NAME": plugin_name,
        "DISPLAY_NAME": display_name,
        "DESCRIPTION": description,
        "VERSION": _required_string(project, "version", "version"),
        "LICENSE": _required_string(project, "license", "license"),
        "REPOSITORY": repository,
        "AUTHOR_NAME": author_name,
        "AUTHOR_URL": author_url or _owner_url(repository),
    }


def _render_template(text: str, subs: dict[str, str], where: str) -> str:
    """Substitute, then refuse anything still holding a placeholder.

    Failing loudly is the point. Passing an unknown key through would write a literal
    `{{...}}` into a marketplace listing, and the only things that read that listing are
    a plugin host and whoever is deciding whether to install.
    """
    rendered = _PLACEHOLDER_RE.sub(lambda m: subs.get(m.group(1), m.group(0)), text)
    unresolved = sorted({m.group(1) for m in _PLACEHOLDER_RE.finditer(rendered)})
    if unresolved:
        raise _UsageError(
            f"{where}: template placeholder(s) with no value: "
            f"{', '.join(unresolved)} -- give them a value in _pack_substitutions, or "
            "drop them from the template"
        )
    return rendered


def _pack_layout(template: Path, skill: str) -> list[tuple[Path, Path]]:
    """(source, destination relative to the new pack) for every file that gets copied."""
    pairs: list[tuple[Path, Path]] = []
    for source in sorted(p for p in template.rglob("*") if p.is_file()):
        relative = source.relative_to(template)
        if relative.as_posix() in _TEMPLATE_ONLY:
            continue
        renamed = _TEMPLATE_RENAMES.get(relative.as_posix())
        if renamed is not None:
            pairs.append((source, Path(renamed)))
            continue
        parts = list(relative.parts)
        if len(parts) > 2 and parts[0] == "skills" and parts[1] == _TEMPLATE_SKILL_DIR:
            parts[1] = skill
        pairs.append((source, Path(*parts)))

    # Guard the template, not the argument. A template missing one of these still copies
    # cleanly and produces a pack the suite rejects with an error naming the generated
    # manifest instead of the skeleton that omitted it.
    produced = {destination.as_posix() for _, destination in pairs}
    required = (
        ".claude-plugin/plugin.json",
        ".codex-plugin/plugin.json",
        "README.md",
        f"skills/{skill}/SKILL.md",
    )
    missing = [name for name in required if name not in produced]
    if missing:
        raise _UsageError(
            f"{PACK_TEMPLATE} cannot produce a valid pack: no {', '.join(missing)} "
            f"(the example skill directory must be named `skills/{_TEMPLATE_SKILL_DIR}/`)"
        )
    return pairs


def _relative_to_repo(path: Path, repo: Path, fallback: str) -> str:
    """`path` as a repo-relative posix path, or `fallback` when it sits outside `repo`."""
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except (OSError, ValueError):
        return fallback


def _package_dir_relative(repo: Path) -> str:
    """Where this package sits inside `repo`, as a repo-relative posix path.

    Two cases, both derived. Normally the running package IS the target checkout's, so
    the answer falls straight out of `Path(__file__)`. When `--repo` names a DIFFERENT
    checkout -- which the round-trip test does deliberately -- the running package is
    somewhere else entirely, so it is located inside the target by its own directory
    name. Neither spelling puts a repo-layout path literal into this file, which ships
    inside a plugin payload where no `plugins/<pack>/` exists above it.
    """
    here = Path(__file__).resolve().parent
    inside = _relative_to_repo(here, repo, "")
    if inside:
        return inside
    for candidate in sorted((repo / "plugins").glob(f"*/src/{here.name}")):
        if candidate.is_dir():
            return candidate.relative_to(repo).as_posix()
    return here.name


def _registration_steps(
    repo: Path, pack: str, plugin_name: str
) -> list[tuple[str, str]]:
    """The chokepoints a new pack must be registered in, and what to add to each.

    Derived, not written down. The marketplace pair comes from the same constant the
    publish guard reads, so a manifest added there appears here too. The package paths
    and Core's two manifests are computed because spelling any of them as a literal would
    put a repo-layout path into a file that ships inside a plugin payload, where there is
    no `plugins/<pack>/` above it. A test is named by its function, never by its line: a
    line number is stale after the next edit above it.
    """
    package_dir = _package_dir_relative(repo)
    core_root = Path(package_dir).parent.parent.as_posix()
    assets = _relative_to_repo(
        assets_root(), repo, f"{package_dir}/{assets_root().name}"
    )
    source = f"./plugins/{pack}"
    steps: list[tuple[str, str]] = [
        (
            relative,
            f'add "{plugin_name}" with source {source} -- copy the `source` syntax '
            "this file's existing entries use (the two hosts spell it differently) and "
            "every other field they carry (a Codex entry also needs `policy` and "
            "`category`)",
        )
        for relative in publish.MARKETPLACE_MANIFESTS
        if (repo / relative).is_file()
    ]
    steps += [
        (
            f"{package_dir}/manifest.py",
            f'add "{pack}" to Pack, PACKS and PACK_PLUGIN_NAMES, and its profile (the '
            "pack's own name) to PROFILES; pack_for_profile() accepts any profile that "
            "is a pack, so it needs no edit",
        ),
        (
            f"{assets}/manifest.toml",
            "one [[skills]] entry per skill in the pack, each with `name`, `profile` "
            "(the pack's, from the step above), `phase` (one of the [[phases]] ids; a workflow "
            "also gets `runs`), `invocation` and `summary`, and with `id` "
            "(the next free LAK-Snnn, never reused) and `aliases` (a list, empty for a "
            "new skill); then run `uv run python -B tests/process_map.py`, which puts "
            "the skills on the process map, docs/process-map.md",
        ),
        (
            "docs/upstream-sync.toml",
            "one row per skill, SORTED BY NAME, each with an explicit `upstream` "
            "(empty string when there is no counterpart) and a `direction` "
            '("kit-origin" when `upstream` is empty)',
        ),
        (
            "README.md",
            "update the skill counts (tests/test_readme_counts.py derives them from "
            "the asset manifest)",
        ),
        (
            "tests/test_upstream_sync.py",
            'add each skill whose row says direction = "kit-origin" to the pinned set '
            "in test_the_kit_origin_set_is_the_measured_one",
        ),
        (
            f"plugins/{pack}/.claude-plugin/plugin.json and tests/test_plugin.py",
            "only if the pack needs Core: declare it in `dependencies` as "
            "skill-authoring's manifest does, and add the pack to the set in "
            "test_claude_native_pack_dependencies",
        ),
        (
            f"{core_root}/.claude-plugin/plugin.json and "
            f"{core_root}/.codex-plugin/plugin.json",
            "restamp Core: manifest.py and manifest.toml change its payload, and "
            "publish-check blocks until both manifests carry one new version",
        ),
    ]
    return steps


def _cmd_new_pack(args: argparse.Namespace) -> int:
    if args.repo is None:
        repo = publish.checkout_root()
    else:
        repo = Path(args.repo).resolve()
        if not repo.is_dir():
            raise _UsageError(f"--repo is not a directory: {args.repo}")

    template = repo / PACK_TEMPLATE
    if not template.is_dir():
        raise _UsageError(
            f"no pack template at {PACK_TEMPLATE} under {repo.name} -- `new-pack` runs "
            "in a checkout of the kit, not in an adopter's project"
        )

    pack: str = args.name
    if _PACK_NAME_RE.fullmatch(pack) is None:
        raise _UsageError(
            f"pack name {pack!r} must match {_PACK_NAME_RE.pattern} -- it becomes both "
            "a directory name and a plugin name, and the suite asserts that charset"
        )
    destination = repo / "plugins" / pack
    if destination.exists():
        raise _UsageError(
            f"plugins/{pack} already exists -- `new-pack` never writes over a pack"
        )

    skill: str = args.skill or f"{pack}-conventions"
    if checks.SKILL_NAME_RE.match(skill) is None:
        raise _UsageError(
            f"skill name {skill!r} must match {checks.SKILL_NAME_RE.pattern} -- the "
            "audit rejects a skill whose directory name does not"
        )

    plugin_name: str = args.plugin_name or f"lemmi-ai-kit-{pack}"
    if _PACK_NAME_RE.fullmatch(plugin_name) is None:
        raise _UsageError(
            f"plugin name {plugin_name!r} must match {_PACK_NAME_RE.pattern}"
        )
    display_name: str = args.display_name or _default_display_name(plugin_name)
    # Shaped like the existing packs' descriptions rather than like a placeholder: this
    # string lands in two marketplace listings, and a default that reads as unfinished
    # is one somebody ships anyway.
    description: str = (
        args.description
        or f"{pack.capitalize()} conventions for projects using the "
        "Lemmi AI Kit core plugin."
    )

    subs = _pack_substitutions(
        repo,
        pack=pack,
        skill=skill,
        plugin_name=plugin_name,
        display_name=display_name,
        description=description,
        author=args.author,
        author_url=args.author_url,
    )
    layout = _pack_layout(template, skill)

    # Render everything before writing anything: a placeholder with no value must fail
    # with no pack on disk, not with a half-written one somebody has to clean up.
    rendered: list[tuple[Path, str | bytes]] = []
    for source, relative in layout:
        if source.suffix in _TEMPLATE_TEXT_SUFFIXES:
            where = f"{PACK_TEMPLATE}/{source.relative_to(template).as_posix()}"
            rendered.append(
                (
                    relative,
                    _render_template(source.read_text(encoding="utf-8"), subs, where),
                )
            )
        else:
            rendered.append((relative, source.read_bytes()))

    dry_run: bool = args.dry_run
    prefix = "[dry-run] " if dry_run else ""
    print(
        checks.ascii_safe(
            f"{prefix}lemmi-ai-kit {__version__} new-pack -> plugins/{pack}"
        )
    )
    for relative, _ in rendered:
        print(checks.ascii_safe(f"{prefix}  plugins/{pack}/{relative.as_posix()}"))

    if not dry_run:
        for relative, payload in rendered:
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(payload, str):
                target.write_text(payload, encoding="utf-8", newline="\n")
            else:
                target.write_bytes(payload)

    print(
        checks.ascii_safe(
            f"\n{prefix}{len(rendered)} file(s), plugin `{plugin_name}`, skill `{skill}`"
        )
    )
    print(
        checks.ascii_safe(
            "\nnot done yet -- register the pack. `new-pack` edits none of these: each "
            "is a reviewed chokepoint, and adding a plugin to a published marketplace "
            "listing is a decision, not a side effect of scaffolding."
        )
    )
    for index, (where, what) in enumerate(
        _registration_steps(repo, pack, plugin_name), 1
    ):
        print(checks.ascii_safe(f"  {index}. {where}"))
        print(checks.ascii_safe(f"     {what}"))
    print(
        checks.ascii_safe(
            "\nthen `uv run pytest` -- the suite is what tells you the pack is real. "
            "The whole path is in docs/authoring-a-pack.md."
        )
    )
    return 0


# Python 3.11 stops reading positionals at the first option, so it refuses `lint handoffs
# --project DIR FILE`, which 3.12 and later read. The parse itself is not changed here
# (intermixed parsing is an operator decision); the refusal names the order every version
# reads.
_FILE_POSITION_HINT = (
    "write FILE directly after the target, as in 'lint handoffs FILE --project DIR'"
)


def _unrecognized_arguments(command: str, extras: list[str]) -> str:
    """argparse's own refusal text, plus where FILE goes when `lint` has a stray word."""
    message = f"unrecognized arguments: {' '.join(extras)}"
    if command == "lint" and any(not extra.startswith("-") for extra in extras):
        message += f" -- {_FILE_POSITION_HINT}"
    return message


def _baseline_options(parser: argparse.ArgumentParser) -> None:
    """`--baseline` and `--write-baseline` on a multi-service check, exclusive of each other.
    Neither takes a value: the file's place follows from the team map."""
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--baseline",
        action="store_true",
        help=(
            "judge the run by the accepted-findings file in the tracked location: a finding it "
            "accepts prints as pre-existing, and only one it does not accept sets exit 1; "
            "with none left, spec-check's workspace scan still exits 2 when it could not "
            "measure a service's freshness"
        ),
    )
    group.add_argument(
        "--write-baseline",
        action="store_true",
        help=(
            "write this run's findings into the accepted-findings file in the tracked location, "
            "replacing the entries of the files this run reads; exit 0 when written. A run "
            "that could not measure or gave no verdict writes nothing and exits 2, and so "
            "does spec-check's workspace scan when it could not measure a service's "
            "freshness. A "
            "person's command, never an agent's: the file is reviewed in the tracked "
            "location's pull request"
        ),
    )


def _baseline_mode(args: argparse.Namespace) -> accepted_findings.Mode | None:
    if cast(bool, args.baseline):
        return accepted_findings.Mode.JUDGE
    if cast(bool, args.write_baseline):
        return accepted_findings.Mode.WRITE
    return None


def _cmd_brief_check(args: argparse.Namespace) -> int:
    """Print brief-check's report; both path arguments are checked absolute by the check."""
    report = brief_check.check(
        Path(cast(str, args.brief)),
        Path(cast(str, args.workspace)),
        _baseline_mode(args),
    )
    for line in brief_check.render(report):
        print(line)
    return report.exit_code


def _cmd_spec_lists(args: argparse.Namespace) -> int:
    """Print spec-lists' report; the check itself says that the folder is not absolute."""
    report = spec_lists.check(Path(cast(str, args.spec)))
    for line in spec_lists.render(report):
        _print_as_typed(line)  # a line may name a file, in any letters
    return report.exit_code


def _cmd_spec_check(args: argparse.Namespace) -> int:
    """Print spec-check's report; every path argument is checked absolute by the check."""
    spec = cast("str | None", args.spec)
    report = spec_check.check(
        Path(cast(str, args.workspace)),
        None if spec is None else Path(spec),
        [Path(value) for value in cast("list[str]", args.flows)],
        _baseline_mode(args),
    )
    for line in spec_check.render(report):
        print(line)
    return report.exit_code


def _cmd_service_index(args: argparse.Namespace) -> int:
    """Print service-index's report; every path argument is checked absolute by the run."""
    tracked = cast("str | None", args.tracked_location)
    draft = cast("str | None", args.rules_draft)
    if draft is not None and (args.write or args.in_agents_md):
        raise _UsageError(
            "--rules-draft only measures, so it cannot be combined with --write or "
            "--in-agents-md; add its lines to .ai/team-rules.md, then run --write without it"
        )
    leave_out = service_index.LeaveOut(
        tuple(cast("list[str]", args.leave_out)),
        cast("str | None", args.because) or "",
        cast("str | None", args.accepted_by) or "",
    )
    if leave_out.names or leave_out.why or leave_out.who:
        if args.in_agents_md:
            raise _UsageError(
                "--leave-out needs the map file, which --in-agents-md removes"
            )
        if not (leave_out.names and leave_out.why and leave_out.who):
            raise _UsageError(
                "--leave-out, --because and --accepted-by go together: name the folder, why it is "
                "left out and who accepted that"
            )
        for option, text in (
            ("--because", leave_out.why),
            ("--accepted-by", leave_out.who),
        ):
            refusal = clone_facts.words_refusal(text)
            if refusal is not None:
                raise _UsageError(f"{option}: {refusal}")
        if ":" in leave_out.who:
            raise _UsageError("--accepted-by: a name without a colon")
    report = service_index.run(
        Path(cast(str, args.workspace)),
        None if tracked is None else Path(tracked),
        write=cast(bool, args.write),
        in_agents_md=cast(bool, args.in_agents_md),
        accept=tuple(cast("list[str]", args.accept)),
        add=tuple(cast("list[str]", args.add)),
        rules_draft=None if draft is None else Path(draft),
        leave_out=leave_out,
    )
    for line in report.lines:
        print(line)
    return report.exit_code


def _printable(line: str) -> str:
    """ASCII with no control character, whatever a file or an argument held."""
    return spec_tables.UNPRINTABLE_RE.sub("?", checks.ascii_safe(line))


def _team_map_lookup(
    given: Path, service: str | None, view: bool = False
) -> tuple[list[str], int]:
    """The lookup's lines and exit code: 0 for the table's header, delimiter and rows (or the one
    row `service` names) as the file holds them, then the file read, then a tail a reader can
    drop: one `freshness` line per printed service, in the order of its first row and once
    however many rows name it (`service_index.verdicts`, a monorepo's service folders taken as
    `service_index.service_scan` takes them), a line that takes back their advice to pull the team
    project where a pull would do harm (`team_view.no_pull`), a line that says so when the services
    were looked for at the main checkout of the team project (`team_view.services_of`), a
    `not indexed: nested (<path>)`
    note for the git repositories one folder too deep to be services
    (`service_index.nested_repositories`, which says what it opens; none in a monorepo, whose
    services are folders of the one repository), and the sentence on what freshness cannot see
    (`provenance.BLIND_SPOT`), whatever the verdicts; 1, one line, when no row names `service`, and
    a second one when this copy of the map is behind the team's or cannot be compared with it
    (`team_view.map_is_behind`); 2, one line, when the map cannot be read, its table has no row, or
    two rows name `service`. Exits 1 and 2 print no freshness. Where the services or a
    verdict cannot be measured, such as a monorepo's declaration no reader can read, the rows still
    print and each verdict is `unknown` with what could not be measured; any other failure is raised to
    `main`, which exits 2 on it. It writes nothing; it opens
    the search's files, each through the workspace guard, and the read files of the printed
    services that the provenance block holds a digest for, as `verdicts` opens them, and it reads
    the shared branch of a printed service that has one through git (`shared_branch.read`), which
    fetches nothing.

    With `view` the lead's table (`team_view.view`) stands in place of all of that on exit 0; a map
    that cannot be read, or has no row, gives the same line and exit 2."""
    if not given.is_absolute():
        return [
            f"could not measure: --workspace {given.as_posix()} is a relative path; every "
            "path argument is absolute"
        ], 2
    folder = Path(os.path.normpath(given))
    try:
        if not workspace.is_folder(folder):
            return [
                f"could not measure: the --workspace folder {folder.name} is not a folder"
            ], 2
        block = workspace.find_team_map(folder)
        _, rows = spec_tables.read_team_map_table(
            block.path, block.body, block.begin_line
        )
    except spec_tables.CouldNotMeasure as problem:
        if problem.path == folder:
            return [
                f"could not measure: the --workspace folder {folder.name}: {problem.what}"
            ], 2
        return [problem.render(folder)], 2
    where = spec_tables.shown(block.path, folder)
    if not rows:
        empty = spec_tables.CouldNotMeasure(
            block.path,
            block.begin_line,
            "the table under the team-map block has no rows",
        )
        return [empty.render(folder)], 2
    if view:
        return team_view.view(folder, block, rows), 0
    chosen = list(rows)
    if service is not None:
        chosen = [row for row in rows if row.service == service]
        if not chosen:
            names = ", ".join(dict.fromkeys(row.service for row in rows))
            absent = f"{where}: no row for the service {service}; the team map's services: {names}"
            # The row may stand in the team's map and not in this copy of it.
            shared = team_view.team_branch(block)
            behind = team_view.map_is_behind(folder, block, shared)
            return [absent, behind] if behind else [absent], 1
        if len(chosen) > 1:
            numbers = ", ".join(str(row.line) for row in chosen)
            repeated = spec_tables.CouldNotMeasure(
                block.path,
                chosen[0].line,
                f"the service {service} has {len(chosen)} rows, at lines {numbers}; no row "
                "is picked",
            )
            return [repeated.render(folder)], 2
    # The rows follow the delimiter row, which follows the header (`spec_tables.read_table`).
    text = {line.number: line.text for line in block.body}
    first = rows[0].line
    table = [text[first - 2], text[first - 1], *(row.text for row in chosen)]
    lines = [_printable(line) for line in table]
    if lines != table:
        lines.append(
            f"{where}: a character outside ASCII or a control character is printed as ?"
        )
    # The tail a reader can drop: one verdict per printed service, in the order of its first
    # row, a repeated Service once, then the sentence once. The map is committed and was read, so
    # a scan that cannot be made takes only the verdicts away, never the rows.
    printed = list(dict.fromkeys(row.service for row in chosen))
    try:
        services = team_view.services_of(folder, block, rows)
        judged = service_index.verdicts(
            services.folder, block, printed, services.scan, map_folder=folder
        )
        tail = [judged[name].line for name in printed]
        if any(one.asks_for_a_pull for one in judged.values()):
            tail += filter(None, [team_view.no_pull(folder, block)])
        tail += filter(None, [services.note])
    except spec_tables.CouldNotMeasure as problem:
        whole = problem.path == folder
        reason = problem.what if whole else problem.render(folder)
        tail = [f"freshness {name}: unknown: {reason}" for name in printed]
    else:
        # The git repositories one folder too deep to be services, as the dry run prints them.
        if services.scan.service_folders is None:
            tail += service_index.nested_repositories(services.folder)
    return [*lines, f"read from {where}", *tail, provenance.BLIND_SPOT], 0


def _cmd_team_map(args: argparse.Namespace) -> int:
    """Print the team map's table, one service's row, or the lead's view; read-only."""
    lines, code = _team_map_lookup(
        Path(cast(str, args.workspace)),
        cast("str | None", args.service),
        cast(bool, args.view),
    )
    for line in lines:
        print(_printable(line))
    return code


def _cmd_team_project(args: argparse.Namespace) -> int:
    """Print team-project's report; only `parent-claude --write` writes, with service-index's
    composition of the team block, which team_project cannot import. `where`'s lines go out as
    UTF-8 bytes, as `--print-skills-index` does it, because its caller uses the paths as printed:
    a `?` for a letter outside ASCII would name another folder."""
    action = cast(str, args.action)
    project = cast("str | None", args.project)
    start = cast("str | None", args.start)
    asked = start if action == team_project.WHERE else project
    if asked is None:
        given, wanted = (
            ("--project", "--from") if start is None else ("--from", "--project")
        )
        raise _UsageError(f"team-project {action} takes {wanted} DIR, not {given}")
    outcome = team_project.run(
        action,
        Path(asked),
        service_index.parent_claude,
        write=cast(bool, args.write),
        branch=cast("str | None", args.branch),
        texts=cast("list[str]", args.text),
    )
    if action == team_project.WHERE:
        sys.stdout.flush()
        text = "".join(f"{team_project.printed(line)}\n" for line in outcome.lines)
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()
        return outcome.exit_code
    for line in outcome.lines:
        print(_printable(line))
    return outcome.exit_code


def _cmd_cite_check(args: argparse.Namespace) -> int:
    """Print cite-check's report. FILE and every folder a flag names are read against the
    project root when they are relative, as `lint handoffs FILE` reads its file."""
    root = _project_root(cast("str | None", args.project))
    tasks = cast("str | None", args.tasks)
    if cast(bool, args.links):
        given = {
            "--at": args.at,
            "--clone": args.clone,
            "--quotes": args.quotes,
            "--tasks": tasks,
            "--texts": args.texts,
            "--tree": args.tree,
        }
        for flag, value in given.items():
            if value:
                raise _UsageError(
                    f"--links reads links and no citation, so it takes no {flag}"
                )
        found = cite_check.check_links(Path(cast(str, args.file)), root)
        for line in cite_check.render_links(found):
            print(line)
        return found.exit_code
    texts = cast("str | None", args.texts)
    if texts is not None and not args.quotes:
        raise _UsageError("--texts names where quotes come from, so it needs --quotes")
    try:
        clones = cite_check.parse_clones(cast("list[str]", args.clone), root)
        trees = cite_check.parse_trees(cast("list[str]", args.tree), root)
        report = cite_check.check(
            Path(cast(str, args.file)),
            root,
            at=cast("str | None", args.at),
            clones=clones,
            tasks=None if tasks is None else Path(tasks),
            quotes=cast(bool, args.quotes),
            texts=None if texts is None else Path(texts),
            trees=trees,
        )
    except cite_check.FlagRefused as error:
        raise _UsageError(checks.ascii_safe(str(error))) from None
    for line in cite_check.render(report):
        print(line)
    return report.exit_code


def _cmd_board(args: argparse.Namespace) -> int:
    """Print the board over the named plans; read-only. A relative PLAN is read against the
    project root, as cite-check reads its FILE. With --page, the page of a team's tasks."""
    if cast(bool, args.page):
        return _board_page(args)
    given = {
        "--ref": args.ref is not None,
        "--write": args.write,
        "--check": args.check,
        "--date": args.date is not None,
        "--compare": args.compare is not None,
    }
    if alone := [option for option, is_given in given.items() if is_given]:
        raise _UsageError(
            f"board takes {alone[0]} only with --page, as in: board --page {alone[0]} ..."
        )
    named = cast("list[str]", args.plans)
    if not named:
        raise _UsageError(
            "board needs a PLAN, a tasks.md or a spec folder; for the page of a team's tasks "
            "type: board --page --project DIR"
        )
    root = _project_root(cast("str | None", args.project))
    plans = [Path(plan) for plan in named]
    report = plan_board.board(plans, root)
    for line in report.lines:
        print(_printable(line))
    return report.exit_code


def _board_page(args: argparse.Namespace) -> int:
    """Print or write the page of a team's tasks, or print their comparison with the pull requests."""
    if cast("list[str]", args.plans):
        raise _UsageError(
            "board --page reads the tasks/ of the team project and takes no PLAN: leave out the "
            "PLAN, or leave out --page"
        )
    write, check = cast(bool, args.write), cast(bool, args.check)
    states = cast("str | None", args.compare)
    not_with_states = {
        "--ref": args.ref is not None,
        "--date": args.date is not None,
        "--write": write,
        "--check": check,
    }
    if states is not None and any(not_with_states.values()):
        option = next(name for name, is_given in not_with_states.items() if is_given)
        raise _UsageError(
            f"board --page --compare takes no {option}: it reads the default branch of origin, "
            "whatever the day, and writes nothing; type: board --page --project DIR --compare FILE"
        )
    if write and check:
        raise _UsageError(
            "board --page takes --write or --check, not both: --check writes nothing, and "
            "--write says the same problems and counts"
        )
    project = cast("str | None", args.project)
    if project is None:
        raise _UsageError(
            "board --page needs --project DIR, the absolute path of the team project"
        )
    if states is not None:
        outcome = progress_page.compare(Path(project), Path(states))
    else:
        outcome = progress_page.run(
            Path(project),
            cast("str | None", args.ref),
            cast("date | None", args.date) or date.today(),
            write=write,
            check=check,
        )
    return _print_outcome(outcome)


def _print_outcome(outcome: progress_page.Outcome) -> int:
    """Print the page or the report alone on stdout, so it can be saved, and all else a run says on
    stderr. Both are UTF-8 whatever the locale: a text in another script would be unreadable
    otherwise."""
    said = "".join(f"{line}\n" for line in outcome.lines)
    for stream, text in ((sys.stdout, outcome.page), (sys.stderr, said)):
        stream.flush()
        stream.buffer.write(text.encode("utf-8"))
        stream.buffer.flush()
    return outcome.exit_code


def _cmd_team_docs(args: argparse.Namespace) -> int:
    """Print a report on the docs of a team project; read-only."""
    project = Path(cast(str, args.project))
    ref = cast("str | None", args.ref)
    if args.team_docs_command == "stale":
        outcome = team_docs.stale(project, ref, cast("str | None", args.doc))
    else:
        outcome = team_docs.changes(project, ref, cast(date, args.since))
    return _print_outcome(outcome)


def _cmd_leak_check(args: argparse.Namespace) -> int:
    """Print what a look through a commit found; read-only. The report is UTF-8, as `_print_outcome`
    writes it: a file whose name lost its letters could not be found."""
    folder = Path(cast("str | None", args.project) or ".").resolve()
    shown = leak_check.masked_name(str(folder))
    if not folder.is_dir():
        raise _UsageError(f"--project is not a directory: {shown}")
    top = _repository_top(folder)
    if top is None:
        raise _UsageError(f"not inside a git repository: {shown}")
    look = commit_keys.look(
        top,
        cast("str | None", args.commits),
        history=cast(bool, args.history),
        # At once: whoever waits for thousands of commits sees that it goes on.
        say=lambda line: print(line, file=sys.stderr, flush=True),
    )
    lines = [*look.lines]
    if folder != top:
        # Nor does a bare repository, or a submodule that was never checked out, hold a `.git`.
        below = leak_check.masked_name(folder.relative_to(top).as_posix())
        lines.append(
            f"{below} is not the top folder of a repository: {top.name}, which holds it, was read"
        )
    page = "".join(f"{team_project.printed(line)}\n" for line in lines)
    return _print_outcome(progress_page.Outcome(page, (), look.exit_code))


def _print_usage(lines: list[str]) -> int:
    """Print what a `usage` command reports and exit 0: these commands run inside another step,
    which a failure to record must never stop (only a usage error, caught by argparse, exits 2)."""
    for line in lines:
        print(checks.ascii_safe(line))
    return 0


def _cmd_usage_append(args: argparse.Namespace) -> int:
    return _print_usage(
        usage_commands.append_usage(
            aggregate=cast(str, args.aggregate),
            project=cast(str, args.project),
            slug=cast(str, args.slug),
            event=cast(str, args.event),
        )
    )


def _cmd_usage_lessons(args: argparse.Namespace) -> int:
    return _print_usage(usage_commands.record_lessons(project=cast(str, args.project)))


def _usage_window(args: argparse.Namespace) -> tuple[date, date]:
    since, until = cast(date, args.since), cast(date, args.until)
    if since > until:
        raise _UsageError(
            f"--since {since.isoformat()} is after --until {until.isoformat()}"
        )
    return since, until


def _cmd_usage_sweep(args: argparse.Namespace) -> int:
    since, until = _usage_window(args)
    return _print_usage(
        usage_sweep.sweep_usage(
            project=cast(str, args.project), since=since, until=until
        )
    )


def _cmd_usage_table(args: argparse.Namespace) -> int:
    since, until = _usage_window(args)
    return _print_usage(
        usage_report.usage_table(
            project=cast(str, args.project), since=since, until=until
        )
    )


def _cmd_usage_check(args: argparse.Namespace) -> int:
    """Print what `usage check` reports and exit with its verdict, as it is: unlike the other
    `usage` commands it runs as a gate, so 1 means findings and 2 could not measure."""
    outcome = usage_check.check_team_change(
        project=cast(str, args.project), base=cast(str, args.base)
    )
    for line in outcome.lines:
        print(checks.ascii_safe(line))
    return outcome.exit_code


def _cmd_usage(args: argparse.Namespace) -> int:
    if args.usage_command == "append":
        return _cmd_usage_append(args)
    if args.usage_command == "sweep":
        return _cmd_usage_sweep(args)
    if args.usage_command == "table":
        return _cmd_usage_table(args)
    if args.usage_command == "check":
        return _cmd_usage_check(args)
    return _cmd_usage_lessons(args)


def _cmd_settings(args: argparse.Namespace) -> int:
    """Print every setting of the kit in one project; read-only. The settings are those of its kit
    project, as the close reads them (`_learnings_root`): in a listed service, its team project."""
    given = _project_root(cast("str | None", args.project))
    root, note, _ = _learnings_root(given)
    lines, code = settings.report(root, given, note)
    for line in lines:
        _print_as_typed(line)
    return code


def _cmd_hook_check(args: argparse.Namespace) -> int:
    """Print which of the hooks beside this package answer, and when the client last called some of them in
    one project; it writes in a throwaway folder only."""
    core, named = Path(__file__).resolve().parents[2], cast("str | None", args.project)
    folder = hook_check.started_in(core) if named is None else _project_root(named)
    lines, code = hook_check.report(core, folder)
    for line in lines:
        _print_as_typed(line)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    # `parse_args` is exactly `parse_known_args` and then a refusal of anything left over;
    # it is spelled out only so the refusal can carry the hint. What parses is unchanged.
    args, extras = parser.parse_known_args(argv)
    if extras:
        parser.error(_unrecognized_arguments(args.command, extras))
    try:
        if args.command == "scaffold":
            return _cmd_scaffold(args)
        if args.command == "list":
            return _cmd_list()
        if args.command == "lint":
            return _cmd_lint(args)
        if args.command == "learnings-file":
            return _cmd_learnings_file(args)
        if args.command == "audit-skills":
            return _cmd_audit_skills(args)
        if args.command == "publish-check":
            return _cmd_publish_check(args)
        if args.command == "new-pack":
            return _cmd_new_pack(args)
        if args.command == "brief-check":
            return _cmd_brief_check(args)
        if args.command == "spec-check":
            return _cmd_spec_check(args)
        if args.command == "spec-lists":
            return _cmd_spec_lists(args)
        if args.command == "service-index":
            return _cmd_service_index(args)
        if args.command == "team-map":
            return _cmd_team_map(args)
        if args.command == "team-project":
            return _cmd_team_project(args)
        if args.command == "cite-check":
            return _cmd_cite_check(args)
        if args.command == "board":
            return _cmd_board(args)
        if args.command == "team-docs":
            return _cmd_team_docs(args)
        if args.command == "leak-check":
            return _cmd_leak_check(args)
        if args.command == "usage":
            return _cmd_usage(args)
        if args.command == "settings":
            return _cmd_settings(args)
        if args.command == "hook-check":
            return _cmd_hook_check(args)
    except (
        ManifestError,
        OSError,
        _UsageError,
        publish.PublishCheckError,
        whole_file.ChangedMeanwhile,
    ) as exc:
        _print_as_typed(f"error: {exc}")
        return 2
    except Exception as exc:
        # Anything else is a defect in the kit, not a finding: could not measure, exit 2.
        # Left alone, Python would exit 1, the code that means findings. The traceback goes
        # to stderr as Python would print it; stdout names only the exception's type,
        # because its message may quote what a file holds.
        traceback.print_exc()
        print(
            f"error: could not measure: unexpected {type(exc).__name__}, "
            "traceback on stderr"
        )
        return 2
    parser.error(f"unknown command: {args.command}")
