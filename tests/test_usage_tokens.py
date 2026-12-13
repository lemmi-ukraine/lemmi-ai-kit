"""Reading the token figures of one usage-ledger record (`lemmi_ai_kit.usage_tokens`).

WHAT KEEPS IT HONEST. Every record is built by the ledger's own `session_record`, so the ledger's
gate judges each one: a record it refuses raises there and could never reach the reader. Skills
are the shipped registry's (`load_manifest().registry`, never patched), named by name; the one
case about a retired name passes the reader a registry of the shipped rows plus one retired row.
Each expected figure is counted by hand from the record the case builds and written out whole,
never taken from the reader. Session ids, model keys, kind names and versions are synthetic.
"""

from __future__ import annotations

import datetime
import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from test_usage_ledger import _extractor  # pyright: ignore[reportPrivateUsage]

from lemmi_ai_kit.manifest import Registry, RetiredEntry, load_manifest
from lemmi_ai_kit.usage_ledger import (
    LedgerRecord,
    RecordError,
    ledger_path,
    read_ledger,
    record_problem,
    session_record,
)
from lemmi_ai_kit.usage_report import Folder, build_model
from lemmi_ai_kit.usage_tokens import (
    QUANTITIES,
    THREADS,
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
) -> LedgerRecord:
    """A measured `session` record holding `counts`, built and judged by the ledger's gate."""
    return session_record(
        session=session,
        slug="token-task",
        event="close",
        date=_DAY,
        at=at,
        measured=True,
        kit="0.0.0-test",
        cc=["9.9.1"],
        counts=counts,
        not_counted={},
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
    the figures by thread and model left out, 1 not read; the record still has figures and its
    span figures are kept. (c) A Core entry of `loadVersions` that is a list of counts: left out,
    1 not read, so Core has no version recorded; the other plugin's versions and the figures by
    thread and model kept."""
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
    return [
        # Left out whole and counted once.
        ("tokens a list of counts", {"tokens": [1, 2]}, one),
        (
            "a thread capture never writes beside a valid one",
            {
                "tokens": {
                    "main": {"m-a": {"input": 1}},
                    "subagent": {"m-a": {"input": 2}},
                }
            },
            one,
        ),
        ("a thread holding a count", {"tokens": {"main": 3}}, one),
        ("a model holding a list", {"tokens": {"main": {"m-a": [1, 2]}}}, one),
        (
            "a quantity holding an object",
            {"tokens": {"main": {"m-a": {"input": {"part": 1}}}}},
            one,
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
    but capture never writes reads as no figure of that entity and 1 not read, two plugins' as 2;
    the shapes capture writes, or that carry no figure of another shape, count nothing. A 0 or an
    empty list where capture writes an object is such a shape, never an absent figure, and so is
    a span-figure list one shorter or one longer than the spans; an explicit 0 in figures reads 0;
    a kind entry that is not an object is no kind. Every case's record passes the gate
    (`session_record` raises otherwise)."""
    cases = _each_entity_cases(_id("plan-critic"))
    assert len(cases) == 37
    wrong = {
        name: (got, expected)
        for name, counts, expected in cases
        if (got := _read(_record(counts))) != expected
    }
    assert wrong == {}
    assert sum(expected.not_read for _, _, expected in cases) == 23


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
