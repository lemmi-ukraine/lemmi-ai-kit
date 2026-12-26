"""What `board --page` reads: which files count, which commit the page may name, and which files it
cannot read (team-progress-and-docs, design 3). The numbers and the layout of the page are the cases
of `test_progress_page.py`, whose helpers build and read every case here.
"""

from __future__ import annotations

import errno
import os
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from test_progress_page import (
    GOOD,
    IGNORE,
    LIMITED,
    LIMITS,
    NOT_FOR_ROOT,
    PAGE,
    POSIX_ONLY,
    PULL,
    Total,
    assert_named,
    assert_not_built,
    board,
    commit,
    compare,
    counts,
    file,
    in_a_process,
    own_git_config,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    plan,
    problems,
    published,
    rows,
    spec_cells,
    staged_entry,
    states,
    task,
    team,
    total,
    verdicts,
    with_pulls,
)
from test_team_project import Run, git, map_text, snapshot, url
from test_team_project import write as write_text
from test_team_project_where import MAP, made

UNCOMMITTED = "plus uncommitted changes"
PLAN = ".specs/online-payment/tasks.md"
RULES = "AGENTS.md"
API_MAP = map_text([("api", url("api"))])


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The folder of every case: links resolved, with a space and letters outside ASCII."""
    folder = tmp_path.resolve() / "\u00c9quipe \u043e\u043f\u043b\u0430\u0442\u0430"
    folder.mkdir()
    return folder


# --- files that are in no commit ------------------------------------------------------------


def never_added(project: Path, folder: str) -> None:
    git(project, "commit", "-q", "-m", "the folder left the project")


def ignored(project: Path, folder: str) -> None:
    write_text(project / ".gitignore", f"{IGNORE}/{folder}/\n")
    git(project, "add", ".gitignore")
    never_added(project, folder)


def a_submodule(project: Path, folder: str) -> None:
    held = git(project / folder, "rev-parse", "HEAD").strip()
    staged_entry(project, "160000", held, folder)
    never_added(project, folder)


@pytest.mark.parametrize("held_as", [never_added, ignored, a_submodule])
@pytest.mark.parametrize("folder", [".specs", ".specs/online-payment", "tasks"])
def test_a_folder_that_is_a_repository_of_its_own_is_in_no_commit_of_the_project(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    folder: str,
    held_as: Callable[[Path, str], None],
) -> None:
    """git says the name of such a folder at most, and never of a file in it."""
    project = team(root, {**GOOD, PLAN: plan(4, 9)})
    assert UNCOMMITTED not in board(capsys, project).out  # the control
    git(project, "rm", "-r", "-q", "--cached", folder)
    git(project / folder, "init", "-q", "-b", "main")
    commit(project / folder)
    held_as(project, folder)
    run = board(capsys, project)
    assert (run.code, spec_cells(run.out)["online-payment"]) == (0, "4 of 9"), run.err
    assert UNCOMMITTED in run.out


def held_under(project: Path, path: str, name: str) -> None:
    """The commit has the file `path` under `name`; the disk keeps `path`."""
    held = git(project, "rev-parse", f"HEAD:{path}").strip()
    git(project, "rm", "-q", "--cached", path)
    staged_entry(project, "100644", held, name)
    git(project, "commit", "-q", "-m", "another name")


def tasks_in_capitals(project: Path) -> None:
    for path in GOOD:
        held_under(project, path, path.replace("tasks/", "Tasks/"))


def a_spec_in_capitals(project: Path) -> None:
    held_under(project, PLAN, PLAN.replace("online", "Online"))


def a_file_this_disk_does_not_hold(project: Path) -> None:
    held = git(project, "rev-parse", f"HEAD:{file('gift-cards')}").strip()
    staged_entry(project, "100644", held, "tasks/feature-gift-cards.md")
    git(project, "commit", "-q", "-m", "a name in small letters")


def nothing_in_tasks_committed(project: Path) -> None:
    git(project, "rm", "-r", "-q", "--cached", "tasks")
    git(project, "commit", "-q", "-m", "no task yet")


def a_new_file_with_no_name_but_its_ending(project: Path) -> None:
    write_text(project / "tasks" / ".md", "# Notes\n")


def an_edited_file_without_a_header(project: Path) -> None:
    write_text(project / "tasks" / "NOTES.MD", task())


def a_team_map_never_added(project: Path) -> None:
    git(project, "rm", "-q", "--cached", MAP)
    git(project, "commit", "-q", "-m", "no team map")


def a_new_link_for_a_spec(project: Path) -> None:
    link = project / ".specs" / "gift-cards"
    link.symlink_to("online-payment", target_is_directory=True)


def a_link_for_a_spec_that_leads_elsewhere(project: Path) -> None:
    a_new_link_for_a_spec(project)
    commit(project)
    link = project / ".specs" / "gift-cards"
    link.unlink()
    link.symlink_to("card-limits", target_is_directory=True)


def a_renamed_spec_that_is_staged(project: Path) -> None:
    git(project, "mv", ".specs/online-payment", ".specs/online-refund")


@pytest.mark.parametrize(
    "change",
    [
        tasks_in_capitals,
        a_spec_in_capitals,
        a_file_this_disk_does_not_hold,
        nothing_in_tasks_committed,
        a_new_file_with_no_name_but_its_ending,
        an_edited_file_without_a_header,
        a_team_map_never_added,
        a_new_link_for_a_spec,
        a_link_for_a_spec_that_leads_elsewhere,
        a_renamed_spec_that_is_staged,
    ],
)
def test_a_page_of_files_the_commit_does_not_have_says_so(
    root: Path, capsys: pytest.CaptureFixture[str], change: Callable[[Path], None]
) -> None:
    """Also where git sees no change, because this disk calls two names equal."""
    files = {**GOOD, PLAN: plan(4, 9), "tasks/NOTES.MD": "# Notes\n"}
    project = team(root, files)
    assert UNCOMMITTED not in board(capsys, project).out  # the control
    change(project)
    assert UNCOMMITTED in board(capsys, project).out


@pytest.mark.parametrize("held_in", [MAP, RULES])
def test_an_edit_of_the_team_map_is_seen_wherever_the_team_keeps_it(
    root: Path, capsys: pytest.CaptureFixture[str], held_in: str
) -> None:
    """As a file, and as a link to a file of the project."""
    project = team(root, GOOD)
    (project / MAP).unlink()
    write_text(project / held_in, API_MAP)
    commit(project)
    edited = map_text([(name, url(name)) for name in ("api", "search")])
    assert UNCOMMITTED not in board(capsys, project).out
    write_text(project / held_in, edited)
    assert UNCOMMITTED in board(capsys, project).out

    def lead_to(name: str) -> None:
        (project / held_in).unlink()
        target = project / ".specs" / name
        (project / held_in).symlink_to(
            os.path.relpath(target, (project / held_in).parent)
        )

    for name in ("map.md", "other.md"):
        write_text(project / ".specs" / name, API_MAP)
    lead_to("map.md")
    commit(project)
    assert UNCOMMITTED not in board(capsys, project).out
    lead_to("other.md")
    assert UNCOMMITTED in board(capsys, project).out
    lead_to("map.md")
    assert UNCOMMITTED not in board(capsys, project).out
    write_text(project / ".specs" / "map.md", edited)
    assert UNCOMMITTED in board(capsys, project).out


def test_each_link_on_the_way_to_the_team_map_is_looked_at(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    for name in ("one.md", "two.md"):
        write_text(project / ".specs" / name, API_MAP)
    between = project / ".specs" / "map.md"
    between.symlink_to("one.md")
    (project / MAP).unlink()
    (project / MAP).symlink_to("../.specs/./map.md")
    commit(project)
    assert UNCOMMITTED not in board(capsys, project).out
    between.unlink()
    between.symlink_to("two.md")
    assert UNCOMMITTED in board(capsys, project).out


def test_a_team_map_that_only_the_commit_has_is_a_change(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The page is then built from the one in the rules file, which nobody changed."""
    project = team(root, {**GOOD, RULES: API_MAP})
    assert UNCOMMITTED not in board(capsys, project).out
    (project / MAP).unlink()
    run = board(capsys, project)
    assert run.code == 0 and UNCOMMITTED in run.out, run.err


def as_git_links(leads_to: str) -> str:
    """Where a link leads, as git writes it on this system. Windows does not follow a link to a folder
    that is written with `/`."""
    return leads_to.replace("/", os.sep)


@pytest.mark.parametrize(
    "leads_to", [".specs/kit", "nowhere", "../.specs/other", "/.specs/other"]
)
def test_a_linked_kit_folder_without_a_team_map_changes_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], leads_to: str
) -> None:
    """The map is in the rules file, so no link is on the way to it. A way that leaves the project
    does not come back to a file of the same name."""
    files = {".specs/kit/notes.md": "# Notes\n", ".specs/other/team-map.md": API_MAP}
    project = team(root, {**GOOD, RULES: API_MAP, **files})
    (project / MAP).unlink()
    (project / ".ai").rmdir()
    (project / ".ai").symlink_to(as_git_links(leads_to), target_is_directory=True)
    commit(project)
    run = board(capsys, project)
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err
    assert UNCOMMITTED not in run.out
    assert board(capsys, project, "--ref", "HEAD") == run


def test_a_kit_folder_that_is_a_link_to_itself_stops_no_page_of_a_commit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, {**GOOD, RULES: API_MAP})
    (project / MAP).unlink()
    (project / ".ai").rmdir()
    (project / ".ai").symlink_to(".ai", target_is_directory=True)
    commit(project)
    run = board(capsys, project, "--ref", "HEAD")
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err


def test_a_name_that_git_and_the_disk_write_in_two_ways_is_the_same_file(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A letter and its accent, which macOS keeps as two characters and git there as one."""
    project = team(root, {**GOOD, "tasks/re\u0301sume\u0301.md": "# Notes\n"})
    run = board(capsys, project)
    assert (run.code, counts(run)) == (0, (3, 1, 0)), run.err
    assert UNCOMMITTED not in run.out


# --- what nobody may read ---------------------------------------------------------------------


@pytest.fixture
def no_right(request: pytest.FixtureRequest) -> Callable[[Path, int], None]:
    """Takes rights away until the case is over, so its folder can be removed."""

    def take(path: Path, mode: int) -> None:
        had = path.stat().st_mode
        path.chmod(mode)
        request.addfinalizer(lambda: path.chmod(had))

    return take


@NOT_FOR_ROOT
@pytest.mark.parametrize(
    ("refused", "mode"),
    [
        (".specs", 0o000),
        (".specs", 0o444),
        (".specs/online-payment", 0o000),
        (".specs/online-payment", 0o444),
        (PLAN, 0o000),
    ],
)
def test_a_spec_nobody_may_read_is_said_in_its_row(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    no_right: Callable[[Path, int], None],
    refused: str,
    mode: int,
) -> None:
    project = team(root, {**GOOD, PLAN: plan(4, 9)})
    no_right(project / refused, mode)
    run = board(capsys, project)
    assert run.code == 1, run.err
    assert spec_cells(run.out)["online-payment"] == "spec not readable"
    assert total(run.out) == Total(3, False)
    said = [line for line in problems(run) if ".specs/online-payment" in line]
    assert len(said) == 1 and "PermissionError" in said[0]
    assert re.search("make (it|the file) readable", said[0]), said[0]


@NOT_FOR_ROOT
@pytest.mark.parametrize("mode", [0o000, 0o444, 0o333])
def test_a_tasks_folder_nobody_may_read_is_no_page_without_tasks(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    no_right: Callable[[Path, int], None],
    mode: int,
) -> None:
    project = team(root, GOOD)
    no_right(project / "tasks", mode)
    assert_not_built(board(capsys, project), "tasks/", "PermissionError")


# A process that waits for a writer that never comes is ended by the system.
IMPATIENT = """\
import signal, sys
from lemmi_ai_kit.cli import main
signal.alarm(20)
sys.exit(main(sys.argv[1:]))
"""


@POSIX_ONLY
def test_a_named_pipe_is_refused_and_never_waited_for(root: Path) -> None:
    project = team(root, GOOD)
    os.mkfifo(project / LIMITS)
    done = in_a_process(project, driver=IMPATIENT)
    run = Run(done.returncode, done.stdout.decode(), done.stderr.decode())
    assert_named(run, "FEATURE-card-limits.md", "line 1")
    assert total(run.out).tasks == 3
    (project / LIMITS).unlink()
    os.mkfifo(project / PAGE)
    done = in_a_process(project, "--write", driver=IMPATIENT)
    run = Run(done.returncode, done.stdout.decode(), done.stderr.decode())
    assert_not_built(run, PAGE)
    assert (project / PAGE).is_fifo()


@pytest.mark.parametrize("options", [(), ("--ref", "HEAD")])
def test_a_project_path_that_leads_in_a_circle_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], options: tuple[str, ...]
) -> None:
    (root / "loop").symlink_to("loop")
    assert_not_built(board(capsys, root / "loop", *options), "could not be read")


# --- a commit, and not the files on disk ----------------------------------------------------


def no_map(project: Path) -> None:
    (project / MAP).unlink()


def a_map_in_a_merge_conflict(project: Path) -> None:
    text = (project / MAP).read_text(encoding="utf-8")
    ours, theirs = "<<<<<<< HEAD\n| api |", ">>>>>>> other\n| web |"
    text = text.replace("| api |", ours, 1).replace("| web |", theirs, 1)
    write_text(project / MAP, text)


def no_tasks(project: Path) -> None:
    (project / "tasks").rename(project / "kept")


def a_refused_docs_home(project: Path) -> None:
    write_text(project / ".ai" / "team-kit.toml", 'docs-home = "../elsewhere"\n')


@pytest.mark.parametrize(
    ("damage", "built"),
    [
        (no_map, False),
        (a_map_in_a_merge_conflict, False),
        (no_tasks, False),
        (a_refused_docs_home, True),
    ],
)
def test_the_page_of_a_commit_needs_no_file_on_disk(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    built: bool,
) -> None:
    """And the page of the files on disk needs no more than what it reads."""
    project = team(root, GOOD)
    whole = board(capsys, project, "--ref", "HEAD")
    assert (whole.code, counts(whole)) == (0, (3, 0, 0)), whole.err
    damage(project)
    assert (board(capsys, project).code == 0) is built
    assert board(capsys, project, "--ref", "HEAD") == whole


def test_a_worktree_from_before_the_team_map_builds_the_page_of_a_later_commit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    git(project, "rm", "-q", MAP)
    git(project, "commit", "-q", "-m", "no map")
    old = root / "old"
    git(project, "worktree", "add", "-q", "--detach", str(old), "HEAD")
    git(project, "revert", "--no-edit", "HEAD")
    assert_not_built(board(capsys, old), "team map", f"--project {project}")
    run = board(capsys, old, "--ref", "main")
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err


def test_a_service_is_no_team_project_in_a_commit_either(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = made(root, "specs")
    before = snapshot(root)
    for folder in (built.services, built.services / "api", built.project / ".ai"):
        run = board(capsys, folder, "--ref", "HEAD", "--write")
        assert_not_built(run, "team map", f"--project {built.project}")
    assert snapshot(root) == before


@pytest.mark.parametrize(
    ("link", "leads_to", "more"),
    [
        (MAP, "../.specs/kit/team-map.md", {}),
        (".ai", ".specs/kit", {}),
        (".ai", ".specs/kit", {RULES: map_text([("api", url("api")), ("web", "-")])}),
        (".ai", ".specs/way", {}),  # a link to the folder
        (
            ".ai",
            "./.specs/way/",
            {RULES: map_text([("api", url("api")), ("web", "-")])},
        ),
        (RULES, ".specs/kit/team-map.md", {}),
    ],
)
def test_a_commit_whose_team_map_is_a_link_says_that_it_is_one(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    link: str,
    leads_to: str,
    more: dict[str, str],
) -> None:
    """The disk follows it; a commit holds where it leads, and not what is there."""
    project = team(root, {**GOOD, ".specs/kit/team-map.md": API_MAP, **more})
    (project / ".specs" / "way").symlink_to("kit", target_is_directory=True)
    (project / MAP).unlink()
    if link == ".ai":
        (project / ".ai").rmdir()
    way = as_git_links(leads_to)
    (project / link).symlink_to(way, target_is_directory=link == ".ai")
    commit(project)
    run = board(capsys, project)
    assert run.code == 0 and UNCOMMITTED not in run.out, run.err
    assert_not_built(board(capsys, project, "--ref", "HEAD"), f"`{link}` is a link")


@pytest.mark.parametrize("linked", [False, True])
def test_a_commit_whose_team_map_may_be_in_a_submodule_does_not_take_the_old_one(
    root: Path, capsys: pytest.CaptureFixture[str], linked: bool
) -> None:
    project = team(root, {**GOOD, RULES: API_MAP})
    (project / MAP).unlink()
    (project / ".ai").rmdir()
    held = git(project, "rev-parse", "HEAD").strip()
    if linked:
        (project / ".ai").symlink_to("kit/ai", target_is_directory=True)
    commit(project)
    assert board(capsys, project, "--ref", "HEAD").code == 0  # the control
    folder = "kit" if linked else ".ai"
    staged_entry(project, "160000", held, folder)
    git(project, "commit", "-q", "-m", "a submodule")
    run = board(capsys, project, "--ref", "HEAD")
    assert_not_built(run, f"`{folder}` is a submodule", "make `.ai` a folder", MAP)


def test_a_link_with_a_path_from_the_root_leads_to_nothing_a_commit_holds(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What it leads to is a file of this machine, wherever it lies."""
    project = team(root, {**GOOD, ".specs/kit/team-map.md": API_MAP})
    (project / MAP).unlink()
    (project / ".ai").rmdir()
    (project / ".ai").symlink_to(project / ".specs" / "kit", target_is_directory=True)
    commit(project)
    run = board(capsys, project)
    assert run.code == 0 and UNCOMMITTED in run.out, run.err
    assert_not_built(board(capsys, project, "--ref", "HEAD"), "`.ai` is a link")


def test_a_worktree_of_the_team_project_is_no_wrong_folder_for_a_commit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Also one from before the team map: what is wrong is said of it, and not that the page should
    be built, and written, in the main checkout."""
    first = team(root, {**GOOD, "README.md": "# A team\n"})
    git(first, "rm", "-q", MAP)
    git(first, "commit", "-q", "-m", "no map")
    project = published(first, root / "member")
    old = root / "old"
    git(project, "worktree", "add", "-q", "--detach", str(old), "HEAD")
    git(project, "revert", "--no-edit", "HEAD")
    assert_not_built(board(capsys, old, "--write"), f"--project {project}")
    for run in (
        board(capsys, old, "--ref", "nowhere", "--write"),
        compare(capsys, old, root / "none.json"),
    ):
        assert_not_built(run, "nowhere" if "nowhere" in run.err else "none.json")
        assert "--project" not in run.err


# --- the copy of a commit ---------------------------------------------------------------------


def test_only_two_names_of_files_that_are_read_can_stop_a_commit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, {**GOOD, "tasks/board.png": "one\n"})
    held = git(project, "rev-parse", "HEAD:tasks/board.png").strip()
    staged_entry(project, "100644", held, "tasks/BOARD.PNG")
    git(project, "commit", "-q", "-m", "two pictures")
    run = board(capsys, project, "--ref", "HEAD")
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err


@POSIX_ONLY
def test_a_commit_is_copied_no_further_than_it_is_read(root: Path) -> None:
    """The limit holds for every file that the process writes, so a big one that it copies stops
    it; the last run is the control."""
    big = "x" * 100_000
    project = team(root, {**GOOD, RULES: big, "tasks/board.png": big})
    driver = LIMITED.format(limit=50_000)
    done = in_a_process(project, "--ref", "HEAD", driver=driver)
    assert done.returncode == 0, done.stderr
    write_text(project / "tasks" / "NOTES.MD", f"# Notes\n\n{big}")
    commit(project)
    done = in_a_process(project, "--ref", "HEAD", driver=driver)
    run = Run(done.returncode, done.stdout.decode(), done.stderr.decode())
    assert_not_built(run, "NOTES.MD", os.strerror(errno.EFBIG))
    assert "--ref out" not in run.err


def partial(project: Path, kept: str) -> Path:
    """A clone of `project` that leaves out what the filter `kept` leaves out. Its host lies in a
    path of ASCII letters: git on macOS was seen to leave the filter out for another one."""
    host = project.parent.parent / "host.git"
    git(project, "clone", "-q", "--bare", "--no-local", str(project), str(host))
    git(host, "config", "uploadpack.allowFilter", "true")
    folder = project.parent / "partial"
    asked = ("--no-checkout", f"--filter={kept}", host.as_uri(), str(folder))
    git(project, "clone", "-q", *asked)
    return folder


@pytest.mark.parametrize("kept", ["blob:none", "tree:0"])
@pytest.mark.parametrize("compared", [False, True])
def test_a_partial_clone_is_refused_once_and_its_way_out_works(
    root: Path, capsys: pytest.CaptureFixture[str], kept: str, compared: bool
) -> None:
    project = partial(team(root, GOOD), kept)

    def built() -> Run:
        if compared:
            return compare(capsys, project, states(root))
        return board(capsys, project, "--ref", "default")

    run = built()
    way_out = "git fetch --refetch --no-filter origin"
    assert_not_built(run, f"run {way_out} in the folder {project}")
    assert run.err.count("could not measure") == 1, run.err
    git(project, *way_out.split()[1:])
    run = built()
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err


def test_the_comparison_asks_for_no_spec(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A clone that lacks one spec, a big one, has all that a comparison needs; the page is the
    control."""
    files = {
        file("online-payment"): with_pulls("done", f"{PULL}1"),
        PLAN: plan(4, 9) + "x" * 100_000,
    }
    project = partial(team(root, files), "blob:limit=50k")
    run = compare(capsys, project, states(root, (f"{PULL}1", "MERGED")))
    assert (run.code, len(verdicts(run).agrees)) == (0, 1), run.err
    assert_not_built(board(capsys, project, "--ref", "default"), "partial clone")


# --- the slug of a file that does not read --------------------------------------------------


def a_link(path: Path) -> None:
    path.symlink_to("FEATURE-gift-cards.md")


def no_read_right(path: Path) -> None:
    write_text(path, task())
    path.chmod(0)


@pytest.mark.parametrize(
    "refused", [a_link, pytest.param(no_read_right, marks=NOT_FOR_ROOT)]
)
@pytest.mark.parametrize(
    ("name", "holds"),
    [
        ("notes-online-payment.md", False),
        ("Bug-online-payment.md", False),
        ("BUG-online-payment.MD", False),
        ("BUG-online-payment.md", True),
    ],
)
def test_only_the_name_of_a_task_file_can_hold_a_slug(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    refused: Callable[[Path], None],
    name: str,
    holds: bool,
) -> None:
    waiting = {LIMITS: task("blocked", depends_on="online-payment")}
    project = team(root, {**GOOD, **waiting})
    refused(project / "tasks" / name)
    run = board(capsys, project)
    assert run.code == 1 and f"`tasks/{name}`, line 1" in run.err, run.err
    assert (LIMITS in run.err) is holds, run.err
    listed = {row.slug for row in rows(run.out)}
    assert listed == {"online-payment", "refund-table", "gift-cards"} | (
        set() if holds else {"card-limits"}
    )
