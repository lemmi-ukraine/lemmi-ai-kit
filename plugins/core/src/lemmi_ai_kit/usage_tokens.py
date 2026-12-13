"""The token figures of one usage-ledger record, read for `usage table`.

Token capture (the session extractor, whose figures `usage append` copies into each `session`
record's `counts`) keeps a session's counted API responses by thread and model key (`tokens`), the
figures of each skill span beside the entry's `spans` (`spanTokens`), each Workflow kind's figures
(its `tokens`) and the plugin version each skill load named (`loadVersions`).
`read_token_figures` reads them into one small frozen value, or None, by these rules:

- A record has token figures when its `counts` holds the key `tokens`, whatever that key holds.
  One with no such key was written before capture: it has none, which is never figures of 0.
- In a record with figures, what capture leaves out because it is 0 reads 0: a quantity, a skill
  entry's `spanTokens` (then each of its spans holds 0 in every quantity, and is still a span) and
  a kind's `tokens`. A name that is not one of the eight quantities adds to nothing.
- A figure that the ledger's gate lets through but that is not the shape capture writes is left
  out whole, and counted once in `not_read`: the figures by thread and model, one skill entry's
  span figures, one kind's figures, one plugin's load versions, or a `loadVersions` that is not an
  object (then no plugin has a version). Every other figure of the record is used. An absent
  `loadVersions` holds no version and leaves nothing out.
- A skill kept by name (the registry could not be read when the record was written) goes under
  the id the registry gives its name, a retired one included, as the use counts do; a name the
  registry does not map stays under that name, apart from the ids. An id met both by id and by
  name holds the spans of both, those kept by id first.

The value holds counts and the keys capture wrote (threads, model keys, skill ids and names, kind
names, plugin names and versions), as written and in the record's order: no session id, path or
text. The objects that hold the figures (`skills`, `skillsByName`, `workflows` and their entries)
are read as the use counts read them: one that is not an object holds nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast

from lemmi_ai_kit.manifest import Registry

# The quantities of one set of figures, in the order capture writes them: the responses counted
# and the seven token buckets, which never overlap.
QUANTITIES: tuple[str, ...] = (
    "responses",
    "input",
    "cacheWrite5m",
    "cacheWrite1h",
    "cacheWriteOther",
    "cacheRead",
    "outputThinking",
    "outputOther",
)
# The threads capture files figures under: the only keys `counts.tokens` holds.
THREADS: tuple[str, ...] = ("main", "agent", "workflow")

_TOKENS = "tokens"
_SPANS = "spans"
_SPAN_TOKENS = "spanTokens"
_LOAD_VERSIONS = "loadVersions"
_SKILLS = "skills"
_SKILLS_BY_NAME = "skillsByName"
_WORKFLOWS = "workflows"
_SPAN_LENGTH = 3  # [calls, seconds, errors]
# Each quantity's place among the fields of `Figures`.
_PLACES: dict[str, int] = {quantity: place for place, quantity in enumerate(QUANTITIES)}


@dataclass(frozen=True)
class Figures:
    """One set of figures: each quantity capture writes, by name, 0 when the record leaves it
    out. The fields are in the order of `QUANTITIES`."""

    responses: int = 0
    input: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    cache_write_other: int = 0
    cache_read: int = 0
    output_thinking: int = 0
    output_other: int = 0


# One set of 0 in every quantity, shared: a frozen value.
_ZERO = Figures()


@dataclass(frozen=True)
class ModelFigures:
    """The figures of one thread and model key, the key whole as capture wrote it (its pricing
    flags after a `:`, or `_other`)."""

    thread: str
    model: str
    figures: Figures


@dataclass(frozen=True)
class SkillSpans:
    """One skill's spans in a record, in the order of its `spans`, each with its own figures."""

    skill: str
    spans: tuple[Figures, ...]


@dataclass(frozen=True)
class KindFigures:
    """One Workflow kind's figures."""

    kind: str
    figures: Figures


@dataclass(frozen=True)
class PluginVersions:
    """The versions one plugin's skill loads named, each with its loads, as written (a version
    `_other` included)."""

    plugin: str
    versions: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class TokenFigures:
    """The token figures of one record.

    `models`: by thread and model key; empty when the record holds none, or when they were left
    out. `skills`: by id (the key of `skills`, or the id the registry gives a name), and
    `unmapped`: by a name the registry does not map, each only when it has a span. `kinds`: each
    kind whose figures were read. `load_versions`: each plugin whose entry was read; a plugin not
    here has no version recorded. `not_read`: how many figures were left out for their shape.
    """

    models: tuple[ModelFigures, ...] = ()
    skills: tuple[SkillSpans, ...] = ()
    unmapped: tuple[SkillSpans, ...] = ()
    kinds: tuple[KindFigures, ...] = ()
    load_versions: tuple[PluginVersions, ...] = ()
    not_read: int = 0


# --- small readers: each gives None for a shape capture does not write --------------------------


def _object(value: object) -> dict[str, object] | None:
    return cast(dict[str, object], value) if isinstance(value, dict) else None


def _entries(value: object) -> dict[str, object]:
    """An object of entries, or an empty one for anything else, as the use counts read it."""
    return _object(value) or {}


def _count(value: object) -> int | None:
    """`value` when it is a count, an int of 0 or more (a bool is not one), else None."""
    return value if type(value) is int and value >= 0 else None


def _numbers(value: object) -> list[int] | None:
    """The quantities of an object of quantities, by their place in `QUANTITIES` (0 for one it
    leaves out), or None when `value` is not an object or one of its quantities is not a count.
    A name that is not a quantity adds to nothing."""
    quantities = _object(value)
    if quantities is None:
        return None
    numbers = [0] * len(QUANTITIES)
    for name, number in quantities.items():
        place = _PLACES.get(name)
        if place is None:
            continue
        if type(number) is not int or number < 0:
            return None
        numbers[place] = number
    return numbers


def _figures(value: object) -> Figures | None:
    """A set of figures from an object of quantities, or None (`_numbers`)."""
    numbers = _numbers(value)
    return None if numbers is None else Figures(*numbers)


def _models(value: object) -> tuple[ModelFigures, ...] | None:
    """The figures by thread and model key: an object whose keys are threads, each holding an
    object of model keys, each holding an object of quantities; None for any other shape."""
    threads = _object(value)
    if threads is None:
        return None
    found: list[ModelFigures] = []
    for thread, held in threads.items():
        models = _object(held)
        if thread not in THREADS or models is None:
            return None
        for model, quantities in models.items():
            figures = _figures(quantities)
            if figures is None:
                return None
            found.append(ModelFigures(thread, model, figures))
    return tuple(found)


def _span_count(value: object) -> int:
    """How many spans an entry's `spans` holds: the length of a list whose every item is a span,
    a list of three as the use counts read one (the ledger's gate lets a span hold only counts);
    0 for anything else (absent, a count, an object, a list of counts or of ids), from which the
    use counts read no span either."""
    if not isinstance(value, list):
        return 0
    items = cast(list[object], value)
    spans = all(
        isinstance(item, list) and len(cast(list[object], item)) == _SPAN_LENGTH
        for item in items
    )
    return len(items) if spans else 0


def _counts_list(value: object, length: int) -> list[int] | None:
    """`value` when it is a list of exactly `length` counts, else None."""
    if not isinstance(value, list):
        return None
    items = cast(list[object], value)
    if len(items) != length or not all(
        type(item) is int and item >= 0 for item in items
    ):
        return None
    return cast(list[int], items)


def _span_figures(entry: Mapping[str, object]) -> tuple[Figures, ...] | None:
    """One set of figures per span of a skill's entry, or None when its `spanTokens` is not the
    shape capture writes: an object of quantities, each a list of counts exactly as long as the
    entry's spans. With no `spanTokens`, each span holds 0 in every quantity."""
    spans = _span_count(entry.get(_SPANS))
    if _SPAN_TOKENS not in entry:
        return (_ZERO,) * spans
    by_quantity = _object(entry[_SPAN_TOKENS])
    if by_quantity is None:
        return None
    rows = [[0] * len(QUANTITIES) for _ in range(spans)]
    for name, value in by_quantity.items():
        place = _PLACES.get(name)
        if place is None:
            continue
        numbers = _counts_list(value, spans)
        if numbers is None:
            return None
        for row, number in zip(rows, numbers, strict=True):
            row[place] = number
    return tuple(Figures(*row) for row in rows)


class _Spans:
    """A record's skill spans by id and by unmapped name, in the order met, and how many entries'
    span figures were left out."""

    def __init__(self) -> None:
        self.by_id: dict[str, list[Figures]] = {}
        self.by_name: dict[str, list[Figures]] = {}
        self.left_out = 0

    def put(self, into: dict[str, list[Figures]], key: str, entry: object) -> None:
        spans = _span_figures(_entries(entry))
        if spans is None:
            self.left_out += 1
        elif spans:
            into.setdefault(key, []).extend(spans)


def _skill_spans(counts: Mapping[str, object], registry: Registry) -> _Spans:
    """The spans of `skills` by id, then of `skillsByName` under the id the registry gives the
    name (a retired one included), else under the name."""
    spans = _Spans()
    for skill, entry in _entries(counts.get(_SKILLS)).items():
        spans.put(spans.by_id, skill, entry)
    for name, entry in _entries(counts.get(_SKILLS_BY_NAME)).items():
        hit = registry.lookup(name, "skill")
        if hit is not None:
            spans.put(spans.by_id, hit.id, entry)
        else:
            spans.put(spans.by_name, name, entry)
    return spans


def _kinds(counts: Mapping[str, object]) -> tuple[tuple[KindFigures, ...], int]:
    """Each kind's figures, 0 for a kind with no `tokens`, and how many kinds' figures were left
    out (a `tokens` that is not an object of counts). An entry that is not an object holds
    nothing, as the use counts read it: it is no kind, not a kind of 0."""
    kinds: list[KindFigures] = []
    left_out = 0
    for kind, held in _entries(counts.get(_WORKFLOWS)).items():
        entry = _object(held)
        if entry is None:
            continue
        figures = _figures(entry[_TOKENS]) if _TOKENS in entry else _ZERO
        if figures is None:
            left_out += 1
        else:
            kinds.append(KindFigures(kind, figures))
    return tuple(kinds), left_out


def _versions(value: object) -> tuple[tuple[str, int], ...] | None:
    """One plugin's entry: an object of counts (loads) by version, else None."""
    by_version = _object(value)
    if by_version is None:
        return None
    found: list[tuple[str, int]] = []
    for version, held in by_version.items():
        loads = _count(held)
        if loads is None:
            return None
        found.append((version, loads))
    return tuple(found)


def _load_versions(
    counts: Mapping[str, object],
) -> tuple[tuple[PluginVersions, ...], int]:
    """Each plugin's load versions, and how many were left out: one per plugin whose entry is not
    an object of counts by version, or one for a `loadVersions` that is not an object. An absent
    `loadVersions` holds none and leaves nothing out."""
    if _LOAD_VERSIONS not in counts:
        return (), 0
    plugins = _object(counts[_LOAD_VERSIONS])
    if plugins is None:
        return (), 1
    found: list[PluginVersions] = []
    left_out = 0
    for plugin, entry in plugins.items():
        versions = _versions(entry)
        if versions is None:
            left_out += 1
        else:
            found.append(PluginVersions(plugin, versions))
    return tuple(found), left_out


def read_token_figures(
    counts: Mapping[str, object], registry: Registry
) -> TokenFigures | None:
    """The token figures of one record's `counts`, or None when it holds no `tokens` key: a
    record written before capture has no figures, which is never figures of 0."""
    if _TOKENS not in counts:
        return None
    models = _models(counts[_TOKENS])
    spans = _skill_spans(counts, registry)
    kinds, kinds_left_out = _kinds(counts)
    versions, versions_left_out = _load_versions(counts)
    models_left_out = 1 if models is None else 0
    return TokenFigures(
        models=() if models is None else models,
        skills=tuple(SkillSpans(key, tuple(held)) for key, held in spans.by_id.items()),
        unmapped=tuple(
            SkillSpans(key, tuple(held)) for key, held in spans.by_name.items()
        ),
        kinds=kinds,
        load_versions=versions,
        not_read=models_left_out + spans.left_out + kinds_left_out + versions_left_out,
    )
