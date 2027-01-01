"""`brief-check`, the brief lint: one brief cut for one stream of a multi-service plan, held to the
bullets of its `## Service` section and to the workspace's team map.

The brief and the team map, and with `--baseline` the accepted-findings file, are the only inputs,
so the check runs in a worker's own checkout as well as in the workspace, and it writes nothing but
the accepted-findings file, and that only on `--write-baseline`. Each kind is one small function
over the brief's
Service block, and every finding is a Blocker on the line of the bullet it is about: a bullet the
brief lacks is reported on the Service heading, one it leaves empty on its own line. A brief with no
Service section is an ordinary brief of one repository: the answer is no verdict, exit 2, told
apart from an input the check could not read, and the team map is not read for it.

The kit's exit codes: 0 clean, 1 findings, 2 could not measure or no verdict. Cannot-measure is
never a pass: a bullet the grammar cannot read, a list nested under one of the Service section's
own bullets (each is one line), a second copy of a section or a bullet, a code block that never
closes, a missing or doubled team map, a file that is absent or not UTF-8 text, and a relative
path argument each end the run with exit 2 and name it, and no finding is printed beside it. Only
ids, names, paths and line numbers are printed, as the brief wrote them: a value holding a control
character prints as `<path:line>: unprintable value`, and every output byte is ASCII.

A path the brief cites passes the workspace guard before anything looks at it. One that leaves the
workspace is a finding of its own and is never touched; one that stays is looked at only by the path
the guard returned. A path is judged once, by the first rule that applies: it leaves the workspace;
it is no team-map service's folder nor inside one; it must exist and does not (a Rules file, a
contract test not marked as published by a stream, a path in the Files bullet); it is a write-scope
path of another service than the brief's own repository. A service's folder is the name its row
gives it, `billing` or, in a monorepo, `apps/billing`; where one folder holds another, the path is
the inner one's. Write-scope paths need not exist, because a stream often creates them.

The Files bullet is the one of the brief's Context section, with the list nested under it. A path
there is a backticked span with a slash in it and no space or wildcard, read as written: a span with
no slash (`decimal`, `README.md`) is not read as a path, so a file at a repository's root is not
judged, and a line number after a path (`file.py:42`) is part of the name.

The Team-map lookup bullet is optional: it holds the kit's `team-map` command that prints the
brief's row, and the Team-map row, which stays required, carries the same facts to a worker that
cannot run the kit, so a brief written before the bullet existed still passes. Its value is a
command, never a path the lint judges. It is split into words as a shell splits it, one code span
around it dropped, and each service its `--service` names must have a row in the team map; the
service need not be the brief's own repository. A command with no `--service` asks for the whole
table and raises nothing; one that cannot be split, or whose `--service` names nothing, is a bullet
the grammar cannot read.

**The accepted-findings file** (`accepted_findings.py`) in the tracked location lists the findings a
team accepts as already there, brief by brief. With `--baseline` the run reads it only once it
has a verdict: a finding the file accepts for this brief prints after the word `pre-existing:`
and sets no exit code, an accepted finding the brief no longer has prints as `stale:`, and a
file that cannot be read is could not measure. With `--write-baseline` the run writes this
brief's findings into the file instead, keeping every other entry, and exits 0.

**Adding a kind.** A kind is one small function over `_Context` that yields `Finding`s, listed in
`CHECKS`. Its kind joins `KINDS`, and a planted case in `tests/test_brief_check.py` asserts it: the
kind census there fails a declared kind that no planted case asserts. Standard library only.
"""

from __future__ import annotations

import errno
import os
import posixpath
import re
import shlex
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TypeAlias

from lemmi_ai_kit import accepted_findings, checks, workspace
from lemmi_ai_kit.spec_tables import (
    BRIEF_FIELD_RE,
    SCOPE_RE,
    SERVICE_FIELDS,
    UNPRINTABLE_RE,
    VERSION,
    BriefField,
    CouldNotMeasure,
    Document,
    ServiceBlock,
    SourceLine,
    find_section,
    read_document,
    read_service_block,
    read_team_map,
    shown,
    split_values,
)

# The one severity every kind prints, the first token of `checks.SEVERITIES`.
BLOCKER = checks.SEVERITIES[0]

# Every kind brief-check reports. A kind declared here without a planted case in
# tests/test_brief_check.py fails the kind census.
KINDS: tuple[str, ...] = (
    "missing-field",
    "unpinned-contract",
    "no-contract-test",
    "no-scratch",
    "no-predecessor-prs",
    "bad-revision",
    "unresolved-path",
    "path-without-repository",
    "path-outside-workspace",
    "write-outside-repository",
    "lookup-service-unknown",
)

# The bullet that holds the kit's team-map command for the brief's row, and the flag in it that
# names the service.
LOOKUP_FIELD = "Team-map lookup"
SERVICE_FLAG = "--service"
# The bullets a Service section must carry: every field of the block but the contract tests, which
# only a changed contract needs, and the team-map lookup, which a brief may leave out: the row
# carries the same facts, and a brief written before the lookup bullet existed still passes.
REQUIRED_FIELDS = tuple(
    name for name in SERVICE_FIELDS if name not in ("Contract tests", LOOKUP_FIELD)
)
NO_VERDICT = "no verdict: not a service-scoped brief (it has no Service section)"
EMPTY = "none"  # the empty token of a brief's Contracts, Contract tests, Write scope and predecessors
CONTEXT_HEADING = "Context"
FILES_BULLET = "Files"
CONTRACTS_RE = re.compile(
    r"produces\s+(?P<produces>.+?)\s*;\s*consumes\s+(?P<consumes>.+)"
)
CONTRACT_ITEM_RE = re.compile(
    r"(?P<id>[A-Za-z][A-Za-z0-9-]*)(?:@(?P<pin>\S+?))?(?P<changed>\s+\(changed\))?"
)
PIN_RE = re.compile(VERSION)
CONTRACT_TEST_RE = re.compile(
    r"(?P<id>[A-Za-z][A-Za-z0-9-]*):\s*(?P<path>[^\s()]+)(?P<rest>.*)"
)
# The entry of a changed contract no test is possible for, as the spec's contract table writes it:
# `<contract id>: none: <reason>`. It covers the contract and cites no path.
NO_TEST_RE = re.compile(
    r"(?P<id>[A-Za-z][A-Za-z0-9-]*):\s*none(?:\s*:\s*(?P<reason>.*))?"
)
PUBLISHED_RE = re.compile(r"\(published by\s+[^()]+\)")
# `<repository>@<7 to 40 hex digits>`, read from the value's first word: the rest is a free note.
REVISION_RE = re.compile(r"[^\s@]+@[0-9A-Fa-f]{7,40}")
CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")
# A name the system refuses to look up, where no file can have it: absent, not unreadable.
_UNNAMEABLE = (errno.EINVAL, errno.ENAMETOOLONG)


@dataclass(frozen=True)
class Finding:
    """One finding, a Blocker on a line of the brief. `subject` holds an id, a name or a path, as
    the brief wrote it; a subject holding a control character prints as that line instead."""

    line: int
    kind: str
    subject: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"brief-check declares no kind {self.kind!r}")


@dataclass
class Surface:
    """The counts of the scan-surface line, filled in as each input is read."""

    briefs: int = 0
    fields: int = 0
    paths: int = 0
    rows: int = 0


@dataclass(frozen=True)
class Report:
    workspace: Path
    brief: Path
    findings: tuple[Finding, ...] = ()
    surface: Surface = field(default_factory=Surface)
    unmeasured: str | None = None  # the could-not-measure line
    no_verdict: bool = False
    # The brief, as the accepted-findings file names it; None: the run had no verdict.
    scope: accepted_findings.Scope | None = None
    # With --baseline, `findings` holds the new findings and these the ones the file accepts.
    pre_existing: tuple[Finding, ...] = ()
    reasons: tuple[str, ...] = ()  # why the file accepts each of `pre_existing`, or ""
    baseline: accepted_findings.Outcome | None = None  # what the run did with the file

    @property
    def exit_code(self) -> int:
        if self.unmeasured is not None or self.no_verdict:
            return 2
        if self.baseline is not None and self.baseline.wrote:
            return 0  # a write reports that it wrote, not a verdict
        return 1 if self.findings else 0


@dataclass(frozen=True)
class _Contract:
    id: str
    pinned: bool  # written `<id>@<version>`, a version in the spec's form
    changed: bool  # marked `(changed)`


@dataclass(frozen=True)
class _Entry:
    """One entry under Contract tests: `<contract id>: <path> ...`, or `<contract id>: none:
    <reason>`, whose path is empty."""

    contract: str
    path: str
    published: bool  # marked `(published by <stream>)`: the path may not exist yet


@dataclass(frozen=True)
class _Scope:
    path: str
    scratch: bool  # marked `(scratch)`


@dataclass(frozen=True)
class _Citation:
    """A path the brief cites, with the line it is written on. `exists` says the path must
    exist; a write-scope path need not, because its stream may be the one to create it, and
    `write` marks it."""

    cited: str
    line: int
    exists: bool = True
    write: bool = False


@dataclass(frozen=True)
class _Brief:
    """The Service block as the checks read it."""

    path: Path
    heading: int  # the Service heading's line
    bullets: Mapping[str, BriefField]  # every bullet the block has
    contracts: tuple[_Contract, ...]
    tests: tuple[_Entry, ...]
    scope: tuple[_Scope, ...]
    citations: tuple[_Citation, ...]
    looked_up: tuple[str, ...]  # every service the lookup bullet's command names

    def field(self, name: str) -> BriefField | None:
        """The bullet `name` when it carries a value; None when it is absent or empty."""
        return _valued(self.bullets, name)


@dataclass(frozen=True)
class _Context:
    """What the kinds read: the workspace, the team map's Service values (folder names, matched
    exactly) and the brief; and the tracked location, the folder of the `AGENTS.md` that holds
    the team map or its pointer."""

    workspace: Path
    services: frozenset[str]
    brief: _Brief
    tracked_location: Path


class _Refused(Exception):
    """A path argument brief-check cannot use: could not measure, naming the argument."""


class _NoVerdict(Exception):
    """A brief with no Service section."""


Check: TypeAlias = Callable[[_Context], Iterable[Finding]]


# --- the run ----------------------------------------------------------------------------------


def check(
    brief: Path,
    workspace_folder: Path,
    baseline: accepted_findings.Mode | None = None,
) -> Report:
    """Run brief-check on the file `brief` in `workspace_folder`. Both must be absolute.
    `baseline` judges the run by the accepted-findings file in the tracked location, or writes the
    brief's findings into it.

    The brief is read first: without a Service section the run ends as no verdict and reads no
    team map, because it asks nothing of the workspace.
    """
    surface = Surface()
    # A path argument is normalised once, here, and every path read later is derived from the
    # result: the guard checks a path lexically, so a dot-dot after a link must not be left for
    # the system to follow.
    brief = _normalised(brief)
    workspace_folder = _normalised(workspace_folder)
    try:
        _check_arguments(brief, workspace_folder)
        context = _read(brief, workspace_folder, surface)
        findings = _findings(context)
    except CouldNotMeasure as problem:
        unmeasured = problem.render(workspace_folder)
        return Report(workspace_folder, brief, (), surface, unmeasured)
    except _Refused as refusal:
        unmeasured = f"could not measure: {refusal}"
        return Report(workspace_folder, brief, (), surface, unmeasured)
    except _NoVerdict:
        return Report(workspace_folder, brief, (), surface, no_verdict=True)
    scope = accepted_findings.brief_check_scope(shown(brief, workspace_folder))
    report = Report(workspace_folder, brief, findings, surface, scope=scope)
    return report if baseline is None else _baselined(report, context, scope, baseline)


def _normalised(path: Path) -> Path:
    """`path` with its dot and dot-dot segments folded lexically, as the guard reads it."""
    return Path(os.path.normpath(path))


def _check_arguments(brief: Path, workspace_folder: Path) -> None:
    for name, path in (("the brief", brief), ("--workspace", workspace_folder)):
        if not path.is_absolute():
            raise _Refused(
                f"{name} {path.as_posix()} is a relative path; every path argument is absolute"
            )
    # `workspace.is_folder`, not `Path.is_dir`: a stat the system refuses is could not measure
    # naming the argument, never an error line holding the machine's full path.
    try:
        is_folder = workspace.is_folder(workspace_folder)
    except CouldNotMeasure as problem:
        raise _Refused(
            f"the --workspace folder {workspace_folder.name}: {problem.what}"
        ) from None
    if not is_folder:
        raise _Refused(
            f"the --workspace folder {workspace_folder.name} is not a folder"
        )


def _read(brief: Path, workspace_folder: Path, surface: Surface) -> _Context:
    # Each count is set as soon as its input has been read, so a run that stops later still says
    # what it read.
    opened = workspace.guard(workspace_folder, brief).path
    if opened is None:
        raise _Refused(
            f"the brief {brief.name} is outside the --workspace folder or cannot be "
            "resolved; it is not opened"
        )
    document = read_document(brief, opened)
    surface.briefs = 1
    block = read_service_block(document)
    if block is None:
        raise _NoVerdict
    surface.fields = len(block.fields)
    read = _read_brief(document, block)
    surface.paths = len(read.citations)
    team_map = workspace.find_team_map(workspace_folder)
    rows = read_team_map(team_map.path, team_map.body, team_map.begin_line)
    surface.rows = len(rows)
    services = frozenset(row.service for row in rows)
    return _Context(workspace_folder, services, read, team_map.tracked_location)


def _findings(context: _Context) -> tuple[Finding, ...]:
    found = [finding for run in CHECKS for finding in run(context)]
    return tuple(
        sorted(dict.fromkeys(found), key=lambda f: (f.line, f.kind, f.subject))
    )


# --- the accepted-findings file ---------------------------------------------------------------


def key_of(finding: Finding, report: Report) -> accepted_findings.Key:
    """The key the accepted-findings file accepts `finding` by: the brief as the run prints it,
    the kind and the subject as the brief wrote it, never the printed line, which is made ASCII
    and prints a subject holding a control character as a place."""
    brief = shown(report.brief, report.workspace)
    return accepted_findings.Key(
        accepted_findings.BRIEF_CHECK, brief, finding.kind, finding.subject
    )


def _baselined(
    report: Report,
    context: _Context,
    scope: accepted_findings.Scope,
    mode: accepted_findings.Mode,
) -> Report:
    """`report`, a run with a verdict, judged by the accepted-findings file in the tracked location
    or written into it. The file is read only here, so a run that could not measure or gave no
    verdict prints and exits as it does without the flag. A run that ends at exit 2 prints no
    finding."""
    root = report.workspace
    place = accepted_findings.place(context.tracked_location)
    file = shown(place, root)
    keys = [key_of(finding, report) for finding in report.findings]
    try:
        was = accepted_findings.held(root, place)
        accepted = accepted_findings.read(root, place)
        if mode is accepted_findings.Mode.WRITE:
            done = accepted_findings.merge(keys, scope, accepted or {})
            accepted_findings.write(root, place, done.entries, was)
            return replace(report, baseline=accepted_findings.written(file, done))
    except CouldNotMeasure as problem:
        return replace(report, findings=(), unmeasured=problem.render(root))
    judgement = accepted_findings.judge(keys, scope, accepted or {})
    judged = list(
        zip(report.findings, judgement.pre_existing, judgement.reasons, strict=True)
    )
    return replace(
        report,
        findings=tuple(finding for finding, old, _ in judged if not old),
        pre_existing=tuple(finding for finding, old, _ in judged if old),
        reasons=tuple(why for _, old, why in judged if old),
        baseline=accepted_findings.judged(file, accepted, judgement),
    )


# --- reading the Service block ----------------------------------------------------------------


def _unreadable(path: Path, bullet: BriefField, problem: str) -> CouldNotMeasure:
    return CouldNotMeasure(path, bullet.line, f"the {bullet.name} bullet {problem}")


def _valued(bullets: Mapping[str, BriefField], name: str) -> BriefField | None:
    bullet = bullets.get(name)
    return bullet if bullet is not None and bullet.value else None


def _read_brief(document: Document, block: ServiceBlock) -> _Brief:
    path = document.path
    bullets = {bullet.name: bullet for bullet in block.fields}
    contracts = _valued(bullets, "Contracts")
    tests = _valued(bullets, "Contract tests")
    scope = _valued(bullets, "Write scope")
    rules = _valued(bullets, "Rules file")
    lookup = _valued(bullets, LOOKUP_FIELD)
    entries = () if tests is None else _entries(path, tests)
    paths = () if scope is None else _scope(path, scope)
    citations = list(_files_citations(document))
    if rules is not None:
        citations.append(_Citation(rules.value, rules.line))
    if tests is not None:
        citations += [
            _Citation(entry.path, tests.line, not entry.published)
            for entry in entries
            if entry.path
        ]
    if scope is not None:
        citations += [_Citation(item.path, scope.line, False, True) for item in paths]
    return _Brief(
        path,
        block.heading.line,
        bullets,
        () if contracts is None else _contracts(path, contracts),
        entries,
        paths,
        tuple(citations),
        () if lookup is None else _looked_up(path, lookup),
    )


def _contracts(path: Path, bullet: BriefField) -> tuple[_Contract, ...]:
    """`produces <refs>; consumes <refs>`, `none` for an empty side."""
    sides = CONTRACTS_RE.fullmatch(bullet.value)
    if sides is None:
        raise _unreadable(
            path,
            bullet,
            "does not read `produces <id>@<version>; consumes <id>@<version>`",
        )
    found: list[_Contract] = []
    for side in (sides["produces"], sides["consumes"]):
        for value in split_values(_plain_empty(side), EMPTY):
            item = CONTRACT_ITEM_RE.fullmatch(value)
            if item is None:
                raise _unreadable(
                    path,
                    bullet,
                    "holds a contract that is no `<id>@<version>`, with `(changed)` after it "
                    "when the change alters it",
                )
            pin = item["pin"]
            pinned = pin is not None and PIN_RE.fullmatch(pin) is not None
            found.append(_Contract(item["id"], pinned, item["changed"] is not None))
    return tuple(found)


def _entries(path: Path, bullet: BriefField) -> tuple[_Entry, ...]:
    """The entries of Contract tests, separated by commas outside parentheses. A no-test entry's
    reason may hold commas: a piece after it that starts no entry continues its reason."""
    found: list[_Entry] = []
    values: list[str] = []
    for value in split_values(_plain_empty(bullet.value), EMPTY):
        if values and NO_TEST_RE.fullmatch(values[-1]) and not _starts_an_entry(value):
            values[-1] = f"{values[-1]}, {value}"
        else:
            values.append(value)
    for value in values:
        untested = NO_TEST_RE.fullmatch(value)
        match = CONTRACT_TEST_RE.fullmatch(value) if untested is None else None
        # A `none` with no reason, or an empty one, is no entry the brief can be held to.
        if match is None and (
            untested is None or not (untested["reason"] or "").strip()
        ):
            raise _unreadable(
                path,
                bullet,
                "holds an entry that reads neither `<contract id>: <path>` nor "
                "`<contract id>: none: <reason>`",
            )
        if untested is not None:
            found.append(_Entry(untested["id"], "", False))
            continue
        assert match is not None
        published = PUBLISHED_RE.search(match["rest"]) is not None
        found.append(_Entry(match["id"], match["path"], published))
    return tuple(found)


def _starts_an_entry(value: str) -> bool:
    """A no-test entry, or a path entry whose path has a folder in it, as every workspace path
    has: a piece of a reason that reads `see: docs` starts none."""
    if NO_TEST_RE.fullmatch(value) is not None:
        return True
    match = CONTRACT_TEST_RE.fullmatch(value)
    return match is not None and "/" in match["path"]


def _plain_empty(value: str) -> str:
    """The empty token as `split_values` reads it, where the template's backticks kept it."""
    return EMPTY if _is_empty(value) else value


def _scope(path: Path, bullet: BriefField) -> tuple[_Scope, ...]:
    found: list[_Scope] = []
    for value in split_values(bullet.value, EMPTY):
        match = SCOPE_RE.fullmatch(value)
        if match is None:
            raise _unreadable(path, bullet, "holds an empty value between two commas")
        found.append(_Scope(match["path"], match["scratch"] is not None))
    return tuple(found)


def _looked_up(path: Path, bullet: BriefField) -> tuple[str, ...]:
    """The services the lookup bullet's command names: the word after each `--service`, or what
    follows `--service=`, as the shell passes it to the command. The command is split into
    words as a shell splits it, one code span around it dropped. One that cannot be split, or
    that ends with a `--service` naming nothing, is no command the lint can read. No
    `--service` at all asks for the whole table: no service."""
    command = bullet.value.strip().strip("`").strip()
    try:
        words = shlex.split(command)
    except ValueError:
        raise _unreadable(
            path, bullet, "cannot be split into words as a shell splits a command"
        ) from None
    found: list[str] = []
    for at, word in enumerate(words):
        if word == SERVICE_FLAG:
            if at + 1 == len(words):
                raise _unreadable(
                    path, bullet, f"ends with {SERVICE_FLAG}, naming no service"
                )
            found.append(words[at + 1])
        elif word.startswith(f"{SERVICE_FLAG}="):
            found.append(word.removeprefix(f"{SERVICE_FLAG}="))
    return tuple(found)


def _is_context_heading(text: str) -> bool:
    """`Context`, or a heading that starts with `Context (`, as the template heads it."""
    return text == CONTEXT_HEADING or text.startswith(f"{CONTEXT_HEADING} (")


def _is_files_bullet(line: SourceLine) -> bool:
    if line.fenced:
        return False
    match = BRIEF_FIELD_RE.fullmatch(line.text)
    return match is not None and match["name"].strip() == FILES_BULLET


def _is_path(span: str) -> bool:
    """A backticked span read as a path: a slash in it, and no space, URL scheme or wildcard."""
    return (
        "/" in span
        and "://" not in span
        and not any(char.isspace() or char in "*?" for char in span)
    )


def _files_citations(document: Document) -> tuple[_Citation, ...]:
    """The paths in the Context section's Files bullet: the bullet and the lines indented under
    it, a nested list included, so a path written there is not skipped unread."""
    section = find_section(document.path, document.lines, _is_context_heading)
    if section is None:
        return ()
    lines = section.lines
    starts = [index for index, line in enumerate(lines) if _is_files_bullet(line)]
    if len(starts) > 1:
        raise CouldNotMeasure(
            document.path,
            lines[starts[1]].number,
            f"the `## {section.heading.text}` section has a second {FILES_BULLET} bullet",
        )
    if not starts:
        return ()
    end = starts[0] + 1
    while end < len(lines) and (
        not lines[end].text.strip() or lines[end].text[:1] in (" ", "\t")
    ):
        end += 1
    return tuple(
        _Citation(span, line.number)
        for line in lines[starts[0] : end]
        if not line.fenced
        for span in CODE_SPAN_RE.findall(line.text)
        if _is_path(span)
    )


# --- the kinds --------------------------------------------------------------------------------


def _missing_field(context: _Context) -> Iterator[Finding]:
    """A required bullet the block lacks, at the Service heading; one it leaves empty carries no
    value, so it is missing too, at its own line."""
    brief = context.brief
    for name in REQUIRED_FIELDS:
        if brief.field(name) is None:
            bullet = brief.bullets.get(name)
            at = brief.heading if bullet is None else bullet.line
            yield Finding(at, "missing-field", name)


def _unpinned_contract(context: _Context) -> Iterator[Finding]:
    """A contract written without a version in the spec's form: `@latest` pins nothing."""
    bullet = context.brief.field("Contracts")
    if bullet is not None:
        for contract in context.brief.contracts:
            if not contract.pinned:
                yield Finding(bullet.line, "unpinned-contract", contract.id)


def _no_contract_test(context: _Context) -> Iterator[Finding]:
    """A contract marked `(changed)` with no entry under Contract tests. An unchanged one needs
    none."""
    bullet = context.brief.field("Contracts")
    tested = {entry.contract for entry in context.brief.tests}
    if bullet is not None:
        for contract in context.brief.contracts:
            if contract.changed and contract.id not in tested:
                yield Finding(bullet.line, "no-contract-test", contract.id)


def _no_scratch(context: _Context) -> Iterator[Finding]:
    """A write scope with no path marked `(scratch)`."""
    bullet = context.brief.field("Write scope")
    if bullet is not None and not any(item.scratch for item in context.brief.scope):
        yield Finding(bullet.line, "no-scratch", bullet.name)


def _no_predecessor_prs(context: _Context) -> Iterator[Finding]:
    """Predecessor streams names a stream while Predecessor pull requests is `none`. The reverse
    is no finding: a stream may wait on pull requests from outside the plan."""
    streams = context.brief.field("Predecessor streams")
    requests = context.brief.field("Predecessor pull requests")
    if (
        streams is not None
        and requests is not None
        and not _is_empty(streams.value)
        and _is_empty(requests.value)
    ):
        yield Finding(requests.line, "no-predecessor-prs", requests.name)


def _is_empty(value: str) -> bool:
    """Whether a value is the empty token `none`, written plain or in backticks as the
    template writes it."""
    return value.strip().strip("`").strip() == EMPTY


def _bad_revision(context: _Context) -> Iterator[Finding]:
    bullet = context.brief.field("Spec revision")
    if bullet is not None:
        words = bullet.value.split()
        if not words or REVISION_RE.fullmatch(words[0]) is None:
            yield Finding(bullet.line, "bad-revision", bullet.name)


def _exists(path: Path) -> bool:
    """Whether anything sits at `path`, a path the guard returned. A name the system refuses
    (a control character or a wildcard on Windows, a name too long) is a name nothing can have:
    absent. Any other refusal is raised for the caller, which says where."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return False
    except OSError as error:
        if error.errno in _UNNAMEABLE:
            return False
        raise
    return True


def _service_of(cited: str, services: Collection[str]) -> str | None:
    """The service of `services` whose folder a path the guard let stay inside names or lies in,
    read lexically: the longest such name, since a monorepo's folder may hold another's. None when
    it is in none of them."""
    path = posixpath.normpath(cited)
    holding = [name for name in services if f"{path}/".startswith(f"{name}/")]
    return max(holding, key=len, default=None)


def _paths(context: _Context) -> Iterator[Finding]:
    """Four kinds, one judgement per cited path; see the module's account of their order."""
    brief = context.brief
    repository = brief.field("Repository")
    for citation in brief.citations:
        cited = citation.cited
        guarded = workspace.guard(context.workspace, cited).path
        if guarded is None:
            yield Finding(citation.line, "path-outside-workspace", cited)
            continue
        service = _service_of(cited, context.services)
        if service is None:
            yield Finding(citation.line, "path-without-repository", cited)
            continue
        if citation.exists:
            try:
                found = _exists(guarded)
            except OSError as error:
                raise CouldNotMeasure(
                    brief.path,
                    citation.line,
                    f"{cited} could not be looked up ({type(error).__name__})",
                ) from None
            if not found:
                yield Finding(citation.line, "unresolved-path", cited)
        elif citation.write and repository is not None and service != repository.value:
            yield Finding(citation.line, "write-outside-repository", cited)


def _lookup_service_unknown(context: _Context) -> Iterator[Finding]:
    """A lookup bullet whose command names a service with no team-map row. The service need not
    be the brief's own repository: a brief may point at another service's row."""
    bullet = context.brief.field(LOOKUP_FIELD)
    if bullet is not None:
        for service in context.brief.looked_up:
            if service not in context.services:
                yield Finding(bullet.line, "lookup-service-unknown", service)


# A kind not listed here is never run.
CHECKS: tuple[Check, ...] = (
    _missing_field,
    _unpinned_contract,
    _no_contract_test,
    _no_scratch,
    _no_predecessor_prs,
    _bad_revision,
    _paths,
    _lookup_service_unknown,
)


# --- printing ---------------------------------------------------------------------------------


def _printable(line: str) -> str:
    """ASCII with no control character, whatever a file or an argument held."""
    return UNPRINTABLE_RE.sub("?", checks.ascii_safe(line))


def _finding_line(finding: Finding, report: Report) -> str:
    where = f"{shown(report.brief, report.workspace)}:{finding.line}"
    subject = finding.subject
    if UNPRINTABLE_RE.search(subject):
        subject = f"{where}: unprintable value"
    return f"{where}: {BLOCKER} {finding.kind}: {subject}"


def _scan_line(report: Report) -> str:
    surface = report.surface
    noun = "brief" if surface.briefs == 1 else "briefs"
    read = (
        f"{surface.briefs} {noun}, {surface.fields} fields, {surface.paths} paths, "
        f"{surface.rows} team-map rows"
    )
    # The accepted-findings file's segment closes the line, once the file has been read.
    if report.baseline is not None:
        read += report.baseline.segment
    return f"--- brief-check: {len(report.findings)} blocker(s); read {read} ---"


def render(report: Report) -> list[str]:
    """The lines brief-check prints: the could-not-measure or no-verdict line, else one line per
    finding, then each finding the accepted-findings file accepts after the word
    `pre-existing:`, with the reason the file gives for it on the next line, then the file's stale
    or dropped entries; then the scan surface, on every run."""
    lines: list[str] = []
    if report.unmeasured is not None:
        lines.append(report.unmeasured)
    elif report.no_verdict:
        lines.append(f"{shown(report.brief, report.workspace)}: {NO_VERDICT}")
    lines += [_finding_line(finding, report) for finding in report.findings]
    for finding, reason in zip(report.pre_existing, report.reasons, strict=True):
        lines.append(accepted_findings.PRE_EXISTING + _finding_line(finding, report))
        lines += accepted_findings.because(reason)
    if report.baseline is not None and report.unmeasured is None:
        lines += report.baseline.lines
    lines.append(_scan_line(report))
    return [_printable(line) for line in lines]
