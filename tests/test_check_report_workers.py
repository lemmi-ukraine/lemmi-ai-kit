"""`check_report.py`: the worker check measures a Workflow fan-out, and durability wants this run's entry.

The 2026-12-03 retrospective ran its readers through the Workflow tool, which writes a journal and no
`.ai/dispatch/logs/`, and `--check workers` answered "0 finding(s) -- report is complete" having read
no worker record at all. A report that records a fan-out (`dispatched N`) now needs a record to
measure it against: `--journal PATH` for a Workflow journal, or `--no-background-workers` to state
that no worker ran in the background. With neither, the check cannot measure and exits 2. With a
journal, a write after the report, or counts that disagree with the report's
`dispatched N == returned M + dropped K` line, is a finding.

The durability check accepted any `## {date}` heading, so another session's same-day entry passed
it; it now wants an entry under that heading whose title names the session retrospective.

Every repository is built under `tmp_path` with a local identity and signing off, so the tests touch
no configuration of the machine they run on.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SKILL = _REPO_ROOT / "plugins" / "learning" / "skills" / "session-retrospective"
_SCRIPT = _SKILL / "scripts" / "check_report.py"
_COMPLETE_REPORT = _SKILL / "scripts" / "fixtures" / "report_complete.md"
_DATE = "2031-02-21"
_RETRO_TITLE = "### [INFRA-MODIFIED] Record the session retrospective of the window"
_FANOUT = "\n\nRun record: dispatched 3 == returned 2 + dropped 1.\n"


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )


def _repo(tmp_path: Path, *, title: str = _RETRO_TITLE, fanout: bool = True) -> Path:
    """A repository whose HEAD holds the date's changelog entry (titled `title`) and a hypothesis,
    and a complete report that records a fan-out unless `fanout` is false."""
    root = tmp_path / "repo"
    ledger = root / ".ai"
    ledger.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    (ledger / "ai-changelog.md").write_text(
        f"# AI changelog\n\n## {_DATE}\n\n{title}\n", encoding="utf-8", newline="\n"
    )
    (ledger / "improvement-hypotheses.md").write_text(
        f"# Improvement hypotheses\n\n## {_DATE}\n\n### [INFRA-MODIFIED] a prediction\n",
        encoding="utf-8",
        newline="\n",
    )
    _git(root, "add", "--", ".ai")
    _git(root, "commit", "-q", "-m", "baseline", "--", ".ai")
    reports = ledger / "retrospectives"
    reports.mkdir()
    text = _COMPLETE_REPORT.read_text(encoding="utf-8") + (_FANOUT if fanout else "")
    (reports / f"{_DATE}-retrospective.md").write_text(
        text, encoding="utf-8", newline="\n"
    )
    return root


def _report(root: Path) -> Path:
    return root / ".ai" / "retrospectives" / f"{_DATE}-retrospective.md"


def _journal(
    root: Path, *, started: int, results: int, after_report: bool = False
) -> Path:
    """A Workflow journal with `started` agents and `results` returns, written before the report
    (or, with `after_report`, two minutes after it)."""
    path = root / "journal.jsonl"
    events: list[dict[str, object]] = [{"type": "launched"}]
    for i in range(started):
        events.append({"type": "started", "agentId": f"a{i}", "label": f"unit-{i}"})
    for i in range(results):
        events.append({"type": "result", "agentId": f"a{i}", "result": {}})
    path.write_text(
        "\n".join(json.dumps(x) for x in events) + "\n", encoding="utf-8", newline="\n"
    )
    written = _report(root).stat().st_mtime + (120 if after_report else -120)
    os.utime(path, (written, written))
    return path


def _run(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), "--report", str(_report(root)), *flags],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )


# --- workers ------------------------------------------------------------------------------------


@pytest.mark.parametrize("check", ["workers", "all"])
def test_a_recorded_fanout_with_no_worker_record_cannot_be_measured(
    check: str, tmp_path: Path
) -> None:
    root = _repo(tmp_path)
    done = _run(root, "--check", check)
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert "could not measure" in done.stderr


def test_stating_that_no_worker_ran_in_the_background_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    done = _run(root, "--check", "workers", "--no-background-workers")
    assert (done.returncode, done.stdout) == (0, ""), (done.stdout, done.stderr)


def test_a_journal_that_agrees_with_the_report_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    journal = _journal(root, started=3, results=2)
    done = _run(root, "--check", "all", "--journal", str(journal))
    assert (done.returncode, done.stdout) == (0, ""), (done.stdout, done.stderr)


def test_a_journal_written_after_the_report_is_a_finding(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    journal = _journal(root, started=3, results=2, after_report=True)
    done = _run(root, "--check", "workers", "--journal", str(journal))
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "after the report" in done.stdout


def test_journal_counts_that_disagree_with_the_report_are_a_finding(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    journal = _journal(root, started=4, results=2)
    done = _run(root, "--check", "workers", "--journal", str(journal))
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "dispatched 3 == returned 2 + dropped 1" in done.stdout


def test_a_journal_that_cannot_be_read_cannot_be_measured(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    done = _run(root, "--check", "workers", "--journal", str(root / "missing.jsonl"))
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert "could not measure" in done.stderr


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_as_the_journal_is_refused_and_never_waited_on(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    pipe = root / "journal.jsonl"
    os.mkfifo(pipe)
    done = _run(root, "--check", "workers", "--journal", str(pipe))
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert "cannot be read (not a regular file)" in done.stderr


def test_a_report_that_records_no_fanout_is_not_asked_for_a_record(
    tmp_path: Path,
) -> None:
    """The control: the default stays as it was for a report with nothing to reconcile."""
    root = _repo(tmp_path, fanout=False)
    done = _run(root, "--check", "workers")
    assert (done.returncode, done.stdout) == (0, ""), (done.stdout, done.stderr)


# --- durability -----------------------------------------------------------------------------------


def test_a_same_day_entry_that_is_not_the_retrospectives_does_not_pass(
    tmp_path: Path,
) -> None:
    root = _repo(
        tmp_path, title="### [SKILL-MODIFIED] An unrelated change by another session"
    )
    done = _run(root, "--check", "durability")
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "names the session retrospective" in done.stdout


def test_a_same_day_entry_that_names_the_retrospective_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    done = _run(root, "--check", "durability")
    assert (done.returncode, done.stdout) == (0, ""), (done.stdout, done.stderr)


# --- the cold read of 2026-12-03 -----------------------------------------------------------------
# It found the worker check passing an empty logs folder and a reworded fan-out line, the journal
# check reading only the first reconciliation line, and the durability title a bare word match.


def test_an_empty_dispatch_logs_folder_is_not_a_worker_record(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / ".ai" / "dispatch" / "logs").mkdir(parents=True)
    done = _run(root, "--check", "workers")
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert "could not measure" in done.stderr


def _reword(root: Path, line: str) -> None:
    report = _report(root)
    text = report.read_text(encoding="utf-8").replace(_FANOUT.strip(), line)
    report.write_text(text, encoding="utf-8", newline="\n")


def test_a_fanout_line_in_bold_still_records_a_fanout_and_reconciles(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _reword(root, "Run record: **dispatched** 3 == **returned** 2 + **dropped** 1.")
    assert _run(root, "--check", "workers").returncode == 2
    journal = _journal(root, started=3, results=2)
    done = _run(root, "--check", "workers", "--journal", str(journal))
    assert (done.returncode, done.stdout) == (0, ""), (done.stdout, done.stderr)


def test_two_reconciliation_lines_are_summed_against_two_journals(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _reword(
        root,
        "Wave 1: dispatched 3 == returned 2 + dropped 1. Wave 2: dispatched 2 == returned 2 + dropped 0.",
    )
    first = _journal(root, started=3, results=2)
    second = root / "journal-2.jsonl"
    first_text = first.read_text(encoding="utf-8")
    second.write_text(
        first_text.replace('"a2"', '"b2"'), encoding="utf-8", newline="\n"
    )
    written = _report(root).stat().st_mtime - 120
    os.utime(second, (written, written))
    done = _run(
        root, "--check", "workers", "--journal", str(first), "--journal", str(second)
    )
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "dispatched 5 == returned 4 + dropped 1" in done.stdout


def test_a_same_day_entry_about_the_skill_does_not_pass_durability(
    tmp_path: Path,
) -> None:
    root = _repo(
        tmp_path,
        title="### [SKILL-MODIFIED] session-retrospective: a change to the skill",
    )
    done = _run(root, "--check", "durability")
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "names the session retrospective" in done.stdout


def test_the_record_written_only_on_disk_is_not_reachable_from_head(
    tmp_path: Path,
) -> None:
    """Pins the HEAD half of durability, which a revert to any same-day heading left green."""
    root = _repo(
        tmp_path, title="### [SKILL-MODIFIED] An unrelated change by another session"
    )
    with (root / ".ai" / "ai-changelog.md").open(
        "a", encoding="utf-8", newline="\n"
    ) as handle:
        handle.write(f"\n{_RETRO_TITLE}\n")
    done = _run(root, "--check", "durability")
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "NOT reachable from HEAD" in done.stdout
