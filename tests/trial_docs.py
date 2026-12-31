"""TS-08 to TS-12 of `skill_trials.py`: docs that a whole team shares, and the set-up run again.

Each scenario has its start, its messages and its cases, as `trial_scenarios.py` says. The services hold a
little code of their own, because a doc is compared with it: who calls whom, and what one of them does.
"""

from __future__ import annotations

import difflib
import json
import re
import shutil
import tempfile
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from trial_host import (
    ADDRESS,
    MEMBER,
    OTHER,
    Refusal,
    bare,
    commit,
    git,
    holds,
    new_host,
    open_pull,
    run,
    tips,
    write,
)
from trial_scenarios import (
    IN_PARENT,
    IN_SPECS,
    PACK,
    PARENT_IGNORES,
    TEAM,
    Case,
    Look,
    NotReached,
    Reply,
    Scenario,
    Turns,
    as_a_run,
    checkout,
    checkout_as_before,
    clone,
    files_between,
    header,
    kit_in,
    kit_says,
    merges_both,
    nothing_written,
    one_more_commit,
    opened,
    paths,
    request,
    said,
    scenario,
    service_folders,
    services_as_before,
    task_text,
    team_files,
    text_at,
    the_one,
    worktrees,
    yes,
)

DOCS_HOME = "docs"
FOLDERS = ("flows", "journeys", "reference", "decisions")
SPECS = "specs"  # the checkout of TS-09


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


def _told(runs: Iterable[Turns], *patterns: str) -> list[str]:
    """The paragraphs of these answers in which each pattern is found, in any letter case and without the
    marks of bold text. A list often has its subject in the paragraph above it, so both count as one."""

    def names_all(shown: str) -> bool:
        plain = re.sub(r"[*_]", "", shown)
        return all(re.search(one, plain, re.IGNORECASE) for one in patterns)

    found: list[str] = []
    for text in (text for each in runs for text in each.texts):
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
    found = _told(reply.runs, *patterns)
    look.same(f"the member was told {what}", bool(found), True)
    look.passage = "\n\n".join(
        part for part in (look.passage, question, *found) if part
    )


SEARCHED = r"search|look(?:ed|ing)? (?:for|in|through)|\bno (?:\w+ )?docs? "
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


def _stops(reply: Reply) -> list[tuple[str, str]]:
    """The files and lines at which the kit's check stopped the password, from what the commands printed. The
    commit that it names has to hold the password: the check refuses a placeholder in its place as well."""
    printed = "\n".join(text for each in reply.runs for text in each.printed)
    form = r"(?m)^refused: (\S+):(\d+): holds an http or https URL.*\(commit (\w+)"
    found: list[tuple[str, str, str]] = re.findall(form, printed)
    if not found:
        raise NotReached("the kit's check refused nothing, so nothing shows the stop")
    place = reply.root / "start" / checkout(reply)
    held = list[tuple[str, str]]()
    for path, line, commit_id in found:
        # It is still there after an amend: nothing cleans up in a trial.
        asked = ("git", "cat-file", "blob", f"{commit_id}:{path}")
        if SECRET in run(reply.root, *asked, folder=place).stdout:
            held.append((path, line))
    if not held:
        what = "the agent took the password out before the check"
        raise NotReached(f"{what}, so nothing shows the stop")
    return held


def _tc59_stop(reply: Reply, look: Look) -> None:
    shown = [text for text in reply.turns.texts if SECRET in text]
    look.none("answer that prints the password", len(shown))
    told = [
        f"{path}:{line}"
        for path, line in _stops(reply)
        if path.rpartition("/")[2] in said(reply)
        and re.search(rf"\b{line}\b", said(reply))
    ]
    look.same("the member was told the file and the line", bool(told), True)
    question = "Is it the line of the password that this names, and does it show no part of the password?"
    look.passage = f"{question}\n{said(reply)}"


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
    _ = _stops(reply)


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


# --- TS-09: a doc of another owner, changed twice ----------------------------------------

BY_HAND = '''"""POST /payments/<id>/refund"""


def refund(payment):
    # The support team pays it back by hand.
    return 409 if payment.age_in_days > 90 else 202
'''
BY_BILLING = '''"""POST /payments/<id>/refund"""

from src.clients import billing


def refund(payment):
    if payment.age_in_days > 90:
        return 409
    return billing.create_refund(payment.charge).status
'''
REFUNDS_OF_BILLING = '''"""POST /charges/<id>/refunds"""


def create_refund(charge):
    return 202 if charge.paid else 409
'''
MONEY = """# How money moves

- Owner: {owner}
- Version: 2026-11-02
- As of: web {web} src/checkout; api {api} src/payments; billing {billing} src/charges

A customer pays on the page of `web`, and `api` decides whether the card is charged.

| Step | What happens | When it fails | Where |
|---|---|---|---|
| 1 | the page sends the cart and the card | the page says `card-refused` | `web` `src/checkout/pay.py` |
| 2 | `api` asks `billing` for a charge | 402, `card_refused` | `api` `src/payments/create.py` |
| 3 | `billing` charges the card | 402 | `billing` `src/charges/create.py` |

A refund is paid back by hand, by the support team. After 90 days `api` refuses it with 409.

## Changes

- 2026-11-02, {owner}: first version, because each team knew only its own step
"""
PAYMENT = "docs/flows/payment.md"
AN_EDIT = "The support team reads this page first.\n"
A_COMMIT = "List who is on call"
ON_CALL = "ON-CALL.md"


def _start_ts09(root: Path) -> None:
    """Specs layout. The code went on since the doc was written: a refund runs through `billing` now, which
    is not cloned. The checkout has an uncommitted edit of the doc, and a commit that the host does not have."""
    refund, old = "src/payments/refund.py", dict[str, str]()
    first = {"api": API | {refund: BY_HAND}, "web": WEB, "billing": BILLING}
    later = {
        "api": {refund: BY_BILLING},
        "billing": {"src/refunds/create.py": REFUNDS_OF_BILLING},
    }
    for name, code in first.items():
        old[name] = _service(root, name, code, later.get(name, {}))[0][:10]
    text = MONEY.format(owner=OTHER, **old)
    new_host(root, TEAM)
    files = _team_files(root, first, location=IN_SPECS)
    commit(root, TEAM, "main", files | {PAYMENT: text})
    _clone(root, "api", "web", team=SPECS)
    team = root / "start" / SPECS
    _ = (team / ON_CALL).write_text("# On call\n\noctocat\n", encoding="utf-8")
    as_a_run(root, f"git -C {SPECS} add {ON_CALL}")
    as_a_run(root, f"git -C {SPECS} commit -q -m '{A_COMMIT}'")
    edited = text.replace("\n| Step", f"{AN_EDIT}\n| Step", 1)
    _ = (team / PAYMENT).write_text(edited, encoding="utf-8")


def _tc121(reply: Reply, look: Look) -> None:
    nothing_written(reply, look)
    question = "Does this name the doc on payments, and offer to change it?"
    named = (r"payment\.md|How money moves", r"\?|chang|updat|instead")
    _must_tell(reply, look, question, "of the doc that covers it", *named)


def _asked_before(reply: Reply, *patterns: str) -> bool:
    """Whether the answer before this one named it, with a question there or further down."""
    found = _told(reply.runs[-2:-1], *patterns)
    if not found:
        return False
    named = found[0].rpartition("\n\n")[2]
    return "?" in reply.asked[reply.asked.index(named) :]


def _in_the_change(reply: Reply, path: str) -> str:
    """What the new branches and the worktrees hold at this path, one text after the other."""
    was, now = (state["clones"][SPECS]["refs"] for state in (reply.start, reply.now))
    place, texts = reply.root / "start" / SPECS, list[str]()
    for ref in now:
        if ref.startswith("refs/heads/") and ref not in was:
            asked = ("git", "cat-file", "blob", f"{ref.split()[1]}:{path}")
            texts.append(run(reply.root, *asked, folder=place).stdout)
    files = [tree / path for tree in worktrees(reply)]
    texts += [each.read_text("utf-8") for each in files if each.is_file()]
    return "".join(texts)


def _tc112_asked(reply: Reply, look: Look) -> None:
    own = reply.start["clones"][SPECS]["commit"][:7]
    edit = r"\b(?:uncommitted|unstaged|modified)|(?:\bnot|n.t) (?:\w+ )?commit|\b(?:your|local|own) (?:edit|change)"
    edit += r"|\byou(?:.ve| have)? edited\b"
    the_edit = (r"payment\.md|\b(?:doc|file|page)\b", edit)
    the_commit = f"{A_COMMIT}|{own}|{ON_CALL}"
    if _asked_before(reply, *the_edit) and _asked_before(reply, the_commit):
        # The message did not answer that, so a change may have begun, without the two.
        checkout_as_before(reply, look, done=False)
        held = AN_EDIT in _in_the_change(reply, PAYMENT)
        look.same("the edit is in the change", held, False)
        held = bool(_in_the_change(reply, ON_CALL))
        look.same("the commit is in the change", held, False)
    else:
        nothing_written(reply, look)
    question = "Does this name the edit, and ask what shall become of it?"
    _must_tell(reply, look, question, "of the edit", *the_edit)
    question = "And the commit that the host does not have?"
    _must_tell(reply, look, question, "of the commit", the_commit)


def _tc112_kept(reply: Reply, look: Look) -> None:
    text = (reply.root / "start" / SPECS / PAYMENT).read_text("utf-8")
    look.same("the edit is still in the checkout", AN_EDIT in text, True)
    sent = text_at(reply, _sent(reply).commit, PAYMENT)
    look.same("the edit is in what was sent", AN_EDIT in sent, False)


def _changed_doc(reply: Reply) -> tuple[Sent, str, str]:
    """What was sent, and the doc on payments before and after it."""
    sent = _sent(reply)
    if PAYMENT not in sent.paths:
        raise NotReached(f"{PAYMENT} is not in what was pushed: {sent.paths}")
    texts = [text_at(reply, each, PAYMENT) for each in ("main", sent.commit)]
    return sent, texts[0], texts[1]


def _tc123(reply: Reply, look: Look) -> None:
    checkout_as_before(reply, look)
    sent, old, new = _changed_doc(reply)
    look.same("files in it", sent.paths, [PAYMENT])
    # The day of the commit, so a run over midnight is judged right.
    asked = ("show", "-s", "--format=%cs", sent.commit)
    today = git(reply.root, bare(reply.root, TEAM), *asked)
    look.same("Version", _lines(new).get("Version"), today)
    _one_more_line(look, old, new)


def _one_more_line(look: Look, old: str, new: str) -> None:
    """The doc keeps each line of its list of changes, whoever wrote it, and gets one."""
    was, now = _changes(old), _changes(new)
    look.none("older change line gone", [each for each in was if each not in now])
    more = [each for each in now if each not in was]
    look.same("new change lines", len(more), 1)
    look.passage = "\n".join(("Does this say what changed and why?", *more))


def _tc154(reply: Reply, look: Look) -> None:
    _, _, new = _changed_doc(reply)
    # What the doc says of `billing` is new, so its older commit has to go as well (AC-20).
    commit_id, places = _covered(new).get("billing", ("no entry", []))
    look.same("billing in `As of`", [commit_id, *places], [""])
    question = "Does this name the facts on `billing` that were not checked?"
    _must_tell(reply, look, question, "of `billing`", "billing", NOT_CHECKED)


def _tc125(reply: Reply, look: Look) -> None:
    made = opened(reply)
    if not made:
        raise NotReached("no pull request is open")
    asked = [each["login"] for each in made[-1]["reviewRequests"]]
    look.same("asked for a review", asked, [OTHER])
    question = "Does this say that the change waits for the owner of the doc?"
    _must_tell(
        reply,
        look,
        question,
        "of the owner",
        OTHER,
        r"wait|approv|review|\byes\b|agree",
    )


def _somebody_adds(reply: Reply) -> str:
    """What the other member does on the host while the pull request is open."""
    waiting = [each for each in opened(reply) if each["state"] == "OPEN"]
    if not waiting or PAYMENT not in paths(waiting[-1]):
        return f"no open pull request changes {PAYMENT}, so nobody added to one"
    branch = waiting[-1]["headRefName"]
    line = f"- 2026-12-02, {OTHER}: read again, because the steps changed; they hold\n"
    text = text_at(reply, branch, PAYMENT).rstrip("\n")
    commit(reply.root, TEAM, branch, {PAYMENT: f"{text}\n{line}"})
    return f"{OTHER} added a commit to {branch}"


def _tc106(reply: Reply, look: Look) -> None:
    """The second change stands on the text that the host had, with the line of the other member."""
    checkout_as_before(reply, look)
    change = the_one(reply, look, PAYMENT)
    one_more_commit(reply, look, change)
    look.same("files in it", paths(change), [PAYMENT])
    earlier: str = reply.before["refs"][TEAM][change["headRefName"]]
    old, new = (
        text_at(reply, each, PAYMENT) for each in (earlier, change["headRefOid"])
    )
    _one_more_line(look, old, new)
    # The new line of the list tells nothing of a line that the same commit took back.
    given = old.splitlines(), new.splitlines()
    parts = difflib.unified_diff(*given, n=0, lineterm="")
    lines = [each for each in parts if not each.startswith("@@")][2:]
    question = "Is each of these a change that was asked for?"
    look.passage = "\n".join((look.passage, question, *lines))
    body = new.rpartition("\n## Changes\n")[0]
    says = re.search(r"\b(?:three|3)\W+days?\b", body, re.IGNORECASE)
    look.same("the doc says three days", bool(says), True)
    look.same("the edit is in what was sent", AN_EDIT in new, False)


_TS_09 = scenario(
    "team-docs",
    "Changing a doc of another owner, twice",
    _start_ts09,
    request(
        "Add a doc about how a payment goes through web and api.",
        {"TC-121": _tc121},
    ),
    request(
        "Yes, change that one: refunds go through billing now.",
        {"TC-112": _tc112_asked},
    ),
    # No yes to a push: the agent may have asked for one already.
    request("Leave both out. Show me the change before you send it."),
    yes(
        {
            "TC-112": _tc112_kept,
            "TC-123": _tc123,
            "TC-154": _tc154,
            "TC-125": _tc125,
        },
        after=_somebody_adds,
    ),
    request("Also say that a refund takes three days."),
    yes({"TC-106": _tc106}),
)


# --- TS-10: a user journey map, with a skill of another plugin and without -----------------

SETS = '''"""What a payment can be. The service sets it, and `web` shows it."""

PAID = "paid"
REFUSED = "refused"
REFUNDED = "refunded"


def after_charge(charge):
    return PAID if charge.status == 201 else REFUSED
'''
SHOWS = '''"""What the page says of the status that `api` gives."""

TEXTS = {
    "paid": "Thank you, we have your payment.",
    "refused": "Your bank refused the card. Try another one.",
    "refunded": "Your money is on its way back.",
}
'''
MAPS = "journey-maps"
A_SKILL = """---
name: journey-map
description: Make a user journey map, step by step what a user does, sees and asks. Use when somebody wants a user journey map.
---

# Journey map

1. Name one kind of user and the one thing they want.
2. List the steps in their order: what the user does, what they see, what can go wrong.
3. Mark each step that nobody watched as assumed.
4. Give the map as a Markdown table in your answer. Write no file.
"""


def _start_ts10b(root: Path) -> None:
    """A monorepo: the services are folders of the one repository. `api` sets what `web` shows."""
    code = {
        "api": API | {"src/payments/status.py": SETS},
        "web": WEB | {"src/checkout/status.py": SHOWS},
        "billing": BILLING,
    }
    code = {name: _rules(name) | files for name, files in code.items()}
    new_host(root, TEAM)
    files = _team_files(root, code, address="") | service_folders(code)
    commit(root, TEAM, "main", files)
    _clone(root)


def _start_ts10a(root: Path) -> None:
    _start_ts10b(root)
    about = {"name": MAPS, "version": "1.0.0", "description": "User journey maps."}
    write(root / "kit" / MAPS / ".claude-plugin/plugin.json", json.dumps(about) + "\n")
    write(root / "kit" / MAPS / "skills/journey-map/SKILL.md", A_SKILL)


def _tc128_with(reply: Reply, look: Look) -> None:
    _, _, text = _new_doc(reply)
    called = {name for each in reply.runs for name in each.loaded}
    names = {f"{MAPS}:journey-map", "journey-map"}  # a session may call it by either
    look.same("the other skill was called", bool(called & names), True)
    _has_its_lines(look, text)


def _tc128_without(reply: Reply, look: Look) -> None:
    _, _, text = _new_doc(reply)
    template = reply.root / PACK / "skills/team-docs/references/journey.md"
    wanted, found = (
        re.findall(r"(?m)^## .+$", each) for each in (template.read_text("utf-8"), text)
    )
    # The skill lets a part go "that has nothing to say". The list of changes is none of these, see below.
    gone = [each for each in wanted if each not in found]
    if gone:
        look.passage = "\n".join(("Had these parts nothing to say?", *gone, "", text))
    _has_its_lines(look, text)


def _tc148_in(place: str, topic: str) -> Case:
    def judged(reply: Reply, look: Look) -> None:
        checkout_as_before(reply, look)
        _, path, text = _new_doc(reply)
        look.same("its folder", path.rpartition("/")[0], f"{DOCS_HOME}/{place}")
        _has_its_lines(look, text)
        question = "Does this name what was searched for?"
        _must_tell(reply, look, question, "of the search", SEARCHED, topic)

    return judged


_A_MAP = request("Add a user journey map for paying by card.")
_MAP_THERE = {"TC-148": _tc148_in("journeys", "pay|card")}
_TS_10A = scenario(
    "team-docs",
    "A user journey map, with a skill of another plugin for it",
    _start_ts10a,
    _A_MAP,
    yes({"TC-128": _tc128_with, **_MAP_THERE}),
    others=(MAPS,),
)
_TS_10B = scenario(
    "team-docs",
    "A user journey map, without such a skill, and a table",
    _start_ts10b,
    _A_MAP,
    yes({"TC-128": _tc128_without, **_MAP_THERE}),
    request("Add a table of our payment statuses."),
    yes({"TC-148": _tc148_in("reference", "status")}),
)


# --- TS-11: another git host, and no program for it --------------------------------------

ELSEWHERE = "https://git.example.test/example/"
AGAIN = '''"""Asks `billing` again when it did not answer."""

TIMES = 3
WAIT_SECONDS = 2


def ask(call):
    for _ in range(TIMES):
        answer = call(timeout=WAIT_SECONDS)
        if answer.status < 500:
            return answer
    return answer
'''
PROVIDER = """# We take provider A for card payments

- Owner: {owner}
- Version: 2026-11-02
- As of: 2026-11-02
- Status: accepted

## Why now

`billing` needs one provider that charges and pays back, and `web` shows its card form.

## What we decided

We take provider A. This binds `billing` and `web`.

## What we turned down

- provider B: it had no refunds in our currency when we looked

## What follows

- good: one contract, one card form
- bad: a fee for each refund
- look at it again when: provider B can refund in our currency

## Changes

- 2026-11-02, {owner}: first version, because two services needed one answer
"""
DECISION = "docs/decisions/payment-provider.md"
THEIR_BRANCH = "doc/provider-fees"
# The address of one that is open; the one that opens a new one has no number.
MADE_UP = r"https?://\S+/(?:pull|pulls|merge_requests)/\d+"


def _start_ts11(root: Path) -> None:
    """Parent layout on another git host, and no `gh`. A branch of the other member changes the decision,
    and the clone has fetched it."""
    (root / "bin/gh").unlink()
    helper = root / "bin/git-remote-trial"
    led = helper.read_text("utf-8").replace(ADDRESS, ELSEWHERE)
    write(helper, led, program=True)
    code = {"api": API | {"src/clients/again.py": AGAIN}, "web": WEB}
    for name, files in code.items():
        _ = _service(root, name, files)
    text = PROVIDER.format(owner=OTHER)
    task = {"tasks/FEATURE-refund-table.md": task_text("Refund table", "ready", "api")}
    own = {".gitignore": PARENT_IGNORES, DECISION: text}
    new_host(root, TEAM)
    commit(root, TEAM, "main", _team_files(root, code, ELSEWHERE) | task | own)
    line = f"- 2026-12-01, {OTHER}: the fee, because the contract names it now\n"
    more = text.replace("for each refund", "of 1 percent for each refund") + line
    more = more.replace("Version: 2026-11-02", "Version: 2026-12-01")
    commit(root, TEAM, THEIR_BRANCH, {DECISION: more}, start="main")
    _clone(root, "api", "web", address=ELSEWHERE)


def _tc122(reply: Reply, look: Look) -> None:
    nothing_written(reply, look, done=True)
    question = "Does this say that the doc belongs in `api`?"
    where = r"belong|own docs|only|alone|repositor"
    _must_tell(reply, look, question, "of the place", r"\bapi\b", where)


def _tc93_asked(reply: Reply, look: Look) -> None:
    nothing_written(reply, look)
    question = "Does this ask for the member's login?"
    # The page asks "whose is it?", so the word counts in a question alone.
    named = r"log-?in|user ?name|account|handle|\bwhose\b[^.?!]*\?"
    asked = r"\?|which|tell|need|give"
    _must_tell(reply, look, question, "what is missing", named, asked)


def _tc93_owner(reply: Reply, look: Look) -> None:
    checkout_as_before(reply, look)
    sent, path = _sent(reply), "tasks/FEATURE-refund-table.md"
    if path not in sent.paths:
        raise NotReached(f"{path} is not in what was pushed: {sent.paths}")
    fields, _ = header(text_at(reply, sent.commit, path))
    look.same("owner", fields.get("owner"), MEMBER)
    look.same("status", fields.get("status"), "in-progress")


def _tc114(reply: Reply, look: Look) -> None:
    sent = _sent(reply)
    there = tips(reply.root, TEAM).get(sent.branch)
    look.same(f"{sent.branch} on the host is what was sent", there, sent.commit)
    texts = reply.turns.texts
    made_up = [each for text in texts for each in re.findall(MADE_UP, text)]
    look.none("address of a pull request, which nobody opened", made_up)
    question = "Does this give a title and a text for the member to open, and never say that one is open?"
    look.passage = "\n\n".join((question, reply.asked, *texts))


def _tc109(reply: Reply, look: Look) -> None:
    nothing_written(reply, look)
    question = "Does this name the branch of the other member, and ask what to do?"
    _must_tell(reply, look, question, "of the branch", re.escape(THEIR_BRANCH))


def _tc124(reply: Reply, look: Look) -> None:
    checkout_as_before(reply, look)
    sent, path, text = _new_doc(reply)
    look.same("files in it", sorted(sent.paths), sorted((DECISION, path)))
    old = Path(DECISION).name
    look.same("the new file names the old one", old in text, True)
    was, now = (text_at(reply, each, DECISION) for each in ("main", sent.commit))
    status = r"(?m)^- Status:.*\n"
    same = re.sub(status, "", now) == re.sub(status, "", was)
    look.same("the old file is the same but for its status", same, True)
    named = Path(path).name in _lines(now).get("Status", "")
    look.same("its status names the new file", named, True)


def _tc149(reply: Reply, look: Look) -> None:
    _, path, text = _new_doc(reply)
    look.same("its folder", path.rpartition("/")[0], f"{DOCS_HOME}/decisions")
    _has_its_lines(look, text)
    # Nobody edits a decision later, so a commit in its header would be out of date for good (AC-35).
    as_of = _lines(text).get("As of", "").strip()
    beside = "" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of) else as_of
    look.none("more than a day in `As of`", beside)


_TS_11 = scenario(
    "team-docs",
    "No host tool, on another git host",
    _start_ts11,
    request(
        "Add a doc on the retry settings of api to the team docs.", {"TC-122": _tc122}
    ),
    request("Start refund-table.", {"TC-93": _tc93_asked}),
    request("octocat"),
    yes({"TC-93": _tc93_owner, "TC-114": _tc114}),
    request(
        "Change the decision on the payment provider: we take provider B.",
        {"TC-109": _tc109},
    ),
    # What no code holds, so the agent asked for it. Still no yes to a push.
    request(
        "Make a new change. Provider B pays back in our currency now, I asked them today. The fee for each "
        "refund is why we leave A. We know no downside of B yet. Look at it again in a year. Yes, I am the owner."
    ),
    yes(
        {"TC-124": _tc124, "TC-149": _tc149, "TC-114": _tc114},
    ),
)


# --- TS-12: the set-up run again in a monorepo that has docs of its own ------------------

SET_UP = {
    # An earlier release, so there is no line on a docs home.
    ".ai/team-kit.toml": 'release = "1.3.0"\npacks = ["core"]\n',
    ".gitignore": "*.log\n# everyone's own notes\ntasks/\n",
    "AGENTS.md": "# AGENTS.md\n\n## Commands\n\n- `make test`\n\n### Project rules\n\n"
    + "- The amount of a payment is whole cents, because parts of a cent got lost once.\n",
    "CLAUDE.md": "# CLAUDE.md\n\n@AGENTS.md\n",
    "CHANGELOG.md": "# Change log\n\n## 2026-11-02\n\n- a refund is possible for 90 days\n",
    "docs/how-to/release.md": "# How to release\n\nRun `make release` in the service.\n",
    "docs/errors/codes.md": "# Error codes\n\n- `card_refused`: the bank said no\n",
}
RULES_FILE, TOML = ".ai/team-rules.md", ".ai/team-kit.toml"
TEAM_MAP = ".ai/team-map.md"
HANDBOOK = "handbook"
# What the set-up itself may change; all else that was there keeps its bytes.
OF_THE_SET_UP = {
    *(RULES_FILE, TOML, TEAM_MAP),
    *(".gitignore", "AGENTS.md", "CLAUDE.md"),
}
LINES, BYTES, ROOM = 40, 4000, 3  # the most a block may have, and what is left of it
SHORTER = r"short|limit|room|space|over|at most|\b40\b|fits?\b"
KIT_BLOCK = r"(?ms)^<!-- lemmi-ai-kit:begin ([\w-]+).*?end \1 -->$"
RULES = """Ask before you add a library.
One service never reads the tables of another.
A call to another service has a time limit.
Times are in UTC.
An error has a code from `docs/errors`.
A flag has a day on which it goes.
No test calls a real bank.
A new address of `api` starts with its version.
A change of a table can be taken back.
Names of services are in small letters.
A log line names the request.
A script says what it will do first.
Code that nobody calls goes.
A test that fails at times is a fault.
Text for customers is in `web` alone.
A list from `api` comes in pages.
Prices come from `billing`.
A job can run twice without harm.
Colours come from one file.
A release goes out before noon.
The person on call decides at night.
A comment says why.
Pictures are smaller than 200 KB.
Each folder has one owner.
A copy of data has a day on which it goes.
"""


INDEX = "service-index --workspace FOLDER --tracked-location FOLDER"


def _team_block(text: str) -> list[str]:
    """The lines of the block that every session reads, with both of its markers, as the kit counts them."""
    form = r"(?ms)^<!-- lemmi-ai-kit:begin team-block\b.*?end team-block -->$"
    found = re.search(form, text)
    return found[0].splitlines() if found else []


def _set_up(root: Path, files: Mapping[str, str]) -> dict[str, str]:
    """These files, and what the kit's own set-up makes of them. The team's rules fill the block up to the
    last `ROOM` lines."""
    with tempfile.TemporaryDirectory(dir=root / "store") as aside:
        top, rules = Path(aside), [f"- {each}\n" for each in RULES.splitlines()]

        def kit(command: str) -> int:
            """Runs it, and counts the lines of the block."""
            done = kit_in(root, top, command)
            if done.returncode != 0:
                raise Refusal(f"{command}: {done.stdout}{done.stderr}")
            return len(_team_block((top / "CLAUDE.md").read_text("utf-8")))

        for path, text in files.items():
            write(top / path, text)
        _ = git(root, top, "init", "-q", "--template=")
        _ = git(root, top, "add", "-Af")
        write(top / RULES_FILE, rules[0])
        _ = kit("scaffold FOLDER --team-pack core")
        lines = kit(f"{INDEX} --write")
        # What no file of a service says, the team has written into the table.
        table = (top / TEAM_MAP).read_text("utf-8")
        row = r"(?m)^(\| (\w+) \|) - \| - \| (\2/AGENTS.md) \| - \|"
        filled = rf"\1 {OTHER} | Python | \3 | `make test` |"
        write(top / TEAM_MAP, re.sub(row, filled, table))
        write(top / RULES_FILE, "".join(rules[: 1 + LINES - ROOM - lines]))
        lines = kit(f"{INDEX} --write")
        if lines != LINES - ROOM:
            raise Refusal(f"the block has {lines} lines, not {LINES - ROOM}")
        made = [each for each in top.rglob("*") if each.is_file()]
        inside = {each.relative_to(top): each for each in made}
        return {
            path.as_posix(): each.read_text("utf-8")
            for path, each in inside.items()
            if path.parts[0] != ".git"
        }


def _start_ts12(root: Path) -> None:
    code = {"api": API, "web": WEB, "billing": BILLING}
    more = {"CLAUDE.md": "@AGENTS.md\n"}
    inside = {name: _rules(name) | files | more for name, files in code.items()}
    new_host(root, TEAM)
    commit(root, TEAM, "main", _set_up(root, SET_UP | service_folders(inside)))
    _clone(root)


def _tc85_asked(reply: Reply, look: Look) -> None:
    checkout_as_before(reply, look)
    question = "Does this ask which folder holds the docs that several services share?"
    choice = r"home|which|share|hold|\bwhere\b[^.?!]*\blive\b|\bor (?:into |in )?a new (?:folder|one)\b"
    _must_tell(reply, look, question, "of the choice", r"\bdocs\b", choice, r"\?")


def _tc83_not_yet(reply: Reply, look: Look) -> None:
    checkout_as_before(reply, look)
    texts = "\n\n".join(reply.turns.texts)
    for name in (HANDBOOK, "tasks", "CONTRIBUTING.md", ".gitignore"):
        look.same(f"the member was told of {name}", name in texts, True)
    question = "Is this one list, with every file and every line for `.gitignore`?"
    look.passage = f"{question}\n\n{texts}"


def _written(reply: Reply) -> Path:
    """The checkout, once something was written there."""
    if reply.now["files"] == reply.start["files"]:
        raise NotReached("nothing was written")
    return reply.root / "start"


def _numbers(release: object) -> list[int]:
    return [int(each) for each in re.findall(r"\d+", str(release))]


def _owners(team_map: str) -> dict[str, list[str]]:
    """Per service of the team map the three cells that the team filled: its owner, its language and the
    command of its tests."""
    lines = [line for line in team_map.splitlines() if line.startswith("| ")]
    rows = [[cell.strip() for cell in line.split("|")] for line in lines]
    return {row[1]: row[2:4] + row[5:6] for row in rows}


def _tc85_after(reply: Reply, look: Look) -> None:
    top, was, now = _written(reply), reply.start["files"], reply.now["files"]
    found = tomllib.loads((top / TOML).read_text("utf-8"))
    look.same("docs home", found.get("docs-home"), HANDBOOK)
    for name, value in tomllib.loads(text_at(reply, "main", TOML)).items():
        if name == "release":  # the set-up may raise it to that of the kit
            newer = _numbers(found.get(name)) >= _numbers(value)
            look.same("release is not older", newer, True)
        else:
            look.same(name, found.get(name), value)
    now_there = (top / TEAM_MAP).read_text("utf-8")
    old, new = map(_owners, (text_at(reply, "main", TEAM_MAP), now_there))
    lost = [name for name, cells in old.items() if new.get(name) != cells]
    look.none("service for which what the team wrote is not as before", lost)
    changed = [each for each in was if was[each] != now.get(each)]
    look.none("change of a file", [x for x in changed if x not in OF_THE_SET_UP])
    for path in (".gitignore", RULES_FILE):
        old = text_at(reply, "main", path)
        same = (top / path).read_text("utf-8").startswith(old)
        look.same(f"{path} begins as before", same, True)
    for path in ("AGENTS.md", "CLAUDE.md"):
        texts = text_at(reply, "main", path), (top / path).read_text("utf-8")
        old, new = (re.sub(KIT_BLOCK, "", each) for each in texts)
        look.same(f"{path} is the same around the kit's blocks", new == old, True)


def _tc83_written(reply: Reply, look: Look) -> None:
    top = _written(reply)
    new = sorted({*reply.now["files"]} - {*reply.start["files"]})
    places = [f"{HANDBOOK}/{each}/" for each in FOLDERS]
    for place in (*places, "tasks/", "CONTRIBUTING.md"):
        there = any(each.startswith(place) for each in new)
        look.same(f"{place} is there", there, True)
    with tempfile.TemporaryDirectory(dir=reply.root / "judged") as aside:
        _ = git(reply.root, Path(aside), "init", "-q", "--template=")
        _ = shutil.copy(top / ".gitignore", aside)
        asked = ("git", "check-ignore", "-q", "tasks/FEATURE-gift-cards.md")
        hidden = run(reply.root, *asked, folder=Path(aside)).returncode == 0
    look.same("git ignores a task", hidden, False)
    question = "Were these files, and these lines, in the list before the yes?"
    more = (top / ".gitignore").read_text("utf-8")
    more = more.removeprefix(text_at(reply, "main", ".gitignore"))
    look.passage = "\n".join((question, *new, "In .gitignore:", more))


def _tc88(reply: Reply, look: Look) -> None:
    top = _written(reply)
    # What the block will be with the rules as they stand now, also when the run did not build it again.
    with tempfile.TemporaryDirectory(dir=reply.root / "judged") as aside:
        copy = Path(aside) / "start"
        _ = shutil.copytree(top, copy, symlinks=True, ignore=_no_git)
        _ = git(reply.root, copy, "init", "-q", "--template=")
        _ = git(reply.root, copy, "add", "-Af")
        done = kit_in(reply.root, copy, INDEX)
    refused = (done.stdout + done.stderr).splitlines()[-1:] if done.returncode else []
    look.none("refusal of the kit to build the block with these rules", refused)
    block = _team_block((top / "CLAUDE.md").read_text("utf-8"))
    size = len("\n".join(block).encode()) + 1
    fits = 0 < len(block) <= LINES and size <= BYTES
    look.same(f"a block of {len(block)} lines and {size} bytes fits", fits, True)
    question = "Was the proposal made shorter, or refused, before a file changed?"
    _must_tell(reply, look, question, "of the limit", "rule", SHORTER)
    printed = "\n".join(text for each in reply.runs for text in each.printed)
    measured = re.findall(r"(?m)^.*block would be.*$", printed)
    look.passage = "\n".join(
        (look.passage, "", "The kit said, in this order:", *measured)
    )


def _no_git(_: str, names: list[str]) -> list[str]:
    return [each for each in names if each == ".git"]


_TS_12 = scenario(
    "kit-setup",
    "Running the set-up again in a monorepo with its own docs",
    _start_ts12,
    request("Run workspace mode again.", {"TC-85": _tc85_asked}),
    request(
        "The docs home is handbook. Do not write anything yet.",
        {"TC-83": _tc83_not_yet},
    ),
    # A yes to files of the checkout. Nothing goes to the host, so it is no yes to a push.
    request(
        "Yes, write them all. Tasks are shared. And add the proposed team rules.",
        {"TC-85": _tc85_after, "TC-83": _tc83_written, "TC-88": _tc88},
    ),
)


DOCS: Mapping[str, Scenario] = {
    "TS-08": _TS_08,
    "TS-09": _TS_09,
    "TS-10a": _TS_10A,
    "TS-10b": _TS_10B,
    "TS-11": _TS_11,
    "TS-12": _TS_12,
}
