"""Run the commands practice-inventory's references print around a local folder's copy, as printed.

The listing, copy and names-only reading of a local folder are one program, acquire_local.py,
whose own tests run the printed command (test_acquire_local.py). What stays here are the other
printed commands that touch a team's configuration or the temporary folder: the template filter
that rewrites a copy, the snapshot pin that lists its files' digests, the deletion of a copy a
stopped run left, the line that tells a whole repository clone from one a stop left unfinished, the
environment check, and the line that compares a resumed onboarding session's
folder with the one the run recorded (printed in prior-art-review's run-protocol.md, in this
pack); plus a check over every
printed line that no git command runs in a copy, in a local source, or on a local folder's
history. Each command is taken from the reference as printed (a fenced block found by its
first-line comment), only its placeholders are filled, and it is fired at planted cases.

One test reads every Markdown and Python file of the pack: each line that runs one of its
scripts with the kit's launcher must carry the wrapper the pack's README promises, the `cd`
into the skill's folder, the check that the folder holds that skill, `env -i` and `-I -S`. It
reads line by line, so a run split before its script's path can go unjudged: keep the wrapper,
the launcher and the path on one line.

The shell commands need a POSIX shell; those tests are skipped on Windows, where the reference
names Git Bash. The template filter runs under this interpreter everywhere.

Run from the kit's repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_source_kinds_commands.py"
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_SKILL = Path(__file__).resolve().parent.parent
_KINDS = _SKILL / "references" / "source-kinds.md"
_SURFACES = _SKILL / "references" / "host-surfaces.md"
_PROTOCOL = _SKILL / "references" / "area-protocol.md"
_SKILL_FILE = _SKILL / "SKILL.md"
# The workflow's run protocol, in this pack: its resume prints the onboarding folder's line.
_RUN_PROTOCOL = _SKILL.parent / "prior-art-review" / "references" / "run-protocol.md"
_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="the printed shell commands need a POSIX shell"
)
_FENCE = re.compile(r"^```sh\n(.*?)^```", re.MULTILINE | re.DOTALL)
_PROGRAM = re.compile(r"-c '(.*?)'", re.DOTALL)
# git run in a copy or in the source in place: `<tmp>/src/<name>` is a copy, `<source>` the
# source wherever it lies; the repository clone `<tmp>/src` itself is where git may run.
_GIT_IN_COPY = re.compile(r"\bgit\b[^|]*(<source>|<tmp>/src/)")
# git run on a local folder or its history: a local folder's history is never read, because it
# holds every committed settings and definition file whole.
_GIT_ON_LOCAL = re.compile(
    r"\bgit\b[^|]*(<harness folder>|<home folder>|<tmp>/history)"
)


def _fences(path: Path) -> dict[str, str]:
    """Each shell fence of a reference, keyed by its first line, a `# <name>` comment."""
    found: dict[str, str] = {}
    for body in _FENCE.findall(path.read_text(encoding="utf-8")):
        first, _, rest = body.partition("\n")
        if first.startswith("# "):
            found[first[2:].strip()] = rest
    return found


def _fence(name: str, path: Path = _KINDS) -> str:
    fences = _fences(path)
    assert name in fences, f"no fence named {name!r} in {path.name}: {sorted(fences)}"
    return fences[name]


def _program(name: str) -> str:
    """The Python program inside a fence's `python3 -I -S -B -c '...'`."""
    match = _PROGRAM.search(_fence(name))
    assert match is not None, f"no python3 -c program in the fence {name!r}"
    return match.group(1)


def _sh(script: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", "-c", script], cwd=cwd, capture_output=True, text=True, check=False
    )


def _python(
    program: str, cwd: Path, *arguments: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-B", "-c", program, *arguments],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _offending(pattern: re.Pattern[str]) -> list[str]:
    offending: list[str] = []
    for path in (_SKILL_FILE, _KINDS, _SURFACES, _PROTOCOL):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                offending.append(f"{path.name}:{number}: {line.strip()}")
    return offending


# --- what is never done to a copy or a local folder ---------------------------------------------


def test_no_printed_command_runs_git_in_a_copy_or_in_the_source() -> None:
    assert _GIT_IN_COPY.search(
        "git -C <source> grep -n max_bytes"
    )  # the check can fire
    assert _GIT_IN_COPY.search('git -C "<tmp>/src/team-harness" status')
    assert not _GIT_IN_COPY.search('git -C "<tmp>/src" log --oneline')
    assert _offending(_GIT_IN_COPY) == []


def test_no_printed_command_reads_a_local_folders_history() -> None:
    assert _GIT_ON_LOCAL.search(
        'git clone --no-local "<harness folder>" "<tmp>/history"'
    )  # the check can fire
    assert _GIT_ON_LOCAL.search('git -C "<tmp>/history" log --oneline')
    assert not _GIT_ON_LOCAL.search('git -C "<tmp>/src" log --oneline')
    assert _offending(_GIT_ON_LOCAL) == []


_DELETE = 'rm -rf "$R"'


def _deletion(recorded: str) -> str:
    """The printed deletion for one recorded path, as the reader fills it: single quotes, each `'`
    written `'\\''`."""
    script = _fence("delete a stopped copy")
    assert script.count(_DELETE) == 1, script
    return script.replace("<recorded copy>", recorded.replace("'", "'\\''"))


@_POSIX_ONLY
def test_the_stopped_copy_deletion_refuses_every_path_but_a_temporary_copy(
    tmp_path: Path,
) -> None:
    # The temporary area is reached through a link on every system, by a `mktemp` planted first
    # on PATH to simulate one that prints the area that way (macOS's prints `/var/...` for
    # `/private/var/...`): where the system's prints the real path (GNU on Linux), the rows of
    # the printed spelling below would repeat the rows of mktemp's and could not fail.
    real_area = tmp_path / "area"
    real_area.mkdir()
    (tmp_path / "area-link").symlink_to(real_area, target_is_directory=True)
    system_mktemp = shutil.which("mktemp", path="/usr/bin:/bin")
    assert system_mktemp is not None
    template = tmp_path / "area-link" / "tmp.XXXXXXXXXX"
    wrapper = f'#!/bin/sh\nexec "{system_mktemp}" "$@" "{template}"\n'
    _put(tmp_path / "bin" / "mktemp", wrapper).chmod(0o755)
    environment = {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "HOME": str(tmp_path)}
    made = Path(_run("/bin/sh", "mktemp -d", tmp_path, environment).stdout.strip())
    run = str(made)
    area = str(made.parent)
    # The spelling acquire_local.py prints in its `copy:` line: the temporary area's real path,
    # which a reader records.
    printed = str(made.resolve())
    assert made.is_dir() and area == str(template.parent), run
    assert not printed.startswith(area + "/"), (run, printed)
    # The workflow's layout: the copy is made inside the run's temp area, `mktemp -d
    # "<run tmp>/source.XXXXXX"`, and a scope's copy below that (`src/project`).
    (made / "source.abc" / "src" / "project").mkdir(parents=True)
    victim = tmp_path / "victim"
    (victim / "kept").mkdir(parents=True)
    (made / "link").symlink_to(victim, target_is_directory=True)
    shell_name = run + "/x'$(touch GFSHELL)'y"
    # Each plant and what decides it: deleted; refused by its text, before any `cd` (a `.` or
    # `..` part, an empty part, a trailing slash, a folder outside a `mktemp -d` folder); or
    # refused by the real-path comparison (a link on the way, a folder that is gone).
    deleted, by_text, by_real_path = (
        "WOULD DELETE",
        "left in place: not a temporary copy",
        "left in place: no such folder, or a link on its path",
    )
    try:
        plants = {
            run: deleted,
            run + "/source.abc": deleted,
            run + "/source.abc/src/project": deleted,
            printed: deleted,
            printed + "/source.abc": deleted,
            printed + "/source.abc/src/project": deleted,
            # The earlier plants: a traversal, a trailing slash, the area itself, a folder outside.
            run + "/..": by_text,
            run + "/x/../..": by_text,
            run + "/source.abc/..": by_text,
            run + "/source.abc/./src": by_text,
            run + "/.": by_text,
            run + "/": by_text,
            run + "//source.abc": by_text,
            area: by_text,
            area + "/": by_text,
            # Outside the temporary area: a folder named like one elsewhere, and a relative name.
            "/opt/prior-art-plant/tmp.abc": by_text,
            "tmp.abc": by_text,
            # The same refusals by the printed spelling.
            printed + "/..": by_text,
            printed + "/source.abc/../..": by_text,
            printed + "/": by_text,
            str(made.parent.resolve()): by_text,
            # A link on the way leads outside the temporary area: never followed.
            run + "/link": by_real_path,
            run + "/link/kept": by_real_path,
            run + "/missing": by_real_path,
            printed + "/link/kept": by_real_path,
            printed + "/missing": by_real_path,
            shell_name: by_real_path,
        }
        for shell in _shells():
            for recorded, expected in plants.items():
                script = _deletion(recorded).replace(_DELETE, f'echo "{deleted}"')
                done = _run(shell, script, tmp_path, environment)
                assert done.returncode == 0, (shell, recorded, done.stderr)
                assert done.stdout.splitlines()[0] == expected, (
                    shell,
                    recorded,
                    done.stdout,
                )
        assert not (tmp_path / "GFSHELL").exists()
        # The control for the quoting: the same name in double quotes runs its command.
        _sh(f'case "{shell_name}" in *) : ;; esac', tmp_path)
        assert (tmp_path / "GFSHELL").exists()
        # As printed, with its `rm`, on the path the acquisition prints: the nested copy goes, its
        # siblings and the link's target stay.
        (made / "sibling").mkdir()
        nested = _deletion(printed + "/source.abc/src/project")
        done = _run("/bin/sh", nested, tmp_path, environment)
        assert done.returncode == 0, done.stderr
        assert not (made / "source.abc" / "src" / "project").exists()
        assert (made / "sibling").is_dir() and (victim / "kept").is_dir()
        _run("/bin/sh", _deletion(run + "/link/kept"), tmp_path, environment)
        assert (victim / "kept").is_dir()
        done = _run("/bin/sh", _deletion(run), tmp_path, environment)
        assert not made.exists() and (victim / "kept").is_dir(), done.stdout
    finally:
        if made.exists():
            (made / "link").unlink(missing_ok=True)
            for folder in sorted(made.rglob("*"), reverse=True):
                folder.rmdir()
            made.rmdir()


@_POSIX_ONLY
def test_the_stopped_copy_deletion_stops_when_mktemp_names_no_temporary_area(
    tmp_path: Path,
) -> None:
    # A `mktemp` that fails, planted first on PATH to simulate the tool failing: `dirname` of its
    # empty output is `.`, and the session's folder must not stand in for the temporary area.
    tools = tmp_path / "bin"
    _put(tools / "mktemp", "#!/bin/sh\nexit 1\n").chmod(0o755)
    session = tmp_path / "session"
    (session / "tmp.abc").mkdir(parents=True)
    environment = {"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(tmp_path)}
    for shell in _shells():
        for recorded in (str(session.resolve() / "tmp.abc"), "./tmp.abc"):
            done = _run(shell, _deletion(recorded), session, environment)
            assert done.stdout.splitlines()[:1] == [
                "left in place: the temporary area cannot be read"
            ], (shell, recorded, done.stdout, done.stderr)
            assert (session / "tmp.abc").is_dir(), (shell, recorded)


def test_the_template_filter_rewrites_only_a_copy_inside_the_temporary_folder(
    tmp_path: Path,
) -> None:
    tmp = tmp_path / "t"
    template = _put(tmp_path / "template.md", "# Title\nKit line one.\nKit line two.\n")
    seeded = "# Title\nKit line one.\nA team line.\n<!-- lemmi-ai-kit:begin x -->\nKit line two.\n<!-- lemmi-ai-kit:end x -->\nKit line two.\n"
    copy = _put(tmp / "src" / "project" / "AGENTS.md", seeded)
    outside = _put(tmp_path / "team" / "AGENTS.md", seeded)
    program = _program("template lines")

    refused = _python(program, tmp_path, str(tmp), str(outside), str(template))
    done = _python(program, tmp_path, str(tmp), str(copy), str(template))

    assert refused.returncode != 0 and outside.read_text(encoding="utf-8") == seeded
    assert done.returncode == 0, done.stderr
    assert copy.read_text(encoding="utf-8") == (
        "A team line.\n<!-- lemmi-ai-kit:begin x -->\nKit line two.\n<!-- lemmi-ai-kit:end x -->\n"
    )
    assert "3 template lines left out, 4 kept" in done.stdout


def _digest_list(folder: Path) -> str:
    """The list the printed pin digests, made without the shell: each file's SHA-256 digest, two
    blanks and its path from `folder`, one a line, in the byte order of the paths."""
    files = {
        f"./{path.relative_to(folder).as_posix()}": path
        for path in folder.rglob("*")
        if path.is_file()
    }
    return "".join(
        f"{hashlib.sha256(files[name].read_bytes()).hexdigest()}  {name}\n"
        for name in sorted(files, key=os.fsencode)
    )


@_POSIX_ONLY
def test_the_snapshot_pin_keeps_its_list_in_the_run_folder_for_a_rescan(
    tmp_path: Path,
) -> None:
    """The list outlives the temporary folder, which the close deletes: two runs over a copy with one
    file changed between them leave two lists that differ in that file's line only. The pin is the
    digest of the list's content, so the folder that holds the list does not move it."""
    system = "/usr/bin:/bin"
    environment = {"PATH": system, "LANG": "en_US.UTF-8"}
    tmp = tmp_path / "a t"
    changed = tmp / "src" / "kit" / "skills" / "two words" / "SKILL.md"
    for name in ("README.md", "bindings.md", "skills/caf\u00e9/SKILL.md"):
        _put(tmp / "src" / "kit" / name, f"{name}\n")
    script = _fence("snapshot pin").replace("<tmp>", str(tmp))
    if shutil.which("shasum", path=system) is None:  # as the reference says for Linux
        script = script.replace("shasum -a 256", "sha256sum")
    for shell in _shells():
        lists: list[set[str]] = []
        for number in ("1", "2"):
            _put(changed, f"text {number}\n")
            run = tmp_path / "my runs" / Path(shell).name / number
            run.mkdir(parents=True)
            filled = script.replace("<run>", str(run))
            # Pinned twice into one folder: the second list replaces the first.
            _run(shell, filled, tmp_path, environment)
            done = _run(shell, filled, tmp_path, environment)
            assert done.returncode == 0, (shell, done)
            kept = run / "harness-files.sha256"
            assert kept.is_file(), (shell, "no list in the run folder")
            text = kept.read_text(encoding="utf-8")
            assert text == _digest_list(tmp / "src"), (shell, text)
            pin = hashlib.sha256(text.encode()).hexdigest()
            assert done.stdout.split()[0] == pin, (shell, done.stdout)
            lists.append(set(text.splitlines()))
        assert len(lists[0]) == len(lists[1]) == 4, (shell, lists)
        moved = {line.partition("  ")[2] for line in lists[0] ^ lists[1]}
        assert moved == {"./kit/skills/two words/SKILL.md"}, (shell, moved)
    assert [path.name for path in tmp.iterdir()] == ["src"]


# --- the session's environment and the names a printed line takes from the source -----------------


@_POSIX_ONLY
def test_the_environment_check_stops_on_a_folder_or_environment_of_the_source(
    tmp_path: Path,
) -> None:
    source = tmp_path / "team"
    venv = source / ".venv"
    marker = tmp_path / "ran.txt"
    # Programs a shell would take from the source's folder: the check itself runs none of them.
    for program in ("grep", "env", "uv", "git", "python3", "sed", "tr", "cat"):
        probe = _put(
            venv / "bin" / program, f'#!/bin/sh\necho {program} >> "{marker}"\n'
        )
        probe.chmod(0o755)
    other = tmp_path / "team-other" / ".venv"
    other.mkdir(parents=True)
    # A link to the folder that holds both: a venv made through it carries the link's spelling in
    # VIRTUAL_ENV and PATH, which neither spelling of the session's folder prints (gate re-fire V3).
    link = tmp_path / "link"
    link.symlink_to(tmp_path, target_is_directory=True)
    linked_venv, linked_other = link / "team" / ".venv", link / "team-other" / ".venv"
    system = "/usr/bin:/bin"
    cases: dict[str, tuple[dict[str, str], int]] = {
        "clean": ({"PATH": system}, 0),
        "a venv of the source on PATH": ({"PATH": f"{venv}/bin:{system}"}, 1),
        "the source itself on PATH": ({"PATH": f"{system}:{source}"}, 1),
        "an active venv of the source": ({"PATH": system, "VIRTUAL_ENV": str(venv)}, 1),
        "an active conda of the source": (
            {"PATH": system, "CONDA_PREFIX": str(venv)},
            1,
        ),
        "a venv of the source on PATH by a link": (
            {"PATH": f"{linked_venv}/bin:{system}"},
            1,
        ),
        "an active venv of the source by a link": (
            {"PATH": system, "VIRTUAL_ENV": str(linked_venv)},
            1,
        ),
        "an active conda of the source by a link": (
            {"PATH": system, "CONDA_PREFIX": str(linked_venv)},
            1,
        ),
        # The session runs in the source (onboarding): a relative entry, `.` and an empty entry
        # all name a folder of it.
        "a relative PATH entry into the source": ({"PATH": f".venv/bin:{system}"}, 1),
        "the current folder on PATH as .": ({"PATH": f".:{system}"}, 1),
        "the current folder on PATH as an empty entry": ({"PATH": f"{system}:"}, 1),
        # Controls: a sibling folder whose name starts with the source's is not the source, by
        # either spelling; a missing entry and an empty variable name no folder of it.
        "a venv elsewhere": (
            {"PATH": f"{other}/bin:{system}", "VIRTUAL_ENV": str(other)},
            0,
        ),
        "a venv elsewhere by a link": (
            {"PATH": f"{linked_other}/bin:{system}", "VIRTUAL_ENV": str(linked_other)},
            0,
        ),
        "a missing PATH entry": ({"PATH": f"{tmp_path}/missing/bin:{system}"}, 0),
        "empty environment variables": (
            {"PATH": system, "VIRTUAL_ENV": "", "CONDA_PREFIX": ""},
            0,
        ),
        # A `~`-led entry, as a quoted `PATH="~/..."` in a profile writes it: bash takes programs
        # from it (and sh where it is bash), `~` read from HOME (gate re-fire 2, N4). HOME is
        # tmp_path below.
        "a ~-led PATH entry into the source": (
            {"PATH": f"~/team/.venv/bin:{system}"},
            1,
        ),
        # bash also reads `~name/` and `~+/`, which the shell's built-ins cannot resolve: a stop.
        "a ~name PATH entry": ({"PATH": f"~nobody/bin:{system}"}, 1),
        # Controls: `~` alone is HOME, which holds the source but is no folder of it.
        "a ~-led PATH entry elsewhere": (
            {"PATH": f"~/team-other/.venv/bin:{system}"},
            0,
        ),
        "HOME on PATH as ~": ({"PATH": f"~:{system}"}, 0),
    }
    # The source as named, by its real path, and by the link's spelling: the verdict is the same.
    spellings = [source, source.resolve(), link / "team"]
    if _case_blind(tmp_path):
        # A disk that ignores letter case (macOS's default): a venv, or the source, written in
        # another case is the same folder (gate re-fire 2, N9, N10, H2), and a sibling stays one.
        upper, upper_other = (
            tmp_path / "TEAM" / ".venv",
            tmp_path / "TEAM-OTHER" / ".venv",
        )
        cases["a venv of the source in another letter case"] = (
            {"PATH": f"{upper}/bin:{system}", "VIRTUAL_ENV": str(upper)},
            1,
        )
        cases["a venv elsewhere in another letter case"] = (
            {"PATH": f"{upper_other}/bin:{system}", "VIRTUAL_ENV": str(upper_other)},
            0,
        )
        spellings.append(tmp_path / "TEAM")
    for shell in _shells():
        for spelling in spellings:
            check = _fence("check the environment").replace(
                "<source folder>", str(spelling)
            )
            for name, (environment, code) in cases.items():
                done = subprocess.run(
                    [shell, "-c", check],
                    cwd=source,
                    env={**environment, "HOME": str(tmp_path)},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                assert done.returncode == code, (
                    shell,
                    str(spelling),
                    name,
                    done.stdout,
                    done.stderr,
                )
    assert not marker.exists(), marker.read_text(encoding="utf-8")


def _deep_folder(base: Path, limit: int) -> Path:
    """A folder below `base` whose path is a little shorter than `limit`, the system's longest
    path, in at least ten levels: a shell still takes a program from it, while walking it up
    through `..` makes a path past the limit before `base` is reached again."""
    room = limit - 20 - len(str(base))
    levels = max(10, -(-room // 200))
    folder = base
    for _ in range(levels):
        folder = folder / ("d" * (room // levels - 1))
    folder.mkdir(parents=True)
    return folder


@_POSIX_ONLY
def test_the_environment_check_stops_when_it_cannot_walk_an_entry_up_to_the_root(
    tmp_path: Path,
) -> None:
    """A walk that cannot reach `/` cannot tell whether its entry is a folder of the source: the
    run stops, never passes."""
    source = tmp_path / "team"
    source.mkdir()
    limit = os.pathconf(tmp_path, "PC_PATH_MAX")
    marker = tmp_path / "ran.txt"
    system = "/usr/bin:/bin"
    deep_inside = _deep_folder(source / "deep", limit)
    deep_outside = _deep_folder(tmp_path / "elsewhere", limit)
    for folder in (deep_inside, deep_outside):
        _put(folder / "date", f'#!/bin/sh\necho date >> "{marker}"\n').chmod(0o755)
        # The control: the shell takes a program from the entry, so it is no missing one.
        reached = subprocess.run(
            ["/bin/sh", "-c", "date"],
            env={"PATH": f"{folder}:{system}"},
            capture_output=True,
            check=False,
        )
        assert reached.returncode == 0 and marker.exists(), (str(folder), reached)
        marker.unlink()
    check = _fence("check the environment").replace("<source folder>", str(source))
    home = str(tmp_path)
    for shell in _shells():
        for folder in (deep_inside, deep_outside):
            entry = {"PATH": f"{folder}:{system}", "HOME": home}
            done = _run(shell, check, source, entry)
            assert done.returncode == 1 and "stopped:" in done.stdout, (shell, done)
            assert str(folder) in done.stdout, (shell, done.stdout)
        # The control: a short entry outside the source is walked to `/` and passes.
        short = {"PATH": f"{tmp_path}:{system}", "HOME": home}
        clean = _run(shell, check, source, short)
        assert clean.returncode == 0 and "checked:" in clean.stdout, (shell, clean)
    assert not marker.exists(), marker.read_text(encoding="utf-8")


# A profile hook on `cd` in each shell, as the host's Bash tool loads a profile's functions: an
# automatic listing (zsh's `chpwd`, a `cd` function in bash and sh).
_CD_HOOKS = {
    "/bin/zsh": "chpwd() { ls; }\n",
    "/bin/bash": 'cd() { builtin cd "$@" && ls; }\n',
    "/bin/sh": 'cd() { command cd "$@" && ls; }\n',
}


@_POSIX_ONLY
@pytest.mark.parametrize("spelling", ["real", "venv-linked"])
def test_the_environment_check_runs_no_cd_hook_of_the_profile(
    tmp_path: Path, spelling: str
) -> None:
    """No hook on `cd` runs during the check (final fix read A, A1): it would take `ls` from the
    `PATH` the check is judging, and a listing it prints would stand in for a folder's path, which
    let an environment reached through a link pass (`venv-linked`)."""
    team, environment, marker = _team_with_an_active_venv(tmp_path, spelling)
    venv = Path(environment["VIRTUAL_ENV"])
    # The planted `ls` lists something, as a real one does.
    _put(
        venv / "bin" / "ls", f'#!/bin/sh\necho ls >> "{marker}"\necho listing\n'
    ).chmod(0o755)
    check = _fence("check the environment").replace("<source folder>", str(team))
    for shell in _shells():
        hook = _CD_HOOKS.get(shell, _CD_HOOKS["/bin/sh"])
        done = _run(shell, hook + check, team, environment)
        assert done.returncode == 1 and "stopped:" in done.stdout, (shell, done)
        assert not marker.exists(), (shell, marker.read_text(encoding="utf-8"))
        # The control: the same hook in the same shell does run the planted `ls` on a `cd`.
        _run(shell, hook + "cd ..", team, environment)
        assert marker.exists(), (shell, "the hook did not run")
        marker.unlink()


def _case_blind(folder: Path) -> bool:
    """Whether the disk under `folder` opens a name written in another letter case."""
    other = folder.name.swapcase()
    return other != folder.name and (folder.parent / other).is_dir()


# Programs a team's activated environment could put first on PATH: none may run before the check.
_PATH_PROGRAMS = (
    "git", "mktemp", "date", "pwd", "test", "grep", "env", "uv", "python3", "sed", "tr",
    "cat", "ls", "mkdir", "dirname", "basename", "realpath", "readlink",
)  # fmt: skip
_ROOT_FENCE = "the session's folder (onboarding)"


def _shells() -> list[str]:
    return [
        shell for shell in ("/bin/sh", "/bin/bash", "/bin/zsh") if Path(shell).exists()
    ]


def _repository(folder: Path, names: tuple[str, str]) -> str:
    """A repository of one commit that holds `names`, written through the index because a disk that
    ignores letter case cannot hold two names that differ only in case; the commit's id."""

    def git(*arguments: str, given: str = "") -> str:
        done = subprocess.run(
            ["git", "-C", str(folder), *arguments], input=given, capture_output=True, text=True,
            check=True,
        )  # fmt: skip
        return done.stdout.strip()

    folder.mkdir()
    git("init", "-q")
    for name in names:
        blob = git("hash-object", "-w", "--stdin", given=f"text of {name}\n")
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    git(*who, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "one")
    return git("rev-parse", "HEAD")


@_POSIX_ONLY
@pytest.mark.parametrize(
    "names", [("a.txt", "b.txt"), ("Name.txt", "name.txt")], ids=["plain", "case"]
)
def test_only_a_whole_clone_passes_the_resumes_check(
    tmp_path: Path, names: tuple[str, str]
) -> None:
    """The printed clone block, then the line a resume runs on that clone: exit 0 only while the
    clone is as its checkout left it, also for one that always prints a status line (`case`, on a
    disk that ignores letter case). A checkout that failed leaves no record, though every line of
    the block after it still runs."""
    pin = _repository(tmp_path / "up", names)
    clone = _FENCE.findall(_KINDS.read_text(encoding="utf-8").partition("## 2. ")[2])[0]
    assert clone.startswith("git clone "), clone
    # A filter that must run and breaks, set in the global configuration as Git LFS sets its own.
    attributes = _put(tmp_path / "attributes", "* filter=broken\n")
    settings = _put(
        tmp_path / "gitconfig",
        f'[core]\nattributesFile = "{attributes}"\n'
        '[filter "broken"]\nsmudge = false\nrequired = true\n',
    )
    broken = {"GIT_CONFIG_GLOBAL": str(settings)}
    for shell in _shells():
        tmp = tmp_path / Path(shell).name / "a t"
        tmp.mkdir(parents=True)

        def run(
            script: str,
            extra: dict[str, str] | None = None,
            shell: str = shell,
            tmp: Path = tmp,
        ) -> int:
            for name, value in (
                ("<tmp>", str(tmp)),
                ("<repository URL>", str(tmp_path / "up")),
                ("<pin>", pin),
            ):
                script = script.replace(name, value)
            environment = {**os.environ, **(extra or {})}
            return _run(shell, script, tmp_path, environment).returncode

        whole = _fence("a whole clone")
        assert run(clone) == 0, shell
        recorded = (tmp / "src-status.txt").read_text(encoding="utf-8")
        assert bool(recorded) == (names[0] == "Name.txt" and _case_blind(tmp_path))
        assert [run(whole), run(whole)] == [0, 0], shell
        # Its object files gone: git prints nothing, as over a clean clone, and exits 128.
        objects = tmp / "src" / ".git" / "objects"
        objects.rename(tmp / "objects")
        objects.mkdir()
        assert run(whole) != 0, shell
        objects.rmdir()
        (tmp / "objects").rename(objects)
        assert run(whole) == 0, shell
        (tmp / "src" / names[0]).unlink()
        assert run(whole) != 0, shell
        # Stopped before its checkout, the finished clone's record still beside it.
        (tmp / "src").rename(tmp / "src-stopped-1")
        assert run(clone.splitlines()[0]) == 0, shell
        assert run(whole) != 0, shell
        # Its checkout failed, and the block was run whole.
        (tmp / "src").rename(tmp / "src-stopped-2")
        (tmp / "src-status.txt").unlink()
        run(clone, broken)
        assert run(whole, broken) != 0, shell
        assert not (tmp / "src-status.txt").exists(), shell
        # Whole, and no record of it.
        (tmp / "src").rename(tmp / "src-stopped-3")
        assert run(clone) == 0, shell
        (tmp / "src-status.txt").unlink()
        assert run(whole) != 0, shell


def _team_with_an_active_venv(
    tmp_path: Path, spelling: str = "real"
) -> tuple[Path, dict[str, str], Path]:
    """A team repository whose virtual environment is active, a probe for each PATH program in its
    `bin`: the gate re-fire's onboarding worlds (a team venv activated, its `git` planted).
    `linked`: the session reaches the repository through a link and the environment was activated
    by the link's spelling, as `/var` and `/private/var` on macOS. `venv-linked` (the re-fire's V3):
    the session runs at the real path and the environment was made and activated through the link,
    so its spelling is one the session's folder never prints. On a disk that ignores letter case,
    `venv-case` (gate re-fire 2, N9): the environment was made through another case; `session-case`
    (N10): the session reached the repository by one. `tilde` (N4): no environment is active, and a
    profile's quoted `PATH="~/..."` put the venv's `bin` first, which bash reads from HOME."""
    real = tmp_path / "real" / "team"
    real.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(real)], check=True)
    team = real
    venv = real / ".venv"
    if spelling in ("linked", "venv-linked"):
        (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
        venv = tmp_path / "link" / "team" / ".venv"
        team = venv.parent if spelling == "linked" else real.resolve()
    elif spelling == "venv-case":
        venv = real.parent / "TEAM" / ".venv"
    elif spelling == "session-case":
        team = real.parent / "TEAM"
    marker = tmp_path / "ran.txt"
    for program in _PATH_PROGRAMS:
        probe = _put(
            venv / "bin" / program, f'#!/bin/sh\necho {program} >> "{marker}"\n'
        )
        probe.chmod(0o755)
    environment = {
        "PATH": f"{venv}/bin:/usr/bin:/bin",
        "VIRTUAL_ENV": str(venv),
        "HOME": str(tmp_path),
        "PWD": str(team),
    }
    if spelling == "tilde":
        environment["PATH"] = f"~/{venv.relative_to(tmp_path)}/bin:/usr/bin:/bin"
        del environment["VIRTUAL_ENV"]
    return team, environment, marker


def _until_the_check() -> list[str]:
    """Every shell fence of source-kinds.md in the order it prints them, up to and including the
    environment check: what a reader runs before the check can stop the run."""
    fences = _FENCE.findall(_KINDS.read_text(encoding="utf-8"))
    names = [body.partition("\n")[0] for body in fences]
    assert "# check the environment" in names, names
    return fences[: names.index("# check the environment") + 1]


def _run(
    shell: str, script: str, cwd: Path, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [shell, "-c", script], cwd=cwd, env=environment, capture_output=True, text=True,
        check=False,
    )  # fmt: skip


def _run_in_order(
    fences: list[str], shell: str, cwd: Path, environment: dict[str, str], tmp: Path
) -> list[subprocess.CompletedProcess[str]]:
    """Run each fence as printed; the check once for each folder the root line printed."""
    done: list[subprocess.CompletedProcess[str]] = []
    folders: list[str] = []
    for body in fences:
        if body.startswith("# check the environment\n"):
            assert folders, "no folder printed before the check"
            done += [
                _run(shell, body.replace("<source folder>", folder), cwd, environment)
                for folder in folders
            ]
            continue
        result = _run(shell, body.replace("<tmp>", str(tmp)), cwd, environment)
        done.append(result)
        if body.startswith(f"# {_ROOT_FENCE}\n"):
            folders = list(dict.fromkeys(result.stdout.splitlines()))
    return done


def _stopped(done: list[subprocess.CompletedProcess[str]]) -> bool:
    return any(run.returncode == 1 and "stopped:" in run.stdout for run in done)


@_POSIX_ONLY
@pytest.mark.parametrize(
    "spelling", ["real", "linked", "venv-linked", "venv-case", "session-case", "tilde"]
)
def test_no_program_on_path_runs_before_the_environment_check(
    tmp_path: Path, spelling: str
) -> None:
    if spelling.endswith("-case") and not _case_blind(tmp_path):
        pytest.skip(
            "this disk tells letter case apart: the two spellings are two folders"
        )
    team, environment, marker = _team_with_an_active_venv(tmp_path, spelling)
    fences = _until_the_check()
    assert [body for body in fences if body.startswith(f"# {_ROOT_FENCE}\n")], fences
    for shell in _shells():
        done = _run_in_order(fences, shell, team, environment, tmp_path / "t")
        assert _stopped(done), (shell, done)
        assert not marker.exists(), (shell, marker.read_text(encoding="utf-8"))
    # The controls. Section 1's first program line, run in the same world, does run the planted
    # programs, so the zero above is the order's, not a blind probe's; and the check run on either
    # spelling of the folder alone stops, because it compares folders by identity, not by name.
    check = _fence("check the environment")
    for folder in (team, team.resolve()):
        alone = _run(
            "/bin/sh", check.replace("<source folder>", str(folder)), team, environment
        )
        assert alone.returncode == 1, (str(folder), alone)
    after = _FENCE.findall(_KINDS.read_text(encoding="utf-8"))[len(fences)]
    assert "mktemp" in after, after
    # bash reads a `~`-led entry when it looks a program up; dash, Linux's sh, does not.
    _run("/bin/bash" if spelling == "tilde" else "/bin/sh", after, team, environment)
    assert marker.exists() and marker.read_text(encoding="utf-8").split(), marker


@_POSIX_ONLY
def test_the_root_line_takes_the_session_folder_without_git(tmp_path: Path) -> None:
    team, environment, marker = _team_with_an_active_venv(tmp_path, "linked")
    clean = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PWD": str(team)}
    root = _fence(_ROOT_FENCE)
    (team / "sub").mkdir()
    for shell in _shells():
        here = _run(shell, root, team, clean)
        assert here.returncode == 0, (shell, here)
        assert here.stdout.splitlines() == [str(team), str(team.resolve())], (
            shell,
            here.stdout,
        )
        # A session started below the root is stopped: the check would cover only that folder.
        below = _run(
            shell, root, team / "sub", {**environment, "PWD": str(team / "sub")}
        )
        assert below.returncode == 1 and "stopped:" in below.stdout, (shell, below)
        done = _run_in_order(_until_the_check(), shell, team, clean, tmp_path / "t")
        assert not _stopped(done) and done[-1].returncode == 0, (shell, done)
    assert not marker.exists(), marker.read_text(encoding="utf-8")


@_POSIX_ONLY
def test_a_resumed_session_folder_is_compared_with_the_record_by_identity(
    tmp_path: Path,
) -> None:
    """A resumed onboarding run compares the session's folder with the one `scope.md` names as the
    environment check compares folders, by identity: the same root reached through a link or typed
    in another letter case passes, though its text differs; any other folder stops, a subfolder of
    the root and a folder that is gone included."""
    team = tmp_path / "real" / "team"
    (team / ".git").mkdir(parents=True)
    (team / "sub").mkdir()
    other = tmp_path / "real" / "team-other"
    other.mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    line = _fence("a resumed session's folder (onboarding)", _RUN_PROTOCOL)
    same = [team, team.resolve(), tmp_path / "link" / "team"]
    upper = tmp_path / "REAL" / "TEAM"
    if _case_blind(team):
        same.append(upper)
    sessions = [(folder, 0) for folder in same] + [(other, 1), (team / "sub", 1)]
    for recorded in same:
        filled = line.replace("<source folder>", str(recorded))
        for shell in _shells():
            for session, code in sessions:
                clean = {"PATH": "/usr/bin:/bin", "PWD": str(session)}
                done = _run(shell, filled, session, clean)
                assert done.returncode == code, (
                    shell,
                    str(recorded),
                    str(session),
                    done,
                )
                assert code == 0 or "stopped:" in done.stdout, (shell, done)
    gone = line.replace("<source folder>", str(tmp_path / "gone"))
    assert _run("/bin/sh", gone, team, {"PATH": "/usr/bin:/bin"}).returncode == 1
    # The control: as text, bash's two lines at the other letter case name neither spelling the
    # record may hold, so a comparison by text would stop a resume in the right folder.
    if _case_blind(team):
        at_upper = {"PATH": "/usr/bin:/bin", "PWD": str(upper)}
        printed = _run(
            "/bin/bash", "pwd -L; pwd -P", upper, at_upper
        ).stdout.splitlines()
        assert str(team) not in printed and str(team.resolve()) not in printed, printed


@_POSIX_ONLY
def test_the_partition_lines_take_each_areas_patterns_from_a_file(
    tmp_path: Path,
) -> None:
    tmp = tmp_path / "t"
    census = tmp / "census"
    census.mkdir(parents=True)
    shell_name = "kit/skills/x'$(touch GFSHELL)'y/SKILL.md"
    _put(census / "to-read.txt", f"{shell_name}\nkit/skills/plain/SKILL.md\n")
    # The control: the same pattern written into the command itself runs the folder's command.
    inline = f"grep -E '^{shell_name}' \"{census}/to-read.txt\""
    _sh(inline, tmp_path)
    assert (tmp_path / "GFSHELL").exists()
    (tmp_path / "GFSHELL").unlink()
    # The printed lines read each area's patterns from a file the file tool wrote.
    _put(tmp / "area-A.patterns", "^kit/skills/x'[$][(]touch GFSHELL[)]'y/\n")
    _put(tmp / "area-B.patterns", "^kit/skills/plain/\n")
    lines = _fence("partition", _SKILL_FILE).replace("<tmp>", str(tmp)).splitlines()
    first = lines[0]
    assert "area-A" in first
    script = "\n".join([first, first.replace("area-A", "area-B"), *lines[1:]])

    done = _sh(script, tmp_path)

    assert done.returncode == 0, done.stderr
    assert not (tmp_path / "GFSHELL").exists()
    assert (tmp / "area-A.txt").read_text(encoding="utf-8") == f"{shell_name}\n"
    assert done.stdout.split() == ["2", "2"]


# --- every line that runs one of the pack's scripts carries its wrapper -------------------------

_PACK = _SKILL.parent.parent
# The kit's launcher, any options but `-c` and `-m` (they run no script file), then anything but an
# option or a code span's closing backtick: a printed run of a script, however its path is spelled
# (absolute as in Core's lines, in a variable).
_LAUNCHER = re.escape('uv tool run --python "~=3.11" python -B -E')
_RUNS_A_SCRIPT = re.compile(
    r'uv tool run --python "~=3\.11"\s+python[\d.]*(?:\s+-(?![cm]\b)[^\s`]+)*\s+[^\s`-]'
)
# The README's "The scripts run guarded and isolated", part by part: the skill's own folder (the
# `/` keeps an unset variable from leaving the line in the session's folder) or a sibling skill's,
# a check that the folder holds that skill and gates the rest (only a git listing may stand
# between), only PATH and HOME passed on, and Python's isolated mode (one `-X` option may follow
# it). The two groups are the sibling's folder, if one is named, and the name checked.
_WRAPPED = re.compile(
    r'\(cd "\$\{CLAUDE_SKILL_DIR\}/(?:\.\./([a-z0-9-]+)/)?" && '
    r"grep -q '\^name: ([a-z0-9-]+)\$' SKILL\.md && "
    r'(?:git [^;|()]*? && )?env -i PATH="\$PATH" HOME="\$HOME" '
    + _LAUNCHER
    + r' -I -S(?: -X ?\S+)? "scripts/'
)


def _bare(text: str, skill: str) -> bool:
    """Whether a run on this line, printed by `skill`, lacks a part of the wrapper or checks for
    another skill than its folder's."""
    whole = [
        name for folder, name in _WRAPPED.findall(text) if name == (folder or skill)
    ]
    return len(whole) != len(_RUNS_A_SCRIPT.findall(text))


def test_every_line_that_runs_a_script_of_the_pack_carries_its_wrapper() -> None:
    files = [p for p in sorted(_PACK.rglob("*")) if p.suffix in (".md", ".py")]
    runs = {
        (path.relative_to(_PACK), number): line
        for path in files
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _RUNS_A_SCRIPT.search(line)
    }
    assert len(files) > 20 and len(runs) > 20, f"{len(files)} files, {len(runs)} lines"
    assert {path.suffix for path, _ in runs} == {".md", ".py"}  # usage text is read too
    assert {path.parts[0] for path, _ in runs} == {"skills"}  # skills/<skill>/...
    bare = [f"{p}:{n}" for (p, n), text in runs.items() if _bare(text, p.parts[1])]
    assert bare == [], bare
    line, skill = next(  # a plain run: the plants below are cut from it
        (text, path.parts[1])
        for (path, _), text in runs.items()
        if '(cd "${CLAUDE_SKILL_DIR}/" ' in text
        and ' -I -S "' in text
        and text.count("uv tool run") == 1
    )
    core = re.sub(r"\(cd .*(?=uv tool run)", "", line)
    core = core.replace('"scripts/', '"${CLAUDE_SKILL_DIR}/scripts/')  # Core's form
    planted = (
        line.replace('${CLAUDE_SKILL_DIR}/"', '${CLAUDE_SKILL_DIR}"'),  # the `/`
        re.sub(r'\(cd "[^"]*" && ', "(", line),  # the cd
        re.sub(r"grep -q '[^']*' SKILL\.md && ", "", line),  # the name check
        line.replace("SKILL.md && ", "SKILL.md && true; "),  # gates nothing
        line.replace('env -i PATH="$PATH" HOME="$HOME" ', ""),  # env -i
        line.replace("env -i ", "env "),  # its -i alone
        line.replace(' -I -S "', ' "'),  # Python's isolated mode
        line.replace(' -I -S "', ' -I "'),  # half of it
        line.replace(' -I -S "', ' -S "'),  # the other half
        # one more variable passed on, a name check that any file passes, another folder
        line.replace('HOME="$HOME" ', 'HOME="$HOME" A="$A" '),
        re.sub(r"grep -q '[^']*'", "grep -q ''", line),
        line.replace('"${CLAUDE_SKILL_DIR}/"', '"$PWD/"'),
        line.replace("'^name: ", "'^name: other-"),  # another skill's name
        line.replace('_DIR}/"', '_DIR}/../other/"'),  # another skill's folder
        core,
        # Core's form with the quote closed early, and with the path in a variable
        re.sub(r'"([^"/]*)/(scripts/[^"]*)"', r'"\1"/\2', core),
        re.sub(r'"[^"]*/scripts/[^"]*"', '"$CHECK"', core),
        core.replace(" -B -E", " -B -E -X utf8"),  # Core's form with an option added
        core.replace(" -B -E", " -B -E -Xfrozen_modules=off"),  # its value attached
        core.replace(" -B -E", " -B -E --check-hash-based-pycs never"),  # a long one
        core.replace(" python ", " python3 "),  # and with python3
        f"{line} && {core}",  # a second run on the line
    )
    for plant in planted:  # each is judged, and fails
        assert plant != line and _RUNS_A_SCRIPT.search(plant), plant
        assert _bare(plant, skill), plant
    for whole in (  # and these carry every part
        f"{line} && {line}",
        f"{line}, in place of `uv tool run`",
        line.replace(' -I -S "', ' -I -S -X utf8 "'),
        line.replace(' -I -S "', ' -I -S -Xutf8 "'),
    ):
        assert whole != line and not _bare(whole, skill), whole
    for text in (  # a sentence that names the launcher, and a run of no script file
        'in place of `uv tool run --python "~=3.11" python -B -E -I -S`, keeping',
        'uv tool run --python "~=3.11" python -B -E -P -c "print(1)"',
    ):
        assert not _RUNS_A_SCRIPT.search(text), text
