"""The fetches `pr-comment-resolver` prints, run in the page's order in a clone of a fork.

There `origin` is the fork, whose copy of the base branch is old, and the page fetches the base
branch of the link's repository by its url. The name the page then reads must still hold that
branch after every later fetch the page prints, or a layer that is behind reads as up to date.
When the work is done the page removes that name, or it holds commits the base branch has dropped.
`stacked-pr-planner` prints the same fetch and removal for the trunk, before a pull request exists.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

_SKILLS = Path(__file__).resolve().parents[1] / "plugins" / "orchestration" / "skills"
_PAGE = _SKILLS / "pr-comment-resolver" / "SKILL.md"
_PLANNER = _SKILLS / "stacked-pr-planner" / "references" / "layer-mechanics.md"
# The options, the refspec, and the name that the page reads after it.
_BY_URL = re.compile(r"`git fetch ((?:--\S+ )*)<its url> (\S+)`[^`]*`([^`]+)`")


class _ForkClone:
    """The link's repository, a fork of it, and a clone of the fork with one layer checked out. The
    clone has `fetch.prune` on, as many people do: git then drops a ref whose source name it does not
    find as written, and a short `dev` is not found."""

    def __init__(self, root: Path, other_remote: str | None) -> None:
        self._env = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith("GIT_")
        }
        self._env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="t",
            GIT_AUTHOR_EMAIL="t@example.invalid",
            GIT_COMMITTER_NAME="t",
            GIT_COMMITTER_EMAIL="t@example.invalid",
        )
        self._source, self.link = root / "source", root / "link.git"
        self._clone = root / "clone"
        self._source.mkdir()
        self._git(self._source, "init", "-q", "-b", "dev")
        self._git(self._source, "commit", "-q", "--allow-empty", "-m", "base")
        for bare in ("link.git", "fork.git", "other.git"):
            self._git(root, "clone", "-q", "--bare", "source", bare)
        self._git(root, "clone", "-q", "fork.git", "clone")
        self.run("config", "fetch.prune", "true")
        self.run("switch", "-q", "-c", "layer")
        self.run("commit", "-q", "--allow-empty", "-m", "layer")
        self.run("push", "-q", "-u", "origin", "layer")
        if other_remote is not None:
            self.run("remote", "add", other_remote, str(root / "other.git"))

    def _git(self, folder: Path, *arguments: str) -> str:
        done = subprocess.run(
            ("git", *arguments),
            cwd=folder,
            env=self._env,
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        assert done.returncode == 0, (arguments, done.stdout, done.stderr)
        return done.stdout.strip()

    def run(self, *arguments: str) -> str:
        return self._git(self._clone, *arguments)

    def advance_the_link(self, commits: int) -> None:
        for _ in range(commits):
            self._git(self._source, "commit", "-q", "--allow-empty", "-m", "newer")
        self._git(self._source, "push", "-q", str(self.link), "dev")

    def rewrite_the_link(self) -> None:
        """Replace the newest commit of the link's branch, as an amend and a forced push do."""
        self._git(
            self._source, "commit", "-q", "--amend", "--allow-empty", "-m", "again"
        )
        self._git(self._source, "push", "-q", "--force", str(self.link), "dev")

    def refs(self) -> list[str]:
        return self.run("for-each-ref", "--format=%(refname)").splitlines()

    def behind(self, name: str) -> int:
        return int(self.run("rev-list", "--count", f"layer..{name}"))


@pytest.mark.parametrize("other_remote", [None, "base", "link"])
def test_the_base_branch_fetched_by_url_outlives_the_page_s_later_fetches(
    other_remote: str | None, tmp_path: Path
) -> None:
    """Red before the fix: the page read `FETCH_HEAD`, which its next `git fetch --prune origin`
    overwrites with the fork's branches. A name under `refs/remotes/` fails here too, once a
    remote of that name is fetched, as the page asks for the remote that holds a layer."""
    text = _PAGE.read_text(encoding="utf-8").replace("<run>", "one")
    by_url = _BY_URL.search(text)
    assert by_url, "the page prints no fetch by url, followed by the name it reads"
    options, refspec, name = by_url.groups()
    later = re.findall(r"git fetch --prune(?: origin)?(?![\w-])", text)
    assert later, "the page prints no later fetch"

    clone = _ForkClone(tmp_path, other_remote)
    clone.advance_the_link(3)
    clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
    assert clone.behind("origin/dev") == 0, "the fork's own copy is not old"
    assert clone.behind(name) == 3
    for command in later:
        clone.run(*command.split()[1:])
        assert clone.behind(name) == 3, f"after `{command}`"
    if other_remote is not None:
        clone.run("fetch", "-q", "--prune", other_remote)
        assert clone.behind(name) == 3, f"after a fetch of the remote `{other_remote}`"

    clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
    assert name in clone.refs(), "the same fetch, run again, drops the name"
    clone.rewrite_the_link()
    clone.advance_the_link(2)
    clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
    assert clone.behind(name) == 5, "the same fetch, run again, does not renew the name"


@pytest.mark.parametrize("page", [_PAGE, _PLANNER], ids=["resolver", "planner"])
def test_the_closing_command_leaves_no_ref_of_the_page_s_own(
    page: Path, tmp_path: Path
) -> None:
    """Red before the fixes: the page printed no such command. The ref left behind held a commit
    that the base branch had dropped, and `cite-check` passed a citation of it. Then the fetch also
    brought the tags of the link's repository, which the command does not remove."""
    text = page.read_text(encoding="utf-8")
    text = text.replace("<trunk>", "dev").replace("<run>", "one")
    fetches = _BY_URL.findall(text)
    closing = re.findall(r"`git (update-ref -d \S+)`", text)
    assert fetches, "the page prints no fetch by url, followed by the name it reads"
    assert closing, "the page prints no command that removes the ref it made"

    clone = _ForkClone(tmp_path, None)
    before = clone.refs()
    for command in closing:
        clone.run(*command.split())  # a clone that never fetched by url: no error
    clone.run("push", "-q", str(clone.link), "origin/dev:refs/tags/v1")
    clone.advance_the_link(3)
    for options, refspec, name in fetches:
        for _ in range(2):
            clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
            assert name in clone.refs(), "the same fetch, run again, drops the name"
        clone.rewrite_the_link()
        clone.run("fetch", "-q", *options.split(), str(clone.link), refspec)
        assert clone.behind(name) == 3
    assert clone.refs() != before
    for command in closing:
        clone.run(*command.split())
    assert clone.refs() == before
