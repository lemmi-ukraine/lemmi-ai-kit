"""Reading the token figures of one usage-ledger record, and the Tokens part `usage table` prints
from them (`lemmi_ai_kit.usage_tokens`).

WHAT KEEPS IT HONEST. Every record is built by the ledger's own `session_record`, so the ledger's
gate judges each one: a record it refuses raises there and could never reach the reader. Skills
are the shipped registry's (`load_manifest().registry`, never patched), named by name; the one
case about a retired name passes the reader a registry of the shipped rows plus one retired row.
The part's cases write real ledgers into temporary folders, read each folder as the table does,
build the table's own model (`build_model`) and call the part as the table calls it
(`part_tokens`). Each expected figure is counted by hand from the records the case builds and
written out whole, never taken from the reader or the part. Session ids, model keys, kind names,
slugs and versions are synthetic.
"""

from __future__ import annotations

import datetime
import itertools
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from test_usage_ledger import _extractor  # pyright: ignore[reportPrivateUsage]

from lemmi_ai_kit.manifest import Registry, RetiredEntry, load_manifest
from lemmi_ai_kit.usage_ledger import (
    UNATTRIBUTED,
    LedgerRecord,
    RecordError,
    ledger_path,
    read_ledger,
    record_problem,
    session_record,
)
from lemmi_ai_kit.usage_report import (
    Folder,
    Model,
    _folder,  # pyright: ignore[reportPrivateUsage]
    build_model,
    part_entities,
    part_tokens,
)
from lemmi_ai_kit.usage_tokens import (
    FIXED_LINES,
    QUANTITIES,
    THREADS,
    VERSION_LINE,
    Figures,
    KindFigures,
    ModelFigures,
    PluginVersions,
    SkillSpans,
    TokenFigures,
    read_token_figures,
)

_DAY = "2027-01-08"
_AT = "2027-01-08T12:00:00Z"
_EARLIER = "2027-01-08T11:00:00Z"
_SESSION = "zztokens-0001"
_CORE = "lemmi-ai-kit-core"
_ORCHESTRATION = "lemmi-ai-kit-orchestration"


# --- builders -----------------------------------------------------------------------------------


def _id(name: str) -> str:
    """The shipped registry's id of a kit skill."""
    hit = load_manifest().registry.lookup(name, "skill")
    assert hit is not None, name
    return hit.id


def _record(
    counts: Mapping[str, object],
    *,
    session: str = _SESSION,
    at: str = _AT,
    slug: str = "token-task",
    measured: bool = True,
    not_counted: Mapping[str, object] | None = None,
) -> LedgerRecord:
    """A `session` record holding `counts`, measured unless said, built and judged by the
    ledger's gate."""
    return session_record(
        session=session,
        slug=slug,
        event="close",
        date=_DAY,
        at=at,
        measured=measured,
        kit="0.0.0-test",
        cc=["9.9.1"],
        counts=counts,
        not_counted={} if not_counted is None else not_counted,
    )


def _entry(
    spans: Sequence[tuple[int, int, int]],
    span_tokens: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """A skill's entry as capture writes it: one load and one span per item of `spans`, and its
    span figures when given."""
    entry: dict[str, object] = {
        "loads": {"operator": len(spans)},
        "spans": [list(span) for span in spans],
    }
    if span_tokens is not None:
        entry["spanTokens"] = dict(span_tokens)
    return entry


def _read(
    record: LedgerRecord, registry: Registry | None = None
) -> TokenFigures | None:
    """The reader on the record's `counts`, with the shipped registry unless one is given."""
    counts = record["counts"]
    assert isinstance(counts, dict)
    return read_token_figures(
        cast(dict[str, object], counts),
        load_manifest().registry if registry is None else registry,
    )


# --- figures as written, and none ---------------------------------------------------------------


def test_a_record_with_token_figures_gives_every_figure_as_written() -> None:
    """Figures by thread and model (a model key holding a `:` and one `_other`), a skill's two
    spans with their span figures, a Workflow kind's figures and two plugins' load versions (one
    version `_other`) all read as written. Every quantity of the first model holds a number of
    its own, so a quantity read into another's place shows."""
    plan_critic = _id("plan-critic")
    record = _record(
        {
            "tokens": {
                "main": {
                    "m-a": {
                        "responses": 4,
                        "input": 11,
                        "cacheWrite5m": 12,
                        "cacheWrite1h": 13,
                        "cacheWriteOther": 14,
                        "cacheRead": 15,
                        "outputThinking": 16,
                        "outputOther": 17,
                    },
                    "m-b:fast": {"responses": 1, "cacheRead": 300},
                },
                "agent": {"m-a": {"responses": 2, "input": 21, "outputOther": 27}},
                "workflow": {"_other": {"responses": 1, "outputThinking": 36}},
            },
            "skills": {
                plan_critic: _entry(
                    [(3, 40, 0), (1, 5, 1)],
                    {
                        "responses": [2, 1],
                        "input": [41, 42],
                        "cacheWrite1h": [0, 43],
                        "cacheRead": [44, 45],
                        "outputOther": [46, 47],
                    },
                )
            },
            "workflows": {
                "review": {
                    "main": 1,
                    "tokens": {
                        "responses": 3,
                        "input": 51,
                        "cacheWriteOther": 54,
                        "cacheRead": 55,
                        "outputThinking": 56,
                        "outputOther": 57,
                    },
                }
            },
            "loadVersions": {
                _CORE: {"0.2.0": 2},
                _ORCHESTRATION: {"0.1.0": 1, "_other": 1},
            },
        }
    )

    assert _read(record) == TokenFigures(
        models=(
            ModelFigures(
                "main",
                "m-a",
                Figures(
                    responses=4,
                    input=11,
                    cache_write_5m=12,
                    cache_write_1h=13,
                    cache_write_other=14,
                    cache_read=15,
                    output_thinking=16,
                    output_other=17,
                ),
            ),
            ModelFigures("main", "m-b:fast", Figures(responses=1, cache_read=300)),
            ModelFigures(
                "agent", "m-a", Figures(responses=2, input=21, output_other=27)
            ),
            ModelFigures(
                "workflow", "_other", Figures(responses=1, output_thinking=36)
            ),
        ),
        skills=(
            SkillSpans(
                plan_critic,
                (
                    Figures(responses=2, input=41, cache_read=44, output_other=46),
                    Figures(
                        responses=1,
                        input=42,
                        cache_write_1h=43,
                        cache_read=45,
                        output_other=47,
                    ),
                ),
            ),
        ),
        kinds=(
            KindFigures(
                "review",
                Figures(
                    responses=3,
                    input=51,
                    cache_write_other=54,
                    cache_read=55,
                    output_thinking=56,
                    output_other=57,
                ),
            ),
        ),
        load_versions=(
            PluginVersions(_CORE, (("0.2.0", 2),)),
            PluginVersions(_ORCHESTRATION, (("0.1.0", 1), ("_other", 1))),
        ),
        not_read=0,
    )


def test_a_record_with_no_tokens_key_has_no_figures_and_an_empty_one_has_zero() -> None:
    """A measured record whose `counts` holds no `tokens` reads "no figures" (None): one written
    before capture, and a hand-edited one holding span figures, a kind's figures and load versions
    but no `tokens`. A record whose `tokens` is `{}` reads a value that holds no figure, which is
    not None."""
    plan_critic = _id("plan-critic")
    before_capture = _record({"skills": {plan_critic: _entry([(1, 2, 0)])}})
    no_tokens_key = _record(
        {
            "skills": {plan_critic: _entry([(1, 2, 0)], {"input": [5]})},
            "workflows": {"review": {"main": 1, "tokens": {"input": 3}}},
            "loadVersions": {_CORE: {"0.2.0": 1}},
        }
    )
    empty = _record({"tokens": {}})

    assert _read(before_capture) is None
    assert _read(no_tokens_key) is None
    zero = _read(empty)
    assert zero is not None
    assert zero == TokenFigures(
        models=(), skills=(), unmapped=(), kinds=(), load_versions=(), not_read=0
    )


def test_what_capture_leaves_out_for_being_0_reads_0_and_counts_nothing() -> None:
    """In a record with `tokens`: a skill with two spans and no `spanTokens` has two spans of 0 in
    every quantity; a skill whose `spanTokens` holds only `outputOther` has 0 in every other
    quantity of each span; a kind with a run and no `tokens` holds 0 in every quantity; `main`'s
    model `m-a` holding only `input` holds 0 in every other quantity. Nothing is counted as not
    read."""
    post_task_review, plan_critic = _id("post-task-review"), _id("plan-critic")
    record = _record(
        {
            "tokens": {"main": {"m-a": {"input": 9}}},
            "skills": {
                post_task_review: _entry([(1, 4, 0), (2, 6, 0)]),
                plan_critic: _entry([(1, 1, 0), (1, 2, 0)], {"outputOther": [5, 8]}),
            },
            "workflows": {"review": {"main": 1}},
        }
    )

    assert _read(record) == TokenFigures(
        models=(ModelFigures("main", "m-a", Figures(input=9)),),
        skills=(
            SkillSpans(post_task_review, (Figures(), Figures())),
            SkillSpans(plan_critic, (Figures(output_other=5), Figures(output_other=8))),
        ),
        kinds=(KindFigures("review", Figures()),),
        not_read=0,
    )


# --- figures of a shape capture never writes ----------------------------------------------------


def _unexpected_shapes() -> dict[str, LedgerRecord]:
    """Three records the gate lets through, each holding figures capture never writes."""
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    return {
        "a span list one longer than its spans, a kind's tokens a list": _record(
            {
                "tokens": {
                    "main": {"m-a": {"responses": 2, "input": 7, "outputOther": 3}}
                },
                "skills": {
                    plan_critic: _entry([(1, 2, 0), (1, 3, 0)], {"input": [1, 2, 3]}),
                    task_learnings: _entry([(2, 9, 0)], {"cacheRead": [40]}),
                },
                "workflows": {
                    "review": {"main": 1, "tokens": [4, 5]},
                    "research": {"agent": 1, "tokens": {"outputOther": 6}},
                },
            }
        ),
        "tokens a count": _record(
            {
                "tokens": 5,
                "skills": {
                    plan_critic: _entry(
                        [(2, 9, 0)], {"responses": [1], "cacheRead": [40]}
                    )
                },
            }
        ),
        "a plugin's load versions a list": _record(
            {
                "tokens": {"main": {"m-a": {"responses": 1, "input": 2}}},
                "loadVersions": {_CORE: [1, 2], _ORCHESTRATION: {"0.1.0": 1}},
            }
        ),
    }


def test_every_record_of_an_unexpected_shape_passes_the_ledgers_gate() -> None:
    """Guard: each of the three records passes `record_problem`, so the ledger reader would hand
    it to the table. Fired at a known positive: the same record holding a figure the gate refuses
    (a fraction) is refused there, and `session_record` raises on it."""
    records = _unexpected_shapes()
    assert len(records) == 3
    for name, record in records.items():
        assert record_problem(record) is None, name
    refused = {**records["tokens a count"], "counts": {"tokens": 0.5}}
    assert record_problem(refused) is not None
    with pytest.raises(RecordError):
        _record({"tokens": 0.5})


def test_a_figure_of_an_unexpected_shape_is_left_out_whole_and_counted() -> None:
    """(a) A skill whose `spanTokens` list is one longer than its `spans`, and a kind whose
    `tokens` is a list of counts: both left out, 2 not read; the figures by thread and model, a
    second skill's spans and a second kind's figures kept. (b) A `counts.tokens` that is a count:
    the figures by thread and model left out, 1 not read, and the value says they were; the
    record still has figures and its span figures are kept. (c) A Core entry of `loadVersions`
    that is a list of counts: left out, 1 not read, so Core has no version recorded; the other
    plugin's versions and the figures by thread and model kept."""
    records = _unexpected_shapes()
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")

    assert _read(
        records["a span list one longer than its spans, a kind's tokens a list"]
    ) == TokenFigures(
        models=(
            ModelFigures("main", "m-a", Figures(responses=2, input=7, output_other=3)),
        ),
        skills=(SkillSpans(task_learnings, (Figures(cache_read=40),)),),
        kinds=(KindFigures("research", Figures(output_other=6)),),
        not_read=2,
    )
    assert _read(records["tokens a count"]) == TokenFigures(
        skills=(SkillSpans(plan_critic, (Figures(responses=1, cache_read=40),)),),
        not_read=1,
        models_left_out=True,
    )
    assert _read(records["a plugin's load versions a list"]) == TokenFigures(
        models=(ModelFigures("main", "m-a", Figures(responses=1, input=2)),),
        load_versions=(PluginVersions(_ORCHESTRATION, (("0.1.0", 1),)),),
        not_read=1,
    )


def _each_entity_cases(skill: str) -> list[tuple[str, dict[str, object], TokenFigures]]:
    """Per entity, shapes the gate lets through: each case's counts and the value it reads as,
    counted by hand. `skill` is a registry id for the cases that need a skill."""

    def entry(**fields: object) -> dict[str, object]:
        return {"tokens": {}, "skills": {skill: {"loads": {"operator": 1}, **fields}}}

    def kind(tokens: object) -> dict[str, object]:
        return {"tokens": {}, "workflows": {"review": {"main": 1, "tokens": tokens}}}

    def versions(value: object) -> dict[str, object]:
        return {"tokens": {}, "loadVersions": value}

    one = TokenFigures(not_read=1)
    no_models = TokenFigures(not_read=1, models_left_out=True)
    return [
        # Left out whole and counted once.
        ("tokens a list of counts", {"tokens": [1, 2]}, no_models),
        (
            "a thread capture never writes beside a valid one",
            {
                "tokens": {
                    "main": {"m-a": {"input": 1}},
                    "subagent": {"m-a": {"input": 2}},
                }
            },
            no_models,
        ),
        ("a thread holding a count", {"tokens": {"main": 3}}, no_models),
        ("a model holding a list", {"tokens": {"main": {"m-a": [1, 2]}}}, no_models),
        (
            "a quantity holding an object",
            {"tokens": {"main": {"m-a": {"input": {"part": 1}}}}},
            no_models,
        ),
        ("span figures that are a count", entry(spans=[[1, 2, 0]], spanTokens=4), one),
        (
            "a quantity's span figures a list of spans",
            entry(spans=[[1, 2, 0]], spanTokens={"input": [[1, 2, 3]]}),
            one,
        ),
        ("span figures with no spans", entry(spanTokens={"input": [5]}), one),
        (
            "span figures beside spans that are a list of counts",
            entry(spans=[4, 5], spanTokens={"input": [1, 2]}),
            one,
        ),
        (
            "a quantity's span figures one shorter than the spans",
            entry(spans=[[1, 2, 0], [3, 4, 0]], spanTokens={"input": [5]}),
            one,
        ),
        ("span figures a count of 0", entry(spans=[[1, 2, 0]], spanTokens=0), one),
        ("span figures an empty list", entry(spans=[[1, 2, 0]], spanTokens=[]), one),
        ("a kind's tokens a count", kind(9), one),
        ("a kind's tokens a count of 0", kind(0), one),
        ("a kind's tokens an empty list", kind([]), one),
        ("a kind's quantity a list", kind({"input": [1]}), one),
        ("loadVersions a list of counts", versions([1, 2]), one),
        ("loadVersions a count", versions(3), one),
        ("loadVersions a count of 0", versions(0), one),
        ("loadVersions an empty list", versions([]), one),
        (
            "a version holding an object",
            versions({_CORE: {"0.2.0": {"part": 1}}}),
            one,
        ),
        (
            "two plugins' entries of other shapes beside one kept",
            versions(
                {
                    _CORE: 1,
                    "lemmi-ai-kit-research": [2],
                    "lemmi-ai-kit-python": {"0.1.0": 1},
                }
            ),
            TokenFigures(
                load_versions=(PluginVersions("lemmi-ai-kit-python", (("0.1.0", 1),)),),
                not_read=2,
            ),
        ),
        # Read, and nothing counted.
        (
            "a name that is no quantity, holding a list and an object",
            {
                "tokens": {
                    "main": {
                        "m-a": {"input": 1, "cacheWrite": [1, 2], "other": {"part": 3}}
                    }
                }
            },
            TokenFigures(models=(ModelFigures("main", "m-a", Figures(input=1)),)),
        ),
        ("a thread holding an empty object", {"tokens": {"agent": {}}}, TokenFigures()),
        (
            "a model holding an empty object",
            {"tokens": {"main": {"m-a": {}}}},
            TokenFigures(models=(ModelFigures("main", "m-a", Figures()),)),
        ),
        (
            "an explicit 0 in a model's figures",
            {"tokens": {"main": {"m-a": {"responses": 1, "input": 0}}}},
            TokenFigures(models=(ModelFigures("main", "m-a", Figures(responses=1)),)),
        ),
        (
            "an explicit 0 in a kind's figures",
            kind({"input": 2, "cacheRead": 0}),
            TokenFigures(kinds=(KindFigures("review", Figures(input=2)),)),
        ),
        (
            "a count of ten to the twelfth",
            {"tokens": {"workflow": {"m-a": {"cacheRead": 10**12}}}},
            TokenFigures(
                models=(ModelFigures("workflow", "m-a", Figures(cache_read=10**12)),)
            ),
        ),
        (
            "spans a list of counts, no span figures",
            entry(spans=[4, 5]),
            TokenFigures(),
        ),
        (
            "no spans and every span list empty",
            entry(spans=[], spanTokens={"input": []}),
            TokenFigures(),
        ),
        (
            "a name that is no quantity in span figures, holding a count",
            entry(spans=[[1, 2, 0]], spanTokens={"input": [3], "cacheWrite": 7}),
            TokenFigures(skills=(SkillSpans(skill, (Figures(input=3),)),)),
        ),
        (
            "a kind holding only tokens",
            {"tokens": {}, "workflows": {"unnamed": {"tokens": {"input": 4}}}},
            TokenFigures(kinds=(KindFigures("unnamed", Figures(input=4)),)),
        ),
        (
            "a kind entry that is a count or a list holds nothing, no kind of 0",
            {"tokens": {}, "workflows": {"review": 5, "plan": [1, 2]}},
            TokenFigures(),
        ),
        (
            "a skill entry that is a count holds no span",
            {"tokens": {}, "skills": {skill: 5}},
            TokenFigures(),
        ),
        ("loadVersions empty", versions({}), TokenFigures()),
        (
            "a plugin entry naming no version",
            versions({_CORE: {}}),
            TokenFigures(load_versions=(PluginVersions(_CORE, ()),)),
        ),
        (
            "a version _other and a version of 0 loads, as written",
            versions({_CORE: {"0.2.0": 0, "_other": 3}}),
            TokenFigures(
                load_versions=(PluginVersions(_CORE, (("0.2.0", 0), ("_other", 3))),)
            ),
        ),
    ]


def test_each_entity_of_another_shape_is_left_out_and_counted_once() -> None:
    """Each entity of a record (the figures by thread and model, a skill's span figures, a kind's
    figures, a plugin's load versions and `loadVersions` itself) in a shape the gate lets through
    but capture never writes reads as no figure of that entity and 1 not read, two plugins' as 2,
    and figures by thread and model left out say so (5 cases); the shapes capture writes, or that
    carry no figure of another shape, count nothing. A 0 or an empty list where capture writes an
    object is such a shape, never an absent figure, and so is a span-figure list one shorter or
    one longer than the spans; an explicit 0 in figures reads 0; a kind entry that is not an
    object is no kind. Every case's record passes the gate (`session_record` raises otherwise)."""
    cases = _each_entity_cases(_id("plan-critic"))
    assert len(cases) == 37
    wrong = {
        name: (got, expected)
        for name, counts, expected in cases
        if (got := _read(_record(counts))) != expected
    }
    assert wrong == {}
    assert sum(expected.not_read for _, _, expected in cases) == 23
    assert sum(expected.models_left_out for _, _, expected in cases) == 5


# --- figures kept by name -----------------------------------------------------------------------


def test_skills_kept_by_name_go_under_their_registry_id_or_their_name() -> None:
    """A record written with the registry not read keeps its skills by name: a name the shipped
    registry maps goes under its id, a name it does not map stays under that name, apart from
    the ids. Guard: the shipped registry maps the first name and not the second."""
    registry = load_manifest().registry
    plan_critic = _id("plan-critic")
    assert registry.lookup("zz-unknown-skill", "skill") is None
    record = _record(
        {
            "registry": "not read",
            "registryReason": "the manifest could not be read",
            "tokens": {},
            "skillsByName": {
                "plan-critic": _entry([(1, 2, 0)], {"outputOther": [12]}),
                "zz-unknown-skill": _entry([(1, 1, 0), (2, 2, 0)], {"input": [3, 4]}),
            },
        }
    )

    assert _read(record) == TokenFigures(
        skills=(SkillSpans(plan_critic, (Figures(output_other=12),)),),
        unmapped=(
            SkillSpans("zz-unknown-skill", (Figures(input=3), Figures(input=4))),
        ),
    )


def test_an_id_met_by_id_and_by_name_holds_both_a_retired_name_its_id() -> None:
    """An id met in `skills` and, through a plugin-prefixed name, in `skillsByName` holds the
    spans of both, those of `skills` first; a name the registry holds as retired goes under its
    retired id. The registry is the shipped rows plus one retired row, since the shipped file
    holds none. Guard: that registry maps the retired name to the retired id."""
    shipped = load_manifest().registry
    registry = Registry(
        skills=shipped.skills,
        commands=shipped.commands,
        retired=(
            RetiredEntry(
                id="LAK-S999",
                name="zz-retired-skill",
                kind="skill",
                retired="2026-01-01",
                replaced_by=None,
            ),
        ),
    )
    retired = registry.lookup("zz-retired-skill", "skill")
    assert retired is not None and retired.retired and retired.id == "LAK-S999"
    plan_critic = _id("plan-critic")
    record = _record(
        {
            "tokens": {},
            "skills": {plan_critic: _entry([(1, 1, 0)], {"input": [7]})},
            "skillsByName": {
                f"{_CORE}:plan-critic": _entry([(2, 2, 0)], {"input": [8]}),
                "zz-retired-skill": _entry([(3, 3, 0)], {"outputOther": [9]}),
            },
        }
    )

    assert _read(record, registry) == TokenFigures(
        skills=(
            SkillSpans(plan_critic, (Figures(input=7), Figures(input=8))),
            SkillSpans("LAK-S999", (Figures(output_other=9),)),
        ),
    )


# --- the table's model, and the extractor's names -----------------------------------------------


def test_the_tables_model_gives_each_session_the_figures_of_its_newest_record(
    tmp_path: Path,
) -> None:
    """A ledger read through `build_model`: a session whose newest record holds `tokens` carries
    that record's `counts` on `model.sessions`, so its figures are that record's (not those of its
    older record), and a session whose record holds no `tokens` reads None. Guard: the model
    counts both sessions."""
    older = _record(
        {"tokens": {"main": {"m-a": {"input": 1}}}},
        session="zztokens-0002",
        at=_EARLIER,
    )
    newer = _record(
        {"tokens": {"agent": {"m-a": {"responses": 1, "cacheRead": 70}}}},
        session="zztokens-0002",
    )
    without = _record({}, session="zztokens-0003")
    path = ledger_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_bytes(
        "".join(
            json.dumps(record) + "\n" for record in (older, newer, without)
        ).encode()
    )
    folder = Folder(
        label="proj",
        read=read_ledger(tmp_path),
        problem="",
        entries=(),
        known_slugs=frozenset(),
        transcripts=None,
    )

    registry = load_manifest().registry
    model = build_model(
        [folder],
        datetime.date(2027, 1, 4),
        datetime.date(2027, 1, 17),
        registry,
    )

    assert sorted(model.sessions) == ["zztokens-0002", "zztokens-0003"]
    newest = model.sessions["zztokens-0002"].counts
    assert read_token_figures(newest, registry) == TokenFigures(
        models=(ModelFigures("agent", "m-a", Figures(responses=1, cache_read=70)),)
    )
    without_tokens = model.sessions["zztokens-0003"].counts
    assert read_token_figures(without_tokens, registry) is None


def _each_key_numbered(keys: Sequence[str]) -> TokenFigures | None:
    """The reader on one model holding each of `keys` with its place plus 1."""
    numbered = {key: place + 1 for place, key in enumerate(keys)}
    return read_token_figures(
        {"tokens": {"main": {"m-a": numbered}}}, load_manifest().registry
    )


def test_the_quantities_and_threads_are_the_ones_the_extractor_writes() -> None:
    """The eight quantities and three threads read here are the session extractor's
    `KIT_TOKEN_KEYS` and `KIT_THREADS`, in its order, and each of its quantities is read into a
    field of its own: a quantity added there and not here would add to nothing. Guard, fired at a
    known positive: the extractor's names with the last one changed read 0 in its place, so the
    reading of the true names would show a changed name."""
    module = _extractor()
    keys = cast(tuple[str, ...], getattr(module, "KIT_TOKEN_KEYS", ()))
    threads = cast(tuple[str, ...], getattr(module, "KIT_THREADS", ()))
    assert len(keys) == 8
    assert keys == QUANTITIES
    assert threads == THREADS
    each = Figures(
        responses=1,
        input=2,
        cache_write_5m=3,
        cache_write_1h=4,
        cache_write_other=5,
        cache_read=6,
        output_thinking=7,
        output_other=8,
    )
    assert _each_key_numbered(keys) == TokenFigures(
        models=(ModelFigures("main", "m-a", each),)
    )
    planted = _each_key_numbered((*keys[:-1], "outputOthers"))
    assert planted == TokenFigures(
        models=(ModelFigures("main", "m-a", replace(each, output_other=0)),)
    )


# --- the Tokens part ------------------------------------------------------------------------------
#
# Each case writes its records into a real ledger in a temporary folder, reads the folder as the
# table does, builds the table's model over the window 2027-01-04 to 2027-01-17 and renders the
# part as the table does. Every expected cell is counted by hand from the case's records.

_SINCE = datetime.date(2027, 1, 4)
_UNTIL = datetime.date(2027, 1, 17)
_TOO_FEW = "{} of 5, too few for a median"
_MODEL_HEADER = [
    "thread",
    "model",
    "responses",
    "output",
    "of which thinking",
    "fresh input",
    "of which 1-hour cache write",
    "cache read",
]
_SPAN_COLUMNS = [
    "spans",
    "median output per span",
    "median fresh input per span",
    "median cache read per span",
]
_SPAN_HEADER = ["skill", *_SPAN_COLUMNS]
_SPLIT_HEADER = ["skill", "version", *_SPAN_COLUMNS]
_KIND_HEADER = ["kind", "runs", "output", "fresh input", "cache read"]
_TASK_HEADER = ["task", "sessions", "output", "fresh input", "cache read"]


def _sid(number: int) -> str:
    return f"zztokens-{number:04d}"


def _ledger_folder(root: Path, label: str, *records: LedgerRecord) -> Folder:
    """`root`, whose ledger holds `records`, read as the table reads a folder."""
    path = ledger_path(root)
    path.parent.mkdir(parents=True)
    path.write_bytes("".join(json.dumps(record) + "\n" for record in records).encode())
    return _folder(root, label)


def _model(*folders: Folder) -> Model:
    return build_model(list(folders), _SINCE, _UNTIL, load_manifest().registry)


def _model_of(root: Path, *records: LedgerRecord) -> Model:
    """The table's model of one folder, `root`, whose ledger holds `records`."""
    return _model(_ledger_folder(root, ".", *records))


def _tokens(root: Path, *records: LedgerRecord) -> list[str]:
    """The Tokens part over one folder, `root`, whose ledger holds `records`."""
    return part_tokens(_model_of(root, *records))


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _table_rows(lines: Sequence[str]) -> list[list[str]]:
    return [
        _cells(line)
        for line in lines
        if line.startswith("|") and not line.startswith("|---")
    ]


def _block(part: Sequence[str], title: str) -> list[list[str]]:
    """The table under one bold block title, its header first, each line as its cells."""
    start = part.index(f"**{title}**") + 2
    table: list[str] = []
    for line in part[start:]:
        if not line.startswith("|"):
            break
        table.append(line)
    return _table_rows(table)


def _scaled(outputs: Sequence[int]) -> dict[str, object]:
    """A skill entry with a span per item of `outputs`: span n holds output n, input n // 10 and
    cache read 10n."""
    return _entry(
        [(1, 1, 0)] * len(outputs),
        {
            "input": [output // 10 for output in outputs],
            "cacheRead": [output * 10 for output in outputs],
            "outputOther": list(outputs),
        },
    )


def _spans_record(
    number: int, skills: Mapping[str, object], versions: Mapping[str, object] | None
) -> LedgerRecord:
    """Session `number`'s record: one main-thread response, the skills' entries, and its load
    versions (no `loadVersions` key when None)."""
    counts: dict[str, object] = {
        "tokens": {"main": {"m-a": {"responses": 1, "outputOther": 1}}},
        "skills": dict(skills),
    }
    if versions is not None:
        counts["loadVersions"] = dict(versions)
    return _record(counts, session=_sid(number))


def _mixed_window() -> list[LedgerRecord]:
    """Two sessions with token figures, a third measured without them that alone ran the kind
    `research` and loaded task-learnings, and a fourth never measured; the first names an
    `unreadableUsage` of 2 and Core 1.0.0 in its load versions."""
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    return [
        _record(
            {
                "tokens": {
                    "main": {
                        "m-a": {
                            "responses": 2,
                            "input": 10,
                            "cacheWrite5m": 20,
                            "cacheRead": 300,
                            "outputOther": 40,
                        }
                    },
                    "agent": {"m-b": {"responses": 1, "input": 5, "outputOther": 7}},
                },
                "skills": {
                    plan_critic: _entry(
                        [(3, 60, 0)],
                        {"input": [4], "cacheRead": [50], "outputOther": [6]},
                    )
                },
                "workflows": {
                    "review": {"main": 1, "tokens": {"input": 3, "outputOther": 9}}
                },
                "loadVersions": {_CORE: {"1.0.0": 1}},
            },
            session=_sid(101),
            slug="alpha-task",
            not_counted={"unreadableUsage": 2},
        ),
        _record(
            {
                "tokens": {
                    "main": {
                        "m-a": {
                            "responses": 1,
                            "input": 1,
                            "outputThinking": 2,
                            "outputOther": 3,
                        }
                    }
                },
                "skills": {plan_critic: _entry([(1, 30, 0)])},
                "workflows": {"review": {"main": 2}},
            },
            session=_sid(102),
            slug="beta-task",
        ),
        _record(
            {
                "skills": {task_learnings: _entry([(2, 10, 0)])},
                "workflows": {"research": {"main": 1}},
            },
            session=_sid(103),
            slug="beta-task",
        ),
        _record({}, session=_sid(104), slug="beta-task", measured=False),
    ]


def _two_core_versions(*, orchestrate: bool = False) -> list[LedgerRecord]:
    """plan-critic, a live Core skill: 5 spans (output 10 to 50) in sessions on Core 1.0.0 and 5
    (output 100 to 500) in sessions on 2.0.0. With `orchestrate`, orchestrate, a live
    Orchestration skill, also has 5 spans (output 1 to 5) there, every session on Orchestration
    0.1.0."""
    plan_critic, orchestrate_id = _id("plan-critic"), _id("orchestrate")
    sessions: tuple[tuple[int, str, list[int], list[int]], ...] = (
        (1001, "1.0.0", [10, 20, 30], [1, 2, 3]),
        (1002, "1.0.0", [40, 50], []),
        (1003, "2.0.0", [100, 200, 300], [4, 5]),
        (1004, "2.0.0", [400, 500], []),
    )
    records: list[LedgerRecord] = []
    for number, version, core, other in sessions:
        skills: dict[str, object] = {plan_critic: _scaled(core)}
        versions: dict[str, object] = {_CORE: {version: len(core)}}
        if orchestrate:
            versions[_ORCHESTRATION] = {"0.1.0": 1}
            if other:
                skills[orchestrate_id] = _scaled(other)
        records.append(_spans_record(number, skills, versions))
    return records


def test_the_block_reader_finds_a_planted_table_and_refuses_a_missing_title() -> None:
    """Guard: the reader every case below leans on returns a planted block's header and rows, an
    empty cell as empty, stops at the first line that is not a table line, and raises on a title
    that is not there."""
    lines = [
        "**A**",
        "",
        "| h | k |",
        "|---|---|",
        "|  | x |",
        "",
        "| y | z |",
        "**B**",
    ]
    assert _block(lines, "A") == [["h", "k"], ["", "x"]]
    with pytest.raises(ValueError):
        _block(lines, "C")


def test_a_window_with_no_token_figures_reads_not_measured_with_its_sessions(
    tmp_path: Path,
) -> None:
    """Three measured records, none holding `tokens`: the part reads not measured with its
    reason and the three sessions measured without figures, and prints no block, no figure and
    no fixed line. Guard: the Kit entities part counts the three sessions' loads."""
    plan_critic = _id("plan-critic")
    model = _model_of(
        tmp_path,
        *(
            _record(
                {"skills": {plan_critic: {"loads": {"operator": 1}}}},
                session=_sid(number),
                slug="gamma-task",
            )
            for number in (201, 202, 203)
        ),
    )

    assert [row for row in _table_rows(part_entities(model)) if row[0] == plan_critic][
        0
    ][2] == "3"
    assert part_tokens(model) == [
        "### Tokens",
        "",
        "not measured: no session record in the window holds token figures",
        "- sessions with token figures: 0; measured without them: 3; not measured: 0; "
        "token figures not read: 0",
    ]


def test_every_block_is_over_the_sessions_with_token_figures_and_its_denominators_say_so(
    tmp_path: Path,
) -> None:
    """Two sessions with token figures, one measured without them, one never measured: the
    denominators read 2, 1, 1 and 0 not read, and every block is over the two, so the kind and the
    skill only the session without figures used have no row, and plan-critic's 2 spans read too
    few for a median. The whole part, counted by hand. Guard: the model counts that kind and that
    skill, so their absence is the part's rule."""
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    model = _model_of(tmp_path, *_mixed_window())
    assert model.totals[("workflow", "research", "")].total == 1
    assert model.totals[("skill", task_learnings, "")].total == 1
    few = _TOO_FEW.format(2)

    assert part_tokens(model) == [
        "### Tokens",
        "",
        "- sessions with token figures: 2; measured without them: 1; not measured: 1; "
        "token figures not read: 0",
        "",
        "**By thread and model**",
        "",
        "| thread | model | responses | output | of which thinking | fresh input "
        "| of which 1-hour cache write | cache read |",
        "|---|---|---|---|---|---|---|---|",
        "| main | m-a | 3 | 45 | 2 | 31 | 0 | 300 |",
        "| agent | m-b | 1 | 7 | 0 | 5 | 0 | 0 |",
        "",
        "**Skill spans**",
        "",
        "| skill | spans | median output per span | median fresh input per span "
        "| median cache read per span |",
        "|---|---|---|---|---|",
        f"| {plan_critic} | 2 | {few} | {few} | {few} |",
        "",
        "**Workflow kinds**",
        "",
        "| kind | runs | output | fresh input | cache read |",
        "|---|---|---|---|---|",
        "| review | 3 | 9 | 3 | 0 |",
        "",
        "**Tasks**",
        "",
        "| task | sessions | output | fresh input | cache read |",
        "|---|---|---|---|---|",
        "| alpha-task | 1 | 47 | 35 | 300 |",
        "| beta-task | 1 | 5 | 1 | 0 |",
        "",
        *(f"- {line}" for line in FIXED_LINES),
    ]


def test_a_session_under_two_slugs_counts_once_in_each_block_and_under_each_task(
    tmp_path: Path,
) -> None:
    """One session recorded under two slugs, each record holding main-thread output 100, one span
    of plan-critic (output 10) and the kind `review` (one run, output 5): by thread and model,
    spans and kinds count it once (100, not 200; 1 span; 1 run and output 5, not 2 and 10); each
    task counts it under its own slug."""
    plan_critic = _id("plan-critic")
    counts: dict[str, object] = {
        "tokens": {"main": {"m-a": {"responses": 1, "outputOther": 100}}},
        "skills": {plan_critic: _entry([(1, 5, 0)], {"outputOther": [10]})},
        "workflows": {"review": {"main": 1, "tokens": {"outputOther": 5}}},
    }
    part = _tokens(
        tmp_path,
        _record(counts, session=_sid(301), slug="a-task", at=_EARLIER),
        _record(counts, session=_sid(301), slug="b-task"),
    )

    assert part[2] == (
        "- sessions with token figures: 1; measured without them: 0; not measured: 0; "
        "token figures not read: 0"
    )
    assert _block(part, "By thread and model")[1:] == [
        ["main", "m-a", "1", "100", "0", "0", "0", "0"]
    ]
    assert _block(part, "Skill spans")[1:] == [
        [plan_critic, "1", *[_TOO_FEW.format(1)] * 3]
    ]
    assert _block(part, "Workflow kinds")[1:] == [["review", "1", "5", "0", "0"]]
    assert _block(part, "Tasks")[1:] == [
        ["a-task", "1", "100", "0", "0"],
        ["b-task", "1", "100", "0", "0"],
    ]


def test_each_model_key_has_its_own_row_printed_whole_and_no_row_adds_two(
    tmp_path: Path,
) -> None:
    """One session's main-thread figures under `m-b-v1:0:fast`, `m-a:fast` and `m-a`, written in
    that order: three rows in code-point order, each key whole (a `:` of the model id kept, the
    key never split), each with its own figures, and no row adds two keys."""
    part = _tokens(
        tmp_path,
        _record(
            {
                "tokens": {
                    "main": {
                        "m-b-v1:0:fast": {"responses": 4, "outputOther": 40},
                        "m-a:fast": {"responses": 2, "outputOther": 20},
                        "m-a": {"responses": 1, "outputOther": 10},
                    }
                }
            },
            session=_sid(401),
        ),
    )

    assert _block(part, "By thread and model") == [
        _MODEL_HEADER,
        ["main", "m-a", "1", "10", "0", "0", "0", "0"],
        ["main", "m-a:fast", "2", "20", "0", "0", "0", "0"],
        ["main", "m-b-v1:0:fast", "4", "40", "0", "0", "0", "0"],
    ]


def test_each_column_sums_only_its_own_buckets(tmp_path: Path) -> None:
    """Each bucket a different power of ten, in the main thread's model `m-a` (3 responses), in
    each of five spans of plan-critic and in the kind `review`: output 1,100,000 (thinking
    100,000 and other output), fresh input 1,111 (input and the three cache writes, 1-hour 100)
    and cache read 10,000 in every block; a bucket left out or counted twice would show."""
    plan_critic = _id("plan-critic")
    buckets = {
        "input": 1,
        "cacheWrite5m": 10,
        "cacheWrite1h": 100,
        "cacheWriteOther": 1_000,
        "cacheRead": 10_000,
        "outputThinking": 100_000,
        "outputOther": 1_000_000,
    }
    part = _tokens(
        tmp_path,
        _record(
            {
                "tokens": {"main": {"m-a": {"responses": 3, **buckets}}},
                "skills": {
                    plan_critic: _entry(
                        [(1, 1, 0)] * 5,
                        {name: [number] * 5 for name, number in buckets.items()},
                    )
                },
                "workflows": {"review": {"main": 1, "tokens": buckets}},
            },
            session=_sid(501),
        ),
    )

    assert _block(part, "By thread and model")[1:] == [
        ["main", "m-a", "3", "1100000", "100000", "1111", "100", "10000"]
    ]
    assert _block(part, "Skill spans")[1:] == [
        [plan_critic, "5", "1100000", "1111", "10000"]
    ]
    assert _block(part, "Workflow kinds")[1:] == [
        ["review", "1", "1100000", "1111", "10000"]
    ]
    assert _block(part, "Tasks")[1:] == [
        ["token-task", "1", "1100000", "1111", "10000"]
    ]


def test_a_skills_medians_are_the_lower_middle_value_of_its_spans_and_none_under_five(
    tmp_path: Path,
) -> None:
    """plan-critic: 5 spans across two sessions, output 50, 10, 40 and 20, 30 (some of it
    thinking), fresh input 5, 1, 4 and 2, 3 (input and cache writes mixed), cache read 500, 100,
    400 and 200, 300: medians 30, 3 and 300. task-learnings: 6 spans, output 60, 10, 50, 20, 40,
    30: median 30, the lower of the two middle values, not 35 (fresh input 3 and cache read 30
    the same way). post-task-review: 4 spans read 4 of 5, too few for a median, in all three
    cells. No row prints a sum of a skill's spans. Skills in the registry's order."""
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    post_task_review = _id("post-task-review")
    first = _record(
        {
            "tokens": {},
            "skills": {
                plan_critic: _entry(
                    [(1, 1, 0)] * 3,
                    {
                        "input": [2, 1, 0],
                        "cacheWrite5m": [3, 0, 0],
                        "cacheWriteOther": [0, 0, 4],
                        "cacheRead": [500, 100, 400],
                        "outputThinking": [0, 0, 40],
                        "outputOther": [50, 10, 0],
                    },
                ),
                task_learnings: _entry(
                    [(1, 1, 0)] * 6,
                    {
                        "input": [6, 1, 5, 2, 4, 3],
                        "cacheRead": [60, 10, 50, 20, 40, 30],
                        "outputOther": [60, 10, 50, 20, 40, 30],
                    },
                ),
                post_task_review: _entry(
                    [(1, 1, 0)] * 4, {"outputOther": [1, 2, 3, 4]}
                ),
            },
        },
        session=_sid(601),
    )
    second = _record(
        {
            "tokens": {},
            "skills": {
                plan_critic: _entry(
                    [(1, 1, 0)] * 2,
                    {
                        "input": [0, 1],
                        "cacheWrite5m": [2, 0],
                        "cacheWrite1h": [0, 2],
                        "cacheRead": [200, 300],
                        "outputThinking": [5, 0],
                        "outputOther": [15, 30],
                    },
                )
            },
        },
        session=_sid(602),
    )

    assert _block(_tokens(tmp_path, first, second), "Skill spans") == [
        _SPAN_HEADER,
        [post_task_review, "4", *[_TOO_FEW.format(4)] * 3],
        [plan_critic, "5", "30", "3", "300"],
        [task_learnings, "6", "30", "3", "30"],
    ]


def test_a_skill_of_a_plugin_loaded_in_two_versions_keeps_its_row_and_gets_one_per_version(
    tmp_path: Path,
) -> None:
    """plan-critic, a live Core skill, with 5 spans in sessions on Core 1.0.0 and 5 on 2.0.0: its
    whole-window row over the 10 spans (the lower middle output 50), and beneath it a row for
    1.0.0 and one for 2.0.0, each with its own span count and medians."""
    plan_critic = _id("plan-critic")

    assert _block(_tokens(tmp_path, *_two_core_versions()), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "10", "50", "5", "500"],
        ["", "1.0.0", "5", "30", "3", "300"],
        ["", "2.0.0", "5", "300", "30", "3000"],
    ]


def test_a_skill_splits_only_when_the_window_holds_two_versions_of_its_plugin(
    tmp_path: Path,
) -> None:
    """Every session on Core 1.0.0: plan-critic's whole-window row only, and no version column.
    Then the window adds a session naming 1.0.0 and 2.0.0 and one with token figures naming no
    Core version (task-learnings' one span in it too): plan-critic's whole-window row, beneath it
    1.0.0, `mixed` and `version not recorded`, and no 2.0.0 row, since no session names it
    alone; task-learnings, whose only span is in that last session, gets only a `version not
    recorded` row beneath its own."""
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    one = [
        _spans_record(
            1101, {plan_critic: _scaled([10, 20, 30])}, {_CORE: {"1.0.0": 3}}
        ),
        _spans_record(1102, {plan_critic: _scaled([40, 50])}, {_CORE: {"1.0.0": 2}}),
    ]
    two = [
        *one,
        _spans_record(
            1105, {plan_critic: _scaled([60])}, {_CORE: {"1.0.0": 1, "2.0.0": 1}}
        ),
        _spans_record(
            1106,
            {plan_critic: _scaled([70]), task_learnings: _scaled([5])},
            {_ORCHESTRATION: {"0.1.0": 1}},
        ),
    ]
    one_span = [_TOO_FEW.format(1)] * 3

    assert _block(_tokens(tmp_path / "one", *one), "Skill spans") == [
        _SPAN_HEADER,
        [plan_critic, "5", "30", "3", "300"],
    ]
    assert _block(_tokens(tmp_path / "two", *two), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "7", "40", "4", "400"],
        ["", "1.0.0", "5", "30", "3", "300"],
        ["", "mixed", "1", *one_span],
        ["", "version not recorded", "1", *one_span],
        [task_learnings, "whole window", "1", *one_span],
        ["", "version not recorded", "1", *one_span],
    ]


def test_one_version_in_the_window_splits_nothing_beside_a_session_naming_none(
    tmp_path: Path,
) -> None:
    """plan-critic with 5 spans in sessions on Core 1.0.0 and 1 in a session whose record holds
    no `loadVersions`: its whole-window row over the 6 spans only, no version row, no `version
    not recorded` row and no version line, since the window holds one Core version."""
    plan_critic = _id("plan-critic")
    part = _tokens(
        tmp_path,
        _spans_record(
            1201, {plan_critic: _scaled([10, 20, 30])}, {_CORE: {"1.0.0": 3}}
        ),
        _spans_record(1202, {plan_critic: _scaled([40, 50])}, {_CORE: {"1.0.0": 2}}),
        _spans_record(1203, {plan_critic: _scaled([60])}, None),
    )

    assert _block(part, "Skill spans") == [
        _SPAN_HEADER,
        [plan_critic, "6", "30", "3", "300"],
    ]
    assert f"- {VERSION_LINE}" not in part


def test_a_skill_of_a_plugin_in_one_version_is_not_split_beside_one_that_is(
    tmp_path: Path,
) -> None:
    """The window of plan-critic on Core 1.0.0 and 2.0.0, where orchestrate, a live Orchestration
    skill, also has 5 spans, every session on Orchestration 0.1.0: plan-critic is split as
    there, and orchestrate has its one row, reading `whole window`, with no row beneath."""
    plan_critic, orchestrate = _id("plan-critic"), _id("orchestrate")

    assert _block(
        _tokens(tmp_path, *_two_core_versions(orchestrate=True)), "Skill spans"
    ) == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "10", "50", "5", "500"],
        ["", "1.0.0", "5", "30", "3", "300"],
        ["", "2.0.0", "5", "300", "30", "3000"],
        [orchestrate, "whole window", "5", "3", "0", "30"],
    ]


def test_a_version_or_a_plugin_named_other_names_no_version(tmp_path: Path) -> None:
    """plan-critic with 5 spans in sessions on Core 1.0.0 (one of them also naming a plugin
    `_other` at 3.0.0) and 5 in sessions whose only Core version is `_other`: its whole-window row
    only. Then the window adds a session with a span of it naming Core 2.0.0 and `_other`: the
    whole-window row, and beneath it 1.0.0, `mixed` (that session) and `version not recorded`
    (the sessions on `_other` alone); no `_other` row and no 2.0.0 or 3.0.0 row."""
    plan_critic = _id("plan-critic")
    one = [
        _spans_record(
            1301,
            {plan_critic: _scaled([10, 20, 30])},
            {_CORE: {"1.0.0": 1}, "_other": {"3.0.0": 1}},
        ),
        _spans_record(1302, {plan_critic: _scaled([40, 50])}, {_CORE: {"1.0.0": 2}}),
        _spans_record(
            1303, {plan_critic: _scaled([100, 200, 300])}, {_CORE: {"_other": 1}}
        ),
        _spans_record(1304, {plan_critic: _scaled([400, 500])}, {_CORE: {"_other": 2}}),
    ]
    two = [
        *one,
        _spans_record(
            1305, {plan_critic: _scaled([1000])}, {_CORE: {"2.0.0": 1, "_other": 1}}
        ),
    ]

    assert _block(_tokens(tmp_path / "one", *one), "Skill spans") == [
        _SPAN_HEADER,
        [plan_critic, "10", "50", "5", "500"],
    ]
    assert _block(_tokens(tmp_path / "two", *two), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "11", "100", "10", "1000"],
        ["", "1.0.0", "5", "30", "3", "300"],
        ["", "mixed", "1", *[_TOO_FEW.format(1)] * 3],
        ["", "version not recorded", "5", "300", "30", "3000"],
    ]


def test_a_version_held_with_no_load_counts_toward_no_split_and_names_no_version(
    tmp_path: Path,
) -> None:
    """A version that a session's `loadVersions` holds with 0 loads, which the ledger's gate lets
    through, is not a version that session named. plan-critic with 3 spans in a session on Core
    1.0.0 and 2 in one holding 1.0.0 (2 loads) and 2.0.0 (0 loads): the window holds one Core
    version, so its whole-window row only, no version column and no version line. Then the
    window adds 3 spans in a session on 2.0.0 and 2 in one holding 2.0.0 (2 loads) and 3.0.0 (0
    loads): split by 1.0.0 and 2.0.0, 5 spans each, and no `mixed` row and no 3.0.0 row. Guard:
    with 2.0.0 at 1 load, the first window splits and its second session goes to `mixed`."""
    plan_critic = _id("plan-critic")
    first = _spans_record(
        1901, {plan_critic: _scaled([10, 20, 30])}, {_CORE: {"1.0.0": 3}}
    )

    def second(load: int) -> LedgerRecord:
        return _spans_record(
            1902,
            {plan_critic: _scaled([40, 50])},
            {_CORE: {"1.0.0": 2, "2.0.0": load}},
        )

    one = [first, second(0)]
    two = [
        *one,
        _spans_record(
            1903, {plan_critic: _scaled([100, 200, 300])}, {_CORE: {"2.0.0": 3}}
        ),
        _spans_record(
            1904,
            {plan_critic: _scaled([400, 500])},
            {_CORE: {"2.0.0": 2, "3.0.0": 0}},
        ),
    ]
    assert _block(_tokens(tmp_path / "loaded", first, second(1)), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "5", "30", "3", "300"],
        ["", "1.0.0", "3", *[_TOO_FEW.format(3)] * 3],
        ["", "mixed", "2", *[_TOO_FEW.format(2)] * 3],
    ]

    part = _tokens(tmp_path / "one", *one)
    assert _block(part, "Skill spans") == [
        _SPAN_HEADER,
        [plan_critic, "5", "30", "3", "300"],
    ]
    assert f"- {VERSION_LINE}" not in part
    assert _block(_tokens(tmp_path / "two", *two), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "10", "50", "5", "500"],
        ["", "1.0.0", "5", "30", "3", "300"],
        ["", "2.0.0", "5", "300", "30", "3000"],
    ]


def test_other_held_with_no_load_leaves_a_session_on_its_one_version(
    tmp_path: Path,
) -> None:
    """A version key `_other` that a session's `loadVersions` holds with 0 loads, which the
    ledger's gate lets through, is not named either. plan-critic with 5 spans in sessions on Core
    1.0.0, the second of them also holding `_other` at 0 loads, and 5 in sessions on 2.0.0: its
    whole-window row, and beneath it 1.0.0 and 2.0.0 with 5 spans each, and no `mixed` row.
    Guard: with `_other` at 1 load, that session's 2 spans go to `mixed`."""
    plan_critic = _id("plan-critic")

    def window(other: int) -> list[LedgerRecord]:
        return [
            _spans_record(
                2001, {plan_critic: _scaled([10, 20, 30])}, {_CORE: {"1.0.0": 3}}
            ),
            _spans_record(
                2002,
                {plan_critic: _scaled([40, 50])},
                {_CORE: {"1.0.0": 2, "_other": other}},
            ),
            _spans_record(
                2003, {plan_critic: _scaled([100, 200, 300])}, {_CORE: {"2.0.0": 3}}
            ),
            _spans_record(
                2004, {plan_critic: _scaled([400, 500])}, {_CORE: {"2.0.0": 2}}
            ),
        ]

    assert _block(_tokens(tmp_path / "loaded", *window(1)), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "10", "50", "5", "500"],
        ["", "1.0.0", "3", *[_TOO_FEW.format(3)] * 3],
        ["", "2.0.0", "5", "300", "30", "3000"],
        ["", "mixed", "2", *[_TOO_FEW.format(2)] * 3],
    ]

    assert _block(_tokens(tmp_path / "none", *window(0)), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "10", "50", "5", "500"],
        ["", "1.0.0", "5", "30", "3", "300"],
        ["", "2.0.0", "5", "300", "30", "3000"],
    ]


def test_two_versions_of_a_plugin_with_no_span_of_its_skills_print_no_version_column_or_line(
    tmp_path: Path,
) -> None:
    """Two sessions with token figures, on Core 1.0.0 and 2.0.0 and both on Orchestration 0.1.0,
    whose only spans are orchestrate's (a live Orchestration skill, 5 spans): the window holds two
    Core versions, but no Core skill has a span, so no version row prints: orchestrate's one row,
    no version column and no version line. Guard: one span of plan-critic, a live Core skill, in
    the first session prints the version column, its 1.0.0 row and the version line."""
    plan_critic, orchestrate = _id("plan-critic"), _id("orchestrate")

    def window(core: Mapping[str, object]) -> list[LedgerRecord]:
        return [
            _spans_record(
                2101,
                {orchestrate: _scaled([1, 2, 3]), **core},
                {_CORE: {"1.0.0": 1}, _ORCHESTRATION: {"0.1.0": 1}},
            ),
            _spans_record(
                2102,
                {orchestrate: _scaled([4, 5])},
                {_CORE: {"2.0.0": 1}, _ORCHESTRATION: {"0.1.0": 1}},
            ),
        ]

    spanned = _tokens(tmp_path / "spanned", *window({plan_critic: _scaled([60])}))
    assert _block(spanned, "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "1", *[_TOO_FEW.format(1)] * 3],
        ["", "1.0.0", "1", *[_TOO_FEW.format(1)] * 3],
        [orchestrate, "whole window", "5", "3", "0", "30"],
    ]
    assert f"- {VERSION_LINE}" in spanned

    part = _tokens(tmp_path / "none", *window({}))
    assert _block(part, "Skill spans") == [
        _SPAN_HEADER,
        [orchestrate, "5", "3", "0", "30"],
    ]
    assert f"- {VERSION_LINE}" not in part


def test_a_kinds_runs_and_figures_sum_over_its_sessions_and_one_with_neither_has_no_row(
    tmp_path: Path,
) -> None:
    """`review` in two sessions, runs 1 and 2 by the use counts, output 5 and 7: runs 3, output
    12. `research` holds figures (output 4) and no run: printed with 0 runs. `plan` holds a run
    and no figure: printed with its run. `idle` holds neither: no row. Kinds in code-point order."""
    part = _tokens(
        tmp_path,
        _record(
            {
                "tokens": {},
                "workflows": {
                    "review": {"main": 1, "tokens": {"outputOther": 5}},
                    "research": {"tokens": {"outputOther": 4}},
                    "plan": {"main": 1},
                    "idle": {},
                },
            },
            session=_sid(801),
        ),
        _record(
            {
                "tokens": {},
                "workflows": {"review": {"agent": 2, "tokens": {"outputThinking": 7}}},
            },
            session=_sid(802),
        ),
    )

    assert _block(part, "Workflow kinds") == [
        _KIND_HEADER,
        ["plan", "1", "0", "0", "0"],
        ["research", "0", "4", "0", "0"],
        ["review", "3", "12", "0", "0"],
    ]


def test_each_task_holds_its_own_rows_figures_and_unattributed_only_sessions_with_no_task(
    tmp_path: Path,
) -> None:
    """s1 under `b-task` and `a-task`, its main-thread figures under models `m-a` and `m-b`; s2
    under `unattributed` only; s3 under `c-task` and, newest, `unattributed`. Tasks `a-task`,
    `b-task`, `c-task` and `unattributed` in that order: `a-task` and `b-task` each hold s1's
    figures summed over its two models, `c-task` s3's, and `unattributed` s2's only. By thread
    and model counts each session once."""
    s1 = {
        "tokens": {
            "main": {
                "m-a": {"input": 1, "cacheRead": 100, "outputOther": 10},
                "m-b": {"input": 2, "cacheRead": 200, "outputOther": 20},
            }
        }
    }
    s2 = {
        "tokens": {"main": {"m-a": {"input": 4, "cacheRead": 400, "outputOther": 40}}}
    }
    s3 = {
        "tokens": {"main": {"m-a": {"input": 8, "cacheRead": 800, "outputOther": 80}}}
    }
    part = _tokens(
        tmp_path,
        _record(s1, session=_sid(901), slug="b-task", at=_EARLIER),
        _record(s1, session=_sid(901), slug="a-task"),
        _record(s2, session=_sid(902), slug=UNATTRIBUTED),
        _record(s3, session=_sid(903), slug="c-task", at=_EARLIER),
        _record(s3, session=_sid(903), slug=UNATTRIBUTED),
    )

    assert _block(part, "Tasks") == [
        _TASK_HEADER,
        ["a-task", "1", "30", "3", "300"],
        ["b-task", "1", "30", "3", "300"],
        ["c-task", "1", "80", "8", "800"],
        ["unattributed", "1", "40", "4", "400"],
    ]
    assert _block(part, "By thread and model")[1:] == [
        ["main", "m-a", "0", "130", "0", "13", "0", "1300"],
        ["main", "m-b", "0", "20", "0", "2", "0", "200"],
    ]


def test_a_row_without_token_figures_adds_nothing_to_its_task(tmp_path: Path) -> None:
    """s1's newest record (`a-task`) holds figures and its older one (`b-task`) none: `a-task`
    counts it and `b-task` has no row. s2's newest record (`c-task`) holds none, an older one
    (`d-task`) holds figures and another (`e-task`) `tokens` of another shape: s2 is measured
    without them, so no block holds anything of it, and the figures by thread and model that
    `e-task` leaves out count nothing in the denominators. Guard: the model holds all five rows,
    and the reader leaves out `e-task`'s figures by thread and model."""
    another_shape = _record(
        {"tokens": 5}, session=_sid(1402), slug="e-task", at=_EARLIER
    )
    model = _model_of(
        tmp_path,
        _record({}, session=_sid(1401), slug="b-task", at=_EARLIER),
        _record(
            {"tokens": {"main": {"m-a": {"outputOther": 10}}}},
            session=_sid(1401),
            slug="a-task",
        ),
        _record(
            {"tokens": {"main": {"m-a": {"outputOther": 99}}}},
            session=_sid(1402),
            slug="d-task",
            at=_EARLIER,
        ),
        another_shape,
        _record({}, session=_sid(1402), slug="c-task"),
    )
    assert sorted(model.rows) == [
        (_sid(1401), "a-task"),
        (_sid(1401), "b-task"),
        (_sid(1402), "c-task"),
        (_sid(1402), "d-task"),
        (_sid(1402), "e-task"),
    ]
    assert _read(another_shape) == TokenFigures(not_read=1, models_left_out=True)
    part = part_tokens(model)

    assert part[2] == (
        "- sessions with token figures: 1; measured without them: 1; not measured: 0; "
        "token figures not read: 0"
    )
    assert _block(part, "By thread and model")[1:] == [
        ["main", "m-a", "0", "10", "0", "0", "0", "0"]
    ]
    assert _block(part, "Tasks")[1:] == [["a-task", "1", "10", "0", "0"]]


def test_figures_not_read_count_the_newest_rows_and_the_model_figures_of_each_other_task_row(
    tmp_path: Path,
) -> None:
    """The case, two sessions: s1's older record (`a-task`) holds `tokens` of another shape; its
    newest (`b-task`) holds main-thread output 10, a run of `review` whose `tokens` is a list and
    a `loadVersions` that is a count; s4's one record (`f-task`), its newest, holds `tokens` of
    another shape. The denominators count 4: s1's newest record's 2, s4's figures by thread and
    model once, though the Tasks block reads that row as well, and the figures by thread and
    model of s1's older record, which the Tasks block reads; `a-task` and `f-task` still count
    their session, with no figure, and `review` prints its run with no figure. The guard,
    another window: s2's older record (`c-task`) holds figures by thread and model (output 20)
    beside a kind whose `tokens` is a list and a skill whose span figures are one longer than its
    spans; s3's older record, under `unattributed`, holds `tokens` of another shape and its newest
    is `e-task`. No block reads an older record's kinds or spans, and the Tasks block does not
    count the `unattributed` row of a session with a task, so the denominators count 0. Guard of
    the guard: the reader leaves out 2 figures of the first older record and the figures by
    thread and model of the second."""
    part = _tokens(
        tmp_path / "case",
        _record({"tokens": 5}, session=_sid(1801), slug="a-task", at=_EARLIER),
        _record(
            {
                "tokens": {"main": {"m-a": {"outputOther": 10}}},
                "workflows": {"review": {"main": 1, "tokens": [1, 2]}},
                "loadVersions": 3,
            },
            session=_sid(1801),
            slug="b-task",
        ),
        _record({"tokens": 6}, session=_sid(1804), slug="f-task"),
    )

    assert part[2] == (
        "- sessions with token figures: 2; measured without them: 0; not measured: 0; "
        "token figures not read: 4"
    )
    assert _block(part, "Workflow kinds")[1:] == [["review", "1", "0", "0", "0"]]
    assert _block(part, "Tasks")[1:] == [
        ["a-task", "1", "0", "0", "0"],
        ["b-task", "1", "10", "0", "0"],
        ["f-task", "1", "0", "0", "0"],
    ]

    kind_and_span = _record(
        {
            "tokens": {"main": {"m-a": {"outputOther": 20}}},
            "workflows": {"review": {"main": 1, "tokens": [1, 2]}},
            "skills": {_id("plan-critic"): _entry([(1, 2, 0)], {"input": [1, 2]})},
        },
        session=_sid(1802),
        slug="c-task",
        at=_EARLIER,
    )
    unattributed = _record(
        {"tokens": 5}, session=_sid(1803), slug=UNATTRIBUTED, at=_EARLIER
    )
    guard = _tokens(
        tmp_path / "guard",
        kind_and_span,
        _record(
            {"tokens": {"main": {"m-a": {"outputOther": 30}}}},
            session=_sid(1802),
            slug="d-task",
        ),
        unattributed,
        _record(
            {"tokens": {"main": {"m-a": {"outputOther": 40}}}},
            session=_sid(1803),
            slug="e-task",
        ),
    )
    left_out = [_read(record) for record in (kind_and_span, unattributed)]
    assert [
        None if figures is None else (figures.not_read, figures.models_left_out)
        for figures in left_out
    ] == [(2, False), (1, True)]

    assert guard[2] == (
        "- sessions with token figures: 2; measured without them: 0; not measured: 0; "
        "token figures not read: 0"
    )
    assert _block(guard, "Tasks")[1:] == [
        ["c-task", "1", "20", "0", "0"],
        ["d-task", "1", "30", "0", "0"],
        ["e-task", "1", "40", "0", "0"],
    ]


def test_skills_print_in_registry_order_then_other_ids_then_names_and_only_live_ones_split(
    tmp_path: Path,
) -> None:
    """Two sessions, on Core 1.0.0 and 2.0.0. The first holds one span each of task-learnings,
    plan-critic, two retired ids (the registry's order: `LAK-S999`, then `LAK-S998`) and two ids
    in no row (`LAK-S777`, `LAK-S700`); the second, written with the registry not read, one span
    each of `zz-unknown-b`, `zz-unknown-a` and plan-critic by name. Live skills come in the
    registry's order, then the retired ids in its order, then the other ids and the unmapped
    names, each in code-point order; only the live Core skills are split by version. The
    registry is the shipped rows plus the two retired rows, passed to the model, never patched."""
    shipped = load_manifest().registry
    retired = tuple(
        RetiredEntry(
            id=skill, name=name, kind="skill", retired="2026-01-01", replaced_by=None
        )
        for skill, name in (("LAK-S999", "zz-retired-b"), ("LAK-S998", "zz-retired-a"))
    )
    registry = Registry(
        skills=shipped.skills, commands=shipped.commands, retired=retired
    )
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    first = _record(
        {
            "tokens": {},
            "skills": {
                skill: _scaled([10])
                for skill in (
                    task_learnings,
                    "LAK-S777",
                    "LAK-S998",
                    plan_critic,
                    "LAK-S700",
                    "LAK-S999",
                )
            },
            "loadVersions": {_CORE: {"1.0.0": 1}},
        },
        session=_sid(1701),
    )
    second = _record(
        {
            "registry": "not read",
            "registryReason": "the manifest could not be read",
            "tokens": {},
            "skillsByName": {
                name: _scaled([20])
                for name in ("zz-unknown-b", "zz-unknown-a", "plan-critic")
            },
            "loadVersions": {_CORE: {"2.0.0": 1}},
        },
        session=_sid(1702),
    )
    model = build_model(
        [_ledger_folder(tmp_path, ".", first, second)], _SINCE, _UNTIL, registry
    )
    one, two = [_TOO_FEW.format(1)] * 3, [_TOO_FEW.format(2)] * 3

    assert _block(part_tokens(model), "Skill spans") == [
        _SPLIT_HEADER,
        [plan_critic, "whole window", "2", *two],
        ["", "1.0.0", "1", *one],
        ["", "2.0.0", "1", *one],
        [task_learnings, "whole window", "1", *one],
        ["", "1.0.0", "1", *one],
        ["LAK-S999", "whole window", "1", *one],
        ["LAK-S998", "whole window", "1", *one],
        ["LAK-S700", "whole window", "1", *one],
        ["LAK-S777", "whole window", "1", *one],
        ["zz-unknown-a", "whole window", "1", *one],
        ["zz-unknown-b", "whole window", "1", *one],
    ]


def test_a_session_in_two_folders_counts_once_by_its_newest_record(
    tmp_path: Path,
) -> None:
    """One session's record for `a-task` in one folder's ledger (output 5) and a later one for the
    same task in another folder's (output 7): every block holds 7 once, never 12. Guard: each
    ledger holds its record."""
    model = _model(
        _ledger_folder(
            tmp_path / "proj",
            ".",
            _record(
                {"tokens": {"main": {"m-a": {"outputOther": 5}}}},
                session=_sid(1601),
                slug="a-task",
                at=_EARLIER,
            ),
        ),
        _ledger_folder(
            tmp_path / "repo-r",
            "repo-r",
            _record(
                {"tokens": {"main": {"m-a": {"outputOther": 7}}}},
                session=_sid(1601),
                slug="a-task",
            ),
        ),
    )
    assert [
        len(folder.read.records) if folder.read else 0 for folder in model.folders
    ] == [1, 1]
    part = part_tokens(model)

    assert part[2] == (
        "- sessions with token figures: 1; measured without them: 0; not measured: 0; "
        "token figures not read: 0"
    )
    assert _block(part, "By thread and model")[1:] == [
        ["main", "m-a", "0", "7", "0", "0", "0", "0"]
    ]
    assert _block(part, "Tasks")[1:] == [["a-task", "1", "7", "0", "0"]]


def test_with_no_ledger_data_the_part_reads_as_the_other_parts_and_names_the_unreadable_folder(
    tmp_path: Path,
) -> None:
    """A project whose one ledger cannot be read (its path is a directory): no day of the window
    was measured, so the part prints the line every other part prints then, and names the folder
    by its label. Guard: the folder could not be read, and the Kit entities part prints that same
    line."""
    ledger_path(tmp_path).mkdir(parents=True)
    model = _model(_folder(tmp_path, "."))
    assert model.folders[0].read is None
    line = "not measured: no ledger data for any day of the window"
    assert part_entities(model)[-1] == line

    assert part_tokens(model) == [
        "### Tokens",
        "",
        line,
        "- ledgers that could not be read: folder .",
    ]


def _ranked_window(figure: Callable[[], int]) -> list[LedgerRecord]:
    """Four sessions under two slugs, each holding the same threads and models, plan-critic,
    task-learnings and orchestrate (two spans each), the kinds `alpha-kind` and `beta-kind`, and
    load versions that split both plugins (Core 1.0.0, 2.0.0, both, none; Orchestration 0.1.0,
    0.2.0, 0.1.0, none). Every figure is the next `figure()`, taken in one fixed order."""
    skills = (_id("plan-critic"), _id("task-learnings"), _id("orchestrate"))
    loaded: tuple[dict[str, object] | None, ...] = (
        {_CORE: {"1.0.0": 1}, _ORCHESTRATION: {"0.1.0": 1}},
        {_CORE: {"2.0.0": 1}, _ORCHESTRATION: {"0.2.0": 1}},
        {_CORE: {"1.0.0": 1, "2.0.0": 1}, _ORCHESTRATION: {"0.1.0": 1}},
        None,
    )

    def quantities() -> dict[str, int]:
        return {"input": figure(), "cacheRead": figure(), "outputOther": figure()}

    def spans() -> dict[str, object]:
        names = ("input", "cacheRead", "outputOther")
        return _entry([(1, 1, 0)] * 2, {name: [figure(), figure()] for name in names})

    records: list[LedgerRecord] = []
    for place, versions in enumerate(loaded):
        counts: dict[str, object] = {
            "tokens": {
                "main": {"m-a": quantities(), "m-b": quantities()},
                "agent": {"m-a": quantities()},
            },
            "skills": {skill: spans() for skill in skills},
            "workflows": {
                kind: {"main": figure(), "tokens": quantities()}
                for kind in ("alpha-kind", "beta-kind")
            },
        }
        if versions is not None:
            counts["loadVersions"] = versions
        slug = ("one-task", "two-task")[place % 2]
        records.append(_record(counts, session=_sid(1500 + place), slug=slug))
    return records


def _keys(part: Sequence[str]) -> dict[str, list[list[str]]]:
    """Per block, each row's key cells: thread and model; skill and version; kind; task."""
    widths = {
        "By thread and model": 2,
        "Skill spans": 2,
        "Workflow kinds": 1,
        "Tasks": 1,
    }
    return {
        title: [row[:width] for row in _block(part, title)[1:]]
        for title, width in widths.items()
    }


def test_no_figure_moves_a_row_in_any_block(tmp_path: Path) -> None:
    """The same entities twice, their figures counting up in one window and down in the other:
    every block, version rows included, prints its rows in the same order in both, the fixed
    order. Guard: every block has at least 2 rows, both plugins' skills are split, and the
    figures are permuted (the kinds' outputs rise down the block in one window and fall in the
    other)."""
    plan_critic, task_learnings = _id("plan-critic"), _id("task-learnings")
    orchestrate = _id("orchestrate")
    rising = _tokens(tmp_path / "up", *_ranked_window(iter(range(1, 1000)).__next__))
    falling = _tokens(
        tmp_path / "down", *_ranked_window(iter(range(1000, 0, -1)).__next__)
    )
    split = ["1.0.0", "2.0.0", "mixed", "version not recorded"]

    assert _keys(rising) == {
        "By thread and model": [["main", "m-a"], ["main", "m-b"], ["agent", "m-a"]],
        "Skill spans": [
            [plan_critic, "whole window"],
            *(["", version] for version in split),
            [task_learnings, "whole window"],
            *(["", version] for version in split),
            [orchestrate, "whole window"],
            ["", "0.1.0"],
            ["", "0.2.0"],
            ["", "version not recorded"],
        ],
        "Workflow kinds": [["alpha-kind"], ["beta-kind"]],
        "Tasks": [["one-task"], ["two-task"]],
    }
    assert _keys(falling) == _keys(rising)
    up, down = _block(rising, "Workflow kinds"), _block(falling, "Workflow kinds")
    assert int(up[1][2]) < int(up[2][2])
    assert int(down[1][2]) > int(down[2][2])


# The block table's key headers and columns: the only headers the part may print, whose only sums
# are fresh input and output, each named so.
_ALLOWED_HEADERS = frozenset(
    (
        *_MODEL_HEADER,
        *_SPLIT_HEADER,
        *_KIND_HEADER,
        *_TASK_HEADER,
    )
)
_MONEY = re.compile(
    r"[$€£¥]|\b(?:usd|eur|gbp|dollars?|euros?|cents?|prices?|costs?|money)\b",
    re.IGNORECASE,
)


def _header_problems(part: Sequence[str]) -> tuple[list[str], int]:
    """Each header cell outside the allowed set and each currency sign or word in `part`, and
    how many table headers were read."""
    problems: list[str] = []
    headers = 0
    for line, below in itertools.pairwise(part):
        if line.startswith("|") and below.startswith("|---"):
            headers += 1
            problems.extend(
                cell for cell in _cells(line) if cell not in _ALLOWED_HEADERS
            )
    problems.extend(found.group(0) for line in part for found in _MONEY.finditer(line))
    return problems, headers


def test_every_header_is_a_named_column_and_no_line_names_money(tmp_path: Path) -> None:
    """The part of the mixed window: each of its four table headers holds only the block table's
    key headers and columns, so its only sums are fresh input and output, and no line holds a
    currency sign or word. Guard, fired first: a planted block with a `total` column and a `$`
    cell fails the check."""
    planted = [
        "**Tasks**",
        "",
        "| task | total | output |",
        "|---|---|---|",
        "| a-task | 12 | $3 |",
    ]
    assert _header_problems(planted) == (["total", "$"], 1)

    assert _header_problems(_tokens(tmp_path, *_mixed_window())) == ([], 4)


def _leaks(lines: Sequence[str], forbidden: Sequence[str]) -> list[str]:
    text = "\n".join(lines)
    return [item for item in forbidden if item in text]


def test_the_part_prints_no_session_id_and_no_path(tmp_path: Path) -> None:
    """The part of the mixed window, written under a folder whose path is known: none of its
    four session ids and nothing of that path appears. Guard, fired first: a planted line holding
    one of the session ids is caught."""
    records = _mixed_window()
    forbidden = [str(record["session"]) for record in records]
    forbidden += [str(tmp_path), tmp_path.name]
    assert len(set(forbidden)) == 6
    assert _leaks([f"{forbidden[0]} ran here"], forbidden) == [forbidden[0]]

    assert _leaks(_tokens(tmp_path, *records), forbidden) == []


def _under_the_blocks(part: Sequence[str]) -> list[str]:
    """The lines after the part's last table line, blank lines left out."""
    last = max(place for place, line in enumerate(part) if line.startswith("|"))
    return [line for line in part[last + 1 :] if line]


def test_each_fixed_line_prints_once_under_the_blocks_the_version_line_beside_a_version_row(
    tmp_path: Path,
) -> None:
    """The window of plan-critic on two Core versions, and the mixed window: under the blocks,
    each of the six fixed lines prints once in both, and the version line only in the first,
    where a version row prints. Guard: the first window prints a version column and the second
    none."""
    versioned = _tokens(tmp_path / "versions", *_two_core_versions())
    mixed = _tokens(tmp_path / "mixed", *_mixed_window())
    always = [f"- {line}" for line in FIXED_LINES]
    assert len(always) == 6
    assert _block(versioned, "Skill spans")[0] == _SPLIT_HEADER
    assert _block(mixed, "Skill spans")[0] == _SPAN_HEADER

    assert _under_the_blocks(versioned) == [*always, f"- {VERSION_LINE}"]
    assert _under_the_blocks(mixed) == always
    for part in (versioned, mixed):
        assert all(part.count(line) == 1 for line in _under_the_blocks(part))
