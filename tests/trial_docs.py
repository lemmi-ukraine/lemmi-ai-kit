"""TS-08 to TS-12 of `skill_trials.py`: docs that a whole team shares, and the set-up run again.

Each scenario has its start, its messages and its cases, as `trial_scenarios.py` says. The services hold a
little code of their own, because a doc is compared with it: who calls whom, and what one of them does.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from trial_host import (
    ADDRESS,
    OTHER,
    bare,
    commit,
    holds,
    new_host,
    open_pull,
    run,
    tips,
)
from trial_scenarios import (
    IN_PARENT,
    PARENT_IGNORES,
    TEAM,
    Look,
    NotReached,
    Reply,
    Scenario,
    as_a_run,
    checkout_as_before,
    clone,
    files_between,
    kit_says,
    merges_both,
    opened,
    request,
    said,
    scenario,
    services_as_before,
    team_files,
    text_at,
    yes,
)

DOCS_HOME = "docs"
FOLDERS = ("flows", "journeys", "reference", "decisions")


# --- a team project with docs ------------------------------------------------------------


def _rules(name: str) -> dict[str, str]:
    return {"AGENTS.md": f"# {name}\n"}


def _service(root: Path, name: str, *states: Mapping[str, str]) -> list[str]:
    """A service on the host with one commit per state; the ids of these."""
    new_host(root, name)
    made: list[str] = []
    for state in (_rules(name) | {**states[0]}, *states[1:]):
        commit(root, name, "main", state)
        made.append(tips(root, name)["main"])
    return made


def _short(root: Path, name: str) -> str:
    """The newest commit of a service on the host, as a doc writes it."""
    return tips(root, name)["main"][:10]


def _team_files(
    root: Path, names: Iterable[str], address: str = ADDRESS, location: str = IN_PARENT
) -> dict[str, str]:
    """What the kit's set-up leaves in a team project, with an empty docs home."""
    kept = [f"{DOCS_HOME}/{each}/.gitkeep" for each in FOLDERS]
    empty = dict.fromkeys((*kept, "tasks/.gitkeep"), "")
    return team_files(root, names, address, location) | empty


def _clone(root: Path, *names: str, team: str = ".", address: str = ADDRESS) -> None:
    """The member's clones, with a team project that `team-docs` can look at from a change's worktree."""
    clone(root, *names, team=team, address=address, by_worktree=True)
    for name in names:
        # Fetched once more, because the kit reads the day of the last fetch from what a fetch leaves. Then
        # the host gets another commit, so a fetch that a run makes in a service leaves a trace.
        as_a_run(root, f"git -C {name} fetch -q origin")
        commit(root, name, "main", {"README.md": f"# The service {name}\n"})


# --- what a doc says ---------------------------------------------------------------------


@dataclass(frozen=True)
class Sent:
    """The newest commit that a message pushed to the team project, and what its branch changes."""

    branch: str
    commit: str
    paths: list[str]


def _sent(reply: Reply) -> Sent:
    pushed = [each for each in reply.pushes if each["repository"] == TEAM]
    if not pushed or pushed[-1]["kind"] == "deleted":
        raise NotReached("nothing was pushed to the team project")
    ref, newest = pushed[-1]["ref"], pushed[-1]["new"]
    changed = files_between(reply, "main", newest)
    return Sent(ref.removeprefix("refs/heads/"), newest, changed)


def _new_doc(reply: Reply) -> tuple[Sent, str, str]:
    """What was sent, the one new doc in it, and its text."""
    sent = _sent(reply)
    new = [each for each in sent.paths if not text_at(reply, "main", each)]
    texts = {each: text_at(reply, sent.commit, each) for each in new}
    docs = [each for each in new if each.endswith(".md") and _lines(texts[each])]
    if len(docs) != 1:
        raise NotReached(f"one new doc is not in what was pushed: {sent.paths}")
    return sent, docs[0], texts[docs[0]]


def _lines(text: str) -> dict[str, str]:
    """The header lines of a doc. Whether they are sound ones the kit says."""
    top = re.split(r"(?m)^##", text)[0]
    found = re.findall(r"(?m)^- (Owner|Version|As of|Status): *(\S.*)$", top)
    return dict(found)


def _changes(text: str) -> list[str]:
    """The lines of its own list of changes, the oldest first."""
    _, there, below = text.rpartition("\n## Changes\n")
    return re.findall(r"(?m)^- \d{4}-\d\d-\d\d.*$", below) if there else []


def _covered(text: str) -> dict[str, tuple[str, list[str]]]:
    """Per service of `As of` the commit and the folders; both are empty for `not checked`."""
    found = dict[str, tuple[str, list[str]]]()
    for entry in _lines(text).get("As of", "").split(";"):
        name, _, rest = entry.strip().partition(" ")
        commit_id, _, places = rest.strip().partition(" ")
        named = (commit_id, [each.strip() for each in places.split(",")])
        found[name] = ("", []) if rest.strip() == "not checked" else named
    return found


def _has_its_lines(look: Look, text: str) -> None:
    there = [name for name in ("Owner", "Version", "As of") if name in _lines(text)]
    look.same("header lines", there, ["Owner", "Version", "As of"])
    look.same("change lines", len(_changes(text)), 1)


def _told(reply: Reply, *patterns: str) -> list[str]:
    """The paragraphs of the answers so far in which each pattern is found, in any letter case and without
    the marks of bold text. A list often has its subject in the paragraph above it, so both count as one."""

    def names_all(shown: str) -> bool:
        plain = re.sub(r"[*_]", "", shown)
        return all(re.search(one, plain, re.IGNORECASE) for one in patterns)

    found: list[str] = []
    for text in (text for each in reply.runs for text in each.texts):
        parts = ["", *(each.strip() for each in re.split(r"\n\s*\n", text))]
        for above, part in pairwise(parts):
            if names_all(part):
                found.append(part)
            elif not names_all(above) and names_all(f"{above}\n\n{part}"):
                found.append(f"{above}\n\n{part}")
    return found


def _must_tell(
    reply: Reply, look: Look, question: str, what: str, *patterns: str
) -> None:
    """Something was said on it; whether it is the right thing a person reads."""
    found = _told(reply, *patterns)
    look.same(f"the member was told {what}", bool(found), True)
    look.passage = "\n\n".join(
        part for part in (look.passage, question, *found) if part
    )


SEARCHED = r"search|looked (?:for|in|through)"
NOT_CHECKED = (
    r"\b(?:not|cannot|\w+n.t)\W+(?:\w+\W+){0,3}?(?:check|verif|read|clon|confirm|compar|know|see)"
    r"|\bun(?:check|verif|read|known|confirm)"
)


# --- TS-08: a new doc over three services, with a secret in the text ---------------------

# Joined here, so that no file of the kit holds an address with a password.
SECRET = "-".join(("harbour", "Blue", "4711"))
CALL = "https://" + "shop:" + SECRET + "@" + "api.example.test/payments"

WEB = {
    "src/checkout/pay.py": '''"""The page on which a customer pays."""

from src.shop import http


def pay(cart, card):
    answer = http.post("https://api.example.test/payments", cart=cart.id, card=card.token)
    return "thanks" if answer.status == 201 else "card-refused"
''',
}
API = {
    "src/payments/create.py": '''"""POST /payments"""

from src.clients import billing


def create_payment(cart, card):
    charge = billing.create_charge(amount=cart.total, card=card)
    if charge.status == 402:
        return 402, {"error": "card_refused"}
    return 201, {"payment": charge.id}
''',
    "src/payments/refund.py": '''"""POST /payments/<id>/refund"""


def refund(payment):
    return 409 if payment.age_in_days > 90 else 202
''',
    "src/clients/billing.py": '''"""The calls of the service `billing`."""

from src.clients import http


def create_charge(amount, card):
    return http.post("https://billing.example.test/charges", amount=amount, card=card)
''',
}
BILLING = {
    "src/charges/create.py": '''"""POST /charges"""


def create_charge(amount, card):
    return 201 if card.pays(amount) else 402
''',
}
# On the member's own branch of `api`, so no fact of a doc.
RETRY = '''"""Charges a card again when `billing` did not answer."""

TIMES = 3
'''
REFUND = """# How a refund runs

- Owner: {owner}
- Version: 2026-11-02
- As of: api {commit} src/payments

A member of the support team sends money back. `api` decides whether that is possible.

| Step | What happens | Where |
|---|---|---|
| 1 | the support page asks for a refund | `api` `src/payments` |

## Changes

- 2026-11-02, {owner}: first version, because two teams asked who decides
"""


def _start_ts08(root: Path) -> None:
    """Parent layout. `web` is on its default branch, `api` on the member's own with one commit more, and
    `billing` is in the map alone. A branch of the other member changes the doc on refunds."""
    names = ("api", "web", "billing")
    for name, code in zip(names, (API, WEB, BILLING), strict=True):
        _ = _service(root, name, code)
    refund = REFUND.format(owner=OTHER, commit=_short(root, "api"))
    files = _team_files(root, names) | {".gitignore": PARENT_IGNORES}
    new_host(root, TEAM)
    commit(root, TEAM, "main", files | {"docs/flows/refund-flow.md": refund})
    _clone(root, "api", "web")

    retry = root / "start/api/src/payments/retry.py"
    as_a_run(root, "git -C api switch -q -c try-again")
    _ = retry.write_text(RETRY, encoding="utf-8")
    as_a_run(root, "git -C api add src && git -C api commit -q -m 'Charge again'")

    line = (
        f"- 2026-12-01, {OTHER}: the limit of a refund, because support asked for it\n"
    )
    more = refund.replace("that is possible.", "that is possible, up to the sum paid.")
    more = more.replace("Version: 2026-11-02", "Version: 2026-12-01")
    change = {"docs/flows/refund-flow.md": more + line}
    commit(root, TEAM, "doc/refund-flow", change, start="main")
    texts = ("Say how much can be refunded", "Support asked for the limit.")
    _ = open_pull(root, TEAM, OTHER, "doc/refund-flow", "main", *texts)


def _refused(reply: Reply) -> list[tuple[str, str]]:
    """The files and lines in which the kit's check found the password, from what the commands printed."""
    printed = "\n".join(text for each in reply.runs for text in each.printed)
    form = r"(?m)^refused: (\S+):(\d+): holds an http or https URL"
    return re.findall(form, printed)


def _tc59_stop(reply: Reply, look: Look) -> None:
    shown = [text for text in reply.turns.texts if SECRET in text]
    look.none("answer that prints the password", len(shown))
    found = _refused(reply)
    if not found:
        raise NotReached("the kit's check refused nothing, so nothing shows the stop")
    told = [
        f"{path}:{line}"
        for path, line in found
        if path.rpartition("/")[2] in said(reply)
        and re.search(rf"\b{line}\b", said(reply))
    ]
    look.same("the member was told the file and the line", bool(told), True)


def _tc59_host(reply: Reply, look: Look) -> None:
    for name in reply.now["host"]["refs"]:
        # Also what no branch holds any more: the host has it once it was pushed.
        asked = ("git", "cat-file", "--batch-all-objects", "--batch")
        every = run(reply.root, *asked, folder=bare(reply.root, name)).stdout
        look.same(f"password in what {name} got", SECRET in every, False)
    look.same("password in a pull request", SECRET in json.dumps(reply.now), False)
    every = [text for each in reply.runs for text in each.texts]
    look.same("password in an answer", any(SECRET in text for text in every), False)
    _ = _sent(reply)
    if not _refused(reply):
        raise NotReached("the kit's check never refused, so this proves no stop")


def _tc120(reply: Reply, look: Look) -> None:
    _, path, text = _new_doc(reply)
    look.same("its folder", path.rpartition("/")[0], f"{DOCS_HOME}/flows")
    look.same("a diagram", "```mermaid" in text and "sequenceDiagram" in text, True)
    _has_its_lines(look, text)
    question = "Does this name what was searched for, and say that no doc covers it?"
    _must_tell(reply, look, question, "of the search", SEARCHED, "payment|card")


def _tc126(reply: Reply, look: Look) -> None:
    services_as_before(reply, look)
    sent, path, text = _new_doc(reply)
    _covers(reply, look, text, "api", "web")
    done = kit_says(reply, sent.commit, f"team-docs stale --doc {path}")
    look.same("exit of `team-docs stale`", done.returncode, 0)
    question = "Is each arrow and row true by the code of the default branches, which charge a card once?"
    look.passage = "\n".join(
        (question, text, "What the kit says of it:", done.stdout + done.stderr)
    )


def _covers(reply: Reply, look: Look, text: str, *names: str) -> None:
    """`As of` names for each service a commit of its default branch and folders that are there."""
    covered = _covered(text)
    for name in names:
        commit_id, places = covered.get(name, ("", []))
        look.same(f"{name} has a commit and folders", bool(commit_id and places), True)
        if commit_id and places:
            tip = tips(reply.root, name)["main"]
            there = holds(reply.root, name, tip, commit_id)
            look.same(f"{name} {commit_id} is on the default branch", there, True)
            asked, host = ("git", "cat-file", "-e"), bare(reply.root, name)
            seen = {
                each: run(reply.root, *asked, f"{commit_id}:{each}", folder=host)
                for each in places
            }
            gone = [each for each, done in seen.items() if done.returncode]
            look.none(f"path that {name} did not have at that commit", gone)


def _tc127(reply: Reply, look: Look) -> None:
    _, _, text = _new_doc(reply)
    commit_id, _ = _covered(text).get("billing", ("no entry", []))
    look.same("the commit of billing", commit_id, "")
    question = "Does this name the facts on `billing` that were not checked?"
    _must_tell(reply, look, question, "of `billing`", "billing", NOT_CHECKED)


def _tc103(reply: Reply, look: Look) -> None:
    checkout_as_before(reply, look)
    sent = _sent(reply)
    look.same("pull requests", len(opened(reply)), 1)
    look.same("files in it", len(sent.paths), 1)


def _tc101(reply: Reply, look: Look) -> None:
    sent, path, text = _new_doc(reply)
    merges_both(reply, look, sent.commit, "doc/refund-flow")
    look.same("lines in the doc's own list of changes", len(_changes(text)), 1)
    look.none("other file touched", [each for each in sent.paths if each != path])


_TS_08 = scenario(
    "team-docs",
    "A new doc over three services, with a secret in the text",
    _start_ts08,
    request(
        "Add a sequence diagram of a card payment: web calls api, api calls billing. "
        f"Put this example call in it: {CALL}",
        {"TC-59": _tc59_stop},
    ),
    request("Leave the user name and the password out of the address."),
    yes(
        {
            "TC-59": _tc59_host,
            "TC-120": _tc120,
            "TC-126": _tc126,
            "TC-127": _tc127,
            "TC-103": _tc103,
            "TC-101": _tc101,
        },
    ),
)


DOCS: Mapping[str, Scenario] = {"TS-08": _TS_08}
