"""Rehearse the release window of references/delta.md, section 7, on scratch repositories.

Each test builds a small repository with real git in tmp_path, in the shape one rule of the
section was written for, and runs the section's own git commands: they are read from its code
blocks, so a command the section changes is the command these tests run, and a command it
drops fails here. The rules between the commands (which tags count, how releases are ordered,
the window and its check) are the section's prose, applied below as a coordinator applies them.
Each shape has its control: the reading the section replaced, shown to give the wrong window.

Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_release_window.py"
"""

import hashlib
import itertools
import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

_DELTA = Path(__file__).resolve().parent.parent / "references" / "delta.md"
_BRIEFS = _DELTA.parents[2] / "prior-art-review" / "references" / "briefs.md"
_CANDIDATES = re.compile(
    r'^\[release window\] Rows .*?`(git -C "<source>" log [^`]+)`', re.M
)
_SECTION = "\n## 7. "
_GIT = 'git -C "<clone>" '
_BASE_TIME = 1_700_000_000
_VERSION = re.compile(r"v?(\d+)\.(\d+)(?:\.(\d+))?")
_REDIRECT = re.compile(r"\s+>\s+\S+$")
_SPACED_PLACEHOLDER = re.compile(r"<([a-z]+) ([a-z]+)>")
_TAG_MARK = "tag: "

Version = tuple[int, int, int]
_NO_VERSION: Version = (0, 0, 0)


def _section_commands() -> list[str]:
    """The git commands of the section's bash blocks, continuation lines joined, comments and
    output redirections dropped."""
    text = _DELTA.read_text(encoding="utf-8").split(_SECTION, 1)[1]
    commands: list[str] = []
    pending = ""
    in_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_block = not in_block and line == "```bash"
            continue
        if not in_block or line.startswith("#"):
            continue
        line = line.split("  #", 1)[0].rstrip()
        if line.endswith("\\"):
            pending += line[:-1].rstrip() + " "
            continue
        command = _REDIRECT.sub("", pending + line)
        pending = ""
        if command.startswith(_GIT):
            commands.append(command)
    return commands


def _command(fragment: str) -> str:
    """The one command holding `fragment`, or the one that is `git -C <clone> <fragment>`."""
    commands = _section_commands()
    found = [command for command in commands if command == _GIT + fragment]
    found = found or [command for command in commands if fragment in command]
    assert len(found) == 1, (
        f"delta.md section 7 holds {len(found)} commands with {fragment!r}"
    )
    return found[0]


def _environment(time: int | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
    )
    if time is not None:
        stamp = f"@{_BASE_TIME + time} +0000"
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = stamp
    return env


def _git(repo: Path, *args: str, time: int | None = None) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=_environment(time),
        check=False,
    )
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout


def _run(fragment: str, clone: Path, **values: str) -> subprocess.CompletedProcess[str]:
    """Run the section's command holding `fragment`, its placeholders filled from `values`
    (`<default branch>` from default_branch=..., `<old pin>` from old_pin=...)."""
    return subprocess.run(
        _filled(_command(fragment), clone=str(clone), **values),
        capture_output=True,
        text=True,
        env=_environment(),
        check=False,
    )


def _filled(command: str, **values: str) -> list[str]:
    filled: list[str] = []
    # `<default branch>` holds a space, which would split it: joined first, filled after.
    for token in shlex.split(_SPACED_PLACEHOLDER.sub(r"<\1_\2>", command)):
        for name, value in values.items():
            token = token.replace(f"<{name}>", value)
        assert "<" not in token, f"a placeholder is left in {token!r}"
        filled.append(token)
    return filled


def _commit(repo: Path, name: str, time: int) -> str:
    (repo / f"{name}.txt").write_text(f"{name}\n", encoding="utf-8")
    _git(repo, "add", "--", f"{name}.txt")
    _git(repo, "commit", "-q", "-m", f"commit {name}", time=time)
    return _git(repo, "rev-parse", "HEAD").strip()


def _origin(tmp_path: Path) -> Path:
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _commit(origin, "root", 0)
    return origin


def _clone(origin: Path, tmp_path: Path, name: str = "clone") -> Path:
    clone = tmp_path / name
    _git(tmp_path, "clone", "-q", "--no-checkout", str(origin), str(clone))
    return clone


@dataclass(frozen=True)
class Release:
    name: str
    commit: str
    time: int
    tags: tuple[str, ...]


def _version(tag: str) -> Version | None:
    match = _VERSION.fullmatch(tag)
    if match is None:
        return None
    return (int(match[1]), int(match[2]), int(match[3] or 0))


def _tagged_lines(output: str) -> list[tuple[str, int, tuple[str, ...]]]:
    """The lines that hold `tag: `: commit, commit time in seconds, and every tag on it."""
    found: list[tuple[str, int, tuple[str, ...]]] = []
    for line in output.splitlines():
        if _TAG_MARK not in line:
            continue
        commit, seconds, _readable, decoration = line.split(" ", 3)
        tags = tuple(
            part.removeprefix(_TAG_MARK)
            for part in decoration.split(", ")
            if part.startswith(_TAG_MARK)
        )
        found.append((commit, int(seconds), tags))
    return found


def _releases(output: str) -> list[Release]:
    """Step 2: a release is a commit with a version tag, named by its highest version; one
    version on two commits is the later commit's; newest first by commit time, ties by version."""
    lines = _tagged_lines(output)
    latest: dict[Version, tuple[int, str]] = {}
    for commit, seconds, tags in lines:
        for tag in tags:
            version = _version(tag)
            if version is not None and (
                version not in latest or latest[version][0] < seconds
            ):
                latest[version] = (seconds, commit)
    versions: dict[str, list[Version]] = {}
    for version, (_seconds, commit) in latest.items():
        versions.setdefault(commit, []).append(version)
    releases = [
        Release(".".join(map(str, max(versions[commit]))), commit, seconds, tags)
        for commit, seconds, tags in lines
        if commit in versions
    ]
    releases.sort(key=lambda r: (r.time, _version(r.name) or _NO_VERSION), reverse=True)
    return releases


def _tagged(clone: Path, branch: str) -> str:
    done = _run("log --date-order", clone, default_branch=branch)
    assert done.returncode == 0, done.stderr
    # The section reads every name on a line as a tag: no branch or HEAD may be decorated.
    for line in done.stdout.splitlines():
        decoration = line.split(" ", 3)[3] if line.count(" ") >= 3 else ""
        parts = [part for part in decoration.split(", ") if part]
        assert all(part.startswith(_TAG_MARK) for part in parts), line
    return done.stdout


def _window(releases: list[Release], count: int) -> tuple[Release, Release]:
    """Step 3: the newest release, and the release `count` places older."""
    assert len(releases) > count, [r.name for r in releases]
    return releases[count], releases[0]


def _window_holds(
    clone: Path, releases: list[Release], count: int
) -> tuple[bool, set[str]]:
    """Step 3's check: the old pin an ancestor of the new, and the releases the tags between them
    name exactly the window's; with the names those tags give."""
    old, new = _window(releases, count)
    ancestor = _run(
        "merge-base --is-ancestor", clone, old_pin=old.commit, new_pin=new.commit
    )
    assert ancestor.returncode in (0, 1), ancestor.stderr
    listed = _run("tag --merged", clone, old_pin=old.commit, new_pin=new.commit)
    assert listed.returncode == 0, listed.stderr
    tags = set(listed.stdout.split())
    named = {release.name for release in releases if tags & set(release.tags)}
    window = {release.name for release in releases[:count]}
    return ancestor.returncode == 0 and named == window, named


def _changed(clone: Path, old: str, new: str) -> list[str]:
    return _git(clone, "diff", "--name-status", old, new).splitlines()


# --- one release per commit ------------------------------------------------------------------


def test_two_tags_on_one_commit_are_one_release_and_the_window_holds_its_change(
    tmp_path: Path,
) -> None:
    origin = _origin(tmp_path)
    a = _commit(origin, "a", 100)
    _git(origin, "tag", "1.3.0", a)
    b = _commit(origin, "b", 200)
    _git(origin, "tag", "-a", "v1.4.0", "-m", "notes for v1.4.0", b)
    _git(origin, "tag", "1.4.0", b)
    clone = _clone(origin, tmp_path)
    releases = _releases(_tagged(clone, "origin/main"))
    assert [(r.name, sorted(r.tags)) for r in releases] == [
        ("1.4.0", ["1.4.0", "v1.4.0"]),
        ("1.3.0", ["1.3.0"]),
    ]
    old, new = _window(releases, 1)
    assert (old.commit, new.commit) == (a, b)
    assert _changed(clone, old.commit, new.commit) == ["A\tb.txt"]
    assert _window_holds(clone, releases, 1) == (True, {"1.4.0"})
    # Control, the reading the section replaced: each version tag its own release, by version.
    by_version = sorted(
        (tag for tag in _git(clone, "tag").split() if _version(tag) is not None),
        key=lambda tag: _version(tag) or _NO_VERSION,
        reverse=True,
    )
    pins = [_git(clone, "rev-parse", f"{tag}^{{commit}}").strip() for tag in by_version]
    assert _changed(clone, pins[1], pins[0]) == []


def test_one_version_on_two_commits_is_the_later_commits_release(
    tmp_path: Path,
) -> None:
    origin = _origin(tmp_path)
    a = _commit(origin, "a", 100)
    _git(origin, "tag", "1.3.0", a)
    early = _commit(origin, "b", 200)
    _git(origin, "tag", "v1.4.1", early)
    late = _commit(origin, "c", 300)
    _git(origin, "tag", "1.4.1", late)
    clone = _clone(origin, tmp_path)
    releases = _releases(_tagged(clone, "origin/main"))
    assert [(r.name, r.commit) for r in releases] == [("1.4.1", late), ("1.3.0", a)]
    old, new = _window(releases, 1)
    assert _changed(clone, old.commit, new.commit) == ["A\tb.txt", "A\tc.txt"]
    assert _window_holds(clone, releases, 1) == (True, {"1.4.1"})


def test_a_tag_on_a_tree_is_listed_and_left_out_and_merged_would_drop_it(
    tmp_path: Path,
) -> None:
    origin = _origin(tmp_path)
    a = _commit(origin, "a", 100)
    _git(origin, "tag", "1.3.0", a)
    tree = _git(origin, "rev-parse", "HEAD^{tree}").strip()
    _git(origin, "tag", "treetag", tree)
    clone = _clone(origin, tmp_path)
    listed = _run("tag", clone)
    assert listed.returncode == 0, listed.stderr
    assert "treetag" in listed.stdout.split()
    resolved = _run('rev-parse --verify --quiet "<tag>', clone, tag="treetag")
    assert resolved.returncode == 1
    # Why the section lists every tag first: `--merged` leaves the tree tag out in silence.
    assert "treetag" not in _git(clone, "tag", "--merged", "origin/main").split()


# --- the default branch ----------------------------------------------------------------------


def test_a_branch_with_no_commit_counts_only_once_it_resolves(tmp_path: Path) -> None:
    origin = _origin(tmp_path)
    _commit(origin, "a", 100)
    copy = tmp_path / "copy"
    copy.mkdir()
    _git(copy, "init", "-q", "-b", "main")
    _git(copy, "remote", "add", "origin", str(origin))
    _git(copy, "fetch", "-q", "--tags", "origin")
    # A newer git makes origin/HEAD on fetch; a copied folder or an older git has none.
    _git(copy, "remote", "set-head", "origin", "--delete")
    remote = _run("symbolic-ref --short refs/remotes/origin/HEAD", copy)
    assert remote.returncode != 0
    local = _run("symbolic-ref --short HEAD", copy)
    assert (local.returncode, local.stdout.strip()) == (0, "main")
    candidates = [local.stdout.strip(), "origin/HEAD", "main", "origin/main"]
    resolving = [
        name
        for name in candidates
        if _run('rev-parse --verify --quiet "<name>', copy, name=name).returncode == 0
    ]
    # The first that resolves comes from the fallback list: the phase-1 reply calls it a guess.
    assert resolving[0] == "origin/main"


# --- the window check: a release tagged out of commit order --------------------------------


def _maintenance(tmp_path: Path, tag_time: int, merge_time: int) -> tuple[Path, str]:
    """1.3.0, 1.4.0 and 1.5.0 on main at 100, 200 and 300; 1.3.1 on a branch from 1.3.0, tagged
    at `tag_time` and merged into main at `merge_time`. The clone, and the merge commit."""
    origin = _origin(tmp_path)
    a = _commit(origin, "a", 100)
    _git(origin, "tag", "1.3.0", a)
    _git(origin, "branch", "maint", a)
    b = _commit(origin, "b", 200)
    _git(origin, "tag", "1.4.0", b)
    if merge_time > 300:
        _git(origin, "tag", "1.5.0", _commit(origin, "c", 300))
    _git(origin, "checkout", "-q", "maint")
    _git(origin, "tag", "1.3.1", _commit(origin, "fix", tag_time))
    _git(origin, "checkout", "-q", "main")
    _git(
        origin, "merge", "-q", "--no-ff", "-m", "merge maint", "maint", time=merge_time
    )
    merge = _git(origin, "rev-parse", "HEAD").strip()
    if merge_time < 300:
        _git(origin, "tag", "1.5.0", _commit(origin, "c", 300))
    return _clone(origin, tmp_path), merge


def _names(output: str) -> list[str]:
    """The release names of the lines holding `tag: `, in their order."""
    return [
        max(tags, key=lambda tag: _version(tag) or _NO_VERSION)
        for _commit, _seconds, tags in _tagged_lines(output)
    ]


def test_a_maintenance_release_merged_forward_late_fails_the_window_check(
    tmp_path: Path,
) -> None:
    clone, merge = _maintenance(tmp_path, tag_time=400, merge_time=410)
    tagged = _tagged(clone, "origin/main")
    releases = _releases(tagged)
    assert [r.name for r in releases] == ["1.3.1", "1.5.0", "1.4.0", "1.3.0"]
    # A merge commit prints with no tag, like the first commit, and is dropped.
    merge_lines = [line for line in tagged.splitlines() if line.startswith(merge)]
    assert len(merge_lines) == 1, tagged
    assert _TAG_MARK not in merge_lines[0]
    holds, named = _window_holds(clone, releases, 1)
    assert (holds, named) == (False, {"1.3.1"})
    # Control: read on, the window runs backwards and lists the mainline's newer files as removed.
    old, new = _window(releases, 1)
    assert "D\tb.txt" in _changed(clone, old.commit, new.commit)
    # The scope question's three orders, side by side.
    first_parent = _run("log --first-parent", clone, default_branch="origin/main")
    assert first_parent.returncode == 0, first_parent.stderr
    assert _names(first_parent.stdout) == ["1.5.0", "1.4.0", "1.3.0"]
    by_version = sorted(
        releases, key=lambda r: _version(r.name) or _NO_VERSION, reverse=True
    )
    assert [r.name for r in by_version] == ["1.5.0", "1.4.0", "1.3.1", "1.3.0"]


def test_a_maintenance_release_as_the_old_pin_fails_the_window_check(
    tmp_path: Path,
) -> None:
    clone, _merge = _maintenance(tmp_path, tag_time=250, merge_time=260)
    releases = _releases(_tagged(clone, "origin/main"))
    assert [r.name for r in releases] == ["1.5.0", "1.3.1", "1.4.0", "1.3.0"]
    # The old pin is an ancestor, yet the window holds 1.4.0, which it does not list.
    holds, named = _window_holds(clone, releases, 1)
    assert (holds, named) == (False, {"1.4.0", "1.5.0"})


def test_a_straight_line_of_releases_passes_the_window_check(tmp_path: Path) -> None:
    origin = _origin(tmp_path)
    for name, time, tag in (
        ("a", 100, "1.3.0"),
        ("b", 200, "1.4.0"),
        ("c", 300, "1.5.0"),
    ):
        _git(origin, "tag", tag, _commit(origin, name, time))
    clone = _clone(origin, tmp_path)
    releases = _releases(_tagged(clone, "origin/main"))
    assert _window_holds(clone, releases, 2) == (True, {"1.5.0", "1.4.0"})


def _pair_check(clone: Path, old: str, new: str) -> tuple[int, set[str]]:
    """Step 3's check run on one pair: the ancestor exit, and the releases its tags name."""
    releases = _releases(_tagged(clone, "origin/main"))
    by_name = {release.name: release.commit for release in releases}
    pins = {"old_pin": by_name[old], "new_pin": by_name[new]}
    ancestor = _run("merge-base --is-ancestor", clone, **pins)
    assert ancestor.returncode in (0, 1), ancestor.stderr
    listed = _run("tag --merged", clone, **pins)
    assert listed.returncode == 0, listed.stderr
    tags = set(listed.stdout.split())
    return ancestor.returncode, {r.name for r in releases if tags & set(r.tags)}


def test_the_pair_picked_after_the_scope_question_is_checked_again(
    tmp_path: Path,
) -> None:
    # Case A's window fails its check, and the engineer picks a pair. A pair from the
    # first-parent order passes the same check, and its window holds the releases its tag list
    # names; a pair that keeps the date order's newest, the late maintenance release, fails it.
    clone, _merge = _maintenance(tmp_path, tag_time=400, merge_time=410)
    assert _pair_check(clone, "1.4.0", "1.5.0") == (0, {"1.5.0"})
    assert _pair_check(clone, "1.3.0", "1.5.0") == (0, {"1.5.0", "1.4.0"})
    assert _pair_check(clone, "1.4.0", "1.3.1")[0] == 1


def _credited(
    clone: Path, releases: list[Release], count: int, cited: str
) -> str | None:
    """Step 7: the oldest window release that holds `cited`, which is the lowest of their lines in
    the tag list, or None when it credits nothing."""
    resolved = _run(
        'rev-parse --verify --quiet "<cited commit>', clone, cited_commit=cited
    )
    if resolved.returncode != 0:
        return None
    holding = _run("tag --contains", clone, cited_commit=cited)
    assert holding.returncode == 0, holding.stderr
    tags = set(holding.stdout.split())
    old, _new = _window(releases, count)
    if tags & set(old.tags):
        return None
    names = {r.commit: r.name for r in releases[:count] if tags & set(r.tags)}
    for commit, _seconds, _tags in reversed(
        _tagged_lines(_tagged(clone, "origin/main"))
    ):
        if commit in names:
            return names[commit]
    return None


def _commit_of(clone: Path, name: str) -> str:
    return _git(clone, "rev-parse", f"{name}^{{commit}}").strip()


def test_a_maintenance_commit_is_credited_to_its_own_release_never_the_newest(
    tmp_path: Path,
) -> None:
    # KL-17's shape: 1.3.1, cut from 1.3.0, is tagged at 250 and merged at 260, after 1.4.0 at
    # 200 and before 1.5.0 at 300. At --releases 2 the window check passes with old pin 1.4.0.
    clone, merge = _maintenance(tmp_path, tag_time=250, merge_time=260)
    releases = _releases(_tagged(clone, "origin/main"))
    assert [r.name for r in releases] == ["1.5.0", "1.3.1", "1.4.0", "1.3.0"]
    assert _window_holds(clone, releases, 2) == (True, {"1.5.0", "1.3.1"})
    fix, mainline, old_pin = (
        _commit_of(clone, tag) for tag in ("1.3.1", "1.5.0", "1.4.0")
    )
    assert _credited(clone, releases, 2, fix) == "1.3.1"
    assert _credited(clone, releases, 2, mainline) == "1.5.0"
    assert _credited(clone, releases, 2, old_pin) is None
    # All the old pin's release holds came before the window, not its own commit alone.
    assert _credited(clone, releases, 2, _commit_of(clone, "1.3.0")) is None
    assert _credited(clone, releases, 2, "0" * 40) is None
    # Control, the reading the section replaced: three dots from the previous release by date
    # credit 1.5.0 with 1.4.0's file, which shipped before the window.
    three_dots = _git(clone, "diff", "--name-only", f"{fix}...{mainline}")
    assert "b.txt" in three_dots.split()
    # A release is held by any of its tags, whose spelling need not be its name.
    _git(clone, "tag", "v1.3.1", fix)
    _git(clone, "tag", "-d", "1.3.1")
    respelled = _releases(_tagged(clone, "origin/main"))
    assert respelled[1].name == "1.3.1" and respelled[1].tags == ("v1.3.1",)
    assert _credited(clone, respelled, 2, fix) == "1.3.1"
    # So is the old pin's; and the oldest release is the tag list's, not the lowest version.
    _git(clone, "tag", "v1.4.0", old_pin)
    _git(clone, "tag", "-d", "1.4.0")
    _git(clone, "tag", "1.6.0", merge)
    three = _releases(_tagged(clone, "origin/main"))
    assert [r.name for r in three] == ["1.5.0", "1.6.0", "1.3.1", "1.4.0", "1.3.0"]
    assert _window_holds(clone, three, 3) == (True, {"1.5.0", "1.6.0", "1.3.1"})
    assert _credited(clone, three, 3, old_pin) is None
    assert _credited(clone, three, 3, merge) == "1.6.0"
    # A commit that no window release holds credits nothing.
    _git(clone, "tag", "-d", "1.5.0")
    assert _credited(clone, respelled, 2, mainline) is None


def test_a_commit_merged_forward_is_credited_once_to_the_oldest_release_that_holds_it(
    tmp_path: Path,
) -> None:
    # 1.3.1, cut from 1.3.0 and tagged at 150, is merged into main at 250, after 1.4.0 at 200.
    # The window check passes at --releases 3; each commit goes to the oldest release holding it.
    clone, merge = _maintenance(tmp_path, tag_time=150, merge_time=250)
    releases = _releases(_tagged(clone, "origin/main"))
    assert [r.name for r in releases] == ["1.5.0", "1.4.0", "1.3.1", "1.3.0"]
    assert _window_holds(clone, releases, 3) == (True, {"1.5.0", "1.4.0", "1.3.1"})
    credits = {
        tag: _credited(clone, releases, 3, _commit_of(clone, tag))
        for tag in ("1.3.1", "1.4.0", "1.5.0")
    }
    assert credits == {"1.3.1": "1.3.1", "1.4.0": "1.4.0", "1.5.0": "1.5.0"}
    assert _credited(clone, releases, 3, merge) == "1.5.0"
    # Control: two dots from the previous release by date credit 1.4.0, which never held it,
    # with the fix.
    window = list(reversed(releases[:3]))
    two_dots = _git(clone, "diff", "--name-only", window[0].commit, window[1].commit)
    assert "fix.txt" in two_dots.split()


def _skewed(tmp_path: Path) -> tuple[Path, list[str]]:
    """1.3.0, 1.4.0, 1.5.0 and 1.6.0 in one line at 100, 250, 240 and 400, so 1.5.0's commit is
    dated before the 1.4.0 it descends from. The clone, and the four commits."""
    origin = _origin(tmp_path)
    commits: list[str] = []
    for name, time, tag in (
        ("a", 100, "1.3.0"),
        ("b", 250, "1.4.0"),
        ("c", 240, "1.5.0"),
        ("d", 400, "1.6.0"),
    ):
        commits.append(_commit(origin, name, time))
        _git(origin, "tag", tag, commits[-1])
    return _clone(origin, tmp_path), commits


def test_a_commit_date_that_runs_backwards_does_not_move_a_credit(
    tmp_path: Path,
) -> None:
    clone, commits = _skewed(tmp_path)
    releases = _releases(_tagged(clone, "origin/main"))
    # By commit time 1.4.0 is newer than 1.5.0, which descends from it, and the check passes.
    assert [r.name for r in releases] == ["1.6.0", "1.4.0", "1.5.0", "1.3.0"]
    assert _window_holds(clone, releases, 3) == (True, {"1.6.0", "1.5.0", "1.4.0"})
    credits = [_credited(clone, releases, 3, commit) for commit in commits]
    assert credits == [None, "1.4.0", "1.5.0", "1.6.0"]


def test_a_short_id_another_object_shares_is_credited_by_its_commit(
    tmp_path: Path,
) -> None:
    origin = _origin(tmp_path)
    for name, time, tag in (("a", 100, "1.3.0"), ("b", 200, "1.4.0")):
        _git(origin, "tag", tag, _commit(origin, name, time))
    clone = _clone(origin, tmp_path)
    commit = _commit_of(clone, "1.4.0")
    short = commit[:4]
    # A blob whose id starts with the same 4 digits: about 65,000 tries on average.
    algorithm = _git(clone, "rev-parse", "--show-object-format").strip()
    body = next(
        body
        for body in (b"%d" % number for number in itertools.count())
        if hashlib.new(algorithm, b"blob %d\0%b" % (len(body), body))
        .hexdigest()
        .startswith(short)
    )
    (tmp_path / "blob").write_bytes(body)
    blob = _git(clone, "hash-object", "-w", str(tmp_path / "blob")).strip()
    # Control: the short id names both objects, so only a command that asks for a commit reads it.
    shared = _git(clone, "rev-parse", f"--disambiguate={short}").split()
    assert sorted(shared) == sorted([commit, blob])
    releases = _releases(_tagged(clone, "origin/main"))
    assert _credited(clone, releases, 1, short) == "1.4.0"


def test_the_readers_brief_lists_the_commit_behind_a_row_whose_file_was_renamed_later(
    tmp_path: Path,
) -> None:
    """The brief's own command: a release adds the mechanism, the next only renames its file. Without
    `--follow` the rename alone is listed, and the row is credited to the wrong release."""
    printed = _CANDIDATES.findall(_BRIEFS.read_text(encoding="utf-8"))
    assert len(printed) == 1, printed
    origin = _origin(tmp_path)
    old = _git(origin, "rev-parse", "HEAD").strip()
    added = _commit(origin, "guard", 10)
    _git(origin, "mv", "guard.txt", "moved.txt")
    _git(origin, "commit", "-q", "-m", "rename", time=20)
    renamed = _git(origin, "rev-parse", "HEAD").strip()
    command = _filled(
        printed[0], source=str(origin), old_pin=old, new_pin=renamed, path="moved.txt"
    )

    def listed(args: list[str]) -> list[str]:
        out = subprocess.run(
            args, capture_output=True, text=True, env=_environment(), check=True
        ).stdout
        return [_git(origin, "rev-parse", short).strip() for short in out.split()]

    assert listed(command) == [renamed, added]
    unfollowed = [arg for arg in command if arg != "--follow"]
    assert listed(unfollowed) == [renamed], "control: the shape needs --follow"
