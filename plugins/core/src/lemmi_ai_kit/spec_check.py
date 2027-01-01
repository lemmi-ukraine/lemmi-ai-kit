"""`spec-check`, the drift check: a multi-service spec's declared ids held to each other and to
the workspace they span.

The tables are the master and the Mermaid blocks are views checked against them. Without a
spec the check runs the workspace scan alone: the team map against the child repositories (in a
monorepo, its service folders, as `service_index.service_scan` finds them; for a map in an extra
checkout of the team project those at its main one, as `team_view.services_of` does), both
directions, and each service's freshness (below). With `--spec` it also reads the design's
three sections (`design.md` is required), `tasks.md` when it exists (at the design gate it does
not, and the task, stream and merge-order checks are named as not run), and every brief under
`briefs/` with a Service section; each `--flows` document adds its `contract:` hops. Only
declared ids are compared: a call that no table, diagram or flow document declares is invisible
to this check.

The kit's exit codes: 0 clean, 1 findings, 2 could not measure or no verdict, and 2 too when no
finding is left and a service's freshness could not be measured, or when it could not be
measured in a run asked to write the accepted-findings file, which then writes nothing.
Cannot-measure is never a pass: an input the readers cannot read stops the run with exit 2 and
names it, and no finding is printed beside it. A run that found nothing because it
read nothing (no service repository in the workspace or, with a spec, no row in its Services
table) ends the same way, naming the empty input; a run with findings prints them and exits 1,
however little it read. The run opens only paths that stay inside the workspace, or inside the
folder those services sit in (the guard of `workspace.py`) and opens the path the guard returned, never the one it was given; it
writes nothing but the accepted-findings file, and that only on `--write-baseline`, and prints
only ids, names, paths and line numbers, besides the freshness texts below; a printed value
holding a control character prints as `<path:line>: unprintable value`, and a could-not-measure
line that would quote one says `unprintable value` alone, while a freshness text writes each
such character as `?`, as the lookup does. Printed paths are relative to the workspace
folder and read lexically: no link is followed to print a path.

**The accepted-findings file** (`accepted_findings.py`) in the tracked location lists the findings a
team accepts as already there. With `--baseline` the run reads it only once it has measured: a
finding the file accepts prints after the word `pre-existing:` and sets no exit code, an
accepted finding the run no longer finds prints as `stale:`, and the scan line counts both. A
file that cannot be read is could not measure, and a run over an empty input stays could not
measure when the file accepts every finding it found. With `--write-baseline` the run writes its
findings into the file instead, replacing the entries of the files it read, and exits 0; it
writes nothing over an empty input, when it could not measure, or when a service's freshness
could not be measured (below), and then exits 2. A run that names a spec judges no freshness,
so it leaves every `changed-since-read` entry alone: it neither judges it, nor prints it as
stale, nor drops it in a write.

**Freshness.** A run that names no spec also judges each Service the team map names, once at
its first row however many rows name it, by `service_index.verdicts`, which compares the map with
the clone and with the service's shared branch as last fetched. A service that reads `changed
since read`, on both sides or in the clone of a service whose shared branch is not known or not
asked, is a Major `changed-since-read` finding at that row, its subject the service and the files
its verdict names, masked as the lookup prints them, and its accepted-findings key the service
alone, so an accepted finding stays accepted through later edits; an accepted one the run no longer
finds prints as stale with a note that it still accepts that service's next finding until
`--write-baseline` writes the file again. Where only the clone or only the shared branch differs
the run prints a `note:` line at that row, which is no finding: it sets no exit code and enters no
accepted-findings file.
The services whose freshness cannot be measured are named in one
could-not-measure line printed first, or directly after the run's own when it has one, those
that share a reason text in one group, the services and the groups in the order of their rows;
the run then exits 2 when no finding is left, after the rules above, and that line never sets
the could-not-measure state of the run. A reason that
holds for the whole map (the table in `AGENTS.md`, no provenance block, a block that cannot be
read) names every service; a service whose row names no folder of the workspace is left out,
because `row-without-folder` reports that row. The scan line counts the verdicts after the
repositories count, the two one-sided states only when a service has one, and names the services
whose shared branch is not known; the blind-spot sentence follows it. A run that judges no service
prints neither, and a run that names a spec judges no freshness.

Three rules go past what a kind's name says, and each is stated again at its function: a
contract the change removes must label a message in a Before diagram, since no After diagram
can show it (`contract-not-in-flows`); a `(published by S)` that names no row of the Streams
table ends the run as could not measure, at the contract's row, rather than printing a
`contract-first-order` finding against every stream that uses the contract; and a changed
contract whose producer or a consumer is no node of the graph is a `contract-not-drawn`
finding of its own.

**Adding a kind.** A kind is one small function in one of three registries, chosen by what it
reads: `WORKSPACE_CHECKS` take the `Context` (the team map and the scan; with or without a
spec), `SPEC_CHECKS` also take the read `Spec`, and `TASK_CHECKS` also take its `TaskPlan`,
and run only when `tasks.md` exists. A task kind that reads streams or the merge order takes
them from `_relations`, which ends the run as could not measure when a reference names
nothing or the Predecessors or Waits for form a cycle. A function yields `Finding`s at the line
of the element the finding is about. Its kind joins `KINDS`, and a planted case in
`tests/test_spec_check.py` asserts it: the kind census there fails a declared kind that no
planted case asserts. Standard library only.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TypeAlias

from lemmi_ai_kit import (
    accepted_findings,
    checks,
    mermaid,
    provenance,
    service_index,
    team_view,
    workspace,
)
from lemmi_ai_kit.spec_tables import (
    CONTRACT_HEADING,
    CONTRACT_ID_RE,
    FLOWS_HEADING,
    MERGE_HEADING,
    OUTSIDE,
    STREAMS_HEADING,
    UNPRINTABLE_RE,
    VERSION,
    ContractAction,
    ContractRow,
    ContractTestAt,
    CouldNotMeasure,
    Document,
    Flow,
    MergeStep,
    MigrationStep,
    ServiceBlock,
    ServiceRow,
    StreamRow,
    TaskBlock,
    TaskPlan,
    TeamMapRow,
    read_design,
    read_document,
    read_service_block,
    read_tasks,
    read_team_map,
    shown,
)

# The two tokens of `checks.SEVERITIES` a finding prints.
BLOCKER, MAJOR = checks.SEVERITIES[:2]

# Every kind spec-check reports. A kind declared here without a planted case in
# tests/test_spec_check.py fails the kind census. The order carries no meaning: nothing sorts
# or prints by it (findings print by file, line, kind and subject).
KINDS: tuple[str, ...] = (
    "repo-unmapped",
    "row-without-folder",
    "task-repo-not-node",
    "node-without-task",
    "node-unmapped",
    "brief-service-unknown",
    "node-not-party",
    "contract-not-drawn",
    "edge-not-contract",
    "contract-not-in-flows",
    "message-without-contract",
    "no-migration-steps",
    "no-contract-test",
    "shared-write-path",
    "shared-contract-change",
    "merge-before-producer",
    "contract-cycle",
    "unknown-contract",
    "graph-table-mismatch",
    "duplicate-id",
    "edge-style",
    "wave-order",
    "contract-first-order",
    "path-outside-workspace",
    "changed-since-read",
)

TASKS_ABSENT = "tasks.md: absent, task, stream and merge-order checks not run"
WORKSPACE_ONLY = "spec: not given, workspace scan only"
NO_VERDICT = "no verdict: not a multi-service spec"
# A hop into another repository, `contract: C1 v2 -> billing`: only the id is
# compared, and `subcontract:` is no hop.
HOP_RE = re.compile(r"(?<![A-Za-z0-9_-])contract:\s*(?P<id>[A-Za-z][A-Za-z0-9-]*)")
BRIEFS_FOLDER = "briefs"
# An edge label is one contract id, optionally followed by one version, and nothing else:
# `C1 v2 C2` names no contract.
EDGE_LABEL_RE = re.compile(rf"(?P<id>{CONTRACT_ID_RE.pattern})(?:\s+{VERSION})?")
# An incompatible contract's Migration steps, in this order.
MIGRATION_ORDER = ("expand", "migrate", "contract")


@dataclass(frozen=True)
class Finding:
    """One finding, at the line of the element it is about.

    `subject` holds ids, names and paths only. `value_at` locates a value the subject
    quotes when it was read elsewhere than `path:line` (a task's Repository bullet below its
    heading); a subject holding a control character prints as that place instead. `keyed_by`
    is the subject the accepted-findings file keys the finding by when that is not `subject`:
    one that carries a line number, which moves with every edit above it. `note` is text
    printed on its own indented line under the finding, never part of the subject, so an
    accepted-findings file that matches the subject keeps matching.
    """

    path: Path
    line: int
    severity: str
    kind: str
    subject: str
    value_at: tuple[Path, int] | None = None
    keyed_by: str | None = field(default=None, compare=False)
    note: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"spec-check declares no kind {self.kind!r}")
        if self.severity not in (BLOCKER, MAJOR):
            raise ValueError(
                f"a finding is {BLOCKER} or {MAJOR}, not {self.severity!r}"
            )


@dataclass(frozen=True)
class Brief:
    """A file under `<spec>/briefs/` with a Service section."""

    path: Path
    block: ServiceBlock


@dataclass(frozen=True)
class Diagrams:
    """One flow's Before and After diagrams; None where the flow says none."""

    flow: Flow
    before: mermaid.SequenceDiagram | None
    after: mermaid.SequenceDiagram | None

    @property
    def present(self) -> tuple[mermaid.SequenceDiagram, ...]:
        return tuple(diagram for diagram in (self.before, self.after) if diagram)


@dataclass(frozen=True)
class Hop:
    line: int
    contract_id: str


@dataclass(frozen=True)
class FlowDocument:
    """A `--flows` document and every `contract:` hop outside its fenced blocks."""

    path: Path
    hops: tuple[Hop, ...]


@dataclass(frozen=True)
class Spec:
    """Everything a run that names a spec reads, each element with its line."""

    folder: Path
    design_path: Path
    services: tuple[ServiceRow, ...]  # the graph's nodes, the master list
    flowchart: mermaid.Flowchart
    contracts: tuple[ContractRow, ...]
    flows: tuple[Diagrams, ...]
    tasks: TaskPlan | None  # None: no tasks.md yet (the design gate)
    briefs: tuple[Brief, ...]
    outside_briefs: tuple[
        Path, ...
    ]  # files under briefs/ that leave the workspace, unopened
    flow_documents: tuple[FlowDocument, ...]

    @property
    def nodes(self) -> frozenset[str]:
        """The graph's nodes: the Services table's names, touched or party."""
        return frozenset(row.service for row in self.services)

    @property
    def contract_ids(self) -> frozenset[str]:
        return frozenset(contract.id for contract in self.contracts)


# The freshness counts of the scan line, in the order it prints them.
COUNTED_STATES = (
    provenance.State.UNCHANGED,
    provenance.State.CHANGED,
    provenance.State.UNKNOWN,
)
# The two states in which one side alone differs from the map: each gets a note (`_one_sided`), and
# a count only when a service has it.
ONE_SIDED = (provenance.State.ONLY_CLONE, provenance.State.ONLY_SHARED)


@dataclass(frozen=True)
class Freshness:
    """The verdict of each service a run that names no spec judges, beside the line of its
    first row, in the order of those rows: every Service of the team map once, except one
    whose row names no folder of the workspace while no reason holds for the whole map.
    `map_file` is the file that holds the table. `no_pull` is the line that takes back their advice
    to pull the team project (`team_view.no_pull`)."""

    map_file: Path
    judged: tuple[tuple[int, provenance.Judged], ...]
    no_pull: str = ""

    def count(self, state: provenance.State) -> int:
        """How many of the services read `state`."""
        return sum(verdict.state is state for _, verdict in self.judged)


@dataclass(frozen=True)
class Context:
    """What every run reads: the one team map, its rows and the workspace's repositories, and
    in a run that names no spec the freshness of the services it judges."""

    workspace: Path
    team_map: workspace.MarkedBlock
    team_rows: tuple[TeamMapRow, ...]
    scan: workspace.WorkspaceScan
    spec: Spec | None  # None: no --spec, the workspace scan alone
    freshness: Freshness | None = None  # None: a spec named, or no service judged
    # Where the scan found the services: not in `workspace` for a map in an extra checkout.
    found: team_view.Services | None = None

    @property
    def services(self) -> frozenset[str]:
        """The team map's Service values: folder names, matched exactly."""
        return frozenset(row.service for row in self.team_rows)

    def named(self, path: Path) -> str:
        """`path` as the accepted-findings file names it: as a run on the folder that holds the
        services prints it. A file of an extra checkout is named as the main one's: in the specs
        layout that name starts with the specs repository's."""
        tracked = self.team_map.tracked_location
        found = self.found
        if found is None or found.main is None or not path.is_relative_to(tracked):
            return shown(path, self.workspace)
        return shown(found.main / path.relative_to(tracked), found.folder)

    def by_touch(self, name: str) -> str:
        """Blocker when the change touches `name`, a graph node touched or party, else
        Major; a run that names no spec touches nothing."""
        return BLOCKER if self.spec is not None and name in self.spec.nodes else MAJOR

    @property
    def duplicate_severity(self) -> str:
        """Blocker in a run that names a spec, else Major."""
        return BLOCKER if self.spec is not None else MAJOR


@dataclass
class Surface:
    """The counts of the scan-surface line, filled in as each input is read."""

    services: int = 0
    contracts: int = 0
    messages: int = 0
    tasks: int = 0
    briefs: int = 0
    repositories: int = 0
    flow_documents: int | None = None  # None: no --flows given
    hops: int = 0
    tasks_absent: bool = False
    links_skipped: tuple[str, ...] = ()  # child links inside the workspace, not entered


@dataclass(frozen=True)
class Report:
    workspace: Path
    spec_given: bool
    findings: tuple[Finding, ...] = ()
    surface: Surface = field(default_factory=Surface)
    participants: tuple[str, ...] | None = (
        None  # non-service participants; None: no flow read
    )
    unmeasured: str | None = None  # the could-not-measure line
    no_verdict: bool = False
    # The files the run read, as the accepted-findings file names them; None: it did not measure.
    scope: accepted_findings.Scope | None = None
    # With --baseline, `findings` holds the new findings and these the ones the file accepts.
    pre_existing: tuple[Finding, ...] = ()
    reasons: tuple[str, ...] = ()  # why the file accepts each of `pre_existing`, or ""
    baseline: accepted_findings.Outcome | None = None  # what the run did with the file
    freshness: Freshness | None = None  # None: a spec named, or no service judged
    place: str = ""  # where the services are, when not in the workspace folder
    # The plan whose merge order waits for a pull request of another spec: printed, not judged.
    waits_outside: TaskPlan | None = None

    @property
    def exit_code(self) -> int:
        if self.unmeasured is not None or self.no_verdict:
            return 2
        if self.baseline is not None and self.baseline.wrote:
            return 0  # a write reports that it wrote, not a verdict
        if self.findings:
            return 1
        # A freshness that could not be measured is no pass, though it hides no finding.
        freshness = self.freshness
        if freshness is not None and freshness.count(provenance.State.UNKNOWN):
            return 2
        return 0


class _Refused(Exception):
    """A path argument spec-check cannot use: could not measure, naming the argument."""


class _NoVerdict(Exception):
    """A design without the three sections."""


WorkspaceCheck: TypeAlias = Callable[[Context], Iterable[Finding]]
SpecCheck: TypeAlias = Callable[[Context, Spec], Iterable[Finding]]
TaskCheck: TypeAlias = Callable[[Context, Spec, TaskPlan], Iterable[Finding]]


# --- the run ----------------------------------------------------------------------------------


def check(
    workspace_folder: Path,
    spec: Path | None = None,
    flows: Sequence[Path] = (),
    baseline: accepted_findings.Mode | None = None,
) -> Report:
    """Run spec-check on `workspace_folder`, with the spec folder `spec` and the `flows`
    documents when given. Every path must be absolute. `baseline` judges the run by the
    accepted-findings file in the tracked location, or writes the run's findings into it.

    A kind may raise `CouldNotMeasure` too, for a relation it cannot compute (a cycle in
    Predecessors): the run then ends as could not measure, with no finding printed.
    """
    surface = Surface()
    given = spec is not None
    # A path argument is normalised once, here, and every path read later is derived from
    # the result: the guard checks a path lexically, so a dot-dot after a link must not be
    # left for the system to follow.
    workspace_folder = _normalised(workspace_folder)
    spec = None if spec is None else _normalised(spec)
    flows = [_normalised(flow) for flow in flows]
    try:
        _check_arguments(workspace_folder, spec, flows)
        context = _read(workspace_folder, spec, flows, surface)
        findings = _findings(context)
    except CouldNotMeasure as problem:
        unmeasured = problem.render(workspace_folder)
        return Report(workspace_folder, given, (), surface, None, unmeasured)
    except _Refused as refusal:
        unmeasured = f"could not measure: {refusal}"
        return Report(workspace_folder, given, (), surface, None, unmeasured)
    except _NoVerdict:
        return Report(workspace_folder, given, (), surface, no_verdict=True)
    # After every check has run: a run that found nothing because it read nothing could
    # not measure, and says which input was empty. A run with findings keeps them and exit 1.
    empty = None if findings else _read_nothing(context)
    if empty is not None:
        return Report(workspace_folder, given, (), surface, None, empty)
    spec_read = context.spec
    participants = (
        None if spec_read is None else _non_service_participants(context, spec_read)
    )
    scope = _files_read(context)
    report = Report(
        workspace_folder,
        given,
        findings,
        surface,
        participants,
        scope=scope,
        freshness=context.freshness,
        place="" if context.found is None else context.found.note,
        waits_outside=None if spec_read is None else spec_read.tasks,
    )
    return report if baseline is None else _baselined(report, context, scope, baseline)


def _normalised(path: Path) -> Path:
    """`path` with its dot and dot-dot segments folded lexically, as the guard reads it."""
    return Path(os.path.normpath(path))


def _findings(context: Context) -> tuple[Finding, ...]:
    found = [finding for run in WORKSPACE_CHECKS for finding in run(context)]
    spec = context.spec
    if spec is not None:
        found += [finding for run in SPEC_CHECKS for finding in run(context, spec)]
        if spec.tasks is not None:
            plan = spec.tasks
            found += [
                finding for run in TASK_CHECKS for finding in run(context, spec, plan)
            ]
    root = context.workspace
    return tuple(
        sorted(
            dict.fromkeys(found),
            key=lambda f: (shown(f.path, root), f.line, f.kind, f.subject),
        )
    )


def _read_nothing(context: Context) -> str | None:
    """The could-not-measure line of a run that read no service repository in the workspace,
    or, in a run that names a spec, no row of the design's Services table; None when it read
    both. `check` asks only when no check found anything, so no finding is ever hidden. A run
    judged by the accepted-findings file asks again when the file accepts every finding it
    found, and a write asks before it writes, so accepting findings never turns a run that
    read nothing into a pass."""
    if not context.scan.repositories:
        return (
            "could not measure: the workspace holds no service repository: no folder "
            "directly inside it holds .git, apart from the specs repository"
        )
    spec = context.spec
    if spec is not None and not spec.services:
        what = "the Services table lists no service"
        return CouldNotMeasure(spec.design_path, None, what).render(context.workspace)
    return None


# --- the accepted-findings file ---------------------------------------------------------------

# The text that ends the stale line of an accepted entry, per kind. A `changed-since-read` entry
# is keyed by the service alone, so it accepts that service's next finding whatever files it names.
STALE_NOTES: Mapping[str, str] = {
    "changed-since-read": (
        "; it still accepts the next changed-since-read finding of this service until "
        "--write-baseline writes the accepted-findings file again"
    ),
}


def key_of(finding: Finding, root: Path) -> accepted_findings.Key:
    """The key the accepted-findings file accepts `finding` by: its file as the run prints it,
    relative to `root`, its kind, and its subject, or the line-free subject its kind supplies.
    It is built from the finding, never from its printed line, which is made ASCII and prints
    a subject holding a control character as a place."""
    subject = finding.subject if finding.keyed_by is None else finding.keyed_by
    return accepted_findings.Key(
        accepted_findings.SPEC_CHECK, shown(finding.path, root), finding.kind, subject
    )


def _files_read(context: Context) -> accepted_findings.Scope:
    """The files the run read, as `Context.named` names them: the team map's and, in a run that
    names a spec, every file under the spec folder and each `--flows` document. A run that names a
    spec judges no freshness, so its scope exempts `changed-since-read`: such an entry is neither
    judged, nor printed as stale, nor dropped by its write."""
    spec = context.spec
    team_map = context.named(context.team_map.path)
    if spec is None:
        return accepted_findings.spec_check_scope(team_map, None, ())
    return accepted_findings.spec_check_scope(
        team_map,
        context.named(spec.folder),
        (context.named(document.path) for document in spec.flow_documents),
        ("changed-since-read",),
    )


def _baselined(
    report: Report,
    context: Context,
    scope: accepted_findings.Scope,
    mode: accepted_findings.Mode,
) -> Report:
    """`report`, a run that measured, judged by the accepted-findings file in the tracked location
    or written into it.

    The file is read only here, after the run measured, so a run that could not measure or gave
    no verdict prints and exits as it does without the flag. An empty input is never accepted:
    a write over one is refused, and a judged run whose every finding the file accepts ends as
    could not measure naming the empty input. A file that cannot be read ends the run as could
    not measure, its line first. A run that ends at exit 2 prints no finding, but for the
    pre-existing ones of a judged run whose freshness could not be measured.

    Freshness that could not be measured never makes the run could not measure itself. A judged
    run prints its findings left as new and the accepted ones after `pre-existing:`, below the
    line naming the services, and exits 2 when none is new. A write over it writes nothing: the
    run ends as stopped, with no finding, no baseline segment and its freshness kept, so it
    prints that line first and `spec: not given`, and exits 2. The stale line of an accepted
    `changed-since-read` entry ends with the note that it still accepts that service's next
    finding until the file is written again."""
    root = report.workspace
    place = accepted_findings.place(context.team_map.tracked_location)
    file = shown(place, root)
    keys = [
        replace(key_of(finding, root), file=context.named(finding.path))
        for finding in report.findings
    ]
    empty = _read_nothing(context)
    stopped = replace(report, findings=(), participants=None)
    if mode is accepted_findings.Mode.WRITE and empty is not None:
        return replace(stopped, unmeasured=empty)
    freshness = report.freshness
    unknown = freshness is not None and freshness.count(provenance.State.UNKNOWN) > 0
    try:
        was = accepted_findings.held(root, place)
        accepted = accepted_findings.read(root, place)
        if mode is accepted_findings.Mode.WRITE:
            if unknown:
                return stopped
            done = accepted_findings.merge(keys, scope, accepted or {})
            accepted_findings.write(root, place, done.entries, was)
            return replace(report, baseline=accepted_findings.written(file, done))
    except CouldNotMeasure as problem:
        return replace(stopped, unmeasured=problem.render(root))
    judgement = accepted_findings.judge(keys, scope, accepted or {})
    outcome = accepted_findings.judged(file, accepted, judgement, STALE_NOTES)
    judged = list(
        zip(report.findings, judgement.pre_existing, judgement.reasons, strict=True)
    )
    new = tuple(finding for finding, old, _ in judged if not old)
    if not new and empty is not None:
        return replace(stopped, unmeasured=empty, baseline=outcome)
    old = [(finding, why) for finding, accepted_one, why in judged if accepted_one]
    return replace(
        report,
        findings=new,
        pre_existing=tuple(finding for finding, _ in old),
        reasons=tuple(why for _, why in old),
        baseline=outcome,
    )


def _check_arguments(
    workspace_folder: Path, spec: Path | None, flows: Sequence[Path]
) -> None:
    named = [("--workspace", workspace_folder), *(("--flows", flow) for flow in flows)]
    if spec is not None:
        named.insert(1, ("--spec", spec))
    for flag, path in named:
        if not path.is_absolute():
            raise _Refused(
                f"{flag} {path.as_posix()} is a relative path; every path argument is absolute"
            )
    if not _is_folder("--workspace", workspace_folder):
        raise _Refused(
            f"the --workspace folder {workspace_folder.name} is not a folder"
        )
    if flows and spec is None:
        raise _Refused("--flows needs --spec")
    if spec is not None:
        guarded = workspace.guard(workspace_folder, spec).path
        if guarded is None:
            raise _Refused(
                f"the --spec folder {spec.name} is outside the --workspace folder; "
                "it is not opened"
            )
        if not _is_folder("--spec", spec, guarded):
            raise _Refused(f"the --spec folder {spec.name} is not a folder")
    for flow in flows:
        if workspace.guard(workspace_folder, flow).path is None:
            raise _Refused(
                f"the --flows document {flow.name} is outside the --workspace folder; "
                "it is not opened"
            )


def _is_folder(flag: str, folder: Path, probed: Path | None = None) -> bool:
    """Whether the folder the argument `flag` names is one. `probed` is the path to ask about
    when that is not `folder` itself: the one the guard returned.

    A stat the system refuses is could not measure naming the argument by its flag and its
    folder's name, as every other entry the run may not look at is named. `Path.is_dir` would
    raise that refusal out of the run, as an error line holding the machine's full path."""
    try:
        return workspace.is_folder(folder if probed is None else probed)
    except CouldNotMeasure as problem:
        raise _Refused(f"the {flag} folder {folder.name}: {problem.what}") from None


def _read(
    workspace_folder: Path, spec: Path | None, flows: Sequence[Path], surface: Surface
) -> Context:
    # Each count is set as soon as its input has been read, so a run that stops later still
    # says what it read. The children come first: a run that finds no team map has looked at
    # the map file and the AGENTS.md of each of them.
    surface.repositories = len(workspace.scan_workspace(workspace_folder).repositories)
    block = workspace.find_team_map(workspace_folder)
    rows = read_team_map(block.path, block.body, block.begin_line)
    # A monorepo's service folders, as service-index and the lookup take them.
    services = team_view.services_of(workspace_folder, block, rows)
    surface.repositories = len(services.scan.repositories)
    surface.links_skipped = services.scan.links_skipped
    read = Context(workspace_folder, block, rows, services.scan, None, None, services)
    if spec is not None:
        return replace(read, spec=_read_spec(workspace_folder, spec, flows, surface))
    freshness = _freshness(workspace_folder, block, rows, services)
    return replace(read, freshness=freshness)


def _freshness(
    workspace_folder: Path,
    block: workspace.MarkedBlock,
    rows: Sequence[TeamMapRow],
    services: team_view.Services,
) -> Freshness | None:
    """The freshness of each Service of `rows`, judged once and placed at its first row; None
    when no service is judged. A service whose row names no folder of the workspace is left
    out, since `row-without-folder` reports that row and a team that accepts that finding must
    be able to reach exit 0; a reason that holds for the whole map is decided before any folder
    is looked for, so it keeps every service."""
    first: dict[str, int] = {}
    for row in rows:
        first.setdefault(row.service, row.line)
    verdicts = service_index.verdicts(
        services.folder,
        block,
        tuple(first),
        services.scan,
        map_folder=workspace_folder,
    )
    judged = tuple(
        (first[service], verdict)
        for service, verdict in verdicts.items()
        if verdict.reason is not provenance.Reason.NO_FOLDER
    )
    if not judged:
        return None
    asked = any(verdict.asks_for_a_pull for _, verdict in judged)
    no_pull = team_view.no_pull(workspace_folder, block) if asked else ""
    return Freshness(block.path, judged, no_pull)


def _open(workspace_folder: Path, path: Path) -> Document:
    """The document at `path`, read from the path the guard returns and from nothing else: it
    is opened only when it stays inside the workspace."""
    opened = workspace.guard(workspace_folder, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, workspace.NOT_OPENED)
    return read_document(path, opened)


def _read_spec(
    workspace_folder: Path, folder: Path, flows: Sequence[Path], surface: Surface
) -> Spec:
    design = read_design(_open(workspace_folder, folder / "design.md"))
    if not design.headings:
        raise _NoVerdict
    surface.services = len(design.services or ())
    if design.services is None or design.graph is None:
        raise CouldNotMeasure(design.path, None, "no service dependency graph")
    if design.contracts is None:
        raise CouldNotMeasure(design.path, None, f"no `## {CONTRACT_HEADING}` section")
    surface.contracts = len(design.contracts)
    if design.flows is None:
        raise CouldNotMeasure(design.path, None, f"no `## {FLOWS_HEADING}` section")
    flowchart = mermaid.read_flowchart(design.graph)
    diagrams = tuple(_diagrams(flow) for flow in design.flows)
    surface.messages = sum(
        len(diagram.messages) for flow in diagrams for diagram in flow.present
    )
    plan: TaskPlan | None = None
    tasks_path = folder / "tasks.md"
    if workspace.present(tasks_path):
        plan = read_tasks(_open(workspace_folder, tasks_path))
        surface.tasks = len(plan.tasks)
    else:
        surface.tasks_absent = True
    briefs, outside = _briefs(workspace_folder, folder / BRIEFS_FOLDER)
    surface.briefs = len(briefs)
    documents = tuple(_flow_document(workspace_folder, path) for path in flows)
    if flows:
        surface.flow_documents = len(documents)
        surface.hops = sum(len(document.hops) for document in documents)
    return Spec(
        folder,
        design.path,
        design.services,
        flowchart,
        design.contracts,
        diagrams,
        plan,
        briefs,
        outside,
        documents,
    )


def _diagrams(flow: Flow) -> Diagrams:
    before = None if flow.before is None else mermaid.read_sequence(flow.before)
    after = None if flow.after is None else mermaid.read_sequence(flow.after)
    return Diagrams(flow, before, after)


def _briefs(
    workspace_folder: Path, folder: Path
) -> tuple[tuple[Brief, ...], tuple[Path, ...]]:
    """The briefs with a Service section, and the files under `briefs/` that leave the
    workspace, which are reported and never opened."""
    if not workspace.present(folder):
        return (), ()
    listed = workspace.guard(workspace_folder, folder).path
    if listed is None:
        raise CouldNotMeasure(folder, None, workspace.NOT_OPENED)
    try:
        with os.scandir(listed) as entries:
            names = sorted(
                entry.name
                for entry in entries
                # In any case: brief-check reads a brief named `.MD`, so this run does too.
                if entry.name.lower().endswith(".md")
            )
    except OSError as error:
        raise CouldNotMeasure(
            folder, None, f"the folder could not be listed ({type(error).__name__})"
        ) from None
    briefs: list[Brief] = []
    outside: list[Path] = []
    for name in names:
        path = folder / name
        opened = workspace.guard(workspace_folder, path).path
        if opened is None:
            outside.append(path)
        elif workspace.is_file(opened, path):
            block = read_service_block(read_document(path, opened))
            if block is not None:
                briefs.append(Brief(path, block))
    return tuple(briefs), tuple(outside)


def _flow_document(workspace_folder: Path, path: Path) -> FlowDocument:
    document = _open(workspace_folder, path)
    hops = tuple(
        Hop(line.number, match["id"])
        for line in document.lines
        if not line.fenced
        for match in HOP_RE.finditer(line.text)
    )
    return FlowDocument(path, hops)


def _service_names(
    diagram: mermaid.SequenceDiagram, services: frozenset[str]
) -> dict[str, str]:
    """Participant id -> service name, for the participants whose id or alias text is a
    team-map Service."""
    names: dict[str, str] = {}
    for participant in diagram.participants:
        if participant.id in services:
            names[participant.id] = participant.id
        elif participant.alias is not None and participant.alias in services:
            names[participant.id] = participant.alias
    return names


def _non_service_participants(context: Context, spec: Spec) -> tuple[str, ...]:
    """Every participant that matched no team-map Service, by id."""
    services = context.services
    others = {
        participant.id
        for flow in spec.flows
        for diagram in flow.present
        for participant in diagram.participants
        if participant.id not in _service_names(diagram, services)
    }
    return tuple(sorted(others))


# --- the plan's relations ---------------------------------------------------------------------


@dataclass(frozen=True)
class Relations:
    """What the stream and merge-order kinds read from `tasks.md`, each relation transitive,
    directly or through others. A stream's tasks, and so its write paths and
    contracts, are the tasks whose Stream names it, never restated."""

    # Each stream's first row, in table order.
    streams: tuple[StreamRow, ...]
    # Stream -> the tasks whose Stream names it.
    work: Mapping[str, tuple[TaskBlock, ...]]
    # Stream -> every stream it comes after.
    after: Mapping[str, frozenset[str]]
    # Pull request -> every pull request it waits for.
    waits: Mapping[str, frozenset[str]]

    def side_by_side(self) -> Iterator[tuple[StreamRow, StreamRow]]:
        """Each pair of streams neither of which is a predecessor of the other, in table
        order."""
        for at, one in enumerate(self.streams):
            for other in self.streams[at + 1 :]:
                if (
                    one.stream not in self.after[other.stream]
                    and other.stream not in self.after[one.stream]
                ):
                    yield one, other


def _relations(plan: TaskPlan) -> Relations:
    """The plan's relations. A reference that names nothing, or a cycle in Predecessors or
    in Waits for, is could not measure: side by side and the merge order cannot be computed
    from it. A repeated stream row is duplicate-id's; the first counts. A pull request on
    several merge rows (one Contract action each) merges once, so it waits for every pull
    request any of its rows names, and a cycle among them is named at the first row of the
    pull request."""
    rows: dict[str, StreamRow] = {}
    for row in plan.streams:
        rows.setdefault(row.stream, row)
    direct_waits: dict[str, list[str]] = {}
    step_lines: dict[str, int] = {}
    for step in plan.merge_order:
        step_lines.setdefault(step.pull_request, step.line)
        direct_waits.setdefault(step.pull_request, []).extend(step.waits_for)
    _resolve_references(plan, rows.keys(), direct_waits.keys())
    after = _closure({name: row.predecessors for name, row in rows.items()})
    waits = _closure(direct_waits)
    stream_lines = {name: row.line for name, row in rows.items()}
    _no_cycle(plan.path, after, stream_lines, f"## {STREAMS_HEADING}: the Predecessors")
    _no_cycle(plan.path, waits, step_lines, f"## {MERGE_HEADING}: the Waits for cells")
    work = {
        name: tuple(task for task in plan.tasks if task.stream == name) for name in rows
    }
    return Relations(tuple(rows.values()), work, after, waits)


def _resolve_references(
    plan: TaskPlan, streams: Collection[str], pull_requests: Collection[str]
) -> None:
    """Could not measure at the first task or row that names a stream or a pull request
    that the plan's tables do not hold, or that marks one of their pull requests as outside:
    the mark says that nothing here is held to that wait."""
    table = f"## {STREAMS_HEADING}"
    for task in plan.tasks:
        if task.stream not in streams:
            raise CouldNotMeasure(
                plan.path,
                task.field_lines["Stream"],
                f"task {task.id}: the Stream bullet names {task.stream}, "
                f"which is no row of {table}",
            )
    for row in plan.streams:
        for name in row.predecessors:
            if name not in streams:
                raise CouldNotMeasure(
                    plan.path,
                    row.line,
                    f"{table}: the Predecessors of {row.stream} name {name}, "
                    "which is no row of the table",
                )
    for step in plan.merge_order:
        if step.stream not in streams:
            raise CouldNotMeasure(
                plan.path,
                step.line,
                f"## {MERGE_HEADING}: step {step.step} names the stream {step.stream}, "
                f"which is no row of {table}",
            )
        for pull_request in step.waits_for:
            if pull_request not in pull_requests:
                raise CouldNotMeasure(
                    plan.path,
                    step.line,
                    f"## {MERGE_HEADING}: step {step.step} waits for {pull_request}, "
                    "which is no pull request of the table",
                )
        for pull_request in step.waits_outside:
            if pull_request in pull_requests:
                raise CouldNotMeasure(
                    plan.path,
                    step.line,
                    f"## {MERGE_HEADING}: step {step.step} waits for {pull_request} "
                    f"{OUTSIDE}, which is a pull request of the table",
                )


def _closure(edges: Mapping[str, Iterable[str]]) -> dict[str, frozenset[str]]:
    """Each node of `edges` -> every node it reaches in one step or more."""
    reach: dict[str, frozenset[str]] = {}
    for start in edges:
        seen: set[str] = set()
        stack = list(edges[start])
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                stack.extend(edges.get(node, ()))
        reach[start] = frozenset(seen)
    return reach


def _cycles(reach: Mapping[str, frozenset[str]]) -> list[tuple[str, ...]]:
    """Each strongly connected component that holds a cycle: the nodes a node on a cycle
    reaches and is reached from, in `reach`'s order."""
    found: list[tuple[str, ...]] = []
    for node, reached in reach.items():
        if node in reached and not any(node in cycle for cycle in found):
            found.append(
                tuple(
                    other
                    for other in reach
                    if other in reached and node in reach[other]
                )
            )
    return found


def _no_cycle(
    path: Path,
    reach: Mapping[str, frozenset[str]],
    lines: Mapping[str, int],
    where: str,
) -> None:
    """Could not measure at the first row of the first cycle, naming its rows."""
    cycles = _cycles(reach)
    if cycles:
        first = cycles[0]
        raise CouldNotMeasure(
            path, lines[first[0]], f"{where} form a cycle: {', '.join(first)}"
        )


# --- the kinds --------------------------------------------------------------------------------


# What a repository with no row can mean, since a write gives one only to a folder it names.
NO_ROW = (
    "this can be a folder that is no service, such as a tool of your own; service-index "
    "--write --add gives a service its row"
)


def _repo_unmapped(context: Context) -> Iterator[Finding]:
    """A child repository with no team-map row; the specs repository is no service. `NO_ROW` is
    its note."""
    for repository in context.scan.repositories:
        if repository.name not in context.services:
            yield Finding(
                context.team_map.path,
                context.team_map.begin_line,
                context.by_touch(repository.name),
                "repo-unmapped",
                repository.name,
                note=NO_ROW,
            )


# What a row with no folder can mean on a team, where a member need not clone every service.
NOT_CLONED = "this can mean the service is not cloned on this machine"


def _row_without_folder(context: Context) -> Iterator[Finding]:
    """A team-map row whose Service names no repository of the scan: no service repository
    directly inside the workspace has that exact name. Its subject is the service, the key an
    accepted-findings file matches on, as before; `NOT_CLONED` is its note."""
    folders = {repository.name for repository in context.scan.repositories}
    for row in context.team_rows:
        if row.service not in folders:
            yield Finding(
                context.team_map.path,
                row.line,
                context.by_touch(row.service),
                "row-without-folder",
                row.service,
                note=NOT_CLONED,
            )


def _duplicates(
    path: Path, keys: Iterable[tuple[str, int]], severity: str
) -> Iterator[Finding]:
    """`duplicate-id` at each later row whose key an earlier row holds, with the first row's
    line in the subject. The accepted-findings file keys it by the id alone, since that line
    moves with every edit above the first row."""
    first: dict[str, int] = {}
    for key, line in keys:
        if key in first:
            subject = f"{key} (first at line {first[key]})"
            yield Finding(path, line, severity, "duplicate-id", subject, keyed_by=key)
        else:
            first[key] = line


def _duplicate_team_rows(context: Context) -> Iterator[Finding]:
    rows = ((row.service, row.line) for row in context.team_rows)
    yield from _duplicates(context.team_map.path, rows, context.duplicate_severity)


def _changed_since_read(context: Context) -> Iterator[Finding]:
    """A service whose source files changed since the last `service-index --write`, at its
    first row: its subject the service and the text its verdict prints after the state, every
    path masked as the lookup prints it, so a file whose name holds a control character is
    named rather than printed as an unprintable value. The accepted-findings file keys it by
    the service alone, which no later edit moves. What the verdict says besides the files
    (`provenance.Judged.note`) is its note, never its subject. A service of which one side alone
    differs is no finding (`_one_sided`). Major: only a run that names no spec judges freshness,
    and such a run touches no service."""
    freshness = context.freshness
    if freshness is None:
        return
    for line, verdict in freshness.judged:
        if verdict.state is provenance.State.CHANGED:
            subject = f"{provenance.masked(verdict.service)}: {verdict.measured}"
            yield Finding(
                context.team_map.path,
                line,
                MAJOR,
                "changed-since-read",
                subject,
                keyed_by=verdict.service,
                note=verdict.note,
            )


def _duplicate_design_rows(context: Context, spec: Spec) -> Iterator[Finding]:
    services = ((row.service, row.line) for row in spec.services)
    contracts = ((row.id, row.line) for row in spec.contracts)
    yield from _duplicates(spec.design_path, services, context.duplicate_severity)
    yield from _duplicates(spec.design_path, contracts, context.duplicate_severity)


def _duplicate_task_rows(
    context: Context, _spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    severity = context.duplicate_severity
    tasks = ((f"Task {task.id}", task.line) for task in plan.tasks)
    streams = ((row.stream, row.line) for row in plan.streams)
    steps = ((f"Step {step.step}", step.line) for step in plan.merge_order)
    for keys in (tasks, streams, steps):
        yield from _duplicates(plan.path, keys, severity)


def _task_repo_not_node(
    _context: Context, spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    """A task whose Repository is no graph node, at the task's heading."""
    for task in plan.tasks:
        if task.repository not in spec.nodes:
            yield Finding(
                plan.path,
                task.line,
                BLOCKER,
                "task-repo-not-node",
                task.repository,
                (plan.path, task.field_lines["Repository"]),
            )


def _brief_service_unknown(context: Context, spec: Spec) -> Iterator[Finding]:
    """A brief whose Repository is no graph node or has no team-map row, at
    the brief's Service heading."""
    for brief in spec.briefs:
        repository = brief.block.field("Repository")
        name = "" if repository is None else repository.value
        if name in spec.nodes and name in context.services:
            continue
        yield Finding(
            brief.path,
            brief.block.heading.line,
            BLOCKER,
            "brief-service-unknown",
            name or "no Repository bullet",
            None if repository is None else (brief.path, repository.line),
        )


def _message_without_contract(context: Context, spec: Spec) -> Iterator[Finding]:
    """A message between two services whose label starts with no contract id, or with one
    the contract table does not define. A message from a service to itself is
    not between two services."""
    for flow in spec.flows:
        for diagram in flow.present:
            names = _service_names(diagram, context.services)
            for message in diagram.messages:
                source, target = names.get(message.source), names.get(message.target)
                if source is None or target is None or source == target:
                    continue
                if message.contract_id not in spec.contract_ids:
                    yield Finding(
                        diagram.path,
                        message.line,
                        BLOCKER,
                        "message-without-contract",
                        f"{source} -> {target}",
                    )


def _unknown_contract(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A flow document's `contract:` id that the contract table does not define."""
    for document in spec.flow_documents:
        for hop in document.hops:
            if hop.contract_id not in spec.contract_ids:
                yield Finding(
                    document.path,
                    hop.line,
                    BLOCKER,
                    "unknown-contract",
                    hop.contract_id,
                )


def _path_outside_workspace(context: Context, spec: Spec) -> Iterator[Finding]:
    """A file under `briefs/` that resolves outside the workspace, at its line 1."""
    for path in spec.outside_briefs:
        subject = shown(path, context.workspace)
        yield Finding(path, 1, BLOCKER, "path-outside-workspace", subject)


# The graph's nodes: the Services table, held to the tasks, the team map and the flowchart.


def _node_without_task(
    _context: Context, spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    """A graph node that no task's Repository names, at its Services row."""
    named = {task.repository for task in plan.tasks}
    for row in spec.services:
        if row.service not in named:
            yield Finding(
                spec.design_path, row.line, BLOCKER, "node-without-task", row.service
            )


def _node_unmapped(context: Context, spec: Spec) -> Iterator[Finding]:
    """A graph node with no team-map row, at its Services row."""
    for row in spec.services:
        if row.service not in context.services:
            yield Finding(
                spec.design_path, row.line, BLOCKER, "node-unmapped", row.service
            )


def _node_not_party(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A node declared `party` that neither produces nor consumes a changed contract,
    at its Services row. Role is the author's declaration and is compared
    with nothing else: a party may own tasks, and every node needs one (node-without-task)."""
    parties = {
        service
        for contract in spec.contracts
        if contract.changed
        for service in (contract.producer, *_consumers(contract))
    }
    for row in spec.services:
        if row.role == "party" and row.service not in parties:
            yield Finding(
                spec.design_path, row.line, BLOCKER, "node-not-party", row.service
            )


def _graph_table_mismatch(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A flowchart node the Services table lacks, at its flowchart line, or a Services row
    with no flowchart node, at the row. A node's name is its text when it has
    one."""
    drawn = {node.name for node in spec.flowchart.nodes}
    for node in spec.flowchart.nodes:
        if node.name not in spec.nodes:
            yield Finding(
                spec.design_path, node.line, BLOCKER, "graph-table-mismatch", node.name
            )
    for row in spec.services:
        if row.service not in drawn:
            yield Finding(
                spec.design_path, row.line, BLOCKER, "graph-table-mismatch", row.service
            )


# The flowchart's edges, a view of the contract table.


def _contract_rows(spec: Spec) -> dict[str, ContractRow]:
    """Each contract id's row; the first where duplicate-id finds two."""
    rows: dict[str, ContractRow] = {}
    for contract in spec.contracts:
        rows.setdefault(contract.id, contract)
    return rows


def _consumers(contract: ContractRow) -> frozenset[str]:
    return frozenset(consumer.service for consumer in contract.consumers)


def _edge_contract(
    edge: mermaid.Edge, contracts: Mapping[str, ContractRow]
) -> ContractRow | None:
    """The contract an edge's label names: one id the contract table defines, optionally
    one version, and nothing else; None for any other label."""
    label = EDGE_LABEL_RE.fullmatch(edge.label)
    return None if label is None else contracts.get(label["id"])


def _contract_not_drawn(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A contract whose id labels no edge, or a producer-consumer pair of it with both ends
    on the graph and no edge labelled with its id from producer to consumer, at the
    contract's row. A changed contract is held to one rule more, which the kind's name does
    not say: its producer and each of its consumers must be a node of the graph, so one the
    Services table leaves out is named in a finding of its own, where the pair rule skips it.
    An unchanged contract is held to the pair rule alone."""
    contracts = _contract_rows(spec)
    drawn: dict[str, set[tuple[str, str]]] = {}
    for edge in spec.flowchart.edges:
        contract = _edge_contract(edge, contracts)
        if contract is not None:
            drawn.setdefault(contract.id, set()).add((edge.source, edge.target))
    for contract in spec.contracts:
        if contract.changed:
            yield from _ends_off_the_graph(spec, contract)
        pairs = drawn.get(contract.id)
        if pairs is None:
            yield Finding(
                spec.design_path,
                contract.line,
                BLOCKER,
                "contract-not-drawn",
                contract.id,
            )
            continue
        for consumer in sorted(_consumers(contract)):
            pair = (contract.producer, consumer)
            if pair not in pairs and set(pair) <= spec.nodes:
                subject = f"{contract.id} ({contract.producer} -> {consumer})"
                yield Finding(
                    spec.design_path,
                    contract.line,
                    BLOCKER,
                    "contract-not-drawn",
                    subject,
                )


def _ends_off_the_graph(spec: Spec, contract: ContractRow) -> Iterator[Finding]:
    """One finding for the producer, then one for each consumer in name order, of `contract`
    that is no node of the graph: `C1 (consumer ledger is no node of the graph)`."""
    ends = [("producer", contract.producer)]
    ends += [("consumer", name) for name in sorted(_consumers(contract))]
    for role, name in ends:
        if name not in spec.nodes:
            subject = f"{contract.id} ({role} {name} is no node of the graph)"
            yield Finding(
                spec.design_path, contract.line, BLOCKER, "contract-not-drawn", subject
            )


def _edge_not_contract(_context: Context, spec: Spec) -> Iterator[Finding]:
    """An edge whose label is no contract id, or that joins no producer-consumer pair of its
    contract: an edge points from producer to consumer."""
    contracts = _contract_rows(spec)
    for edge in spec.flowchart.edges:
        contract = _edge_contract(edge, contracts)
        if (
            contract is None
            or edge.source != contract.producer
            or edge.target not in _consumers(contract)
        ):
            subject = f"{edge.label} ({edge.source} -> {edge.target})"
            yield Finding(
                spec.design_path, edge.line, BLOCKER, "edge-not-contract", subject
            )


def _edge_style(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A solid edge for an unchanged contract, or a dotted one for a changed contract.
    An edge whose label names no contract is edge-not-contract's alone."""
    contracts = _contract_rows(spec)
    for edge in spec.flowchart.edges:
        contract = _edge_contract(edge, contracts)
        if contract is None or edge.solid == contract.changed:
            continue
        style = "solid for an unchanged" if edge.solid else "dotted for a changed"
        subject = f"{contract.id} ({edge.source} -> {edge.target}): {style} contract"
        yield Finding(spec.design_path, edge.line, BLOCKER, "edge-style", subject)


# The flows: every changed contract on a message of the diagrams that can show it.


def _contract_not_in_flows(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A changed contract whose id labels no message in any After diagram. A contract the
    change removes is held to the Before diagrams instead, a rule the kind's name does not
    say: it cannot be drawn in an After diagram, so one message of it in a Before diagram is
    what it needs, and a message of it in an After diagram alone does not satisfy it."""
    before, after = set[str | None](), set[str | None]()
    for flow in spec.flows:
        for diagram, ids in ((flow.before, before), (flow.after, after)):
            if diagram is not None:
                ids.update(message.contract_id for message in diagram.messages)
    for contract in spec.contracts:
        shown_in = before if contract.removed else after
        if contract.changed and contract.id not in shown_in:
            yield Finding(
                spec.design_path,
                contract.line,
                BLOCKER,
                "contract-not-in-flows",
                contract.id,
            )


# The contract table's own rows: migration steps, contract tests, waves and cycles.


def _no_migration_steps(_context: Context, spec: Spec) -> Iterator[Finding]:
    """An incompatible contract without its expand, migrate and contract steps, in that
    order and each naming a service, naming what is wrong."""
    for contract in spec.contracts:
        if contract.backward_compatible:
            continue
        problem = _migration_problem(contract.migration_steps)
        if problem is not None:
            subject = f"{contract.id} ({problem})"
            yield Finding(
                spec.design_path, contract.line, BLOCKER, "no-migration-steps", subject
            )


def _migration_problem(steps: Sequence[MigrationStep]) -> str | None:
    """What an incompatible contract's Migration steps lack, or None when they read
    `expand: <services>; migrate: <services>; contract: <services>`. Only the
    three step names are printed, never a part as written."""
    names = tuple(step.name for step in steps)
    missing = [name for name in MIGRATION_ORDER if name not in names]
    if missing:
        return f"missing {', '.join(missing)}"
    if names != MIGRATION_ORDER:
        return f"not in the order {', '.join(MIGRATION_ORDER)}"
    empty = [step.name for step in steps if not step.services]
    return f"{', '.join(empty)} without a service" if empty else None


def _no_contract_test(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A changed contract with no test, no mock and no reason. The reader
    leaves such a cell empty; on an unchanged contract it is could not measure."""
    for contract in spec.contracts:
        if contract.changed and contract.contract_test is None:
            yield Finding(
                spec.design_path,
                contract.line,
                BLOCKER,
                "no-contract-test",
                contract.id,
            )


def _wave_order(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A node consuming a changed contract whose producer sits in a later wave, at
    the consumer's Services row."""
    rows: dict[str, ServiceRow] = {}
    for row in spec.services:
        rows.setdefault(row.service, row)
    for contract in spec.contracts:
        producer = rows.get(contract.producer)
        if not contract.changed or producer is None:
            continue
        for consumer in sorted(_consumers(contract)):
            row = rows.get(consumer)
            if row is not None and row.wave < producer.wave:
                subject = (
                    f"{row.service} (wave {row.wave}) consumes {contract.id} "
                    f"from {producer.service} (wave {producer.wave})"
                )
                yield Finding(
                    spec.design_path, row.line, BLOCKER, "wave-order", subject
                )


def _contract_cycle(_context: Context, spec: Spec) -> Iterator[Finding]:
    """A cycle of producer-to-consumer edges among changed contracts that holds an
    incompatible change: no safe order exists. One finding per strongly connected
    component, naming its changed contracts in id order, at the first of their rows.
    A contract a service consumes from itself is no cycle between services."""
    changed = [contract for contract in spec.contracts if contract.changed]
    edges: dict[str, set[str]] = {}
    for contract in changed:
        edges.setdefault(contract.producer, set()).update(_consumers(contract))
    for component in _cycles(_closure(edges)):
        inside = [
            contract
            for contract in changed
            if contract.producer in component and _consumers(contract) & set(component)
        ]
        if len(component) > 1 and not all(c.backward_compatible for c in inside):
            subject = ", ".join(sorted({contract.id for contract in inside}))
            line = min(contract.line for contract in inside)
            yield Finding(spec.design_path, line, BLOCKER, "contract-cycle", subject)


# The plan: side-by-side streams, the merge order and the contract-first stream.


def _shared_write_path(
    _context: Context, _spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    """Two side-by-side streams whose write paths overlap, one the other or under it by
    whole path segments, at the later stream's row, naming both streams and
    the paths that overlap."""
    relations = _relations(plan)
    for one, other in relations.side_by_side():
        mine, theirs = _scope(relations, one.stream), _scope(relations, other.stream)
        pairs = [(a, b) for a in mine for b in theirs if _overlap(a, b)]
        if pairs:
            paths = sorted({mine[a] for a, _ in pairs} | {theirs[b] for _, b in pairs})
            subject = f"{one.stream}, {other.stream} ({', '.join(paths)})"
            yield Finding(plan.path, other.line, BLOCKER, "shared-write-path", subject)


def _scope(relations: Relations, stream: str) -> dict[tuple[str, ...], str]:
    """A stream's write paths, each as its segments with separators normalised ->
    the path as the first task that names it writes it."""
    paths: dict[tuple[str, ...], str] = {}
    for task in relations.work[stream]:
        for scope in task.write_scope:
            parts = scope.path.replace("\\", "/").split("/")
            paths.setdefault(tuple(p for p in parts if p not in ("", ".")), scope.path)
    return paths


def _overlap(one: tuple[str, ...], other: tuple[str, ...]) -> bool:
    """Equal paths, or one a prefix of the other by whole segments."""
    shorter = min(len(one), len(other))
    return one[:shorter] == other[:shorter]


def _shared_contract_change(
    _context: Context, _spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    """Two side-by-side streams that both change one contract, at the later
    stream's row, naming both streams and the contracts."""
    relations = _relations(plan)
    for one, other in relations.side_by_side():
        shared = sorted(
            _changes(relations, one.stream) & _changes(relations, other.stream)
        )
        if shared:
            subject = f"{one.stream}, {other.stream} ({', '.join(shared)})"
            yield Finding(
                plan.path, other.line, BLOCKER, "shared-contract-change", subject
            )


def _changes(relations: Relations, stream: str) -> set[str]:
    """The contracts whose definition a stream's tasks change."""
    return {
        contract
        for task in relations.work[stream]
        for contract in task.contracts.changes
    }


def _merge_before_producer(
    _context: Context, _spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    """A `move X@v` step that does not wait, directly or through others, for an `add X@v`
    step, or a `remove` step that does not wait for every move of its contract, at
    the step's row and named with both streams; a move with no add step says so. Two steps
    of one pull request are in order with each other (`_merges_after`)."""
    waits = _relations(plan).waits
    yield from _moves_before_adds(plan, waits)
    yield from _removes_before_moves(plan, waits)


def _merges_after(
    waits: Mapping[str, frozenset[str]], step: MergeStep, earlier: MergeStep
) -> bool:
    """Whether `step` merges with or after `earlier`: its pull request waits for the other's,
    directly or through others, or the two are rows of one pull request. A pull request on
    several rows merges once and carries the action of each row, and it never waits for
    itself, so the add and a move of one contract, or a move and the remove, may share one."""
    return (
        earlier.pull_request == step.pull_request
        or earlier.pull_request in waits[step.pull_request]
    )


def _moves_before_adds(
    plan: TaskPlan, waits: Mapping[str, frozenset[str]]
) -> Iterator[Finding]:
    for step, action in _actions(plan, "move"):
        adds = [
            (add, added)
            for add, added in _actions(plan, "add")
            if added.contract == action.contract
        ]
        moving = _acting(step, action)
        if not adds:
            yield _merge_finding(plan, step, f"{moving}: no add step")
        elif not any(_merges_after(waits, step, add) for add, _ in adds):
            yield _merge_finding(
                plan, step, f"{moving} does not wait for {_acting(*adds[0])}"
            )


def _removes_before_moves(
    plan: TaskPlan, waits: Mapping[str, frozenset[str]]
) -> Iterator[Finding]:
    for step, action in _actions(plan, "remove"):
        for move, moved in _actions(plan, "move"):
            if moved.contract.id == action.contract.id and not _merges_after(
                waits, step, move
            ):
                subject = (
                    f"{_acting(step, action)} does not wait for {_acting(move, moved)}"
                )
                yield _merge_finding(plan, step, subject)


def _actions(plan: TaskPlan, verb: str) -> list[tuple[MergeStep, ContractAction]]:
    """The merge steps whose Contract action is `verb`, each with its action."""
    return [
        (step, step.action)
        for step in plan.merge_order
        if step.action is not None and step.action.verb == verb
    ]


def _acting(step: MergeStep, action: ContractAction) -> str:
    """A step named by its stream and its action: `S3 (move C1@v2)`."""
    contract = action.contract
    return f"{step.stream} ({action.verb} {contract.id}@{contract.version})"


def _merge_finding(plan: TaskPlan, step: MergeStep, subject: str) -> Finding:
    return Finding(plan.path, step.line, BLOCKER, "merge-before-producer", subject)


def _contract_first_order(
    _context: Context, spec: Spec, plan: TaskPlan
) -> Iterator[Finding]:
    """A stream that produces or consumes a contract whose test is `(published by S)`
    without S among its predecessors, directly or through others; S itself is exempt. At the
    stream's row. An S that is no row of the Streams table ends the run as could not measure
    instead (see `_publishers`)."""
    relations = _relations(plan)
    publishers = _publishers(spec, {row.stream for row in relations.streams})
    for row in relations.streams:
        used = {
            ref.id
            for task in relations.work[row.stream]
            for ref in (*task.contracts.produces, *task.contracts.consumes)
        }
        for contract_id in sorted(used):
            publisher = publishers.get(contract_id)
            if publisher is None or publisher == row.stream:
                continue  # no stream publishes its test, or this one does
            if publisher not in relations.after[row.stream]:
                subject = (
                    f"{row.stream} uses {contract_id} without its test's publisher "
                    f"{publisher} as a predecessor"
                )
                yield Finding(
                    plan.path, row.line, BLOCKER, "contract-first-order", subject
                )


def _publishers(spec: Spec, streams: Collection[str]) -> dict[str, str]:
    """Contract id -> the stream that publishes its test, for each contract whose Contract
    test cell says `(published by <stream>)`.

    A stream that is no row of the Streams table is could not measure, at the contract's row,
    naming the contract and the stream, as for every other reference to a row that is not
    there, on a changed contract and an unchanged one alike. It is a refusal and no kind of
    finding: left unchecked, the cell would give a `contract-first-order` finding against
    every stream that uses the contract, the real publisher included, each naming a stream
    that does not exist."""
    for contract in spec.contracts:
        test = contract.contract_test
        if not isinstance(test, ContractTestAt) or test.published_by is None:
            continue
        if test.published_by not in streams:
            raise CouldNotMeasure(
                spec.design_path,
                contract.line,
                f"the Contract test of {contract.id} says (published by "
                f"{test.published_by}), which is no row of ## {STREAMS_HEADING}",
            )
    publishers: dict[str, str] = {}
    for contract in _contract_rows(spec).values():
        test = contract.contract_test
        if isinstance(test, ContractTestAt) and test.published_by is not None:
            publishers[contract.id] = test.published_by
    return publishers


WORKSPACE_CHECKS: tuple[WorkspaceCheck, ...] = (
    _repo_unmapped,
    _row_without_folder,
    _duplicate_team_rows,
    _changed_since_read,
)
SPEC_CHECKS: tuple[SpecCheck, ...] = (
    _node_unmapped,
    _brief_service_unknown,
    _node_not_party,
    _contract_not_drawn,
    _edge_not_contract,
    _contract_not_in_flows,
    _message_without_contract,
    _no_migration_steps,
    _no_contract_test,
    _contract_cycle,
    _unknown_contract,
    _graph_table_mismatch,
    _duplicate_design_rows,
    _edge_style,
    _wave_order,
    _path_outside_workspace,
)
TASK_CHECKS: tuple[TaskCheck, ...] = (
    _task_repo_not_node,
    _node_without_task,
    _shared_write_path,
    _shared_contract_change,
    _merge_before_producer,
    _duplicate_task_rows,
    _contract_first_order,
)


# --- printing ---------------------------------------------------------------------------------


def _printable(line: str) -> str:
    """ASCII with no control character, whatever a file or an argument held."""
    return UNPRINTABLE_RE.sub("?", checks.ascii_safe(line))


def _finding_line(finding: Finding, root: Path) -> str:
    subject = finding.subject
    if UNPRINTABLE_RE.search(subject):
        path, line = finding.value_at or (finding.path, finding.line)
        subject = f"{shown(path, root)}:{line}: unprintable value"
    where = f"{shown(finding.path, root)}:{finding.line}"
    return f"{where}: {finding.severity} {finding.kind}: {subject}"


# How a finding's note stands under its line: indented, so no reader takes it for a finding.
NOTE_INDENT = "  "


def _finding_lines(finding: Finding, root: Path, prefix: str = "") -> list[str]:
    """The finding's line, after `prefix`, and its note on the next line when it has one."""
    line = prefix + _finding_line(finding, root)
    return [line] if finding.note is None else [line, NOTE_INDENT + finding.note]


def _scan_line(report: Report) -> str:
    surface = report.surface
    blockers = sum(finding.severity == BLOCKER for finding in report.findings)
    majors = sum(finding.severity == MAJOR for finding in report.findings)
    read = (
        f"{surface.services} services, {surface.contracts} contracts, "
        f"{surface.messages} flow messages, {surface.tasks} tasks, "
        f"{surface.briefs} briefs, {surface.repositories} workspace repositories"
    )
    # The freshness counts stand right after the repositories they were judged in.
    freshness = report.freshness
    if freshness is not None:
        read += "; freshness: " + ", ".join(
            f"{freshness.count(state)} {state.value}"
            for state in (*COUNTED_STATES, *ONE_SIDED)
            if state in COUNTED_STATES or freshness.count(state)
        )
        not_known = [
            provenance.masked(verdict.service)
            for _, verdict in freshness.judged
            if verdict.shared is not None and verdict.shared.not_known
        ]
        if not_known:
            read += f"; shared branch not known: {', '.join(not_known)}"
    if surface.flow_documents is not None:
        read += f", {surface.flow_documents} flow documents, {surface.hops} hops"
    if surface.tasks_absent:
        read += f"; {TASKS_ABSENT}"
    if surface.links_skipped:
        read += "; child links not entered: " + ", ".join(surface.links_skipped)
    # The accepted-findings file's segment closes the line, once the file has been read.
    if report.baseline is not None:
        read += report.baseline.segment
    return f"--- spec-check: {blockers} blocker(s), {majors} major(s); read {read} ---"


def _unmeasured_freshness(freshness: Freshness, root: Path) -> list[str]:
    """The line naming every service whose freshness could not be measured, or none: the file
    that holds the table, then `the freshness of` and the groups, joined by `; `, of the
    services that share a reason text, each group's services joined by `, ` before a colon and
    its reason text. The services, and the groups by their first service, stand in the order of
    their rows; the services and the reason texts are `provenance`'s masked text."""
    groups: dict[str, list[str]] = {}
    for _, verdict in freshness.judged:
        if verdict.state is provenance.State.UNKNOWN:
            named = provenance.masked(verdict.service)
            groups.setdefault(verdict.detail, []).append(named)
    if not groups:
        return []
    said = "; ".join(
        f"{', '.join(services)}: {reason}" for reason, services in groups.items()
    )
    where = shown(freshness.map_file, root)
    return [f"{where}: could not measure: the freshness of {said}"]


def _one_sided(freshness: Freshness, root: Path) -> list[str]:
    """A note for each service of which the clone alone or the shared branch alone differs from the
    map: no finding, so it sets no exit code and enters no accepted-findings file. Below them the
    line that takes back the advice to pull, where a pull would do harm."""
    where = shown(freshness.map_file, root)
    notes = [
        f"{where}:{line}: note: {provenance.masked(verdict.service)}: {verdict.text}"
        for line, verdict in freshness.judged
        if verdict.state in ONE_SIDED
    ]
    if freshness.no_pull:
        notes.append(f"{where}: note: {freshness.no_pull}")
    return notes


def _declared_waits(plan: TaskPlan, root: Path) -> list[str]:
    """A note for each wait on a pull request of another spec: this run read no table that holds
    it, so it says so instead of passing over it."""
    return [
        f"{shown(plan.path, root)}:{step.line}: note: step {step.step} waits for "
        f"{pull_request} {OUTSIDE}, a pull request of another spec: declared, not checked"
        for step in plan.merge_order
        for pull_request in step.waits_outside
    ]


def render(report: Report) -> list[str]:
    """The lines spec-check prints: the could-not-measure or no-verdict line; then, when a
    service's freshness could not be measured, the line that names it and why; then one line
    per finding, its note indented on the next line when it has one, then each finding the
    accepted-findings file accepts after the word `pre-existing:`, with its note too and the
    reason the file gives for it, then a note
    per service of which one side alone differs (`_one_sided`) and per wait on another spec's
    pull request (`_declared_waits`), then the file's stale or dropped entries; then the scan
    surface, on every run, with the freshness counts in a run that judged a service, and below it that run's blind-spot sentence; then, only when the run could measure
    and reached a verdict, the line below it: that the workspace scan ran alone when no spec was
    given, else the flows' non-service participants. A run that judged no service prints no freshness line, count or
    sentence, and neither does a run that names a spec."""
    lines: list[str] = []
    if report.unmeasured is not None:
        lines.append(report.unmeasured)
    elif report.no_verdict:
        lines.append(NO_VERDICT)
    freshness = report.freshness
    if freshness is not None:
        lines += _unmeasured_freshness(freshness, report.workspace)
    for finding in report.findings:
        lines += _finding_lines(finding, report.workspace)
    for finding, reason in zip(report.pre_existing, report.reasons, strict=True):
        lines += _finding_lines(
            finding, report.workspace, accepted_findings.PRE_EXISTING
        )
        lines += accepted_findings.because(reason)
    if freshness is not None and report.unmeasured is None:
        lines += _one_sided(freshness, report.workspace)
    if report.waits_outside is not None and report.unmeasured is None:
        lines += _declared_waits(report.waits_outside, report.workspace)
    if report.baseline is not None and report.unmeasured is None:
        lines += report.baseline.lines
    lines.append(_scan_line(report))
    if freshness is not None:
        lines.append(provenance.BLIND_SPOT)
    if report.place:
        lines.append(report.place)
    if not report.spec_given:
        # A run that could not measure never says that the workspace scan ran: it stopped
        # before its scan finished, its scan read nothing, or its accepted-findings file
        # could not be read.
        if report.unmeasured is None:
            lines.append(WORKSPACE_ONLY)
    elif report.participants is not None:
        names = ", ".join(report.participants) or "none"
        lines.append(f"non-service participants: {names}")
    return [_printable(line) for line in lines]
