"""The fetch by url that four pages print for a clone of a fork, run as printed.

There `origin` is the fork, whose copy of the base branch is old. When the pull requests go to the
parent repository and no remote names it, a page fetches its branch by url into a ref of the run's
own and removes that ref at the end. `test_pr_comment_resolver_fork_fetch.py` runs the fetches of
`pr-comment-resolver` and `stacked-pr-planner` through their pages' order; here they stand beside
the other two where runs share one clone, whose worktrees all see the same refs.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from test_pr_comment_resolver_fork_fetch import (
    _ForkClone,  # pyright: ignore[reportPrivateUsage]
)

_ROOT = Path(__file__).resolve().parents[1]
_SKILLS = "plugins/orchestration/skills"
_PAGES = {
    "branch-diff-review": f"{_SKILLS}/branch-diff-review/SKILL.md",
    "workflow": "plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md",
}
_ALL_PAGES = {
    **_PAGES,
    "resolver": f"{_SKILLS}/pr-comment-resolver/SKILL.md",
    "planner": f"{_SKILLS}/stacked-pr-planner/references/layer-mechanics.md",
}
_REPORT = f"{_SKILLS}/branch-diff-review/references/findings-report-format.md"


def _printed(page: str, run: str) -> tuple[list[str], str, str, list[str]]:
    """What the page prints, filled in for one run and the branch `dev`: the options of the fetch, its
    refspec, the name read after it, and the arguments of the command that removes the ref."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    printed = re.search(
        r"`git fetch ((?:--\S+ )*)<[^>`]*url> (\S+)`[^`]*`([^`]+)`", text
    )
    removal = re.search(r"`git (update-ref -d [^`]+)`", text)
    assert printed, "the page prints no fetch by url, followed by the name it reads"
    assert removal, "the page prints no command that removes the ref it made"
    options, refspec, name, remove = (
        re.sub(r"<(?:base|trunk)>", "dev", part).replace("<run>", run)
        for part in (*printed.groups(), removal.group(1))
    )
    return options.split(), refspec, name, remove.split()


@pytest.mark.parametrize("page", _PAGES)
def test_the_printed_fetch_by_url_reads_the_parent_and_leaves_nothing(
    page: str, tmp_path: Path
) -> None:
    """Red before the fixes: the pages printed `origin` alone, and `origin/dev` reads as 0 ahead;
    then they printed a fetch that also brought the parent's tags, which nothing took away; then one
    that dropped the ref on its second run where `fetch.prune` is on."""
    options, refspec, name, remove = _printed(_PAGES[page], "one")

    clone = _ForkClone(tmp_path, None)
    before = clone.run("for-each-ref", "--format=%(refname) %(objectname)")
    clone.run("push", "-q", str(clone.link), "origin/dev:refs/tags/v1")
    clone.advance_the_link(3)
    clone.run("fetch", "-q", *options, str(clone.link), refspec)
    clone.run("fetch", "-q", "--prune", "origin")
    assert clone.behind("origin/dev") == 0, "the fork's own copy is not old"
    assert clone.behind(name) == 3
    clone.run("fetch", "-q", *options, str(clone.link), refspec)
    assert name in clone.refs(), "the same fetch, run again, drops the name"
    clone.rewrite_the_link()
    clone.advance_the_link(2)
    clone.run("fetch", "-q", *options, str(clone.link), refspec)
    assert clone.behind(name) == 5, "the same fetch, run again, does not renew the name"

    clone.run(*remove)
    assert clone.run("for-each-ref", "--format=%(refname) %(objectname)") == before


@pytest.mark.parametrize("page", _ALL_PAGES)
def test_a_run_that_ends_or_stops_leaves_the_ref_of_another_run_alone(
    page: str, tmp_path: Path
) -> None:
    """Red before the fix: every run of a clone fetched into one name, `refs/link/dev`. The run that
    ended first removed it, and a count that another run piped on read 0 from git's error."""
    clone = _ForkClone(tmp_path, None)
    clone.advance_the_link(3)
    runs = {run: _printed(_ALL_PAGES[page], run) for run in ("one", "two")}
    for options, refspec, _, _ in runs.values():
        clone.run("fetch", "-q", *options, str(clone.link), refspec)

    _, _, ended, remove = runs["one"]
    options, refspec, name, _ = runs["two"]
    clone.run(*remove)
    assert ended not in clone.refs()
    assert name in clone.refs(), "the run that ended removed the other run's ref"
    assert clone.behind(name) == 3

    first_options, first_refspec, _, _ = runs["one"]
    clone.run("fetch", "-q", *first_options, str(clone.link), first_refspec)
    clone.rewrite_the_link()
    clone.advance_the_link(2)
    clone.run("fetch", "-q", *options, str(clone.link), refspec)
    assert clone.behind(name) == 5
    assert clone.behind(ended) == 3, "a run's fetch moved what a stopped run had read"


@pytest.mark.parametrize("page", _ALL_PAGES)
def test_two_runs_of_one_second_take_different_words(page: str) -> None:
    """Red before the fix: the pages printed the start time alone, so two runs that started in the
    same second shared one word, and the one that ended first removed the other's ref. The clock is
    held here by a format that names the day alone."""
    shell = shutil.which("sh") or shutil.which("bash")
    if shell is None:
        pytest.skip("needs a POSIX shell")
    text = " ".join((_ROOT / _ALL_PAGES[page]).read_text(encoding="utf-8").split())
    printed = re.search(r"`<run>` is one word [^`]*`(date [^`]+)`", text)
    assert printed, "the page prints no command for the run's word"
    command = printed.group(1).replace("%H%M%S", "")
    first, second = (
        subprocess.run(
            [shell, "-c", command], capture_output=True, text=True, check=True
        ).stdout
        for _ in range(2)
    )
    assert re.fullmatch(r"[\d-]+\n", first), "the word is no part of a ref's name"
    assert first != second


def test_the_review_removes_and_reports_the_ref_that_its_first_step_makes() -> None:
    """Red before the fix: neither the closing step nor the report format named the ref, so a review
    that had fetched by url left it behind and its report did not say so."""
    page = (_ROOT / _PAGES["branch-diff-review"]).read_text(encoding="utf-8")
    first, closing = page.split("\n## Step 7 ")
    made = re.search(r"`git fetch [^`]* \+[^`:]+:(refs/link/[^`]+)`", first)
    assert made, "step 1 prints no fetch by url"
    assert f"`git update-ref -d {made.group(1)}`" in closing
    report = (_ROOT / _REPORT).read_text(encoding="utf-8")
    assert f"`{made.group(1)}`: <removed / never made>" in report
