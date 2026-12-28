"""`team-map --view`: the team's services on one screen, for a lead: counts, then one row per service.

It joins facts other readers measure and judges nothing itself: `Freshness` is
`service_index.verdicts` in a word or two, `Values` counts the provenance block's records against
the row's cells (`service_index.origins`), `Cloned, fetched` is the scan of this machine with the day
those verdicts name, and `Last change` is the last commit that changed the row, read here
(`row_changes`). No row is ranked and no day is judged. `map_is_behind` compares the reader's copy of
the map with the one on the team project's shared branch, for the lookup too.

Both run git in the team project only and never in a service. `row_changes` asks `git blame` for the
map as `HEAD` holds it, so git never reads the working copy, for which it would start a `clean`
filter or a file-system monitor the settings name; `--no-textconv` keeps it from starting a text
converter. Whitespace is ignored, so a table aligned again keeps its days, and a line that came from
another place of the map, or from another file the same commit changed (`AGENTS.md`, which held the
map before `.ai/team-map.md`), keeps the commit it had there.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from lemmi_ai_kit import (
    provenance,
    service_index,
    shared_branch,
    spec_tables,
    team_project,
    workspace,
)
from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    _tree_entries,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.service_index import (
    _disagreeing,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.shared_branch import without_absolute_paths
from lemmi_ai_kit.spec_tables import CouldNotMeasure, TeamMapRow
from lemmi_ai_kit.workspace import (
    WorkspaceScan,
    _fuller,  # pyright: ignore[reportPrivateUsage]
    _holds_a_table,  # pyright: ignore[reportPrivateUsage]
)

WIDTH = 120
GAP = "  "
OWNER_AT_LEAST = 16  # what a long Owner keeps when the names want the room
EMPTY = "-"

NOT_KNOWN = "not known"
NOT_COMMITTED = "not committed yet"
HISTORY_CUT = "history cut"
NO_HISTORY = "no history"
MAP_IS_A_LINK = "the map file is a link"
NO_DATE = "no day can be read from commit {commits}"

CHANGED = "changed"
ONLY_YOURS = "only yours"
NOT_MEASURED = "not measured"
NOT_CLONED = "no"
NOT_NOTED = "not noted"
WHY_NOT_NOTED = (
    f"{NOT_NOTED}: git wrote down no fetch of the shared branch here, as in a new clone; git fetch "
    "origin sets the day"
)
MAP_BEHIND = (
    "your copy of the map is behind {branch} (last fetched: {day}): pull, or merge it into your "
    "branch"
)
MAP_NOT_COMPARED = (
    "whether your copy of the map is behind the team's is not known: {reason}"
)
NO_COMMON_COMMIT = "no commit in common with {branch} here"
MAP_LINK_THERE = f"{MAP_IS_A_LINK} on {{branch}}"
MAP_IN_SUBMODULE = "the map file lies in a submodule on {branch}"
MAP_GONE = (
    "{branch} holds no team map any more (last fetched: {day}): a pull can take it out of your copy "
    "too, so ask your team before you pull"
)
# A commit's copy that cannot be read, and what repairs it, which depends on the other copies. The
# reader's own recovery is for the file on the disk: it would put a broken copy over a whole one.
MAP_NOT_READ = "the map cannot be read as {where} ({fault}); {repair}"
LAST_COMMIT = "your last commit"
COMMON_COMMIT = "the last commit you both hold"
DISK_IS_WHOLE = "the file on your disk is whole"
WAIT = (
    ", and a pull would put that copy over it: wait until a later fetch shows it repaired, or merge "
    "it, repair the file by hand and share that"
)
SHARE_IT = ": commit it and share it, which repairs that copy too"
SHARE_COMMIT = (
    ", and so is your last commit: share that commit, which repairs that copy too"
)
COMMIT_IT = ": commit it, then look again"
DISK_IS_NOT = "nor is the record in the file on your disk whole ({fault}): "
# The way that loses nothing comes first: the record is put back from a copy that a reader can read.
MEND_IT = f"repair it by hand, then look again ({{shown}}); {provenance.LAST_WAY}"
IN_A_COMMIT = (
    "`git show {commit}:{name}`, run in the team project, prints the copy in {where}, which is "
    "whole: take only its provenance block, because its table can be older than yours"
)
IN_THE_HISTORY = (
    "`git log -p -- {name}`, run in the top folder of this checkout of the team project, shows what "
    "it held before"
)
PULL_IT = "{branch} (last fetched: {day}) holds a whole one: pull, or merge it into your branch"
MERGE_IT = "pull, or merge {branch} into your branch, then look again"
AT_THE_MAIN = (
    "the map here is an extra checkout's, so the services were looked for {where} the team project's "
    "main checkout"
)
FRESHNESS = {
    provenance.State.UNCHANGED: "unchanged",
    provenance.State.CHANGED: CHANGED,
    provenance.State.UNKNOWN: NOT_MEASURED,
}


# --- where the services are -------------------------------------------------------------------


@dataclass(frozen=True)
class Services:
    """The folder in which a reader of the map finds its services, what the scan saw there, and the
    line that says so when it is not the folder the run was given. `main` is then the main checkout
    of the team project, and None otherwise."""

    folder: Path
    scan: WorkspaceScan
    main: Path | None = None
    note: str = ""


def services_of(
    folder: Path, block: workspace.MarkedBlock, rows: Sequence[TeamMapRow]
) -> Services:
    """Where the services of the map `block` are for a run on the workspace `folder`: in it, or, for
    a map in an extra checkout of the team project, in or beside the main one, as `team-project
    status` finds them; another extra checkout that lies there is a copy and no service. A folder
    that holds a service of the map answers for itself: it can be a second full workspace. So can the
    folder that an extra checkout lies in: `service_index.services_are_here` then names it as the one
    to give, unless the main checkout has its services there too. Could not measure as
    `service_index.service_scan`, `service_index.services_are_here` and
    `team_project.services_at_main` are."""
    tracked = block.tracked_location

    names = frozenset(row.service for row in rows)

    def holds_a_service(place: Path) -> bool:
        # A folder of another name can be no service of the map, so it is not opened: one that
        # nobody may read, beside or in an extra checkout, must not stop the answer.
        return bool(workspace.scan_workspace(place, tracked, names).repositories)

    if not holds_a_service(folder):
        place = team_project.services_at_main(block, rows)
        near = tracked.parent
        if place is not None and (
            workspace.same_path(*place)
            or workspace.same_path(place[0], near)
            or not holds_a_service(near)
        ):
            services, main = place
            where = "in" if workspace.same_path(services, main) else "beside"
            scan = service_index.service_scan(services, main)
            others = tuple(
                found
                for found in scan.repositories
                if workspace.main_worktree(found.path) != main
            )
            scan = replace(scan, repositories=others)
            return Services(services, scan, main, AT_THE_MAIN.format(where=where))
    scan = service_index.service_scan(folder, tracked)
    service_index.services_are_here(folder, block, rows, scan)
    return Services(folder, scan)


# --- the last change of each row -------------------------------------------------------------


@dataclass(frozen=True)
class RowChanges:
    """The last change of each row of the map as `HEAD` holds it, by the row's text without its
    whitespace, and `other`, what is true of a row that is not among them; `reason` says why a day
    is not known."""

    known: Mapping[str, str]
    other: str = NOT_COMMITTED
    reason: str = ""

    def of(self, row: TeamMapRow) -> str:
        return self.known.get(_bare(row.text), self.other)


def _bare(text: str) -> str:
    return "".join(text.split())


def row_changes(block: workspace.MarkedBlock) -> RowChanges:
    """The day and the commit of the last change of each row of the map `block` was read from."""
    top = block.tracked_location
    if not workspace.present(top / ".git"):
        return RowChanges({}, NO_HISTORY)
    held = block.path.relative_to(top)
    if any(workspace.is_link(top / part) for part in (held, *held.parents[:-1])):
        # git keeps a link as the name it points to, so no commit holds the rows under this path.
        return RowChanges({}, NOT_KNOWN, MAP_IS_A_LINK)
    name = held.as_posix()
    try:
        # A first line for the clone, and a second for its commit, which a new repository lacks.
        asked = _git(
            top, "rev-parse", "--is-shallow-repository", "--revs-only", "HEAD"
        ).split()
        if len(asked) == 1:
            # A branch with no commit has a name; for one whose file is damaged git refuses this.
            _git(top, "symbolic-ref", "HEAD")
            return RowChanges({})
        # This does not open the map's content, so one that is not on this machine is no missing
        # commit: `git blame` refuses it below.
        if not _git(top, "ls-tree", "-z", "HEAD", "--", name):
            return RowChanges({})
        blamed = _git(
            top,
            "blame",
            *("--line-porcelain", "--no-textconv", "-w", "-M1", "-C1"),
            # Three settings that would change the answer: commits to skip, the oldest one unmarked,
            # and an encoding in which a line may be no text.
            *("--ignore-revs-file=", "--no-root", "--encoding=none"),
            *("HEAD", "--", name),
        )
        lines = list(_facts(blamed))
        # git marks the oldest commit a shallow clone holds, and the first commit of any history.
        cut = {
            facts["commit"]
            for _, facts in lines
            if asked[0] == b"true" and "boundary" in facts
        }
        _whole(top, {facts["commit"] for _, facts in lines} - cut)
    except _GitFailed as failed:
        line = without_absolute_paths(failed.line, top, Path(top.name))
        return RowChanges({}, NOT_KNOWN, line)
    except CouldNotMeasure as problem:
        return RowChanges({}, NOT_KNOWN, problem.what)
    known: dict[str, str] = {}
    without: list[str] = []
    for line, facts in lines:
        commit = facts["commit"][:8]
        if facts["commit"] in cut:
            known[_bare(line)] = HISTORY_CUT
            continue
        try:
            known[_bare(line)] = f"{_day(facts)} {commit}"
        except (ValueError, OverflowError):
            known[_bare(line)] = NOT_KNOWN
            without.append(commit)
    commits = ", ".join(dict.fromkeys(without))
    return RowChanges(known, reason=NO_DATE.format(commits=commits) if commits else "")


def _facts(blamed: bytes) -> Iterator[tuple[str, dict[str, str]]]:
    """Each line of the map as `git blame --line-porcelain` gives it, with the facts before it."""
    facts: dict[str, str] = {}
    for line in blamed.decode("utf-8", "replace").split("\n"):
        key, _, value = line.partition(" ")
        if line.startswith("\t"):
            yield line, facts
        elif len(key) >= 40:  # a commit's name, which opens the facts of each line
            facts = {"commit": key}
        else:
            facts[key] = value


def _whole(top: Path, commits: Iterable[str]) -> None:
    """Could not measure when the commit before one of `commits` is not on this machine: `git blame`
    then takes the later one for the first, and says so nowhere but in an error it goes on after."""
    before = [
        line.removeprefix(b"parent ").decode("ascii", "replace")
        for held in _blobs(top, sorted(commits)).values()
        for line in held.partition(b"\n\n")[0].split(b"\n")
        if line.startswith(b"parent ")
    ]
    _blobs(top, sorted(set(before)))


def _day(facts: Mapping[str, str]) -> str:
    """The commit's day where it was made, as `git log --format=%cs` prints it: the zone is one
    number, whose last two digits are minutes. Raises for a day outside the years 1 to 9999."""
    zone = int(facts["committer-tz"])
    hours, minutes = divmod(abs(zone), 100)
    offset = timedelta(hours=hours, minutes=minutes) * (-1 if zone < 0 else 1)
    # Counted here and not by the system, whose own range and errors differ.
    made = datetime(1970, 1, 1) + timedelta(seconds=int(facts["committer-time"]))
    return (made + offset).date().isoformat()


# --- the reader's copy of the map ------------------------------------------------------------


def team_branch(
    block: workspace.MarkedBlock,
) -> shared_branch.Branch | shared_branch.NotKnown | None:
    """The shared branch of the team project that holds the map `block`; None where there is none."""
    top = block.tracked_location
    if not workspace.present(top / ".git"):
        return None
    return shared_branch.read(top, Path(top.name))


def _read_from(
    where: str, shared: shared_branch.Branch | shared_branch.NotKnown | None
) -> list[str]:
    """The file the view read, with the day on which the team project was last fetched: what the team
    changed later is in no copy here. Below it where the line would pass `WIDTH`."""
    line = f"read from {where}, as your copy of the team project holds it"
    if not isinstance(shared, shared_branch.Branch):
        return [line]
    day = f"last fetched: {shared.fetched or NOT_NOTED}"
    whole = f"{line} ({day})"
    return [whole] if len(whole) <= WIDTH else [line, day]


def map_is_behind(
    folder: Path,
    block: workspace.MarkedBlock,
    shared: shared_branch.Branch | shared_branch.NotKnown | None,
) -> str:
    """The line for a map `block`, read in the workspace `folder`, that lacks a change which `shared`,
    the shared branch of its team project, holds, or for one that cannot be compared with it; empty
    for any other. The last commit is compared and not the files on the disk, and a change that only
    the reader has made is none of the branch's: what the branch changed is counted from the commit
    both hold (`_lacks`)."""
    return _compared(folder, block, shared)[0]


def no_pull(folder: Path, block: workspace.MarkedBlock) -> str:
    """The line of `map_is_behind` where a pull would bring a map that the kit cannot read, or take
    the map out, or where the shared copy was not looked at, so that nobody can tell; empty for any
    other. It stands beside a line that asks for a pull."""
    line, wanted = _compared(folder, block, team_branch(block))
    return line if wanted else ""


def _compared(
    folder: Path,
    block: workspace.MarkedBlock,
    shared: shared_branch.Branch | shared_branch.NotKnown | None,
) -> tuple[str, bool]:
    """The line of `map_is_behind`, and whether an advice to pull has to have it beside it: a pull
    would harm the reader's copy, or the shared one was not looked at."""
    if shared is None:
        return "", False
    if isinstance(shared, shared_branch.NotKnown):
        return MAP_NOT_COMPARED.format(reason=shared.reason), True
    top = block.tracked_location
    held = block.path.relative_to(top)
    on_the_way = (part.as_posix() for part in (held, *held.parents[:-1]))
    modes = {
        shared.files[name].mode
        for name in (workspace.MAP_FILE, *on_the_way)
        if name in shared.files
    }
    for mode, text in (
        (shared_branch.LINK, MAP_LINK_THERE),
        (shared_branch.SUBMODULE, MAP_IN_SUBMODULE),
    ):
        if mode in modes:
            reason = text.format(branch=shared.name)
            return MAP_NOT_COMPARED.format(reason=reason), True
    try:
        return _with_the_shared(folder, block, shared)
    except _GitFailed as failed:
        # `git merge-base` alone exits 1, and says nothing, when no commit is in both histories.
        reason = (
            NO_COMMON_COMMIT.format(branch=shared.name)
            if failed.code == 1
            else without_absolute_paths(failed.line, top, Path(top.name))
        )
        return MAP_NOT_COMPARED.format(reason=reason), failed.code != 1
    except shared_branch.NotWhole as problem:
        return MAP_NOT_COMPARED.format(reason=problem), True


def _with_the_shared(
    folder: Path, block: workspace.MarkedBlock, shared: shared_branch.Branch
) -> tuple[str, bool]:
    """`_compared` with a branch that git holds here. Its copy is read as a reader would read it
    after a pull (`_Copy.fault`). The two other commits are only compared, so there a slip in a row
    is no fault that would hide a change of the team. A merge keeps what one side alone changed, so
    whether a pull brings damage, or takes it away, is read from the last commit both hold."""
    top = block.tracked_location
    named = {"branch": shared.name, "day": shared.fetched or NOT_NOTED}

    def copy_of(commit: str, name: str) -> _Copy:
        files = {entry.path: entry for entry in _tree_entries(top, commit)}
        return _Copy.of(replace(shared, name=name, files=files))

    branch = f"refs/remotes/{shared.name}"

    def in_both(other: str) -> str:
        """The last commit that `HEAD` and `other` both hold: for `HEAD` itself, its own commit."""
        return _git(top, "merge-base", "HEAD", other).decode("ascii", "replace").strip()

    def common() -> _Copy:
        return copy_of(in_both(branch), COMMON_COMMIT)

    def mend_it() -> str:
        """How to repair the record on the disk: as the last commit holds it, or the last one both
        hold, where a reader can read that copy, and else as the history of the file shows it. The
        commit has its own name in the command, because `HEAD` is another one in another checkout."""
        name = workspace.MAP_FILE
        shown = IN_THE_HISTORY.format(name=name)
        try:
            for where, other in ((LAST_COMMIT, "HEAD"), (COMMON_COMMIT, branch)):
                commit = in_both(other)
                if copy_of(commit, where).holds_a_whole_record():
                    shown = IN_A_COMMIT.format(
                        commit=commit[:12], name=name, where=where
                    )
                    break
        except (_GitFailed, shared_branch.NotWhole):
            pass  # no commit in common, or one that is not on this machine
        return MEND_IT.format(shown=shown)

    def not_read(where: str, fault: str, repair: str) -> str:
        reason = MAP_NOT_READ.format(where=where, fault=fault, repair=repair)
        return MAP_NOT_COMPARED.format(reason=reason)

    there, last = _Copy.of(shared), copy_of("HEAD", LAST_COMMIT)
    disk = _disk_fault(folder, block)
    if fault := there.fault():
        if disk:
            repair = DISK_IS_NOT.format(fault=disk) + mend_it()
        else:
            try:
                mended = _damage(common().fault()) == _damage(fault)
            except (_GitFailed, shared_branch.NotWhole):
                mended = False
            if last.fault():
                repair = DISK_IS_WHOLE + (SHARE_IT if mended else COMMIT_IT)
            else:
                repair = DISK_IS_WHOLE + (SHARE_COMMIT if mended else WAIT)
        where = "{branch} (last fetched: {day}) holds it".format(**named)
        return not_read(where, fault, repair), True
    theirs, _ = there.lines()
    mine, fault = last.lines()
    if fault and theirs:
        if not disk:
            repair = DISK_IS_WHOLE + COMMIT_IT
        else:
            _, older = common().lines()
            settled = PULL_IT.format(**named) if older else mend_it()
            repair = DISK_IS_NOT.format(fault=disk) + settled
        return not_read(f"{LAST_COMMIT} holds it", fault, repair), False
    if theirs == mine and not fault:
        return "", False
    before, fault = common().lines()
    if not theirs:
        gone = bool(before or fault)
        return MAP_GONE.format(**named) if gone else "", gone
    if fault:
        repair = MERGE_IT.format(**named)
        return not_read(f"{COMMON_COMMIT} has it", fault, repair), False
    behind = _lacks(mine, theirs, before)
    return MAP_BEHIND.format(**named) if behind else "", False


def _damage(fault: str) -> str:
    """The `fault` of a copy without its numbers: the same damage stands at another line once a row
    is added above it. Two of one kind at two services read as the same one."""
    return re.sub(r"[0-9]+", "", fault)


def _cause(problem: CouldNotMeasure, root: Path) -> str:
    """What a reader could not read, and where, without the recovery that may follow."""
    where = spec_tables.shown(problem.path, root)
    at = "" if problem.line is None else f":{problem.line}"
    return f"{where}{at}: {problem.what.partition('; ')[0]}"


def _disk_fault(folder: Path, block: workspace.MarkedBlock) -> str:
    """Why the record in the file on the disk cannot be read; empty for a file that is whole, since
    a caller has read the table."""
    try:
        if block.in_map_file:
            _disagreeing(block.path, provenance.read(folder, block.path) or {})
    except CouldNotMeasure as problem:
        return _cause(problem, folder)
    return ""


# A line of the map or of its record, after what it speaks of: a service, or one file or column of it.
_Line = tuple[str, str]


def _lacks(mine: list[_Line], theirs: list[_Line], both: list[_Line]) -> bool:
    """Whether `mine` lacks a line that `theirs` added since `both`, or still holds one that it took
    out, or one, changed or not, of a service or a file that it took out. A branch merged as one new
    commit leaves the older common commit, so equal lines count and not equal maps; their order does
    not."""
    has, there, before = Counter(mine), Counter(theirs), Counter(both)
    gone = {about for about, _ in both} - {about for about, _ in theirs}
    return (
        any(has[line] < there[line] for line in there - before)
        or any(has[line] > there[line] for line in before - there)
        or any(about in gone for about, _ in mine)
    )


@dataclass(frozen=True)
class _Copy:
    """The map file and `AGENTS.md` of the team project `top` as one commit holds them."""

    top: Path
    texts: Mapping[str, bytes]

    @classmethod
    def of(cls, held: shared_branch.Branch) -> _Copy:
        names = (workspace.MAP_FILE, workspace.RULES_FILE)
        return cls(held.top, held.content(one for one in names if one in held.files))

    def _blocks(self, name: str, kind: str) -> list[workspace.MarkedBlock]:
        if name not in self.texts:
            return []
        document = spec_tables.document_of(self.top / name, self.texts[name])
        return workspace.blocks_in(document, kind)

    def lines(self) -> tuple[list[_Line], str]:
        """The lines of the team map and of its record, without their whitespace, from the map file
        or, where that holds none, from `AGENTS.md`, whose other text is no part of them; and why
        they cannot be told, when that is so. A line of the record counts for the service it stands
        under: two services can hold the same file."""
        try:
            for name in (workspace.MAP_FILE, workspace.RULES_FILE):
                rows = [
                    _bare(line.text)
                    for block in self._blocks(name, workspace.TEAM_MAP)
                    for line in block.body
                ]
                if not any(row.startswith("|") for row in rows):
                    continue
                lines = [
                    (row.split("|")[1] if row.startswith("|") else row, row)
                    for row in rows
                ]
                for block in self._blocks(name, workspace.PROVENANCE):
                    for service, text in provenance.by_service(block):
                        # `file <path> <digest>`: the first two words say which file it is.
                        about = " ".join([service, *text.split(" ")[:2]])
                        lines.append((about, _bare(text)))
                return lines, ""
        except CouldNotMeasure as problem:
            return [], _cause(problem, self.top)
        return [], ""

    def fault(self) -> str:
        """Why a reader could not read this copy if it lay on the disk; empty for one it reads, and
        for one that holds no map."""
        try:
            in_map, in_rules = (
                self._blocks(name, workspace.TEAM_MAP)
                for name in (workspace.MAP_FILE, workspace.RULES_FILE)
            )
            for blocks in (in_map, in_rules):
                if len(blocks) > 1:
                    what = f"a second {workspace.TEAM_MAP} block"
                    raise CouldNotMeasure(blocks[1].path, blocks[1].begin_line, what)
            tables = [*in_map, *(one for one in in_rules if _holds_a_table(one))]
            if not tables:
                return ""
            table = tables[0] if len(tables) == 1 else _fuller(self.top, *tables)
            if not spec_tables.read_team_map(table.path, table.body, table.begin_line):
                what = f"the table under the {workspace.TEAM_MAP} block has no rows"
                raise CouldNotMeasure(table.path, table.begin_line, what)
            if table.in_map_file:
                record = self._blocks(workspace.MAP_FILE, workspace.PROVENANCE)
                _disagreeing(table.path, provenance.entries_in(record) or {})
        except CouldNotMeasure as problem:
            return _cause(problem, self.top)
        return ""

    def holds_a_whole_record(self) -> bool:
        """Whether this copy has a record of the map, and a reader can read all of it."""
        return not self.fault() and bool(
            self._blocks(workspace.MAP_FILE, workspace.PROVENANCE)
        )


# --- the other columns -----------------------------------------------------------------------


def freshness(judged: provenance.Judged) -> str:
    """The word for what the team's branch says. A clone that agrees with the map says nothing about
    a branch that could not be read. A monorepo, whose map and services are one commit, and a service
    with no remote `origin` have no shared branch, so there the files here answer."""
    if judged.state is provenance.State.ONLY_CLONE:
        return ONLY_YOURS
    asked = judged.clone if judged.shared is None else judged.shared
    return FRESHNESS[asked.state]


def _with_day(judged: provenance.Judged) -> str:
    """`yes` for a clone, with the day on which the shared branch its freshness speaks of was last
    fetched; alone where no such branch was read."""
    if judged.shared is None or not judged.shared.branch:
        return "yes"
    return f"yes, {judged.shared.fetched or NOT_NOTED}"


def _origins(
    folder: Path, block: workspace.MarkedBlock, rows: Sequence[TeamMapRow]
) -> list[str]:
    """How many values of each row a write read from files, how many a person or an agent typed and
    how many cells are empty; not known where the map records no origins."""
    try:
        entries = provenance.read(folder, block.path) if block.in_map_file else None
    except CouldNotMeasure:
        entries = None
    if entries is None:
        return [NOT_KNOWN] * len(rows)
    said: list[str] = []
    for row in rows:
        read, typed, empty = service_index.origins(row, entries.get(row.service))
        said.append(f"{read} read, {typed} typed, {empty} empty")
    return said


def _freshness_and_clones(
    folder: Path, block: workspace.MarkedBlock, rows: Sequence[TeamMapRow]
) -> tuple[dict[str, str], dict[str, str], str, str]:
    """Each service's freshness and whether this machine holds its clone, why neither could be
    measured, when that is so, and the line on where the services are (`Services.note`)."""
    names = list(dict.fromkeys(row.service for row in rows))
    try:
        services = services_of(folder, block, rows)
        judged = service_index.verdicts(
            services.folder, block, names, services.scan, map_folder=folder
        )
        here = {repository.name for repository in services.scan.repositories}
        cloned = {
            name: _with_day(judged[name]) if name in here else NOT_CLONED
            for name in names
        }
        # `team-project status` names no such clone in a monorepo, whose services are folders.
        if services.scan.service_folders is None and NOT_CLONED in cloned.values():
            for service in team_project.judge_services(services.folder, rows):
                if service.state is team_project.ServiceState.OTHER_FOLDER:
                    cloned[service.name] = "other name"
    except CouldNotMeasure as problem:
        # As the lookup prints it: a path that is the workspace folder itself would print as `.`.
        whole = problem.path == folder
        return (
            dict.fromkeys(names, NOT_MEASURED),
            dict.fromkeys(names, NOT_KNOWN),
            problem.what if whole else problem.render(folder),
            "",
        )
    fresh = {name: freshness(judged[name]) for name in names}
    return fresh, cloned, "", services.note


# --- the table ------------------------------------------------------------------------------

COLUMNS = (
    "Service",
    "Owner",
    "Last change",
    "Values",
    "Freshness",
    "Cloned, fetched",
)
FOR_THE_TEAM = 4  # the first columns, true for everyone who pulled the team project
TEAM_HEADING, MACHINE_HEADING = "for the whole team", "this machine only"


def _cut(text: str, width: int, end: int = 0) -> str:
    """`text` in `width` characters, `...` for what is left out, its last `end` characters kept."""
    if len(text) <= width:
        return text
    return f"{text[: width - 3 - end]}...{text[len(text) - end :]}"


def _fitted(table: list[list[str]]) -> tuple[list[list[str]], bool]:
    """`table` with Service and Owner cut where a line would pass `WIDTH`, and whether any was. Two
    names that would read alike when cut stay whole."""
    widths = [max(len(row[at]) for row in table) for at in range(len(COLUMNS))]
    room = WIDTH - sum(widths[2:]) - len(GAP) * (len(COLUMNS) - 1)
    owner = min(widths[1], max(OWNER_AT_LEAST, room - widths[0]))
    service = room - owner
    # Names of one team often begin alike, so two thirds of a cut name are its end.
    names = {row[0]: _cut(row[0], service, (service - 3) * 2 // 3) for row in table}
    shown = list(names.values())
    fitted = [
        [
            row[0] if shown.count(names[row[0]]) > 1 else names[row[0]],
            _cut(row[1], owner),
            *row[2:],
        ]
        for row in table
    ]
    return fitted, fitted != table


def view(
    folder: Path, block: workspace.MarkedBlock, rows: Sequence[TeamMapRow]
) -> list[str]:
    """The view's lines over the map's `rows`, read from `block` in the workspace `folder`."""
    changes = row_changes(block)
    shared = team_branch(block)
    fresh, cloned, problem, place = _freshness_and_clones(folder, block, rows)
    body = [
        [
            row.service,
            row.owner if row.owner.strip() else EMPTY,
            changes.of(row),
            values,
            fresh[row.service],
            cloned[row.service],
        ]
        for row, values in zip(rows, _origins(folder, block, rows), strict=True)
    ]

    def count(at: int, wanted: str) -> int:
        return len({row[0] for row in body if row[at] == wanted})

    fitted, was_cut = _fitted([list(COLUMNS), *body])
    widths = [max(len(row[at]) for row in fitted) for at in range(len(COLUMNS))]
    team = sum(widths[:FOR_THE_TEAM]) + len(GAP) * (FOR_THE_TEAM - 1)
    fitted.insert(1, ["-" * width for width in widths])
    where = spec_tables.shown(block.path, folder)
    lines = [
        f"team folder: {folder.name}",
        f"services: {len(fresh)}; without an owner: {count(1, EMPTY)}; {CHANGED}: {count(4, CHANGED)}; "
        f"{NOT_MEASURED}: {count(4, NOT_MEASURED)}; not cloned here: {count(5, NOT_CLONED)}",
        "",
        f"{TEAM_HEADING:<{team}}{GAP}{MACHINE_HEADING}",
        *(
            GAP.join(
                f"{cell:<{width}}" for cell, width in zip(row, widths, strict=True)
            ).rstrip()
            for row in fitted
        ),
        "",
        *(read := _read_from(where, shared)),
    ]
    if place:
        lines.append(place)
    if behind := map_is_behind(folder, block, shared):
        lines.append(behind)
    if changes.reason:
        lines.append(f"last change {NOT_KNOWN}: {changes.reason}")
    if problem:
        lines.append(f"{NOT_MEASURED}: {problem}")
    if any(NOT_NOTED in text for text in (*cloned.values(), read[-1])):
        lines.append(WHY_NOT_NOTED)
    if was_cut:
        lines.append(
            "a name with ... is whole in the table team-map prints without --view"
        )
    if not all(line.isascii() and line.isprintable() for line in lines):
        lines.append("a character outside ASCII or a control character is printed as ?")
    lines += [
        "An old day is no fault. Freshness is as old as your last git fetch in each service.",
        "Freshness says nothing about typed values: only a person can tell whether they still hold.",
        "Why a service is not unchanged: team-map --workspace <this folder> prints a line for each service",
    ]
    return lines
