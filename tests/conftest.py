"""The git setting the tests of this folder start with."""

from __future__ import annotations

import os

# git starts `git maintenance run --auto` in the background after a commit, a merge or a fetch, and
# its lock file (`.git/objects/maintenance.lock`) then appears between two snapshots of a test that
# compares a repository before and after. The setting goes through the environment, so that it holds
# for the git a test starts and for the git a script under test starts. It does not reach a test that
# drops the GIT_* variables, nor the repository that receives a push: git does not hand it on there.
_COUNT = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
os.environ[f"GIT_CONFIG_KEY_{_COUNT}"] = "maintenance.auto"
os.environ[f"GIT_CONFIG_VALUE_{_COUNT}"] = "false"
os.environ["GIT_CONFIG_COUNT"] = str(_COUNT + 1)
