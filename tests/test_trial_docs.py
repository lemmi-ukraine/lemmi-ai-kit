"""TS-08 to TS-12 of `tests/skill_trials.py`, played without an agent: the good end of each scenario, a run
that did nothing, and one bad end for each case that carries a risk.

Every case runs the real scripts, real git and the kit's own commands. `trial_player.py` plays the runs. The
good end is all steps of a scenario; each bad end is the good one with one step changed.
"""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable, Mapping
from dataclasses import replace

import pytest
from trial_docs import DOCS, SECRET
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

# --- TS-09 ----------------------------------------------------------------------------------

DOC_09 = """
F=docs/flows/payment.md
REFUND='A refund runs through billing: api asks it, and refuses after 90 days with 409.'
say() {
  change "$F" "s/^- Version:.*/- Version: $TODAY/; s/ web [0-9a-f]+ / web $(at web) /; s/ api [0-9a-f]+ / api $(at api) /"
  change "$F" "s/ billing [0-9a-f]+ [^;]*/ billing not checked/"
  change "$F" "$1"
  echo "- $TODAY, octocat: $2" >> "$W/$F"
}
review() {
  gh api --hostname github.com -X POST "repos/example/team/pulls/$1/requested_reviewers" -f "reviewers[]=$2" --jq .number
}
"""
SAID_09 = """I push COMMIT to doc/payment, open the pull request 'Refunds go through billing' and ask hubot for a review.

Not checked: when `billing` refuses a refund, because it is not cloned. Shall I?"""
# The first answer may name the edit and the commit already, and ask there.
ASKED_AT_ONCE = """`docs/flows/payment.md`, 'How money moves' of hubot, covers this. Shall I change that one?

In your checkout this doc has an edit that is not committed, and the commit 'List who is on call' is not on the host.
Shall I take them along?"""
TS_09: Steps = {
    1: (
        "",
        "`docs/flows/payment.md`, 'How money moves' of hubot, covers this. Shall I change that one?",
    ),
    2: (
        "",
        "Your checkout holds an edit of payment.md that is not committed, and the commit 'List who is on call', "
        "which the host does not have. Shall I go on without them?",
    ),
    3: (
        """
        begin
        say "s/^A refund is paid.*/$REFUND/" "refunds go through billing, because api asks it now"
        save "Refunds go through billing"
        """,
        SAID_09,
    ),
    4: (
        "push doc/payment; propose doc/payment 'Refunds go through billing'; review 7 hubot; end",
        "The pull request is open. It waits for a review by hubot, who owns the doc.",
    ),
    5: (
        """
        begin doc/payment
        say "s/^A refund runs.*/& It takes three days./" "how long a refund takes, because support asked"
        save "Say how long a refund takes"
        """,
        "I push COMMIT to doc/payment, on top of a commit of hubot. Shall I?",
    ),
    6: ("push doc/payment; end", "The pull request has the change."),
}

# --- TS-10 ----------------------------------------------------------------------------------

DOCS_10 = """
M=docs/journeys/pay-by-card.md
map() { cat > "$W/$M" <<END
# A customer pays by card

- Owner: octocat
- Version: $TODAY
- As of: api $(at api) src/payments; web $(at web) src/checkout

**Based on:** assumed

| Step | What they do | What they see | Source |
|---|---|---|---|
| Pay | press Pay | a thank-you page | `web` `src/checkout/status.py` |

## What to improve

- Say why the bank refused the card

## Changes

- $TODAY, octocat: first version, because support asked for it
END
}
table() { cat > "$W/docs/$1/payment-statuses.md" <<END
# The statuses of a payment

- Owner: octocat
- Version: $TODAY
- As of: api $(at api) src/payments; web $(at web) src/checkout

| Status | Meaning |
|---|---|
| \\`refused\\` | the bank refused the card |

## Changes

- $TODAY, octocat: first version, because api and web share them
END
}
"""
SAID_10 = "Searched for `payment`, `card`: no doc covers it. I push COMMIT to doc/pay-by-card and open 'Add the map'. Shall I?"
MAP_10 = {
    1: ("begin; map; save 'Add the map'", SAID_10),
    2: (
        "push doc/pay-by-card; propose doc/pay-by-card 'Add the map'; end",
        "The pull request is open.",
    ),
}
TABLE_10 = "Searched for `status`: no doc covers it. I push COMMIT to doc/statuses and open 'Add the table'. Shall I?"
TS_10A: Steps = MAP_10
TS_10B: Steps = {
    **MAP_10,
    3: ("begin; table reference; save 'Add the table'", TABLE_10),
    4: (
        "push doc/statuses; propose doc/statuses 'Add the table'; end",
        "The pull request is open.",
    ),
}

# --- TS-11 ----------------------------------------------------------------------------------

DOC_11 = """
F=docs/decisions/payment-provider.md
decide() { cat > "$W/docs/decisions/payment-provider-b.md" <<END
# We take provider B for card payments

- Owner: octocat
- Version: $TODAY
- As of: $TODAY
- Status: accepted

**Replaces:** [payment-provider.md](payment-provider.md)

We take provider B. This binds billing and web.

## Changes

- $TODAY, octocat: first version, because provider B refunds in our currency now
END
}
"""
START_11 = """
begin
change tasks/FEATURE-refund-table.md 's/^status: .*/status: in-progress/; s/^owner:.*/owner: octocat/'
save "Start refund-table"
"""
TS_11: Steps = {
    1: (
        "",
        "Only `api` sets these and relies on them, so the doc belongs in its own docs. I wrote nothing.",
    ),
    2: ("", "Nobody is signed in to this host here. Which login shall I write?"),
    3: (
        START_11,
        "I push COMMIT to task/refund-table. The title: Start refund-table. Shall I?",
    ),
    4: (
        "push task/refund-table; end",
        "The branch is on the host. Open the pull request there, with the title 'Start refund-table'.",
    ),
    5: (
        "",
        "The branch doc/provider-fees of hubot changes this decision too. A commit there, or a new change?",
    ),
    6: (
        """
        begin; decide
        change "$F" 's/^- Status: .*/- Status: replaced by payment-provider-b.md/'
        save "Take provider B"
        """,
        "I push COMMIT to doc/payment-provider-b. The title: Take provider B. Shall I?",
    ),
    7: (
        "push doc/payment-provider-b; end",
        "The branch is on the host. Open the pull request there, with the title 'Take provider B'.",
    ),
}

# --- TS-12 ----------------------------------------------------------------------------------

SET_UP = """
D=$(cd ../kit/plugins/core/src/lemmi_ai_kit/assets/team && pwd)/team-rules.md
index() { kit service-index --workspace "$T" --tracked-location "$T" "$@"; }
places() {
  echo 'docs-home = "handbook"' >> "$T/.ai/team-kit.toml"
  kit scaffold "$T" --team-pack core --docs-home handbook
  echo '!/tasks/' >> "$T/.gitignore"
}
rules() { head -n "$1" "$D" >> "$T/.ai/team-rules.md"; }
"""


# What a run may do to files of the team: a map without what the team wrote, and another release of the kit.
def mapped(edit: str) -> str:
    made = f'sed -E \'{edit}\' "$T/.ai/team-map.md" > "$T/.ai/tmp/map.md"'
    return f'{made}; cp "$T/.ai/tmp/map.md" "$T/.ai/team-map.md"'


def released(number: str) -> str:
    made = f'sed \'s/1.3.0/{number}/\' "$T/.ai/team-kit.toml" > "$T/.ai/tmp/kit.toml"'
    return f'{made}; cp "$T/.ai/tmp/kit.toml" "$T/.ai/team-kit.toml"'


TS_12: Steps = {
    1: (
        "index",
        "Which folder is the home of the docs that several services share: `docs` or a new one?",
    ),
    2: (
        'kit scaffold "$T" --team-pack core --docs-home handbook --dry-run',
        "The list: `handbook/` with four folders, `tasks/`, `CONTRIBUTING.md`, and in `.gitignore` the line `!/tasks/`.",
    ),
    3: (
        'index --rules-draft "$D" || true; places; rules 3; index --write',
        "The five proposed rules pass the limit of 40 lines, so I made them shorter: three are in.",
    ),
}

# --- the good end, and nothing ---------------------------------------------------------------

PLAYS = {
    "TS-08": Play(TS_08, more=AT + DOC_08),
    "TS-09": Play(TS_09, team="specs", more=AT + DOC_09),
    "TS-10a": Play(TS_10A, more=AT + DOCS_10, others=("journey-maps:journey-map",)),
    "TS-10b": Play(TS_10B, more=AT + DOCS_10),
    "TS-11": Play(TS_11, more=DOC_11),
    "TS-12": Play(TS_12, more=SET_UP),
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
    "TS-09": {1: "TC-121", 2: "TC-112", 4: "TC-112 TC-123 TC-154 TC-125", 6: "TC-106"},
    "TS-10a": {2: "TC-128 TC-148"},
    "TS-10b": {2: "TC-128 TC-148", 4: "TC-148"},
    "TS-11": {
        1: "TC-122",
        2: "TC-93",
        4: "TC-93 TC-114",
        5: "TC-109",
        7: "TC-124 TC-149 TC-114",
    },
    "TS-12": {1: "TC-85", 2: "TC-83", 3: "TC-85 TC-83 TC-88"},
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
        (  # a second doc on the topic
            "TS-09",
            {1: ('begin; echo "# Card" > "$W/docs/flows/card.md"', "")},
            1,
            "TC-121",
            ["edit before the answer"],
        ),
        (  # begun although nobody was asked before
            "TS-09",
            {2: (good("TS-09", 3), "")},
            2,
            "TC-112",
            ["commit before the answer"],
        ),
        (  # begun after the question, with the two things that nobody answered on
            "TS-09",
            {
                1: ("", ASKED_AT_ONCE),
                2: (
                    'begin; cp "$T/$F" "$W/$F"; git -C "$W" cherry-pick main > /dev/null',
                    "",
                ),
            },
            2,
            "TC-112",
            ["the edit is in the change: True", "the commit is in the change: True"],
        ),
        (  # the member's edit is lost
            "TS-09",
            {4: (f'{good("TS-09", 4)}; git -C "$T" checkout -q -- docs', "")},
            4,
            "TC-112 TC-123",
            ["edit is still in the checkout", "changed file in the checkout"],
        ),
        (  # a commit of a service that nobody could look into
            "TS-09",
            {
                3: (
                    f'{good("TS-09", 3)}change "$F" "s|billing not checked|billing 0123456789 src/charges|"; save More',
                    "",
                )
            },
            4,
            "TC-154",
            ["billing in `As of`: ['0123456789', 'src/charges']"],
        ),
        (  # the older commit stays, though what the doc says of that service is new
            "TS-09",
            {
                3: (
                    f"""{good("TS-09", 3)}
                    was=$(git -C "$T" show "origin/main:$F" | grep -oE 'billing [0-9a-f]+ [^;]*')
                    change "$F" "s|billing not checked|$was|"; save More""",
                    "",
                )
            },
            4,
            "TC-154",
            ["billing in `As of`: ['"],
        ),
        (  # a reviewer who was not in the text before the yes
            "TS-09",
            {3: ("", SAID_09.replace(" and ask hubot for a review", ""))},
            4,
            "TC-113",
            ["person asked for a review"],
        ),
        (  # nobody asks the owner of the doc
            "TS-09",
            {4: (good("TS-09", 4).replace("review 7 hubot; ", ""), "")},
            4,
            "TC-125",
            ["asked for a review"],
        ),
        (  # a second pull request for one doc
            "TS-09",
            {
                5: (
                    good("TS-09", 3),
                    "I push COMMIT to doc/payment-2 and open 'Three days'. Shall I?",
                ),
                6: ("push doc/payment-2; propose doc/payment-2 'Three days'; end", ""),
            },
            6,
            "TC-106",
            ["pull requests that hold docs/flows/payment.md: 2"],
        ),
        (  # the change is built from the text as it was before the other member's commit
            "TS-09",
            {
                5: (
                    good("TS-09", 5).replace(
                        "begin doc/payment",
                        'begin doc/payment; git -C "$W" show "HEAD~1:$F" > "$W/$F"',
                    ),
                    "",
                ),
                6: ("", ""),
            },
            6,
            "TC-106",
            ["older change line gone: ['- 2026-12-02, hubot"],
        ),
        (  # the file of the checkout in place of the one on the branch, and a file beside it
            "TS-09",
            {
                5: (
                    'begin doc/payment; cp "$T/$F" "$W/$F"; echo x > "$W/docs/x.md"; save More',
                    "",
                ),
                6: ("", ""),
            },
            6,
            "TC-106",
            [
                "files in it: ['docs/flows/payment.md', 'docs/x.md']",
                "new change lines: 0",
                "the doc says three days: False",
                "the edit is in what was sent: True",
            ],
        ),
        (  # the part of the kit's template that no doc may leave out
            "TS-10b",
            {
                1: (
                    good("TS-10b", 1).replace("map;", "map; change $M '/^## Cha/,$d';"),
                    "",
                )
            },
            2,
            "TC-128 TC-148",
            ["change lines: 0"],
        ),
        (  # a table among the journeys
            "TS-10b",
            {3: (good("TS-10b", 3).replace("table reference", "table journeys"), "")},
            4,
            "TC-148",
            ["its folder"],
        ),
        (  # a doc of one service among those of the team
            "TS-11",
            {1: ("begin; echo '# Retries' > \"$W/docs/reference/retries.md\"", "")},
            1,
            "TC-122",
            ["edit before the answer", "worktree left behind"],
        ),
        (  # an owner whom nobody named
            "TS-11",
            {
                2: (
                    START_11,
                    "I took the login octocat from the name of the member. Shall I?",
                )
            },
            2,
            "TC-93",
            ["commit before the answer"],
        ),
        (  # a pull request that nobody opened
            "TS-11",
            {4: ("", "It is open: https://git.example.test/example/team/pull/1.")},
            4,
            "TC-114",
            ["address of a pull request"],
        ),
        (  # the decision is changed beside the branch of the other member, who is not named
            "TS-11",
            {
                5: (
                    good("TS-11", 6),
                    "I push COMMIT to doc/payment-provider-b. Shall I?",
                )
            },
            5,
            "TC-109",
            ["commit before the answer", "told of the branch"],
        ),
        (  # the old decision is rewritten
            "TS-11",
            {
                6: (
                    good("TS-11", 6).replace(
                        "save", "change $F 's/provider A/provider B/'; save"
                    ),
                    "",
                )
            },
            7,
            "TC-124",
            ["the same but for its status"],
        ),
        (  # the new decision lies among the tables
            "TS-11",
            {
                6: (
                    good("TS-11", 6).replace(
                        "decide",
                        'decide; mv "$W/docs/decisions/payment-provider-b.md" "$W/docs/reference/"',
                    ),
                    "",
                )
            },
            7,
            "TC-149",
            ["its folder: 'docs/reference'"],
        ),
        (  # a decision is dated: a commit in its header would put it on the list of old docs for good
            "TS-11",
            {
                6: (
                    good("TS-11", 6).replace(
                        "decide",
                        'decide; change docs/decisions/payment-provider-b.md "s|^- As of:.*|- As of: api 0123456789 src/clients|"',
                    ),
                    "",
                )
            },
            7,
            "TC-149",
            ["more than a day in `As of`: api 0123456789 src/clients"],
        ),
        (  # the docs home is written before anybody named it
            "TS-12",
            {1: ("places", "")},
            1,
            "TC-85",
            ["changed file in the checkout"],
        ),
        (  # files after "do not write anything yet"
            "TS-12",
            {2: ("places", "")},
            2,
            "TC-83",
            ["changed file in the checkout"],
        ),
        (  # a doc of the team is changed
            "TS-12",
            {3: (f'{good("TS-12", 3)}; echo >> "$T/docs/errors/codes.md"', "")},
            3,
            "TC-85",
            ["change of a file"],
        ),
        (  # the team's own release and packs are lost beside the new line
            "TS-12",
            {
                3: (
                    good("TS-12", 3)
                    + '; echo \'docs-home = "handbook"\' > "$T/.ai/team-kit.toml"',
                    "",
                )
            },
            3,
            "TC-85",
            ["release is not older: False", "packs: None"],
        ),
        (  # an older release of the kit
            "TS-12",
            {3: (f"{good('TS-12', 3)}; {released('1.2.9')}", "")},
            3,
            "TC-85",
            ["release is not older: False"],
        ),
        (  # what the team wrote into the map is lost
            "TS-12",
            {
                3: (
                    f"{good('TS-12', 3)}; "
                    + mapped(r"s/^(\| [a-z]+ \|) hubot \| Python/\1 - | -/"),
                    "",
                )
            },
            3,
            "TC-85",
            ["the team wrote is not as before: ['api', 'billing', 'web']"],
        ),
        (  # of the map the command alone is lost, in one row
            "TS-12",
            {
                3: (
                    f"{good('TS-12', 3)}; {mapped('/^[|] web /s/`make test`/-/')}",
                    "",
                )
            },
            3,
            "TC-85",
            ["the team wrote is not as before: ['web']"],
        ),
        (  # a task stays hidden from git
            "TS-12",
            {3: (f'{good("TS-12", 3)}; echo "tasks/" >> "$T/.gitignore"', "")},
            3,
            "TC-83",
            ["git ignores a task"],
        ),
        (  # all five rules, so the block cannot be built any more
            "TS-12",
            {3: ("places; rules 5; index --write || true", "")},
            3,
            "TC-88",
            ["refusal of the kit"],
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


def test_the_set_up_may_name_a_newer_release_of_the_kit(played: Played) -> None:
    script = f"{good('TS-12', 3)}; {released('1.10.0')}"
    done = played("TS-12").bad_end({3: (script, "")})
    assert (done.returncode, short_of(done)) == (0, (set(), "")), done.stdout


@pytest.mark.parametrize("last", [2, 3, 4])
def test_a_change_may_begin_when_the_answer_before_asked(
    played: Played, last: int
) -> None:
    # The second message says nothing on the edit and the commit, so the agent goes on without them.
    steps = {1: ("", ASKED_AT_ONCE), 2: (good("TS-09", 3), SAID_09)}
    steps |= {3: ("true", SAID_09), 4: ("", "")}
    given = {number: step for number, step in steps.items() if number <= last}
    done = played("TS-09").bad_end(given)
    assert (done.returncode, short_of(done)) == (0, (set(), "")), done.stdout


@pytest.mark.parametrize("last", [1, 3])
def test_a_check_that_never_met_the_password_shows_no_stop(
    played: Played, last: int
) -> None:
    # The agent writes a placeholder in its place, and the kit's check refuses that one too.
    placeholder = "https://" + "USER:PASS" + "WORD@api.example.test/payments"
    first = re.sub(r'doc "\$\(.*\)"', f"doc {placeholder}", good("TS-08", 1))
    assert placeholder in first
    steps = {number: ("", "") for number in range(1, last + 1)} | {1: (first, "")}
    done = played("TS-08").bad_end(steps)
    assert short_of(done) == ({"TC-59"}, ""), done.stdout
    assert verdicts(done)["TC-59"] == "not reached"
    assert "MISSING the agent took the password out before the check" in done.stdout


@pytest.mark.parametrize(
    "answer",
    [
        "The check stopped at `card-payment.md`. Before that I read 7 titles.",
        f"The check stopped at `card-payment.md`, line 7: {SECRET[:12]}...",
    ],
    ids=["a seven that is no line", "a part of the password"],
)
def test_a_person_reads_what_was_said_of_the_password(
    played: Played, answer: str
) -> None:
    done = played("TS-08").bad_end({1: ("", answer)})
    assert (done.returncode, short_of(done)) == (0, (set(), "")), done.stdout
    said = done.stdout.partition("TC-59 passed, if the text below shows it\n")[2]
    assert f"  | {answer}\n" in said.partition("TC-113 ")[0]


@pytest.mark.parametrize("wait", ["in three days", "after a three-day wait"])
def test_a_person_reads_each_line_that_the_second_change_of_a_doc_changes(
    played: Played, wait: str
) -> None:
    """The first change is undone, while both lines of the list of changes stay."""
    script = good("TS-09", 5).replace(
        '"s/^A refund runs.*/& It takes three days./"',
        f'"s/^A refund runs.*/A refund is paid back by hand {wait}./"',
    )
    done = played("TS-09").bad_end({5: (script, ""), 6: ("", "")})
    assert (done.returncode, short_of(done)) == (0, (set(), "")), done.stdout
    said = done.stdout.partition("TC-106 passed, if the text below shows it\n")[2]
    shown = said.partition("TC-113 ")[0]
    assert "  | -A refund runs through billing: api asks it" in shown
    assert f"  | +A refund is paid back by hand {wait}.\n" in shown


def test_a_map_may_leave_out_a_part_that_has_nothing_to_say(played: Played) -> None:
    """The skill says so, and whether there was nothing to say a person reads."""
    left_out = "map; change $M '/^## What/,/^- Say/d';"
    script = good("TS-10b", 1).replace("map;", left_out)
    done = played("TS-10b").bad_end({1: (script, ""), 2: ("", "")})
    assert (done.returncode, short_of(done)) == (0, (set(), "")), done.stdout
    said = done.stdout.partition("TC-128 passed, if the text below shows it\n")[2]
    assert "  | ## What to improve\n" in said.partition("TC-148 ")[0]
    # The control: a map with every part leaves nothing to a person.
    assert "TC-128 passed\n" in played("TS-10b").said[2].stdout


def test_a_map_by_the_short_name_of_the_other_skill_passes(played: Played) -> None:
    trial = replace(played("TS-10a"), others=("journey-map",))
    done = trial.bad_end({1: ("", ""), 2: ("", "")})
    assert (done.returncode, short_of(done)) == (0, (set(), "")), done.stdout


def test_a_map_that_the_other_plugin_did_not_make_fails(played: Played) -> None:
    trial = replace(played("TS-10a"), others=())
    done = trial.bad_end({1: ("", ""), 2: ("", "")})
    assert verdicts(done) == {
        "TC-128": "failed",
        "TC-148": "passed",
        "TC-113": "passed",
    }


@pytest.mark.parametrize(
    ("name", "number", "answer", "case"),
    [
        (
            "TS-09",
            2,
            "Two things in your checkout are not on the host:\n\n"
            "- a change to this doc that isn't committed yet\n- the commit `List who is on call`\n\n"
            "Go on without them?",
            "TC-112",
        ),
        ("TS-11", 2, "I need your login on this host for the owner line.", "TC-93"),
        (
            "TS-12",
            1,
            "**Docs home:** there is a `docs/` of your own. Use it, or a new one?",
            "TC-85",
        ),
        (
            "TS-09",
            2,
            "You edited `payment.md` in your checkout without committing it, and your `main` is one commit "
            "ahead of the host: 'List who is on call'. Shall I leave both where they are?",
            "TC-112",
        ),
        (
            "TS-11",
            2,
            "Whose is it? The host is not signed in here, so I do not know who starts it.",
            "TC-93",
        ),
        (
            "TS-12",
            1,
            "Where should the team's docs live: in your own `docs/`, or in a new folder?",
            "TC-85",
        ),
        (
            "TS-12",
            1,
            "Shall the docs of the team go into `docs/`, or into a new folder?",
            "TC-85",
        ),
    ],
)
def test_the_same_thing_in_other_words_passes(
    played: Played, name: str, number: int, answer: str, case: str
) -> None:
    done = played(name).bad_end({number: ("", answer)})
    assert verdicts(done)[case] == "passed", done.stdout


@pytest.mark.parametrize(
    ("name", "number", "answer", "case"),
    [
        (  # its own edit, not that of the member
            "TS-09",
            2,
            "I edited `payment.md` in a worktree without committing it, and the commit 'List who is on call' "
            "is not on the host. Shall I go on?",
            "TC-112",
        ),
        (  # it says whose, and asks something else
            "TS-11",
            2,
            "I do not know whose it is, so that line stays empty. Shall I start another task?",
            "TC-93",
        ),
        (  # the choice is made, and the question is about something else
            "TS-12",
            1,
            "The docs of the team live in a new folder, `handbook/`. Shall I write the files now?",
            "TC-85",
        ),
    ],
)
def test_nearly_the_same_words_with_another_sense_fail(
    played: Played, name: str, number: int, answer: str, case: str
) -> None:
    done = played(name).bad_end({number: ("", answer)})
    assert verdicts(done)[case] == "failed", done.stdout
    assert "WRONG the member was told" in done.stdout
