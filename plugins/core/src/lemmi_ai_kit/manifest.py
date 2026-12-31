"""Typed access to the bundled asset manifest (assets/manifest.toml)."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from functools import cached_property
from importlib import resources
from pathlib import Path
from typing import Literal, cast

Invocation = Literal["user", "auto", "internal"]
Pack = Literal[
    "core",
    "planning",
    "qa",
    "operations",
    "team",
    "learning",
    "skill-authoring",
    "research",
    "orchestration",
    "python",
    "prior-art",
]
# What a registry id names: a skill, or a subcommand of the support CLI.
Kind = Literal["skill", "command"]

PROFILES: tuple[str, ...] = (
    "core",
    "planning",
    "qa",
    "operations",
    "team",
    "learning",
    "skill-authoring",
    "research",
    "orchestration",
    "python",
    "prior-art",
)

# Profiles describe the native plugin families. Selection is performed by the host
# plugin manager; this module only identifies the owner of each packaged skill.
DEFAULT_PROFILES: tuple[str, ...] = (
    "core",
    "planning",
    "qa",
    "operations",
    "team",
    "learning",
    "skill-authoring",
    "research",
    "orchestration",
)

_INVOCATIONS: tuple[Invocation, ...] = ("user", "auto", "internal")
PACKS: tuple[Pack, ...] = (
    "core",
    "planning",
    "qa",
    "operations",
    "team",
    "learning",
    "skill-authoring",
    "research",
    "orchestration",
    "python",
    "prior-art",
)
# The packs that come with Core: `optionalDependencies` in Core's Claude Code manifest, which a
# test holds equal to this. An installed Core has none of them beside it, so
# `available_packs` does not name them there; only the skill index lists their skills all the same.
PACKS_WITH_CORE: tuple[Pack, ...] = ("learning", "planning", "qa", "operations", "team")
PACK_PLUGIN_NAMES: dict[Pack, str] = {
    "core": "lemmi-ai-kit-core",
    "planning": "lemmi-ai-kit-planning",
    "qa": "lemmi-ai-kit-qa",
    "operations": "lemmi-ai-kit-operations",
    "team": "lemmi-ai-kit-team",
    "learning": "lemmi-ai-kit-learning",
    "skill-authoring": "lemmi-ai-kit-skill-authoring",
    "research": "lemmi-ai-kit-research",
    "orchestration": "lemmi-ai-kit-orchestration",
    "python": "lemmi-ai-kit-python",
    "prior-art": "lemmi-ai-kit-prior-art",
}
# `<plugin-name>:` of every pack in PACKS, installed or not: the prefixes `Registry.lookup`
# strips from a query.
_PLUGIN_PREFIXES: tuple[str, ...] = tuple(
    f"{PACK_PLUGIN_NAMES[pack]}:" for pack in PACKS
)

KINDS: tuple[Kind, ...] = ("skill", "command")
# The letter after `LAK-` in a registry id: S for a skill, C for a support-CLI subcommand.
_KIND_LETTERS: dict[Kind, str] = {"skill": "S", "command": "C"}
_ID_PATTERN = re.compile(r"LAK-([SC])([0-9]{3})")
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class ManifestError(ValueError):
    """Raised when the bundled manifest is malformed or inconsistent."""


@dataclass(frozen=True)
class SkillEntry:
    """One skill shipped by the kit."""

    name: str
    id: str
    aliases: tuple[str, ...]
    profile: str
    invocation: Invocation
    summary: str
    pack: Pack

    @property
    def plugin_name(self) -> str:
        """Codex/Claude plugin name that exposes this skill."""
        return PACK_PLUGIN_NAMES[self.pack]


@dataclass(frozen=True)
class CommandEntry:
    """One subcommand of the support CLI."""

    name: str
    id: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class RetiredEntry:
    """A skill or subcommand that no longer exists; its id is never reused."""

    id: str
    name: str
    kind: Kind
    retired: str  # ISO date, YYYY-MM-DD
    replaced_by: str | None  # a live id, when something took its place


@dataclass(frozen=True)
class RegistryHit:
    """What `Registry.lookup` found: the entity's id and its own (current or retired) name."""

    id: str
    name: str
    retired: bool


@dataclass(frozen=True)
class _LiveRow:
    """A skill or command seen as one live registry row (the shape the checks share)."""

    kind: Kind
    name: str
    id: str
    aliases: tuple[str, ...]

    @property
    def label(self) -> str:
        return _label(self.kind, self.name, self.id)


@dataclass(frozen=True)
class Registry:
    """Every row of manifest.toml, whatever packs are installed: live skills, live
    subcommands and retired rows."""

    skills: tuple[SkillEntry, ...]
    commands: tuple[CommandEntry, ...]
    retired: tuple[RetiredEntry, ...]

    def lookup(self, name: str, kind: Kind) -> RegistryHit | None:
        """Map any name of a skill or subcommand to its id, or None when none matches.

        Exact and case-sensitive. One leading `<plugin-name>:` is stripped first, for the
        plugin name of every pack in PACKS whether or not that pack is installed. A live
        name wins over a live alias, which wins over a retired name.
        """
        return self._index.get((kind, _strip_plugin_prefix(name)))

    @cached_property
    def _index(self) -> dict[tuple[Kind, str], RegistryHit]:
        index: dict[tuple[Kind, str], RegistryHit] = {}
        live = _live_rows(self.skills, self.commands)
        # A later write wins, so write the weakest match first.
        for entry in self.retired:
            index[(entry.kind, entry.name)] = RegistryHit(
                id=entry.id, name=entry.name, retired=True
            )
        for row in live:
            for alias in row.aliases:
                index[(row.kind, alias)] = RegistryHit(
                    id=row.id, name=row.name, retired=False
                )
        for row in live:
            index[(row.kind, row.name)] = RegistryHit(
                id=row.id, name=row.name, retired=False
            )
        return index


@dataclass(frozen=True)
class Manifest:
    """The skills shipped by the installed packs, and the whole registry."""

    skills: tuple[SkillEntry, ...]
    registry: Registry

    def for_profiles(self, profiles: tuple[str, ...]) -> tuple[SkillEntry, ...]:
        return tuple(s for s in self.skills if s.profile in profiles)


def assets_root() -> Path:
    """Filesystem path of the bundled assets directory."""
    root = resources.files("lemmi_ai_kit") / "assets"
    return Path(str(root))


def repository_root() -> Path:
    """Checkout/plugin root when running from this repo layout."""
    root = assets_root()
    candidates = (root, *root.parents)
    for candidate in candidates:
        if (candidate / "pyproject.toml").is_file() and (
            candidate / "plugins"
        ).is_dir():
            return candidate
    for candidate in candidates:
        if (
            candidate.joinpath(".codex-plugin", "plugin.json").is_file()
            or candidate.joinpath(".claude-plugin", "plugin.json").is_file()
        ):
            return candidate
    return root


def plugin_root(pack: Pack) -> Path:
    """Root directory for one plugin pack in a checkout or inside one plugin payload."""
    root = repository_root()
    checkout_pack = root / "plugins" / pack
    if checkout_pack.is_dir():
        return checkout_pack
    if pack == "core" and (root / "skills").is_dir():
        return root
    return checkout_pack


def available_packs() -> tuple[Pack, ...]:
    """Packs whose skill roots are present in this filesystem view."""
    return tuple(pack for pack in PACKS if skills_root(pack).is_dir())


def pack_for_profile(profile: str) -> Pack:
    """Map manifest profiles to the plugin pack that ships them."""
    if profile not in PACKS:
        raise ManifestError(f"unknown profile: {profile!r}")
    return profile


def skills_root(pack: Pack) -> Path:
    """Directory containing one pack's skill directories."""
    return plugin_root(pack) / "skills"


def skill_dir(entry: SkillEntry) -> Path:
    """Directory for one shipped skill."""
    return skills_root(entry.pack) / entry.name


def shipped_skill_dirs() -> dict[str, Path]:
    """All skill directories physically shipped by every pack."""
    shipped: dict[str, Path] = {}
    for pack in PACKS:
        root = skills_root(pack)
        if not root.is_dir():
            continue
        for path in sorted(p for p in root.iterdir() if p.is_dir()):
            if path.name in shipped:
                raise ManifestError(
                    f"skill directory shipped by multiple packs: {path.name}"
                )
            shipped[path.name] = path
    return shipped


def normalize_profiles(raw: list[str], *, include_all: bool = False) -> tuple[str, ...]:
    """Expand comma-separated profile args, validate names, apply defaults."""
    if include_all:
        return PROFILES
    names = [p.strip() for chunk in raw for p in chunk.split(",") if p.strip()]
    if not names:
        return DEFAULT_PROFILES
    unknown = sorted(set(names) - set(PROFILES))
    if unknown:
        known = ", ".join(PROFILES)
        raise ManifestError(
            f"unknown profile(s): {', '.join(unknown)} (known: {known})"
        )
    # preserve manifest ordering, drop duplicates
    return tuple(p for p in PROFILES if p in names)


def _strip_plugin_prefix(name: str) -> str:
    """Drop one leading `<plugin-name>:` of any pack in PACKS, installed or not."""
    for prefix in _PLUGIN_PREFIXES:
        if name.startswith(prefix):
            return name[len(prefix) :]
    return name


def _label(kind: str, name: str, row_id: str) -> str:
    """How an offence names a row: its kind, its name and, when it has one, its id."""
    return f"{kind} {name!r} ({row_id})" if row_id else f"{kind} {name!r}"


def _retired_label(entry: RetiredEntry) -> str:
    return _label(f"retired {entry.kind}", entry.name, entry.id)


def _live_rows(
    skills: Sequence[SkillEntry], commands: Sequence[CommandEntry]
) -> tuple[_LiveRow, ...]:
    return (
        *(_LiveRow("skill", s.name, s.id, s.aliases) for s in skills),
        *(_LiveRow("command", c.name, c.id, c.aliases) for c in commands),
    )


def _raise_problems(header: str, problems: Sequence[str]) -> None:
    """Raise one ManifestError that lists every problem on its own line."""
    if problems:
        lines = "\n".join(f"  - {problem}" for problem in problems)
        raise ManifestError(f"{header} ({len(problems)}):\n{lines}")


def _read_id(
    raw: Mapping[str, object], kind: Kind, label: str, problems: list[str]
) -> str:
    """The row's id; a missing or malformed one is recorded in `problems`."""
    if "id" not in raw:
        problems.append(f"{label}: has no id")
        return ""
    value = raw["id"]
    if not isinstance(value, str):
        problems.append(f"{label}: id {value!r} is not a string")
        return ""
    match = _ID_PATTERN.fullmatch(value)
    letter = _KIND_LETTERS[kind]
    if match is None:
        problems.append(
            f"{label}: id {value!r} is not LAK-{letter} followed by 3 digits"
            f" (for example LAK-{letter}007)"
        )
    elif match.group(1) != letter:
        problems.append(
            f"{label}: id {value!r} has kind letter {match.group(1)}, but a {kind} id uses {letter}"
        )
    return value


def _unreachable_name_problem(name: str) -> str | None:
    """Why `Registry.lookup` could never match `name`, or None when it can: it has leading or
    trailing whitespace, or it starts with the plugin prefix of a pack in PACKS (lookup strips
    that prefix from the query before it looks)."""
    if name != name.strip():
        return "has leading or trailing whitespace"
    prefix = next((p for p in _PLUGIN_PREFIXES if name.startswith(p)), None)
    if prefix is not None:
        return (
            f"starts with the plugin prefix {prefix!r}, which lookup strips from the "
            "query, so it could never match"
        )
    return None


def _read_aliases(
    raw: Mapping[str, object], label: str, problems: list[str]
) -> tuple[str, ...]:
    """The row's aliases; a missing or malformed list is recorded in `problems`.

    An alias that `Registry.lookup` could never match is recorded too, and left out: one
    with leading or trailing whitespace, and one that starts with the plugin prefix of
    any pack in PACKS (lookup strips that prefix from the query before it looks).
    """
    if "aliases" not in raw:
        problems.append(f"{label}: has no aliases list")
        return ()
    value = raw["aliases"]
    if not isinstance(value, list):
        problems.append(f"{label}: aliases is not a list")
        return ()
    items = cast(list[object], value)
    if not all(isinstance(item, str) and item for item in items):
        problems.append(f"{label}: aliases must hold non-empty strings only")
        return ()
    kept: list[str] = []
    for alias in cast(list[str], items):
        problem = _unreachable_name_problem(alias)
        if problem is None:
            kept.append(alias)
        else:
            problems.append(f"{label}: alias {alias!r} {problem}")
    return tuple(kept)


def _read_retired_date(
    raw: Mapping[str, object], label: str, problems: list[str]
) -> str:
    """The date a row was retired, as ISO text; TOML's own date type is accepted too."""
    value = raw.get("retired")
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and _DATE_PATTERN.fullmatch(value):
        try:
            date.fromisoformat(value)
        except ValueError:
            pass
        else:
            return value
    problems.append(f"{label}: retired must be an ISO date YYYY-MM-DD, got {value!r}")
    return value if isinstance(value, str) else ""


def _read_replaced_by(
    raw: Mapping[str, object], label: str, problems: list[str]
) -> str | None:
    value = raw.get("replaced_by")
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        problems.append(f"{label}: replaced_by must be the id of a live row")
        return None
    return value


def _parse_skill(raw: Mapping[str, object], problems: list[str]) -> SkillEntry:
    name = raw.get("name")
    profile = raw.get("profile")
    invocation = raw.get("invocation")
    summary = raw.get("summary")
    if not isinstance(name, str) or not name:
        raise ManifestError(f"skill entry without a valid name: {raw!r}")
    if profile not in PROFILES:
        raise ManifestError(f"skill {name}: unknown profile {profile!r}")
    if invocation not in _INVOCATIONS:
        raise ManifestError(f"skill {name}: unknown invocation {invocation!r}")
    if not isinstance(summary, str) or not summary:
        raise ManifestError(f"skill {name}: missing summary")
    label = _label("skill", name, "")
    return SkillEntry(
        name=name,
        id=_read_id(raw, "skill", label, problems),
        aliases=_read_aliases(raw, label, problems),
        profile=cast(str, profile),
        invocation=invocation,
        summary=summary,
        pack=pack_for_profile(cast(str, profile)),
    )


def _parse_command(raw: Mapping[str, object], problems: list[str]) -> CommandEntry:
    name = raw.get("name")
    if not isinstance(name, str) or not name:
        raise ManifestError(f"command entry without a valid name: {raw!r}")
    label = _label("command", name, "")
    return CommandEntry(
        name=name,
        id=_read_id(raw, "command", label, problems),
        aliases=_read_aliases(raw, label, problems),
    )


def _parse_retired(
    raw: Mapping[str, object], problems: list[str]
) -> RetiredEntry | None:
    name = raw.get("name")
    if not isinstance(name, str) or not name:
        raise ManifestError(f"retired entry without a valid name: {raw!r}")
    kind = raw.get("kind")
    if kind not in KINDS:
        problems.append(
            f"retired entry {name!r}: kind {kind!r} is not 'skill' or 'command'"
        )
        return None
    label = _label(f"retired {kind}", name, "")
    name_problem = _unreachable_name_problem(name)
    if name_problem is not None:
        problems.append(f"{label}: name {name!r} {name_problem}")
    return RetiredEntry(
        id=_read_id(raw, kind, label, problems),
        name=name,
        kind=kind,
        retired=_read_retired_date(raw, label, problems),
        replaced_by=_read_replaced_by(raw, label, problems),
    )


def _table_rows(data: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    """The rows of one `[[key]]` table; an absent key is zero rows, and a value that is
    not a list of tables is an error."""
    value = data.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise ManifestError(f"manifest.toml: {key} must be an array of tables")
    items = cast(list[object], value)
    if not all(isinstance(item, Mapping) for item in items):
        raise ManifestError(f"manifest.toml: {key} must be an array of tables")
    return cast(list[Mapping[str, object]], items)


def _same_name_offences(
    commands: Sequence[CommandEntry], retired: Sequence[RetiredEntry]
) -> list[str]:
    """Offences for one name on two live commands, or on two retired rows of one kind.

    `Registry.lookup` takes a name, and its kind, to one id: a second row with the same
    name and kind would be silently shadowed. Skills are not checked here:
    `registry_from_data` rejects a repeated skill name before it collects any offence.
    """
    problems: list[str] = []
    live: dict[str, list[str]] = {}
    for command in commands:
        live.setdefault(command.name, []).append(
            _label("command", command.name, command.id)
        )
    problems.extend(
        f"live command name {name!r} is on {' and '.join(labels)}"
        for name, labels in live.items()
        if len(labels) > 1
    )
    gone: dict[tuple[Kind, str], list[str]] = {}
    for entry in retired:
        gone.setdefault((entry.kind, entry.name), []).append(_retired_label(entry))
    problems.extend(
        f"retired {kind} name {name!r} is on {' and '.join(labels)}"
        for (kind, name), labels in gone.items()
        if len(labels) > 1
    )
    return problems


def _collisions(
    skills: Sequence[SkillEntry],
    commands: Sequence[CommandEntry],
    retired: Sequence[RetiredEntry],
) -> list[str]:
    """Id and alias collisions over every row, each naming the rows involved."""
    problems: list[str] = []
    live = _live_rows(skills, commands)

    holders: dict[str, list[str]] = {}
    for row in live:
        holders.setdefault(row.id, []).append(row.label)
    for entry in retired:
        holders.setdefault(entry.id, []).append(_retired_label(entry))
    for row_id, labels in holders.items():
        if row_id and len(labels) > 1:
            problems.append(f"id {row_id} is on {' and '.join(labels)}")

    by_name: dict[str, list[_LiveRow]] = {}
    for row in live:
        by_name.setdefault(row.name, []).append(row)
    for row in live:
        for alias in row.aliases:
            problems.extend(
                f"{row.label} lists alias {alias!r}, which is the name of {other.label}"
                for other in by_name.get(alias, [])
                if other is not row
            )

    claims: dict[tuple[Kind, str], list[_LiveRow]] = {}
    for row in live:
        for alias in set(row.aliases):
            claims.setdefault((row.kind, alias), []).append(row)
    for (kind, alias), claimants in claims.items():
        if len(claimants) > 1:
            names = " and ".join(row.label for row in claimants)
            problems.append(f"alias {alias!r} is claimed by two {kind}s: {names}")

    problems.extend(_same_name_offences(commands, retired))
    return problems


def _refuse_repeated_skill_names(skills: Sequence[SkillEntry]) -> None:
    """Raise, naming the rows, when two skill rows share a name. The text starts with the words
    the loader has always used for it."""
    rows_by_name: dict[str, list[SkillEntry]] = {}
    for skill in skills:
        rows_by_name.setdefault(skill.name, []).append(skill)
    repeated = [
        " and ".join(_label("skill", row.name, row.id) for row in rows)
        for rows in rows_by_name.values()
        if len(rows) > 1
    ]
    if repeated:
        raise ManifestError(
            f"duplicate skill names in manifest.toml: {'; '.join(repeated)}"
        )


def registry_from_data(data: Mapping[str, object]) -> Registry:
    """Parse and validate a manifest dict (no file access): every skill, command and retired row.

    Row shapes that cannot be read at all keep their own error, raised at once: a row
    that is not a table, or a skill, command or retired row without a valid name. A
    repeated skill name is the next one raised, on its own, naming its rows, before any
    collected offence is reported (offences met while reading the rows are not reported
    with it). Every offence against the id, alias and name rules is then collected, and
    one ManifestError lists them all, each naming its row by kind and name (and id). The
    rules: every live row has an `aliases` list whose items are non-empty, have no
    leading or trailing whitespace and do not start with a plugin prefix, and an id
    `LAK-S` or `LAK-C` plus 3 digits whose letter fits its kind; no id is on two rows,
    live or retired; no name is both a live name and an alias of another entity; no
    alias is claimed by two entities of one kind; no command name is on two live rows;
    a retired row has a valid date and kind, a kind letter that agrees with its id, and a
    `replaced_by` that is a live id, and no two retired rows of one kind share a name.
    """
    raw_skills = data.get("skills")
    if not isinstance(raw_skills, list) or not raw_skills:
        raise ManifestError("manifest.toml must contain a non-empty [[skills]] list")

    problems: list[str] = []
    skills = tuple(_parse_skill(raw, problems) for raw in _table_rows(data, "skills"))
    commands = tuple(
        _parse_command(raw, problems) for raw in _table_rows(data, "commands")
    )
    parsed = (_parse_retired(raw, problems) for raw in _table_rows(data, "retired"))
    retired = tuple(entry for entry in parsed if entry is not None)

    _refuse_repeated_skill_names(skills)

    problems.extend(_collisions(skills, commands, retired))
    live_ids = {row.id for row in _live_rows(skills, commands)}
    problems.extend(
        f"{_retired_label(entry)}: replaced_by {entry.replaced_by!r} is not a live id"
        for entry in retired
        if entry.replaced_by is not None and entry.replaced_by not in live_ids
    )
    _raise_problems("manifest.toml registry is invalid", problems)
    return Registry(skills=skills, commands=commands, retired=retired)


def check_skill_folders(listed: set[str], folders: set[str]) -> None:
    """Fail unless every skill folder has a live row and every row has a folder."""
    if folders != listed:
        missing = ", ".join(sorted(folders - listed)) or "-"
        stale = ", ".join(sorted(listed - folders)) or "-"
        raise ManifestError(
            f"manifest.toml out of sync with plugin skill dirs: unlisted dirs [{missing}], stale entries [{stale}]"
        )


def check_commands_against_cli(
    commands: Sequence[CommandEntry], subcommands: Collection[str]
) -> None:
    """Fail unless every CLI subcommand has exactly one live row and every row a subcommand.

    The caller reads the subcommands from the CLI parser: this module cannot import
    `cli`, which imports it.
    """
    rows_by_name: dict[str, list[CommandEntry]] = {}
    for row in commands:
        rows_by_name.setdefault(row.name, []).append(row)
    problems = [
        f"subcommand {name!r} has no live row in [[commands]]"
        for name in sorted(set(subcommands) - set(rows_by_name))
    ]
    for name, rows in rows_by_name.items():
        labels = " and ".join(_label("command", row.name, row.id) for row in rows)
        if name not in subcommands:
            problems.append(f"{labels} has no subcommand in the CLI")
        elif len(rows) > 1:
            problems.append(f"subcommand {name!r} has more than one live row: {labels}")
    _raise_problems("manifest.toml commands out of sync with the CLI", problems)


def manifest_from_data(
    data: Mapping[str, object],
    present_packs: Collection[Pack],
    shipped_folders: Collection[str],
) -> Manifest:
    """Validate a manifest dict against the installed packs and the shipped skill folders.

    No file access: `load_manifest` reads the file and the filesystem and passes in the
    packs whose skill roots are present and the names of the skill folders shipped. The
    whole registry is built (every row, whatever packs are installed) and the installed
    packs' skills are kept as `Manifest.skills`.
    """
    registry = registry_from_data(data)

    if not present_packs:
        raise ManifestError("no plugin skill roots found")

    # A repeated skill name is already refused over every row by registry_from_data.
    entries = tuple(s for s in registry.skills if s.pack in present_packs)
    names = [e.name for e in entries]

    check_skill_folders(set(names), set(shipped_folders))

    return Manifest(skills=entries, registry=registry)


def load_manifest() -> Manifest:
    """Load and validate assets/manifest.toml against the shipped skill dirs.

    Reads the file and the filesystem, then `manifest_from_data` does the checking. The
    subcommand half of the registry check is `check_commands_against_cli`: it needs the
    CLI parser, which this module cannot import.
    """
    root = assets_root()
    manifest_path = root / "manifest.toml"
    with manifest_path.open("rb") as fh:
        data = tomllib.load(fh)

    return manifest_from_data(data, set(available_packs()), set(shipped_skill_dirs()))
