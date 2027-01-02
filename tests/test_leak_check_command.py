"""The command that looks for keys in what is staged, in each commit of a range, and in a whole history.

The finder it calls has tests of its own (tests/test_secret_forms.py and its neighbours); here every form
goes through git once more, and the rest is what only the command can get wrong: which version of a file is
read, which lines are new, what it says of a content it cannot look at, and that no output ever shows a value.
The lists of git that two pages print beside it are run too, as they are printed.

Every made-up key is joined from parts at run time, those of tests/test_secret_forms.py included. A failing
assertion names a form or a file, never a value: `_look` checks each output for the values planted so far.
"""

import os
import re
import shlex
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

import pytest
from test_secret_forms import (
    _EVERY_KIND,  # pyright: ignore[reportPrivateUsage]
    _KEY_FILES,  # pyright: ignore[reportPrivateUsage]
    _KINDS,  # pyright: ignore[reportPrivateUsage]
    _run,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit import commit_keys
from lemmi_ai_kit.cli import main

COMMAND = "leak-check"
_TOKEN = "ghp" + "_" + _run(36)
_OTHER = "ghp" + "_" + _run(36, "Zr5Kd1")
_FIELD = '"private' + '_key"'
_TOKEN_SAID = "holds a GitHub token"
# Two lines of key text, and a password for an address.
_HELD, _NEW = _run(64), _run(64, "Zr5Kd1")
_PASSWORD = _run(14, "pW4x")
# Where an address is masked: joined, like each address here, so that no line of this file is one with a user.
_MASKED = "[user]" + "@example.com"
# What git-lfs puts into a commit in the place of a large file.
_POINTER = (
    f"version https://git-lfs.github.com/spec/v1\noid sha256:{'a' * 64}\nsize 9\n"
)


def _address(password: str) -> str:
    return f"https://desk:{password}" + "@example.com"


class Looked(NamedTuple):
    code: int
    out: str
    err: str

    @property
    def found(self) -> list[str]:
        """The lines that name a place."""
        return [line for line in self.out.splitlines() if ": holds " in line]


class Repository:
    """A repository of a test, with every value planted in it so far."""

    def __init__(self, folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
        self.folder, self._capsys = folder, capsys
        self.planted: list[str] = [_TOKEN, _OTHER, _HELD, _NEW, _PASSWORD]
        folder.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("README.md", "# Huts\n")
        self.commit("a first page")

    def git(self, *args: str, code: int = 0) -> str:
        who = ("-c", "user.name=A Tester", "-c", "user.email=tester@example.invalid")
        done = subprocess.run(
            ["git", *who, *args], cwd=self.folder, capture_output=True, check=False
        )
        assert done.returncode == code, done.stderr.decode("utf-8", "replace")
        return done.stdout.decode("utf-8", "replace").strip()

    def write(self, path: str, content: str | bytes) -> Path:
        file = self.folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content.encode() if isinstance(content, str) else content)
        return file

    def stage(self, path: str, content: str | bytes) -> None:
        self.write(path, content)
        self.git("add", "-f", "--", path)

    def commit(self, message: str) -> str:
        """Commit everything there is, and give the commit's id."""
        self.git("add", "-A", "-f")
        self.write("../message.txt", message)
        self.git("commit", "-q", "--allow-empty", "-F", "../message.txt")
        return self.git("rev-parse", "HEAD")

    def change(self, texts: Mapping[str, tuple[str, str]]) -> list[str]:
        """Commit the first text of each file, change it to the second, and give the places that a look
        at what is staged names. A look at the commit made of it names the same."""
        for path, (old, _) in texts.items():
            self.write(path, old)
        self.commit("as it was")
        for path, (_, new) in texts.items():
            self.write(path, new)
        self.git("add", "-A", "-f")
        staged = self.look()
        assert staged.code == bool(staged.found)
        commit = self.commit("the change")
        sent = self.look("--commits", "HEAD^!")
        assert sent.found == [f"{commit[:10]} {line}" for line in staged.found]
        return [line.partition(": holds ")[0] for line in staged.found]

    def index(self, entries: bytes) -> None:
        """Put `entries` into the index as `git ls-files -s` writes them. No name is refused, as one that
        Windows does not allow."""
        any_name = ("-c", "core.protectNTFS=false")
        subprocess.run(
            ["git", *any_name, "update-index", "--add", "--index-info"],
            cwd=self.folder,
            input=entries,
            check=True,
        )

    def look(self, *options: str, project: Path | None = None) -> Looked:
        """One run of the command on this repository. No output shows a value planted so far."""
        self._capsys.readouterr()
        folder = self.folder if project is None else project
        code = main([COMMAND, "--project", str(folder), *options])
        said = self._capsys.readouterr()
        for number, value in enumerate(self.planted):
            middle = value[len(value) // 2 - 5 :][:10]
            assert middle not in said.out + said.err, f"value {number} is shown"
        return Looked(code, said.out, said.err)


@pytest.fixture
def huts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Repository:
    return Repository(tmp_path / "huts", capsys)


# --- what is staged -------------------------------------------------------------------------------


def test_every_kind_of_every_form_is_found_in_a_staged_file_and_none_is_shown(
    huts: Repository,
) -> None:
    """In two commits, because a look prints 40 findings and counts the rest."""
    found: list[str] = []
    for start in (0, 35):
        for number, (form, kind) in enumerate(_EVERY_KIND[start:][:35], start):
            value = _KINDS[form][kind]
            huts.planted.append(value)
            page = f"# A page\n\nThe key:\n{value}\n\nThe end.\n"
            huts.write(f"pages/{number}.md", page)
        huts.git("add", "--", "pages")
        looked = huts.look()
        assert looked.code == 1
        found += looked.found
        huts.commit("half of the pages")
    missed = [
        f"{form}, {kind}"
        for number, (form, kind) in enumerate(_EVERY_KIND)
        if not any(
            line.startswith(f"pages/{number}.md:4: holds a") and form in line
            for line in found
        )
    ]
    assert not missed
    assert len(_EVERY_KIND) == len(found) == 70


def test_a_long_list_of_findings_is_cut_and_counted(huts: Repository) -> None:
    huts.stage("keys.txt", "".join(f"{_TOKEN}{number}\n" for number in range(45)))
    looked = huts.look()
    assert looked.code == 1
    assert len(looked.found) == 40
    assert "and 5 more" in looked.out
    assert "45 found in 1 staged file of huts. Do not commit it" in looked.out
    assert "a placeholder is written <your token>, which passes" in looked.out


def test_a_url_with_a_password_or_a_user_and_a_token_in_a_query_stop_too(
    huts: Repository,
) -> None:
    """A user name alone stops as well: some hosts take a token of no known form in its place."""
    password = _run(12)
    huts.planted.append(password)
    address = "postgres://desk:" + password + "@db.example.com/huts"
    query = "https://example.com/a?token" + "=" + password
    user = "https://desk" + "@git.example.com/huts.git"
    huts.stage("deploy.md", f"one\n{address}\n\n{query}\n{user}\n")
    looked = huts.look()
    assert looked.code == 1
    assert [line.partition(": holds ")[0] for line in looked.found] == [
        "deploy.md:2",
        "deploy.md:4",
        "deploy.md:5",
    ]


def test_an_address_with_a_placeholder_passes_and_the_verdict_counts_it(
    huts: Repository,
) -> None:
    """Since a real password can look like one. What the file held before is not counted again."""
    address = "url: postgres://app:{}@db.example.com/huts\n"
    first = address.format("${DB_PASSWORD}")
    huts.stage("compose.yml", f"# one\n{first}")
    looked = huts.look()
    assert looked.code == 0
    assert (
        "nothing found in 1 staged file of huts; 1 address passed with a placeholder in the place of the "
        "password, the first at compose.yml:2"
    ) in looked.out
    huts.commit("the first address")
    huts.stage("compose.yml", f"# one\n{first}{address.format('<password>')}")
    huts.stage("deploy.yml", address.format("{password}") + address.format(_PASSWORD))
    looked = huts.look()
    assert looked.code == 1
    assert [line.partition(": holds ")[0] for line in looked.found] == ["deploy.yml:2"]
    assert (
        "1 found in 2 staged files of huts; 2 addresses passed with a placeholder in the place of the "
        "password, the first at compose.yml:3. Do not commit it"
    ) in looked.out


def test_an_absolute_home_path_is_no_key(huts: Repository) -> None:
    huts.stage("notes.md", "/Us" + "ers/somebody/huts is where it lies\n")
    assert huts.look().code == 0


def test_a_clean_change_says_how_much_was_read_and_what_is_never_found(
    huts: Repository,
) -> None:
    huts.stage("a.md", "one\n")
    huts.stage("b.md", "two\n")
    looked = huts.look()
    assert looked.code == 0
    assert "nothing found in 2 staged files of huts" in looked.out
    assert "a plain password" in looked.out


def test_a_key_the_file_held_before_is_not_named_again_and_a_new_one_is(
    huts: Repository,
) -> None:
    held = f"one\n{_TOKEN}\nthree\n"
    huts.write("example.md", held)
    huts.commit("an example")
    huts.stage("example.md", f"zero\n{held}four\n")
    assert huts.look().code == 0
    huts.stage("example.md", f"one\n{_TOKEN}\na new line below it\nthree\n")
    assert huts.look().code == 0
    huts.stage("example.md", f"zero\n{held}four\n{_OTHER}\n")
    looked = huts.look()
    assert looked.code == 1
    assert len(looked.found) == 1
    assert looked.found[0].startswith(f"example.md:6: {_TOKEN_SAID}")


def _key(body: str, first: str = "", last: str = "", start: str = "") -> str:
    """A key block, each line behind `start`: one of an RSA key, or between `first` and `last`."""
    of_rsa = _KEY_FILES["ED25519"][0].replace("ED25519", "RSA")
    lines = (
        first or of_rsa,
        *body.split("\n"),
        last or of_rsa.replace("BEGIN", "END"),
    )
    return "".join(f"{start}{line}\n" for line in lines)


def _each_way(body: str) -> list[str]:
    """A key with this body in each kind of key file, and in the ways that a page writes one."""
    return [
        *(_key(body, *_KEY_FILES[name]) for name in sorted(_KEY_FILES)),
        *(_key(body, start=start) for start in ("    ", "> ", "+", '    "')),
        _key(f"Proc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,{'A7' * 16}\n\n{body}"),
        _key(body).replace("\n", "\r\n"),
    ]


def test_another_key_between_the_lines_of_an_old_one_is_found(huts: Repository) -> None:
    """The first line of a key block is the same in every key, and so are the last one and the heading
    lines: what counts is the whole block."""
    pairs = zip(_each_way(_HELD), _each_way(_NEW), strict=True)
    texts = {f"{at}.md": (f"\n{a}", f"\n{b}") for at, (a, b) in enumerate(pairs)}
    assert len(texts) == len(_KEY_FILES) + 6 == 15
    assert {*huts.change(texts)} >= {f"{path}:2" for path in texts}


def test_an_old_key_block_stops_nothing_while_the_text_around_it_changes(
    huts: Repository,
) -> None:
    """An example that a project keeps on purpose. A page that turns from one kind of line end to the
    other changes in every line, and none of them is new; nor is the first line of a file that is saved with
    the mark of its encoding, as Windows PowerShell 5.1 does."""
    texts: dict[str, tuple[str, str]] = {}
    for at, block in enumerate(_each_way(_HELD)):
        old = f"a page\n{block}\nthe end\n{_FIELD}:\n  {_HELD!r}\n{_TOKEN}\n"
        texts[f"{at}.md"] = (
            old,
            f"{old}a line below\n".replace("a page", "two\nlines"),
        )
        other = old.replace("\r\n", "\n") if "\r" in old else old.replace("\n", "\r\n")
        texts[f"line-ends-{at}.md"] = (old, other)
        texts[f"mark-{at}.pem"] = (block, f"\ufeff{block}")
    assert huts.change(texts) == []


# A change that adds a key beside an older one, or in the place of something that was none, and the line
# that is to be named: the finder knows a key by the line it begins on, which stood there before.
_BESIDE_AN_OLD_ONE = {
    "a placeholder filled in": (_key("<your key>"), _key(_NEW), 1),
    "a real key below an example": (_key("..."), f"{_key('...')}\n{_key(_NEW)}", 5),
    "a second key below an old one": (_key(_HELD), _key(_HELD) + _key(_NEW), 4),
    "a second key above an old one": (_key(_HELD), _key(_NEW) + _key(_HELD), 1),
    "a key whose last line alone is another": (
        _key(f"{_HELD}\n{_HELD}"),
        _key(f"{_HELD}\n{_NEW}"),
        1,
    ),
    "a key that begins on the last line of an old one": (
        _key(_HELD)[:-1] + _key("<your key>"),
        _key(_HELD)[:-1] + _key(_NEW),
        3,
    ),
    "a key without its last line, where the first one stood alone": (
        f"It begins with {_key('and').partition(chr(10))[0]} and goes on.\n",
        f"It begins with {_key('and').partition(chr(10))[0]} and goes on.\n{_NEW}\n",
        1,
    ),
    "a key far below a first line that stands alone": (
        f"It begins with {_key('and').partition(chr(10))[0]}.\n" + "and so on\n" * 20,
        f"It begins with {_key('and').partition(chr(10))[0]}.\n"
        + "and so on\n" * 20
        + _key(_NEW),
        22,
    ),
    "a key that has lost its first line": (
        _key(_HELD, *_KEY_FILES["SSH2"]).partition("\n")[2],
        _key(_NEW, *_KEY_FILES["SSH2"]).partition("\n")[2],
        2,
    ),
    "a field on two lines, a placeholder before": (
        f'{{\n  {_FIELD}:\n    "<your key>"\n}}\n',
        f'{{\n  {_FIELD}:\n    "{_NEW}"\n}}\n',
        2,
    ),
    "another value in a field on two lines": (
        f'{{\n  {_FIELD}:\n    "{_HELD}"\n}}\n',
        f'{{\n  {_FIELD}:\n    "{_NEW}"\n}}\n',
        2,
    ),
    "a field on two lines below an old one on two": (
        f'{_FIELD}:\n"{_HELD}"\n',
        f'{_FIELD}:\n"{_HELD}"\n{_FIELD}:\n"{_NEW}"\n',
        3,
    ),
    "a field on two lines below an old one on one": (
        f'{_FIELD}: "{_HELD}"\n{_FIELD}:\n"<your key>"\n',
        f'{_FIELD}: "{_HELD}"\n{_FIELD}:\n"{_NEW}"\n',
        2,
    ),
    "a field on two lines that begins on the line of an old one": (
        f'{_FIELD}: "{_HELD}", {_FIELD}:\n"<your key>"\n',
        f'{_FIELD}: "{_HELD}", {_FIELD}:\n"{_NEW}"\n',
        1,
    ),
    "a field on three lines, a placeholder before": (
        f'{_FIELD}:\n\n"<your key>"\n',
        f'{_FIELD}:\n\n"{_NEW}"\n',
        1,
    ),
    "a field on three lines below an old one on three": (
        f'{_FIELD}\n:\n"{_HELD}"\n',
        f'{_FIELD}\n:\n"{_HELD}"\n{_FIELD}\n:\n"{_NEW}"\n',
        4,
    ),
    "a token beside an old one": (f"{_TOKEN}\n", f"{_TOKEN}\n{_TOKEN} {_OTHER}\n", 2),
    "an address below an old one": (
        f"{_address(_HELD)}\n",
        f"{_address(_HELD)}\n{_address(_NEW)}\n",
        2,
    ),
    "a token in a query below an old one": (
        f"/a?token={_HELD}\n",
        f"/a?token={_HELD}\n/a?token={_NEW}\n",
        2,
    ),
}


def test_a_key_beside_an_old_one_is_found_where_it_stands(huts: Repository) -> None:
    texts = {
        f"{at}.md": (old, new)
        for at, (old, new, _) in enumerate(_BESIDE_AN_OLD_ONE.values())
    }
    named = huts.change(texts)
    missed = [
        name
        for at, (name, (_, _, line)) in enumerate(_BESIDE_AN_OLD_ONE.items())
        if [place for place in named if place.startswith(f"{at}.md:")]
        != [f"{at}.md:{line}"]
    ]
    assert not missed


def test_a_new_file_that_git_calls_a_renamed_one_is_compared_by_its_whole_key(
    huts: Repository,
) -> None:
    heading = "".join(f"# line {number} of a heading\n" for number in range(8))
    huts.write("certs/test.pem", heading + _key(_HELD))
    huts.commit("a key for the tests")
    huts.git("mv", "certs/test.pem", "certs/production.pem")
    assert huts.look().code == 0
    huts.stage("certs/production.pem", heading + _key(_NEW))
    listed = huts.git("diff", "--cached", "-M", "--name-status")
    assert listed.startswith("R")  # positive precondition
    assert (
        huts.look().found[0].startswith("certs/production.pem:9: holds a private key")
    )


def test_the_first_line_of_a_key_alone_does_not_stop_each_later_change(
    huts: Repository,
) -> None:
    """A test or a page about keys names that line, and what follows in the file belongs to no key. So
    with a last line alone, and what stands above it."""
    text = "".join(f"line {number}\n" for number in range(60))
    other = text.replace("line 30\n", f"line 30, changed\n{_run(40, 'c0ffee')}\n")
    first = _key("").partition("\n")[0]
    last = _KEY_FILES["SSH2"][1]
    texts = {
        "test_first.py": (f"'{first}'\n{text}", f"'{first}'\n{other}"),
        "test_last.py": (f"{text}'{last}'\n", f"{other}'{last}'\n"),
    }
    assert huts.change(texts) == []


def test_a_large_file_takes_seconds(huts: Repository) -> None:
    """Ten megabytes of lines, and a half on one line with three thousand keys: two seconds here
    (2026-12-30). It was 44 for the lines alone when each new one was asked on its own."""
    lines = [f"{number},a row of an export with a value" for number in range(130_000)]
    rows = [*lines, _TOKEN, *lines, _address(_PASSWORD)]
    huts.stage("rows.csv", "\n".join(rows) + "\n")
    huts.stage("one-line.json", f"{_TOKEN} " * 3_000 + "a" * 400_000)
    start = time.perf_counter()
    looked = huts.look()
    assert time.perf_counter() - start < 15
    assert [line.partition(": holds")[0] for line in looked.found] == [
        "one-line.json:1",
        "rows.csv:130001",
        "rows.csv:260002",
    ]


def test_a_content_that_the_file_held_before_has_nothing_new(
    huts: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the name or the mode of the file is another. A new name is judged all the same. The limit is low
    here, so that no test writes 20 MB."""
    monkeypatch.setattr("lemmi_ai_kit.commit_keys.MOST_BYTES", 5000)
    huts.write("pages.db", b"\0\1\2 " + _TOKEN.encode() + b" \0\n\0")
    huts.write("hut.png", _POINTER)
    huts.write("export.csv", "x" * 5001)
    huts.commit("three files that are no text to read")
    for name in ("pages.db", "hut.png", "export.csv"):
        huts.git("mv", name, f"old-{name}")
    looked = huts.look()
    assert looked.code == 0
    assert "nothing found in 3 staged files" in looked.out
    huts.git("mv", "old-pages.db", "id_rsa")
    huts.git("update-index", "--chmod=+x", "--", "old-hut.png")
    looked = huts.look()
    assert looked.code == 1
    assert "id_rsa: a private SSH key has this name" in looked.out
    assert not looked.found and "not looked at" not in looked.out


def test_the_staged_version_is_read_and_not_the_one_in_the_folder(
    huts: Repository,
) -> None:
    huts.stage("a.md", f"{_TOKEN}\n")
    huts.write("a.md", "taken out, but not staged\n")
    assert huts.look().code == 1
    huts.git("add", "--", "a.md")
    huts.write("a.md", f"{_TOKEN}\n")
    assert huts.look().code == 0


def test_a_new_file_is_judged_by_its_name_and_one_that_was_there_is_not(
    huts: Repository,
) -> None:
    huts.stage("desk/.env", "DOOR=7\n")
    huts.stage("desk/.env.example", "DOOR=\n")
    looked = huts.look()
    assert looked.code == 1
    named = [line for line in looked.out.splitlines() if line.startswith("desk/")]
    assert len(named) == 1
    assert named[0].startswith("desk/.env: a file of this name holds settings")
    huts.commit("the settings are tracked on purpose")
    huts.stage("desk/.env", "DOOR=8\n")
    assert huts.look().code == 0
    huts.git("mv", "desk/.env", "desk/settings.txt")
    huts.commit("another name")
    huts.git("mv", "desk/settings.txt", "desk/.env")
    assert huts.look().code == 1


def test_a_link_that_becomes_a_file_is_judged_by_its_name(huts: Repository) -> None:
    content = huts.git("hash-object", "-w", "README.md")
    huts.index(f"120000 {content}\tdesk/.env\n".encode())
    huts.git("commit", "-q", "-m", "a link")
    huts.write("../settings", "DOOR=7\n")
    content = huts.git("hash-object", "-w", "../settings")
    huts.index(f"100644 {content}\tdesk/.env\n".encode())
    listed = huts.git("diff", "--cached", "--name-status")
    assert listed.startswith("T")  # positive precondition
    looked = huts.look()
    assert looked.code == 1
    assert "desk/.env: a file of this name holds settings" in looked.out


def test_a_key_in_the_target_of_a_link_is_found(huts: Repository) -> None:
    huts.write("../target", f"/mnt/{_TOKEN}/huts")
    target = huts.git("hash-object", "-w", "../target")
    huts.index(f"120000 {target}\tlatest\n".encode())
    assert huts.look().found[0].startswith(f"latest:1: {_TOKEN_SAID}")
    huts.git("commit", "-q", "-m", "a link")
    assert huts.look("--commits", "HEAD^!").code == 1


def test_a_password_in_an_address_is_not_shown(huts: Repository) -> None:
    """In what was typed behind an option, in git's own error, and in the name of a file, where the two
    slashes of an address are one."""
    address = _address(_PASSWORD)
    for value in (address, f"{address}/a..b"):
        looked = huts.look("--commits", value)
        assert looked.code == 2
        assert f"https://{_MASKED}" in looked.out
    looked = huts.look(project=huts.folder / address)
    assert looked.code == 2
    assert _MASKED in looked.out
    held = huts.git("rev-parse", "HEAD:README.md")
    path = f"mirror/{address.replace('//', '/')}/.env"
    huts.index(f"100644 {held}\t{path}\n".encode())
    looked = huts.look()
    assert looked.code == 1
    assert f"mirror/https:/{_MASKED}/.env: a file of this name" in looked.out


def test_a_key_in_the_name_of_a_file_is_found_and_masked(huts: Repository) -> None:
    huts.stage(f"exports/{_TOKEN}.md", "a page\n")
    looked = huts.look()
    assert looked.code == 1
    assert "exports/[GitHub token]" in looked.out


def test_a_value_with_a_blank_in_a_name_is_masked_to_its_end(huts: Repository) -> None:
    rest = _run(20, "Rk5tV8")
    huts.planted.append(rest)
    huts.stage(f"saved%3Ftoken%3D{_run(12)} {rest}.md", f"{_TOKEN}\n")
    looked = huts.look()
    assert looked.code == 1
    assert "saved%3Ftoken%3D[token]" in looked.out


# --- files that are no plain text, or no file any more --------------------------------------------


def test_a_file_that_git_calls_binary_is_searched_and_named_without_a_line(
    huts: Repository,
) -> None:
    huts.stage("pages.db", b"\0\1\2 " + _TOKEN.encode() + b" \0\n\0")
    looked = huts.look()
    assert looked.code == 1
    assert len(looked.found) == 1
    assert looked.found[0].startswith(f"pages.db (not a text file): {_TOKEN_SAID}")


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32"])
def test_a_text_in_a_wide_encoding_is_searched_with_its_lines(
    huts: Repository, encoding: str
) -> None:
    huts.stage("wide.txt", f"one\ntwo\n{_TOKEN}\n".encode(encoding))
    looked = huts.look()
    assert looked.code == 1
    assert looked.found[0].startswith(f"wide.txt:3: {_TOKEN_SAID}")


def test_each_new_key_of_a_wide_text_is_named_and_an_old_one_is_not(
    huts: Repository,
) -> None:
    """Windows PowerShell 5.1 writes such a file with `>`. Another program may add a line in UTF-8, with
    an odd number of bytes, before PowerShell adds the next, and an editor may save the whole as UTF-8."""
    third = _run(36, "Lm8Vb3")
    huts.planted.append(third)
    huts.write("wide.txt", f"{_TOKEN}\ntwo\n".encode("utf-16"))
    huts.commit("an example")
    text = f"{_TOKEN}\r\ntwo\r\n{_OTHER}\r\ngh" + f"p_{third}\r\n"
    huts.stage("wide.txt", text.encode("utf-16"))
    places = [line.partition(": holds")[0] for line in huts.look().found]
    assert places == ["wide.txt:3", "wide.txt:4"]
    wide = f"{_TOKEN}\ntwo\n".encode("utf-16")
    huts.stage("wide.txt", wide + f"{_OTHER}\n".encode())
    assert huts.look().found[0].startswith(f"wide.txt:3: {_TOKEN_SAID}")
    huts.stage("wide.txt", wide + b"odd\r\n" + f"{_OTHER}\n".encode("utf-16-le"))
    # Of the lines between, the one in single bytes is not counted.
    assert huts.look().found[0].startswith(f"wide.txt:3: {_TOKEN_SAID}")
    huts.stage("wide.txt", f"{_TOKEN}\ntwo\nthree\n")
    assert huts.look().code == 0


def test_a_text_that_is_not_utf_8_is_searched_too(huts: Repository) -> None:
    huts.stage("old.txt", b"Stra\xdfe\n" + _TOKEN.encode() + b"\r\n")
    assert huts.look().found[0].startswith(f"old.txt:2: {_TOKEN_SAID}")


def test_a_deleted_file_adds_nothing_and_a_renamed_one_only_its_new_lines(
    huts: Repository,
) -> None:
    text = "".join(f"line {number}\n" for number in range(30))
    huts.write("gone.md", f"{_TOKEN}\n")
    huts.write("old.md", f"{text}{_TOKEN}\n")
    huts.commit("two pages")
    huts.git("rm", "-q", "gone.md")
    huts.git("mv", "old.md", "new.md")
    looked = huts.look()
    assert looked.code == 0
    assert "nothing found in 1 staged file of huts (1 more deleted)" in looked.out
    huts.stage("new.md", f"{text}{_TOKEN}\n{_OTHER}\n")
    looked = huts.look()
    assert looked.code == 1
    assert [line.partition(": holds")[0] for line in looked.found] == ["new.md:32"]


def test_a_commit_of_a_submodule_is_named_and_its_files_are_not_read(
    huts: Repository,
) -> None:
    head = huts.git("rev-parse", "HEAD")
    huts.git("update-index", "--add", "--cacheinfo", f"160000,{head},parts/lib")
    looked = huts.look()
    assert looked.code == 0
    assert "parts/lib is another repository" in looked.out


def test_a_submodule_that_becomes_a_file_hides_no_key(huts: Repository) -> None:
    """The older version is the id of a commit in another repository, and no content of this one."""
    huts.index(f"160000 {'1' * 40}\tparts/lib\n".encode())
    huts.git("commit", "-q", "-m", "a submodule")
    huts.stage("parts/lib", f"{_TOKEN}\n")
    huts.stage("a.md", f"{_OTHER}\n")
    looked = huts.look()
    assert looked.code == 1
    assert [line.partition(": holds")[0] for line in looked.found] == [
        "a.md:1",
        "parts/lib:1",
    ]


# --- what could not be looked at ------------------------------------------------------------------


def _nothing(huts: Repository) -> None:
    huts.write("README.md", f"changed, not staged: {_TOKEN}\n")


def _only_meant_to_be_added(huts: Repository) -> None:
    huts.write("new.md", f"{_TOKEN}\n")
    huts.git("add", "-N", "--", "new.md")


@pytest.mark.parametrize("prepare", [_nothing, _only_meant_to_be_added])
def test_nothing_staged_is_no_clean_look(
    huts: Repository, prepare: Callable[[Repository], None]
) -> None:
    prepare(huts)
    looked = huts.look()
    assert looked.code == 2
    assert "nothing is staged in huts" in looked.out
    assert "nothing found" not in looked.out


def test_a_folder_outside_every_repository_is_no_clean_look(
    huts: Repository, tmp_path: Path
) -> None:
    (tmp_path / "plain").mkdir()
    looked = huts.look(project=tmp_path / "plain")
    assert looked.code == 2
    assert "not inside a git repository" in looked.out


def test_a_folder_that_is_not_there_is_not_taken_for_the_one_above_it(
    huts: Repository,
) -> None:
    huts.stage("a.md", "one\n")
    looked = huts.look(project=huts.folder / "no-such-folder")
    assert looked.code == 2
    assert "is not a directory" in looked.out


def test_a_very_large_file_is_named_as_not_read(
    huts: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lemmi_ai_kit.commit_keys.MOST_BYTES", 100)
    huts.stage("export.csv", "x" * 101)
    huts.stage("small.md", "x" * 100)
    looked = huts.look()
    assert looked.code == 2
    assert "not looked at: export.csv" in looked.out
    assert "small.md" not in looked.out
    assert "nothing found" not in looked.out


def test_a_file_git_lfs_keeps_elsewhere_is_named_as_not_read(huts: Repository) -> None:
    huts.stage("hut.png", _POINTER)
    looked = huts.look()
    assert looked.code == 2
    assert "not looked at: hut.png" in looked.out
    huts.stage("hut.png", f"{_POINTER}{_TOKEN}\n")
    looked = huts.look()
    assert looked.code == 1
    assert looked.found[0].startswith(f"hut.png:4: {_TOKEN_SAID}")


def test_a_long_list_of_files_not_read_is_cut_and_counted(huts: Repository) -> None:
    for number in range(45):
        huts.write(f"huts/{number}.png", _POINTER)
    huts.git("add", "--", "huts")
    looked = huts.look()
    assert looked.code == 2
    assert looked.out.count("not looked at: ") == 40
    assert "and 5 more" in looked.out
    assert "45 of 45 staged files of huts not looked at" in looked.out


def test_an_unsolved_conflict_is_named_as_not_read(huts: Repository) -> None:
    huts.git("switch", "-q", "-c", "side")
    huts.write("README.md", "# One\n")
    huts.commit("one")
    huts.git("switch", "-q", "main")
    huts.write("README.md", "# Two\n")
    huts.commit("two")
    huts.git("merge", "-q", "side", code=1)
    looked = huts.look()
    assert looked.code == 2
    assert "not looked at: README.md" in looked.out


def test_a_hit_wins_over_what_was_not_read_and_both_are_named(huts: Repository) -> None:
    huts.stage("hut.png", _POINTER)
    huts.stage("a.md", f"{_TOKEN}\n")
    looked = huts.look()
    assert looked.code == 1
    assert "not looked at: hut.png" in looked.out


def test_files_that_do_not_fit_in_memory_together_are_all_read(
    huts: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What is read at once is 60 bytes here, and no 32 MB."""
    monkeypatch.setattr("lemmi_ai_kit.commit_keys._AT_ONCE", 60)
    for number in range(4):
        huts.stage(f"{number}.md", f"{_TOKEN}{number}\n")
    looked = huts.look()
    assert [line.partition(":")[0] for line in looked.found] == [
        f"{number}.md" for number in range(4)
    ]
    assert "not looked at" not in looked.out


# --- a merge that is not committed yet ------------------------------------------------------------


def _places(looked: Looked) -> list[str]:
    return [line.partition(": holds ")[0] for line in looked.found]


def _two_branches(huts: Repository) -> None:
    """On the branch `side` four things that a project keeps on purpose: an address with a password, a `.env`,
    an example key and a key for the tests. On that branch and on `main` another line of one page."""
    huts.write("page.md", "one\ntwo\nthree\n")
    huts.write("old.md", "an old page\n")
    huts.commit("two pages")
    huts.git("switch", "-q", "-c", "side")
    huts.write("page.md", "one\nof the side\nthree\n")
    huts.write("compose.yml", f"url: {_address(_PASSWORD)}\n")
    huts.write("docs/.env", "DOOR=7\n")
    huts.write("docs/example.md", f"an example: {_TOKEN}\n")
    huts.write("tests/key.pem", _key(_HELD))
    huts.commit("kept on purpose")
    huts.git("switch", "-q", "main")
    huts.write("page.md", "one\nof main\nthree\n")
    huts.commit("another line")


def test_what_the_other_branch_of_a_merge_holds_is_not_new(huts: Repository) -> None:
    """The look at the commit that ends the merge names none of it either."""
    _two_branches(huts)
    huts.git("merge", "-q", "side", code=1)
    huts.stage("page.md", "one\nof both\nthree\n")
    assert len(huts.git("diff", "--staged", "--name-only").splitlines()) == 5
    looked = huts.look()
    assert looked.code == 0
    assert "nothing found in 1 staged file of huts" in looked.out
    assert "4 more came with a merged commit" in looked.out
    huts.commit("the merge")
    assert huts.look("--commits", "HEAD^!").code == 0


def test_a_key_that_the_merge_itself_adds_is_found_before_its_commit(
    huts: Repository,
) -> None:
    """In the line of a solved conflict, in a file that one branch has or both, and in a new one, whose name
    counts too. The look at the commit made of it names the same."""
    _two_branches(huts)
    huts.git("merge", "-q", "side", code=1)
    huts.stage("page.md", f"one\n{_OTHER}\nthree\n")
    huts.stage("docs/example.md", f"an example: {_TOKEN}\n{_OTHER}\n")
    huts.stage("docs/.env", "DOOR=8\n")
    huts.stage("README.md", f"# Huts\n{_OTHER}\n")
    huts.stage("own/.env", f"DOOR={_OTHER}\n")
    huts.git("rm", "-q", "old.md")
    staged = huts.look()
    assert staged.code == 1
    own = ["README.md:2", "docs/example.md:2", "own/.env:1", "page.md:2"]
    assert _places(staged) == own
    assert "own/.env: a file of this name holds settings" in staged.out
    assert "docs/.env" not in staged.out
    assert (
        "5 found in 5 staged files of huts (1 more deleted; a merge is in progress: 2 more came with a "
        "merged commit). Do not commit it"
    ) in staged.out
    commit = huts.commit("the merge")
    sent = huts.look("--commits", "HEAD^!")
    assert sent.found == [f"{commit[:10]} {line}" for line in staged.found]


def test_each_commit_that_a_merge_brings_in_counts(
    huts: Repository, tmp_path: Path
) -> None:
    """git writes a line for each of them, for an annotated tag the tag's own id, into a file that a linked
    worktree has for itself."""
    for name, value in (("one", _TOKEN), ("two", _OTHER)):
        huts.git("switch", "-q", "-c", name, "main")
        huts.write(f"{name}.md", f"{value}\n")
        huts.commit(name)
    huts.git("tag", "-a", "-m", "a tag", "v2", "two")
    beside = tmp_path / "beside"
    huts.git("worktree", "add", "-q", "-b", "three", str(beside), "main")
    there = ("-C", str(beside))
    huts.git(*there, "commit", "-q", "--allow-empty", "-m", "three")
    huts.git(*there, "merge", "-q", "--no-commit", "one", "v2")
    looked = huts.look(project=beside)
    assert looked.code == 0
    assert "2 more came with a merged commit" in looked.out
    huts.write("../beside/one.md", f"{_TOKEN}\n{_OTHER}\n")
    huts.git(*there, "add", "one.md")
    assert _places(huts.look(project=beside)) == ["one.md:2"]


@pytest.mark.parametrize("ours", ["-X", "-s"], ids=["all of the side", "none of it"])
def test_a_merge_that_adds_nothing_of_its_own_is_a_clean_look(
    huts: Repository, ours: str
) -> None:
    """Its commit is to be made all the same, also where nothing differs from the branch it is made on."""
    _two_branches(huts)
    huts.git("merge", "-q", "--no-commit", ours, "ours", "side")
    looked = huts.look()
    assert looked.code == 0
    assert "nothing found in 0 staged files of huts" in looked.out
    assert "a merge is in progress" in looked.out


def test_a_squashed_merge_is_an_ordinary_commit(huts: Repository) -> None:
    """It gets one parent, so what the other branch holds is new to this one."""
    _two_branches(huts)
    huts.git("merge", "-q", "--squash", "-X", "ours", "side")
    staged = huts.look()
    assert staged.code == 1
    assert _places(staged) == ["compose.yml:1", "docs/example.md:1", "tests/key.pem:1"]
    assert "docs/.env: a file of this name holds settings" in staged.out
    assert "4 found in 4 staged files of huts. Do not commit it" in staged.out
    commit = huts.commit("one commit of it all")
    sent = huts.look("--commits", "HEAD^!")
    assert sent.found == [f"{commit[:10]} {line}" for line in staged.found]


@pytest.mark.parametrize("keeps", ["main", "side"])
def test_an_unsolved_conflict_over_a_file_that_one_branch_deleted_is_named_too(
    huts: Repository, keeps: str
) -> None:
    huts.git("branch", "side")
    for branch in ("side", "main"):
        huts.git("switch", "-q", branch)
        if branch == keeps:
            huts.write("README.md", "# Another\n")
        else:
            (huts.folder / "README.md").unlink()
        huts.commit(branch)
    huts.git("merge", "-q", "side", code=1)
    looked = huts.look()
    assert looked.code == 2
    assert "not looked at: README.md: its merge conflict is not solved" in looked.out


def test_a_merge_whose_commits_are_not_known_is_no_clean_look(huts: Repository) -> None:
    huts.stage("a.md", "one\n")
    file = huts.write(".git/MERGE_HEAD", "1" * 40 + "\n")
    looked = huts.look()
    assert looked.code == 2
    assert "no verdict: git diff-index" in looked.out
    file.unlink()
    file.mkdir()
    looked = huts.look()
    assert looked.code == 2
    assert "MERGE_HEAD could not be read" in looked.out


# --- the commits of a range -----------------------------------------------------------------------


def test_a_key_that_a_later_commit_takes_out_is_named_with_its_commit(
    huts: Repository,
) -> None:
    start = huts.git("rev-parse", "HEAD")
    huts.write("docs/deep/a.md", f"one\n{_TOKEN}\n")
    held = huts.commit("a page")
    huts.write("docs/deep/a.md", "one\n")
    huts.commit("the page, cleaned")
    looked = huts.look("--commits", f"{start}..HEAD")
    assert looked.code == 1
    assert len(looked.found) == 1
    assert looked.found[0].startswith(f"{held[:10]} docs/deep/a.md:2: {_TOKEN_SAID}")
    assert "1 found in 2 commits of huts" in looked.out
    assert "Do not push it" in looked.out
    huts.write("HEAD^!", "a file of this name makes no difference\n")
    assert huts.look("--commits", "HEAD^!").code == 0


def test_a_new_file_in_a_range_is_judged_by_its_name_too(huts: Repository) -> None:
    huts.write("docs/.env", "DOOR=7\n")
    first = huts.commit("the settings")
    huts.write("id_rsa", "a file\n")
    second = huts.commit("another name")
    looked = huts.look("--commits", "HEAD~2..HEAD")
    assert looked.code == 1
    assert [line.partition(": ")[0] for line in looked.out.splitlines()[:2]] == [
        f"{first[:10]} docs/.env",
        f"{second[:10]} id_rsa",
    ]


def test_a_key_in_the_text_of_a_merged_signed_tag_is_found(huts: Repository) -> None:
    """git copies the whole tag into the merge commit, and takes one with such an end for a signed one."""
    end = "-----BEGIN PGP SIGNATURE-----\n\nabcd\n-----END PGP SIGNATURE-----\n"
    huts.git("switch", "-q", "-c", "side")
    huts.commit("on the side")
    huts.write("../tag.txt", f"v1\n\n{_TOKEN}\n{end}")
    huts.git("tag", "-a", "v1", "-F", "../tag.txt")
    huts.git("switch", "-q", "main")
    huts.git("merge", "-q", "--no-ff", "-m", "take v1", "v1")
    held = huts.git("rev-parse", "HEAD")
    looked = huts.look("--commits", "HEAD^..HEAD")
    assert looked.code == 1
    assert looked.found[0].startswith(
        f"{held[:10]} its header mergetag:8: {_TOKEN_SAID}"
    )


def test_a_merge_that_renames_a_page_and_adds_a_key_is_named(huts: Repository) -> None:
    text = "".join(f"line {number}\n" for number in range(30))
    huts.write("old.md", text)
    base = huts.commit("a page")
    huts.git("switch", "-q", "-c", "side")
    huts.write("side.md", "side\n")
    huts.commit("on the side")
    huts.git("switch", "-q", "main")
    huts.write("main.md", "main\n")
    huts.commit("on the other side")
    huts.git("merge", "-q", "--no-commit", "side")
    huts.git("mv", "old.md", ".env")
    huts.write(".env", f"{text}{_TOKEN}\n")
    merge = huts.commit("a merge with a new name")
    looked = huts.look("--commits", f"{base}..HEAD")
    assert looked.found[0].startswith(f"{merge[:10]} .env:31: {_TOKEN_SAID}")
    assert f"{merge[:10]} .env: a file of this name holds settings" in looked.out


def test_a_key_in_a_message_is_named_with_its_commit_and_line(huts: Repository) -> None:
    held = huts.commit(f"a subject\n\nThe key is {_TOKEN}\n")
    looked = huts.look("--commits", "HEAD^..HEAD")
    assert looked.code == 1
    assert looked.found[0].startswith(f"{held[:10]} its message:3: {_TOKEN_SAID}")


def test_a_merge_answers_for_its_own_lines_only(huts: Repository) -> None:
    """Not for those that one parent or the other held before it."""
    third = _run(36, "Lm8Vb3")
    huts.planted.append(third)
    top = "gh" + f"p_{third}"
    huts.write("a.md", "one\ntwo\nthree\nfour\nfive\n")
    base = huts.commit("a page")
    huts.git("switch", "-q", "-c", "side")
    huts.write("a.md", f"one\ntwo\nthree\nfour\nfive\n{_TOKEN}\n")
    side = huts.commit("a key on the side")
    huts.git("switch", "-q", "main")
    huts.write("a.md", f"{top}\none\ntwo\nthree\nfour\nfive\n")
    main = huts.commit("a key on top")
    huts.git("merge", "-q", "--no-commit", "side")
    huts.write("a.md", f"{top}\none\ntwo\nthree\nfour\nfive\n{_TOKEN}\n{_OTHER}\n")
    merge = huts.commit("a merge with a key of its own")
    looked = huts.look("--commits", f"{base}..HEAD")
    assert looked.code == 1
    assert sorted(line.partition(": holds")[0] for line in looked.found) == sorted(
        [f"{side[:10]} a.md:6", f"{main[:10]} a.md:1", f"{merge[:10]} a.md:8"]
    )


def test_an_empty_commit_is_read_by_its_message(huts: Repository) -> None:
    huts.commit("nothing changed")
    looked = huts.look("--commits", "HEAD^!")
    assert looked.code == 0
    assert "nothing found in 1 commit" in looked.out


def test_the_first_commit_of_a_repository_is_read_whole(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    new = Repository(tmp_path / "new", capsys)
    new.git("update-ref", "-d", "HEAD")
    new.stage("a.md", f"{_TOKEN}\n")
    assert new.look().found[0].startswith(f"a.md:1: {_TOKEN_SAID}")
    first = new.commit("the first one")
    new.write("b.md", "two\n")
    new.commit("the second one")
    new.git("switch", "-q", "--orphan", "other")
    new.write("c.md", f"{_OTHER}\n")
    other = new.commit("a history of its own")
    for commits in ("main..other", "main.."):
        looked = new.look("--commits", commits)
        assert looked.found[0].startswith(f"{other[:10]} c.md:1: {_TOKEN_SAID}")
        assert first not in looked.out
    looked = new.look("--commits", f"{first}^..main")
    assert looked.code == 2
    assert "write <commit>^! for it alone" in looked.out
    assert new.look("--commits", f"{first}^!").code == 1
    new.git("switch", "-q", "main")
    assert new.look("--commits", "..other").code == 1


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("HEAD..HEAD", "no commit in"),
        ("nowhere..HEAD", "git rev-list"),
        ("HEAD", "is no range"),
        (_TOKEN, "is no range"),
        ("--all", "is no range"),
        ("", "is no range"),
    ],
    ids=["empty", "unknown", "one-name", "a-key", "an-option", "blank"],
)
def test_a_range_without_a_commit_to_read_is_no_clean_look(
    huts: Repository, value: str, said: str
) -> None:
    looked = huts.look(f"--commits={value}")
    assert looked.code == 2
    assert said in looked.out
    assert "nothing found" not in looked.out


# --- every commit that a branch or a tag holds ----------------------------------------------------


def _without_a_commit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Repository:
    old = Repository(tmp_path / "old", capsys)
    old.git("update-ref", "-d", "HEAD")
    return old


def test_one_look_names_the_keys_of_every_branch_and_tag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """In the first commit, out of the file since; on a side branch; under a tag whose branch is gone; on the
    branch of somebody else, which is here as `origin/theirs` alone; and where `HEAD` stands on no branch. What
    lies in the stash goes to nobody, so it is not read."""
    old = _without_a_commit(tmp_path, capsys)
    keys = [_TOKEN, _OTHER, *("gh" + f"p_{_run(36, kind)}" for kind in ("Lm8", "Bv3"))]
    old.planted += keys[2:]
    old.write("first.md", f"{keys[0]}\n")
    held = {"first.md": old.commit("the first one")}
    old.write("first.md", "taken out\n")
    old.commit("the page, cleaned")
    for name, key in (("side", keys[1]), ("gone", keys[2]), ("theirs", keys[3])):
        old.git("switch", "-q", "-c", name, "main")
        old.write(f"{name}.md", f"{key}\n")
        held[f"{name}.md"] = old.commit(name)
    old.git("init", "-q", "--bare", "../theirs.git")
    old.git("remote", "add", "origin", "../theirs.git")
    old.git("push", "-q", "origin", "theirs")
    old.git("tag", "v1", "gone")
    old.git("switch", "-q", "--detach", "main")
    old.write("alone.md", f"{_address(_PASSWORD)}\n")
    held["alone.md"] = old.commit("on no branch")
    old.git("branch", "-q", "-D", "gone", "theirs")
    old.write("README.md", f"{_TOKEN}{_TOKEN}\n")
    old.git("stash", "-q")
    looked = old.look("--history")
    assert looked.code == 1
    assert sorted(_places(looked)) == sorted(
        f"{commit[:10]} {name}:1" for name, commit in held.items()
    )
    assert "5 found in 6 commits of old" in looked.out
    assert "The owner of a real key replaces it now" in looked.out
    assert "Do not push it" not in looked.out


def test_a_look_through_the_history_says_how_far_it_is(
    huts: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After each step, two commits here and no 200, and apart from the report."""
    monkeypatch.setattr("lemmi_ai_kit.commit_keys._STEP", 2)
    for number in range(4):
        huts.write(f"{number}.md", f"{_TOKEN if number == 2 else number}\n")
        huts.commit(f"page {number}")
    looked = huts.look("--history")
    assert looked.err.splitlines() == [
        "2 of 5 commits read, 0 found so far",
        "4 of 5 commits read, 1 found so far",
        "5 of 5 commits read, 1 found so far",
    ]
    assert "commits read" not in looked.out
    assert "1 found in 5 commits of huts (5 versions of files" in looked.out


def test_a_history_names_each_key_of_a_file_once_and_leaves_none_out(
    huts: Repository,
) -> None:
    """A test with made-up keys shows them in many commits, and a list that is cut hides the one that is real.
    So does a line that stands for another key too: whoever replaces the first one leaves the others."""
    third = _run(36, "Lm8Vb3")
    huts.planted.append(third)
    for name in range(41):
        huts.write(f"{name}.md", f"{_TOKEN}\n")
    first = huts.commit("many pages")
    huts.write("0.md", f"{_TOKEN}\n{_OTHER}\n{_address(_PASSWORD)}\n")
    second = huts.commit("two more on one of them")
    huts.write("0.md", "gh" + f"p_{third}\n")
    another = huts.commit("another one")
    huts.write("0.md", f"{_TOKEN}\n")
    last = huts.commit("the first one again")
    looked = huts.look("--history")
    assert len(looked.found) == 44
    assert looked.found[0] == (
        f"{first[:10]} 0.md:1: {_TOKEN_SAID}, and 1 more, the last in {last[:10]}"
    )
    assert looked.found[41:] == [
        f"{second[:10]} 0.md:2: {_TOKEN_SAID}",
        looked.found[42],
        f"{another[:10]} 0.md:1: {_TOKEN_SAID}",
    ]
    assert "0.md:3: holds an http or https URL" in looked.found[42]
    assert "45 found in 5 commits of huts" in looked.out
    assert "placeholder" not in looked.out, "an old commit is not written anew"


def test_a_history_names_the_keys_of_two_messages_and_of_two_names_apart(
    huts: Repository,
) -> None:
    """A message has no name of its own, and two names with a key in them are shown alike."""
    held: list[str] = []
    for number, key in enumerate((_TOKEN, _OTHER)):
        huts.write(f"{number}.md", f"{number}\n")
        held.append(f"{huts.commit(f'used {key} here')[:10]} its message:1")
        huts.write(f"{key}.md", "a page\n")
        held.append(f"{huts.commit('a page')[:10]} [GitHub token].md")
    looked = huts.look("--history")
    named = [line.partition(": ")[0] for line in looked.out.splitlines()[:5]]
    assert sorted(named[:4]) == sorted(held), looked.out
    assert named[4].startswith("4 found in 5 commits of huts")


def _lose(huts: Repository, place: str) -> None:
    """Take the object at `place` out of the repository, as a clone that holds only a part lacks it."""
    name = huts.git("rev-parse", place)
    file = huts.folder / ".git" / "objects" / name[:2] / name[2:]
    file.chmod(0o600)
    file.unlink()


def test_a_step_that_git_does_not_answer_costs_only_itself(
    huts: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lemmi_ai_kit.commit_keys._STEP", 1)
    huts.write("lost.md", "a page\n")
    lost = huts.commit("a page that will be missing")
    huts.write("held.md", f"{_TOKEN}\n")
    held = huts.commit("a key behind it")
    _lose(huts, "HEAD~1:lost.md")
    looked = huts.look("--history")
    assert looked.code == 1
    assert _places(looked) == [f"{held[:10]} held.md:1"]
    said = f"not looked at: 1 commit from {lost[:10]} to {lost[:10]}: git does not hold the object"
    assert said in looked.out
    huts.git("update-ref", "HEAD", lost)
    looked = huts.look("--history")
    assert looked.code == 2
    assert "no verdict: a part of 2 commits of huts" in looked.out
    assert "nothing found" not in looked.out


def test_a_shallow_clone_is_no_clean_history(huts: Repository, tmp_path: Path) -> None:
    huts.write("a.md", f"{_TOKEN}\n")
    huts.commit("a key")
    huts.write("a.md", "taken out\n")
    huts.commit("the page, cleaned")
    shallow = tmp_path / "shallow"
    huts.git("clone", "-q", "--depth", "1", huts.folder.as_uri(), str(shallow))
    looked = huts.look("--history", project=shallow)
    assert looked.code == 2
    assert "this clone is shallow (git fetch --unshallow brings them)" in looked.out
    assert "nothing found" not in looked.out
    huts.git("-C", str(shallow), "fetch", "-q", "--unshallow")
    assert huts.look("--history", project=shallow).code == 1


@pytest.mark.parametrize("option", ["--depth=1", "--single-branch"])
def test_a_clone_that_fetches_one_branch_is_no_clean_history(
    option: str, huts: Repository, tmp_path: Path
) -> None:
    """`--depth` leaves such a clone too, and what makes it whole again brings the one branch alone."""
    huts.git("switch", "-q", "-c", "theirs")
    huts.write("theirs.md", f"{_TOKEN}\n")
    held = huts.commit("a key on the branch of somebody else")
    huts.git("switch", "-q", "main")
    clone = tmp_path / "clone"
    huts.git("clone", "-q", option, huts.folder.as_uri(), str(clone))
    if option == "--depth=1":
        huts.git("-C", str(clone), "fetch", "-q", "--unshallow")
    huts.git("-C", str(clone), "fetch", "-q", "--all", "--tags")
    looked = huts.look("--history", project=clone)
    assert (looked.code, looked.found) == (2, [])
    assert "nothing found" not in looked.out
    way = 'git remote set-branches origin "*", then git fetch origin'
    assert (
        f"not looked at: the branches of the remote origin that this clone does not fetch ({way}"
        in looked.out
    )
    huts.git("-C", str(clone), "remote", "set-branches", "origin", "*")
    huts.git("-C", str(clone), "fetch", "-q", "origin")
    looked = huts.look("--history", project=clone)
    assert (looked.code, _places(looked)) == (1, [f"{held[:10]} theirs.md:1"])


def test_a_repository_without_a_commit_has_no_clean_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    looked = _without_a_commit(tmp_path, capsys).look("--history")
    assert looked.code == 2
    assert "no verdict: no commit in old" in looked.out


def test_a_whole_history_and_a_range_are_two_questions(huts: Repository) -> None:
    with pytest.raises(SystemExit) as refused:
        huts.look("--history", "--commits", "HEAD^!")
    assert refused.value.code == 2


# --- the lists of git that two pages print for the commits of a range -----------------------------

_ROOT = Path(__file__).resolve().parents[1]
_PAGES = (
    "plugins/core/skills/commit-message/SKILL.md",
    "plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md",
)
# As it stands in a block of code or between backticks.
_PRINTED_LIST = re.compile(r'git (?:-c \S+ )?log [^`\n]*"<[a-z ]+>\^?\.\.<[a-z]+>"')


def _listed(huts: Repository, first: str, commit: str) -> list[tuple[str, list[str]]]:
    """Each such list, run as its page prints it over the commits from `first` on: the command, and the files
    that it shows below `commit`."""
    blanks = {
        "<first>": first,
        "<remote base>": f"{first}^",
        "<last>": "HEAD",
        "<tip>": "HEAD",
        "<pattern>": r"\.specs/",
    }
    lists: list[tuple[str, list[str]]] = []
    for page in _PAGES:
        text = (_ROOT / page).read_text(encoding="utf-8")
        for command in _PRINTED_LIST.findall(text):
            line = command
            for blank, value in blanks.items():
                line = line.replace(blank, value)
            below, files = "", list[str]()
            for row in huts.git(*shlex.split(line)[1:]).splitlines():
                if re.fullmatch(r"[0-9a-f]{7,40}", row):
                    below = row
                elif row and commit.startswith(below):
                    files.append(row.rpartition("\t")[2])
            lists.append((command, files))
    assert len(lists) == 3
    return lists


def _a_solved_conflict(huts: Repository) -> None:
    for branch in ("side", "main"):
        huts.git("switch", "-q", branch)
        huts.write("page.md", f"one\nof {branch}\nthree\n")
        huts.commit(branch)
    huts.git("merge", "-q", "side", code=1)


def _a_merge_of_three(huts: Repository) -> None:
    for branch in ("side", "other", "main"):
        huts.git("switch", "-q", branch)
        huts.write(f"{branch}.md", f"{branch}\n")
        huts.commit(branch)
    huts.git("merge", "-q", "--no-commit", "side", "other")


@pytest.mark.parametrize("merge", [_a_solved_conflict, _a_merge_of_three])
def test_the_lists_show_what_a_merge_takes_in_before_its_commit(
    huts: Repository, merge: Callable[[Repository], None]
) -> None:
    """A private plan and a line that points to it, as `git add -A` at the end of a merge takes them in. git
    shows no file of a merge commit unless it is told to."""
    huts.write("page.md", "one\ntwo\nthree\n")
    first = huts.commit("a page")
    huts.git("branch", "side")
    huts.git("branch", "other")
    merge(huts)
    huts.write(".specs/план.md", "a private plan\n")
    huts.write("page.md", "one\nsee .specs/план.md\nthree\n")
    commit = huts.commit("the merge")
    for command, files in _listed(huts, first, commit):
        assert ("page.md" if "-G" in command else ".specs/план.md") in files, command


def test_the_lists_show_each_file_below_the_commit_that_adds_it(
    huts: Repository,
) -> None:
    """The other branch brings the plan and the line: they stand below its own commit, and nothing below the
    merge that adds nothing."""
    huts.write("page.md", "one\ntwo\nthree\n")
    first = huts.commit("a page")
    huts.git("switch", "-q", "-c", "side")
    huts.write(".specs/plan.md", "a private plan\n")
    huts.write("page.md", "one\nsee .specs/plan.md\nthree\n")
    side = huts.commit("side")
    huts.git("switch", "-q", "main")
    huts.write("main.md", "main\n")
    huts.commit("main")
    huts.git("merge", "-q", "--no-ff", "-m", "a merge", "side")
    for command, files in _listed(huts, first, side):
        own = ["page.md"] if "-G" in command else [".specs/plan.md", "page.md"]
        assert files == own, command
    for command, files in _listed(huts, first, huts.git("rev-parse", "HEAD")):
        assert files == [], command


# --- whose change it reads, and that it changes nothing -------------------------------------------


@pytest.fixture
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[pytest.MonkeyPatch]:
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    yield monkeypatch


def test_a_subfolder_and_a_linked_worktree_are_read_as_their_own_repository(
    huts: Repository, tmp_path: Path
) -> None:
    """The answer says that it read the repository around the folder: a bare one inside a project, or a
    submodule that was never checked out, looks like a subfolder."""
    huts.stage("docs/deep/a.md", f"{_TOKEN}\n")
    looked = huts.look(project=huts.folder / "docs" / "deep")
    assert looked.found[0].startswith(f"docs/deep/a.md:1: {_TOKEN_SAID}")
    said = "docs/deep is not the top folder of a repository: huts, which holds it, was read"
    assert said in looked.out
    assert "is not the top folder" not in huts.look().out
    huts.git("worktree", "add", "-q", str(tmp_path / "beside"), "-b", "beside")
    assert huts.look(project=tmp_path / "beside").code == 2


def test_a_hook_that_names_another_repository_or_index_is_no_trap(
    huts: Repository, tmp_path: Path, clean_environment: pytest.MonkeyPatch
) -> None:
    """git hands a hook its folder and its index: `git commit -a` makes an index of its own, and that
    one holds what the commit will keep."""
    other = tmp_path / "other"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    huts.stage("a.md", f"{_TOKEN}\n")
    clean_environment.setenv("GIT_DIR", str(other / ".git"))
    assert huts.look().code == 1
    clean_environment.delenv("GIT_DIR")
    huts.commit("the page")
    huts.write("README.md", f"{_OTHER}\n")
    index = tmp_path / "index-of-the-commit"
    index.write_bytes((huts.folder / ".git" / "index").read_bytes())
    clean_environment.setenv("GIT_INDEX_FILE", str(index))
    huts.git("add", "--", "README.md")
    looked = huts.look()
    assert looked.code == 1
    assert looked.found[0].startswith(f"README.md:1: {_TOKEN_SAID}")
    clean_environment.delenv("GIT_INDEX_FILE")
    assert huts.look().code == 2


def test_an_index_that_is_not_there_is_no_empty_one(
    huts: Repository, clean_environment: pytest.MonkeyPatch
) -> None:
    """A hook can hand on the name of an index in its own repository to a look at another one."""
    huts.stage("a.md", f"{_TOKEN}\n")
    clean_environment.setenv("GIT_INDEX_FILE", ".git/index.lock")
    looked = huts.look()
    assert looked.code == 2
    assert "GIT_INDEX_FILE" in looked.out
    assert "nothing found" not in looked.out


def test_an_object_that_the_clone_lacks_is_not_fetched_and_no_clean_look(
    huts: Repository, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    huts.write("a.md", f"{_TOKEN}\n")
    huts.commit("a page")
    huts.git("config", "uploadpack.allowFilter", "true")
    partial = tmp_path / "partial"
    source = huts.folder.as_uri()
    huts.git("clone", "-q", "--filter=blob:none", "--no-checkout", source, str(partial))
    asked = ("count-objects", "-v")
    before = huts.git("-C", str(partial), *asked)
    looked = huts.look("--commits", "HEAD^!", project=partial)
    assert looked.code == 2
    assert "git does not hold the object" in looked.out
    assert huts.git("-C", str(partial), *asked) == before


def test_settings_of_the_repository_hide_nothing_and_start_nothing(
    huts: Repository,
) -> None:
    huts.stage(".gitattributes", "*.md diff=shown filter=shown\n*.lock -diff\n")
    huts.stage("docs/a.md", f"{_TOKEN}\n")
    huts.stage("b.lock", f"{_OTHER}\n")
    started = huts.folder.parent / "started"
    program = f"touch '{started.as_posix()}' #"
    for key, value in (
        ("diff.external", program),
        ("diff.shown.textconv", program),
        ("filter.shown.clean", program),
        ("filter.shown.process", program),
        ("core.fsmonitor", program),
        ("diff.relative", "true"),
        ("diff.renames", "false"),
        ("diff.ignoreSubmodules", "all"),
        ("diff.noprefix", "true"),
        ("color.ui", "always"),
    ):
        huts.git("config", key, value)
    looked = huts.look(project=huts.folder / "docs")
    assert sorted(line.partition(": holds")[0] for line in looked.found) == [
        "b.lock:1",
        "docs/a.md:1",
    ]
    assert not started.exists()
    status = ["git", "status"]  # whatever it answers: the planted filter is none
    subprocess.run(status, cwd=huts.folder, capture_output=True, check=False)
    assert started.exists(), (
        "the planted program never starts, so its absence said nothing"
    )


def test_a_name_that_git_would_quote_is_printed_as_it_is(huts: Repository) -> None:
    name = "сторінка з 'назвою'.md"
    huts.stage(name, f"{_TOKEN}\n")
    assert huts.look().found[0].startswith(f"{name}:1: {_TOKEN_SAID}")


def test_a_name_that_is_no_utf_8_is_printed_with_question_marks(
    huts: Repository,
) -> None:
    """So is a sign that a terminal would obey."""
    held = huts.git("rev-parse", "HEAD:README.md")
    huts.index(b"100644 " + held.encode() + b"\tstra\xdfe\x1b/.env\n")
    looked = huts.look()
    assert looked.code == 1
    assert "stra?e?/.env: a file of this name" in looked.out


def test_without_a_folder_the_one_it_starts_in_is_read(
    huts: Repository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    huts.stage("docs/a.md", f"{_TOKEN}\n")
    monkeypatch.chdir(huts.folder / "docs")
    assert main([COMMAND]) == 1
    assert f"docs/a.md:1: {_TOKEN_SAID}" in capsys.readouterr().out


def test_a_look_writes_nothing(huts: Repository) -> None:
    def state() -> dict[str, tuple[int, bytes]]:
        return {
            path.relative_to(huts.folder).as_posix(): (
                path.stat().st_mtime_ns,
                path.read_bytes(),
            )
            for path in sorted(huts.folder.rglob("*"))
            if path.is_file()
        }

    huts.stage("a.md", f"{_TOKEN}\n")
    os.utime(huts.folder / "README.md")  # git would refresh its index for this one
    before = state()
    assert huts.look().code == 1
    assert huts.look("--commits", "HEAD^!").code == 0
    assert state() == before


def test_the_help_names_every_form_and_what_is_never_found(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        main([COMMAND, "--help"])
    said = " ".join(capsys.readouterr().out.split())
    assert all(form in said for form in _KINDS)
    assert "A key that is split over two lines is not found." in said
    assert commit_keys.MOST_BYTES == 20_000_000 and "more than 20 MB" in said
