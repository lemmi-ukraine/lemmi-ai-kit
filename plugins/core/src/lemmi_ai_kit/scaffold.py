"""Scaffold the project-owned AI configuration files into a target project.

Skills are NOT copied here — they ship with the Claude Code plugin and load from
the plugin cache. This module places only the files a project owns and edits:

- **managed** — owned by the kit and safe to update on upgrade. Overwritten only
  with `force`. Defined by rule rather than by a path list: everything placed under
  `.ai/` that is neither one of the seeds below (the stateful logs, the store's
  README, the registers and the two files a search and the formatter read) nor an
  adaptable file. Today that is the self-ignoring `.gitignore` in each local-only
  folder (`_LOCAL_ONLY_FOLDERS`).
- **adaptable** — every template in `.ai/templates/` and
  `.ai/git-stacked-pr-workflow.md` (`_ADAPTABLE_PATHS`). The kit supplies a copy and a
  project makes it its own, so a copy that differs from the kit's may differ on purpose,
  even by being an older kit version (which hand-off contract version a project pins is
  its choice). Written when absent. With `force` an edited copy is kept byte
  for byte and the kit's current copy is written beside it as `<name>.kit-new`
  (replacing an earlier one); `reseed`, the destructive flag, overwrites it; with
  neither it is skipped. A copy that equals the kit's once CRLF is read as LF is
  unchanged in every mode. No attempt is made to recognise an unedited old kit
  version, because an old version can be the project's choice.
- **seeds** — written once, then owned by the project: `AGENTS.md`, `CLAUDE.md`,
  the stateful `.ai/*.md` logs (changelog, hypotheses), the learnings store's
  `.ai/learnings/README.md`, the registers a project fills in
  (`_SEED_REGISTER_FILES`) and the two files that a search and the formatter read in
  `.ai/` (`SEARCH_RULES_FILE`, `RUFF_SETTINGS_FILE`), and at a team setup, which names the team's packs, the team
  kit file `.ai/team-kit.toml`: the release part of the installed kit's version, those
  packs and the docs home when one is named (`team_kit_text`). With a docs home named, also the
  places of a team project (`team_setup`): a `.gitkeep` in each folder it still needs, and
  `CONTRIBUTING.md`, which is never planned where the team has a page of its own. Never
  touched on re-scaffold unless `reseed` is passed explicitly. A seed that `reseed` replaces is reported as `overwritten`, as a managed
  file `force` replaces is; `seeded` names a seed that was absent.

A monorepo's service folder takes the folder-only seed (`ai_folder` False): `AGENTS.md` and
`CLAUDE.md` alone, and nothing under `.ai/`, since a `.ai/` there would make that folder its own
kit project instead of the repository's top folder.

No mode writes through a link or outside the project. A path a run would write that is a
symbolic link, a hard link, under a link that loops, that starts a chain too deep or that
leads to no folder, or resolves outside the project through a parent folder that is a link is
left alone and reported as `skipped-link` with its reason (`LinkReason`), and so is a
`CLAUDE.md` that `AGENTS.md` is a link to: the kit's copy imports `AGENTS.md`, so the one file
would hold an import of itself and no rules. A parent link that stays inside the project is
followed, however its target spells the project folder. A path the run would not write is not
checked, so a link the run leaves alone changes nothing in its report. Every write replaces
its file from a temporary file beside it.

`.ai/learnings.md`, the legacy learnings buffer, is none of these: the scaffold never
plans it (`_NOT_PLANNED`), so a new project does not get it and no mode, `reseed`
included, touches a project's copy. Nor does it plan a lesson file of the store.

A kept `AGENTS.md` or `CLAUDE.md` is also READ, never written, to say what it lacks of
what kit-setup works on: the kit's sections, or the import of `AGENTS.md`
(`SeedDiagnosis`). Another tool may have written the file first, and `reseed`, the
flag the report offers for a kept seed, would overwrite it. A `CLAUDE.md` that is the
same file as `AGENTS.md`, a symlink or a hard link, is that one file read once, so it
is not diagnosed. A file that git keeps as a link and holds as text here (`link_text`) is
told as that, never as lacking a line, wherever the link leads.

No counts here on purpose. `plan()` is the authority: a number in this docstring
goes stale the moment a template ships, which is how a downstream document came to
promise nine files when eleven were planned.
"""

from __future__ import annotations

import difflib
import errno
import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from lemmi_ai_kit import (
    __version__,
    checks,
    core_manifest,
    link_text,
    secret_forms,
    team_project,
    team_setup,
    workspace,
)
from lemmi_ai_kit.manifest import PACKS_WITH_CORE, Manifest, SkillEntry, assets_root
from lemmi_ai_kit.spec_tables import CouldNotMeasure, parse_document, shown
from lemmi_ai_kit.team_project import (
    _checked_docs_home,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.whole_file import ChangedMeanwhile, stop_if_changed, write_whole

Action = Literal[
    "written",
    "overwritten",
    "unchanged",
    "skipped-exists",
    "kept-kit-new",
    "seeded",
    "skipped-seed",
    "skipped-link",
]

Kind = Literal["managed", "adaptable", "seed"]

# Why a write was not made (`skipped-link`): the path written is a symbolic link (a dangling
# one, or a Windows junction, included), or a link that git holds as text there (`link_text`),
# or a parent folder is a link that loops or that starts
# a chain of links too deep for the system, which gives the two one error, or the path
# resolves outside the project through a parent folder that is a link, or a parent folder is a
# link that leads to nothing or to a file, or the file there has a second name, a hard link, or
# the path is the CLAUDE.md that AGENTS.md is a link to.
LinkReason = Literal[
    "symbolic link",
    "link held as text",
    "may be a link held as text",
    "hard link",
    "outside the project",
    "link loop",
    "broken link",
    "read as AGENTS.md",
]

# What a kept AGENTS.md or CLAUDE.md can lack of what kit-setup works on. Only a lack is
# named: a file that holds one of the kit's sections, or imports AGENTS.md, has no
# diagnosis (nor has a CLAUDE.md that is a link to AGENTS.md), and a seed that is neither
# file is not read at all. A file that git keeps as a link and holds as text here
# (`link_text`) is named as that in place of what it lacks: a line added to it would become
# part of the place the link leads to.
SeedDiagnosis = Literal[
    "agents-md-no-kit-sections",
    "claude-md-no-agents-import",
    "agents-md-not-read",
    "claude-md-not-read",
    "link-held-as-text",
    "may-be-a-link-held-as-text",
]

AGENTS_MD = "AGENTS.md"
CLAUDE_MD = "CLAUDE.md"

# AGENTS.md holds the kit's sections when any one of these appears: the heading the
# template carries (a whole line, trailing whitespace ignored), the begin marker of a block
# kit-setup's Step 3 fills in (a substring of a line), or a stub it has not filled yet (a
# substring).
_PROJECT_RULES_HEADING = "### Project rules"
_PROJECT_STUB = "TODO(project)"

# The id of the block service-index writes into the parent `CLAUDE.md` of a team project: the
# team map's pointer, the lookup, the team kit and the team's rules, inline, so a session started
# in a service has them with no import to approve.
TEAM_BLOCK = "team-block"
# The marker blocks workspace mode writes: the team map and the overview into a parent folder's
# AGENTS.md, which holds none of the kit's rules, and the team block into its CLAUDE.md. None of
# them is one of Step 3's blocks below.
WORKSPACE_BLOCK_IDS: tuple[str, ...] = (
    workspace.TEAM_MAP,
    workspace.OVERVIEW,
    TEAM_BLOCK,
)

# Step 3's own block ids. Workspace mode writes marker blocks of its own
# (`WORKSPACE_BLOCK_IDS`) into the AGENTS.md of a parent folder that holds none of the kit's
# rules, so a bare `<!-- lemmi-ai-kit:begin` is no anchor: one of these ids is, followed by
# a space, `-->` or the end of its line.
_KIT_BLOCK_IDS: tuple[str, ...] = (
    "commands",
    "conventions",
    "restart",
    "project-rules",
)
_KIT_BLOCK_BEGIN_RE = re.compile(
    rf"<!-- lemmi-ai-kit:begin (?:{'|'.join(map(re.escape, _KIT_BLOCK_IDS))})(?: |-->|$)"
)

# CLAUDE.md imports AGENTS.md when `@AGENTS.md` or `@./AGENTS.md` appears as a token whose
# `@` starts the line or follows whitespace and which ends at whitespace or the end of the
# line: Claude Code ends an import path at the first space, so `@AGENTS.md.bak` names
# another file, and an `@` inside a word, as in an address, imports nothing. The search
# runs on the lines `_visible_lines` returns, with what Claude Code reads no import from
# masked.
_AGENTS_IMPORT_RE = re.compile(r"(?<!\S)@(?:\./)?AGENTS\.md(?!\S)")

# What Claude Code reads no import from: a fenced code block, an HTML comment and a code
# span. A fence opens at a line whose text, after at most three spaces, starts with three
# or more backticks or tildes, and closes at a line that starts the same way with the same
# character and at least as many of them. A comment runs from `<!--` to the next `-->`,
# across lines. A code span runs from a backtick run to the next run of the same length on
# the line, and a run with no partner is text.
_FENCE_RE = re.compile(r" {0,3}(?P<run>`{3,}|~{3,})")
_COMMENT_CLOSE = "-->"
_CODE_SPAN = r"(?P<span>(?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`))"
_HIDDEN_ON_ITS_LINE = _CODE_SPAN + r"|<!--.*?-->"
_HIDDEN_ON_ITS_LINE_RE = re.compile(_HIDDEN_ON_ITS_LINE)
# The same, plus a comment that opens on the line and does not close on it.
_HIDDEN_OR_OPENING_RE = re.compile(_HIDDEN_ON_ITS_LINE + r"|(?P<opening><!--.*)")
# The two above without the closed comment, for a line that holds no `-->`, where no comment
# can close: tried there, the closed comment rescans the line to its end from each opener
# (40,000 unclosed openers on one line took 50 s). A line that also holds a `-->` keeps it,
# and when it opens no comment, each opener past its last `-->` is made text first
# (`_closable_openers_only`), so thousands of those cost nothing either.
_SPAN_ONLY_RE = re.compile(_CODE_SPAN)
_SPAN_OR_OPENING_RE = re.compile(_CODE_SPAN + r"|(?P<opening><!--.*)")
# Stands in for each character that is hidden. It is not whitespace, so a token cannot start
# or end beside it, and it is no part of a token, so none can be put together across it.
_MASKED = "\x00"

# A UTF-8 byte-order mark is no reason to say a file could not be read.
_SEED_ENCODING = "utf-8-sig"

_SEED_STATE_FILES: tuple[str, ...] = (
    "ai-changelog.md",
    "improvement-hypotheses.md",
)

# Relative to `assets/ai/`. The learnings store's README, a seed because a project may add
# its own rules to it and `force` must keep them. The store's lesson files are the project's
# and never planned.
_SEED_STORE_FILES: tuple[str, ...] = ("learnings/README.md",)

# Relative to `assets/ai/`. Payload files the scaffold never plans. `learnings.md` is the old
# seed of the legacy buffer: lessons go to the store, and a project's `.ai/learnings.md` must
# stay byte for byte in every mode, because rewriting it loses its entries. Planned, it would
# fall to the managed rule, and `force` would replace a project's buffer with an empty one.
_NOT_PLANNED: tuple[str, ...] = ("learnings.md",)

# Relative to `assets/ai/`. Project-owned registers: the kit ships the structure and the
# project fills in the rows, so they are seeds. As managed files, `force` would replace a
# filled register with the kit's empty copy and the project's rows would be lost.
_SEED_REGISTER_FILES: tuple[str, ...] = (
    "critical-journeys.md",
    "host-rules.md",
    "release-steps.md",
    "review-rules.md",
)

# Relative to `assets/ai/`, like `_SEED_STATE_FILES`. The kind is described in the
# module docstring: a file a project may keep edited, or pinned to an older kit
# version on purpose. A name that ends in a slash is a folder with all it holds.
_ADAPTABLE_PATHS: tuple[str, ...] = ("templates/", "git-stacked-pr-workflow.md")

# The kit's current copy of an edited adaptable file is written beside it under this
# suffix, so the project can compare the two and merge or replace.
KIT_NEW_SUFFIX = ".kit-new"

# The local-only folders the skills call gitignored, `consolidation-gates`, whose record of an
# approved clean-up is never committed, and `usage`, whose ledger records nothing
# in a git project until git ignores it (`usage_ledger.check_ignore`). Each gets ONE self-ignoring
# `.gitignore` -- a star, then an exception for the file itself -- so git ignores every
# note in the folder but not the rule, and the rule travels with the folder. Where the
# project's own ignore rules already cover the folder, git ignores the rule too, which
# is harmless: the notes stay ignored. Generated here rather than shipped under
# `assets/ai/`: a star in a payload folder would also ignore every other file put there
# in the kit's own tree. No other file with rules for git is ever written; the project's root
# `.gitignore` is not touched.
_LOCAL_ONLY_FOLDERS: tuple[str, ...] = (
    "tmp",
    "handoffs",
    "retrospectives",
    "usage",
    "consolidation-gates",
)
_SELF_IGNORING = b"*\n!.gitignore\n"

# What git ignores, a search program skips, so an agent's search answered "nothing found" for notes
# that were there. Of the local-only folders, these two hold notes that a later session looks for.
_SEARCHED_FOLDERS: tuple[str, ...] = ("handoffs", "retrospectives")
# Files that often hold keys, beside the names the kit refuses to push (`secret_forms.REFUSED_NAMES`).
# There the content of a key in text form decides, because many are public; a search has no such second
# look, so it passes over all of them.
_MORE_KEY_FILES: tuple[str, ...] = (
    "*.env",
    "*.key",
    "*.pem",
    "*.ppk",
    ".npmrc",
    "[aA]pp[sS]ettings*.json",
    "hosts.yml",
    "local.settings.json",
    "secrets*.json",
    "secrets*.toml",
    "secrets*.y*ml",
)
# The folders of a repository that no search is meant for.
_UNSEARCHED_FOLDERS: tuple[str, ...] = (".git/", "node_modules/", ".venv/")
# Read by ripgrep, on which many agents' search tools are built, and by the kit's own file search, both
# before any `.gitignore`, and never by git. A line that opens a folder therefore outranks the rules of
# every repository inside it, for ruff as well: the scratch folder, where clones and worktrees lie, is not
# opened, and below the two that are, `_UNSEARCHED_FOLDERS` stay shut. A line that shuts a name holds in such
# a repository too, because ripgrep reads this file past the repository's own `.git`: so each key name stands
# behind an opened folder, and a clone in the scratch folder keeps its tracked `appsettings.json`. A seed,
# because a project adds its own folders with people's data to it, and a refresh that wrote over those lines
# would open them. Generated here, as the file above is: shipped under `assets/ai/` it would hold for searches
# in the kit's own tree.
SEARCH_RULES_FILE = ".ai/.ignore"
_SEARCH_RULES = "\n".join(
    (
        "# What an agent's search finds in this folder. ripgrep, the program behind many search tools, skips",
        '# what git ignores and then answers "nothing found". It reads this file first; git never reads it.',
        "# The last line that matches a file or a folder decides.",
        "",
        "# Notes for a later session: found, also where the project's own .gitignore names one of the two",
        "# folders. A rule for .ai/ as a whole, there or in .git/info/exclude, still shuts both from above.",
        *(f"!/{folder}/{rest}" for folder in _SEARCHED_FOLDERS for rest in ("", "**")),
        "",
        "# The scratch folder can grow very large, and a clone in it has ignore rules of its own.",
        "/tmp/",
        "",
        "# Not meant for a search, in a repository that lies among the notes. These lines and the key files'",
        "# stand below every line that opens a folder.",
        *_UNSEARCHED_FOLDERS,
        "",
        "# Files in the two folders that often hold keys: not found. Each name stands behind its folder, because",
        "# a search in a clone in the scratch folder reads this file too, and a bare name would hide files of the",
        "# clone. The names count in this letter case, and a search with a file pattern outranks this file: *.json",
        "# or .ai/** still finds one, so keep keys out of both folders.",
        *(
            f"/{folder}/**/{name}"
            for folder in _SEARCHED_FOLDERS
            for name in (*secret_forms.REFUSED_NAMES, *_MORE_KEY_FILES)
        ),
        "",
        "# Two lines more shut a folder with people's data to a search that names no file pattern, wherever in",
        "# this folder it lies:",
        "# <folder>/",
        "# **/<folder>/**",
        "",
    )
).encode()

# ruff reads `.ignore` files as well, so without this file its formatter and its linter would go through
# the two folders that the search rules open. It takes its settings for a Python file from the nearest
# settings file above it and from no other, so for the rest of `.ai/` this one has to name the project's
# own (`extend`); a name that leads to no file stops every run of ruff in the project. A seed for that line.
RUFF_SETTINGS_FILE = ".ai/ruff.toml"
# Where ruff looks for the settings of a folder, in its order.
_RUFF_NAMES: tuple[str, ...] = (".ruff.toml", "ruff.toml", "pyproject.toml")

_CLAUDE_PLACEHOLDERS: dict[str, Literal["user", "auto", "internal"]] = {
    "{{SKILLS_USER}}": "user",
    "{{SKILLS_AUTO}}": "auto",
    "{{SKILLS_INTERNAL}}": "internal",
}


@dataclass(frozen=True)
class PlannedFile:
    """One file the scaffolder wants to place into the target project."""

    relative: str
    content: bytes
    kind: Kind


@dataclass(frozen=True)
class Replaced:
    """What an `overwritten` file held before the run, and the kit's bytes the run writes there."""

    before: bytes
    after: bytes


@dataclass(frozen=True)
class FileResult:
    relative: str
    action: Action
    kind: Kind
    # Set only on a kept AGENTS.md or CLAUDE.md that lacks what kit-setup works on. None
    # for every other file, and for a kept one that has it.
    diagnosis: SeedDiagnosis | None = None
    # Set only on a `skipped-link` result, whose `relative` is then the path the write would
    # have gone to: the `.kit-new` name for a kept adaptable file.
    link_reason: LinkReason | None = None
    # Set only on an `overwritten` result, on a dry run too: what `overwrite_diff` shows.
    replaced: Replaced | None = None
    # Only on a `kept-kit-new` result: the `.kit-new` file there holds other text than the kit's,
    # an older kit copy or somebody's half-made merge, which the write replaces.
    replaces_other_text: bool = False


@dataclass
class Report:
    results: list[FileResult] = field(default_factory=list)
    # What each path that the run writes, or a dry run would write, held when it was read, None for no file.
    held: dict[str, bytes | None] = field(default_factory=dict[str, "bytes | None"])
    # What to do about a docs home that no team kit file names once the run has ended.
    not_recorded: str = ""

    def count(self, *actions: Action) -> int:
        return sum(1 for r in self.results if r.action in actions)

    def by_action(self, action: Action, kind: Kind | None = None) -> list[str]:
        return [
            r.relative
            for r in self.results
            if r.action == action and (kind is None or r.kind == kind)
        ]

    def kept_seeds(self) -> list[str]:
        """The seeds kept because they differ from the kit's bytes, minus the diagnosed."""
        return [
            r.relative
            for r in self.results
            if r.action == "skipped-seed" and r.diagnosis is None
        ]

    def diagnosed_seeds(self) -> list[tuple[str, SeedDiagnosis]]:
        """The kept seeds that kit-setup works on, each with what it lacks or why no line may be
        added to it."""
        return [
            (r.relative, r.diagnosis) for r in self.results if r.diagnosis is not None
        ]


def _repo_url() -> str | None:
    """The repository URL Core's manifest names, or None when it names none.

    The manifest is in every copy, an install included, where package metadata and
    `pyproject.toml` are not.
    """
    url = core_manifest().get("repository")
    return url if isinstance(url, str) and url else None


def attribution_line() -> str:
    """One-line provenance footer stamped into the generated AGENTS.md: the kit's link, and the
    version of the copy that wrote it as `(version <string>)`, the token the skills index's
    begin marker carries too. A copy that cannot read its version stamps `0.0.0+unknown`, so a
    failed read is told apart from a file seeded before builds stamped it."""
    url = _repo_url()
    kit = f"[lemmi-ai-kit]({url})" if url else "lemmi-ai-kit"
    return f"*Generated by {kit} (version {__version__}).*"


# The kit's footer as the whole last line of an AGENTS.md, in every form a build has written:
# with the link or without it, with the version or, before builds stamped it, without; white
# space after it ignored. Any other last line, one that starts the same way included, is the
# project's text, and so is text below a footer.
_FOOTER_RE = re.compile(
    rb"\n\*Generated by (?:lemmi-ai-kit|\[lemmi-ai-kit\]\([^()\s]+\))"
    rb"(?: \(version [0-9A-Za-z.+-]+\))?\.\*\s*\Z"
)


def _without_attribution(content: bytes) -> bytes:
    """`content` less the kit's footer, when that is its last line: the footer names the copy
    that wrote the file, not the kit's text."""
    return _FOOTER_RE.sub(b"", content)


def _with_attribution(content: bytes) -> bytes:
    text = content.decode("utf-8").rstrip("\n")
    return f"{text}\n\n---\n\n{attribution_line()}\n".encode()


def _skill_line(entry: SkillEntry) -> str:
    if entry.invocation == "user":
        return f"- `/{entry.plugin_name}:{entry.name}` — {entry.summary}"
    return f"- {entry.name} — {entry.summary}"


def render_claude_md(manifest: Manifest) -> str:
    """The kit's `CLAUDE.md`: its index lists the skills of the packs that lie beside this copy, and
    of the packs that come with Core, from the registry.

    A checkout holds all packs. An installed Core lies alone, so without the second part the index
    would leave out the skills of packs that its manifest asks the host to install with it. Rendering
    this index never installs or enables any plugin.
    """
    packs = {entry.pack for entry in manifest.skills}.union(PACKS_WITH_CORE)
    return claude_md_of([e for e in manifest.registry.skills if e.pack in packs])


def claude_md_of(skills: Sequence[SkillEntry]) -> str:
    """The `CLAUDE.md` template with an index of exactly these skills, each under its plugin's name."""
    template = (assets_root() / "templates" / "CLAUDE.md").read_text(encoding="utf-8")
    for placeholder, invocation in _CLAUDE_PLACEHOLDERS.items():
        lines = [_skill_line(e) for e in skills if e.invocation == invocation]
        block = "\n".join(lines) if lines else "- (none)"
        template = template.replace(placeholder, block)
    return template


# The block a CLAUDE.md the scaffold kept is offered (kit-setup Step 3). Not one of
# `_KIT_BLOCK_IDS`: those anchor the kit's sections in an AGENTS.md. The begin marker names
# the copy that printed it, as the AGENTS.md footer does, inside the marker's note: after a
# space, so `workspace.MARKER_RE` still reads the id as `skills-index`. The text between the
# markers carries no version, so a refresh that compares it sees no change between builds.
SKILLS_INDEX = "skills-index"
SKILLS_INDEX_BEGIN = (
    f"<!-- lemmi-ai-kit:begin {SKILLS_INDEX} (version {__version__}, "
    "generated from the kit's catalog; kit-setup refresh updates this block) -->"
)
SKILLS_INDEX_END = f"<!-- lemmi-ai-kit:end {SKILLS_INDEX} -->"
_SKILLS_HEADING = "## Skills"


def skills_section(rendered: str) -> str:
    """The `## Skills` section of a rendered CLAUDE.md, joined with LF, its trailing blank
    lines dropped.

    A section runs from its heading to the next heading of the same or a higher level (as
    `checks.ends_section` reads it), else to the end, so a `###` heading inside it stays in it. A
    text with no such heading raises before anything is printed: the CLI reports could not
    measure.
    """
    document = parse_document(Path("CLAUDE.md"), rendered).lines
    lines = [line.text for line in document]
    if _SKILLS_HEADING not in lines:
        raise ValueError(f"the CLAUDE.md template has no {_SKILLS_HEADING!r} heading")
    start = lines.index(_SKILLS_HEADING)
    below = range(start + 1, len(lines))
    end = next((n for n in below if checks.ends_section(document[n])), len(lines))
    return "\n".join(lines[start:end]).rstrip("\n")


def render_skills_index(manifest: Manifest) -> str:
    """The rendered CLAUDE.md's `## Skills` section, between the `skills-index` markers.

    It is cut from `render_claude_md`'s own output, so the block a kept CLAUDE.md is offered
    and the section a fresh scaffold writes cannot drift apart.
    """
    section = skills_section(render_claude_md(manifest))
    return f"{SKILLS_INDEX_BEGIN}\n{section}\n{SKILLS_INDEX_END}\n"


def _walk_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


def kit_new_relative(relative: str) -> str:
    """Where the kit's current copy of an edited adaptable file is written beside it."""
    return f"{relative}{KIT_NEW_SUFFIX}"


def _kind_inside_ai(rel_inside: str) -> Kind:
    if rel_inside in (*_SEED_STATE_FILES, *_SEED_STORE_FILES, *_SEED_REGISTER_FILES):
        return "seed"
    if rel_inside.startswith(_ADAPTABLE_PATHS):
        return "adaptable"
    return "managed"


def team_kit_text(
    release: str, packs: Sequence[str], docs_home: str | None = None
) -> bytes:
    """The team kit file a team setup seeds: `release`, the release part of the installed kit's
    version, never the build stamp after a `+`, each pack the lead chose, once, in the order
    given, and the docs home when one is given. team-project status and service-index check every
    value before they use it."""
    listed = ", ".join(f'"{pack}"' for pack in dict.fromkeys(packs))
    home = "" if docs_home is None else f"{_docs_home_line(docs_home)}\n"
    return (
        "# The team's kit release and packs. kit-setup wrote them at team setup; the lead edits\n"
        "# release to move the team, and every member's kit is checked against it.\n"
        f'release = "{release}"\n'
        f"packs = [{listed}]\n{home}"
    ).encode()


def _docs_home_line(home: str) -> str:
    """The team kit file's line for the docs home. A name that JSON quotes reads the same as TOML."""
    return f"{team_project.DOCS_HOME_KEY} = {json.dumps(home, ensure_ascii=False)}"


def _ruff_settings_of(target: Path) -> str | None:
    """The file in the project `target` that ruff takes its settings from, or None without one. A
    `pyproject.toml` counts with no settings for ruff in it, since they may come later."""
    return next((name for name in _RUFF_NAMES if (target / name).is_file()), None)


def _ruff_settings(extended: str | None) -> bytes:
    """What `.ai/ruff.toml` holds, `extended` the project's own settings file, if it has one."""
    lines = [
        "# ruff, the Python formatter and linter, reads .ai/.ignore too, which opens these two folders to a",
        "# search. This file keeps ruff out of them. ruff follows only the nearest settings file, so for every",
        "# other Python file in .ai/ the line `extend` brings in the project's own settings.",
    ]
    if extended is None:
        lines += [
            '# The project had none when this file was written. Take the "# " off once it has:',
            '# extend = "../pyproject.toml"',
        ]
    else:
        lines += [
            "# Change it when that file gets another name: without the file, every run of ruff stops.",
            f'extend = "../{extended}"',
        ]
    folders = ", ".join(f'"{folder}"' for folder in _SEARCHED_FOLDERS)
    return "\n".join((*lines, f"extend-exclude = [{folders}]", "")).encode()


def plan(
    manifest: Manifest,
    team_packs: Sequence[str] = (),
    ai_folder: bool = True,
    docs_home: str | None = None,
    ruff_settings: str | None = None,
) -> list[PlannedFile]:
    """Compute every project-owned file a scaffold would place: with `team_packs`, a team
    setup's, the team kit file too, which names `docs_home`; without `ai_folder`, the folder-only seed of a monorepo's
    service folder, `AGENTS.md` and `CLAUDE.md` alone, so no `.ai/` there moves the kit project
    off the repository's top folder. `ruff_settings` is the project's own settings file for ruff, which
    the one in `.ai/` names. Raises `ValueError` for a team setup when the installed kit
    cannot read its own release, which the file must hold, and for a team setup with no `.ai/`
    folder, where that file would go."""
    if team_packs and not ai_folder:
        raise ValueError(
            f"a team setup seeds {team_project.TEAM_KIT_FILE}, and this scaffold places no "
            ".ai/ folder"
        )
    root = assets_root()
    planned: list[PlannedFile] = []

    ai_root = root / "ai"
    for path in _walk_files(ai_root) if ai_folder else ():
        rel_inside = path.relative_to(ai_root).as_posix()
        if rel_inside in _NOT_PLANNED:
            continue
        kind = _kind_inside_ai(rel_inside)
        planned.append(PlannedFile(f".ai/{rel_inside}", path.read_bytes(), kind))

    for folder in _LOCAL_ONLY_FOLDERS if ai_folder else ():
        planned.append(
            PlannedFile(f".ai/{folder}/.gitignore", _SELF_IGNORING, "managed")
        )
    if ai_folder:
        settings = _ruff_settings(ruff_settings)
        planned.append(PlannedFile(SEARCH_RULES_FILE, _SEARCH_RULES, "seed"))
        planned.append(PlannedFile(RUFF_SETTINGS_FILE, settings, "seed"))

    agents = _with_attribution((root / "templates" / "AGENTS.md").read_bytes())
    planned.append(PlannedFile(AGENTS_MD, agents, "seed"))

    claude = render_claude_md(manifest).encode("utf-8")
    planned.append(PlannedFile(CLAUDE_MD, claude, "seed"))

    if team_packs:
        release = team_project.installed_release()
        if release is None:
            raise ValueError(
                f"the installed kit cannot read its own release, so "
                f"{team_project.TEAM_KIT_FILE} cannot be seeded"
            )
        kit = team_kit_text(release, team_packs, docs_home)
        planned.append(PlannedFile(team_project.TEAM_KIT_FILE, kit, "seed"))

    return planned


# Said of a file, a pipe or the like where a planned file needs a folder. It gives no advice to move
# or delete it: the file may be a link that git wrote as text, which a commit would then take away
# for everybody.
_FOLDER_NEEDED = (
    "a folder is needed here. Look at this file before you change it, because git writes a link "
    "as a small text file in some clones"
)


def _docs_home_of(target: Path, given: str, kit_file_stays: bool) -> str:
    """The docs home `given` on the command line, checked as the team kit file's is. Raises
    `ValueError` when it cannot be used, or when that file stays and names another one or cannot be
    looked at, as behind a link that loops."""
    home, refused = _checked_docs_home(target, given)
    if home is None:
        raise ValueError(refused)
    try:
        other = team_setup.other_docs_home(target, home) if kit_file_stays else ""
    except CouldNotMeasure as problem:
        where = shown(problem.path, target)
        raise ValueError(f"{where}: {problem.what}") from None
    except NotADirectoryError:
        folder = Path(team_project.TEAM_KIT_FILE).parent.as_posix()
        raise ValueError(f"{folder}: {_FOLDER_NEEDED}") from None
    if other:
        raise ValueError(other)
    return home


def _team_places(target: Path, home: str) -> list[PlannedFile]:
    """What the team project `target` still needs for its tasks and docs, `home` its docs home, and
    its contribution page. A page of the team's own is no file of the plan, so no flag writes it.
    Raises `ValueError` when a place cannot be used, so the run stops before its first write."""
    try:
        folders = team_setup.new_folders(target, home)
        pages = team_setup.contributing_pages(target)
    except CouldNotMeasure as problem:
        where = shown(problem.path, target)
        raise ValueError(f"{where}: {problem.what}") from None
    kits = [page for page in pages if team_setup.is_the_kits(target, page)]
    page = kits[:1] if pages else [team_setup.CONTRIBUTING]
    return [
        *(PlannedFile(f"{name}/{team_setup.HOLDER}", b"", "seed") for name in folders),
        *(PlannedFile(name, team_setup.contributing_text(), "seed") for name in page),
    ]


def _not_recorded(target: Path, home: str, results: Sequence[FileResult]) -> str:
    """What to do so that the team kit file names the docs home `home`; empty when it does, once the
    run has made `results`. A file with that line alone would keep the next run from writing the
    release and the packs into it, so without a file the run is to make it, once no link on the way
    keeps it from that."""
    kit_file = team_project.TEAM_KIT_FILE
    made = any(
        result.relative == kit_file and result.action in ("seeded", "overwritten")
        for result in results
    )
    if made or team_setup.names_docs_home(target):
        return ""
    line = _docs_home_line(home)
    if workspace.present(target / kit_file):
        return f"write {line} into {kit_file}"
    again = f"run this again with --team-pack, which writes {line} into {kit_file}"
    if _link_reason(target, kit_file) is not None:
        return f"first repair the link in the path of {kit_file}; then {again}"
    return again


def _refuse_what_is_in_the_way(target: Path, planned: Sequence[PlannedFile]) -> None:
    """Raises `ValueError` when a file of `planned` cannot be placed or read where it belongs, so
    the run stops before its first write: something else than a folder is on the way to it, unless
    a link there keeps the run from writing (`_link_reason`); something else than a plain file,
    links followed, is in its place; or the file there cannot be read. A path that is no plain file
    is never opened: a read of a named pipe that nobody writes to does not end."""
    for item in planned:
        path = target / item.relative
        try:
            for folder in Path(item.relative).parents:
                way = target / folder
                if (
                    way.exists()
                    and not way.is_dir()
                    and _link_reason(target, item.relative) is None
                ):
                    raise ValueError(f"{folder.as_posix()}: {_FOLDER_NEEDED}")
            if path.exists() and not path.is_file():
                raise ValueError(
                    f"{item.relative}: it is no plain file; move it or take it away"
                )
            with path.open("rb") as file:
                file.read(1)
        except OSError as error:
            # Nothing there, or a link that loops, which `_link_reason` names, is no fault here.
            if isinstance(error, PermissionError) or path.exists():
                raise ValueError(
                    f"{item.relative}: it cannot be read ({type(error).__name__}); make it "
                    "readable or move it"
                ) from None


def _same_once_lf(existing: bytes, kit: bytes) -> bool:
    """Equal once CRLF is read as LF: a checkout that converts line endings is no edit."""
    return existing.replace(b"\r\n", b"\n") == kit.replace(b"\r\n", b"\n")


def _decide_adaptable(
    existing: bytes, item: PlannedFile, *, force: bool, reseed: bool
) -> Action:
    if _same_once_lf(existing, item.content):
        return "unchanged"
    if reseed:
        return "overwritten"
    return "kept-kit-new" if force else "skipped-exists"


def _held(path: Path) -> bytes | None:
    """What the file at `path` holds, None where there is none, as behind a link that leads to nothing.
    Raises `ValueError` for anything but a plain file, which is never opened: a read of a named pipe that
    nobody writes to does not end."""
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"{path.name}: it is no plain file; move it or take it away")
    return path.read_bytes()


def _decide(
    existing: bytes | None, item: PlannedFile, *, force: bool, reseed: bool
) -> Action:
    if existing is None:
        return "seeded" if item.kind == "seed" else "written"
    if existing == item.content:
        return "unchanged"
    # The footer names the build that wrote the file, so an AGENTS.md that differs from the
    # kit's in its footer alone is unchanged, and is not rewritten, `reseed` included: it
    # keeps the stamp of the build that wrote it. Without this every later build would call a
    # never-edited file kept and offer `--reseed`.
    if item.relative == AGENTS_MD and (
        _without_attribution(existing) == _without_attribution(item.content)
    ):
        return "unchanged"
    if item.kind == "seed":
        return "overwritten" if reseed else "skipped-seed"
    if item.kind == "adaptable":
        return _decide_adaptable(existing, item, force=force, reseed=reseed)
    return "overwritten" if force else "skipped-exists"


def _written_relative(item: PlannedFile, action: Action) -> str | None:
    """The path, relative to the project, that `action` writes; None for one that writes nothing."""
    if action in ("written", "overwritten", "seeded"):
        return item.relative
    if action == "kept-kit-new":
        return kit_new_relative(item.relative)
    return None


# ERROR_CANT_RESOLVE_FILENAME: the system cannot resolve the name of the file.
_WINDOWS_LOOP = 1921


def _link_reason(target: Path, relative: str) -> LinkReason | None:
    """Why the scaffold must not write `relative` in `target`, or None when it may.

    Asked only of a path a run would write, so a link the run leaves alone changes nothing
    in its report. In this order: the path is a link itself, dangling or not, so a
    write would land wherever it points, or one that git holds as text (`link_text`), so a write
    would change where it points; a parent folder is a link that loops, or one of a
    chain too deep, so the path cannot be resolved; the path resolves outside the project,
    through a parent folder that is a link (one that stays inside is followed); a parent folder
    is a link that leads to no folder, so none can be made there; a file there has a second
    name, and neither name is the real one; `AGENTS.md` is a link to the `CLAUDE.md` to write,
    so the import in it would name itself. `workspace.guard` resolves links and junctions and
    checks containment lexically and after resolving; a path it turns away is still inside when
    the disk says so (`_inside`).
    """
    path = target / relative
    if workspace.is_link(path):
        return "symbolic link"
    if link_text.takes_no_write(path):
        return "link held as text"
    if link_text.may_be_text(path):
        return "may be a link held as text"
    try:
        os.stat(path.parent)
    except OSError as error:
        # Windows has no such errno for a loop, only a number of its own.
        if error.errno == errno.ELOOP or getattr(error, "winerror", 0) == _WINDOWS_LOOP:
            return "link loop"
    try:
        if workspace.guard(target, relative).path is None and not _inside(path, target):
            return "outside the project"
    except NotADirectoryError:  # Windows, for a folder's link that leads to a file
        return "broken link"
    folders = [target / folder for folder in Path(relative).parents]
    if any(workspace.is_link(folder) and not folder.is_dir() for folder in folders):
        return "broken link"
    try:
        if os.lstat(path).st_nlink > 1:
            return "hard link"
    except (FileNotFoundError, NotADirectoryError):
        pass
    agents = target / AGENTS_MD
    if relative == CLAUDE_MD and (
        _is_same_file(agents, path)
        # The link may lead to a CLAUDE.md that is not there yet.
        or os.path.realpath(agents) == os.path.realpath(path)
        or _leads_there_in_other_letters(agents, path)
    ):
        return "read as AGENTS.md"
    return None


def _leads_there_in_other_letters(link: Path, path: Path) -> bool:
    """Whether the link `link` leads to `path`, a file that is not there yet, under a name in other
    letter case, on a disk that takes the two for one: the folders are one, and `link` itself is
    found under its own name in other letters too."""
    end = Path(os.path.realpath(link))
    if end.name.casefold() != path.name.casefold() or not _is_same_file(
        end.parent, path.parent
    ):
        return False
    try:
        return os.path.samestat(
            os.lstat(link), os.lstat(link.with_name(link.name.swapcase()))
        )
    except OSError:
        return False


def _inside(path: Path, root: Path) -> bool:
    """Whether `path`, links resolved, lies in the folder `root`, judged by the disk and not
    by the spelling: a folder that is `root` under another name, such as other letter case
    on a disk that ignores it, is `root`."""
    root_stat = os.stat(root)
    for folder in Path(os.path.realpath(path)).parents:
        try:
            if os.path.samestat(os.stat(folder), root_stat):
                return True
        except OSError:  # a folder the run has not made yet
            continue
    return False


def _write(dest: Path, content: bytes, was: bytes | None) -> None:
    """Write one file whole or not at all, over what it held when the run read it (`write_whole`)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    write_whole(dest, content, was)


def _read_as_text(content: bytes) -> str | None:
    """The file's text, or None when its bytes are not UTF-8."""
    try:
        return content.decode(_SEED_ENCODING)
    except UnicodeDecodeError:
        return None


def diagnose_agents_md(content: bytes) -> SeedDiagnosis | None:
    """What a kept AGENTS.md lacks, or None when it holds one of the kit's sections.

    A file that is not UTF-8 gets its own answer and never "none": whether the sections
    are there is then not known, and "none" would send the reader to append what may
    already be there. A begin marker counts only for a block of kit-setup's Step 3, never
    for one of workspace mode's.
    """
    text = _read_as_text(content)
    if text is None:
        return "agents-md-not-read"
    lines = text.splitlines()
    heading = any(line.rstrip() == _PROJECT_RULES_HEADING for line in lines)
    marker = any(_KIT_BLOCK_BEGIN_RE.search(line) for line in lines)
    if heading or marker or _PROJECT_STUB in text:
        return None
    return "agents-md-no-kit-sections"


def _closes_fence(line: str, fence: str) -> bool:
    """Whether `line` closes the fenced code block that the run `fence` opened."""
    match = _FENCE_RE.match(line)
    if match is None:
        return False
    run = match.group("run")
    return run[0] == fence[0] and len(run) >= len(fence)


# Stands in for the `<` of an opener that nothing on its line can close.
_NOT_AN_OPENER = "\x00!--"


def _closable_openers_only(line: str) -> str:
    """`line` with each `<!--` that no `-->` after it can close made into text.

    A closed comment needs a `-->` that starts at least four characters after its opener, so
    an opener from three characters before the line's last `-->` on can only be text on a
    line that opens no comment; tried as a closed comment, each one rescanned the line to its
    end. Only the `<` changes, so no closer is cut, as in `<!-->`, and every position stays
    where it was: the caller masks the original line at the positions found here."""
    cut = max(line.rfind(_COMMENT_CLOSE) - 3, 0)
    return line[:cut] + line[cut:].replace("<!--", _NOT_AN_OPENER)


def _mask_inline(line: str, *, may_open_comment: bool) -> tuple[str, bool]:
    """`line` with its code spans and HTML comments masked, and whether a comment stays open.

    Whichever of the two begins first wins, so a comment opener inside a code span is text
    and a code span inside a comment is part of the comment. A comment with no `-->` on its
    line stays open when `may_open_comment` says a later line closes it; an opener that
    nothing closes is text and hides nothing. A line with no `-->` is read without the closed
    comment, which cannot match there, so its cost stays linear; on a line that opens no
    comment, an opener past the line's last `-->` is read as the text it is, for the same reason.
    """
    closes = _COMMENT_CLOSE in line
    searched = line
    if may_open_comment:
        pattern = _HIDDEN_OR_OPENING_RE if closes else _SPAN_OR_OPENING_RE
    elif closes:
        pattern = _HIDDEN_ON_ITS_LINE_RE
        searched = _closable_openers_only(line)
    else:
        pattern = _SPAN_ONLY_RE
    pieces: list[str] = []
    end = 0
    opens_comment = False
    for match in pattern.finditer(searched):
        pieces.append(line[end : match.start()])
        pieces.append(_MASKED * len(match.group()))
        end = match.end()
        opens_comment = match.groupdict().get("opening") is not None
    pieces.append(line[end:])
    return "".join(pieces), opens_comment


def _visible_lines(text: str) -> list[str]:
    """The lines of `text` with what Claude Code reads no import from masked.

    One pass keeps apart what state a line starts in: inside a fenced block, where every
    line up to the closing fence is hidden and a comment marker is text; inside a comment,
    where every line up to the one that holds `-->` is hidden and a fence line is text; or
    neither, where a fence line opens a block and the code spans and comments of the line
    are masked. A fence that never closes hides every line after it.
    """
    lines = text.splitlines()
    last_closer = max(
        (number for number, line in enumerate(lines) if _COMMENT_CLOSE in line),
        default=-1,
    )
    visible: list[str] = []
    fence = ""
    in_comment = False
    for number, line in enumerate(lines):
        if fence:
            if _closes_fence(line, fence):
                fence = ""
            visible.append(_MASKED * len(line))
            continue
        masked_head = ""
        rest = line
        if in_comment:
            close = line.find(_COMMENT_CLOSE)
            if close < 0:
                visible.append(_MASKED * len(line))
                continue
            masked_head = _MASKED * (close + len(_COMMENT_CLOSE))
            rest = line[close + len(_COMMENT_CLOSE) :]
        else:
            opening = _FENCE_RE.match(line)
            if opening is not None:
                fence = opening.group("run")
                visible.append(_MASKED * len(line))
                continue
        masked, in_comment = _mask_inline(rest, may_open_comment=number < last_closer)
        visible.append(masked_head + masked)
    return visible


def diagnose_claude_md(content: bytes) -> SeedDiagnosis | None:
    """What a kept CLAUDE.md lacks, or None when it imports AGENTS.md.

    Without the import, Claude Code at its default setting reads the CLAUDE.md and not
    AGENTS.md. The import is a token (`_AGENTS_IMPORT_RE`) outside fenced code blocks, HTML
    comments and code spans. A file that is not UTF-8 gets its own answer, as for AGENTS.md.
    """
    text = _read_as_text(content)
    if text is None:
        return "claude-md-not-read"
    if any(_AGENTS_IMPORT_RE.search(line) for line in _visible_lines(text)):
        return None
    return "claude-md-no-agents-import"


def _is_same_file(first: Path, second: Path) -> bool:
    """Whether both paths name one file, by symlink or hard link. False when that cannot be told."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _diagnose(target: Path, item: PlannedFile, action: Action) -> SeedDiagnosis | None:
    """Read a kept AGENTS.md or CLAUDE.md to say what it lacks. Reads only, also on a dry run.

    A seed the run writes has nothing to say, nor has one equal to the kit's bytes, the kit's
    own file, unless it is a link held as text. Nor has a CLAUDE.md that is the same file as
    AGENTS.md: Claude Code reads that content once, and it holds no import to lack. A file that
    git keeps as a link and holds as text (`link_text`) gets the way out in place of what it
    lacks, since no line may be
    added to it, and also when it lacks nothing: the next commit makes what it holds the place the
    link leads to. That holds for the text of a link to AGENTS.md too: Claude Code reads the text
    there and not AGENTS.md.
    """
    kept = action in ("skipped-seed", "unchanged")
    if not kept or item.relative not in (AGENTS_MD, CLAUDE_MD):
        return None
    if item.relative == CLAUDE_MD and _is_same_file(
        target / CLAUDE_MD, target / AGENTS_MD
    ):
        return None
    path = target / item.relative
    if link_text.takes_no_write(path):
        return "link-held-as-text"
    if link_text.may_be_text(path):
        return "may-be-a-link-held-as-text"
    if action == "unchanged":
        return None
    diagnose = diagnose_agents_md if item.relative == AGENTS_MD else diagnose_claude_md
    return diagnose(path.read_bytes())


def _diff_lines(content: bytes) -> list[str] | None:
    """The lines a diff compares, or None when the bytes are not UTF-8.

    A byte-order mark is dropped, CRLF is read as LF and one last newline is dropped, so a
    checkout that converts line endings, or an editor that adds or drops the last newline,
    changes no line. The text is split at LF only: any other line break stays in its line,
    where `_shown` makes it visible.
    """
    text = _read_as_text(content)
    if text is None:
        return None
    return text.replace("\r\n", "\n").removesuffix("\n").split("\n")


def _shown(line: str) -> str:
    """A diff line as it is printed: each character that does not print, the tab apart, as
    its escape (`\\x1b`, `\\xa0`), so a file cannot move the terminal's cursor, and text that
    looks equal but is not still shows the difference. As `usage_check._shown` prints a path."""
    return "".join(
        char
        if char == "\t" or char.isprintable()
        else char.encode("unicode_escape").decode("ascii")
        for char in line
    )


def overwrite_diff(relative: str, replaced: Replaced) -> list[str]:
    """The lines that show what an overwrite of `relative` replaces, never cut.

    A unified diff of the text before and after, under the headers `--- <relative> (before)`
    and `+++ <relative> (after)`. When either side is not UTF-8, one line with both sizes;
    when the lines are equal, one line that says so and names what else can differ. Each
    line is `_shown`, so it may hold any printable character: the caller prints it as UTF-8.
    """
    before, after = _diff_lines(replaced.before), _diff_lines(replaced.after)
    if before is None or after is None:
        return [
            f"{relative}: not UTF-8 text, so no diff ({len(replaced.before)} bytes "
            f"before, {len(replaced.after)} bytes after)"
        ]
    diff = list(
        difflib.unified_diff(
            before, after, f"{relative} (before)", f"{relative} (after)", lineterm=""
        )
    )
    if not diff:
        return [
            f"{relative}: the same text line for line; only its line endings, a "
            "byte-order mark or its last newline differ"
        ]
    return [_shown(line) for line in diff]


@link_text.one_run()
def scaffold(
    target: Path,
    manifest: Manifest,
    *,
    force: bool = False,
    reseed: bool = False,
    dry_run: bool = False,
    team_packs: Sequence[str] = (),
    ai_folder: bool = True,
    docs_home: str | None = None,
    first: Report | None = None,
    report: Report | None = None,
) -> Report:
    """Place the project-owned files into `target`. Returns a per-file report. With
    `team_packs`, a team setup's, the team kit file is placed too; without `ai_folder`, only
    `AGENTS.md` and `CLAUDE.md` (`plan`); with `docs_home`, the places of a team project too
    (`_team_places`), and the report says so when no team kit file names it (`_not_recorded`).

    A file whose write `_link_reason` refuses becomes `skipped-link`, on a dry run too, and
    nothing is written to it. What an `overwritten` file held is kept for `--diff`, on a dry run too; a
    linked file has none. Raises `ValueError`, with nothing written, for what `plan`,
    `_team_places` and `_refuse_what_is_in_the_way` turn away.

    A write goes only over what the run read there: a file that somebody saved, made or deleted since
    stays as it is, and `ChangedMeanwhile` ends the run at it, the files before it written. With `first`,
    the report of a dry run of the same call, so does a file that changed since that run read it, and each
    is looked at before the first write, so that such a change ends the run with nothing written. What
    was done stands in `report`, the caller's own where one is given, when an error ends the run too.
    """
    report = Report() if report is None else report
    home: str | None = None
    if docs_home is not None:
        linked = _link_reason(target, team_project.TEAM_KIT_FILE) is not None
        home = _docs_home_of(target, docs_home, linked or not (team_packs and reseed))
    planned = plan(manifest, team_packs, ai_folder, home, _ruff_settings_of(target))
    if home is not None:
        planned += _team_places(target, home)
    _refuse_what_is_in_the_way(target, planned)
    if first is not None:
        for relative, was in first.held.items():
            stop_if_changed(target / relative, was)
    for item in planned:
        was = _held(target / item.relative)
        action = _decide(was, item, force=force, reseed=reseed)
        diagnosis = _diagnose(target, item, action)
        relative = item.relative
        link_reason: LinkReason | None = None
        written = _written_relative(item, action)
        if written is not None:
            link_reason = _link_reason(target, written)
            if link_reason is not None:
                action, relative = "skipped-link", written
        replaced: Replaced | None = None
        if action == "overwritten" and was is not None:
            replaced = Replaced(was, item.content)
        other_text = False
        if action == "kept-kit-new":
            was = _held(target / kit_new_relative(item.relative))
            other_text = was is not None and not _same_once_lf(was, item.content)
        if written is not None and link_reason is None:
            if first is not None and (written, was) not in first.held.items():
                raise ChangedMeanwhile(target / written)
            report.held[written] = was
            if not dry_run:
                _write(target / written, item.content, was)
        report.results.append(
            FileResult(
                relative,
                action,
                item.kind,
                diagnosis,
                link_reason,
                replaced,
                other_text,
            )
        )
    if home is not None:
        report.not_recorded = _not_recorded(target, home, report.results)
    return report
