"""`lint handoffs --resolve-anchors` says where git holds a cited commit, and when git could not say.

A hand-off's `## Durable anchors` are pointers into git. Whether a pointer resolves was the only
question the opt-in mode asked, and a commit that only a backup ref holds, or that no ref holds,
resolves today and is gone after the next prune. The mode now sorts every anchor that git reads as a
commit: held by HEAD, a branch, a remote-tracking branch or a tag (no finding); held only by refs
under `refs/backups/` or `refs/scrub-backup/` (a note); held by no ref (a note). A tree or blob id, a
`<rev>:<path>` and a path are accepted as before, and a token git cannot find keeps its old note.
Every finding is a note: the mode never fails a run on an anchor.

A run in which git cannot answer used to read as clean, because an undecidable anchor was skipped.
Under the flag it now prints a NOT CHECKED line and exits 2, unless a blocking finding already makes
it 1. A run that git did answer prints one line saying how many refs of each namespace it saw, since
backup refs are local and a fresh clone reads the same ids as unknown.

What each test holds: each class draws its note and names itself (a backup ref, a scrub-backup ref,
no ref); a commit that any other ref or HEAD holds draws none, a detached HEAD included, and one that
a branch holds beside a backup ref is not "only" a backup's; a HEAD that names no commit yet holds
nothing and is not git failing; the old verdicts for a non-commit object, a path and a fabricated id
are unchanged, and a brace expansion is never probed; the one-file run and the directory run report
the same classes; the refs line counts what git lists; a project that is not a checkout, and a
machine with no git, print NOT CHECKED and exit 2 even with no hand-off to read, and with a blocking
finding exit 1, under `lint all` too; a ref name that is not ASCII cannot break the output; and the
cost is one ref listing per run and one containment query per commit, counted from git's own trace.

WHAT KEEPS IT HONEST. Every "no note" assertion sits beside a case in the same repository that does
draw one, so a quiet result is quiet because of its class and not because the probe never ran. The
ref counts are compared with a second instrument, `git for-each-ref` given a prefix. The call counts
come from `GIT_TRACE`, which records each git process whatever started it, and a run without the flag
is shown to start none while the same run with it is shown to start some. The premise of every
"not a checkout" test (git really answers no there) is asserted before the lint is run. This file is
its own module, like the other hand-off tests, so a sibling session editing `test_checks.py` does not
collide with it.
"""

import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from lemmi_ai_kit import checks
from lemmi_ai_kit.cli import main

# A conforming note. `{anchors}` is the only part a test changes; Status is the last section.
_NOTE = """# Hand-off

## Scope
The one slice. Not the rest.

## Durable anchors
{anchors}

## Preconditions
- `git status --short` -> clean tree

## Verification
- `pytest -q` -> 0 failed

## Status
in-progress. The second half is not done.
"""

# One entry whose type the lint rejects, so a run of `lint all` has a blocking finding.
_BAD_CHANGELOG = """# AI Infrastructure Changelog

---

## 2026-08-22

### NOPE: a real entry with a type the lint rejects
- **What:** added a thing
- **Why:** it was needed
- **Files:** `a.md`
- **Affected workflows:** none
"""

_HANDOFF = ".ai/handoffs/2026-12-02-anchor-classes.md"


def _handoff(*anchors: str) -> str:
    return _NOTE.replace("{anchors}", "\n".join(f"- `{token}`" for token in anchors))


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _git(repo: Path, *args: str) -> str:
    """Run git in a fixture repository and return its stdout; fail loudly if it fails."""
    done = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *args,
        ],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, f"git {args}: {done.stderr}"
    return done.stdout.strip()


class _Repo:
    """A repository whose commits each stand in a different place git can hold them.

    `older` and `tip` are on the branch HEAD is on. `backup_only` is pointed at by
    `refs/backups/x` and by nothing else, `scrub_only` by `refs/scrub-backup/y` and by nothing
    else, and `unreferenced` by no ref: `commit-tree` writes the object and moves no ref.
    """

    def __init__(self, root: Path) -> None:
        root.mkdir(parents=True)
        self.root = root
        _git(root, "init", "-q")
        _git(root, "config", "user.name", "fixture")
        _git(root, "config", "user.email", "fixture@example.invalid")
        _write(root / "a.txt", "a\n")
        _write(root / "d" / "c.md", "c\n")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "older")
        self.older = _git(root, "rev-parse", "HEAD")
        _write(root / "b.txt", "b\n")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "tip")
        self.tip = _git(root, "rev-parse", "HEAD")
        self.tree = _git(root, "rev-parse", "HEAD^{tree}")
        self.blob = _git(root, "rev-parse", "HEAD:a.txt")
        self.backup_only = self.orphan("only a backup ref holds this")
        self.hold("refs/backups/x", self.backup_only)
        self.scrub_only = self.orphan("only a scrub-backup ref holds this")
        self.hold("refs/scrub-backup/y", self.scrub_only)
        self.unreferenced = self.orphan("no ref holds this")

    def orphan(self, message: str) -> str:
        """A new commit above the tip that no ref points at."""
        return _git(self.root, "commit-tree", self.tree, "-p", self.tip, "-m", message)

    def hold(self, ref: str, commit: str) -> None:
        _git(self.root, "update-ref", ref, commit)

    def with_handoff(self, *anchors: str) -> Path:
        _write(self.root / _HANDOFF, _handoff(*anchors))
        return self.root


def _notes(root: Path, *anchors: str) -> list[str]:
    """The messages `lint_handoff` raises for `anchors` with resolution on: all of them notes."""
    findings = checks.lint_handoff(_handoff(*anchors), "h.md", root)
    assert all(f.note for f in findings), "anchor resolution must never fail a run"
    return [f.message for f in findings]


def _about(notes: list[str], token: str) -> list[str]:
    return [note for note in notes if f"anchor {token!r} " in note]


def _lint(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str]:
    """`lint ...` run through the CLI: its exit code and everything it printed."""
    code = main(["lint", *argv])
    return code, capsys.readouterr().out


def _lines(out: str, prefix: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith(prefix)]


# --- the classes ---------------------------------------------------------------------------


def test_a_commit_only_a_backup_ref_holds_draws_a_note_that_names_the_ref(
    tmp_path: Path,
) -> None:
    """Fired first: until this note is seen, every quiet result below proves nothing."""
    repo = _Repo(tmp_path / "repo")

    notes = _about(_notes(repo.root, repo.backup_only), repo.backup_only)

    assert len(notes) == 1, notes
    assert "held only by a backup ref" in notes[0]
    assert "refs/backups/x" in notes[0]


def test_a_scrub_backup_ref_is_a_backup_ref_too(tmp_path: Path) -> None:
    repo = _Repo(tmp_path / "repo")

    notes = _about(_notes(repo.root, repo.scrub_only), repo.scrub_only)

    assert len(notes) == 1, notes
    assert "held only by a backup ref" in notes[0]
    assert "refs/scrub-backup/y" in notes[0]


def test_several_backup_refs_are_named_and_a_long_list_is_cut_and_counted(
    tmp_path: Path,
) -> None:
    """A commit that older backups each contain is held by every later one: name a few, count the rest."""
    repo = _Repo(tmp_path / "repo")
    for name in ("a", "b", "c", "d", "e"):
        repo.hold(f"refs/backups/more-{name}", repo.backup_only)

    notes = _about(_notes(repo.root, repo.backup_only), repo.backup_only)

    assert len(notes) == 1, notes
    assert "held only by backup refs" in notes[0]
    assert "refs/backups/more-a" in notes[0]
    assert "refs/backups/more-e" not in notes[0], "the long list is cut"
    assert re.search(r"and \d+ more", notes[0]), notes[0]


def test_a_commit_no_ref_holds_draws_a_note_that_says_so(tmp_path: Path) -> None:
    repo = _Repo(tmp_path / "repo")

    notes = _about(_notes(repo.root, repo.unreferenced), repo.unreferenced)

    assert len(notes) == 1, notes
    assert "held by no ref" in notes[0]
    assert "backup" not in notes[0], "no ref is not the backup class"


def test_a_commit_the_branch_holds_draws_no_note_beside_the_ones_that_do(
    tmp_path: Path,
) -> None:
    """The tip and its ancestor are held; the three commits beside them each draw their own."""
    repo = _Repo(tmp_path / "repo")
    held = [repo.tip, repo.older]
    drawn = [repo.backup_only, repo.scrub_only, repo.unreferenced]

    notes = _notes(repo.root, *held, *drawn)

    assert len(notes) == len(drawn), notes
    for token in held:
        assert _about(notes, token) == [], token
    for token in drawn:
        assert len(_about(notes, token)) == 1, token


def test_a_backup_ref_beside_a_branch_does_not_make_a_commit_a_backups_alone(
    tmp_path: Path,
) -> None:
    """'Only' is the word: the tip is under a backup ref as well and is still a held commit,
    and a backed-up commit that a tag also points at is held."""
    repo = _Repo(tmp_path / "repo")
    repo.hold("refs/backups/also", repo.tip)
    rescued = repo.orphan("a backup commit that a tag then keeps")
    repo.hold("refs/backups/rescued", rescued)
    repo.hold("refs/tags/kept", rescued)

    notes = _notes(repo.root, repo.tip, rescued, repo.backup_only)

    assert _about(notes, repo.tip) == []
    assert _about(notes, rescued) == []
    assert len(_about(notes, repo.backup_only)) == 1, (
        "the control must still draw its note"
    )


@pytest.mark.parametrize(
    "ref",
    [
        "refs/heads/feature/held",
        "refs/remotes/origin/feature",
        "refs/tags/v1",
        "refs/pull/7/head",
    ],
)
def test_a_commit_any_other_ref_holds_is_held(tmp_path: Path, ref: str) -> None:
    """A branch, a remote-tracking branch and a tag are the named holders; a ref in any other
    namespace (a fetched pull request here) is not a backup ref, so it holds a commit too."""
    repo = _Repo(tmp_path / "repo")
    commit = repo.orphan(f"held by {ref}")
    repo.hold(ref, commit)

    notes = _notes(repo.root, commit, repo.unreferenced)

    assert _about(notes, commit) == [], ref
    assert len(_about(notes, repo.unreferenced)) == 1, (
        "the control must still draw its note"
    )


def test_an_annotated_tag_holds_the_commit_it_points_at(tmp_path: Path) -> None:
    repo = _Repo(tmp_path / "repo")
    commit = repo.orphan("held by an annotated tag")
    _git(repo.root, "tag", "-a", "-m", "release", "v2", commit)

    notes = _notes(repo.root, commit, repo.unreferenced)

    assert _about(notes, commit) == []
    assert len(_about(notes, repo.unreferenced)) == 1


def test_head_holds_a_commit_when_it_is_detached_on_one_that_no_ref_holds(
    tmp_path: Path,
) -> None:
    """A checkout of a pull request's commit is detached, and no branch holds that commit."""
    repo = _Repo(tmp_path / "repo")
    _git(repo.root, "checkout", "-q", "--detach", repo.unreferenced)
    sibling = repo.orphan("a commit that the detached head does not reach")

    notes = _notes(repo.root, repo.unreferenced, sibling)

    assert _about(notes, repo.unreferenced) == []
    assert len(_about(notes, sibling)) == 1, "the control must still draw its note"


def test_an_anchor_that_names_a_ref_is_classed_by_the_commit_the_ref_points_at(
    tmp_path: Path,
) -> None:
    repo = _Repo(tmp_path / "repo")
    _git(repo.root, "branch", "feature/held", repo.tip)

    notes = _notes(repo.root, "feature/held", "refs/backups/x")

    assert _about(notes, "feature/held") == []
    backup = _about(notes, "refs/backups/x")
    assert len(backup) == 1, notes
    assert "held only by a backup ref" in backup[0]


def test_anchors_that_are_not_commits_keep_the_verdicts_they_always_had(
    tmp_path: Path,
) -> None:
    """A tree id, a blob id, `<rev>:<path>`, a path HEAD holds and a path that is only on disk
    are found; a fabricated id and a path that exists nowhere are the controls that are not."""
    repo = _Repo(tmp_path / "repo")
    _write(repo.root / "d" / "untracked.md", "u\n")
    found = [repo.tree, repo.blob, "HEAD:d/c.md", "d/c.md", "d/untracked.md"]
    lost = ["deadbee", "d/absent.md"]

    notes = _notes(repo.root, *found, *lost)

    assert len(notes) == len(lost), notes
    for token in found:
        assert _about(notes, token) == [], token
    for token in lost:
        (note,) = _about(notes, token)
        assert "does not resolve in git" in note


def test_a_brace_expansion_is_never_probed_and_a_path_line_citation_is_read_as_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two forms are not single git objects: a shell brace expansion names several files, none
    of them literal, and `path:line` names a file that exists and a suffix that does not."""
    repo = _Repo(tmp_path / "repo")
    trace = tmp_path / "git.trace"

    # GIT_TRACE is an input git reads: it appends one line per process git starts.
    monkeypatch.setenv("GIT_TRACE", str(trace))
    assert _notes(repo.root, "d/{c,x}.md") == []
    assert _git_calls(trace) == [], "a token with nothing to probe asks git nothing"

    notes = _notes(repo.root, "d/{c,x}.md", "d/c.md:1", "d/absent.md:7")

    assert _git_calls(trace), "the instrument must see git when a token is probed"
    assert len(notes) == 1, notes
    assert len(_about(notes, "d/absent.md:7")) == 1, (
        "the note quotes the anchor as written"
    )


# --- the run: the refs it saw, and the cost ---------------------------------------------------


def test_the_one_file_run_and_the_directory_run_report_the_same_classes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _Repo(tmp_path / "repo")
    root = repo.with_handoff(repo.tip, repo.backup_only, repo.unreferenced)

    dir_code, dir_out = _lint(
        capsys, "handoffs", "--resolve-anchors", "--project", str(root)
    )
    argv = ["handoffs", _HANDOFF, "--resolve-anchors", "--project", str(root)]
    one_code, one_out = _lint(capsys, *argv)

    assert dir_code == one_code == 0, "a note never fails a run"
    dir_lines = _lines(dir_out, _HANDOFF + ":")
    assert len(dir_lines) == 2, dir_out
    assert _lines(one_out, _HANDOFF + ":") == dir_lines
    assert any("held only by a backup ref" in line for line in dir_lines)
    assert any("held by no ref" in line for line in dir_lines)


def test_the_run_prints_one_line_counting_the_refs_it_saw(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _Repo(tmp_path / "repo")
    repo.hold("refs/remotes/origin/feature", repo.orphan("a remote-tracking branch"))
    repo.hold("refs/tags/v1", repo.orphan("a tag"))
    repo.hold("refs/pull/7/head", repo.orphan("a fetched pull request"))
    root = repo.with_handoff(repo.tip)

    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(root))

    assert code == 0, out
    (line,) = _lines(out, "anchor refs seen:")
    seen = {
        name: int(count)
        for name, count in re.findall(r"(heads|remotes|tags|backups|other) (\d+)", line)
    }
    # The second instrument asks git for each prefix, where the lint lists once and counts.
    namespaces = {
        "heads": ["refs/heads"],
        "remotes": ["refs/remotes"],
        "tags": ["refs/tags"],
        "backups": ["refs/backups", "refs/scrub-backup"],
    }
    listed = {
        name: len(
            _git(root, "for-each-ref", "--format=%(refname)", *prefixes).splitlines()
        )
        for name, prefixes in namespaces.items()
    }
    everything = len(_git(root, "for-each-ref", "--format=%(refname)").splitlines())
    listed["other"] = everything - sum(listed.values())
    assert seen == listed
    assert all(listed.values()), (
        "the fixture holds a ref in every namespace, so no count is vacuous"
    )


def _git_calls(trace: Path) -> list[str]:
    """Each git process the trace file recorded, as its command line without `git`."""
    if not trace.is_file():
        return []
    return [
        match.group(1)
        for line in trace.read_text(encoding="utf-8", errors="replace").splitlines()
        if (match := re.search(r"built-in: git (.+)$", line))
    ]


def test_without_the_flag_git_is_never_started_and_nothing_is_printed(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _Repo(tmp_path / "repo")
    root = repo.with_handoff(repo.tip, repo.unreferenced)
    off, on = tmp_path / "off.trace", tmp_path / "on.trace"

    # GIT_TRACE is an input git reads: it appends one line per process git starts.
    monkeypatch.setenv("GIT_TRACE", str(off))
    off_code, off_out = _lint(capsys, "handoffs", "--project", str(root))
    monkeypatch.setenv("GIT_TRACE", str(on))
    on_code, _ = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(root))

    assert off_code == on_code == 0
    assert _git_calls(off) == []
    assert _git_calls(on), "the instrument must see git when git is started"
    assert "anchor refs seen" not in off_out
    assert "NOT CHECKED" not in off_out


def test_a_run_lists_the_refs_once_and_asks_one_containment_query_per_commit(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two commits and a path and a fabricated id besides: what each kind of anchor costs."""
    repo = _Repo(tmp_path / "repo")
    commits = [repo.tip, repo.backup_only, repo.unreferenced]
    held = [repo.tip]
    others = ["d/c.md", "deadbee"]
    root = repo.with_handoff(*commits, *others)
    trace = tmp_path / "git.trace"

    # Set last: a fixture command run after this would be traced as the lint's own.
    monkeypatch.setenv("GIT_TRACE", str(trace))
    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(root))

    assert code == 0, out
    calls = _git_calls(trace)
    containment = [
        c for c in calls if c.startswith("for-each-ref") and "--contains" in c
    ]
    listing = [
        c for c in calls if c.startswith("for-each-ref") and "--contains" not in c
    ]
    assert len(containment) == len(commits)
    assert len(listing) == 1, "one ref listing per run, whatever the anchors"
    by_command = Counter(call.split()[0] for call in calls)
    assert by_command == {
        # one per run to ask whether git can answer, and one per anchor to read it as a commit
        "rev-parse": 1 + len(commits) + len(others),
        # the two probes that follow for an anchor that is not a commit
        "cat-file": 2 * len(others),
        "for-each-ref": len(commits) + 1,
        # asked only for a commit that no branch, remote-tracking branch or tag holds
        "merge-base": len(commits) - len(held),
    }, calls
    assert sum(by_command.values()) == len(calls)


def test_the_ref_listing_is_asked_once_however_often_it_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _Repo(tmp_path / "repo")
    resolver = checks.AnchorResolver(repo.root)
    trace = tmp_path / "git.trace"

    # GIT_TRACE is an input git reads: it appends one line per process git starts.
    monkeypatch.setenv("GIT_TRACE", str(trace))
    first, second = resolver.census(), resolver.census()

    assert first is not None
    assert first == second
    assert resolver.not_checked is None
    listings = [c for c in _git_calls(trace) if c.startswith("for-each-ref")]
    assert len(listings) == 1, listings


def test_an_unborn_head_holds_nothing_and_is_not_mistaken_for_git_failing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """After `checkout --orphan` HEAD names no commit: `merge-base` exits 128 for it, which is
    an answer ("HEAD holds nothing") and not git failing. The old branch still holds the tip."""
    repo = _Repo(tmp_path / "repo")
    _git(repo.root, "checkout", "-q", "--orphan", "fresh")
    root = repo.with_handoff(repo.tip, repo.unreferenced)

    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(root))

    assert code == 0, out
    assert _lines(out, "NOT CHECKED") == []
    assert len(_lines(out, "anchor refs seen:")) == 1
    notes = _lines(out, _HANDOFF + ":")
    assert len(notes) == 1, out
    assert repo.unreferenced in notes[0]
    assert "held by no ref" in notes[0]


# --- a run git could not answer ---------------------------------------------------------------


def _not_a_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *anchors: str
) -> Path:
    """A project folder that no git answers for, holding one hand-off citing `anchors`, or
    none when there are none.

    `GIT_CEILING_DIRECTORIES` is an input git reads: it stops git looking for a checkout above
    the folder, so the answer does not depend on where this machine keeps its temporary files.
    The premise is asserted, so a machine where git finds a checkout anyway fails here and not
    as a wrong verdict below.
    """
    root = tmp_path / "plain"
    (root / ".ai").mkdir(parents=True)
    if anchors:
        _write(root / _HANDOFF, _handoff(*anchors))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    probe = subprocess.run(
        ["git", "rev-parse", "--git-dir"], cwd=root, capture_output=True, check=False
    )
    assert probe.returncode != 0, "this folder must not be inside a git checkout"
    return root


def test_a_project_that_is_not_a_checkout_is_not_checked_and_exits_two(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _Repo(tmp_path / "repo")
    in_a_checkout = repo.with_handoff("d/c.md", "deadbee")
    plain = _not_a_checkout(tmp_path, monkeypatch, "d/c.md", "deadbee")
    flag = ["handoffs", "--resolve-anchors", "--project"]

    # The same hand-off in a checkout: git answers, so the run says what it saw.
    code, out = _lint(capsys, *flag, str(in_a_checkout))
    assert code == 0, out
    assert len(_lines(out, "anchor refs seen:")) == 1
    assert _lines(out, "NOT CHECKED") == []

    code, out = _lint(capsys, *flag, str(plain))

    assert code == 2, out
    (line,) = _lines(out, "NOT CHECKED")
    assert "anchor resolution" in line
    assert "not a git checkout" in line
    assert _lines(out, "anchor refs seen:") == []
    assert "LINT PASSED" not in out, "a run that checked nothing is not a pass"
    assert "LINT FAILED" not in out, "and no finding failed it"
    assert "LINT NOT CHECKED" in out


def test_a_folder_that_is_not_a_checkout_is_not_checked_even_with_no_anchor_to_read(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The flag asked git a question, and a run git cannot answer says so whatever the
    hand-offs hold -- here there is no hand-off at all, which the run names as well."""
    plain = _not_a_checkout(tmp_path, monkeypatch)
    assert not (plain / ".ai" / "handoffs").exists()

    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(plain))

    assert code == 2, out
    assert len(_lines(out, "NOT CHECKED")) == 1
    assert "--- handoffs: 0 finding(s), 0 file(s), " in out
    assert out.splitlines()[-2:] == [
        "nothing to check, not counted as passed: no hand-off note found in .ai/handoffs/",
        "LINT NOT CHECKED (0 finding(s)): anchor resolution did not run",
    ]


def test_a_blocking_finding_still_exits_one_and_the_not_checked_line_is_still_printed(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plain = _not_a_checkout(tmp_path, monkeypatch, "d/c.md")
    broken = _handoff("d/c.md").replace("- `pytest -q` -> 0 failed", "- `pytest -q`")
    _write(plain / _HANDOFF, broken)

    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(plain))

    assert code == 1, out
    assert len(_lines(out, "NOT CHECKED")) == 1
    assert "LINT FAILED (1 finding(s))" in out


def test_a_machine_with_no_git_is_not_checked_either(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _Repo(tmp_path / "repo")
    root = repo.with_handoff(repo.tip)

    # Simulates a missing tool: with PATH pointing at a folder that is not there, the process
    # cannot start git at all. The folder is a real checkout, so this is the only reason.
    monkeypatch.setenv("PATH", str(tmp_path / "no-such-bin"))
    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(root))

    assert code == 2, out
    (line,) = _lines(out, "NOT CHECKED")
    assert "could not be started" in line
    assert "not a git checkout" not in line


def test_lint_all_gives_not_checked_the_same_precedence_as_a_single_target(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Blocking (1) beats not checked (2), which beats clean (0), and the exit code is never a sum."""
    plain = _not_a_checkout(tmp_path, monkeypatch, "d/c.md")

    code, out = _lint(capsys, "all", "--project", str(plain))
    assert code == 0, (
        "without the flag nothing is asked of git, so nothing is unchecked"
    )
    assert "LINT PASSED (0 finding(s))" in out
    assert "NOT CHECKED" not in out

    code, out = _lint(capsys, "all", "--resolve-anchors", "--project", str(plain))
    assert code == 2, out
    assert len(_lines(out, "NOT CHECKED")) == 1
    assert "LINT FAILED" not in out

    _write(plain / ".ai" / "ai-changelog.md", _BAD_CHANGELOG)
    code, out = _lint(capsys, "all", "--resolve-anchors", "--project", str(plain))
    assert code == 1, out
    assert len(_lines(out, "NOT CHECKED")) == 1
    assert "LINT FAILED (1 finding(s))" in out


def test_a_ref_name_that_is_not_ascii_cannot_break_the_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every emitted line is ASCII, and a note now quotes a ref name out of the repository."""
    repo = _Repo(tmp_path / "repo")
    commit = repo.orphan("held by a backup ref with an accented name")
    repo.hold("refs/backups/café", commit)
    root = repo.with_handoff(commit)

    code, out = _lint(capsys, "handoffs", "--resolve-anchors", "--project", str(root))

    assert code == 0, out
    assert out.isascii(), out
    assert "held only by a backup ref" in out
