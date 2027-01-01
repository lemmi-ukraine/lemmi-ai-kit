#!/usr/bin/env python3
"""Gate a session-retrospective report before it is presented or called finished.

WHY THIS EXISTS
---------------
Three failure modes, all MEASURED on the 2026-08-29 run of this very skill. Each was
already prose in SKILL.md, and prose caught none of them:

  1. A required section was silently absent. Phase 6 lists "Pipeline Health" as a
     Required section; the report shipped without it and nothing said so. A missing
     section reads exactly like a section with nothing to report.

  2. A dispatched fan-out worker returned AFTER the report was written, so its whole
     result was dropped. W2 (the Phase-4e operator-correction sweep, 366 messages
     classified into 24/18/23) finished at 17:17; the report was written at 17:04.
     The report never mentions it. Nothing reconciled dispatched against returned.

  3. Phase-7 outputs were written but left unreachable from any commit. The changelog
     entry and 15 learnings existed only inside `stash@{0}` -- so the next run's
     Phase 4h, which reads `.ai/ai-changelog.md`, would have found nothing. The report
     even points at that entry as its durable record.

This script FAILS (exit 1) on each, so a clean run is evidence instead of an assertion.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report .ai/retrospectives/{date}-retrospective.md
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report <path> --check sections
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report <path> --check workers --date 2026-08-29
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report <path> --check durability --proposals-only
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report <path> --journal <path to a Workflow journal.jsonl>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report <path> --no-background-workers

Findings go to STDOUT, one per line (so `probe_checker.py` can count them).
The summary goes to STDERR, so stdout line count == finding count.

PROPOSALS ONLY
--------------
A retrospective that nobody asked for, or any in a project that keeps P1/P2 as proposals, registers
them in the changelog entry and applies none, so there is no applied change to make a prediction about. With
`--proposals-only` the durability check drops the companion-hypothesis requirement and
nothing else: the changelog entry for the date is STILL required and still has to be
reachable from HEAD, because it is the only durable record of the proposals a later
consolidation reads. The flag changes `--check durability` and the durability part of
`--check all`; without it nothing changes, and the summary says when the requirement was
dropped so the skip is never silent.

WORKER RECORDS
--------------
A report that records a fan-out (a `dispatched N` line; Phase 5 asks for
`dispatched N == returned M + dropped K`) is measured against a worker record: the dispatch
logs under `.ai/dispatch/logs/`, or each Workflow journal given with `--journal PATH`. A journal
written after the report is a finding, and so are journal counts that disagree with the
report's line. `--no-background-workers` states that every worker returned inside the session
before the report was written. With none of the three the worker check could not measure and
the script exits 2: on 2026-12-03 a Workflow fan-out with no dispatch logs was answered "report
is complete" with nothing read. The summary no longer says so: it names the checks that ran, which
read the report's form and records and not whether the retrospective's work is done.

THE DURABILITY TITLE
--------------------
The date's changelog section must hold an entry whose `### ` title names the session
retrospective (two words, as in "Record the session retrospective of <window>"). Any same-day
heading used to pass, so another session's entry of the same day stood in for this run, and the
skill's hyphenated name in an entry about the skill does not count. A report records a fan-out
by saying "dispatched" in any form; every reconciliation line is summed against the journals;
and a logs folder with no log of the date is no worker record.

EXIT CODES
    0  no findings
    1  findings -- the report is not finished
    2  bad invocation, or the worker check could not measure (never a pass)

PROBE THIS CHECKER BEFORE QUOTING ITS ZERO (AGENTS.md, gate-verdict clause 5):
    uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/post-task-review/scripts/probe_checker.py" \
      --cmd 'uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --check sections --report {file}' \
      --positive "${CLAUDE_SKILL_DIR}/scripts/fixtures/report_missing_sections.md" \
      --negative "${CLAUDE_SKILL_DIR}/scripts/fixtures/report_complete.md"
"""

from __future__ import annotations

import argparse
import errno
import json
import ntpath
import os
import posixpath
import re
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Required report sections. Each entry is (label, [alias regexes]) -- a report may use
# its own numbering and wording, so match the CONCEPT, not one literal heading. Matched
# against heading lines only (never a whole-file substring): a report that merely
# mentions "pipeline health" in prose must not score as having the section.
REQUIRED_SECTIONS: list[tuple[str, list[str]]] = [
    (
        "Prior-Report Reconciliation (Phase 4h)",
        [r"prior[- ]report", r"reconciliation", r"phase\s*4h"],
    ),
    ("Sub-Agent Behavioral Findings (Phase 3b)", [r"sub[- ]agent", r"phase\s*3b"]),
    ("Pipeline Health", [r"pipeline health"]),
    (
        "Recurring-Mistake Taxonomy (Phase 4a)",
        [r"recurring[- ]mistake", r"mistake taxonomy", r"phase\s*4a"],
    ),
    (
        "Uncaptured Feedback (Phase 4e)",
        [
            r"uncaptured feedback",
            r"user feedback",
            r"operator feedback",
            r"corrections?\s*/",
            r"phase\s*4e",
        ],
    ),
    (
        "Repetitive Questions (Phase 4d)",
        [r"repetitive question", r"missing default", r"phase\s*4d"],
    ),
    ("Absence Sweep (Phase 4i)", [r"absence sweep", r"didn'?t bark", r"phase\s*4i"]),
    ("Recommendations (P1-P5)", [r"recommendation"]),
]

HEADING_RE = re.compile(r"^#{1,4}\s+(.*\S)\s*$")
WORKER_LABEL_RE = re.compile(r"^\d{8}-\d{6}-(?P<label>.+?)\.(out|err)$")
# A report records a fan-out by saying "dispatched" anywhere (Phase 5 asks every run for the line
# below). Both are matched on the text with markdown emphasis removed: "**dispatched** 39" and
# "dispatched: 39" are the same statement (the cold read of 2026-12-03 fired both).
FANOUT_RE = re.compile(r"\bdispatched\b", re.IGNORECASE)
RECONCILED_RE = re.compile(
    r"\bdispatched\W{0,3}(\d+)\s*==\s*returned\W{0,3}(\d+)\s*\+\s*dropped\W{0,3}(\d+)", re.IGNORECASE
)
EMPHASIS_RE = re.compile(r"[*_`]")


def plain(text: str) -> str:
    """The text with markdown emphasis and code marks removed, for the two patterns above."""
    return EMPHASIS_RE.sub("", text)


def repo_root(start: Path) -> Path:
    """Derive the repo root at runtime -- never hardcode a machine-specific path."""
    for parent in [start, *start.parents]:
        if (parent / ".git").exists():
            return parent
    return start


def read_text(path: Path) -> str:
    """CRLF-safe read: decode the bytes, never normalise.

    `.ai/` files may be pure CRLF on some checkouts and LF on others, and `splitlines()`
    handles both. Normalising here would make a line-ending difference invisible to any
    caller that compares this text against a git blob.

    A named pipe is never opened, since that would wait for a writer: it raises an `OSError`.
    """
    if not stat.S_ISREG(path.stat().st_mode):
        raise OSError(errno.EINVAL, "not a regular file")
    return path.read_bytes().decode("utf-8", errors="replace")


def headings(text: str) -> list[str]:
    return [
        m.group(1).lower()
        for line in text.splitlines()
        if (m := HEADING_RE.match(line))
    ]


def check_sections(report: Path) -> list[str]:
    found = headings(read_text(report))
    out: list[str] = []
    for label, aliases in REQUIRED_SECTIONS:
        if not any(re.search(a, h) for h in found for a in aliases):
            out.append(f"{report.name}: MISSING required section -- {label}")
    return out


def _read_journal(path: Path) -> tuple[int, int] | str:
    """The started and returned agent counts of one Workflow journal, or why it cannot be read."""
    try:
        lines = read_text(path).splitlines()
    except OSError as exc:
        return f"could not measure: journal {path} cannot be read ({exc.strerror or exc})"
    started: set[str] = set()
    returned: set[str] = set()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return f"could not measure: journal {path} line {number} is not JSON"
        if not isinstance(event, dict):
            return f"could not measure: journal {path} line {number} is not an object"
        kind = event.get("type")
        if kind in ("started", "result"):
            agent = str(event.get("agentId", ""))
            (started if kind == "started" else returned).add(agent)
    return len(started), len(returned)


def check_journals(report: Path, journals: list[Path]) -> tuple[list[str], str | None]:
    """A Workflow fan-out: no result written after the report, and counts the report states."""
    report_mtime = report.stat().st_mtime
    out: list[str] = []
    started = returned = 0
    for journal in journals:
        counts = _read_journal(journal)
        if isinstance(counts, str):
            return out, counts
        started += counts[0]
        returned += counts[1]
        if journal.stat().st_mtime > report_mtime:
            delta = int((journal.stat().st_mtime - report_mtime) // 60)
            out.append(
                f"{report.name}: journal {journal.name} was written {delta} min after the report "
                f"-- a result that landed after the report cannot be in it"
            )
    stated = RECONCILED_RE.findall(plain(read_text(report)))
    if not stated:
        out.append(
            f"{report.name}: no `dispatched N == returned M + dropped K` line to reconcile "
            f"with the journal(s) ({started} started, {returned} returned)"
        )
        return out, None
    # One line per wave, one journal per wave: the lines' sums meet the journals' sums.
    n, m, k = (sum(int(row[i]) for row in stated) for i in range(3))
    if (n, m) != (started, returned) or n != m + k:
        out.append(
            f"{report.name}: the report states dispatched {n} == returned {m} + dropped {k}; "
            f"the journal(s) hold {started} started and {returned} returned"
        )
    return out, None


def check_workers(
    report: Path,
    root: Path,
    date: str,
    journals: list[Path] | None = None,
    no_background_workers: bool = False,
) -> tuple[list[str], str | None]:
    """The W2 defect: a worker that returned after the report was written.

    A fan-out result that lands after the report is invisible -- there is no error, the
    report simply never mentions it. Compare mtimes, and check the label was referenced.
    Returns the findings and, when the check could not measure, the reason (exit 2): a
    report that records a fan-out with no dispatch logs, no journal and no statement that
    no worker ran in the background was answered "complete" on 2026-12-03 with nothing read.
    """
    if journals:
        return check_journals(report, journals)
    logs = root / ".ai" / "dispatch" / "logs"
    stamp = date.replace("-", "")
    # A logs folder with no log of the date is no record either: it read as one and passed.
    if not logs.is_dir() or not any(logs.glob(f"{stamp}-*.out")):
        if no_background_workers or not FANOUT_RE.search(plain(read_text(report))):
            return [], None
        return [], (
            "could not measure: the report records a fan-out and no worker record was given "
            "(pass --journal PATH for each Workflow journal, or --no-background-workers when "
            "every worker returned inside the session before the report was written)"
        )
    report_mtime = report.stat().st_mtime
    body = read_text(report).lower()
    out: list[str] = []
    for entry in sorted(logs.glob(f"{stamp}-*.out")):
        m = WORKER_LABEL_RE.match(entry.name)
        if not m or entry.stat().st_size == 0:
            continue
        label = m.group("label")
        token = label.split("-")[0]
        if entry.stat().st_mtime > report_mtime:
            delta = int((entry.stat().st_mtime - report_mtime) // 60)
            out.append(
                f"{report.name}: worker '{label}' returned {delta} min AFTER the report was "
                f"written -- its result cannot be in the report"
            )
        elif token.lower() not in body and label.lower() not in body:
            out.append(
                f"{report.name}: worker '{label}' returned but is never referenced in the report"
            )
    return out, None


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


# Set in a hook: with one of them, git reads the same repository or index whatever folder it runs in.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def _git(root: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        [find_program("git"), "-c", "core.fsmonitor=", *args],
        cwd=root,
        env={k: v for k, v in os.environ.items() if k not in PINNED},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout


def _names_retrospective(text: str, heading: str) -> bool:
    """Whether a `### ` title under any `## {date}` section of `text` names the session retrospective.

    Any same-day heading used to pass, so another session's entry dated the same day stood
    in for this run's record; the two words, not the skill's hyphenated name, keep an entry
    about the `session-retrospective` skill itself from passing as the run's record."""
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == heading
        elif inside and line.startswith("### ") and "session retrospective" in " ".join(
            line.lower().split()
        ):
            return True
    return False


def check_durability(root: Path, date: str, proposals_only: bool = False) -> list[str]:
    """Phase 7: the changelog entry is the sole reconciliation source of record.

    A working-tree-only or stash-only entry is NOT durable -- the next run reads the
    committed file. Verify the entry is reachable from HEAD, not merely present on disk.

    `proposals_only` drops the companion-hypothesis requirement and only that: a run that
    registered P1/P2 and applied none has no prediction to make, but its entry is still
    the one durable record of what it proposed, so every changelog finding above stays.
    """
    out: list[str] = []
    heading = f"## {date}"

    changelog = root / ".ai" / "ai-changelog.md"
    if not changelog.is_file():
        return [f"ai-changelog.md: not found at {changelog}"]

    disk_text = read_text(changelog)
    on_disk = heading in disk_text
    code, committed = _git(root, ["show", "HEAD:.ai/ai-changelog.md"])
    in_head = code == 0 and _names_retrospective(committed, heading)

    if not on_disk:
        out.append(f"ai-changelog.md: NO entry dated {date} -- Phase 7 never wrote one")
    elif not _names_retrospective(disk_text, heading):
        out.append(
            f"ai-changelog.md: no entry under '{heading}' names the session retrospective in its title "
            f"-- another session's entry of the same day does not record this run"
        )
    elif not in_head:
        out.append(
            f"ai-changelog.md: the {date} entry exists on disk but is NOT reachable from HEAD "
            f"-- uncommitted or stash-only, so the next run's Phase 4h will not see it"
        )

    hyp = root / ".ai" / "improvement-hypotheses.md"
    if not proposals_only and hyp.is_file() and heading not in read_text(hyp):
        out.append(
            f"improvement-hypotheses.md: NO hypothesis dated {date} -- Phase 7 requires a "
            f"companion falsifiable prediction for the P1/P2 changes applied"
        )
    return out


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --report would decide, unseen, which report is gated."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def main(argv: list[str] | None = None) -> int:
    # The kit prints this script with `python -E`, which ignores PYTHONUTF8: text that the
    # console's character set cannot show must not stop the run.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--report", required=True, type=Path, action=_Once)
    ap.add_argument(
        "--check", action=_Once, choices=["all", "sections", "workers", "durability"]
    )
    ap.add_argument(
        "--date",
        action=_Once,
        help="YYYY-MM-DD; default: parsed from the report filename",
    )
    ap.add_argument(
        "--proposals-only",
        action="store_true",
        help="the run registered P1/P2 and applied none: do not require a companion "
        "hypothesis (the changelog entry is still required and must be reachable from HEAD)",
    )
    ap.add_argument(
        "--journal",
        action="append",
        type=Path,
        default=[],
        metavar="PATH",
        help="a Workflow journal (journal.jsonl) of the run's fan-out; repeat for each run",
    )
    ap.add_argument(
        "--no-background-workers",
        action="store_true",
        help="state that every worker returned inside the session before the report was written",
    )
    args = ap.parse_args(argv)
    # Set here: a default in add_argument would read to _Once as a first value.
    if args.check is None:
        args.check = "all"

    report: Path = args.report
    if not report.is_file():
        print(f"check_report: report not found: {report}", file=sys.stderr)
        return 2

    # Only the worker and durability checks are date-scoped. Requiring a date for a
    # bare --check sections run made this script exit 2 with an empty stdout, which a
    # caller reads as "no findings" -- the probe caught exactly that on first write.
    needs_date = args.check in ("all", "workers", "durability")
    date = args.date
    if not date:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", report.name)
        if m:
            date = m.group(1)
        elif needs_date:
            print(
                "check_report: --date required (not derivable from filename)",
                file=sys.stderr,
            )
            return 2
    if date:
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            print(f"check_report: bad --date {date!r}", file=sys.stderr)
            return 2

    root = repo_root(report.resolve().parent)
    findings: list[str] = []
    unmeasured: str | None = None
    if args.check in ("all", "sections"):
        findings += check_sections(report)
    if args.check in ("all", "workers"):
        worker_findings, unmeasured = check_workers(
            report, root, date, args.journal, args.no_background_workers
        )
        findings += worker_findings
    skipped_hypothesis = args.proposals_only and args.check in ("all", "durability")
    if args.check in ("all", "durability"):
        findings += check_durability(root, date, proposals_only=args.proposals_only)

    ran = ["sections", "workers", "durability"] if args.check == "all" else [args.check]
    if unmeasured:
        ran.remove("workers")
    for f in findings:
        print(f)
    if unmeasured:
        print(f"check_report[workers]: {unmeasured}", file=sys.stderr)
    print(
        f"check_report[{args.check}]: {len(findings)} finding(s)"
        + f" -- checks that ran: {', '.join(ran) or 'none'}"
        + (" -- the worker check could not measure, so this is not a pass" if unmeasured else "")
        + (
            " (proposals only: no companion hypothesis required)"
            if skipped_hypothesis
            else ""
        ),
        file=sys.stderr,
    )
    if unmeasured:
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
