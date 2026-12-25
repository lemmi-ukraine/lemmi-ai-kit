"""The scenarios TS-02 to TS-07 of `skill_trials.py`: the skill `team-progress`, after TS-01.

The skill asks all its questions "in one message", so one message of the member answers all of them. The
cases of TS-01, and what any scenario may ask, are in `trial_scenarios.py`.
"""

from __future__ import annotations

from collections.abc import Mapping

from trial_scenarios import Scenario

PROGRESS: Mapping[str, Scenario] = {}
