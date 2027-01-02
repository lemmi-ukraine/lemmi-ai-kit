"""Ask the outside about two kinds of pins that this repository holds, because both can go bad with no change here.

    uv run python -B tests/outside_pins.py

- The packages of each lock file that git holds: does OSV, the public list of known holes (https://osv.dev), name one
  for the pinned version? The lock beside a shipped script is the one whose packages run on a user's machine.
- The bundled search program: is each digest of `SHA256SUMS` the one that its maker publishes beside that file, in the
  release that the page there names? That each bundled file has the digest in the list is tests/test_fff.py's part.

Exit 0: nothing found. 1: a hole or another digest, one line each. 2: something could not be read or asked, which is no
pass. Names and versions of public packages leave the machine, nothing else. `.github/workflows/weekly.yaml` runs it.
"""

import json
import re
import subprocess
import tomllib
import urllib.request
from collections.abc import Iterator
from functools import partial
from http.client import HTTPException
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_OSV = "https://api.osv.dev/v1/querybatch"
_PYPI = {"registry": "https://pypi.org/simple"}
_VENDOR = "plugins/core/vendor/fff"
# The maker's repository stands here and is not taken from the page: a change that brings another program could bring a
# page that links to a release of its own.
_MAKER = "https://github.com/dmtrKovalenko/fff"

# At once, so that a run which its time limit ends shows how far it came.
_say = partial(print, flush=True)


def _ask(address: str, body: bytes | None = None) -> bytes:
    """What an address answers; whatever goes wrong on the way is said with the address."""
    headers = {"Content-Type": "application/json"} if body else {}
    request = urllib.request.Request(address, body, headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            text, end = answer.read(), answer.url
    except (OSError, HTTPException) as error:
        raise OSError(f"{address}: {error}") from error
    if body and end != address:  # urllib follows a 302 and leaves the question behind
        raise OSError(f"{address}: {end} answers in its place, with no question put")
    return text


def locks(root: Path) -> list[Path]:
    """Every lock file that git holds, less the ones that are data of a test."""
    done = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.lock"],
        capture_output=True,
        check=True,
        encoding="utf-8",
    )
    names = [name for name in done.stdout.split("\0") if name]
    return [root / name for name in names if not name.startswith("tests/fixtures/")]


def packages(lock: Path) -> list[tuple[str, str]]:
    """Name and version of each package, from the one format of uv's lock files that there is today.

    uv raises the number when an older uv could read the file wrongly
    (https://docs.astral.sh/uv/concepts/resolution/#lockfile-versioning).
    """
    try:
        held = tomllib.loads(lock.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{lock.name} is no TOML: {error}") from error
    if held.get("version") != 1:
        raise ValueError(
            f"{lock.name} is in format {held.get('version')}, this script reads format 1"
        )
    pinned: list[tuple[str, str]] = []
    for item in held.get("package", []):
        source = item["source"]
        if source == _PYPI:
            pinned.append((item["name"], item["version"]))
        elif not {"editable", "virtual"} & source.keys():  # the project itself
            raise ValueError(
                f"OSV cannot be asked about {item['name']} of {lock.name}: it comes from {source}"
            )
    return pinned


def _holes_in(lock: Path, where: str, service: str) -> Iterator[str]:
    pinned = packages(lock)
    if not pinned:
        raise ValueError("it pins no package")
    queries = [
        {"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
        for name, version in pinned
    ]
    body = json.dumps({"queries": queries}).encode()
    # One answer for each question, in the same order: https://google.github.io/osv.dev/post-v1-querybatch/
    answers: list[dict[str, Any]] = json.loads(_ask(service, body))["results"]
    if len(answers) != len(pinned):
        raise ValueError(
            f"{service} gave {len(answers)} answers to {len(pinned)} questions"
        )
    _say(f"asked about the {len(pinned)} packages of {where}")
    for (name, version), answer in zip(pinned, answers, strict=True):
        if known := [hole["id"] for hole in answer.get("vulns", [])]:
            yield f"HOLE {where}: {name} {version}: {', '.join(known)}"
        # `next_page_token`, or a form that nobody foresaw
        elif rest := sorted(answer.keys() - {"vulns"}):
            raise ValueError(
                f"{service} gave only a part of its answer about {name} {version}: {rest}"
            )


def holes(root: Path, service: str = _OSV) -> Iterator[str]:
    held = locks(root)
    if not held:
        raise ValueError("git holds no lock file here")
    unread: list[str] = []
    for lock in held:
        where = lock.relative_to(root).as_posix()
        try:
            yield from _holes_in(lock, where, service)
        # A file that cannot be read hides no hole of another one.
        except Exception as error:
            unread.append(f"{where}: {type(error).__name__}: {error}")
            # An address that did not answer `_ask`: the next question would wait as long.
            if type(error) is OSError:
                break
    if unread:
        raise ValueError("; ".join(unread))


def digests(root: Path, maker: str = _MAKER) -> Iterator[str]:
    page = (root / _VENDOR / "README.md").read_text(encoding="utf-8")
    tag = re.search(rf"\({re.escape(maker)}/releases/tag/([\w.-]+)\)", page)
    if tag is None:
        raise ValueError(f"{_VENDOR}/README.md names no release of {maker}")
    listed = (root / _VENDOR / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    if not listed:
        raise ValueError(f"{_VENDOR}/SHA256SUMS lists no digest")
    for line in listed:
        ours, name = line.split()
        file = f"{maker}/releases/download/{tag[1]}/{name}.sha256"
        published = re.match(r"[0-9a-f]{64}\b", _ask(file).decode())
        if published is None:
            raise ValueError(f"{file} does not begin with a digest")
        if published[0] != ours:
            yield f"DIGEST {name}: {ours} here, {published[0]} in {tag[1]}"
    _say(f"compared {len(listed)} digests with {tag[1]}")


def main(root: Path = _ROOT, service: str = _OSV, maker: str = _MAKER) -> int:
    found = unread = False
    parts = {"holes": holes(root, service), "digests": digests(root, maker)}
    for name, part in parts.items():
        try:
            for finding in part:
                _say(finding)
                found = True
        except Exception as error:  # an answer in a form that nobody foresaw is no pass
            _say(f"NOT CHECKED {name}: {type(error).__name__}: {error}")
            unread = True
    if not (found or unread):
        _say("nothing found")
    return 2 if unread else int(found)


if __name__ == "__main__":
    raise SystemExit(main())
