"""The hygiene contract, applied to every file git would publish -- not just assets.

`test_assets.py` defines the forbidden patterns, but every one of its scans starts
at `assets_root()`. Every top-level tree added since -- `docs/`, the community
files, anything future -- was unguarded, so a banned pattern could reach a
committed path with nothing checking it. The Part B handoff's own mention of the
source project is exempt on the merits, but nothing verified it: it passed because
the scan never looked.

**This docstring states no counts, deliberately.** It used to say `test_assets.py`
"rejects nine patterns" and referred to "the nine regexes"; `_FORBIDDEN` had by then
grown to ten, and the tenth -- the skill-script path rule -- was the one nobody had
counted. A hand-written number going stale inside the module whose entire subject is
a check that stopped looking is the failure describing itself. Replacing nine with
ten would only have reset the clock, so the relationship the prose used to assert is
asserted by `test_every_imported_pattern_is_carried_over` instead, where it is
recomputed on every run.

Three deliberate design choices:

**The patterns are imported, not restated.** Duplicating them would let the two
contracts drift, and a pattern guarded inside `assets/` but not outside is exactly
the gap this file exists to close. One definition, two scopes.

**Scope is everything git would publish: tracked files, plus untracked files that
are not ignored.** `--others --exclude-standard` pulls in the second group on
purpose. An untracked, unignored file is one `git add .` away from being published,
and catching it before that commit is worth more than sparing a developer a failure
on a scratch file -- which `.gitignore` already exempts, and which is where scratch
belongs. (An earlier version of this note claimed the scope was tracked files only.
It never was; the enumeration below has always passed `--others`.)

**The drive-letter pattern is narrowed rather than exempted per file.** See
`_TIGHTENED_DRIVE_LETTER` -- excusing a whole pattern for a whole file would blind
that file to real violations of it, which is the same failure this test exists to
catch.
"""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_assets import (
    _FORBIDDEN as _ASSET_FORBIDDEN,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit.manifest import PACKS

pytestmark = pytest.mark.whole_surface

_REPO_ROOT = Path(__file__).resolve().parents[1]

# The asset and plugin skill trees have their own scan, with their own allowlist.
_ALREADY_COVERED = (
    "plugins/core/src/lemmi_ai_kit/assets/",
    *(f"plugins/{pack}/skills/" for pack in PACKS),
)

_DRIVE_LETTER_REASON = "Windows drive-letter path"

# A locally TIGHTENED drive-letter pattern, substituted for the imported one.
#
# The shared pattern is `[A-Za-z]:\\?[A-Za-z]`, which cannot tell `C:\Users` from a
# source escape like `"…LICENSE:\n"` — both are letter-colon-backslash-letter. Inside
# `assets/` that costs little: the allowlist there is three curated files. Across the
# whole tracked tree it would need an exemption for every Python file with a `:\n` in
# a string, and a per-file pattern exemption blinds that file to REAL paths — a file
# excused for `":\n"` would also be excused a genuine `C:\Users\someone`. That is the
# same "passes because the scan stopped looking" failure this file exists to catch, so
# the pattern is narrowed instead of the files being excused.
#
# The narrowing: require at least two word characters after the separator, so a real
# path segment (`\Users`) qualifies and a one-character escape (`\n"`) does not.
#
# The shared pattern in test_assets.py deserves the same treatment. Not changed here,
# because editing it would fork one contract into two — flagged for whoever owns that
# file next.
_TIGHTENED_DRIVE_LETTER = re.compile(r"[A-Za-z]:\\{1,2}[A-Za-z]\w+")

_FORBIDDEN: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (_TIGHTENED_DRIVE_LETTER if why == _DRIVE_LETTER_REASON else pattern, why)
    for pattern, why in _ASSET_FORBIDDEN
)

# Files permitted to carry a pattern because they teach, implement, or document the
# rule that bans it — same principle as test_assets.py's _ALLOWLIST. Per-pattern,
# never blanket, and kept minimal: every entry is a file it would be wrong to rewrite.
_ALLOWLIST: dict[str, tuple[str, ...]] = {
    # Defines the patterns, so its own source necessarily contains them -- but only
    # those written as literals. The rest (/home/\w, the two dated-citation regexes,
    # the skill-script path rule, and under the tightened rule above the drive-letter
    # one) use a metacharacter where a literal would be, so they do not match their
    # own source and must not be listed here. That is a rule, not a tally: it
    # classifies the next pattern too, and
    # test_the_allowlist_has_no_stale_entries fails on an entry that stops matching.
    "tests/test_assets.py": (
        "absolute macOS home path",
        "machine-specific host rule",
        "machine-specific console workaround",
        "source-project reference",
        "source-project backup reference",
    ),
    # The repo's own scaffolded AGENTS.md -- this project dogfooding its own template
    # (I3 DoD 11). It states the rule against absolute paths, so it must quote the shapes
    # it bans, exactly as `assets/templates/AGENTS.md` does.
    #
    # Worth knowing why this entry is needed at all: the source template is ALREADY
    # allowlisted for this same reason in `test_assets.py`, but that scan starts at
    # `assets_root()` and this one deliberately excludes it (`_ALREADY_COVERED`). So one
    # file's content is legitimate at its template path and a violation at its scaffolded
    # path, and only running the scaffold on this repo reveals it. Any adopter who runs
    # `kit-setup` and has a comparable scan will meet the same thing.
    "AGENTS.md": ("absolute macOS home path",),
    # Explains the contract to contributors, so it must quote what it bans.
    "CONTRIBUTING.md": (
        "absolute macOS home path",
        "machine-specific host rule",
        "machine-specific console workaround",
        "source-project backup reference",
    ),
    # The review checklist names the path shapes a reviewer rejects.
    ".github/PULL_REQUEST_TEMPLATE.md": ("absolute macOS home path",),
    # Documents the scan-scope finding that produced this test.
    "docs/research/2026-08-22-i3-part-b-handoff.md": ("source-project reference",),
    # Documents the finding that produced the skill-script pattern: its evidence table
    # records where each upstream script actually lives, which is the banned shape. The
    # table IS the finding, so redacting it would remove the evidence, not a slip.
    "docs/research/2026-08-22-i2-portability-triage.md": (
        "hard-coded skill-script path (use ${CLAUDE_SKILL_DIR})",
    ),
    # Enumerates what the extraction STRIPPED, so its evidence list necessarily quotes
    # the shapes the contract bans -- a hard-coded linter invocation and a machine-specific
    # rule. Redacting them would delete the finding, not a slip.
    "docs/research/2026-08-23-extraction-window-debt-measured.md": (
        "hard-coded skill-script path (use ${CLAUDE_SKILL_DIR})",
        "machine-specific host rule",
    ),
    # This file quotes `C:\Users\someone` in the comment explaining the narrowing.
    "tests/test_publication_hygiene.py": (_DRIVE_LETTER_REASON,),
    # Extends this contract to commit messages, and its known-positive fixture plants
    # the source-project name in a synthetic repository to prove the scan can see it.
    # A guard that could not name what it looks for could not be shown to work at all,
    # which is the same reason test_assets.py is allowlisted for its own literals.
    "tests/test_commit_message_hygiene.py": ("source-project reference",),
    # Sets the console encoding of a child process to cp1252 as a test input, the opposite
    # of a workaround: two cases prove that `scaffold --print-skills-index` and
    # `scaffold --diff` write UTF-8 bytes on a console that is not UTF-8, which an
    # in-process capture cannot show.
    "tests/test_scaffold.py": ("machine-specific console workaround",),
}

# The text types the scan reads: by suffix, and by name for a file that has none.
# Every file under `tests/fixtures/` must be one of them, or
# test_every_fixture_file_is_read_by_the_scan fails, so a fixture of a new kind is a
# decision made here and not a file nobody reads. The fixtures stand for projects in
# four languages, so the set holds their sources, build files, interface definitions and
# lock files too; `uv.lock` at the root is read by the same rule.
_TEXT_SUFFIXES = frozenset(
    {
        ".md",
        ".py",
        ".toml",
        ".txt",
        ".json",
        ".yaml",
        ".yml",
        ".cfg",
        ".ini",
        ".cs",
        ".csproj",
        ".sln",
        ".go",
        ".mod",
        ".ts",
        ".tsx",
        ".js",
        ".java",
        ".proto",
        ".graphql",
        ".gql",
        ".lock",
    }
)
_TEXT_NAMES = frozenset({"Makefile"})


def _is_read(relative: str) -> bool:
    """Whether the scan reads this path: a text suffix, or a text file's name."""
    path = Path(relative)
    return path.suffix.lower() in _TEXT_SUFFIXES or path.name in _TEXT_NAMES


def _published_files(root: Path) -> list[str]:
    """Every file git would publish under `root`: tracked, or untracked and unignored."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            check=False,
        )
    except OSError as exc:  # pragma: no cover - git absent
        pytest.fail(
            f"git is not available, so the tracked set cannot be checked: {exc}"
        )
    if result.returncode != 0:  # pragma: no cover - not a work tree
        pytest.fail("not a git work tree, so the tracked set cannot be checked")

    return sorted(
        raw
        for raw in result.stdout.decode("utf-8").split("\0")
        if raw and (root / raw).is_file()
    )


def _tracked_text_files(root: Path = _REPO_ROOT) -> list[str]:
    """Repo-relative paths of published text files outside the asset/skill trees."""
    return [
        relative
        for relative in _published_files(root)
        if not relative.startswith(_ALREADY_COVERED) and _is_read(relative)
    ]


def _forbidden_pattern_violations(root: Path) -> list[str]:
    """Every forbidden pattern in the text files git would publish under `root`."""
    violations: list[str] = []
    for relative in _tracked_text_files(root):
        allowed = _ALLOWLIST.get(relative, ())
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as exc:
            # Never skip silently. An unreadable tracked file is precisely the
            # "passed because the scan never looked" failure this test exists for.
            violations.append(
                f"{relative}: could not be scanned ({type(exc).__name__}) — "
                "exclude its suffix from _TEXT_SUFFIXES or fix its encoding"
            )
            continue
        for pattern, why in _FORBIDDEN:
            if why in allowed:
                continue
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                violations.append(f"{relative}:{line}: {why} ({match.group(0)!r})")
    return violations


def test_the_tracked_set_is_not_empty() -> None:
    """Guard the guard: an empty file list would make every check below vacuous."""
    files = _tracked_text_files()
    assert len(files) > 10, (
        f"only {len(files)} tracked text files found outside the asset tree — "
        "the enumeration is probably broken, which would make this suite pass vacuously"
    )
    # The tracked lock file is read by the suffix the fixtures brought in. Named, so a
    # set narrowed again cannot drop it from the scan in silence.
    assert "uv.lock" in files, "uv.lock is no longer scanned"


def test_no_tracked_file_carries_a_forbidden_pattern() -> None:
    violations = _forbidden_pattern_violations(_REPO_ROOT)

    assert not violations, (
        "tracked files carrying a forbidden pattern:\n"
        + "\n".join(violations)
        + "\n\nIf the file exists to teach or document the rule, add that specific "
        "reason to its _ALLOWLIST entry with a comment saying why. Otherwise remove "
        "the reference — a tracked file is a published file."
    )


def test_the_allowlist_has_no_stale_entries() -> None:
    """A dead allowlist entry silently exempts the next real violation."""
    by_reason = {why: pattern for pattern, why in _FORBIDDEN}
    stale: list[str] = []
    for relative, reasons in sorted(_ALLOWLIST.items()):
        path = _REPO_ROOT / relative
        if not path.is_file():
            stale.append(f"{relative}: allowlisted but does not exist")
            continue
        text = path.read_text(encoding="utf-8")
        for reason in reasons:
            pattern = by_reason.get(reason)
            if pattern is None:
                stale.append(f"{relative}: allowlists unknown reason {reason!r}")
            elif not pattern.search(text):
                stale.append(
                    f"{relative}: allowlists {reason!r} but no longer matches it"
                )
    assert not stale, "stale _ALLOWLIST entries:\n" + "\n".join(stale)


def test_the_tightened_pattern_still_catches_real_paths() -> None:
    """The narrowing must not have narrowed away the thing it is guarding against."""
    for real in (r"C:\Users\someone", r"D:\projects\thing", r"C:\\Users\\x"):
        assert _TIGHTENED_DRIVE_LETTER.search(real), f"{real!r} should be caught"
    for escape in (r'"out of sync with LICENSE:\n"', r'"authorization:\s"'):
        assert not _TIGHTENED_DRIVE_LETTER.search(escape), (
            f"{escape!r} is a source escape, not a path"
        )


def test_every_imported_pattern_is_carried_over() -> None:
    """The local set is the imported set with exactly one substitution.

    This is what the docstring used to assert as a count, moved somewhere it gets
    recomputed. A pattern added to `test_assets.py` and dropped here -- by a bad
    merge, or by someone rebuilding this tuple by hand -- would leave the whole repo
    surface unguarded against it while both files still looked maintained.
    """
    assert [why for _, why in _FORBIDDEN] == [why for _, why in _ASSET_FORBIDDEN], (
        "the local pattern set no longer mirrors test_assets.py._FORBIDDEN; it is "
        "built by comprehension over it, so a difference here means the import or "
        "the substitution below has been edited into something else"
    )

    substituted = [
        why
        for (local, why), (shared, _) in zip(_FORBIDDEN, _ASSET_FORBIDDEN, strict=True)
        if local is not shared
    ]
    assert substituted == [_DRIVE_LETTER_REASON], (
        f"expected exactly one locally substituted pattern "
        f"({_DRIVE_LETTER_REASON!r}), found {substituted!r}. Every other pattern "
        "must be the shared object itself, or the two contracts have forked."
    )


# --- the file types the fixtures use, and every fixture file ------------------------

# The suffixes the scan read before the multi-service fixtures arrived. The types added
# since are computed against this set, so the test sees the additions rather than
# trusting a list of them.
_SUFFIXES_BEFORE_THE_FIXTURES = frozenset(
    {".md", ".py", ".toml", ".txt", ".json", ".yaml", ".yml", ".cfg", ".ini"}
)

# What the fixtures and the languages they stand for need read: the sources and build
# files of four languages, interface definitions, lock files, and a Makefile by name.
_FIXTURE_TYPES = frozenset(
    {
        ".cs",
        ".csproj",
        ".sln",
        ".go",
        ".mod",
        ".ts",
        ".tsx",
        ".js",
        ".java",
        ".proto",
        ".graphql",
        ".gql",
        ".lock",
        "Makefile",
    }
)

_FIXTURES = "tests/fixtures/"
# A folder of `tests/fixtures/` that groups fixtures instead of being one: each folder
# inside it is a fixture of its own, such as the small repository of one language.
_FIXTURE_GROUP = "symbols"
_FIXTURE_PLANT = "tests/fixtures/symbols/python/tests/test_entries.py"


@dataclass(frozen=True)
class _FixtureCensus:
    """The files under `tests/fixtures/`, as the scan meets them.

    `read`: git lists the file and the scan reads its type. `unread`: git lists it and
    the scan skips its type. `unlisted`: on disk, but git ignores it, so it is never
    committed and never scanned.
    """

    read: tuple[str, ...]
    unread: tuple[str, ...]
    unlisted: tuple[str, ...]


def _fixture_files_on_disk(root: Path) -> list[str]:
    """The second instrument: every file under `tests/fixtures/` by a walk, no git."""
    folder = root / _FIXTURES
    if not folder.is_dir():
        return []
    return sorted(
        path.relative_to(root).as_posix()
        for path in folder.rglob("*")
        if path.is_file()
    )


def _fixture_census(root: Path) -> _FixtureCensus:
    listed = [path for path in _published_files(root) if path.startswith(_FIXTURES)]
    listed_set = set(listed)
    return _FixtureCensus(
        read=tuple(path for path in listed if _is_read(path)),
        unread=tuple(path for path in listed if not _is_read(path)),
        unlisted=tuple(
            path for path in _fixture_files_on_disk(root) if path not in listed_set
        ),
    )


def _fixture_roots(root: Path) -> list[str]:
    """Each fixture, read from the tree: a folder of `tests/fixtures/`, or a folder of
    the group."""
    folder = root / _FIXTURES
    if not folder.is_dir():
        return []
    roots: list[str] = []
    for child in sorted(path for path in folder.iterdir() if path.is_dir()):
        if child.name == _FIXTURE_GROUP:
            roots.extend(
                f"{_FIXTURES}{child.name}/{inner.name}/"
                for inner in sorted(path for path in child.iterdir() if path.is_dir())
            )
        else:
            roots.append(f"{_FIXTURES}{child.name}/")
    return roots


def _cat(*fragments: str) -> str:
    return "".join(fragments)


# A machine path of a shape the scan forbids, held as fragments so this file never
# carries it whole.
_PLANTED_MATCH = _cat("/Us", "ers/")
_PLANTED_PATH = _cat(_PLANTED_MATCH, "example/notes.txt")
_PLANTED_REASON = "absolute macOS home path"


def _git_repository(folder: Path) -> Path:
    folder.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(folder)], check=True, capture_output=True)
    return folder


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def test_each_type_the_fixtures_use_is_read_and_an_unlisted_type_is_not(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-614

    One planted machine path per type the scan gained, each reported with its file and
    line, and the same path in `data.bin`, a type the scan does not read, reported
    nowhere: the hits come from the set, not from a scan that reads everything.
    """
    new_types = (_TEXT_SUFFIXES | _TEXT_NAMES) - _SUFFIXES_BEFORE_THE_FIXTURES
    missing = sorted(_FIXTURE_TYPES - new_types)
    assert not missing, f"the scan does not read {missing}, which the fixtures use"

    repo = _git_repository(tmp_path / "repo")
    expected: list[str] = []
    for kind in sorted(new_types):
        name = f"sample{kind}" if kind.startswith(".") else kind
        _write(repo / name, f"a first line\nsee {_PLANTED_PATH}\n")
        expected.append(f"{name}:2: {_PLANTED_REASON} ({_PLANTED_MATCH!r})")
    _write(repo / "data.bin", f"see {_PLANTED_PATH}\n")

    listed = _published_files(repo)
    assert "data.bin" in listed and len(listed) == len(new_types) + 1, listed
    assert sorted(_forbidden_pattern_violations(repo)) == sorted(expected)


def test_every_fixture_file_is_read_by_the_scan(tmp_path: Path) -> None:
    """multi-service-specs#TC-615

    Every file under `tests/fixtures/` is of a type the scan reads, and the scan sees as
    many fixture files as a walk of the disk finds: a fixture file git ignores is never
    committed. The fixtures are read from the tree, so one added later is counted
    without an edit here.
    """
    planted_repo = _git_repository(tmp_path / "planted")
    _write(planted_repo / ".gitignore", "dist/\n")
    _write(planted_repo / "tests/fixtures/x/kept.md", "kept\n")
    _write(planted_repo / "tests/fixtures/x/data.unread", "unread\n")
    _write(planted_repo / "tests/fixtures/x/dist/built.md", "built\n")
    planted = _FixtureCensus(
        read=("tests/fixtures/x/kept.md",),
        unread=("tests/fixtures/x/data.unread",),
        unlisted=("tests/fixtures/x/dist/built.md",),
    )
    assert _fixture_census(planted_repo) == planted, (
        "the census cannot name an unread type or an ignored file, so its silence on "
        "the real tree would prove nothing"
    )

    census = _fixture_census(_REPO_ROOT)
    assert not census.unread, (
        f"fixture files of a type the scan does not read: {list(census.unread)}. Add "
        "the suffix to _TEXT_SUFFIXES or the name to _TEXT_NAMES, with a plant."
    )
    assert not census.unlisted, (
        f"fixture files git does not list: {list(census.unlisted)}. They are never "
        "committed: rename a folder named .specs/ or tasks/, or one a .gitignore drops, "
        "or delete a local leftover the ignore rules hide, such as a cache."
    )
    on_disk = _fixture_files_on_disk(_REPO_ROOT)
    assert len(census.read) == len(on_disk), (len(census.read), len(on_disk))
    scanned = set(_tracked_text_files())
    assert set(census.read) <= scanned, sorted(set(census.read) - scanned)

    roots = _fixture_roots(_REPO_ROOT)
    first = {"tests/fixtures/three-service/", "tests/fixtures/symbols/python/"}
    assert first <= set(roots), roots
    read_per_root = {
        root: sum(1 for path in census.read if path.startswith(root)) for root in roots
    }
    assert all(count > 0 for count in read_per_root.values()), read_per_root


def test_a_fixture_test_file_is_tracked_for_the_exclusions_to_leave_out() -> None:
    """multi-service-specs#TC-618

    `pyproject.toml` keeps `tests/fixtures` out of pytest, ruff and basedpyright. Their
    green runs show that only while a fixture holds a test file they would otherwise
    collect, lint and type-check.
    """
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", _FIXTURES],
        cwd=_REPO_ROOT,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, "git ls-files failed: the fixtures cannot be listed"
    tracked = [raw for raw in result.stdout.decode("utf-8").split("\0") if raw]
    test_files = [
        path for path in tracked if re.fullmatch(r"test_\w*\.py", Path(path).name)
    ]
    assert _FIXTURE_PLANT in test_files, (
        f"no tracked test file under {_FIXTURES} (found {test_files}): the plant that "
        "shows each exclusion matters is gone"
    )


# --- UTF-8 that a Windows run read as cp1252 and saved back --------------------------

# A garbled character is its UTF-8 bytes shown one character per byte: a middle dot
# (bytes C2 B7) becomes a capital A with a circumflex and the same dot, and an em dash
# (E2 80 94) becomes three characters. Six golden files once held such text: a Windows
# run decoded the validator's output the same wrong way before comparing, so the test
# passed on every Windows run and failed on Linux, where CI runs.
#
# The plants below are built from parts, as `_PLANTED_PATH` is, each character written as
# its code point, so that this file never holds garbled text whole: the scan reads this
# file too, and a plant it could see would be a finding in the file that tests it.
_GARBLED_MIDDLE_DOT = _cat(chr(0xC2), chr(0xB7))
_GARBLED_ELLIPSIS = _cat(chr(0xE2), chr(0x20AC), chr(0xA6))
_GARBLED_EM_DASH = _cat(chr(0xE2), chr(0x20AC), chr(0x201D))

# (the garbled run, the character it was before the cp1252 read)
_GARBLE_PLANTS: tuple[tuple[str, str], ...] = (
    (_GARBLED_MIDDLE_DOT, "·"),
    (_GARBLED_ELLIPSIS, "…"),
    (_GARBLED_EM_DASH, "—"),
)

# Each is a run the scan must leave alone, with the reason.
_GARBLE_NEGATIVES: tuple[tuple[str, str], ...] = (
    ("café", "an accented letter ending a word"),
    ("naïve", "an accented letter inside a word"),
    ("·", "a correct middle dot"),
    ("—", "a correct em dash"),
    ("…", "a correct ellipsis"),
    # E9 is the lead byte of a three-byte sequence, and one byte follows it: not UTF-8.
    ("é·", "a legitimate accented letter before a legitimate symbol"),
    # U+2192 (an arrow) has no byte in cp1252, so this run was never a read of bytes.
    # Without the arrow the run is the garbled middle dot, which is what makes it a
    # control for the skip and not merely a run that does not look like one.
    (_cat(_GARBLED_MIDDLE_DOT, "→"), "a garble followed by a character outside cp1252"),
    ("Ā·", "a letter outside cp1252 before a middle dot"),
)

_NON_ASCII_RUN = re.compile(r"[^\x00-\x7f]+")


def _utf8_before_cp1252(run: str) -> str | None:
    """The non-ASCII character `run` was before a cp1252 read, or None.

    Encoding the run as cp1252 gives back the bytes the reader saw. The run is garbled
    UTF-8 when some stretch of them, starting above 0x7F as every multi-byte sequence
    does, decodes as one UTF-8 character: the decode is the codec's own, not a table of
    lead and continuation bytes kept here. A run holding a character cp1252 cannot
    encode never came from bytes, and is not one.
    """
    try:
        raw = run.encode("cp1252")
    except UnicodeEncodeError:
        return None
    for start in range(len(raw)):
        if raw[start] < 0x80:
            continue
        for width in (2, 3, 4):
            try:
                return raw[start : start + width].decode("utf-8")
            except UnicodeDecodeError:
                continue
    return None


@dataclass(frozen=True)
class _GarbleScan:
    """What the scan met: the files it decoded, the non-ASCII runs it examined, and what
    it found. A clean result means something only beside the first two."""

    files_read: int
    runs_examined: int
    findings: tuple[str, ...]


def _garble_scan_files(root: Path) -> list[str]:
    """Every published text file under `root`, the asset and skill trees included.

    The forbidden-pattern scan leaves those trees to a scan of their own, for other things
    (`_ALREADY_COVERED`), and nothing else reads them for garbled text, so this scan does.
    """
    return [relative for relative in _published_files(root) if _is_read(relative)]


def _garble_scan(root: Path) -> _GarbleScan:
    """Every run of garbled UTF-8 in every published text file under `root`."""
    findings: list[str] = []
    files_read = 0
    runs_examined = 0
    for relative in _garble_scan_files(root):
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as exc:
            findings.append(f"{relative}: could not be scanned ({type(exc).__name__})")
            continue
        files_read += 1
        for match in _NON_ASCII_RUN.finditer(text):
            runs_examined += 1
            original = _utf8_before_cp1252(match.group(0))
            if original is not None:
                line = text.count("\n", 0, match.start()) + 1
                findings.append(
                    f"{relative}:{line}: UTF-8 read as cp1252 "
                    f"({match.group(0)!r} was {original!r})"
                )
    return _GarbleScan(files_read, runs_examined, tuple(findings))


def test_no_tracked_file_holds_utf8_that_was_read_as_cp1252() -> None:
    """No published text file holds a run of characters that, encoded as cp1252, decodes
    as UTF-8 holding a non-ASCII character.

    Contributors run the suite on Windows, where a test that decodes with the wrong
    codec passes on garbled files; CI runs on Linux, and nothing they run could see it.
    The scan reads the files the forbidden-pattern scan reads and the asset and skill
    trees it leaves to a scan of their own, so no published text file is outside it.
    Every garbled string this file plants is built from parts (`_GARBLED_MIDDLE_DOT` and
    the others), never written whole: this file is one of the files scanned, so a
    plant written whole would be a finding in the file that tests the scan.
    """
    scan = _garble_scan(_REPO_ROOT)

    # The surface in numbers: the scan decoded every published text file, the asset and
    # skill trees among them, and met non-ASCII text in them, so its silence is not an
    # empty surface.
    listed = _garble_scan_files(_REPO_ROOT)
    assert len(listed) > 10, f"only {len(listed)} text files: the enumeration is broken"
    assert any(path.startswith(_ALREADY_COVERED) for path in listed), (
        "the asset and skill trees are outside the scan"
    )
    assert len(listed) > len(_tracked_text_files()), (
        "the scan reads no more files than the forbidden-pattern scan"
    )
    assert scan.files_read == len(listed), (scan.files_read, len(listed))
    assert scan.runs_examined > 0, "no non-ASCII text met: the scan reads nothing"

    assert not scan.findings, (
        f"UTF-8 that was read as cp1252 and saved back ({scan.files_read} files read, "
        f"{scan.runs_examined} non-ASCII runs examined):\n"
        + "\n".join(scan.findings)
        + "\n\nRestore the original characters from git history or re-save the file "
        "as UTF-8; a Windows run that opened it without an encoding is the usual cause."
    )


@pytest.mark.parametrize(
    ("garbled", "original"),
    _GARBLE_PLANTS,
    ids=("middle-dot", "ellipsis", "em-dash"),
)
def test_a_planted_garble_is_seen_and_named(garbled: str, original: str) -> None:
    assert garbled != original, "a plant that equals its original is not a garble"
    assert _utf8_before_cp1252(garbled) == original


@pytest.mark.parametrize(
    "run",
    [run for run, _ in _GARBLE_NEGATIVES],
    ids=[why for _, why in _GARBLE_NEGATIVES],
)
def test_a_correct_or_unencodable_run_is_left_alone(run: str) -> None:
    assert _utf8_before_cp1252(run) is None


def test_the_garble_scan_reports_the_file_and_line_of_a_planted_file(
    tmp_path: Path,
) -> None:
    """One file holds each plant on a line of its own, another holds each negative on a
    line of its own, a third is not UTF-8: the first is reported with its lines, the
    second is read and reported nowhere, the third is reported and never skipped in
    silence."""
    repo = _git_repository(tmp_path / "repo")
    _write(
        repo / "garbled.md",
        "first line\n"
        + "".join(f"line {n} {run}\n" for n, (run, _) in enumerate(_GARBLE_PLANTS, 2)),
    )
    _write(repo / "clean.md", "".join(f"{run} text\n" for run, _ in _GARBLE_NEGATIVES))
    (repo / "bytes.md").write_bytes(b"\xff\xfe not utf-8\n")

    listed = _garble_scan_files(repo)
    assert listed == ["bytes.md", "clean.md", "garbled.md"], listed
    scan = _garble_scan(repo)

    expected = [
        f"garbled.md:{n}: UTF-8 read as cp1252 ({run!r} was {original!r})"
        for n, (run, original) in enumerate(_GARBLE_PLANTS, 2)
    ] + ["bytes.md: could not be scanned (UnicodeDecodeError)"]
    assert sorted(scan.findings) == sorted(expected)
    assert scan.files_read == len(listed) - 1, (scan.files_read, listed)
    assert scan.runs_examined == len(_GARBLE_PLANTS) + len(_GARBLE_NEGATIVES)
