"""`outside_pins.py` names a known hole with its file, and never passes over what it could not ask.

A server of this test stands for the outside address, so nothing leaves the machine.
"""

import json
import os
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from outside_pins import holes, locks, main, packages

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _REPO_ROOT / "tests" / "outside_pins.py"
_SHIPPED = "plugins/operations/skills/flow-mapping/scripts/ts_symbols.py.lock"


class _Outside(HTTPServer):
    known: dict[tuple[str, str], str] = {}  # a hole's id, by package and version
    asked: list[dict[str, Any]] = []
    reply = ""  # sent as it stands in place of the answer


class _Answer(BaseHTTPRequestHandler):
    server: _Outside  # pyright: ignore[reportIncompatibleVariableOverride]

    def log_message(self, format: str, *args: Any) -> None: ...

    def _send(self, text: str) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(text.encode())

    def do_GET(self) -> None:
        """Where a redirect leads, and there is no hole there, whatever the question was."""
        self._send('{"results": [{}]}')

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked += body["queries"]
        if self.server.reply:
            self.wfile.write(self.server.reply.encode())
            return
        results = [
            {"vulns": [{"id": known}]}
            if (known := self.server.known.get((q["package"]["name"], q["version"])))
            else {}
            for q in body["queries"]
        ]
        self._send(json.dumps({"results": results}))


@pytest.fixture
def outside() -> Iterator[tuple[_Outside, str]]:
    server = _Outside(("127.0.0.1", 0), _Answer)
    server.known, server.asked = {}, []
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield server, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def _planted(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    for words in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", str(root), *words], check=True)
    return root


_PYPI = '{ registry = "https://pypi.org/simple" }'


def _package(name: str, version: str, source: str = _PYPI) -> str:
    return f'[[package]]\nname = "{name}"\nversion = "{version}"\nsource = {source}\n'


def _lock(*pins: tuple[str, str]) -> str:
    return "version = 1\n" + "".join(_package(*pin) for pin in pins)


@pytest.mark.whole_surface  # every lock file that git holds
def test_the_live_lock_files_are_read_the_shipped_one_among_them() -> None:
    found = {
        lock.relative_to(_REPO_ROOT).as_posix(): packages(lock)
        for lock in locks(_REPO_ROOT)
    }
    assert {"uv.lock", _SHIPPED} <= found.keys()
    assert all(found.values()), found


def test_a_known_hole_is_named_with_its_file(
    outside: tuple[_Outside, str], tmp_path: Path
) -> None:
    server, address = outside
    root = _planted(
        tmp_path,
        {
            "uv.lock": _lock(("a", "1.0"), ("b", "2.0")),
            "pack/x.py.lock": _lock(("b", "1.9")),
            "tests/fixtures/old.lock": _lock(("b", "1.9")),
        },
    )
    server.known = {("b", "1.9"): "PYSEC-0000-1"}
    assert list(holes(root, address)) == ["HOLE pack/x.py.lock: b 1.9: PYSEC-0000-1"]
    assert sorted(
        (q["package"]["ecosystem"], q["package"]["name"], q["version"])
        for q in server.asked
    ) == [("PyPI", "a", "1.0"), ("PyPI", "b", "1.9"), ("PyPI", "b", "2.0")]


@pytest.mark.parametrize(
    ("known", "code", "last"),
    [
        ({}, 0, "nothing found"),
        ({("a", "1.0"): "X-1"}, 1, "HOLE uv.lock: a 1.0: X-1"),
    ],
    ids=["no-hole", "a-hole"],
)
def test_the_exit_code_says_whether_something_was_found(
    outside: tuple[_Outside, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    known: dict[tuple[str, str], str],
    code: int,
    last: str,
) -> None:
    server, address = outside
    server.known = known
    assert main(_planted(tmp_path, {"uv.lock": _lock(("a", "1.0"))}), address) == code
    said = capsys.readouterr().out.splitlines()
    assert said == ["asked about the 1 packages of uv.lock", last]


@pytest.mark.parametrize(
    ("lock", "error"),
    [
        (None, "holds no lock file"),
        ("version = 1\n", "pins no package"),
        (_lock() + _package("kit", "1", '{ editable = "." }'), "pins no package"),
        (
            _lock(("a", "1")) + _package("g", "1", '{ git = "https://x.invalid/g" }'),
            "cannot be asked about g",
        ),
        (
            _lock() + _package("p", "1", '{ registry = "https://x.invalid/simple" }'),
            "cannot be asked about p",
        ),
        (_lock(("a", "1")).replace("version = 1", "version = 2", 1), "format 2"),
        ("[[packages]]\n", "format None"),
        ("a@^1.0:\n", "uv.lock is no TOML"),
    ],
    ids=[
        "no-lock",
        "no-package",
        "only-the-project",
        "a-package-from-git",
        "a-package-from-another-registry",
        "a-newer-format",
        "another-format",
        "another-program's",
    ],
)
def test_what_cannot_be_asked_about_is_no_pass(
    outside: tuple[_Outside, str], tmp_path: Path, lock: str | None, error: str
) -> None:
    root = _planted(tmp_path, {"uv.lock": lock} if lock else {"a.txt": "a\n"})
    with pytest.raises(ValueError, match=error):
        list(holes(root, outside[1]))


_OK = "HTTP/1.0 200 OK\r\n"


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (f"{_OK}\r\n<html>down for repair</html>", "JSONDecodeError"),
        (f"{_OK}\r\n[]", "TypeError"),
        (f'{_OK}\r\n{{"results": [null]}}', "AttributeError"),
        (f'{_OK}\r\n{{"results": []}}', "ValueError: zip"),
        (
            f'{_OK}\r\n{{"results": [{{"next_page_token": "more"}}]}}',
            r"ValueError: \S+ gave only a part of its answer about a 1\.0",
        ),
        (
            f'{_OK}Content-Length: 99\r\n\r\n{{"results": [{{}}]}}',
            r"OSError: http\S+: IncompleteRead",
        ),
        ("HTTP/1.0 500 Broken\r\n\r\n", r"OSError: http\S+: HTTP Error 500"),
        (
            "HTTP/1.0 302 Found\r\nLocation: /elsewhere\r\n\r\n",
            r"OSError: http\S+: \S+/elsewhere answers in its place",
        ),
    ],
    ids=[
        "no-json",
        "another-shape",
        "an-empty-answer",
        "one-answer-too-few",
        "the-first-page-only",
        "cut-off",
        "an-error",
        "a-redirect-that-drops-the-question",
    ],
)
def test_an_answer_that_is_none_is_no_pass(
    outside: tuple[_Outside, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    reply: str,
    error: str,
) -> None:
    server, address = outside
    server.reply = reply
    assert main(_planted(tmp_path, {"uv.lock": _lock(("a", "1.0"))}), address) == 2
    said = capsys.readouterr().out
    assert len(server.asked) == 1, "the question was put"
    assert re.search(f"(?m)^NOT CHECKED holes: {error}", said), said


def test_a_hole_is_named_although_the_next_file_cannot_be_read(
    outside: tuple[_Outside, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    server, address = outside
    server.known = {("a", "1.0"): "X-1"}
    root = _planted(tmp_path, {"1.lock": _lock(("a", "1.0")), "2.lock": "no lock"})
    assert main(root, address) == 2
    said = capsys.readouterr().out
    assert "HOLE 1.lock: a 1.0: X-1" in said and "NOT CHECKED holes:" in said


def test_with_no_network_the_run_says_what_it_did_not_check() -> None:
    """The script as the workflow starts it, over this repository: the live files are read, and the network is shut."""
    nowhere = {
        name: "http://127.0.0.1:1"
        for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY")
    } | {"no_proxy": "", "NO_PROXY": ""}
    done = subprocess.run(
        [sys.executable, "-B", str(_SCRIPT)],
        capture_output=True,
        text=True,
        env=os.environ | nowhere,
        check=False,
    )
    assert done.returncode == 2, done
    assert done.stdout.count("NOT CHECKED") == done.stdout.count("urlopen error") == 1
