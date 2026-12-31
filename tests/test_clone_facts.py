"""The clones block of the map file, through the commands that write and read it: how long the longest
path of a service is, which a joining member is told before the clone, and the folders that a team left
out of the map's reading by name (the team-clones task)."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest

from lemmi_ai_kit import workspace
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.service_index import HELD
from lemmi_ai_kit.spec_tables import CouldNotMeasure

LONG = f"src/{'d' * 60}/{'e' * 50}.py"  # 118 characters
CONTRACT = "openapi: 3.0.0\ninfo:\n  title: kept\n  version: v1\n"
BECAUSE = ("--because", "a test run made it with other rights", "--accepted-by", "Ada")


def git(folder: Path, *args: str) -> None:
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.test")
    subprocess.run(
        ["git", *identity, *args], cwd=folder, check=True, capture_output=True
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def committed(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        write(folder / name, text)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "a change")


def service(project: Path, name: str, longest: str) -> Path:
    """The service `name` in `project`, cloned from a repository whose longest path is `longest`."""
    source = project.parent / f"source of {name}"
    source.mkdir()
    git(source, "init", "-q", "-b", "main")
    committed(
        source, {"go.mod": f"module {name}\n", longest: "", "AGENTS.md": f"# {name}\n"}
    )
    git(project, "clone", "-q", "--no-local", str(source), name)
    # The address of a host, which the map takes; what was fetched stays.
    address = f"https://git.example.test/team/{name}.git"
    git(project / name, "remote", "set-url", "origin", address)
    return project / name


@pytest.fixture
def team(tmp_path: Path) -> Path:
    """A parent-layout team project with one service, `orders`, whose longest path is `LONG`."""
    project = tmp_path / "team"
    project.mkdir()
    git(project, "init", "-q", "-b", "main")
    write(project / ".gitignore", "/*/\n!/.ai/\n!/.specs/\n")
    service(project, "orders", LONG)
    return project


def fetched(orders: Path) -> None:
    """The shared branch as this computer knows it, brought to the commit of the working tree."""
    git(orders, "update-ref", "refs/remotes/origin/main", "HEAD")


Answer = tuple[int, list[str]]
Index = Callable[..., Answer]


@pytest.fixture
def index(team: Path, capsys: pytest.CaptureFixture[str]) -> Index:
    def run(*flags: str) -> Answer:
        code = main(
            [
                "service-index",
                "--workspace",
                str(team),
                "--tracked-location",
                str(team),
                *flags,
            ]
        )
        return code, capsys.readouterr().out.splitlines()

    return run


def room(project: Path, capsys: pytest.CaptureFixture[str]) -> list[str]:
    main(["team-project", "status", "--project", str(project)])
    lines = capsys.readouterr().out.splitlines()
    assert "orders: missing" in lines, lines
    rooms = [line for line in lines if line.startswith("room: ")]
    if rooms:
        assert lines.index(rooms[-1]) + 1 == lines.index(
            f"clone plan, to run in {project}:"
        )
    return rooms


def joined(team: Path, folder: Path) -> Path:
    """What a member has after the first clone: the team project, with no service."""
    shutil.copytree(team / ".ai", folder / ".ai")
    git(folder, "init", "-q", "-b", "main")
    return folder


def map_file(project: Path) -> Path:
    return project / ".ai" / "team-map.md"


@contextmanager
def closed(folder: Path) -> Generator[None]:
    """`folder`, which nobody can list while this lasts."""
    if os.name == "nt":
        everyone = "*S-1-1-0"
        deny = ["icacls", str(folder), "/deny", f"{everyone}:(RD)"]
        subprocess.run(deny, check=True, capture_output=True)
    else:
        folder.chmod(0)
    try:
        try:
            os.listdir(folder)
        except PermissionError:
            pass
        else:
            pytest.skip("this account lists every folder: counted, never a pass")
        yield
    finally:
        if os.name == "nt":
            undo = ["icacls", str(folder), "/remove:d", "*S-1-1-0"]
            subprocess.run(undo, check=True, capture_output=True)
        else:
            folder.chmod(0o700)


def test_a_write_records_the_longest_path_and_a_join_says_what_it_leaves(
    team: Path, tmp_path: Path, index: Index, capsys: pytest.CaptureFixture[str]
) -> None:
    longer = f"a/{LONG}"
    service(team, "billing", longer)
    assert index("--write")[0] == 0
    said = map_file(team).read_text(encoding="utf-8")
    assert f"service billing\nlongest-path {len(longer)}\n" in said
    assert f"service orders\nlongest-path {len(LONG)}\n" in said
    member = joined(team, tmp_path / "member")
    # A path ends at 259 characters: the folder, `\\billing\\` and the longest path of the two.
    left = 259 - len("/billing/") - len(longer)
    said = room(member, capsys)
    if os.name != "nt":
        assert said == []  # no other system has the limit
        return
    used = len(str(member))
    assert said == [
        f"room: the path of this folder may have {left} characters on Windows, for the "
        f"longest file of billing, and has {used}"
    ]
    deep = tmp_path / ("m" * (left + 5 - len(str(tmp_path)) - 1))
    deep_said = room(joined(team, deep), capsys)
    assert len(deep_said) == 1 and deep_said[0].startswith(
        said[0].split(", and has")[0]
    )
    assert ": 5 too many. " in deep_said[0] and "before you clone" in deep_said[0]


def test_a_second_write_changes_nothing_and_an_unknown_branch_keeps_the_length(
    team: Path, index: Index
) -> None:
    assert index("--write")[0] == 0
    before = map_file(team).read_bytes()
    assert ".ai/team-map.md: no change" in index()[1]
    git(team / "orders", "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
    assert index("--write")[0] == 0
    assert map_file(team).read_bytes() == before


def test_the_length_grows_with_a_longer_path_and_shrinks_only_when_accepted(
    team: Path, index: Index
) -> None:
    """A member who fetched last week must not write the team's number down."""
    orders = team / "orders"

    def recorded() -> int:
        (line,) = [
            x
            for x in map_file(team).read_text(encoding="utf-8").splitlines()
            if x.startswith("longest-path ")
        ]
        return int(line.split()[1])

    assert index("--write")[0] == 0
    git(orders, "rm", "-q", LONG)
    git(orders, "commit", "-q", "-m", "a change")
    fetched(orders)
    assert index("--write")[0] == 0
    assert recorded() == len(LONG)
    # The flag changed the number, so the run says so, and not that it changed nothing.
    smaller = f"orders: longest path {len(LONG)} to 9"
    for flags in ((), ("--write",)):
        code, lines = index("--accept", "orders", *flags)
        assert code == 0 and smaller in lines, lines
        assert "nothing is held for orders" not in "\n".join(lines)
    assert recorded() == 9
    # Nothing gets smaller now, so the flag does change nothing.
    lines = index("--accept", "orders")[1]
    assert "nothing is held for orders" in "\n".join(lines)
    assert not any("longest path" in line for line in lines)
    longer = f"a/{LONG}"
    committed(orders, {longer: ""})
    fetched(orders)
    assert index("--write")[0] == 0
    assert recorded() == len(longer)
    # A held service keeps its length, as it keeps its row.
    committed(orders, {f"b/{longer}": "", "openapi.yaml": CONTRACT})
    fetched(orders)
    code, lines = index("--write")
    assert code == 0 and HELD in "\n".join(lines), lines
    assert recorded() == len(longer)
    # A yes for something else, a changed source, makes it smaller too, and never in silence.
    git(orders, "rm", "-q", longer, f"b/{longer}")
    git(orders, "commit", "-q", "-m", "a change")
    fetched(orders)
    lines = index("--write", "--accept", "orders")[1]
    left = len("openapi.yaml")
    assert f"orders: longest path {len(longer)} to {left}" in lines, lines
    assert recorded() == left


def test_a_service_folder_of_a_monorepo_has_no_length_since_nobody_clones_it_alone(
    team: Path, index: Index
) -> None:
    shutil.rmtree(team / "orders", ignore_errors=True)
    write(team / ".gitignore", "")
    committed(
        team,
        {".ai/service-folders.txt": "apps/api\n", "apps/api/go.mod": "module api\n"},
    )
    git(team, "remote", "add", "origin", "https://git.example.test/team/all.git")
    fetched(team)
    git(team, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    code, lines = index("--write")
    assert code == 0, lines
    text = map_file(team).read_text(encoding="utf-8")
    assert "| apps/api |" in text and "longest-path" not in text, text


@pytest.mark.parametrize("cut", ["no block", "a line it cannot read"])
def test_a_map_without_a_length_says_that_the_room_is_not_known(
    team: Path,
    tmp_path: Path,
    index: Index,
    capsys: pytest.CaptureFixture[str],
    cut: str,
) -> None:
    assert index("--write")[0] == 0
    path = map_file(team)
    text = path.read_text(encoding="utf-8")
    if cut == "no block":
        text = text[: text.index("<!-- lemmi-ai-kit:begin workspace-clones")]
    else:
        text = text.replace("longest-path ", "longest ")
    write(path, text)
    said = room(joined(team, tmp_path / "member"), capsys)
    if os.name == "nt":
        assert len(said) == 1 and said[0].startswith("room: not known for orders: ")
    code, lines = index("--write")
    if cut == "no block":
        assert code == 0
        return
    # A run that cannot read the block writes nothing, so no record of the team's is lost.
    at = text.splitlines().index(f"longest {len(LONG)}") + 1
    assert code == 2 and any(f".ai/team-map.md:{at}: " in line for line in lines), lines
    assert path.read_text(encoding="utf-8") == text


def test_a_folder_that_cannot_be_listed_is_left_out_by_name_with_its_reason(
    team: Path, index: Index, capsys: pytest.CaptureFixture[str]
) -> None:
    old = team / "orders" / "old output"
    write(old / "openapi.yaml", CONTRACT)
    with closed(old):
        code, lines = index("--write")
        assert code == 2
        offer = (
            '--leave-out "orders/old output" --because "<why>" --accepted-by "<name>"'
        )
        assert any(line.endswith(offer) for line in lines), lines
        code, lines = index("--write", "--leave-out", "orders/old output", *BECAUSE)
        assert code == 0, lines
        accepted = (
            "orders/old output: could not be listed here; Ada accepted it on "
            f"{date.today().isoformat()}: {BECAUSE[1]}"
        )
        assert accepted in lines, lines
        # Every later run says it again, and neither it nor the lookup counts the folder.
        code, lines = index()
        assert code == 0 and accepted in lines, lines
        assert ".ai/team-map.md: no change" in lines
        assert main(["team-map", "--workspace", str(team)]) == 0
        lookup = capsys.readouterr().out
        assert "orders: unchanged" in lookup, lookup
    # Where the folder can be listed, it is read, and its contract shows as any new file's does.
    assert any("openapi.yaml (appeared)" in line for line in index()[1])
    code, lines = index("--accept", "orders")
    assert "kept@v1" in "\n".join(lines), lines
    assert any(x.startswith("orders/old output: read here as any other") for x in lines)
    # Each state is that of this computer: the folder is not in every clone, nor is the service.
    shutil.rmtree(old)
    lines = index()[1]
    assert any(x.startswith("orders/old output: not in this clone; ") for x in lines)
    service(team, "billing", "a.txt")
    (team / "orders").rename(team.parent / "gone")
    lines = index()[1]
    said = "orders/old output: the service is not cloned here; "
    assert any(x.startswith(said) for x in lines), lines


def test_a_folder_around_one_that_cannot_be_listed_is_not_left_out(
    team: Path, index: Index
) -> None:
    """A name that covered more than the closed folder would hide a contract that closes later."""
    apps = team / "orders" / "apps"
    write(
        apps / "pay/openapi.yaml",
        "openapi: 3.0.0\ninfo:\n  title: pay\n  version: v1\n",
    )
    (apps / "tmp").mkdir()
    (apps / "bill").mkdir()
    assert index("--write")[0] == 0
    before = map_file(team).read_bytes()
    with closed(apps / "tmp"):
        code, lines = index("--write", "--leave-out", "orders/apps", *BECAUSE)
        assert code == 2 and map_file(team).read_bytes() == before, lines
        assert index("--write", "--leave-out", "orders/apps/tmp", *BECAUSE)[0] == 0
    below = "orders/apps/tmp: could not be listed here; "
    with closed(apps):
        code, lines = index()
        assert code == 2 and any(x.startswith(below) for x in lines), lines
        assert index("--write", "--leave-out", "orders/apps", *BECAUSE)[0] == 0
    # Nor does the name of a folder that opens again cover one below it that does not.
    with closed(apps / "bill"):
        code, lines = index()
        assert code == 2 and any("orders/apps/bill: " in line for line in lines), lines
        assert any(x.startswith("orders/apps: read here as any other") for x in lines)
    # A folder below one that is closed here is not read, whatever stands in the map.
    with closed(apps):
        lines = index()[1]
        assert any(x.startswith(below) for x in lines)


def below_mode_644(odd: Path) -> Path:
    """A folder in `odd`, which can be listed then and not entered, as `chmod -R 644` leaves it."""
    (odd / "below").mkdir()
    odd.chmod(0o644)
    return odd / "below"


def link_to_itself(odd: Path) -> Path:
    link = odd / "openapi.yaml"
    try:
        link.symlink_to(link.name)
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    return link


@pytest.mark.parametrize("plant", [below_mode_644, link_to_itself])
def test_a_path_that_the_system_does_not_describe_is_named_and_stops_nothing(
    team: Path, index: Index, plant: Callable[[Path], Path]
) -> None:
    """The system refuses to say of such a path whether it is a folder. The run names it, gets to
    the next one, a folder that can be left out by name, and writes the map."""
    odd = service(team, "billing", "a.txt") / "odd"
    odd.mkdir()
    old = team / "orders" / "old output"
    old.mkdir()
    try:
        path = plant(odd)
        try:
            workspace.is_folder(path)
        except CouldNotMeasure:
            pass
        else:
            pytest.skip("this account enters every folder: counted, never a pass")
        with closed(old):
            code, lines = index("--write")
    finally:
        odd.chmod(0o755)
    named = f"billing/odd/{path.name}: could not measure: "
    assert code == 2 and any(line.startswith(named) for line in lines), lines
    offers = [line for line in lines if "--leave-out " in line]
    assert len(offers) == 1 and '"orders/old output"' in offers[0], lines
    assert "service billing" in map_file(team).read_text(encoding="utf-8")


def test_a_folder_that_can_be_listed_is_not_left_out(team: Path, index: Index) -> None:
    assert index("--write")[0] == 0
    before = map_file(team).read_bytes()
    for name in ("orders/src", "orders", "billing/src", "orders/../src"):
        code, lines = index("--write", "--leave-out", name, *BECAUSE)
        assert code == 2, (name, lines)
        assert any(f'--leave-out "{name}": ' in line for line in lines), (name, lines)
    assert map_file(team).read_bytes() == before


@pytest.mark.parametrize(
    "flags",
    [
        ("--leave-out", "orders/src"),
        ("--leave-out", "orders/src", "--because", "old"),
        ("--because", "old", "--accepted-by", "Ada"),
        ("--leave-out", "orders/src", "--because", "a | b", "--accepted-by", "Ada"),
        ("--leave-out", "orders/src", "--because", "old -->", "--accepted-by", "Ada"),
        ("--leave-out", "orders/src", "--because", "old", "--accepted-by", "Ada: me"),
        ("--in-agents-md", "--leave-out", "orders/src", *BECAUSE),
    ],
)
def test_a_folder_is_left_out_only_with_a_reason_and_a_person(
    team: Path, index: Index, flags: tuple[str, ...]
) -> None:
    code, lines = index("--write", *flags)
    assert code == 2 and lines[0].startswith("error: "), lines
    assert not map_file(team).exists()


def test_the_way_back_takes_the_block_with_the_map_file(
    team: Path, index: Index
) -> None:
    assert index("--write")[0] == 0
    code, lines = index("--write", "--in-agents-md")
    assert code == 0, lines
    assert not map_file(team).exists()
