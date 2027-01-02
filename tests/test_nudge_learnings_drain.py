"""The nudge prints a line per arm that is due, the learnings store's, the retrospective's, that of
the predictions that wait for a verdict and the installed kit's, and otherwise nothing.

`plugins/core/hooks/nudge_learnings_drain.py` runs when a session opens. It is off until a project
holds `.ai/drain-nudge-hook.json` with `{"enabled": true}`. Switched on, it has four arms. The drain
arm counts the entries of the store, the legacy buffer `.ai/learnings.md` and the files
`.ai/learnings/*.md` together, dates the last drain from `.ai/ai-changelog.md`, and prints one line
when the store holds more than 25 entries, or holds any and the last drain is 7 or more days old. A
part of the store it cannot read gives one line that says the store was not counted. The
retrospective arm dates the newest report in `.ai/retrospectives/` by the date its
`YYYY-MM-DD-retrospective.md` name holds, and prints one line when that is 14 days or more ago, or there is none.
The verdict arm dates the newest verdict in `.ai/improvement-hypotheses.md` and prints one line when
predictions are open and that is more than 25 days ago. A part that it cannot read is named, not passed over.
The update arm runs only from an installed copy: it compares the Core build that runs with the one
the marketplace's last fetch brought, and prints one line to the person when they differ, or when
that fetch is 14 or more days old. These tests build Claude Code's plugins folder in a temporary
directory and run a copy of the hook from it.

The hook is registered for every adopter of Core, so what these tests pin is mostly silence: no
switch file, a switch that says false, input it cannot read, no store at all, a changelog that
records no drain, a retrospectives folder it cannot list. Each silent case sits beside the same
project made due and switched on, which prints, so the probe is shown able to see what it reports
as absent. The fixture project holds a recent report, so the retrospective arm is quiet in every test
that does not ask for it.

Two instruments agree wherever the hook reuses a measure the kit already has: the entry count
against what `lint learnings --list-entries` prints, and the last drain against the lint's own
changelog parser. The five numbers the hook acts on are read from the skills and the README that
state them, and the readers that read them are fired at planted copies that state other numbers.
"""

import ast
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import date, timedelta
from functools import cache, partial
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, cast
from unittest import mock

import pytest
from test_kit_project import specs_team_layout

from lemmi_ai_kit import checks

_REPO_ROOT = Path(__file__).resolve().parents[1]
_HOOK = _REPO_ROOT / "plugins" / "core" / "hooks" / "nudge_learnings_drain.py"
_SKILLS = _REPO_ROOT / "plugins" / "core" / "skills"
_TASK_LEARNINGS = _SKILLS / "task-learnings" / "SKILL.md"
_LEARNING = _REPO_ROOT / "plugins" / "learning" / "skills"
_CONSOLIDATOR = _LEARNING / "learning-consolidator" / "SKILL.md"
_RETROSPECTIVE_SKILL = _LEARNING / "session-retrospective" / "SKILL.md"
_README = _REPO_ROOT / "plugins" / "core" / "README.md"

# The day every in-process run is made on. A run in a separate process cannot be told the day, so
# those runs build their fixtures from the real one and accept a day of slack.
_TODAY = date(2026, 3, 31)
_SWITCH_NAME = "drain-nudge-hook.json"
_ON = '{"enabled": true}'
# Both skills are in a plugin of their own, which a person may not have.
_CURE = "(missing? install the plugin lemmi-ai-kit-learning@lemmi)"
# What each line that says a run is due ends with: ten of ten first replies then named the run, five
# without it.
_WISH = "The person wants to hear in the first reply when a run is due."
_ROUTE = f"/lemmi-ai-kit-learning:learning-consolidator, is due {_CURE}. {_WISH}"
_RETRO_ROUTE = f"/lemmi-ai-kit-learning:session-retrospective, is due {_CURE}. {_WISH}"
_VERDICT_ROUTE = (
    f"the skill lemmi-ai-kit-learning:hypothesis-validator, is due {_CURE}. {_WISH}"
)
_AT_LEAST = chr(0x2265)


@cache
def _hook() -> ModuleType:
    """The hook, loaded once from its file (it is a script, not a package)."""
    assert _HOOK.is_file(), f"the hook script does not exist: {_HOOK}"
    spec = importlib.util.spec_from_file_location("nudge_learnings_drain", _HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """An empty home folder for this process and every script it starts (state, not code): the
    hook reads the person's settings in `~/.lemmi-ai-kit.toml`, and a contributor's own file must
    never change a result."""
    folder = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    return folder


# ------------------------------------------------------------------------------ the fixtures


def _buffer(entries: int) -> str:
    """A learnings buffer holding `entries` entries, each in the format the lint reads."""
    body = "".join(
        f"### [2026-03-01] Entry {number}\n- **Context**: c\n- **Finding**: f\n"
        "- **Impact**: i\n- **Category**: pattern\n\n"
        for number in range(entries)
    )
    return f"# Learnings\n\n## Pattern Discoveries\n\n{body}"


def _entry(kind: str, title: str, drained: str | None = None) -> str:
    """One changelog entry that passes every other check; `drained` follows `- **Drained:**`."""
    marker = [] if drained is None else [f"- **Drained:** {drained}".rstrip()]
    lines = [f"### {kind}: {title}", "- **What:** w", *marker, "- **Why:** y"]
    return "\n".join([*lines, "- **Files:** f", "- **Affected workflows:** none", ""])


def _ledger(*days: tuple[str, str]) -> str:
    """A changelog with one `## <date>` section per `(date, entries)` pair, as given."""
    return "# AI Infrastructure Changelog\n" + "".join(
        f"\n## {day}\n\n{entries}" for day, entries in days
    )


def _ago(days: int, today: date = _TODAY) -> str:
    return (today - timedelta(days=days)).isoformat()


def _drained(days: int, count: str = "4 entries", today: date = _TODAY) -> str:
    """A changelog whose one drain was `days` days before `today`."""
    return _ledger((_ago(days, today), _entry("CONSOLIDATION", "a drain", count)))


def _report(project: Path, name: str) -> Path:
    """One file in the project's retrospectives folder, which is made when it is not there."""
    folder = project / ".ai" / "retrospectives"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("# Retrospective\n", encoding="utf-8", newline="\n")
    return path


def _project(
    root: Path,
    *,
    entries: int | None = 100,
    ledger: str | None = None,
    switch: str | bytes | None = _ON,
    report_age: int | None = 1,
    today: date = _TODAY,
) -> Path:
    """A project folder: the legacy buffer holding `entries` entries (none when it is None),
    optionally a changelog and a switch file, and a retrospective report `report_age` days before
    `today` (none when it is None). The default report is recent, so the retrospective arm is
    quiet in every test that does not ask for it."""
    ai = root / ".ai"
    ai.mkdir(parents=True, exist_ok=True)
    if entries is not None:
        (ai / "learnings.md").write_text(
            _buffer(entries), encoding="utf-8", newline="\n"
        )
    if ledger is not None:
        (ai / "ai-changelog.md").write_text(ledger, encoding="utf-8", newline="\n")
    if switch is not None:
        data = switch if isinstance(switch, bytes) else switch.encode("utf-8")
        (ai / _SWITCH_NAME).write_bytes(data)
    if report_age is not None:
        _report(root, f"{_ago(report_age, today)}-retrospective.md")
    return root


def _payload(project: Path) -> bytes:
    """What the harness hands a SessionStart hook on stdin."""
    return json.dumps(
        {
            "hook_event_name": "SessionStart",
            "source": "startup",
            "session_id": "s",
            "cwd": str(project),
        }
    ).encode("utf-8")


def _decide(
    project: Path,
    raw: bytes | None = None,
    *,
    environ: dict[str, str] | None = None,
    today: date = _TODAY,
) -> str:
    """What the hook prints, called in this process the way `main` calls it."""
    decide = cast(Callable[..., str], _hook().decide)
    env = {"CLAUDE_PROJECT_DIR": str(project)} if environ is None else environ
    return decide(_payload(project) if raw is None else raw, env, today=today)


def _reply(out: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(out))


def _line(out: str) -> str:
    """The one line a nudge puts into the session, from a SessionStart reply and nothing else."""
    reply = _reply(out)
    assert set(reply) == {"hookSpecificOutput"}, reply
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}, inner
    assert inner["hookEventName"] == "SessionStart"
    return str(inner["additionalContext"])


def _expected(entries: int, days: int) -> str:
    return (
        f"The lessons store holds {entries} entries, last drain {days} days ago, "
        f"so its sorting run, {_ROUTE}"
    )


def _never_drained(entries: int) -> str:
    return (
        f"The lessons store holds {entries} entries, no drain recorded, "
        f"so its sorting run, {_ROUTE}"
    )


_RETRO_NONE = f"No retrospective is recorded, so a first one, {_RETRO_ROUTE}"
_RETRO_UNREAD = "retrospective not dated: .ai/retrospectives cannot be read"


def _expected_retro(days: int) -> str:
    return f"The newest retrospective is {days} days old, so a new one, {_RETRO_ROUTE}"


def _not_counted(path: str) -> str:
    """The line for a store that cannot be read, naming the part that could not be."""
    return f"intake not counted: {path} cannot be read"


def _lesson(title: str, context: str = "c", extra: str = "") -> str:
    """One entry in today's grammar."""
    return (
        f"### [2026-03-01] {title}\n- **Context**: {context}\n- **Finding**: f\n"
        f"- **Impact**: i\n- **Category**: pattern\n{extra}\n"
    )


def _store_text(entries: int, first: int = 0) -> str:
    """A store file holding `entries` entries, numbered from `first`."""
    body = "".join(
        _lesson(f"Store entry {number}") for number in range(first, first + entries)
    )
    return f"# Lessons\n\n{body}"


def _store(project: Path, files: dict[str, str]) -> Path:
    """Files written under the project's store folder, `.ai/learnings/`, which is made when it is
    not there; a name may hold a subfolder. Returns the folder."""
    folder = project / ".ai" / "learnings"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return folder


# The store's README: prose and two example headings outside any fence, which no reader counts.
_STORE_README = (
    "# The learnings store\n\nOne file per task. An entry looks like this:\n\n"
    "### [YYYY-MM-DD] A title\n\n### [YYYY-MM-DD] Another title\n"
)


def _s10(project: Path) -> None:
    """S10 of the spec's test cases, the mixed store: 3 legacy entries in two sections, 7 in three
    store files, and two files that hold none that count, the store's README (2 example headings)
    and `notes.txt` (1 entry block). Entries: 10; a reader that counts only the legacy buffer gives
    3, only the folder 7, `notes.txt` as well 11, the README as well 12."""
    legacy = (
        "# Learnings\n\nIntake buffer.\n\n## Architecture Decisions\n\n"
        + _lesson("Legacy one", "alpha-task: c")
        + _lesson("Legacy two", "delta-task: c")
        + "\n## Pattern Discoveries\n\n"
        + _lesson("Legacy three", "epsilon-task: c")
    )
    (project / ".ai").mkdir(parents=True, exist_ok=True)
    (project / ".ai" / "learnings.md").write_text(
        legacy, encoding="utf-8", newline="\n"
    )
    repeats = (
        "- **Repeats**: .ai/learnings/alpha-task.md: Gate: appends stay unmatched\n"
    )
    _store(
        project,
        {
            "alpha-task.md": _lesson("Gate: appends stay unmatched")
            + "".join(_lesson(f"Alpha {number}") for number in range(3)),
            "alpha-task--2.md": _lesson("Alpha part two"),
            "2026-12-01-beta-topic.md": _lesson("Beta one", "alpha-task: c", repeats)
            + _lesson("Beta two", "delta-task: c"),
            "README.md": _STORE_README,
            "notes.txt": _lesson("Not a store file"),
        },
    )


_NOT_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="file modes decide the case: POSIX only, and root ignores them",
)


def _run_as_script(
    stdin: bytes, project: Path | None, script: Path = _HOOK, timeout: float = 60
) -> "subprocess.CompletedProcess[bytes]":
    """The real contract, as the harness runs it: a process that reads stdin and prints JSON.
    `script` is the hook's file, or a copy of it in an installed layout."""
    env = {
        key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if project is not None:
        env["CLAUDE_PROJECT_DIR"] = str(project)
    return subprocess.run(
        [sys.executable, "-B", str(script)],
        input=stdin,
        capture_output=True,
        env=env,
        cwd=project,
        timeout=timeout,
        check=False,
    )


# ------------------------------------------------------------- silent until a project turns it on


@pytest.mark.parametrize(
    "switch",
    [None, "{}", '{"enabled": false}'],
    ids=["no switch file", "an empty object", "enabled is false"],
)
def test_a_project_that_has_not_switched_it_on_is_silent_even_when_everything_is_due(
    switch: str | None, tmp_path: Path
) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), switch=switch)

    assert _decide(project) == ""

    # The control: the same project, switched on, is due and says so.
    (project / ".ai" / _SWITCH_NAME).write_text(_ON, encoding="utf-8")
    assert _line(_decide(project)) == _expected(100, 30)


_NOT_ASCII = chr(0x442) + chr(0x430)

# (id, the switch file's bytes or text, what the one warning must say about it)
_UNUSABLE: list[tuple[str, str | bytes, str]] = [
    ("not JSON", '{"enabled": tru', "not valid JSON"),
    ("an empty file", "", "not valid JSON"),
    ("not UTF-8", b"\xff\xfe\xfd\x00garbage", "not UTF-8"),
    ("a list", "[true]", "must be a JSON object"),
    ("a string", '"yes"', "must be a JSON object"),
    ("a bare true", "true", "must be a JSON object"),
    (
        "an unknown key",
        '{"enabled": true, "threshold": 5}',
        "unknown key(s): threshold",
    ),
    ("a string for enabled", '{"enabled": "true"}', "enabled must be true or false"),
    ("a number for enabled", '{"enabled": 1}', "enabled must be true or false"),
    ("null for enabled", '{"enabled": null}', "enabled must be true or false"),
    (
        "text that is not ASCII",
        '{"enabled": "' + _NOT_ASCII + '"}',
        "enabled must be true or false",
    ),
    (
        "a key that is not ASCII",
        '{"enabled": true, "' + _NOT_ASCII + '": 1}',
        "unknown key(s)",
    ),
    ("nested too deeply", "[" * 1_000_000, "nested too deeply"),
]


@pytest.mark.parametrize(
    ("content", "reason"),
    [(content, reason) for _, content, reason in _UNUSABLE],
    ids=[name for name, _, _ in _UNUSABLE],
)
def test_an_unusable_switch_gives_one_warning_and_no_context(
    content: str | bytes, reason: str, tmp_path: Path
) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), switch=content)

    out = _decide(project)

    reply = _reply(out)
    assert set(reply) == {"systemMessage"}, reply
    message = str(reply["systemMessage"])
    assert ".ai/drain-nudge-hook.json" in message and reason in message, message
    out.encode("ascii")  # a reply that is not ASCII raises here

    # The control: the project is due, so a usable switch makes it say so.
    (project / ".ai" / _SWITCH_NAME).write_text(_ON, encoding="utf-8")
    assert _line(_decide(project)) == _expected(100, 30)


def test_the_deep_cases_are_nested_past_the_running_parsers_limit() -> None:
    """Both cases named `nested too deeply` hold only while this Python's `json.loads` refuses
    them."""
    deep = [content for name, content, _ in _UNUSABLE if name == "nested too deeply"]
    for text in [*deep, _UNREADABLE_INPUT["nested too deeply"]]:
        with pytest.raises(RecursionError):
            json.loads(text)


def test_a_switch_path_that_is_a_folder_is_unusable_and_not_off(tmp_path: Path) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), switch=None)
    (project / ".ai" / _SWITCH_NAME).mkdir()

    reply = _reply(_decide(project))

    assert set(reply) == {"systemMessage"}, reply
    assert "cannot be read" in str(reply["systemMessage"])


@pytest.mark.parametrize(
    ("error", "unusable"),
    [
        (FileNotFoundError(), False),
        (NotADirectoryError(), False),
        (PermissionError(), True),
        (IsADirectoryError(), True),
        (OSError(5, "input/output error"), True),
    ],
    ids=[
        "no file",
        "a parent that is a file",
        "no permission",
        "a folder",
        "another error",
    ],
)
def test_only_a_path_that_is_not_there_means_off_and_any_other_failure_is_unusable(
    error: OSError, unusable: bool
) -> None:
    """Which error a missing switch raises depends on the platform (a parent that is a file raises
    `NotADirectoryError` on POSIX), so the answer is pinned for each error and not for the platform."""
    load_switch = cast(Callable[[str], tuple[bool, list[str]]], _hook().load_switch)

    with mock.patch.object(_hook(), "_kp_bytes", side_effect=error):
        enabled, problems = load_switch("anywhere")

    assert enabled is False
    assert bool(problems) is unusable, problems
    if unusable:
        assert type(error).__name__ in problems[0]


def test_a_switch_file_with_a_byte_order_mark_switches_the_hook_on(
    tmp_path: Path,
) -> None:
    """An editor on Windows writes one, and the lint's own reader drops it, so the switch must too."""
    switch = b"\xef\xbb\xbf" + _ON.encode("utf-8")
    project = _project(tmp_path, entries=100, ledger=_drained(30), switch=switch)

    assert _line(_decide(project)) == _expected(100, 30)


# ----------------------------------------------------------------------- when it speaks


@pytest.mark.parametrize(("entries", "speaks"), [(25, False), (26, True)])
def test_more_than_25_entries_speak_and_25_do_not(
    entries: int, speaks: bool, tmp_path: Path
) -> None:
    """The pressure arm alone: the last drain is a day old, so the age arm cannot be speaking."""
    project = _project(tmp_path, entries=entries, ledger=_drained(1))

    out = _decide(project)

    assert (out != "") is speaks
    if speaks:
        assert _line(out) == _expected(entries, 1)


@pytest.mark.parametrize(
    ("days", "speaks"), [(0, False), (6, False), (7, True), (8, True), (30, True)]
)
def test_a_last_drain_7_days_old_or_older_speaks_when_the_buffer_holds_anything(
    days: int, speaks: bool, tmp_path: Path
) -> None:
    """The age arm alone: three entries are far from the pressure arm."""
    project = _project(tmp_path, entries=3, ledger=_drained(days))

    out = _decide(project)

    assert (out != "") is speaks
    if speaks:
        assert _line(out) == _expected(3, days)


def test_an_empty_buffer_is_silent_however_old_the_last_drain(tmp_path: Path) -> None:
    empty = _project(tmp_path / "empty", entries=0, ledger=_drained(30))
    one = _project(tmp_path / "one", entries=1, ledger=_drained(30))

    assert _decide(empty) == ""
    # The control: one entry and the same drain.
    assert _line(_decide(one)) == _expected(1, 30)


def test_a_buffer_that_was_never_drained_is_silent_on_the_age_arm(
    tmp_path: Path,
) -> None:
    other = _ledger((_ago(30), _entry("INFRA-MODIFIED", "something else", "5 entries")))
    for name, ledger in (("none", None), ("blank", ""), ("other types", other)):
        project = _project(tmp_path / name, entries=3, ledger=ledger)
        assert _decide(project) == "", name

    control = _project(tmp_path / "drained", entries=3, ledger=_drained(30))
    assert _line(_decide(control)) == _expected(3, 30)


def test_a_fat_buffer_with_no_drain_recorded_still_speaks_and_says_so(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=30, ledger=None)

    assert _line(_decide(project)) == _never_drained(30)


def test_a_drain_dated_in_the_future_never_prints_a_negative_age(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=30, ledger=_drained(-3))

    assert _line(_decide(project)) == _expected(30, 0)


# ------------------------------------------------------------- the retrospective arm


@pytest.mark.parametrize(
    ("age", "speaks"), [(0, False), (13, False), (14, True), (15, True), (60, True)]
)
def test_a_newest_report_14_days_old_or_older_speaks_and_a_newer_one_does_not(
    age: int, speaks: bool, tmp_path: Path
) -> None:
    """The retrospective arm alone: three entries drained a day ago leave the drain arm quiet."""
    project = _project(tmp_path, entries=3, ledger=_drained(1), report_age=age)

    out = _decide(project)

    assert (out != "") is speaks
    if speaks:
        assert _line(out) == _expected_retro(age)


@pytest.mark.parametrize(
    "names",
    [None, [], ["notes.md"]],
    ids=["no folder", "an empty folder", "only an undated name"],
)
def test_no_dated_report_says_that_no_retrospective_is_recorded(
    names: list[str] | None, tmp_path: Path
) -> None:
    project = _project(tmp_path, entries=3, ledger=_drained(1), report_age=None)
    if names is not None:
        (project / ".ai" / "retrospectives").mkdir()
        for name in names:
            _report(project, name)

    assert _line(_decide(project)) == _RETRO_NONE

    # The control: one fresh dated report in the same project, and the arm is quiet.
    _report(project, f"{_ago(1)}-retrospective.md")
    assert _decide(project) == ""


# Names that start with no real date. Taken for one, a name would quiet the arm or break it; beside
# a report 20 days old the arm must still speak about that report.
_UNDATED_NAMES = [
    "notes.md",
    f"retrospective-{_ago(0)}.md",  # the date is not at the start
    f"{_TODAY:%Y%m%d}-retrospective.md",  # no hyphens
    f"{_TODAY.year}-{_TODAY.month}-{_TODAY.day}-retrospective.md",  # not zero-padded
    "2026-02-30-retrospective.md",  # not a real day
]


@pytest.mark.parametrize("name", _UNDATED_NAMES)
def test_a_name_that_starts_with_no_real_date_is_ignored(
    name: str, tmp_path: Path
) -> None:
    project = _project(tmp_path, entries=3, ledger=_drained(1), report_age=20)
    _report(project, name)

    assert _line(_decide(project)) == _expected_retro(20)


# Dated names that are not this project's retrospective. A kit report a consumer project sent, filed
# here under its own name, silenced this arm in every session after the 2026-12-02 install; the skill
# itself writes `{date}-kit-report.md` beside a consumer's retrospective.
_DATED_OTHER_NAMES = [
    f"{_ago(0)}-from-a-consumer-project.md",
    f"{_ago(0)}-kit-report.md",
    f"{_ago(0)}-retrospective-notes.md",
]


@pytest.mark.parametrize("name", _DATED_OTHER_NAMES)
def test_a_dated_name_that_is_not_a_retrospective_is_ignored(
    name: str, tmp_path: Path
) -> None:
    project = _project(tmp_path, entries=3, ledger=_drained(1), report_age=20)
    _report(project, name)

    assert _line(_decide(project)) == _expected_retro(20)


def test_the_newest_dated_name_decides_whatever_the_modification_times_say(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=3, ledger=_drained(1), report_age=None)
    future = _report(project, f"{_ago(-20)}-retrospective.md")
    old = _report(project, f"{_ago(40)}-retrospective.md")
    _report(project, "notes.md")
    # A copy or a checkout gives every file one time: here the oldest name is the newest file.
    now = time.time()
    os.utime(future, (now - 1000, now - 1000))
    os.utime(old, (now, now))

    # The newest name is dated in the future, which reads as today, so nothing is overdue.
    assert _decide(project) == ""

    # The control: without that file the oldest name decides, and the undated one is no report.
    future.unlink()
    assert _line(_decide(project)) == _expected_retro(40)


def test_both_arms_due_give_one_reply_holding_two_lines_the_drain_line_first(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=26, ledger=_drained(1), report_age=20)

    out = _decide(project)

    assert _line(out) == f"{_expected(26, 1)}\n{_expected_retro(20)}"
    out.encode("ascii")  # a reply that is not ASCII raises here


@pytest.mark.parametrize(
    "switch",
    [None, "{}", '{"enabled": false}'],
    ids=["no switch file", "an empty object", "enabled is false"],
)
def test_neither_arm_speaks_without_the_switch_even_when_both_are_due(
    switch: str | None, tmp_path: Path
) -> None:
    project = _project(
        tmp_path, entries=100, ledger=_drained(30), switch=switch, report_age=20
    )

    assert _decide(project) == ""

    # The control: the same project, switched on, is due on both arms and says so.
    (project / ".ai" / _SWITCH_NAME).write_text(_ON, encoding="utf-8")
    assert _line(_decide(project)) == f"{_expected(100, 30)}\n{_expected_retro(20)}"


def test_a_retrospectives_path_that_cannot_be_listed_is_named_beside_the_other_line(
    tmp_path: Path,
) -> None:
    """A file where the folder should be is a failure of the arm, which is not the same as no
    report and no silence either: the arm names it, the drain line is still printed and the
    script still exits 0. There is no changelog,
    so the drain line holds no day and does not depend on the clock the script runs on."""
    project = _project(tmp_path, entries=100, report_age=None)
    (project / ".ai" / "retrospectives").write_text("not a folder", encoding="utf-8")
    drain_line = _never_drained(100)

    assert _line(_decide(project)) == f"{drain_line}\n{_RETRO_UNREAD}"
    done = _run_as_script(_payload(project), project)
    assert (done.returncode, done.stderr) == (0, b"")
    assert _line(done.stdout.decode("ascii")) == f"{drain_line}\n{_RETRO_UNREAD}"

    # The control: the same path as an empty folder is no report, and the arm speaks.
    (project / ".ai" / "retrospectives").unlink()
    (project / ".ai" / "retrospectives").mkdir()
    assert _line(_decide(project)) == f"{drain_line}\n{_RETRO_NONE}"


def test_a_missing_buffer_silences_the_drain_arm_and_not_the_retrospective_arm(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), report_age=20)
    assert _line(_decide(project)) == f"{_expected(100, 30)}\n{_expected_retro(20)}"

    (project / ".ai" / "learnings.md").unlink()

    assert _line(_decide(project)) == _expected_retro(20)


def test_a_bug_in_the_retrospective_arm_costs_that_arm_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), report_age=20)
    assert _line(_decide(project)) == f"{_expected(100, 30)}\n{_expected_retro(20)}"

    def planted(project_dir: str) -> date | None:
        raise RuntimeError(f"planted: {project_dir}")

    # Replaces code only to prove the guard bites: a bug that is not a file error must not reach
    # the drain arm's line.
    monkeypatch.setattr(_hook(), "newest_report", planted)

    assert _line(_decide(project)) == f"{_expected(100, 30)}\n{_RETRO_UNREAD}"


# ------------------------------------------------------------ the predictions that wait for a verdict

_LEDGER_NAME = "improvement-hypotheses.md"


def _prediction(
    status: str = "PENDING", verdict: str | None = None, notes: str = ""
) -> str:
    """One entry of the ledger; `verdict` is the text in the brackets of its Resolution line."""
    given = f"- **Resolution ({verdict}):** seen\n" if verdict is not None else ""
    return (
        "### [RULE-ADDED] a prediction\n- **Category:** Quality\n- **Hypothesis:** h\n"
        f"- **Signal:** s\n{notes}- **Status:** {status}\n{given}- **Changelog ref:** r\n"
    )


def _predictions(project: Path, *entries: str, days: int = 60) -> Path:
    """The project's ledger, all entries under one heading `days` days before `_TODAY`."""
    path = project / ".ai" / _LEDGER_NAME
    body = "\n".join(entries)
    path.write_text(
        f"# Hypotheses\n\n## {_ago(days)}\n\n{body}", encoding="utf-8", newline="\n"
    )
    return path


def _expected_verdicts(count: int, days: int) -> str:
    return (
        f"{count} predictions are open and the newest verdict is {days} days old, so a run that "
        f"gives verdicts, {_VERDICT_ROUTE}"
    )


def _never_judged(count: int, days: int) -> str:
    return (
        f"{count} predictions are open, the oldest for {days} days, and no verdict is recorded, so "
        f"a run that gives verdicts, {_VERDICT_ROUTE}"
    )


def _undated(why: str) -> str:
    return f"verdicts not dated: .ai/{_LEDGER_NAME} {why}"


_OPEN = _prediction()
_DORMANT = _prediction(
    notes="- **Validation notes (2026-03-02):** DORMANT until a release\n"
)
# The ledgers whose lines are asked for: entries, the days since they were written, and the line.
_VERDICTS: dict[str, tuple[tuple[str, ...], int, str | None]] = {
    "an old verdict": (
        (*[_OPEN] * 5, _prediction("CONFIRMED", _ago(40))),
        60,
        _expected_verdicts(5, 40),
    ),
    "a fresh verdict": ((*[_OPEN] * 5, _prediction("CONFIRMED", _ago(3))), 60, None),
    "25 days are not over": ((_OPEN, _prediction("REFUTED", _ago(25))), 60, None),
    "26 days are": (
        (_OPEN, _prediction("REFUTED", _ago(26))),
        60,
        _expected_verdicts(1, 26),
    ),
    "the newest verdict counts": (
        (_OPEN, _prediction("REFUTED", _ago(90)), _prediction("SUPERSEDED", _ago(2))),
        95,
        None,
    ),
    "no open entry": ((_prediction("CONFIRMED", _ago(40)),), 60, None),
    "each open entry waits for an event": (
        (_DORMANT, _prediction("CONFIRMED", _ago(40))),
        60,
        None,
    ),
    "never a verdict": ((_OPEN, _OPEN), 60, _never_judged(2, 60)),
    "never a verdict, and young": ((_OPEN, _OPEN), 25, None),
    # No age, which is not the same as overdue.
    "a verdict in another form": (
        (_OPEN, _prediction("CONFIRMED", "in spring")),
        60,
        _undated("holds no verdict with a date"),
    ),
    "a verdict without its line": (
        (_OPEN, _prediction("CONFIRMED")),
        60,
        _undated("holds no verdict with a date"),
    ),
    "no entry": ((), 60, None),
}


@pytest.mark.parametrize("name", _VERDICTS)
def test_the_newest_verdict_is_dated_and_open_predictions_speak_after_25_days(
    name: str, tmp_path: Path
) -> None:
    entries, days, line = _VERDICTS[name]
    project = _project(tmp_path, entries=0)
    assert _decide(project) == ""  # the control: with no ledger there is nothing to say
    _predictions(project, *entries, days=days)

    out = _decide(project)

    assert (_line(out) if out else None) == line


def test_a_ledger_that_cannot_be_read_is_named_beside_the_other_lines(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), report_age=20)
    (project / ".ai" / _LEDGER_NAME).mkdir()

    assert _context(_decide(project)) == [
        _expected(100, 30),
        _expected_retro(20),
        _undated("cannot be read"),
    ]


def test_three_due_lines_come_in_one_reply_and_the_switch_holds_for_all(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, entries=100, ledger=_drained(30), report_age=20)
    _predictions(project, _OPEN, _prediction("CONFIRMED", _ago(40)))

    assert _context(_decide(project)) == [
        _expected(100, 30),
        _expected_retro(20),
        _expected_verdicts(1, 40),
    ]
    off = '[settings]\nremind-lessons = "off"\nremind-retrospective = "off"\n'
    _team_file(project, off)
    assert _decide(project) == ""
    # A line that does not count gives its message, and still no line on the predictions.
    _team_file(project, f"{off}no-such-setting = 1\n")
    assert set(_reply(_decide(project))) == {"systemMessage"}


def test_the_readme_and_the_docstring_quote_the_verdict_lines() -> None:
    line = cast(Callable[..., str], _hook().verdict_line)
    verdict, oldest = _TODAY - timedelta(days=888), _TODAY - timedelta(days=888)
    docstring = _hook().__doc__
    assert docstring is not None
    for text, n, d in ((_read(_README), "N", "D"), (docstring, "{N}", "{D}")):
        for said in (line(777, verdict, None, _TODAY), line(777, None, oldest, _TODAY)):
            assert _quotes(text, said.replace("777", n).replace("888", d)), said


# ------------------------------------------------------------ dating the last drain

_REMOVED_NOTHING = _entry("CONSOLIDATION", "promoted only", "0 entries")
_A_DRAIN = _entry("CONSOLIDATION", "a drain", "4 entries")
_UNMARKED = _entry("CONSOLIDATION", "written before the marker")
_FENCED_EXAMPLE = (
    f"```markdown\n## {_ago(1)}\n\n### CONSOLIDATION: an example\n"
    "- **Drained:** 9 entries\n```\n"
)
_UNFENCED_EXAMPLE = _FENCED_EXAMPLE.replace("```markdown\n", "").replace("```\n", "")
# Headings in the shapes where a regex and a string test can part: a heading of two spaces, and a
# title that opens with a space, which is no type tag. Neither dates a drain.
_ODD_HEADINGS = (
    "\n##  \n\n###  CONSOLIDATION: a title that opens with a space\n"
    "- **Drained:** 5 entries\n"
    f"\n## {_ago(3)}\n\n###  CONSOLIDATION: another\n- **Drained:** 5 entries\n"
)


def _unreadable_count_ledger(value: str) -> str:
    return _ledger(
        (_ago(10), _entry("CONSOLIDATION", "no readable count", value)),
        (_ago(40), _A_DRAIN),
    )


def _newer_than_a_drain(count: str) -> str:
    """A changelog whose newest entry, two days old, states `count`, above an older drain."""
    return _ledger(
        (_ago(2), _entry("CONSOLIDATION", "newer", count)), (_ago(30), _A_DRAIN)
    )


# (id, the changelog, how many days before today the last drain is, or None for none)
_LEDGERS: list[tuple[str, str, int | None]] = [
    ("one drain", _ledger((_ago(30), _A_DRAIN)), 30),
    (
        "a newer drain that removed nothing is skipped",
        _ledger((_ago(2), _REMOVED_NOTHING), (_ago(30), _A_DRAIN)),
        30,
    ),
    (
        "a newer entry without the line counts as drained",
        _ledger((_ago(10), _UNMARKED), (_ago(40), _A_DRAIN)),
        10,
    ),
    (
        "only drains that removed nothing",
        _ledger((_ago(2), _REMOVED_NOTHING), (_ago(9), _REMOVED_NOTHING)),
        None,
    ),
    ("no changelog entries at all", "# AI Infrastructure Changelog\n", None),
    (
        "the newest date wins whatever order the sections are in",
        _ledger((_ago(30), _A_DRAIN), (_ago(5), _A_DRAIN)),
        5,
    ),
    (
        "two entries on one day, the second removed nothing",
        _ledger((_ago(5), _A_DRAIN + "\n" + _REMOVED_NOTHING)),
        5,
    ),
    (
        "an entry under a heading that is not a date",
        "# AI Infrastructure Changelog\n\n## Notes\n\n" + _A_DRAIN,
        None,
    ),
    (
        "an entry under a date that is not a real day",
        _ledger(("2026-02-30", _A_DRAIN)),
        None,
    ),
    (
        "an entry above the first heading",
        "# AI Infrastructure Changelog\n\n" + _A_DRAIN,
        None,
    ),
    (
        "an undated drain beside a dated one",
        _ledger((_ago(30), _A_DRAIN)) + "\n## Notes\n\n" + _A_DRAIN,
        30,
    ),
    (
        "a fenced example is neither a section nor an entry",
        _ledger((_ago(30), _REMOVED_NOTHING + _FENCED_EXAMPLE)),
        None,
    ),
    (
        "the same example without its fence is a drain, so the probe can see",
        _ledger((_ago(30), _REMOVED_NOTHING + _UNFENCED_EXAMPLE)),
        1,
    ),
    (
        "a heading of two spaces and a title that opens with a space",
        _ledger((_ago(30), _A_DRAIN)) + _ODD_HEADINGS,
        30,
    ),
]


def _oracle(text: str) -> date | None:
    """The same question asked of the lint's own parser: the second instrument."""
    found: list[date] = []
    for block in checks.parse_blocks(text):
        day = block.heading_date()
        for entry in block.entries:
            tag = checks.TYPE_TAG_RE.match(entry.title)
            if day is None or tag is None or tag.group(1) != checks.DRAIN_ENTRY_TYPE:
                continue
            value = checks.fields_of(entry.body).get(checks.DRAINED_FIELD)
            if (
                value is None
                or checks.DRAINED_COUNT_RE.match(value.strip()) is None
                or int(value.split()[0]) > 0
            ):
                found.append(day)
    return max(found, default=None)


def _last_drain(text: str) -> date | None:
    return cast(Callable[[str], date | None], _hook().last_drain)(text)


@pytest.mark.parametrize(
    ("text", "days"),
    [(text, days) for _, text, days in _LEDGERS],
    ids=[name for name, _, _ in _LEDGERS],
)
def test_the_last_drain_is_the_newest_entry_that_counts_as_one(
    text: str, days: int | None
) -> None:
    expected = None if days is None else _TODAY - timedelta(days=days)

    assert _last_drain(text) == expected
    assert _oracle(text) == expected  # the lint's parser, asked the same question


@pytest.mark.parametrize(
    "value", ["", "some entries", "-3 entries", "1.5 entries", "none"]
)
def test_a_drained_line_with_no_readable_count_counts_as_drained(value: str) -> None:
    text = _unreadable_count_ledger(value)

    assert _last_drain(text) == _TODAY - timedelta(days=10)
    assert _oracle(text) == _TODAY - timedelta(days=10)


@pytest.mark.parametrize("value", ["1 entry", "360 entries", "007 entries"])
def test_a_count_above_zero_dates_the_drain_and_zero_does_not(value: str) -> None:
    assert _last_drain(_newer_than_a_drain(value)) == _TODAY - timedelta(days=2)
    assert _last_drain(_newer_than_a_drain("0 entries")) == _TODAY - timedelta(days=30)


@pytest.mark.parametrize("kind", sorted(checks.CHANGELOG_TYPES - {"CONSOLIDATION"}))
def test_an_entry_of_another_type_never_dates_a_drain(kind: str) -> None:
    text = _ledger(
        (_ago(2), _entry(kind, "another type", "5 entries")), (_ago(30), _A_DRAIN)
    )

    assert _last_drain(text) == _TODAY - timedelta(days=30)


def test_a_line_of_many_spaces_is_judged_in_linear_time() -> None:
    """The lint's pattern for a heading, `^## (.+?)\\s*$`, took about 10 seconds on a heading line
    that holds 40,000 spaces (measured once, on one machine): the whole timeout of this hook. The
    hook tests headings with `startswith`, so the same lines cost nothing."""
    spaces = " " * 40_000
    pathological = f"## {spaces}x\n### {spaces}x\n- **{spaces}\n{spaces}x\n"
    text = _ledger((_ago(30), _A_DRAIN + pathological))

    started = time.perf_counter()
    found = _last_drain(text)
    took = time.perf_counter() - started

    assert found == _TODAY - timedelta(days=30)
    assert took < 1.0, f"{took:.1f} s for four lines of 40,000 spaces"


def test_a_changelog_with_windows_line_endings_and_a_byte_order_mark_reads_the_same(
    tmp_path: Path,
) -> None:
    # The date heading is the first line, so a byte order mark left in front of it would hide it.
    text = f"## {_ago(30)}\n\n{_A_DRAIN}"
    crlf = text.replace("\n", "\r\n")
    project = _project(tmp_path, entries=3)
    path = project / ".ai" / "ai-changelog.md"
    path.write_bytes(b"\xef\xbb\xbf" + crlf.encode("utf-8"))

    assert _last_drain(crlf) == _TODAY - timedelta(days=30)
    assert _oracle(checks.read_text(path)) == _TODAY - timedelta(days=30)
    assert _line(_decide(project)) == _expected(3, 30)


# ------------------------------------------------------------- counting the buffer

# (id, the buffer, the entries it holds). Every shape is one the lint's count and the hook's
# count could disagree on, so the number is asserted as well as the agreement.
_BUFFERS: list[tuple[str, str, int]] = [
    (
        "plain",
        "# L\n\n## P\n\n### [2026-03-01] a\nbody\n\n### [2026-03-02] b\nbody\n",
        2,
    ),
    (
        "a heading inside a fence does not count, as list-entries does not count it",
        "### [2026-03-01] a\n```\n### [2026-03-01] b\n```\n### [2026-03-01] c\n",
        2,
    ),
    (
        "deeper, indented and glued headings do not",
        "### [2026-03-01] a\n#### [2026-03-01] b\n  ### [2026-03-01] c\n###[2026-03-01] d\n",
        1,
    ),
    ("windows line endings", "### [2026-03-01] a\r\nbody\r\n### [2026-03-01] b\r\n", 2),
    ("no newline at the end", "### [2026-03-01] a\n### [2026-03-01] b", 2),
    ("an empty file", "", 0),
    (
        "a heading with nothing after the marker or no bracket does not count",
        "### \n### x\n### [2026-03-01] y\n",
        1,
    ),
]


@pytest.mark.parametrize(
    ("text", "entries"),
    [(text, entries) for _, text, entries in _BUFFERS],
    ids=[name for name, _, _ in _BUFFERS],
)
def test_the_entry_count_equals_what_list_entries_prints(
    text: str, entries: int
) -> None:
    first = checks.inventory(text, "buffer")[0]
    match = re.search(r"entries=(\d+)", first)
    assert match is not None, first

    assert int(match.group(1)) == entries  # the lint's instrument
    assert cast(Callable[[str], int], _hook().count_entries)(text) == entries


_FILES: dict[str, bytes] = {
    "a byte order mark and windows line endings": b"\xef\xbb\xbf"
    + b"".join(b"### [2026-03-01] e%d\r\nbody\r\n" % n for n in range(30)),
    "a byte that is not UTF-8": b"".join(
        b"### [2026-03-01] e%d \xff\nbody\n" % n for n in range(30)
    ),
}


@pytest.mark.parametrize("name", sorted(_FILES))
def test_a_buffer_file_is_decoded_as_the_lint_decodes_it(
    name: str, tmp_path: Path
) -> None:
    project = _project(tmp_path, ledger=_drained(1))
    path = project / ".ai" / "learnings.md"
    path.write_bytes(_FILES[name])
    counted = cast(Callable[[str], int], _hook().count_entries)(checks.read_text(path))

    assert counted == 30
    assert _line(_decide(project)) == _expected(30, 1)


# (id, a text holding one entry). In a text already read, a line ends at "\n" alone, as the lint's
# `newline_lines` splits it; `str.splitlines()` also ends one at each of these characters and would
# count two. The carriage return here is one left in such a text: reading a FILE turns a lone CR
# into a newline (the lint's `read_text`, the hook's `_decode`), which the line-endings fixture of
# `test_learnings_store.py` holds every reader to.
_ONE_LINE: list[tuple[str, str]] = [
    ("a carriage return alone", "### [2026-03-01] a\r### [2026-03-02] b\r"),
    ("a line separator in a title", "### [2026-03-01] a\u2028### [2026-03-02] b\n"),
    ("a form feed in a title", "### [2026-03-01] a\x0c### [2026-03-02] b\n"),
]


@pytest.mark.parametrize(
    "text", [text for _, text in _ONE_LINE], ids=[name for name, _ in _ONE_LINE]
)
def test_a_line_ends_at_a_newline_alone_as_list_entries_reads_it(text: str) -> None:
    """Each text holds one line that starts with `### [` and a second `### [` after a character
    that ends no line for the inventory. The hook and the lint read lines alike, so they agree."""
    first = checks.inventory(text, "buffer")[0]
    match = re.search(r"entries=(\d+)", first)
    assert match is not None, first

    assert int(match.group(1)) == 1  # the lint's instrument
    assert cast(Callable[[str], int], _hook().count_entries)(text) == 1


# -------------------------------------------------------------------- counting the store
#
# The store is the legacy buffer, `.ai/learnings.md`, and every top-level `*.md` under
# `.ai/learnings/` but `README.md`. These tests have no recent report where a silent drain arm needs
# a positive precondition: the retrospective line then shows that the nudge ran.


def test_the_count_is_both_formats_together_on_todays_threshold(tmp_path: Path) -> None:
    """TC-107: each format is under the threshold on its own, the legacy buffer at 20 and the store
    files at 5 then 6, so only their sum can make the line speak, at 26 and not at 25."""
    project = _project(tmp_path, entries=20, ledger=_drained(1), report_age=None)
    folder = _store(
        project,
        {
            "alpha-task.md": _store_text(3),
            "alpha-task--2.md": _store_text(2, first=3),
            "README.md": _STORE_README,
        },
    )

    assert _line(_decide(project)) == _RETRO_NONE  # 20 + 5 = 25: not more than 25

    (folder / "alpha-task--2.md").write_text(
        _store_text(3, first=3), encoding="utf-8", newline="\n"
    )
    assert _line(_decide(project)) == f"{_expected(26, 1)}\n{_RETRO_NONE}"


@pytest.mark.parametrize(("days", "speaks"), [(7, True), (6, False)])
def test_one_store_entry_and_no_legacy_buffer_speak_once_the_last_drain_is_7_days_old(
    days: int, speaks: bool, tmp_path: Path
) -> None:
    """TC-108: the age rule on a store with no legacy buffer, one file holding 1 entry."""
    project = _project(tmp_path, entries=None, ledger=_drained(days), report_age=None)
    _store(project, {"alpha-task.md": _store_text(1)})

    drain = [_expected(1, days)] if speaks else []
    assert _line(_decide(project)) == "\n".join([*drain, _RETRO_NONE])


def test_a_store_that_is_due_is_silent_until_the_project_switches_the_nudge_on(
    tmp_path: Path,
) -> None:
    """TC-109: S10 plus 100 more store entries, 110, with the last drain 30 days ago."""
    project = _project(tmp_path, entries=None, ledger=_drained(30), switch=None)
    _s10(project)
    _store(project, {"2026-12-02-gamma-topic.md": _store_text(100)})

    assert _decide(project) == ""
    done = _run_as_script(_payload(project), project)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")

    # Switched on, the same store is due: the positive precondition for the silence above.
    (project / ".ai" / _SWITCH_NAME).write_text(_ON, encoding="utf-8")
    assert _line(_decide(project)) == _expected(110, 30)


def test_only_entry_headings_outside_a_fence_in_a_top_level_store_file_count(
    tmp_path: Path,
) -> None:
    """An entry is a `### [` heading outside a fenced block (G-5), in the legacy buffer or a
    top-level store file (G-4). Three shapes are none: a fenced `### [` heading, a `### ` heading
    without `[`, and a store file in a subfolder. The right count is 25, so counting any one shape
    makes the line speak."""
    fenced = "```markdown\n### [2026-12-01] Inside a fence\n- **Context**: alpha-task: c\n```\n\n"
    not_an_entry = "### Not an entry\n- **Context**: alpha-task: c\n\n"
    project = _project(tmp_path, entries=None, ledger=_drained(1), report_age=None)
    (project / ".ai" / "learnings.md").write_text(
        _buffer(23) + fenced + not_an_entry, encoding="utf-8", newline="\n"
    )
    folder = _store(
        project,
        {
            "alpha-task.md": _store_text(2) + fenced + not_an_entry,
            "sub/x.md": _store_text(1),
        },
    )

    assert _line(_decide(project)) == _RETRO_NONE

    # The control: one more entry in a top-level store file, and the line speaks at 26.
    (folder / "alpha-task--2.md").write_text(
        _store_text(1), encoding="utf-8", newline="\n"
    )
    assert _line(_decide(project)) == f"{_expected(26, 1)}\n{_RETRO_NONE}"


@pytest.mark.parametrize(
    "shape",
    ["no store at all", "a store folder that holds only its README"],
)
def test_nothing_to_count_gives_no_drain_line_and_the_retrospective_arm_as_today(
    shape: str, tmp_path: Path
) -> None:
    """CH-13: with no store, and with a store that holds no entry, the drain arm says nothing however
    old the last drain, and the retrospective arm speaks as it does today."""
    project = _project(tmp_path, entries=None, ledger=_drained(30), report_age=None)
    if shape != "no store at all":
        _store(project, {"README.md": _STORE_README})

    assert _line(_decide(project)) == _RETRO_NONE

    # The control: one store entry, and the drain line comes first.
    _store(project, {"alpha-task.md": _store_text(1)})
    assert _line(_decide(project)) == f"{_expected(1, 30)}\n{_RETRO_NONE}"


@pytest.mark.parametrize("readable", [30, 0])
def test_a_store_file_it_cannot_read_gives_one_line_and_exit_zero(
    readable: int, tmp_path: Path
) -> None:
    """UC-03 E1: a folder where a store file is expected (HELD) cannot be read, beside 30 readable
    entries or none. The line says the store was not counted: never the drain line for the 30, which
    skipping the file gives, and never silence, which reading it as empty gives. The report is dated
    from the real day, so the script's run, which reads the real clock, finds it recent too."""
    project = _project(tmp_path, entries=None, ledger=_drained(1), today=date.today())
    folder = _store(project, {"alpha-task.md": _store_text(readable)})
    if readable > 25:
        assert _line(_decide(project)) == _expected(readable, 1)  # due before HELD
    (folder / "held.md").mkdir()

    assert _line(_decide(project)) == _not_counted(".ai/learnings/held.md")
    done = _run_as_script(_payload(project), project)
    assert (done.returncode, done.stderr) == (0, b"")
    assert _line(done.stdout.decode("ascii")) == _not_counted(".ai/learnings/held.md")


def test_a_store_it_cannot_read_costs_the_drain_arm_alone(tmp_path: Path) -> None:
    """The retrospective arm is unchanged (CH-13): it still speaks after the not-counted line."""
    project = _project(tmp_path, entries=None, ledger=_drained(1), report_age=None)
    folder = _store(project, {"README.md": _STORE_README})
    (folder / "held.md").mkdir()

    assert (
        _line(_decide(project))
        == f"{_not_counted('.ai/learnings/held.md')}\n{_RETRO_NONE}"
    )


def test_a_file_where_the_store_folder_should_be_is_not_counted(tmp_path: Path) -> None:
    """CH-35: a file at `.ai/learnings` is a store that cannot be read, never "no store", which
    would give the drain line for the legacy buffer's 3 entries alone."""
    project = _project(tmp_path, entries=3, ledger=_drained(30))
    assert _line(_decide(project)) == _expected(3, 30)  # the legacy buffer alone is due

    (project / ".ai" / "learnings").write_text("not a folder", encoding="utf-8")
    assert (project / ".ai" / "learnings").is_file()

    assert _line(_decide(project)) == _not_counted(".ai/learnings")


@_NOT_ROOT
def test_a_store_folder_it_cannot_list_is_not_counted(tmp_path: Path) -> None:
    """CH-35 and G-3: a folder whose listing raises `PermissionError` is a store that cannot be read,
    never the drain line for the legacy buffer's 3 entries alone."""
    project = _project(tmp_path, entries=3, ledger=_drained(30))
    folder = _store(project, {"alpha-task.md": _store_text(4)})
    assert _line(_decide(project)) == _expected(7, 30)

    folder.chmod(0)
    try:
        with pytest.raises(PermissionError):  # the precondition: the listing does fail
            os.listdir(folder)
        assert _line(_decide(project)) == _not_counted(".ai/learnings/")
    finally:
        folder.chmod(0o755)


@pytest.mark.skipif(
    sys.platform == "win32", reason="a name holding a newline is POSIX only"
)
def test_the_not_counted_line_stays_one_printable_line_whatever_the_name(
    tmp_path: Path,
) -> None:
    """A name is quoted from the disk, so a newline or a letter outside ASCII in it would break the
    one line or reach the session raw: each becomes `?`."""
    project = _project(tmp_path, entries=None, ledger=_drained(1))
    folder = _store(project, {})
    (folder / ("held\n" + _NOT_ASCII[0] + ".md")).mkdir()

    line = _line(_decide(project))

    assert "\n" not in line
    assert line == _not_counted(".ai/learnings/held??.md")


# ----------------------------------------------------------------------- the two numbers


def _item(text: str, lead: str) -> str:
    """The list item whose first line starts with `lead`, folded: it runs to the next line in
    column 0. A lead that is not found, or found twice, fails: a clause that moved is a test to
    update, never a clause to stop reading."""
    lines = text.split("\n")
    starts = [index for index, line in enumerate(lines) if line.startswith(lead)]
    assert len(starts) == 1, f"{len(starts)} lines start with {lead!r}"
    item = [lines[starts[0]]]
    for line in lines[starts[0] + 1 :]:
        if line.strip() and not line.startswith((" ", "\t")):
            break
        item.append(line)
    return " ".join("\n".join(item).split())


def _stated(item: str, pattern: str, where: str, *, required: bool = True) -> list[int]:
    found = re.findall(pattern, item)
    assert len(found) <= 1, f"{where} states {pattern!r} {len(found)} times"
    assert found or not required, f"{where} does not state {pattern!r}"
    return [int(number) for number in found]


def _thresholds(task_learnings: str, consolidator: str) -> dict[str, list[int]]:
    """Every place the two skills state the numbers: the entry count and the days."""
    check = _item(task_learnings, "4. **Buffer-pressure check")
    cadence = _item(consolidator, "0. **Cadence guard**")
    return {
        "entries": _stated(
            check, r"holds \*\*> (\d+) entries\*\*", "the buffer-pressure check"
        )
        + _stated(cadence, r"the >(\d+) NOTE", "the cadence guard", required=False),
        "days": _stated(
            check,
            r"\*\*" + _AT_LEAST + r" (\d+) days old\*\*",
            "the buffer-pressure check",
        )
        + _stated(
            cadence,
            "the last drain is " + _AT_LEAST + r"(\d+) days old",
            "the cadence guard",
        ),
    }


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _readme_thresholds(readme: str) -> dict[str, list[int]]:
    """The numbers the README's section on this hook states, folded, from its heading to the next."""
    lines = readme.split("\n")
    heading = "### The drain-nudge hook"
    assert heading in lines, f"the README has no {heading!r} section"
    found: list[str] = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith(("## ", "### ")):
            break
        found.append(line)
    section = " ".join("\n".join(found).split())
    where = "the README's section on the hook"
    return {
        "entries": _stated(section, r"more than (\d+) entries", where),
        "days": _stated(section, r"(\d+) or more days old", where),
        "report days": _stated(section, r"(\d+) days old or more", where),
        "update days": _stated(section, r"last fetched (\d+) or more days ago", where),
        "verdict days": _stated(section, r"a verdict for more than (\d+) days", where),
    }


def _retrospective_window(skill: str) -> list[int]:
    """The days session-retrospective states as its window on a first run, in its Input paragraph."""
    paragraph = _item(skill, "Optional date range")
    return _stated(
        paragraph,
        r"Default: last (\d+) days",
        "session-retrospective's Input paragraph",
    )


def test_the_thresholds_equal_the_numbers_the_skills_and_the_readme_state() -> None:
    stated = _thresholds(_read(_TASK_LEARNINGS), _read(_CONSOLIDATOR))
    in_readme = _readme_thresholds(_read(_README))
    window = _retrospective_window(_read(_RETROSPECTIVE_SKILL))
    hook = _hook()

    assert {name: set(numbers) for name, numbers in stated.items()} == {
        "entries": {cast(int, hook.PRESSURE_ABOVE)},
        "days": {cast(int, hook.DUE_AFTER_DAYS)},
    }
    assert in_readme == {
        "entries": [cast(int, hook.PRESSURE_ABOVE)],
        "days": [cast(int, hook.DUE_AFTER_DAYS)],
        "report days": [cast(int, hook.RETROSPECTIVE_AFTER_DAYS)],
        "update days": [cast(int, hook.UPDATE_CHECK_AFTER_DAYS)],
        "verdict days": [cast(int, hook.VERDICT_AFTER_DAYS)],
    }
    assert window == [cast(int, hook.RETROSPECTIVE_AFTER_DAYS)]
    # The surface, in numbers: the days are stated in both skills, the entry count at least once.
    assert len(stated["days"]) == 2 and len(stated["entries"]) >= 1, stated


_PLANTED_CHECK = f"""\
4. **Buffer-pressure check (REQUIRED, mechanical):** the same lint prints the entry count.
   If the buffer holds **> 30 entries** OR the last drain is
   **{_AT_LEAST} 14 days old** (the newest `CONSOLIDATION` entry), surface one line.
"""
_PLANTED_CADENCE = f"""\
0. **Cadence guard** - count intake entries. Proceed when intake > 0 AND the last drain
   is {_AT_LEAST}14 days old. Cadence: so the >30 NOTE fires in ~5 days.
"""


_PLANTED_README = """\
## Hooks

### The drain-nudge hook

It prints when the buffer holds more than 30 entries, or holds any and the last drain
is 14 or more days old. The retrospective arm prints when the newest report is 21 days old
or more. The update arm prints when the marketplace was last fetched 30 or more days ago, and the
verdict arm when no prediction got a verdict for more than 40 days.

### Registration
"""

_PLANTED_SKILL = """\
## Input

Optional date range: `--since YYYY-MM-DD --until YYYY-MM-DD`. Default: last 30 days.

---
"""


def test_the_threshold_reader_sees_a_planted_copy_that_states_other_numbers() -> None:
    planted = _thresholds(_PLANTED_CHECK, _PLANTED_CADENCE)

    assert planted == {"entries": [30, 30], "days": [14, 14]}
    assert _readme_thresholds(_PLANTED_README) == {
        "entries": [30],
        "days": [14],
        "report days": [21],
        "update days": [30],
        "verdict days": [40],
    }
    assert _retrospective_window(_PLANTED_SKILL) == [30]
    # A hook still holding 25 and 7 would disagree with this copy: the guard has something to flag.
    assert {name: set(numbers) for name, numbers in planted.items()} != {
        "entries": {25},
        "days": {7},
    }
    # So would a hook still holding 14 disagree with a README that states 21 and a skill that
    # states 30.
    assert _readme_thresholds(_PLANTED_README)["report days"] != [14]
    assert _retrospective_window(_PLANTED_SKILL) != [14]


def test_the_threshold_reader_fails_loudly_when_a_clause_stops_stating_a_number() -> (
    None
):
    near_miss = _PLANTED_CHECK.replace("**> 30 entries**", "**more than 30 entries**")

    with pytest.raises(AssertionError, match="does not state"):
        _thresholds(near_miss, _PLANTED_CADENCE)
    with pytest.raises(AssertionError, match="lines start with"):
        _thresholds("no such item\n", _PLANTED_CADENCE)
    with pytest.raises(AssertionError, match="does not state"):
        _readme_thresholds(_PLANTED_README.replace("more than 30", "over 30"))
    with pytest.raises(AssertionError, match="does not state"):
        _readme_thresholds(
            _PLANTED_README.replace("21 days old\nor more", "three weeks")
        )
    with pytest.raises(AssertionError, match="no '### The drain-nudge hook' section"):
        _readme_thresholds("## Hooks\n")
    with pytest.raises(AssertionError, match="does not state"):
        _retrospective_window(_PLANTED_SKILL.replace("last 30 days", "the last month"))
    with pytest.raises(AssertionError, match="lines start with"):
        _retrospective_window("no such paragraph\n")


# ------------------------------------------------------- the line, as the hook and the README quote it

# Numbers the printed line holds once each, so that a quoted copy of the line can be read back
# from the printed one by swapping them for the placeholders the copy uses.
_ENTRIES_MARK = 777
_DAYS_MARK = 888


def _printed_line() -> str:
    """The line the hook prints for a buffer that is due, from the hook's own function."""
    nudge_line = cast(
        Callable[[int, date | None, date], str | None], _hook().nudge_line
    )
    line = nudge_line(_ENTRIES_MARK, _TODAY - timedelta(days=_DAYS_MARK), _TODAY)
    assert line is not None, "a buffer this large is due, so the hook must speak"
    for mark in (_ENTRIES_MARK, _DAYS_MARK):
        assert line.count(str(mark)) == 1, f"{mark} is not in the line once: {line!r}"
    return line


def _quoted_form(entries: str, days: str) -> str:
    """The printed line with its two numbers replaced by the placeholders a copy of it uses."""
    return (
        _printed_line()
        .replace(str(_ENTRIES_MARK), entries)
        .replace(str(_DAYS_MARK), days)
    )


def _retro_quoted_forms(days: str) -> tuple[str, str]:
    """The two lines the retrospective arm prints, from the hook's own function, with the age
    replaced by the placeholder a copy of it uses: the line that names an age, and the line that
    says no report is recorded."""
    retrospective_line = cast(
        Callable[[date | None, date], str | None], _hook().retrospective_line
    )
    aged = retrospective_line(_TODAY - timedelta(days=_DAYS_MARK), _TODAY)
    none = retrospective_line(None, _TODAY)
    assert aged is not None and none is not None, (
        "a report this old, or none, is overdue"
    )
    assert aged.count(str(_DAYS_MARK)) == 1, (
        f"{_DAYS_MARK} is not in the line once: {aged!r}"
    )
    return aged.replace(str(_DAYS_MARK), days), none


def _quotes(text: str, form: str) -> bool:
    """Whether `text` holds `form` exactly once as a whole phrase, whitespace folded (a quoted
    line may wrap). A longer name that starts with it, a renamed command, is not a quote."""
    folded = " ".join(text.split())
    whole = r"(?<![\w-])" + re.escape(" ".join(form.split())) + r"(?![\w-])"
    return len(re.findall(whole, folded)) == 1


def test_the_line_the_hook_and_the_readme_quote_is_the_line_it_prints() -> None:
    """Every test that compares the reply with `_ROUTE` pins the printed line. The hook's
    docstring and the README each quote that line with placeholders: they are read back from
    the printed line, so a command renamed in the code and not in the prose is reported. The two
    lines of the retrospective arm are read back the same way."""
    readme = _read(_README)
    assert _quotes(readme, _quoted_form("N", "D"))
    docstring = _hook().__doc__
    assert docstring is not None, "the hook has no docstring"
    assert _quotes(docstring, _quoted_form("{N}", "{D}"))
    for text, placeholder in ((readme, "D"), (docstring, "{D}")):
        for form in _retro_quoted_forms(placeholder):
            assert _quotes(text, form), form
    # The line for a store it cannot read, read back from the hook's own function, with the
    # placeholder each copy uses.
    not_counted_line = cast(Callable[[str], str], _hook().not_counted_line)
    not_counted = not_counted_line("{path}")
    assert not_counted == _not_counted("{path}")
    assert _quotes(docstring, not_counted), not_counted
    assert _quotes(readme, not_counted_line("<path>")), not_counted_line("<path>")


def test_the_quoted_form_is_read_from_the_printed_line_and_flags_a_planted_copy() -> (
    None
):
    printed = _printed_line()
    assert printed == _expected(_ENTRIES_MARK, _DAYS_MARK)
    form = _quoted_form("N", "D")
    assert form.startswith(
        "The lessons store holds N entries, last drain D days ago, so"
    )
    # Planted: a copy that names another skill, another wording, or no line at all.
    assert not _quotes(
        f"`{form.replace('learning-consolidator', 'consolidator')}`", form
    )
    assert not _quotes(form.replace("last drain", "last drained"), form)
    assert not _quotes("no such line", form)
    # Near-misses: a wrapped copy is the same line, and so is one inside a longer paragraph.
    assert _quotes(form.replace(", so", ",\nso"), form)
    assert _quotes(f"before `{form}`. after", form)
    # A copy that stands twice is a clause that moved, not one quote.
    assert not _quotes(f"{form} and again {form}", form)
    # The retrospective arm's lines are read back from the hook in the same way, and flagged the same.
    aged, none = _retro_quoted_forms("D")
    assert aged.startswith("The newest retrospective is D days old, so a new one,")
    assert none == _RETRO_NONE
    assert not _quotes(
        f"`{aged.replace('session-retrospective', 'retrospective')}`", aged
    )
    assert not _quotes(f"{aged} and again {aged}", aged)
    assert _quotes(f"before `{none}`. after", none)


# What the hook reads out of the files is read the way the lint reads them: the patterns it holds
# are the lint's own, and a pattern the hook adds is listed here as its own.
_COPIED_FROM_THE_LINT = (
    "FENCE_RE",
    "DATE_HEADING_RE",
    "TYPE_TAG_RE",
    "FIELD_RE",
    "DRAINED_COUNT_RE",
)
_THE_HOOKS_OWN = ("ENTRY_RE", "REPORT_DAY_RE", "RESOLUTION_RE", "BUILD_RE")


def _drifted(hook: object, lint: object, names: tuple[str, ...]) -> list[str]:
    def pattern(owner: object, name: str) -> str:
        return cast(re.Pattern[str], getattr(owner, name)).pattern

    return [name for name in names if pattern(hook, name) != pattern(lint, name)]


def test_the_patterns_copied_from_the_lint_equal_the_lints() -> None:
    hook = _hook()
    held = sorted(
        name for name, value in vars(hook).items() if isinstance(value, re.Pattern)
    )

    assert set(_COPIED_FROM_THE_LINT).isdisjoint(
        _THE_HOOKS_OWN
    )  # two surfaces, one owner each
    assert held == sorted((*_COPIED_FROM_THE_LINT, *_THE_HOOKS_OWN)), held
    assert _drifted(hook, checks, _COPIED_FROM_THE_LINT) == []
    assert hook.DRAIN_ENTRY_TYPE == checks.DRAIN_ENTRY_TYPE
    assert hook.DRAINED_FIELD == checks.DRAINED_FIELD


def test_the_drift_check_flags_a_planted_pattern_and_spares_an_identical_one() -> None:
    same = SimpleNamespace(**{name: re.compile("x") for name in _COPIED_FROM_THE_LINT})
    other = SimpleNamespace(**{name: re.compile("x") for name in _COPIED_FROM_THE_LINT})
    other.TYPE_TAG_RE = re.compile("y")

    assert _drifted(same, same, _COPIED_FROM_THE_LINT) == []
    assert _drifted(other, same, _COPIED_FROM_THE_LINT) == ["TYPE_TAG_RE"]


# ------------------------------------------------------------- input and files it cannot use

_UNREADABLE_INPUT: dict[str, bytes] = {
    "empty stdin": b"",
    "not JSON": b"not json at all",
    "bytes that are not UTF-8": b"\xff\xfe\xfd\x00garbage",
    "truncated JSON": b'{"hook_event_name": "SessionStart", "cwd": "/x"',
    "a list": b"[]",
    "a string": b'"text"',
    "null": b"null",
    "nested too deeply": b"[" * 1_000_000,
}


@pytest.mark.parametrize("name", sorted(_UNREADABLE_INPUT))
def test_input_the_hook_cannot_read_is_silence_and_not_an_error(
    name: str, tmp_path: Path
) -> None:
    project = _project(tmp_path, ledger=_drained(30))

    # The control comes first: the project is due and switched on, and the environment names it,
    # so the only thing left to make this silent is the payload.
    assert _line(_decide(project)) == _expected(100, 30)
    assert _decide(project, _UNREADABLE_INPUT[name]) == ""


@pytest.mark.parametrize(
    "cwd",
    [None, "", 123, ["x"], "a" + chr(0) + "b"],
    ids=["no cwd", "an empty cwd", "a number", "a list", "a NUL in the path"],
)
def test_a_payload_without_a_usable_working_directory_is_silent(
    cwd: object, tmp_path: Path
) -> None:
    project = _project(tmp_path, ledger=_drained(30))
    body: dict[str, Any] = {"hook_event_name": "SessionStart"}
    if cwd is not None:
        body["cwd"] = cwd

    assert _decide(project, json.dumps(body).encode("utf-8"), environ={}) == ""
    # The control: the same call with the project's own folder as the working directory.
    assert _line(_decide(project, _payload(project), environ={})) == _expected(100, 30)


def test_the_environment_names_the_project_before_the_payload_does(
    tmp_path: Path,
) -> None:
    due = _project(tmp_path / "due", ledger=_drained(30))
    quiet = _project(tmp_path / "quiet", entries=3, ledger=_drained(1))

    assert _decide(due, _payload(quiet), environ={"CLAUDE_PROJECT_DIR": str(due)}) != ""
    assert (
        _decide(quiet, _payload(due), environ={"CLAUDE_PROJECT_DIR": str(quiet)}) == ""
    )


def test_a_missing_buffer_is_silent_and_a_buffer_that_is_a_folder_is_not_counted(
    tmp_path: Path,
) -> None:
    """No store at all is no drain line (CH-13). A folder where the legacy buffer is expected is a
    part of the store that cannot be read (G-3), so the line says the store was not counted, and
    never the 7 entries of the store files beside it: reading the folder as a missing buffer gives
    those, and the age rule makes them due."""
    missing = _project(tmp_path / "missing", ledger=_drained(30))
    (missing / ".ai" / "learnings.md").unlink()
    folder = _project(tmp_path / "folder", entries=None, ledger=_drained(30))
    (folder / ".ai" / "learnings.md").mkdir()
    _store(folder, {"alpha-task.md": _store_text(7)})
    fine = _project(tmp_path / "fine", ledger=_drained(30))

    assert _decide(missing) == ""
    assert _line(_decide(folder)) == _not_counted(".ai/learnings.md")
    assert _line(_decide(fine)) == _expected(100, 30)  # the control


@pytest.mark.parametrize("how", ["missing", "a folder"])
def test_a_changelog_that_cannot_be_read_leaves_only_the_pressure_arm(
    how: str, tmp_path: Path
) -> None:
    small = _project(tmp_path / "small", entries=3)
    big = _project(tmp_path / "big", entries=30)
    if how == "a folder":
        for project in (small, big):
            (project / ".ai" / "ai-changelog.md").mkdir()

    assert _decide(small) == ""
    assert _line(_decide(big)) == _never_drained(30)


def _main_out(raw: bytes, project: Path) -> str:
    """What `main` prints for `raw` on stdin, run in this process."""
    out = io.StringIO()
    with (
        mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))),
        mock.patch.object(sys, "stdout", out),
        mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(project)}),
    ):
        cast(Callable[[], None], _hook().main)()
    return out.getvalue()


def test_a_bug_in_the_scan_is_a_message_and_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path, ledger=_drained(30))
    raw = _payload(project)

    assert _line(_main_out(raw, project)) != ""  # the control: main prints the reply
    monkeypatch.setenv("TMPDIR", str(tmp_path))  # where it keeps that it said so
    with mock.patch.object(_hook(), "decide", side_effect=RuntimeError("planted")):
        assert set(json.loads(_main_out(raw, project))) == {"systemMessage"}


# ------------------------------------------------------------------- as the harness runs it


def test_the_reply_is_one_ascii_json_object_with_no_blocking_key_and_exit_zero(
    tmp_path: Path,
) -> None:
    today = date.today()
    project = _project(tmp_path, ledger=_drained(30, today=today), today=today)

    done = _run_as_script(_payload(project), project)

    assert (done.returncode, done.stderr) == (0, b"")
    reply = _reply(done.stdout.decode("ascii"))  # non-ASCII output raises here
    assert set(reply) == {"hookSpecificOutput"}
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}
    assert inner["hookEventName"] == "SessionStart"
    assert inner["additionalContext"] in {
        _expected(100, 30),
        _expected(100, 31),  # the day turned over between the fixture and the run
    }


@pytest.mark.parametrize(
    "name", ["empty stdin", "bytes that are not UTF-8", "truncated JSON"]
)
def test_input_the_hook_cannot_read_exits_zero_and_prints_nothing_as_a_script(
    name: str, tmp_path: Path
) -> None:
    project = _project(tmp_path, ledger=_drained(30, today=date.today()))

    done = _run_as_script(_UNREADABLE_INPUT[name], project)

    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize(
    "name",
    [_SWITCH_NAME, "learnings.md", "learnings/alpha-task.md", "ai-changelog.md"],
)
def test_a_named_pipe_or_a_device_in_place_of_a_file_it_reads_does_not_hold_the_session_start(
    name: str, tmp_path: Path
) -> None:
    """A hook that waits for the pipe's writer holds the session start until the host kills it, 10
    seconds later. The pipe gets the answer a folder in its place gets, and so does a link to the
    null device, which is no empty file. The control is the same file as a regular one, read
    whole whatever its size."""
    today = date.today()
    project = _project(tmp_path, ledger=_drained(1, today=today), today=today)
    _store(project, {"alpha-task.md": _store_text(7)})
    path = project / ".ai" / name
    with path.open("ab") as handle:
        handle.write(b" " * 100_000)
    due = _line(_run_as_script(_payload(project), project).stdout.decode("ascii"))
    assert due in {_expected(107, 1), _expected(107, 2)}  # the day may turn over
    path.unlink()
    path.mkdir()
    folder = _run_as_script(_payload(project), project).stdout
    assert folder and due.encode("ascii") not in folder
    path.rmdir()
    for put in (os.mkfifo, partial(os.symlink, os.devnull)):
        put(path)
        done = _run_as_script(_payload(project), project, timeout=10)
        assert (done.returncode, done.stderr, done.stdout) == (0, b"", folder)
        path.unlink()


def test_a_project_that_has_not_switched_it_on_prints_nothing_as_a_script(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, ledger=_drained(30, today=date.today()), switch=None)

    done = _run_as_script(_payload(project), project)

    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


_EXIT_NAMES = frozenset({"exit", "quit", "_exit"})


def _called(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def _exit_requests(source: str) -> list[str]:
    """Where a source ends the process on purpose: a call to `exit`, `quit`, `sys.exit` or
    `os._exit`, or a `raise SystemExit`. A script that never does cannot exit 2."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and _called(node.func) in _EXIT_NAMES:
            found.append(f"line {node.lineno}: a call to {_called(node.func)}")
        elif isinstance(node, ast.Raise) and node.exc is not None:
            raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            if _called(raised) == "SystemExit":
                found.append(f"line {node.lineno}: raise SystemExit")
    return found


def test_no_path_of_the_script_asks_for_an_exit_code() -> None:
    assert _exit_requests(_HOOK.read_text(encoding="utf-8")) == []


def test_the_exit_scan_flags_planted_exits_and_spares_near_misses() -> None:
    planted = (
        "import os, sys\nsys.exit(2)\nexit(0)\nos._exit(1)\n"
        "raise SystemExit(2)\nraise SystemExit\n"
    )
    near_miss = (
        '"""sys.exit(2) in a docstring."""\nexit_code = 0\n'
        "def exit_code_text():\n    return 'sys.exit(2)'\n# raise SystemExit\n"
    )

    assert len(_exit_requests(planted)) == 5
    assert _exit_requests(near_miss) == []


# ----------------------------------------------------------------------- the update arm (installed kit)

_OLD = "1.4.0+codex.20260301101500"
_NEW = "1.4.0+codex.20260320101500"
_UPDATE = (
    "claude plugin update lemmi-ai-kit-core@lemmi --scope user and every other @lemmi plugin "
    "that claude plugin list shows, each at its own scope, then /reload-plugins"
)
_CHECK = "claude plugin marketplace update lemmi"


def _plugins_root(
    base: Path,
    *,
    loaded: str = _OLD,
    fetched: str | None = _OLD,
    checked_days: int = 0,
    today: date = _TODAY,
    rows: list[dict[str, Any]] | None = None,
    **record: Any,
) -> Path:
    """A plugins root as the host lays it out, with this hook in the installed copy. Returns the
    installed hook. `record` overrides keys of the marketplace's record; None removes one. `rows`
    are Core's install rows, one at user scope when not given; a row names the running copy unless
    it says otherwise."""
    root = base / "plugins"
    version = root / "cache" / "lemmi" / "lemmi-ai-kit-core" / loaded.replace("+", "-")
    clone = root / "marketplaces" / "lemmi" / "plugins" / "core"
    for folder, build in ((version, loaded), (clone, fetched)):
        (folder / ".claude-plugin").mkdir(parents=True)
        if build is not None:
            (folder / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"name": "lemmi-ai-kit-core", "version": build}),
                encoding="utf-8",
            )
    entry: dict[str, Any] = {
        "source": {"source": "github", "repo": "lemmi-ukraine/lemmi-ai-kit"},
        "installLocation": str(root / "marketplaces" / "lemmi"),
        "lastUpdated": f"{_ago(checked_days, today)}T12:00:00.000Z",
    } | record
    entry = {key: value for key, value in entry.items() if value is not None}
    (root / "known_marketplaces.json").write_text(
        json.dumps({"lemmi": entry}), encoding="utf-8"
    )
    installs = [
        {"installPath": str(version)} | row for row in rows or [{"scope": "user"}]
    ]
    (root / "installed_plugins.json").write_text(
        json.dumps({"version": 2, "plugins": {"lemmi-ai-kit-core@lemmi": installs}}),
        encoding="utf-8",
    )
    hook = version / "hooks" / _HOOK.name
    hook.parent.mkdir()
    hook.write_bytes(_HOOK.read_bytes())
    return hook


def _update_reply(
    hook: Path,
    project: Path,
    *,
    environ: dict[str, str] | None = None,
    today: date = _TODAY,
) -> dict[str, Any]:
    """The reply of the installed copy at `hook`, {} for silence."""
    spec = importlib.util.spec_from_file_location("installed_nudge", hook)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    env = {"CLAUDE_PROJECT_DIR": str(project)} | (environ or {})
    out = cast(str, module.decide(_payload(project), env, today=today))
    return _reply(out) if out else {}


def _quiet(root: Path) -> Path:
    """A project with the switch on whose other two arms are not due."""
    return _project(root / "project", entries=1, ledger=_drained(1))


@pytest.mark.parametrize(
    "fetched", [_NEW, "0.2.0+codex.20260320101500"], ids=["a later build", "the undo"]
)
def test_a_fetched_build_that_is_not_loaded_is_a_waiting_update(
    fetched: str, tmp_path: Path
) -> None:
    reply = _update_reply(_plugins_root(tmp_path, fetched=fetched), _quiet(tmp_path))

    assert set(reply) == {"systemMessage"}
    line = reply["systemMessage"]
    assert _OLD in line and fetched in line and _UPDATE in line and "\n" not in line
    assert _CHECK not in line


@pytest.mark.parametrize(
    ("days", "speaks"), [(13, False), (14, True), (28, True), (-3, False)]
)
def test_a_marketplace_not_fetched_for_14_days_speaks_once_per_start(
    days: int, speaks: bool, tmp_path: Path
) -> None:
    reply = _update_reply(_plugins_root(tmp_path, checked_days=days), _quiet(tmp_path))

    assert bool(reply) is speaks
    if speaks:
        line = reply["systemMessage"]
        assert f"{days} days" in line and line.index(_CHECK) < line.index(_UPDATE)


@pytest.mark.parametrize(
    "record",
    [
        {"source": {"source": "github", "repo": "o/r", "ref": "1.4.0"}},
        {"autoUpdate": True},
    ],
    ids=["pinned", "auto-update on"],
)
def test_a_pin_or_auto_update_silences_the_age_and_not_a_waiting_update(
    record: dict[str, Any], tmp_path: Path
) -> None:
    aged = _plugins_root(tmp_path / "a", checked_days=60, **record)
    waiting = _plugins_root(tmp_path / "w", fetched=_NEW, **record)

    assert _update_reply(aged, _quiet(tmp_path)) == {}
    assert _UPDATE in _update_reply(waiting, _quiet(tmp_path))["systemMessage"]


def test_a_read_only_seed_is_silent_and_the_same_folder_unnamed_is_not(
    tmp_path: Path,
) -> None:
    hook = _plugins_root(tmp_path, fetched=_NEW)
    seeds = os.pathsep.join([str(tmp_path / "other"), str(tmp_path / "plugins")])
    project = _quiet(tmp_path)

    assert (
        _update_reply(hook, project, environ={"CLAUDE_CODE_PLUGIN_SEED_DIR": seeds})
        == {}
    )
    assert _update_reply(hook, project) != {}


@pytest.mark.parametrize("named", ["through a link", "with a trailing separator"])
def test_a_seed_named_another_way_is_the_same_read_only_seed(
    named: str, tmp_path: Path
) -> None:
    """The variable may name the root through a symbolic link or with a trailing separator: it is
    still read-only, and a line it asks for would return at every start."""
    hook = _plugins_root(tmp_path, checked_days=60)
    project = _quiet(tmp_path)
    assert _update_reply(hook, project) != {}  # the control: this root speaks
    seed = f"{tmp_path / 'plugins'}{os.sep}"
    if named == "through a link":
        link = tmp_path / "seed"
        try:
            link.symlink_to(tmp_path / "plugins", target_is_directory=True)
        except OSError:
            pytest.skip("the platform cannot make a symbolic link here")
        seed = str(link)

    assert (
        _update_reply(hook, project, environ={"CLAUDE_CODE_PLUGIN_SEED_DIR": seed})
        == {}
    )


@pytest.mark.skipif(
    not hasattr(time, "tzset"), reason="the platform cannot change its time zone"
)
def test_the_last_fetch_is_dated_in_the_persons_time_zone_as_today_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`lastUpdated` is UTC and today is the local day, so the fetch is dated in the local zone too:
    03:00 UTC on day 13 is 22:00 on day 14 five hours west of it, and a UTC date gives 13."""
    hook = _plugins_root(tmp_path, lastUpdated=f"{_ago(13)}T03:00:00.000Z")
    project = _quiet(tmp_path)
    replies: dict[str, dict[str, Any]] = {}
    try:
        for zone in ("UTC0", "EST5"):  # POSIX zones: no time zone database needed
            monkeypatch.setenv("TZ", zone)
            time.tzset()
            replies[zone] = _update_reply(hook, project)
    finally:
        monkeypatch.undo()
        time.tzset()

    assert replies["UTC0"] == {}  # the control: in UTC the fetch is 13 days old
    assert "in 14 days" in replies["EST5"]["systemMessage"]


# The breaks that leave a file in its place which cannot be read as Claude Code writes it.
_NAMED = {
    "a clone's manifest that is not JSON": "marketplaces/lemmi/plugins/core/"
    ".claude-plugin/plugin.json",
    "a record file that is a list": "known_marketplaces.json",
    "no fetch time": "known_marketplaces.json",
    "a fetch time that is no time": "known_marketplaces.json",
    "an install record that is not JSON": "installed_plugins.json",
}


def _not_checked(name: str) -> str:
    return (
        f"kit updates not checked: {name} below Claude Code's plugins folder cannot be "
        "read"
    )


def _break(hook: Path, how: str) -> Path:
    root = hook.parents[5]
    clone = (
        root
        / "marketplaces"
        / "lemmi"
        / "plugins"
        / "core"
        / ".claude-plugin"
        / "plugin.json"
    )
    own = hook.parents[1] / ".claude-plugin" / "plugin.json"
    record = root / "known_marketplaces.json"
    installs = root / "installed_plugins.json"

    def install(**row: str) -> None:
        installs.write_text(
            json.dumps(
                {
                    "plugins": {
                        "lemmi-ai-kit-core@lemmi": [
                            {"installPath": str(hook.parents[1])} | row
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )

    if how == "a plugin loaded in place":
        place = (
            clone.parents[1] / "hooks" / hook.name
        )  # the marketplace's own copy of Core
        place.parent.mkdir()
        place.write_bytes(hook.read_bytes())
        return place
    {
        "no clone": lambda: clone.unlink(),
        "a clone's manifest that is not JSON": lambda: clone.write_text(
            "{", encoding="utf-8"
        ),
        "an unknown fetched build": lambda: clone.write_text(
            '{"version": "0.0.0+unknown"}', encoding="utf-8"
        ),
        "a bare fetched release": lambda: clone.write_text(
            '{"version": "1.4.0"}', encoding="utf-8"
        ),
        "a fetched build with a suffix": lambda: clone.write_text(
            json.dumps({"version": f"{_NEW}.1"}), encoding="utf-8"
        ),
        "a fetched release of seven digits": lambda: clone.write_text(
            json.dumps({"version": f"1.4.{'0' * 7}+codex.20260320101500"}),
            encoding="utf-8",
        ),
        "no own manifest": lambda: own.unlink(),
        "an own version that is a number": lambda: own.write_text(
            '{"version": 1}', encoding="utf-8"
        ),
        "no record file": lambda: record.unlink(),
        "a record file that is a list": lambda: record.write_text(
            "[]", encoding="utf-8"
        ),
        "another marketplace only": lambda: record.write_text(
            '{"x": {}}', encoding="utf-8"
        ),
        "no fetch time": lambda: record.write_text(
            '{"lemmi": {"source": {}}}', encoding="utf-8"
        ),
        "no install record": lambda: installs.unlink(),
        "an install row of another project only": lambda: install(
            scope="project", projectPath=str(root)
        ),
        "an update that is installed and not loaded": lambda: install(
            scope="user", installPath=str(root)
        ),
        "an install row of an unknown scope": lambda: install(scope="session"),
        "an install record that is not JSON": lambda: installs.write_text(
            "{", encoding="utf-8"
        ),
        "a fetch time that is no time": lambda: record.write_text(
            '{"lemmi": {"source": {}, "lastUpdated": "soon"}}', encoding="utf-8"
        ),
    }[how]()
    return hook


@pytest.mark.parametrize(
    "how",
    [
        "a plugin loaded in place",
        "no clone",
        "a clone's manifest that is not JSON",
        "an unknown fetched build",
        "a bare fetched release",
        "a fetched build with a suffix",
        "a fetched release of seven digits",
        "no own manifest",
        "an own version that is a number",
        "no record file",
        "a record file that is a list",
        "another marketplace only",
        "no fetch time",
        "a fetch time that is no time",
        "no install record",
        "an install row of another project only",
        "an update that is installed and not loaded",
        "an install row of an unknown scope",
        "an install record that is not JSON",
    ],
)
@pytest.mark.parametrize("line", ["not checked", "waiting"])
def test_what_cannot_be_measured_is_not_reported_and_costs_no_other_arm(
    how: str, line: str, tmp_path: Path
) -> None:
    """Either line needs all four files. One that is there and cannot be read as Claude Code writes
    it is named in place of both lines (`_NAMED`); one that is not there, or that knows no build or
    no install to compare, silences both, for the kit may run from a place that has none."""
    hook = (
        _plugins_root(tmp_path, checked_days=60)
        if line == "not checked"
        else _plugins_root(tmp_path, fetched=_NEW)
    )
    due = _project(tmp_path / "project", ledger=_drained(30))
    assert "systemMessage" in _update_reply(hook, due)  # the control: this root speaks

    reply = _update_reply(_break(hook, how), due)

    named = _NAMED.get(how)
    assert reply.pop("systemMessage", None) == (named and _not_checked(named))
    assert set(reply) == {"hookSpecificOutput"}
    assert reply["hookSpecificOutput"]["additionalContext"] == _expected(100, 30)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the platform has no named pipes")
def test_a_record_that_never_ends_costs_the_arm_and_not_the_start(
    tmp_path: Path,
) -> None:
    today = date.today()
    hook = _plugins_root(tmp_path, checked_days=60, today=today)
    record = hook.parents[5] / "known_marketplaces.json"
    record.unlink()
    os.mkfifo(record)
    project = _project(
        tmp_path / "project", ledger=_drained(30, today=today), today=today
    )

    # The run has a timeout of its own: a hook that waits on the pipe fails the case.
    done = _run_as_script(_payload(project), project, hook)

    reply = _reply(done.stdout.decode("ascii"))
    assert reply["systemMessage"] == _not_checked("known_marketplaces.json")
    assert "hookSpecificOutput" in reply


@pytest.mark.parametrize(
    ("rows", "scope"),
    [
        (["user", "project here"], "user"),
        (["project here", "user"], "project"),
        (["project here", "local here"], "project"),
        (["local here", "project here"], "local"),
        (["project elsewhere", "user"], "user"),
        (["user on another build", "project here"], "project"),
        (["managed"], "managed"),
    ],
)
def test_both_lines_name_the_scope_of_the_copy_that_runs(
    rows: list[str], scope: str, tmp_path: Path
) -> None:
    """The host loads the first row that fits; `plugin update` without a scope may take another."""
    project = _quiet(tmp_path)
    where = {
        "here": {"projectPath": str(project)},
        "elsewhere": {"projectPath": str(tmp_path / "x")},
        "on another build": {"installPath": str(tmp_path / "y")},
        "": {},
    }
    installs = [
        {"scope": row.split()[0]} | where[row.partition(" ")[2]] for row in rows
    ]
    waiting = _plugins_root(tmp_path / "w", fetched=_NEW, rows=installs)
    aged = _plugins_root(tmp_path / "a", checked_days=60, rows=installs)

    for hook in (waiting, aged):
        assert (
            f"lemmi-ai-kit-core@lemmi --scope {scope} and every other"
            in _update_reply(hook, project)["systemMessage"]
        )


def test_the_update_arm_is_silent_until_the_project_switches_the_nudge_on(
    tmp_path: Path,
) -> None:
    hook = _plugins_root(tmp_path, fetched=_NEW)
    off = _project(tmp_path / "off", switch=None)

    assert _update_reply(hook, off) == {}


def test_an_installed_copy_as_a_script_tells_the_person_and_the_session_apart(
    tmp_path: Path,
) -> None:
    today = date.today()
    hook = _plugins_root(tmp_path, fetched=_NEW)
    project = _project(
        tmp_path / "project", ledger=_drained(30, today=today), today=today
    )

    done = _run_as_script(_payload(project), project, hook)

    assert (done.returncode, done.stderr) == (0, b"")
    reply = _reply(done.stdout.decode("ascii"))
    assert set(reply) == {"hookSpecificOutput", "systemMessage"}
    assert _UPDATE in reply["systemMessage"]
    assert "plugin update" not in reply["hookSpecificOutput"]["additionalContext"]
    assert "holds 100 entries" in reply["hookSpecificOutput"]["additionalContext"]


def test_the_arm_can_read_what_this_repository_ships() -> None:
    """Core's build has the one form the arm compares, and the catalog serves Core from the folder
    of the clone the arm reads: either one moving would silence the arm for good."""
    build = cast(Callable[..., str], _hook()._build)
    catalog = json.loads(
        (_REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
    )
    sources = {plugin["name"]: plugin["source"] for plugin in catalog["plugins"]}

    assert build(str(_README.parent)).count("+codex.") == 1
    assert (_REPO_ROOT / sources["lemmi-ai-kit-core"]).resolve() == _README.parent


def test_the_update_line_asks_for_every_installed_kit_plugin_not_core_alone(
    tmp_path: Path,
) -> None:
    """An update of Core alone leaves an older pack that names skills Core no longer has."""
    waiting = _update_reply(
        _plugins_root(tmp_path / "w", fetched=_NEW), _quiet(tmp_path)
    )["systemMessage"]
    aged = _update_reply(
        _plugins_root(tmp_path / "a", checked_days=30), _quiet(tmp_path)
    )["systemMessage"]

    for line in (waiting, aged):
        assert "every other @lemmi plugin that claude plugin list shows" in line
        assert "--scope user, then" not in line


def test_the_lines_the_readme_and_the_docstring_quote_are_the_lines_the_update_arm_prints(
    tmp_path: Path,
) -> None:
    """Both lines are read back from what the installed copy prints, with the placeholders each
    copy uses: A, B, S and D in the README, {A}, {B}, {S} and {D} in the docstring."""
    waiting = _update_reply(
        _plugins_root(tmp_path / "w", fetched=_NEW), _quiet(tmp_path)
    )["systemMessage"]
    aged = _update_reply(
        _plugins_root(tmp_path / "a", checked_days=888), _quiet(tmp_path)
    )["systemMessage"]
    docstring = _hook().__doc__
    assert docstring is not None, "the hook has no docstring"

    for text, mark in ((_read(_README), "{}"), (docstring, "{{{}}}")):
        a, b, s, d = (mark.format(name) for name in "ABSD")
        scope = f"--scope {s}"
        waiting_form = waiting.replace(_OLD, a).replace(_NEW, b)
        aged_form = aged.replace("888", d)
        assert _quotes(text, waiting_form.replace("--scope user", scope)), mark
        assert _quotes(text, aged_form.replace("--scope user", scope)), mark
        assert not _quotes(text, aged)  # the control: a number is not the form


# ------------------------------------------------------------- the settings of a project (branch 21)

# What the hook prints on the five projects of TC-01 with no line of ours, byte for byte: the bytes of
# the base commit's hook before the settings were read, in today's words.
_BEFORE_SETTINGS = {
    "no file": "",
    "on, due by count": '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "The lessons store holds 40 entries, last drain 1 days ago, so its sorting run, /lemmi-ai-kit-learning:learning-consolidator, is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.\\nThe newest retrospective is 20 days old, so a new one, /lemmi-ai-kit-learning:session-retrospective, is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due."}}',
    "on, due by age": '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "The lessons store holds 3 entries, last drain 9 days ago, so its sorting run, /lemmi-ai-kit-learning:learning-consolidator, is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.\\nThe newest retrospective is 20 days old, so a new one, /lemmi-ai-kit-learning:session-retrospective, is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due."}}',
    "switch broken": '{"systemMessage": "drain-nudge hook: .ai/drain-nudge-hook.json is not usable (enabled must be true or false); the store was not checked this session. Fix the file, or delete it to switch the hook off."}',
    "release only": '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "The lessons store holds 40 entries, last drain 1 days ago, so its sorting run, /lemmi-ai-kit-learning:learning-consolidator, is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.\\nThe newest retrospective is 20 days old, so a new one, /lemmi-ai-kit-learning:session-retrospective, is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due."}}',
}
# Each project: entries, days since the last drain, the switch file, the team's file.
_TC01_PROJECTS: dict[str, tuple[int, int, str | None, str | None]] = {
    "no file": (100, 30, None, None),
    "on, due by count": (40, 1, _ON, None),
    "on, due by age": (3, 9, _ON, None),
    "switch broken": (100, 30, '{"enabled": "yes"}', None),
    "release only": (40, 1, _ON, 'release = "1.6.0"\n'),
}
_NOTICE = "lemmi-ai-kit: a setting does not count: "
_SEE = ". See /lemmi-ai-kit-core:kit-setup settings"


def _team_file(project: Path, body: str) -> None:
    (project / ".ai").mkdir(parents=True, exist_ok=True)
    (project / ".ai" / "team-kit.toml").write_text(body, encoding="utf-8", newline="\n")


def _own_file(home: Path, body: str) -> None:
    (home / ".lemmi-ai-kit.toml").write_text(body, encoding="utf-8", newline="\n")


def _context(out: str) -> list[str]:
    """The session's lines of a reply, none for silence or a reply without them."""
    if not out:
        return []
    inner = cast(dict[str, Any], _reply(out).get("hookSpecificOutput", {}))
    return str(inner.get("additionalContext", "")).splitlines()


@pytest.mark.parametrize("name", list(_TC01_PROJECTS))
def test_without_a_line_of_ours_the_hook_prints_what_it_printed_before_the_settings(
    name: str, tmp_path: Path, home: Path
) -> None:
    entries, days, switch, team = _TC01_PROJECTS[name]
    project = _project(
        tmp_path / "p",
        entries=entries,
        ledger=_drained(days),
        switch=switch,
        report_age=20,
    )
    if team is not None:
        _team_file(project, team)

    assert _decide(project) == _BEFORE_SETTINGS[name]
    # The control: a line of ours in the same project moves the bytes.
    _own_file(home, '[settings]\nremind-lessons = "off"\nremind-retrospective = 10\n')
    assert _decide(project) != _BEFORE_SETTINGS[name] or name == "switch broken"


@pytest.mark.parametrize(
    ("value", "where", "switch", "entries", "days", "speaks"),
    [
        (None, "", _ON, 41, 3, True),
        (None, "", _ON, 3, 9, True),
        (None, "", _ON, 3, 3, False),
        (None, "", None, 41, 9, False),
        ("40", "team", _ON, 41, 3, True),
        ("40", "team", _ON, 40, 9, False),
        ("40", "person", None, 41, 9, True),
        ("40", "person", None, 40, 9, False),
        ("0", "team", None, 3, 3, True),
        ("0", "team", None, 0, 30, False),
        ('"off"', "team", _ON, 41, 9, False),
        ('"off"', "person", _ON, 41, 9, False),
    ],
)
def test_remind_lessons_puts_one_number_in_place_of_both_or_switches_the_line_off(
    value: str | None,
    where: str,
    switch: str | None,
    entries: int,
    days: int,
    speaks: bool,
    tmp_path: Path,
    home: Path,
) -> None:
    project = _project(
        tmp_path / "p", entries=entries, ledger=_drained(days), switch=switch
    )
    if value is not None:
        line = f"[settings]\nremind-lessons = {value}\n"
        if where == "team":
            _team_file(project, line)
        else:
            _own_file(home, line)

    lines = _context(_decide(project))

    assert (_expected(entries, days) in lines) is speaks, lines
    assert _RETRO_NONE not in lines  # the other reminder does not move


@pytest.mark.parametrize("switch", [_ON, None], ids=["switch on", "switch off"])
@pytest.mark.parametrize(
    ("value", "report_age", "speaks"),
    [
        ("21", 20, False),
        ("21", 21, True),
        ("21", None, True),
        ('"off"', 21, False),
        ('"off"', None, False),
    ],
)
def test_remind_retrospective_sets_its_days_and_leaves_the_lessons_line_alone(
    value: str,
    report_age: int | None,
    speaks: bool,
    switch: str | None,
    tmp_path: Path,
) -> None:
    project = _project(
        tmp_path / "p",
        entries=41,
        ledger=_drained(3),
        switch=switch,
        report_age=report_age,
    )
    _team_file(project, f"[settings]\nremind-retrospective = {value}\n")
    expected = _RETRO_NONE if report_age is None else _expected_retro(report_age)

    lines = _context(_decide(project))

    assert (expected in lines) is speaks, lines
    assert (_expected(41, 3) in lines) is (switch is not None), lines


@pytest.mark.parametrize(
    ("switch", "team", "speaks"),
    [
        (None, None, False),
        (None, "remind-lessons = 0", True),
        (None, "remind-retrospective = 30", True),
        (_ON, None, True),
        (_ON, 'remind-lessons = "off"\nremind-retrospective = "off"', False),
        (_ON, 'remind-lessons = "off"', True),
        (_ON, 'remind-lessons = "off"\nremind-retrospective = "off"\nsmal = 1', False),
    ],
)
def test_the_update_line_comes_when_at_least_one_reminder_is_on(
    switch: str | None, team: str | None, speaks: bool, tmp_path: Path
) -> None:
    hook = _plugins_root(tmp_path, fetched=_NEW)
    project = _project(
        tmp_path / "project", entries=1, ledger=_drained(1), switch=switch
    )
    if team is not None:
        _team_file(project, f"[settings]\n{team}\n")

    reply = _update_reply(hook, project)

    assert (_UPDATE in reply.get("systemMessage", "")) is speaks, reply


def test_a_persons_reminder_speaks_only_where_the_project_has_an_ai_folder(
    tmp_path: Path, home: Path
) -> None:
    _own_file(home, "[settings]\nremind-retrospective = 14\n")
    with_ai = _project(tmp_path / "with", entries=None, switch=None, report_age=None)
    without = tmp_path / "without"
    without.mkdir()
    ws = specs_team_layout(tmp_path / "ws")
    service = ws / "orders"
    assert not (service / ".ai").exists()

    assert _context(_decide(with_ai)) == [_RETRO_NONE]
    assert _decide(without) == ""
    assert _context(_decide(service)) == [_RETRO_NONE]
    # The control: without the person's file the three are silent.
    (home / ".lemmi-ai-kit.toml").unlink()
    assert [_decide(each) for each in (with_ai, without, service)] == ["", "", ""]


_THREE_MISTAKES = (
    '[settings]\nsmal-tasks = "short"\nremind-lessons = -1\nclose-steps = "x"\n'
)


def test_lines_that_do_not_count_give_one_message_before_the_update_line(
    tmp_path: Path, home: Path
) -> None:
    alone = _project(tmp_path / "alone", entries=None, switch=None, report_age=1)
    _team_file(alone, _THREE_MISTAKES)
    first = ".ai/team-kit.toml, line 2: 'smal-tasks' is not known here"

    assert _reply(_decide(alone)) == {
        "systemMessage": f"{_NOTICE}{first} (and 2 more){_SEE}"
    }

    hook = _plugins_root(tmp_path / "installed", fetched=_NEW)
    due = _project(tmp_path / "due", entries=100, ledger=_drained(1))
    _team_file(due, _THREE_MISTAKES)
    _own_file(home, "[settings]\nremind-lessons = 50\n")
    done = _run_as_script(_payload(due), due, hook)

    assert (done.returncode, done.stderr) == (0, b"")
    reply = _reply(done.stdout.decode("ascii"))
    shown = reply["systemMessage"].split("\n")
    assert shown[0] == f"{_NOTICE}{first} (and 2 more){_SEE}"
    assert len(shown) == 2 and _UPDATE in shown[1]
    # A mistake in the team's file locks every name: the person's 50 does not count.
    context = reply["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("The lessons store holds 100 entries, last drain ")


def test_one_line_that_does_not_count_says_no_more(tmp_path: Path, home: Path) -> None:
    project = _project(tmp_path / "p", entries=None, switch=None)
    _own_file(home, '[settings]\nrisk-paths = ["app"]\n')

    assert _reply(_decide(project)) == {
        "systemMessage": (
            f"{_NOTICE}~/.lemmi-ai-kit.toml, line 2: 'risk-paths' is not known here{_SEE}"
        )
    }


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("put", ["a named pipe", "a link to the null device"])
@pytest.mark.parametrize("whose", [".ai/team-kit.toml", "~/.lemmi-ai-kit.toml"])
def test_a_named_pipe_or_a_device_in_place_of_a_settings_file_does_not_hold_the_session_start(
    whose: str, put: str, tmp_path: Path, home: Path
) -> None:
    """A plain `open` of a named pipe waits for its writer, and the host kills the hook 10 seconds
    later: the session start waits and loses its lines. Neither file is read then, and the notice
    names the one that is no regular file; a link to the null device is no empty file either. The
    control is the same name as an empty regular file: silence."""
    project = _project(tmp_path / "p", entries=None, switch=None)
    path = (
        project / ".ai" / "team-kit.toml"
        if whose.startswith(".ai")
        else home / whose[2:]
    )
    if put == "a named pipe":
        os.mkfifo(path)
    else:
        os.symlink(os.devnull, path)

    done = _run_as_script(_payload(project), project, timeout=10)

    assert (done.returncode, done.stderr) == (0, b"")
    why = "not a regular file"
    if put != "a named pipe" and whose.startswith(".ai"):
        why = "is a link; only the file itself is read"
    assert _reply(done.stdout.decode("ascii")) == {
        "systemMessage": f"{_NOTICE}{whose}: {why}{_SEE}"
    }
    path.unlink()
    path.write_text("", encoding="utf-8")
    assert _decide(project) == ""


def test_a_mistake_in_the_teams_file_keeps_a_persons_off_from_counting(
    tmp_path: Path, home: Path
) -> None:
    project = _project(tmp_path / "p", entries=41, ledger=_drained(3))
    _own_file(home, '[settings]\nremind-lessons = "off"\n')
    assert _context(_decide(project)) == []
    _team_file(project, "[settings]\nsmal = 1\n")  # nobody knows what the team wants

    assert _context(_decide(project)) == [_expected(41, 3)]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_in_place_of_the_persons_file_leaves_the_teams_settings_counting(
    tmp_path: Path, home: Path
) -> None:
    project = _project(tmp_path / "p", entries=5, ledger=_drained(3), switch=None)
    _team_file(project, "[settings]\nremind-lessons = 1\n")
    os.mkfifo(home / ".lemmi-ai-kit.toml")

    done = _run_as_script(_payload(project), project, timeout=10)

    assert (done.returncode, done.stderr) == (0, b"")
    reply = _reply(done.stdout.decode("ascii"))
    assert reply["systemMessage"].split("\n")[0] == (
        f"{_NOTICE}~/.lemmi-ai-kit.toml: not a regular file{_SEE}"
    )
    lines = _context(done.stdout.decode("ascii"))  # a script counts the days from today
    assert [line.split(", last drain ")[0] for line in lines] == [
        "The lessons store holds 5 entries"
    ]
