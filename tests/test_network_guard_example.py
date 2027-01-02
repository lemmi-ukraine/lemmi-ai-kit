"""The network guard that `test-conventions` prints, run as it stands on its page.

A project copies that code, so a hole in it is a hole in each of them. A planted suite reaches for the outside and
swallows every refusal, as real programs do, and a child pytest runs it under the printed `conftest.py`. Nothing leaves
this machine, because the guard refuses first. With a broken one it would be a question for a name that cannot exist
(`.invalid`) and an empty packet to an address that is kept for examples.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

_PAGE = (
    Path(__file__).resolve().parents[1]
    / "plugins/python/skills/test-conventions/references/harness-contract.md"
)
_HEADING = "## The network guard"
_WRITES_DOWN = '        refused.append(f"{host}:{port}")\n'

# Each test passes by itself: what the code under test did with the refusal is no failure of its own.
_SUITE = """\
import asyncio
import socket
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

KEPT_FOR_EXAMPLES = "203.0.113.7"


def ask(url):
    "What many programs do: no answer, so a default."
    try:
        return urllib.request.build_opener().open(url, timeout=5).read()
    except Exception:
        return b"a default"


class Hello(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def port():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Hello)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()


@pytest.fixture(scope="session")
def asks_when_the_run_ends():
    yield
    ask("http://last.invalid")


def test_outside_by_name():
    assert ask("http://name.invalid") == b"a default"


def test_here_after_a_guilty_test(port):
    assert ask(f"http://127.0.0.1:{port}") == b"hello"


def test_outside_in_a_thread():
    asking = threading.Thread(target=ask, args=("http://thread.invalid",))
    asking.start()
    asking.join()


def test_outside_through_asyncio():
    async def connect():
        try:
            await asyncio.open_connection("loop.invalid", 80)
        except OSError:
            pass

    asyncio.run(connect())


def test_here_through_asyncio(port):
    async def connect():
        _, writer = await asyncio.open_connection("localhost", port)
        writer.close()

    asyncio.run(connect())


def test_outside_by_number():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as quiet:
        with pytest.raises(ConnectionRefusedError):
            quiet.connect((KEPT_FOR_EXAMPLES, 9))


def test_outside_without_a_connection():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as quiet:
        with pytest.raises(ConnectionRefusedError):
            quiet.sendto(b"", (KEPT_FOR_EXAMPLES, 53))


def test_outside_through_a_proxy_on_this_machine(port, monkeypatch):
    monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{port}")
    ask("http://proxied.invalid")


@pytest.fixture
def cleans_up_badly():
    yield
    ask("http://clean-up.invalid")
    raise RuntimeError("the clean-up failed")


def test_outside_before_a_clean_up_that_fails(cleans_up_badly):
    pass


@pytest.mark.xfail(reason="a known fault")
def test_outside_in_a_test_that_is_expected_to_fail(cleans_up_badly):
    raise AssertionError


def test_here_by_name(port):
    assert ask(f"http://localhost:{port}") == b"hello"


def test_here_by_a_name_in_bytes(port):
    "So `anyio` hands it over."
    assert socket.getaddrinfo(b"localhost", port)


def test_here_on_every_address(port):
    "What a server asks for before it listens."
    for host in ("0.0.0.0", "::", None):
        assert socket.getaddrinfo(host, port)


def test_here_by_a_file(tmp_path, monkeypatch):
    "So Docker is asked on Linux and macOS. Python has no such socket on Windows."
    if not hasattr(socket, "AF_UNIX"):
        return
    monkeypatch.chdir(tmp_path)  # a short name: the system takes about a hundred characters
    with socket.socket(socket.AF_UNIX) as server, socket.socket(socket.AF_UNIX) as client:
        server.bind("s")
        server.listen(1)
        client.connect("s")


def test_outside_in_the_last_clean_up(asks_when_the_run_ends):
    pass
"""

_OUTSIDE = {
    "test_outside_by_name": "name.invalid:80",
    "test_outside_in_a_thread": "thread.invalid:80",
    "test_outside_through_asyncio": "loop.invalid:80",
    "test_outside_by_number": "203.0.113.7:9",
    "test_outside_without_a_connection": "203.0.113.7:53",
    "test_outside_through_a_proxy_on_this_machine": "proxied.invalid:80",
    "test_outside_in_a_test_that_is_expected_to_fail": "clean-up.invalid:80",
    "test_outside_before_a_clean_up_that_fails": "clean-up.invalid:80",
    "test_outside_in_the_last_clean_up": "last.invalid:80",
}
_HERE = (
    "test_here_after_a_guilty_test",
    "test_here_through_asyncio",
    "test_here_by_name",
    "test_here_by_a_name_in_bytes",
    "test_here_on_every_address",
    "test_here_by_a_file",
)

# Hooks that a project has already, below the guard. They must not take its place.
_OWN_HOOKS = """

def pytest_runtest_teardown(item):
    pass


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    return (yield)
"""


def _printed() -> str:
    """The one block of Python below the heading, as a project copies it."""
    after = _PAGE.read_text(encoding="utf-8").partition(f"\n{_HEADING}\n")[2]
    blocks = re.findall(
        r"^```python\n(.*?)^```$", after.partition("\n## ")[0], re.DOTALL | re.MULTILINE
    )
    assert len(blocks) == 1, (
        f"{_PAGE.name}, '{_HEADING}': {len(blocks)} blocks of Python"
    )
    return blocks[0]


def _run(folder: Path, guard: str, *more: str) -> subprocess.CompletedProcess[str]:
    """A run of the planted suite under `guard`. It leaves `told.xml`."""
    (folder / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (folder / "conftest.py").write_text(guard + _OWN_HOOKS, encoding="utf-8")
    (folder / "test_planted.py").write_text(_SUITE, encoding="utf-8")
    kept = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("PYTEST_")
    }
    return subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--basetemp",
            "pt",
        ]
        + ["--junitxml", "told.xml", *more],
        cwd=folder,
        env=kept,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )


def _told(folder: Path, guard: str) -> dict[str, str]:
    """What that run says of each test: nothing, or why it is red."""
    done = _run(folder, guard)
    assert (folder / "told.xml").is_file(), done.stdout + done.stderr
    told: dict[str, str] = {}
    for case in ET.parse(folder / "told.xml").iter("testcase"):
        name = case.get("name", "")
        told[name] = told.get(name, "") + "".join(
            why.get("message", "") for why in case if why.tag in ("error", "failure")
        )
    assert set(told) == {*_OUTSIDE, *_HERE}, done.stdout + done.stderr
    return told


@pytest.fixture(scope="module")
def under_the_guard(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    return _told(tmp_path_factory.mktemp("guarded"), _printed())


@pytest.mark.parametrize(("name", "address"), _OUTSIDE.items(), ids=list(_OUTSIDE))
def test_a_swallowed_call_to_the_outside_fails_its_own_test_and_is_named(
    under_the_guard: dict[str, str], name: str, address: str
) -> None:
    assert re.findall(r"\['(.*?)'\]", under_the_guard[name])[:1] == [address], (
        under_the_guard
    )
    assert under_the_guard[name].startswith("failed on teardown"), (
        "the code was not refused"
    )


def test_xfail_excuses_no_refusal(tmp_path: Path) -> None:
    """Its failures count as expected, so the exit code says more here than the report."""
    done = _run(tmp_path, _printed(), "-k", "expected_to_fail")
    assert done.returncode == 1, done.stdout + done.stderr


@pytest.mark.parametrize("name", _HERE)
def test_a_call_to_this_machine_passes(
    under_the_guard: dict[str, str], name: str
) -> None:
    assert under_the_guard[name] == ""


def test_a_guard_that_only_raises_stays_green(tmp_path: Path) -> None:
    """Why the printed one writes each refusal down. It also shows that nothing but the guard turns the suite red."""
    assert _printed().count(_WRITES_DOWN) == 1, (
        "the line that writes a refusal down has moved"
    )
    told = _told(tmp_path, _printed().replace(_WRITES_DOWN, ""))
    assert (
        {name for name, why in told.items() if why}
        == {
            "test_outside_before_a_clean_up_that_fails"  # red by itself, where no mark excuses it
        }
    )
