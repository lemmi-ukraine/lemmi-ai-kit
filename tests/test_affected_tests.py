"""Tests of `tests/affected_tests.py`, and of the small count and the git settings in `tests/conftest.py`.

The count and the settings run in a child pytest over a planted suite that gets a copy of the real
`tests/conftest.py`, once in one process and once side by side with `-n 2 --dist loadfile`, and the
test reads what the child prints. No real test of the kit runs inside, and nothing reaches the network.
"""

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import affected_tests
import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CONFTEST = _REPO_ROOT / "tests" / "conftest.py"

# A limit that guards a hang, not speed: each planted run takes a few seconds.
_TIMEOUT_SECONDS = 180
_TAIL_LINES = 40
_SIDE_BY_SIDE = ("-n", "2", "--dist", "loadfile")
_COUNT_LINE = re.compile(r"^(\d+) of (\d+) collected tests have a result$")
_RECORD = "PLANTED_RECORD"

# Each planted test writes the process it ran in, so a test can tell which tests shared one.
_RECORDING_TEST = """\
import os
from pathlib import Path


def _record(name: str) -> None:
    folder = Path(os.environ["PLANTED_RECORD"])
    (folder / f"{{__name__}}.{{name}}").write_text(str(os.getpid()), encoding="utf-8")


{tests}
"""


def _recording_file(count: int) -> str:
    tests = "\n\n".join(
        f"def test_{number}() -> None:\n    _record('{number}')"
        for number in range(count)
    )
    return _RECORDING_TEST.format(tests=tests)


@dataclass(frozen=True)
class _Run:
    returncode: int
    lines: list[str]

    def tail(self) -> str:
        return "\n".join(self.lines[-_TAIL_LINES:])

    def counts(self) -> list[tuple[int, int]]:
        return [
            (int(match[1]), int(match[2]))
            for line in self.lines
            if (match := _COUNT_LINE.match(line.strip()))
        ]


def _child_env(home: Path | None = None) -> dict[str, str]:
    """The environment of the child, without what the conftest of this run has set already."""
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GIT_CONFIG", "PYTEST_", "PLANTED_"))
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if home is not None:
        env["HOME"] = str(home)
    return env


def _plant(workdir: Path, files: dict[str, str], conftest_folder: str = ".") -> Path:
    suite = workdir / "suite"
    (suite / conftest_folder).mkdir(parents=True)
    # An empty configuration of its own: neither the kit's pyproject.toml nor a file above the folder applies.
    (suite / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    shutil.copyfile(_CONFTEST, suite / conftest_folder / "conftest.py")
    for name, text in files.items():
        (suite / name).parent.mkdir(parents=True, exist_ok=True)
        (suite / name).write_text(text, encoding="utf-8")
    return suite


def _run(
    suite: Path, *arguments: str, env: dict[str, str] | None = None, basetemp: Path
) -> _Run:
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "--rootdir",
        str(suite),
        "--basetemp",
        str(basetemp),
        "--color=no",
        "-q",
        "-s",
        *arguments,
    ]
    done = subprocess.run(
        command,
        cwd=suite,
        env=env if env is not None else _child_env(),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )
    return _Run(done.returncode, (done.stdout + done.stderr).splitlines())


@pytest.mark.parametrize("side_by_side", [False, True], ids=["plain", "side-by-side"])
def test_a_green_run_counts_every_collected_test_and_keeps_a_file_in_one_process(
    tmp_path: Path, side_by_side: bool
) -> None:
    suite = _plant(
        tmp_path, {"test_one.py": _recording_file(3), "test_two.py": _recording_file(3)}
    )
    record = tmp_path / "record"
    record.mkdir()
    env = _child_env() | {_RECORD: str(record)}

    run = _run(
        suite,
        *(_SIDE_BY_SIDE if side_by_side else ()),
        env=env,
        basetemp=tmp_path / "pt",
    )

    assert run.returncode == 0, run.tail()
    assert run.counts() == [(6, 6)], run.tail()
    processes: dict[str, set[str]] = {}
    for path in record.iterdir():
        processes.setdefault(path.name.split(".")[0], set()).add(path.read_text())
    assert sorted(processes) == ["test_one", "test_two"], sorted(processes)
    assert all(len(pids) == 1 for pids in processes.values()), processes


_DROPPER = """\
import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    # Ends the test's turn with no report at all, as a lost test does.
    return True if item.name == "test_dropped" else None
"""


@pytest.mark.parametrize("side_by_side", [False, True], ids=["plain", "side-by-side"])
def test_a_collected_test_without_a_result_turns_the_run_red(
    tmp_path: Path, side_by_side: bool
) -> None:
    suite = _plant(
        tmp_path,
        {
            "test_kept.py": "def test_kept() -> None:\n    pass\n",
            "lost/conftest.py": _DROPPER,
            "lost/test_lost.py": "def test_dropped() -> None:\n    pass\n",
        },
    )

    run = _run(
        suite, *(_SIDE_BY_SIDE if side_by_side else ()), basetemp=tmp_path / "pt"
    )

    assert run.returncode == 1, run.tail()
    assert run.counts() == [(1, 2)], run.tail()
    assert "NO RESULT: lost/test_lost.py::test_dropped" in run.lines, run.tail()


@pytest.mark.parametrize("side_by_side", [False, True], ids=["plain", "side-by-side"])
def test_a_run_counts_the_tests_outside_the_folder_of_the_count(
    tmp_path: Path, side_by_side: bool
) -> None:
    # As `tests/` and a test inside a pack, named in one command: a hook of a conftest sees only its own folder.
    suite = _plant(
        tmp_path,
        {
            "tests/test_inside.py": "def test_inside() -> None:\n    pass\n",
            "pack/test_outside.py": "def test_outside() -> None:\n    pass\n",
        },
        conftest_folder="tests",
    )

    run = _run(
        suite,
        *(_SIDE_BY_SIDE if side_by_side else ()),
        "tests/test_inside.py",
        "pack/test_outside.py",
        basetemp=tmp_path / "pt",
    )

    assert run.returncode == 0, run.tail()
    assert run.counts() == [(2, 2)], run.tail()


def test_a_test_that_kills_its_process_turns_a_side_by_side_run_red(
    tmp_path: Path,
) -> None:
    suite = _plant(
        tmp_path,
        {
            "test_kept.py": "def test_kept() -> None:\n    pass\n",
            "test_killer.py": (
                # Ends the process at once, with no report and no clean-up: Windows has no SIGKILL.
                "import os\n\n\ndef test_killer() -> None:\n    os._exit(9)\n"
            ),
        },
    )

    run = _run(suite, *_SIDE_BY_SIDE, basetemp=tmp_path / "pt")

    assert run.returncode == 1, run.tail()
    assert any("test_killer.py::test_killer" in line for line in run.lines), run.tail()


def test_collect_only_prints_no_count(tmp_path: Path) -> None:
    suite = _plant(tmp_path, {"test_kept.py": "def test_kept() -> None:\n    pass\n"})

    run = _run(suite, "--collect-only", basetemp=tmp_path / "pt")

    assert run.returncode == 0, run.tail()
    assert run.counts() == [], run.tail()
    assert not any("NO RESULT" in line for line in run.lines), run.tail()


def test_the_folder_of_a_side_by_side_process_does_not_say_popen(
    tmp_path: Path,
) -> None:
    # A process side by side does not show what a test prints, so the test writes the path to a file.
    suite = _plant(
        tmp_path,
        {
            "test_folder.py": (
                "import os\nfrom pathlib import Path\n\n\ndef test_folder(tmp_path) -> None:\n"
                "    Path(os.environ['PLANTED_RECORD']).write_text(str(tmp_path), encoding='utf-8')\n"
            )
        },
    )
    record = tmp_path / "folder.txt"

    run = _run(
        suite,
        *_SIDE_BY_SIDE,
        env=_child_env() | {_RECORD: str(record)},
        basetemp=tmp_path / "pt",
    )

    assert run.returncode == 0, run.tail()
    folder = record.read_text(encoding="utf-8")
    assert folder.startswith(str(tmp_path / "pt")), folder
    assert "gw0" in folder or "gw1" in folder, folder
    assert "popen" not in folder, folder


_IDENTITY = "[user]\n\tname = Planted Name\n\temail = planted@example.invalid\n"
# git is given the home with the planted file: the run has moved the home away, which would hide that file by itself.
_GIT_TEST = (
    "import os\nimport subprocess\n\n\ndef test_git(tmp_path) -> None:\n"
    "    env = {**os.environ, 'HOME': os.environ.get('PLANTED_HOME', os.environ['HOME'])}\n"
    "    done = subprocess.run(['git', 'config', '--get-regexp', '.'],"
    " env=env, capture_output=True, text=True, check=False)\n"
    "    print('SETTINGS', sorted(done.stdout.splitlines()))\n"
    "    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)\n"
    "    commit = subprocess.run(['git', '-C', str(tmp_path), 'commit', '-q',"
    " '--allow-empty', '-m', 'x'], env=env, capture_output=True, check=False)\n"
    "    print('COMMIT', commit.returncode)\n"
)


def test_the_tests_read_no_git_settings_of_the_user(tmp_path: Path) -> None:
    # The user's global and system files each give a name, and so do the identity variables:
    # none of them may reach a test, and a commit with no name of its own is refused.
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text(_IDENTITY, encoding="utf-8")
    system = tmp_path / "system-gitconfig"
    system.write_text(_IDENTITY, encoding="utf-8")
    suite = _plant(
        tmp_path,
        {
            "test_git.py": _GIT_TEST,
        },
    )
    env = _child_env(home) | {
        "PLANTED_HOME": str(home),
        "GIT_CONFIG_SYSTEM": str(system),
        # A folder of the run inside a repository would show that repository's settings.
        "GIT_CEILING_DIRECTORIES": str(tmp_path),
        **{
            f"GIT_{role}_{part}": value
            for role in ("AUTHOR", "COMMITTER")
            for part, value in (("NAME", "Env Name"), ("EMAIL", "env@example.invalid"))
        },
    }

    run = _run(suite, env=env, basetemp=tmp_path / "pt")

    settings = [line for line in run.lines if line.startswith("SETTINGS ")]
    assert run.returncode == 0, run.tail()
    assert settings == [
        "SETTINGS ['maintenance.auto false', 'user.useconfigonly true']"
    ], run.tail()
    assert "COMMIT 128" in run.lines, run.tail()


def test_git_settings_given_to_the_run_are_kept_beside_those_of_the_tests(
    tmp_path: Path,
) -> None:
    # A setting given through the environment by the pipeline or a script counts from 0: the tests add theirs after it.
    suite = _plant(tmp_path, {"test_git.py": _GIT_TEST})
    env = _child_env() | {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "planted.setting",
        "GIT_CONFIG_VALUE_0": "kept",
        "GIT_CEILING_DIRECTORIES": str(tmp_path),
    }

    run = _run(suite, env=env, basetemp=tmp_path / "pt")

    settings = [line for line in run.lines if line.startswith("SETTINGS ")]
    assert run.returncode == 0, run.tail()
    assert settings == [
        "SETTINGS ['maintenance.auto false', 'planted.setting kept', 'user.useconfigonly true']"
    ], run.tail()


# The area: `choose` on planted trees, the script in a planted repository, and `choose` on the real tree.

_PACKAGE = "plugins/core/src/lemmi_ai_kit"
_HELPER = (
    "import helper_names\n\n\ndef test_it() -> None:\n    assert helper_names.NAMES\n"
)


def _area(
    changed: list[str], sources: dict[str, str], modules: dict[str, str] | None = None
) -> tuple[dict[str, str], str]:
    return affected_tests.choose(changed, sources, sources | (modules or {}))


def test_a_changed_test_its_readers_and_the_tests_of_a_helper_that_names_it_are_chosen() -> (
    None
):
    sources = {
        "tests/test_alpha.py": "def test_one() -> None:\n    pass\n",
        "tests/test_reader.py": "TEXT = (HERE / 'test_alpha.py').read_text()\n",
        "tests/helper_names.py": "NAMES = ['test_alpha']\n",
        "tests/test_through_helper.py": _HELPER,
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, summary = _area(["tests/test_alpha.py"], sources)

    assert chosen == {
        "tests/test_alpha.py": "changed",
        "tests/test_reader.py": "names test_alpha",
        "tests/test_through_helper.py": "names helper_names",
    }
    assert summary == "affected area: 3 of 4 test files; 1 are left to the pipeline"


def test_a_module_is_found_by_its_file_name_its_command_and_what_imports_it() -> None:
    modules = {
        f"{_PACKAGE}/alpha_lint.py": "def lint() -> None:\n    pass\n",
        f"{_PACKAGE}/beta_board.py": "from lemmi_ai_kit import alpha_lint\n",
        f"{_PACKAGE}/gamma_view.py": "from lemmi_ai_kit.beta_board import show\n",
        f"{_PACKAGE}/cli.py": "from lemmi_ai_kit import alpha_lint, gamma_view\n",
    }
    sources = {
        "tests/test_by_file.py": "PATH = 'plugins/core/src/lemmi_ai_kit/alpha_lint.py'\n",
        "tests/test_by_command.py": "run(['lemmi-ai-kit', 'alpha-lint'])\n",
        "tests/test_by_board.py": "BOARD = 'beta_board'\n",
        "tests/test_by_view.py": "from lemmi_ai_kit import gamma_view\n",
        "tests/test_by_cli.py": "from lemmi_ai_kit import cli\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area([f"{_PACKAGE}/alpha_lint.py"], sources, modules)

    assert chosen == {
        "tests/test_by_board.py": "names beta_board",
        "tests/test_by_command.py": "names alpha-lint",
        "tests/test_by_file.py": "names alpha_lint.py",
        "tests/test_by_view.py": "imports gamma_view",
    }


def test_a_change_to_the_command_line_brings_the_tests_that_start_the_package() -> None:
    # `python -m lemmi_ai_kit` runs __main__.py, which imports cli.py: such a test names neither file.
    modules = {
        f"{_PACKAGE}/cli.py": "def main() -> int:\n    return 0\n",
        f"{_PACKAGE}/__main__.py": "from lemmi_ai_kit.cli import main\n",
    }
    sources = {
        "tests/test_by_cli.py": "from lemmi_ai_kit import cli\n",
        "tests/test_by_package.py": "run([sys.executable, '-m', 'lemmi_ai_kit', '--version'])\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area([f"{_PACKAGE}/cli.py"], sources, modules)

    assert chosen == {
        "tests/test_by_cli.py": "imports cli",
        "tests/test_by_package.py": "names lemmi_ai_kit",
    }


def test_a_bundled_program_brings_the_tests_that_name_its_folder() -> None:
    # The marked test holds the program's file name, so the change is not one that no test names; the test of
    # the digests holds only the folder's name.
    sources = {
        "tests/test_digests.py": "SUMS = VENDOR / 'pltool' / 'SHA256SUMS'\n",
        "tests/test_surface.py": (
            "import pytest\n\npytestmark = pytest.mark.whole_surface\n"
            "NAMES = ['pltool-mcp-x86_64-linux']\n"
        ),
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area(["plugins/core/vendor/pltool/pltool-mcp-x86_64-linux"], sources)

    assert chosen == {
        "tests/test_digests.py": "names pltool",
        "tests/test_surface.py": "reads every shipped file",
    }


def test_a_skill_page_brings_its_tests_the_marked_ones_and_the_commit_message_test() -> (
    None
):
    page = "plugins/core/skills/planted-skill/references/steps.md"
    sources = {
        "tests/test_skill.py": "SKILL = 'planted-skill'\n",
        "tests/test_surface.py": "import pytest\n\npytestmark = pytest.mark.whole_surface\n",
        "tests/test_commit_message_hygiene.py": "def test_one() -> None:\n    pass\n",
        "tests/test_skill_script_tests.py": "def test_one() -> None:\n    pass\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area([page], sources)

    assert chosen == {
        "tests/test_commit_message_hygiene.py": "reads the commit messages",
        "tests/test_skill.py": "names planted-skill",
        "tests/test_skill_script_tests.py": "starts the tests inside the packs",
        "tests/test_surface.py": "reads every shipped file",
    }


def test_a_changed_skill_brings_the_test_of_the_sync_notes() -> None:
    # That test reads the history for a patch to a skill taken from upstream with no later sync note, and names
    # no skill.
    sources = {
        "tests/test_skill.py": "SKILL = 'planted-skill'\n",
        "tests/test_upstream_sync_notes.py": "def test_one() -> None:\n    pass\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area(["plugins/core/skills/planted-skill/SKILL.md"], sources)

    assert chosen == {
        "tests/test_skill.py": "names planted-skill",
        "tests/test_upstream_sync_notes.py": "reads the sync note of each changed skill",
    }


def test_a_page_that_no_test_names_gives_only_the_marked_tests() -> None:
    sources = {
        "tests/test_surface.py": "import pytest\n\npytestmark = pytest.mark.whole_surface\n",
        "tests/test_skill_script_tests.py": "def test_one() -> None:\n    pass\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area(["docs/a-new-page.md"], sources)

    assert chosen == {"tests/test_surface.py": "reads every shipped file"}


_PACK_TEST = "plugins/core/skills/planted-skill/scripts/test_planted.py"


def test_a_test_inside_a_pack_that_names_a_changed_file_brings_the_test_that_starts_it() -> (
    None
):
    sources = {
        "tests/test_names_util.py": "MODULE = 'path_util'\n",
        _PACK_TEST: "run(['lemmi-ai-kit', 'path-util'])\n",
        "tests/test_skill_script_tests.py": "def test_one() -> None:\n    pass\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area([f"{_PACKAGE}/path_util.py"], sources)

    assert chosen == {
        "tests/test_names_util.py": "names path_util",
        "tests/test_skill_script_tests.py": f"starts {_PACK_TEST}, which names path-util",
    }


def test_a_changed_test_inside_a_pack_brings_the_marked_tests_and_the_two_that_always_follow() -> (
    None
):
    sources = {
        _PACK_TEST: "def test_one() -> None:\n    pass\n",
        "tests/test_surface.py": "import pytest\n\npytestmark = pytest.mark.whole_surface\n",
        "tests/test_commit_message_hygiene.py": "def test_one() -> None:\n    pass\n",
        "tests/test_skill_script_tests.py": "def test_one() -> None:\n    pass\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    chosen, _ = _area([_PACK_TEST], sources)

    assert chosen == {
        "tests/test_commit_message_hygiene.py": "reads the commit messages",
        "tests/test_skill_script_tests.py": "starts the tests inside the packs",
        "tests/test_surface.py": "reads every shipped file",
    }


def test_the_script_and_its_own_test_do_not_count_as_tests_that_name_a_file() -> None:
    # Both hold whole names of files they talk about; only a real test may keep a file out of the whole suite.
    sources = {
        "tests/affected_tests.py": "# `team-docs` is team_docs.py\n",
        "tests/test_affected_tests.py": "import affected_tests\n\nCASE = 'team_docs.py'\n",
        "tests/test_cmd.py": "run(['lemmi-ai-kit', 'docs-team'])\n",
    }

    chosen, summary = _area([f"{_PACKAGE}/team_docs.py"], sources)

    assert chosen == {}
    assert summary == f"whole suite: no test names {_PACKAGE}/team_docs.py"


def test_a_change_that_chooses_no_test_file_says_the_whole_suite_runs() -> None:
    chosen, summary = _area(["docs/page.md"], {"tests/test_a.py": "pass\n"})

    assert chosen == {}
    assert summary == "whole suite: no test file is chosen"


_WHOLE = [
    ("pyproject.toml", "shared set-up changed"),
    ("uv.lock", "shared set-up changed"),
    (".python-version", "shared set-up changed"),
    (".github/workflows/ci.yaml", "shared set-up changed"),
    ("conftest.py", "shared set-up changed"),
    ("tests/conftest.py", "shared set-up changed"),
    ("tests/affected_tests.py", "shared set-up changed"),
    ("tests/helper_names.py", "shared set-up changed"),
    ("plugins/_template/PACK_README.md", "shared set-up changed"),
    ("plugins/core/hooks/new-table.json", "no test names"),
    (f"{_PACKAGE}/lonely.py", "no test names"),
]


@pytest.mark.parametrize(
    ("changed", "reason"), _WHOLE, ids=[case for case, _ in _WHOLE]
)
def test_what_the_script_cannot_follow_runs_the_whole_suite(
    changed: str, reason: str
) -> None:
    # Each changed file is named by a test, but for the two that no test names, so only the rule
    # for shared set-up keeps the others out of an area.
    sources = {
        "tests/test_names_all.py": "\n".join(
            [*(f"# {case}" for case, _ in _WHOLE if "no test names" not in _), "pass"]
        ),
        "tests/helper_names.py": "NAMES = []\n",
        "tests/test_surface.py": "import pytest\n\npytestmark = pytest.mark.whole_surface\n",
    }
    modules = {f"{_PACKAGE}/lonely.py": "def alone() -> None:\n    pass\n"}

    chosen, summary = _area([changed], sources, modules)

    assert chosen == {}
    assert summary.startswith(f"whole suite: {reason}"), summary


def test_nothing_changed_runs_the_whole_suite() -> None:
    chosen, summary = _area([], {"tests/test_one.py": "pass\n"})

    assert chosen == {}
    assert summary == "whole suite: nothing changed against the base"


def test_a_module_reached_through_another_that_no_test_names_runs_the_whole_suite() -> (
    None
):
    modules = {
        f"{_PACKAGE}/delta_tables.py": "def table() -> None:\n    pass\n",
        f"{_PACKAGE}/beta_board.py": "from lemmi_ai_kit.delta_tables import table\n",
    }
    sources = {"tests/test_tables.py": "from lemmi_ai_kit import delta_tables\n"}

    chosen, summary = _area([f"{_PACKAGE}/delta_tables.py"], sources, modules)

    assert chosen == {}
    assert summary == f"whole suite: no test names {_PACKAGE}/beta_board.py"


def test_a_test_file_that_another_imports_brings_the_importer_and_a_data_file_its_loader() -> (
    None
):
    sources = {
        "tests/test_assets.py": "FORBIDDEN = ['a']\n",
        "tests/test_commit_message_hygiene.py": "from test_assets import FORBIDDEN\n",
        "tests/test_counts.py": "from lemmi_ai_kit.catalog import load_catalog\n",
        "tests/test_bystander.py": "def test_one() -> None:\n    pass\n",
    }

    importer, _ = _area(["tests/test_assets.py"], sources)
    loader, _ = _area([f"{_PACKAGE}/assets/catalog.toml"], sources)

    assert importer["tests/test_commit_message_hygiene.py"] == "imports test_assets"
    assert "tests/test_bystander.py" not in importer
    assert loader["tests/test_counts.py"] == "names catalog"
    assert "tests/test_bystander.py" not in loader


# Four rules whose loss would leave a test out with no word: in each case another test is still chosen, so
# without the rule the area only shrinks and no whole suite runs.

_MARKED = "import pytest\n\npytestmark = pytest.mark.whole_surface\n"
_BYSTANDER = "def test_one() -> None:\n    pass\n"


def test_the_first_file_of_a_package_is_named_by_its_folder() -> None:
    sources = {
        "tests/test_package.py": "from lemmi_ai_kit import planted_pkg\n",
        "tests/test_init_files.py": "NAME = '__init__.py'\n",
        "tests/test_bystander.py": _BYSTANDER,
    }

    chosen, _ = _area([f"{_PACKAGE}/planted_pkg/__init__.py"], sources)

    assert chosen == {"tests/test_package.py": "names planted_pkg"}


def test_a_file_of_a_fixture_folder_is_named_by_that_folder() -> None:
    sources = {
        "tests/test_tree.py": "TREE = FIXTURES / 'planted_tree'\n",
        "tests/test_surface.py": _MARKED,
        "tests/test_bystander.py": _BYSTANDER,
    }

    chosen, _ = _area(["tests/fixtures/planted_tree/notes.md"], sources)

    assert chosen == {
        "tests/test_surface.py": "reads every shipped file",
        "tests/test_tree.py": "names planted_tree",
    }


def test_a_name_is_followed_through_two_helper_modules() -> None:
    sources = {
        "tests/helper_first.py": "MODULES = ['alpha_mod']\n",
        "tests/helper_second.py": "from helper_first import MODULES\n",
        "tests/test_direct.py": "MODULE = 'alpha_mod'\n",
        "tests/test_through_two.py": "import helper_second\n",
        "tests/test_bystander.py": _BYSTANDER,
    }

    chosen, _ = _area([f"{_PACKAGE}/alpha_mod.py"], sources)

    assert chosen == {
        "tests/test_direct.py": "names alpha_mod",
        "tests/test_through_two.py": "names helper_second",
    }


# The eleven faults planted in the real tree on 2026-12-27: each turned the named tests red, and
# the script chose them (or the whole suite). The table is in the spec of this script's change.
# A changed file is written in two parts that `_real_path` joins: this file is a test that the
# script reads too, and a whole name here would count as a test that names that file.
_PLANTED = [
    ([("body", "_lint.py")], ["test_lint_body.py"]),
    ([("team", "_docs.py")], ["test_team_docs.py"]),
    ([("tests/test_", "assets.py")], ["test_commit_message_hygiene.py"]),
    (
        [
            ("assets/mani", "fest.toml"),
            ("plugins/core/skills/planted-", "skill/SKILL.md"),
        ],
        ["test_readme_counts.py"],
    ),
    (
        [("spec", "_tables.py")],
        [
            "test_plan" + "_board.py",  # split, as the changed files above
            "test_task_header.py",
            "test_team_view.py",
            "test_checks.py",
        ],
    ),
    (
        [("whole", "_file.py")],
        [
            "test_scaffold_links.py",
            "test_scaffold_foreign_seeds.py",
            "test_team_view.py",
        ],
    ),
    ([("plugins/_template/PACK_", "README.md")], ["test_pack_template.py"]),
    ([("tests/test_commit_message_", "hygiene.py")], ["test_check_pushed.py"]),
    ([("tests/test_hook_", "registration.py")], ["test_coherence_followup_wording.py"]),
    ([("plugins/core/.mcp", ".json")], ["test_interpreter_traps.py"]),
    (
        [("plugins/core/hooks/claude-code", "-hooks.json")],
        ["test_hook_registration.py"],
    ),
    # Three more, planted on 2026-12-28: a wrong version in `--version`, a skill patch committed with no sync
    # note, and a byte added to a bundled program.
    ([("cl", "i.py")], ["test_version_source.py", "test_git_hook_environment.py"]),
    (
        [("plugins/core/skills/plan-", "critic/SKILL.md")],
        ["test_upstream_sync_notes.py"],
    ),
    (
        [("plugins/core/vendor/fff/fff-mcp-x86_64-apple-", "darwin")],
        ["test_fff.py", "test_interpreter_traps.py"],
    ),
]


def _real_path(parts: tuple[str, str]) -> str:
    name = "".join(parts)
    if "/" in name and not name.startswith("assets/"):
        return name
    return f"{_PACKAGE}/{name}"


@pytest.fixture(scope="module")
def tree() -> tuple[dict[str, str], dict[str, str]]:
    """The texts `choose` reads, from this checkout, read once for all the planted cases."""
    return affected_tests.read(_REPO_ROOT)


@pytest.mark.whole_surface
@pytest.mark.parametrize(
    ("changed", "red"),
    _PLANTED,
    ids=[str(number) for number in range(1, len(_PLANTED) + 1)],
)
def test_the_planted_faults_reach_a_chosen_test_or_the_whole_suite(
    changed: list[tuple[str, str]],
    red: list[str],
    tree: tuple[dict[str, str], dict[str, str]],
) -> None:
    sources, python = tree
    for name in red:
        assert f"tests/{name}" in sources, f"{name} is gone: correct the table"

    chosen, summary = affected_tests.choose(
        [_real_path(c) for c in changed], sources, python
    )

    if chosen:
        assert {f"tests/{name}" for name in red} <= set(chosen), summary
    else:
        assert summary.startswith("whole suite: "), summary


# The script itself, in a planted repository.

_GIT = ["git", "-c", "user.name=Planted", "-c", "user.email=planted@example.invalid"]
_SCRIPT = _REPO_ROOT / "tests" / "affected_tests.py"


def _git(repo: Path, *arguments: str) -> str:
    done = subprocess.run(
        [*_GIT, "-C", str(repo), *arguments], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def _repository(tmp_path: Path) -> Path:
    """A repository whose `origin/main` holds two tests, the script and a module each names."""
    repo = tmp_path / "repo"
    files = {
        "tests/test_first.py": "MODULE = 'first_module'\n",
        "tests/test_second.py": "MODULE = 'second_module'\n",
        "plugins/core/src/lemmi_ai_kit/first_module.py": "pass\n",
        "plugins/core/src/lemmi_ai_kit/second_module.py": "pass\n",
        "pyproject.toml": "[project]\n",
    }
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    shutil.copyfile(_SCRIPT, repo / "tests" / "affected_tests.py")
    _git(repo.parent, "init", "-q", "-b", "main", str(repo))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def _script(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "tests/affected_tests.py", *arguments],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )


def _touch(repo: Path, name: str) -> None:
    path = repo / name
    path.write_text(path.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")


def test_a_committed_an_uncommitted_and_an_untracked_change_each_name_their_tests(
    tmp_path: Path,
) -> None:
    repo = _repository(tmp_path)
    module = "plugins/core/src/lemmi_ai_kit/first_module.py"

    _git(repo, "switch", "-q", "-c", "work")
    _touch(repo, module)
    _git(repo, "commit", "-q", "-am", "committed")
    committed = _script(repo)
    _touch(repo, "plugins/core/src/lemmi_ai_kit/second_module.py")
    uncommitted = _script(repo)
    (repo / "plugins/core/src/lemmi_ai_kit/second_module.py").write_text(
        "pass\n", encoding="utf-8"
    )
    (repo / "tests" / "test_third.py").write_text("pass\n", encoding="utf-8")
    untracked = _script(repo)

    assert (committed.returncode, committed.stdout) == (0, "tests/test_first.py\n")
    assert uncommitted.stdout == "tests/test_first.py\ntests/test_second.py\n"
    assert untracked.stdout == "tests/test_first.py\ntests/test_third.py\n"


def test_a_branch_on_another_names_it_and_runs_only_its_own_area(
    tmp_path: Path,
) -> None:
    repo = _repository(tmp_path)
    _git(repo, "switch", "-q", "-c", "lower")
    _touch(repo, "pyproject.toml")
    _git(repo, "commit", "-q", "-am", "lower")
    _git(repo, "switch", "-q", "-c", "upper")
    _touch(repo, "plugins/core/src/lemmi_ai_kit/second_module.py")
    _git(repo, "commit", "-q", "-am", "upper")

    named = _script(repo, "lower")
    unnamed = _script(repo)

    assert (named.returncode, named.stdout) == (0, "tests/test_second.py\n")
    assert f"base lower at {_git(repo, 'rev-parse', 'lower')}" in named.stderr
    assert (unnamed.returncode, unnamed.stdout) == (0, "")
    assert "whole suite: shared set-up changed (pyproject.toml)" in unnamed.stderr


def test_a_renamed_module_brings_the_tests_of_its_old_name(tmp_path: Path) -> None:
    # git would report the rename under its new name only, and only a test of the new name would run.
    repo = _repository(tmp_path)
    _git(repo, "switch", "-q", "-c", "work")
    _git(
        repo,
        "mv",
        "plugins/core/src/lemmi_ai_kit/first_module.py",
        "plugins/core/src/lemmi_ai_kit/renamed_module.py",
    )
    (repo / "tests" / "test_second.py").write_text(
        "MODULE = 'second_module'\nRENAMED = 'renamed_module'\n", encoding="utf-8"
    )
    _git(repo, "commit", "-q", "-am", "rename")

    done = _script(repo)

    assert (done.returncode, done.stdout) == (
        0,
        "tests/test_first.py\ntests/test_second.py\n",
    ), done.stderr


@pytest.mark.parametrize(
    "arguments",
    [["no-such-base"], ["main", "main"], ["--all"]],
    ids=["unknown", "two", "option"],
)
def test_a_wrong_call_prints_no_file_and_exits_2(
    tmp_path: Path, arguments: list[str]
) -> None:
    repo = _repository(tmp_path)

    done = _script(repo, *arguments)

    assert (done.returncode, done.stdout) == (2, ""), done.stderr


def test_the_log_names_the_tip_the_base_the_script_and_each_reason(
    tmp_path: Path,
) -> None:
    repo = _repository(tmp_path)
    script = _git(repo, "log", "-1", "--format=%h", "--", "tests/affected_tests.py")
    _git(repo, "switch", "-q", "-c", "work")
    _touch(repo, "plugins/core/src/lemmi_ai_kit/first_module.py")
    _git(repo, "commit", "-q", "-am", "work")
    tip = _git(repo, "rev-parse", "HEAD")
    base = _git(repo, "rev-parse", "origin/main")

    clean = _script(repo)
    _touch(repo, "tests/test_second.py")
    dirty = _script(repo)

    assert clean.stderr.splitlines() == [
        f"tip {tip}, clean tree; base origin/main at {base}; script {script}",
        "tests/test_first.py: names first_module",
        "affected area: 1 of 2 test files; 1 are left to the pipeline",
    ]
    assert dirty.stderr.splitlines()[0].startswith(
        f"tip {tip}, tree NOT clean, 1 files;"
    )


def test_an_untracked_file_makes_the_tree_not_clean_whatever_the_user_set(
    tmp_path: Path,
) -> None:
    repo = _repository(tmp_path)
    _git(repo, "config", "status.showUntrackedFiles", "no")
    (repo / "tests" / "test_new.py").write_text("pass\n", encoding="utf-8")

    done = _script(repo)

    assert done.stdout == "tests/test_new.py\n", done.stderr
    assert ", tree NOT clean, 1 files;" in done.stderr.splitlines()[0], done.stderr


def test_a_file_that_does_not_parse_runs_the_whole_suite_with_a_reason(
    tmp_path: Path,
) -> None:
    repo = _repository(tmp_path)
    (repo / "plugins/core/src/lemmi_ai_kit/wip.py").write_text(
        "def broken(:\n", encoding="utf-8"
    )

    done = _script(repo)

    assert (done.returncode, done.stdout) == (2, ""), done.stderr
    assert done.stderr.startswith("whole suite: a file could not be read"), done.stderr
    assert "Traceback" not in done.stderr, done.stderr
