"""The pre-publish guard: refuse to publish while the payload carries anything git does not.

An install from a local folder takes the WORKING TREE, not the git tree. V-1 measured it: 117 files
shipped from `plugins/core` against 107 tracked, the extra eight being six gitignored
`.pyc` and two uncommitted template drafts that happened to be sitting there when the
install ran. Nothing tracked was *missing*, so the leak is one-directional and silent --
the install looks complete because it is complete, plus extra. The copy does not care
what the extra files are; several sessions write this one checkout, and it has been
dirty at every measurement taken. Claude Code 2.1.358 even reads such a folder itself and not
the copy it makes (tried 2027-01-01), so a file that comes into it after the install reaches
the next session too.

A fourth probe asks history instead of the tree: has a pack's payload changed since its
version string was set? Kit content moved from 906622e to 42dc8fb under one unchanged
version, the plugin manager answered "already at latest", and a consumer refreshed all
five plugin caches by hand. See `version_drift`.

Three file probes, the version probe, and the rules they follow:

**No escape hatch.** The whole-repo probe demands an EMPTY `git status --porcelain` --
not "only my files", empty. A flag to excuse a path would restore the judgement call
("that draft is fine") that the guard exists to remove, and that judgement gets made by
whoever is publishing, about their own mess, under time pressure.

**Cannot-measure is never clean.** No git, not a work tree, no marketplace manifest, or
a payload pathspec matching nothing tracked -- each raises rather than returning an
empty finding list. A gate that scans nothing reports green forever, and a green
detector nobody can fail is worse than no detector, because it gets trusted.

**The payload is read from the marketplace manifests, not written down here.** A pack
added to `.claude-plugin/marketplace.json` or `.agents/plugins/marketplace.json` comes
under the guard by that fact alone. Both are read and unioned: the two hosts disagree on
source syntax (a bare string vs `source.path`), and a pack listed to only one of them
still ships to that one.

**Every refusal names its remedy, and applies none of them.** A guard that says no
without saying what to run hands the publisher a dead end at the worst possible moment,
and that dead end is the pressure that produces an escape hatch later -- so refusing and
remediating are one control, not two. Naming the fix costs nothing and removes the
motive. *Running* it is refused just as firmly: `git clean -Xdf` and `git commit` are
decisions about what the world should contain, and a check that quietly makes them turns
"the tree is clean" from a fact the publisher established into a side effect of asking.

**Every path printed is repo-relative and ASCII**, per the portability rules in
`checks.py` -- this output gets pasted into hand-offs, and a guard that crashes a legacy
code-page console while reporting is worse than no guard.

One tension, stated rather than worked around. Importing this module writes
`__pycache__/publish.cpython-311.pyc` under `plugins/`, which this module would then
refuse to publish -- the ignored count under `plugins/` was measured going from six to
seven the first time it was imported. So the guard cannot be self-tested by running it
after importing it, and a green self-run is not evidence of anything.

The obvious fix is to exempt `__pycache__`. It is refused: six `.pyc` files under
`plugins/core/src/` ARE the original finding, and a guard blind to the exact bytes that
motivated it is a gate that reports green for a reason unrelated to what it measures.

**An earlier version of this note said the tension was "resolved by *when* the guard runs
-- immediately before publishing, on a tree cleaned for publishing". That was wrong, and
was measured wrong on a clean clone.** Cleaning first does not help, because the guard
re-creates the files between the clean and the probe: from zero `.pyc`, a plain run
reports `gitignored in the payload (7)` and exits 1, having written all seven itself. The
gate was unpassable by construction, and the printed `git clean` remedy could not clear
it. See `writes_bytecode_into_payload` for the measurements, including why no in-process
fix reaches zero.

What resolves it is *how* the guard is invoked -- `python -B -m lemmi_ai_kit
publish-check`, which passes -- so the tool now detects the condition and prints that
command beside the `git clean` it would otherwise leave the operator running in a loop.
Disclosure rather than exemption: an unpassable gate is the strongest possible pressure
toward the `__pycache__` exemption refused above, which is the one edit that would
actually blind it.

`tests/test_publish.py` asserts against throwaway checkouts, and asserts only
measurability, never cleanliness, against this one -- a deliberate choice that is also
exactly why the suite could not have caught this: the single test in the real tree was
designed not to look at the verdict.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

from lemmi_ai_kit.checks import another_git_dir, git_environment, unused_git_dir
from lemmi_ai_kit.programs import find_program

_GIT_TIMEOUT_SECONDS = 30

# Read in this order; results are unioned. Claude spells a source as a bare relative
# string, Codex as an object with `path`. `_source_path` accepts both.
MARKETPLACE_MANIFESTS: tuple[str, ...] = (
    ".claude-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
)

_WORKTREE = "working tree"

# Where a pack keeps its version string. Each host reads only its own manifest, so each
# is held to the payload separately: restamping one leaves the other host's copies stale.
HOST_MANIFESTS: tuple[str, ...] = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
)

DRIFT_LABEL = "payload changed since its version was set"
DRIFT_CONSEQUENCE = (
    "a copy installed at that version is told it is already the latest, "
    "so these never reach it"
)


class PublishCheckError(RuntimeError):
    """The guard could not measure. Reported as exit 2 -- never as a pass."""


@dataclass(frozen=True)
class Probe:
    """One question asked of git, what a non-empty answer means, and how to clear it."""

    label: str
    argv: tuple[str, ...]
    consequence: str
    remedy: tuple[str, ...]


@dataclass(frozen=True)
class ProbeResult:
    probe: Probe
    paths: tuple[str, ...]

    @property
    def blocks(self) -> bool:
        return bool(self.paths)

    @property
    def collapsed(self) -> tuple[str, ...]:
        """Entries git reports as a whole directory instead of file by file.

        With `-uall` in play only ONE thing still does this: a nested git repository.
        Git will not look inside another repo, so it reports the directory and stops --
        `plugins/core/skills/nested/`, one entry, however many files are in there. A
        vendored clone or someone's scratch checkout is exactly that shape, and the copy
        would take all of it.

        The entry still blocks, which is what matters. What it cannot do is say how many
        files it stands for, so every count derived from it is a floor.
        """
        return tuple(path for path in self.paths if path.endswith("/"))


@dataclass(frozen=True)
class VersionDrift:
    """One pack's version string, the commits that set it, what changed since, and what the summary
    adds where those commits may be another repository's (`checks.another_git_dir`).

    `set_at` is empty while the version is in no commit yet: a restamp still sitting in
    the working tree, which the working-tree probe already blocks on.
    """

    pack: str
    version: str
    set_at: tuple[str, ...]
    paths: tuple[str, ...]
    unused: str = ""

    @property
    def blocks(self) -> bool:
        return bool(self.paths)

    @property
    def summary(self) -> str:
        """One line per pack, printed blocked or not: the probe's scan surface."""
        if not self.set_at:
            return f"{self.pack}: {self.version} is in no commit yet, so nothing to compare"
        where = ", ".join(sha[:7] for sha in self.set_at)
        since = f"{len(self.paths)} changed since" if self.paths else "unchanged since"
        return f"{self.pack}: {self.version}, set at {where}: {since}{self.unused}"


@dataclass(frozen=True)
class Report:
    """Everything the guard measured, so the caller renders it without re-running git."""

    root: Path
    payload: tuple[str, ...]
    tracked: int
    results: tuple[ProbeResult, ...]
    drift: tuple[VersionDrift, ...]

    @property
    def blocked(self) -> bool:
        return any(result.blocks for result in self.results) or bool(self.drifted)

    @property
    def drifted(self) -> tuple[VersionDrift, ...]:
        return tuple(record for record in self.drift if record.blocks)

    @property
    def _payload_probes(self) -> tuple[ProbeResult, ...]:
        return tuple(r for r in self.results if r.probe.label != _WORKTREE)

    @property
    def extra(self) -> int:
        """Payload files a `plugin install` would copy that git does not track.

        Probes 2 and 3 are disjoint by construction -- `--others` without `--ignored`
        excludes ignored files -- so this is a sum, not a union. Verified rather than
        assumed: an untracked tree and an ignored `.pyc` under the same pack appear in
        exactly one probe each.

        A FLOOR, not a total, whenever `undercounts` is true. See `ProbeResult.collapsed`.
        """
        return sum(len(r.paths) for r in self._payload_probes)

    @property
    def undercounts(self) -> bool:
        """Is `extra` a floor rather than a total?

        The number must not be printed bare when this is true. A guard whose whole
        subject is "what actually ships" cannot report a count that is silently low --
        that is the same class of defect as the leak it exists to catch.
        """
        return any(result.collapsed for result in self._payload_probes)


def _git(root: Path, argv: tuple[str, ...], *, stdin: bytes | None = None) -> bytes:
    """Run git in `root`, or raise. Bytes, never `text=True`: that decodes by locale.

    `MSYS_NO_PATHCONV` stops a Git-for-Windows shell rewriting the pathspecs into
    absolute Windows paths, which would silently match nothing.

    A hook's `GIT_DIR` does not choose the repository (`git_environment`). For a checkout that
    only `GIT_DIR` leads to, the repository around it answers, or none: a refusal then names
    the variable, and where the one around it tracks the payload too, that one is measured and
    each pack's version line names the variable. The check can then pass on a file that the
    checkout's own repository does not track, when the one around it does.

    No file monitor starts: the repository can name any program as one, and git believes what it says
    of the changed files.
    """
    try:
        completed = subprocess.run(
            (find_program("git"), "-c", "core.fsmonitor=", *argv),
            cwd=root,
            input=stdin,
            capture_output=True,
            env=git_environment(),
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise PublishCheckError(
            f"git could not be run in {root}, so nothing was verified: {exc}"
        ) from exc
    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", "replace").strip().splitlines()
        detail = stderr[0] if stderr else f"exit {completed.returncode}"
        raise PublishCheckError(
            f"git {' '.join(argv)} failed: {detail}{unused_git_dir()}"
        )
    return completed.stdout


def _records(raw: bytes) -> tuple[str, ...]:
    """Split NUL-separated git output.

    `errors="replace"` so a mis-encoded filename stays reportable instead of taking the
    guard down -- the count is what blocks, and a lossy name still identifies the file.

    One caveat, harmless here: `status --porcelain -z` emits a rename as two records,
    the second being the bare source path with no status prefix. It reads as an extra
    line naming a real file, and this probe only needs empty-or-not.
    """
    return tuple(
        chunk.decode("utf-8", "replace") for chunk in raw.split(b"\0") if chunk
    )


def checkout_root(start: Path | None = None) -> Path:
    """Nearest ancestor holding `.git`.

    Deliberately not `checks.find_project_root`, which prefers `.ai/` -- in a monorepo
    that resolves to a subproject, and every probe below is a question about a git
    checkout, not about a project.
    """
    base = (start or Path.cwd()).resolve()
    for candidate in (base, *base.parents):
        if (candidate / ".git").exists():
            return candidate
    raise PublishCheckError(f"not inside a git checkout: {base}")


def _source_path(raw: object) -> str | None:
    """The relative payload path from one marketplace entry's `source`, in either syntax."""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, dict):
        path = cast(dict[str, object], raw).get("path")
        return path if isinstance(path, str) else None
    return None


def payload_roots(root: Path) -> tuple[str, ...]:
    """Repo-relative pathspecs for everything a `plugin install` would copy.

    Raises when no manifest names a payload: `publish-check` outside this repo's layout
    has nothing to check, and "nothing to check" must not render as clean.
    """
    found: set[str] = set()
    read: list[str] = []
    for relative in MARKETPLACE_MANIFESTS:
        path = root / relative
        if not path.is_file():
            continue
        try:
            raw_text = path.read_text(encoding="utf-8-sig")
            data = cast(object, json.loads(raw_text))
        except (UnicodeDecodeError, OSError, json.JSONDecodeError) as exc:
            # Not skipped: an unreadable manifest is a payload we cannot enumerate, and
            # continuing would under-scope the guard to whatever the other file listed.
            raise PublishCheckError(f"{relative} could not be read: {exc}") from exc
        read.append(relative)
        if not isinstance(data, dict):
            raise PublishCheckError(f"{relative} is not a JSON object")
        plugins = cast(dict[str, object], data).get("plugins")
        if not isinstance(plugins, list):
            raise PublishCheckError(f"{relative} has no `plugins` list")
        for entry in cast(list[object], plugins):
            if not isinstance(entry, dict):
                continue
            source = _source_path(cast(dict[str, object], entry).get("source"))
            if source is None:
                continue
            spec = source.removeprefix("./").rstrip("/") or "."
            if spec.startswith("/") or ".." in Path(spec).parts:
                raise PublishCheckError(
                    f"{relative}: source escapes the repository: {source!r}"
                )
            found.add(spec)

    if not read:
        raise PublishCheckError(
            "no marketplace manifest found ("
            + ", ".join(MARKETPLACE_MANIFESTS)
            + f") under {root} -- this is not a checkout of the kit"
        )
    if not found:
        raise PublishCheckError(
            f"{', '.join(read)} list no plugin sources, so the payload is unknown"
        )
    # A `./` source means the whole repo ships; it subsumes every sibling pathspec, and
    # keeping both would double-count the files beneath them.
    return (".",) if "." in found else tuple(sorted(found))


def writes_bytecode_into_payload(root: Path, payload: tuple[str, ...]) -> bool:
    """Does running this command drop bytecode into the very payload it measures?

    True in the ordinary case, and that is the whole problem: this package sits at
    `${CLAUDE_PLUGIN_ROOT}/src/lemmi_ai_kit`, i.e. *inside* the pack directory the
    marketplace declares as the payload, so importing it writes seven `.pyc` into the
    very tree being measured -- and CPython writes a module's cache entry *before* the
    module body executes, so they land before any line of this file runs.

    Measured on a clean clone: `git clean -Xdf` then `python -m lemmi_ai_kit
    publish-check` reports `gitignored in the payload (7)` and exits 1, having created
    all seven itself. The same invocation under `-B` exits 0. **So the gate was
    unpassable by construction, and `git clean` alone can never clear it.**

    There is no in-process fix: setting `sys.dont_write_bytecode` at the top of
    `__init__.py` takes it from seven to ONE, never zero, because `__init__.pyc` is
    written before that assignment runs. Measured too. The flag has to be on the
    interpreter -- `-B`, or `PYTHONDONTWRITEBYTECODE=1` -- which is why this function
    exists to *report* the condition rather than to fix it.
    """
    if sys.dont_write_bytecode:
        return False
    try:
        here = Path(__file__).resolve()
        base = root.resolve()
    except OSError:  # pragma: no cover - unresolvable path
        return False
    return any(
        here.is_relative_to(base if spec == "." else base / spec) for spec in payload
    )


def _probes(
    payload: tuple[str, ...], *, self_written: bool = False
) -> tuple[Probe, ...]:
    spec = " ".join(payload)
    # Ordered so the operator reads the destructive command first and the reason it is
    # not sufficient immediately after -- the reverse order invites a clean-and-publish.
    bytecode_remedy: tuple[str, ...] = (
        (
            "NOT SUFFICIENT ON ITS OWN HERE. This command imports the package from",
            "inside the payload, so a plain re-run recreates every .pyc it just asked",
            "you to delete. Measure without writing any:",
            "  uv run python -B -m lemmi_ai_kit publish-check",
            "  (or set PYTHONDONTWRITEBYTECODE=1)",
        )
        if self_written
        else ()
    )
    return (
        Probe(
            # `-uall` is load-bearing, not tidiness. Without it git collapses an
            # untracked directory to a single entry, so a six-file drop under a pack
            # reported as "working tree (1)" -- a guard about what ships, undercounting
            # what ships, by six to one. Measured; there is a test.
            label=_WORKTREE,
            argv=("status", "--porcelain", "-uall", "-z"),
            consequence="whoever publishes ships whatever is dirty at that instant",
            remedy=(
                "decide per file, then re-run:",
                "  keep it:    git add -- <path> && git commit -- <path>",
                "  not yours, or not ready: leave it, and install or publish only from a fresh",
                "  clone of the commit, never from this checkout (an install from here takes this",
                "  working tree, edit included, and Claude Code goes on reading it here, so a clone",
                "  that you install from has to stay as well);",
                "  from the repository root: git clone --no-local . <a folder outside this checkout>",
                "a dirty TRACKED file ships MODIFIED from this checkout -- leaving it is safe",
                "only if nothing is installed or published from here",
            ),
        ),
        Probe(
            label="untracked in the payload",
            argv=("ls-files", "--others", "--exclude-standard", "-z", "--", *payload),
            consequence="reaches every adopter, in no commit, reviewed by no one",
            remedy=(
                "should ship:     git add -- <path> && git commit -- <path>",
                "should not ship: if you wrote it, move it outside " + spec + ";",
                "                 if not, leave it and install or publish only from a fresh clone;",
                "                 from the repository root: git clone --no-local . <a folder outside this checkout>",
                "adding it to .gitignore does NOT stop it shipping -- it only moves it",
                "into the next probe, which is the whole reason that probe exists",
            ),
        ),
        Probe(
            label="gitignored in the payload",
            argv=(
                "ls-files",
                "--others",
                "--ignored",
                "--exclude-standard",
                "-z",
                "--",
                *payload,
            ),
            consequence="ignored by git is not excluded by the copy -- __pycache__ ships",
            remedy=(
                f"preview: git clean -Xdn -- {spec}",
                f"delete:  git clean -Xdf -- {spec}",
                "-X removes ONLY ignored files, so tracked and untracked work survives.",
                "Read the preview before the delete: this is the one remedy here that",
                "destroys something.",
                *bytecode_remedy,
            ),
        ),
    )


def _read_manifest(raw: bytes | None) -> tuple[str, str] | None:
    """One manifest's non-empty `version` and all its other fields, or None without one.

    The other fields come back as canonical JSON text: indentation and key order do not
    count, and `true` differs from `1`, which Python would call equal.
    """
    if raw is None:
        return None
    try:
        data = cast(object, json.loads(raw.decode("utf-8-sig")))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    fields = cast(dict[str, object], data)
    version = fields.pop("version", None)
    if not isinstance(version, str) or not version:
        return None
    return version, json.dumps(fields, sort_keys=True)


def _worktree_manifest(root: Path, manifest: str) -> tuple[str, str] | None:
    """What an install would copy from `manifest`; None when the file is absent.

    Present but unreadable raises: that version cannot be held to anything.
    """
    path = root / manifest
    if not path.is_file():
        return None
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PublishCheckError(f"{manifest} could not be read: {exc}") from exc
    found = _read_manifest(raw)
    if found is None:
        raise PublishCheckError(
            f"{manifest} carries no readable `version` string, so whether the payload "
            "changed since it was set cannot be measured"
        )
    return found


def _blobs(root: Path, names: tuple[str, ...]) -> tuple[bytes | None, ...]:
    """Each `<commit>:<path>` from one `git cat-file --batch`; None where it is missing.

    One process for a pack's whole manifest history rather than one per commit: a git
    process costs tens of milliseconds on Windows, and this runs for every pack.
    """
    if not names:
        return ()
    request = "".join(f"{name}\n" for name in names).encode("utf-8")
    raw = _git(root, ("cat-file", "--batch"), stdin=request)
    found: list[bytes | None] = []
    at = 0
    try:
        for _ in names:
            end = raw.index(b"\n", at)
            header = raw[at:end].split(b" ")
            at = end + 1
            if header[-1] == b"missing":
                found.append(None)
                continue
            size = int(header[2])
            found.append(raw[at : at + size])
            at += size + 1
    except (ValueError, IndexError) as exc:
        raise PublishCheckError(
            f"git cat-file --batch answered in a shape this guard cannot read: {exc}"
        ) from exc
    return tuple(found)


def _pack_drift(root: Path, spec: str) -> VersionDrift:
    manifests = tuple(
        host if spec == "." else f"{spec}/{host}" for host in HOST_MANIFESTS
    )
    measured: dict[str, tuple[str, str]] = {}
    for manifest in manifests:
        found = _worktree_manifest(root, manifest)
        if found is not None:
            measured[manifest] = found
    if not measured:
        raise PublishCheckError(
            f"{spec}: no host manifest ({', '.join(HOST_MANIFESTS)}) carries a version, "
            "so whether its payload changed since that version was set cannot be measured"
        )

    # Every commit that touched a manifest, with its parents. `--full-history` because by
    # default git leaves out the side of a merge that the result does not equal, and a
    # version set there with it. `--no-show-signature` keeps a `log.showSignature` config
    # from interleaving GPG output with the hashes.
    log = _records(
        _git(
            root,
            ("log", "--format=%H %P", "-z", "--full-history", "--no-show-signature")
            + ("--", *manifests),
        )
    )
    parents_of = {sha: parents for sha, *parents in (line.split() for line in log)}
    commits = tuple(dict.fromkeys(sha for line in log for sha in line.split()))
    names = tuple(f"{sha}:{path}" for sha in commits for path in manifests)
    # `./` has git count the path from `root`; without it git counts from the top of the
    # repository, and for a checkout below that top no commit holds the manifest.
    asked = tuple(f"{sha}:./{path}" for sha in commits for path in manifests)
    blobs = dict(zip(names, _blobs(root, asked), strict=True))
    held = {name: _read_manifest(raw) for name, raw in blobs.items()}

    set_at: dict[str, None] = {}  # ordered and deduplicated across the hosts
    changed: set[str] = set()
    for manifest, now in measured.items():
        carrying = {
            sha
            for sha in commits
            if (then := held[f"{sha}:{manifest}"]) is not None and then[0] == now[0]
        }
        # A commit set the version if it carries it and none of its parents does.
        starts = tuple(
            sha
            for sha, parents in parents_of.items()
            if sha in carrying and carrying.isdisjoint(parents)
        )
        set_at.update(dict.fromkeys(starts))
        # The version is the same on both sides, so a difference is in another field.
        if any(held[f"{sha}:{manifest}"] != now for sha in starts):
            changed.add(manifest)
        # A manifest that is gone has no version of its own left. It counts as deleted
        # under this one if any commit that carried this one still held it.
        changed.update(
            gone
            for gone in manifests
            if gone not in measured
            and any(blobs[f"{sha}:{gone}"] is not None for sha in carrying)
        )

    # Against the WORKING TREE, which is what an install copies: in a fresh clone that is
    # the commit being pushed, in the real checkout it includes uncommitted edits.
    # `--relative` names each file from `root`, as the manifests are named.
    excludes = tuple(f":(exclude){manifest}" for manifest in manifests)
    for sha in set_at:
        changed.update(
            _records(
                _git(
                    root,
                    ("diff", "--name-only", "--relative", "--no-renames", "--no-color")
                    + ("-z", sha, "--", spec, *excludes),
                )
            )
        )
    return VersionDrift(
        pack=spec,
        version=" / ".join(dict.fromkeys(version for version, _ in measured.values())),
        set_at=tuple(set_at),
        paths=tuple(sorted(changed)),
    )


def version_drift(root: Path, payload: tuple[str, ...]) -> tuple[VersionDrift, ...]:
    """Per pack: the payload paths changed since its version string was set.

    The version string is the promise an installed copy is updated against. "Set" means
    every commit where a host manifest's version became the one it holds now: the commit
    carries it and none of its parents does. Not the newest commit touching the manifest:
    an edit to its description moves no version. And not only the newest such commit: a
    reverted restamp puts back a string that copies were already installed at, with a
    payload they never received, and two merged branches can each have set one string.

    Each of these commits is diffed against the working tree, minus the two host manifests
    themselves, since a restamp is a change to exactly those. A manifest is compared
    field by field instead, all but its version, with the commits that set that version:
    it holds hooks, server entries and a description, which ship like any payload file.
    A deleted manifest is held to the version in the other one, and blocks if any commit
    that carried that version still had it.
    A version in no commit yet has nothing to compare against; the working-tree probe
    blocks on it instead. Git is asked for the present path alone, so the commit that moved
    a pack, or the folder the kit is in, counts as the one that set the version: a change
    made before the move, or in it, is not seen.

    A shallow clone raises: the commit that set a version may be below the cut, and a
    walk that stops early reports a newer baseline and less drift than there is.
    """
    shallow = _git(root, ("rev-parse", "--is-shallow-repository"))
    answer = shallow.decode("utf-8", "replace").strip()
    if answer == "true":
        raise PublishCheckError(
            "this clone is shallow, so the commit that set a pack's version may be cut "
            "off and drift cannot be measured -- fetch the full history first (git "
            "fetch --unshallow; in CI, actions/checkout with fetch-depth: 0)"
        )
    if answer != "false":
        # Before git 2.15, rev-parse echoes an option it does not know and exits 0.
        raise PublishCheckError(
            f"git rev-parse --is-shallow-repository answered {answer!a}, so whether "
            "the history is complete is unknown (git 2.15 or newer is needed)"
        )
    unused = unused_git_dir() if another_git_dir(root) else ""
    return tuple(replace(_pack_drift(root, spec), unused=unused) for spec in payload)


def drift_remedy(drifted: tuple[VersionDrift, ...]) -> tuple[str, ...]:
    """What clears the version probe: which packs, which two files, and why both."""
    return (
        "restamp both host manifests of each pack below, in one commit, then re-run:",
        *(f"  {record.pack}  (now {record.version})" for record in drifted),
        f"write one new version into {HOST_MANIFESTS[0]} and {HOST_MANIFESTS[1]};",
        "a new build suffix keeps the release (this kit: <release>+codex.<UTC time>).",
        "Each host reads only its own manifest, so restamping one is not enough.",
        "If one of the two was deleted: restore that one, or restamp the one that is left.",
    )


def check(root: Path) -> Report:
    """Measure the four probes against `root`, or raise `PublishCheckError`."""
    # `rev-parse` is the one probe with no `-z`: it answers in a newline, so it is
    # decoded and stripped here rather than run through the NUL splitter.
    inside = _git(root, ("rev-parse", "--is-inside-work-tree"))
    if inside.decode("utf-8", "replace").strip() != "true":
        raise PublishCheckError(f"not a git work tree: {root}{unused_git_dir()}")

    payload = payload_roots(root)
    tracked = _records(_git(root, ("ls-files", "-z", "--", *payload)))
    if not tracked:
        # Guard the guard. An empty payload makes probes 2 and 3 vacuously clean, which
        # is the exact shape of failure this module refuses to have.
        raise PublishCheckError(
            f"no tracked files under the payload ({', '.join(payload)}) -- the pathspec "
            "is wrong, so the untracked and ignored probes would pass vacuously"
            f"{unused_git_dir()}"
        )

    results = tuple(
        ProbeResult(probe=probe, paths=_records(_git(root, probe.argv)))
        for probe in _probes(
            payload, self_written=writes_bytecode_into_payload(root, payload)
        )
    )
    return Report(
        root=root,
        payload=payload,
        tracked=len(set(tracked)),
        results=results,
        drift=version_drift(root, payload),
    )
