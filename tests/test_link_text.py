"""A link that a clone holds as a small text file, as git writes it where `core.symlinks` is false:
`service-index` and `team-map` answer as in a clone that holds the link itself.

Each case makes one host with real git and clones it twice, once with links and once with their
texts, and compares the whole output of both and the map each one writes. This needs no Windows:
`git clone -c core.symlinks=false` gives such a clone on every system. What the clone with links
says is asserted too, so that no case passes with both of them wrong.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_shared_branch import (
    MAP_FILE,
    Files,
    Link,
    Service,
    api,
    cloned,
    command_of,
    hosted,
    not_reading,
    put,
    starts_recorded,
)
from test_team_project import NO_MAINTENANCE, NO_NETWORK, git, repository

from lemmi_ai_kit import scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import load_manifest

RULES = "# Billing\n\nTest command: `make check`\n"
MANIFEST = '{"name": "b", "version": "1.0.0", "scripts": {"test": "jest"}}\n'
EVENTS = (
    "asyncapi: 3.0.0\ninfo:\n  title: Events\n  version: 1.0.0\n"
    "operations:\n  sent:\n    action: send\n    channel:\n      $ref: '#/channels/sent'\n"
)
SECRET = "Canary"  # what a file says that no run may open
OUTSIDE = "path-outside-workspace"
NOT_FOLLOWED = (
    "could not measure: a link that leads to no file of its repository; not opened"
)
NEVER_OPENED = "could not measure: a link; it is never opened"
REPLACE_IT = "could not measure: it is a link; replace it with a file of its own"
# What each refusal of such a text says after the file's name, or after "it".
AS_TEXT = (
    "is a link that git wrote as a text file: git still keeps it as a link, so first note the "
    "path it holds, delete it and commit that, then write it as a file of its own with the text "
    "that stands at that path, `git add` it and commit again"
)
MAY_BE_TEXT = (
    "holds only the path of another file, as a link that git wrote as a text file does, and git "
    "does not say here whether it is one: run this again where git answers"
)
# A repository with a team map of its own.
MONO: Files = {
    "package.json": '{"workspaces": ["apps/*"]}\n',
    "apps/web/package.json": MANIFEST,
}


@pytest.fixture(autouse=True)
def no_ambient_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """As in tests/test_shared_branch.py: git reads the settings of the test alone."""
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("LC_ALL", "C")


def two_clones(root: Path, *services: Service) -> tuple[Path, Path]:
    """Two workspaces with a clone of each service: one with links, one with their texts."""
    both = root / "ws-links", root / "ws-texts"
    for ws, links in zip(both, ("true", "false"), strict=True):
        for made in services:
            cloned(made, "-c", f"core.symlinks={links}", into=ws)
            git(ws / made.name, "fetch", "-q", "origin")
    return both


def held_as_text(clone: Path, files: Files) -> None:
    """The plant: each link of `files` is a plain file in `clone`, with the link's text."""
    for name, held in files.items():
        if isinstance(held, Link):
            path = clone / name
            assert not path.is_symlink() and path.read_bytes() == held.target.encode()


def said(capsys: pytest.CaptureFixture[str], ws: Path, *words: str) -> tuple[int, str]:
    """The exit code of a command for the workspace `ws` and what it prints, the workspace's own
    name left out."""
    code = main([words[0], "--workspace", str(ws), *words[1:]])
    printed = capsys.readouterr()
    assert printed.err == "", printed.err
    return code, printed.out.replace(str(ws), "<ws>").replace(ws.name, "<ws>")


def read(capsys: pytest.CaptureFixture[str], ws: Path, *flags: str) -> tuple[int, str]:
    """A write of the map of `ws`."""
    where = ("--tracked-location", str(ws))
    return said(capsys, ws, "service-index", *where, "--write", *flags)


def looked(capsys: pytest.CaptureFixture[str], ws: Path) -> tuple[int, str]:
    return said(capsys, ws, "team-map")


# What each case commits, and words that the clone with links has to say of it.
SAME: dict[str, tuple[Files, str]] = {
    "the rules": ({"AGENTS.md": Link("CLAUDE.md"), "CLAUDE.md": RULES}, "`make check`"),
    "a link to a link": (
        {
            "AGENTS.md": Link("CLAUDE.md"),
            "CLAUDE.md": Link("docs/ai.md"),
            "docs/ai.md": RULES,
        },
        "`make check`",
    ),
    "through a linked folder": (
        {
            "AGENTS.md": Link("docs/ai.md"),
            "docs": Link("./handbook"),
            "handbook/ai.md": RULES,
        },
        "`make check`",
    ),
    "a contract": (
        {"out/openapi.yaml": Link("../spec/v1.yaml"), "spec/v1.yaml": api("Pay")},
        "Pay",
    ),
    "an event contract": (
        {"events.asyncapi.yaml": Link("spec/events.yaml"), "spec/events.yaml": EVENTS},
        "sends sent",
    ),
    "a manifest": (
        {
            "package.json": Link("config/web.json"),
            "config/web.json": MANIFEST,
            "package-lock.json": "{}\n",
        },
        "`npm test`",
    ),
    "to nothing": (
        {"openapi.yaml": Link("spec/gone.yaml")},
        "it is not a regular file; not opened",
    ),
    "out of the workspace": ({"openapi.yaml": Link("../../outside.yaml")}, OUTSIDE),
    "an event contract out of the workspace": (
        {"events.asyncapi.yaml": Link("../../outside.yaml")},
        OUTSIDE,
    ),
}


@pytest.mark.parametrize("case", SAME)
def test_a_link_held_as_text_gives_the_answers_of_the_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    files, words = SAME[case]
    (tmp_path / "outside.yaml").write_text(api(SECRET), encoding="utf-8")
    made = hosted(tmp_path, {"README.md": "# B\n", **files})
    links, texts = two_clones(tmp_path, made)
    held_as_text(texts / "billing", files)

    expected = read(capsys, links)

    assert words in expected[1] and SECRET not in expected[1], expected[1]
    assert read(capsys, texts) == expected
    assert (texts / MAP_FILE).read_bytes() == (links / MAP_FILE).read_bytes()
    assert looked(capsys, texts) == looked(capsys, links)


@pytest.mark.parametrize("writer", ["ws-links", "ws-texts"])
def test_a_map_from_one_kind_of_clone_is_current_in_the_other(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], writer: str
) -> None:
    """Nobody edited a file, so no line says `(edited)`; after an edit both clones say so."""
    files: Files = {"AGENTS.md": Link("CLAUDE.md"), "CLAUDE.md": RULES}
    both = two_clones(tmp_path, hosted(tmp_path, files))
    held_as_text(both[1] / "billing", files)
    (theirs,) = [ws for ws in both if ws.name == writer]
    (ours,) = [ws for ws in both if ws.name != writer]
    assert read(capsys, theirs)[0] == 0
    (ours / MAP_FILE).parent.mkdir()
    shutil.copyfile(theirs / MAP_FILE, ours / MAP_FILE)

    for ws in both:
        code, out = looked(capsys, ws)
        assert code == 0 and "`make check`" in out, out
        assert "freshness billing: unchanged, also on origin/main" in out, out

    for ws in both:
        edited = RULES.replace("check", "verify")
        (ws / "billing" / "CLAUDE.md").write_text(edited, encoding="utf-8")
        differs = "only your clone differs: billing/AGENTS.md (edited)"
        assert differs in looked(capsys, ws)[1]


@pytest.mark.parametrize(
    "target",
    [
        "../shipping/openapi.yaml",
        "openapi.yaml",
        "a/../../shipping/x.yaml",
        "ext/openapi.yaml",
    ],
)
def test_a_text_that_leads_out_of_the_repository_or_to_itself_opens_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    """A link itself is followed as far as the workspace; its text only within the repository."""
    files: Files = {"openapi.yaml": Link(target), "a/b.txt": "B\n"}
    other: Files = {"openapi.yaml": api(SECRET), "x.yaml": api(SECRET)}
    billing, shipping = hosted(tmp_path, files), hosted(tmp_path, other, "shipping")
    _, texts = two_clones(tmp_path, billing, shipping)
    held_as_text(texts / "billing", files)
    # A folder's link that the disk has and git does not: no text says where it leads.
    put(texts / "billing", {"ext": Link("../shipping")})

    code, out = read(capsys, texts)

    assert code == 2 and NOT_FOLLOWED in out, out
    named = [line for line in out.splitlines() if SECRET in line]
    assert named and all("shipping" in line for line in named), out


@pytest.mark.parametrize("kind", ["committed", "not committed", "a link replaced"])
def test_a_file_that_only_looks_like_a_link_is_read_as_it_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """For git each of these is a plain file: the text of a link makes none. The last one stands in
    a clone that makes links, in the place of one."""
    files: Files = {"spec/v1.yaml": api(SECRET)}
    plain: Files = {"openapi.yaml": "spec/v1.yaml"}
    if kind == "committed":
        files = {**files, **plain}
    if kind == "a link replaced":
        files = {**files, "openapi.yaml": Link("spec/v1.yaml")}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files))
    ws = links if kind == "a link replaced" else texts
    path = ws / "billing" / "openapi.yaml"
    path.unlink(missing_ok=True)
    path.write_bytes(b"spec/v1.yaml")

    code, out = read(capsys, ws)

    assert code == 2 and SECRET not in out, out
    assert "billing/openapi.yaml:1: " in out, out


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("package.json", '{"workspaces": ["apps/*"]}\n'),
        ("pnpm-workspace.yaml", "packages:\n  - apps/*\n"),
        (".ai/service-folders.txt", "apps/web\n"),
    ],
)
def test_a_list_of_service_folders_held_as_the_text_of_a_link_is_refused_as_the_link_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, text: str
) -> None:
    up = "../" * name.count("/")
    files: Files = {
        name: Link(f"{up}kept/list"),
        "kept/list": text,
        "apps/web/package.json": MANIFEST,
    }
    links, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)

    expected = read(capsys, links / "mono")

    assert expected[0] == 2 and f"{name}: {NEVER_OPENED}" in expected[1], expected[1]
    assert read(capsys, texts / "mono") == expected


def test_a_list_of_service_folders_on_one_line_is_no_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Short and without a line end, as the text of a link is; for git it is a plain file."""
    files: Files = {
        "package.json": '{"workspaces": ["apps/*"]}',
        "apps/web/package.json": MANIFEST,
    }
    links, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))

    expected = read(capsys, links / "mono")

    assert expected[0] == 0 and "| apps/web |" in expected[1], expected[1]
    assert read(capsys, texts / "mono") == expected


def test_git_is_asked_only_about_a_file_that_can_be_the_text_of_a_link(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file with a line end cannot be one, so to read the plain files of such a clone costs no git;
    the control is one with none. What a look starts for that one only reads. A write asks the
    repository that it writes to, whatever the files there hold."""
    files: Files = {"AGENTS.md": RULES, "openapi.yaml": api("Pay")}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files))
    starts = starts_recorded(monkeypatch)

    def asked() -> set[tuple[str, str]]:
        """The commands about links that ran since the last question, each with its repository."""
        ran = {(start.folder.name, command_of(start)[0]) for start in starts}
        starts.clear()
        return {(name, word) for name, word in ran if word in ("config", "ls-files")}

    of_the_write = {(texts.name, "config")}
    of_the_text = {("billing", "config"), ("billing", "ls-files")}
    assert (read(capsys, texts)[0], asked()) == (0, of_the_write)
    assert (looked(capsys, texts)[0], asked()) == (0, set())
    api_text = '{"openapi": "3.0.0", "info": {"title": "Pay", "version": "1.0.0"}}'
    put(texts / "billing", {"openapi.yaml": None, "openapi.json": api_text})
    code = read(capsys, texts, "--accept", "billing")[0]
    assert (code, asked()) == (0, of_the_write | of_the_text)
    looked(capsys, texts)
    assert starts and not_reading(starts) == []
    assert asked() == of_the_text


def test_a_link_somebody_made_in_such_a_clone_is_followed_as_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file it leads to is one line with no line end, which is no further link."""
    files: Files = {
        "AGENTS.md": Link("CLAUDE.md"),
        "CLAUDE.md": Link("docs/ai.md"),
        "docs/ai.md": "Test command: `make check`",
    }
    _, texts = two_clones(tmp_path, hosted(tmp_path, files))
    put(texts / "billing", {"CLAUDE.md": None})
    put(texts / "billing", {"CLAUDE.md": Link("docs/ai.md")})

    code, out = read(capsys, texts)

    assert code == 0 and "| `make check` |" in out, out


def test_a_text_is_read_as_it_is_where_git_does_not_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files: Files = {"AGENTS.md": Link("CLAUDE.md"), "CLAUDE.md": RULES}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files))
    (texts / "billing" / ".git" / "index").write_bytes(b"damaged")

    code, out = read(capsys, texts)

    assert code == 0 and "make check" not in out, out


@pytest.mark.parametrize(
    ("name", "files"),
    [
        ("CLAUDE.md", {"CLAUDE.md": Link("AGENTS.md"), "AGENTS.md": RULES}),
        ("AGENTS.md", {"AGENTS.md": Link("CLAUDE.md"), "CLAUDE.md": RULES}),
        ("AGENTS.md", {"AGENTS.md": Link("docs/ai.md"), "docs/ai.md": RULES}),
        (MAP_FILE, {MAP_FILE: Link("../docs/map.md"), "docs/map.md": "# Map\n"}),
    ],
)
def test_no_write_of_the_map_changes_the_text_of_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, files: Files
) -> None:
    """For git the text is where the link leads: with the kit's lines in it, a clone that makes links
    cannot make this one, or makes one to nowhere. A link itself is written through, as it was,
    but for the CLAUDE.md that takes the team block."""
    files = {**MONO, **files}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)
    kept = (texts / "mono" / name).read_bytes()

    assert read(capsys, links / "mono")[0] == 0
    where = ("--tracked-location", str(texts / "mono"))
    dry = said(capsys, texts / "mono", "service-index", *where)
    code, out = read(capsys, texts / "mono")

    assert (texts / "mono" / name).read_bytes() == kept
    if name == "CLAUDE.md":
        refused = f"block, which is not written: {name} {AS_TEXT}\n"
        assert (code, dry[0]) == (0, 0) and refused in out and refused in dry[1], out
        for written in (MAP_FILE, "AGENTS.md"):
            ours, theirs = (ws / "mono" / written for ws in (texts, links))
            assert ours.read_bytes() == theirs.read_bytes()
    else:
        assert code == 2 and f"{name}: could not measure: it {AS_TEXT}\n" in out, out
        assert "nothing written" in out and dry == (code, out)
        assert git(texts / "mono", "status", "--porcelain").strip() == ""


# What stands in the place of a link that such a clone held as text, once somebody or an editor saved
# the file; None when it was deleted and that is not committed.
SAVED: dict[str, bytes | None] = {
    "a line end added": b"docs/ai.md\n",
    "a line end of Windows added": b"docs/ai.md\r\n",
    "a text of their own": b"# Mine\n\nBe brief.\n",
    "emptied": b"",
    "deleted": None,
}


def saved(path: Path, held: bytes | None) -> None:
    path.unlink()
    if held is not None:
        path.write_bytes(held)


def held_now(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


@pytest.mark.parametrize("held", SAVED.values(), ids=SAVED)
@pytest.mark.parametrize("name", ["CLAUDE.md", "AGENTS.md", MAP_FILE.as_posix()])
def test_no_write_goes_into_a_file_that_git_keeps_as_a_link_whatever_it_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, held: bytes | None
) -> None:
    """`git add` keeps the kind that the index has, so what a write puts there becomes the place the
    link leads to, and no colleague can make such a link. The way out that is printed ends that."""
    up = "../" * name.count("/")
    files: Files = {**MONO, "docs/ai.md": "# Rules\n", name: Link(f"{up}docs/ai.md")}
    made = hosted(tmp_path, files, "mono")
    top = two_clones(tmp_path, made)[1] / "mono"
    held_as_text(top, files)
    saved(top / name, held)
    where = ("--tracked-location", str(top))

    dry = said(capsys, top, "service-index", *where)
    code, out = read(capsys, top)

    assert held_now(top / name) == held
    if name == "CLAUDE.md":
        refused = f"block, which is not written: {name} {AS_TEXT}\n"
        assert (code, dry[0]) == (0, 0) and refused in out and refused in dry[1], out
    else:
        assert code == 2 and f"{name}: could not measure: it {AS_TEXT}\n" in out, out
        assert "nothing written" in out and dry == (code, out)
    (top / name).unlink(missing_ok=True)
    git(top, "add", "-A", "--", name)
    git(top, "commit", "-q", "-m", "the link goes", "--", name)

    code, out = read(capsys, top)

    assert code == 0 and AS_TEXT not in out, out
    git(top, "add", "-A")
    git(top, "commit", "-q", "-m", "a file of its own")
    git(top, "push", "-q", "origin", "HEAD:main")
    cloned(made, "-c", "core.symlinks=true", into=tmp_path / "ws-colleague")
    theirs = tmp_path / "ws-colleague" / "mono" / name
    assert not theirs.is_symlink() and theirs.read_bytes() == held_now(top / name)


@pytest.mark.parametrize("held", SAVED.values(), ids=SAVED)
def test_the_set_up_writes_into_no_file_that_git_keeps_as_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], held: bytes | None
) -> None:
    """The control is `CLAUDE.md`, a plain file of the same clone: it is replaced."""
    files: Files = {
        "AGENTS.md": Link("docs/ai.md"),
        "docs/ai.md": RULES,
        "CLAUDE.md": "# C\n",
    }
    top = two_clones(tmp_path, hosted(tmp_path, files))[1] / "billing"
    held_as_text(top, files)
    saved(top / "AGENTS.md", held)

    code = main(["scaffold", str(top), "--reseed"])
    out = capsys.readouterr().out

    assert code == 0 and f"\n  - AGENTS.md: {AS_TEXT}\n" in out, out
    assert held_now(top / "AGENTS.md") == held
    assert "overwritten: 1" in out and "@AGENTS.md" in (top / "CLAUDE.md").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize("links", [True, False], ids=["links", "texts"])
def test_a_file_that_is_none_for_git_or_replaced_a_link_on_this_disk_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], links: bool
) -> None:
    """The control: where the clone holds links, git takes the new file in place of the link as the
    plain file it is, and in the other clone the same file is a plain one from the start."""
    text = "docs/ai.md\n"
    files: Files = {
        **MONO,
        "docs/ai.md": "# Rules\n",
        "CLAUDE.md": Link("docs/ai.md") if links else text,
        "docs/link.md": Link("ai.md"),
    }
    made = hosted(tmp_path, files, "mono")
    top = two_clones(tmp_path, made)[0 if links else 1] / "mono"
    saved(top / "CLAUDE.md", text.encode())

    code, out = read(capsys, top)

    assert code == 0 and AS_TEXT not in out, out
    assert b"team-block" in (top / "CLAUDE.md").read_bytes()
    git(top, "add", "-A")
    git(top, "commit", "-q", "-m", "m")
    assert git(top, "ls-tree", "HEAD", "CLAUDE.md").startswith("100644 ")


@pytest.mark.parametrize(
    ("inside", "typed"),
    [
        ("agents.md", ""),
        ("Caf\u00e9/AGENTS.md", "CAF\u00c9"),
        ("Caf\u00e9/AGENTS.md", "Cafe\u0301"),
    ],
    ids=["the file", "a folder in capitals", "a folder with its accent apart"],
)
def test_a_link_that_git_names_in_other_letters_is_not_written_into(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], inside: str, typed: str
) -> None:
    """Where the disk takes both spellings for one file, git keeps the link under its own. Where the
    disk tells them apart, the file that was asked for is another one, and it is written."""
    folder = Path(inside).parent
    files: Files = {
        inside: Link("docs/ai.md"),
        (folder / "docs/ai.md").as_posix(): RULES,
    }
    top = two_clones(tmp_path, hosted(tmp_path, files))[1] / "billing"
    held_as_text(top, files)
    project = top / typed
    one_file = (project / "AGENTS.md").exists()
    project.mkdir(exist_ok=True)

    code = main(["scaffold", str(project), "--reseed"])
    out = capsys.readouterr().out

    assert code == 0 and (f"\n  - AGENTS.md: {AS_TEXT}\n" in out) == one_file, out
    assert (top / inside).read_bytes() == b"docs/ai.md"


def test_a_link_whose_target_holds_a_line_break_is_not_written_into(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files: Files = {**MONO, "CLAUDE.md": Link("docs/a\nb.md")}
    top = two_clones(tmp_path, hosted(tmp_path, files, "mono"))[1] / "mono"
    held_as_text(top, files)

    code, out = read(capsys, top)

    assert code == 0 and f"CLAUDE.md {AS_TEXT}\n" in out, out
    assert (top / "CLAUDE.md").read_bytes() == b"docs/a\nb.md"


def test_the_way_back_leaves_the_block_in_a_file_that_git_keeps_as_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An earlier release wrote the team block into such a text. The control is the same block in a
    plain file, which the way back takes out."""
    files: Files = {**MONO, "docs/ai.md": "# Rules\n", "CLAUDE.md": Link("docs/ai.md")}
    top = two_clones(tmp_path, hosted(tmp_path, files, "mono"))[1] / "mono"
    (top / "CLAUDE.md").unlink()
    git(top, "commit", "-q", "-m", "the link goes", "--", "CLAUDE.md")
    assert read(capsys, top)[0] == 0
    written = (top / "CLAUDE.md").read_bytes()
    assert b"team-block" in written

    code, out = read(capsys, top, "--in-agents-md")

    assert code == 0 and "is taken out" in out, out
    assert b"team-block" not in (top / "CLAUDE.md").read_bytes()
    git(top, "reset", "-q", "--soft", "HEAD~1")
    git(top, "reset", "-q")
    (top / "CLAUDE.md").write_bytes(written)
    assert git(top, "ls-files", "-s", "CLAUDE.md").startswith("120000 ")

    code, out = read(capsys, top, "--in-agents-md")

    assert code == 0 and f"CLAUDE.md {AS_TEXT}, without that block\n" in out, out
    assert (top / "CLAUDE.md").read_bytes() == written


def test_a_link_somebody_made_in_such_a_clone_is_still_written_through(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """For git it is a link too, and the file it leads to looks like the text of one."""
    files: Files = {**MONO, "AGENTS.md": Link("docs/ai.md"), "docs/ai.md": "Be kind."}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    top = texts / "mono"
    put(top, {"AGENTS.md": None})
    put(top, {"AGENTS.md": Link("docs/ai.md")})

    code, out = read(capsys, top)

    assert code == 0 and (top / "AGENTS.md").is_symlink(), out
    assert b"team-map" in (top / "docs" / "ai.md").read_bytes()


def test_the_rules_of_a_team_held_as_the_text_of_a_link_are_refused_as_the_link_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = ".ai/team-rules.md"
    files: Files = {**MONO, name: Link("../docs/r.md"), "docs/r.md": "Be kind.\n"}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)

    expected = read(capsys, links / "mono")

    assert expected[0] == 2 and f"{name}: {REPLACE_IT}\n" in expected[1], expected[1]
    way_out = expected[1].replace(REPLACE_IT, f"could not measure: it {AS_TEXT}")
    assert read(capsys, texts / "mono") == (2, way_out)


# What git is asked for by a person who commits the files of `{}`.
COMMITS: dict[str, tuple[str, ...]] = {
    "all that changed": ("add -A", "commit -q -m m"),
    "by their names": ("add -A", "commit -q -m m -- {}"),
    # GitHub Desktop stages anew before each commit, so nothing staged by hand is left.
    "in GitHub Desktop": (
        "reset -q -- .",
        "update-index --add --remove --replace -- {}",
        "commit -q -m m",
    ),
}


@pytest.mark.parametrize("asked", COMMITS.values(), ids=COMMITS)
def test_the_way_out_that_is_printed_makes_a_plain_file_for_everybody(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], asked: tuple[str, ...]
) -> None:
    """However the person commits. A new file in the place of the text is not enough, and taking the
    link out of the index alone is not either: git takes the kind from the last commit again."""
    held = MAP_FILE.as_posix()
    own = {"CLAUDE.md": "# C\n", "AGENTS.md": "# A\n", held: "# Team map\n"}
    files: Files = {**MONO, "kept.md": "# K\n"}
    for name in own:
        files[name] = Link("../kept.md" if "/" in name else "kept.md")
    made = hosted(tmp_path, files, "mono")
    top = two_clones(tmp_path, made)[1] / "mono"
    held_as_text(top, files)
    for name, text in own.items():
        put(top, {name: text})
        git(top, "add", name)
        assert git(top, "ls-files", "-s", name).startswith("120000 ")
        git(top, "rm", "-q", "--cached", name)
        git(top, "reset", "-q", "--", ".")
        git(top, "add", name)
        assert git(top, "ls-files", "-s", name).startswith("120000 ")

    def commit() -> None:
        for words in asked:
            git(top, *words.replace("{}", " ".join(own)).split())

    for name in own:
        (top / name).unlink()
    commit()
    put(top, own)
    code, out = read(capsys, top)
    commit()

    assert code == 0 and AS_TEXT not in out, out
    git(top, "push", "-q", "origin", "HEAD:main")
    cloned(made, "-c", "core.symlinks=true", into=tmp_path / "ws-colleague")
    for name in own:
        theirs = tmp_path / "ws-colleague" / "mono" / name
        assert theirs.is_file() and not theirs.is_symlink()
        assert theirs.read_bytes() == (top / name).read_bytes()


@pytest.mark.parametrize(
    ("files", "row"),
    [
        ({"yarn.lock": Link("kept/lock"), "kept/lock": "\n"}, "| apps/web |"),
        (
            {
                "apps/api/package.json": Link("../../kept/api.json"),
                "kept/api.json": MANIFEST,
            },
            "| apps/api |",
        ),
    ],
    ids=["a lock file", "the manifest of a member"],
)
def test_a_link_that_does_not_count_does_not_count_as_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], files: Files, row: str
) -> None:
    """The lock file names no package manager, and the member gets no row."""
    files = {**MONO, **files}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)

    assert (read(capsys, links / "mono")[0], read(capsys, texts / "mono")[0]) == (0, 0)

    expected = (links / "mono" / MAP_FILE).read_text(encoding="utf-8")
    assert "yarn test" not in expected and (row in expected) == ("web" in row), expected
    assert (texts / "mono" / MAP_FILE).read_text(encoding="utf-8") == expected


@pytest.mark.parametrize("name", ["CLAUDE.md", "AGENTS.md"])
def test_the_set_up_does_not_write_into_the_text_of_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    files: Files = {name: Link("docs/ai.md"), "docs/ai.md": RULES}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files))
    held_as_text(texts / "billing", files)

    for ws, says in ((links, "is a symbolic link"), (texts, AS_TEXT)):
        code = main(["scaffold", str(ws / "billing"), "--reseed"])
        out = capsys.readouterr().out

        assert code == 0 and f"\n  - {name}: {says}\n" in out, out
        assert git(ws / "billing", "status", "--porcelain", name, "docs").strip() == ""


@pytest.mark.parametrize("flags", [(), ("--reseed",)], ids=["first run", "reseed"])
@pytest.mark.parametrize(
    "silent", ["git is not on the path", "another owner's repository"]
)
def test_the_set_up_leaves_what_may_be_the_text_of_a_link_where_git_gives_no_answer(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    silent: str,
    flags: tuple[str, ...],
) -> None:
    """A file that holds just the path of another one: with git silent no run can tell it from a
    link, so nothing is written into it and no line is asked for in it."""
    files: Files = {"AGENTS.md": RULES, "CLAUDE.md": Link("AGENTS.md")}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files))
    held_as_text(texts / "billing", files)
    if silent == "git is not on the path":
        monkeypatch.setenv("PATH", str(tmp_path / "no-programs"))
    else:
        monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")

    code = main(["scaffold", str(texts / "billing"), *flags])
    out = capsys.readouterr().out

    assert (texts / "billing" / "CLAUDE.md").read_bytes() == b"AGENTS.md", out
    assert code == 0 and f"\n  - CLAUDE.md: {MAY_BE_TEXT}\n" in out, out
    assert NO_IMPORT not in out, out


@pytest.mark.parametrize(
    ("name", "written"),
    [
        ("CLAUDE.md", "with the import"),
        ("CLAUDE.md", "the kit's own file"),
        ("AGENTS.md", "the kit's own file"),
        ("AGENTS.md", "the kit's file and a line"),
    ],
)
def test_the_set_up_names_a_link_held_as_text_that_already_holds_what_it_asks_for(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, written: str
) -> None:
    """Somebody, or an older kit, wrote the file into the text of a link: nothing is missing, and
    the next commit makes those lines the place the link leads to."""
    files: Files = {name: Link("docs/ai.md"), "docs/ai.md": RULES}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files))
    held_as_text(texts / "billing", files)
    scaffold.scaffold(tmp_path / "seed", load_manifest())
    seeded = (tmp_path / "seed" / name).read_bytes()
    holds = {
        "with the import": b"@AGENTS.md\n",
        "the kit's own file": seeded,
        "the kit's file and a line": seeded + b"\nOur own line.\n",
    }
    (texts / "billing" / name).write_bytes(holds[written])

    code = main(["scaffold", str(texts / "billing")])
    out = capsys.readouterr().out

    assert code == 0 and f"\n  - {name}: {AS_TEXT}\n" in out, out


def test_no_baseline_is_written_where_git_keeps_the_file_as_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Deleted without a commit: git still keeps the name as a link."""
    name = "accepted-findings.json"
    files: Files = {**MONO, name: Link("docs/a.json"), "docs/a.json": "{}\n"}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)
    assert read(capsys, texts / "mono")[0] == 0
    (texts / "mono" / name).unlink()

    code, out = said(capsys, texts / "mono", "spec-check", "--write-baseline")

    assert code == 2 and f"could not measure: it {AS_TEXT}" in out, out
    assert not (texts / "mono" / name).exists()


@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["unix", "windows"])
def test_the_text_of_a_link_saved_with_a_line_end_is_no_rule_of_the_team(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], end: str
) -> None:
    """An editor added the line end. The path is not the team's rules and reaches no team block."""
    name = ".ai/team-rules.md"
    files: Files = {**MONO, name: Link("../docs/r.md"), "docs/r.md": "Be kind.\n"}
    _, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)
    (texts / "mono" / name).write_bytes(f"../docs/r.md{end}".encode())

    code, out = read(capsys, texts / "mono")

    assert code == 2 and f"{name}: could not measure: it {AS_TEXT}\n" in out, out


NO_IMPORT = "CLAUDE.md: does not import AGENTS.md"
NO_SECTIONS = "AGENTS.md: holds none of the kit's sections"


def test_the_set_up_does_not_ask_for_an_import_in_the_text_of_a_link_to_the_rules(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The line would go into the target of the link, which then leads nowhere in every other clone.
    The way out stands in its place, since Claude Code reads the text there and not the rules. The
    control is the clone with links: the two are one file, and nothing is said."""
    files: Files = {"CLAUDE.md": Link("AGENTS.md"), "AGENTS.md": RULES}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files))
    held_as_text(texts / "billing", files)

    for ws, says in ((links, "CLAUDE.md\n"), (texts, f"CLAUDE.md: {AS_TEXT}\n")):
        for flags in ((), ("--dry-run",)):
            code = main(["scaffold", str(ws / "billing"), *flags])
            out = capsys.readouterr().out

            assert code == 0 and f"\n  - {says}" in out and NO_IMPORT not in out, out


@pytest.mark.parametrize("held", [b"keep", *SAVED.values()], ids=["untouched", *SAVED])
@pytest.mark.parametrize(
    ("name", "advice"), [("CLAUDE.md", NO_IMPORT), ("AGENTS.md", NO_SECTIONS)]
)
def test_the_set_up_gives_no_advice_to_add_lines_to_a_link_held_as_text(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    advice: str,
    held: bytes | None,
) -> None:
    """The way out in its place. The control is the clone with links, where the advice is right."""
    files: Files = {
        "AGENTS.md": RULES,
        "CLAUDE.md": "@AGENTS.md\n",
        "docs/ai.md": RULES,
        name: Link("docs/ai.md"),
    }
    links, texts = two_clones(tmp_path, hosted(tmp_path, files))
    held_as_text(texts / "billing", files)
    if held != b"keep":
        saved(texts / "billing" / name, held)

    for ws, says in ((links, advice), (texts, f"{name}: {AS_TEXT}\n")):
        code = main(["scaffold", str(ws / "billing")])
        out = capsys.readouterr().out

        assert code == 0 and f"\n  - {says}" in out, out
        assert ws == links or advice not in out, out


def test_the_claude_md_of_the_folder_with_the_services_is_refused_as_text(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The folder is a repository of its own, beside the team project and the services."""
    files: Files = {"CLAUDE.md": Link("docs/c.md"), "docs/c.md": "# C\n"}
    links, texts = two_clones(tmp_path, hosted(tmp_path, files, "home"))
    held_as_text(texts / "home", files)
    # What the link itself gets, up to its own way out.
    whole = "it is a link (a symlink, a junction or a hard link), "
    for ws, says in ((links, whole), (texts, f"it {AS_TEXT}")):
        top = ws / "home"
        for made in ("specs", "billing"):
            put(repository(top / made), {"README.md": "# R\n"})
            git(top / made, "add", "-A")
            git(top / made, "commit", "-q", "-m", "first")
        specs = top / "specs"
        where = ("--tracked-location", str(specs), "--write")
        assert said(capsys, top, "service-index", *where)[0] == 0
        for flags in (("status",), ("parent-claude",), ("parent-claude", "--write")):
            starts = starts_recorded(monkeypatch)

            code = main(["team-project", *flags, "--project", str(specs)])

            out = capsys.readouterr().out
            assert code != 0 and f"{top / 'CLAUDE.md'}: {says}" in out, out
            asked = [command_of(start)[0] for start in starts]
            assert asked.count("config") == (ws == texts), asked
        assert git(top, "status", "--porcelain", "CLAUDE.md", "docs").strip() == ""


@pytest.mark.parametrize("held", SAVED.values(), ids=SAVED)
def test_the_claude_md_of_that_folder_is_refused_whatever_the_file_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], held: bytes | None
) -> None:
    """The control is the same file once its link is gone from the last commit: it is written, and is
    current then."""
    files: Files = {"CLAUDE.md": Link("docs/ai.md"), "docs/ai.md": "# C\n"}
    top = two_clones(tmp_path, hosted(tmp_path, files, "home"))[1] / "home"
    held_as_text(top, files)
    for made in ("specs", "billing"):
        put(repository(top / made), {"README.md": "# R\n"})
        git(top / made, "add", "-A")
        git(top / made, "commit", "-q", "-m", "first")
    specs = top / "specs"
    where = ("--tracked-location", str(specs), "--write")
    assert said(capsys, top, "service-index", *where)[0] == 0
    saved(top / "CLAUDE.md", held)

    def project(*words: str) -> tuple[int, str]:
        code = main(["team-project", *words, "--project", str(specs)])
        return code, capsys.readouterr().out

    for words in (("status",), ("parent-claude",), ("parent-claude", "--write")):
        code, out = project(*words)

        assert code != 0 and f"{top / 'CLAUDE.md'}: it {AS_TEXT}" in out, out
        assert held_now(top / "CLAUDE.md") == held
    git(top, "rm", "-q", "--cached", "CLAUDE.md")
    git(top, "commit", "-q", "-m", "the link goes")

    assert project("parent-claude", "--write")[0] == 0
    assert b"team-block" in (top / "CLAUDE.md").read_bytes()
    assert "team block: current in" in project("status")[1]


def test_git_is_asked_once_a_run_about_the_links_of_a_repository(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """However many services it holds, and however many files the set-up writes; and the next run asks
    again, since git may answer anew."""
    files: Files = {**MONO, "kept/ai.md": RULES}
    for name in ("web", "api", "ads"):
        files[f"apps/{name}/package.json"] = MANIFEST
        files[f"apps/{name}/AGENTS.md"] = Link("../../kept/ai.md")
    _, texts = two_clones(tmp_path, hosted(tmp_path, files, "mono"))
    held_as_text(texts / "mono", files)
    starts = starts_recorded(monkeypatch)

    for command in (read, read, looked):
        starts.clear()
        code, out = command(capsys, texts / "mono")

        assert code == 0 and out.count("`make check`") >= 3, out
        asked = [command_of(start) for start in starts]
        assert [words[0] for words in asked].count("config") == 1
        assert asked.count(("ls-files", "-s", "-v", "-z")) == 1

    starts.clear()
    assert main(["scaffold", str(texts / "mono"), "--reseed", "--force"]) == 0
    assert [command_of(start)[0] for start in starts] == ["config", "ls-files"]
