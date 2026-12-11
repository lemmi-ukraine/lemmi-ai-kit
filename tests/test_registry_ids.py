"""Registry ids, aliases, the retired table and the name lookup (assets/manifest.toml).

Synthetic manifests are plain dicts handed to `registry_from_data`; skill folders and CLI
subcommands are plain sets. Every check that can fail is fired at a planted positive in
this file (the "fail" rows), and every positive has a control that passes from the same
base dict with one change.
"""

import tomllib
from datetime import date, datetime
from typing import cast

import pytest

from lemmi_ai_kit.cli import _build_parser  # pyright: ignore[reportPrivateUsage]
from lemmi_ai_kit.manifest import (
    PACK_PLUGIN_NAMES,
    PACKS,
    CommandEntry,
    Kind,
    ManifestError,
    assets_root,
    available_packs,
    check_commands_against_cli,
    check_skill_folders,
    load_manifest,
    registry_from_data,
    repository_root,
    shipped_skill_dirs,
)

UNKNOWN_NAME = "zzsent-unknown-skill"


# --- synthetic manifests ---------------------------------------------------------------------


def _skill_row(
    name: str, row_id: str, aliases: list[str] | None = None
) -> dict[str, object]:
    return {
        "name": name,
        "id": row_id,
        "aliases": [] if aliases is None else aliases,
        "profile": "core",
        "invocation": "user",
        "summary": f"{name} summary",
    }


def _command_row(name: str, row_id: str) -> dict[str, object]:
    return {"name": name, "id": row_id, "aliases": []}


def _retired_row(
    name: str,
    kind: str,
    row_id: str,
    retired: object,
    replaced_by: str | None = None,
) -> dict[str, object]:
    row: dict[str, object] = {
        "id": row_id,
        "name": name,
        "kind": kind,
        "retired": retired,
    }
    if replaced_by is not None:
        row["replaced_by"] = replaced_by
    return row


def _base() -> dict[str, object]:
    """A manifest valid in every row: ids and aliases disjoint, one retired row with a
    date and a live replacement. Every test varies one thing of a fresh copy. The
    replacement (delta-skill) is a row no test varies, so changing alpha-skill or
    beta-skill never breaks the retired row's link."""
    return {
        "skills": [
            _skill_row("alpha-skill", "LAK-S001"),
            _skill_row("beta-skill", "LAK-S002", ["old-beta"]),
            _skill_row("delta-skill", "LAK-S004"),
        ],
        "commands": [_command_row("alpha", "LAK-C001")],
        "retired": [
            _retired_row("gamma-skill", "skill", "LAK-S003", "2026-01-01", "LAK-S004")
        ],
    }


def _rows(data: dict[str, object], table: str) -> list[dict[str, object]]:
    return cast(list[dict[str, object]], data[table])


def _fails(data: dict[str, object]) -> str:
    """The ManifestError message of a manifest that must be rejected."""
    with pytest.raises(ManifestError) as info:
        registry_from_data(data)
    return str(info.value)


def _offence_lines(message: str) -> list[str]:
    """The offence lines of a registry error: its header line is dropped."""
    return message.splitlines()[1:]


# --- the real repository ---------------------------------------------------------------------


def _cli_subcommands() -> set[str]:
    """The subcommands the CLI declares: the choices of its subparsers action."""
    for action in _build_parser()._actions:  # pyright: ignore[reportPrivateUsage]
        choices = cast("dict[str, object] | None", getattr(action, "choices", None))
        if choices:
            return set(choices)
    raise AssertionError(
        "the CLI parser declares no subcommands -- the probe is broken"
    )


def _globbed_skill_folders() -> set[str]:
    """A second instrument for the skill folders: every plugins/*/skills/*/SKILL.md, with
    the scaffold seed plugins/_template/ left out."""
    root = repository_root()
    return {
        path.parent.name
        for path in root.glob("plugins/*/skills/*/SKILL.md")
        if path.relative_to(root).parts[1] != "_template"
    }


def test_tc01_real_manifest_matches_real_skill_folders_and_cli_subcommands() -> None:
    """TC-01 (repository): every skill folder and every CLI subcommand has a live row, and
    every live row has a folder or a subcommand."""
    registry = load_manifest().registry
    folders = set(shipped_skill_dirs())
    globbed = _globbed_skill_folders()
    subcommands = _cli_subcommands()
    sizes = f"{len(folders)} skill folders, {len(subcommands)} subcommands"

    # Guard: a scan that saw nothing would pass every comparison below.
    assert folders, f"no skill folder found ({sizes})"
    assert subcommands, f"no subcommand found ({sizes})"
    assert globbed == folders, (
        f"the glob and shipped_skill_dirs() disagree: {len(globbed)} vs {len(folders)}"
        f" folders; only in glob {sorted(globbed - folders)}, only in shipped"
        f" {sorted(folders - globbed)}"
    )

    skill_names = {row.name for row in registry.skills}
    command_names = {row.name for row in registry.commands}
    assert not folders - skill_names, (
        f"folders without a live row: {sorted(folders - skill_names)} ({sizes})"
    )
    assert not subcommands - command_names, (
        f"subcommands without a live row: {sorted(subcommands - command_names)} ({sizes})"
    )
    assert not skill_names - folders, (
        f"skill rows without a folder: {sorted(skill_names - folders)} ({sizes})"
    )
    assert not command_names - subcommands, (
        f"command rows without a subcommand: {sorted(command_names - subcommands)} ({sizes})"
    )
    assert len(registry.commands) == len(subcommands), (
        f"{len(registry.commands)} command rows for {len(subcommands)} subcommands"
    )

    # The checks themselves, on the real data: they pass, and each fails on a planted
    # extra folder or subcommand (the positive control for the zero above).
    check_skill_folders(skill_names, folders)
    check_commands_against_cli(registry.commands, subcommands)
    with pytest.raises(ManifestError, match="zzsent-planted-folder"):
        check_skill_folders(skill_names, folders | {"zzsent-planted-folder"})
    with pytest.raises(ManifestError, match="zzsent-planted-command"):
        check_commands_against_cli(
            registry.commands, subcommands | {"zzsent-planted-command"}
        )


def test_the_real_manifest_gives_every_skill_and_command_an_ordered_unique_id() -> None:
    """The real files: skill ids are LAK-S + 3 digits, unique, LAK-S001.. in file order;
    command ids are LAK-C001..; the loader and an independent TOML parse agree on counts."""
    manifest = load_manifest()
    registry = manifest.registry
    with (assets_root() / "manifest.toml").open("rb") as fh:
        raw = tomllib.load(fh)
    raw_skill_names = [row["name"] for row in cast(list[dict[str, str]], raw["skills"])]
    raw_command_names = [
        row["name"] for row in cast(list[dict[str, str]], raw["commands"])
    ]
    skill_ids = [row.id for row in registry.skills]
    command_ids = [row.id for row in registry.commands]
    counts = (
        f"{len(skill_ids)} skill ids ({len(set(skill_ids))} distinct) from"
        f" {len(raw_skill_names)} rows, {len(command_ids)} command ids"
        f" ({len(set(command_ids))} distinct) from {len(raw_command_names)} rows"
    )

    assert skill_ids and command_ids, f"nothing loaded: {counts}"
    assert [row.name for row in registry.skills] == raw_skill_names, counts
    assert [row.name for row in registry.commands] == raw_command_names, counts
    assert len(set(skill_ids)) == len(skill_ids), counts
    assert skill_ids == [f"LAK-S{n:03d}" for n in range(1, len(skill_ids) + 1)], counts
    assert command_ids == [f"LAK-C{n:03d}" for n in range(1, len(command_ids) + 1)], (
        counts
    )
    assert len(registry.retired) == len(cast(list[object], raw.get("retired", []))), (
        counts
    )
    # Manifest.skills keeps its meaning (the installed packs' skills): a subset of the
    # registry's rows, carrying the same ids.
    by_name = {row.name: row for row in registry.skills}
    assert manifest.skills, counts
    assert all(by_name[s.name] == s for s in manifest.skills), counts
    assert len(manifest.skills) <= len(registry.skills), counts


def test_tc10_lookup_maps_every_known_name_and_rejects_an_unknown_one() -> None:
    """TC-10 (repository, first half): on the real manifest every live name, alias and
    retired name, bare and with the prefix of every pack in PACKS, gives its row's id."""
    registry = load_manifest().registry
    prefixes = ("", *(f"{PACK_PLUGIN_NAMES[pack]}:" for pack in PACKS))
    installed = available_packs()
    compared = 0
    foreign_prefix_hits = 0
    for row in registry.skills:
        for known in (row.name, *row.aliases):
            for prefix in prefixes:
                hit = registry.lookup(prefix + known, "skill")
                compared += 1
                assert hit is not None, f"no hit for skill {prefix + known!r}"
                assert (hit.id, hit.name, hit.retired) == (row.id, row.name, False)
                if prefix and prefix != f"{PACK_PLUGIN_NAMES[row.pack]}:":
                    foreign_prefix_hits += 1
    for command in registry.commands:
        for known in (command.name, *command.aliases):
            for prefix in prefixes:
                hit = registry.lookup(prefix + known, "command")
                compared += 1
                assert hit is not None, f"no hit for command {prefix + known!r}"
                assert (hit.id, hit.name, hit.retired) == (
                    command.id,
                    command.name,
                    False,
                )
    for entry in registry.retired:
        for prefix in prefixes:
            hit = registry.lookup(prefix + entry.name, entry.kind)
            compared += 1
            assert hit is not None, f"no hit for retired {entry.kind} {entry.name!r}"
            assert (hit.id, hit.name, hit.retired) == (entry.id, entry.name, True)

    assert compared > len(registry.skills), (
        f"{compared} names compared for {len(registry.skills)} skill rows"
    )
    # The prefix of a pack that is not the row's own, and of every pack in PACKS whether
    # or not it is installed here, maps: lookup reads no filesystem.
    assert foreign_prefix_hits > 0, (
        f"no foreign-pack prefix compared ({compared} names, installed {installed})"
    )
    for prefix in prefixes:
        assert registry.lookup(prefix + UNKNOWN_NAME, "skill") is None
        assert registry.lookup(prefix + UNKNOWN_NAME, "command") is None
    # The comparison against the session extractor's own name lookup is a later task's
    # (the usage feature's extractor task); it is not repeated here.


# --- TC-02, TC-03: folders and subcommands ----------------------------------------------------


def test_tc02_a_skill_folder_without_a_row_fails_naming_the_folder() -> None:
    """TC-02 (function): rows alpha-skill, beta-skill; folders add gamma-skill: fails
    naming gamma-skill; without it, passes; a row without a folder fails naming the row."""
    listed = {"alpha-skill", "beta-skill"}
    folders = {"alpha-skill", "beta-skill", "gamma-skill"}

    with pytest.raises(ManifestError) as info:
        check_skill_folders(listed, folders)
    assert str(info.value) == (
        "manifest.toml out of sync with plugin skill dirs:"
        " unlisted dirs [gamma-skill], stale entries [-]"
    )

    check_skill_folders(listed, folders - {"gamma-skill"})  # the control: passes

    with pytest.raises(ManifestError) as stale:
        check_skill_folders(listed, {"alpha-skill"})
    assert str(stale.value) == (
        "manifest.toml out of sync with plugin skill dirs:"
        " unlisted dirs [-], stale entries [beta-skill]"
    )


def test_tc03_a_subcommand_without_a_row_and_a_row_without_a_subcommand_fail() -> None:
    """TC-03 (function): subcommands alpha, beta with a row for alpha only fails naming
    beta; a row gamma with no subcommand fails naming gamma; a matching pair passes."""
    alpha = CommandEntry("alpha", "LAK-C001", ())
    beta = CommandEntry("beta", "LAK-C002", ())
    gamma = CommandEntry("gamma", "LAK-C003", ())

    check_commands_against_cli([alpha, beta], {"alpha", "beta"})  # the control: passes

    with pytest.raises(ManifestError) as missing_row:
        check_commands_against_cli([alpha], {"alpha", "beta"})
    assert "beta" in str(missing_row.value)
    assert "alpha" not in str(missing_row.value)

    with pytest.raises(ManifestError) as extra_row:
        check_commands_against_cli([alpha, beta, gamma], {"alpha", "beta"})
    assert "gamma" in str(extra_row.value)
    assert "LAK-C003" in str(extra_row.value)
    assert "beta" not in str(extra_row.value)


def test_ex_a_subcommand_with_two_live_rows_fails_naming_both_rows() -> None:
    """EX-01 (function): `exactly one live row` per subcommand: two rows for alpha fail
    naming both ids; one row passes."""
    first = CommandEntry("alpha", "LAK-C001", ())
    second = CommandEntry("alpha", "LAK-C002", ())

    check_commands_against_cli([first], {"alpha"})  # the control: passes
    with pytest.raises(ManifestError) as info:
        check_commands_against_cli([first, second], {"alpha"})
    assert "LAK-C001" in str(info.value)
    assert "LAK-C002" in str(info.value)


# --- TC-04 to TC-08: ids, collisions and aliases ----------------------------------------------


def test_tc04_the_id_shape_and_the_aliases_list_are_enforced_per_row() -> None:
    """TC-04 (function): LAK-S007 on a skill row and LAK-C012 on a command row pass; the
    seven fail rows (LAK-S07, LAK-S0007, LAK-X007, LAK-C007 on a skill row, lak-s007, no
    id, no aliases key) and a few more fail, each naming its row and no other."""
    passing = _base()
    _rows(passing, "skills")[0]["id"] = "LAK-S007"
    _rows(passing, "commands")[0]["id"] = "LAK-C012"
    registry = registry_from_data(passing)
    assert [row.id for row in registry.skills] == ["LAK-S007", "LAK-S002", "LAK-S004"]
    assert [row.id for row in registry.commands] == ["LAK-C012"]

    bad_ids = ("LAK-S07", "LAK-S0007", "LAK-X007", "LAK-C007", "lak-s007", "LAK-S007 ")
    for bad in bad_ids:
        data = _base()
        _rows(data, "skills")[0]["id"] = bad
        message = _fails(data)
        assert "alpha-skill" in message, f"{bad!r}: the row is not named: {message}"
        assert repr(bad) in message, f"{bad!r} not quoted: {message}"
        assert "beta-skill" not in message, f"{bad!r}: another row named: {message}"
        assert len(_offence_lines(message)) == 1, f"{bad!r}: {message}"

    for table, row_name, bad in (
        ("commands", "alpha", "LAK-S012"),
        ("commands", "alpha", "LAK-C0012"),
    ):
        data = _base()
        _rows(data, table)[0]["id"] = bad
        message = _fails(data)
        assert row_name in message and bad in message, f"{bad!r}: {message}"

    no_id = _base()
    del _rows(no_id, "skills")[0]["id"]
    message = _fails(no_id)
    assert "alpha-skill" in message and "no id" in message, message
    assert "beta-skill" not in message, message

    no_aliases = _base()
    del _rows(no_aliases, "skills")[0]["aliases"]
    message = _fails(no_aliases)
    assert "alpha-skill" in message and "aliases" in message, message
    assert "beta-skill" not in message, message

    no_command_aliases = _base()
    del _rows(no_command_aliases, "commands")[0]["aliases"]
    message = _fails(no_command_aliases)
    assert "alpha" in message and "aliases" in message, message


def test_tc05_two_live_rows_with_one_id_fail_naming_both_rows() -> None:
    """TC-05 (function): two live rows with id LAK-S001 fail naming both rows."""
    registry_from_data(_base())  # the control (TC-08's base): passes
    data = _base()
    _rows(data, "skills")[1]["id"] = "LAK-S001"
    message = _fails(data)
    assert "alpha-skill" in message and "beta-skill" in message, message
    assert "LAK-S001" in message, message
    assert len(_offence_lines(message)) == 1, message


def test_tc06_a_live_row_taking_a_retired_id_fails_naming_both_rows() -> None:
    """TC-06 (function): a [[retired]] row LAK-S003 and a live row taking LAK-S003 fail
    naming both rows."""
    registry_from_data(_base())  # the control: passes
    data = _base()
    _rows(data, "skills")[1]["id"] = "LAK-S003"
    message = _fails(data)
    assert "beta-skill" in message and "gamma-skill" in message, message
    assert "LAK-S003" in message, message
    assert len(_offence_lines(message)) == 1, message


def test_tc07_a_name_that_is_another_entitys_alias_fails_naming_both_rows() -> None:
    """TC-07 (function): beta-skill lists alias alpha-skill while alpha-skill is a live
    row: fails naming both rows."""
    registry_from_data(_base())  # the control: passes
    data = _base()
    _rows(data, "skills")[1]["aliases"] = ["old-beta", "alpha-skill"]
    message = _fails(data)
    assert "alpha-skill" in message and "beta-skill" in message, message
    assert len(_offence_lines(message)) == 1, message


def test_ex_a_skill_alias_that_is_a_command_name_fails_naming_both_rows() -> None:
    """EX-02 (function): UC-04 step 5 reads `another entity`, any kind: a skill alias equal
    to a live command's name fails naming both."""
    data = _base()
    _rows(data, "skills")[1]["aliases"] = ["old-beta", "alpha"]
    message = _fails(data)
    assert "beta-skill" in message and "command 'alpha'" in message, message


def test_tc08_the_valid_base_passes_with_its_rows_intact() -> None:
    """TC-08 (function): disjoint live ids and aliases plus a retired row with a date and
    a replacement pass, and nothing is lost in parsing (the negative control of TC-05..07)."""
    registry = registry_from_data(_base())
    assert [(s.name, s.id, s.aliases) for s in registry.skills] == [
        ("alpha-skill", "LAK-S001", ()),
        ("beta-skill", "LAK-S002", ("old-beta",)),
        ("delta-skill", "LAK-S004", ()),
    ]
    assert [(c.name, c.id, c.aliases) for c in registry.commands] == [
        ("alpha", "LAK-C001", ())
    ]
    assert [
        (r.id, r.name, r.kind, r.retired, r.replaced_by) for r in registry.retired
    ] == [("LAK-S003", "gamma-skill", "skill", "2026-01-01", "LAK-S004")]


# --- extra offences ---------------------------------------------------------------------------


def test_ex_an_alias_claimed_by_two_entities_of_one_kind_fails_naming_both() -> None:
    """EX-03 (function): two skills claiming alias old-name make the lookup ambiguous."""
    control = _base()
    _rows(control, "skills")[0]["aliases"] = ["old-name"]
    registry_from_data(control)  # one claimant: passes

    data = _base()
    _rows(data, "skills")[0]["aliases"] = ["old-name"]
    _rows(data, "skills")[1]["aliases"] = ["old-name"]
    message = _fails(data)
    assert "old-name" in message, message
    assert "alpha-skill" in message and "beta-skill" in message, message

    # The same alias on a skill and on a command is not ambiguous: lookup takes a kind.
    other_kind = _base()
    _rows(other_kind, "skills")[0]["aliases"] = ["old-name"]
    _rows(other_kind, "commands")[0]["aliases"] = ["old-name"]
    registry = registry_from_data(other_kind)
    skill_hit = registry.lookup("old-name", "skill")
    command_hit = registry.lookup("old-name", "command")
    assert skill_hit is not None and skill_hit.id == "LAK-S001"
    assert command_hit is not None and command_hit.id == "LAK-C001"


def test_ex_a_retired_row_whose_kind_and_id_letter_disagree_fails() -> None:
    """EX-04 (function): a retired command whose id is LAK-S003 fails naming the row; an
    unknown kind fails too."""
    registry_from_data(_base())  # the control: passes
    data = _base()
    _rows(data, "retired")[0]["kind"] = "command"
    message = _fails(data)
    assert "gamma-skill" in message and "LAK-S003" in message, message

    unknown = _base()
    _rows(unknown, "retired")[0]["kind"] = "widget"
    message = _fails(unknown)
    assert "gamma-skill" in message and "widget" in message, message


def test_ex_a_replaced_by_that_is_not_a_live_id_fails_naming_the_row() -> None:
    """EX-05 (function): replaced_by must be a live id: an unknown id and the retired row's
    own id both fail naming the row; TC-08's live replacement passes."""
    for bad in ("LAK-S099", "LAK-S003"):
        data = _base()
        _rows(data, "retired")[0]["replaced_by"] = bad
        message = _fails(data)
        assert "gamma-skill" in message and bad in message, f"{bad}: {message}"
        assert len(_offence_lines(message)) == 1, f"{bad}: {message}"
    without = _base()
    del _rows(without, "retired")[0]["replaced_by"]
    assert registry_from_data(without).retired[0].replaced_by is None


def test_ex_an_absent_retired_key_and_an_empty_one_are_zero_rows() -> None:
    """EX-06 (function): no `retired` key and `retired = []` both load with zero retired
    rows (TOML cannot write an empty array of tables); the base has one."""
    assert len(registry_from_data(_base()).retired) == 1  # the control

    absent = _base()
    del absent["retired"]
    assert registry_from_data(absent).retired == ()

    empty = _base()
    empty["retired"] = []
    assert registry_from_data(empty).retired == ()

    not_a_table = _base()
    not_a_table["retired"] = "LAK-S003"
    with pytest.raises(ManifestError, match="retired must be an array of tables"):
        registry_from_data(not_a_table)


def test_ex_the_retired_date_must_be_an_iso_date() -> None:
    """EX-07 (function): a text date, or TOML's own date, passes; a bad day, a short form
    and a date-time fail naming the row."""
    text = _base()
    _rows(text, "retired")[0]["retired"] = "2026-12-31"
    assert registry_from_data(text).retired[0].retired == "2026-12-31"

    native = _base()
    _rows(native, "retired")[0]["retired"] = date(2026, 2, 3)
    assert registry_from_data(native).retired[0].retired == "2026-02-03"

    for bad in ("2026-13-45", "26-1-1", "20260101", datetime(2026, 1, 1, 12, 0), None):
        data = _base()
        _rows(data, "retired")[0]["retired"] = bad
        message = _fails(data)
        assert "gamma-skill" in message and "ISO date" in message, f"{bad!r}: {message}"


def test_ex_every_offence_is_collected_into_one_error_on_its_own_line() -> None:
    """EX-08 (function): three offences in three rows give one ManifestError with three
    offence lines, each naming its row."""
    data = _base()
    _rows(data, "skills")[0]["id"] = "LAK-S07"
    del _rows(data, "skills")[1]["aliases"]
    _rows(data, "retired")[0]["replaced_by"] = "LAK-S099"
    message = _fails(data)
    lines = _offence_lines(message)
    assert len(lines) == 3, message
    assert sum("alpha-skill" in line for line in lines) == 1, message
    assert sum("beta-skill" in line for line in lines) == 1, message
    assert sum("gamma-skill" in line for line in lines) == 1, message


def test_ex_the_existing_row_errors_keep_their_words() -> None:
    """EX-09 (function): the errors load_manifest() raised before the registry existed are
    unchanged, word for word."""
    cases: list[tuple[dict[str, object], str]] = []

    no_skills = _base()
    no_skills["skills"] = []
    cases.append((no_skills, "manifest.toml must contain a non-empty [[skills]] list"))

    no_name = _base()
    del _rows(no_name, "skills")[0]["name"]
    cases.append(
        (
            no_name,
            "skill entry without a valid name: " + repr(_rows(no_name, "skills")[0]),
        )
    )

    bad_profile = _base()
    _rows(bad_profile, "skills")[0]["profile"] = "nope"
    cases.append((bad_profile, "skill alpha-skill: unknown profile 'nope'"))

    bad_invocation = _base()
    _rows(bad_invocation, "skills")[0]["invocation"] = "nope"
    cases.append((bad_invocation, "skill alpha-skill: unknown invocation 'nope'"))

    no_summary = _base()
    del _rows(no_summary, "skills")[0]["summary"]
    cases.append((no_summary, "skill alpha-skill: missing summary"))

    for data, expected in cases:
        assert _fails(data) == expected


# --- the lookup -------------------------------------------------------------------------------


def test_tc09_lookup_maps_a_name_an_alias_and_a_prefixed_alias_to_one_id() -> None:
    """TC-09 (function): beta-skill with aliases ["old-beta"]: lookup of beta-skill,
    old-beta and lemmi-ai-kit-core:old-beta all give beta-skill's id."""
    registry = registry_from_data(_base())
    for asked in ("beta-skill", "old-beta", "lemmi-ai-kit-core:old-beta"):
        hit = registry.lookup(asked, "skill")
        assert hit is not None, f"{asked!r}: no hit"
        assert (hit.id, hit.name, hit.retired) == ("LAK-S002", "beta-skill", False), (
            asked
        )

    # A pack whose plugin holds none of this registry's rows still strips: lookup reads no
    # filesystem and asks no pack whether it is installed.
    python_prefixed = registry.lookup("lemmi-ai-kit-python:alpha-skill", "skill")
    assert python_prefixed is not None and python_prefixed.id == "LAK-S001"

    retired = registry.lookup("gamma-skill", "skill")
    assert retired is not None
    assert (retired.id, retired.name, retired.retired) == (
        "LAK-S003",
        "gamma-skill",
        True,
    )


def test_tc09_lookup_is_exact_and_scoped_to_one_kind() -> None:
    """TC-09 (function, negatives): an unknown name, a wrong case, a second prefix, an
    unknown prefix, a wrong kind and an empty name all give None."""
    registry = registry_from_data(_base())
    cases: tuple[tuple[str, Kind], ...] = (
        (UNKNOWN_NAME, "skill"),
        ("Beta-Skill", "skill"),
        ("lemmi-ai-kit-core:lemmi-ai-kit-core:beta-skill", "skill"),
        ("not-a-plugin:beta-skill", "skill"),
        ("lemmi-ai-kit-core:", "skill"),
        ("beta-skill", "command"),
        ("alpha", "skill"),
        ("", "skill"),
    )
    for asked, kind in cases:
        assert registry.lookup(asked, kind) is None, f"{asked!r} as {kind}"


def test_ex_a_live_name_beats_a_live_alias_beats_a_retired_name() -> None:
    """EX-10 (function): when one text is a retired name, an alias and a live name, the live
    name's row answers; with no live name, the alias's row does."""
    data = _base()
    _rows(data, "skills")[0]["aliases"] = ["shared"]
    _rows(data, "retired")[0]["name"] = "shared"
    registry = registry_from_data(data)
    hit = registry.lookup("shared", "skill")
    assert hit is not None and (hit.id, hit.retired) == ("LAK-S001", False)

    live_name = _base()
    _rows(live_name, "retired")[0]["name"] = "beta-skill"
    live_hit = registry_from_data(live_name).lookup("beta-skill", "skill")
    assert live_hit is not None and (live_hit.id, live_hit.retired) == (
        "LAK-S002",
        False,
    )


def test_ex_a_registry_is_a_value_and_lookup_does_not_change_it() -> None:
    """EX-11 (function): the registry is frozen data: a second lookup of one name gives an
    equal hit, and two loads of one dict give equal registries."""
    registry = registry_from_data(_base())
    assert registry.lookup("old-beta", "skill") == registry.lookup("old-beta", "skill")
    assert registry == registry_from_data(_base())
