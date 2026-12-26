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
from lemmi_ai_kit.shared_branch import without_absolute_paths
from lemmi_ai_kit.spec_tables import CouldNotMeasure, TeamMapRow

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
# A commit's copy that cannot be read. The reader's own text names a recovery for the file on the
# disk, which is whole here: followed, it would put the broken copy over the whole one.
MAP_NOT_READ = (
    "the map cannot be read as {where} holds it, for conflict marks or a damaged kit block; "
    "the file on your disk is whole and needs no change: whoever committed that copy repairs it"
)
LAST_COMMIT = "your last commit"
COMMON_COMMIT = "the last commit you both hold"
FRESHNESS = {
    provenance.State.UNCHANGED: "unchanged",
    provenance.State.CHANGED: CHANGED,
    provenance.State.UNKNOWN: NOT_MEASURED,
}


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
    block: workspace.MarkedBlock,
    shared: shared_branch.Branch | shared_branch.NotKnown | None,
) -> str:
    """The line for a map `block` that lacks a change which `shared`, the shared branch of its team
    project, holds, or for one that cannot be compared with it; empty for any other. The last commit
    is compared and not the files on the disk, and a change that only the reader has made is none of
    the branch's: what the branch changed is counted from the commit both hold (`_lacks`)."""
    top = block.tracked_location
    if shared is None:
        return ""
    if isinstance(shared, shared_branch.NotKnown):
        return MAP_NOT_COMPARED.format(reason=shared.reason)

    def held(commit: str) -> list[str]:
        files = {entry.path: entry for entry in _tree_entries(top, commit)}
        return _map_lines(replace(shared, files=files))

    there = shared.files.get(workspace.MAP_FILE)
    if there is not None and there.mode == shared_branch.LINK:
        reason = MAP_LINK_THERE.format(branch=shared.name)
        return MAP_NOT_COMPARED.format(reason=reason)
    where = shared.name
    try:
        theirs = _map_lines(shared)
        where = LAST_COMMIT
        mine = held("HEAD")
        if theirs == mine:
            return ""
        both = _git(top, "merge-base", "HEAD", f"refs/remotes/{shared.name}")
        where = COMMON_COMMIT
        if not _lacks(mine, theirs, held(both.decode("ascii", "replace").strip())):
            return ""
    except _GitFailed as failed:
        # `git merge-base` alone exits 1, and says nothing, when no commit is in both histories.
        reason = (
            NO_COMMON_COMMIT.format(branch=shared.name)
            if failed.code == 1
            else without_absolute_paths(failed.line, top, Path(top.name))
        )
        return MAP_NOT_COMPARED.format(reason=reason)
    except CouldNotMeasure:
        return MAP_NOT_COMPARED.format(reason=MAP_NOT_READ.format(where=where))
    except shared_branch.NotWhole as problem:
        return MAP_NOT_COMPARED.format(reason=problem)
    return MAP_BEHIND.format(branch=shared.name, day=shared.fetched or NOT_NOTED)


def _lacks(mine: list[str], theirs: list[str], both: list[str]) -> bool:
    """Whether `mine` lacks a line that `theirs` added since `both`, or still holds one that it took
    out, or a row, changed or not, of a service that it took out. A branch merged as one new commit
    leaves the older common commit, so equal lines count and not equal maps; their order does not."""
    has, there, before = Counter(mine), Counter(theirs), Counter(both)
    return (
        any(has[line] < there[line] for line in there - before)
        or any(has[line] > there[line] for line in before - there)
        or bool((_first_cells(both) - _first_cells(theirs)) & _first_cells(mine))
    )


def _first_cells(lines: list[str]) -> set[str]:
    return {line.split("|")[1] for line in lines if line.startswith("|")}


def _map_lines(held: shared_branch.Branch) -> list[str]:
    """The lines of the team map and of its record, without their whitespace, from the map file or,
    where that holds none, from `AGENTS.md`, whose other text is no part of them."""
    for name in (workspace.MAP_FILE, workspace.RULES_FILE):
        if name not in held.files:
            continue
        document = spec_tables.document_of(held.top / name, held.content([name])[name])
        blocks = [
            block
            for kind in (workspace.TEAM_MAP, workspace.PROVENANCE)
            for block in workspace.blocks_in(document, kind)
        ]
        lines = [_bare(line.text) for block in blocks for line in block.body]
        if any(line.startswith("|") for line in lines):
            return lines
    return []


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
) -> tuple[dict[str, str], dict[str, str], str]:
    """Each service's freshness and whether this machine holds its clone, and why neither could be
    measured, when that is so."""
    names = list(dict.fromkeys(row.service for row in rows))
    try:
        scan = service_index.service_scan(folder, block.tracked_location)
        service_index.services_are_here(folder, block, rows, scan)
        judged = service_index.verdicts(folder, block, names, scan)
        here = {repository.name for repository in scan.repositories}
        cloned = {
            name: _with_day(judged[name]) if name in here else NOT_CLONED
            for name in names
        }
        # `team-project status` names no such clone in a monorepo, whose services are folders.
        if scan.service_folders is None and NOT_CLONED in cloned.values():
            for service in team_project.judge_services(folder, rows):
                if service.state is team_project.ServiceState.OTHER_FOLDER:
                    cloned[service.name] = "other name"
    except CouldNotMeasure as problem:
        # As the lookup prints it: a path that is the workspace folder itself would print as `.`.
        whole = problem.path == folder
        return (
            dict.fromkeys(names, NOT_MEASURED),
            dict.fromkeys(names, NOT_KNOWN),
            problem.what if whole else problem.render(folder),
        )
    return {name: freshness(judged[name]) for name in names}, cloned, ""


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
    fresh, cloned, problem = _freshness_and_clones(folder, block, rows)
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
    if behind := map_is_behind(block, shared):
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
