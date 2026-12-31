"""The scaffold's local-only folders: one self-ignoring ignore file each, and what a search finds in them.

Several skills call `.ai/tmp/`, `.ai/handoffs/` and `.ai/retrospectives/` gitignored,
and a scaffold that never ignored them left an adopter free to commit hand-offs,
retrospective reports and scratch files; the usage ledger in `.ai/usage/` records nothing
in a git project until git ignores it. Each folder now gets ONE `.gitignore` holding a
star and an exception for itself, so git ignores every note in the folder but not the
file that says so. No other file with rules for git is written: the project's root
`.gitignore` is never touched.

A search program skips what git ignores, so an agent's search answered "nothing found" for
hand-offs that were there. `.ai/.ignore`, which ripgrep reads and git does not, opens the
hand-offs and the look-backs to it, and `.ai/ruff.toml` keeps the formatter, which reads that
file too, out of both. The scratch folder stays as shut as git's rules make it, because clones
and worktrees lie there, and an opened folder outranks the ignore rules of a repository inside it.

The search cases start the real ripgrep, the program `rg` on the PATH; without one they are
skipped, and the reason names it. The other cases need no search program: one holds that the
names of key files stand where they win, and one starts the ruff that the kit pins.

The git cases ask real `git check-ignore` in a repository built in `tmp_path`, with the
system config pointed at an empty file and the global one naming an empty excludes file
(an empty global config is not enough: git still reads its default excludes file under
the user's config home), so a developer's own ignore rules can neither ignore a note on
the scaffold's behalf nor hide one from it.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lemmi_ai_kit import scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import Manifest, load_manifest
from lemmi_ai_kit.secret_forms import REFUSED_NAMES

_SKILL_MD = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "core"
    / "skills"
    / "kit-setup"
    / "SKILL.md"
)

# Written out by hand on purpose: the expectation must not be read back from the code
# under test, or a folder dropped from the code would drop out of the test with it.
_LOCAL_ONLY = (
    ".ai/tmp",
    ".ai/handoffs",
    ".ai/retrospectives",
    ".ai/usage",
    ".ai/consolidation-gates",
)
_SELF_IGNORING = b"*\n!.gitignore\n"
# The two of them that a search finds, and the two files that see to it, by hand for the same reason.
_SEARCHED = (".ai/handoffs", ".ai/retrospectives")
_SEARCH_RULES = ".ai/.ignore"
_FORMATTER_SETTINGS = ".ai/ruff.toml"
# The word the searches look for, which no file of the scaffold holds.
_WORD = "quillwort"
# One file for each key name that the search rules hold beside the kit's push list, by hand as well.
_MORE_KEY_FILES = (
    "kettle.env",
    "kettle.key",
    "kettle.pem",
    "kettle.ppk",
    ".npmrc",
    "appsettings.json",
    "AppSettings.Kettle.json",
    "hosts.yml",
    "local.settings.json",
    "secrets.json",
    "secrets.kettle.toml",
    "secrets.yaml",
    "secrets.yml",
)


@pytest.fixture(scope="module")
def manifest() -> Manifest:
    return load_manifest()


@pytest.fixture
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty git repository with ambient git config neutralised."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed, so git check-ignore cannot be asked")
    empty = tmp_path / "git-empty"
    empty.write_text("", encoding="utf-8")
    # Emptying GIT_CONFIG_GLOBAL is not enough: git still reads its default excludes
    # file under the user's config home, and a planted `*.md` there made this fixture
    # ignore AGENTS.md. An empty excludesFile closes that.
    global_config = tmp_path / "gitconfig-global"
    global_config.write_text(
        f'[core]\n\texcludesFile = "{empty.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    repo = tmp_path / "adopter"
    repo.mkdir()
    completed = subprocess.run(
        ("git", "-C", str(repo), "init", "-q"), capture_output=True, check=False
    )
    if completed.returncode != 0:  # pragma: no cover - fixture setup failure
        pytest.fail("git init failed: " + completed.stderr.decode("utf-8", "replace"))
    return repo


def _ignored(repo: Path, relative: str) -> bool:
    """Does git ignore `relative`? Exit 0 is yes, 1 is no; anything else is no answer."""
    completed = subprocess.run(
        ("git", "-C", str(repo), "check-ignore", "-q", relative),
        capture_output=True,
        check=False,
    )
    if completed.returncode not in (0, 1):
        pytest.fail(
            f"git check-ignore {relative} could not answer (exit {completed.returncode}): "
            + completed.stderr.decode("utf-8", "replace")
        )
    return completed.returncode == 0


def _ignore_files(relatives: list[str]) -> list[str]:
    names = (".gitignore", ".ignore")
    return sorted(r for r in relatives if r.rsplit("/", 1)[-1] in names)


def _plant(repo: Path, relative: str, text: str) -> str:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return relative


def _found_from(repo: Path, start: str) -> list[str]:
    """The files in which a search that starts in the folder `start` finds `_WORD`, hidden folders
    included, as an agent's search tool asks for it. The developer's own settings and ignore rules
    stay out."""
    program = shutil.which("rg")
    if program is None:
        pytest.skip(
            "ripgrep is not here: no program `rg` on the PATH, so no search ran"
        )
    options = ("--no-config", "--no-ignore-global", "--hidden", "--files-with-matches")
    done = subprocess.run(
        (program, *options, _WORD, start),
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if done.returncode not in (0, 1):
        pytest.fail(f"rg could not search (exit {done.returncode}): {done.stderr}")
    lines = (line.replace("\\", "/") for line in done.stdout.splitlines())
    return sorted(line.removeprefix("./") for line in lines)


def _plant_key_files(repo: Path, folder: str) -> list[str]:
    """One file with the word for each name the kit refuses to push, a word in place of its star, and
    for each further name."""
    names = {name.replace("*", "kettle") for name in REFUSED_NAMES}
    assert len(names) == len(REFUSED_NAMES) >= 20
    return [
        _plant(repo, f"{folder}/{name}", f"{_WORD}\n")
        for name in (*names, *_MORE_KEY_FILES)
    ]


def _format(folder: Path) -> None:
    """Formats `folder` with ruff, as somebody does who lets it rewrite a whole project."""
    ruff = Path(sys.executable).with_name(
        "ruff.exe" if sys.platform == "win32" else "ruff"
    )
    assert ruff.is_file(), f"ruff is not installed beside {sys.executable}"
    done = subprocess.run(
        (str(ruff), "format", "--no-cache", "."),
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr


def test_plan_puts_one_self_ignoring_file_in_each_local_only_folder(
    manifest: Manifest,
) -> None:
    planned = scaffold.plan(manifest)
    for folder in _LOCAL_ONLY:
        under = [p for p in planned if p.relative.startswith(f"{folder}/")]
        assert [p.relative for p in under] == [f"{folder}/.gitignore"], (
            f"{folder}/ should hold exactly one planned file, its own .gitignore; "
            f"the plan has {[p.relative for p in under]}"
        )
        assert under[0].content == _SELF_IGNORING, (
            f"{folder}/.gitignore must be exactly two LF lines, a star and an exception "
            f"for itself; the plan has {under[0].content!r}"
        )


def test_git_ignores_a_note_in_each_local_only_folder_but_not_its_ignore_file(
    git_repo: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(git_repo, manifest)
    for folder in _LOCAL_ONLY:
        note = git_repo / folder / "note.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("a local note\n", encoding="utf-8")
        assert _ignored(git_repo, f"{folder}/note.md"), (
            f"git does not ignore {folder}/note.md after the scaffold"
        )
        assert not _ignored(git_repo, f"{folder}/.gitignore"), (
            f"git ignores {folder}/.gitignore itself, so the rule could not be committed"
        )
    # The near miss: the star stays inside its folder. The files a project commits are
    # still visible to git, the learnings store's README among them.
    for committed in (
        "AGENTS.md",
        ".ai/ai-changelog.md",
        ".ai/templates/tasks.md",
        ".ai/learnings/README.md",
    ):
        assert not _ignored(git_repo, committed), (
            f"the scaffold made git ignore {committed}"
        )


def test_self_ignoring_files_follow_the_managed_file_rules(
    tmp_path: Path, manifest: Manifest
) -> None:
    files = [f"{folder}/.gitignore" for folder in _LOCAL_ONLY]

    first = scaffold.scaffold(tmp_path, manifest)
    assert set(files) <= set(first.by_action("written")), first.results

    second = scaffold.scaffold(tmp_path, manifest)
    assert set(files) <= set(second.by_action("unchanged")), second.results
    assert all((tmp_path / f).read_bytes() == _SELF_IGNORING for f in files)

    # An adopter's edit survives a plain run and a reseed: these are managed files, not
    # seeds. Only `force`, the explicit refresh of managed files, restores the kit's copy.
    edited = tmp_path / ".ai/handoffs/.gitignore"
    adopter_copy = b"*\n!.gitignore\n!README.md\n"
    edited.write_bytes(adopter_copy)

    third = scaffold.scaffold(tmp_path, manifest)
    assert third.by_action("skipped-exists") == [".ai/handoffs/.gitignore"]
    assert edited.read_bytes() == adopter_copy

    reseeded = scaffold.scaffold(tmp_path, manifest, reseed=True)
    assert reseeded.by_action("skipped-exists") == [".ai/handoffs/.gitignore"]
    assert edited.read_bytes() == adopter_copy

    forced = scaffold.scaffold(tmp_path, manifest, force=True)
    assert forced.by_action("overwritten") == [".ai/handoffs/.gitignore"]
    assert edited.read_bytes() == _SELF_IGNORING


@pytest.mark.parametrize("folder", _SEARCHED)
@pytest.mark.parametrize("rule", [None, "{}/", "{}", "{}/*", "/{}/**"])
def test_a_search_from_the_top_finds_the_notes_and_no_key_file(
    git_repo: Path, manifest: Manifest, folder: str, rule: str | None
) -> None:
    """In a new project, and in an older one whose root `.gitignore` names the folder itself."""
    if rule is not None:
        _plant(git_repo, ".gitignore", f"{rule.format(folder)}\n")
    scaffold.scaffold(git_repo, manifest)
    results = f"{folder}/2031-04-02-blue-kettle-results"
    notes = [
        _plant(git_repo, f"{folder}/2031-04-02-blue-kettle.md", f"The {_WORD}.\n"),
        _plant(git_repo, f"{results}/table.md", f"| {_WORD} |\n"),
        # The near miss: a note about keys is no key file.
        _plant(git_repo, ".ai/learnings/secrets-in-env.md", f"{_WORD}\n"),
    ]
    _plant_key_files(git_repo, folder)
    _plant_key_files(git_repo, results)
    for closed in (".ai/tmp/run/note.md", ".ai/usage/ledger.jsonl"):
        _plant(git_repo, closed, f"{_WORD}\n")

    assert _found_from(git_repo, ".") == sorted(notes)


def test_the_scratch_folder_stays_shut_wherever_a_search_starts(
    tmp_path: Path, manifest: Manifest
) -> None:
    """In a git project by its own `.gitignore`. Where git is not used a search reads no `.gitignore`,
    and the line in `.ai/.ignore` keeps the folder, which can grow very large, out of a search from above."""
    scaffold.scaffold(tmp_path, manifest)
    note = _plant(tmp_path, ".ai/tmp/run/note.md", f"{_WORD}\n")

    assert _found_from(tmp_path, ".") == []
    assert _found_from(tmp_path, ".ai/tmp") == [note]

    (tmp_path / ".git").mkdir()
    for start in (".", ".ai/tmp", ".ai/tmp/run"):
        assert _found_from(tmp_path, start) == [], start


@pytest.mark.parametrize(
    ("place", "open_files"),
    [
        pytest.param(".ai/tmp/blue-kettle", ["src/app.py"], id="scratch"),
        # Below an opened folder its own `.gitignore` does not count, which the guide says. The three
        # folders that no search is meant for stay shut there as well.
        pytest.param(
            ".ai/handoffs/blue-kettle-results/clone",
            ["generated/count.py", "src/app.py"],
            id="hand-offs",
        ),
    ],
)
def test_a_repository_in_a_local_folder_for_a_search_and_for_the_formatter(
    git_repo: Path, manifest: Manifest, place: str, open_files: list[str]
) -> None:
    """A clone or a worktree there, whose own `.gitignore` shuts `generated/`. Both programs start in it,
    and the formatter once more at the project's top, from where it reaches neither place."""
    scaffold.scaffold(git_repo, manifest)
    inner = git_repo / place
    unformatted = f'{_WORD}="kettle"\n'
    files = [
        _plant(inner, relative, unformatted)
        for relative in (
            ".git/hooks/count.py",
            ".venv/lib/count.py",
            "generated/count.py",
            "node_modules/lib/count.py",
            "src/app.py",
        )
    ]
    _plant(inner, ".gitignore", "generated/\nnode_modules/\n.venv/\n")

    def rewritten() -> list[str]:
        return [f for f in files if (inner / f).read_bytes() != unformatted.encode()]

    assert _found_from(inner, ".") == open_files

    _format(git_repo)
    assert rewritten() == []
    _format(inner)
    assert rewritten() == open_files


@pytest.mark.parametrize(
    ("place", "shut"),
    [
        pytest.param(".ai/tmp/changes/blue-kettle", False, id="scratch"),
        # The near miss: among the hand-offs the names count in a repository as well.
        pytest.param(".ai/handoffs/blue-kettle-results/clone", True, id="hand-offs"),
    ],
)
def test_a_repository_in_the_scratch_folder_keeps_its_files_named_like_key_files(
    git_repo: Path, manifest: Manifest, place: str, shut: bool
) -> None:
    """A search that starts in a clone or a worktree reads `.ai/.ignore` past the repository's own `.git`,
    and many a repository tracks an `appsettings.json` or an `.env.example`."""
    scaffold.scaffold(git_repo, manifest)
    inner = git_repo / place
    _plant(inner, ".git/HEAD", "ref: refs/heads/main\n")
    source = _plant(inner, "src/app.py", f"{_WORD}\n")
    named = _plant_key_files(inner, "src")
    found = [source] if shut else sorted([source, *named])

    for start in (".", "src"):
        assert _found_from(inner, start) == found, start
    assert _found_from(git_repo, place) == [f"{place}/{name}" for name in found]


def test_two_lines_keep_a_folder_shut_wherever_a_search_starts(
    git_repo: Path, manifest: Manifest
) -> None:
    """The two lines are the ones that the file's own last comment shows, with the name filled in."""
    scaffold.scaffold(git_repo, manifest)
    rules = git_repo / _SEARCH_RULES
    shown = [
        line.removeprefix("# ").replace("<folder>", "people")
        for line in rules.read_text(encoding="utf-8").splitlines()
        if "<folder>" in line
    ]
    assert len(shown) == 2, shown
    with rules.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(f"{line}\n" for line in shown))
    note = _plant(git_repo, ".ai/handoffs/blue-kettle.md", f"{_WORD}\n")
    for place in (".ai/handoffs", ".ai/handoffs/run", ".ai/retrospectives/run"):
        _plant(git_repo, f"{place}/people/list.md", f"{_WORD}\n")
        _plant(git_repo, f"{place}/people/deep/list.md", f"{_WORD}\n")

    assert _found_from(git_repo, ".") == [note]
    assert _found_from(git_repo, ".ai/handoffs") == [note]
    for start in (
        ".ai/handoffs/people",
        ".ai/handoffs/people/deep",
        ".ai/handoffs/run",
        ".ai/handoffs/run/people",
        ".ai/retrospectives",
        ".ai/retrospectives/run",
        ".ai/retrospectives/run/people/deep",
    ):
        assert _found_from(git_repo, start) == [], start


def test_each_key_file_name_stands_below_every_line_that_opens_a_folder(
    manifest: Manifest,
) -> None:
    """The last line that matches wins, so a name above such a line would be found again, and so would
    the folders of a repository that lies there. And each name stands behind one of the two folders: bare,
    it would shut a clone's own files in the scratch folder too. This case holds the kit's two lists
    together where no search program is installed."""
    planned = {item.relative: item.content for item in scaffold.plan(manifest)}
    lines = planned[_SEARCH_RULES].decode("utf-8").splitlines()
    opened = [number for number, line in enumerate(lines) if line.startswith("!")]
    below = lines[max(opened) + 1 :]
    bare = [line for line in below if line and not line.startswith("#")]
    assert len(REFUSED_NAMES) >= 20
    for folder in _SEARCHED:
        within = f"{folder.removeprefix('.ai')}/**"
        assert f"!{within}" in lines
        assert [n for n in REFUSED_NAMES if f"{within}/{n}" not in below] == []
        bare = [line for line in bare if not line.startswith(f"{within}/")]
    assert bare == ["/tmp/", ".git/", "node_modules/", ".venv/"]


def test_the_rule_for_the_scratch_folder_shuts_no_other_folder_of_that_name(
    git_repo: Path, manifest: Manifest
) -> None:
    """A task's results can hold a folder `tmp` of their own. git reads the lines of a `.gitignore` as
    a search reads those of `.ai/.ignore`, so this case asks git and needs no search program."""
    planned = {item.relative: item.content for item in scaffold.plan(manifest)}
    (git_repo / ".gitignore").write_bytes(planned[_SEARCH_RULES])
    assert _ignored(git_repo, "tmp/run/note.md")
    for folder in ("handoffs", "retrospectives"):
        assert not _ignored(git_repo, f"{folder}/blue-kettle-results/tmp/note.md")


_SINGLE = 'quote-style = "single"\n'
_DOUBLE = 'quote-style = "double"\n'


@pytest.mark.parametrize(
    ("settings", "written"),
    [
        pytest.param(
            {"pyproject.toml": f"[tool.ruff.format]\n{_SINGLE}"},
            "name = 'kettle'\n",
            id="pyproject.toml",
        ),
        pytest.param(
            {
                "pyproject.toml": f"[tool.ruff.format]\n{_DOUBLE}",
                "ruff.toml": f"[format]\n{_SINGLE}",
            },
            "name = 'kettle'\n",
            id="ruff.toml-wins-over-pyproject.toml",
        ),
        pytest.param(
            {
                "pyproject.toml": f"[tool.ruff.format]\n{_DOUBLE}",
                "ruff.toml": f"[format]\n{_DOUBLE}",
                ".ruff.toml": f"[format]\n{_SINGLE}",
            },
            "name = 'kettle'\n",
            id="the-hidden-ruff.toml-wins-over-both",
        ),
        pytest.param({}, 'name = "kettle"\n', id="no-settings-file"),
    ],
)
def test_the_formatter_keeps_out_of_both_folders_and_to_the_project_s_settings(
    git_repo: Path, manifest: Manifest, settings: dict[str, str], written: str
) -> None:
    """The formatter started at the project's top. It reads `.ai/.ignore` too, and one settings file a
    Python file, the nearest above it."""
    for name, text in settings.items():
        _plant(git_repo, name, text)
    scaffold.scaffold(git_repo, manifest)
    unformatted = 'name="kettle"\n'
    kept = [
        _plant(git_repo, f"{folder}/blue-kettle-results/count.py", unformatted)
        for folder in _SEARCHED
    ]
    formatted = [
        _plant(git_repo, relative, unformatted)
        for relative in ("src/count.py", ".ai/tools/count.py")
    ]
    _format(git_repo)

    now = {name: (git_repo / name).read_text(encoding="utf-8") for name in kept}
    assert now == dict.fromkeys(kept, unformatted)
    now = {name: (git_repo / name).read_text(encoding="utf-8") for name in formatted}
    assert now == dict.fromkeys(formatted, written)


@pytest.mark.parametrize(
    "before",
    [
        None,
        '[project]\nname = "kettle"\n',
        '[build-system]\nrequires = ["hatchling"]\n',
    ],
    ids=["no-pyproject.toml", "a-project-table", "only-a-build-system"],
)
def test_settings_that_the_project_adds_later_reach_the_python_files_in_ai(
    git_repo: Path, manifest: Manifest, before: str | None
) -> None:
    """A `pyproject.toml` without a word on ruff is named at once. In a project that has none, somebody
    takes the "# " off the line, as the file says, once there is one."""
    if before is not None:
        _plant(git_repo, "pyproject.toml", before)
    scaffold.scaffold(git_repo, manifest)
    copy = git_repo / _FORMATTER_SETTINGS
    text = copy.read_text(encoding="utf-8")
    assert text.count("\n# extend = ") == (before is None)
    _plant(git_repo, _FORMATTER_SETTINGS, text.replace("\n# extend = ", "\nextend = "))
    later = f"{before or ''}[tool.ruff.format]\n{_SINGLE}"
    _plant(git_repo, "pyproject.toml", later)
    file = _plant(git_repo, ".ai/tools/count.py", 'name="kettle"\n')

    _format(git_repo)

    assert (git_repo / file).read_text(encoding="utf-8") == "name = 'kettle'\n"


def test_a_folder_that_the_project_shuts_to_the_formatter_stays_shut_in_ai(
    git_repo: Path,
) -> None:
    """The settings file in `.ai/` adds its two folders to the project's own list. This case goes in
    through the command."""
    _plant(git_repo, "pyproject.toml", '[tool.ruff]\nexclude = ["vendored"]\n')
    assert main(["scaffold", str(git_repo)]) == 0
    unformatted = 'name="kettle"\n'
    kept = _plant(git_repo, ".ai/tools/vendored/count.py", unformatted)
    formatted = _plant(git_repo, ".ai/tools/count.py", unformatted)

    _format(git_repo)

    assert (git_repo / kept).read_text(encoding="utf-8") == unformatted
    assert (git_repo / formatted).read_text(encoding="utf-8") == 'name = "kettle"\n'


@pytest.mark.parametrize("relative", [_SEARCH_RULES, _FORMATTER_SETTINGS])
def test_an_edited_copy_of_either_file_is_the_project_s(
    tmp_path: Path, manifest: Manifest, relative: str
) -> None:
    """A project adds its own folders with people's data to the one and names its own settings in
    the other, so no refresh may write over them. A project that lacks a file gets it."""
    scaffold.scaffold(tmp_path, manifest)
    copy = tmp_path / relative
    seeded = copy.read_bytes()
    edited = seeded + b"# a line of the project\n"
    copy.write_bytes(edited)

    for force in (False, True):
        report = scaffold.scaffold(tmp_path, manifest, force=force)
        assert report.by_action("skipped-seed") == [relative]
        assert copy.read_bytes() == edited

    copy.unlink()
    assert scaffold.scaffold(tmp_path, manifest).by_action("seeded") == [relative]
    assert copy.read_bytes() == seeded


def test_the_scaffold_writes_no_other_ignore_file(
    tmp_path: Path, manifest: Manifest
) -> None:
    root_ignore = tmp_path / ".gitignore"
    project_rules = b"node_modules/\r\n# the project's own rules, CRLF and all\r\n"
    root_ignore.write_bytes(project_rules)

    for _ in range(2):
        report = scaffold.scaffold(tmp_path, manifest)
        assert root_ignore.read_bytes() == project_rules
        assert _ignore_files([r.relative for r in report.results]) == sorted(
            [_SEARCH_RULES, *(f"{folder}/.gitignore" for folder in _LOCAL_ONLY)]
        )


def _scaffold_section() -> str:
    """kit-setup's `### Scaffold` section, whitespace folded, or a loud failure."""
    text = _SKILL_MD.read_text(encoding="utf-8")
    start = text.find("\n### Scaffold\n")
    assert start != -1, "kit-setup SKILL.md has no '### Scaffold' heading"
    end = text.find("\n## ", start + 1)
    assert end != -1, "the '### Scaffold' section of kit-setup SKILL.md has no end"
    return " ".join(text[start:end].split())


def test_kit_setup_names_the_local_only_folders_and_no_other_ignore_file() -> None:
    section = _scaffold_section()
    missing = [folder for folder in _LOCAL_ONLY if f"`{folder}/`" not in section]
    assert not missing, f"kit-setup's Scaffold section does not name {missing}"
    assert "self-ignoring `.gitignore`" in section
    assert "`*`" in section and "`!.gitignore`" in section
    # Qualified where the claim is made: where the project's own rules already ignore a
    # folder, git ignores the seeded file in it as well.
    qualified = (
        "but not that file, unless the project's own ignore rules already cover "
        "the folder"
    )
    assert qualified in section, "the Scaffold section says git never ignores the file"
    assert "edits no other ignore file" in section
    # That phrase alone can stand next to a sentence saying the root file is edited.
    assert "root `.gitignore` stays exactly as it was" in section, (
        "the Scaffold section no longer says the root .gitignore is left as it was"
    )
