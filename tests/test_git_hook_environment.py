"""A script that is asked about one repository answers for that one when a git hook starts it.

Git hands a hook variables that name the repository being committed to, and they win over the
folder git runs in, `git -C` included. A script or command that passes them on then reads the
hook's repository and gives its answer for the project it was asked about: a drained lesson reads
as uncommitted, and a ledger that git tracks reads as ignored and is written.

Each case here runs the shipped script as a process, from a real `pre-commit` hook of another
repository, and compares it with the same run outside a hook. Git makes the two kinds of hook:

- `git commit -a` in a main worktree sets `GIT_INDEX_FILE` to an absolute path;
- a commit in a linked worktree sets `GIT_DIR` too.

A folder whose git folder only `GIT_DIR` names cannot be told from such a hook, so its answer
changes, and the tests at the end hold that the text then says the variable is not used. For
`check_report.py` and the share no such folder is a repository, with the variable or without.

`cite-check`, `lint body`, `lint instructions`, `publish-check` and `review_weight.py` have tests
of their own for this, each beside the rest of its command's.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_usage_ledger import (  # the usage runs' aggregate and session store
    _append_argv,  # pyright: ignore[reportPrivateUsage]
    _one_session,  # pyright: ignore[reportPrivateUsage]
    _store,  # pyright: ignore[reportPrivateUsage]
    _stored,  # pyright: ignore[reportPrivateUsage]
)

_CORE_SKILLS = Path(__file__).resolve().parents[1] / "plugins" / "core" / "skills"
_FLOW_SCRIPTS = (
    _CORE_SKILLS.parents[1] / "operations" / "skills" / "flow-mapping" / "scripts"
)
_LEARNING_SKILLS = (
    Path(__file__).resolve().parents[1] / "plugins" / "learning" / "skills"
)
_RETROSPECTIVE = _LEARNING_SKILLS / "session-retrospective" / "scripts"
_CLEAN_UP = _CORE_SKILLS.parents[1] / "orchestration/skills/initiative-cleanup/scripts"
_TIMEOUT_SECONDS = 120
_DATE = "2031-02-20"
_LESSON = "# Learnings\n\n## Pitfalls\n\n### [2031-02-19] {title}\n- **Entity**: none\n"
_NOT_USED = "GIT_DIR is set and is not used"
# What git may set for a hook to name a repository, which a run of this suite inside one inherits.
_NAMES_A_REPOSITORY = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
# Where each of them points in the repository it names.
_AT: dict[str, str] = dict(
    zip(_NAMES_A_REPOSITORY, (".git", ".", ".git", ".git/index"), strict=True)
)


def _environment(host: Path, **more: str) -> dict[str, str]:
    """This process's environment without a repository named in it, with a home and a git
    configuration of the test's own: a global ignore file could hide what a case plants."""
    kept = {k: v for k, v in os.environ.items() if k not in _NAMES_A_REPOSITORY}
    host.mkdir(exist_ok=True)
    config = host / "gitconfig"
    excludes = host / "no-excludes"
    excludes.write_text("", encoding="utf-8")
    config.write_text(
        f"[core]\n\texcludesFile = {excludes.as_posix()}\n\tautocrlf = false\n"
        "[user]\n\tname = fixture\n\temail = fixture@example.invalid\n"
        "[commit]\n\tgpgsign = false\n",
        encoding="utf-8",
        newline="\n",
    )
    own = {
        "HOME": str(host),
        "USERPROFILE": str(host),
        "CLAUDE_CONFIG_DIR": str(host / "claude"),
        "GIT_CONFIG_GLOBAL": str(config),
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return {**kept, **own, **more}


def _git(folder: Path, env: Mapping[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout.strip()


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


@dataclass(frozen=True)
class _Case:
    """One run: what it needs in the repository it is asked about, its command there, and what the
    right answer says. `tracked` is committed, `forced` is added to the index past an ignore rule,
    `excluded` is a rule of the repository's own `info/exclude`, which no other one reads."""

    tracked: Mapping[str, str]
    command: Callable[[Path], list[str]]
    says: str
    forced: Mapping[str, str] | None = None
    excluded: str = ""


def _script(folder: Path, name: str, *args: str) -> list[str]:
    return [str(folder / name), *args]


def _lessons(root: Path) -> list[str]:
    return ["-m", "lemmi_ai_kit", "usage", "lessons", "--project", str(root)]


def _note_list(root: Path) -> list[str]:
    options = ("--since", "2031-01-01", "--hook-build", "20310101000000", "--list")
    return _script(
        _RETROSPECTIVE, "memory_routing_join.py", *options, str(root / "notes.tsv")
    )


_CASES: dict[str, _Case] = {
    "buffer_table": _Case(
        {".ai/learnings.md": _LESSON.format(title="Asked about")},
        lambda root: _script(
            _LEARNING_SKILLS / "learning-consolidator" / "scripts",
            "buffer_table.py",
            *("--project", str(root), "--today", _DATE),
        ),
        "committed: 1 yes, 0 no, 0 unknown",
    ),
    "audit_cleanup_targets, code": _Case(
        {"src/run.py": "b = 1\n"},
        lambda root: _script(
            _CLEAN_UP, "audit_cleanup_targets.py", "evidence", "--symbol", "a = 2"
        ),
        "verdict : ABSENT",
    ),
    "audit_cleanup_targets, a reader": _Case(
        {".specs/late/spec.md": "x\n", "src/run.py": "# see .specs/late/spec.md\n"},
        lambda root: _script(
            _CLEAN_UP, "audit_cleanup_targets.py", "refs", "--target", ".specs/late"
        ),
        "live inbound references : 1",
    ),
    "check_report": _Case(
        {
            ".ai/ai-changelog.md": f"# Log\n\n## {_DATE}\n\n### A session retrospective\n",
            f".ai/retrospectives/{_DATE}-retrospective.md": "# Report\n",
        },
        lambda root: _script(
            _RETROSPECTIVE,
            "check_report.py",
            *("--check", "durability", "--proposals-only", "--report"),
            str(root / ".ai" / "retrospectives" / f"{_DATE}-retrospective.md"),
        ),
        "0 finding(s) -- checks that ran: durability",
    ),
    "memory_routing_join, an ignored list": _Case(
        {},
        _note_list,
        "holds no projects folder",
        excluded="notes.tsv",
    ),
    "memory_routing_join, a tracked list": _Case(
        {".gitignore": "notes.tsv\n"},
        _note_list,
        "inside a repository that does not ignore it",
        forced={"notes.tsv": "row\n"},
    ),
    "validate_register": _Case(
        {"tasks/late.md": "x\n", "register.md": "See `tasks/late.md`.\n"},
        lambda root: _script(
            _FLOW_SCRIPTS,
            "validate_register.py",
            *("--project-root", str(root), "--check", "citation", "register.md"),
        ),
        "exit 0",
    ),
    "verify_no_code_change": _Case(
        {"a.py": "a = 1\n"},
        lambda root: _script(_FLOW_SCRIPTS, "verify_no_code_change.py", "HEAD", "a.py"),
        "identical=1  changed=0  missing=0",
    ),
    "usage ledger, ignored": _Case(
        {".ai/learnings.md": _LESSON.format(title="Asked about")},
        _lessons,
        "usage lessons: recorded 1, already recorded 0",
        excluded=".ai/usage/",
    ),
    "usage ledger, tracked": _Case(
        {
            ".ai/learnings.md": _LESSON.format(title="Asked about"),
            ".gitignore": ".ai/usage/\n",
        },
        _lessons,
        "git already tracks .ai/usage/ledger.jsonl",
        forced={".ai/usage/ledger.jsonl": ""},
    ),
    "usage share": _Case(
        {
            ".ai/learnings.md": _LESSON.format(title="Asked about"),
            ".gitignore": ".ai/usage/\n",
            ".ai/kit-usage.toml": "share = true\n",
        },
        _lessons,
        "git ignores the new file",
        excluded=".ai/team-usage/",
    ),
}


def _asked(root: Path, env: Mapping[str, str], case: _Case) -> Path:
    """The repository the run is asked about, as the case describes it."""
    root.mkdir(parents=True)
    _git(root, env, "init", "-q")
    for relative, text in case.tracked.items():
        _write(root, relative, text)
    _git(root, env, "add", "-A")
    _git(root, env, "commit", "-q", "--allow-empty", "-m", "the project")
    for relative, text in (case.forced or {}).items():
        _write(root, relative, text)
        _git(root, env, "add", "-f", "--", relative)
    if case.excluded:
        _write(root, ".git/info/exclude", f"{case.excluded}\n")
    return root


def _stranger(root: Path, env: Mapping[str, str]) -> Path:
    """Another repository, which holds other text at the paths the cases ask about."""
    root.mkdir(parents=True)
    _git(root, env, "init", "-q")
    _write(root, "a.py", "a = 2\n")
    _write(root, ".ai/learnings.md", _LESSON.format(title="A stranger's"))
    _write(root, ".ai/ai-changelog.md", "# Log\n")
    _git(root, env, "add", "-A")
    _git(root, env, "commit", "-q", "-m", "the stranger")
    return root


def _run(
    case: _Case, root: Path, env: Mapping[str, str], at: Path | None = None
) -> str:
    """What the case's run prints from its own project, or from the folder `at`, then its exit
    code."""
    done = subprocess.run(
        [sys.executable, "-B", *case.command(root)],
        cwd=at or root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    return f"{done.stdout}exit {done.returncode}\n"


def _hook_lines(case: _Case, root: Path, said: Path) -> list[str]:
    """The same run as shell lines, its output and exit code in `said`."""
    argv = " ".join(
        f"'{Path(part).as_posix() if os.path.isabs(part) else part}'"
        for part in (sys.executable, "-B", *case.command(root))
    )
    return [
        f"cd '{root.as_posix()}' || exit 1",
        f"{argv} > '{said.as_posix()}' 2>&1",
        f"echo \"exit $?\" >> '{said.as_posix()}'",
    ]


def _commit_with_hook(
    top: Path, env: Mapping[str, str], form: str, hook_lines: list[str]
) -> list[str]:
    """Commit in the stranger so that its `pre-commit` hook runs the lines. Returns the names of
    the variables in `_NAMES_A_REPOSITORY` that git set for the hook. The hook ends at once when it
    is started again: a probe that commits into the stranger starts it from inside itself, for ever."""
    given = top.parent / "given.txt"
    hook = top.parent / "hooks" / "pre-commit"
    names = " ".join(_NAMES_A_REPOSITORY)
    text = [
        "#!/bin/sh",
        f"[ -e '{given.as_posix()}' ] && exit 0",
        f"for name in {names}; do",
        f'  eval "[ -n \\"\\${{$name:-}}\\" ]" && echo "$name" >> \'{given.as_posix()}\'',
        "done",
        *hook_lines,
        "exit 0",
    ]
    _write(hook.parent, hook.name, "\n".join(text) + "\n")
    hook.chmod(0o755)
    folder = top
    if form == "linked worktree":
        folder = top.parent / "linked"
        _git(top, env, "worktree", "add", "-q", "-b", "linked", str(folder))
    _write(folder, "a.py", "a = 3\n")
    # In the stranger's own settings: `git -c` would reach every git that the hook starts.
    _git(top, env, "config", "core.hooksPath", hook.parent.as_posix())
    _git(folder, env, "commit", "-q", "-a", "-m", "run the hook")
    return given.read_text(encoding="utf-8").split()


_FORMS = {
    "commit -a": ["GIT_INDEX_FILE"],
    "linked worktree": ["GIT_DIR", "GIT_INDEX_FILE"],
}


@pytest.mark.parametrize("form", list(_FORMS))
@pytest.mark.parametrize("name", list(_CASES))
def test_a_hook_of_another_repository_changes_no_answer(
    tmp_path: Path, name: str, form: str
) -> None:
    """The run in the hook prints what the run outside one prints, and that is the right answer
    for the project it is asked about. A refusal may add that the hook's `GIT_DIR` is not used."""
    case = _CASES[name]
    env = _environment(tmp_path / "host")
    alone = _asked(tmp_path / "alone" / "asked", env, case)
    outside = _run(case, alone, env)
    assert case.says in outside, outside

    asked = _asked(tmp_path / "hooked" / "asked", env, case)
    said = tmp_path / "said.txt"
    stranger = _stranger(tmp_path / "other" / "stranger", env)
    given = _commit_with_hook(stranger, env, form, _hook_lines(case, asked, said))

    assert given == _FORMS[form], "git set other variables than this form is here for"
    inside = said.read_text(encoding="utf-8").replace(
        str(asked.parent), str(alone.parent)
    )
    if "GIT_DIR" in given:
        inside = inside.replace(f"; {_NOT_USED}", "")
    assert inside == outside


@pytest.mark.parametrize("name", list(_CASES))
def test_no_variable_that_names_another_repository_changes_an_answer(
    tmp_path: Path, name: str
) -> None:
    """Each variable alone, naming the stranger: the two kinds of hook above set only two of the
    four, and the others are as wrong when a caller sets them. A run may leave a record behind, so
    each has a project of its own. `GIT_WORK_TREE` alone changes nothing for `check_report`,
    `validate_register` and `verify_no_code_change`: their git reads a commit, never a work tree."""
    case = _CASES[name]
    env = _environment(tmp_path / "host")
    stranger = _stranger(tmp_path / "other" / "stranger", env)
    alone = _asked(tmp_path / "alone" / "asked", env, case)
    outside = _run(case, alone, env)
    assert case.says in outside, outside

    for variable in _NAMES_A_REPOSITORY:
        asked = _asked(tmp_path / variable / "asked", env, case)
        told = _run(case, asked, {**env, variable: str(stranger / _AT[variable])})
        told = told.replace(str(asked.parent), str(alone.parent))
        assert told.replace(f"; {_NOT_USED}", "") == outside, variable


@pytest.mark.parametrize("name", ["buffer_table", "validate_register"])
def test_a_project_below_the_top_is_judged_right_in_its_own_repositorys_hook(
    tmp_path: Path, name: str
) -> None:
    """No other repository is needed: with the `GIT_DIR` of a linked worktree git takes the folder it
    runs in for the top, so every path of a project below the top was looked up in the wrong place."""
    case = _CASES[name]
    env = _environment(tmp_path / "host")
    top = tmp_path / "own" / "top"
    top.mkdir(parents=True)
    _git(top, env, "init", "-q")
    _write(top, "a.py", "a = 1\n")
    for relative, text in case.tracked.items():
        _write(top, f"proj/{relative}", text)
    _git(top, env, "add", "-A")
    _git(top, env, "commit", "-q", "-m", "the project")
    project = top.parent / "linked" / "proj"
    said = tmp_path / "said.txt"

    given = _commit_with_hook(
        top, env, "linked worktree", _hook_lines(case, project, said)
    )

    assert given == _FORMS["linked worktree"]
    inside = said.read_text(encoding="utf-8")
    assert inside == _run(case, project, env)
    assert case.says in inside, inside


# The review script reads the working tree, so a file is changed after the project's commit.
_REVIEW = _Case(
    {
        "AGENTS.md": "# A\n\n## Commands\n\n```bash\nruff check .\n```\n",
        "a.py": "def alpha(x):\n    return x\n",
        "src/user.py": "alpha(1)\n",
    },
    lambda root: _script(
        _CORE_SKILLS / "post-task-review" / "scripts", "review_core.py"
    ),
    "\nM\ta.py\n",
)
# Each of these alone changed the script's answer: what it names in the stranger, or a value.
_REVIEW_VARIABLES = {
    **_AT,
    "GIT_OBJECT_DIRECTORY": ".git/objects",
    "GIT_SHALLOW_FILE": ".git/HEAD",
    "GIT_LITERAL_PATHSPECS": "",
    "GIT_GLOB_PATHSPECS": "",
    "GIT_NOGLOB_PATHSPECS": "",
}


def _review_outside_a_hook(root: Path, env: Mapping[str, str]) -> str:
    """What the script says of the project at `root`, which is made here with one changed file."""
    _asked(root, env, _REVIEW)
    _write(root, "a.py", "def alpha(x, y):\n    return x\n")
    outside = _run(_REVIEW, root, env)
    for said in (_REVIEW.says, "\n  UNKNOWN\tsrc/user.py\t1 hit(s)\n", "\nexit 0\n"):
        assert said in outside, outside
    return outside


@pytest.mark.parametrize("form", list(_FORMS))
def test_a_review_in_a_hook_of_another_repository_reads_its_own(
    tmp_path: Path, form: str
) -> None:
    env = _environment(tmp_path / "host")
    root = tmp_path / "asked"
    outside = _review_outside_a_hook(root, env)
    said = tmp_path / "said.txt"
    stranger = _stranger(tmp_path / "other" / "stranger", env)
    given = _commit_with_hook(stranger, env, form, _hook_lines(_REVIEW, root, said))
    assert given == _FORMS[form]
    inside = said.read_text(encoding="utf-8")
    assert (f"; {_NOT_USED}" in inside.split("\n")[0]) == ("GIT_DIR" in given), inside
    assert inside.replace(f"; {_NOT_USED}", "") == outside


@pytest.mark.parametrize("variable", list(_REVIEW_VARIABLES))
def test_no_variable_alone_changes_what_a_review_reads(
    tmp_path: Path, variable: str
) -> None:
    env = _environment(tmp_path / "host")
    root = tmp_path / "asked"
    outside = _review_outside_a_hook(root, env)
    stranger = _stranger(tmp_path / "other" / "stranger", env)
    at = _REVIEW_VARIABLES[variable]
    told = _run(_REVIEW, root, {**env, variable: str(stranger / at) if at else "1"})
    assert told.replace(f"; {_NOT_USED}", "") == outside


@pytest.mark.parametrize("form", list(_FORMS))
def test_a_review_in_its_own_repositorys_hook_reads_the_whole_working_tree(
    tmp_path: Path, form: str
) -> None:
    """Started below the top: with a linked worktree's `GIT_DIR` git takes that folder for the top.
    The other form is the control: a commit with an index of its own, `index.lock`."""
    env = _environment(tmp_path / "host")
    top = _asked(tmp_path / "own" / "top", env, _REVIEW)
    folder = top if form == "commit -a" else top.parent / "linked"
    said = tmp_path / "said.txt"
    lines = _hook_lines(_REVIEW, folder / "src", said)
    assert _commit_with_hook(top, env, form, lines) == _FORMS[form]
    inside = said.read_text(encoding="utf-8")
    assert _REVIEW.says in inside and "\nexit 0\n" in inside, inside
    assert "changed: 1 (1 tracked, 0 untracked) of 3 tracked and 0 untracked" in inside


@pytest.mark.parametrize("around", ["no repository", "a repository with no commit"])
def test_a_review_that_cannot_start_says_that_git_dir_is_not_used(
    tmp_path: Path, around: str
) -> None:
    """Only `GIT_DIR` names the project's git folder. The control is the run without it."""
    env = _environment(tmp_path / "host", GIT_CEILING_DIRECTORIES=str(tmp_path))
    root = _asked(tmp_path / "around" / "asked", env, _REVIEW)
    (root / ".git").rename(tmp_path / "apart.git")
    if around != "no repository":
        _git(root.parent, env, "init", "-q")
    without = _run(_REVIEW, root, env)
    told = _run(_REVIEW, root, {**env, "GIT_DIR": str(tmp_path / "apart.git")})
    assert _NOT_USED not in without and "\nexit 2\n" in without, without
    assert told.count(f"; {_NOT_USED}\n") == 1, told
    assert told.replace(f"; {_NOT_USED}", "") == without


def test_a_review_keeps_the_configuration_given_in_the_environment(
    tmp_path: Path,
) -> None:
    """A container may mark its checkout as safe that way; here it names a global ignore file."""
    env = _environment(tmp_path / "host")
    root = tmp_path / "asked"
    _review_outside_a_hook(root, env)
    _write(root, "run.log", "x\n")
    _write(tmp_path, "rules", "*.log\n")
    assert "\n?\trun.log\n" in _run(_REVIEW, root, env), "control: not ignored"
    given = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.excludesFile",
        "GIT_CONFIG_VALUE_0": (tmp_path / "rules").as_posix(),
    }
    assert "run.log" not in _run(_REVIEW, root, {**env, **given})


def _probe(tmp_path: Path) -> Path:
    """A program that opens the flow validators' probe project and prints whether it is a
    repository."""
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import subprocess, sys\n"
        f"sys.path.insert(0, {str(_FLOW_SCRIPTS)!r})\n"
        "import flow_support\n"
        "with flow_support.probe_project() as project:\n"
        "    print((project / '.git').is_dir())\n",
        encoding="utf-8",
    )
    return probe


@pytest.mark.parametrize("variable", _NAMES_A_REPOSITORY)
def test_no_variable_alone_leads_a_probe_project_astray(
    tmp_path: Path, variable: str
) -> None:
    """The probe project is the one place where the flow scripts write with git, so here the work
    tree counts too: with it passed on, `git init` refuses to run and no probe is made. With the
    common folder passed on, the probe's objects land in the other repository, whose HEAD and
    status show nothing of it, so the files in its git folder are compared."""
    env = _environment(tmp_path / "host")
    stranger = _stranger(tmp_path / "other" / "stranger", env)
    before = _git(stranger, env, "status", "--porcelain", "--branch")
    head = _git(stranger, env, "rev-parse", "HEAD")
    held = sorted((stranger / ".git").rglob("*"))

    done = subprocess.run(
        [sys.executable, "-B", str(_probe(tmp_path))],
        cwd=tmp_path,
        env={**env, variable: str(stranger / _AT[variable])},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )

    assert (done.returncode, done.stdout.split()) == (0, ["True"]), done.stdout
    assert sorted((stranger / ".git").rglob("*")) == held
    assert _git(stranger, env, "status", "--porcelain", "--branch") == before
    assert _git(stranger, env, "rev-parse", "HEAD") == head


@pytest.mark.parametrize("form", list(_FORMS))
def test_a_probe_project_leaves_the_repository_of_the_hook_alone(
    tmp_path: Path, form: str
) -> None:
    """The flow validators run their probes in a throwaway repository, which they fill with
    `git init`, `git add` and `git commit`. With the hook's variables passed on, those three wrote
    into the repository of the hook: its index, or a commit on its branch."""
    env = _environment(tmp_path / "host")
    stranger = _stranger(tmp_path / "other" / "stranger", env)
    said = tmp_path / "said.txt"
    probe = _probe(tmp_path)
    python = Path(sys.executable).as_posix()

    given = _commit_with_hook(
        stranger,
        env,
        form,
        [f"'{python}' -B '{probe.as_posix()}' > '{said.as_posix()}' 2>&1"],
    )

    assert given == _FORMS[form]
    branch = "linked" if form == "linked worktree" else "HEAD"
    subjects = _git(stranger, env, "log", "--format=%s", branch).splitlines()
    assert subjects == ["run the hook", "the stranger"]
    changed = _git(stranger, env, "show", "--format=", "--name-only", branch)
    assert changed.splitlines() == ["a.py"]
    assert said.read_text(encoding="utf-8").split() == ["True"]


@pytest.mark.parametrize(
    "name",
    [
        "buffer_table",
        "memory_routing_join, an ignored list",
        "validate_register",
        "verify_no_code_change",
        "usage ledger, ignored",
    ],
)
def test_an_answer_that_leaves_out_git_dir_says_so(tmp_path: Path, name: str) -> None:
    """The project's own git folder stands apart and only `GIT_DIR` names it, inside another
    checkout: that one answers, and the text says that the variable is not used. The controls are
    the same folder without the variable, and with a `.git` file that names its git folder, where
    the answer is the project's own and says nothing of it."""
    case = _CASES[name]
    env = _environment(tmp_path / "host")
    around = tmp_path / "around"
    around.mkdir()
    _git(around, env, "init", "-q")
    root = _asked(around / "asked", env, case)
    apart = tmp_path / "apart.git"
    (root / ".git").rename(apart)
    named = {**env, "GIT_DIR": str(apart), "GIT_WORK_TREE": str(root)}

    without = _run(case, root, env)
    told = _run(case, root, named)
    (root / ".git").write_text(f"gitdir: {apart.as_posix()}\n", encoding="utf-8")
    own = _run(case, root, named)

    assert case.says not in without and _NOT_USED not in without, without
    assert _NOT_USED in told, told
    assert told.replace(f"; {_NOT_USED}", "") == without
    assert case.says in own and _NOT_USED not in own, own


def test_a_refusal_for_a_bare_git_folder_names_the_git_dir_that_is_not_used(
    tmp_path: Path,
) -> None:
    """A git folder kept apart is mostly a bare one. With `GIT_DIR` and `GIT_WORK_TREE` git took the
    folder for a work tree; read through its `.git` file alone it is none, git gives no answer, and
    the refusals of the ledger and of the share, which has a record to copy from an earlier run,
    each name the variable. The control is the same run without the variables."""
    case = _CASES["usage share"]
    env = _environment(tmp_path / "host")
    root = _asked(tmp_path / "asked", env, case)
    assert case.says in _run(case, root, env)
    apart = tmp_path / "apart.git"
    (root / ".git").rename(apart)
    (root / ".git").write_text(f"gitdir: {apart.as_posix()}\n", encoding="utf-8")
    _git(apart, env, "config", "core.bare", "true")

    without = _run(case, root, env)
    told = _run(case, root, {**env, "GIT_DIR": str(apart), "GIT_WORK_TREE": str(root)})

    assert without.count("exited 128") == 2 and _NOT_USED not in without, without
    assert told.count(f"; {_NOT_USED}") == 2, told
    assert told.replace(f"; {_NOT_USED}", "") == without


# --- a yes that may be another repository's -----------------------------------------------------


def _kit(*args: str) -> Callable[[Path], list[str]]:
    return lambda root: ["-m", "lemmi_ai_kit", *args, "--project", str(root)]


_DRAIN = _LEARNING_SKILLS / "learning-consolidator" / "scripts" / "drain_audit.py"
_MARKET = {"name": "m", "plugins": [{"name": "core", "source": "./plugins/core"}]}
_PACK = json.dumps({"name": "core", "version": "1.0.0"})
# Each run that passes because the repository it asks holds what the case tracks. The drain audit
# takes the project from the folder of its own file, so the project holds a copy of it.
_PASSES: dict[str, _Case] = {
    "buffer_table": _CASES["buffer_table"],
    "validate_register": _CASES["validate_register"],
    "verify_no_code_change": _Case(
        {"a.py": "a = 1\n"},
        lambda root: _script(
            _FLOW_SCRIPTS, "verify_no_code_change.py", "HEAD", "./a.py"
        ),
        "identical=1  changed=0  missing=0",
    ),
    "drain_audit": _Case(
        {
            "tools/drain_audit.py": _DRAIN.read_text(encoding="utf-8"),
            ".ai/before.md": "### [2031-02-19] A lesson\n- **Finding**: `a_token_x`\n",
            "docs/home.md": "The rule names `a_token_x`.\n",
        },
        lambda root: _script(
            root / "tools", "drain_audit.py", ".ai/before.md", ":/the start"
        ),
        "CANDIDATE LOSS   : 0",
    ),
    "lint handoffs": _Case(
        {".ai/handoffs/README.md": "x\n"},
        _kit("lint", "handoffs", "--resolve-anchors"),
        "remotes 0, tags 1,",
    ),
    "lint instructions": _Case(
        {"AGENTS.md": "# Rules\n", ".codex/config.toml": "project_doc_max_bytes = 9\n"},
        _kit("lint", "instructions"),
        "from .codex/config.toml (tracked",
    ),
    "lint body": _Case(
        {"body.md": "It names nobody.\n"},
        _kit("lint", "body", "body.md", "--strict"),
        "names: checked 1 name from ",
    ),
    "cite-check": _Case(
        {"docs/a.md": "one\n", "doc.md": "See docs/a.md:1.\n"},
        _kit("cite-check", "doc.md", "--at", "HEAD"),
        "CITE-CHECK PASSED",
    ),
    "publish-check": _Case(
        {
            ".claude-plugin/marketplace.json": json.dumps(_MARKET),
            ".agents/plugins/marketplace.json": json.dumps(_MARKET),
            "plugins/core/.claude-plugin/plugin.json": _PACK,
            "plugins/core/.codex-plugin/plugin.json": _PACK,
        },
        lambda root: ["-m", "lemmi_ai_kit", "publish-check", "--repo", str(root)],
        "core: 1.0.0, set at ",
    ),
}


def _holding(top: Path, env: Mapping[str, str], case: _Case, below: str) -> Path:
    """A repository at `top` that holds what the case tracks in the folder `below`, which it
    returns, with a tag and a list of names for `lint body`."""
    top.mkdir(parents=True)
    _git(top, env, "init", "-q")
    _git(top, env, "commit", "-q", "--allow-empty", "-m", "the start")
    _write(top, "a.py", "a = 1\n")
    for relative, text in case.tracked.items():
        _write(top, f"{below}/{relative}", text)
    _git(top, env, "add", "-A", "-f")
    _git(top, env, "commit", "-q", "-m", "the project")
    _git(top, env, "tag", "kept")
    _write(top, ".git/info/pr-body-deny-list", "A Name\n")
    return top / below


@pytest.mark.parametrize("name", list(_PASSES))
def test_a_yes_of_the_repository_around_the_project_names_the_git_dir(
    tmp_path: Path, name: str
) -> None:
    """The project holds no commit, and only `GIT_DIR` names its git folder. The checkout around it
    holds the same files, so the answer is that one's yes, and it says that the variable is not
    used: each of these passed without a word. The controls are the same run without the variable,
    and the project's own answer, through a `.git` file, which is no yes."""
    case = _PASSES[name]
    env = _environment(tmp_path / "host")
    root = _holding(tmp_path / "around", env, case, "asked")
    _git(root, env, "init", "-q")
    apart = tmp_path / "apart.git"
    (root / ".git").rename(apart)

    without = _run(case, root, env)
    told = _run(case, root, {**env, "GIT_DIR": str(apart), "GIT_WORK_TREE": str(root)})
    nowhere = _run(case, root, {**env, "GIT_DIR": str(tmp_path / "nowhere")})
    (root / ".git").write_text(f"gitdir: {apart.as_posix()}\n", encoding="utf-8")
    own = _run(case, root, env)

    assert case.says in without and _NOT_USED not in without, without
    assert case.says in told and _NOT_USED in told, told
    assert nowhere == told
    expected = without.splitlines()
    lines = [line.replace(f"; {_NOT_USED}", "") for line in told.splitlines()]
    assert [line for line in lines if line in expected] == expected, told
    assert case.says not in own, own


@pytest.mark.parametrize("name", list(_PASSES))
def test_a_yes_in_a_hook_of_the_projects_own_repository_adds_nothing(
    tmp_path: Path, name: str
) -> None:
    """In an ordinary hook `GIT_DIR` names the very repository that answers, also for a project below
    its top and for a relative value, which counts from the folder the run starts in. There every
    answer is the one that the same run gives without the variable."""
    case = _PASSES[name]
    env = _environment(tmp_path / "host")
    top = tmp_path / "own" / "top"
    main = _holding(top, env, case, "proj")
    said, alone = tmp_path / "said.txt", tmp_path / "alone.txt"
    if {"--project", "--project-root", "--repo"} & {*case.command(main)}:
        relative = _run(case, main, {**env, "GIT_DIR": ".git"}, at=top)
        assert relative == _run(case, main, env, at=top)
        assert case.says in relative, relative
    project = top.parent / "linked" / "proj"

    both = [
        *_hook_lines(case, project, said),
        "unset GIT_DIR",
        *_hook_lines(case, project, alone),
    ]
    given = _commit_with_hook(top, env, "linked worktree", both)

    assert given == _FORMS["linked worktree"]
    inside = said.read_text(encoding="utf-8")
    assert inside == alone.read_text(encoding="utf-8")
    assert case.says in inside and _NOT_USED not in inside, inside


@pytest.mark.parametrize("name", list(_PASSES))
def test_a_relative_git_dir_that_counts_from_the_top_adds_nothing(
    tmp_path: Path, name: str
) -> None:
    """Git gives a hook `GIT_DIR=.git` where `core.worktree` is set, or where the commit named its
    folders so. Once the hook has gone into a subfolder the value names nothing from there, yet from
    the top it names the very repository that answers. The controls are a value that names no git
    folder from either place, and one that names another repository from the top: both are said."""
    case = _PASSES[name]
    env = _environment(tmp_path / "host")
    top = tmp_path / "own" / "top"
    main = _holding(top, env, case, "proj")
    _git(top, env, "init", "-q", "--bare", "other.git")

    alone = _run(case, main, env)
    told = _run(case, main, {**env, "GIT_DIR": ".git"})
    nowhere = _run(case, main, {**env, "GIT_DIR": "nowhere"})
    other = _run(case, main, {**env, "GIT_DIR": "other.git"})

    assert case.says in alone, alone
    assert told == alone
    assert _NOT_USED in nowhere, nowhere
    assert _NOT_USED in other, other


@pytest.mark.parametrize("name", list(_PASSES))
def test_a_yes_at_the_top_of_a_repository_adds_nothing(
    tmp_path: Path, name: str
) -> None:
    """A project with a git folder of its own answers for itself, whatever `GIT_DIR` names, so a
    hook of another repository changes no word of it."""
    case = _PASSES[name]
    env = _environment(tmp_path / "host")
    root = _holding(tmp_path / "asked", env, case, ".")
    stranger = _stranger(tmp_path / "stranger", env)

    alone = _run(case, root, env)

    assert case.says in alone, alone
    for given in (stranger / ".git", tmp_path / "nowhere"):
        assert _run(case, root, {**env, "GIT_DIR": str(given)}) == alone


# --- a usage write that another repository allowed ----------------------------------------------


def _usage_write(
    top: Path,
    env: Mapping[str, str],
    write: str,
    *,
    around: bool,
    apart: bool,
    empty_git: bool = False,
) -> str:
    """One `usage` run of kind `write` at a new project `top/asked` that holds a lesson and opts in
    to the share. With `around`, `top` is a checkout whose own rules ignore the project's ledger and
    not its team folder. With `apart`, the project's git folder stands elsewhere, only `GIT_DIR`
    names it, and its rules are the reverse. With `empty_git`, the project holds an empty `.git`
    folder, which git skips and the share takes for a repository. Returns what the run prints, the
    random name of the team file left out."""
    root = top / "asked"
    _write(root, ".ai/learnings.md", _LESSON.format(title="Asked about"))
    _write(root, ".ai/kit-usage.toml", "share = true\n")
    if around:
        _git(top, env, "init", "-q")
        _write(top, ".git/info/exclude", "asked/.ai/usage/\n")
    given = dict(env)
    if apart:
        folder = top.parent / f"{top.name}.git"
        _git(root, env, "init", "-q")
        (root / ".git").rename(folder)
        _write(folder, "info/exclude", ".ai/team-usage/\n")
        given |= {"GIT_DIR": str(folder), "GIT_WORK_TREE": str(root)}
    if empty_git:
        (root / ".git").mkdir()
    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    _stored(
        _store(Path(env["HOME"]), root), "11111111-2222-4333-8444-555555555555", today
    )
    aggregate = _one_session(top.parent / f"{top.name}-aggregate.json")
    window = ["--project", str(root), "--since", today, "--until", today]
    argv = {
        "append": _append_argv(aggregate, root),
        "lessons": _lessons(root)[2:],
        "sweep": ["usage", "sweep", *window],
    }[write]
    case = _Case({}, lambda _: ["-m", "lemmi_ai_kit", *argv], "")
    return re.sub(r"\.ai/team-usage/[^ ,]+", "<team file>", _run(case, root, given))


def _usage_environment(host: Path) -> dict[str, str]:
    env = _environment(host)
    # The sweep finds its transcripts in the session store under the test's own home.
    return {**env, "CLAUDE_CONFIG_DIR": str(host / ".claude")}


_LEDGER_WRITES = {
    "append": "usage: appended 1,",
    "lessons": "usage lessons: recorded 1,",
    "sweep": "usage sweep: .: sessions found 1 ",
}


@pytest.mark.parametrize(
    ("around", "empty_git"),
    [(True, False), (True, True), (False, False)],
    ids=["inside-a-checkout", "with-an-empty-git-folder", "in-no-checkout"],
)
@pytest.mark.parametrize("write", list(_LEDGER_WRITES))
def test_a_usage_write_beside_the_project_names_the_git_dir(
    tmp_path: Path, write: str, around: bool, empty_git: bool
) -> None:
    """The project's own git folder stands apart and only `GIT_DIR` names it. The ledger, and the
    share where a `.git` entry makes it run, are written as the checkout around allows, or as no
    checkout at all does, though the project's own rules may say the reverse: the line of each
    write says that the variable is not used. Each passed without a word. The control is the same
    run of a project that has no git folder of its own."""
    env = _usage_environment(tmp_path / "host")
    how = {"around": around, "empty_git": empty_git}

    told = _usage_write(tmp_path / "told", env, write, apart=True, **how)
    without = _usage_write(tmp_path / "without", env, write, apart=False, **how)

    assert _NOT_USED not in without and _LEDGER_WRITES[write] in without, without
    said = [line for line in told.splitlines() if _NOT_USED in line]
    assert len(said) == 1 + empty_git, told
    assert said[0].startswith(_LEDGER_WRITES[write]), told
    assert not empty_git or "wrote 1 record(s) to <team file>" in said[1], told
    assert told.replace(f"; {_NOT_USED}", "") == without


@pytest.mark.parametrize("write", list(_LEDGER_WRITES))
def test_a_usage_write_of_the_projects_own_repository_adds_nothing(
    tmp_path: Path, write: str
) -> None:
    """In a hook of the project's own repository `GIT_DIR` names the repository that answers, also
    for a project below its top, so no line of a write says anything of the variable."""
    env = _usage_environment(tmp_path / "host")
    top = tmp_path / "own"
    top.mkdir()
    _git(top, env, "init", "-q")
    _write(top, ".git/info/exclude", "asked/.ai/usage/\n")

    told = _usage_write(
        top,
        {**env, "GIT_DIR": str(top / ".git")},
        write,
        around=False,
        apart=False,
    )

    assert _LEDGER_WRITES[write] in told and _NOT_USED not in told, told
