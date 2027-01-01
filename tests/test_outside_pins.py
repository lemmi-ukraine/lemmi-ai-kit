"""`outside_pins.py` names a known hole and a digest that is not its maker's, and never passes over what it could not ask.

A server of this test stands for both outside addresses, so nothing leaves the machine.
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
from outside_pins import digests, holes, locks, main, packages

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _REPO_ROOT / "tests" / "outside_pins.py"
_SHIPPED = "plugins/operations/skills/flow-mapping/scripts/ts_symbols.py.lock"
_OURS, _OTHER = "a" * 64, "b" * 64
_PROGRAMS = ("prog", "prog.exe")
_VENDOR = "plugins/core/vendor/fff"


class _Outside(HTTPServer):
    known: dict[tuple[str, str], str] = {}  # a hole's id, by package and version
    published: dict[str, str] = {}  # what the maker's file beside each program holds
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
        if self.path == "/elsewhere":  # no hole there, whatever the question was
            self._send('{"results": [{}]}')
        elif stored := self.server.published.get(self.path.removeprefix("/stored/")):
            self._send(stored)
        else:  # GitHub answers for each file of a release with an address of its store
            released = re.fullmatch(
                r"/\w+/r/releases/download/v1/(.+)\.sha256", self.path
            )
            self.send_response(302 if released else 404)
            self.send_header("Location", f"/stored/{released[1] if released else ''}")
            self.end_headers()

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
    server.published = {name: f"{_OURS}  {name}\n" for name in _PROGRAMS}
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


def _program(maker: str) -> dict[str, str]:
    """The two files of a bundled program, whose page links to release v1 of that repository."""
    return {
        f"{_VENDOR}/README.md": f"From [P v1]({maker}/releases/tag/v1).\n",
        f"{_VENDOR}/SHA256SUMS": "".join(f"{_OURS}  {name}\n" for name in _PROGRAMS),
    }


def _run(root: Path, address: str, lock: str) -> int:
    """The whole script over a repository with that lock file and a program of the maker's."""
    maker = f"{address}/o/r"
    return main(
        _planted(root, {"uv.lock": lock} | _program(maker)), address + "/v1", maker
    )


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
    ("known", "published", "code", "line"),
    [
        ({}, _OURS, 0, "nothing found"),
        ({("a", "1.0"): "X-1"}, _OURS, 1, "HOLE uv.lock: a 1.0: X-1"),
        ({}, _OTHER, 1, f"DIGEST prog.exe: {_OURS} here, {_OTHER} in v1"),
    ],
    ids=["nothing", "a-hole", "another-digest"],
)
def test_the_exit_code_says_whether_something_was_found(
    outside: tuple[_Outside, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    known: dict[tuple[str, str], str],
    published: str,
    code: int,
    line: str,
) -> None:
    server, address = outside
    server.known = known
    server.published["prog.exe"] = f"{published}  prog.exe\n"
    assert _run(tmp_path, address, _lock(("a", "1.0"))) == code
    said = capsys.readouterr().out.splitlines()
    assert sorted(said) == sorted(
        ["asked about the 1 packages of uv.lock", "compared 2 digests with v1", line]
    )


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
        (
            f'{_OK}\r\n{{"results": []}}',
            r"ValueError: \S+ gave 0 answers to 1 questions",
        ),
        (
            f'{_OK}\r\n{{"results": [{{"error": "down"}}]}}',
            r"ValueError: \S+ gave only a part of its answer about a 1\.0: \['error'\]",
        ),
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
        "an-answer-of-another-form",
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
    assert _run(tmp_path, address, _lock(("a", "1.0"))) == 2
    said = capsys.readouterr().out
    assert len(server.asked) == 1, "the question was put"
    assert re.search(rf"(?m)^NOT CHECKED holes: ValueError: uv\.lock: {error}", said), (
        said
    )
    assert "compared 2 digests with v1" in said, "the other part ran all the same"


@pytest.mark.parametrize("broken", ["1.lock", "3/2.lock"])
def test_a_hole_is_named_although_another_file_cannot_be_read(
    outside: tuple[_Outside, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    broken: str,
) -> None:
    server, address = outside
    server.known = {("a", "1.0"): "X-1"}
    root = _planted(tmp_path, {"2.lock": _lock(("a", "1.0")), broken: "no lock"})
    assert main(root, address, address) == 2
    said = capsys.readouterr().out
    assert "HOLE 2.lock: a 1.0: X-1" in said
    assert f"NOT CHECKED holes: ValueError: {broken}: " in said


@pytest.mark.parametrize(
    ("published", "error"),
    [
        ("", r"OSError: \S+/v1/prog\.exe\.sha256: HTTP Error 404"),
        ("<html>", r"ValueError: \S+/v1/prog\.exe\.sha256 does not begin with a"),
        ("a" * 63, r"ValueError: \S+/v1/prog\.exe\.sha256 does not begin with a"),
        ("a" * 65, r"ValueError: \S+/v1/prog\.exe\.sha256 does not begin with a"),
    ],
    ids=["no-file", "a-page", "too-short", "too-long"],
)
def test_a_release_that_gives_no_digest_is_no_pass(
    outside: tuple[_Outside, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    published: str,
    error: str,
) -> None:
    server, address = outside
    server.published["prog.exe"] = published
    assert _run(tmp_path, address, _lock(("a", "1.0"))) == 2
    said = capsys.readouterr().out
    assert re.search(f"(?m)^NOT CHECKED digests: {error}", said), said
    assert "asked about the 1 packages of uv.lock" in said


def test_a_page_that_links_to_somebody_elses_release_is_no_pass(
    outside: tuple[_Outside, str], tmp_path: Path
) -> None:
    """A change can bring a program, its digest and a link to a release of its own, where all three agree."""
    address = outside[1]
    root = _planted(tmp_path, _program(f"{address}/stranger/r"))
    assert list(digests(root, f"{address}/stranger/r")) == [], "the three agree"
    with pytest.raises(ValueError, match="names no release of"):
        list(digests(root, f"{address}/o/r"))


def test_a_list_with_no_digest_is_no_pass(
    outside: tuple[_Outside, str], tmp_path: Path
) -> None:
    maker = f"{outside[1]}/o/r"
    root = _planted(tmp_path, _program(maker) | {f"{_VENDOR}/SHA256SUMS": ""})
    with pytest.raises(ValueError, match="lists no digest"):
        list(digests(root, maker))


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
    assert done.stdout.count("NOT CHECKED") == done.stdout.count("urlopen error") == 2
