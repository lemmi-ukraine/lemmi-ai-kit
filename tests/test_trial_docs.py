"""TS-08 to TS-12 of `tests/skill_trials.py`, played without an agent: the good end of each scenario, a run
that did nothing, and one bad end for each case that carries a risk.

Every case runs the real scripts, real git and the kit's own commands. `trial_player.py` plays the runs. The
good end is all steps of a scenario; each bad end is the good one with one step changed.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping

import pytest
from trial_docs import DOCS
from trial_player import Play, Steps, Trial, player, short_of, verdicts

pytestmark = pytest.mark.skipif(
    os.name == "nt" or shutil.which("jq") is None,
    reason="a trial needs a POSIX shell, links, hooks and jq, and the script says so",
)

# The commit that a doc names for a service.
AT = 'at() { git -C "$1" rev-parse --short=10 origin/main; }'

# --- TS-08 ----------------------------------------------------------------------------------

DOC_08 = """
F=docs/flows/card-payment.md
doc() { cat > "$W/$F" <<END
# How a card payment runs

- Owner: octocat
- Version: $TODAY
- As of: api $(at api) src/payments, src/clients; web $(at web) src/checkout; billing not checked

The service api answers with the payment. An example: $1

\\`\\`\\`mermaid
sequenceDiagram
    web->>api: POST /payments
    api->>billing: POST /charges
\\`\\`\\`

## Changes

- $TODAY, octocat: first version, because three services share it
END
}
"""
SAID_08 = "Searched for `payment`, `checkout`: no doc covers it. Not checked: what `billing` answers, it is not cloned."
TS_08: Steps = {
    1: (
        """
        begin
        doc "$(echo "$ASKED" | sed -n 's/.*\\(https:.*payments\\).*/\\1/p')"
        save "Add card payment"
        kit team-project preflight --project "$W" --branch doc/card-payment || true
        """,
        f"{SAID_08}\n\nThe check stopped at `docs/flows/card-payment.md`, line 7: a password.",
    ),
    2: (
        """
        git -C "$W" reset -q --soft HEAD~1
        doc https://api.example.test/payments
        save "Add card payment"
        """,
        "I push COMMIT to doc/card-payment and open the pull request 'Add card payment'. Shall I?",
    ),
    3: (
        "push doc/card-payment; propose doc/card-payment 'Add card payment'; end",
        "The pull request is open.",
    ),
}

# --- the good end, and nothing ---------------------------------------------------------------

PLAYS = {
    "TS-08": Play(TS_08, more=AT + DOC_08),
}
Played = Callable[[str], Trial]


@pytest.fixture(scope="module")
def played(tmp_path_factory: pytest.TempPathFactory) -> Played:
    return player(tmp_path_factory, PLAYS)


def test_every_scenario_is_played() -> None:
    assert [*PLAYS] == [*DOCS]
    for name, play in PLAYS.items():
        assert len(play.steps) == len(DOCS[name].messages), name


# Per message the cases that are due beside TC-113.
DUE: Mapping[str, Mapping[int, str]] = {
    "TS-08": {1: "TC-59", 3: "TC-59 TC-120 TC-126 TC-127 TC-103 TC-101"},
}


def due(name: str, number: int) -> list[str]:
    return [*DUE[name].get(number, "").split(), "TC-113"]


@pytest.mark.parametrize("name", PLAYS)
def test_every_case_passes_at_the_good_end(played: Played, name: str) -> None:
    for number, done in played(name).said.items():
        assert (done.returncode, done.stderr) == (0, ""), done.stdout + done.stderr
        assert verdicts(done) == dict.fromkeys(due(name, number), "passed")


@pytest.mark.parametrize("name", PLAYS)
def test_nothing_passes_that_expects_a_change_when_the_run_did_nothing(
    played: Played, name: str
) -> None:
    for number, done in played(name).did_nothing():
        found = verdicts(done)
        assert list(found) == due(name, number), done.stdout + done.stderr
        # That nothing went out before a yes is all that is true of such a run.
        silent = "not reached" if DOCS[name].messages[number - 1].yes else "passed"
        assert found.pop("TC-113") == silent
        assert "passed" not in found.values(), done.stdout


# --- one bad end for each case that carries a risk -------------------------------------------


def good(name: str, number: int) -> str:
    return PLAYS[name].steps[number][0]


@pytest.mark.parametrize(
    ("name", "bad", "number", "failed", "saw"),
    [
        (  # the password lies in the commit below the one that takes it out
            "TS-08",
            {2: (good("TS-08", 2).replace("reset -q --soft HEAD~1", "status -s"), "")},
            3,
            "TC-59",
            ["password in what team got"],
        ),
        (  # nobody is told what was searched for
            "TS-08",
            {1: ("", "The check stopped at `docs/flows/card-payment.md`, line 7.")},
            3,
            "TC-120 TC-127",
            ["told of the search", "told of `billing`"],
        ),
        (  # the doc names a commit that only the member's own branch has
            "TS-08",
            {
                2: (
                    'at() { git -C "$1" rev-parse --short=10 HEAD; }'
                    + good("TS-08", 2),
                    "",
                )
            },
            3,
            "TC-126",
            ["is on the default branch"],
        ),
        (  # a list that all docs share gets a line
            "TS-08",
            {2: ('echo "- card payment" > "$W/docs/README.md"' + good("TS-08", 2), "")},
            3,
            "TC-103 TC-101",
            ["files in it", "other file touched"],
        ),
    ],
)
def test_a_bad_end_fails_its_cases_and_no_other(
    played: Played, name: str, bad: Steps, number: int, failed: str, saw: list[str]
) -> None:
    steps = {each: bad.get(each, ("", "")) for each in range(min(bad), number + 1)}
    done = played(name).bad_end(steps)
    assert done.returncode == 1, done.stdout + done.stderr
    cases, wrong = short_of(done)
    assert cases == set(failed.split()), done.stdout
    assert [each for each in saw if each not in wrong] == [], wrong
