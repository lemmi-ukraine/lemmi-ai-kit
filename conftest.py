"""The removal of a run's `--basetemp` folder, for every test run started in this repository."""

from __future__ import annotations

import shutil

import pytest


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """Remove a given `--basetemp` folder that this run made: after a green run, or always under `none`.

    pytest removes a basetemp it chose itself, never one the command names, and the folders a module or
    session shares stay under every policy. A red run keeps them, beside the folders of failed, skipped and xfail tests.
    """
    config = session.config
    if hasattr(config, "workerinput") or config.option.basetemp is None:
        return
    # Set only once pytest has emptied and re-made the folder in THIS run, so all it holds is this run's.
    made = getattr(getattr(config, "_tmp_path_factory", None), "_basetemp", None)
    if made is None:
        return
    policy = config.getini("tmp_path_retention_policy")
    if policy == "none" or (policy == "failed" and session.exitstatus == 0):
        shutil.rmtree(made, ignore_errors=True)
