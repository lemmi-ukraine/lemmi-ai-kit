"""The header of a task file: what reads, what is refused, and what is no header at all.

The reader is what stands between a hand-typed file and a number on a team's page, so each case
is fired at an input that would make the page wrong:

- a correct header reads, and every value is the one the test wrote, however it was typed;
- a header that breaks a rule is refused with the file, the line and how to fix it. Each row
  carries the header with the fix applied, and that one must read, so a reader that refuses
  everything passes no row;
- a file that should have been a task is never taken for one without a header.

Every case writes a real file and hands the reader that file's name and bytes, but for one name that
not every file system takes. The case ids are those of the spec's `test-cases.md`
(`team-progress-and-docs#TC-14` and on). A value in a file is data: the cases with a shell command in
a value run in a folder of their own, and one planted case shows that the command leaves a file there
when a shell does get it.
"""

import re
import shutil
import string
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from lemmi_ai_kit import task_header
from lemmi_ai_kit.task_header import PullRequest, TeamTask, Unreadable

_NAME = "FEATURE-online-payment.md"
_BODY = "\n# Pay online\n\nWhat the client wants.\n"
_READY = ("status: ready", "services: [api]")
_PULL = "https://github.com/example/api/pull/12"
# Named, because written out after a colon they read as a drive-letter path to the hygiene scan.
_TAB = "\t"
_NO_BREAK_SPACE = "\u00a0"
_OPEN = ("in-progress", "blocked", "ready", "idea")
_READ = TeamTask(  # what `_READY` reads as, in the file `_NAME` with the text `_BODY`
    slug="online-payment",
    title="Pay online",
    status="ready",
    services=("api",),
    services_line=3,
    owner=None,
    depends_on=(),
    waits=(),
    depends_on_line=1,
    pull_requests=(),
    closed=None,
    notes=(),
)


def _write(
    folder: Path, header: Sequence[str], name: str = _NAME, body: str = _BODY
) -> Path:
    """A task file in `folder` with the lines of `header` between two `---` lines."""
    path = folder / name
    text = "\n".join(("---", *header, "---")) + "\n" + body
    path.write_bytes(text.encode("utf-8"))
    return path


def _read(path: Path) -> TeamTask | Unreadable | None:
    return task_header.read_task(path.name, path.read_bytes())


def _task(path: Path) -> TeamTask:
    read = _read(path)
    assert isinstance(read, TeamTask), read
    return read


def _refused(path: Path) -> Unreadable:
    read = _read(path)
    assert isinstance(read, Unreadable), read
    assert read.problems, "refused without a reason"
    for problem in read.problems:
        what, _, fix = problem.text.partition("; to fix, ")
        assert problem.file == path.name
        assert what and fix, f"no remedy in {problem.text!r}"
    return read


def _refused_once(path: Path, line: int, names: str) -> None:
    """Refused for one reason, on `line`, in a text that names `names`."""
    problems = _refused(path).problems
    assert [problem.line for problem in problems] == [line], problems
    assert names in problems[0].text


# --- what reads -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "header", "line_end", "expected"),
    [
        pytest.param(
            "TECH-card-limits.md",
            ("services:", "status: idea"),
            "\n",
            replace(
                _READ, slug="card-limits", status="idea", services=(), services_line=2
            ),
            id="idea, services empty",
        ),
        pytest.param(
            _NAME,
            ("status: ready", "services: api, web"),
            "\r\n",
            replace(_READ, services=("api", "web")),
            id="ready, no brackets, CRLF",
        ),
        pytest.param(
            _NAME,
            ("owner: octocat", "services: [api, web]", "status: in-progress"),
            "\n",
            replace(
                _READ, status="in-progress", services=("api", "web"), owner="octocat"
            ),
            id="in-progress",
        ),
        pytest.param(
            "BUG-gift-cards.md",
            (
                'depends-on: [refund-table, "yes, or no, from the client"]',
                "status: blocked",
                "services: [billing]",
            ),
            "\n",
            replace(
                _READ,
                slug="gift-cards",
                status="blocked",
                services=("billing",),
                services_line=4,
                depends_on=("refund-table",),
                waits=("yes, or no, from the client",),
                depends_on_line=2,
            ),
            id="blocked, a slug and a wait in words",
        ),
        pytest.param(
            _NAME,
            ("closed: 2026-12-24", "services: [api]", "owner: hubot", "status: done"),
            "\n",
            replace(_READ, status="done", owner="hubot", closed=date(2026, 12, 24)),
            id="done",
        ),
        pytest.param(
            _NAME,
            ("closed: 2028-02-29", "services: []", "status: dropped"),
            "\n",
            replace(_READ, status="dropped", services=(), closed=date(2028, 2, 29)),
            id="dropped, on a leap day",
        ),
    ],
)
def test_a_header_with_only_the_fields_its_status_requires_reads(
    tmp_path: Path,
    name: str,
    header: tuple[str, ...],
    line_end: str,
    expected: TeamTask,
) -> None:
    """team-progress-and-docs#TC-14"""
    path = _write(tmp_path, header, name)
    path.write_bytes(path.read_bytes().replace(b"\n", line_end.encode()))
    assert _task(path) == expected


def test_a_header_typed_by_hand_reads(tmp_path: Path) -> None:
    """team-progress-and-docs#TC-14: a byte order mark, spaces in odd places, an empty line, an
    empty `closed` on an open task, no space after a colon, a no-break space."""
    path = tmp_path / _NAME
    text = (
        "\ufeff---  \n"
        "  owner:octocat\n"
        "pull-requests :  "
        f"{_PULL} ,https://git.example.test:8443/team/api/-/merge_requests/7\n"
        "\n"
        "closed:\n"
        'depends-on: "the client\'s answer",  refund-table , "the contract"\n'
        f"status:{_NO_BREAK_SPACE}in-progress   \n"
        "services: [ web,api ]\n"
        "--- \n"
        "# Pay online\n"
    )
    path.write_text(text, encoding="utf-8", newline="")
    assert _task(path) == TeamTask(
        slug="online-payment",
        title="Pay online",
        status="in-progress",
        services=("web", "api"),
        owner="octocat",
        depends_on=("refund-table",),
        waits=("the client's answer", "the contract"),
        pull_requests=(
            PullRequest(_PULL, for_gh=True),
            PullRequest(
                "https://git.example.test:8443/team/api/-/merge_requests/7",
                for_gh=False,
            ),
        ),
        closed=None,
        services_line=8,
        depends_on_line=6,
        notes=(),
    )


@pytest.mark.parametrize("empty", ["", "[]", "[ ]", "[   ]"])
def test_an_empty_value_is_a_field_that_is_not_filled_in(
    tmp_path: Path, empty: str
) -> None:
    header = [f"{field}: {empty}" for field in ("services", "owner", "closed")]
    lists = [f"{field}: {empty}" for field in ("depends-on", "pull-requests")]
    task = _task(_write(tmp_path, ("status: ready", *header, *lists)))
    assert task == replace(_READ, services=(), depends_on_line=6)


def test_a_name_given_twice_in_one_list_counts_once(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        (
            "status: ready",
            "services: [web, api, web]",
            f"pull-requests: [{_PULL}, {_PULL}]",
            'depends-on: [refund-table, "the contract", refund-table, "the contract"]',
        ),
    )
    task = _task(path)
    assert task.services == ("web", "api")
    assert [pull.address for pull in task.pull_requests] == [_PULL]
    assert (task.depends_on, task.waits) == (("refund-table",), ("the contract",))


@pytest.mark.parametrize("status", ["done", "dropped", "in-progress"])
def test_a_wait_may_stay_as_a_record_after_the_task_went_on(
    tmp_path: Path, status: str
) -> None:
    closed = () if status == "in-progress" else ("closed: 2026-12-24",)
    header = (f"status: {status}", "services: [api]", "owner: octocat", *closed)
    task = _task(_write(tmp_path, (*header, "depends-on: refund-table")))
    assert task.depends_on == ("refund-table",)


@pytest.mark.parametrize(
    ("body", "title"),
    [
        ("\nSome words.\n\n## Pay online\n\n# Later\n", "Pay online"),
        ("\n```sh\n# a comment in an example\n```\n\n# Pay online\n", "Pay online"),
        (
            "\n# \u041e\u043f\u043b\u0430\u0442\u0430\n",
            "\u041e\u043f\u043b\u0430\u0442\u0430",
        ),
        ("\n# \n\n## Pay online\n", "Pay online"),
        ("\nNo heading here.\n", "online-payment"),
        ("", "online-payment"),
    ],
    ids=[
        "first heading",
        "not from an example",
        "another script",
        "an empty one first",
        "none",
        "no body",
    ],
)
def test_the_title_is_the_first_heading_or_the_slug(
    tmp_path: Path, body: str, title: str
) -> None:
    assert _task(_write(tmp_path, _READY, body=body)).title == title


def test_nothing_below_the_header_is_read_as_a_field(tmp_path: Path) -> None:
    """An older status line stays in the text when a file gets its header."""
    body = "\n# Pay online\n\nstatus: done\nowner: octo cat\n\n---\n\nclosed: never\n"
    task = _task(_write(tmp_path, _READY, body=body))
    assert (task.status, task.owner, task.closed) == ("ready", None, None)


# --- notes ----------------------------------------------------------------------------------


def test_an_unknown_field_is_a_note_and_the_task_reads(tmp_path: Path) -> None:
    """team-progress-and-docs#TC-15"""
    task = _task(_write(tmp_path, (*_READY, "ownr: octocat")))
    assert task.owner is None
    [note] = task.notes
    assert (note.file, note.line) == (_NAME, 4)
    assert "`ownr`" in note.text
    assert _task(_write(tmp_path, (*_READY, "owner: octocat"))).notes == ()


@pytest.mark.parametrize(
    "line", ["  ownr: octocat", "ownr:octocat", " ownr :octocat", "ownr:", "ownr: //x"]
)
def test_an_unknown_field_is_a_note_however_it_is_typed(
    tmp_path: Path, line: str
) -> None:
    task = _task(_write(tmp_path, ("status: ready", line, "services: [api]")))
    assert [(note.line, "`ownr`" in note.text) for note in task.notes] == [(3, True)]
    assert task == replace(_READ, services_line=4, notes=task.notes)


def test_an_indented_header_with_an_empty_and_an_unknown_field_reads(
    tmp_path: Path,
) -> None:
    """What stands as deep as the field above is a field of its own, and no value of that one."""
    task = _task(_write(tmp_path, ("  status: ready", "  services:", "  ownr: hubot")))
    assert (task.services, [note.line for note in task.notes]) == ((), [4])
    # After the unknown field the empty one above it waits for nothing any more.
    for unknown in ("ownr: hubot", "ownr:"):
        for below in ("  team: web", "team:web"):
            header = ("status: ready", "services:", unknown, below)
            task = _task(_write(tmp_path, header))
            assert task.services == ()
            assert [note.line for note in task.notes] == [4, 5]


def test_a_misspelt_required_field_is_named_beside_what_is_missing(
    tmp_path: Path,
) -> None:
    read = _refused(_write(tmp_path, ("stauts: ready", "services: [api]")))
    assert [problem.line for problem in read.problems] == [1]
    assert [(note.line, "`stauts`" in note.text) for note in read.notes] == [(2, True)]


_SIX = (
    "status: in-progress",
    "services: [api]",
    "owner: octocat",
    "depends-on: [refund-table]",
    f"pull-requests: [{_PULL}]",
    "closed:",
)


def _retyped(line: str, change: Callable[[str], str]) -> str:
    """`line` with `change` made to the name of its field."""
    name, colon, value = line.partition(":")
    return f"{change(name)}{colon}{value}"


@pytest.mark.parametrize(
    ("header", "refused"),
    [
        (tuple(_retyped(line, str.upper) for line in _SIX), [2, 3, 4, 5, 6, 7]),
        (tuple(_retyped(line, str.capitalize) for line in _SIX), [2, 3, 4, 5, 6, 7]),
        (tuple(_retyped(line, str.title) for line in _SIX), [2, 3, 4, 5, 6, 7]),
        (("Status: ready", "services: [api]"), [2]),
        (("status: ready", "  Services : [api]"), [3]),
        (("status: in-progress", "services: [api]", "Owner: octocat"), [4]),
        (("status: dropped", "services: [api]", "Closed:2026-12-24"), [4]),
        (("status: ready", "services: [api]", f"Pull-Requests: [{_PULL}]"), [4]),
        (("status: ready", "services:", "  Owner: octocat"), [4]),
    ],
    ids=[
        "all in capitals",
        "a capital first",
        "each word with a capital",
        "only the status",
        "only the services",
        "only the owner a status needs",
        "only the day a status needs",
        "only a field nothing needs",
        "deeper than an empty field",
    ],
)
def test_a_field_name_with_a_capital_is_named_with_its_spelling(
    tmp_path: Path, header: tuple[str, ...], refused: list[int]
) -> None:
    """team-progress-and-docs#TC-155: a phone types them so. Doing what each message says, in its
    line and nowhere else, gives a header that reads."""
    read = _refused(_write(tmp_path, header))
    assert ([problem.line for problem in read.problems], read.notes) == (refused, ())
    fixed = list(header)
    for found in read.problems:
        typed = header[found.line - 2].partition(":")[0].strip()
        what, _, fix = found.text.partition("; to fix, ")
        assert f"`{typed}`" in what and typed != typed.lower()
        assert re.findall("`([^`]+)`", fix) == [typed.lower()]
        fixed[found.line - 2] = _retyped(header[found.line - 2], str.lower)
    assert _task(_write(tmp_path, fixed)).notes == ()


def test_a_name_with_a_capital_is_refused_beside_the_same_one_in_small_letters(
    tmp_path: Path,
) -> None:
    """Which of the two was meant is the author's to say."""
    _refused_once(_write(tmp_path, ("Status: done", *_READY)), 2, "`Status`")
    # Each such line is named, and an empty field is still told that it lacks its value.
    for header, lines in (
        (("status:", "services: [api]", "Status: done"), [2, 4]),
        (("Status: done", "STATUS: idea", "services: [api]"), [2, 3]),
    ):
        read = _refused(_write(tmp_path, header))
        assert [problem.line for problem in read.problems] == lines


# --- what is refused ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "line", "names", "fixed"),
    [
        pytest.param(
            ("status: ready", "services: [api]", "status: idea"),
            4,
            "`status`",
            _READY,
            id="a field given twice",
        ),
        pytest.param(
            (
                "status: blocked",
                "services: [api]",
                "depends-on: [refund-table,",
                '  "the client\'s answer"]',
            ),
            5,
            "field: value",
            (
                "status: blocked",
                "services: [api]",
                'depends-on: [refund-table, "the client\'s answer"]',
            ),
            id="a value over two lines",
        ),
        pytest.param(
            (*_READY, "pull-requests:", "git.example.test:8443/team/api/pull/3"),
            5,
            "field: value",
            (*_READY, "pull-requests: https://git.example.test:8443/team/api/pull/3"),
            id="a value at the margin below its field",
        ),
        pytest.param(
            (
                "status: blocked",
                "services: [api]",
                "depends-on:",
                "  - refund-table",
                "",
                "  - gift-cards",
            ),
            5,
            "field: value",
            (
                "status: blocked",
                "services: [api]",
                "depends-on: [refund-table, gift-cards]",
            ),
            id="a list with one entry a line",
        ),
        pytest.param(
            ("status: ready", "services:", "  api: yes"),
            4,
            "field: value",
            _READY,
            id="a name below its field that looks like a field",
        ),
        pytest.param(
            ("status: ready", "services:", "  api: yes", "  web: yes"),
            4,
            "field: value",
            _READY,
            id="two names below their field",
        ),
        pytest.param(
            ("status: ready", "services: [api]", "pull-requests:", f"  {_PULL}"),
            5,
            "field: value",
            ("status: ready", "services: [api]", f"pull-requests: {_PULL}"),
            id="an address below its field, indented",
        ),
        pytest.param(
            ("status: ready", "services: [api]", "ownr: octocat", _PULL),
            5,
            "field: value",
            ("status: ready", "services: [api]", "ownr: octocat"),
            id="an address below an unknown field",
        ),
        pytest.param(
            ("status: ready", "services: [api]", "pull-requests:", _PULL),
            5,
            "field: value",
            ("status: ready", "services: [api]", f"pull-requests: {_PULL}"),
            id="an address below its field",
        ),
        pytest.param(
            (f"status:{_TAB}ready", "services: [api]"), 2, "tab", _READY, id="a tab"
        ),
        pytest.param(
            ("status: ready", f"services: [api]{_TAB}"),
            3,
            "tab",
            _READY,
            id="a tab at the end of a line",
        ),
        pytest.param(
            ("status: dropped", "services: [api]", "closed: 2026-02-30"),
            4,
            "`2026-02-30`",
            ("status: dropped", "services: [api]", "closed: 2026-02-28"),
            id="a day that no calendar has",
        ),
    ],
)
def test_a_header_outside_the_form_is_refused(
    tmp_path: Path,
    header: tuple[str, ...],
    line: int,
    names: str,
    fixed: tuple[str, ...],
) -> None:
    """team-progress-and-docs#TC-17"""
    _refused_once(_write(tmp_path, header), line, names)
    _task(_write(tmp_path, fixed))


@pytest.mark.parametrize("between", ["owner: octocat", "ownr: octocat"])
def test_each_group_of_lines_that_are_no_field_is_named(
    tmp_path: Path, between: str
) -> None:
    header = ("status: ready", "services:", "- api", "- web", between, "- hubot", "- x")
    read = _refused(_write(tmp_path, header))
    assert [problem.line for problem in read.problems] == [4, 7]


@pytest.mark.parametrize(
    "name",
    [
        "FEATURE-Online_Payment.md",
        "payment.md",
        "feature-payment.md",
        "Feature-payment.md",
        "FEATURE-.md",
        "FEATURE--payment.md",
        "old-FEATURE-payment.md",
        "FEATURE-payment.mdx",
        "FEATURE-online payment.md",
        "FEATURE-\u043e\u043f\u043b\u0430\u0442\u0430.md",
        "FEATURE-payment\u0661.md",
    ],
)
def test_a_header_in_a_file_with_another_kind_of_name_is_refused(
    tmp_path: Path, name: str
) -> None:
    """team-progress-and-docs#TC-17: the name matters only when the file has a header."""
    _refused_once(_write(tmp_path, _READY, name), 1, f"`{name}`")
    assert _read(_write(tmp_path, ("title: a brief",), name)) is None
    assert _task(_write(tmp_path, _READY, "X-payment-2.md")).slug == "payment-2"


@pytest.mark.parametrize(
    ("header", "line", "names", "fixed"),
    [
        pytest.param(
            ("services: [api]",), 1, "`status`", _READY, id="no status at all"
        ),
        pytest.param(
            ("services: [api]", "status:"), 3, "`status`", _READY, id="an empty status"
        ),
        pytest.param(
            ("status: doing", "services: [api]"),
            2,
            "`doing`",
            _READY,
            id="an unknown status",
        ),
        pytest.param(
            ("status: Ready", "services: [api]"),
            2,
            "`Ready`",
            _READY,
            id="a status in capitals",
        ),
        pytest.param(
            ("status: ready",), 1, "`services`", _READY, id="no services at all"
        ),
        pytest.param(
            ("services: [api]", "status: in-progress"),
            3,
            "`owner`",
            ("services: [api]", "status: in-progress", "owner: octocat"),
            id="in-progress, no owner",
        ),
        pytest.param(
            ("services: [api]", "status: in-progress", "owner:"),
            4,
            "`owner`",
            ("services: [api]", "status: in-progress", "owner: octocat"),
            id="in-progress, an empty owner",
        ),
        pytest.param(
            ("status: done", "services: [api]", "closed: 2026-12-24"),
            2,
            "`owner`",
            ("status: done", "services: [api]", "closed: 2026-12-24", "owner: hubot"),
            id="done, no owner",
        ),
        pytest.param(
            ("status: done", "services: [api]", "owner: hubot"),
            2,
            "`closed`",
            ("status: done", "services: [api]", "closed: 2026-12-24", "owner: hubot"),
            id="done, no closed",
        ),
        pytest.param(
            ("status: dropped", "services: [api]", "closed:"),
            4,
            "`closed`",
            ("status: dropped", "services: [api]", "closed: 2026-12-24"),
            id="dropped, an empty closed",
        ),
        pytest.param(
            ("status: blocked", "services: [api]"),
            2,
            "`depends-on`",
            ("status: blocked", "services: [api]", "depends-on: refund-table"),
            id="blocked, no depends-on",
        ),
        pytest.param(
            ("status: blocked", "services: [api]", "depends-on: [ ]"),
            4,
            "`depends-on`",
            ("status: blocked", "services: [api]", 'depends-on: ["the contract"]'),
            id="blocked, an empty list",
        ),
    ],
)
def test_a_status_without_what_it_requires_is_refused(
    tmp_path: Path,
    header: tuple[str, ...],
    line: int,
    names: str,
    fixed: tuple[str, ...],
) -> None:
    _refused_once(_write(tmp_path, header), line, names)
    _task(_write(tmp_path, fixed))


def test_the_statuses_stand_in_the_order_of_the_page() -> None:
    assert list(task_header.STATUSES) == [*_OPEN, "done", "dropped"]
    assert list(task_header.OPEN_STATUSES) == [*_OPEN]


@pytest.mark.parametrize("status", [*_OPEN, "done", "dropped"])
@pytest.mark.parametrize("day", ["2026-12-24", "soon"])
def test_only_a_closed_task_has_a_day_in_closed(
    tmp_path: Path, status: str, day: str
) -> None:
    """A day that is no date either is named once, with the one remedy that fits."""
    header = (
        f"status: {status}",
        "services: [api]",
        "owner: octocat",
        "depends-on: refund-table",
    )
    path = _write(tmp_path, (*header, f"closed: {day}"))
    if status in _OPEN:
        _refused_once(path, 6, f"`{status}`")
        assert _task(_write(tmp_path, (*header, "closed:"))).closed is None
    elif day == "soon":
        _refused_once(path, 6, "`soon`")
    else:
        assert _task(path).closed == date(2026, 12, 24)


@pytest.mark.parametrize(
    "day",
    [
        "2026-2-3",
        "20261224",
        "2026-W52-4",
        "24.12.2026",
        "2026-12-24T10:00",
        "2026-12-24 and later",
        '"2026-12-24"',
        "0000-01-01",
        "2026-13-01",
        "\u0662\u0660\u0662\u0666-12-24",
    ],
)
def test_a_closed_that_is_no_date_is_refused(tmp_path: Path, day: str) -> None:
    header = ("status: dropped", "services: [api]")
    _refused_once(_write(tmp_path, (*header, f"closed: {day}")), 4, f"`{day}`")
    assert _task(_write(tmp_path, (*header, "closed: 2026-12-24"))).closed


@pytest.mark.parametrize(
    ("field", "value", "names"),
    [
        ("services", "[api, web", "bracket"),
        ("services", "api, web]", "bracket"),
        ("services", "[", "bracket"),
        ("services", "[api, , web]", "comma"),
        ("services", "api,", "comma"),
        ("services", '[api, "web]', "quote"),
        ("depends-on", "[refund-table, \"the client's answer]", "quote"),
        ("depends-on", 'the "answer', "quote"),
        ("depends-on", "the client's answer", "`the client's answer`"),
        ("depends-on", "\u201cthe answer\u201d", "`\u201cthe answer\u201d`"),
        ("depends-on", "'the answer'", "`'the answer'`"),
        ("depends-on", '"the answer" of the client', '`"the answer" of the client`'),
        ("depends-on", '["", refund-table]', '`""`'),
        ("depends-on", '" "', '`" "`'),
        ("depends-on", "Refund-Table", "`Refund-Table`"),
        ("depends-on", "refund_table", "`refund_table`"),
        ("depends-on", "-refund-table", "`-refund-table`"),
        ("depends-on", "refund-table\u0661", "`refund-table\u0661`"),
    ],
)
def test_a_list_that_does_not_read_is_refused(
    tmp_path: Path, field: str, value: str, names: str
) -> None:
    others = [line for line in _READY if not line.startswith(field)]
    header = (*others, f"{field}: {value}")
    _refused_once(_write(tmp_path, header), len(header) + 1, names)
    _task(_write(tmp_path, (*others, f"{field}: [refund-table, gift-cards]")))


@pytest.mark.parametrize(
    "owner",
    [
        "octo cat",
        "-octocat",
        ".octocat",
        "octocat;id",
        "octocat@example.test",
        "$(touch pwned)",
        "@octocat",
        "octocat@",
        "octocat@example",
        "octo cat@example.test",
        "octocat:x@example.test",
        "octocat@example.test/api",
        "octocat, hubot",
        "\u043ectocat",
        "octocat\u0661",
    ],
)
def test_an_owner_that_is_no_login_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: str
) -> None:
    """team-progress-and-docs#TC-18"""
    monkeypatch.chdir(tmp_path)  # where a command in the value would leave its file
    path = _write(tmp_path, ("status: ready", f"owner: {owner}", "services: [api]"))
    _refused_once(path, 3, f"`{owner}`")
    # The one remedy that names the part before the sign is the e-mail address's.
    [problem] = _refused(path).problems
    assert ("before the `@`" in problem.text) == (owner == "octocat@example.test")
    assert [entry.name for entry in tmp_path.iterdir()] == [_NAME]


@pytest.mark.parametrize("owner", ["octocat", "octo-cat", "octo-cat_team", "octo.cat"])
def test_a_login_reads(tmp_path: Path, owner: str) -> None:
    """team-progress-and-docs#TC-18, the control"""
    task = _task(_write(tmp_path, (*_READY, f"owner: {owner}")))
    assert task.owner == owner


_BAD_ADDRESSES = [
    "https://x/$(touch pwned)/1",
    f"{_PULL};id #/1",
    f"{_PULL} #/1",
    "https://github.com/example/api /pull/1",
    "https://github.com/example/`id`/pull/1",
    "https://github.com/example/api&&id/pull/1",
    "http://github.com/example/api/pull/12",
    "https://github.com/example/api/pull",
    "https://github.com/example/api/pull/",
    f"{_PULL}/files",
    f"{_PULL}a",
    f"{_PULL}?x=1",
    f"{_PULL}#discussion",
    "https://git.example.test/My%zzTeam/api/pull/3",
    "https://git.example.test/My%2/pull/3",
    "https://git.example.test/12",
    "https:///example/api/pull/12",
    "https://-git.example.test/api/pull/12",
    "https://git.example-/api/pull/12",
    "https://git.example-:8443/api/pull/12",
    "https://git.example.test:844300/api/pull/12",
    "https://git.example.test:/api/pull/12",
    "https://git.example.test:https/api/pull/12",
    "https://[::1]/example/api/pull/12",
    "https://g\u0456thub.com/example/api/pull/12",
    "https://github.com/example/api/pull/\u0661\u0662",
    f'"{_PULL}"',
    f"<{_PULL}>",
    "example/api#12",
    "12",
]


@pytest.mark.parametrize("address", _BAD_ADDRESSES)
def test_an_address_that_is_no_pull_request_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    """team-progress-and-docs#TC-19"""
    monkeypatch.chdir(tmp_path)  # where a command in the value would leave its file
    path = _write(tmp_path, (*_READY, f"pull-requests: [{_PULL}, {address}]"))
    _refused_once(path, 4, "`pull-requests`")
    assert [entry.name for entry in tmp_path.iterdir()] == [_NAME]
    assert not task_header.may_go_to_gh(address)


def test_the_addresses_of_pull_requests_read_in_order_and_only_github_goes_to_gh(
    tmp_path: Path,
) -> None:
    """team-progress-and-docs#TC-19, the control"""
    addresses = (
        "https://git.example.test:8443/team/api/-/merge_requests/7",
        _PULL,
        "https://git.example.test/My%20Team/api/pull/3",
    )
    header = (*_READY, f"pull-requests: [{', '.join(addresses)}]")
    assert _task(_write(tmp_path, header)).pull_requests == (
        PullRequest(addresses[0], for_gh=False),
        PullRequest(addresses[1], for_gh=True),
        PullRequest(addresses[2], for_gh=False),
    )


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh on this machine")
def test_the_planted_command_does_leave_a_file_when_a_shell_gets_it(
    tmp_path: Path,
) -> None:
    """The planted positive of the two cases above that look for a file nobody asked for."""
    subprocess.run(["sh", "-c", "echo $(touch pwned)"], cwd=tmp_path, check=True)
    assert [entry.name for entry in tmp_path.iterdir()] == ["pwned"]


_AROUND_A_PASSWORD = pytest.mark.parametrize(
    ("before", "after"),
    [
        ("https://octocat:", "@git.example.test/team/api/pull/3"),
        ("ssh://octocat:", "@git.example.test/team/api/pull/3"),
        ("https://git.example.test/team/api/pull/3?token=", ""),
        ("https://git.example.test/team/api/pull/3#", ""),
        ("https://git.example.test/team/api/pull/3;token=", ""),
    ],
    ids=["user", "another scheme", "query", "fragment", "semicolon"],
)


@pytest.mark.parametrize(
    "field", ["status", "owner", "depends-on", "pull-requests", "closed"]
)
@_AROUND_A_PASSWORD
def test_an_address_that_may_hold_a_password_is_refused_and_not_shown(
    tmp_path: Path, field: str, before: str, after: str
) -> None:
    """A comma may stand inside a password, so in a list no other entry is shown either."""
    parts = ("made-up", "sample")
    required = {
        "status": "ready",
        "services": "[api]",
        **({"status": "dropped"} if field == "closed" else {}),
    }
    for secret in (parts[0], ",".join(parts)):
        header = {**required, field: f"{before}{secret}{after}"}
        path = _write(tmp_path, [f"{name}: {value}" for name, value in header.items()])
        for problem in _refused(path).problems:
            assert f"`{field}`" in problem.text
            assert not [part for part in parts if part in problem.text], problem
            assert "before the `@`" not in problem.text
    # Without such a sign the value is shown, as any other refused one.
    header = {**required, field: "https://git.example.test/made-up"}
    path = _write(tmp_path, [f"{name}: {value}" for name, value in header.items()])
    [problem] = _refused(path).problems
    assert "`https://git.example.test/made-up`" in problem.text


def test_an_address_without_its_scheme_shows_no_password_in_pull_requests(
    tmp_path: Path,
) -> None:
    parts = ("made-up", "sample")
    for secret in (parts[0], ",".join(parts)):
        line = f"pull-requests: octocat:{secret}@git.example.test/team/api/pull/3"
        path = _write(tmp_path, (*_READY, line))
        _refused_once(path, 4, "`pull-requests`")
        [problem] = _refused(path).problems
        assert not [part for part in parts if part in problem.text], problem


def test_an_entry_beside_such_an_address_is_not_called_an_address(
    tmp_path: Path,
) -> None:
    line = 'depends-on: [Refund-Table, "see https://example.test/x?y=1"]'
    path = _write(tmp_path, (*_READY, line))
    _refused_once(path, 4, "`depends-on` holds ")
    [problem] = _refused(path).problems
    assert "`depends-on` holds an address" not in problem.text
    assert "y=1" not in problem.text


@_AROUND_A_PASSWORD
def test_a_service_reads_as_typed_and_a_message_about_it_shows_no_password(
    tmp_path: Path, before: str, after: str
) -> None:
    """The team map judges the names, so the one who does names them by the reader's rule."""
    parts = ("made-up", "sample")
    for secret in (parts[0], ",".join(parts)):
        typed = f"{before}{secret}{after}"
        path = _write(tmp_path, ("status: ready", f"services: [api, {typed}]"))
        names = _task(path).services
        assert names == ("api", *typed.split(","))
        for name in names:
            shown = task_header.shown_value(", ".join(names), name)
            assert shown and not [part for part in parts if part in shown], shown
    assert task_header.shown_value("api, web", "web") == "`web`"
    plain = "https://git.example.test/made-up"
    assert task_header.shown_value(plain, plain) == f"`{plain}`"
    assert task_header.shown_value("we\u202eb", "we\u202eb") == "`we?b`"


def test_every_problem_of_a_file_is_named_in_the_order_of_its_lines(
    tmp_path: Path,
) -> None:
    header = (
        "closed: tomorrow",
        "status: dropped",
        "pull-requests: [example/api/12, 12]",
        "owner: octo cat",
        "depends-on: [Refund, refund-table, the answer]",
        "services: [api,]",
        "owner: hubot",
        "- web",
    )
    read = _refused(_write(tmp_path, header, "payment.md"))
    # The owner is given twice, and the last line goes on from it: nothing is said about the
    # login itself, because which one counts is not known.
    assert [problem.line for problem in read.problems] == [1, 2, 4, 4, 6, 6, 7, 8, 9]


def test_a_refused_value_is_shown_without_control_characters(tmp_path: Path) -> None:
    hidden = "\u202e\u200b\ufeff\u2028"
    for header in (
        (f"status: rea{hidden}dy", "services: [api]"),
        (*_READY, f"owner: octo{hidden}cat"),
        (*_READY, f"depends-on: Refund{hidden}table"),
        (*_READY, f"pull-requests: https{hidden}x"),
        ("status: dropped", "services: []", f"closed: 2026{hidden}x"),
    ):
        [problem] = _refused(_write(tmp_path, header)).problems
        assert "????" in problem.text and problem.text.isprintable()
    name = f"FEATURE-{hidden}.md"
    read = task_header.read_task(name, b"---\nstatus: ready\nservices:\n---\n")
    assert isinstance(read, Unreadable)
    assert "????" in read.problems[0].text and read.problems[0].text.isprintable()


@pytest.mark.parametrize(
    "character", ["\x01", "\x1b", "\x1f", "\x7f", "\x80", "\x85", "\x9f"]
)
def test_a_control_character_in_the_header_is_refused(
    tmp_path: Path, character: str
) -> None:
    path = _write(tmp_path, (*_READY, f'depends-on: "the{character}answer"'))
    problems = _refused(path).problems
    assert [problem.line for problem in problems] == [4]
    assert "control character" in problems[0].text and problems[0].text.isprintable()


@pytest.mark.parametrize(
    ("header", "name", "ranges"),
    [
        (("owner: \u043e\u043a\u0442\u043e",), _NAME, ("a to z", "A to Z", "0 to 9")),
        (
            ("depends-on: \u0432\u043e\u0437\u0432\u0440\u0430\u0442",),
            _NAME,
            ("a to z", "0 to 9"),
        ),
        (
            (
                "pull-requests: https://git.example.test/\u043e\u043f\u043b\u0430\u0442\u0430/pull/3",
            ),
            _NAME,
            ("a to z", "A to Z", "0 to 9"),
        ),
        (
            ("owner:",),
            "FEATURE-\u043e\u043f\u043b\u0430\u0442\u0430.md",
            ("A to Z", "a to z", "0 to 9"),
        ),
    ],
    ids=["owner", "slug", "address", "file name"],
)
def test_a_value_in_another_script_is_told_which_letters_are_meant(
    tmp_path: Path, header: tuple[str, ...], name: str, ranges: tuple[str, ...]
) -> None:
    [problem] = _refused(_write(tmp_path, (*_READY, *header), name)).problems
    assert [each for each in ranges if each not in problem.text] == []


@pytest.mark.parametrize(
    ("header", "name", "rule"),
    [
        (("depends-on: -refund-table",), _NAME, "first"),
        (("owner:",), "FEATURE--online-payment.md", "first"),
        (("owner: -octocat",), _NAME, "first"),
        (
            ("pull-requests: https://git.example.test:844300/team/api/pull/3",),
            _NAME,
            "port",
        ),
        (
            ("pull-requests: https://git_host.example.test/team/api/pull/3",),
            _NAME,
            "host holds only",
        ),
    ],
    ids=["slug", "file name", "owner", "port", "host"],
)
def test_the_remedy_names_the_rule_that_the_value_breaks(
    tmp_path: Path, header: tuple[str, ...], name: str, rule: str
) -> None:
    [problem] = _refused(_write(tmp_path, (*_READY, *header), name)).problems
    assert rule in problem.text.partition("; to fix, ")[2]


def test_a_field_without_a_space_after_its_colon_is_told_that_the_space_is_missing(
    tmp_path: Path,
) -> None:
    """Below an empty field it could be that field's value, such as a host with its port, so it is
    refused. A name that stands deeper has its space, and is not told so."""

    def remedy(line: str) -> str:
        header = (*_READY, "owner:", "", line)
        [problem] = _refused(_write(tmp_path, header)).problems
        assert problem.line == 6
        return problem.text.partition("; to fix, ")[2]

    assert "a space after the colon" in remedy("priority:high")
    assert "a space after the colon" not in remedy("  priority: high")
    assert "a space after the colon" not in remedy("  priority:high")
    task = _task(_write(tmp_path, (*_READY, "owner:", "", "priority: high")))
    assert [note.line for note in task.notes] == [6]


def test_a_day_in_other_digits_is_told_which_digits_are_meant(tmp_path: Path) -> None:
    day = "\u0662\u0660\u0662\u0666-\u0661\u0662-\u0662\u0664"
    header = ("status: dropped", "services: []", f"closed: {day}")
    [problem] = _refused(_write(tmp_path, header)).problems
    assert "0 to 9" in problem.text


# --- no header, and not readable ------------------------------------------------------------


def test_a_header_that_never_closes_is_refused_and_not_passed_over(
    tmp_path: Path,
) -> None:
    """team-progress-and-docs#TC-23"""
    path = tmp_path / _NAME
    path.write_text("---\nstatus: blocked\n\n# Pay online\n", encoding="utf-8")
    _refused_once(path, 1, "`---`")
    path.write_text("---\ntitle: a brief\n\n# Pay online\n", encoding="utf-8")
    assert _read(path) is None


@pytest.mark.parametrize(
    "field", ["status", "services", "owner", "depends-on", "pull-requests", "closed"]
)
@pytest.mark.parametrize("typed", [str, str.capitalize, str.upper])
def test_one_field_is_enough_to_make_a_block_a_header(
    tmp_path: Path, field: str, typed: Callable[[str], str]
) -> None:
    path = _write(tmp_path, ("title: a brief", f"{typed(field)}:"))
    _refused(path)
    path.write_text(f"---\ntitle: a brief\n{typed(field)}:\n", encoding="utf-8")
    _refused_once(path, 1, "`---`")


def test_a_field_beside_a_code_block_still_makes_a_header(tmp_path: Path) -> None:
    header = ("title: a brief", "status: ready", "```yaml", "owner: octocat", "```")
    read = _refused(_write(tmp_path, header))
    assert [problem.line for problem in read.problems] == [1, 4, 6]


def test_a_header_whose_closing_line_is_missing_above_a_rule_in_the_text_is_refused(
    tmp_path: Path,
) -> None:
    """The next `---` closes the block, so the text between is named, once."""
    body = "# Pay online\n\nSome words.\n\nMore words.\n\n---\n\nThe end.\n"
    path = tmp_path / _NAME
    path.write_text("\n".join(("---", *_READY, "", body)), encoding="utf-8")
    _refused_once(path, 5, "field: value")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "# A brief\n\nstatus: ready\n",
        "# A brief\n\n---\nstatus: ready\nservices: [api]\n---\n",
        "---\ntitle: a brief\n---\n\nstatus: ready\n",
        "---\n---\nstatus: ready\n",
        "----\nstatus: ready\nservices: [api]\n---\n",
        "---\ntitle: a brief\n\n```yaml\nstatus: ready\n```\n---\n",
        "---\n\nA brief.\n\n```yaml\nstatus: ready\n```\n",
        "---\nTitle: a brief\nState: ready\n---\n",
        "---\nTitle: a brief\n\n```yaml\nStatus: ready\n```\n---\n",
    ],
    ids=[
        "empty",
        "no block",
        "lower down",
        "title only",
        "empty block",
        "four signs",
        "in a code block",
        "in a code block, no closing line",
        "other names with a capital",
        "with a capital, in a code block",
    ],
)
def test_a_file_without_one_of_the_fields_on_top_has_no_header(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / _NAME
    path.write_text(text, encoding="utf-8")
    assert _read(path) is None
    assert _read(_write(tmp_path, _READY)) is not None


_BLOCK = "---\nstatus: blocked\nservices: [api]\n---\n"


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (f"\n{_BLOCK}\n# A title\n", 2),
        (f"<!-- from the template -->\n{_BLOCK}", 2),
        (f"# A title\n\n{_BLOCK}", 3),
        (f"---\ntitle: a brief\n---\n\n{_BLOCK}", 5),
        (f"---\n\n# A title\n\n{_BLOCK}", 5),
        ("# A title\n---\n\ntitle: a brief\nStatus: ready\n---\n", 2),
        ("", None),
        ("# A brief\n\nstatus: ready\n", None),
        ("# A brief\n\n---\nstatus: ready\n", None),
        ("# A brief\n\n---\n\nThe text.\n\nOwner: the team\n\n---\n", None),
        ("# A brief\n\n---\ntitle: a brief\n---\nstatus: ready\n\n---\n", None),
        (f"# How to write a task\n\n```text\n{_BLOCK}```\n", None),
    ],
    ids=[
        *("an empty line", "a comment", "a heading", "a block of other names"),
        *("a line across the page", "a capital, below another name"),
        *("empty", "no block", "no closing line", "text between two lines"),
        *("a field below a block of other names", "in a code block"),
    ],
)
def test_a_header_below_the_first_line_is_found_with_its_line(
    tmp_path: Path, text: str, line: int | None
) -> None:
    """`read_task` finds none in these. A file that has one of its own at the top is not asked about."""
    path = tmp_path / _NAME
    for start in ("", "\ufeff"):
        path.write_text(start + text, encoding="utf-8", newline="\r\n")
        assert _read(path) is None
        assert task_header.header_below(path.read_bytes()) == line


@pytest.mark.parametrize(
    ("content", "line"),
    [
        ("---\nstatus: ready\nservices:\n---\n# Caf\u00e9\n".encode("latin-1"), 5),
        ("---\r\nstatus: ready\r\n# Caf\u00e9\r\n".encode("latin-1"), 3),
        ("# A brief about a caf\u00e9\n".encode("latin-1"), 1),
        ("---\nstatus: ready\nservices:\n---\n".encode("utf-16"), 1),
        ("---\nstatus: ready\n# Caf\u00e9\n".encode("utf-16-le"), 1),
        (b"---\nstatus: ready\n\x00\n# Caf\xe9\n", 3),
        (b"---\nstatus: ready\n# Caf\xe9\n\x00\n", 3),
    ],
    ids=[
        "Latin-1",
        "CRLF",
        "a brief",
        "UTF-16 with a mark",
        "UTF-16 without one",
        "a NUL above the byte",
        "a NUL below the byte",
    ],
)
def test_bytes_that_are_not_utf_8_are_not_readable(
    tmp_path: Path, content: bytes, line: int
) -> None:
    path = tmp_path / _NAME
    path.write_bytes(content)
    _refused_once(path, line, "is not UTF-8")


@pytest.mark.parametrize(
    ("content", "line"),
    [
        (b"---\nstatus: ready\nservices:\n---\n\n# Pay \x00online\n", 6),
        (b"---\nstatus: rea\x00dy\nservices:\n---\n", 2),
        (b"# A brief\n\nabout\x00\n", 3),
        ("---\nstatus: ready\nservices:\n---\n".encode("utf-16-le"), 1),
        ("---\nstatus: ready\nservices:\n---\n".encode("utf-16-be"), 1),
    ],
    ids=[
        "in the text",
        "in the header",
        "a brief",
        "UTF-16 in plain letters",
        "UTF-16 the other way round",
    ],
)
def test_a_nul_is_not_readable_and_is_called_what_it_is(
    tmp_path: Path, content: bytes, line: int
) -> None:
    """Such a file is UTF-8 by its bytes, so a message that it is not would be untrue."""
    path = tmp_path / _NAME
    path.write_bytes(content)
    _refused_once(path, line, "NUL")
    assert "is not UTF-8" not in _refused(path).problems[0].text


@pytest.mark.parametrize(
    ("name", "slug"),
    [(_NAME, "online-payment"), ("payment.md", None), ("FEATURE-Payment.md", None)],
)
def test_a_file_that_does_not_read_still_names_its_slug(
    tmp_path: Path, name: str, slug: str | None
) -> None:
    """So a task that waits for it is not told that there is no such task."""
    path = tmp_path / name
    for content in (
        b"---\nstatus: doing\nservices: [api]\n---\n",
        b"---\nstatus: ready\n",
        b"---\nstatus: ready\n# Caf\xe9\n",
    ):
        path.write_bytes(content)
        assert _refused(path).slug == slug


# --- the two public checks ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "login"),
    [
        ("octocat", True),
        ("0ctocat", True),
        ("o", True),
        ("octo-cat_team.x", True),
        ("", False),
        ("octocat\n", False),
        ("_octocat", False),
        ("--help", False),
        ("octo/cat", False),
        ("\u043e\u043a\u0442\u043e", False),
        ("\u0661octocat", False),
    ],
)
def test_what_is_a_login(value: str, login: bool) -> None:
    assert task_header.is_login(value) is login


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        (_PULL, True),
        ("https://github.com/octo-cat_team/.github/pull/1", True),
        (f"{_PULL}\n", False),
        (f" {_PULL}", False),
        ("https://github.com:443/example/api/pull/12", False),
        ("https://github.com/example/a%70i/pull/12", False),
        ("https://github.com/example/../pull/12", False),
        ("https://github.com/example/./pull/12", False),
        ("https://github.com/-example/api/pull/12", False),
        ("https://github.com/example/api/issues/12", False),
        ("https://github.com/example/api/tree/pull/12", False),
        ("https://github.com/api/pull/12", False),
        ("https://github.com.example.test/example/api/pull/12", False),
        ("https://git.example.test/example/api/pull/12", False),
        ("https://octocat@github.com/example/api/pull/12", False),
        ("", False),
    ],
)
def test_which_address_may_go_to_gh(address: str, allowed: bool) -> None:
    assert task_header.may_go_to_gh(address) is allowed


_PRINTABLE = [chr(number) for number in range(0x20, 0x7F)]
_LETTERS_AND_DIGITS = string.ascii_letters + string.digits
_IN_A_LOGIN = _LETTERS_AND_DIGITS + "-_."
_IN_A_SLUG = string.ascii_lowercase + string.digits


def _kept(folder: Path, field: str, text: str) -> bool:
    """Whether the reader takes `text` in `field` and gives it back whole, as it was typed."""
    read = _read(_write(folder, (*_READY, f"{field}: {text}")))
    assert read is not None
    if isinstance(read, Unreadable):
        return False
    given: dict[str, tuple[str | None, ...]] = {
        "owner": (read.owner,),
        "depends-on": read.depends_on,
        "pull-requests": tuple(each.address for each in read.pull_requests),
    }
    return given[field] == (text,)


# A text with a gap in the place itself, the characters the design lets the reader take there, and
# those with which the text may go into a command. The letters after a gap are no hex digits, because
# `%` with two of them is allowed in a path. To the reader the owner and the repository are parts of
# a path, and a `/` in a host, a port or a number ends it, so there it takes a `/` too.
@pytest.mark.parametrize(
    ("field", "place", "read", "to_command"),
    [
        ("owner", "{}octocat", _LETTERS_AND_DIGITS, _LETTERS_AND_DIGITS),
        ("owner", "hub{}ot", _IN_A_LOGIN, _IN_A_LOGIN),
        ("depends-on", "{}refund-table", _IN_A_SLUG, ""),
        ("depends-on", "refund{}table", _IN_A_SLUG + "-", ""),
        (
            "pull-requests",
            "https://github.com/hub{}ot/api/pull/12",
            _IN_A_LOGIN + "/",
            _IN_A_LOGIN,
        ),
        (
            "pull-requests",
            "https://github.com/hubot{}/api/pull/12",
            _IN_A_LOGIN,
            _IN_A_LOGIN,
        ),
        (
            "pull-requests",
            "https://github.com/example/{}api/pull/12",
            _IN_A_LOGIN,
            _IN_A_LOGIN,
        ),
        (
            "pull-requests",
            "https://github.com/example/a{}pi/pull/12",
            _IN_A_LOGIN + "/",
            _IN_A_LOGIN,
        ),
        (
            "pull-requests",
            "https://github.com/example/api/pull/{}12",
            string.digits,
            string.digits,
        ),
        (
            "pull-requests",
            "https://github.com/example/api/pull/1{}2",
            string.digits + "/",
            string.digits,
        ),
        (
            "pull-requests",
            "https://github.com/example/api/pull/12{}",
            string.digits,
            string.digits,
        ),
        (
            "pull-requests",
            "https://{}git.example.test/team/api/pull/12",
            _LETTERS_AND_DIGITS,
            "",
        ),
        (
            "pull-requests",
            "https://git{}example.test/team/api/pull/12",
            _LETTERS_AND_DIGITS + "-./",
            "",
        ),
        (
            "pull-requests",
            "https://git.example.test{}/team/api/pull/12",
            _LETTERS_AND_DIGITS,
            "",
        ),
        (
            "pull-requests",
            "https://git.example.test:{}84/team/api/pull/12",
            string.digits,
            "",
        ),
        (
            "pull-requests",
            "https://git.example.test:8{}4/team/api/pull/12",
            string.digits + "/",
            "",
        ),
        (
            "pull-requests",
            "https://git.example.test:84{}/team/api/pull/12",
            string.digits,
            "",
        ),
        (
            "pull-requests",
            "https://git.example.test/team/a{}pi/pull/12",
            _IN_A_LOGIN + "/",
            "",
        ),
    ],
    ids=[
        "login, first",
        "login",
        "slug, first",
        "slug",
        "owner in an address",
        "owner in an address, last",
        "repository, first",
        "repository",
        "number, first",
        "number",
        "number, last",
        "host, first",
        "host",
        "host, last",
        "port, first",
        "port",
        "port, last",
        "path",
    ],
)
def test_no_other_printable_character_passes(
    tmp_path: Path, field: str, place: str, read: str, to_command: str
) -> None:
    """A login and an address go into a command, so each place takes the characters of its form and
    no other: 95 printable ones are tried in each place, by the reader and by the check that the
    commands use."""
    assert len(_PRINTABLE) == 95 and set(read) < set(_PRINTABLE)
    # Twice too: one double quote alone is refused as an open one, before the form is asked.
    assert {
        char
        for char in _PRINTABLE
        for text in (char, char * 2)
        if _kept(tmp_path, field, place.format(text))
    } == set(read)
    check = task_header.is_login if field == "owner" else task_header.may_go_to_gh
    assert {
        char
        for char in _PRINTABLE
        for text in (char, char * 2)
        if check(place.format(text))
    } == set(to_command)
