"""The token figures of a usage-ledger record, and the Tokens part `usage table` prints from them.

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
  `loadVersions` holds no version and leaves nothing out. `models_left_out` says whether the
  figures by thread and model were left out.
- A skill kept by name (the registry could not be read when the record was written) goes under
  the id the registry gives its name, a retired one included, as the use counts do; a name the
  registry does not map stays under that name, apart from the ids. An id met both by id and by
  name holds the spans of both, those kept by id first.

The value holds counts and the keys capture wrote (threads, model keys, skill ids and names, kind
names, plugin names and versions), as written and in the record's order: no session id, path or
text. The objects that hold the figures (`skills`, `skillsByName`, `workflows` and their entries)
are read as the use counts read them: one that is not an object holds nothing.

The Tokens part (`render_part`) reads the figures of the rows of the table's window, each row
once: the newest row of each session, and that session's other rows for the Tasks block, so a
record outside the window costs no read. A session has token figures when its newest row has
them, and every block is over those sessions, each counted once, but Tasks: there each of their
rows counts under its own slug with its own record's figures, and `unattributed` holds only the
sessions with no task slug in the window. The figures not read that its denominators count are
the ones the part would have read: each figure left out of a newest row, and of each other row
the Tasks block counts, its figures by thread and model, since no block reads that row's spans,
kinds or load versions. The part prints its denominators, then four blocks in
orders no figure moves (by thread and model; skill spans, with a row per plugin version beneath a
skill when the window's sessions loaded two versions of its plugin; Workflow kinds; tasks), then
the fixed lines that say what the numbers mean. Every number is an integer: a count, a sum of one
quantity, or one of the two named sums of capture's buckets, which never overlap (fresh input and
output); no cell adds two models, and nothing prints a price, a session id, a path or text.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from lemmi_ai_kit.manifest import Registry
from lemmi_ai_kit.usage_ledger import UNATTRIBUTED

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
    `models_left_out`: whether the figures by thread and model were among them.
    """

    models: tuple[ModelFigures, ...] = ()
    skills: tuple[SkillSpans, ...] = ()
    unmapped: tuple[SkillSpans, ...] = ()
    kinds: tuple[KindFigures, ...] = ()
    load_versions: tuple[PluginVersions, ...] = ()
    not_read: int = 0
    models_left_out: bool = False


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
        models_left_out=models is None,
    )


# --- the Tokens part ----------------------------------------------------------------------------

HEADING = "### Tokens"
# The line every part of the table prints when no day of the window was measured.
_NO_LEDGER_DATA = "not measured: no ledger data for any day of the window"
_NO_TOKEN_FIGURES = "not measured: no session record in the window holds token figures"
# Under this many spans, each of a row's three medians reads "n of 5, too few for a median", as
# the table's lesson rate does under 5 tasks.
MEDIAN_MIN_SPANS = 5
# The version key capture writes for a version that fits no key: it names no version, so it is
# never a row and never counts toward the two versions that split a skill.
_NO_VERSION = "_other"
WHOLE_WINDOW = "whole window"
MIXED = "mixed"
VERSION_NOT_RECORDED = "version not recorded"
# Each printed once under the blocks; the version line only when a version row prints.
FIXED_LINES: tuple[str, ...] = (
    "Cache read counts context sent again on every turn, so it is shown apart and never added "
    "to the other columns.",
    "Models are kept apart only in the by-thread-and-model block: a Workflow kind's, a task's "
    "and a span's figures hold every model their responses used.",
    "A skill span's figures are the turns between its load and the next operator turn, which "
    "include the work it started.",
    "Kinds are a heuristic over run names, and a kind's figures also hold the runs that only a "
    "resume names, which its run count leaves out, so a kind can show figures beside 0 runs, "
    "and `unnamed` holds runs with no name, resumes with no name of a run the session did not "
    "count, and run folders no Workflow result names.",
    "Calls that never reach a transcript (titles, compaction) are not counted, nor are "
    "responses whose usage could not be read, which Coverage's records-not-counted line names "
    "as `unreadableUsage`.",
    "A session under two tasks counts under both, and once in every other block.",
)
VERSION_LINE = (
    "A version row names a build of the whole plugin, which moves with any change to the pack "
    "and with each rebuild, not with the skill, and the sessions of two versions ran different "
    "tasks, so a difference between their medians is not shown to come from the skill's own "
    "text; these are the builds its sessions loaded, not Coverage's kit versions that counted."
)
# The headers. Every column is one quantity or one of the two named sums of capture's buckets:
# fresh input (`input` and the three cache-write buckets) and output (thinking and other output).
_MODEL_HEADER: tuple[str, ...] = (
    "thread",
    "model",
    "responses",
    "output",
    "of which thinking",
    "fresh input",
    "of which 1-hour cache write",
    "cache read",
)
_SPAN_COLUMNS: tuple[str, ...] = (
    "spans",
    "median output per span",
    "median fresh input per span",
    "median cache read per span",
)
_KIND_HEADER: tuple[str, ...] = ("kind", "runs", "output", "fresh input", "cache read")
_TASK_HEADER: tuple[str, ...] = (
    "task",
    "sessions",
    "output",
    "fresh input",
    "cache read",
)


@dataclass(frozen=True)
class TokenRow:
    """One row of the table's window as the Tokens part reads it: the session and the slug whose
    newest measured record it is, that record's `counts`, and its Workflow runs by kind as the
    use counts read them."""

    session: str
    slug: str
    counts: Mapping[str, object]
    runs: Mapping[str, int]


@dataclass(frozen=True)
class TokenWindow:
    """What the Tokens part reads of one table. `newest`: each session's newest row of the
    window. `rows`: every row of the window, the newest ones among them. `with_task`: the
    sessions with a row under a task slug. `not_measured`: how many sessions of the window have
    no measured record. `no_data`: no day of the window was measured. `unreadable`: the label of
    each folder whose ledger could not be read."""

    newest: tuple[TokenRow, ...]
    rows: tuple[TokenRow, ...]
    with_task: frozenset[str]
    not_measured: int
    no_data: bool
    unreadable: tuple[str, ...]


class _Read:
    """The token figures of the rows the part prints, each row read once. `with_figures`: per
    session whose newest row has figures, that row and its figures; `without`: how many newest
    rows have none. `by_task`: the rows the Tasks block counts, each with its own record's
    figures: each row of those sessions whose own record has figures, the newest ones included,
    but the `unattributed` row of a session with a task slug in the window. `not_read`: how many
    figures the part would have read were left out for their shape: each one of a newest row,
    and of each other row in `by_task` its figures by thread and model, the only figures the
    Tasks block reads there."""

    def __init__(self, window: TokenWindow, registry: Registry) -> None:
        read: dict[tuple[str, str], TokenFigures | None] = {}
        self.with_figures: dict[str, tuple[TokenRow, TokenFigures]] = {}
        self.without = 0
        for row in window.newest:
            figures = read_token_figures(row.counts, registry)
            read[(row.session, row.slug)] = figures
            if figures is None:
                self.without += 1
            else:
                self.with_figures[row.session] = (row, figures)
        self.not_read = sum(
            figures.not_read for _, figures in self.with_figures.values()
        )
        self.by_task: list[tuple[TokenRow, TokenFigures]] = []
        for row in window.rows:
            if row.session not in self.with_figures or (
                row.slug == UNATTRIBUTED and row.session in window.with_task
            ):
                continue
            pair = (row.session, row.slug)
            if pair not in read:
                older = read_token_figures(row.counts, registry)
                read[pair] = older
                # No block reads the spans, kinds or load versions of a row that is not its
                # session's newest, so of its figures left out only those by thread and
                # model count.
                if older is not None and older.models_left_out:
                    self.not_read += 1
            figures = read[pair]
            if figures is not None:
                self.by_task.append((row, figures))


def _quantities(figures: Figures) -> tuple[int, ...]:
    return (
        figures.responses,
        figures.input,
        figures.cache_write_5m,
        figures.cache_write_1h,
        figures.cache_write_other,
        figures.cache_read,
        figures.output_thinking,
        figures.output_other,
    )


def _plus(one: Figures, other: Figures) -> Figures:
    """Two sets of figures added quantity by quantity, never one quantity into another."""
    return Figures(
        *(a + b for a, b in zip(_quantities(one), _quantities(other), strict=True))
    )


def _summed(figures: Iterable[Figures]) -> Figures:
    total = _ZERO
    for one in figures:
        total = _plus(total, one)
    return total


def _output(figures: Figures) -> int:
    """Output: thinking and other output."""
    return figures.output_thinking + figures.output_other


def _fresh_input(figures: Figures) -> int:
    """Fresh input: input and the three cache-write buckets, the tokens read that were not in
    cache."""
    return (
        figures.input
        + figures.cache_write_5m
        + figures.cache_write_1h
        + figures.cache_write_other
    )


def _sum_cells(figures: Figures) -> list[str]:
    return [str(_output(figures)), str(_fresh_input(figures)), str(figures.cache_read)]


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """A Markdown table as the table's other parts print one, or `None.` with no row."""
    if not rows:
        return ["None."]
    return [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
        *(
            "| " + " | ".join(cell.replace("|", "/") for cell in row) + " |"
            for row in rows
        ),
    ]


def _model_rows(read: _Read) -> list[list[str]]:
    """One row per thread and model key, each session once: threads in their fixed order, then
    model keys in code-point order, each key whole."""
    summed: dict[tuple[str, str], Figures] = {}
    for _, figures in read.with_figures.values():
        for held in figures.models:
            key = (held.thread, held.model)
            summed[key] = _plus(summed.get(key, _ZERO), held.figures)
    rows: list[list[str]] = []
    for thread, model in sorted(
        summed, key=lambda key: (THREADS.index(key[0]), key[1])
    ):
        figures = summed[(thread, model)]
        rows.append(
            [
                thread,
                model,
                str(figures.responses),
                str(_output(figures)),
                str(figures.output_thinking),
                str(_fresh_input(figures)),
                str(figures.cache_write_1h),
                str(figures.cache_read),
            ]
        )
    return rows


def _named(figures: TokenFigures, plugin: str) -> tuple[frozenset[str], bool]:
    """The versions other than `_other` that a session's loads of `plugin` named with a load, and
    whether they named `_other`."""
    for held in figures.load_versions:
        if held.plugin == plugin:
            named = frozenset(
                version
                for version, loads in held.versions
                if loads and version != _NO_VERSION
            )
            other = any(
                version == _NO_VERSION and loads for version, loads in held.versions
            )
            return named, other
    return frozenset(), False


def _split_plugins(read: _Read) -> set[str]:
    """The plugins the window holds two or more versions of: versions other than `_other` that the
    newest rows of the sessions with token figures name, each with a load."""
    versions: dict[str, set[str]] = {}
    for _, figures in read.with_figures.values():
        for held in figures.load_versions:
            versions.setdefault(held.plugin, set()).update(
                _named(figures, held.plugin)[0]
            )
    return {plugin for plugin, named in versions.items() if len(named) >= 2}


# A version row's place and label: (0, a version), (1, `mixed`), (2, `version not recorded`).
_Class = tuple[int, str]


def _class_of(figures: TokenFigures, plugin: str) -> _Class:
    """The version row a session's spans of `plugin`'s skills go to: the one version its loads
    named; `mixed` for two or more, or one and `_other`; `version not recorded` for none (no
    entry, `_other` alone, an entry left out, `loadVersions` absent or left out)."""
    named, other = _named(figures, plugin)
    if len(named) == 1 and not other:
        return (0, next(iter(named)))
    return (1, MIXED) if named else (2, VERSION_NOT_RECORDED)


def _skill_keys(ids: Iterable[str], registry: Registry) -> list[str]:
    """Skill ids in a fixed order: live skills in the registry's order, then retired ids in its
    order, then ids it holds neither way in code-point order."""
    places: dict[str, int] = {}
    known = [skill.id for skill in registry.skills]
    known.extend(retired.id for retired in registry.retired)
    for place, skill in enumerate(known):
        places.setdefault(skill, place)
    held = set(ids)
    return [
        *sorted((skill for skill in held if skill in places), key=places.__getitem__),
        *sorted(skill for skill in held if skill not in places),
    ]


def _median_cells(spans: Sequence[Figures]) -> list[str]:
    """The medians of output, fresh input and cache read per span, the lower of the two middle
    values for an even count; under 5 spans each reads how few there are."""
    if len(spans) < MEDIAN_MIN_SPANS:
        few = f"{len(spans)} of {MEDIAN_MIN_SPANS}, too few for a median"
        return [few, few, few]
    return [
        str(statistics.median_low([_output(span) for span in spans])),
        str(statistics.median_low([_fresh_input(span) for span in spans])),
        str(statistics.median_low([span.cache_read for span in spans])),
    ]


def _span_rows(read: _Read, registry: Registry) -> tuple[list[list[str]], bool]:
    """Each skill with a span: ids in their fixed order, then unmapped names in code-point order.
    Its whole-window row first; beneath a skill whose plugin the window holds two versions of, one
    row per version class that holds a span (versions in code-point order, then `mixed`, then
    `version not recorded`). A retired id, an id in no registry row and an unmapped name have no
    plugin and are never split. Also whether a version row prints."""
    by_id: dict[str, list[tuple[TokenFigures, Figures]]] = {}
    for _, figures in read.with_figures.values():
        for held in figures.skills:
            by_id.setdefault(held.skill, []).extend(
                (figures, span) for span in held.spans
            )
    plugins = {skill.id: skill.plugin_name for skill in registry.skills}
    split = _split_plugins(read)
    shown: list[tuple[str, list[Figures], list[tuple[_Class, list[Figures]]]]] = []
    for skill in _skill_keys(by_id, registry):
        plugin = plugins.get(skill)
        classes: dict[_Class, list[Figures]] = {}
        if plugin is not None and plugin in split:
            for figures, span in by_id[skill]:
                classes.setdefault(_class_of(figures, plugin), []).append(span)
        ordered = sorted(classes.items(), key=lambda item: item[0])
        shown.append((skill, [span for _, span in by_id[skill]], ordered))
    by_name: dict[str, list[Figures]] = {}
    for _, figures in read.with_figures.values():
        for held in figures.unmapped:
            by_name.setdefault(held.skill, []).extend(held.spans)
    shown.extend((name, by_name[name], []) for name in sorted(by_name))
    versioned = any(beneath for _, _, beneath in shown)
    rows: list[list[str]] = []
    for skill, spans, beneath in shown:
        whole = [WHOLE_WINDOW] if versioned else []
        rows.append([skill, *whole, str(len(spans)), *_median_cells(spans)])
        rows.extend(
            ["", label, str(len(held)), *_median_cells(held)]
            for (_, label), held in beneath
        )
    return rows, versioned


def _kind_rows(read: _Read) -> list[list[str]]:
    """Each kind with runs or a figure that is not 0, in code-point order: its runs (the use
    counts' totals of the same newest rows) and its figures, each session once."""
    runs: dict[str, int] = {}
    summed: dict[str, Figures] = {}
    for row, figures in read.with_figures.values():
        for kind, number in row.runs.items():
            runs[kind] = runs.get(kind, 0) + number
        for held in figures.kinds:
            summed[held.kind] = _plus(summed.get(held.kind, _ZERO), held.figures)
    kinds = sorted(
        kind
        for kind in {*runs, *summed}
        if runs.get(kind, 0) or summed.get(kind, _ZERO) != _ZERO
    )
    return [
        [kind, str(runs.get(kind, 0)), *_sum_cells(summed.get(kind, _ZERO))]
        for kind in kinds
    ]


def _task_rows(read: _Read) -> list[list[str]]:
    """Each slug with token figures in code-point order, `unattributed` among them: its sessions
    and their figures summed over every thread and model, each row under its own slug with its
    own record's figures. `unattributed` holds only the sessions with no task slug in the window
    (`by_task` holds no other session's `unattributed` row)."""
    sessions: dict[str, int] = {}
    summed: dict[str, Figures] = {}
    for row, figures in read.by_task:
        sessions[row.slug] = sessions.get(row.slug, 0) + 1
        total = _summed(held.figures for held in figures.models)
        summed[row.slug] = _plus(summed.get(row.slug, _ZERO), total)
    return [
        [slug, str(sessions[slug]), *_sum_cells(summed[slug])]
        for slug in sorted(sessions)
    ]


def _unreadable(window: TokenWindow) -> str:
    """The folders whose ledger could not be read, by the label Coverage names them with."""
    folders = ", ".join(f"folder {label}" for label in window.unreadable)
    return f"ledgers that could not be read: {folders}"


def _denominators(window: TokenWindow, read: _Read) -> str:
    line = (
        f"- sessions with token figures: {len(read.with_figures)}; measured without them: "
        f"{read.without}; not measured: {window.not_measured}; token figures not read: "
        f"{read.not_read}"
    )
    return f"{line}; {_unreadable(window)}" if window.unreadable else line


def render_part(window: TokenWindow, registry: Registry) -> list[str]:
    """The Tokens part: its denominators, the four blocks over the sessions with token figures,
    then the fixed lines; not measured with its reason, never 0, when no session has figures or
    no day of the window was measured."""
    lines = [HEADING, ""]
    if window.no_data:
        unreadable = [f"- {_unreadable(window)}"] if window.unreadable else []
        return [*lines, _NO_LEDGER_DATA, *unreadable]
    read = _Read(window, registry)
    if not read.with_figures:
        return [*lines, _NO_TOKEN_FIGURES, _denominators(window, read)]
    spans, versioned = _span_rows(read, registry)
    span_header = ("skill", *(["version"] if versioned else []), *_SPAN_COLUMNS)
    blocks = (
        ("By thread and model", _table(_MODEL_HEADER, _model_rows(read))),
        ("Skill spans", _table(span_header, spans)),
        ("Workflow kinds", _table(_KIND_HEADER, _kind_rows(read))),
        ("Tasks", _table(_TASK_HEADER, _task_rows(read))),
    )
    lines.append(_denominators(window, read))
    for title, table in blocks:
        lines.extend(["", f"**{title}**", "", *table])
    fixed = (*FIXED_LINES, VERSION_LINE) if versioned else FIXED_LINES
    return [*lines, "", *(f"- {line}" for line in fixed)]
