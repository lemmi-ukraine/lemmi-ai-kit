"""The fetch by url that two pages print for a clone of a fork, run as printed.

There `origin` is the fork, whose copy of the base branch is old. When the pull requests go to the
parent repository and no remote names it, both pages fetch its branch by url into a ref of their own
and remove that ref at the end. `pr-comment-resolver` prints the same fetch for a pull request, and
`test_pr_comment_resolver_fork_fetch.py` runs that one.
"""

import re
from pathlib import Path

import pytest
from test_pr_comment_resolver_fork_fetch import (
    _ForkClone,  # pyright: ignore[reportPrivateUsage]
)

_ROOT = Path(__file__).resolve().parents[1]
_PAGES = {
    "branch-diff-review": "plugins/orchestration/skills/branch-diff-review/SKILL.md",
    "workflow": "plugins/core/src/lemmi_ai_kit/assets/ai/git-stacked-pr-workflow.md",
}


@pytest.mark.parametrize("page", _PAGES)
def test_the_printed_fetch_by_url_reads_the_parent_and_leaves_nothing(
    page: str, tmp_path: Path
) -> None:
    """Red before the fixes: the pages printed `origin` alone, and `origin/dev` reads as 0 ahead;
    then they printed a fetch that also brought the parent's tags, which nothing took away; then one
    that dropped the ref on its second run where `fetch.prune` is on."""
    text = " ".join((_ROOT / _PAGES[page]).read_text(encoding="utf-8").split())
    printed = re.search(
        r"`git fetch ((?:--\S+ )*)<[^>`]*url> (\S+)`[^`]*`([^`]+)`", text
    )
    removal = re.search(r"`git (update-ref -d [^`]+)`", text)
    assert printed, "the page prints no fetch by url, followed by the name it reads"
    assert removal, "the page prints no command that removes the ref it made"
    options, refspec, name, remove = (
        re.sub(r"<(?:base|trunk)>", "dev", part)
        for part in (*printed.groups(), removal.group(1))
    )

    clone = _ForkClone(tmp_path, None)
    before = clone.run("for-each-ref", "--format=%(refname) %(objectname)")
    clone.run("push", "-q", str(clone.link), "origin/dev:refs/tags/v1")
    clone.advance_the_link(3)
    clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
    clone.run("fetch", "-q", "--prune", "origin")
    assert clone.behind("origin/dev") == 0, "the fork's own copy is not old"
    assert clone.behind(name) == 3
    clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
    assert name in clone.refs(), "the same fetch, run again, drops the name"
    clone.rewrite_the_link()
    clone.advance_the_link(2)
    clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
    assert clone.behind(name) == 5, "the same fetch, run again, does not renew the name"

    clone.run(*remove.split())
    assert clone.run("for-each-ref", "--format=%(refname) %(objectname)") == before
