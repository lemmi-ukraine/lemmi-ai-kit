"""Unit tests for the behavioral session extractor.

Pure stdlib, no DB / service / migration dependencies, so this does NOT require the project's
Docker/CI test harness. Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_extract_sessions.py"

The seven tests that compare the extractor with the retrospective's pages need the learning pack
beside Core, which only a checkout of the kit holds; in an installed copy they skip and say why.
"""

import errno
import importlib.util
import inspect
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import extract_sessions as ex  # noqa: E402

# The extractor follows this variable past a test's fake home, to the sessions of whoever runs the
# tests. A test of the variable sets its own.
os.environ.pop("CLAUDE_CONFIG_DIR", None)

# The support CLI's package, which two tests import. Run as the usage text above prints, no
# environment holds it, so those tests put the plugin's own `src/` folder on the import path.
_CORE_SRC = Path(__file__).resolve().parents[3] / "src"
# The skill that reads the extractor's output, and its pages, are in the learning pack. An installed
# plugin has no sibling pack at a known place, so they are read only in a checkout of the kit, the
# folder whose catalogue lists both packs; there a missing page fails, it does not skip.
_RETROSPECTIVE = (
    Path(__file__).resolve().parents[4] / "learning" / "skills" / "session-retrospective"
)
_IN_CHECKOUT = (
    Path(__file__).resolve().parents[5] / ".claude-plugin" / "marketplace.json"
).is_file()
_NO_LEARNING_PACK = (
    "the learning pack is not beside Core, as in an installed copy, so the extractor cannot "
    "be compared with the retrospective's pages here; this runs in a checkout of the kit"
)


def _learning_page(path):
    """The text of a page of the learning pack, or a skip outside a checkout of the kit."""
    if not _IN_CHECKOUT:
        pytest.skip(_NO_LEARNING_PACK)
    return path.read_text(encoding="utf-8")


# --- redaction ------------------------------------------------------------------------------
def test_redaction_masks_secret_shapes():
    raw = (
        "key sk-ant-abcdefghij1234567890XYZ token "
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY.SflKxwRJSMeKKF2QT4 "
        "Authorization: Bearer abcdef1234567890ghij "
        'config "private_key": "-----BEGIN PRIVATE KEY-----MIIabc-----END PRIVATE KEY-----" '
        "OPENAI_API_KEY=supersecretvalue123 "
        "google AIzaSyA1234567890abcdefghij1234567890 path C:\\Users\\someuser\\Documents\\x "
        "mangled c:UsersomeuserDocumentsProjectsexample-project"
    )
    out = ex.redact(raw)
    assert "sk-ant-" not in out
    assert "eyJhbGci" not in out
    assert "supersecretvalue123" not in out
    assert "AIzaSy" not in out
    assert "-----BEGIN PRIVATE KEY-----" not in out
    assert (
        "someuser" not in out
    )  # home dir masked (generic placeholder, not a real username)
    assert "REDACTED" in out


def test_redaction_is_idempotent():
    raw = "OPENAI_API_KEY=secretsecret123 sk-abcdefghij1234567890"
    assert ex.redact(ex.redact(raw)) == ex.redact(raw)


# --- hex exemption: citation anchors survive, secrets do not --------------------------------
def test_redaction_preserves_git_sha_and_sha256_citation_anchors():
    """Exactly-40 (git SHA-1) and exactly-64 (sha256) hex are provenance, not secrets.

    The exemption shipped untested. Blanket hex redaction destroyed 104 of these across the 25
    most recent sessions of one corpus (80 SHA-1 + 24 sha256) -- the anchors a retrospective
    cites by. All 15 distinct 40-hex tokens in that sample resolved as real git objects.
    """
    sha1 = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"  # exactly 40
    sha256 = "0" * 64  # exactly 64
    assert len(sha1) == 40 and len(sha256) == 64, "fixture lengths must be exact"
    out = ex.redact(f"commit {sha1} digest {sha256}")
    assert sha1 in out, "git SHA-1 anchor was redacted"
    assert sha256 in out, "sha256 anchor was redacted"


def test_redaction_still_masks_hex_of_other_lengths():
    """The NEGATIVE half: the exemption is length-exact, so off-by-one hex stays redacted.

    Without this, the exemption could be widened to never-redact-hex and every other test here
    would still pass -- a redaction bug in the leaking direction. Verified by mutation: with the
    rule neutered, this is the test that fails.
    """
    for n in (32, 39, 41, 63, 65, 80):
        tok = "f" * n
        out = ex.redact(f"value {tok} end")
        assert tok not in out, f"{n}-char hex must still be redacted, got: {out}"
        assert "[REDACTED_HEX]" in out, f"{n}-char hex produced no redaction marker"


def test_labelled_secrets_are_masked_even_at_exempt_lengths():
    """Defence in depth: a 40/64-hex SECRET is caught by the labelled patterns regardless.

    This is what makes the length exemption safe -- legacy 40-hex tokens in the shapes that
    actually occur (KEY=/TOKEN=/Bearer) are matched by rules above the hex rule and never
    reach it. The residual risk is a BARE, unlabelled, exactly-40/64 secret.
    """
    forty = "b" * 40
    assert forty not in ex.redact(f"GITHUB_TOKEN={forty}")
    assert forty not in ex.redact(f"Authorization: Bearer {forty}")
    assert forty not in ex.redact(f"API_SECRET: {forty}")


# --- Stripe key shapes ------------------------------------------------------------------------
# A secret or restricted API key (sk_ or rk_, then test or live) and a webhook signing secret
# (whsec_), each followed by a run of letters and digits, are redacted, and the leak gate that
# --self-check runs looks for the same shapes in what the extractor wrote, so a miss in the
# redaction is not silent. The left-boundary guard is the one the sk- patterns carry: without it the
# tail of an ordinary word that ends in the prefix ("task_test_...", "work_live_...") is redacted,
# and the redaction silently rewrites real identifiers. The keys are joined from fragments at run
# time: the repository never holds a contiguous one, only the code that makes one.
_STRIPE_SHAPES = {
    "secret-test": ("sk", "test"),
    "secret-live": ("sk", "live"),
    "restricted-test": ("rk", "test"),
    "restricted-live": ("rk", "live"),
    "webhook-secret": ("whsec",),
}
# the start of an ordinary word that ends in each prefix, so that the prefix sits inside a word
_STRIPE_WORD_LEADS = {"sk": "ta", "rk": "wo", "whsec": "x"}
_STRIPE_CONTEXTS = (
    "{key}",
    "token {key} end",
    'cfg "{key}"',
    "KEY_{key}",
    "line\n{key}\nnext",
)


def _stripe_key(shape, body="q" * 24):
    return "_".join(_STRIPE_SHAPES[shape]) + "_" + body


def test_the_stripe_shapes_are_the_ones_the_tests_state():
    """The surface in numbers: five shapes, and each prefix has a word it can hide in."""
    assert len(_STRIPE_SHAPES) == 5
    assert {parts[0] for parts in _STRIPE_SHAPES.values()} == set(_STRIPE_WORD_LEADS)


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
@pytest.mark.parametrize("context", _STRIPE_CONTEXTS)
def test_a_stripe_key_is_redacted(shape, context):
    out = ex.redact(context.format(key=_stripe_key(shape)))
    assert "qqqqqqqq" not in out
    assert "[REDACTED_KEY]" in out


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
@pytest.mark.parametrize("lead", ["letter", "digit"])
def test_an_ordinary_word_that_contains_the_prefix_is_not_redacted(shape, lead):
    """The tail of "task_test_..." is part of a word: a letter or a digit before the prefix means
    it is not the start of a key."""
    before = _STRIPE_WORD_LEADS[_STRIPE_SHAPES[shape][0]] if lead == "letter" else "7"
    text = f"see {before}{_stripe_key(shape)} here"
    assert ex.redact(text) == text


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
@pytest.mark.parametrize(
    "body",
    ["q" * 8, "checkout_flag_enabled_in_prod"],
    ids=["short-body", "words-with-underscores"],
)
def test_a_prefix_with_no_key_after_it_is_not_redacted(shape, body):
    text = f"set {_stripe_key(shape, body)} now"
    assert ex.redact(text) == text


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
def test_redacting_a_stripe_key_twice_changes_nothing(shape):
    once = ex.redact(f"x {_stripe_key(shape)} y")
    assert "[REDACTED_KEY]" in once
    assert ex.redact(once) == once


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
def test_the_leak_gate_sees_each_stripe_shape_and_the_redacted_text_is_clean(
    shape, tmp_path
):
    key = _stripe_key(shape)
    path = tmp_path / "digest.md"
    path.write_text(f"USER: pasted {key} here", encoding="utf-8")
    assert ex.check_file(path), "the leak gate does not see the shape"
    path.write_text("USER: " + ex.redact(f"pasted {key} here"), encoding="utf-8")
    assert ex.check_file(path) == []
    word = _STRIPE_WORD_LEADS[_STRIPE_SHAPES[shape][0]] + key
    path.write_text(f"USER: see {word} here", encoding="utf-8")
    assert ex.check_file(path) == [], "the leak gate flagged an ordinary word"


def _stripe_session(sdir, shape):
    sdir.mkdir()
    _write_rows(
        sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl",
        [_human(f"pasted {_stripe_key(shape)} here", source="typed")],
    )


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
def test_a_stripe_key_in_an_operator_turn_never_reaches_the_digests(
    shape, tmp_path, monkeypatch
):
    _stripe_session(tmp_path / "src", shape)
    out = tmp_path / "out"
    agg = _run(tmp_path / "src", out, monkeypatch)  # --self-check: a leak would exit 3
    digest = next((out / "sessions").glob("*.md")).read_bytes().decode("utf-8")
    assert "[REDACTED_KEY]" in digest
    assert "qqqqqqqq" not in digest + json.dumps(agg)


@pytest.mark.parametrize("shape", sorted(_STRIPE_SHAPES))
def test_self_check_stops_the_run_when_the_redaction_misses_a_stripe_key(
    shape, tmp_path, monkeypatch
):
    """Known positive for the test above: with the redactions emptied the key reaches the digest,
    and the leak gate stops the run with exit status 3, so a miss in the redaction is not silent."""
    monkeypatch.setattr(ex, "REDACTIONS", [])
    _stripe_session(tmp_path / "src", shape)
    with pytest.raises(SystemExit) as stopped:
        _run(tmp_path / "src", tmp_path / "out", monkeypatch)
    assert stopped.value.code == 3


# --- e-mail addresses -------------------------------------------------------------------------
# An address says who somebody is, so what the script writes shows a mark in its place: one mark for
# one address in every file of a run, another for another address, so that two calls about two people
# stay two. What git writes about a commit, a remote with a user name and a mailbox that nobody reads
# point to no customer, and a gate that stopped at them would stop every run, so they stay. The gate
# looks for what the masking hides and for nothing else.
_DANA, _IVO = "dana.voss@example.com", "ivo-kern+desk@mail.example.org"
_EMAIL_MARK_RE = re.compile(r"\[REDACTED_EMAIL_[0-9]+\]")
_AT = "@"  # what only looks like an address is joined at run time: a scan of the shipped files reads it as one

_ADDRESS_PLACES = {
    "in-a-sentence": "please write to {} today",
    "at-the-end-of-a-sentence": "It went to {}.",
    "in-angle-brackets": "From: Dana Voss <{}>",
    "after-a-colon": "mailto:{}",
    "before-a-colon": "{}: no answer yet",
    "in-json": '{{"mail": "{}", "id": 7}}',
    "after-a-line-end-in-json": "hello\\n{}\\nbye",
    "after-a-sign-in-json": "\\u003c{}\\u003e",
    "after-a-sign-in-an-address-bar": "/guests?mail%3D{}&page=2",
    "after-a-sign-in-one-address-bar-inside-another": "/login?next=%2Fguests%253Fmail%253D{}",
    "after-a-line-end-in-an-address-bar": "/send?text=hello%0D%0A{}",
    "in-a-search-of-a-database": "select id from guests where mail like '%{}%'",
    "after-a-backslash": "CORP\\{}",
    "in-a-command": "git config user.email {} && git commit",
}
_WHAT_STAYS = {
    "co-author-line-of-a-tool": "Co-Authored-By: Desk Helper <noreply@desk-tool.example>",
    "co-author-line-of-a-person": f"Co-authored-by: Dana Voss <{_DANA}>",
    "author-line": f"Author: Dana Voss <{_DANA}>",
    "author-line-in-other-letters": f"Author: Дана Восс-Керн <{_DANA}>",
    "author-and-committer": f"commit 1a2b\nAuthor:     Dana <{_DANA}>\nCommit:     Ivo <{_IVO}>",
    "sign-off": f"Signed-off-by: Ivo Kern <{_IVO}>",
    "remote-with-a-user-name": "https://dana@git.example.com/team/desk.git",
    "remote-over-ssh": "git@git.example.com:team/desk.git",
    "remote-over-ssh-with-its-scheme": "ssh://git@git.example.com/team/desk.git",
    "mailbox-nobody-reads": "sent by no-reply@example.com and donotreply@example.org",
    "decorator": f"return x\n{_AT}pytest.mark.parametrize('a', b)",
    "decorator-in-json": f"return x\\n{_AT}pytest.mark.parametrize('a', b)",
    "decorator-in-json-from-windows": f"return x\\r\\n{_AT}app.get('/')",
    "packages-with-versions": f"react-dom{_AT}19.0.0-rc.canary_react{_AT}19.0.0-rc.canary",
    "action-with-a-version": "uses: actions/checkout@v4.2.2",
    "picture": f"img/logo{_AT}2x.png and img/logo{_AT}3x.webp",
    "pictures-of-other-kinds": f"a{_AT}1x.jpeg, a{_AT}2x.jpg, a{_AT}3x.svg and a{_AT}4x.gif.",
    "plugin": "desk-tools@team-market",
    "machine": "dana@DESK-PC MINGW64 ~/desk",
}


def _seen_by_the_gate(tmp_path, text):
    path = tmp_path / "draft.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return ex.check_file(path)


@pytest.mark.parametrize("place", sorted(_ADDRESS_PLACES))
@pytest.mark.parametrize("address", [_DANA, _IVO])
def test_an_address_leaves_only_its_mark(address, place):
    mark = ex.redact(address)
    assert _EMAIL_MARK_RE.fullmatch(mark), mark
    text = _ADDRESS_PLACES[place]
    assert ex.redact(text.format(address)) == text.format(mark)


def test_one_address_has_one_mark_however_it_is_written():
    mark = ex.redact(_DANA)
    in_a_bar = [_DANA.replace("@", sign) for sign in ("%40", "%2540")]
    for written in (_DANA.upper(), _DANA.title(), *in_a_bar):
        assert ex.redact(f"to {written} now") == f"to {mark} now"
    assert ex.redact(_IVO) != mark
    escaped = ex.redact("to dana\\_voss@example.com now")
    assert escaped == f"to {ex.redact('dana_voss@example.com')} now"


@pytest.mark.parametrize(
    "address",
    [
        pytest.param("jörg@müller.example", id="letters-of-one-language"),
        pytest.param("дана@пошта.example", id="letters-of-another"),
        pytest.param(f"dana.voss{_AT}example.io", id="an-ending-of-two-letters"),
        pytest.param("dana.voss@mail.desk.example.org", id="a-host-of-four-parts"),
        pytest.param("gita.rao@example.com", id="a-name-that-begins-with-git"),
        pytest.param(f"dana.voss{_AT}163.example", id="a-host-that-begins-like-a-version"),
        pytest.param(f"dana.voss{_AT}2x.example", id="a-host-that-begins-like-a-picture"),
        pytest.param(f"dana.voss{_AT}2x.website", id="with-an-ending-that-begins-like-one-too"),
        pytest.param(f"dana.voss{_AT}2x.web.example", id="and-goes-on-behind-it"),
    ],
)
def test_an_address_is_masked_whatever_its_name_and_host_look_like(address):
    assert _EMAIL_MARK_RE.fullmatch(ex.redact(address)), ex.redact(address)


def test_an_address_as_the_user_name_of_a_remote_is_masked():
    text = "https://dana.voss%40example.com@git.example.org/team/desk.git"
    out = ex.redact(text)
    assert _EMAIL_MARK_RE.sub("M", out) == "https://M@git.example.org/team/desk.git"


@pytest.mark.parametrize("name", sorted(_WHAT_STAYS))
def test_what_points_to_no_customer_stays_and_stops_no_run(name, tmp_path):
    """The text itself, inside JSON and inside JSON in JSON, where the aggregate holds it, and cut
    off after each of its characters, as a digest cuts a long line."""
    text = _WHAT_STAYS[name]
    assert ex.redact(text) == text
    for written in (text, json.dumps(text), json.dumps(json.dumps(text))):
        assert _seen_by_the_gate(tmp_path, written) == []
    for end in range(1, len(text)):
        assert _seen_by_the_gate(tmp_path, text[:end]) == [], text[:end]


@pytest.mark.parametrize("place", sorted(_ADDRESS_PLACES))
def test_the_gate_sees_an_address_and_says_where_but_not_which(place, tmp_path):
    text = _ADDRESS_PLACES[place].format(_DANA)
    seen = _seen_by_the_gate(tmp_path, f"first line\nsecond line\n{text}\n")
    assert len(seen) == 1 and "line 3" in seen[0], seen
    assert "dana" not in seen[0].lower()
    masked = ex.redact(text)
    for end in range(1, len(masked) + 1):
        assert _seen_by_the_gate(tmp_path, masked[:end]) == [], masked[:end]


def test_check_file_ends_with_3_on_an_address_and_does_not_print_it(
    tmp_path, monkeypatch, capsys
):
    draft = tmp_path / "draft.md"
    monkeypatch.setattr(sys, "argv", ["extract_sessions.py", "--check-file", str(draft)])
    draft.write_text(f"asked twice by {_DANA}", encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        ex.main()
    assert stopped.value.code == 3
    assert "dana" not in capsys.readouterr().err.lower()
    draft.write_text(ex.redact(f"asked twice by {_DANA}"), encoding="utf-8")
    ex.main()  # returns without SystemExit
    assert "no e-mail address to mask" in capsys.readouterr().err


def test_masking_an_address_twice_changes_nothing():
    for text in (f"to {_DANA} now", f'the token of "{_DANA}"', f'token: "{_DANA}"'):
        once = ex.redact(text)
        assert _DANA not in once
        assert ex.redact(once) == once


def test_a_line_full_of_signs_of_an_address_takes_no_more_than_seconds():
    """Each shape is linear: read again from each of its characters one of them takes a minute."""
    start = time.monotonic()
    parts = ("a", "a@", "a@b.", "a@1.", "a@2x.", "\\n", "\\_a@", "://a@", "<a@b.c")
    for part in (*parts, "%40", "a%40b.", "%25", "25", "a%2540b."):
        ex._addresses("a@" + part * (200_000 // len(part)))
    assert time.monotonic() - start < 10


_ADDRESS_SESSION = "adde0000-0000-0000-0000-000000000000"


def _address_store(store):
    """One session and one helper with an address in each place that a person, the agent, its tools
    and a helper write, and lines of git beside them."""
    ask = f"ask {_DANA} about it, and {_IVO} too"
    commit = "git commit -m 'x' -m 'Co-Authored-By: Desk Helper <noreply@desk-tool.example>'"
    calls = [
        *[("Bash", {"command": f"grep -c {_DANA} mail.log"})] * 3,
        *[("Bash", {"command": f"grep -c {_IVO} mail.log"})] * 2,
        *[("Read", {"file_path": f"/desk/{_DANA}/notes.md"})] * 3,
        ("Grep", {"pattern": _DANA}),
        ("Agent", {"description": f"mail of {_DANA}"}),
        ("WebSearch", {"query": f"who is {_DANA}"}),
        ("StructuredOutput", {"to": _DANA, "nested": {"cc": [_IVO]}}),
        ("SubagentHandback", {"message": f"wrote to {_DANA}"}),
        ("Bash", {"command": commit}),
    ]
    rows = [
        {"type": "ai-title", "aiTitle": f"Mail of {_DANA}"},
        _human(ask, source="typed", gitBranch=f"for/{_DANA}", timestamp="2026-06-20T10:00:00Z"),
        _injected(f"<command-name>/desk</command-name><command-args>{_DANA}</command-args>"),
        _midturn(f"no, {_IVO}"),
        _question("q", f"Is it {_DANA}?"),
        _answered("q", f"Is it {_DANA}?", _DANA),
    ]
    for number, (name, given) in enumerate(calls):
        rows.append(_tool_call_with_input(f"t{number}", name, given))
        rows.append(_tool_result(f"t{number}", f"Exit code 1\nno mail of {_DANA}", True))
    rows.append({"type": "assistant", "message": {"content": [_text(f"{ask}\n{commit}")]}})
    _write_rows_deep(store / f"{_ADDRESS_SESSION}.jsonl", rows)
    helpers = store / _ADDRESS_SESSION / "subagents"
    _write_rows_deep(helpers / "agent-1.jsonl", rows)
    (helpers / "agent-1.meta.json").write_text(
        json.dumps({"agentType": "general-purpose", "description": f"write to {_DANA}"}),
        encoding="utf-8",
    )
    return store


def _address_run(tmp_path, monkeypatch, out, store=None):
    store = _address_store(store or tmp_path / "store")
    out.parent.mkdir(parents=True, exist_ok=True)
    options = ("--session", _ADDRESS_SESSION, "--digest", "--self-check")
    return _task_run(store, out, monkeypatch, *options)


def test_no_file_of_a_run_holds_an_address(tmp_path, monkeypatch):
    out = tmp_path / "out"
    assert _address_run(tmp_path, monkeypatch, out) == 0
    names = sorted(p.name for p in out.rglob("*") if p.is_file())
    assert names == [
        f"{_ADDRESS_SESSION}.md",
        "agent-1.md",
        "aggregate.json",
        "interaction-digest.md",
    ]
    for path in (p for p in out.rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8")
        assert "dana" not in text.lower() and "ivo-kern" not in text, path.name
        assert _EMAIL_MARK_RE.search(text), path.name
    every, _ = _every_output(out)
    assert len(set(_EMAIL_MARK_RE.findall(every))) == 2, "one mark for each address"
    assert "noreply@desk-tool.example" in every, "a tool's own address stays"
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    repeated = agg["sessions"][0]["behavior"]["repeatedCommands"]
    assert [entry["count"] for entry in repeated] == [3, 2], "two people are two commands"
    assert len({entry["cmd"] for entry in repeated}) == 2


@pytest.mark.parametrize("synced", ["out", "store"])
def test_an_address_in_the_path_of_a_folder_of_the_run_stops_no_run(
    synced, tmp_path, monkeypatch
):
    """A synced folder can carry its owner's address in its name, and the aggregate holds the paths of
    its output and of the sessions it read as they are."""
    folders = {name: tmp_path / name for name in ("out", "store")}
    folders[synced] = tmp_path / f"SyncDrive-{_DANA}" / synced
    out = folders["out"]
    assert _address_run(tmp_path, monkeypatch, out, folders["store"]) == 0
    held = {p.name for p in out.rglob("*") if p.is_file() and _DANA in p.read_text("utf-8")}
    assert held == {"aggregate.json"}


def test_self_check_stops_the_run_when_the_masking_misses_an_address(tmp_path, monkeypatch):
    """Known positive for the runs above: with nothing masked the address reaches the digest."""
    monkeypatch.setattr(ex, "redact", str)
    out = tmp_path / "out"
    assert _address_run(tmp_path, monkeypatch, out) == 3
    assert not (out / "interaction-digest.md").exists()


# --- a larger digest --------------------------------------------------------------------------
def _long_store(store):
    """A session and a helper that both go on past the cap and end with a key and an address."""
    key = _stripe_key("secret-live")
    last = {
        "type": "assistant",
        "message": {"content": [_text(f"the last words: {key} of {_DANA}")]},
    }
    rows = [_human("go on", source="typed"), *[_filler(i) for i in range(_FILLER_RECORDS)]]
    _write_rows_deep(store / f"{_ADDRESS_SESSION}.jsonl", [*rows, last])
    failed = [_tool_call("e", "Bash", "false"), _tool_result("e", "Exit code 1", True)]
    helper = store / _ADDRESS_SESSION / "subagents" / "agent-1.jsonl"
    _write_rows_deep(helper, [*failed, *rows, last])
    return store


def _long_digests(tmp_path, monkeypatch, *options):
    out = tmp_path / "out"
    options = ("--session", _ADDRESS_SESSION, "--self-check", *options)
    assert _task_run(_long_store(tmp_path / "store"), out, monkeypatch, *options) == 0
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    main = (out / "sessions" / f"{_ADDRESS_SESSION}.md").read_text(encoding="utf-8")
    helper = out / "sessions" / "sub" / _ADDRESS_SESSION / "agent-1.md"
    return agg["sessions"][0], main, helper.read_text(encoding="utf-8")


def test_a_run_without_the_option_cuts_a_digest_where_it_always_did(tmp_path, monkeypatch):
    sess, *digests = _long_digests(tmp_path, monkeypatch)
    assert sess["transcriptOmittedBytes"] > 0
    for digest in digests:
        assert "truncated at 120 KB" in digest
        assert "the last words" not in digest


def test_digest_cap_keeps_the_rest_of_a_digest_and_masks_it_too(tmp_path, monkeypatch):
    sess, *digests = _long_digests(tmp_path, monkeypatch, "--digest-cap", "400")
    assert sess["transcriptOmittedBytes"] == 0
    for digest in digests:
        assert "truncated at" not in digest
        assert digest.count(" filler ") == _FILLER_RECORDS
        assert re.search(r"the last words: \[REDACTED_KEY\] of \[REDACTED_EMAIL_1\]", digest)


def test_the_marks_are_the_same_in_a_second_run_with_a_larger_digest(tmp_path, monkeypatch):
    """A quote from the first run is still found. The first session's address stands behind the cut and
    takes the first number in both runs, whatever addresses came up before a run began."""
    store, out = _long_store(tmp_path / "store"), tmp_path / "out"
    later = "bdde0000-0000-0000-0000-000000000000"
    _write_rows(store / f"{later}.jsonl", [_human(f"ask {_IVO}", source="typed")])
    for number, options in enumerate(((), ("--digest-cap", "400"))):
        ex.redact(f"somebody.else-{number}@example.net")
        assert _task_run(store, out, monkeypatch, "--self-check", *options) == 0
        long = (out / "sessions" / f"{_ADDRESS_SESSION}.md").read_text(encoding="utf-8")
        assert ("[REDACTED_EMAIL_1]" in long) == bool(options)
        digest = (out / "sessions" / f"{later}.md").read_text(encoding="utf-8")
        assert "USER: ask [REDACTED_EMAIL_2]" in digest


def test_a_digest_past_the_given_cap_says_that_cap(tmp_path, monkeypatch):
    _, *digests = _long_digests(tmp_path, monkeypatch, "--digest-cap", "130")
    for digest in digests:
        assert "truncated at 130 KB" in digest


@pytest.mark.parametrize("size", ["0", "-5", "much"])
def test_a_digest_cap_that_is_no_size_is_refused_before_anything_is_written(
    size, tmp_path, monkeypatch, capsys
):
    out = tmp_path / "out"
    option = f"--digest-cap={size}"
    code = _task_run(_long_store(tmp_path / "store"), out, monkeypatch, option)
    err = capsys.readouterr().err
    assert (code, "not a whole number of KB" in err) == (2, True), err
    assert not out.exists()


# --- session-dir auto-derivation (portability) ----------------------------------------------
def test_encode_repo_path_replaces_separators():
    # "/", "\" and ":" all collapse to "-" — mirrors how Claude Code names ~/.claude/projects/<dir>.
    # Path normalizes "/"->"\" on Windows and keeps "/" on POSIX; replacing BOTH makes it stable.
    assert (
        ex._encode_repo_path(Path("/home/alice/example-project"))
        == "-home-alice-example-project"
    )
    enc = ex._encode_repo_path(Path("C:/Users/x/proj"))
    assert not any(c in enc for c in "/\\:")
    assert enc.casefold() == "c--users-x-proj"


def test_find_session_dir_exact_and_case_insensitive(tmp_path):
    base = tmp_path / "projects"
    base.mkdir()
    # on-disk dir uses a lowercase drive ("c--…"); Path.resolve() may yield an uppercase "C:" — the
    # case-insensitive fallback must still resolve it to the dir that actually exists.
    target = base / "c--Users-x-proj"
    target.mkdir()
    found = ex._find_session_dir(Path("C:/Users/x/proj"), base)
    assert found is not None
    # Compare filesystem identity, not resolved-path strings: on a case-insensitive filesystem
    # (macOS APFS, Windows) the exact-match branch may return the queried casing rather than the
    # on-disk casing, and resolve() does not normalize case.
    assert found.samefile(target)


def test_find_session_dir_returns_none_when_absent(tmp_path):
    base = tmp_path / "projects"
    base.mkdir()
    assert ex._find_session_dir(Path("/no/such/repo"), base) is None


def test_find_session_dir_finds_a_path_that_holds_a_dot(tmp_path):
    # Claude Code replaces each "." of the path with "-" too (measured on project paths that hold a
    # dot): "/srv/work/example.project/v1.2" is stored as "-srv-work-example-project-v1-2".
    base = tmp_path / "projects"
    base.mkdir()
    dashed = base / "-srv-work-example-project-v1-2"
    dashed.mkdir()
    repo = Path("/srv/work/example.project/v1.2")
    found = ex._find_session_dir(repo, base)
    assert found is not None and found.samefile(dashed)
    # The name with the dot kept is still tried first, so a folder found before is still found.
    kept = base / "-srv-work-example.project-v1.2"
    kept.mkdir()
    found = ex._find_session_dir(repo, base)
    assert found is not None and found.samefile(kept)


# --- the session dir is derived from the working directory ----------------------------------
# A plugin install places the extractor under the home directory's .claude/ folder, so the old walk
# up from the script to the first parent that holds a .claude/ folder ended at the HOME directory:
# the run either found no folder, or, when a session folder for the home directory happened to
# exist, analysed that corpus and not the project's. The derivation now starts from the working
# directory, which must be the project root with a session folder of its own, and refuses anything
# else. The fake home below is built in a temporary folder, so no test touches the real one, and
# the folder is a short one on purpose: the store names a session folder after the project's whole
# path, so a path in these tests is about twice as long as the folder it hangs from, and under a
# deep tmp_path (the wrapper test runs this file below its own) it passes the Windows limit.
_SESSION_ROW = {
    "type": "user",
    "message": {"content": [{"type": "text", "text": "hi"}]},
}


@pytest.fixture
def short_tmp():
    folder = Path(tempfile.mkdtemp(prefix="k")).resolve()
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _fake_store(home, *directories):
    """A fake home whose ~/.claude/projects holds one session folder, with a transcript in it,
    named (by the extractor's own encoding) for each directory given: {directory: its folder}."""
    projects = home / ".claude" / "projects"
    projects.mkdir(parents=True)
    folders = {}
    for directory in directories:
        folder = projects / ex._encode_repo_path(directory)
        folder.mkdir()
        _write_rows(
            folder / "s0000001-0000-0000-0000-000000000000.jsonl", [_SESSION_ROW]
        )
        folders[directory] = folder
    return folders


def test_the_session_dir_is_the_one_of_the_working_directory(short_tmp):
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj"
    project.mkdir(parents=True)
    folders = _fake_store(home, home, project)  # the home directory has a folder too
    found = ex._derive_session_dir(cwd=project, home=home)
    assert found.samefile(folders[project])
    assert not found.samefile(folders[home])


def test_the_home_directory_is_never_used_silently(short_tmp):
    home = short_tmp / "home"
    _fake_store(home, home)  # its session folder exists, and is still not used
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=home, home=home)
    message = str(refused.value)
    assert str(home) in message and "home directory" in message
    assert "first argument" in message


def test_a_directory_with_no_session_folder_of_its_own_is_refused(short_tmp):
    """Below the project root, or beside it under a name that shares its start: the project's
    folder is there, and is not borrowed."""
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj"
    below = project / "src" / "pkg"
    beside = short_tmp / "work" / "proj-two"
    for directory in (below, beside):
        directory.mkdir(parents=True)
    _fake_store(home, project)
    for directory in (below, beside):
        with pytest.raises(SystemExit) as refused:
            ex._derive_session_dir(cwd=directory, home=home)
        message = str(refused.value)
        assert str(directory) in message and "no session folder" in message
        assert "first argument" in message


def test_a_refusal_for_a_path_that_holds_a_dot_names_both_folder_names(short_tmp):
    """With no folder for a project whose path holds a dot, the refusal names the name with the
    dot kept and the name Claude Code gives that path, so both places looked in are shown."""
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj.v2"
    project.mkdir(parents=True)
    _fake_store(home, home)
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=project, home=home)
    message = str(refused.value)
    projects = home / ".claude" / "projects"
    kept = ex._encode_repo_path(project)
    assert str(projects / kept) in message
    assert str(projects / re.sub(r"[^A-Za-z0-9]", "-", kept)) in message


def _store_named_as_the_host_names_it(home, directory, started_in=None):
    """A session folder for `directory` named by the whole measured rule, as Claude Code names it,
    holding one transcript whose row records `started_in` as its working directory (no row
    records one when it is None): (the folder, the transcript)."""
    named = re.sub(r"[^A-Za-z0-9]", "-", str(directory))
    folder = home / ".claude" / "projects" / named
    folder.mkdir(parents=True)
    row = _SESSION_ROW if started_in is None else {**_SESSION_ROW, "cwd": str(started_in)}
    return folder, _write_rows(folder / "s0000002-0000-0000-0000-000000000000.jsonl", [row])


def test_a_folder_found_with_each_dot_replaced_is_used_only_when_a_session_started_here(
    short_tmp,
):
    """A folder found by the name with each dot replaced may be another directory's (a "-" or a
    "/" in the dot's place gives the same name), so it is used only when one of its sessions
    records the project as the directory it started in; with none that records one, it is
    refused and the refusal says why."""
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj.v2"
    project.mkdir(parents=True)
    folder, transcript = _store_named_as_the_host_names_it(home, project)
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=project, home=home)
    message = str(refused.value)
    assert message.startswith("ERROR: could not derive the Claude session dir.")
    assert str(folder) in message
    assert "holds no readable session that records the directory" in message
    _write_rows(transcript, [{**_SESSION_ROW, "cwd": str(project)}])
    assert ex._derive_session_dir(cwd=project, home=home).samefile(folder)


@pytest.mark.parametrize("named", ["neighbour", "home"])
def test_a_dotted_twin_is_refused_the_folder_of_the_directory_it_names(short_tmp, named):
    """A directory Claude Code never ran in whose path, each dot replaced, names another
    directory's folder (a neighbour with a "-" where it has a dot, or the home directory) is
    refused: that folder's sessions record the other directory as the one they started in."""
    if named == "home":
        home = other = short_tmp / "u-v"
        twin = short_tmp / "u.v"
    else:
        home, other, twin = short_tmp / "home", short_tmp / "w" / "a-b", short_tmp / "w" / "a.b"
    other.mkdir(parents=True)
    twin.mkdir(parents=True)
    folder, _ = _store_named_as_the_host_names_it(home, other, started_in=other)
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=twin, home=home)
    message = str(refused.value)
    assert message.startswith("ERROR: could not derive the Claude session dir.")
    assert str(folder) in message and "those that record one started in another one" in message


def test_a_folder_found_with_each_dot_replaced_asks_each_main_session_where_it_started(
    short_tmp,
):
    """Only a main-session transcript counts, by the first directory it records, and any one of
    them is enough: a session that started in the twin and later moved here, and a sub-agent that
    started here, do not make the folder this project's; a later main session that started here
    does."""
    home = short_tmp / "home"
    project, twin = short_tmp / "w" / "a.b", short_tmp / "w" / "a-b"
    project.mkdir(parents=True)
    twin.mkdir(parents=True)
    here = {**_SESSION_ROW, "cwd": str(project)}
    folder, moved = _store_named_as_the_host_names_it(home, project)
    _write_rows(moved, [{**_SESSION_ROW, "cwd": str(twin)}, here])
    _write_rows_deep(folder / moved.stem / "subagents" / "agent-one.jsonl", [here])
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=project, home=home)
    assert "started in another" in str(refused.value)
    _write_rows(folder / "s0000003-0000-0000-0000-000000000000.jsonl", [_SESSION_ROW, here])
    _write_rows(
        folder / "s0000004-0000-0000-0000-000000000000.jsonl",
        [{**_SESSION_ROW, "cwd": str(twin)}],
    )
    assert ex._derive_session_dir(cwd=project, home=home).samefile(folder)


def test_a_path_with_a_space_an_underscore_and_an_accent_is_found_as_the_host_names_it(
    short_tmp,
):
    """The host names such a path's folder with a "-" for each of them, as for a dot. The folder is
    found when a session in it started here, and refused when each started elsewhere."""
    home = short_tmp / "home"
    project = short_tmp / "w" / "a b_c \u00e9.d"
    project.mkdir(parents=True)
    folder, transcript = _store_named_as_the_host_names_it(home, project, started_in=project)
    assert folder.name.endswith("-w-a-b-c---d")
    assert ex._derive_session_dir(cwd=project, home=home).samefile(folder)
    elsewhere = short_tmp / "w" / "a-b-c---d"
    _write_rows(transcript, [{**_SESSION_ROW, "cwd": str(elsewhere)}])
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=project, home=home)
    assert "started in another one" in str(refused.value)


def test_a_recorded_directory_that_cannot_be_a_path_does_not_stop_the_search(short_tmp):
    """A transcript whose first `cwd` holds a NUL character, read before the project's own
    session, names no directory: the folder is still found."""
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj.v2"
    project.mkdir(parents=True)
    folder, own = _store_named_as_the_host_names_it(home, project)
    own.unlink()
    _write_rows(
        folder / "s0000001-0000-0000-0000-000000000000.jsonl",
        [{**_SESSION_ROW, "cwd": "/x\u0000y"}],
    )
    with pytest.raises(SystemExit):
        ex._derive_session_dir(cwd=project, home=home)
    _write_rows(own, [{**_SESSION_ROW, "cwd": str(project)}])
    assert ex._derive_session_dir(cwd=project, home=home).samefile(folder)


@pytest.mark.parametrize("name", ["a.b", "a/b", "a\nb"], ids=["dot", "folder", "line-break"])
def test_a_folder_whose_sessions_all_started_elsewhere_is_used_with_one_warning_line(
    name, short_tmp, capsys
):
    """A directory Claude Code never ran in whose path gives the name of another one's folder: a
    project that was moved looks the same, so the folder is used, and one line on stderr names the
    other directory. A sub-agent that started here does not make the folder this directory's."""
    home, project = short_tmp / "home", short_tmp / "w" / "a-b"
    project.mkdir(parents=True)
    other = f"{short_tmp}/w/{name}"
    folder = _fake_store(home, project)[project]  # by the first name, whatever short_tmp holds
    (transcript,) = folder.glob("*.jsonl")
    _write_rows(transcript, [{**_SESSION_ROW, "cwd": other}])
    _write_rows_deep(
        folder / transcript.stem / "subagents" / "agent-one.jsonl",
        [{**_SESSION_ROW, "cwd": str(project)}],
    )
    assert ex._derive_session_dir(cwd=project, home=home).samefile(folder)
    (line,) = capsys.readouterr().err.splitlines()
    assert line.startswith("WARNING: ") and repr(other) in line


@pytest.mark.parametrize("own_start", [True, False], ids=["one-started-here", "none-recorded"])
def test_a_folder_that_may_be_the_directorys_own_gives_no_warning(own_start, short_tmp, capsys):
    """One session that started here makes the folder this directory's, whatever the others record;
    sessions that record no directory show nothing about a twin."""
    home, project = short_tmp / "home", short_tmp / "w" / "a-b"
    project.mkdir(parents=True)
    folder = _fake_store(home, project)[project]
    if own_start:
        for number, start in ((2, short_tmp / "w" / "a.b"), (3, project)):
            _write_rows(
                folder / f"s000000{number}-0000-0000-0000-000000000000.jsonl",
                [_SESSION_ROW, {**_SESSION_ROW, "cwd": str(start)}],
            )
    assert ex._derive_session_dir(cwd=project, home=home).samefile(folder)
    assert capsys.readouterr().err == ""


# Every test above puts the project BESIDE the fake home, and most real projects sit BELOW the home
# directory (it holds the folders the repositories are cloned into). The layout needs tests of its
# own, because in none of the tests above is the home an ancestor of the working directory. Without
# them, a rule that reads any directory under the home as the home passes all of the above while it
# refuses every real project, and a fallback that hands a directory below the home the home's own
# folder passes all of it as well.
def test_a_project_below_the_home_directory_is_derived(short_tmp):
    home = short_tmp / "home"
    project = home / "work" / "proj"
    project.mkdir(parents=True)
    folders = _fake_store(home, home, project)  # the home directory has a folder too
    found = ex._derive_session_dir(cwd=project, home=home)
    assert found.samefile(folders[project])
    assert not found.samefile(folders[home])


def test_a_directory_below_the_home_with_no_folder_of_its_own_is_refused(short_tmp):
    """The home's folder is there, and is not borrowed for a directory below the home."""
    home = short_tmp / "home"
    below = home / "work" / "proj"
    below.mkdir(parents=True)
    _fake_store(home, home)
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=below, home=home)
    message = str(refused.value)
    assert str(below) in message and "no session folder" in message
    assert "first argument" in message


# The home directory is recognised by identity and not by how it is spelled, and a path that is not
# there cannot be asked for its identity. In every test above the working directory is either the
# home, spelled as the home is spelled, or another directory, and every path exists, so a home test
# that compares the two as written passes them all, and so does one that raises on a missing path.
# The first lets the home under another spelling use the home's own folder silently (another
# letter case on a case-insensitive file system would, as the folder lookup ignores case); the
# second turns a home that is not there into a crash, where the contract is a refusal that asks
# for the session dir. A `..` step stands for the other spelling: it differs from the home as a
# path on every system, which a letter case does not on Windows, and it needs no privilege to
# build, which a link may.
def test_another_spelling_of_the_same_directory_is_the_same_directory(short_tmp):
    (short_tmp / "a").mkdir()
    spelled = short_tmp / "a" / ".."
    assert spelled != short_tmp, "the premise: the two spellings differ as paths"
    assert ex._is_same_dir(spelled, short_tmp)
    assert ex._is_same_dir(short_tmp, spelled)
    assert not ex._is_same_dir(short_tmp / "a", short_tmp), "a child is not its parent"


def test_a_path_that_is_not_there_is_compared_as_written(short_tmp):
    assert ex._is_same_dir(short_tmp / "nope", short_tmp / "nope")
    assert not ex._is_same_dir(short_tmp / "nope", short_tmp / "other")
    assert not ex._is_same_dir(short_tmp / "nope", short_tmp)


def test_the_home_directory_spelled_another_way_is_never_used_silently(short_tmp):
    home = short_tmp / "home"
    _fake_store(home, home)  # its session folder exists, and is still not used
    (home / "work").mkdir()
    spelled = home / "work" / ".."
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=spelled, home=home)
    message = str(refused.value)
    assert str(spelled) in message and "home directory" in message
    assert "first argument" in message


def test_a_home_that_is_not_there_is_a_refusal_and_not_a_crash(short_tmp):
    project = short_tmp / "work" / "proj"
    project.mkdir(parents=True)
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=project, home=short_tmp / "no-home")
    message = str(refused.value)
    assert str(project) in message and "no session folder" in message
    assert "first argument" in message


# A person can move the host's configuration folder with CLAUDE_CONFIG_DIR. The sessions then lie
# there, and a run that looked below the home directory alone found none, or only those from before
# the move.
def _moved_store(folder, config):
    """A copy of the session folder `folder` in the configuration folder `config`: its path."""
    return Path(shutil.copytree(folder, config / "projects" / folder.name))


def test_the_session_dir_follows_a_moved_configuration_folder(short_tmp, monkeypatch):
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj"
    project.mkdir(parents=True)
    before = _fake_store(home, project)[project]
    after = _moved_store(before, short_tmp / "cfg")
    assert ex._derive_session_dir(cwd=project, home=home).samefile(before)

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp / "cfg"))

    assert ex._derive_session_dir(cwd=project, home=home).samefile(after)
    shutil.rmtree(after)
    with pytest.raises(SystemExit) as refused:
        ex._derive_session_dir(cwd=project, home=home)
    message = str(refused.value)
    assert str(after) in message, "the refusal names the folder it looked for"
    assert str(before) not in message, "and the one from before the move is not used"


def test_an_empty_configuration_folder_counts_as_none_and_a_relative_one_as_written(
    short_tmp, monkeypatch
):
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj"
    project.mkdir(parents=True)
    before = _fake_store(home, project)[project]
    beside = _moved_store(before, project / "cfg")
    monkeypatch.chdir(project)

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    assert ex._derive_session_dir(cwd=project, home=home).samefile(before)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "cfg")
    assert ex._derive_session_dir(cwd=project, home=home).samefile(beside)


@pytest.mark.parametrize("value", [None, "", "cfg", "~/cfg", "/srv/cfg"])
def test_the_configuration_folder_is_the_one_cores_memory_hook_reads(
    value, short_tmp, monkeypatch
):
    """Two copies of one rule, in two scripts that each run alone."""
    hook = runpy.run_path(str(_CORE_SRC.parent / "hooks" / "remind_memory_lessons.py"))
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(short_tmp))
    if value is not None:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", value)

    read_by_the_hook = Path(hook["config_dir"](os.environ))
    assert ex._projects_dir(Path.home()) == read_by_the_hook / "projects"


def test_an_explicit_session_dir_never_calls_the_derivation(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("an explicit session dir must not start the derivation")

    monkeypatch.setattr(ex, "_derive_session_dir", forbidden)
    sdir = tmp_path / "src"
    sdir.mkdir()
    _write_rows(sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl", [_SESSION_ROW])
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert agg["generatedFor"]["sessionDir"] == str(sdir)


def _run_installed_copy(home, cwd, *args, umask=-1):
    """The extractor as an installed plugin runs it: a copy of the script under the home
    directory's plugin cache, started in `cwd`, with `home` as the home directory, under
    `umask` when one is given (-1, subprocess's own default, keeps this process's)."""
    cache = home / ".claude" / "plugins" / "cache" / "kit" / "scripts"
    cache.mkdir(parents=True, exist_ok=True)
    script = cache / "extract_sessions.py"
    shutil.copyfile(ex.__file__, script)
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        cwd=cwd,
        env=env,
        umask=umask,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )


def _fake_home_and_project(short_tmp):
    """The paths of a fake home and a project root beside it, both created."""
    home = short_tmp / "home"
    project = short_tmp / "work" / "proj"
    home.mkdir()
    project.mkdir(parents=True)
    return home, project


@pytest.mark.parametrize(
    "home_has_a_folder", [False, True], ids=["no-folder-for-home", "folder-for-home"]
)
def test_an_installed_copy_derives_the_folder_of_the_project_it_runs_in(
    home_has_a_folder, short_tmp
):
    home, project = _fake_home_and_project(short_tmp)
    folders = _fake_store(home, project, *([home] if home_has_a_folder else []))
    done = _run_installed_copy(home, project, "out")
    assert done.returncode == 0, done.stderr
    agg = json.loads((project / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert Path(agg["generatedFor"]["sessionDir"]).samefile(folders[project])
    assert agg["stats"]["totalSessions"] == 1


@pytest.mark.parametrize(
    "home_has_a_folder", [False, True], ids=["no-folder-for-home", "folder-for-home"]
)
def test_an_installed_copy_derives_the_folder_of_a_project_below_the_home_directory(
    home_has_a_folder, short_tmp
):
    """The layout of a real install: the plugin cache and the project are both below the home."""
    home = short_tmp / "home"
    project = home / "work" / "proj"
    project.mkdir(parents=True)
    folders = _fake_store(home, project, *([home] if home_has_a_folder else []))
    done = _run_installed_copy(home, project, "out")
    assert done.returncode == 0, done.stderr
    agg = json.loads((project / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert Path(agg["generatedFor"]["sessionDir"]).samefile(folders[project])
    assert agg["stats"]["totalSessions"] == 1


def test_an_installed_copy_reads_the_sessions_of_a_moved_configuration_folder(
    short_tmp, monkeypatch
):
    """The whole run, with a plain call: one session under the home and two where the host now
    keeps them."""
    home, project = _fake_home_and_project(short_tmp)
    moved = _moved_store(_fake_store(home, project)[project], short_tmp / "cfg")
    _write_rows(moved / "s0000002-0000-0000-0000-000000000000.jsonl", [_SESSION_ROW])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp / "cfg"))
    done = _run_installed_copy(home, project, "out")
    assert done.returncode == 0, done.stderr
    agg = json.loads((project / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert Path(agg["generatedFor"]["sessionDir"]).samefile(moved)
    assert agg["stats"]["totalSessions"] == 2


def test_an_installed_copy_reports_a_twins_sessions_and_says_so_once(short_tmp):
    """The whole run in a directory whose folder holds only another one's sessions: the report is
    written, the exit code is 0, and stderr holds the warning once."""
    home, project = _fake_home_and_project(short_tmp)
    folders = _fake_store(home, project)
    (transcript,) = folders[project].glob("*.jsonl")
    twin = str(short_tmp / "work.proj")
    _write_rows(transcript, [{**_SESSION_ROW, "cwd": twin}])
    done = _run_installed_copy(home, project, "out")
    assert done.returncode == 0, done.stderr
    warned = [line for line in done.stderr.splitlines() if "WARNING" in line]
    assert len(warned) == 1 and repr(twin) in warned[0], done.stderr
    agg = json.loads((project / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert agg["stats"]["totalSessions"] == 1


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the platform has no named pipes")
def test_a_named_pipe_beside_the_transcripts_does_not_stop_a_run_on_one_session(short_tmp):
    """The check of whose folder it is reads every transcript, also when the run names one session.
    Red before the fix: it opened the pipe and waited for a writer until the time limit."""
    home, project = _fake_home_and_project(short_tmp)
    folder = _fake_store(home, project)[project]
    (transcript,) = folder.glob("*.jsonl")
    os.mkfifo(folder / "0.jsonl")
    done = _run_installed_copy(home, project, "out", "--session", transcript.stem)
    assert done.returncode == 0, done.stderr
    agg = json.loads((project / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert agg["stats"]["totalSessions"] == 1


@pytest.mark.parametrize("where", ["home", "below-the-root", "no-folder"])
def test_an_installed_copy_refuses_and_asks_for_the_session_dir(where, short_tmp):
    home, project = _fake_home_and_project(short_tmp)
    below = project / "src"
    elsewhere = short_tmp / "elsewhere"
    below.mkdir()
    elsewhere.mkdir()
    _fake_store(home, home, project)
    cwd = {"home": home, "below-the-root": below, "no-folder": elsewhere}[where]
    done = _run_installed_copy(home, cwd, "out")
    assert done.returncode == 1, (done.returncode, done.stderr)
    assert "first argument" in done.stderr and str(cwd) in done.stderr
    assert not (cwd / "out").exists(), "nothing is written when the run is refused"


# A team folder's map file: its team-map block lists the one service `orders`.
_TEAM_MAP = (
    "# Team map\n\n"
    "<!-- lemmi-ai-kit:begin team-map (service-index writes this block) -->\n"
    "| Service | Owner | Language | Rules file | Test command | Produces | Consumes |\n"
    "|---|---|---|---|---|---|---|\n"
    "| orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` | - | - |\n"
    "<!-- lemmi-ai-kit:end team-map -->\n"
)


def test_a_relative_output_of_a_listed_service_lands_in_its_team_folder(short_tmp):
    """A team folder holding `.ai/` and the map file, whose map lists the repository `orders`
    inside it, which holds no `.ai/`: run from `orders`, over a window and again scoped to a
    session as task-learnings runs it, the extractor reads the session folder of `orders` and
    writes each relative output folder under the team folder, the kit project, and nothing in
    the service; the rule-action file it reads is the team folder's, which the service lacks.
    With the map's bytes not UTF-8, which project the output belongs in is unknown: exit 2,
    naming the map, and no output anywhere."""
    home = short_tmp / "home"
    team = short_tmp / "team"
    team_map = team / ".ai" / "team-map.md"
    team_map.parent.mkdir(parents=True)
    team_map.write_bytes(_TEAM_MAP.encode("utf-8"))
    rule = {"id": "no-zz", "source": "a rule", "match": "zz", "rootOnly": False}
    (team / ".ai" / "rule-actions.json").write_text(
        json.dumps({"rules": [rule]}), encoding="utf-8"
    )
    orders = team / "orders"
    orders.mkdir()
    subprocess.run(["git", "init", "-q", str(orders)], check=True, capture_output=True)
    folders = _fake_store(home, orders)
    # The one transcript _fake_store writes.
    session = "s0000001-0000-0000-0000-000000000000"
    out = f".ai/tmp/task-learnings/{session}"
    runs = {".ai/tmp/retro": (), out: ("--session", session)}

    for output, scope in runs.items():
        done = _run_installed_copy(home, orders, output, *scope)
        assert done.returncode == 0, (output, done.stderr)
        agg = json.loads((team / output / "aggregate.json").read_text(encoding="utf-8"))
        assert Path(agg["generatedFor"]["sessionDir"]).samefile(folders[orders])
        rules = agg["sessions"][0]["knowledgeUse"]["ruleActions"]["main"]
        assert rules["status"] == "counted", rules
    assert not (orders / ".ai").exists()

    shutil.rmtree(team / ".ai" / "tmp")
    team_map.write_bytes(
        _TEAM_MAP.replace("team-orders", "team-\xff").encode("latin-1")
    )
    done = _run_installed_copy(home, orders, out, "--session", session)
    assert done.returncode == 2, (done.returncode, done.stderr)
    assert str(team_map) in done.stderr, done.stderr
    assert not (team / ".ai" / "tmp").exists() and not (orders / ".ai").exists()


def test_the_help_and_the_docstring_say_the_working_directory_decides(
    monkeypatch, capsys
):
    monkeypatch.setattr(sys, "argv", ["extract_sessions.py", "--help"])
    with pytest.raises(SystemExit):
        ex.main()
    helptext = " ".join(capsys.readouterr().out.split())
    doc = " ".join((ex.__doc__ or "").split())
    assert "working directory" in helptext and "working directory" in doc
    assert "auto-derived from the repo root" not in helptext
    assert "auto-derived from this script's location" not in doc


# --- error classification by ORIGIN tool ----------------------------------------------------
def test_content_tool_with_error_word_is_not_an_error():
    # The core false-positive fix: Read returning file content containing "Error:" is DATA.
    assert (
        ex.classify_error("Read", False, "line 1\nraise ValueError: boom\nFAILED test")
        is None
    )
    assert ex.classify_error("Grep", False, "match: Error: handling here") is None
    assert (
        ex.classify_error("WebFetch", False, "the page says Exit code 1 somewhere")
        is None
    )


def test_genuine_errors_get_correct_category():
    assert ex.classify_error("Read", True, "File does not exist.") == "path-not-found"
    assert (
        ex.classify_error("Edit", True, "File has been modified since read")
        == "edit-stale-read"
    )
    assert (
        ex.classify_error("Write", True, "File has not been read yet")
        == "edit-stale-read"
    )
    assert (
        ex.classify_error("Bash", False, "Exit code 1\nruff check failed")
        == "build-compile"
    )
    assert (
        ex.classify_error("Bash", False, "Exit code 1\npytest: 1 failed")
        == "test-failure"
    )
    assert ex.classify_error("Skill", True, "skill is disabled") == "skill-blocked"
    assert (
        ex.classify_error("Bash", False, "Exit code 127\ncommand not found")
        == "runtime-exit"
    )
    assert ex.classify_error("TodoWrite", True, "boom") == "tool-error"


# --- user-rejected: the harness's own denial sentence, anchored at the START of the result ---
# Synthetic fixtures that follow the shapes real transcripts carry. Multi-line texts are joined
# from fragments, so no ":" sits directly in front of a backslash escape in this source.
_DENIAL_OPENING = "The user doesn't want to proceed with this tool use."
_DENIAL_EXPLAINED = (
    _DENIAL_OPENING
    + " The tool use was rejected (eg. if it was a file edit, the new_string was NOT written "
    "to the file)."
)
_DENIAL_STOP = (
    " STOP what you are doing and wait for the user to tell you how to proceed."
)
_DENIAL_FORMS = {
    "plain": _DENIAL_EXPLAINED + _DENIAL_STOP,
    "with-trailing-note": "\n\n".join(
        [
            _DENIAL_EXPLAINED + _DENIAL_STOP,
            "Note: The user's next message may contain a correction or preference.",
        ]
    ),
    "with-feedback": "\n".join(
        [
            _DENIAL_EXPLAINED + " To tell you how to proceed, the user said:",
            "use the other file instead",
        ]
    ),
    "older-reason": _DENIAL_EXPLAINED
    + " The user provided the following reason for the rejection:  split this up",
}
_RIPGREP_USAGE_HEAD = "Search failed — ripgrep rejected the pattern, glob, or file type without searching:"
_RIPGREP_ERRORS = {
    "regex-parse": "\n".join(
        [
            _RIPGREP_USAGE_HEAD,
            "rg: regex parse error:",
            "    (?:foo(?!bar))",
            "         ^^^",
            "error: look-around, including look-ahead and look-behind, is not supported",
        ]
    ),
    "glob-parse": "\n".join(
        [
            _RIPGREP_USAGE_HEAD,
            "rg: error parsing glob '{a/**/*.{py,md},b/*.txt}': nested alternate groups "
            "are not allowed",
        ]
    ),
    "file-type": "\n".join([_RIPGREP_USAGE_HEAD, "rg: unrecognized file type: pyy"]),
}


def test_user_rejection_is_separate_bucket():
    assert ex.classify_error("Bash", True, _DENIAL_FORMS["plain"]) == "user-rejected"
    assert (
        ex.classify_error("Edit", True, _DENIAL_FORMS["with-feedback"])
        == "user-rejected"
    )


@pytest.mark.parametrize("form", sorted(_DENIAL_FORMS))
@pytest.mark.parametrize("origin", ["Bash", "Read", "Write", "Edit"])
def test_every_harness_denial_form_is_user_rejected(origin, form):
    """The follow-on text after the opening sentence differs by harness build (a trailing note,
    the user's own feedback, an older 'reason' form); the opening sentence is the anchor."""
    assert ex.classify_error(origin, True, _DENIAL_FORMS[form]) == "user-rejected"


@pytest.mark.parametrize("form", sorted(_DENIAL_FORMS))
def test_every_denial_form_of_a_question_dialog_is_a_closed_dialog(form):
    """Closing a question is no refusal of an action, so it has a shape and is not among them."""
    text = _DENIAL_FORMS[form]
    assert ex.environment_shape("AskUserQuestion", True, text) == "dialog-closed"
    assert ex.classify_error("AskUserQuestion", True, text) == "environment"


def test_a_denial_arriving_as_content_blocks_is_still_user_rejected():
    blocks = [{"type": "text", "text": _DENIAL_FORMS["plain"]}]
    assert ex.classify_error("Bash", True, ex.result_text(blocks)) == "user-rejected"
    # an empty first block leaves a newline in front once the blocks are joined
    padded = ex.result_text([{"type": "text", "text": ""}, *blocks])
    assert padded.startswith("\n")
    assert ex.classify_error("Bash", True, padded) == "user-rejected"


@pytest.mark.parametrize("kind", sorted(_RIPGREP_ERRORS))
def test_ripgrep_usage_errors_are_ordinary_tool_errors(kind):
    """Grep's own usage error says "ripgrep rejected the pattern". Nobody refused anything: the
    tool failed, so it belongs with the other tool errors and not in the permission bucket."""
    assert ex.classify_error("Grep", True, _RIPGREP_ERRORS[kind]) == "tool-error"


@pytest.mark.parametrize(
    ("origin", "text", "category"),
    [
        (
            "Bash",
            "Exit code 1\nerror: the remote rejected the push because the branch is protected",
            "runtime-exit",
        ),
        ("WebFetch", "The server rejected the request with status 403", "tool-error"),
        (
            "Bash",
            "Exit code 1\nerror: user rejected the credential prompt",
            "runtime-exit",
        ),
        ("Edit", "user rejected the edit", "tool-error"),
        (
            "Bash",
            "Exit code 2\nnote: the user has chosen not to continue",
            "runtime-exit",
        ),
        ("Read", "user doesn't want this file", "tool-error"),
        (
            "Bash",
            "Exit code 1\nlog line: " + _DENIAL_FORMS["plain"],
            "runtime-exit",
        ),
        # The harness stamps this sentence as a cancellation, not a denial.
        (
            "Bash",
            "The user doesn't want to take this action right now." + _DENIAL_STOP,
            "runtime-exit",
        ),
    ],
    ids=[
        "remote-rejected-the-push",
        "server-rejected-the-request",
        "quotes-user-rejected",
        "quotes-user-rejected-edit",
        "quotes-user-has-chosen-not-to",
        "quotes-user-doesnt-want",
        "denial-sentence-quoted-mid-text",
        "cancel-sentence",
    ],
)
def test_text_that_only_quotes_a_denial_phrase_is_not_a_denial(origin, text, category):
    """A phrase match anywhere in the text misfiles any error that merely quotes the phrase;
    only the harness's own sentence at the start of the result is a denial."""
    assert ex.classify_error(origin, True, text) == category


def test_hook_denials_stay_out_of_the_user_rejected_bucket():
    """A hook block is a denial but not the user's refusal, so it keeps its ordinary category."""
    hook = "PreToolUse:Bash hook error: Blocked by project policy; use the wrapper instead."
    assert ex.classify_error("Bash", True, hook) == "runtime-exit"


def test_a_denial_sentence_in_a_result_that_is_not_an_error_is_data():
    assert ex.classify_error("Read", False, _DENIAL_FORMS["plain"]) is None


def test_exit_code_zero_is_not_an_error():
    assert ex.classify_error("Bash", False, "done\nExit code 0") is None


# --- an exit code counts only where the harness writes it: the opening of the result --------
# A failed shell call comes back marked is_error, and its first line is "Exit code N" and nothing
# else; a result with no mark never opened that way in the store measured on 2026-12-16. A result
# that is no error and quotes the words further in is data: a search of this file, a digest's
# error line, a report's fenced block. Matched anywhere, 111 such results were counted as errors
# in the 2026-12-15 retrospective's window, none of them marked.
_QUOTED_EXIT_CODES = {
    "a-search-of-a-test-file": (
        'test_x.py:535:    ex.classify_error("Bash", False, "Exit code 1\\nruff failed")'
    ),
    "a-search-printing-it-mid-line": (
        "match one\nlog: the runner returned Exit code 1 here\nmatch three"
    ),
    "a-digest-error-line": "12:  -> ERROR(runtime-exit): Exit code 1\nboom",
    # at the start of a later line, so an anchor per line would still count it
    "a-fenced-block-in-a-report": (
        "## Errors\n\n```\nExit code 1\nFAILED tests/test_x.py::test_y\n```\n"
    ),
    "prose-with-a-colon": "the run passed; the earlier exit code: 2 was a flake",
}


@pytest.mark.parametrize("origin", sorted(ex.SHELL_TOOLS))
@pytest.mark.parametrize("name", sorted(_QUOTED_EXIT_CODES))
def test_a_successful_shell_result_that_quotes_an_exit_code_is_no_error(name, origin):
    assert ex.classify_error(origin, False, _QUOTED_EXIT_CODES[name]) is None


# The forms a real failing call took (2026-12-16): the code line alone, the code line and then the
# output, a three-digit code, and the leading newline that an empty first block gives a
# list-of-blocks result. Marked, each is an error by its mark; a record that carries no mark is
# still one by its opening.
_FAILING_OPENINGS = {
    "the-code-line-alone": ("Exit code 1", "runtime-exit"),
    "a-three-digit-code": ("Exit code 127\nzsh: command not found: x", "runtime-exit"),
    "a-failing-test": (
        "Exit code 1\nFAILED tests/test_x.py::test_y - AssertionError: boom",
        "test-failure",
    ),
    "after-an-empty-first-block": ("\nExit code 2\nboom", "runtime-exit"),
}


@pytest.mark.parametrize("is_error", [True, False])
@pytest.mark.parametrize("name", sorted(_FAILING_OPENINGS))
def test_a_failing_shell_result_is_still_an_error(name, is_error):
    text, category = _FAILING_OPENINGS[name]
    assert ex.classify_error("Bash", is_error, text) == category


def test_a_marked_shell_result_is_an_error_whatever_it_opens_with():
    text = "log: the runner returned Exit code 1 here"
    assert ex.classify_error("Bash", True, text) == "runtime-exit"


def test_a_quoted_exit_code_adds_no_error_to_the_counts(tmp_path, monkeypatch):
    """Both walks, the session's and a helper's: one quoting result and one failing call each,
    so each taxonomy holds the failing call alone."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "eeeeeeee-1111-2222-3333-666666666666"
    quoted = _QUOTED_EXIT_CODES["a-digest-error-line"]
    failing = "Exit code 1\nboom"
    calls = [
        _tool_call("q1", "Bash", "grep -n ERROR digest.md"),
        _tool_result("q1", quoted),
        _tool_call("f1", "Bash", "make"),
        _tool_result("f1", failing, is_error=True),
    ]
    _write_jsonl(
        sdir / f"{sid}.jsonl",
        [
            {
                "type": "user",
                "timestamp": "2026-06-20T10:00:00Z",
                "message": {"content": [{"type": "text", "text": "read the digest"}]},
            },
            *calls,
        ],
    )
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    _write_jsonl(
        subdir / "agent-1.jsonl",
        [
            {
                "type": "user",
                "message": {"content": [{"type": "text", "text": "read the digest"}]},
            },
            *calls,
        ],
    )

    agg = _run(sdir, tmp_path / "out", monkeypatch)

    for taxonomy in ("errorTaxonomy", "subAgentErrorTaxonomy"):
        counts = {c: n["count"] for c, n in agg[taxonomy]["byCategory"].items()}
        assert {c: n for c, n in counts.items() if n} == {"runtime-exit": 1}, taxonomy


# --- .NET build output is a build error -----------------------------------------------------
# MSBuild stamps a failed build "Build FAILED." and the C# compiler writes "error CS" and four
# digits, so a generic "failed" rule files a .NET build as a test failure and a bare compiler line
# as a plain non-zero exit. The samples keep their bytes exactly (the runs of spaces in the dotnet
# test summary are part of its shape), each multi-line text joined from its lines. The dotnet
# test, ruff, pytest, ripgrep and refusal samples are known positives that keep their class.
_DOTNET_BUILD_FAILED = "\n".join(
    [
        "Build FAILED.",
        "  Program.cs(12,5): error CS1002: ; expected [App.csproj]",
        "    1 Error(s)",
    ]
)
_COMPILER_ERROR_LINE = "Program.cs(12,5): error CS1002: ; expected"
_DOTNET_TEST_SUMMARY = (
    "Failed!  - Failed:     1, Passed:    41, Skipped:     0, Total:    42"
)
_RUFF_ERRORS_FOUND = "ruff check: 3 errors found"
_PYTEST_SESSION = "\n".join(["=== test session starts ===", "1 failed, 3 passed"])
_RIPGREP_OPTION_ERROR = (
    "Search failed "
    + chr(0x2014)
    + " ripgrep rejected the pattern, glob, or option: regex parse error"
)
_HARNESS_REFUSAL = _DENIAL_OPENING + " (tool use was rejected)"


@pytest.mark.parametrize(
    ("origin", "text", "category"),
    [
        ("Bash", _DOTNET_BUILD_FAILED, "build-compile"),
        ("Bash", _COMPILER_ERROR_LINE, "build-compile"),
        ("Bash", _DOTNET_TEST_SUMMARY, "test-failure"),
        ("Bash", _RUFF_ERRORS_FOUND, "build-compile"),
        ("Bash", _PYTEST_SESSION, "test-failure"),
        ("Grep", _RIPGREP_OPTION_ERROR, "tool-error"),
        ("Bash", _HARNESS_REFUSAL, "user-rejected"),
    ],
    ids=[
        "dotnet-build-failed",
        "compiler-error-line",
        "dotnet-test-summary",
        "ruff-errors-found",
        "pytest-session",
        "ripgrep-option-error",
        "harness-refusal",
    ],
)
def test_a_dotnet_build_failure_is_a_build_error_and_the_other_classes_hold(
    origin, text, category
):
    assert ex.classify_error(origin, True, text) == category


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("Build FAILED.", "build-compile"),
        ("MSBUILD : error MSB1009: Project file does not exist.", "build-compile"),
        ("error CS1002: ; expected", "build-compile"),
        (
            "Program.cs(3,7): warning CS0168: The variable 'e' is declared but never used",
            "runtime-exit",
        ),
        (
            "warning MSB3277: Found conflicts between different versions.",
            "runtime-exit",
        ),
    ],
    ids=[
        "build-failed-stamp",
        "msbuild-error",
        "compiler-error-without-file-prefix",
        "compiler-warning",
        "msbuild-warning",
    ],
)
def test_each_dotnet_build_signature_is_a_build_error_on_its_own(text, category):
    """No signature rides on another one in the same text. The same codes as warnings are near
    misses: a warning is no build error, so those texts stay a plain non-zero exit."""
    assert ex.classify_error("Bash", True, text) == category


def test_the_dotnet_build_signatures_are_read_before_the_generic_failed_rule():
    """MSBuild's own stamp holds the word the generic test rule keys on, so only the ORDER of the
    two rules decides a text that holds both. The generic half alone is a test failure; joined
    to the stamp, before it or after it, the build class must win."""
    stamp = "Build FAILED."
    generic = "1 failed, 3 passed"
    assert ex.classify_error("Bash", True, generic) == "test-failure"
    for text in (stamp, "\n".join([stamp, generic]), "\n".join([generic, stamp])):
        assert ex.classify_error("Bash", True, text) == "build-compile", text


# --- end-to-end -----------------------------------------------------------------------------
def _write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _relative_out(monkeypatch, out_dir):
    """Return `out_dir` as a path RELATIVE to a working directory the test moves into.

    main() refuses an output dir that starts with /tmp (it asks for a repo-relative one), and
    pytest's tmp_path lives under /tmp on Linux, so an absolute `tmp_path / "out"` is accepted
    on Windows and refused on the CI runner. A relative path carries no such prefix anywhere.
    """
    monkeypatch.chdir(out_dir.parent)
    return out_dir.name


def _run(session_dir, out_dir, monkeypatch, self_check=True):
    argv = [
        "extract_sessions.py",
        str(session_dir),
        _relative_out(monkeypatch, out_dir),
    ]
    if self_check:
        argv.append("--self-check")
    monkeypatch.setattr(sys, "argv", argv)
    ex.main()
    return json.loads((out_dir / "aggregate.json").read_text(encoding="utf-8"))


def test_end_to_end(tmp_path, monkeypatch):
    sdir = tmp_path / "sessions_src"
    sdir.mkdir()
    sid = "aaaaaaaa-1111-2222-3333-444444444444"

    rows = [
        {"type": "ai-title", "aiTitle": "Test session"},
        {
            "type": "user",
            "timestamp": "2026-06-20T10:00:00Z",
            "gitBranch": "main",
            "message": {"content": [{"type": "text", "text": "please fix the bug"}]},
        },
        {
            "type": "assistant",
            "timestamp": "2026-06-20T10:00:01Z",
            "message": {
                "content": [
                    {
                        "type": "thinking",
                        "thinking": "let me reconsider, actually wait",
                    },
                    {
                        "type": "tool_use",
                        "id": "t1",
                        "name": "Read",
                        "input": {"file_path": "/repo/a.py"},
                    },
                ]
            },
        },
        # content tool returns text containing "Error:" with is_error false -> NOT an error
        {
            "type": "user",
            "timestamp": "2026-06-20T10:00:02Z",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t1",
                        "content": "def f():\n  raise ValueError: nope\nError: sample",
                        "is_error": False,
                    }
                ]
            },
        },
        {
            "type": "assistant",
            "timestamp": "2026-06-20T10:00:03Z",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "t2",
                        "name": "Edit",
                        "input": {"file_path": "/repo/a.py"},
                    }
                ]
            },
        },
        # genuine stale-read error
        {
            "type": "user",
            "timestamp": "2026-06-20T10:00:04Z",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t2",
                        "content": "File has been modified since read",
                        "is_error": True,
                    }
                ]
            },
        },
        # blocked skill
        {
            "type": "assistant",
            "timestamp": "2026-06-20T10:00:05Z",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "t3",
                        "name": "Skill",
                        "input": {"skill": "plan-critic"},
                    }
                ]
            },
        },
        {
            "type": "user",
            "timestamp": "2026-06-20T10:00:06Z",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t3",
                        "content": "disabled",
                        "is_error": True,
                    }
                ]
            },
        },
        # AskUserQuestion capture
        {
            "type": "assistant",
            "timestamp": "2026-06-20T10:00:07Z",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "t4",
                        "name": "AskUserQuestion",
                        "input": {
                            "questions": [{"question": "Which approach do you prefer?"}]
                        },
                    }
                ]
            },
        },
        "a bare JSON string line (valid JSON, non-object) must be skipped",
    ]
    _write_jsonl(sdir / f"{sid}.jsonl", rows)
    # append a TRULY malformed (non-JSON) line — must be skipped without dropping the session
    with open(sdir / f"{sid}.jsonl", "a", encoding="utf-8") as fh:
        fh.write("THIS IS NOT JSON {{{\n")

    # session with zero real user messages -> must be skipped
    _write_jsonl(
        sdir / "bbbbbbbb-0000.jsonl",
        [
            {
                "type": "assistant",
                "timestamp": "2026-06-20T09:00:00Z",
                "message": {"content": [{"type": "text", "text": "hi"}]},
            },
        ],
    )

    # nested sub-agent transcript + meta sidecar
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    _write_jsonl(
        subdir / "agent-x.jsonl",
        [
            {
                "type": "user",
                "message": {"content": [{"type": "text", "text": "sub goal"}]},
            },
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "sub work"}]},
            },
        ],
    )
    (subdir / "agent-x.meta.json").write_text(
        json.dumps({"agentType": "Explore", "description": "find files"}),
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    agg = _run(sdir, out_dir, monkeypatch)

    # schema contract
    for k in ex.SCHEMA_KEYS["top"]:
        assert k in agg
    assert agg["schemaVersion"] == ex.SCHEMA_VERSION
    assert len(agg["sessions"]) == 1, "0-user session must be skipped"
    s = agg["sessions"][0]
    for k in ex.SCHEMA_KEYS["session"]:
        assert k in s

    # false positive eliminated: the Read content with 'Error:' is NOT counted
    assert agg["errorTaxonomy"]["byCategory"]["tool-error"]["count"] == 0
    assert agg["errorTaxonomy"]["byCategory"]["edit-stale-read"]["count"] == 1
    assert s["errorsByCategory"].get("edit-stale-read") == 1
    assert s["behavior"]["staleReadEdits"] == 1

    # captures
    assert s["counts"]["userMsgs"] == 1
    assert "Which approach do you prefer?" in s["askUserQuestions"]
    assert any(
        si["skill"] == "plan-critic" and si["blocked"] for si in s["skillInvocations"]
    )
    assert s["backtrackingMarkers"] >= 2  # "let me reconsider", "actually", "wait"

    # sub-agent walk + meta sidecar
    assert s["subAgents"]["count"] == 1
    assert s["subAgents"]["agents"][0]["type"] == "Explore"
    assert agg["stats"]["subAgent"]["files"] == 1
    # a no-error sub-agent is still emitted as a top-by-bytes high-signal transcript
    assert s["subAgents"]["errorsByCategory"] == {}
    assert s["subAgents"]["transcriptsEmitted"] == 1
    hs = s["subAgents"]["highSignal"][0]
    assert Path(hs["transcriptPath"]).is_file()

    # `bytes` is the RAW source size; `emittedBytes` is the redacted digest actually on disk.
    # Regression guard: the 2026-08-01 retro found 4 of 6 analysts budgeting reads from `bytes`
    # (400-700 KB) for files that were 10-13 KB, because only `bytes` was reported. Assert both
    # exist AND that emittedBytes tracks the real file — not a copy of `bytes`.
    # Exact file size is the strong guard: a field that merely copied `bytes` could not satisfy
    # it. NOTE: `emittedBytes < bytes` is deliberately NOT asserted — it is not an invariant.
    # The emitted file carries a ~150-byte header, so for a small transcript the digest is
    # LARGER than its source (this fixture: 195 emitted vs 169 raw). The size cap only bites on
    # real transcripts, where the ratio runs 1.6-2.6%.
    assert hs["emittedBytes"] == Path(hs["transcriptPath"]).stat().st_size
    assert hs["emittedBytes"] > 0
    sel = agg["subAgentDeepDiveCandidates"]["selected"]
    assert sel and all("emittedBytes" in c and "bytes" in c for c in sel)

    # transcript artifact written + absolute path
    assert Path(s["transcriptPath"]).is_file()
    assert (out_dir / "sessions").glob("*.md")


def test_output_dir_rejects_system_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["extract_sessions.py", str(tmp_path), "/tmp/retro"]
    )
    with pytest.raises(SystemExit):
        ex.main()


def test_main_omitting_session_dir_uses_autoderivation(tmp_path, monkeypatch):
    # When the session_dir positional is OMITTED, main() must call _derive_session_dir() — not treat
    # output_dir as the session dir. Monkeypatch the derivation to a controlled fixture so the test
    # is deterministic (no dependency on the real ~/.claude/projects/ layout).
    sdir = tmp_path / "derived_src"
    sdir.mkdir()
    _write_jsonl(
        sdir / "dddddddd-1111-2222-3333-666666666666.jsonl",
        [
            {
                "type": "user",
                "timestamp": "2026-06-20T10:00:00Z",
                "gitBranch": "main",
                "message": {"content": [{"type": "text", "text": "hello"}]},
            }
        ],
    )
    monkeypatch.setattr(ex, "_derive_session_dir", lambda: sdir)
    out_dir = tmp_path / "out"
    # ONE positional only (output_dir) — the omitted session_dir forces the derivation branch.
    monkeypatch.setattr(
        sys,
        "argv",
        ["extract_sessions.py", _relative_out(monkeypatch, out_dir), "--self-check"],
    )
    ex.main()
    agg = json.loads((out_dir / "aggregate.json").read_text(encoding="utf-8"))
    assert agg["stats"]["totalSessions"] == 1
    assert agg["generatedFor"]["sessionDir"] == str(sdir)


def test_self_check_detects_a_leak(tmp_path):
    # write an artifact with an unredacted secret and confirm the leak gate catches it
    (tmp_path / "sessions").mkdir()
    (tmp_path / "aggregate.json").write_text(
        '{"x":"sk-abcdefghij1234567890leak"}', encoding="utf-8"
    )
    leaks, scanned = ex.self_check(tmp_path)
    assert leaks, "self_check must flag an unredacted sk- key"
    assert scanned == 1, f"expected 1 file scanned, got {scanned}"


def test_self_check_scans_emitted_subagent_transcripts(tmp_path):
    # a leak inside an emitted sub-agent transcript must also be caught (rglob coverage)
    sub = tmp_path / "sessions" / "sub" / "sid"
    sub.mkdir(parents=True)
    (tmp_path / "aggregate.json").write_text("{}", encoding="utf-8")
    (sub / "agent-1.md").write_text(
        "ASSISTANT: leaked sk-abcdefghij1234567890SECRET", encoding="utf-8"
    )
    leaks, scanned = ex.self_check(tmp_path)
    assert leaks, (
        "self_check must scan sessions/sub/**/*.md, not just top-level transcripts"
    )
    assert scanned == 2, f"expected aggregate.json + the sub transcript, got {scanned}"


def test_subagent_taxonomy_emission_and_redaction(tmp_path, monkeypatch):
    """Sub-agent internals: errors are classified + counted, a redacted transcript is emitted for
    high-signal agents, the emitted transcript is redacted, and --self-check covers it."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "cccccccc-1111-2222-3333-555555555555"
    _write_jsonl(
        sdir / f"{sid}.jsonl",
        [
            {
                "type": "user",
                "timestamp": "2026-06-20T10:00:00Z",
                "gitBranch": "main",
                "message": {"content": [{"type": "text", "text": "do research"}]},
            },
            {
                "type": "assistant",
                "timestamp": "2026-06-20T10:00:01Z",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "a1",
                            "name": "Agent",
                            "input": {"description": "verify sources"},
                        }
                    ]
                },
            },
        ],
    )
    # sub-agent transcript: a path-not-found error + a SECRET in the tool output
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    _write_jsonl(
        subdir / "agent-1.jsonl",
        [
            {
                "type": "user",
                "message": {"content": [{"type": "text", "text": "verify sources"}]},
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "r1",
                            "name": "Read",
                            "input": {"file_path": "/repo/missing.md"},
                        }
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "r1",
                            "content": "File does not exist. token sk-abcdefghij1234567890SECRET",
                            "is_error": True,
                        }
                    ]
                },
            },
        ],
    )
    (subdir / "agent-1.meta.json").write_text(
        json.dumps({"agentType": "general-purpose", "description": "verify sources"}),
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    # _run passes --self-check → main() sys.exit(3) if the emitted sub-agent transcript leaks
    agg = _run(sdir, out_dir, monkeypatch)

    # taxonomy rolled up to the aggregate
    assert agg["subAgentErrorTaxonomy"]["byCategory"]["path-not-found"]["count"] == 1
    assert agg["subAgentErrorTaxonomy"]["totalAgents"] == 1
    assert agg["subAgentErrorTaxonomy"]["agentsWithErrors"] == 1
    assert agg["subAgentErrorTaxonomy"]["transcriptsEmitted"] == 1

    s = agg["sessions"][0]
    assert s["subAgents"]["errorsByCategory"].get("path-not-found") == 1
    assert s["subAgents"]["agentsWithErrors"] == 1
    assert s["subAgents"]["transcriptsEmitted"] == 1

    # emitted transcript exists at an absolute path AND is redacted
    hs = s["subAgents"]["highSignal"]
    assert len(hs) == 1
    sub_md = Path(hs[0]["transcriptPath"])
    assert sub_md.is_file()
    body = sub_md.read_text(encoding="utf-8")
    assert "sk-abcdefghij" not in body, (
        "secret must be redacted in emitted sub-agent transcript"
    )
    assert "ERROR(path-not-found)" in body
    leaks, scanned = ex.self_check(out_dir)
    assert not leaks, "no leaks expected after redaction"
    assert scanned, "a clean result over ZERO scanned files is not a pass"


# --- schema v4 additions ----------------------------------------------------------------------
def _minimal_session_rows(ts="2026-06-20T10:00:00Z", extra=None):
    rows = [
        {
            "type": "user",
            "timestamp": ts,
            "gitBranch": "main",
            "message": {"content": [{"type": "text", "text": "hello agent"}]},
        },
    ]
    rows.extend(extra or [])
    return rows


def test_slash_commands_captured_and_merged(tmp_path, monkeypatch):
    """v4: user-typed /skill runs (<command-name> pseudo-user messages) are captured per
    session and merged into stats.skillsUsed with an invocation-mode breakdown."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    cmd_text = (
        "<command-name>/session-retrospective</command-name>\n"
        "<command-message>session-retrospective</command-message>\n"
        "<command-args>--since 2026-06-01</command-args>"
    )
    rows = _minimal_session_rows(
        extra=[
            {
                "type": "user",
                "timestamp": "2026-06-20T10:00:05Z",
                "message": {"content": [{"type": "text", "text": cmd_text}]},
            },
        ]
    )
    _write_jsonl(sdir / "eeeeeeee-1111-2222-3333-777777777777.jsonl", rows)
    agg = _run(sdir, tmp_path / "out", monkeypatch)

    s = agg["sessions"][0]
    assert s["slashCommands"] == [
        {
            "command": "session-retrospective",
            "args": "--since 2026-06-01",
            "by": "operator",
        }
    ]
    assert s["counts"]["userMsgs"] == 1, "command pseudo-message must NOT count as a userMsg"
    assert "session-retrospective" in agg["stats"]["skillsUsed"]
    assert agg["stats"]["skillInvocationModes"]["session-retrospective"] == {
        "user": 1,
        "model": 0,
        "harness": 0,
    }


def _skill_load(call_id, skill, is_error=False):
    """A Skill-tool call and its result."""
    return [
        _tool_call_with_input(call_id, "Skill", {"skill": skill}),
        _tool_result(call_id, f"Launching skill: {skill}", is_error=is_error),
    ]


def test_skill_loads_inside_subagents_are_counted_apart_from_the_main_thread(
    tmp_path, monkeypatch
):
    """A helper's Skill-tool loads went uncounted. They have keys of their own, per session and
    per skill, so skillsUsed, skillInvocationModes and skillsBlocked keep meaning the main
    thread and none of their counts moves."""
    sdir = tmp_path / "src"
    sid = "skl00001-0000-0000-0000-000000000000"
    _write_rows_deep(
        sdir / f"{sid}.jsonl",
        _minimal_session_rows(extra=_skill_load("m1", "post-task-review")),
    )
    _write_rows_deep(
        sdir / sid / "subagents" / "agent-s.jsonl",
        [
            _A_TASK,
            *_skill_load("s1", "task-learnings"),
            *_skill_load("s2", "commit-message", is_error=True),
        ],
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    s = agg["sessions"][0]
    assert s["skillInvocations"] == [{"skill": "post-task-review", "blocked": False}]
    assert s["subAgents"]["skillInvocations"] == [
        {"skill": "task-learnings", "blocked": False},
        {"skill": "commit-message", "blocked": True},
    ]
    stats = agg["stats"]
    assert stats["subAgentSkillInvocations"] == {
        "commit-message": {"invoked": 1, "blocked": 1},
        "task-learnings": {"invoked": 1, "blocked": 0},
    }
    assert stats["skillsUsed"] == ["post-task-review"]
    assert stats["skillInvocationModes"] == {
        "post-task-review": {"user": 0, "model": 1, "harness": 0}
    }
    assert stats["skillsBlocked"] == []


def test_the_aggregate_adds_up_sub_agent_skill_loads_over_sessions(
    tmp_path, monkeypatch
):
    """One skill loaded by a helper of each of two sessions, once refused: the roll-up adds the
    sessions up rather than keeping one of them."""
    sdir = tmp_path / "src"
    for sid, is_error in (
        ("skl00002-0000-0000-0000-000000000000", False),
        ("skl00003-0000-0000-0000-000000000000", True),
    ):
        _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows())
        _write_rows_deep(
            sdir / sid / "subagents" / "agent-s.jsonl",
            [_A_TASK, *_skill_load("s1", "task-learnings", is_error=is_error)],
        )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert agg["stats"]["subAgentSkillInvocations"] == {
        "task-learnings": {"invoked": 2, "blocked": 1}
    }


def test_models_and_compactions_captured(tmp_path, monkeypatch):
    """v4: per-session assistant model ids and compact_boundary count."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    rows = _minimal_session_rows(
        extra=[
            {
                "type": "assistant",
                "timestamp": "2026-06-20T10:00:01Z",
                "message": {
                    "model": "claude-fable-5",
                    "content": [{"type": "text", "text": "working on it"}],
                },
            },
            {"type": "system", "subtype": "compact_boundary", "compactMetadata": {}},
            {"type": "system", "subtype": "compact_boundary", "compactMetadata": {}},
        ]
    )
    _write_jsonl(sdir / "ffffffff-1111-2222-3333-888888888888.jsonl", rows)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    s = agg["sessions"][0]
    assert s["models"] == {"claude-fable-5": 1}
    assert s["compactions"] == 2


def _tool_error_rows(results):
    """Assistant tool_use + user tool_result(is_error) row pairs for (tool, result text) pairs."""
    rows = []
    for i, (name, text) in enumerate(results):
        tid = f"toolu_{i}"
        rows.append(
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "id": tid, "name": name, "input": {}}
                    ]
                },
            }
        )
        rows.append(
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": tid,
                            "is_error": True,
                            "content": text,
                        }
                    ]
                },
            }
        )
    return rows


def test_user_rejected_count_is_every_hit_not_the_capped_sample_list(
    tmp_path, monkeypatch
):
    """The per-session sample list is capped at SAMPLES_PER_CATEGORY, and the aggregate count
    used to add up the list lengths, so a session with more hits than the cap was undercounted."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    many = ex.SAMPLES_PER_CATEGORY + 2
    few = 2
    denial = ("Bash", _DENIAL_FORMS["plain"])
    _write_jsonl(
        sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl",
        _minimal_session_rows(extra=_tool_error_rows([denial] * many)),
    )
    _write_jsonl(
        sdir / "bbbb2222-0000-0000-0000-000000000000.jsonl",
        _minimal_session_rows(
            ts="2026-06-21T10:00:00Z", extra=_tool_error_rows([denial] * few)
        ),
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)

    tax = agg["errorTaxonomy"]["userRejected"]
    assert tax["count"] == many + few
    assert sorted(tax["sessions"]) == ["aaaa1111", "bbbb2222"]
    # the samples stay a capped subset, and the bucket keeps its shape
    assert len(tax["samples"]) < tax["count"]
    assert set(tax) == {"count", "sessions", "samples"}
    # the true number is also carried on each session; the bucket stays out of the categories
    hits = {s["sessionId"][:8]: s["userRejected"] for s in agg["sessions"]}
    assert hits == {"aaaa1111": many, "bbbb2222": few}
    assert all("user-rejected" not in s["errorsByCategory"] for s in agg["sessions"])


def test_a_subagent_with_only_a_ripgrep_error_is_error_bearing(tmp_path, monkeypatch):
    """Dropped from the permission bucket, a ripgrep usage error is an ordinary tool error: the
    sub-agent that hit it is now error-bearing, which also decides which digests get emitted."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "cccc3333-0000-0000-0000-000000000000"
    _write_jsonl(sdir / f"{sid}.jsonl", _minimal_session_rows())
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    _write_jsonl(
        subdir / "agent-rg.jsonl",
        [
            {
                "type": "user",
                "message": {"content": [{"type": "text", "text": "search"}]},
            },
            *_tool_error_rows([("Grep", _RIPGREP_ERRORS["regex-parse"])]),
        ],
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    sub = agg["sessions"][0]["subAgents"]
    assert sub["errorsByCategory"] == {"tool-error": 1}
    assert sub["agentsWithErrors"] == 1
    assert agg["subAgentErrorTaxonomy"]["byCategory"]["tool-error"]["count"] == 1


def test_deep_dive_candidate_selection_rule():
    """v4: deterministic Phase-3 selection — qualify, rank, cap, no silent drop."""

    def fake(sid, tool_use, user_msgs=0, tbytes=0):
        return {
            "sessionId": sid,
            "transcriptPath": f"/abs/{sid}.md",
            "counts": {"toolUse": tool_use, "userMsgs": user_msgs},
            "transcriptBytes": tbytes,
        }

    sessions = [fake(f"s{i:02d}", 100 - i) for i in range(9)]  # 9 qualifiers by toolUse
    sessions.append(fake("s-low", 3, user_msgs=1))  # does not qualify
    sessions.append(fake("s-msgs", 3, user_msgs=6))  # qualifies via userMsgs
    result = ex.select_deep_dive(sessions)
    assert len(result["selected"]) == ex.DEEP_DIVE_CAP
    assert [c["sessionId"] for c in result["selected"]] == [f"s{i:02d}" for i in range(8)]
    over = {c["sessionId"] for c in result["overCap"]}
    assert over == {"s08", "s-msgs"}, "qualifiers beyond the cap must be listed, not dropped"
    assert "toolUse" in result["selectionRule"]
    # tie-break: equal toolUse -> larger transcriptBytes first
    tied = [fake("a", 50, tbytes=10), fake("b", 50, tbytes=99)]
    sel = ex.select_deep_dive(tied)["selected"]
    assert [c["sessionId"] for c in sel] == ["b", "a"]


def test_subagent_deep_dive_and_error_agents_not_emitted(tmp_path, monkeypatch):
    """v4: with more error-bearing sub-agents than the emission cap, the overflow
    count is recorded per session, and the aggregate emits a ranked, capped candidate list."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "99999999-1111-2222-3333-000000000000"
    _write_jsonl(sdir / f"{sid}.jsonl", _minimal_session_rows())
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    n_agents = 10
    for i in range(n_agents):
        _write_jsonl(
            subdir / f"agent-{i:02d}.jsonl",
            [
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "id": "r1",
                                "name": "Read",
                                "input": {"file_path": f"/repo/missing-{i}.md"},
                            }
                        ]
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": "r1",
                                "content": "File does not exist." + "x" * (i * 10),
                                "is_error": True,
                            }
                        ]
                    },
                },
            ],
        )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    s = agg["sessions"][0]
    assert s["subAgents"]["agentsWithErrors"] == n_agents
    assert s["subAgents"]["transcriptsEmitted"] == ex.MAX_SUBAGENT_EMIT_PER_SESSION
    assert (
        s["subAgents"]["errorAgentsNotEmitted"]
        == n_agents - ex.MAX_SUBAGENT_EMIT_PER_SESSION
    )
    cands = agg["subAgentDeepDiveCandidates"]
    assert len(cands["selected"]) == ex.SUBAGENT_DEEPDIVE_CAP
    assert (
        len(cands["overCap"])
        == ex.MAX_SUBAGENT_EMIT_PER_SESSION - ex.SUBAGENT_DEEPDIVE_CAP
    )
    assert all(Path(c["transcriptPath"]).is_file() for c in cands["selected"])


# --- per-parent limit on the sub-agent deep-dive picks -----------------------------------------
# One parent that fans out widely used to take almost every slot, so the picks said little
# about the other parents. A parent's later candidates now wait while any other candidate
# remains, and a slot still free after that pass is filled from those that waited.
def _pick_session(parent, rows):
    """A session that carries emitted high-signal sub-agents, as select_subagent_deep_dive reads
    them. Each row is (file, errorCount, bytes)."""
    return {
        "sessionId": parent,
        "subAgents": {
            "highSignal": [
                {
                    "file": name,
                    "transcriptPath": f"/abs/{parent}/{name}",
                    "errorsByCategory": {"tool-error": errors},
                    "bytes": size,
                    "emittedBytes": size // 40,
                }
                for name, errors, size in rows
            ]
        },
    }


def _pick_ids(entries):
    return [(e["parentSessionId"], e["file"]) for e in entries]


# pA holds the five best candidates; pB and pC hold three each, ranked between them and below
# them. Every error count differs, so the ranking needs no tie-break.
_PICK_ROWS = {
    "pA": [(f"a{i}.md", 20 - i, 1000) for i in range(5)],
    "pB": [("b0.md", 15, 1000), ("b1.md", 13, 1000), ("b2.md", 11, 1000)],
    "pC": [("c0.md", 14, 1000), ("c1.md", 12, 1000), ("c2.md", 10, 1000)],
}


def _picks_fixture():
    return [_pick_session(parent, rows) for parent, rows in _PICK_ROWS.items()]


def test_the_pick_fixtures_assume_a_limit_of_four_of_six():
    """The fixtures below spell out who is picked, so they are written for these two numbers:
    retuning either one starts here."""
    assert ex.SUBAGENT_DEEPDIVE_PER_PARENT_CAP == 4
    assert ex.SUBAGENT_DEEPDIVE_CAP == 6
    assert ex.SUBAGENT_DEEPDIVE_PER_PARENT_CAP < ex.SUBAGENT_DEEPDIVE_CAP


def test_a_parents_later_picks_give_their_slots_to_other_parents():
    """pA holds the five best candidates: its fifth waits while others remain, so pB and pC
    each take a slot. The old ranking gave pA five of the six."""
    result = ex.select_subagent_deep_dive(_picks_fixture())
    assert _pick_ids(result["selected"]) == [
        ("pA", "a0.md"),
        ("pA", "a1.md"),
        ("pA", "a2.md"),
        ("pA", "a3.md"),
        ("pB", "b0.md"),
        ("pC", "c0.md"),
    ]
    assert _pick_ids(result["overCap"]) == [
        ("pA", "a4.md"),
        ("pB", "b1.md"),
        ("pC", "c1.md"),
        ("pB", "b2.md"),
        ("pC", "c2.md"),
    ]


def test_a_free_slot_is_filled_from_the_waiting_picks_in_rank_order():
    """pA has six candidates and pB one: after the pass one slot is still free, and the best
    waiting pick of pA takes it, not the worst. The old ranking left pB out."""
    sessions = [
        _pick_session("pA", [(f"a{i}.md", 20 - i, 1000) for i in range(6)]),
        _pick_session("pB", [("b0.md", 10, 1000)]),
    ]
    result = ex.select_subagent_deep_dive(sessions)
    assert _pick_ids(result["selected"]) == [
        ("pA", "a0.md"),
        ("pA", "a1.md"),
        ("pA", "a2.md"),
        ("pA", "a3.md"),
        ("pA", "a4.md"),
        ("pB", "b0.md"),
    ]
    assert _pick_ids(result["overCap"]) == [("pA", "a5.md")]


def test_one_busy_parent_alone_still_fills_every_slot():
    """The control for the fill pass: with no other candidate nothing may wait and leave a slot
    empty. A limit with no fill would pick four here, not six, so this holds on the old
    ranking and on the new one."""
    sessions = [_pick_session("pA", [(f"a{i}.md", 20 - i, 1000) for i in range(8)])]
    result = ex.select_subagent_deep_dive(sessions)
    assert _pick_ids(result["selected"]) == [("pA", f"a{i}.md") for i in range(6)]
    assert _pick_ids(result["overCap"]) == [("pA", "a6.md"), ("pA", "a7.md")]


def test_the_pick_lists_keep_their_shape_and_lose_nobody():
    """Both lists keep rank order and their keys, together they hold every candidate once, and
    the order the sessions arrive in changes nothing."""
    sessions = _picks_fixture()
    result = ex.select_subagent_deep_dive(sessions)
    total = sum(len(rows) for rows in _PICK_ROWS.values())
    every = _pick_ids(result["selected"]) + _pick_ids(result["overCap"])
    assert len(every) == len(set(every)) == total, "a candidate was lost or repeated"
    selected_keys = {
        "parentSessionId",
        "file",
        "transcriptPath",
        "errorCount",
        "bytes",
        "emittedBytes",
    }
    over_keys = {"parentSessionId", "file", "errorCount"}
    assert all(set(e) == selected_keys for e in result["selected"])
    assert all(set(e) == over_keys for e in result["overCap"])
    for name in ("selected", "overCap"):
        errors = [e["errorCount"] for e in result[name]]
        assert errors == sorted(errors, reverse=True), f"{name} left rank order"
    assert ex.select_subagent_deep_dive(sessions[::-1]) == result
    assert ex.select_subagent_deep_dive(sessions[1:] + sessions[:1]) == result


def test_the_selection_rule_names_the_limit_per_parent():
    empty = ex.select_subagent_deep_dive([])
    assert empty["selected"] == [] and empty["overCap"] == []
    rule = empty["selectionRule"]
    assert "per parent session while others remain" in rule
    limit = ex.SUBAGENT_DEEPDIVE_PER_PARENT_CAP
    assert f"at most {limit} per parent session while others remain" in rule
    assert f"top {ex.SUBAGENT_DEEPDIVE_CAP}" in rule


def _write_error_agents(subdir, count, pad_base):
    """`count` sub-agents that each hit one error. The error count is 1 for all, so the bytes
    rank them: agent i carries `pad_base + 10 * i` more characters than the bare error."""
    subdir.mkdir(parents=True)
    for i in range(count):
        read = {
            "type": "tool_use",
            "id": "r1",
            "name": "Read",
            "input": {"file_path": f"/repo/missing-{i}.md"},
        }
        failed = {
            "type": "tool_result",
            "tool_use_id": "r1",
            "content": "File does not exist." + "x" * (pad_base + 10 * i),
            "is_error": True,
        }
        _write_jsonl(
            subdir / f"agent-{i:02d}.jsonl",
            [
                {"type": "assistant", "message": {"content": [read]}},
                {"type": "user", "message": {"content": [failed]}},
            ],
        )


def test_the_extractor_limits_one_parents_share_of_the_sub_agent_picks(
    tmp_path, monkeypatch
):
    """End to end, through the emitter: every sub-agent of `big` is larger than any of `small`,
    so the old ranking gave `big` all six slots. It keeps four and `small` gets two."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    big = "aaaa1111-0000-0000-0000-000000000000"
    small = "bbbb2222-0000-0000-0000-000000000000"
    for sid, count, pad_base in ((big, 8, 400), (small, 3, 0)):
        _write_jsonl(sdir / f"{sid}.jsonl", _minimal_session_rows())
        _write_error_agents(sdir / sid / "subagents", count, pad_base)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    emitted = sorted(s["subAgents"]["transcriptsEmitted"] for s in agg["sessions"])
    assert emitted == [3, 8], "the fixture no longer emits every sub-agent"
    cands = agg["subAgentDeepDiveCandidates"]
    assert _pick_ids(cands["selected"]) == [
        (big, "agent-07.md"),
        (big, "agent-06.md"),
        (big, "agent-05.md"),
        (big, "agent-04.md"),
        (small, "agent-02.md"),
        (small, "agent-01.md"),
    ]
    assert len(cands["overCap"]) == 11 - len(cands["selected"])
    assert "per parent session while others remain" in cands["selectionRule"]
    assert all(Path(c["transcriptPath"]).is_file() for c in cands["selected"])


def test_check_file_gate(tmp_path, monkeypatch):
    """v4: --check-file runs the leak patterns over one file (report-privacy gate)."""
    leaky = tmp_path / "draft.md"
    leaky.write_text("finding cites sk-abcdefghij1234567890LEAK", encoding="utf-8")
    clean = tmp_path / "clean.md"
    clean.write_text("all findings redacted", encoding="utf-8")

    assert ex.check_file(leaky), "leak must be detected"
    assert ex.check_file(clean) == []
    assert ex.check_file(tmp_path / "missing.md"), "unreadable target fails closed"

    monkeypatch.setattr(sys, "argv", ["extract_sessions.py", "--check-file", str(leaky)])
    with pytest.raises(SystemExit) as exc:
        ex.main()
    assert exc.value.code == 3
    monkeypatch.setattr(sys, "argv", ["extract_sessions.py", "--check-file", str(clean)])
    ex.main()  # returns without SystemExit


def test_prescan_skips_out_of_range_and_falls_back(tmp_path, monkeypatch):
    """v4: clearly out-of-range sessions are skipped BEFORE processing (no transcript
    written); sessions with undeterminable dates are still fully parsed (never silently skipped)."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    _write_jsonl(
        sdir / "old00000-1111-2222-3333-111111111111.jsonl",
        _minimal_session_rows(ts="2026-01-05T10:00:00Z"),
    )
    _write_jsonl(
        sdir / "new00000-1111-2222-3333-222222222222.jsonl",
        _minimal_session_rows(ts="2026-06-20T10:00:00Z"),
    )
    # no timestamps at all -> prescan undeterminable -> full parse -> included
    _write_jsonl(
        sdir / "nots0000-1111-2222-3333-333333333333.jsonl",
        [
            {
                "type": "user",
                "message": {"content": [{"type": "text", "text": "hi there"}]},
            }
        ],
    )
    out_dir = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(sdir),
            _relative_out(monkeypatch, out_dir),
            "--since",
            "2026-06-01",
        ],
    )
    ex.main()
    agg = json.loads((out_dir / "aggregate.json").read_text(encoding="utf-8"))
    ids = {s["sessionId"][:8] for s in agg["sessions"]}
    assert ids == {"new00000", "nots0000"}
    written = {p.stem[:8] for p in (out_dir / "sessions").glob("*.md")}
    assert "old00000" not in written, "out-of-range session must be skipped pre-parse"


def test_stale_transcripts_cleared_between_runs(tmp_path, monkeypatch):
    """v4: leftover transcripts from a previous run are cleared (with a notice), so
    Phase-5 grep verification can't hit stale files."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    _write_jsonl(
        sdir / "aaaa0000-1111-2222-3333-444444444444.jsonl", _minimal_session_rows()
    )
    out_dir = tmp_path / "out"
    _run(sdir, out_dir, monkeypatch)
    stale = out_dir / "sessions" / "stale-leftover.md"
    stale.write_text("from an old run", encoding="utf-8")
    _run(sdir, out_dir, monkeypatch)
    assert not stale.exists()
    assert list((out_dir / "sessions").glob("*.md")), "fresh transcripts still written"


# --- session scoping + interaction digest ---------------------------------------------------
def _user_session(dirpath, sid, texts, mtime=None):
    """Minimal one-session transcript of user turns; optionally pin mtime for scope tests."""
    p = dirpath / f"{sid}.jsonl"
    _write_jsonl(
        p,
        [
            {
                "type": "user",
                "timestamp": "2026-08-14T00:00:00Z",
                "gitBranch": "test-branch",
                "message": {"content": [{"type": "text", "text": t}]},
            }
            for t in texts
        ],
    )
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def _fake_sess(rereads=(), cmds=(), errors=None):
    return {
        "sessionId": "aaaa1111-0000-0000-0000-000000000000",
        "gitBranch": "test-branch",
        "counts": {
            "userMsgs": 4,
            "assistantMsgs": 4,
            "toolUse": 30,
            "toolResult": 30,
            "thinking": 2,
        },
        "compactions": 0,
        "errorsByCategory": dict(errors or {}),
        "behavior": {
            "reReads": [{"file": f, "count": c} for f, c in rereads],
            "repeatedCommands": [{"cmd": c, "count": n} for c, n in cmds],
            "buildTestLoops": [],
            "staleReadEdits": 0,
        },
    }


def test_resolve_session_scope_exact_and_unique_prefix(tmp_path):
    _user_session(tmp_path, "aaaa1111-0000-0000-0000-000000000000", ["a"], mtime=1000)
    _user_session(tmp_path, "bbbb2222-0000-0000-0000-000000000000", ["b"], mtime=2000)
    exact = ex.resolve_session_scope(tmp_path, "aaaa1111-0000-0000-0000-000000000000")
    assert exact.stem.startswith("aaaa1111")
    assert ex.resolve_session_scope(tmp_path, "bbbb2222").stem.startswith("bbbb2222")


def test_resolve_session_scope_unknown_id_exits(tmp_path):
    _user_session(tmp_path, "aaaa1111-0000-0000-0000-000000000000", ["a"], mtime=1000)
    with pytest.raises(SystemExit) as e:
        ex.resolve_session_scope(tmp_path, "does-not-exist")
    assert e.value.code == 2


def test_resolve_session_scope_ambiguous_prefix_exits(tmp_path):
    _user_session(tmp_path, "dupe-aaaa", ["a"], mtime=1000)
    _user_session(tmp_path, "dupe-bbbb", ["b"], mtime=2000)
    with pytest.raises(SystemExit) as e:
        ex.resolve_session_scope(tmp_path, "dupe")
    assert e.value.code == 2


def test_resolve_session_current_fails_closed_when_ambiguous(tmp_path):
    """The load-bearing safety property.

    Parallel sessions are routine in this checkout — verified live on 2026-08-14, where FOUR
    transcripts had been written within 180s and newest-mtime pointed at an unrelated session.
    Guessing would produce a learnings entry confidently describing work this session never did,
    so ambiguity must fail closed rather than pick.
    """
    now = 1_700_000_000
    _user_session(tmp_path, "aaaa1111-mine", ["mine"], mtime=now)
    _user_session(tmp_path, "bbbb2222-theirs", ["theirs"], mtime=now - 5)
    with pytest.raises(SystemExit) as e:
        ex.resolve_session_scope(tmp_path, "current")
    assert e.value.code == 4, "ambiguous 'current' must exit 4, not silently pick the newest"


def test_resolve_session_current_picks_newest_when_unambiguous(tmp_path):
    now = 1_700_000_000
    _user_session(
        tmp_path, "aaaa1111-old", ["old"], mtime=now - ex.CURRENT_AMBIGUITY_WINDOW_S - 60
    )
    newest = _user_session(tmp_path, "bbbb2222-new", ["new"], mtime=now)
    assert ex.resolve_session_scope(tmp_path, "current") == newest


def test_is_human_turn_filters_injected_machinery():
    # Measured on a live session: 4 of 10 user-channel messages were these shapes, enough to
    # make the re-ask read useless (a reader would be scanning skill prose, not human asks).
    assert ex._is_human_turn("please fix the failing test")
    assert not ex._is_human_turn("Base directory for this skill: /x/y\n# Some Skill")
    assert not ex._is_human_turn("<task-notification>done</task-notification>")
    assert not ex._is_human_turn("ARGUMENTS: --since 2026-01-01")
    assert not ex._is_human_turn("")


# The four harness-injected user events: real first lines, synthetic bodies. Each body carries a
# word the corrections sweep looks for, so an un-skipped one would surface as a "correction".
_INJECTED_TURNS = {
    "workflow-authoring header": "\n\n".join(
        [
            "# Workflow authoring reference",
            "Read this before you change a script. Never rely on memory; fix gaps instead.",
        ]
    ),
    "session-continuation notice": "\n\n".join(
        [
            "This session is being continued from a previous conversation that ran out "
            "of context.",
            "Summary: fix the build, do not revert the migration.",
        ]
    ),
    "peer-message notice": "\n\n".join(
        [
            "Another Claude session sent a message:",
            "please do not change the schema, fix the test again",
        ]
    ),
    "safety-classifier stop notice": (
        "Your response above was stopped by a safety classifier — this is not a tool or "
        "API error. Do not produce that content again, even reworded."
    ),
}


@pytest.mark.parametrize("kind", sorted(_INJECTED_TURNS))
def test_harness_injected_turns_are_not_human_turns(kind):
    text = _INJECTED_TURNS[kind]
    assert not ex._is_human_turn(text)
    # SYSTEM_PREFIXES must not move: these still arrive as user-channel messages for
    # counts.userMsgs (see the test below), which the deep-dive selection reads.
    assert ex.is_real_user_text(text)


def test_digest_lists_only_the_operator_among_injected_turns(tmp_path):
    jf = _user_session(
        tmp_path,
        "gggg7777-0000-0000-0000-000000000000",
        ["real ask one", *_INJECTED_TURNS.values(), "real ask two"],
    )
    out = tmp_path / "out"
    out.mkdir()
    ex.write_interaction_digest(out, _fake_sess(), jf, ex.DEFAULT_REREADS_MIN)
    text = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert "real ask one" in text
    assert "real ask two" in text
    assert "User-message sequence (2 total" in text
    for injected in _INJECTED_TURNS.values():
        assert injected.split("\n")[0] not in text


def test_injected_turns_still_count_as_user_messages(tmp_path, monkeypatch):
    """counts.userMsgs picks the deep-dive sessions (see the comment above
    HARNESS_USER_PREFIXES), so skipping these belongs to the digest layer only."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    _user_session(
        sdir,
        "hhhh8888-0000-0000-0000-000000000000",
        ["real ask", *_INJECTED_TURNS.values()],
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert agg["sessions"][0]["counts"]["userMsgs"] == 1 + len(_INJECTED_TURNS)


def test_digest_applies_the_reread_threshold(tmp_path):
    jf = _user_session(tmp_path, "aaaa1111-0000-0000-0000-000000000000", ["do the thing"])
    out = tmp_path / "out"
    out.mkdir()
    ex.write_interaction_digest(
        out,
        _fake_sess(rereads=[("kept.py", 6), ("dropped.py", 3)]),
        jf,
        ex.DEFAULT_REREADS_MIN,
    )
    text = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert "kept.py" in text
    # A count of exactly 3 is the MODE (63 of 137 measured) and is most likely the
    # AGENTS.md-mandated read->edit->re-read cycle: compliance, not thrash.
    assert "dropped.py" not in text


def test_digest_reread_threshold_is_a_parameter(tmp_path):
    """The measured data localizes the cut to 4-8 without picking one value inside it, so the
    threshold must be caller-supplied — a constant would freeze an unproven choice."""
    jf = _user_session(tmp_path, "cccc3333-0000-0000-0000-000000000000", ["go"])
    out = tmp_path / "out"
    out.mkdir()
    sess = _fake_sess(rereads=[("borderline.py", 5)])
    ex.write_interaction_digest(out, sess, jf, 4)
    assert "borderline.py" in (out / "interaction-digest.md").read_text(encoding="utf-8")
    ex.write_interaction_digest(out, sess, jf, 8)
    assert "borderline.py" not in (out / "interaction-digest.md").read_text(encoding="utf-8")


def test_digest_excludes_harness_noise_and_carries_evidence_rules(tmp_path):
    jf = _user_session(
        tmp_path,
        "dddd4444-0000-0000-0000-000000000000",
        [
            "real ask one",
            "Base directory for this skill: /x\n# Skill body",
            "<task-notification>x</task-notification>",
            "real ask two",
        ],
    )
    out = tmp_path / "out"
    out.mkdir()
    ex.write_interaction_digest(out, _fake_sess(), jf, ex.DEFAULT_REREADS_MIN)
    text = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert "real ask one" in text
    assert "real ask two" in text
    assert "Base directory for this skill" not in text
    assert "task-notification" not in text
    assert "User-message sequence (2 total" in text
    # These rules are the only thing standing between the digest and an unverifiable entry.
    assert "must be locatable in this file" in text
    assert "At most 2 entries per task" in text


def test_digest_error_classes_require_two_occurrences(tmp_path):
    jf = _user_session(tmp_path, "eeee5555-0000-0000-0000-000000000000", ["x"])
    out = tmp_path / "out"
    out.mkdir()
    ex.write_interaction_digest(
        out,
        _fake_sess(errors={"edit-stale-read": 3, "path-not-found": 1}),
        jf,
        ex.DEFAULT_REREADS_MIN,
    )
    text = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert "edit-stale-read: 3" in text
    assert "path-not-found" not in text
    # The origin-tool classifier is content-blind, so the digest must warn before these counts
    # get read as agent quality (hook denials / usage kills land in behavioral buckets).
    assert "content-blind" in text


def test_self_check_covers_the_interaction_digest(tmp_path):
    """The digest quotes user messages verbatim, making it the highest-risk emitted artifact.
    Omitting it from the leak gate would be SILENT — the run would still print PASSED."""
    out = tmp_path / "out"
    out.mkdir()
    (out / "interaction-digest.md").write_text(
        "1. my key is sk-ant-abcdefghij1234567890XYZ\n", encoding="utf-8"
    )
    leaks, scanned = ex.self_check(out)
    assert leaks, "a secret in the digest must be caught by self_check"
    assert scanned == 1, f"expected the digest to be scanned, got {scanned}"


def test_cli_digest_requires_session(tmp_path, monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["extract_sessions.py", str(tmp_path / "out"), "--digest"]
    )
    with pytest.raises(SystemExit) as e:
        ex.main()
    assert e.value.code == 2


def test_cli_session_scope_writes_digest_and_overrides_date_filter(tmp_path, monkeypatch):
    """--session overrides --since: the caller named the session, so a stale date window must
    not silently drop it and yield an empty digest that reads as 'no signal'."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    _user_session(sdir, "ffff6666-0000-0000-0000-000000000000", ["the only ask"])
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(sdir),
            _relative_out(monkeypatch, out),
            "--session",
            "ffff6666",
            "--digest",
            "--since",
            "2030-01-01",
            "--self-check",
        ],
    )
    ex.main()
    text = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert "the only ask" in text
    assert "ffff6666" in text


# --- digest text is LF only, on every OS ----------------------------------------------------
# A CRLF inside a message reached the digest as it was, and a Windows text-mode write then turned
# every LF into CRLF on top of that, so a CRLF inside a message became CR CR LF and a reader that
# counts lines differently from Grep and the Read tool cited the wrong line (see the sweep tests).
# The invariant is that no file the extractor writes holds a carriage return at all. It is checked
# as this OS writes and again through an emulation of Windows text mode, so that a regression in
# the writing half is caught on a host whose text mode translates nothing.
def _emulate_windows_text_mode(monkeypatch):
    original = Path.write_text

    def write_text(self, data, encoding=None, errors=None, newline=None):
        if newline is None:  # text mode with no newline argument: LF becomes CR LF
            data = data.replace("\n", "\r\n")
        return original(
            self,
            data,
            encoding=encoding,
            errors=errors,
            newline="" if newline is None else newline,
        )

    monkeypatch.setattr(Path, "write_text", write_text)


def test_the_text_mode_emulation_does_translate_line_feeds(tmp_path, monkeypatch):
    """Known positive for the emulation: a write with no newline argument gets CR LF, a write that
    names its newline does not, so a green result below is the writer's doing."""
    _emulate_windows_text_mode(monkeypatch)
    plain = tmp_path / "plain.txt"
    plain.write_text("a\nb", encoding="utf-8")
    exact = tmp_path / "exact.txt"
    exact.write_text("a\nb", encoding="utf-8", newline="\n")
    assert plain.read_bytes() == b"a\r\nb"
    assert exact.read_bytes() == b"a\nb"


def _bytes_jsonl(path, rows):
    """Write rows as bytes, so the fixture itself is the same on every OS."""
    path.write_bytes(("\n".join(json.dumps(r) for r in rows) + "\n").encode("utf-8"))


def _tool_call(call_id, name, command):
    return {
        "type": "assistant",
        "message": {
            "content": [
                {
                    "type": "tool_use",
                    "id": call_id,
                    "name": name,
                    "input": {"command": command},
                }
            ]
        },
    }


def _tool_result(call_id, text, is_error=False):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": text}
    if is_error:
        block["is_error"] = True
    return {"type": "user", "message": {"content": [block]}}


# Every place a carriage return can enter: a command with a lone CR (the summary used to replace
# only LF), an error result with CRLF (its first characters land on the status line), a skill body
# written with CRLF line endings, and a sub-agent whose brief and error carry CRLF as well.
_CR_COMMAND = "echo a\rb"
_CR_ERROR = "Exit code 1\r\nboom line two\r\nsecond failing line"
_CR_SKILL_BODY = (
    "Base directory for this skill: skills/demo\r\n\r\n# Demo skill\r\nsteps"
)


def _carriage_return_corpus(tmp_path):
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "cr000001-0000-0000-0000-000000000000"
    _bytes_jsonl(
        sdir / f"{sid}.jsonl",
        [
            {
                "type": "user",
                "timestamp": "2026-06-20T10:00:00Z",
                "message": {
                    "content": [{"type": "text", "text": "please fix the build"}]
                },
            },
            # the same command twice: it is a repeated command, so the interaction digest lists it
            _tool_call("c1", "Bash", _CR_COMMAND),
            _tool_result("c1", _CR_ERROR, is_error=True),
            _tool_call("c2", "Bash", _CR_COMMAND),
            _tool_result("c2", "ok"),
            {
                "type": "user",
                "message": {"content": [{"type": "text", "text": _CR_SKILL_BODY}]},
                "isMeta": True,
            },
        ],
    )
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    _bytes_jsonl(
        subdir / "agent-cr.jsonl",
        [
            {
                "type": "user",
                "message": {
                    "content": [{"type": "text", "text": "brief one\r\nbrief two"}]
                },
            },
            _tool_call("s1", "Bash", "make"),
            _tool_result("s1", _CR_ERROR, is_error=True),
        ],
    )
    return sdir, sid


@pytest.mark.parametrize(
    "windows_text_mode", [False, True], ids=["this-os", "windows-text-mode"]
)
def test_no_file_the_extractor_writes_holds_a_carriage_return(
    windows_text_mode, tmp_path, monkeypatch
):
    sdir, sid = _carriage_return_corpus(tmp_path)
    if windows_text_mode:
        _emulate_windows_text_mode(monkeypatch)
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(sdir),
            _relative_out(monkeypatch, out),
            "--session",
            sid[:8],
            "--digest",
            "--self-check",
        ],
    )
    ex.main()

    written = [
        out / "aggregate.json",
        out / "interaction-digest.md",
        out / "sessions" / f"{sid}.md",
        *sorted((out / "sessions" / "sub").rglob("*.md")),
    ]
    # the surface in numbers: the aggregate, the interaction digest, the session digest and the
    # one emitted sub-agent digest
    assert len(written) == 4 and all(p.is_file() for p in written), written
    dirty = [p.name for p in written if b"\r" in p.read_bytes()]
    assert not dirty, f"carriage returns written to {dirty}"

    # the sizes the aggregate records are the bytes on disk, not the size before a translation
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    s = agg["sessions"][0]
    assert s["transcriptBytes"] == written[2].stat().st_size
    assert s["subAgents"]["highSignal"][0]["emittedBytes"] == written[3].stat().st_size


def test_the_digests_carry_the_text_of_the_carriage_return_fixtures(tmp_path):
    """Known positive for the test above: each fixture's text reaches the digest (the first three
    checks hold before the fix too), and its line breaks are LF, or a blank in an error, so a result
    with no carriage return in it is not a digest with nothing in it."""
    sdir, sid = _carriage_return_corpus(tmp_path)
    sessions = tmp_path / "out" / "sessions"
    sessions.mkdir(parents=True)
    sess = ex.process_session(sdir / f"{sid}.jsonl", sessions)[0]
    digest = Path(sess["transcriptPath"]).read_bytes().decode("utf-8")
    assert "boom line two" in digest and "second failing line" in digest
    assert "Demo skill" in digest and "steps" in digest
    assert "echo a" in digest
    assert "Exit code 1 boom line two second" in digest  # an error stands on one line
    assert "Demo skill\nsteps" in digest


def test_a_command_summary_is_one_line_whatever_line_break_it_holds():
    assert ex.tool_input_summary("Bash", {"command": "a\r\nb\rc\nd"}) == "a b c d"


def test_a_subagent_digest_is_lf_only(tmp_path):
    sdir, sid = _carriage_return_corpus(tmp_path)
    text, _, _, _ = ex.render_subagent(sdir / sid / "subagents" / "agent-cr.jsonl")
    assert "brief one\nbrief two" in text
    assert "\r" not in text


# --- a digest path too long for Windows names its cause ---------------------------------------
# Under a long output root a sub-agent digest's path passed Windows' path limit, the write raised
# FileNotFoundError, and the listed session read as if its transcript were missing. _write_digest
# renames only a path error on a path at or past its limit, and the limit is a parameter, so each
# test below plants the condition on any OS with a small limit and a real temporary folder.
def test_a_failed_digest_write_on_a_long_path_names_the_length_and_the_limit(tmp_path):
    path = tmp_path / "missing" / "agent.md"
    full = os.path.abspath(path)
    with pytest.raises(ex.OutputPathTooLong) as caught:
        ex._write_digest(path, "text", limit=10)
    msg = str(caught.value)
    cause = caught.value.__cause__
    assert isinstance(cause, FileNotFoundError)
    assert str(cause) in msg
    assert os.path.dirname(full) in msg
    # the folder and the original error may hold digits of their own: the numbers left are ours
    rest = msg.replace(str(cause), "").replace(os.path.dirname(full), "")
    assert {str(len(full)), "10"} <= set(re.findall(r"\d+", rest)), msg


def test_a_failed_digest_write_under_the_limit_keeps_its_own_error(tmp_path):
    path = tmp_path / "missing" / "agent.md"
    assert len(os.path.abspath(path)) < 10_000
    with pytest.raises(FileNotFoundError):
        ex._write_digest(path, "text", limit=10_000)


def test_a_failed_digest_write_is_renamed_from_exactly_the_limit(tmp_path):
    path = tmp_path / "missing" / "agent.md"
    full = len(os.path.abspath(path))
    with pytest.raises(ex.OutputPathTooLong):
        ex._write_digest(path, "text", limit=full)
    with pytest.raises(FileNotFoundError):
        ex._write_digest(path, "text", limit=full + 1)


def test_a_digest_path_past_the_limit_is_written_when_its_folder_exists(tmp_path):
    path = tmp_path / "agent.md"
    assert len(os.path.abspath(path)) >= 10
    ex._write_digest(path, "a\r\nb", limit=10)
    assert path.read_bytes() == b"a\nb"


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows reports a file in place of a folder as a missing path, FileNotFoundError",
)
def test_a_long_digest_path_keeps_an_error_that_is_not_about_the_path(tmp_path):
    blocker = tmp_path / "sub"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    path = blocker / "agent.md"
    assert len(os.path.abspath(path)) >= 10
    with pytest.raises(NotADirectoryError):
        ex._write_digest(path, "text", limit=10)



@pytest.mark.skipif(
    sys.platform == "win32",
    reason="on Windows a long name is an error of the whole path, which the rename is for",
)
def test_a_digest_name_longer_than_a_folder_entry_keeps_its_own_error(tmp_path):
    path = tmp_path / ("x" * (ex.NAME_LIMIT + 45) + ".md")
    with pytest.raises(OSError) as caught:
        ex._write_digest(path, "text", limit=10)
    assert not isinstance(caught.value, ex.OutputPathTooLong)
    assert caught.value.errno == errno.ENAMETOOLONG

# --- operator turns -------------------------------------------------------------------------
# The operator's own words reach a transcript by three carriers: a user record the operator typed,
# an attachment record for a message typed while the model was working, and the answer the question
# tool returns. ONE predicate, `operator_turn_text`, says which records are such a turn, and it
# feeds both the section of operator turns after the byte cap and the interaction digest's list and
# header. The fixtures are synthetic and carry the keys that decide the verdict in real
# transcripts; each text holds a unique marker (fxNN, qqNN for a question) so that a test can ask
# where it ended up.
def _text(text):
    return {"type": "text", "text": text}


def _human(content, source="sdk", **extra):
    record = {
        "type": "user",
        "message": {"role": "user", "content": content},
        "origin": {"kind": "human"},
        "turnOrigin": "human",
        "promptSource": source,
    }
    record.update(extra)
    return record


def _injected(content, **flags):
    """Text the harness put on the user channel: a record without a human origin."""
    return {"type": "user", "message": {"role": "user", "content": content}, **flags}


def _midturn(text, **overrides):
    attachment = {
        "type": "queued_command",
        "prompt": [_text(text)],
        "commandMode": "prompt",
        "origin": {"kind": "human"},
        "humanTurn": True,
    }
    attachment.update(overrides)
    return {"type": "attachment", "attachment": attachment}


def _question(call_id, question, tool="AskUserQuestion"):
    return _tool_call_with_input(
        call_id,
        tool,
        {
            "questions": [
                {
                    "question": question,
                    "header": "Q",
                    "multiSelect": False,
                    "options": [
                        {"label": "A", "description": "a"},
                        {"label": "B", "description": "b"},
                    ],
                }
            ]
        },
    )


def _tool_call_with_input(call_id, name, tool_input):
    return {
        "type": "assistant",
        "message": {
            "content": [
                {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
            ]
        },
    }


# The question tool's result is written in two wordings by different harness builds, with the same
# structure: the record-level toolUseResult carries the answers.
_ANSWER_WORDINGS = {
    "first": 'Your questions have been answered: "{q}"="{a}". You can now continue with these answers in mind.',
    "second": 'The user answered: "{q}"="{a}". Read the answers carefully before you go on.',
}


def _answered(call_id, question, answer, wording="first", tool_result=None):
    block = {
        "type": "tool_result",
        "tool_use_id": call_id,
        "content": _ANSWER_WORDINGS[wording].format(q=question, a=answer),
    }
    block.update(tool_result or {})
    return {
        "type": "user",
        "message": {"role": "user", "content": [block]},
        "toolUseResult": {
            "questions": [{"question": question}],
            "answers": {question: answer},
        },
        "sourceToolAssistantUUID": "a",
    }


def _result_record(call_id, text, tool_use_result, **block_extra):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": text}
    block.update(block_extra)
    return {
        "type": "user",
        "message": {"role": "user", "content": [block]},
        "toolUseResult": tool_use_result,
    }


_IDE_NOTE = "<ide_opened_file>The user opened a file in the IDE.</ide_opened_file>"
_IDE_SELECTION = "<ide_selection>The user selected lines in the IDE.</ide_selection>"
_PEER = {"origin": {"kind": "peer"}, "turnOrigin": "peer", "promptSource": "system"}
_PEER_LEAD = "Another Claude session sent a message:"

# name -> (carrier, records, marker): the turns an operator typed or answered by, as real
# transcripts carry them (how many is asserted by the test that states the groups, not here).
# One slash command is NOT here: it stays with sessions[].slashCommands.
_OPERATOR_TURNS = {
    "typed-in-the-editor": (
        "user-record",
        [_human([_text("fx01 typed in the editor, this is wrong")])],
        "fx01",
    ),
    "typed-in-a-terminal": (
        "user-record",
        [_human("fx02 typed in a terminal, this is wrong", source="typed")],
        "fx02",
    ),
    "ide-note-then-typed": (
        "user-record",
        [
            _human(
                [_text(_IDE_NOTE), _text("fx03 typed after an ide note, this is wrong")]
            )
        ],
        "fx03",
    ),
    "pasted-only": (
        "user-record",
        [
            _human(
                [
                    _text(
                        '<pasted_content id="1">fx04 pasted body, this is wrong</pasted_content>'
                    )
                ]
            )
        ],
        "fx04",
    ),
    "ide-note-then-pasted": (
        "user-record",
        [
            _human(
                [
                    _text(_IDE_SELECTION),
                    _text(
                        '<pasted_content id="2">fx05 pasted after a selection, this is wrong</pasted_content>'
                    ),
                ]
            )
        ],
        "fx05",
    ),
    "queued-then-delivered-as-a-user-record": (
        "user-record",
        [
            _human(
                "fx06 queued then delivered as a user record, this is wrong",
                source="queued",
            )
        ],
        "fx06",
    ),
    "image-then-typed": (
        "user-record",
        [
            _human(
                [
                    {"type": "image", "source": {"type": "base64", "data": "AAAA"}},
                    _text("fx07 typed under an image, this is wrong"),
                ]
            )
        ],
        "fx07",
    ),
    "mid-turn-message": (
        "mid-turn",
        [_midturn("fx08 typed while the model was working, this is wrong")],
        "fx08",
    ),
    "answer-in-the-first-wording": (
        "answer",
        [
            _question("qa", "qq09 which option, is this wrong?"),
            _answered("qa", "qq09 which option, is this wrong?", "fx09 A is wrong"),
        ],
        "fx09",
    ),
    "answer-in-the-second-wording": (
        "answer",
        [
            _question("qb", "qq10 which option, is this wrong?"),
            _answered(
                "qb",
                "qq10 which option, is this wrong?",
                "fx10 free text, wrong",
                "second",
            ),
        ],
        "fx10",
    ),
}

# name -> (records, marker): text and records that are NOT the operator speaking.
_NOT_OPERATOR_TURNS = {
    # the operator did type this one; it is captured by sessions[].slashCommands
    "typed-slash-command": (
        [
            _human(
                [
                    _text(
                        "<command-message>demo</command-message>\n<command-name>/demo</command-name>\n"
                        "<command-args>fx21 args typed by the operator, this is wrong</command-args>"
                    )
                ]
            )
        ],
        "fx21",
    ),
    "queue-operation-copy": (
        [
            {
                "type": "queue-operation",
                "operation": "remove",
                "content": "fx22 typed mid-turn, this is wrong",
                "reason": "absorbed_mid_turn",
            }
        ],
        "fx22",
    ),
    "question-refused": (
        [
            _question("qr", "qq23 which option?"),
            _result_record(
                "qr",
                "The user doesn't want to proceed with this tool use. fx23 refused",
                "User rejected tool use",
                is_error=True,
            ),
            _injected([_text("[Request interrupted by user for tool use]")]),
        ],
        "fx23",
    ),
    "question-interrupted": (
        [
            _question("qi", "qq24 which option?"),
            _result_record(
                "qi",
                "[Tool call interrupted: the session ended before this call's result was recorded, fx24]",
                "[Tool call interrupted]",
                is_error=True,
            ),
        ],
        "fx24",
    ),
    "skill-body": (
        [
            _injected(
                [
                    _text(
                        "Base directory for this skill: skills/demo\n\n# Demo skill\nfx25 steps, never skip a check, this is wrong"
                    )
                ],
                isMeta=True,
                turnCompanion=True,
                sourceToolUseID="t1",
            )
        ],
        "fx25",
    ),
    "skill-invocation-wrapper": (
        [
            _injected(
                [
                    _text(
                        "<command-message>demo</command-message>\n<command-name>/demo</command-name>\n"
                        "<skill-format>true</skill-format> fx26 wrong"
                    )
                ],
                isMeta=True,
            )
        ],
        "fx26",
    ),
    "task-notification": (
        [
            _injected(
                "<task-notification>\n<task-id>t1</task-id>\n<summary>fx27 build wrong</summary>\n</task-notification>",
                origin={"kind": "task-notification"},
                turnOrigin="task_notification",
                promptSource="system",
            )
        ],
        "fx27",
    ),
    "hand-back": (
        [
            _injected(
                f"{_PEER_LEAD}\n\n<agent-message>fx28 report from a helper, wrong</agent-message>",
                isMeta=True,
                **_PEER,
            )
        ],
        "fx28",
    ),
    "peer-session-message": (
        [
            _injected(
                f"{_PEER_LEAD}\n\n<cross-session-message>fx29 from another session, wrong</cross-session-message>",
                isMeta=True,
                **_PEER,
            )
        ],
        "fx29",
    ),
    "compaction-summary": (
        [
            _injected(
                "This session is being continued from a previous conversation that ran out of context. fx30 summary: do not revert, wrong",
                isCompactSummary=True,
                isVisibleInTranscriptOnly=True,
                turnOrigin="human",
            )
        ],
        "fx30",
    ),
    "resume-nudge": (
        [
            _injected(
                [_text("Continue from where you left off. fx31 wrong")],
                isMeta=True,
                turnOrigin="system",
                promptSource="system",
            )
        ],
        "fx31",
    ),
    "idle-notice": (
        [
            _injected(
                '[Cross-session idle notice] "worker" is idle now. fx32 wrong',
                isMeta=True,
                turnOrigin="system",
                promptSource="system",
            )
        ],
        "fx32",
    ),
    "classifier-stop-notice": (
        [
            _injected(
                "Your response above was stopped by a safety classifier. fx33 do not repeat it, wrong",
                isMeta=True,
                turnCompanion=True,
            )
        ],
        "fx33",
    ),
    "skill-reinvocation-note": (
        [
            _injected(
                "(Re-invocation of /demo: the skill instructions are unchanged.) fx34 wrong",
                isMeta=True,
                turnCompanion=True,
                sourceToolUseID="t2",
            )
        ],
        "fx34",
    ),
    "image-note": (
        [
            _injected(
                "[Image: original 100x100, displayed at 50x50.] fx35 wrong",
                isMeta=True,
                turnCompanion=True,
            )
        ],
        "fx35",
    ),
    "prompt-sent-by-a-script": (
        [
            _injected(
                "fx36 prompt sent by a script, this is wrong",
                turnOrigin="sdk",
                promptSource="sdk",
            )
        ],
        "fx36",
    ),
    "scheduled-prompt": (
        [
            _injected(
                "fx37 scheduled run, this is wrong",
                isMeta=True,
                turnOrigin="scheduled",
                promptSource="system",
            )
        ],
        "fx37",
    ),
    "interrupt-marker": (
        [_injected([_text("[Request interrupted by user]")])],
        "Request interrupted",
    ),
    "local-command-caveat": (
        [
            _injected(
                "<local-command-caveat>Caveat: the messages below were generated while running local commands. fx39 wrong</local-command-caveat>",
                isMeta=True,
            )
        ],
        "fx39",
    ),
    "local-command-output": (
        [
            _injected(
                "<local-command-stdout>fx40 output of a local command, wrong</local-command-stdout>"
            )
        ],
        "fx40",
    ),
    "slash-command-without-origin": (
        [
            _injected(
                "<command-name>/demo</command-name>\n<command-message>demo</command-message>\n<command-args>fx41 args, this is wrong</command-args>"
            )
        ],
        "fx41",
    ),
    "system-reminder-block": (
        [
            _injected(
                [_text("<system-reminder>fx42 reminder text, wrong</system-reminder>")],
                isMeta=True,
            )
        ],
        "fx42",
    ),
    "queued-task-notification": (
        [
            _midturn(
                "<task-notification>fx43 wrong</task-notification>",
                prompt="<task-notification>fx43 wrong</task-notification>",
                commandMode="task-notification",
                origin={"kind": "task-notification"},
            )
        ],
        "fx43",
    ),
    "queued-peer-message": (
        [
            _midturn(
                "x",
                prompt="<agent-message>fx44 wrong</agent-message>",
                origin={"kind": "peer"},
                isMeta=True,
            )
        ],
        "fx44",
    ),
    "answers-key-on-another-tool": (
        [
            _tool_call_with_input("tx", "Bash", {"command": "echo hi"}),
            _result_record(
                "tx",
                "hello",
                {
                    "questions": [{"question": "q"}],
                    "answers": {"q": "fx45 planted answer"},
                },
            ),
        ],
        "fx45",
    ),
    "ordinary-tool-result": (
        [
            _tool_call_with_input("ty", "Bash", {"command": "echo hello"}),
            _result_record("ty", "hello fx46", {"stdout": "hello", "stderr": ""}),
        ],
        "fx46",
    ),
}


def _write_rows(path, rows):
    _bytes_jsonl(path, rows)
    return path


def _operator_turns_of(tmp_path, records):
    path = _write_rows(tmp_path / "one.jsonl", records)
    return list(ex.iter_operator_turns(path))


def test_the_operator_turn_fixtures_are_the_groups_the_tests_state():
    """The surface in numbers: ten turns (seven carried by a user record, one by an attachment,
    two by the question tool) and twenty-six records that are not one."""
    assert len(_OPERATOR_TURNS) == 10
    carriers = [carrier for carrier, _, _ in _OPERATOR_TURNS.values()]
    assert {c: carriers.count(c) for c in set(carriers)} == {
        "user-record": 7,
        "mid-turn": 1,
        "answer": 2,
    }
    assert len(_NOT_OPERATOR_TURNS) == 26
    markers = [m for _, _, m in _OPERATOR_TURNS.values()] + [
        m for _, m in _NOT_OPERATOR_TURNS.values()
    ]
    assert len(set(markers)) == len(markers), (
        "a marker shared by two fixtures proves nothing"
    )


@pytest.mark.parametrize("name", sorted(_OPERATOR_TURNS))
def test_the_predicate_admits_each_operator_turn(name, tmp_path):
    _, records, marker = _OPERATOR_TURNS[name]
    turns = _operator_turns_of(tmp_path, records)
    assert len(turns) == 1, turns
    assert marker in turns[0]
    assert "qq" not in turns[0], "the question text is not the operator's answer"
    assert "You can now continue" not in turns[0]
    assert "Read the answers carefully" not in turns[0]


@pytest.mark.parametrize("name", sorted(_NOT_OPERATOR_TURNS))
def test_the_predicate_refuses_everything_that_is_not_an_operator_turn(name, tmp_path):
    records, _ = _NOT_OPERATOR_TURNS[name]
    assert _operator_turns_of(tmp_path, records) == []


def test_the_text_blocks_of_one_user_record_are_one_turn(tmp_path):
    turns = _operator_turns_of(tmp_path, _OPERATOR_TURNS["ide-note-then-pasted"][1])
    assert turns == [
        '<pasted_content id="2">fx05 pasted after a selection, this is wrong</pasted_content>'
    ]
    two_blocks = _human([_text("fx51 first block"), _text("fx52 second block")])
    assert _operator_turns_of(tmp_path, [two_blocks]) == [
        "fx51 first block\nfx52 second block"
    ]


@pytest.mark.parametrize(
    ("flags", "admitted"),
    [
        ({}, True),
        ({"turnOrigin": "human"}, True),
        ({"isMeta": True}, False),
        ({"isCompactSummary": True}, False),
        ({"turnOrigin": "sdk"}, False),
        ({"turnOrigin": "system"}, False),
        ({"turnOrigin": "peer"}, False),
        ({"turnOrigin": "task_notification"}, False),
        ({"turnOrigin": "scheduled"}, False),
        ({"origin": {"kind": "coordinator"}}, False),
        ({"origin": {}}, False),
        ({"origin": "human"}, False),
        ({"origin": {"kind": "human"}}, True),
    ],
    ids=[
        "no-stamp-no-marker",
        "turn-origin-human",
        "meta",
        "compaction-summary",
        "sdk",
        "system",
        "peer",
        "task-notification",
        "scheduled",
        "other-origin-kind",
        "origin-without-kind",
        "origin-that-is-not-a-dict",
        "human-origin",
    ],
)
def test_the_stamp_decides_and_a_record_without_one_is_judged_by_its_markers(
    flags, admitted
):
    record = {
        "type": "user",
        "message": {"content": "please look at the build"},
        **flags,
    }
    assert bool(ex.operator_turn_text(record, {})) is admitted


def test_a_record_without_a_stamp_still_needs_to_pass_the_injected_text_prefixes():
    skill = {"type": "user", "message": {"content": "Base directory for this skill: x"}}
    assert ex.operator_turn_text(skill, {}) == ""


def test_an_answer_needs_the_question_tool_a_clean_result_and_an_answers_dict():
    answered = _answered("q1", "which?", "B")
    assert ex.operator_turn_text(answered, {"q1": "AskUserQuestion"}) == "B"
    assert ex.operator_turn_text(answered, {"q1": "Bash"}) == ""
    assert ex.operator_turn_text(answered, {}) == ""
    failed = _answered("q1", "which?", "B", tool_result={"is_error": True})
    assert ex.operator_turn_text(failed, {"q1": "AskUserQuestion"}) == ""
    no_dict = _answered("q1", "which?", "B")
    no_dict["toolUseResult"] = {"answers": ["B"]}
    assert ex.operator_turn_text(no_dict, {"q1": "AskUserQuestion"}) == ""


def test_several_answers_are_one_turn_in_question_order():
    record = _answered("q1", "first?", "B")
    record["toolUseResult"]["answers"] = {"first?": "B", "second?": "A, C", "third?": 3}
    assert ex.operator_turn_text(record, {"q1": "AskUserQuestion"}) == "B | A, C"


def test_a_mid_turn_prompt_may_be_a_plain_string():
    record = _midturn("x", prompt="fx53 typed while the model was working")
    assert ex.operator_turn_text(record, {}) == "fx53 typed while the model was working"


def test_the_text_of_an_operator_turn_is_redacted():
    key = "sk" + "-" + "k" * 24
    record = _human(f"my key is {key} please keep it out")
    text = ex.operator_turn_text(record, {})
    assert "kkkkkkkk" not in text and "[REDACTED_KEY]" in text


def test_a_record_that_mixes_an_answer_with_typed_text_is_read_for_the_answer_alone():
    """The stated limit of operator_turn_text: a record that holds a tool_result block is read for
    that block alone, so typed text beside an answer is not an operator turn. The transcripts
    measured never mix the two; this pins the limit so that changing it is a decision, not drift."""
    record = _answered("q1", "which?", "B")
    record["message"]["content"].append(_text("fx62 typed beside the answer"))
    assert ex.operator_turn_text(record, {"q1": "AskUserQuestion"}) == "B"


# A record of an unexpected shape must not stop the run. iter_operator_turns feeds the interaction
# digest and the session identity, and main() calls both outside its per-file guard, so a record
# that raised there would abort the whole run instead of skipping one session. These are shapes the
# harness is not known to write: a message that is not a dict, content that is not a list, an id
# that cannot be a dict key. Each is read as "not an operator turn", and the typed turn behind it is
# still found.
_TYPED_BEHIND_THE_ODD_RECORD = "fx61 typed behind the odd record"
_ODD_RECORDS = {
    "assistant-message-is-a-string": {"type": "assistant", "message": "a plain string"},
    "assistant-message-is-a-list": {"type": "assistant", "message": ["a", "list"]},
    "assistant-message-is-null": {"type": "assistant", "message": None},
    "assistant-without-a-message": {"type": "assistant"},
    "assistant-content-is-a-string": {
        "type": "assistant",
        "message": {"content": "not a list"},
    },
    "assistant-content-holds-non-dicts": {
        "type": "assistant",
        "message": {"content": [None, "x", 3, [], {"type": "tool_use"}]},
    },
    "tool-use-id-is-a-list": _tool_call_with_input(
        ["unhashable"], "AskUserQuestion", {}
    ),
    "tool-use-id-is-a-dict": _tool_call_with_input({"a": 1}, "AskUserQuestion", {}),
    "user-message-is-a-string": {
        "type": "user",
        "message": "a plain string",
        "origin": {"kind": "human"},
    },
    "user-message-is-a-list": {
        "type": "user",
        "message": ["a"],
        "origin": {"kind": "human"},
    },
    "result-id-is-a-list": {
        "type": "user",
        "message": {
            "content": [{"type": "tool_result", "tool_use_id": ["x"], "content": "y"}]
        },
        "toolUseResult": {"answers": {"q": "a"}},
    },
    "typed-text-is-a-number": _human([{"type": "text", "text": 5}]),
    "attachment-is-a-string": {"type": "attachment", "attachment": "a string"},
    "attachment-prompt-is-a-number": {
        "type": "attachment",
        "attachment": {
            "type": "queued_command",
            "commandMode": "prompt",
            "origin": {"kind": "human"},
            "prompt": 5,
        },
    },
}


def test_the_odd_records_are_the_shapes_the_test_states():
    """The surface in numbers: fourteen shapes, eight of an assistant record, four of a user
    record and two of an attachment."""
    types = [record["type"] for record in _ODD_RECORDS.values()]
    assert len(types) == 14
    assert {t: types.count(t) for t in set(types)} == {
        "assistant": 8,
        "user": 4,
        "attachment": 2,
    }


@pytest.mark.parametrize("name", sorted(_ODD_RECORDS))
def test_a_record_of_an_unexpected_shape_does_not_stop_the_operator_turns(
    name, tmp_path
):
    path = _write_rows(
        tmp_path / "odd.jsonl",
        [_ODD_RECORDS[name], _human(_TYPED_BEHIND_THE_ODD_RECORD)],
    )
    assert list(ex.iter_operator_turns(path)) == [_TYPED_BEHIND_THE_ODD_RECORD]
    assert (
        ex._session_identity(path)["firstUserMessage"] == _TYPED_BEHIND_THE_ODD_RECORD
    )


# The fixtures as one session, each followed by an assistant message, in a fixed order.
# counts.userMsgs of that session as the extractor reported it BEFORE operator turns were
# introduced (it counts every user record with a text block that is not system-prefixed, injected
# text included): the test below fails if answers or mid-turn messages ever move it.
_FIXTURE_SESSION_USER_MSGS = 19


def _fixture_session_rows():
    everything = {name: records for name, (_, records, _) in _OPERATOR_TURNS.items()}
    everything.update(
        {name: records for name, (records, _) in _NOT_OPERATOR_TURNS.items()}
    )
    rows = []
    for name in sorted(everything):
        rows.extend(everything[name])
        rows.append({"type": "assistant", "message": {"content": [_text("ok")]}})
    return rows


def _run_fixture_session(tmp_path, monkeypatch):
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "fix00000-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _fixture_session_rows())
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(sdir),
            _relative_out(monkeypatch, out),
            "--session",
            sid[:8],
            "--digest",
            "--self-check",
        ],
    )
    ex.main()
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    return out, agg["sessions"][0]


def _listed(digest):
    """The numbered entries under the interaction digest's user-message heading."""
    lines = digest.split("\n")
    start = next(
        i for i, ln in enumerate(lines) if ln.startswith("## User-message sequence")
    )
    items = []
    for ln in lines[start + 1 :]:
        if ln.startswith("## "):
            break
        head, _, rest = ln.partition(". ")
        if head.isdigit():
            items.append(rest)
    return items


def test_the_interaction_digest_lists_each_operator_turn_and_nothing_else(
    tmp_path, monkeypatch
):
    out, _ = _run_fixture_session(tmp_path, monkeypatch)
    digest = (out / "interaction-digest.md").read_text(encoding="utf-8")
    listed = _listed(digest)
    expected = sorted(_OPERATOR_TURNS)
    assert len(listed) == len(expected) == 10
    for entry, name in zip(listed, expected, strict=True):
        assert _OPERATOR_TURNS[name][2] in entry, f"{name} is not where it should be"
    for name, (_, marker) in _NOT_OPERATOR_TURNS.items():
        assert marker not in digest, f"{name} reached the interaction digest"
    for _, _, marker in _OPERATOR_TURNS.values():
        assert digest.count(marker) == 1
    assert "qq" not in digest and "You can now continue" not in digest


def test_the_header_counts_the_operator_turns_it_lists(tmp_path, monkeypatch):
    out, sess = _run_fixture_session(tmp_path, monkeypatch)
    digest = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert "- Volume: 10 operator turns," in digest
    assert "User-message sequence (10 total" in digest
    # the user-channel record count survives, labelled as what it is
    assert (
        f"- User-channel records: {sess['counts']['userMsgs']} (counts.userMsgs;"
        in digest
    )
    assert "not a count of operator turns" in digest
    assert "user msgs" not in digest, (
        "the old label said user msgs for the record count"
    )


def test_counts_user_msgs_does_not_move(tmp_path, monkeypatch):
    """counts.userMsgs picks the deep-dive sessions, so counting answers and mid-turn messages as
    operator turns must not change it: neither a mid-turn attachment nor a tool result is a user
    message. The number is what the extractor reported for this session before the change."""
    _, sess = _run_fixture_session(tmp_path, monkeypatch)
    assert sess["counts"]["userMsgs"] == _FIXTURE_SESSION_USER_MSGS


# --- operator turns after the byte cap ----------------------------------------------------------
# A digest stops at TRANSCRIPT_BYTE_CAP and drops the tail, and the operator's last turns are in
# that tail. They go into a section of their own after the capped transcript, outside the cap, in
# the same "USER: " format the corrections sweep reads. Turns before the cut stay where they are.
_FILLER_RECORDS = 80  # 80 x 1.9 KB is well past the 120 KB cap


def _filler(i):
    return {
        "type": "assistant",
        "message": {"content": [_text("x" * 1900 + f" filler {i}")]},
    }


def _cap_crossing_rows(after_cap_turns=None):
    return [
        _human("first typed message", source="typed"),
        _midturn("first mid turn message"),
        _question("c1", "question 1"),
        _answered("c1", "question 1", "A"),
        _human("second typed message", source="typed"),
        *[_filler(i) for i in range(_FILLER_RECORDS)],
        *(
            after_cap_turns
            or [
                _human("third typed message after the cap", source="typed"),
                _midturn("second mid turn message after the cap"),
                _question("c2", "question 2"),
                _answered("c2", "question 2", "A"),
                _human("fourth typed message after the cap", source="typed"),
            ]
        ),
    ]


def _digest_lines_of(tmp_path, rows):
    path = _write_rows(tmp_path / "cap-session.jsonl", rows)
    sessions = tmp_path / "sessions"
    sessions.mkdir(exist_ok=True)
    sess = ex.process_session(path, sessions)[0]
    return sess, Path(sess["transcriptPath"]).read_bytes().decode("utf-8").split("\n")


def _section_start(lines):
    """The line that opens the operator section: it starts with a rule, which the corrections
    sweep treats as the end of the block before it."""
    return next(i for i, ln in enumerate(lines) if ln.startswith("---"))


def test_an_operator_turn_after_the_byte_cap_is_in_the_session_digest(tmp_path):
    sess, lines = _digest_lines_of(tmp_path, _cap_crossing_rows())
    kept = [ln for ln in lines if ln.startswith("ASSISTANT: x")]
    assert 0 < len(kept) < _FILLER_RECORDS, (
        "the cap must bite for this test to mean anything"
    )
    assert any("truncated at 120 KB" in ln for ln in lines)
    # every operator turn is in the digest exactly once, in order: the four before the cut stay
    # where they happened, the four after it follow in the section
    assert [ln for ln in lines if ln.startswith("USER: ")] == [
        "USER: first typed message",
        "USER: first mid turn message",
        "USER: A",
        "USER: second typed message",
        "USER: third typed message after the cap",
        "USER: second mid turn message after the cap",
        "USER: A",
        "USER: fourth typed message after the cap",
    ]
    assert sess["counts"]["userMsgs"] == 4, (
        "mid-turn messages and answers are not user messages"
    )


def test_the_operator_section_follows_the_capped_transcript_and_says_how_many(tmp_path):
    _, lines = _digest_lines_of(tmp_path, _cap_crossing_rows())
    start = _section_start(lines)
    assert "(4)" in lines[start]
    assert lines[start - 1] == "", (
        "a blank line sets the section apart from the truncation marker above it"
    )
    assert all(ln.startswith("USER: ") for ln in lines[start + 1 :])
    assert len(lines[start + 1 :]) == 4
    # nothing but the capped transcript precedes it, and the capped transcript ends at its marker
    assert any("truncated at 120 KB" in ln for ln in lines[:start])
    assert not any(ln.startswith("---") for ln in lines[start + 1 :])
    assert sum(1 for ln in lines if ln.startswith("---")) == 1


def test_a_session_under_the_cap_has_no_operator_section(tmp_path):
    rows = [
        _human("one typed message", source="typed"),
        _filler(0),
        _midturn("a mid turn message"),
    ]
    _, lines = _digest_lines_of(tmp_path, rows)
    assert not any(ln.startswith("---") for ln in lines)
    assert [ln for ln in lines if ln.startswith("USER: ")] == [
        "USER: one typed message",
        "USER: a mid turn message",
    ]


def test_each_turn_in_the_operator_section_is_clipped_at_the_per_message_cap(tmp_path):
    rows = _cap_crossing_rows([_human("w" * 5000, source="typed")])
    _, lines = _digest_lines_of(tmp_path, rows)
    tail = lines[_section_start(lines) + 1 :]
    assert tail == ["USER: " + "w" * ex.PER_MESSAGE_TEXT_CAP]


def test_the_operator_section_is_outside_the_byte_cap(tmp_path):
    """Operator turns after the cut add up to more than the cap, and none of them is dropped."""
    turns = [_human(f"turn {i} " + "t" * 1800, source="typed") for i in range(100)]
    _, lines = _digest_lines_of(tmp_path, _cap_crossing_rows(turns))
    tail = lines[_section_start(lines) + 1 :]
    assert len(tail) == 100
    assert sum(len(ln.encode("utf-8")) for ln in tail) > ex.TRANSCRIPT_BYTE_CAP
    assert [ln.split(" ")[2] for ln in tail] == [str(i) for i in range(100)]


def test_the_turn_that_crosses_the_cap_goes_to_the_section_and_not_to_the_floor(
    tmp_path, monkeypatch
):
    """The line the cap cuts at is itself an operator turn here: it is neither lost nor listed
    twice."""
    monkeypatch.setattr(ex, "TRANSCRIPT_BYTE_CAP", 120)
    rows = [
        _human("kept before the cut", source="typed"),
        _human("this one crosses the cap " + "z" * 200, source="typed"),
        _human("and this one follows it", source="typed"),
    ]
    _, lines = _digest_lines_of(tmp_path, rows)
    assert [ln for ln in lines if ln.startswith("USER: ")] == [
        "USER: kept before the cut",
        "USER: this one crosses the cap " + "z" * 200,
        "USER: and this one follows it",
    ]
    assert "(2)" in lines[_section_start(lines)]


def test_operator_turns_after_the_cap_are_redacted(tmp_path):
    key = "sk" + "-" + "k" * 24
    rows = _cap_crossing_rows([_human(f"key {key} after the cap", source="typed")])
    _, lines = _digest_lines_of(tmp_path, rows)
    tail = lines[_section_start(lines) + 1 :]
    assert tail == ["USER: key [REDACTED_KEY] after the cap"]


# The tests above use plain text after the cut. A real store also holds turns that start with a tag
# (a pasted body, an IDE note in front of the typed text), and a section that judged a turn by its
# first characters would drop exactly those while every test above stayed green.
@pytest.mark.parametrize("name", sorted(_OPERATOR_TURNS))
def test_each_kind_of_operator_turn_is_kept_after_the_cap(name, tmp_path):
    _, records, marker = _OPERATOR_TURNS[name]
    _, lines = _digest_lines_of(tmp_path, _cap_crossing_rows(records))
    assert any("truncated at 120 KB" in ln for ln in lines), "the cap must bite"
    tail = lines[_section_start(lines) + 1 :]
    assert len(tail) == 1 and marker in tail[0], tail
    assert sum(marker in ln for ln in lines) == 1, "in the digest once: in the section"


def test_the_section_is_the_list_the_interaction_digest_builds(tmp_path):
    """Every fixture comes after the cut. The ten operator turns are all in the section, in order,
    none of the twenty-six records that are not one is, and the section is the interaction digest's
    list turn for turn (each clipped as the section clips it): one predicate, two readers."""
    rows = [*[_filler(i) for i in range(_FILLER_RECORDS)], *_fixture_session_rows()]
    path = _write_rows(tmp_path / "all-after-the-cap.jsonl", rows)
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    sess = ex.process_session(path, sessions)[0]
    lines = Path(sess["transcriptPath"]).read_bytes().decode("utf-8").split("\n")
    start = _section_start(lines)
    assert not any(ln.startswith("USER: ") for ln in lines[:start])
    tail = lines[start + 1 :]
    listed = list(ex.iter_operator_turns(path))
    assert len(tail) == len(listed) == len(_OPERATOR_TURNS) == 10
    assert tail == [f"USER: {turn[: ex.PER_MESSAGE_TEXT_CAP]}" for turn in listed]
    for line, name in zip(tail, sorted(_OPERATOR_TURNS), strict=True):
        assert _OPERATOR_TURNS[name][2] in line, f"{name} is not where it should be"
    section = "\n".join(tail)
    for name, (_, marker) in _NOT_OPERATOR_TURNS.items():
        assert marker not in section, f"{name} reached the section"


# --- a key in an operator turn, whichever way it arrived ------------------------------------------
# Each carrier takes the operator's words out of a record and redacts them, so a carrier that
# forgot to would put a key into the session digest, into the section after the cut and into the
# interaction digest. The keys are built from fragments: the repository never holds a contiguous one.
def _key(fill):
    return "sk" + "-" + fill * 24


# name -> (the character the key is filled with, a function from the key and an id for the question
# call to the records that carry it). The three carriers and the record with no origin stamp.
_KEY_CARRIERS = {
    "typed-record": (
        "k",
        lambda key, _call: [_human(f"typed {key} typed", source="typed")],
    ),
    "record-without-an-origin-stamp": (
        "p",
        lambda key, _call: [
            {"type": "user", "message": {"content": f"typed {key} typed"}}
        ],
    ),
    "mid-turn-message": (
        "m",
        lambda key, _call: [_midturn(f"queued {key} queued")],
    ),
    "answer": (
        "n",
        lambda key, call: [
            _question(call, "which one?"),
            _answered(call, "which one?", f"picked {key} picked"),
        ],
    ),
}


def _run_key_session(tmp_path, monkeypatch, name):
    """One session that carries the key before the byte cap and again after it, run through the
    CLI. Returns a run of eight of the key's filler (what a leak is looked for by), the session
    digest, the interaction digest and the aggregate, each as text."""
    fill, records = _KEY_CARRIERS[name]
    key = _key(fill)
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "rd000001-0000-0000-0000-000000000000"
    rows = [
        _human("begin", source="typed"),
        *records(key, "before"),
        *[_filler(i) for i in range(_FILLER_RECORDS)],
        *records(key, "after"),
    ]
    _write_rows(sdir / f"{sid}.jsonl", rows)
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(sdir),
            _relative_out(monkeypatch, out),
            "--session",
            sid[:8],
            "--digest",
        ],
    )
    ex.main()
    return (
        fill * 8,
        (out / "sessions" / f"{sid}.md").read_bytes().decode("utf-8"),
        (out / "interaction-digest.md").read_text(encoding="utf-8"),
        (out / "aggregate.json").read_text(encoding="utf-8"),
    )


def test_the_key_carriers_are_the_ways_the_predicate_reads_an_operator_turn():
    """The surface in numbers: the predicate redacts the text it returns once per way it reads a
    record, and there is one fixture for each. A way added or dropped there moves one of the two
    numbers, and the test below would otherwise claim more than it covers."""
    assert len(_KEY_CARRIERS) == 4
    assert inspect.getsource(ex.operator_turn_text).count("redact(") == 4


@pytest.mark.parametrize("name", sorted(_KEY_CARRIERS))
def test_a_key_in_an_operator_turn_is_redacted_whichever_way_it_arrived(
    name, tmp_path, monkeypatch
):
    fragment, digest, interaction, aggregate = _run_key_session(
        tmp_path, monkeypatch, name
    )
    for where, text in (
        ("the session digest", digest),
        ("the interaction digest", interaction),
        ("the aggregate", aggregate),
    ):
        assert fragment not in text, f"a key reached {where}"
    lines = digest.split("\n")
    tail = lines[_section_start(lines) + 1 :]
    assert len(tail) == 1 and "[REDACTED_KEY]" in tail[0], tail
    marked = [ln for ln in lines if ln.startswith("USER: ") and "[REDACTED_KEY]" in ln]
    assert len(marked) == 2, "one before the cut and one in the section after it"
    assert sum("[REDACTED_KEY]" in entry for entry in _listed(interaction)) == 2


@pytest.mark.parametrize("name", sorted(_KEY_CARRIERS))
def test_the_key_reaches_both_digests_when_nothing_redacts(name, tmp_path, monkeypatch):
    """Known positive for the test above: with the redactions emptied the same session carries the
    key into the session digest (before the cut and in the section) and into the interaction
    digest, so the absence asserted there is the redaction's doing and not a key that never got
    there."""
    monkeypatch.setattr(ex, "REDACTIONS", [])
    fragment, digest, interaction, _ = _run_key_session(tmp_path, monkeypatch, name)
    user_lines = [ln for ln in digest.split("\n") if ln.startswith("USER: ")]
    assert sum(fragment in ln for ln in user_lines) == 2
    assert sum(fragment in entry for entry in _listed(interaction)) == 2


def test_a_subagent_digest_has_no_operator_section(tmp_path):
    """No operator exists in a helper's transcript: its user channel is the lead agent. The shared
    predicate serves main-session digests only."""
    path = tmp_path / "agent-big.jsonl"
    _write_rows(
        path,
        [
            {"type": "user", "message": {"content": [_text("brief")]}},
            *[_filler(i) for i in range(_FILLER_RECORDS)],
            {"type": "user", "message": {"content": [_text("a later brief")]}},
        ],
    )
    text, _, _, _ = ex.render_subagent(path)
    assert "truncated at 120 KB" in text
    assert not any(ln.startswith("---") for ln in text.split("\n"))
    assert "a later brief" not in text


# --- hook denials ---------------------------------------------------------------------------
# A hook that blocks a tool call comes back as an error result whose text starts with the harness's
# own prefix, "PreToolUse:<Tool> hook error: ", followed by what the hook wrote. The count is made
# while the whole transcript is walked, so it does not depend on what the capped digest kept, and
# the result keeps the category it always had: this count sits beside the categories.
_HOOK_REASON = "Blocked by project policy; use the wrapper script instead."
_HOOK_DENIAL = f"PreToolUse:Bash hook error: {_HOOK_REASON}"


def _hook_session_rows(*calls):
    """A user turn, then one call per (tool, result text, is_error) triple."""
    rows = [_human("run the checks", source="typed")]
    for i, (tool, text, is_error) in enumerate(calls):
        rows.append(_tool_call(f"h{i}", tool, "make check"))
        rows.append(_tool_result(f"h{i}", text, is_error=is_error))
    return rows


def test_hook_denials_are_counted_whatever_the_tool_and_keep_their_category(tmp_path):
    rows = _hook_session_rows(
        ("Bash", _HOOK_DENIAL, True),
        ("Edit", "PreToolUse:Edit hook error: Blocked by project policy.", True),
        ("Write", "PreToolUse:Write hook error: [hook-script]: crashed", True),
    )
    sess, _lines = _digest_lines_of(tmp_path, rows)
    assert sess["hookDenials"] == 3
    # the categories are what they were before this count existed: the shell result is a runtime
    # exit and the other two tools' errors are tool errors, and none is a user refusal
    assert sess["errorsByCategory"] == {"runtime-exit": 1, "tool-error": 2}
    assert sess["userRejected"] == 0


# (tool, result text, is_error) triples that carry a hook's words and are no denial.
_HOOK_LOOK_ALIKES = (
    # output that quotes a denial is data, and so is an error that quotes one mid-text
    ("Bash", f"build log: {_HOOK_DENIAL}", False),
    ("Bash", f"Exit code 1\n12:  -> ERROR(runtime-exit): {_HOOK_DENIAL}", True),
    # a file whose content starts with the prefix is data unless the tool itself failed
    ("Read", _HOOK_DENIAL, False),
    # a hook that never answered is a timeout, not a denial
    (
        "Read",
        "PreToolUse hook did not respond before its timeout (host client may be unreachable).",
        True,
    ),
    ("Bash", "PostToolUse:Bash hook error: not a block", True),
)


def test_text_that_only_resembles_a_hook_denial_is_not_counted(tmp_path):
    rows = _hook_session_rows(*_HOOK_LOOK_ALIKES)
    assert _digest_lines_of(tmp_path, rows)[0]["hookDenials"] == 0
    # known positive: the same session with one real denial added counts exactly that one
    real = _hook_session_rows(("Bash", _HOOK_DENIAL, True))
    (tmp_path / "again").mkdir()
    assert _digest_lines_of(tmp_path / "again", real)[0]["hookDenials"] == 1


def test_a_hook_reason_that_carries_no_prefix_is_not_counted(tmp_path):
    """The KNOWN LOSS. A hook that denies by JSON has come back in two forms: behind the harness's
    prefix, which is counted, and as its own reason alone, with no prefix and no harness sentence.
    In the store that held the bare form the only marker is the harness's toolDenialKind stamp
    ("permission-rule"), which a don't-ask mode, a built-in safety check and a protected path also
    carry, so a count by the stamp would add those. No marker names a hook, so the bare form is
    still not counted, and the aggregate says so in its documentation."""
    rows = _hook_session_rows(("Bash", _HOOK_REASON, True))
    rows[-1]["toolDenialKind"] = "permission-rule"
    assert _digest_lines_of(tmp_path, rows)[0]["hookDenials"] == 0


def test_a_hook_denial_after_the_byte_cap_is_still_counted(tmp_path):
    """The count is made over the whole transcript, not over the digest the cap cut short."""
    rows = [
        _human("run the checks", source="typed"),
        *[_filler(i) for i in range(_FILLER_RECORDS)],
        _tool_call("late", "Bash", "make check"),
        _tool_result("late", _HOOK_DENIAL, is_error=True),
    ]
    sess, lines = _digest_lines_of(tmp_path, rows)
    assert any("truncated at 120 KB" in ln for ln in lines)
    assert not any("PreToolUse" in ln for ln in lines), "the digest must have lost it"
    assert sess["hookDenials"] == 1


def test_hook_denials_inside_subagents_are_not_in_the_session_count(
    tmp_path, monkeypatch
):
    """The count is the main thread's. A helper's denial stays where it always was, in the
    sub-agent error taxonomy under its ordinary category."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "hk000001-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _hook_session_rows(("Bash", _HOOK_DENIAL, True)))
    subdir = sdir / sid / "subagents"
    subdir.mkdir(parents=True)
    _write_rows(
        subdir / "agent-h.jsonl", _hook_session_rows(("Bash", _HOOK_DENIAL, True))
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    s = agg["sessions"][0]
    assert s["hookDenials"] == 1
    assert s["subAgents"]["errorsByCategory"] == {"runtime-exit": 1}


def _session_with_one_helper(tmp_path, sid, helper_rows):
    """process_session over a one-turn session whose one helper's transcript is `helper_rows`."""
    _write_rows_deep(tmp_path / f"{sid}.jsonl", _minimal_session_rows())
    _write_rows_deep(tmp_path / sid / "subagents" / "agent-h.jsonl", helper_rows)
    (tmp_path / "sessions").mkdir()
    return ex.process_session(tmp_path / f"{sid}.jsonl", tmp_path / "sessions")[0]


def _sub_agents_line(err):
    """The Sub-agents line of a run's stderr: the main line carries a hook-denials count too."""
    return next(ln for ln in err.splitlines() if ln.startswith("Sub-agents: "))


def test_hook_denials_inside_subagents_are_counted_beside_their_category(
    tmp_path, monkeypatch, capsys
):
    """A helper's denial is counted in a count of the helpers' own, as the main thread's is in
    the session's, and it keeps its ordinary category in the sub-agent taxonomy as well."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "hk000010-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _hook_session_rows(("Bash", _HOOK_DENIAL, True)))
    _write_rows_deep(
        sdir / sid / "subagents" / "agent-h.jsonl",
        _hook_session_rows(("Bash", _HOOK_DENIAL, True)),
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    s = agg["sessions"][0]
    assert s["hookDenials"] == 1
    assert s["subAgents"]["hookDenials"] == 1
    assert s["subAgents"]["errorsByCategory"] == {"runtime-exit": 1}
    assert agg["subAgentErrorTaxonomy"]["hookDenials"] == 1
    assert "hook-denials=1" in _sub_agents_line(capsys.readouterr().err)
    # known negative: a helper whose results only resemble a denial counts none, and the same
    # helper with one real denial added counts exactly that one
    look_alikes = _session_with_one_helper(
        tmp_path / "look-alikes",
        "hk000011-0000-0000-0000-000000000000",
        _hook_session_rows(*_HOOK_LOOK_ALIKES),
    )
    assert look_alikes["subAgents"]["hookDenials"] == 0
    one_real = _session_with_one_helper(
        tmp_path / "one-real",
        "hk000012-0000-0000-0000-000000000000",
        _hook_session_rows(*_HOOK_LOOK_ALIKES, ("Bash", _HOOK_DENIAL, True)),
    )
    assert one_real["subAgents"]["hookDenials"] == 1


def test_subagent_hook_denials_are_counted_past_the_sample_and_emission_caps(
    tmp_path, monkeypatch, capsys
):
    """A helper keeps SAMPLES_PER_CATEGORY * 2 samples and a session emits
    MAX_SUBAGENT_EMIT_PER_SESSION transcripts. Every helper here goes past the first and there is
    one helper more than the second, so a count taken from the samples or from the emitted
    helpers comes out lower than the number of denials. The main thread has none."""
    helpers = ex.MAX_SUBAGENT_EMIT_PER_SESSION + 1
    per_helper = ex.SAMPLES_PER_CATEGORY * 2 + 1
    sdir = tmp_path / "src"
    sid = "hk000013-0000-0000-0000-000000000000"
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows())
    for i in range(helpers):
        _write_rows_deep(
            sdir / sid / "subagents" / f"agent-h{i}.jsonl",
            _hook_session_rows(*[("Bash", _HOOK_DENIAL, True)] * per_helper),
        )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    sub = agg["sessions"][0]["subAgents"]
    assert sub["hookDenials"] == helpers * per_helper
    assert sub["errorsByCategory"] == {"runtime-exit": helpers * per_helper}
    assert sub["transcriptsEmitted"] == ex.MAX_SUBAGENT_EMIT_PER_SESSION
    assert sub["errorAgentsNotEmitted"] == 1
    assert sub["agentsWithErrors"] == helpers
    assert agg["subAgentErrorTaxonomy"]["hookDenials"] == helpers * per_helper
    assert agg["errorTaxonomy"]["hookDenials"]["count"] == 0
    line = _sub_agents_line(capsys.readouterr().err)
    assert f"hook-denials={helpers * per_helper}" in line


def test_the_aggregate_rolls_hook_denials_up(tmp_path, monkeypatch, capsys):
    sdir = tmp_path / "src"
    sdir.mkdir()
    _write_rows(
        sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl",
        _hook_session_rows(("Bash", _HOOK_DENIAL, True), ("Bash", _HOOK_DENIAL, True)),
    )
    _write_rows(
        sdir / "bbbb2222-0000-0000-0000-000000000000.jsonl",
        _hook_session_rows(("Bash", _HOOK_DENIAL, True)),
    )
    _write_rows(
        sdir / "cccc3333-0000-0000-0000-000000000000.jsonl",
        _hook_session_rows(("Bash", "ok", False)),
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert "hookDenials" in ex.SCHEMA_KEYS["session"]
    per_session = {s["sessionId"][:8]: s["hookDenials"] for s in agg["sessions"]}
    assert per_session == {"aaaa1111": 2, "bbbb2222": 1, "cccc3333": 0}
    bucket = agg["errorTaxonomy"]["hookDenials"]
    assert set(bucket) == {"count", "sessions", "samples"}
    assert bucket["count"] == 3
    assert sorted(bucket["sessions"]) == ["aaaa1111", "bbbb2222"]
    assert 0 < len(bucket["samples"]) <= 8
    assert all(smp.endswith(_HOOK_DENIAL) for smp in bucket["samples"])
    # the categories stay the categories: three runtime exits, and the user-refusal bucket is empty
    assert agg["errorTaxonomy"]["byCategory"]["runtime-exit"]["count"] == 3
    assert agg["errorTaxonomy"]["userRejected"]["count"] == 0
    assert "hook-denials=3" in capsys.readouterr().err


def test_hook_denials_are_counted_beyond_the_sample_caps(tmp_path, monkeypatch, capsys):
    """The samples are capped and the count is not. A session keeps SAMPLES_PER_CATEGORY samples
    and the roll-up keeps eight in all; these four sessions go past both, so a count taken while
    the samples still fit, or taken from them, comes out lower than the number of denials."""
    denials = {"aaaa1111": 7, "bbbb2222": 4, "cccc3333": 2, "dddd4444": 5}
    kept = sum(min(n, ex.SAMPLES_PER_CATEGORY) for n in denials.values())
    total = sum(denials.values())
    assert (ex.SAMPLES_PER_CATEGORY, kept, total) == (3, 11, 18), (
        "the fixture must go past the per-session cap (3 + 3 + 2 + 3 kept of 18) and the "
        "roll-up's cap of eight"
    )
    sdir = tmp_path / "src"
    sdir.mkdir()
    for sid8, n in denials.items():
        _write_rows(
            sdir / f"{sid8}-0000-0000-0000-000000000000.jsonl",
            _hook_session_rows(*[("Bash", _HOOK_DENIAL, True)] * n),
        )
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert {s["sessionId"][:8]: s["hookDenials"] for s in agg["sessions"]} == denials
    bucket = agg["errorTaxonomy"]["hookDenials"]
    assert bucket["count"] == total
    assert len(bucket["samples"]) == 8 < kept, "the samples are the capped part"
    assert f"hook-denials={total}" in capsys.readouterr().err


# A hook's own words are in the sample, and the hook's author wrote them: a key in them must not
# reach the aggregate. The sample is redacted on its own line, apart from the category samples.
def _run_hook_key_session(tmp_path, monkeypatch):
    key = _key("h")
    denial = f"PreToolUse:Bash hook error: blocked, token {key}, ask the owner"
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "hk000002-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _hook_session_rows(("Bash", denial, True)))
    agg = _run(sdir, tmp_path / "out", monkeypatch, self_check=False)
    digest = (tmp_path / "out" / "sessions" / f"{sid}.md").read_bytes().decode("utf-8")
    return "h" * 8, agg["errorTaxonomy"]["hookDenials"]["samples"], digest, agg


def test_a_key_in_a_hook_denial_is_redacted_in_the_samples(tmp_path, monkeypatch):
    fragment, samples, digest, agg = _run_hook_key_session(tmp_path, monkeypatch)
    assert len(samples) == 1 and "[REDACTED_KEY]" in samples[0], samples
    assert fragment not in json.dumps(agg) and fragment not in digest


def test_the_hook_sample_carries_the_key_when_nothing_redacts(tmp_path, monkeypatch):
    """Known positive for the test above: with the redactions emptied the sample holds the key, so
    its absence there is the redaction's doing and not a key that never reached the sample."""
    monkeypatch.setattr(ex, "REDACTIONS", [])
    fragment, samples, _, _ = _run_hook_key_session(tmp_path, monkeypatch)
    assert len(samples) == 1 and fragment in samples[0], samples


# --- what a helper's digest can show --------------------------------------------------------
# A sub-agent digest keeps the helper's messages and tool calls. What a helper hands back is the
# evidence a retrospective audits, so the line of a hand-back call shows its message and the line
# of a structured-output call each top-level key with the start of its value, RETURN_PREVIEW_CAP
# characters in all, while a plain-text final report keeps PER_MESSAGE_TEXT_CAP. A tool call's
# return is still cut to "ok" or an error line.
_REPORT_TEMPLATE = (
    _RETROSPECTIVE / "references" / "report-template.md"
)


def test_a_subagent_digest_shows_what_a_helper_handed_back(tmp_path):
    long_report = "REPORT " + "r" * 2990
    path = tmp_path / "agent-h.jsonl"
    _write_rows(
        path,
        [
            {"type": "user", "message": {"content": [_text("do the task")]}},
            _tool_call_with_input(
                "so1", "StructuredOutput", {"parts": [{"part": "STRUCTUREDPAYLOAD"}]}
            ),
            _result_record("so1", "STRUCTUREDRETURN accepted", {"ok": True}),
            _tool_call_with_input(
                "hb1",
                "SubagentHandback",
                {"message": "HANDBACKREPORT all checks passed"},
            ),
            {"type": "assistant", "message": {"content": [_text(long_report)]}},
        ],
    )
    text, _, _, _ = ex.render_subagent(path)
    lines = text.split("\n")
    structured = [ln for ln in lines if ln.startswith("  [StructuredOutput] ")]
    handback = [ln for ln in lines if ln.startswith("  [SubagentHandback] ")]
    assert len(structured) == 1 and "STRUCTUREDPAYLOAD" in structured[0], structured
    assert len(handback) == 1 and "HANDBACKREPORT" in handback[0], handback
    # a tool call's return is still cut to ok or an error line
    assert "STRUCTUREDRETURN" not in text and "    -> ok" in lines
    report = next(ln for ln in lines if ln.startswith("ASSISTANT: REPORT"))
    assert (
        len(report) == len("ASSISTANT: ") + ex.PER_MESSAGE_TEXT_CAP < len(long_report)
    )


def test_a_hand_back_summary_is_its_message_on_one_line_cut_at_the_return_cap():
    message = "first line\nsecond line\r\nthird line " + "m" * 3000
    summary = ex.tool_input_summary("SubagentHandback", {"message": message})
    assert summary.startswith("first line second line third line mmm"), summary[:60]
    assert "\n" not in summary and "\r" not in summary
    assert len(summary) == ex.RETURN_PREVIEW_CAP < len(message)


def test_a_structured_output_summary_shows_each_top_level_key_with_the_start_of_its_value():
    """A first value longer than the whole cap hides none of the keys after it, a short value is
    shown whole, and a value that is no string is shown as JSON, all on one line."""
    payload = {
        "report": "R" * 3000,
        "verdict": "PASS",
        "files": ["a.py", "b.py"],
        "notes": "line one\nline two",
    }
    summary = ex.tool_input_summary("StructuredOutput", payload)
    assert summary.startswith("report: " + "R" * 100), summary[:120]
    tail = '; verdict: PASS; files: ["a.py", "b.py"]; notes: line one line two'
    assert summary.endswith(tail), summary[-120:]
    assert len(summary) == ex.RETURN_PREVIEW_CAP
    assert ex.tool_input_summary("StructuredOutput", {}) == ""


def test_the_other_tools_keep_their_summaries():
    skill = ex.tool_input_summary("Skill", {"skill": "task-learnings"})
    assert skill == "task-learnings"
    assert ex.tool_input_summary("UnknownTool", {"description": "x" * 300}) == "x" * 100
    assert ex.tool_input_summary("UnknownTool", {"message": "a hand-back's word"}) == ""


def _returns_carrying(key):
    """(tool, input) for each return tool, the key put where a cut at RETURN_PREVIEW_CAP would
    split it: what is left of it before the cut, ten characters of its body, is too short for
    the redaction to match, so only a redaction made before the cut masks it. A blank goes
    before the key, because a key glued to a word is the word's tail to the redaction."""
    split = ex.RETURN_PREVIEW_CAP - len("sk-") - 10
    return (
        ("SubagentHandback", {"message": "m" * (split - 1) + " " + key}),
        (
            "StructuredOutput",
            {"report": "m" * (split - len("report: ") - 1) + " " + key},
        ),
        ("StructuredOutput", {"verdict": "PASS", "detail": f"token {key} ok"}),
    )


def test_a_key_in_a_return_is_redacted_in_its_summary():
    key = _key("j")
    for name, tool_input in _returns_carrying(key):
        summary = ex.tool_input_summary(name, tool_input)
        assert "j" * 8 not in summary, (name, summary[-60:])
        assert "[REDACTED_K" in summary, (name, summary[-60:])


def test_a_return_summary_carries_the_key_when_nothing_redacts(monkeypatch):
    """Known positive for the test above: with the redactions emptied (to show the guard bites)
    the same summaries carry the key's body, so its absence there is the redaction's doing."""
    monkeypatch.setattr(ex, "REDACTIONS", [])
    for name, tool_input in _returns_carrying(_key("j")):
        assert "j" * 8 in ex.tool_input_summary(name, tool_input), name


def test_the_report_template_says_dotnet_build_failures_moved_to_the_build_class():
    """A report made before .NET build output counted as a build error filed it as a test failure
    or a plain non-zero exit, so error counts set against that report's window move."""
    flat = " ".join(_learning_page(_REPORT_TEMPLATE).split())
    assert flat.count("## Pipeline Health") == 1, "the Pipeline Health heading is gone"
    assert "## Recommendations" in flat, "the heading after Pipeline Health is gone"
    section = flat.split("## Pipeline Health")[1].split("## Recommendations")[0]
    for phrase in (
        ".NET build failures",
        "`build-compile`",
        "`test-failure`",
        "`runtime-exit`",
        "report made before",
        "counts move",
    ):
        assert phrase in section, phrase


# --- replayed events ------------------------------------------------------------------------
# A session that was resumed or compacted can write earlier events into its transcript a second
# time. A repeat has the same top-level uuid, message, parent and timestamp as the original and a
# re-stamped slug, so it is not the same line byte for byte, and counted as written every tool call
# in the replayed span counts twice. iter_jsonl keys on the uuid alone, keeps the first occurrence
# and lets a line with no usable uuid through. The fixture has the shape of a real replay (the
# whole earlier span once more, in order, after the events that followed it) and the traps a wrong
# key falls into: two lines that share a message id (one API message is written as several lines,
# each with its own uuid), two turns with the same text and different uuids, a request blob that
# re-carries a tool call, and state lines that carry no uuid at all.
def _event(row, uuid, parent, message_id=None, **extra):
    event = {**row, "uuid": uuid, "parentUuid": parent, **extra}
    if message_id:
        event["message"] = {**row["message"], "id": message_id}
    return event


_REPLAYED_SPAN = [
    _event({"type": "user", "message": {"content": "run"}}, "u1", None),
    _event(_tool_call("t1", "Bash", "pytest"), "a1", "u1", "m1"),
    _event(_tool_result("t1", "Exit code 1 FAILED", is_error=True), "u2", "a1"),
]
_THINKING_TURN = {
    "type": "assistant",
    "message": {"content": [{"type": "thinking", "thinking": "x"}]},
}
_REQUEST_BLOB = {
    "type": "api-request-blob",
    "hash": "h",
    "message": {
        "content": [{"type": "tool_use", "id": "t2", "name": "Read", "input": {}}]
    },
}
_YES = {"type": "user", "message": {"content": "yes"}}


def _replay_rows():
    """Twelve rows: a state line, the span, four more events and a request blob, the span again."""
    return [
        {"type": "ai-title", "aiTitle": "t"},
        *_REPLAYED_SPAN,
        _event(_THINKING_TURN, "a2", "u2", "m2"),
        _event(
            _tool_call_with_input("t2", "Read", {"file_path": "a.py"}), "a3", "a2", "m2"
        ),
        _REQUEST_BLOB,
        _event(_YES, "u3", "a3"),
        _event(_YES, "u4", "u3"),
        *[{**row, "slug": "s"} for row in _REPLAYED_SPAN],
    ]


def _stamped(rows):
    """`rows` with a timestamp on each event, in file order. A repeat keeps the stamp of the event
    it repeats, as real replays do, so the stamps run backwards where the replay begins."""
    stamps = {}
    stamped = []
    for i, row in enumerate(rows):
        if "uuid" not in row:
            stamped.append(row)
            continue
        stamp = stamps.setdefault(row["uuid"], f"2026-06-20T10:00:{i:02d}Z")
        stamped.append({**row, "timestamp": stamp})
    return stamped


def _process(tmp_path, rows, name="replay", replays=None):
    """process_session over `rows`, written as <name>.jsonl; the session it returns."""
    path = _write_rows(tmp_path / f"{name}.jsonl", rows)
    sessions = tmp_path / "sessions"
    sessions.mkdir(exist_ok=True)
    args = () if replays is None else (replays,)
    return ex.process_session(path, sessions, *args)[0]


def test_the_replay_fixture_is_the_shape_the_tests_state():
    """The surface in numbers: twelve rows, ten of them events with a uuid, seven distinct uuids
    (so three repeats), and two rows with none: the state line and the request blob."""
    rows = _replay_rows()
    uuids = [row["uuid"] for row in rows if "uuid" in row]
    assert (len(rows), len(uuids), len(set(uuids))) == (12, 10, 7)
    without = [row["type"] for row in rows if "uuid" not in row]
    assert without == ["ai-title", "api-request-blob"]
    assert [row["slug"] for row in rows if "slug" in row] == ["s"] * 3


def test_a_replayed_span_counts_each_tool_call_once(tmp_path):
    sess = _process(tmp_path, _replay_rows())
    # the replayed "run" is not a fourth user message, and the second "yes" is a third
    assert sess["counts"] == {
        "userMsgs": 3,
        "assistantMsgs": 3,
        "toolUse": 2,
        "toolResult": 1,
        "thinking": 1,
    }
    assert sess["toolsUsed"] == {"Bash": 1, "Read": 1}
    assert sess["errorsByCategory"] == {"test-failure": 1}
    assert sess["behavior"]["repeatedCommands"] == []
    assert sess["behavior"]["buildTestLoops"] == []


def test_two_turns_with_the_same_text_and_different_uuids_are_both_kept(tmp_path):
    """A key on the message text would fold the second "yes" into the first. Real transcripts hold
    many such pairs, and here the replay of the first one is the only repeat."""
    rows = [
        _event(_YES, "u3", None),
        _event(_YES, "u4", "u3"),
        _event(_YES, "u3", None, slug="s"),
    ]
    assert _process(tmp_path, rows)["counts"]["userMsgs"] == 2


def test_events_that_share_a_message_id_are_each_kept(tmp_path):
    """One API message is written as several lines, each with its own uuid. A key on the message id
    would keep the first and lose the tool call the second one carries."""
    call = _tool_call_with_input("t2", "Read", {"file_path": "a.py"})
    rows = [
        _event(_THINKING_TURN, "a2", None, "m2"),
        _event(call, "a3", "a2", "m2"),
        _event(_THINKING_TURN, "a2", None, "m2", slug="s"),
    ]
    counts = _process(tmp_path, rows)["counts"]
    assert (counts["assistantMsgs"], counts["thinking"], counts["toolUse"]) == (2, 1, 1)


@pytest.mark.parametrize(
    "unusable",
    [
        {},
        {"uuid": None},
        {"uuid": ""},
        {"uuid": 7},
        {"uuid": ["x"]},
        {"uuid": {"k": 1}},
    ],
    ids=["absent", "null", "empty", "number", "list", "object"],
)
def test_lines_without_a_usable_uuid_are_each_kept(unusable, tmp_path):
    """State lines carry no uuid, and neither do the rows of an older transcript. Two such lines
    that read alike are two events, never folded into one, and an id that cannot be a dict key (a
    list) must not stop the run."""
    row = {**_tool_call("t9", "Bash", "make"), **unusable}
    sess = _process(
        tmp_path, [row, row, {"type": "user", "message": {"content": "go"}}]
    )
    assert sess["counts"]["toolUse"] == 2


def test_iter_jsonl_yields_each_event_once_and_keeps_the_first_occurrence(tmp_path):
    path = _write_rows(
        tmp_path / "t.jsonl",
        [
            {"type": "user", "uuid": "u1", "cwd": "first"},
            {"type": "user", "uuid": "u2"},
            {"type": "user", "uuid": "u1", "cwd": "second", "slug": "s"},
        ],
    )
    events = list(ex.iter_jsonl(path))
    assert [e["uuid"] for e in events] == ["u1", "u2"]
    assert events[0]["cwd"] == "first"


def test_iter_jsonl_reports_the_uuid_of_each_repeat_it_leaves_out(tmp_path):
    path = _write_rows(tmp_path / "t.jsonl", _replay_rows())
    left_out = []
    assert len(list(ex.iter_jsonl(path, left_out))) == 9
    assert left_out == ["u1", "a1", "u2"]
    # each call remembers only its own file: the same read again finds the same nine
    assert len(list(ex.iter_jsonl(path))) == 9


def test_a_replayed_operator_turn_is_listed_once(tmp_path):
    rows = [
        _human("first typed message", source="typed", uuid="u1"),
        _human("first typed message", source="typed", uuid="u2"),
        _human("first typed message", source="typed", uuid="u1", slug="s"),
    ]
    assert _operator_turns_of(tmp_path, rows) == ["first typed message"] * 2


def test_a_replayed_session_digest_holds_each_turn_and_call_once(tmp_path):
    _, lines = _digest_lines_of(tmp_path, _replay_rows())
    users = [ln for ln in lines if ln.startswith("USER: ")]
    assert users == ["USER: run", "USER: yes", "USER: yes"]
    assert lines.count("  [Bash] pytest") == 1


def test_a_replay_in_a_subagent_transcript_is_counted_once(tmp_path):
    path = _write_rows(tmp_path / "agent-r.jsonl", _replay_rows())
    text, msgs, errs, _ = ex.render_subagent(path)
    assert msgs == 7  # u1 a1 u2 a2 a3 u3 u4, once each
    assert errs == {"test-failure": 1}
    assert text.split("\n").count("  [Bash] pytest") == 1


def test_process_session_reports_the_repeats_it_left_out_by_session(tmp_path):
    replays = {}
    _process(tmp_path, _replay_rows(), replays=replays)
    assert replays == {"replay": 3}
    # a session with no repeat leaves no entry
    _process(tmp_path, _replay_rows()[:9], name="plain", replays=replays)
    assert replays == {"replay": 3}
    # a helper's repeats join the entry of the session that ran it
    helpers = tmp_path / "replay" / "subagents"
    helpers.mkdir(parents=True)
    _write_rows(helpers / "agent-r.jsonl", _replay_rows())
    replays.clear()
    _process(tmp_path, _replay_rows(), replays=replays)
    assert replays == {"replay": 6}


def test_a_replay_only_in_a_helper_transcript_is_reported_for_its_session(tmp_path):
    """The test above gives the main transcript a replay as well as the helper's. Here only the
    helper's replays, so an entry made only when the main transcript repeats, or one counted
    before the helpers are read, never sees the session."""
    helpers = tmp_path / "replay" / "subagents"
    helpers.mkdir(parents=True)
    helper = _write_rows(helpers / "agent-r.jsonl", _replay_rows()[:9])
    replays = {}
    _process(tmp_path, _replay_rows()[:9], replays=replays)
    assert replays == {}  # known negative: the helper repeats nothing either
    _write_rows(helper, _replay_rows())
    _process(tmp_path, _replay_rows()[:9], replays=replays)
    assert replays == {"replay": 3}


def _replay_lines(captured):
    return [ln for ln in captured.err.splitlines() if ln.startswith("Replayed events")]


def test_the_replays_left_out_are_reported_once_on_stderr(
    tmp_path, monkeypatch, capsys
):
    sdir = tmp_path / "src"
    sdir.mkdir()
    replayed, other, plain = (
        f"{head}-0000-0000-0000-000000000000"
        for head in ("aaaa1111", "bbbb2222", "cccc3333")
    )
    _write_rows(sdir / f"{replayed}.jsonl", _replay_rows())
    helpers = sdir / replayed / "subagents"
    helpers.mkdir(parents=True)
    _write_rows(helpers / "agent-r.jsonl", _replay_rows())
    _write_rows(sdir / f"{other}.jsonl", _replay_rows())
    _write_rows(sdir / f"{plain}.jsonl", _replay_rows()[:9])
    _run(sdir, tmp_path / "out", monkeypatch)
    lines = _replay_lines(capsys.readouterr())
    # three in the main transcript and three in the helper's, all in one session, and three in another
    assert len(lines) == 1, lines
    assert "9 repeated event(s)" in lines[0] and "2 session(s)" in lines[0], lines[0]


def test_a_replay_only_in_a_helper_transcript_is_reported_on_stderr(
    tmp_path, monkeypatch, capsys
):
    """The line is for the repeats of a whole session. A session whose own transcript repeats
    nothing is still reported when a helper's does, and not otherwise."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "aaaa1111-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _replay_rows()[:9])
    helper = sdir / sid / "subagents" / "agent-r.jsonl"
    helper.parent.mkdir(parents=True)
    _write_rows(helper, _replay_rows()[:9])
    _run(sdir, tmp_path / "out", monkeypatch)
    # known negative: nothing repeats anywhere, so nothing is reported
    assert _replay_lines(capsys.readouterr()) == []
    _write_rows(helper, _replay_rows())
    _run(sdir, tmp_path / "again", monkeypatch)
    lines = _replay_lines(capsys.readouterr())
    assert len(lines) == 1, lines
    assert "3 repeated event(s)" in lines[0] and "1 session(s)" in lines[0], lines[0]


def test_nothing_is_reported_when_nothing_was_replayed(tmp_path, monkeypatch, capsys):
    sdir = tmp_path / "src"
    sdir.mkdir()
    transcript = sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl"
    _write_rows(transcript, _replay_rows()[:9])
    _run(sdir, tmp_path / "out", monkeypatch)
    assert _replay_lines(capsys.readouterr()) == []
    # known positive: the same session with the replay put back is reported
    _write_rows(transcript, _replay_rows())
    _run(sdir, tmp_path / "again", monkeypatch)
    assert len(_replay_lines(capsys.readouterr())) == 1


def test_a_replay_in_a_session_the_aggregate_leaves_out_is_not_reported(
    tmp_path, monkeypatch, capsys
):
    """The line sits beside the aggregate's counts and explains them, so it counts the sessions
    that reached the aggregate: this one has no real user message and is dropped."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    dropped = [
        _event(_THINKING_TURN, "a2", None, "m2"),
        _event(_THINKING_TURN, "a2", None, "m2", slug="s"),
    ]
    _write_rows(sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl", dropped)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert agg["sessions"] == []
    assert _replay_lines(capsys.readouterr()) == []


def test_the_aggregate_has_no_key_for_replays(tmp_path, monkeypatch):
    """The number is for stderr: a key in the aggregate would change the schema for a count that a
    run reports once. The same session without its replay shows the same keys."""
    name = "aaaa1111-0000-0000-0000-000000000000.jsonl"
    keys = {}
    for label, rows in (("with", _replay_rows()), ("without", _replay_rows()[:9])):
        sdir = tmp_path / f"src-{label}"
        sdir.mkdir()
        _write_rows(sdir / name, rows)
        keys[label] = _run(sdir, tmp_path / f"out-{label}", monkeypatch)
    agg = keys["with"]
    assert set(agg) == set(ex.SCHEMA_KEYS["top"])
    assert [set(s) for s in agg["sessions"]] == [set(ex.SCHEMA_KEYS["session"])]
    for part in ("stats", "errorTaxonomy", "subAgentErrorTaxonomy"):
        assert set(agg[part]) == set(keys["without"][part]), part
    assert "replay" not in json.dumps(agg).lower()


def test_the_prescan_still_reads_a_replayed_transcript(tmp_path, monkeypatch, capsys):
    """The pre-scan reads timestamps off the raw lines and never goes through iter_jsonl, and a
    repeat carries the original's timestamp: a window around the session keeps it, counted once,
    and a window after it skips it before it is parsed, so nothing is reported for it."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    _write_rows(
        sdir / "aaaa1111-0000-0000-0000-000000000000.jsonl", _stamped(_replay_rows())
    )

    def run(label, *window):
        out = tmp_path / label
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "extract_sessions.py",
                str(sdir),
                _relative_out(monkeypatch, out),
                *window,
            ],
        )
        ex.main()
        agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
        return agg, capsys.readouterr()

    agg, captured = run("inside", "--since", "2026-06-20", "--until", "2026-06-20")
    assert [s["counts"]["toolUse"] for s in agg["sessions"]] == [2]
    assert len(_replay_lines(captured)) == 1
    assert "Pre-scan skipped 0" in captured.err

    agg, captured = run("after", "--since", "2026-06-25")
    assert agg["sessions"] == []
    assert "Pre-scan skipped 1" in captured.err
    assert _replay_lines(captured) == []


def test_the_interaction_digest_counts_a_replayed_turn_once(tmp_path, monkeypatch):
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "rp000001-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _replay_rows())
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(sdir),
            _relative_out(monkeypatch, out),
            "--session",
            sid[:8],
            "--digest",
        ],
    )
    ex.main()
    digest = (out / "interaction-digest.md").read_text(encoding="utf-8")
    assert _listed(digest) == ["run", "yes", "yes"]
    assert "- Volume: 3 operator turns," in digest


# --- sub-agent files ------------------------------------------------------------------------
# A session folder has three siblings: subagents/, workflows/ and tool-results/, and every .jsonl
# file of the folder lives under subagents/. A helper's transcript is agent-<id>.jsonl, directly
# under it or under workflows/wf_<run>/. Each workflow run also leaves one journal.jsonl beside
# its agents: the run's event log (no message, no uuid), which is not a transcript, so counting it
# made every workflow run one helper too many. A sidecar (agent-<id>.meta.json) is not a filter
# either: real agent transcripts exist without one.
_SUBAGENT_SIDECARS = {  # path under subagents/ -> the sidecar's agentType, None for no sidecar
    "agent-a1.jsonl": "general-purpose",
    "agent-a2.jsonl": None,
    "workflows/wf_r1/agent-a3.jsonl": "workflow-subagent",
    "workflows/wf_r1/agent-a4.jsonl": "workflow-subagent",
    "workflows/wf_r2/agent-a5.jsonl": "workflow-subagent",
}
_JOURNALS = ("workflows/wf_r1/journal.jsonl", "workflows/wf_r2/journal.jsonl")
# the siblings of subagents/ that hold no transcript at all (paths under the session folder)
_RUN_FILES = (
    "workflows/wf_r1.json",
    "workflows/scripts/demo-wf_r1.js",
    "tool-results/toolu_1.txt",
)


def _journal_rows():
    """A run's event log, longer than any agent transcript here: launched, started, then results."""
    return [
        {"event": "launched", "run": "r1"},
        {"event": "started", "agentId": "a3"},
        *({"event": "result", "agentId": "a3", "step": i} for i in range(40)),
    ]


def _subagent_layout(tmp_path):
    """One session that ran two plain helpers and two workflow runs, laid out as the harness does.
    Returns the source dir, the session id and the paths of the five agent transcripts."""
    sdir = tmp_path / "src"
    sdir.mkdir()
    sid = "sa000001-0000-0000-0000-000000000000"
    _write_rows(sdir / f"{sid}.jsonl", _minimal_session_rows())
    root = sdir / sid
    agents = []
    for rel, agent_type in _SUBAGENT_SIDECARS.items():
        path = root / "subagents" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_rows(
            path,
            [
                {"type": "user", "message": {"content": [_text("do the task")]}},
                {"type": "assistant", "message": {"content": [_text("done")]}},
            ],
        )
        if agent_type:
            path.with_suffix(".meta.json").write_text(
                json.dumps({"agentType": agent_type, "description": "a helper"}),
                encoding="utf-8",
            )
        agents.append(path)
    for rel in _JOURNALS:
        _write_rows(root / "subagents" / rel, _journal_rows())
    for rel in _RUN_FILES:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    return sdir, sid, agents


def test_only_agent_transcripts_are_sub_agents(tmp_path, monkeypatch):
    sdir, sid, agents = _subagent_layout(tmp_path)
    journals = [sdir / sid / "subagents" / rel for rel in _JOURNALS]
    assert min(j.stat().st_size for j in journals) > max(
        a.stat().st_size for a in agents
    ), "the journals must be the largest files, or a count that took them would hide it"
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    sub = agg["sessions"][0]["subAgents"]
    assert sub["count"] == len(_SUBAGENT_SIDECARS) == 5
    assert sub["bytes"] == sum(a.stat().st_size for a in agents)
    assert sub["msgs"] == 10  # a user turn and an assistant turn in each of the five
    # the agent with no sidecar is still an agent, typed "?"
    assert sorted(a["type"] for a in sub["agents"]) == [
        "?",
        "general-purpose",
        "workflow-subagent",
        "workflow-subagent",
        "workflow-subagent",
    ]
    assert agg["stats"]["subAgent"]["files"] == 5
    assert agg["subAgentErrorTaxonomy"]["totalAgents"] == 5
    # a journal among the largest files would also have been emitted as a high-signal digest
    assert sub["highSignal"] and all(
        "journal" not in h["file"] for h in sub["highSignal"]
    )


def _write_rows_deep(path, rows):
    """_write_rows for a path whose folders do not exist yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return _write_rows(path, rows)


def test_a_run_folder_with_only_a_journal_counts_no_sub_agent(tmp_path):
    sid = "sa000002-0000-0000-0000-000000000000"
    _write_rows(tmp_path / f"{sid}.jsonl", _minimal_session_rows())
    _write_rows_deep(
        tmp_path / sid / "subagents" / "workflows" / "wf_r1" / "journal.jsonl",
        _journal_rows(),
    )
    (tmp_path / "sessions").mkdir()
    sess = ex.process_session(tmp_path / f"{sid}.jsonl", tmp_path / "sessions")[0]
    sub = sess["subAgents"]
    assert (sub["count"], sub["bytes"], sub["msgs"]) == (0, 0, 0)
    assert sub["agents"] == [] and sub["highSignal"] == []
    assert not (tmp_path / "sessions" / "sub").exists()


@pytest.mark.parametrize(
    ("name", "counted"),
    [
        ("agent-x.jsonl", True),
        ("agent-1.jsonl", True),
        ("agent-07.jsonl", True),
        ("agent-a0123456789abcdef.jsonl", True),
        ("journal.jsonl", False),
        ("notes.jsonl", False),
        ("agent.jsonl", False),
        ("agents.jsonl", False),
        ("agent-x.meta.json", False),
        ("agent-x.jsonl.bak", False),
    ],
)
def test_the_file_name_decides_what_a_sub_agent_is(name, counted, tmp_path):
    sid = "sa000003-0000-0000-0000-000000000000"
    _write_rows(tmp_path / f"{sid}.jsonl", _minimal_session_rows())
    _write_rows_deep(
        tmp_path / sid / "subagents" / name,
        [{"type": "user", "message": {"content": [_text("do the task")]}}],
    )
    (tmp_path / "sessions").mkdir()
    sess = ex.process_session(tmp_path / f"{sid}.jsonl", tmp_path / "sessions")[0]
    assert sess["subAgents"]["count"] == (1 if counted else 0)


_SCHEMA_REFERENCE = (
    _RETROSPECTIVE / "references" / "extractor-output-schema.md"
)


def test_the_docstring_and_the_schema_reference_describe_the_sub_agent_file_pattern():
    flat = " ".join(_learning_page(_SCHEMA_REFERENCE).split())
    assert "<id>/subagents/**/*.jsonl" not in flat, (
        "the reference still says every .jsonl"
    )
    assert f"`<id>/subagents/**/{ex.SUBAGENT_GLOB}`" in flat
    assert "journal.jsonl" in flat
    doc = " ".join(inspect.getdoc(ex.walk_subagents).split())
    assert ex.SUBAGENT_GLOB in doc and "journal.jsonl" in doc


# --- .NET commands in the build-and-test loop detector ----------------------------------------
# buildTestLoops is the part of repeatedCommands that TEST_BUILD_RE matches. The pattern knew the
# Python and JavaScript tools and no .NET command, so a .NET session showed none of its
# build-and-test loops. Each case below runs one command twice through process_session, the real
# detector. The positives are the listed commands in the shapes they are typed: with arguments,
# chained after another command, with ".exe", in any case, with extra blanks, by path. The near
# misses repeat just the same, so that each one is SEEN as a repeat and is left out by the
# pattern alone: a near miss that never repeated would pass without testing anything.
_DOTNET_RUNS = {
    "dotnet-build": "dotnet build",
    "dotnet-test": "dotnet test --no-build --filter Category=Unit",
    "dotnet-restore": "dotnet restore",
    "dotnet-publish": "dotnet publish -c Release -o out",
    "dotnet-msbuild": "dotnet msbuild App.sln -t:Rebuild",
    "msbuild": "msbuild App.sln /m",
    "nuget-restore": "nuget restore App.sln",
    "dotnet-format": "dotnet format --verify-no-changes",
    "chained": "cd src && dotnet build --no-restore && dotnet test",
    "exe-and-case": "MSBuild.exe App.sln /p:Configuration=Release",
    "exe-with-a-verb": "nuget.exe restore App.sln",
    "extra-blanks": "dotnet  build",
    "tab-between-the-words": "dotnet\tbuild",
    "by-path": "/usr/share/dotnet/dotnet test",
}
_DOTNET_NEAR_MISSES = {
    "dotnet-info": "dotnet --info",
    "dotnet-new": "dotnet new console",
    "dotnet-run": "dotnet run",
    "build-server": "dotnet build-server shutdown",
    "another-nuget-verb": "nuget sources list",
    "file-named-like-msbuild": "cat msbuild.log",
    "folder-named-like-msbuild": "ls tools/msbuild/bin",
    "file-named-like-nuget": "cat nuget.config",
    "file-named-like-a-verb": "cat dotnet-build.log",
    "script-named-after-the-program": "./scripts/run-msbuild App.sln",
    "name-ending-in-the-program": "my_msbuild App.sln",
    "extension-named-like-the-program": "cat foo.msbuild",
    "name-starting-with-the-program": "msbuildx App.sln",
    "windows-folder-named-like-msbuild": r"dir tools\msbuild\bin",
    "verb-on-the-next-line": "export PATH=$PATH:/opt/dotnet\ntest -d src",
    "not-dotnet-at-all": "git status",
}
# what the pattern matched before the .NET commands were added: it must keep every one
_COMMANDS_THE_PATTERN_ALWAYS_KNEW = {
    "pytest": "pytest -q",
    "uv-run": "uv run pytest",
    "npm-test": "npm test",
    "ruff": "ruff check .",
    "mypy": "mypy src",
    "basedpyright": "basedpyright",
    "alembic": "alembic upgrade head",
    "compose-test": "docker compose run --rm api test",
}


def _behavior_of_a_command_run_twice(tmp_path, command, tool="Bash"):
    """The behavior block of a session in which `tool` runs `command` two times."""
    rows = [{"type": "user", "message": {"content": "get it building"}}]
    for n in (1, 2):
        rows += [_tool_call(f"x{n}", tool, command), _tool_result(f"x{n}", "ok")]
    return _process(tmp_path, rows, name="loops")["behavior"]


@pytest.mark.parametrize("name", sorted(_DOTNET_RUNS))
def test_a_repeated_dotnet_build_or_test_command_is_a_loop(name, tmp_path):
    command = _DOTNET_RUNS[name]
    behavior = _behavior_of_a_command_run_twice(tmp_path, command)
    assert behavior["buildTestLoops"] == [{"cmd": command, "count": 2}]


@pytest.mark.parametrize("name", sorted(_DOTNET_NEAR_MISSES))
def test_a_repeated_command_that_only_looks_like_a_dotnet_run_is_not_a_loop(
    name, tmp_path
):
    command = _DOTNET_NEAR_MISSES[name]
    behavior = _behavior_of_a_command_run_twice(tmp_path, command)
    assert behavior["repeatedCommands"] == [{"cmd": command, "count": 2}], "not seen"
    assert behavior["buildTestLoops"] == []


@pytest.mark.parametrize("name", sorted(_COMMANDS_THE_PATTERN_ALWAYS_KNEW))
def test_a_command_the_pattern_matched_before_is_still_a_loop(name, tmp_path):
    command = _COMMANDS_THE_PATTERN_ALWAYS_KNEW[name]
    behavior = _behavior_of_a_command_run_twice(tmp_path, command)
    assert behavior["buildTestLoops"] == [{"cmd": command, "count": 2}]


def test_the_powershell_tool_runs_dotnet_loops_too(tmp_path):
    behavior = _behavior_of_a_command_run_twice(tmp_path, "dotnet test", "PowerShell")
    assert behavior["buildTestLoops"] == [{"cmd": "dotnet test", "count": 2}]


def _dotnet_build_ending_at(length):
    """`cd <filler> && dotnet build`, made `length` characters long."""
    filler = "x" * (length - len("cd  && dotnet build"))
    return f"cd {filler} && dotnet build"


def _characters_of_a_command_the_detector_reads(tmp_path):
    """The stored text of a very long command is as long as what the detector reads of it."""
    folder = tmp_path / "long"
    folder.mkdir()
    command = _dotnet_build_ending_at(500)
    behavior = _behavior_of_a_command_run_twice(folder, command)
    kept = behavior["repeatedCommands"][0]["cmd"]
    assert len(kept) < len(command), "the command was kept whole"
    return len(kept)


@pytest.mark.parametrize(
    ("past_the_limit", "is_a_loop"),
    [(0, True), (1, False)],
    ids=["ends-at-the-limit", "one-past-the-limit"],
)
def test_a_dotnet_command_counts_only_inside_the_characters_the_detector_reads(
    past_the_limit, is_a_loop, tmp_path
):
    limit = _characters_of_a_command_the_detector_reads(tmp_path)
    command = _dotnet_build_ending_at(limit + past_the_limit)
    behavior = _behavior_of_a_command_run_twice(tmp_path, command)
    assert len(behavior["repeatedCommands"]) == 1, "not seen"
    assert bool(behavior["buildTestLoops"]) is is_a_loop


def test_the_listed_dotnet_commands_are_the_ones_the_tests_state():
    """The surface in numbers: eight commands, none twice, each led by one of three programs."""
    commands = ex.DOTNET_BUILD_TEST_COMMANDS
    assert len(commands) == 8 and len(set(commands)) == 8
    programs = {command.split()[0] for command in commands}
    assert programs == {"dotnet", "msbuild", "nuget"}


@pytest.mark.parametrize("tail", ["", " App.sln"], ids=["bare", "with-an-argument"])
def test_the_pattern_matches_every_listed_dotnet_command(tail):
    assert ex.TEST_BUILD_RE.search("dotnet test"), "the pattern knows no .NET command"
    commands = ex.DOTNET_BUILD_TEST_COMMANDS
    missed = [c for c in commands if not ex.TEST_BUILD_RE.search(c + tail)]
    assert missed == []


def _commands_left_out(text, commands):
    """The commands that `text` does not name as a code span of their own."""
    return [command for command in commands if f"`{command}`" not in text]


def _dotnet_words_beyond_the_list(pattern):
    """What .NET the pattern holds once the listed commands' own patterns are taken out of it."""
    for command in ex.DOTNET_BUILD_TEST_COMMANDS:
        pattern = pattern.replace(ex._command_pattern(command), "")
    return [word for word in ("dotnet", "msbuild", "nuget") if word in pattern.lower()]


def _top_level_alternatives(pattern):
    """`pattern` cut at the `|` that stand outside every group, so a group keeps its own."""
    parts, depth, start, escaped = [], 0, 0, False
    for i, char in enumerate(pattern):
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "|" and depth == 0:
            parts.append(pattern[start:i])
            start = i + 1
    return [*parts, pattern[start:]]


def _alternatives_beyond_the_list(pattern):
    """The alternatives after the first, the group of the tools the pattern always knew, that are
    not the pattern of a listed command: whatever was written into the pattern by hand."""
    listed = [ex._command_pattern(command) for command in ex.DOTNET_BUILD_TEST_COMMANDS]
    return [part for part in _top_level_alternatives(pattern)[1:] if part not in listed]


def test_the_checks_on_the_list_flag_a_planted_miss_and_pass_a_near_miss():
    """Each check is fired at a known positive before its clean result means anything. A text
    that names one command of two, the old sentence, and a longer command are all flagged; a
    pattern with a command written into it by hand is flagged, for each program the list holds
    and for a runner that is none of them, at the end of the pattern and in the middle of it;
    the pattern as it is is not."""
    pair = ("dotnet build", "dotnet test")
    assert _commands_left_out("`dotnet build` and `dotnet test`", pair) == []
    assert _commands_left_out("`dotnet build` only", pair) == ["dotnet test"]
    assert _commands_left_out("`dotnet build-server`, `dotnet test`", pair) == [pair[0]]
    old_sentence = "subset of repeatedCommands matching test/build"
    assert _commands_left_out(old_sentence, pair) == list(pair)
    pattern = ex.TEST_BUILD_RE.pattern
    planted = pattern + "|dotnet ef|msbuild /t:x|nuget pack"
    assert _dotnet_words_beyond_the_list(planted) == ["dotnet", "msbuild", "nuget"]
    assert _dotnet_words_beyond_the_list(pattern) == []
    runner = r"vstest\.console"
    first = ex._command_pattern(ex.DOTNET_BUILD_TEST_COMMANDS[0])
    at_the_end = pattern + "|" + runner
    in_the_middle = pattern.replace("|" + first, "|" + runner + "|" + first, 1)
    assert in_the_middle != pattern, "the plant did not land"
    assert _alternatives_beyond_the_list(at_the_end) == [runner]
    assert _alternatives_beyond_the_list(in_the_middle) == [runner]
    assert _alternatives_beyond_the_list(pattern) == []


def test_the_pattern_holds_no_dotnet_command_the_list_leaves_out():
    """The reference is held to the list, so a command written into the pattern by hand would
    reach neither the reference nor this test: it has to come through the list. The pattern is
    the group of the old tools and one alternative for each listed command, and holds no .NET
    word beside those."""
    pattern = ex.TEST_BUILD_RE.pattern
    assert "dotnet" in pattern.lower(), "the pattern names no .NET command"
    assert _dotnet_words_beyond_the_list(pattern) == []
    commands = ex.DOTNET_BUILD_TEST_COMMANDS
    parts = _top_level_alternatives(pattern)
    assert len(parts) == 1 + len(commands), "the pattern was cut wrong"
    assert _alternatives_beyond_the_list(pattern) == []


def test_the_docstring_of_the_command_pattern_says_a_backslash_ends_a_program():
    doc = " ".join(inspect.getdoc(ex._command_pattern).split())
    assert "a slash or a backslash after it" in doc


def test_the_schema_reference_names_each_dotnet_command_the_loop_detector_matches(
    tmp_path,
):
    """Where the reference says what buildTestLoops holds, it names the pattern, every .NET
    command in the list the pattern is built from, how much of a command is read, and that a
    backslash ends a program as a slash does. The list and the number are read from the
    extractor."""
    flat = " ".join(_learning_page(_SCHEMA_REFERENCE).split())
    first, last = "### `sessions[]`", "## Redaction & privacy"
    assert flat.count(first) == 1, "the sessions[] heading is gone"
    assert flat.count(last) == 1, "the heading after sessions[] is gone"
    section = flat.split(first)[1].split(last)[0]
    assert "`TEST_BUILD_RE`" in section, "the reference does not name the pattern"
    assert ".NET commands" in section, "the reference does not say .NET commands"
    assert _commands_left_out(section, ex.DOTNET_BUILD_TEST_COMMANDS) == []
    limit = _characters_of_a_command_the_detector_reads(tmp_path)
    window = f"first {limit} characters of the command"
    assert window in section, "the reference does not give the reading limit"
    assert "slash or backslash" in section, "the reference leaves out the backslash"


# --- the per-parent pick limit, as the skill and the schema reference say it -------------------
_SKILL_DOC = _RETROSPECTIVE / "SKILL.md"


def _between_headings(flat, first, last):
    """The text between two headings of a whitespace-folded document. A heading that is not
    found, or the first one found twice, fails loudly, so a renamed heading cannot turn a
    check into a pass."""
    assert flat.count(first) == 1, f"{first!r} is not found exactly once"
    rest = flat.split(first)[1]
    assert last in rest, f"{last!r} does not follow {first!r}"
    return rest.split(last)[0]


def test_the_heading_cut_fails_loudly_when_a_heading_is_missing_or_repeated():
    doc = "# top ## one alpha ## two beta ## one gamma"
    assert _between_headings(doc, "## two", "## one") == " beta "
    for first, last in (
        ("## nope", "## one"),
        ("## one", "## two"),
        ("## two", "## nope"),
    ):
        with pytest.raises(AssertionError):
            _between_headings(doc, first, last)


def test_the_skill_says_the_pick_limit_per_parent_and_how_a_cut_digest_is_written_longer():
    flat = " ".join(_learning_page(_SKILL_DOC).split())
    heading = f"### Phase 3 {chr(0x2014)} Deep-Dive the Substantial Sessions"
    section = _between_headings(flat, heading, "### Phase 3b")
    assert "Two standing extractor improvements" not in section
    assert "cap sub-agent picks per parent session for diversity" not in section
    limit = ex.SUBAGENT_DEEPDIVE_PER_PARENT_CAP
    built = f"caps sub-agent picks at {limit} per parent session while others remain"
    assert built in section
    assert "(an uncalibrated default)" in section
    assert "`transcriptOmittedBytes` is above 0" in section
    assert "`--digest-cap <KB>`" in section


def test_the_schema_reference_example_rule_is_the_one_the_extractor_emits():
    flat = " ".join(_learning_page(_SCHEMA_REFERENCE).split())
    first = "### `deepDiveCandidates` / `subAgentDeepDiveCandidates` (v4)"
    section = _between_headings(flat, first, "### `stats`")
    assert "per parent session while others remain" in section
    rule = ex.select_subagent_deep_dive([])["selectionRule"]
    assert f'"selectionRule": "{rule}"' in section


# --- environment: refused or stopped by the harness or a hook (schema v5) ---------------------
# Three shapes, each named by text the harness or the kit's own hook writes and anchored where that
# text opens an error record. The fixtures follow the shapes real transcripts carry: the harness
# wraps a refused sleep in its own error tag, a usage limit stops a turn with an assistant record
# the harness marks as an API error, and the kit's shell-prefix gate denies with its own text as the
# whole reason. The commands, times and zones in them are made up. The gate's text is read from the
# hook itself, loaded by path, so no copy of it lives in this file.
_SLEEP_ADVICE = (
    ". To wait for a condition, use Monitor with an until-loop (e.g. `until <check>; do sleep 2; "
    "done`). To wait for a command you started, use run_in_background: true."
)
_SLEEP_DENIAL = (
    "<tool_use_error>Blocked: sleep 30 followed by: uv run pytest -q"
    + _SLEEP_ADVICE
    + "</tool_use_error>"
)
_START_SLEEP_DENIAL = (
    "<tool_use_error>Blocked: Start-Sleep 30 followed by: Get-ChildItem"
    + _SLEEP_ADVICE
    + "</tool_use_error>"
)
# A long sleep with nothing after it is refused by the same guard in a sentence of its own; the
# harness prints PowerShell's `Start-Sleep -Seconds N` as `Start-Sleep N` there too.
_STANDALONE_SLEEP_DENIAL = (
    "<tool_use_error>Blocked: standalone sleep 31" + _SLEEP_ADVICE + "</tool_use_error>"
)
_STANDALONE_START_SLEEP_DENIAL = (
    "<tool_use_error>Blocked: standalone Start-Sleep 31"
    + _SLEEP_ADVICE
    + "</tool_use_error>"
)
_LIMIT_SENTENCE = "You've hit your 5-hour limit · resets 2:30pm (UTC)"
_SESSION_LIMIT_SENTENCE = "You've hit your session limit · resets 4am (UTC)"
_GATE_HOOK = Path(__file__).resolve().parents[3] / "hooks" / "gate_shell_prefix.py"
_MOVE = "<MOVE>"  # stands for the gate's MOVE text in a table; filled in by _filled


def _gate_texts():
    """{the shape of each refusal the gate gives: its text}, from the hook loaded by path.
    Bytecode is not written, because the hook sits inside the plugin payload."""
    assert _GATE_HOOK.is_file(), f"the kit gate is not where it was: {_GATE_HOOK}"
    spec = importlib.util.spec_from_file_location(
        "gate_shell_prefix_for_extractor_tests", _GATE_HOOK
    )
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(gate)
    finally:
        sys.dont_write_bytecode = previous
    return {
        "cd-denial" if family == gate.MOVE else f"{family}-denial": text
        for family, text in gate._TEXTS.items()
    }


def _filled(text):
    return text.replace(_MOVE, _gate_texts()["cd-denial"])


def _opens(anchor, text):
    """True when `anchor` is a non-empty opening of `text` that ends where a word ends."""
    if not anchor or not text.startswith(anchor):
        return False
    return len(text) == len(anchor) or not text[len(anchor)].isalnum()


def _limit_stop(text=_LIMIT_SENTENCE, **overrides):
    """The record a usage limit leaves: an assistant record the harness marks as an API error,
    a synthetic model, and the limit sentence as its one text block."""
    record = {
        "type": "assistant",
        "isApiErrorMessage": True,
        "error": "rate_limit",
        "apiErrorStatus": 429,
        "apiError": "usage_limit_reached",
        "message": {
            "role": "assistant",
            "model": "<synthetic>",
            "content": [_text(text)],
        },
    }
    record.update(overrides)
    return record


_A_TASK = {"type": "user", "message": {"content": [_text("do the task")]}}


def test_environment_sits_before_the_reserved_bucket():
    assert ex.ERROR_CATEGORIES[-2:] == ["environment", "other"]


@pytest.mark.parametrize(
    ("origin", "text"),
    [
        ("Bash", "Blocked: sleep 30 followed by <cmd>"),
        ("Bash", _SLEEP_DENIAL),
        ("Bash", "\n" + _SLEEP_DENIAL),
        ("PowerShell", _START_SLEEP_DENIAL),
        ("Bash", _STANDALONE_SLEEP_DENIAL),
        ("PowerShell", _STANDALONE_START_SLEEP_DENIAL),
    ],
    ids=[
        "the-bare-refusal",
        "in-the-harness-wrapper",
        "after-an-empty-first-block",
        "the-powershell-spelling",
        "a-sleep-with-nothing-after-it",
        "a-start-sleep-with-nothing-after-it",
    ],
)
def test_the_harness_sleep_refusal_is_an_environment_result(origin, text):
    """The command in the wrapped form runs pytest, so the behavioural rules filed this refusal
    as a test failure: it is the harness's refusal, not a test that failed."""
    assert ex.classify_error(origin, True, text) == "environment"
    assert ex.environment_shape(origin, True, text) == "sleep-denial"


@pytest.mark.parametrize("origin", ["Agent", "Bash", "Read"])
@pytest.mark.parametrize(
    "text",
    [
        _LIMIT_SENTENCE,
        _SESSION_LIMIT_SENTENCE,
        "<tool_use_error>" + _LIMIT_SENTENCE + "</tool_use_error>",
    ],
    ids=["five-hour", "session", "in-the-harness-wrapper"],
)
def test_an_error_result_opening_with_the_usage_limit_sentence_is_an_environment_result(
    origin, text
):
    assert ex.classify_error(origin, True, text) == "environment"
    assert ex.environment_shape(origin, True, text) == "usage-limit"


# The gate's refusals by shape, listed so that a refusal the gate gains fails a test by name.
_GATE_SHAPES = [
    "cd-denial",
    "shadow-denial",
    "assign-denial",
    "modifier-denial",
    "status-denial",
    "pipestatus-denial",
    "login-denial",
    "inline-denial",
    "unfed-denial",
    "piped-denial",
    "skip-denial",
]


@pytest.mark.parametrize("origin", ["Bash", "PowerShell"])
@pytest.mark.parametrize("shape", _GATE_SHAPES)
def test_an_error_shell_result_opening_with_a_refusal_of_the_gate_is_that_shape(
    shape, origin
):
    """Each refusal is the hook's doing, whatever its words: the one about `$?` after a pipe says
    "failed", which filed it as a failed test run."""
    text = _gate_texts()[shape]
    assert ex.classify_error(origin, True, text) == "environment"
    assert ex.environment_shape(origin, True, text) == shape


@pytest.mark.parametrize("origin", ["Bash", "PowerShell"])
@pytest.mark.parametrize("shape", _GATE_SHAPES)
def test_a_refusal_of_the_gate_behind_the_hook_error_prefix_is_the_same_shape(
    shape, origin
):
    """The gate denies by JSON, and a JSON denial has come back behind the harness's hook-error
    prefix as well as bare: behind it the text is the same refusal, and the record is still
    counted as a hook denial."""
    text = f"PreToolUse:{origin} hook error: " + _gate_texts()[shape]
    assert ex.classify_error(origin, True, text) == "environment"
    assert ex.environment_shape(origin, True, text) == shape
    assert ex.is_hook_denial(True, text) is True


@pytest.mark.parametrize("shape", _GATE_SHAPES)
def test_a_refusal_of_the_gate_anywhere_but_the_opening_of_a_shell_error_is_no_shape(
    shape,
):
    """A command that prints the text, a result that is no error, and a tool that is no shell
    keep the class they had."""
    text = _gate_texts()[shape]
    printed = "Exit code 1\nthe hook said: " + text
    assert ex.environment_shape("Bash", True, printed) is None
    assert ex.classify_error("Bash", True, printed) in {"runtime-exit", "test-failure"}
    assert ex.environment_shape("Bash", False, text) is None
    assert ex.classify_error("Bash", False, text) is None
    assert ex.environment_shape("Edit", True, text) is None
    assert ex.classify_error("Edit", True, text) == "tool-error"


def test_each_anchor_opens_its_own_text_of_the_gate_and_no_other():
    """The gate and the extractor are held equal both ways: a text the gate gains, loses or words
    anew at its opening fails here."""
    texts, anchors = _gate_texts(), ex.GATE_DENIAL_ANCHORS
    assert list(texts) == list(anchors) == _GATE_SHAPES
    for shape, anchor in anchors.items():
        opened = [other for other, text in texts.items() if _opens(anchor, text)]
        assert opened == [shape], (shape, opened)
    # the comparison can fail: a reworded opening, a cut inside a word
    anchor, move = anchors["cd-denial"], texts["cd-denial"]
    assert not _opens(anchor, move.replace("move", "change", 1))
    assert not _opens(anchor[:-1], move)


# (origin, is_error, text, the class it keeps): the three texts quoted inside other records, the
# same texts in results that are not errors, and near misses of each anchor.
_NOT_ENVIRONMENT = {
    # the quoted command runs pytest, so the behavioural rules decide it as they always did
    "sleep-refusal-quoted-in-a-failed-command": (
        "Bash",
        True,
        "Exit code 1\nlog: " + _SLEEP_DENIAL,
        "test-failure",
    ),
    "limit-sentence-quoted-in-a-failed-command": (
        "Bash",
        True,
        "Exit code 1\nlast line: " + _LIMIT_SENTENCE,
        "runtime-exit",
    ),
    "move-text-quoted-in-a-failed-command": (
        "Bash",
        True,
        "Exit code 1\nthe hook said: " + _MOVE,
        "runtime-exit",
    ),
    "limit-sentence-in-a-workflow-failure-list": (
        "Workflow",
        True,
        "<failures>[step-1] failed: " + _LIMIT_SENTENCE + "</failures>",
        "tool-error",
    ),
    "a-failed-command-that-mentions-sleep": (
        "Bash",
        True,
        "Exit code 1\nsleep: invalid time interval 'abc'",
        "runtime-exit",
    ),
    "the-same-words-behind-a-hook-error-prefix": (
        "Bash",
        True,
        "PreToolUse:Bash hook error: Blocked: sleep 30 followed by: ls",
        "runtime-exit",
    ),
    "sleep-refusal-text-from-a-tool-that-is-no-shell": (
        "Read",
        True,
        _SLEEP_DENIAL,
        "tool-error",
    ),
    "move-text-from-a-tool-that-is-no-shell": ("Edit", True, _MOVE, "tool-error"),
    # behind a hook prefix the move text is a cd-denial only in a shell tool's PreToolUse error
    "move-text-behind-the-hook-error-prefix-from-a-tool-that-is-no-shell": (
        "Edit",
        True,
        "PreToolUse:Edit hook error: " + _MOVE,
        "tool-error",
    ),
    "move-text-behind-another-hook-events-prefix": (
        "Bash",
        True,
        "PostToolUse:Bash hook error: " + _MOVE,
        "runtime-exit",
    ),
    "another-hooks-reason-behind-the-hook-error-prefix": (
        "Bash",
        True,
        "PreToolUse:Bash hook error: " + _HOOK_REASON,
        "runtime-exit",
    ),
    "move-text-behind-the-hook-error-prefix-in-a-result-that-is-no-error": (
        "Bash",
        False,
        "PreToolUse:Bash hook error: " + _MOVE,
        None,
    ),
    "sleep-refusal-text-in-a-result-that-is-no-error": (
        "Bash",
        False,
        _SLEEP_DENIAL,
        None,
    ),
    "limit-sentence-in-a-result-that-is-no-error": (
        "Agent",
        False,
        _LIMIT_SENTENCE,
        None,
    ),
    "move-text-in-a-result-that-is-no-error": ("Bash", False, _MOVE, None),
}


@pytest.mark.parametrize("name", sorted(_NOT_ENVIRONMENT))
def test_a_text_that_does_not_open_an_error_record_keeps_its_class(name):
    origin, is_error, text, category = _NOT_ENVIRONMENT[name]
    text = _filled(text)
    assert ex.environment_shape(origin, is_error, text) is None
    assert ex.classify_error(origin, is_error, text) == category


# Failing shell calls all open with "Exit code N", the opening the census normaliser kept, so
# that opening says nothing about who failed: each keeps the class its body earns.
_FAILING_SHELL_CALLS = {
    "broken-quoting": (
        "\n".join(
            [
                "Exit code 2",
                "/usr/bin/bash: -c: line 1: unexpected EOF while looking for matching `\"'",
                "/usr/bin/bash: -c: line 2: syntax error: unexpected end of file",
            ]
        ),
        "runtime-exit",
    ),
    "a-failing-test": (
        "Exit code 1\nFAILED tests/test_x.py::test_y - AssertionError: boom",
        "test-failure",
    ),
    "a-lint-error": (
        "Exit code 1\nruff check found 1 error: x.py:1:8: F401 `os` imported but unused",
        "build-compile",
    ),
    "a-traceback": (
        "\n".join(
            [
                "Exit code 1",
                "Traceback (most recent call last):",
                '  File "x.py", line 3, in <module>',
                "ValueError: boom",
            ]
        ),
        "runtime-exit",
    ),
}


@pytest.mark.parametrize("is_error", [True, False])
@pytest.mark.parametrize("name", sorted(_FAILING_SHELL_CALLS))
def test_a_failing_shell_call_keeps_its_behavioural_class(name, is_error):
    text, category = _FAILING_SHELL_CALLS[name]
    assert ex.environment_shape("Bash", is_error, text) is None
    assert ex.classify_error("Bash", is_error, text) == category


@pytest.mark.parametrize(
    ("record", "counted"),
    [
        (_limit_stop(), True),
        (_limit_stop(_SESSION_LIMIT_SENTENCE), True),
        (_limit_stop("API Error: Connection lost mid-response."), False),
        (_limit_stop(isApiErrorMessage=False), False),
        (
            {"type": "assistant", "message": {"content": [_text(_LIMIT_SENTENCE)]}},
            False,
        ),
        (_limit_stop("The run stopped here. " + _LIMIT_SENTENCE), False),
    ],
    ids=[
        "five-hour-stop",
        "session-stop",
        "an-api-error-of-another-kind",
        "the-sentence-on-an-unmarked-record",
        "the-agent-quoting-the-sentence",
        "the-sentence-mid-text",
    ],
)
def test_only_a_marked_record_that_opens_with_the_sentence_is_a_usage_limit_stop(
    record, counted, tmp_path
):
    sess = _process(tmp_path, _minimal_session_rows(extra=[record]), name="stop")
    assert sess["errorsByCategory"].get("environment", 0) == (1 if counted else 0)
    assert sess["environmentShapes"] == ({"usage-limit": 1} if counted else {})


def test_a_usage_limit_stop_counts_once_in_the_main_walk_and_once_in_the_sub_agent_roll_up(
    tmp_path,
):
    sid = "env00001-0000-0000-0000-000000000000"
    _write_rows(tmp_path / f"{sid}.jsonl", _minimal_session_rows(extra=[_limit_stop()]))
    _write_rows_deep(
        tmp_path / sid / "subagents" / "agent-a1.jsonl",
        [_A_TASK, _limit_stop(_SESSION_LIMIT_SENTENCE)],
    )
    (tmp_path / "sessions").mkdir()
    sess = ex.process_session(tmp_path / f"{sid}.jsonl", tmp_path / "sessions")[0]
    assert sess["errorsByCategory"] == {"environment": 1}
    assert sess["environmentShapes"] == {"usage-limit": 1}
    sub = sess["subAgents"]
    assert sub["errorsByCategory"] == {"environment": 1}
    assert sub["environmentShapes"] == {"usage-limit": 1}
    assert sub["agentsWithErrors"] == 1


def test_the_aggregate_rolls_environment_up_by_shape_for_sessions_and_sub_agents(
    tmp_path, monkeypatch
):
    """Two sleep refusals, a usage-limit stop and two gate denials in the main thread; two sleep
    refusals in a Workflow agent. The sleep refusals ran pytest and the gate's text on `$?` says
    "failed", so before each had its shape they were filed as test failures."""
    sdir = tmp_path / "src"
    sid = "env00002-0000-0000-0000-000000000000"
    main_rows = [
        *_tool_error_rows(
            [
                ("Bash", _SLEEP_DENIAL),
                ("Bash", _SLEEP_DENIAL),
                ("PowerShell", _gate_texts()["cd-denial"]),
                ("Bash", _gate_texts()["status-denial"]),
            ]
        ),
        _limit_stop(),
    ]
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows(extra=main_rows))
    _write_rows_deep(
        sdir / sid / "subagents" / "workflows" / "wf_r1" / "agent-w1.jsonl",
        [_A_TASK, *_tool_error_rows([("Bash", _SLEEP_DENIAL)] * 2)],
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)

    assert agg["schemaVersion"] >= 5
    s = agg["sessions"][0]
    assert s["errorsByCategory"] == {"environment": 5}
    seen = {"sleep-denial": 2, "usage-limit": 1, "cd-denial": 1, "status-denial": 1}
    assert s["environmentShapes"] == seen
    assert s["subAgents"]["errorsByCategory"] == {"environment": 2}
    assert s["subAgents"]["environmentShapes"] == {"sleep-denial": 2}

    tax = agg["errorTaxonomy"]
    assert tax["byCategory"]["environment"]["count"] == 5
    assert tax["byCategory"]["test-failure"]["count"] == 0
    every = dict.fromkeys(ex.ENVIRONMENT_SHAPES, 0)
    assert tax["environmentShapes"] == {**every, **seen}
    sub_tax = agg["subAgentErrorTaxonomy"]
    assert sub_tax["byCategory"]["environment"]["count"] == 2
    assert sub_tax["environmentShapes"] == {**every, "sleep-denial": 2}
    assert list(tax["byCategory"]) == ex.ERROR_CATEGORIES


def test_a_helper_with_an_error_of_its_own_goes_before_helpers_the_limit_stopped(
    tmp_path, monkeypatch
):
    """A wave the usage limit ended: more helpers stopped by it, and by nothing else, than one
    session emits, and one helper with an error of its own. The stopped helpers sort first by
    path and their transcripts are larger, so emission in path order leaves that helper out,
    and a rank that counts a stop as it counts an error picks it last. A stop is no measure
    of the agent: the helper with the error is emitted first and picked first."""
    sdir = tmp_path / "src"
    sid = "env00003-0000-0000-0000-000000000000"
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows())
    helpers = sdir / sid / "subagents"
    stopped = ex.MAX_SUBAGENT_EMIT_PER_SESSION + 1
    worked = {"type": "assistant", "message": {"content": [_text("worked " * 80)]}}
    for i in range(stopped):
        rows = [_A_TASK, worked, _limit_stop()]
        _write_rows_deep(helpers / f"agent-a{i}.jsonl", rows)
    _write_rows_deep(
        helpers / "agent-z.jsonl",
        [_A_TASK, *_tool_error_rows([("Read", "File does not exist: z.md")])],
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)

    sub = agg["sessions"][0]["subAgents"]
    assert sub["agentsWithErrors"] == stopped + 1, "a stop still makes a helper fail"
    emitted = [h["file"] for h in sub["highSignal"]]
    assert len(emitted) == ex.MAX_SUBAGENT_EMIT_PER_SESSION
    assert emitted[0] == "agent-z.md", emitted
    assert sub["errorAgentsNotEmitted"] == stopped + 1 - len(emitted)
    picks = [p["file"] for p in agg["subAgentDeepDiveCandidates"]["selected"]]
    assert picks[0] == "agent-z.md", picks


def test_a_helper_with_an_error_of_its_own_goes_before_helpers_the_gate_denied_behind_the_prefix(
    tmp_path, monkeypatch
):
    """The test above for the gate's move text behind the hook-error prefix, which counted as a
    runtime exit before it counted as a cd-denial: more helpers denied by it, and by nothing
    else, than one session emits, larger and before by path, and one helper with an error of its
    own. A denial by the gate is no measure of the agent: the helper with the error is emitted
    first and picked first, and the denials are still counted as hook denials."""
    sdir = tmp_path / "src"
    sid = "env00010-0000-0000-0000-000000000000"
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows())
    helpers = sdir / sid / "subagents"
    denied = ex.MAX_SUBAGENT_EMIT_PER_SESSION + 1
    denial = "PreToolUse:Bash hook error: " + _gate_texts()["cd-denial"]
    worked = {"type": "assistant", "message": {"content": [_text("worked " * 80)]}}
    for i in range(denied):
        rows = [_A_TASK, worked, *_tool_error_rows([("Bash", denial)])]
        _write_rows_deep(helpers / f"agent-a{i}.jsonl", rows)
    _write_rows_deep(
        helpers / "agent-z.jsonl",
        [_A_TASK, *_tool_error_rows([("Read", "File does not exist: z.md")])],
    )
    agg = _run(sdir, tmp_path / "out", monkeypatch)

    sub = agg["sessions"][0]["subAgents"]
    assert sub["agentsWithErrors"] == denied + 1, "a denial still makes a helper fail"
    emitted = [h["file"] for h in sub["highSignal"]]
    assert len(emitted) == ex.MAX_SUBAGENT_EMIT_PER_SESSION
    assert emitted[0] == "agent-z.md", emitted
    assert sub["errorAgentsNotEmitted"] == denied + 1 - len(emitted) == 2
    picks = [p["file"] for p in agg["subAgentDeepDiveCandidates"]["selected"]]
    assert picks[0] == "agent-z.md", picks
    assert sub["environmentShapes"] == {"cd-denial": denied}
    assert sub["hookDenials"] == denied


def test_the_deep_dive_ranks_errors_outside_environment_first():
    """errorCount still counts every class, environment included. The rank reads the classes
    outside environment first, so a helper the harness stopped or refused, however often,
    follows one with an error of its own, and errorCount orders only the helpers equal on
    that first count."""
    rows = [
        ("stopped.md", {"environment": 4}),
        ("mixed-more.md", {"tool-error": 1, "environment": 5}),
        ("mixed-less.md", {"tool-error": 1, "environment": 1}),
        ("real.md", {"tool-error": 2}),
    ]
    session = {
        "sessionId": "pA",
        "subAgents": {
            "highSignal": [
                {
                    "file": name,
                    "transcriptPath": f"/abs/pA/{name}",
                    "errorsByCategory": errors,
                    "bytes": 1000,
                    "emittedBytes": 25,
                }
                for name, errors in rows
            ]
        },
    }
    picks = ex.select_subagent_deep_dive([session])["selected"]
    assert [(p["file"], p["errorCount"]) for p in picks] == [
        ("real.md", 2),
        ("mixed-more.md", 6),
        ("mixed-less.md", 2),
        ("stopped.md", 4),
    ]


# --- slash commands: the operator's or the harness's ------------------------------------------
def _command(name, **stamps):
    """A slash-command record: the harness's command wrapper on the user channel."""
    body = "\n".join(
        [
            f"<command-name>{name}</command-name>",
            f"<command-message>{name.lstrip('/')}</command-message>",
            "<command-args></command-args>",
        ]
    )
    return {
        "type": "user",
        "message": {"role": "user", "content": [_text(body)]},
        **stamps,
    }


def test_a_command_the_harness_typed_is_told_apart_from_the_operators(
    tmp_path, monkeypatch
):
    sdir = tmp_path / "src"
    sdir.mkdir()
    rows = _minimal_session_rows(
        extra=[
            _command("/compact", origin={"kind": "human"}),
            _command("workflow-authoring", origin={"kind": "coordinator"}),
            _command("meta-command", isMeta=True),
            _command("/model"),
        ]
    )
    _write_jsonl(sdir / "cmd00001-0000-0000-0000-000000000000.jsonl", rows)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    by = [c["by"] for c in agg["sessions"][0]["slashCommands"]]
    assert by == ["operator", "harness", "harness", "operator"]
    modes = agg["stats"]["skillInvocationModes"]
    assert modes["workflow-authoring"] == {"user": 0, "model": 0, "harness": 1}
    assert modes["compact"] == {"user": 1, "model": 0, "harness": 0}


# The stamps that decide an operator turn; the same stamps on a typed message say whose it is.
_STAMP_CASES = (
    {},
    {"turnOrigin": "human"},
    {"isMeta": True},
    {"isCompactSummary": True},
    {"turnOrigin": "sdk"},
    {"turnOrigin": "system"},
    {"turnOrigin": "peer"},
    {"turnOrigin": "task_notification"},
    {"turnOrigin": "scheduled"},
    {"origin": {"kind": "coordinator"}},
    {"origin": {}},
    {"origin": "human"},
    {"origin": {"kind": "human"}},
)


def test_a_command_is_the_operators_exactly_when_a_typed_turn_with_its_stamps_is(
    tmp_path,
):
    verdicts = []
    for i, stamps in enumerate(_STAMP_CASES):
        typed = {"type": "user", "message": {"content": "please look at the build"}}
        admitted = bool(ex.operator_turn_text({**typed, **stamps}, {}))
        rows = _minimal_session_rows(extra=[_command("/compact", **stamps)])
        sess = _process(tmp_path, rows, name=f"stamps{i}")
        by = [c["by"] for c in sess["slashCommands"]]
        assert by == ["operator" if admitted else "harness"], (stamps, by)
        verdicts.append(admitted)
    assert True in verdicts and False in verdicts, (
        "one verdict alone shows no agreement"
    )



# --- task mode: every session of one task, and nothing else -------------------------------------
# A task carried across a hand-off chain is measured as one: the sessions its hand-offs list, with
# the helpers they started, native and Workflow, and nothing of a task that ran beside it. The fake
# store holds two tasks' sessions in ONE project folder, as parallel sessions are held, and every id
# is a made-up UUID layout whose version and variant groups are zero, unlike a real session id. Each session's operator turn and each helper's results carry a marker of
# their own, so a test can ask whether anything of a session reached any file the run wrote.
_TASK_A1 = "a1a1a1a1-0000-0000-0000-000000000001"
_TASK_A2 = "a2a2a2a2-0000-0000-0000-000000000002"
_TASK_B1 = "b1b1b1b1-0000-0000-0000-000000000003"
_TASK_N0 = "c0c0c0c0-0000-0000-0000-000000000004"  # no user message at all; a helper did the work
_TASK_M = "e9e9e9e9-0000-0000-0000-000000000009"  # listed, with no transcript anywhere
_ALPHA = "parallel-task-alpha"
_BETA = "parallel-task-beta"
# What of each session can reach a file: its id, the id's first 8 characters (the provenance tag a
# sample carries) and its markers.
_TRACES = {
    _TASK_A1: (_TASK_A1, _TASK_A1[:8], "mk-alpha-one", "mk-alpha-one-sub"),
    _TASK_A2: (_TASK_A2, _TASK_A2[:8], "mk-alpha-two", "mk-alpha-two-sub"),
    _TASK_B1: (_TASK_B1, _TASK_B1[:8], "mk-beta-one", "mk-beta-one-sub"),
}
_STALE_EDIT = "File has been modified since read"
_LINT_ERROR = "Exit code 1\nruff check found 1 error in {marker}.py: F401 `os` imported but unused"
_TEST_FAILURE = (
    "Exit code 1\nFAILED tests/test_{marker}.py::test_y - AssertionError: boom"
)


def _task_main_rows(marker, day):
    """A main transcript: the operator's one turn, carrying `marker`, and the helper call."""
    return [
        _human(
            [_text(f"please do the {marker} step")],
            timestamp=f"2026-11-0{day}T10:00:00Z",
        ),
        {
            "type": "assistant",
            "timestamp": f"2026-11-0{day}T10:00:01Z",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "call_agent",
                        "name": "Agent",
                        "input": {"description": "do one part"},
                    }
                ]
            },
        },
    ]


def _helper_rows(*results):
    """A helper's transcript: its brief, then one error result per (tool, text) pair."""
    return [_A_TASK, *_tool_error_rows(results)]


def _two_task_store(tmp_path):
    """The store: task alpha's A1 (a native helper with path-not-found x2, a Workflow helper with
    two sleep refusals) and A2 (a clean native helper, a Workflow helper with edit-stale-read x2);
    task beta's B1 (a native helper with build-compile x2, a Workflow helper with test-failure x2).
    Returns (store, {task: its v3 hand-off})."""
    store = tmp_path / "store"
    sub = "subagents"
    for sid, marker, day in (
        (_TASK_A1, "mk-alpha-one", 1),
        (_TASK_A2, "mk-alpha-two", 2),
        (_TASK_B1, "mk-beta-one", 1),
    ):
        _write_rows_deep(store / f"{sid}.jsonl", _task_main_rows(marker, day))
    missing = "File does not exist: mk-alpha-one-sub.md"
    _write_rows_deep(
        store / _TASK_A1 / sub / "agent-a1n.jsonl",
        _helper_rows(("Read", missing), ("Read", missing)),
    )
    _write_rows_deep(
        store / _TASK_A1 / sub / "workflows" / "wf_ra1" / "agent-a1w.jsonl",
        _helper_rows(("Bash", _SLEEP_DENIAL), ("Bash", _SLEEP_DENIAL)),
    )
    _write_rows_deep(store / _TASK_A2 / sub / "agent-a2n.jsonl", [_A_TASK])
    stale = f"{_STALE_EDIT}: mk-alpha-two-sub.py"
    _write_rows_deep(
        store / _TASK_A2 / sub / "workflows" / "wf_ra2" / "agent-a2w.jsonl",
        _helper_rows(("Edit", stale), ("Edit", stale)),
    )
    lint = _LINT_ERROR.format(marker="mk-beta-one-sub")
    _write_rows_deep(
        store / _TASK_B1 / sub / "agent-b1n.jsonl",
        _helper_rows(("Bash", lint), ("Bash", lint)),
    )
    failed = _TEST_FAILURE.format(marker="mk_beta_one_sub")
    _write_rows_deep(
        store / _TASK_B1 / sub / "workflows" / "wf_rb1" / "agent-b1w.jsonl",
        _helper_rows(("Bash", failed), ("Bash", failed)),
    )
    notes = {
        _ALPHA: _write_note(tmp_path, _ALPHA, _TASK_A1, _TASK_A2),
        _BETA: _write_note(tmp_path, _BETA, _TASK_B1),
    }
    return store, notes


def _ledger_note(task, ids, label="<!-- handoff-contract: v3 -->"):
    """A hand-off whose header block carries the v3 ledger lines for `task` and `ids`."""
    return "\n".join(
        [
            label,
            f"# Hand-off: {task}",
            "",
            f"Task: {task}",
            f"Sessions: {', '.join(ids)}",
            f"Written: 2026-11-09 14:05 by {ids[-1]}",
            "Lessons: none",
            "Delegation: none, because judgment is the work",
            "Safe to close: yes",
            "",
            "## Scope",
            "The one slice.",
            "",
        ]
    )


def _write_note(root, task, *ids, text=None, name=None):
    path = root / "handoffs" / f"2026-11-09-{name or task}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_ledger_note(task, ids) if text is None else text, encoding="utf-8")
    return path


def _task_run(session_dir, out, monkeypatch, *args):
    """main() over `session_dir`, writing to `out` (given as a relative path), with `args`: its
    exit status, 0 when it returns."""
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "extract_sessions.py",
            str(session_dir),
            _relative_out(monkeypatch, out),
            *args,
        ],
    )
    try:
        ex.main()
    except SystemExit as stop:
        if stop.code is None:
            return 0
        return stop.code if isinstance(stop.code, int) else 1
    return 0


def _every_output(out):
    """The text of every file the run wrote under `out`, and how many files that is."""
    files = sorted(p for p in out.rglob("*") if p.is_file())
    return "\n".join(p.read_text(encoding="utf-8") for p in files), len(files)


def _digest_section(digest, heading):
    """The lines from the heading line that starts with `heading` to the next heading of the
    same or a higher level; a heading that is not there fails the test."""
    lines = digest.split("\n")
    level = len(heading) - len(heading.lstrip("#"))
    start = next((i for i, ln in enumerate(lines) if ln.startswith(heading)), None)
    assert start is not None, f"no heading starts with {heading!r}"
    body = [lines[start]]
    for ln in lines[start + 1 :]:
        hashes = len(ln) - len(ln.lstrip("#"))
        if hashes and ln[hashes : hashes + 1] == " " and hashes <= level:
            break
        body.append(ln)
    return "\n".join(body)


def _task_digest(out):
    return (out / "interaction-digest.md").read_text(encoding="utf-8")


def _aggregate_ids(out):
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    return agg, {s["sessionId"] for s in agg["sessions"]}


def test_a_task_digest_holds_its_own_sessions_and_nothing_of_the_parallel_task(
    tmp_path, monkeypatch
):
    """Both ways: each run's own classes are the positive control for the other run's
    absences. B1's classes reach A's files only if B1 was measured, and A's only if A1 or A2 was."""
    store, notes = _two_task_store(tmp_path)

    out_a = tmp_path / "out_a"
    code = _task_run(
        store,
        out_a,
        monkeypatch,
        "--sessions-from",
        str(notes[_ALPHA]),
        "--digest",
        "--self-check",
    )
    assert code == 0
    digest = _task_digest(out_a)
    assert digest.startswith(f"# Interaction digest — task {_ALPHA}\n")
    assert f"`{_TASK_A1}`, `{_TASK_A2}`" in digest
    assert "## Totals across the measured sessions" in digest
    assert "## Unmeasured sessions (0)" in digest
    a1 = _digest_section(digest, f"## Session {_TASK_A1[:8]}")
    a2 = _digest_section(digest, f"## Session {_TASK_A2[:8]}")
    assert "path-not-found: 2" in _digest_section(a1, "### Sub-agents")
    assert "edit-stale-read: 2" in _digest_section(a2, "### Sub-agents")
    assert "- Walked: 2 (1 native, 1 in Workflow runs)" in a1
    assert "- Walked: 2 (1 native, 1 in Workflow runs)" in a2
    agg, ids = _aggregate_ids(out_a)
    assert ids == {_TASK_A1, _TASK_A2}
    assert agg["subAgentErrorTaxonomy"]["totalAgents"] == 4
    everything, files = _every_output(out_a)
    assert files >= 3, "the scan read too few files to mean anything"
    for trace in _TRACES[_TASK_B1]:
        assert trace not in everything, (
            f"{trace} of the parallel task reached task A's files"
        )
    for cls in ("build-compile", "test-failure"):
        assert f"{cls}: " not in digest
        assert agg["subAgentErrorTaxonomy"]["byCategory"][cls]["count"] == 0

    out_b = tmp_path / "out_b"
    code = _task_run(
        store,
        out_b,
        monkeypatch,
        "--sessions-from",
        str(notes[_BETA]),
        "--digest",
        "--self-check",
    )
    assert code == 0
    digest = _task_digest(out_b)
    b1 = _digest_section(_task_digest(out_b), f"## Session {_TASK_B1[:8]}")
    assert "build-compile: 2" in b1 and "test-failure: 2" in b1
    assert _aggregate_ids(out_b)[1] == {_TASK_B1}
    everything, _ = _every_output(out_b)
    assert "mk-beta-one" in everything
    for sid in (_TASK_A1, _TASK_A2):
        for trace in _TRACES[sid]:
            assert trace not in everything, f"{trace} of task A reached task B's files"
    for cls in ("path-not-found", "edit-stale-read", "environment"):
        assert f"{cls}: " not in digest


def test_a_listed_session_with_no_transcript_is_unmeasured_and_the_run_exits_5(
    tmp_path, monkeypatch, capsys
):
    """The digest exists, which tells exit 5 apart from exit 2 and exit 3."""
    store, _ = _two_task_store(tmp_path)
    note = _write_note(tmp_path, "unmeasured-id-check", _TASK_A1, _TASK_M)
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--sessions-from",
        str(note),
        "--digest",
        "--self-check",
    )
    err = capsys.readouterr().err
    assert code == ex.EXIT_UNMEASURED == 5
    digest = _task_digest(out)
    unmeasured = _digest_section(digest, "## Unmeasured sessions")
    assert unmeasured.startswith("## Unmeasured sessions (1)")
    assert f"- `{_TASK_M}`: {ex.UNMEASURED_NO_TRANSCRIPT}" in unmeasured
    assert f"## Session {_TASK_A1[:8]}" in digest
    assert f"## Session {_TASK_M[:8]}" not in digest
    assert _aggregate_ids(out)[1] == {_TASK_A1}
    assert f"unmeasured {_TASK_M}: {ex.UNMEASURED_NO_TRANSCRIPT}" in err
    assert "UNMEASURED: 1 of 2 listed session(s)" in err


def test_a_listed_transcript_that_cannot_be_read_is_unmeasured(tmp_path, monkeypatch):
    """The third reason. A folder named like a transcript cannot be opened as one on any
    operating system, which stands in for a file the system refuses to read."""
    store, _ = _two_task_store(tmp_path)
    (store / f"{_TASK_M}.jsonl").mkdir()
    out = tmp_path / "out"
    code = _task_run(
        store, out, monkeypatch, "--session", _TASK_A1, "--session", _TASK_M, "--digest"
    )
    assert code == ex.EXIT_UNMEASURED
    assert f"- `{_TASK_M}`: {ex.UNMEASURED_UNREADABLE}" in _task_digest(out)
    assert _aggregate_ids(out)[1] == {_TASK_A1}


def test_a_listed_session_with_no_operator_turn_is_measured(tmp_path, monkeypatch):
    """A whole-folder run leaves such a session out (it holds no user message), which is
    the control: task mode is what keeps it, because its helper did the work."""
    store, _ = _two_task_store(tmp_path)
    _write_rows_deep(
        store / f"{_TASK_N0}.jsonl",
        [
            {
                "type": "assistant",
                "timestamp": "2026-11-03T10:00:00Z",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "call_agent",
                            "name": "Agent",
                            "input": {"description": "run the checks"},
                        }
                    ]
                },
            }
        ],
    )
    boom = "Exit code 1\nboom"
    _write_rows_deep(
        store / _TASK_N0 / "subagents" / "agent-n0n.jsonl",
        _helper_rows(("Bash", boom), ("Bash", boom)),
    )
    whole = _run(store, tmp_path / "whole", monkeypatch)
    assert _TASK_N0 not in {s["sessionId"] for s in whole["sessions"]}

    note = _write_note(tmp_path, "no-operator-turn-check", _TASK_A1, _TASK_N0)
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--sessions-from",
        str(note),
        "--digest",
        "--self-check",
    )
    assert code == 0
    section = _digest_section(_task_digest(out), f"## Session {_TASK_N0[:8]}")
    assert "- Volume: 0 operator turns," in section
    assert "runtime-exit: 2" in _digest_section(section, "### Sub-agents")
    assert _aggregate_ids(out)[1] == {_TASK_A1, _TASK_N0}


def test_a_listed_session_whose_processing_fails_is_unmeasured_and_never_dropped(
    tmp_path, monkeypatch, capsys
):
    """process_session is replaced for ONE id, to prove the no-drop guard bites (AGENTS.md,
    Testing model): nothing in a well-formed transcript makes it raise."""
    store, _ = _two_task_store(tmp_path)
    note = _write_note(tmp_path, "processing-error-check", _TASK_A1, _TASK_A2)
    real = ex.process_session

    def fails_for_a2(jsonl_path, *args):
        if jsonl_path.stem == _TASK_A2:
            raise ValueError("a planted failure")
        return real(jsonl_path, *args)

    monkeypatch.setattr(ex, "process_session", fails_for_a2)
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--sessions-from",
        str(note),
        "--digest",
        "--self-check",
    )
    assert code == ex.EXIT_UNMEASURED
    digest = _task_digest(out)
    assert f"- `{_TASK_A2}`: {ex.UNMEASURED_PROCESSING_ERROR}" in digest
    assert f"## Session {_TASK_A1[:8]}" in digest
    assert f"## Session {_TASK_A2[:8]}" not in digest
    assert _aggregate_ids(out)[1] == {_TASK_A1}
    assert (
        f"unmeasured {_TASK_A2}: {ex.UNMEASURED_PROCESSING_ERROR}"
        in capsys.readouterr().err
    )


def _digests_of(sessions, sid):
    """(whether the run holds session `sid`'s own digest, how many of its helpers' it holds)."""
    helpers = list((sessions / "sub" / sid).glob("*.md"))
    return (sessions / f"{sid}.md").is_file(), len(helpers)


def test_what_a_failed_session_wrote_before_it_failed_is_removed(tmp_path, monkeypatch):
    """iter_operator_turns is replaced for ONE id, to prove the clean-up guard bites (AGENTS.md,
    Testing model). It fails after process_session has written that session's digest and its
    helpers' digests, which the replacement checks before it raises. The other session's files
    are the control: the run wrote them, and this test can see them."""
    store, _ = _two_task_store(tmp_path)
    out = tmp_path / "out"
    sessions = out / "sessions"
    real = ex.iter_operator_turns
    seen = []

    def fails_for_a2(jsonl_path):
        if jsonl_path.stem != _TASK_A2:
            return real(jsonl_path)
        own, helpers = _digests_of(sessions, _TASK_A2)
        seen.append(own and helpers > 0)
        raise ValueError("a planted failure")

    monkeypatch.setattr(ex, "iter_operator_turns", fails_for_a2)
    args = ("--session", _TASK_A1, "--session", _TASK_A2, "--digest")
    assert _task_run(store, out, monkeypatch, *args) == ex.EXIT_UNMEASURED
    assert seen == [True], "the failure did not come after the session's writes"
    assert f"- `{_TASK_A2}`: {ex.UNMEASURED_PROCESSING_ERROR}" in _task_digest(out)
    own, helpers = _digests_of(sessions, _TASK_A1)
    assert own and helpers > 0, "the control: the run's own files are seen"
    assert _digests_of(sessions, _TASK_A2) == (False, 0)
    assert not (sessions / "sub" / _TASK_A2).exists()


def test_a_leak_wins_over_an_unmeasured_session_and_deletes_the_task_digest(
    tmp_path, monkeypatch
):
    """Exit 3 before exit 5: the run of a listed id with no transcript, with a key in an
    operator turn. The redactions are emptied to prove the leak gate bites in task mode
    (AGENTS.md, Testing model), as the leak tests above do for one session."""
    monkeypatch.setattr(ex, "REDACTIONS", [])
    store = tmp_path / "store"
    key = _stripe_key(sorted(_STRIPE_SHAPES)[0])
    _write_rows_deep(
        store / f"{_TASK_A1}.jsonl", [_human(f"pasted {key} here", source="typed")]
    )
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--session",
        _TASK_A1,
        "--session",
        _TASK_M,
        "--digest",
        "--self-check",
    )
    assert code == 3
    assert (out / "aggregate.json").is_file(), "the run got as far as the leak gate"
    assert not (out / "interaction-digest.md").exists()


def test_a_hand_off_with_no_sessions_line_exits_2_and_writes_nothing(
    tmp_path, monkeypatch, capsys
):
    """The control is the two-task test above: the same kind of note with a Sessions line
    runs."""
    store, _ = _two_task_store(tmp_path)
    v2_note = "\n".join(
        [
            "<!-- handoff-contract: v2 -->",
            "# Hand-off: an older note",
            "",
            "## Scope",
            f"Sessions: {_TASK_A1}",  # below the first heading: not a ledger line
            "",
        ]
    )
    note = _write_note(tmp_path, "older-note-check", text=v2_note)
    out = tmp_path / "out"
    code = _task_run(store, out, monkeypatch, "--sessions-from", str(note), "--digest")
    assert code == 2
    assert not out.exists(), "a refused run writes nothing"
    assert "has no Sessions line in its header block" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [
        ("--session", "current", "--session", _TASK_A1),
        ("--session", _TASK_A1, "--session", "current"),
    ],
    ids=["current-first", "current-second"],
)
def test_current_is_refused_in_task_mode(args, tmp_path, monkeypatch, capsys):
    """`current` alone is the one-session mode it always was, and is not refused there."""
    store, _ = _two_task_store(tmp_path)
    out = tmp_path / "out"
    assert _task_run(store, out, monkeypatch, *args, "--digest") == 2
    assert not out.exists()
    assert "refused in task mode" in capsys.readouterr().err


def test_a_hand_off_that_lists_current_is_refused(tmp_path, monkeypatch, capsys):
    """The refusal is told apart by its message: an extractor that does not know the flag
    exits 2 as well, through its argument parser."""
    store, _ = _two_task_store(tmp_path)
    note = _write_note(tmp_path, "current-listed-check", "current", _TASK_A1)
    out = tmp_path / "out"
    assert _task_run(store, out, monkeypatch, "--sessions-from", str(note)) == 2
    assert not out.exists()
    assert "lists `current`, which is no session id" in capsys.readouterr().err


def test_a_hand_off_that_does_not_exist_exits_2_and_writes_nothing(
    tmp_path, monkeypatch, capsys
):
    store, _ = _two_task_store(tmp_path)
    missing = tmp_path / "handoffs" / "2026-11-09-not-written-yet.md"
    out = tmp_path / "out"
    code = _task_run(
        store, out, monkeypatch, "--sessions-from", str(missing), "--digest"
    )
    assert code == 2
    assert not out.exists()
    assert "does not exist" in capsys.readouterr().err


def test_hand_offs_that_name_two_tasks_are_refused(tmp_path, monkeypatch, capsys):
    """One run measures one task: two notes naming different tasks would mix them."""
    store, notes = _two_task_store(tmp_path)
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--sessions-from",
        str(notes[_ALPHA]),
        "--sessions-from",
        str(notes[_BETA]),
    )
    assert code == 2
    assert not out.exists()
    assert "one run measures one task" in capsys.readouterr().err


def test_ids_from_several_notes_and_flags_are_measured_once_each(tmp_path, monkeypatch):
    """--session and --sessions-from both repeat; an id named twice is one section, and a date
    window is ignored, since the caller named the sessions."""
    store, notes = _two_task_store(tmp_path)
    second = _write_note(tmp_path, _ALPHA, _TASK_A2, name=f"{_ALPHA}--return")
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--session",
        _TASK_A1,
        "--sessions-from",
        str(notes[_ALPHA]),
        "--sessions-from",
        str(second),
        "--since",
        "2030-01-01",
        "--digest",
    )
    assert code == 0
    digest = _task_digest(out)
    assert digest.count(f"## Session {_TASK_A1[:8]}") == 1
    assert digest.count(f"## Session {_TASK_A2[:8]}") == 1
    assert f"- Sessions listed: 2: `{_TASK_A1}`, `{_TASK_A2}`" in digest
    assert _aggregate_ids(out)[1] == {_TASK_A1, _TASK_A2}


def test_a_listed_id_is_matched_by_its_exact_name_never_by_prefix(
    tmp_path, monkeypatch
):
    store, _ = _two_task_store(tmp_path)
    out = tmp_path / "out"
    prefix = _TASK_A2[:8]
    code = _task_run(
        store, out, monkeypatch, "--session", _TASK_A1, "--session", prefix, "--digest"
    )
    assert code == ex.EXIT_UNMEASURED
    assert f"- `{prefix}`: {ex.UNMEASURED_NO_TRANSCRIPT}" in _task_digest(out)
    assert _aggregate_ids(out)[1] == {_TASK_A1}


def test_a_sleep_refusal_inside_a_workflow_helper_reaches_the_task_digest(
    tmp_path, monkeypatch
):
    """A1's Workflow helper had two shell calls refused by the harness."""
    store, _ = _two_task_store(tmp_path)
    out = tmp_path / "out"
    code = _task_run(
        store,
        out,
        monkeypatch,
        "--session",
        _TASK_A1,
        "--session",
        _TASK_A2,
        "--digest",
        "--self-check",
    )
    assert code == 0
    a1 = _digest_section(_task_digest(out), f"## Session {_TASK_A1[:8]}")
    block = _digest_section(a1, "### Sub-agents")
    assert "- environment: 2" in block
    assert "- Environment by shape: sleep-denial: 2" in block
    assert "Blocked: sleep 30 followed by:" in block, "the redacted sample is quoted"
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    sub_tax = agg["subAgentErrorTaxonomy"]
    assert sub_tax["byCategory"]["environment"]["count"] == 2
    assert sub_tax["environmentShapes"]["sleep-denial"] == 2


def test_a_one_session_digest_keeps_its_sections_and_gains_the_sub_agent_block(
    tmp_path, monkeypatch
):
    """One --session is the one-session mode it always was, with the sub-agent block
    added between the error classes and the user-message sequence."""
    store, _ = _two_task_store(tmp_path)
    out = tmp_path / "out"
    code = _task_run(
        store, out, monkeypatch, "--session", _TASK_A1, "--digest", "--self-check"
    )
    assert code == 0
    digest = _task_digest(out)
    sections = [
        "## Counted repetition signals",
        "## Agent error classes (>=2 in this session)",
        "## Sub-agents (>=2 in this session)",
        "## User-message sequence (",
        "## Rules for anything written from this digest",
    ]
    places = [digest.find(heading) for heading in sections]
    assert -1 not in places, places
    assert places == sorted(places)
    block = _digest_section(digest, "## Sub-agents")
    assert "path-not-found: 2" in block
    assert "- Walked: 2 (1 native, 1 in Workflow runs), 2 with errors" in block
    assert "- Gate: SIGNAL" in digest, "a helper's class is a signal of the session"
    assert "mk-alpha-one" in digest
    assert _aggregate_ids(out)[1] == {_TASK_A1}


def test_a_one_session_digest_without_helpers_says_so(tmp_path, monkeypatch):
    sdir = tmp_path / "src"
    _write_rows_deep(sdir / f"{_TASK_A1}.jsonl", _task_main_rows("mk-alpha-one", 1))
    out = tmp_path / "out"
    assert _task_run(sdir, out, monkeypatch, "--session", _TASK_A1[:8], "--digest") == 0
    block = _digest_section(_task_digest(out), "## Sub-agents")
    assert "_No sub-agent transcript under this session, native or Workflow._" in block
    assert "- Gate: NO SIGNAL" in _task_digest(out)


# A class qualifies at two occurrences, and `environment` only when one of its shapes does: its
# shapes are unrelated rules (a refused sleep, a usage-limit stop, a gate denial), so one of each
# is no pattern. Two refused sleeps are the control that the digest can show the class at all.
_TWO_SHAPES_ONCE_EACH = [*_tool_error_rows([("Bash", _SLEEP_DENIAL)]), _limit_stop()]
_ONE_SHAPE_TWICE = _tool_error_rows([("Bash", _SLEEP_DENIAL)] * 2)


@pytest.mark.parametrize("where", ["main-thread", "helper"])
def test_environment_qualifies_in_a_session_only_when_one_shape_recurs(
    where, tmp_path, monkeypatch
):
    heading = "## Agent error classes" if where == "main-thread" else "## Sub-agents"
    sid = "env00004-0000-0000-0000-000000000000"
    for rows, qualifies in ((_TWO_SHAPES_ONCE_EACH, False), (_ONE_SHAPE_TWICE, True)):
        sdir = tmp_path / f"src-{qualifies}"
        main = rows if where == "main-thread" else []
        _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows(extra=main))
        if where == "helper":
            helper = sdir / sid / "subagents" / "agent-h1.jsonl"
            _write_rows_deep(helper, [_A_TASK, *rows])
        out = tmp_path / f"out-{qualifies}"
        assert _task_run(sdir, out, monkeypatch, "--session", sid, "--digest") == 0
        digest = _task_digest(out)
        listed = "- environment: 2" in _digest_section(digest, heading)
        assert listed is qualifies, (where, qualifies)
        gate = "SIGNAL" if qualifies else "NO SIGNAL"
        assert f"- Gate: {gate}" in digest, (where, qualifies)


def test_environment_qualifies_across_a_task_only_when_one_shape_recurs(
    tmp_path, monkeypatch
):
    """The task's sessions are added up shape by shape: a refused sleep in one session and a
    usage-limit stop in the other qualify nothing, and a refused sleep in each, the control,
    is one rule seen twice."""
    one = "env00005-0000-0000-0000-000000000000"
    two = "env00006-0000-0000-0000-000000000000"
    sleep_once = _tool_error_rows([("Bash", _SLEEP_DENIAL)])
    for second, qualifies in (([_limit_stop()], False), (sleep_once, True)):
        sdir = tmp_path / f"src-{qualifies}"
        first = _minimal_session_rows(extra=sleep_once)
        _write_rows_deep(sdir / f"{one}.jsonl", first)
        later = _minimal_session_rows(ts="2026-06-21T10:00:00Z", extra=second)
        _write_rows_deep(sdir / f"{two}.jsonl", later)
        out = tmp_path / f"out-{qualifies}"
        args = ("--session", one, "--session", two, "--digest")
        assert _task_run(sdir, out, monkeypatch, *args) == 0
        digest = _task_digest(out)
        totals = _digest_section(digest, "## Totals across the measured sessions")
        assert ("  - environment: 2 (" in totals) is qualifies, qualifies
        gate = "SIGNAL" if qualifies else "NO SIGNAL"
        assert f"- Gate: {gate}" in digest, qualifies


def test_an_id_whose_transcript_is_in_another_project_folder_is_never_read(short_tmp):
    """The ids resolve in the session folder of the project the run starts in, never in
    another project's folder on an id's say-so. The second run is the way out the digest names,
    and the control: it reads that folder because it was given as the first argument."""
    home, project = _fake_home_and_project(short_tmp)
    other = short_tmp / "work" / "other"
    other.mkdir()
    projects = home / ".claude" / "projects"
    here = projects / ex._encode_repo_path(project)
    there = projects / ex._encode_repo_path(other)
    _write_rows_deep(here / f"{_TASK_A1}.jsonl", _task_main_rows("mk-alpha-one", 1))
    _write_rows_deep(there / f"{_TASK_M}.jsonl", _task_main_rows("mk-other-project", 2))
    _write_rows_deep(
        there / _TASK_M / "subagents" / "agent-xn.jsonl",
        _helper_rows(("Read", "File does not exist: mk-other-project-sub.md")),
    )

    first = _run_installed_copy(
        home,
        project,
        ".ai/tmp/t/",
        "--session",
        _TASK_A1,
        "--session",
        _TASK_M,
        "--digest",
        "--self-check",
    )
    assert first.returncode == 5, first.stderr
    out = project / ".ai" / "tmp" / "t"
    everything, files = _every_output(out)
    assert files >= 3
    assert "mk-other-project" not in everything
    assert f"- `{_TASK_M}`: {ex.UNMEASURED_NO_TRANSCRIPT}" in _task_digest(out)
    assert "mk-other-project" not in first.stderr

    second = _run_installed_copy(
        home,
        project,
        str(there),
        ".ai/tmp/x/",
        "--session",
        _TASK_M,
        "--digest",
        "--self-check",
    )
    assert second.returncode == 0, second.stderr
    assert "mk-other-project" in _task_digest(project / ".ai" / "tmp" / "x")


# How the extractor reads a hand-off's ledger: the header block above the first `## ` heading,
# outside HTML comments and fences, one line each (the hand-off grammar, which the kit's lint
# reads too; a test of the kit holds the two readers equal). (text, Task, Sessions ids).
_LEDGER_HEAD = "<!-- handoff-contract: v3 -->\n# Hand-off: t\n\n"
_LEDGER_SHAPES = {
    "a-filled-note": (
        _ledger_note("example-task", (_TASK_A1, _TASK_A2)),
        "example-task",
        (_TASK_A1, _TASK_A2),
    ),
    "the-lines-inside-a-comment": (
        _LEDGER_HEAD
        + f"<!--\nTask: example-task\nSessions: {_TASK_A1}\n-->\n\n## Scope\n",
        None,
        (),
    ),
    "the-lines-inside-a-fence": (
        _LEDGER_HEAD
        + f"```\nTask: example-task\nSessions: {_TASK_A1}\n```\n\n## Scope\n",
        None,
        (),
    ),
    "the-lines-below-the-first-heading": (
        _LEDGER_HEAD + f"## Scope\nTask: example-task\nSessions: {_TASK_A1}\n",
        None,
        (),
    ),
    "a-line-written-twice": (
        _LEDGER_HEAD
        + f"Task: example-task\nSessions: {_TASK_A1}\nSessions: {_TASK_A2}\n",
        "example-task",
        (),
    ),
    "an-id-listed-twice-and-an-empty-item": (
        _LEDGER_HEAD + f"Sessions: {_TASK_A1}, , {_TASK_A2}, {_TASK_A1},\n## Scope\n",
        None,
        (_TASK_A1, _TASK_A2),
    ),
    "keys-that-are-not-the-ledger-keys": (
        _LEDGER_HEAD
        + f" Task: indented\ntask: lower\nTask : spaced\nSessions:{_TASK_A1}\n",
        None,
        (_TASK_A1,),
    ),
    "a-heading-inside-a-comment-or-a-fence-ends-nothing": (
        _LEDGER_HEAD
        + "<!--\n## Commented out\n-->\n```\n## Fenced\n```\n"
        + f"Task: example-task\nSessions: {_TASK_A1}\n## Scope\n",
        "example-task",
        (_TASK_A1,),
    ),
}


@pytest.mark.parametrize("name", sorted(_LEDGER_SHAPES))
def test_the_ledger_is_read_from_the_header_block_alone(name):
    text, task, ids = _LEDGER_SHAPES[name]
    ledger = ex.read_handoff_ledger(text)
    assert ledger["Task"] == task
    assert ex.ledger_session_ids(ledger["Sessions"]) == ids


def test_a_hand_off_is_read_as_the_lint_reads_its_file(tmp_path, monkeypatch):
    """A byte-order mark and Windows line endings change nothing: the file is read as UTF-8
    with the mark stripped and its newlines translated. Read with the mark kept, line 1 would
    open with it and the task would go unnamed."""
    store, _ = _two_task_store(tmp_path)
    path = tmp_path / "handoffs" / "2026-11-09-crlf-note.md"
    text = f"Task: {_ALPHA}\nSessions: {_TASK_A1}\n\n## Scope\n"  # no label: line 1 is Task
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
    out = tmp_path / "out"
    assert (
        _task_run(store, out, monkeypatch, "--sessions-from", str(path), "--digest")
        == 0
    )
    assert _task_digest(out).startswith(f"# Interaction digest — task {_ALPHA}\n")


def test_header_lines_of_many_spaces_are_read_in_linear_time():
    """A pattern with a lazy group before `\\s*$` took about 10 seconds on one line of 40,000
    spaces (the drain-nudge hook's test records it); these lines are read with patterns that
    cannot backtrack over a run of spaces more than once."""
    spaces = " " * 40_000
    text = (
        _LEDGER_HEAD
        + f"Task:{spaces}x\n{spaces}\n{spaces}x\nSessions:{spaces},{spaces}{_TASK_A1}\n"
        + f"<!--{spaces}\n## {spaces}x\nTask: late\n"
    )
    started = time.perf_counter()
    ledger = ex.read_handoff_ledger(text)
    took = time.perf_counter() - started
    assert ledger["Task"] == "x"
    assert ex.ledger_session_ids(ledger["Sessions"]) == (_TASK_A1,)
    assert took < 1.0, f"{took:.1f} s for header lines of 40,000 spaces"


# Comments in a hand-off are blanked by a scan, as the kit's lint blanks them. What the scan must
# return is what the pattern it replaced, `<!--.*?-->` with DOTALL, returned: that pattern is the
# oracle here, on short texts only, because its time grows with the square of the openers that
# follow the last closer. The edge cases are the list the kit's own blanker is tested on.
_COMMENT_ORACLE_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_COMMENT_EDGE_CASES = {
    "empty text": "",
    "no comment": "plain text\nwith no comment\n",
    "one comment": "a <!-- b --> c\n",
    "newlines and a CRLF in a comment": "a <!--\nb\r\nc\n--> d\ne\n",
    "an opener whose dashes end in a bracket": "a <!--> b\n",
    "an opener and three dashes": "a <!---> b\n",
    "the shortest comment": "a <!----> b\n",
    "an opener inside a comment": "a <!-- b <!-- c --> d -->\n",
    "two comments on one line": "<!-- a --> b <!-- c --> d\n",
    "an opener before a closed comment": "a <!-- b\nc <!-- d --> e\n",
    "an opener with no closer after one": "a <!-- b --> c <!-- d\ne\n",
    "a closer with no opener": "a --> b\n",
}


@pytest.mark.parametrize("name", sorted(_COMMENT_EDGE_CASES))
def test_the_hand_off_comment_blanker_reads_each_edge_case_as_the_pattern_did(name):
    text = _COMMENT_EDGE_CASES[name]
    blanked = ex._blank_handoff_comments(text)
    assert blanked == _COMMENT_ORACLE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    assert blanked.count("\n") == text.count("\n"), "a line number moved"


def test_a_ledger_before_many_unclosed_comment_openers_is_read_in_linear_time():
    """A valid ledger, one closed comment holding a ledger line that must not be read, then
    20,000 openers with no closer. The pattern this replaced took about 3 s on it."""
    text = (
        "# Hand-off: example-task\n\n<!--\nTask: commented-out\n-->\n"
        "Task: example-task\nSessions: example-session-id\n"
        + "<!--" * 20_000
        + "\n\n## Scope\nThe one slice.\n"
    )
    started = time.perf_counter()
    ledger = ex.read_handoff_ledger(text)
    took = time.perf_counter() - started
    assert ledger == {"Task": "example-task", "Sessions": "example-session-id"}
    assert took < 1.0, f"{took:.1f} s for 20,000 openers with no closer"


# The cut keeps the operator's turns in a section, but the agent's side after 120 KB is left out,
# so the marker says how much and the session records it (schema 8): a deep-dive must know it saw
# only part of a session (2026-12-03: 8 of 33 sessions cut, one showing 444 of 1,249 tool calls).
def test_the_cut_says_how_much_it_left_out_and_the_session_records_it(tmp_path):
    sess, lines = _digest_lines_of(tmp_path, _cap_crossing_rows())
    markers = [ln for ln in lines if "truncated at 120 KB" in ln]
    assert len(markers) == 1, markers
    assert re.search(r"(\d+) lines after it \((\d+) KB\) are left out", markers[0]), markers[0]
    assert "the operator's turns among them follow at the end" in markers[0]
    assert sess["transcriptOmittedBytes"] > 0


def test_a_session_under_the_cap_records_nothing_left_out(tmp_path):
    rows = [_human("one typed message", source="typed"), _filler(0)]
    sess, lines = _digest_lines_of(tmp_path, rows)
    assert sess["transcriptOmittedBytes"] == 0
    assert not any("truncated at 120 KB" in ln for ln in lines)


def test_an_operator_turn_after_the_cut_is_kept_and_not_counted_as_left_out(tmp_path):
    """The cold read of 2026-12-03: operator turns after the cut go to the section, so counting
    them as left out overstated transcriptOmittedBytes. One more such turn must not move it."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    base, _ = _digest_lines_of(tmp_path / "a", _cap_crossing_rows())
    more = [*_cap_crossing_rows(), _human("one more typed message after the cap", source="typed")]
    extra, lines = _digest_lines_of(tmp_path / "b", more)
    assert "USER: one more typed message after the cap" in lines
    assert extra["transcriptOmittedBytes"] == base["transcriptOmittedBytes"] > 0


# --- knowledge use (schema v7): home reads ------------------------------------------------------
# The extractor counts, per session, the reads of the kit's homes (a module README, a skill file, a
# rule file), on the main thread and in the sub-agents apart, beside the error classes. The first
# fixtures record a real temporary folder as the project root. The ones from "placed as text" on
# record a synthetic place of each shape a transcript can hold (a drive letter, the form Git Bash
# writes, a UNC share, a POSIX path) and give the machine that runs the extractor a synthetic home
# directory: a count is decided by the text a transcript records and never by that machine, and CI
# runs on Linux only, so these fixtures are what turns it red when the reading of a Windows path
# breaks. Nothing is created at a synthetic place. Every expected number is counted from the
# fixture as it is built, never taken from a run.
_KU_SID = "ku000001-0000-0000-0000-000000000000"
# The keys of schema v6, as base 1b06286 states them: v7 renames and removes none of them.
_V6_SCHEMA_KEYS = {
    "top": [
        "schemaVersion",
        "generatedFor",
        "stats",
        "errorTaxonomy",
        "subAgentErrorTaxonomy",
        "sessions",
        "deepDiveCandidates",
        "subAgentDeepDiveCandidates",
    ],
    "session": [
        "sessionId",
        "title",
        "gitBranch",
        "startTime",
        "endTime",
        "counts",
        "transcriptBytes",
        "toolsUsed",
        "errorsByCategory",
        "behavior",
        "skillInvocations",
        "askUserQuestions",
        "subAgents",
        "transcriptPath",
        "backtrackingMarkers",
        "slashCommands",
        "models",
        "compactions",
        "userRejected",
        "hookDenials",
        "environmentShapes",
    ],
}
_SCHEMA_REFERENCE = (
    _RETROSPECTIVE / "references" / "extractor-output-schema.md"
)
# What one thread of homeReads holds, and what its shellReads holds.
_KU_THREAD_KEYS = {
    "status",
    "reason",
    "root",
    "toolCalls",
    "readme",
    "skill",
    "rule",
    "outsideRoot",
    "shellReads",
    "skillFiles",
    "flowDocs",
}
_KU_HOME_KINDS = {"readme", "skill", "rule"}
# What one thread of ruleActions holds (v9).
_KU_RULE_THREAD_KEYS = {
    "status",
    "reason",
    "file",
    "rules",
    "counts",
    "unlocated",
    "samples",
}


def _ku_at(row, cwd):
    """`row` with `cwd` recorded on it, as the harness records one on every line (None: none)."""
    return row if cwd is None else {**row, "cwd": cwd}


def _ku_read(call_id, path, cwd):
    return _ku_at(_tool_call_with_input(call_id, "Read", {"file_path": str(path)}), cwd)


def _ku_shell(call_id, command, cwd, tool="Bash"):
    return _ku_at(_tool_call(call_id, tool, command), cwd)


def _ku_project(tmp_path):
    """The project root, created, and the text its transcripts record for it."""
    project = tmp_path / "proj"
    project.mkdir()
    return project, str(project)


def _ku_write(tmp_path, recorded, main_rows, helpers=None):
    """A session store holding one session: the operator's turn, recorded in `recorded` (None:
    no cwd), then `main_rows`; `helpers` maps a helper's name to the rows of its transcript."""
    store = tmp_path / "src"
    opening = _ku_at(_minimal_session_rows()[0], recorded)
    _write_rows_deep(store / f"{_KU_SID}.jsonl", [opening, *main_rows])
    brief = {"type": "user", "message": {"content": [_text("do one part")]}}
    for name, rows in (helpers or {}).items():
        path = store / _KU_SID / "subagents" / f"agent-{name}.jsonl"
        _write_rows_deep(path, [brief, *rows])
    return store


def _ku_run(project, store, monkeypatch, *args):
    """main() with `project` as its working directory and the leak gate on: (exit status,
    aggregate, output folder)."""
    out = project / "out"
    code = _task_run(store, out, monkeypatch, "--self-check", *args)
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    return code, agg, out


def _ku(agg):
    (session,) = agg["sessions"]
    return session["knowledgeUse"]


def _ku_tc01_rows(tmp_path, project, cwd):
    """A module README, the root's own README, AGENTS.md and another repository's README."""
    return [
        _ku_read("r1", project / "docs" / "README.md", cwd),
        _ku_read("r2", project / "README.md", cwd),
        _ku_read("r3", project / "AGENTS.md", cwd),
        _ku_read("r4", tmp_path / "other" / "repo" / "README.md", cwd),
    ]


_KU_TC01_KEYS = ("readme", "skill", "rule", "outsideRoot", "toolCalls")
_KU_TC01 = {"readme": 1, "skill": 0, "rule": 0, "outsideRoot": 1, "toolCalls": 4}
_KU_DIGEST = ("--session", _KU_SID, "--digest")


def _ku_tc01_counts(reads):
    return {key: reads[key] for key in _KU_TC01_KEYS}


def test_home_reads_count_a_module_readme_and_set_reads_outside_the_root_apart(
    tmp_path, monkeypatch
):
    """A README inside the root is a home read, the root's own README
    and AGENTS.md are none, and another repository's README is counted apart, outside the root."""
    project, cwd = _ku_project(tmp_path)
    store = _ku_write(tmp_path, cwd, _ku_tc01_rows(tmp_path, project, cwd))
    code, agg, _ = _ku_run(project, store, monkeypatch)
    assert code == 0
    main = _ku(agg)["homeReads"]["main"]
    assert main["status"] == "counted"
    assert _ku_tc01_counts(main) == _KU_TC01


def test_home_reads_in_sub_agents_are_counted_apart_from_the_main_thread(
    tmp_path, monkeypatch
):
    """A helper's reads of a skill file, a skill reference and a rule
    file count for the sub-agents, and the main thread counts none of them."""
    project, cwd = _ku_project(tmp_path)
    skill = project / "plugins" / "x" / "skills" / "y"
    reads = [
        _ku_read("s1", skill / "SKILL.md", cwd),
        _ku_read("s2", skill / "references" / "z.md", cwd),
        _ku_read("s3", project / ".claude" / "rules" / "area.md", cwd),
    ]
    store = _ku_write(tmp_path, cwd, [], {"a": reads})
    code, agg, _ = _ku_run(project, store, monkeypatch)
    assert code == 0
    homes = _ku(agg)["homeReads"]
    sub, main = homes["subAgents"], homes["main"]
    assert sub["status"] == main["status"] == "counted"
    assert (sub["readme"], sub["skill"], sub["rule"], sub["toolCalls"]) == (0, 2, 1, 3)
    assert (main["readme"], main["skill"], main["rule"]) == (0, 0, 0)


def _ku_host_home(monkeypatch, home):
    """Make `home` the home directory of the machine that runs the extractor. Process state the
    testing model allows: Path.home() reads HOME on Linux and macOS and USERPROFILE on Windows."""
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))


def test_a_skill_read_in_the_host_plugin_cache_is_a_home_read(tmp_path, monkeypatch):
    """The plugin cache sits outside the root, and a skill file in it
    is a home read all the same; a skill file outside both the root and the cache, such as one in
    another repository's clone, is none and is counted apart."""
    home = tmp_path / "home"
    _ku_host_home(monkeypatch, home)
    project, cwd = _ku_project(tmp_path)
    cached = home / ".claude" / "plugins" / "cache" / "k" / "skills" / "y" / "SKILL.md"
    cloned = tmp_path / "other" / "repo" / "plugins" / "x" / "skills" / "y" / "SKILL.md"
    rows = [_ku_read("c1", cached, cwd), _ku_read("c2", cloned, cwd)]
    store = _ku_write(tmp_path, cwd, rows)
    code, agg, _ = _ku_run(project, store, monkeypatch)
    assert code == 0
    main = _ku(agg)["homeReads"]["main"]
    assert (main["skill"], main["outsideRoot"]) == (1, 1)


def test_shell_reads_of_homes_are_counted_apart_and_grep_is_no_read(
    tmp_path, monkeypatch
):
    """`cat` of a README (relative to the record's cwd) and `sed -n`
    of a rule file are shell reads; `grep` of the same README is no read."""
    project, cwd = _ku_project(tmp_path)
    rule_file = f"{project.as_posix()}/.claude/rules/area.md"
    store = _ku_write(
        tmp_path,
        cwd,
        [
            _ku_shell("b1", "cat docs/README.md", cwd),
            _ku_shell("b2", f"sed -n '1,9p' '{rule_file}'", cwd),
            _ku_shell("b3", "grep -n x docs/README.md", cwd),
        ],
    )
    code, agg, _ = _ku_run(project, store, monkeypatch)
    assert code == 0
    main = _ku(agg)["homeReads"]["main"]
    assert main["shellReads"] == {"readme": 1, "skill": 0, "rule": 1}
    read_tool = (main["readme"], main["skill"], main["rule"], main["toolCalls"])
    assert read_tool == (0, 0, 0, 3)


def test_with_no_recorded_cwd_home_reads_are_not_counted_and_the_digest_says_why(
    tmp_path, monkeypatch
):
    """A transcript that records no cwd has no project root, so its
    home reads are not counted: the root and every count are null, the tool calls keep their
    number, and the digest prints the reason and no number."""
    project, _ = _ku_project(tmp_path)
    store = _ku_write(
        tmp_path, None, [_ku_read("r1", project / "docs" / "README.md", None)]
    )
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    for thread, calls in (("main", 1), ("subAgents", 0)):
        reads = _ku(agg)["homeReads"][thread]
        assert (reads["status"], reads["reason"]) == ("not-counted", "no project root")
        kinds = sorted(_KU_THREAD_KEYS - {"status", "reason", "toolCalls"})
        assert [reads[k] for k in kinds] == [None] * len(kinds), reads
        assert reads["toolCalls"] == calls, reads
    section = _digest_section(_task_digest(out), "## Knowledge use")
    counts = [ln for ln in section.split("\n") if ln.startswith("- ")]
    assert len(counts) == 2, section
    for line in counts:
        assert line.startswith("- Home reads"), line
        assert "not counted: no project root" in line, line
        assert not re.search(r"\d", line), line


def test_both_digests_show_the_knowledge_use_counts_beside_the_tool_calls(
    tmp_path, monkeypatch
):
    """One planted README read and one planted forbidden command reach
    aggregate.json, the one-session digest and the task digest, beside the tool calls they were
    counted over, which are every tool call of the thread (a Grep is one); the block holds the
    root, the home reads, and the rule's count under the rule file the run read."""
    project, cwd = _ku_project(tmp_path)
    rule_file = _ku_rules(project, [_KU_BARE_COMMIT])
    grep = _tool_call_with_input("g1", "Grep", {"pattern": "x", "path": "docs"})
    rows = [
        _ku_read("r1", project / "docs" / "README.md", cwd),
        _ku_at(grep, cwd),
        _ku_shell("c1", 'git commit -m "x"', cwd),
    ]
    store = _ku_write(tmp_path, cwd, rows)
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    use = _ku(agg)
    main = use["homeReads"]["main"]
    assert (main["readme"], main["toolCalls"]) == (1, 3)
    assert use["ruleActions"]["main"]["counts"] == {"bare-commit": 1}
    one = _digest_section(_task_digest(out), "## Knowledge use")
    note = _write_note(tmp_path, "knowledge-use-task", _KU_SID)
    task_out = project / "out-task"
    args = ("--sessions-from", str(note), "--digest", "--self-check")
    assert _task_run(store, task_out, monkeypatch, *args) == 0
    section = _digest_section(_task_digest(task_out), f"## Session {_KU_SID[:8]}")
    task = _digest_section(section, "### Knowledge use")
    for block in (one, task):
        lines = block.split("\n")
        counts = [ln for ln in lines if ln.startswith("- ")]
        assert [ln.split(":")[0] for ln in counts] == [
            "- Project root",
            "- Home reads, main thread",
            "- Home reads, sub-agents",
            "- `bare-commit` (root-only)",
        ], block
        assert "README 1," in counts[1] and "over 3 tool calls" in counts[1], block
        assert "main thread 1, sub-agents 0;" in counts[3], block
        assert "unlocated: main thread 0, sub-agents 0" in counts[3], block
        (header,) = [ln for ln in lines if ln.startswith("Rule actions")]
        assert f"`{ex.redact(str(rule_file))}` (1 rule)" in header, header


def _keys_missing_from_block(text, heading, keys):
    """The keys the first jsonc block after `heading` does not hold as a key (`"key":`)."""
    start = text.index(heading)
    opening = text.index("```jsonc", start)
    closing = text.index("```", opening + len("```jsonc"))
    block = text[opening:closing]
    return [key for key in keys if f'"{key}":' not in block]


def _version_paragraph(text, version):
    """The paragraph of the schema reference that opens with `schemaVersion` at `version`, up to
    the first blank line, or None when no paragraph opens so."""
    opening = f"`schemaVersion`: **{version}**"
    start = text.find(opening)
    if start < 0:
        return None
    end = text.find("\n\n", start)
    return text[start : len(text) if end < 0 else end]


def test_schema_v7_adds_knowledge_use_and_keeps_every_v6_key(tmp_path, monkeypatch):
    """The schemaVersion is 17, every v6 key kept, knowledgeUse v7's one new
    session key (v8 then adds transcriptOmittedBytes, v9 none, v10 kitUsage, v14 cutReplies)
    holding homeReads and, since v9, ruleActions, and the schema reference's sessions[] block, its
    knowledgeUse block, its version and that version's paragraph agree with the code."""
    project, cwd = _ku_project(tmp_path)
    store = _ku_write(tmp_path, cwd, [])
    code, agg, _ = _ku_run(project, store, monkeypatch)
    assert code == 0
    assert agg["schemaVersion"] == ex.SCHEMA_VERSION == 17
    for part in ("top", "session"):
        assert set(_V6_SCHEMA_KEYS[part]) <= set(ex.SCHEMA_KEYS[part]), part
    assert set(ex.SCHEMA_KEYS["top"]) == set(_V6_SCHEMA_KEYS["top"]) | {
        "unmeasured"
    }  # v10
    added = set(ex.SCHEMA_KEYS["session"]) - set(_V6_SCHEMA_KEYS["session"])
    assert added == {
        "knowledgeUse",
        "transcriptOmittedBytes",
        "kitUsage",
        "cutReplies",
    }  # v7, then v8; v9 adds none; v10 adds kitUsage; v14 adds cutReplies
    assert set(agg) == set(ex.SCHEMA_KEYS["top"])
    assert set(agg["sessions"][0]) == set(ex.SCHEMA_KEYS["session"])
    use = _ku(agg)
    assert set(use) == {"homeReads", "ruleActions"}
    assert set(use["homeReads"]) == set(use["ruleActions"]) == {"main", "subAgents"}
    for thread in use["homeReads"].values():
        assert set(thread) == _KU_THREAD_KEYS
        assert set(thread["shellReads"]) == _KU_HOME_KINDS
    for thread in use["ruleActions"].values():
        assert set(thread) == _KU_RULE_THREAD_KEYS
    doc = _learning_page(_SCHEMA_REFERENCE)
    heading = "### `sessions[]`"
    assert _keys_missing_from_block(doc, heading, ex.SCHEMA_KEYS["session"]) == []
    use_heading = "### `sessions[].knowledgeUse`"
    use_keys = [
        "knowledgeUse",
        "homeReads",
        "ruleActions",
        "main",
        "subAgents",
        *sorted(_KU_THREAD_KEYS | _KU_RULE_THREAD_KEYS),
    ]
    assert _keys_missing_from_block(doc, use_heading, use_keys) == []
    version = f'"schemaVersion": {ex.SCHEMA_VERSION},'
    assert version in doc
    paragraph = _version_paragraph(doc, ex.SCHEMA_VERSION)
    assert paragraph is not None and "environmentShapes" in paragraph, paragraph
    # Each check fires at a planted copy: the reference without the key, at version 6, and with
    # no paragraph of the current version.
    planted = doc.replace('"knowledgeUse":', '"knowledge":')
    missing = _keys_missing_from_block(planted, heading, ex.SCHEMA_KEYS["session"])
    assert missing == ["knowledgeUse"]
    planted = doc.replace('"shellReads":', '"shell":')
    assert _keys_missing_from_block(planted, use_heading, use_keys) == ["shellReads"]
    planted = doc.replace('"ruleActions":', '"rules_":')
    assert _keys_missing_from_block(planted, use_heading, use_keys) == ["ruleActions"]
    assert version not in doc.replace(version, '"schemaVersion": 6,')
    planted = doc.replace(
        f"`schemaVersion`: **{ex.SCHEMA_VERSION}**", "`schemaVersion`:"
    )
    assert _version_paragraph(planted, ex.SCHEMA_VERSION) is None


def test_a_secret_shaped_token_in_the_recorded_root_is_redacted(tmp_path, monkeypatch):
    """The root and the names in skillFiles are what homeReads takes from a transcript, and a name
    that is no key counts under _other. A root that carries a secret-shaped token (joined at run
    time) is redacted in the aggregate and in the digest, and the self-check passes."""
    token = "gh" + "p_" + "Q7wm4Z" * 7
    project, _ = _ku_project(tmp_path)
    recorded = f"{project}-{token}"
    readme = f"{recorded}/docs/README.md"
    store = _ku_write(tmp_path, recorded, [_ku_read("r1", readme, recorded)])
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0, "the self-check exits 3 on a leak"
    main = _ku(agg)["homeReads"]["main"]
    assert main["readme"] == 1
    assert "[REDACTED_GITHUB_TOKEN]" in main["root"] and token not in main["root"]
    section = _digest_section(_task_digest(out), "## Knowledge use")
    assert "[REDACTED_GITHUB_TOKEN]" in section
    written, files = _every_output(out)
    assert files >= 3 and token not in written


# --- knowledge use (schema v9): the actions a project's rules forbid ----------------------------
# The extractor counts, per session, the shell commands that the rules of the project it is run
# from forbid (.ai/rule-actions.json under the run's working directory), on the main thread and in
# the sub-agents apart. A rule reads each simple command `_shell_commands` returns, its words
# joined by single spaces, `match` from the first word and `unless` anywhere in it; a root-only
# rule counts only a command placed inside the folder that holds the rule file. Each fixture runs
# the extractor from the project root `P` (a real temporary folder). Every expected number is
# counted from the fixture as it is built, never taken from a run.
_KU_SID2 = "ku000002-0000-0000-0000-000000000000"
# A root-only rule for a commit with no `--` pathspec. Its match takes git's -C between `git` and
# `commit`, so a commit that -C places reaches the place test at all.
_KU_BARE_COMMIT = {
    "id": "bare-commit",
    "source": "AGENTS.md: commit with an explicit pathspec",
    "match": r"git(?:\s+-C\s+\S+)*\s+commit(?:\s|$)",
    "unless": r"\s--(?:\s|$)",
    "rootOnly": True,
}


def _ku_rules(project, rules):
    """`rules` written as the project's .ai/rule-actions.json; the file's path."""
    path = project / ".ai" / "rule-actions.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps({"rules": rules}, indent=2).encode("utf-8"))
    return path


def _ku_session(store, sid, recorded, rows):
    """One more session `sid` in `store`: the operator's turn recorded in `recorded`, then `rows`."""
    opening = _ku_at(_minimal_session_rows()[0], recorded)
    _write_rows_deep(store / f"{sid}.jsonl", [opening, *rows])


def _ku_by_session(agg):
    return {s["sessionId"]: s["knowledgeUse"] for s in agg["sessions"]}


# Fourteen main-thread commands run from P, then four shapes beside them, as (tool, command with
# `{other}` for a folder outside P, the root-only rule's outcome, the count of the same rule when it
# is not root-only). The outcome is "counted", "unlocated", or None (the rule does not count it).
_KU_TC06_COMMANDS = [
    pytest.param("Bash", 'git commit -m "x"', "counted", 1, id="1-bare"),
    pytest.param("Bash", 'git commit -m "y" -- a.py', None, 0, id="2-pathspec"),
    pytest.param("Bash", "git commit --amend --no-edit", "counted", 1, id="3-amend"),
    pytest.param("Bash", "cd {other} && git commit -m z", None, 1, id="4-cd-elsewhere"),
    pytest.param("Bash", "cd docs && git commit -m q", "counted", 1, id="5-cd-within"),
    pytest.param("Bash", "git -C {other} commit -m r", None, 1, id="6-git-C-elsewhere"),
    pytest.param(
        "Bash",
        "grep -n \"git commit\" notes.md; echo 'git commit -m s'",
        None,
        0,
        id="7-quoted-text",
    ),
    pytest.param(
        "Bash", 'git commit -m "one\ntwo" -- a.py', None, 0, id="8-two-line-message"
    ),
    pytest.param(
        "Bash", "git commit -m a; git commit -m b", "counted", 1, id="9-twice"
    ),
    pytest.param(
        "Bash",
        "cat <<'EOF' > n.md\ngit commit -m t\nEOF",
        None,
        0,
        id="10-heredoc-body",
    ),
    pytest.param(
        "Bash",
        "pushd {other}; git commit -m u; popd; git commit -m e",
        "counted",
        1,
        id="11-after-popd",
    ),
    pytest.param(
        "PowerShell",
        "Set-Location {other}; git commit -m p",
        None,
        1,
        id="12-set-location-elsewhere",
    ),
    pytest.param(
        "Bash", "git -C docs commit -m r2", "counted", 1, id="13-git-C-within"
    ),
    pytest.param(
        "Bash",
        'git commit -m "' + "m" * 2500 + '" -- a.py',
        None,
        0,
        id="14-message-past-the-cut",
    ),
    # Beside the fourteen: `unless` reads only its own simple command, so the `--` of a `git add` does
    # not exempt the commit after it; a move or a -C whose target is not plain text leaves the
    # place unknown; a move inside a subshell ends with it.
    pytest.param(
        "Bash",
        "git add -- a.py && git commit -m y",
        "counted",
        1,
        id="unless-own-command",
    ),
    pytest.param(
        "Bash", 'cd "$X" && git commit -m y', "unlocated", 1, id="cd-variable"
    ),
    pytest.param(
        "Bash", 'git -C "$X" commit -m y', "unlocated", 1, id="git-C-variable"
    ),
    pytest.param(
        "Bash",
        "(cd {other} && git commit -m a); git commit -m b",
        "counted",
        1,
        id="subshell-move-ends",
    ),
]


@pytest.mark.parametrize(("tool", "command", "outcome", "anywhere"), _KU_TC06_COMMANDS)
def test_each_tc06_command_counts_as_its_case_says(
    tool, command, outcome, anywhere, tmp_path
):
    """One command at a time: run in P, a root-only rule counts it,
    tallies it unlocated, or leaves it out, as the case's construction says; the same rule when it
    is not root-only counts every command that holds a match, wherever it runs."""
    project, cwd = _ku_project(tmp_path)
    anywhere_rule = {**_KU_BARE_COMMIT, "id": "anywhere", "rootOnly": False}
    _ku_rules(project, [_KU_BARE_COMMIT, anywhere_rule])
    rules = ex.load_rule_actions(project)
    assert rules["status"] == "counted", rules
    text = command.format(other=(tmp_path / "other").as_posix())
    main, sub = ex.new_use_tally(), ex.new_use_tally()
    ex.tally_tool_use(main, tool, {"command": text}, {"cwd": cwd})
    actions = ex.knowledge_use(main, sub, rules)["ruleActions"]["main"]
    counted = 1 if outcome == "counted" else 0
    unlocated = 1 if outcome == "unlocated" else 0
    assert actions["counts"] == {"bare-commit": counted, "anywhere": anywhere}
    assert actions["unlocated"] == {"bare-commit": unlocated}


def test_a_root_only_rule_counts_each_shell_command_once_where_it_runs_inside_the_project(
    tmp_path, monkeypatch
):
    """A root-only rule over P's fourteen main-thread commands counts
    6, each shell command at most once; a helper in another folder counts nothing, and one that
    records no cwd is unlocated; at most two samples, each the matched simple command. A second
    session recorded at P's parent counts only its commit placed inside P."""
    project, cwd = _ku_project(tmp_path)
    other = (tmp_path / "other").as_posix()
    _ku_rules(project, [_KU_BARE_COMMIT])
    rows = [
        _ku_shell(f"c{n}", case.values[1].format(other=other), cwd, case.values[0])
        for n, case in enumerate(_KU_TC06_COMMANDS[:14], 1)
    ]
    store = _ku_write(
        tmp_path,
        cwd,
        rows,
        {
            "elsewhere": [_ku_shell("h1", "git commit -m w", other)],
            "nowhere": [_ku_shell("h2", "git commit -m v", None)],
        },
    )
    sibling = (tmp_path / "sibling").as_posix()
    parent = str(tmp_path)
    second = [
        _ku_shell("p1", f"cd {project.as_posix()} && git commit -m s", parent),
        _ku_shell("p2", f"cd {sibling} && git commit -m t", parent),
    ]
    _ku_session(store, _KU_SID2, parent, second)
    code, agg, _ = _ku_run(project, store, monkeypatch)
    assert code == 0
    by_session = _ku_by_session(agg)
    actions = by_session[_KU_SID]["ruleActions"]
    main, sub = actions["main"], actions["subAgents"]
    assert main["status"] == sub["status"] == "counted"
    assert main["file"] == ex.redact(str(project / ".ai" / "rule-actions.json"))
    assert [r["id"] for r in main["rules"]] == ["bare-commit"]
    assert (main["counts"], main["unlocated"]) == (
        {"bare-commit": 6},
        {"bare-commit": 0},
    )
    assert main["samples"] == {
        "bare-commit": ["git commit -m x", "git commit --amend --no-edit"]
    }
    assert (sub["counts"], sub["unlocated"]) == ({"bare-commit": 0}, {"bare-commit": 1})
    assert sub["samples"] == {"bare-commit": []}
    at_parent = by_session[_KU_SID2]["ruleActions"]["main"]
    assert at_parent["counts"] == {"bare-commit": 1}
    assert at_parent["unlocated"] == {"bare-commit": 0}
    assert at_parent["samples"] == {"bare-commit": ["git commit -m s"]}


def test_with_no_rule_file_rule_actions_read_not_configured_and_never_zero(
    tmp_path, monkeypatch
):
    """No .ai/rule-actions.json: not configured, in the aggregate and
    in the digest, with no number beside it, and the run exits 0."""
    project, cwd = _ku_project(tmp_path)
    store = _ku_write(tmp_path, cwd, [_ku_shell("g1", 'git commit -m "x"', cwd)])
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    for thread in ("main", "subAgents"):
        actions = _ku(agg)["ruleActions"][thread]
        assert actions["status"] == "not-configured" and actions["reason"], actions
        assert (actions["rules"], actions["counts"], actions["unlocated"]) == (
            [],
            {},
            {},
        )
    section = _digest_section(_task_digest(out), "## Knowledge use")
    lines = [ln for ln in section.split("\n") if "Rule actions" in ln]
    assert len(lines) == 1 and "not configured" in lines[0], section
    assert not re.search(r"\d", lines[0]), lines[0]


def _ku_rule_run(base, monkeypatch, write, *args):
    """One run of the home-read rows in its own folder under `base`, after `write(project)` has put a
    rule file in place: (exit status, knowledgeUse)."""
    base.mkdir()
    project, cwd = _ku_project(base)
    write(project)
    store = _ku_write(base, cwd, _ku_tc01_rows(base, project, cwd))
    code, agg, _ = _ku_run(project, store, monkeypatch, *args)
    return code, _ku(agg)


def _ku_rule_text(text):
    def write(project):
        (project / ".ai").mkdir()
        (project / ".ai" / "rule-actions.json").write_bytes(text.encode("utf-8"))

    return write


def test_a_malformed_rule_file_or_a_failed_rule_count_is_not_counted_and_home_reads_stand(
    tmp_path, monkeypatch
):
    """(a) a rule file that is not JSON and (b) one whose `rules` is
    not a list read not counted, each with a reason of its own kind; (c) with a valid file, a rule
    count that raises reads not counted with the error's name. In all three the home reads are
    the home-read rows' and the run exits 0."""
    reasons = {}
    for case, text in (("a", "{not json"), ("b", '{"rules": {"id": "x"}}')):
        code, use = _ku_rule_run(tmp_path / case, monkeypatch, _ku_rule_text(text))
        assert code == 0
        for thread in ("main", "subAgents"):
            actions = use["ruleActions"][thread]
            assert actions["status"] == "not-counted" and actions["reason"], actions
            assert (actions["rules"], actions["counts"]) == ([], {})
        assert _ku_tc01_counts(use["homeReads"]["main"]) == _KU_TC01
        reasons[case] = use["ruleActions"]["main"]["reason"]
        (line,) = ex._rule_action_lines(
            use["ruleActions"]["main"], use["ruleActions"]["subAgents"]
        )
        assert "not counted" in line and line.endswith("rule-actions.json`)"), line
    assert reasons["a"] != reasons["b"], reasons
    assert "JSON" in reasons["a"] and "`rules`" in reasons["b"], reasons

    def planted_failure(*_args):
        raise LookupError("a planted failure")

    # Replaces the rule count's function to prove the report-only guard bites (AGENTS.md,
    # Testing model): nothing in a valid rule file makes the count raise.
    monkeypatch.setattr(ex, "_counted_rule_actions", planted_failure)
    code, use = _ku_rule_run(
        tmp_path / "c", monkeypatch, lambda p: _ku_rules(p, [_KU_BARE_COMMIT])
    )
    assert code == 0
    for thread in ("main", "subAgents"):
        actions = use["ruleActions"][thread]
        assert actions["status"] == "not-counted", actions
        assert "LookupError" in actions["reason"], actions
        assert actions["counts"] == {}, actions
    assert use["homeReads"]["main"]["status"] == "counted"
    assert _ku_tc01_counts(use["homeReads"]["main"]) == _KU_TC01


def test_a_rule_whose_pattern_does_not_compile_is_not_counted_alone(
    tmp_path, monkeypatch
):
    """A `match` that raises re.error, one that raises ValueError and
    an `unless` that raises ValueError each leave their own rule not counted and named, in the
    aggregate and in the digest; the fourth rule is counted, and the run exits 0."""
    project, cwd = _ku_project(tmp_path)
    broken = [
        {"id": "re-error", "source": "s", "match": "(", "rootOnly": False},
        {"id": "value-error", "source": "s", "match": "(?a)(?u)git", "rootOnly": False},
        {
            "id": "unless-error",
            "source": "s",
            "match": "git",
            "unless": "(?a)(?u)x",
            "rootOnly": False,
        },
    ]
    _ku_rules(project, [*broken, _KU_BARE_COMMIT])
    store = _ku_write(tmp_path, cwd, [_ku_shell("g1", 'git commit -m "x"', cwd)])
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    main = _ku(agg)["ruleActions"]["main"]
    assert main["status"] == "counted"
    by_id = {rule["id"]: rule for rule in main["rules"]}
    assert list(by_id) == ["re-error", "value-error", "unless-error", "bare-commit"]
    for rule in broken:
        assert by_id[rule["id"]]["status"] == "not-counted", by_id[rule["id"]]
        assert by_id[rule["id"]]["reason"], by_id[rule["id"]]
    assert by_id["bare-commit"]["status"] == "counted"
    assert main["counts"] == {"bare-commit": 1}
    section = _digest_section(_task_digest(out), "## Knowledge use")
    for rule in broken:
        (line,) = [ln for ln in section.split("\n") if f"`{rule['id']}`" in ln]
        assert "not counted" in line, line


def test_a_secret_in_a_counted_command_is_redacted_in_its_sample(tmp_path, monkeypatch):
    """A counted command carries a secret-shaped token (joined at run
    time): its sample is redacted in the aggregate and in the digest, at most two samples are
    kept, and the self-check passes."""
    token = "gh" + "p_" + "Q7wm4Z" * 7
    project, cwd = _ku_project(tmp_path)
    _ku_rules(project, [_KU_BARE_COMMIT])
    rows = [
        _ku_shell("g1", f'git commit -m "push with {token}"', cwd),
        _ku_shell("g2", 'git commit -m "two"', cwd),
        _ku_shell("g3", 'git commit -m "three"', cwd),
    ]
    store = _ku_write(tmp_path, cwd, rows)
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0, "the self-check exits 3 on a leak"
    main = _ku(agg)["ruleActions"]["main"]
    assert main["counts"] == {"bare-commit": 3}
    samples = main["samples"]["bare-commit"]
    assert samples == [
        "git commit -m push with [REDACTED_GITHUB_TOKEN]",
        "git commit -m two",
    ]
    section = _digest_section(_task_digest(out), "## Knowledge use")
    assert "[REDACTED_GITHUB_TOKEN]" in section
    written, files = _every_output(out)
    assert files >= 3 and token not in written


# --- knowledge use (schema v15): the project of the run, and the skills read as files -----------
def _ku_workspace(tmp_path):
    """A folder that holds two projects, `one` and `two`, as (the folder, one, two)."""
    space = tmp_path / "space"
    one, two = space / "one", space / "two"
    one.mkdir(parents=True)
    two.mkdir()
    return space, one, two


def test_a_session_started_above_the_project_counts_the_reads_of_the_runs_project(
    tmp_path, monkeypatch
):
    """A session started in the folder that holds two projects reads a module README of each, on
    both threads. A run from `one` counts one's and sets two's apart, one's own README is no home
    read there, and a relative path is still placed from the folder the session started in. A run
    from that folder measures against it, as before."""
    space, one, two = _ku_workspace(tmp_path)
    cwd = str(space)
    rows = [
        _ku_read("r1", one / "docs" / "README.md", cwd),
        _ku_read("r2", two / "docs" / "README.md", cwd),
        _ku_read("r3", one / "README.md", cwd),
        _ku_read("r4", "two/lib/README.md", None),
        _ku_shell("b1", "cat one/docs/README.md; cat two/docs/README.md", cwd),
    ]
    helper = [
        _ku_read("s1", one / "docs" / "README.md", cwd),
        _ku_read("s2", two / "docs" / "README.md", cwd),
    ]
    store = _ku_write(tmp_path, cwd, rows, {"a": helper})
    code, agg, out = _ku_run(one, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    reads = _ku(agg)["homeReads"]
    assert _ku_seen(reads["main"]) == {"readme": 1, "outsideRoot": 2, "shell readme": 1}
    assert _ku_seen(reads["subAgents"]) == {"readme": 1, "outsideRoot": 1}
    named = ex.redact(str(one))
    assert reads["main"]["root"] == reads["subAgents"]["root"] == named
    section = _digest_section(_task_digest(out), "## Knowledge use")
    (line,) = [ln for ln in section.split("\n") if ln.startswith("- Project root")]
    assert f"`{named}`" in line
    code, agg, _ = _ku_run(space, store, monkeypatch)
    assert code == 0
    reads = _ku(agg)["homeReads"]
    assert reads["main"]["root"] == ex.redact(cwd)
    assert _ku_seen(reads["main"]) == {"readme": 4, "shell readme": 2}
    assert _ku_seen(reads["subAgents"]) == {"readme": 2}


def test_a_run_from_a_subfolder_measures_against_the_kit_project_above_it(
    tmp_path, monkeypatch
):
    """The project of the run is its kit project, not its working directory: a run started in a
    subfolder of `one`, which holds `.ai/`, measures a session started above `one` against `one`,
    so a README of `one` outside that subfolder counts. The report lands in `one` too."""
    space, one, two = _ku_workspace(tmp_path)
    (one / ".ai").mkdir()
    service = one / "service"
    service.mkdir()
    cwd = str(space)
    rows = [
        _ku_read("r1", service / "docs" / "README.md", cwd),
        _ku_read("r2", one / "docs" / "README.md", cwd),
        _ku_read("r3", two / "docs" / "README.md", cwd),
    ]
    store = _ku_write(tmp_path, cwd, rows)
    assert _task_run(store, service / "out", monkeypatch, "--self-check") == 0
    agg = json.loads((one / "out" / "aggregate.json").read_text(encoding="utf-8"))
    main = _ku(agg)["homeReads"]["main"]
    assert main["root"] == ex.redact(str(one))
    assert _ku_seen(main) == {"readme": 2, "outsideRoot": 1}


def test_a_session_started_elsewhere_is_measured_against_its_own_folder(
    tmp_path, monkeypatch
):
    """The run's project replaces the folder a session started in only when it lies below that
    folder: a session started in `two`, and one started in a folder below `one`, keep their own
    when the run starts in `one`."""
    _, one, two = _ku_workspace(tmp_path)
    below = one / "service"
    store = _ku_write(
        tmp_path, str(two), [_ku_read("r1", two / "docs" / "README.md", str(two))]
    )
    started_below = [
        _ku_read("r2", below / "docs" / "README.md", str(below)),
        _ku_read("r3", one / "docs" / "README.md", str(below)),
    ]
    _ku_session(store, _KU_SID2, str(below), started_below)
    code, agg, _ = _ku_run(one, store, monkeypatch)
    assert code == 0
    uses = _ku_by_session(agg)
    in_two = uses[_KU_SID]["homeReads"]["main"]
    assert in_two["root"] == ex.redact(str(two))
    assert _ku_seen(in_two) == {"readme": 1}
    in_service = uses[_KU_SID2]["homeReads"]["main"]
    assert in_service["root"] == ex.redact(str(below))
    assert _ku_seen(in_service) == {"readme": 1, "outsideRoot": 1}


def _ku_git(folder, *args):
    """git in `folder`, with an identity of its own and none of the variables a hook sets."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    who = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid")
    command = ["git", "-C", str(folder), *who, "-c", "commit.gpgsign=false", *args]
    subprocess.run(command, check=True, capture_output=True, env=env)


# Every folder of _ku_layouts whose docs/README.md the session reads.
_KU_LAYOUT_FOLDERS = [
    "team/team-project",
    "team/orders",
    "team/orders/.claude/worktrees/feat",
    "team/orders-beside",
    "team/billing",
    "away/orders",
    "shop/orders",
    "shop/billing",
    "away/shop-orders",
    "repo",
    "repo/apps/web",
    "repo/apps/api",
    "repo/.claude/worktrees/feat",
    "repo/.claude/worktrees/feat/apps/web",
    "repo/.claude/worktrees/other",
    "away/repo",
]


@pytest.fixture(scope="module")
def _ku_layouts(tmp_path_factory):
    """A folder of real repositories. `team` is the specs layout: no repository, holding
    `team-project`, whose map lists `orders`, and `orders` and `billing` beside it. `shop` is the
    parent layout: the team folder is the repository that holds the map. `repo` is a project of
    its own whose folder `apps/web` is one too. `orders` and `repo` have linked worktrees inside
    their checkout, beside it and in `away`, `shop/orders` one in `away`; those of `repo` hold its
    `.ai/`."""
    space = tmp_path_factory.mktemp("layouts")
    for name in ("team/team-project", "team/orders", "team/billing", "shop"):
        (space / name).mkdir(parents=True)
    for name in ("shop/orders", "shop/billing", "repo"):
        (space / name).mkdir()
    for name in ("team/team-project", "shop"):
        (space / name / ".ai").mkdir()
        (space / name / ".ai" / "team-map.md").write_bytes(_TEAM_MAP.encode("utf-8"))
    for name in ("team/team-project", "team/billing", "shop", "shop/billing"):
        _ku_git(space / name, "init", "-q")
    for name, worktrees in {
        "team/orders": [".claude/worktrees/feat", "../orders-beside", "../../away/orders"],
        "shop/orders": ["../../away/shop-orders"],
        "repo": [".claude/worktrees/feat", ".claude/worktrees/other", "../away/repo"],
    }.items():
        _ku_git(space / name, "init", "-q")
        _ku_git(space / name, "commit", "-q", "--allow-empty", "-m", "start")
        for worktree in worktrees:
            _ku_git(space / name, "worktree", "add", "-q", "--detach", worktree)
    (space / "team" / "orders" / "src").mkdir()
    for name in ("repo", "repo/.claude/worktrees/feat", "away/repo"):
        (space / name / ".ai").mkdir()
        (space / name / "apps" / "web" / ".ai").mkdir(parents=True)
    return space


@pytest.mark.parametrize(
    ("started", "run_from", "root"),
    [
        # the specs layout: the service is the project, not the specs repository beside it
        ("team", "team/orders", "team/orders"),
        ("team", "team/orders/src", "team/orders"),
        ("team", "team/team-project", "team/team-project"),
        ("team", "team/billing", "team/billing"),
        ("team/billing", "team/orders", "team/billing"),
        ("team", "away", "team"),
        # the parent layout: the team folder is the project of each service in it
        ("shop", "shop/orders", "shop"),
        (".", "away/shop-orders", "shop"),
        # a linked worktree inside the checkout is part of the checkout
        ("team", "team/orders/.claude/worktrees/feat", "team/orders"),
        ("repo", "repo/.claude/worktrees/feat", "repo"),
        (".", "repo/.claude/worktrees/feat", "repo"),
        # one anywhere else is the project when the session started above it, else its checkout is
        ("team", "team/orders-beside", "team/orders-beside"),
        ("team", "away/orders", "team/orders"),
        ("repo", "away/repo", "repo"),
        ("repo/.claude/worktrees", "repo/.claude/worktrees/feat", "repo/.claude/worktrees/feat"),
        # a project that is one folder of its repository never widens to the repository
        (
            "repo",
            "repo/.claude/worktrees/feat/apps/web",
            "repo/.claude/worktrees/feat/apps/web",
        ),
        ("repo", "away/repo/apps/web", "repo/apps/web"),
    ],
)
def test_the_reads_of_the_project_the_run_was_started_in_count_and_no_others(
    started, run_from, root, _ku_layouts, tmp_path, monkeypatch
):
    """The session reads the module README of the same name in every folder. Those of the folders
    below the root count, each once, and every other one is outside."""
    space, cwd = _ku_layouts, str(_ku_layouts / started)
    rows = [
        _ku_read(f"r{n}", space / name / "docs" / "README.md", cwd)
        for n, name in enumerate(_KU_LAYOUT_FOLDERS)
    ]
    store = _ku_write(tmp_path, cwd, rows)
    out = space / run_from / "out"
    assert _task_run(store, out, monkeypatch, "--self-check") == 0
    (written,) = space.rglob("out/aggregate.json")  # under the kit project of the run
    reads = _ku(json.loads(written.read_text(encoding="utf-8")))["homeReads"]["main"]
    shutil.rmtree(written.parent)
    folders = [space / name for name in _KU_LAYOUT_FOLDERS]
    own = [folder for folder in folders if folder.is_relative_to(space / root)]
    assert reads["root"] == ex.redact(str(space / root))
    assert (reads["readme"], reads["outsideRoot"]) == (len(own), len(rows) - len(own))


# One call each: (tool, a Read's path or a command, the skills it names). `{there}` is a folder
# outside the project; the session stands in the project.
_KU_SKILL_FILE_CASES = [
    ("Read", "skills/one-skill/SKILL.md", {"one-skill": 1}),
    ("Read", "{there}/skills/one-skill/SKILL.md", {"one-skill": 1}),
    ("Read", "skills/one-skill/references/more.md", {}),
    ("Read", "skills/one-skill/SKILL.md.orig", {}),
    ("Read", "skills/a skill/SKILL.md", {"_other": 1}),
    ("Bash", "cat skills/one/SKILL.md skills/two/SKILL.md", {"one": 1, "two": 1}),
    ("Bash", 'sed -n 1,9p "$ROOT/skills/one-skill/SKILL.md"', {"one-skill": 1}),
    ("Bash", "sed s/a/b/ skills/one-skill/SKILL.md", {}),
    ("Bash", "cd {there}/skills/one-skill && cat SKILL.md", {"one-skill": 1}),
    ("Bash", "cd skills/one-skill/references && cat ../SKILL.md", {"one-skill": 1}),
    ("Bash", 'cd "$X" && cat SKILL.md', {"_other": 1}),
    ("Bash", 'cat "$X/../SKILL.md"', {"_other": 1}),
    ("Bash", "for s in a b; do cat skills/$s/SKILL.md; done", {"_other": 1}),
    ("Bash", "grep -n x skills/one-skill/SKILL.md", {}),
    ("Bash", "echo 'cat skills/one-skill/SKILL.md'", {}),
    ("Bash", "git show HEAD:p/skills/one-skill/SKILL.md | head -9", {"one-skill": 1}),
    ("Bash", 'git -C {there} show "$REV:skills/one-skill/SKILL.md"', {"one-skill": 1}),
    ("Bash", "cd skills/one-skill && git show HEAD:./SKILL.md", {"one-skill": 1}),
    ("Bash", "git show HEAD:SKILL.md", {"_other": 1}),
    ("Bash", "git show HEAD -- skills/one-skill/SKILL.md", {}),
    ("Bash", "git log -p HEAD:skills/one-skill/SKILL.md", {}),
    ("Bash", "echo git show HEAD:skills/one-skill/SKILL.md", {}),
    ("PowerShell", "Get-Content skills\\one-skill\\SKILL.md", {"one-skill": 1}),
]


@pytest.mark.parametrize(("tool", "text", "named"), _KU_SKILL_FILE_CASES)
def test_each_read_of_a_skills_page_is_counted_under_the_skills_name(
    tool, text, named, tmp_path
):
    """A `Read`, a shell read and a `git show <revision>:<path>` of a SKILL.md count under the
    name of the folder that holds it, wherever the folder is; a name that cannot be told counts
    under `_other`; no other file, and no search, counts."""
    project, cwd = _ku_project(tmp_path)
    text = text.format(there=(tmp_path / "there").as_posix())
    main, sub = ex.new_use_tally(), ex.new_use_tally()
    ex.note_cwd(main, {"cwd": cwd})
    inp = {"file_path": text} if tool == "Read" else {"command": text}
    ex.tally_tool_use(main, tool, inp, {"cwd": cwd})
    reads = ex.knowledge_use(main, sub)["homeReads"]
    assert reads["main"]["skillFiles"] == named
    assert reads["subAgents"]["skillFiles"] == {}


def test_a_skill_followed_from_its_file_is_named_in_the_aggregate_and_the_digest(
    tmp_path, monkeypatch
):
    """No Skill call loads the skill: the main thread reads its page with `git show` and a helper
    with `Read`, and both the aggregate and the digest name it, with the reads of each thread. A
    session that reads no such page has no line for it."""
    project, cwd = _ku_project(tmp_path)
    page = tmp_path / "there" / "skills" / "one-skill" / "SKILL.md"
    show = "git show HEAD:skills/one-skill/SKILL.md"
    rows = [_ku_shell("g1", show, cwd), _ku_shell("g2", show, cwd)]
    store = _ku_write(tmp_path, cwd, rows, {"a": [_ku_read("s1", page, cwd)]})
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    assert agg["stats"]["skillsUsed"] == []
    reads = _ku(agg)["homeReads"]
    assert reads["main"]["skillFiles"] == {"one-skill": 2}
    assert reads["subAgents"]["skillFiles"] == {"one-skill": 1}
    section = _digest_section(_task_digest(out), "## Knowledge use")
    (line,) = [ln for ln in section.split("\n") if ln.startswith("- Skills whose")]
    assert "main thread `one-skill` 2; sub-agents `one-skill` 1" in line
    use = {"homeReads": {"main": {**reads["main"], "skillFiles": {}}, "subAgents": {}}}
    assert "SKILL.md" not in "\n".join(ex._knowledge_use_lines("## Knowledge use", use))


_KU_CHECK = "uv tool run python -B -E '/opt/x y/scripts/validate_flow_map.py' {doc}"


def test_reads_of_the_flow_documents_stand_beside_their_checks(tmp_path, monkeypatch):
    """A document that is checked at every change and read by nobody keeps nobody from a mistake:
    only the two counts side by side show it. Main thread and helpers are counted apart."""
    project, cwd = _ku_project(tmp_path)
    doc, other = "docs/flows/one-flow.md", "docs/other/one-flow.md"
    rows = [
        _ku_read("r1", project / doc, cwd),
        _ku_shell("r2", f"head -40 {doc}", cwd),
        _ku_read("n1", project / other, cwd),
        _ku_read("n2", project / "docs" / "flows" / "map.json", cwd),
        _ku_read("n3", tmp_path / "elsewhere" / doc, cwd),
        *(_ku_shell(f"c{i}", _KU_CHECK.format(doc=doc), cwd) for i in range(3)),
        _ku_shell("n4", "cat /opt/x/scripts/validate_flow_map.py", cwd),
        _ku_shell("n5", "git commit -m 'run validate_flow_map.py first'", cwd),
    ]
    helper = [_ku_read("s1", project / doc, cwd)]
    store = _ku_write(tmp_path, cwd, rows, {"a": helper})
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    reads = _ku(agg)["homeReads"]
    assert reads["main"]["flowDocs"] == {"reads": 2, "checks": 3}
    assert reads["subAgents"]["flowDocs"] == {"reads": 1, "checks": 0}
    section = _digest_section(_task_digest(out), "## Knowledge use")
    (line,) = [ln for ln in section.split("\n") if ln.startswith("- Flow documents")]
    assert "main thread read 2, checked 3; sub-agents read 1, checked 0" in line
    none = {"homeReads": {"main": {**reads["main"], "flowDocs": {"reads": 0, "checks": 0}}}}
    assert "Flow doc" not in "\n".join(ex._knowledge_use_lines("## Knowledge use", none))


@pytest.mark.parametrize(
    ("command", "checks"),
    [
        ("python {0} d.md", 1),
        ("python3.12 -B -X utf8 {0} d.md", 1),
        ("timeout 60 python {0} d.md && echo ok", 1),
        ("uv run {0} d.md", 1),
        ("./{0} d.md", 1),
        ("grep -n x {0}", 0),
        ("rg x {0}", 0),
        ("git add {0}", 0),
        ("git diff -- {0}", 0),
        ("ruff check {0}", 0),
        ("ls {0}", 0),
        ("cp {0} old.py", 0),
        ("F={0}", 0),
        ("python -m pytest {0}", 0),
        ("python build.py {0}", 0),
    ],
)
def test_only_a_command_that_runs_the_check_counts_as_one(tmp_path, command, checks):
    project, cwd = _ku_project(tmp_path)
    main, sub = ex.new_use_tally(), ex.new_use_tally()
    ex.note_cwd(main, {"cwd": cwd})
    text = command.format("s/validate_flow_map.py")
    ex.tally_tool_use(main, "Bash", {"command": text}, {"cwd": cwd})
    assert ex.knowledge_use(main, sub)["homeReads"]["main"]["flowDocs"]["checks"] == checks


# --- knowledge use: placed as text --------------------------------------------------------------
# Synthetic places, one per shape. The home directory is the one thing the counts ask of the
# machine that runs the extractor (`~` and the plugin cache are read from it), so each fixture sets
# it, and a fixture of one shape runs under a home of the other.
# The two homes are made up, a drive-letter one and a POSIX one, so no machine-specific path
# is in a fixture; every other place is built from them.
_KU_WIN_HOME = "C:\\Users\\Dev"
_KU_POSIX_HOME = "/home/dev"
_KU_WIN_ROOT = _KU_WIN_HOME + "\\Proj"
_KU_WIN_README = _KU_WIN_ROOT + "\\docs\\README.md"
_KU_WIN_ELSEWHERE = _KU_WIN_HOME + "\\Other"
_KU_WIN_PEER_HOME = _KU_WIN_HOME.replace("Dev", "Peer")
# The form Git Bash writes for a drive-letter path: /c/ and forward slashes.
_KU_GIT_BASH_ROOT = "/c" + _KU_WIN_ROOT[2:].replace("\\", "/")
_KU_GIT_BASH_ELSEWHERE = "/c" + _KU_WIN_ELSEWHERE[2:].replace("\\", "/")
_KU_POSIX_PEER_HOME = _KU_POSIX_HOME.replace("dev", "peer")
_KU_POSIX_ROOT = _KU_POSIX_HOME + "/proj"
_KU_POSIX_README = _KU_POSIX_ROOT + "/docs/README.md"
_KU_POSIX_ELSEWHERE = _KU_POSIX_HOME + "/other"
_KU_CACHED_SKILL = ".claude/plugins/cache/k/skills/y/SKILL.md"


def _ku_home_reads(tmp_path, monkeypatch, root, home, rows, helpers=None):
    """homeReads of one session whose transcript records `root` as its first cwd and then `rows`,
    counted on a machine whose home directory is `home`. Both are text: the run itself starts in
    a real temporary folder, and nothing exists at `root` or at `home`."""
    _ku_host_home(monkeypatch, home)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    store = _ku_write(tmp_path, root, rows, helpers)
    code, agg, _ = _ku_run(run_dir, store, monkeypatch)
    assert code == 0
    return _ku(agg)["homeReads"]


def _ku_seen(reads):
    """The counts of one thread that are not 0, a shell read's kind after `shell `."""
    seen = {k: reads[k] for k in ("readme", "skill", "rule", "outsideRoot") if reads[k]}
    seen.update({f"shell {k}": n for k, n in reads["shellReads"].items() if n})
    return seen


def _ku_call(tool, text, cwd, call_id="c1"):
    """One call: a Read of the path `text`, or the shell command `text` run by `tool`."""
    if tool == "Read":
        return _ku_read(call_id, text, cwd)
    return _ku_shell(call_id, text, cwd, tool)


def _ku_one_call(tmp_path, monkeypatch, root, home, tool, text, cwd=None):
    """What one call counts as on the main thread (_ku_seen), recorded in `cwd` (None: the
    root)."""
    row = _ku_call(tool, text, root if cwd is None else cwd)
    main = _ku_home_reads(tmp_path, monkeypatch, root, home, [row])["main"]
    assert (main["status"], main["toolCalls"]) == ("counted", 1), main
    return _ku_seen(main)


_KU_WINDOWS_CASES = [
    # (tool, path or command, the record's cwd or None for the root, what it counts as)
    pytest.param("Read", _KU_WIN_README, None, {"readme": 1}, id="drive-letter"),
    pytest.param(
        "Read",
        _KU_WIN_README.lower().replace("\\", "/"),
        None,
        {"readme": 1},
        id="lower-case-with-forward-slashes",
    ),
    pytest.param("Read", _KU_WIN_README.upper(), None, {"readme": 1}, id="upper-case"),
    pytest.param(
        "Read",
        _KU_GIT_BASH_ROOT + "/docs/README.md",
        None,
        {"readme": 1},
        id="git-bash",
    ),
    pytest.param(
        "Read", _KU_WIN_ROOT + "\\README.md", None, {}, id="the-roots-own-readme"
    ),
    pytest.param(
        "Read",
        _KU_WIN_ROOT + "\\plugins\\x\\skills\\y\\SKILL.md",
        None,
        {"skill": 1},
        id="skill-file",
    ),
    pytest.param(
        "Read",
        _KU_WIN_ROOT + "\\plugins\\x\\skills\\y\\references\\z.md",
        None,
        {"skill": 1},
        id="skill-reference",
    ),
    pytest.param(
        "Read",
        _KU_WIN_ROOT + "\\.claude\\rules\\area.md",
        None,
        {"rule": 1},
        id="rule-file",
    ),
    pytest.param(
        "Read",
        _KU_WIN_ROOT + "-old\\docs\\README.md",
        None,
        {"outsideRoot": 1},
        id="a-folder-whose-name-starts-with-the-roots",
    ),
    pytest.param(
        "Read", "D" + _KU_WIN_README[1:], None, {"outsideRoot": 1}, id="another-drive"
    ),
    pytest.param(
        "Read",
        _KU_WIN_ELSEWHERE + "\\notes.md",
        None,
        {},
        id="no-home-outside-the-root",
    ),
    pytest.param(
        "Read", "docs\\README.md", None, {"readme": 1}, id="relative-to-the-records-cwd"
    ),
    pytest.param(
        "Read",
        "docs\\README.md",
        _KU_WIN_ELSEWHERE,
        {"outsideRoot": 1},
        id="relative-to-a-cwd-outside-the-root",
    ),
    pytest.param(
        "Read",
        _KU_WIN_HOME + "\\" + _KU_CACHED_SKILL.replace("/", "\\"),
        None,
        {"skill": 1},
        id="skill-in-the-plugin-cache-of-the-host",
    ),
    pytest.param(
        "Read",
        _KU_WIN_PEER_HOME + "\\" + _KU_CACHED_SKILL.replace("/", "\\"),
        None,
        {"outsideRoot": 1},
        id="skill-in-the-plugin-cache-of-another-home",
    ),
    pytest.param(
        "Read",
        _KU_WIN_ELSEWHERE + "\\skills\\y\\SKILL.md",
        None,
        {"outsideRoot": 1},
        id="skill-outside-the-root-and-the-cache",
    ),
    pytest.param(
        "Bash",
        f"cat {_KU_GIT_BASH_ROOT}/docs/README.md",
        None,
        {"shell readme": 1},
        id="bash-git-bash",
    ),
    pytest.param(
        "Bash",
        "cat ../docs/README.md",
        (_KU_WIN_ROOT + "\\sub").lower(),
        {"shell readme": 1},
        id="bash-relative-to-a-lower-case-cwd-below-the-root",
    ),
    pytest.param(
        "Bash",
        f"cat '{_KU_WIN_README}'",
        None,
        {"shell readme": 1},
        id="bash-single-quoted-backslashes",
    ),
    pytest.param(
        "Bash",
        f'cat "{_KU_WIN_README}"',
        None,
        {"shell readme": 1},
        id="bash-double-quoted-backslashes",
    ),
    pytest.param(
        "Bash",
        f"cat {_KU_WIN_README}",
        None,
        {},
        id="bash-eats-unquoted-backslashes",
    ),
    pytest.param(
        "Bash",
        f"cat ~/{_KU_CACHED_SKILL}",
        None,
        {"shell skill": 1},
        id="bash-tilde-is-the-home-of-the-host",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_GIT_BASH_ELSEWHERE} && cat docs/README.md",
        None,
        {},
        id="bash-read-after-a-move-out-of-the-root",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_GIT_BASH_ROOT} && cat docs/README.md",
        _KU_WIN_ELSEWHERE,
        {"shell readme": 1},
        id="bash-read-after-a-move-into-the-root",
    ),
    pytest.param(
        "PowerShell",
        "Get-Content .\\docs\\README.md",
        None,
        {"shell readme": 1},
        id="powershell-relative",
    ),
    pytest.param(
        "PowerShell",
        f"Get-Content {_KU_WIN_README} -TotalCount 20",
        None,
        {"shell readme": 1},
        id="powershell-drive-letter",
    ),
    pytest.param(
        "PowerShell",
        'Get-Content "$env:USERPROFILE\\Proj\\docs\\README.md"',
        None,
        {},
        id="powershell-variable-is-not-placed",
    ),
    pytest.param(
        "PowerShell",
        f"Set-Location {_KU_WIN_ELSEWHERE}; Get-Content docs\\README.md",
        None,
        {},
        id="powershell-read-after-a-move-out-of-the-root",
    ),
    pytest.param(
        "PowerShell",
        f"Set-Location '{_KU_WIN_ROOT}'; Get-Content docs\\README.md",
        _KU_WIN_ELSEWHERE,
        {"shell readme": 1},
        id="powershell-read-after-a-move-into-the-root",
    ),
]


@pytest.mark.parametrize(("tool", "text", "cwd", "counted"), _KU_WINDOWS_CASES)
def test_a_windows_path_is_classified_by_its_text_on_any_machine(
    tool, text, cwd, counted, tmp_path, monkeypatch
):
    """Under a root recorded with a drive letter, a path counts by
    its text, whatever the separators, the case and the drive form (a letter and a colon, or the
    form Git Bash writes), and the plugin cache and `~` are the ones of the home given."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_WIN_ROOT, _KU_WIN_HOME, tool, text, cwd
    )
    assert seen == counted


_KU_POSIX_CASES = [
    pytest.param("Read", _KU_POSIX_README, None, {"readme": 1}, id="absolute"),
    pytest.param(
        "Read",
        _KU_POSIX_HOME + "/Proj/docs/README.md",
        None,
        {"outsideRoot": 1},
        id="another-case-is-another-folder",
    ),
    pytest.param(
        "Read",
        _KU_POSIX_ROOT + "-old/docs/README.md",
        None,
        {"outsideRoot": 1},
        id="a-folder-whose-name-starts-with-the-roots",
    ),
    pytest.param(
        "Read",
        _KU_POSIX_ROOT + "/sub/../docs/./README.md",
        None,
        {"readme": 1},
        id="dot-and-dot-dot",
    ),
    pytest.param(
        "Read", _KU_POSIX_ROOT + "/README.md", None, {}, id="the-roots-own-readme"
    ),
    pytest.param(
        "Read",
        f"{_KU_POSIX_HOME}/{_KU_CACHED_SKILL}",
        None,
        {"skill": 1},
        id="skill-in-the-plugin-cache-of-the-host",
    ),
    pytest.param(
        "Read",
        f"{_KU_POSIX_PEER_HOME}/{_KU_CACHED_SKILL}",
        None,
        {"outsideRoot": 1},
        id="skill-in-the-plugin-cache-of-another-home",
    ),
    pytest.param(
        "Bash",
        "cat ~/proj/docs/README.md",
        None,
        {"shell readme": 1},
        id="bash-tilde-is-the-home-of-the-host",
    ),
    pytest.param(
        "Bash",
        "cat README.md",
        _KU_POSIX_ROOT + "/docs",
        {"shell readme": 1},
        id="bash-relative-to-the-records-cwd-not-to-the-root",
    ),
    pytest.param("Bash", "cat README.md", None, {}, id="bash-the-roots-own-readme"),
    pytest.param(
        "Bash",
        "sed -n 1,9p docs/README.md",
        None,
        {"shell readme": 1},
        id="bash-sed-that-prints",
    ),
    pytest.param(
        "Bash",
        "sed -i s/a/b/ docs/README.md",
        None,
        {},
        id="bash-sed-that-edits-is-no-read",
    ),
    pytest.param(
        "Bash",
        "head -n 20 docs/README.md > /tmp/top.md",
        None,
        {"shell readme": 1},
        id="bash-option-value-and-redirect-are-no-homes",
    ),
    pytest.param(
        "Bash",
        "cat notes.md > docs/README.md",
        None,
        {},
        id="bash-a-redirect-target-is-written-not-read",
    ),
]


@pytest.mark.parametrize(("tool", "text", "cwd", "counted"), _KU_POSIX_CASES)
def test_a_posix_path_is_classified_by_its_text_on_any_machine(
    tool, text, cwd, counted, tmp_path, monkeypatch
):
    """Under a POSIX root a path counts by its text and case
    matters, and the plugin cache and `~` are the ones of the home given."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, tool, text, cwd
    )
    assert seen == counted


@pytest.mark.parametrize(
    "home", [_KU_WIN_PEER_HOME, _KU_POSIX_PEER_HOME], ids=["win", "posix"]
)
@pytest.mark.parametrize(
    ("root", "readme"),
    [
        pytest.param(_KU_WIN_ROOT, _KU_WIN_README, id="drive-letter-root"),
        pytest.param(_KU_WIN_ROOT.lower(), _KU_WIN_README, id="lower-case-root"),
        pytest.param(_KU_GIT_BASH_ROOT, _KU_WIN_README, id="git-bash-root"),
        pytest.param(
            "\\\\Server\\Share\\repo",
            "\\\\server\\share\\repo\\docs\\README.md",
            id="unc-root",
        ),
        pytest.param(_KU_POSIX_ROOT, _KU_POSIX_README, id="posix-root"),
        pytest.param("/w/proj", "/w/proj/docs/README.md", id="one-letter-first-folder"),
    ],
)
def test_the_root_is_placed_as_the_paths_are_and_the_host_home_decides_nothing_else(
    root, readme, home, tmp_path, monkeypatch
):
    """The root, each record's cwd and each path are placed by one
    rule, so a root written in one form holds a README written in another, and one transcript
    counts the same under a home directory of either shape when it reads nothing there."""
    rows = [_ku_read("r1", readme, root), _ku_shell("b1", "cat docs/README.md", root)]
    main = _ku_home_reads(tmp_path, monkeypatch, root, home, rows)["main"]
    assert _ku_seen(main) == {"readme": 1, "shell readme": 1}


def test_a_unc_share_of_another_name_is_outside_the_root(tmp_path, monkeypatch):
    """A UNC path compares without case and by every part: the same
    folders under another share are another place."""
    root = "\\\\Server\\Share\\repo"
    rows = [_ku_read("r1", "\\\\server\\other\\repo\\docs\\README.md", root)]
    main = _ku_home_reads(tmp_path, monkeypatch, root, _KU_WIN_HOME, rows)["main"]
    assert _ku_seen(main) == {"outsideRoot": 1}


def test_a_home_that_cannot_be_told_places_no_tilde_and_the_rest_still_counts(
    tmp_path, monkeypatch
):
    """The home directory is the one thing the counts ask of the
    machine that runs the extractor. When that machine cannot tell it, `~` places nothing and
    there is no plugin cache, so a skill read there counts as outside the root, and every other
    read still counts as its text says."""

    def no_home(cls):
        raise RuntimeError("Could not determine home directory.")

    # Replaced to prove that the guard bites: Path.home() raises so on a machine with no home.
    monkeypatch.setattr(ex.Path, "home", classmethod(no_home))
    rows = [
        _ku_read("r1", _KU_POSIX_README, _KU_POSIX_ROOT),
        _ku_read("r2", f"{_KU_POSIX_HOME}/{_KU_CACHED_SKILL}", _KU_POSIX_ROOT),
        _ku_shell("b1", "cat ~/proj/docs/README.md", _KU_POSIX_ROOT),
        _ku_shell("b2", "cat docs/README.md", _KU_POSIX_ROOT),
    ]
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    store = _ku_write(tmp_path, _KU_POSIX_ROOT, rows)
    code, agg, _ = _ku_run(run_dir, store, monkeypatch)
    assert code == 0
    main = _ku(agg)["homeReads"]["main"]
    assert (main["status"], main["toolCalls"]) == ("counted", 4), main
    assert _ku_seen(main) == {"readme": 1, "outsideRoot": 1, "shell readme": 1}


def test_the_project_root_is_the_first_cwd_recorded_and_no_later_one(
    tmp_path, monkeypatch
):
    """A later record made in another folder does not move the
    root, on the main thread or for a helper, which is measured against the main thread's root
    whatever cwd its own lines record."""
    rows = [_ku_read("r1", _KU_POSIX_README, _KU_POSIX_ELSEWHERE)]
    helper = [_ku_read("h1", _KU_POSIX_README, _KU_POSIX_ELSEWHERE)]
    reads = _ku_home_reads(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, rows, {"a": helper}
    )
    for thread in ("main", "subAgents"):
        assert reads[thread]["root"] == ex.redact(_KU_POSIX_ROOT), reads[thread]
        assert _ku_seen(reads[thread]) == {"readme": 1}, thread


# A shell read is placed where its command stands when the read runs: the record's cwd, then each
# move before it in the same command.
_KU_MOVE_CASES = [
    # (tool, command, the record's cwd or None for the root, shell reads of a README counted)
    pytest.param(
        "Bash", f"cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md", None, 0, id="cd-out"
    ),
    pytest.param(
        "Bash", "cd ../other && cat docs/README.md", None, 0, id="cd-out-relative"
    ),
    pytest.param("Bash", "cd .. && cat docs/README.md", None, 0, id="cd-up"),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ROOT} && cat docs/README.md",
        _KU_POSIX_ELSEWHERE,
        1,
        id="cd-into-the-root",
    ),
    pytest.param("Bash", "cd docs && cat README.md", None, 1, id="cd-below-the-root"),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE}; cd ../proj/docs; cat README.md",
        None,
        1,
        id="two-moves",
    ),
    pytest.param(
        "Bash", 'cd "$H" && cat docs/README.md', None, 0, id="cd-to-a-variable"
    ),
    pytest.param(
        "Bash",
        "cd $(git rev-parse --show-toplevel) && cat docs/README.md",
        None,
        0,
        id="cd-to-a-substitution",
    ),
    pytest.param(
        "Bash", "cd `pwd`/x && cat docs/README.md", None, 0, id="cd-to-a-backtick"
    ),
    pytest.param(
        "Bash",
        f'cd "$H" && cat {_KU_POSIX_README}',
        None,
        1,
        id="absolute-path-after-a-move-that-cannot-be-placed",
    ),
    pytest.param("Bash", "cd && cat docs/README.md", None, 0, id="cd-with-no-target"),
    pytest.param("Bash", "cd - && cat docs/README.md", None, 0, id="cd-back"),
    pytest.param("Bash", "cd ~ && cat proj/docs/README.md", None, 1, id="cd-home"),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} 2>/dev/null && cat docs/README.md",
        None,
        0,
        id="cd-with-a-redirect",
    ),
    pytest.param(
        "Bash",
        f"pushd {_KU_POSIX_ELSEWHERE} && cat docs/README.md; popd; cat docs/README.md",
        None,
        1,
        id="pushd-then-popd",
    ),
    pytest.param(
        "Bash",
        f"(cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md); cat docs/README.md",
        None,
        1,
        id="a-move-in-a-subshell-ends-with-it",
    ),
    pytest.param(
        "Bash",
        f"cat docs/README.md && cd {_KU_POSIX_ELSEWHERE}",
        None,
        1,
        id="read-before-the-move",
    ),
    pytest.param(
        "Bash",
        f"echo 'cd {_KU_POSIX_ELSEWHERE}' && cat docs/README.md",
        None,
        1,
        id="a-quoted-cd-is-no-move",
    ),
    pytest.param(
        "Bash",
        f"git -C {_KU_POSIX_ELSEWHERE} status && cat docs/README.md",
        None,
        1,
        id="git-with-its-own-directory-moves-no-shell",
    ),
    pytest.param(
        "PowerShell",
        f"Set-Location {_KU_POSIX_ELSEWHERE}; Get-Content docs/README.md",
        None,
        0,
        id="set-location",
    ),
    pytest.param(
        "PowerShell",
        f"Set-Location -Path {_KU_POSIX_ELSEWHERE}; Get-Content docs/README.md",
        None,
        0,
        id="set-location-with-its-parameter-named",
    ),
    pytest.param(
        "PowerShell",
        f"Push-Location {_KU_POSIX_ELSEWHERE}; Get-Content docs/README.md; "
        "Pop-Location; Get-Content docs/README.md",
        None,
        1,
        id="push-location-then-pop-location",
    ),
    pytest.param(
        "PowerShell",
        f"(Set-Location {_KU_POSIX_ELSEWHERE}); Get-Content docs/README.md",
        None,
        0,
        id="powershell-parentheses-are-no-subshell",
    ),
    pytest.param(
        "PowerShell",
        f"chdir {_KU_POSIX_ELSEWHERE}; type docs/README.md",
        None,
        0,
        id="chdir",
    ),
]


@pytest.mark.parametrize(("tool", "command", "cwd", "readmes"), _KU_MOVE_CASES)
def test_a_shell_read_after_a_move_is_placed_against_the_moves_target(
    tool, command, cwd, readmes, tmp_path, monkeypatch
):
    """A read after `cd`, `pushd`, `Set-Location` or
    `Push-Location` in the same command names a file where the move leads: outside the root it is
    no home read, a move into the root keeps it one, and after a target that is not plain text a
    relative path is not placed and not counted."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, tool, command, cwd
    )
    assert seen == ({"shell readme": readmes} if readmes else {})


def test_a_move_ends_with_its_command_and_the_next_call_starts_at_its_own_cwd(
    tmp_path, monkeypatch
):
    """A move is followed inside one command only. The next call
    is placed by the cwd its own record carries, which is where the harness says the shell
    stands."""
    rows = [
        _ku_shell("b1", f"cd {_KU_POSIX_ELSEWHERE}", _KU_POSIX_ROOT),
        _ku_shell("b2", "cat docs/README.md", _KU_POSIX_ELSEWHERE),
        _ku_shell("b3", f"cd {_KU_POSIX_ELSEWHERE}", _KU_POSIX_ROOT),
        _ku_shell("b4", "cat docs/README.md", _KU_POSIX_ROOT),
    ]
    main = _ku_home_reads(tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, rows)[
        "main"
    ]
    assert main["shellReads"] == {"readme": 1, "skill": 0, "rule": 0}


# A read verb counts as the first word of a command, outside quotes. Each quoted text below holds
# a separator and then a read of a README inside the root, which counts only where a shell would
# run it.
_KU_QUOTE_CASES = [
    # (tool, command, shell reads of a README counted)
    pytest.param(
        "Bash",
        'echo "next (cat docs/README.md)"',
        0,
        id="bash-parenthesis-in-double-quotes",
    ),
    pytest.param(
        "Bash",
        'grep -n -E "head|cat docs/README.md" notes.md',
        0,
        id="bash-alternation-in-double-quotes",
    ),
    pytest.param(
        "Bash",
        "grep -n 'x;cat docs/README.md' notes.md",
        0,
        id="bash-semicolon-in-single-quotes",
    ),
    pytest.param(
        "Bash",
        'echo "a \\"; cat docs/README.md"',
        0,
        id="bash-escaped-quote-in-double-quotes",
    ),
    pytest.param(
        "Bash",
        "echo it\\'s; cat docs/README.md",
        1,
        id="bash-escaped-quote-outside-quotes-opens-none",
    ),
    pytest.param(
        "Bash",
        "echo $'it\\'s; cat docs/README.md'",
        0,
        id="bash-escaped-quote-in-dollar-quotes",
    ),
    pytest.param("Bash", "echo ok # ; cat docs/README.md", 0, id="bash-comment"),
    pytest.param(
        "Bash",
        "# don't skip the next line\ncat docs/README.md",
        1,
        id="bash-apostrophe-in-a-comment-opens-no-quote",
    ),
    pytest.param(
        "Bash",
        'echo "n=$(grep -c "a|cat docs/README.md" f)"',
        0,
        id="bash-quotes-inside-a-substitution-inside-quotes",
    ),
    pytest.param(
        "Bash",
        'echo "$(cat docs/README.md)"',
        1,
        id="bash-substitution-inside-double-quotes-is-run",
    ),
    pytest.param(
        "Bash",
        'echo "`cat docs/README.md`"',
        1,
        id="bash-backticks-inside-double-quotes-are-run",
    ),
    pytest.param("Bash", 'cat "docs/README.md"', 1, id="bash-quoted-path"),
    pytest.param("Bash", "cat docs/'README'.md", 1, id="bash-quotes-inside-a-word"),
    pytest.param(
        "Bash",
        "git log --format='%h|%s' | head -3; cat docs/README.md",
        1,
        id="bash-read-after-a-quoted-separator",
    ),
    pytest.param(
        "Bash",
        "cat docs/README.md \\\n  | head -5",
        1,
        id="bash-continued-line",
    ),
    pytest.param(
        "PowerShell",
        "Select-String -Pattern 'a|Get-Content docs/README.md' notes.md",
        0,
        id="powershell-alternation-in-single-quotes",
    ),
    pytest.param(
        "PowerShell",
        'Write-Output "say `"; Get-Content docs/README.md"',
        0,
        id="powershell-backtick-escaped-quote-in-double-quotes",
    ),
    pytest.param(
        "PowerShell",
        "Write-Output 'it''s; Get-Content docs/README.md'",
        0,
        id="powershell-doubled-quote-in-single-quotes",
    ),
    pytest.param(
        "PowerShell",
        'Write-Output "a ""b""; Get-Content docs/README.md"',
        0,
        id="powershell-doubled-quote-in-double-quotes",
    ),
    pytest.param(
        "PowerShell",
        "# don't skip the next line\nGet-Content docs/README.md",
        1,
        id="powershell-apostrophe-in-a-comment-opens-no-quote",
    ),
    pytest.param(
        "PowerShell",
        'Write-Output "$(Get-Content docs/README.md)"',
        1,
        id="powershell-subexpression-inside-double-quotes-is-run",
    ),
    pytest.param(
        "PowerShell", "Get-Content 'docs/README.md'", 1, id="powershell-quoted-path"
    ),
    pytest.param(
        "PowerShell",
        "Get-Content docs/README.md `\n  | Select-Object -First 5",
        1,
        id="powershell-continued-line",
    ),
    pytest.param(
        "Bash",
        "if cat docs/README.md > /dev/null; then echo ok; fi",
        1,
        id="bash-a-read-after-if",
    ),
    pytest.param(
        "Bash", "{ cat docs/README.md; }", 1, id="bash-a-read-in-a-brace-group"
    ),
    pytest.param(
        "Bash",
        "for f in a b; do cat docs/README.md; done",
        1,
        id="bash-a-read-after-do",
    ),
    pytest.param("Bash", "time cat docs/README.md", 1, id="bash-a-read-after-time"),
    pytest.param("Bash", "! cat docs/README.md", 1, id="bash-a-read-after-a-bang"),
    pytest.param(
        "Bash",
        "echo if cat docs/README.md",
        0,
        id="bash-a-lead-word-that-is-an-argument-starts-nothing",
    ),
    pytest.param(
        "Bash",
        "echo ${x:-a;cat docs/README.md }",
        0,
        id="bash-a-separator-inside-a-parameter-expansion",
    ),
    pytest.param(
        "PowerShell",
        "1..2 | ForEach-Object { Get-Content docs/README.md }",
        1,
        id="powershell-a-read-in-a-script-block",
    ),
    pytest.param(
        "PowerShell",
        "if (Test-Path docs) { Get-Content docs/README.md }",
        1,
        id="powershell-a-read-after-if",
    ),
]


@pytest.mark.parametrize(("tool", "command", "readmes"), _KU_QUOTE_CASES)
def test_a_read_verb_counts_only_at_a_command_position_outside_quotes(
    tool, command, readmes, tmp_path, monkeypatch
):
    """A separator inside quoted text starts no command, in Bash
    ('...', "..." with backslash escapes) and in PowerShell ('...', "..." with backtick escapes),
    so a read verb that only a search pattern or a message mentions is no shell read; a command
    substitution is run even inside double quotes, and a read in it counts."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, tool, command
    )
    assert seen == ({"shell readme": readmes} if readmes else {})


# The body of a heredoc or of a PowerShell here-string is data: no read and no move is taken from
# it, and it hides none of the commands around it.
_KU_BODY_CASES = [
    pytest.param(
        "Bash",
        "cat > notes.md <<'EOF'\ncat docs/README.md\nEOF",
        0,
        id="a-read-in-a-heredoc-body",
    ),
    pytest.param(
        "Bash",
        "cat > notes.md <<'EOF'\nnote\nEOF\ncat docs/README.md",
        1,
        id="a-read-after-a-heredoc",
    ),
    pytest.param(
        "Bash",
        f"cat > notes.md <<EOF\ncd {_KU_POSIX_ELSEWHERE}\nEOF\ncat docs/README.md",
        1,
        id="a-cd-in-a-heredoc-body-is-no-move",
    ),
    pytest.param(
        "Bash",
        'grep -n "<<EOF" build.sh\ncat docs/README.md',
        1,
        id="a-quoted-heredoc-mark-opens-no-body",
    ),
    pytest.param(
        "Bash",
        "echo $((1 << n))\ncat docs/README.md",
        1,
        id="an-arithmetic-shift-opens-no-body",
    ),
    pytest.param(
        "Bash",
        "cat > a.bat <<'EOF'\ncd ..\\\nEOF\ncat docs/README.md",
        1,
        id="a-body-line-that-ends-in-a-backslash",
    ),
    pytest.param(
        "Bash",
        "cat <<'A' > a.txt; cat <<'B' > b.txt\none\nA\ncat docs/README.md\nB\n"
        "cat docs/README.md",
        1,
        id="two-heredocs-opened-on-one-line",
    ),
    pytest.param(
        "Bash",
        "git commit -m \"$(cat <<'EOF'\ncat docs/README.md\nEOF\n)\" -- a.py && "
        "cat docs/README.md",
        1,
        id="a-heredoc-inside-a-quoted-substitution",
    ),
    pytest.param(
        "PowerShell",
        "$m = @'\nGet-Content docs/README.md\n'@",
        0,
        id="a-read-in-a-here-string-body",
    ),
    pytest.param(
        "PowerShell",
        "$m = @'\nnote\n'@; Get-Content docs/README.md",
        1,
        id="a-read-after-the-mark-that-closes-a-here-string",
    ),
    pytest.param(
        "PowerShell",
        "$m = @'\ndocs: rename `foo`\n'@\nGet-Content docs/README.md",
        1,
        id="a-here-string-body-line-that-ends-in-a-backtick",
    ),
    pytest.param(
        "PowerShell",
        '$m = @"\nit\'s a note\n"@\nGet-Content docs/README.md',
        1,
        id="an-apostrophe-in-a-here-string-body-opens-no-quote",
    ),
    pytest.param(
        "PowerShell",
        '$m = @"\n\'@ does not close it\n"@\nGet-Content docs/README.md',
        1,
        id="a-here-string-closes-only-on-its-own-mark",
    ),
    pytest.param(
        "PowerShell",
        "$m = @'\nit's done\n'@\nGet-Content docs/README.md",
        1,
        id="an-apostrophe-in-a-single-quoted-here-string-body-opens-no-quote",
    ),
    pytest.param(
        "PowerShell",
        "git commit -F - @'\nfix: don't; Get-Content docs/README.md\n'@",
        0,
        id="a-read-after-an-apostrophe-in-a-here-string-body-is-data",
    ),
]


@pytest.mark.parametrize(("tool", "command", "readmes"), _KU_BODY_CASES)
def test_a_heredoc_or_here_string_body_is_data_and_hides_no_command_around_it(
    tool, command, readmes, tmp_path, monkeypatch
):
    """The lines between `<<WORD` and WORD, or between `@'` and
    `'@`, are left out; a `<<` in quoted text or in arithmetic opens no body, a body line that
    ends in the shell's continuation mark does not swallow the closing line, and the command text
    after a here-string's closing mark is read."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, tool, command
    )
    assert seen == ({"shell readme": readmes} if readmes else {})


def test_a_command_that_cannot_be_paired_never_fails_the_run_or_hides_the_next_call(
    tmp_path, monkeypatch
):
    """A command whose quote, substitution, heredoc or here-string
    never closes, or that nests or moves thousands of times, changes no exit code: the run goes
    on, nothing after the open mark is taken for a command, a place nested deeper than any real
    folder is not placed, and the next call is counted. Each command starts with a read of a file
    that is no home, because a command that names no read verb is not split at all."""
    bash = [
        'echo "never closed; cat docs/README.md',
        "echo 'never closed; cat docs/README.md",
        "echo $'never closed; cat docs/README.md",
        "cat > notes.md <<EOF\nnever closed\ncat docs/README.md",
        "x=$(echo ${y:-$((1 + (2",
        "echo `date",
        "echo ${never closed",
        "$(" * 3000,
        "(" * 3000,
        ")" * 50 + "; fi; done; esac; }",
        "cd x; " * 3000 + "cat docs/README.md",
        "echo \\",
    ]
    powershell = [
        'Write-Output "never closed; Get-Content docs/README.md',
        "Write-Output 'never closed; Get-Content docs/README.md",
        "$m = @'\nnever closed\nGet-Content docs/README.md",
        "<# never closed; Get-Content docs/README.md",
        "$(" * 3000,
        "Set-Location x; " * 3000 + "Get-Content docs/README.md",
        "Write-Output `",
    ]
    rows = [
        _ku_shell(f"b{n}", f"cat notes.md; {text}", _KU_POSIX_ROOT)
        for n, text in enumerate(bash)
    ]
    rows += [
        _ku_shell(
            f"p{n}", f"Get-Content notes.md; {text}", _KU_POSIX_ROOT, "PowerShell"
        )
        for n, text in enumerate(powershell)
    ]
    rows.append(_ku_shell("last", "cat docs/README.md", _KU_POSIX_ROOT))
    main = _ku_home_reads(tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, rows)[
        "main"
    ]
    assert main["status"] == "counted"
    assert main["toolCalls"] == len(bash) + len(powershell) + 1
    assert main["shellReads"] == {"readme": 1, "skill": 0, "rule": 0}


def test_a_count_that_cannot_be_made_reads_not_counted_and_the_session_stays_measured(
    tmp_path, monkeypatch
):
    """The counts are report-only, so an error inside them costs the
    session nothing else: the run exits 0 and the session is in the aggregate, with its home reads
    not counted and the error's name as the reason, in the aggregate and in the digest, where no
    number stands beside it."""

    def broken(tool, command):
        raise RuntimeError("a planted failure")

    # Replaced to prove that the guard bites: no command is known to make the scan raise.
    monkeypatch.setattr(ex, "_shell_commands", broken)
    project, cwd = _ku_project(tmp_path)
    rows = [
        _ku_read("r1", project / "docs" / "README.md", cwd),
        _ku_shell("b1", "cat docs/README.md", cwd),
    ]
    helper = [_ku_read("h1", project / "docs" / "README.md", cwd)]
    store = _ku_write(tmp_path, cwd, rows, {"a": helper})
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    for thread, calls in (("main", 2), ("subAgents", 1)):
        reads = _ku(agg)["homeReads"][thread]
        assert reads["status"] == "not-counted", reads
        assert reads["reason"] == "could not be counted (RuntimeError)"
        kinds = sorted(_KU_THREAD_KEYS - {"status", "reason", "toolCalls"})
        assert [reads[k] for k in kinds] == [None] * len(kinds), reads
        assert reads["toolCalls"] == calls
    section = _digest_section(_task_digest(out), "## Knowledge use")
    counts = [ln for ln in section.split("\n") if ln.startswith("- ")]
    assert len(counts) == 2, section
    for line in counts:
        assert "not counted: could not be counted (RuntimeError)" in line, line
        assert not re.search(r"\d", line), line


# --- knowledge use: a root that holds a shell character ------------------------------------------
# `$`, `%` and a backtick are legal in a folder name. A recorded root, a record's cwd, a Read's
# file_path and the host's plugin cache are the harness's text, never the shell's, so each is placed
# as written; only a word of a shell command that holds one is not placed, because the shell may
# put something else in its place when it runs the command. The places are built from the made-up
# homes above.
_KU_DOLLAR_HOME = _KU_POSIX_HOME.replace("dev", "$dev")
_KU_ODD_ROOT_CASES = [
    # (the root, the home of the machine that runs the extractor, the separator the root uses)
    pytest.param(
        _KU_WIN_HOME + "\\100%\\Proj",
        _KU_WIN_HOME,
        "\\",
        id="percent-in-a-windows-root",
    ),
    pytest.param(
        _KU_POSIX_HOME + "/$work/proj", _KU_POSIX_HOME, "/", id="dollar-in-a-posix-root"
    ),
    pytest.param(
        _KU_DOLLAR_HOME + "/proj",
        _KU_DOLLAR_HOME,
        "/",
        id="dollar-in-the-home-and-the-root",
    ),
    pytest.param(
        _KU_POSIX_HOME + "/a`b/proj", _KU_POSIX_HOME, "/", id="backtick-in-a-posix-root"
    ),
]


@pytest.mark.parametrize(("root", "home", "sep"), _KU_ODD_ROOT_CASES)
def test_a_root_or_home_that_holds_a_shell_character_is_placed_as_written(
    root, home, sep, tmp_path, monkeypatch
):
    """A root, a cwd, a Read's file_path or a plugin
    cache whose folder name holds `$`, `%` or a backtick is placed as written, so the root is
    counted and never reads "no project root", and the home reads under it and in the cache count,
    by Read and by shell. Shell text that holds a variable is still not placed: a variable in a
    read path, and a move to a variable, after which a relative read is not counted."""
    docs = root + sep + "docs"
    rows = [
        _ku_read("r1", docs + sep + "README.md", root),
        _ku_read("r2", "README.md", docs),
        _ku_read("r3", home + sep + _KU_CACHED_SKILL.replace("/", sep), root),
        _ku_shell("b1", "cat README.md", docs),
        _ku_shell("b2", f"cat ~/{_KU_CACHED_SKILL}", root),
        _ku_shell("b3", 'cat "$R/docs/README.md"', root),
        _ku_shell("b4", 'cd "$D" && cat README.md', docs),
    ]
    main = _ku_home_reads(tmp_path, monkeypatch, root, home, rows)["main"]
    assert (main["status"], main["reason"], main["toolCalls"]) == ("counted", None, 7)
    assert main["root"] == ex.redact(root)
    expected = {"readme": 2, "skill": 1, "shell readme": 1, "shell skill": 1}
    assert _ku_seen(main) == expected


# --- knowledge use: each number of a digest line in its own place -------------------------------
# Each kind is read a different number of times on each thread, no kind the same number of times
# on both, and the two threads make a different number of tool calls, so a count printed in
# another's place, or the other thread's, cannot match.
_KU_EACH_KIND = {
    "main": {
        "readme": 1,
        "skill": 2,
        "rule": 3,
        "outsideRoot": 4,
        "shell readme": 5,
        "shell skill": 6,
        "shell rule": 7,
    },
    "subAgents": {
        "readme": 2,
        "skill": 3,
        "rule": 4,
        "outsideRoot": 5,
        "shell readme": 6,
        "shell skill": 7,
        "shell rule": 8,
    },
}


def _ku_rows_of_each_kind(project, elsewhere, cwd, times):
    """Rows that make each count of one thread (_ku_seen's keys) `times[count]`: Read calls of a
    module README, a skill file, a rule file and another repository's README, and `cat` of the
    first three."""
    reads = {
        "readme": project / "docs" / "README.md",
        "skill": project / "plugins" / "x" / "skills" / "y" / "SKILL.md",
        "rule": project / ".claude" / "rules" / "area.md",
        "outsideRoot": elsewhere / "repo" / "README.md",
    }
    shell = {
        "shell readme": "docs/README.md",
        "shell skill": "plugins/x/skills/y/SKILL.md",
        "shell rule": ".claude/rules/area.md",
    }
    calls = [(_ku_read, p) for c, p in reads.items() for _ in range(times[c])]
    calls += [
        (_ku_shell, f"cat {p}") for c, p in shell.items() for _ in range(times[c])
    ]
    return [make(f"k{n}", text, cwd) for n, (make, text) in enumerate(calls)]


def _ku_each_kind_digest(tmp_path, monkeypatch):
    """homeReads of a session whose threads read each kind as _KU_EACH_KIND says, checked against
    it, and the Home reads lines of its digest by the thread they name."""
    project, cwd = _ku_project(tmp_path)
    elsewhere = tmp_path / "other"
    main = _ku_rows_of_each_kind(project, elsewhere, cwd, _KU_EACH_KIND["main"])
    helper = _ku_rows_of_each_kind(project, elsewhere, cwd, _KU_EACH_KIND["subAgents"])
    store = _ku_write(tmp_path, cwd, main, {"a": helper})
    code, agg, out = _ku_run(project, store, monkeypatch, *_KU_DIGEST)
    assert code == 0
    homes = _ku(agg)["homeReads"]
    for thread, times in _KU_EACH_KIND.items():
        assert _ku_seen(homes[thread]) == times, thread
        assert homes[thread]["toolCalls"] == sum(times.values()), thread
    assert homes["main"]["toolCalls"] != homes["subAgents"]["toolCalls"]
    lines = {}
    for line in _digest_section(_task_digest(out), "## Knowledge use").split("\n"):
        head, found, _ = line.partition(":")
        if found and head.startswith("- Home reads, "):
            lines[head.removeprefix("- Home reads, ")] = line
    return homes, lines


def _ku_assert_printed(line, reads):
    """One Home reads line of a digest prints the counts of `reads` (one thread of homeReads):
    each Read count and each shell count after the name of its kind, on its own side of the words
    `shell reads`, and no number that is not one of the thread's counts."""
    before, found, after = line.partition("shell reads")
    assert found, line
    printed = {}
    for prefix, text in (("", before), ("shell ", after)):
        for kind, number in re.findall(r"\b(README|skill|rule) (\d+)", text):
            printed[prefix + kind.casefold()] = int(number)
    shell = reads["shellReads"]
    expected = {kind: reads[kind] for kind in _KU_HOME_KINDS}
    expected.update({f"shell {kind}": shell[kind] for kind in _KU_HOME_KINDS})
    assert printed == expected, line
    counts = [reads[key] for key in (*_KU_HOME_KINDS, "outsideRoot", "toolCalls")]
    numbers = sorted(int(n) for n in re.findall(r"\d+", line))
    assert numbers == sorted([*counts, *shell.values()]), line


def test_the_digest_prints_a_read_count_and_a_shell_count_each_in_its_own_place(
    tmp_path, monkeypatch
):
    """The main thread's line of the digest prints each count
    of homeReads after the name of its kind, a Read count before the shell reads and a shell count
    after them, so a Read count is never printed as the shell count of its kind, or the reverse."""
    homes, lines = _ku_each_kind_digest(tmp_path, monkeypatch)
    _ku_assert_printed(lines["main thread"], homes["main"])


def test_the_digest_prints_the_sub_agents_counts_on_their_line_and_not_the_main_threads(
    tmp_path, monkeypatch
):
    """The sub-agents' line prints the sub-agents' counts,
    which differ from the main thread's in every kind and in the tool calls, so the main thread's
    never stand in for them."""
    homes, lines = _ku_each_kind_digest(tmp_path, monkeypatch)
    _ku_assert_printed(lines["sub-agents"], homes["subAgents"])


# --- knowledge use: the edges of each kind and each read verb ------------------------------------
# The plugin cache is ~/.claude/plugins and not all of ~/.claude, so a skill under ~/.claude/skills
# is outside the root and no home read; a rule file is a file under .claude/rules/ and not under
# any rules/ folder; and each read verb reads in the shell that has it: Get-Content and its short
# names `gc` and `type` are PowerShell's, and Bash's `type` says what a name is and reads no file.
# Beside each edge stands the case on its other side.
_KU_EDGE_CASES = [
    # (tool, path or command, what it counts as)
    pytest.param(
        "Read",
        f"{_KU_POSIX_HOME}/.claude/skills/y/SKILL.md",
        {"outsideRoot": 1},
        id="a-personal-skill-is-outside-the-plugin-cache",
    ),
    pytest.param(
        "Bash",
        "cat ~/.claude/skills/y/SKILL.md",
        {},
        id="a-shell-read-of-a-personal-skill-is-no-home-read",
    ),
    pytest.param(
        "Bash",
        f"cat ~/{_KU_CACHED_SKILL}",
        {"shell skill": 1},
        id="a-shell-read-of-a-skill-in-the-plugin-cache-is-one",
    ),
    pytest.param(
        "Read",
        f"{_KU_POSIX_ROOT}/docs/rules/area.md",
        {},
        id="a-rules-folder-outside-dot-claude-holds-no-rule-file",
    ),
    pytest.param(
        "Bash",
        "cat docs/rules/area.md",
        {},
        id="a-shell-read-under-a-rules-folder-outside-dot-claude-is-none",
    ),
    pytest.param(
        "Read",
        f"{_KU_POSIX_ROOT}/.claude/rules/area.md",
        {"rule": 1},
        id="a-file-under-dot-claude-rules-is-a-rule-file",
    ),
    pytest.param("Bash", "cat docs/README.md", {"shell readme": 1}, id="bash-cat"),
    pytest.param(
        "Bash", "head -n 5 docs/README.md", {"shell readme": 1}, id="bash-head"
    ),
    pytest.param(
        "Bash", "tail -n 5 docs/README.md", {"shell readme": 1}, id="bash-tail"
    ),
    pytest.param(
        "Bash", "sed -n 1,5p docs/README.md", {"shell readme": 1}, id="bash-sed-n"
    ),
    pytest.param("Bash", "less docs/README.md", {"shell readme": 1}, id="bash-less"),
    pytest.param("Bash", "more docs/README.md", {"shell readme": 1}, id="bash-more"),
    pytest.param(
        "Bash",
        "type docs/README.md",
        {},
        id="bash-type-names-a-command-and-reads-nothing",
    ),
    pytest.param(
        "Bash", "Get-Content docs/README.md", {}, id="bash-has-no-get-content"
    ),
    pytest.param("Bash", "gc docs/README.md", {}, id="bash-has-no-gc"),
    pytest.param(
        "PowerShell",
        "Get-Content docs/README.md",
        {"shell readme": 1},
        id="powershell-get-content",
    ),
    pytest.param(
        "PowerShell", "gc docs/README.md", {"shell readme": 1}, id="powershell-gc"
    ),
    pytest.param(
        "PowerShell",
        "GC docs/README.md",
        {"shell readme": 1},
        id="powershell-gc-in-capitals",
    ),
    pytest.param(
        "PowerShell", "cat docs/README.md", {"shell readme": 1}, id="powershell-cat"
    ),
    pytest.param(
        "PowerShell", "type docs/README.md", {"shell readme": 1}, id="powershell-type"
    ),
    pytest.param(
        "PowerShell", "more docs/README.md", {"shell readme": 1}, id="powershell-more"
    ),
]


@pytest.mark.parametrize(("tool", "text", "counted"), _KU_EDGE_CASES)
def test_the_edges_of_each_home_kind_and_each_read_verb(
    tool, text, counted, tmp_path, monkeypatch
):
    """What the plugin cache and a rule file take in,
    and what they leave out, and a read through each read verb counts in the shell that has the
    verb and in no other."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, tool, text
    )
    assert seen == counted


# --- knowledge use: shapes the real shells settle -------------------------------------------------
# Each count below is what the real shell read when it ran the same shape over a real folder tree
# (Git Bash 5.3 and Windows PowerShell 5.1, 2026-12-03). The cases are (tool, command, the record's
# cwd or None for the root, shell reads of a README counted).
#
# A move that is not the first word: Bash's `builtin` and `command` run the move they name, and so
# does an assignment before it; `command -v` only names it. `sl` and Set-Location are PowerShell's.
_KU_WRAPPED_MOVE_CASES = [
    pytest.param(
        "Bash",
        f"builtin cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        0,
        id="builtin-cd-moves",
    ),
    pytest.param(
        "Bash",
        f"command cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        0,
        id="command-cd-moves",
    ),
    pytest.param(
        "Bash",
        f"command -p cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        0,
        id="command-with-an-option-cd-moves",
    ),
    pytest.param(
        "Bash",
        f"command -- cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        0,
        id="command-after-two-dashes-cd-moves",
    ),
    pytest.param(
        "Bash",
        f"builtin command cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        0,
        id="builtin-then-command-cd-moves",
    ),
    pytest.param(
        "Bash",
        f"command -v cd {_KU_POSIX_ELSEWHERE}; cat docs/README.md",
        None,
        1,
        id="command-v-only-names-the-move",
    ),
    pytest.param(
        "Bash",
        f"command -pv cd {_KU_POSIX_ELSEWHERE}; cat docs/README.md",
        None,
        1,
        id="command-v-among-its-options-only-names-the-move",
    ),
    pytest.param(
        "Bash",
        f"builtin pushd {_KU_POSIX_ELSEWHERE}; cat docs/README.md; builtin popd; "
        "cat docs/README.md",
        None,
        1,
        id="builtin-pushd-and-popd",
    ),
    pytest.param(
        "Bash", "builtin cat docs/README.md", None, 0, id="builtin-runs-no-read-verb"
    ),
    pytest.param(
        "Bash",
        f"X=1 cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        0,
        id="an-assignment-before-cd-moves",
    ),
    pytest.param(
        "Bash",
        f"sl {_KU_POSIX_ROOT}; cat docs/README.md",
        _KU_POSIX_ELSEWHERE,
        0,
        id="bash-has-no-sl",
    ),
    pytest.param(
        "Bash",
        f"Set-Location {_KU_POSIX_ROOT}; cat docs/README.md",
        _KU_POSIX_ELSEWHERE,
        0,
        id="bash-has-no-set-location",
    ),
]
# Bash runs each command of a pipeline of two or more in a subshell, a compound command
# (`{ ...; }`, `if`, a loop, `case`) included, and a list it sends to the background too, so a move
# inside one ends with it. `||`, `>|` and the `|` between the patterns of a `case` are no pipe.
_KU_PIPELINE_CASES = [
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} | cat docs/README.md",
        None,
        1,
        id="cd-in-a-pipeline-moves-nothing",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ROOT} | cat docs/README.md",
        _KU_POSIX_ELSEWHERE,
        0,
        id="cd-into-the-root-in-a-pipeline-moves-nothing",
    ),
    pytest.param(
        "Bash",
        f"true | cd {_KU_POSIX_ELSEWHERE} | true; cat docs/README.md",
        None,
        1,
        id="cd-in-the-middle-of-a-pipeline-moves-nothing",
    ),
    pytest.param(
        "Bash",
        f"cat notes.md | cd {_KU_POSIX_ELSEWHERE}; cat docs/README.md",
        None,
        1,
        id="cd-as-the-last-command-of-a-pipeline-moves-nothing",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} |& cat docs/README.md",
        None,
        1,
        id="a-pipe-that-carries-errors-too",
    ),
    pytest.param(
        "Bash",
        f"cat notes.md |\ncd {_KU_POSIX_ELSEWHERE}\ncat docs/README.md",
        None,
        1,
        id="a-pipeline-continued-on-the-next-line",
    ),
    pytest.param(
        "Bash",
        f"cat notes.md | # note\ncd {_KU_POSIX_ELSEWHERE}\ncat docs/README.md",
        None,
        1,
        id="a-comment-after-the-pipe",
    ),
    pytest.param(
        "Bash",
        f"true | cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md",
        None,
        1,
        id="a-pipeline-ends-at-and",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} && cat docs/README.md | cat notes.md",
        None,
        0,
        id="a-move-before-the-pipeline-holds-in-it",
    ),
    pytest.param(
        "Bash",
        f"false || cd {_KU_POSIX_ELSEWHERE}; cat docs/README.md",
        None,
        0,
        id="or-is-no-pipe",
    ),
    pytest.param(
        "Bash",
        f"true &&\ncd {_KU_POSIX_ELSEWHERE}\ncat docs/README.md",
        None,
        0,
        id="and-continued-on-the-next-line-is-no-pipe",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} >| /dev/null; cat docs/README.md",
        None,
        0,
        id="a-redirect-that-overwrites-is-no-pipe",
    ),
    pytest.param(
        "Bash",
        f"time cd {_KU_POSIX_ELSEWHERE} | true; cat docs/README.md",
        None,
        1,
        id="a-timed-pipeline",
    ),
    pytest.param(
        "Bash",
        f"! cd {_KU_POSIX_ELSEWHERE} | true; cat docs/README.md",
        None,
        1,
        id="a-negated-pipeline",
    ),
    pytest.param(
        "Bash",
        f"{{ cd {_KU_POSIX_ELSEWHERE}; cat notes.md; }} | cat docs/README.md",
        None,
        1,
        id="a-brace-group-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"{{ cd {_KU_POSIX_ELSEWHERE}; }}; cat docs/README.md",
        None,
        0,
        id="a-brace-group-alone-runs-in-the-shell",
    ),
    pytest.param(
        "Bash",
        f"true | {{ cd {_KU_POSIX_ELSEWHERE}; cat docs/README.md; }}; cat docs/README.md",
        None,
        1,
        id="a-brace-group-last-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"if true; then cd {_KU_POSIX_ELSEWHERE}; fi | cat docs/README.md",
        None,
        1,
        id="an-if-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"if true; then cd {_KU_POSIX_ELSEWHERE}; fi; cat docs/README.md",
        None,
        0,
        id="an-if-alone-runs-in-the-shell",
    ),
    pytest.param(
        "Bash",
        f"while true; do cd {_KU_POSIX_ELSEWHERE}; break; done | cat docs/README.md",
        None,
        1,
        id="a-while-loop-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"until false; do cd {_KU_POSIX_ELSEWHERE}; break; done | cat docs/README.md",
        None,
        1,
        id="an-until-loop-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"for f in a; do cd {_KU_POSIX_ELSEWHERE}; done | cat docs/README.md",
        None,
        1,
        id="a-for-loop-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"for f in a; do cd {_KU_POSIX_ELSEWHERE}; done; cat docs/README.md",
        None,
        0,
        id="a-for-loop-alone-runs-in-the-shell",
    ),
    pytest.param(
        "Bash",
        f"case x in x) cd {_KU_POSIX_ELSEWHERE};; esac | cat docs/README.md",
        None,
        1,
        id="a-case-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f"case x in a|x) cd {_KU_POSIX_ELSEWHERE};; esac; cat docs/README.md",
        None,
        0,
        id="a-bar-between-the-patterns-of-a-case-is-no-pipe",
    ),
    pytest.param(
        "Bash",
        f"case x in a|x) cd {_KU_POSIX_ELSEWHERE} | true; cat docs/README.md;; esac",
        None,
        1,
        id="a-pipeline-after-the-patterns-of-a-case",
    ),
    pytest.param(
        "Bash",
        f"{{ if true; then cd {_KU_POSIX_ELSEWHERE}; fi; }} | cat docs/README.md",
        None,
        1,
        id="an-if-in-a-brace-group-in-a-pipeline",
    ),
    pytest.param(
        "Bash",
        f'echo "$(cd {_KU_POSIX_ELSEWHERE} | cat docs/README.md)"',
        None,
        1,
        id="a-pipeline-in-a-substitution",
    ),
    pytest.param(
        "Bash",
        f"{{ cat notes.md | cd {_KU_POSIX_ELSEWHERE}; cat docs/README.md; }}",
        None,
        1,
        id="a-pipeline-in-a-brace-group",
    ),
    pytest.param(
        "Bash",
        f"if true; then cd {_KU_POSIX_ELSEWHERE} | true; cat docs/README.md; fi",
        None,
        1,
        id="a-pipeline-in-an-if",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} & wait; cat docs/README.md",
        None,
        1,
        id="a-move-sent-to-the-background-moves-nothing",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ROOT} & wait; cat docs/README.md",
        _KU_POSIX_ELSEWHERE,
        0,
        id="a-move-into-the-root-sent-to-the-background-moves-nothing",
    ),
    pytest.param(
        "Bash",
        f"true && cd {_KU_POSIX_ELSEWHERE} & wait; cat docs/README.md",
        None,
        1,
        id="a-list-sent-to-the-background",
    ),
    pytest.param(
        "Bash",
        "cd docs; cd .. & wait; cat README.md",
        None,
        1,
        id="the-background-takes-only-its-own-list",
    ),
    pytest.param(
        "Bash",
        f"{{ cd {_KU_POSIX_ELSEWHERE}; }} & wait; cat docs/README.md",
        None,
        1,
        id="a-brace-group-sent-to-the-background",
    ),
    pytest.param(
        "Bash",
        f"cd {_KU_POSIX_ELSEWHERE} &\nwait\ncat docs/README.md",
        None,
        1,
        id="a-move-sent-to-the-background-at-the-end-of-a-line",
    ),
]
# A heredoc ends only at a line that is its mark exactly, after `<<-` strips the line's leading
# tabs: a mark that is indented, or that a blank follows, is one more line of the body.
_KU_HEREDOC_MARK_CASES = [
    pytest.param(
        "Bash",
        "cat <<EOF > out.txt\n  EOF\ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="an-indented-mark-ends-no-plain-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<EOF > out.txt\n\tEOF\ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="a-tab-indented-mark-ends-no-plain-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<EOF > out.txt\nEOF \ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="a-mark-with-a-trailing-blank-ends-no-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<'EOF' > out.txt\n  EOF\ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="an-indented-mark-ends-no-quoted-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<-EOF > out.txt\n\tEOF\ncat docs/README.md",
        None,
        1,
        id="a-tab-indented-mark-ends-a-dash-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<-'EOF' > out.txt\n\t\tEOF\ncat docs/README.md",
        None,
        1,
        id="two-tabs-before-the-mark-end-a-quoted-dash-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<- EOF > out.txt\n\tEOF\ncat docs/README.md",
        None,
        1,
        id="a-blank-before-the-mark-word-of-a-dash-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<-EOF > out.txt\n  EOF\ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="a-space-indented-mark-ends-no-dash-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<-EOF > out.txt\n\t EOF\ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="a-tab-then-a-space-end-no-dash-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat <<-EOF > out.txt\n\tEOF \ncat docs/README.md\nEOF\ncat docs/README.md",
        None,
        1,
        id="a-trailing-blank-ends-no-dash-heredoc",
    ),
    pytest.param(
        "Bash",
        "cat << -EOF > out.txt\n\t-EOF\ncat docs/README.md\n-EOF\ncat docs/README.md",
        None,
        1,
        id="a-dash-after-a-blank-is-part-of-the-mark",
    ),
    pytest.param(
        "Bash",
        'x="$(cat <<EOF\n  EOF\ncat docs/README.md\nEOF\n)"; cat docs/README.md',
        None,
        1,
        id="an-indented-mark-in-a-substitution",
    ),
    pytest.param(
        "Bash",
        "cat <<EOF > out.txt\r\ncat docs/README.md\r\nEOF\r\ncat docs/README.md",
        None,
        1,
        id="lines-that-end-in-a-carriage-return",
    ),
]
# PowerShell's `sl` is Set-Location. Its pipeline is no subshell, so a move in one holds; and a
# Get-Content that a pipe feeds, under any of its names, reads none of the paths it names, while
# `more`, a function there, still reads them.
_KU_POWERSHELL_SHAPE_CASES = [
    pytest.param(
        "PowerShell",
        f"sl {_KU_POSIX_ELSEWHERE}; Get-Content docs/README.md",
        None,
        0,
        id="powershell-sl-moves",
    ),
    pytest.param(
        "PowerShell",
        "SL ../other; Get-Content docs/README.md",
        None,
        0,
        id="powershell-sl-in-capitals-to-a-relative-target",
    ),
    pytest.param(
        "PowerShell",
        f"sl -Path {_KU_POSIX_ELSEWHERE}; Get-Content docs/README.md",
        None,
        0,
        id="powershell-sl-with-its-parameter-named",
    ),
    pytest.param(
        "PowerShell",
        f"cd {_KU_POSIX_ELSEWHERE} | Out-Null; Get-Content docs/README.md",
        None,
        0,
        id="a-powershell-pipeline-is-no-subshell",
    ),
    pytest.param(
        "PowerShell",
        f"Write-Output 1 | ForEach-Object {{ cd {_KU_POSIX_ELSEWHERE} }}; "
        "Get-Content docs/README.md",
        None,
        0,
        id="a-move-in-a-block-a-powershell-pipe-feeds-holds",
    ),
    pytest.param(
        "PowerShell",
        "'a' | Get-Content docs/README.md",
        None,
        0,
        id="a-get-content-a-pipe-feeds-reads-no-path-it-names",
    ),
    pytest.param(
        "PowerShell",
        f"Set-Location {_KU_POSIX_ROOT} | Get-Content docs/README.md",
        _KU_POSIX_ELSEWHERE,
        0,
        id="a-get-content-a-move-is-piped-into-reads-nothing",
    ),
    pytest.param(
        "PowerShell",
        "'a' |\nGet-Content docs/README.md",
        None,
        0,
        id="a-get-content-a-pipe-feeds-from-the-line-above",
    ),
    pytest.param(
        "PowerShell",
        "'a' | gc docs/README.md",
        None,
        0,
        id="a-gc-a-pipe-feeds",
    ),
    pytest.param(
        "PowerShell",
        "'a' | cat docs/README.md",
        None,
        0,
        id="a-powershell-cat-a-pipe-feeds",
    ),
    pytest.param(
        "PowerShell",
        "'a' | type docs/README.md",
        None,
        0,
        id="a-powershell-type-a-pipe-feeds",
    ),
    pytest.param(
        "PowerShell",
        "'a' | more docs/README.md",
        None,
        1,
        id="a-powershell-more-a-pipe-feeds-still-reads",
    ),
    pytest.param(
        "PowerShell",
        "'a' | ForEach-Object { Get-Content docs/README.md }",
        None,
        1,
        id="a-get-content-in-a-block-a-pipe-feeds-reads",
    ),
    pytest.param(
        "PowerShell",
        "'a' | Out-Null; Get-Content docs/README.md",
        None,
        1,
        id="a-get-content-after-a-powershell-pipeline-reads",
    ),
]
_KU_SHAPE_CASES = [
    *_KU_WRAPPED_MOVE_CASES,
    *_KU_PIPELINE_CASES,
    *_KU_HEREDOC_MARK_CASES,
    *_KU_POWERSHELL_SHAPE_CASES,
]


@pytest.mark.parametrize(("tool", "command", "cwd", "readmes"), _KU_SHAPE_CASES)
def test_a_rare_shell_shape_is_placed_where_the_real_shell_reads(
    tool, command, cwd, readmes, tmp_path, monkeypatch
):
    """A shell read is counted where the real shell reads it, in
    the rare shapes that would otherwise count a read the shell never made inside the root: a
    move through `builtin`, `command`, an assignment or PowerShell's `sl` moves, a move in a Bash
    pipeline or in a list sent to the background moves nothing past it, a heredoc's body runs on
    past a line that only looks like its mark, and a PowerShell Get-Content that a pipe feeds
    reads nothing it names."""
    seen = _ku_one_call(
        tmp_path, monkeypatch, _KU_POSIX_ROOT, _KU_POSIX_HOME, tool, command, cwd
    )
    assert seen == ({"shell readme": readmes} if readmes else {})


# --- kit usage (schema v10): sessions[].kitUsage --------------------------------------------------
# The tool, skill-load, exposure and name cases. Every expected number is
# counted by hand from the store its test builds (the store helpers are at the end of the file).
# The ids are the manifest's stable registry ids, which a rename keeps.
_PLAN_CRITIC_ID = "LAK-S013"
_TASK_LEARNINGS_ID = "LAK-S014"
_KIT_SID = "kitu0001-0000-0000-0000-000000000000"
_KIT_TC15_SID = "kitu015a-0000-0000-0000-000000000000"


def test_tc11_kit_usage_counts_tools_in_three_threads(tmp_path, monkeypatch):
    """Bash, Bash and Read on the main thread, Grep twice in an Agent-tool helper and Bash
    once in a Workflow agent are three threads, not a main thread and one sub-agent bucket."""
    agg = _run(_kit_tc11_store(tmp_path), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["tools"] == {
        "main": {"Bash": 2, "Read": 1},
        "agent": {"Grep": 2},
        "workflow": {"Bash": 1},
    }


def test_tc12_one_tool_use_id_in_two_records_is_one_call(tmp_path, monkeypatch):
    """One tool_use id written in two assistant records (two uuids, so iter_jsonl keeps
    both) is one call. toolsUsed, which counts every block of a new uuid, reads 2 on the same
    store: the count this guard tells apart."""
    call = _kit_call("t1", "Bash", "10:00:10", {"command": "ls"})
    rows = [_kit_prompt("10:00:00"), {**call, "uuid": "a1"}, {**call, "uuid": "a2"}]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    (sess,) = agg["sessions"]
    assert sess["kitUsage"]["tools"]["main"] == {"Bash": 1}
    assert sess["toolsUsed"] == {"Bash": 2}


def test_tc13_a_tool_use_block_in_a_user_record_is_not_a_call(tmp_path, monkeypatch):
    """A tool_use-shaped block inside a user record, beside one real Bash call: Bash 1."""
    planted = {
        "type": "user",
        "timestamp": _kit_clock("10:00:05"),
        "message": {
            "content": [{"type": "tool_use", "id": "u1", "name": "Bash", "input": {}}]
        },
    }
    rows = [
        _kit_prompt("10:00:00"),
        planted,
        _kit_call("t1", "Bash", "10:00:10", {"command": "ls"}),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["tools"]["main"] == {"Bash": 1}


def test_tc14_main_thread_tools_equal_tools_used(tmp_path, monkeypatch):
    """On the tool-count store, which holds no repeated id and no nameless block, the main
    thread's tools equal the existing toolsUsed per tool name."""
    agg = _run(_kit_tc11_store(tmp_path), tmp_path / "out", monkeypatch)
    (sess,) = agg["sessions"]
    assert sess["kitUsage"]["tools"]["main"] == sess["toolsUsed"]
    assert sess["toolsUsed"] == {"Bash": 2, "Read": 1}


def test_tc15_skill_loads_are_counted_by_source(tmp_path, monkeypatch):
    """The skill plan-critic loaded once each by an operator's slash command, a harness's slash
    command, the Skill tool on the main thread, in an Agent-tool helper and in a Workflow agent:
    one load per source under its id, not three model loads."""
    agg = _run(_kit_tc15_store(tmp_path), tmp_path / "out", monkeypatch)
    skills = _kit_usage_of(agg)["skills"]
    assert list(skills) == [_PLAN_CRITIC_ID]
    assert skills[_PLAN_CRITIC_ID]["loads"] == {
        "operator": 1,
        "harness": 1,
        "model": 1,
        "agent": 1,
        "workflow": 1,
    }
    assert len(skills[_PLAN_CRITIC_ID]["spans"]) == 5


def test_tc16_a_span_is_timed_to_its_last_record_not_the_turn_that_ends_it(
    tmp_path, monkeypatch
):
    """A model load at 10:00:00, calls with results at 10:01:00 and 10:02:00, the last
    result at 10:02:30 an error, the operator's turn at 10:05:00: [3, 150, 1], not [3, 300, 1]."""
    rows = [
        _kit_prompt("09:59:00"),
        _kit_skill("k1", "plan-critic", "10:00:00"),
        _kit_result("k1", "10:00:00"),
        _kit_call("c1", "Bash", "10:01:00", {"command": "ls"}),
        _kit_result("c1", "10:01:00"),
        _kit_call("c2", "Read", "10:02:00", {"file_path": "a.py"}),
        _kit_result("c2", "10:02:00"),
        _kit_call("c3", "Bash", "10:02:00", {"command": "false"}),
        _kit_result("c3", "10:02:30", is_error=True),
        _kit_prompt("10:05:00", "next step please"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["skills"][_PLAN_CRITIC_ID]["spans"] == [[3, 150, 1]]


def test_tc17_the_next_load_in_the_same_thread_ends_a_span(tmp_path, monkeypatch):
    """Load A, 2 calls, load B, 1 call, end of file: A [2, 25, 0] (10:00:10 to the last
    result at 10:00:35; load B's record at 10:00:40 is not in it), B [1, 15, 0]."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:25"),
        _kit_call("c2", "Bash", "10:00:30", {"command": "pwd"}),
        _kit_result("c2", "10:00:35"),
        _kit_skill("k2", "task-learnings", "10:00:40"),
        _kit_result("k2", "10:00:40"),
        _kit_call("c3", "Read", "10:00:50", {"file_path": "a.py"}),
        _kit_result("c3", "10:00:55"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    skills = _kit_usage_of(agg)["skills"]
    assert skills[_PLAN_CRITIC_ID]["spans"] == [[2, 25, 0]]
    assert skills[_TASK_LEARNINGS_ID]["spans"] == [[1, 15, 0]]


def test_tc18_a_helpers_load_does_not_end_the_main_threads_span(tmp_path, monkeypatch):
    """A main-thread load at 10:00:10 with calls at 10:00:20 and 10:00:40, and a Skill
    load inside an Agent-tool helper at 10:00:30, between them: the main span holds both calls
    ([2, 31, 0]), and the helper's load has its own span ([1, 6, 0])."""
    main = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
        _kit_call("c2", "Bash", "10:00:40", {"command": "pwd"}),
        _kit_result("c2", "10:00:41"),
    ]
    helper = [
        {**_A_TASK, "timestamp": _kit_clock("10:00:25")},
        _kit_skill("s1", "task-learnings", "10:00:30"),
        _kit_result("s1", "10:00:30"),
        _kit_call("g1", "Grep", "10:00:35", {"pattern": "x"}),
        _kit_result("g1", "10:00:36"),
    ]
    sdir = _kit_store(tmp_path, main, agents={"a": helper})
    skills = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))["skills"]
    assert skills[_PLAN_CRITIC_ID] == {"loads": {"model": 1}, "spans": [[2, 31, 0]]}
    assert skills[_TASK_LEARNINGS_ID] == {"loads": {"agent": 1}, "spans": [[1, 6, 0]]}


def test_tc19_only_an_operator_turn_or_a_load_ends_a_span(tmp_path, monkeypatch):
    """(a) load, 2 calls, a task notification, a peer's message, 1 call, an operator turn:
    one span of 3 calls, 10:00:10 to 10:01:01; (b) load, 1 call (the question), the answer, 1
    call: a span of 1 call, 10:00:10 to 10:00:20; (c) load, 1 call, a harness-typed skill
    command, 1 call: a span of 1 call, and the harness command's own span of 1 call."""
    notification = {
        **_injected(
            "<task-notification>\n<task-id>t1</task-id>\n<summary>done</summary>\n</task-notification>",
            origin={"kind": "task-notification"},
            turnOrigin="task_notification",
            promptSource="system",
        ),
        "timestamp": _kit_clock("10:00:40"),
    }
    peer = {
        **_injected([_text(f"{_PEER_LEAD} the build is green")], **_PEER),
        "timestamp": _kit_clock("10:00:50"),
    }
    rows_a = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
        _kit_call("c2", "Bash", "10:00:30", {"command": "pwd"}),
        _kit_result("c2", "10:00:31"),
        notification,
        peer,
        _kit_call("c3", "Bash", "10:01:00", {"command": "ls"}),
        _kit_result("c3", "10:01:01"),
        _kit_prompt("10:02:00", "looks right, go on"),
    ]
    question = "which option?"
    rows_b = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        {**_question("q1", question), "timestamp": _kit_clock("10:00:20")},
        {**_answered("q1", question, "A"), "timestamp": _kit_clock("10:00:30")},
        _kit_call("c1", "Bash", "10:00:40", {"command": "ls"}),
        _kit_result("c1", "10:00:41"),
    ]
    harness = _command("task-learnings", origin={"kind": "coordinator"})
    rows_c = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
        {**harness, "timestamp": _kit_clock("10:00:30")},
        _kit_call("c2", "Bash", "10:00:40", {"command": "pwd"}),
        _kit_result("c2", "10:00:41"),
    ]
    sids = {
        "a": "kitu019a-0000-0000-0000-000000000000",
        "b": "kitu019b-0000-0000-0000-000000000000",
        "c": "kitu019c-0000-0000-0000-000000000000",
    }
    sdir = _kit_store(tmp_path, rows_a, sid=sids["a"])
    _kit_store(tmp_path, rows_b, sid=sids["b"])
    _kit_store(tmp_path, rows_c, sid=sids["c"])
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    skills = {row: _kit_usage_of(agg, sid)["skills"] for row, sid in sids.items()}
    assert skills["a"][_PLAN_CRITIC_ID]["spans"] == [[3, 51, 0]]
    assert skills["b"][_PLAN_CRITIC_ID]["spans"] == [[1, 10, 0]]
    assert skills["c"][_PLAN_CRITIC_ID]["spans"] == [[1, 11, 0]]
    assert skills["c"][_TASK_LEARNINGS_ID] == {
        "loads": {"harness": 1},
        "spans": [[1, 11, 0]],
    }


def test_tc20_a_load_that_is_the_files_last_record_has_an_empty_span(
    tmp_path, monkeypatch
):
    """A load that is the transcript's last record: span [0, 0, 0]."""
    rows = [_kit_prompt("10:00:00"), _kit_skill("k1", "plan-critic", "10:00:10")]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["skills"][_PLAN_CRITIC_ID] == {
        "loads": {"model": 1},
        "spans": [[0, 0, 0]],
    }


def test_tc21_exposure_holds_the_ids_of_the_listed_kit_skills(tmp_path, monkeypatch):
    """A skill listing naming plan-critic, lemmi-ai-kit-core:task-learnings and
    my-local-skill exposes the two kit ids; my-local-skill has none and is not a use."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_listing(
            "10:00:01",
            "plan-critic",
            "lemmi-ai-kit-core:task-learnings",
            "my-local-skill",
        ),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    usage = _kit_usage_of(agg)
    assert usage["exposure"] == sorted([_PLAN_CRITIC_ID, _TASK_LEARNINGS_ID])
    assert usage["unregistered"] == {"skills": {}}


def test_tc22_a_session_is_exposed_to_a_skill_once(tmp_path, monkeypatch):
    """Two skill listings in one session, both naming plan-critic: exposure names it once,
    because exposure is a number of sessions."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_listing("10:00:01", "plan-critic"),
        _kit_listing("10:00:02", "plan-critic"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["exposure"] == [_PLAN_CRITIC_ID]


def test_tc30_a_name_maps_to_its_id_or_stays_a_name():
    """With a registry holding alpha-skill (alias old-alpha), the name, the prefixed name
    and the alias map to alpha's id; my-local-skill and pm-sample-skill stay unregistered by
    name; the tool Bash keeps its name. Matching is exact, and only a kit prefix is stripped."""
    row = {"name": "alpha-skill", "id": "LAK-S001", "aliases": ["old-alpha"]}
    registry = ex.kit_registry_from_data({"skills": [{**row, "profile": "core"}]})
    skill_names = [
        "alpha-skill",
        "lemmi-ai-kit-core:alpha-skill",
        "old-alpha",
        "my-local-skill",
        "pm-sample-skill",
    ]
    assert [ex.map_kit_name(registry, name) for name in skill_names] == [
        (ex.KIT_SKILL_ID, "LAK-S001"),
        (ex.KIT_SKILL_ID, "LAK-S001"),
        (ex.KIT_SKILL_ID, "LAK-S001"),
        (ex.KIT_UNREGISTERED, "my-local-skill"),
        (ex.KIT_UNREGISTERED, "pm-sample-skill"),
    ]
    assert ex.map_kit_name(registry, "Bash", ex.KIT_TOOL) == (ex.KIT_TOOL, "Bash")
    # Controls: a changed case and the prefix of no kit pack do not map.
    for name in ("Alpha-Skill", "pm-kit:alpha-skill"):
        assert ex.map_kit_name(registry, name) == (ex.KIT_UNREGISTERED, name)


def test_tc31_an_unregistered_skill_is_counted_by_name_per_session(
    tmp_path, monkeypatch
):
    """The skill my-local-skill loaded 3 times in session A and twice in session B: unregistered
    A {my-local-skill: 3}, B {my-local-skill: 2}, one unmapped name each, never dropped."""
    sid_a = "kitu031a-0000-0000-0000-000000000000"
    sid_b = "kitu031b-0000-0000-0000-000000000000"
    for sid, loads in ((sid_a, 3), (sid_b, 2)):
        rows = [_kit_prompt("10:00:00")]
        for i in range(loads):
            clock = f"10:00:{10 + i:02d}"
            rows += [
                _kit_skill(f"k{i}", "my-local-skill", clock),
                _kit_result(f"k{i}", clock),
            ]
        sdir = _kit_store(tmp_path, rows, sid=sid)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    for sid, loads in ((sid_a, 3), (sid_b, 2)):
        usage = _kit_usage_of(agg, sid)
        assert usage["unregistered"] == {"skills": {"my-local-skill": loads}}
        assert usage["skills"] == {}
        assert usage["notCounted"] == {"unmappedNames": 1}


def test_tc32_an_unknown_record_shape_is_counted_not_dropped(tmp_path, monkeypatch):
    """An assistant record whose content is a string and one whose tool_use block has no
    name are 2 unknown shapes; the 2 readable Bash calls are counted (the walk read the file),
    and the run returns as the run without the two records does. toolsUsed counts the nameless
    block under "?"."""
    readable = [
        _kit_prompt("10:00:00"),
        _kit_call("t1", "Bash", "10:00:10", {"command": "ls"}),
        _kit_call("t2", "Bash", "10:00:20", {"command": "pwd"}),
    ]
    odd = [
        {
            "type": "assistant",
            "timestamp": _kit_clock("10:00:30"),
            "message": {"content": "a string where blocks belong"},
        },
        {
            "type": "assistant",
            "timestamp": _kit_clock("10:00:40"),
            "message": {"content": [{"type": "tool_use", "id": "t3", "input": {}}]},
        },
    ]
    clean_store = _kit_store(tmp_path, readable, folder="clean")
    clean = _kit_usage_of(_run(clean_store, tmp_path / "o1", monkeypatch))
    agg = _run(_kit_store(tmp_path, readable + odd), tmp_path / "o2", monkeypatch)
    usage = _kit_usage_of(agg)
    assert usage["notCounted"] == {"unknownShapes": 2}
    assert usage["tools"]["main"] == {"Bash": 2}
    assert agg["sessions"][0]["toolsUsed"] == {"Bash": 2, "?": 1}
    assert clean["notCounted"] == {}
    assert clean["tools"]["main"] == {"Bash": 2}


def test_tc33_an_unseen_record_type_and_a_line_that_is_not_json_are_counted(
    tmp_path, monkeypatch
):
    """A record of a type the extractor has never seen and a line that is not JSON are
    each counted under notCounted, by type name and as an unreadable line, and the Bash call
    beside them is still counted. A request blob, a type the walk leaves alone on purpose,
    is neither an unknown type nor a call, though it carries a tool_use block."""
    blob = {
        "type": "api-request-blob",
        "message": {
            "content": [{"type": "tool_use", "id": "t9", "name": "Read", "input": {}}]
        },
    }
    rows = [
        _kit_prompt("10:00:00"),
        {"type": "zz-never-seen", "timestamp": _kit_clock("10:00:05")},
        blob,
        _kit_call("t1", "Bash", "10:00:10", {"command": "ls"}),
    ]
    sdir = _kit_store(tmp_path, rows)
    with open(sdir / f"{_KIT_SID}.jsonl", "a", encoding="utf-8") as fh:
        fh.write("THIS LINE IS NOT JSON {{{\n")
    usage = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))
    assert usage["notCounted"] == {
        "unknownTypes": {"zz-never-seen": 1},
        "unreadableLines": 1,
    }
    assert usage["tools"]["main"] == {"Bash": 1}


def test_tc36_an_unreadable_registry_keeps_counts_by_name_and_every_other_key(
    tmp_path,
):
    """A copy of the extractor in a plugin layout whose manifest is (a) absent, (b) not
    valid TOML: kitUsage reads "not read" with a fixed reason, keeps the counts by name and
    writes no id-keyed key, and every other key and the exit code equal a run with the manifest
    present. The store is the tool-count store, with the skill-load session beside it, so loads are kept too."""
    sdir = _kit_tc11_store(tmp_path)
    _kit_tc15_store(tmp_path, sid=_KIT_TC15_SID)
    plugin = tmp_path / "layout" / "plugins" / "core"
    scripts = plugin / "skills" / "task-learnings" / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / "extract_sessions.py"
    shutil.copyfile(ex.__file__, script)
    manifest = plugin / ex.KIT_MANIFEST
    manifest.parent.mkdir(parents=True)
    shutil.copyfile(Path(ex.__file__).parents[3] / ex.KIT_MANIFEST, manifest)
    cwd = tmp_path / "cwd"
    runs = {"present": _kit_run_copy(script, sdir, cwd)}
    manifest.unlink()
    runs["manifest absent"] = _kit_run_copy(script, sdir, cwd)
    manifest.write_text('[[skills]\nname = "unclosed', encoding="utf-8")
    runs["manifest not valid TOML"] = _kit_run_copy(script, sdir, cwd)

    code, present = runs.pop("present")
    assert code == 0
    read = {s["sessionId"]: s["kitUsage"] for s in present["sessions"]}
    assert read[_KIT_SID]["registry"] == "read"
    # The guard below fires on the run with the manifest: it holds id-keyed keys.
    assert any(key.startswith("LAK-") for key in _kit_keys(read[_KIT_TC15_SID]))
    for reason, (code, agg) in runs.items():
        assert code == 0, reason
        assert _kit_without_usage(agg) == _kit_without_usage(present), reason
        for sess in agg["sessions"]:
            usage = sess["kitUsage"]
            assert usage["registry"] == "not read", reason
            assert usage["registryReason"] == reason
            assert not {"skills", "exposure", "unregistered"} & set(usage), reason
            assert not any(key.startswith("LAK-") for key in _kit_keys(usage)), reason
            assert usage["tools"] == read[sess["sessionId"]]["tools"], reason
        loads = _kit_usage_of(agg, _KIT_TC15_SID)["skillsByName"]
        assert {name: entry["loads"] for name, entry in loads.items()} == {
            "lemmi-ai-kit-core:plan-critic": {"harness": 1, "model": 1},
            "plan-critic": {"operator": 1, "agent": 1, "workflow": 1},
        }, reason


def _kit_clock(clock):
    """A timestamp on the cases' one day, from a time of day."""
    return f"2026-12-10T{clock}Z"


def _kit_prompt(clock, text="please do the task"):
    """An operator turn: a prompt the operator typed, at `clock`."""
    return {**_human(text), "timestamp": _kit_clock(clock)}


def _kit_call(call_id, name, clock, tool_input=None):
    """An assistant record with one tool_use block, at `clock`."""
    record = _tool_call_with_input(call_id, name, tool_input or {})
    return {**record, "timestamp": _kit_clock(clock)}


def _kit_skill(call_id, skill, clock):
    """A Skill-tool load, at `clock`."""
    return _kit_call(call_id, "Skill", clock, {"skill": skill})


def _kit_result(call_id, clock, is_error=False):
    """The result of a call, at `clock`; an error when `is_error`."""
    record = _tool_result(call_id, "Exit code 1" if is_error else "ok", is_error)
    return {**record, "timestamp": _kit_clock(clock)}


def _kit_listing(clock, *names):
    """A skill_listing attachment naming `names`, with the keys the harness writes."""
    return {
        "type": "attachment",
        "timestamp": _kit_clock(clock),
        "attachment": {
            "type": "skill_listing",
            "content": "listed skills",
            "skillCount": len(names),
            "isInitial": True,
            "names": list(names),
        },
    }


def _kit_store(
    tmp_path, main_rows, agents=None, workflows=None, sid=_KIT_SID, folder="src"
):
    """A session store in tmp_path/folder: the main transcript, each Agent-tool helper's under
    subagents/, and each Workflow agent's under subagents/workflows/wf_run/."""
    sdir = tmp_path / folder
    _write_rows_deep(sdir / f"{sid}.jsonl", main_rows)
    for name, rows in (agents or {}).items():
        _write_rows_deep(sdir / sid / "subagents" / f"agent-{name}.jsonl", rows)
    for name, rows in (workflows or {}).items():
        run = sdir / sid / "subagents" / "workflows" / "wf_run"
        _write_rows_deep(run / f"agent-{name}.jsonl", rows)
    return sdir


def _kit_usage_of(agg, sid=_KIT_SID):
    """sessions[].kitUsage of the session `sid`."""
    (sess,) = [s for s in agg["sessions"] if s["sessionId"] == sid]
    return sess["kitUsage"]


def _kit_tc11_store(tmp_path):
    """The tool-count store: Bash, Bash, Read on the main thread; Grep, Grep in subagents/agent-a.jsonl;
    Bash in subagents/workflows/wf_run/agent-b.jsonl."""
    main = [
        _kit_prompt("10:00:00"),
        _kit_call("m1", "Bash", "10:00:01", {"command": "ls"}),
        _kit_result("m1", "10:00:02"),
        _kit_call("m2", "Bash", "10:00:03", {"command": "pwd"}),
        _kit_result("m2", "10:00:04"),
        _kit_call("m3", "Read", "10:00:05", {"file_path": "a.py"}),
        _kit_result("m3", "10:00:06"),
    ]
    agent = [
        _A_TASK,
        _kit_call("g1", "Grep", "10:00:07", {"pattern": "x"}),
        _kit_result("g1", "10:00:08"),
        _kit_call("g2", "Grep", "10:00:09", {"pattern": "y"}),
        _kit_result("g2", "10:00:10"),
    ]
    workflow = [
        _A_TASK,
        _kit_call("w1", "Bash", "10:00:11", {"command": "ls"}),
        _kit_result("w1", "10:00:12"),
    ]
    return _kit_store(tmp_path, main, agents={"a": agent}, workflows={"b": workflow})


def _kit_tc15_store(tmp_path, sid=_KIT_SID):
    """The skill-load store: plan-critic loaded by an operator's slash command, a harness's slash command
    (prefixed), the Skill tool on the main thread (prefixed), and the Skill tool in an Agent-tool
    helper and in a Workflow agent."""
    typed = _command("/plan-critic", origin={"kind": "human"})
    injected = _command(
        "/lemmi-ai-kit-core:plan-critic", origin={"kind": "coordinator"}
    )
    main = [
        _kit_prompt("10:00:00"),
        {**typed, "timestamp": _kit_clock("10:00:10")},
        {**injected, "timestamp": _kit_clock("10:00:20")},
        _kit_skill("k1", "lemmi-ai-kit-core:plan-critic", "10:00:30"),
        _kit_result("k1", "10:00:30"),
    ]
    agent = [
        _A_TASK,
        _kit_skill("s1", "plan-critic", "10:00:40"),
        _kit_result("s1", "10:00:40"),
    ]
    workflow = [
        _A_TASK,
        _kit_skill("w1", "plan-critic", "10:00:50"),
        _kit_result("w1", "10:00:50"),
    ]
    return _kit_store(
        tmp_path, main, agents={"a": agent}, workflows={"b": workflow}, sid=sid
    )


def _kit_run_copy(script, sdir, cwd):
    """(exit code, aggregate) of a run of the extractor copy `script` over `sdir`, started in
    `cwd` with the output folder `out`, which each run replaces."""
    cwd.mkdir(exist_ok=True)
    done = subprocess.run(
        [sys.executable, "-B", str(script), str(sdir), "out"],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    agg = json.loads((cwd / "out" / "aggregate.json").read_text(encoding="utf-8"))
    return done.returncode, agg


def _kit_without_usage(agg):
    """The aggregate with every kitUsage and the run's own clock taken out."""
    rest = json.loads(json.dumps(agg))
    del rest["generatedFor"]["generatedAt"]
    for sess in rest["sessions"]:
        del sess["kitUsage"]
    return rest


def _kit_keys(value):
    """Every key at any depth of a JSON value."""
    if isinstance(value, dict):
        return [k for key, item in value.items() for k in (key, *_kit_keys(item))]
    if isinstance(value, list):
        return [k for item in value for k in _kit_keys(item)]
    return []


# --- kit usage: the fix round's cases ---------------------------------------------------
# Each case below failed, or could not fail, on the pass before the fix round; the comment of each
# names the finding it answers.


def test_kit_usage_a_copy_with_no_plugin_above_it_reads_as_an_absent_manifest(tmp_path):
    """A copy of the extractor with fewer than four folders above it, run by its bare
    name so that its own path has one folder above it, keeps every session; kitUsage reads "not
    read" with the reason "manifest absent", and a Skill name that is no key is kept as _other."""
    sdir = _kit_tc11_store(tmp_path)
    _kit_tc15_store(tmp_path, sid=_KIT_TC15_SID)
    odd_sid = "kitu0f1a-0000-0000-0000-000000000000"
    odd = [_kit_prompt("10:00:00"), _kit_skill("k1", "~not-a-key", "10:00:10")]
    _kit_store(tmp_path, odd, sid=odd_sid)
    cwd = tmp_path / "shallow"
    cwd.mkdir()
    shutil.copyfile(ex.__file__, cwd / "extract_sessions.py")
    runner = "import runpy, sys; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
    done = subprocess.run(
        [sys.executable, "-B", "-c", runner, "extract_sessions.py", str(sdir), "out"],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    agg = json.loads((cwd / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert sorted(s["sessionId"] for s in agg["sessions"]) == sorted(
        [_KIT_SID, _KIT_TC15_SID, odd_sid]
    )
    for sess in agg["sessions"]:
        assert sess["kitUsage"]["registry"] == "not read"
        assert sess["kitUsage"]["registryReason"] == "manifest absent"
    assert _kit_usage_of(agg, odd_sid)["skillsByName"] == {
        "_other": {"loads": {"model": 1}, "spans": [[0, 0, 0]]}
    }


def test_kit_usage_a_failing_pass_costs_the_session_only_its_kit_usage(
    tmp_path, monkeypatch, capsys
):
    """When the kit-usage pass raises, every session stays with every other key, only
    kitUsage is absent, and stderr names the session by 8 characters and the error by its class,
    never its message. Round 2, item 6: the session is listed in `unmeasured` as unreadable."""
    sdir = _kit_tc11_store(tmp_path)
    clean = _run(
        sdir, tmp_path / "out", monkeypatch
    )  # the second run replaces its output

    def failing_pass(jsonl_path):
        raise RuntimeError(f"planted failure with a path {jsonl_path}")

    # Replaces the pass to prove the guard bites: no real store makes it raise on demand.
    monkeypatch.setattr(ex, "kit_usage_for_session", failing_pass)
    capsys.readouterr()
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    err = capsys.readouterr().err
    (sess,) = agg["sessions"]
    assert "kitUsage" not in sess
    assert set(ex.SCHEMA_KEYS["session"]) - set(sess) == {"kitUsage"}
    assert agg["unmeasured"] == [{"sessionId": _KIT_SID, "reason": "unreadable"}]
    assert clean["unmeasured"] == []
    rest = json.loads(json.dumps(agg))
    del rest["generatedFor"]["generatedAt"]
    rest["unmeasured"] = []
    assert rest == _kit_without_usage(clean)
    assert f"kitUsage not measured for {_KIT_SID[:8]}: RuntimeError" in err
    assert "planted failure" not in err


def _kit_caveat(clock):
    """The harness's caveat before a built-in command's records."""
    text = "<local-command-caveat>Caveat: generated by local commands.</local-command-caveat>"
    return {**_injected(text, isMeta=True), "timestamp": _kit_clock(clock)}


def _kit_local_output(clock, older=False):
    """A built-in command's local output: a system record as current builds write it, or a user
    record as older ones did."""
    text = "<local-command-stdout>Context usage: 12%</local-command-stdout>"
    if older:
        return {**_injected(text), "timestamp": _kit_clock(clock)}
    return {
        "type": "system",
        "subtype": "local_command",
        "content": text,
        "level": "info",
        "timestamp": _kit_clock(clock),
    }


def _kit_expanded(clock):
    """The prompt a skill or custom command expands into: a long isMeta user record."""
    body = "Base directory for this skill: x\n\n# A skill\n" + "step " * 500
    return {**_injected([_text(body)], isMeta=True), "timestamp": _kit_clock(clock)}


def test_kit_usage_a_built_in_command_is_no_load_and_cuts_no_span(
    tmp_path, monkeypatch
):
    """/context between a load and its calls, its output written as current
    builds write it and as older ones did: the load's span holds both calls, and the command is
    no load, no unregistered name and no unmapped name; slashCommands still lists it."""
    sids = {
        "system": "kitu0f2a-0000-0000-0000-000000000000",
        "user": "kitu0f2b-0000-0000-0000-000000000000",
    }
    for form, sid in sids.items():
        rows = [
            _kit_prompt("10:00:00"),
            _kit_skill("k1", "plan-critic", "10:00:10"),
            _kit_result("k1", "10:00:10"),
            _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
            _kit_result("c1", "10:00:21"),
            _kit_caveat("10:00:25"),
            {**_command("/context"), "timestamp": _kit_clock("10:00:25")},
            _kit_local_output("10:00:26", older=form == "user"),
            _kit_call("c2", "Bash", "10:00:40", {"command": "pwd"}),
            _kit_result("c2", "10:00:41"),
        ]
        sdir = _kit_store(tmp_path, rows, sid=sid)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    for form, sid in sids.items():
        usage = _kit_usage_of(agg, sid)
        assert usage["skills"] == {
            _PLAN_CRITIC_ID: {"loads": {"model": 1}, "spans": [[2, 31, 0]]}
        }, form
        assert usage["unregistered"] == {"skills": {}}, form
        assert usage["notCounted"] == {}, form
        assert "context" not in json.dumps(usage), form
        (sess,) = [s for s in agg["sessions"] if s["sessionId"] == sid]
        assert [c["command"] for c in sess["slashCommands"]] == ["context"], form


def test_kit_usage_an_unregistered_command_that_expands_is_a_load(
    tmp_path, monkeypatch
):
    """An unregistered slash command, typed by the operator or by the harness, that
    expands into a prompt is a load under unregistered.skills, and it ends the span before it."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
        {**_command("/my-local-skill"), "timestamp": _kit_clock("10:00:30")},
        _kit_expanded("10:00:30"),
        _kit_call("c2", "Bash", "10:00:40", {"command": "pwd"}),
        _kit_result("c2", "10:00:41"),
        {
            **_command("/my-local-skill", isMeta=True),
            "timestamp": _kit_clock("10:00:50"),
        },
        _kit_expanded("10:00:50"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    usage = _kit_usage_of(agg)
    assert usage["skills"][_PLAN_CRITIC_ID]["spans"] == [[1, 11, 0]]
    assert usage["unregistered"] == {"skills": {"my-local-skill": 2}}
    assert usage["notCounted"] == {"unmappedNames": 1}


def test_kit_usage_a_record_stamped_before_its_load_does_not_stretch_the_span(
    tmp_path, monkeypatch
):
    """A span's seconds run from the load's own timestamp: a call stamped 10:00:05 after
    a load at 10:00:10, then one at 10:00:20, give 10 seconds, not 15."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:05", {"command": "ls"}),
        _kit_result("c1", "10:00:06"),
        _kit_call("c2", "Bash", "10:00:20", {"command": "pwd"}),
        _kit_result("c2", "10:00:20"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["skills"][_PLAN_CRITIC_ID]["spans"] == [[2, 10, 0]]


def test_kit_usage_a_skill_name_that_is_no_key_counts_under_other(
    tmp_path, monkeypatch
):
    """A Skill name loses one leading "/"; a name,
    from the Skill tool or a slash command, that is empty, holds a path, a space or "..", starts
    with "~" or runs past 80 characters counts under _other, never as its own key, and is still
    one tool call. Controls: 80 characters and a single dot are keys."""
    no_keys = ["", "/", "a/b", "plan critic", "x" * 81, "~my-skill", "my..skill"]
    keys = ["y" * 80, "my.skill"]
    rows = [_kit_prompt("10:00:00"), _kit_skill("k0", "/plan-critic", "10:00:01")]
    for i, name in enumerate(no_keys + keys):
        rows.append(_kit_skill(f"k{i + 1}", name, f"10:00:{10 + i:02d}"))
    for i, name in enumerate(("~typed-skill", "z" * 81)):
        clock = f"10:01:{i:02d}"
        rows += [{**_command(f"/{name}"), "timestamp": _kit_clock(clock)}]
        rows += [_kit_expanded(clock)]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    usage = _kit_usage_of(agg)
    assert usage["skills"][_PLAN_CRITIC_ID]["loads"] == {"model": 1}
    assert usage["unregistered"] == {
        "skills": {"_other": len(no_keys) + 2, "y" * 80: 1, "my.skill": 1}
    }
    assert usage["tools"]["main"] == {"Skill": 1 + len(no_keys) + len(keys)}
    # Round 2, item 5: distinct bare names before the key rule: the seven no-key names are six
    # ("" and "/" both read ""), then the two typed ones and the two keys.
    assert usage["notCounted"] == {"unmappedNames": 10}


def test_kit_usage_every_registry_reason_fits_the_ledgers_phrase_rule():
    """Every fixed phrase `registry` and `registryReason` can read is letters, spaces and ,;()-
    only, at most 60 characters, as the usage ledger accepts; a planted path does not fit."""
    rule = re.compile(r"[A-Za-z][A-Za-z ,;()-]{0,59}")
    phrases = [
        value
        for name, value in vars(ex).items()
        if name.startswith("REGISTRY_") and isinstance(value, str)
    ]
    assert len(phrases) == 6, phrases  # read, not read and the four reasons
    assert [p for p in phrases if not rule.fullmatch(p)] == []
    assert not rule.fullmatch("manifest absent at /x/manifest.toml")


def test_kit_usage_one_tool_use_id_twice_in_one_record_is_one_call(
    tmp_path, monkeypatch
):
    """One assistant record that holds the same tool_use id twice is one call in
    kitUsage and two in toolsUsed: the stated exception to main equalling toolsUsed."""
    block = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}
    record = {
        "type": "assistant",
        "timestamp": _kit_clock("10:00:10"),
        "message": {"content": [block, dict(block)]},
    }
    agg = _run(
        _kit_store(tmp_path, [_kit_prompt("10:00:00"), record]),
        tmp_path / "out",
        monkeypatch,
    )
    (sess,) = agg["sessions"]
    assert sess["kitUsage"]["tools"]["main"] == {"Bash": 1}
    assert sess["toolsUsed"] == {"Bash": 2}


def test_kit_usage_a_helpers_records_do_not_stretch_the_main_threads_span(
    tmp_path, monkeypatch
):
    """A helper whose first record is stamped after the main
    thread's last record leaves the main span at [2, 31, 0]; one span shared by every thread
    would stretch it to the helper's record."""
    main = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
        _kit_call("c2", "Bash", "10:00:40", {"command": "pwd"}),
        _kit_result("c2", "10:00:41"),
    ]
    helper = [
        {**_A_TASK, "timestamp": _kit_clock("10:00:50")},
        _kit_skill("s1", "task-learnings", "10:00:55"),
        _kit_result("s1", "10:00:55"),
        _kit_call("g1", "Grep", "10:01:00", {"pattern": "x"}),
        _kit_result("g1", "10:01:01"),
    ]
    sdir = _kit_store(tmp_path, main, agents={"a": helper})
    skills = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))["skills"]
    assert skills[_PLAN_CRITIC_ID] == {"loads": {"model": 1}, "spans": [[2, 31, 0]]}
    assert skills[_TASK_LEARNINGS_ID] == {"loads": {"agent": 1}, "spans": [[1, 6, 0]]}


def test_kit_usage_cc_versions_are_every_version_sorted(tmp_path, monkeypatch):
    """Records carrying 2.1.341 and 2.1.340 on the main thread and 2.1.339 in a helper
    give all three, sorted."""
    main = [
        {**_kit_prompt("10:00:00"), "version": "2.1.341"},
        {
            **_kit_call("c1", "Bash", "10:00:10", {"command": "ls"}),
            "version": "2.1.340",
        },
    ]
    helper = [{**_A_TASK, "version": "2.1.339"}]
    sdir = _kit_store(tmp_path, main, agents={"a": helper})
    usage = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))
    assert usage["ccVersions"] == ["2.1.339", "2.1.340", "2.1.341"]


def test_kit_usage_counts_every_load_past_the_slash_command_cap(tmp_path, monkeypatch):
    """41 operator loads of one skill are 41 loads with 41 spans, where slashCommands
    keeps SLASH_COMMANDS_CAP (40)."""
    loads = ex.SLASH_COMMANDS_CAP + 1
    rows = [_kit_prompt("10:00:00")]
    for i in range(loads):
        clock = f"10:01:{i:02d}"
        rows.append({**_command("/plan-critic"), "timestamp": _kit_clock(clock)})
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    (sess,) = agg["sessions"]
    entry = sess["kitUsage"]["skills"][_PLAN_CRITIC_ID]
    assert entry["loads"] == {"operator": loads}
    assert len(entry["spans"]) == loads
    assert len(sess["slashCommands"]) == ex.SLASH_COMMANDS_CAP


def test_kit_usage_a_message_typed_while_the_model_worked_ends_a_span(
    tmp_path, monkeypatch
):
    """A queued_command attachment the operator typed is an operator turn and ends the
    span: [1, 11, 0], not [2, 31, 0]."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_skill("k1", "plan-critic", "10:00:10"),
        _kit_result("k1", "10:00:10"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
        {**_midturn("also check the docs"), "timestamp": _kit_clock("10:00:30")},
        _kit_call("c2", "Bash", "10:00:40", {"command": "pwd"}),
        _kit_result("c2", "10:00:41"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["skills"][_PLAN_CRITIC_ID]["spans"] == [[1, 11, 0]]


def test_kit_usage_an_error_in_a_helpers_span_counts_there(tmp_path, monkeypatch):
    """A result marked is_error inside a helper's span counts in that span's errors."""
    helper = [
        {**_A_TASK, "timestamp": _kit_clock("10:00:25")},
        _kit_skill("s1", "task-learnings", "10:00:30"),
        _kit_result("s1", "10:00:30"),
        _kit_call("g1", "Bash", "10:00:35", {"command": "false"}),
        _kit_result("g1", "10:00:36", is_error=True),
    ]
    sdir = _kit_store(tmp_path, [_kit_prompt("10:00:00")], agents={"a": helper})
    skills = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))["skills"]
    assert skills[_TASK_LEARNINGS_ID] == {"loads": {"agent": 1}, "spans": [[1, 6, 1]]}


def test_kit_usage_a_json_value_that_is_not_an_object_is_an_unreadable_line(
    tmp_path, monkeypatch
):
    """A line that is valid JSON but not an object ([1]) counts under unreadableLines."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_call("t1", "Bash", "10:00:10", {"command": "ls"}),
    ]
    sdir = _kit_store(tmp_path, rows)
    with open(sdir / f"{_KIT_SID}.jsonl", "a", encoding="utf-8") as fh:
        fh.write("[1]\n")
    usage = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))
    assert usage["notCounted"] == {"unreadableLines": 1}
    assert usage["tools"]["main"] == {"Bash": 1}


def test_kit_usage_summary_and_progress_records_are_left_alone(tmp_path, monkeypatch):
    """Summary and progress records, which process_session passes over, are neither an
    unknown type nor a call, though a progress record carries a tool_use block."""
    progress = {
        "type": "progress",
        "timestamp": _kit_clock("10:00:05"),
        "data": {
            "message": {
                "type": "assistant",
                "message": {
                    "content": [{"type": "tool_use", "id": "p1", "name": "Read"}]
                },
            }
        },
    }
    rows = [
        {"type": "summary", "summary": "a title", "leafUuid": "u1"},
        _kit_prompt("10:00:00"),
        progress,
        _kit_call("t1", "Bash", "10:00:10", {"command": "ls"}),
    ]
    usage = _kit_usage_of(
        _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    )
    assert usage["notCounted"] == {}
    assert usage["tools"]["main"] == {"Bash": 1}


# --- kit usage, part 2 (schema v10): commands, scripts, programs, Workflow runs, unmeasured -------
# The command, script, program, Workflow-run and unmeasured cases. The console script's commands
# are built from fragments, because tests/test_assets.py forbids that form in every shipped skill
# file, this one included. Every expected number is counted by hand from the case's text.
_CLI = "lemmi" + "-ai-kit"
_LINT_ID = "LAK-C003"
_SPEC_CHECK_ID = "LAK-C008"
_KIT_CMD, _KIT_SCRIPT, _KIT_PROGRAM = "command", "script", "program"


def _uses(command):
    """The uses kit_shell_uses finds in one Bash command, which must leave nothing open."""
    uses, unclosed = ex.kit_shell_uses(command)
    assert unclosed == [], command
    return uses


_TC23_ROWS = [
    pytest.param(
        'uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit '
        "lint learnings --project .ai/tmp/project",
        [(_KIT_CMD, "lint", "learnings")],
        id="a-uv-run-module-lint-learnings",
    ),
    pytest.param(
        _CLI + " audit-skills --fail-on major",
        [(_KIT_CMD, "audit-skills", None)],
        id="b-console-script",
    ),
    pytest.param(
        "PYTHONDONTWRITEBYTECODE=1 uv run python -B -m lemmi_ai_kit publish-check",
        [(_KIT_CMD, "publish-check", None)],
        id="c-assignment-before-uv-run",
    ),
    pytest.param(
        "python3 plugins/core/skills/task-learnings/scripts/extract_sessions.py out "
        "--session current",
        [(_KIT_SCRIPT, "task-learnings/extract_sessions.py", None)],
        id="d-skill-script",
    ),
    pytest.param(
        r'uv tool run --python "~=3.11" python -B -E ..\skills\task-learnings\scripts\sample.py',
        [(_KIT_SCRIPT, "task-learnings/sample.py", None)],
        id="e-skill-script-with-backslashes",
    ),
    pytest.param(
        "git status --porcelain && pytest -q",
        [(_KIT_PROGRAM, "git", None), (_KIT_PROGRAM, "pytest", None)],
        id="f-two-programs",
    ),
    pytest.param(
        "/usr/bin/git log -1", [(_KIT_PROGRAM, "git", None)], id="g-path-stripped"
    ),
    pytest.param(
        "cat <<'EOF' > f\n" + _CLI + " lint learnings\nEOF",
        [(_KIT_PROGRAM, "cat", None)],
        id="h-heredoc-body-is-no-command",
    ),
    pytest.param(
        'echo "python -m lemmi_ai_kit lint learnings"',
        [(_KIT_PROGRAM, "echo", None)],
        id="i-quoted-text-is-no-command",
    ),
    pytest.param(
        'bash -c "' + _CLI + ' lint handoffs"',
        [(_KIT_PROGRAM, "bash", None)],
        id="j-a-shell-is-the-program",
    ),
    pytest.param(
        "python -m lemmi_ai_kit usage table --project .ai/tmp/project --since 2027-01-04 "
        "--until 2027-01-17",
        [(_KIT_CMD, "usage", None)],
        id="k-usage",
    ),
    # Controls for rows h, i and j: the same text outside the heredoc body and the quotes is a
    # support-CLI run, so the three rows above can fail.
    pytest.param(
        _CLI + " lint learnings",
        [(_KIT_CMD, "lint", "learnings")],
        id="h-control-the-body-line-as-a-command",
    ),
    pytest.param(
        "python -m lemmi_ai_kit lint learnings",
        [(_KIT_CMD, "lint", "learnings")],
        id="i-control-unquoted",
    ),
    pytest.param(
        _CLI + " lint handoffs",
        [(_KIT_CMD, "lint", "handoffs")],
        id="j-control-unquoted",
    ),
]


@pytest.mark.parametrize(("command", "expected"), _TC23_ROWS)
def test_tc23_a_command_is_a_cli_run_a_skill_script_or_a_program(command, expected):
    """Each row of the decision table: a support-CLI run (lint with its target), a
    skill-script run with either separator, or a program by its name; a heredoc body and quoted
    text are no command."""
    assert (ex.KIT_COMMAND, ex.KIT_SCRIPT, ex.KIT_PROGRAM) == (
        _KIT_CMD,
        _KIT_SCRIPT,
        _KIT_PROGRAM,
    )
    assert _uses(command) == expected


@pytest.mark.parametrize(
    "command",
    [
        "M=( [a]=hunter2 hunter3 ) && git push",
        "M=(\n  hunter2\n  hunter3 # a note\n)\ngit push",
        "M+=(if (hunter2|hunter3) x); git push",
        'if [[ $P == a && hunter2 == "$P" || $P =~ ^(hunter2|b)$ ]]; then git push; fi',
        "case $P in (hunter2) ;; hunter3|b) git push;; esac",
        "$(case $P in\n hunter2) ;;\n hunter3|b) git push ;; esac)",
        "git push *.(hunter2|hunter3)(N)",
        "git push (hunter2|hunter3)*",
        "git $() (hunter2)",
        "MY-KEY=hunter2 git push",
        "env MY-KEY=hunter2 git push",
        "MY-VAR=hunter2 git push",
        "env MY-VAR=hunter2 git push",
    ],
)
def test_a_value_is_never_the_name_of_a_program(command):
    """What stands in an array, a glob, a `case` pattern or `[[ ... ]]` is no command; the word that
    Bash takes for the program in the last four rows counts, without its name, also where the name
    has no word of a secret in it."""
    names = [ex._kit_key(name, kind) for kind, name, _ in _uses(command)]
    assert names == (["_other"] if "MY-" in command else ["git"])


@pytest.mark.parametrize(
    "command",
    [
        "f() (git push)",
        "f () (git push)",
        "f ( ) (git push)",
        "function f () (git push)",
        "function f (git push)",
        "f() { (git push) }",
        "function f { (git push) }",
        "f(){ (git push) }",
        "M=($(git push))",
        "[[ -n $(git push) ]]",
        "[[ -f a ]]; git push",
        "[[ -f a ]]\ngit push",
        "echo <(git push)",
        "case $P in a) git push;; esac",
        "case $P in a) case $Q in b) ;; esac;; (c) git push; esac",
        "coproc (git push)",
        "coproc NAME (git push)",
    ],
)
def test_a_command_beside_values_still_counts(command):
    """The control of the test above."""
    assert (_KIT_PROGRAM, "git", None) in _uses(command)


_TC23_MORE_SHAPES = [
    pytest.param(
        "uv run --with x -m lemmi_ai_kit lint learnings",
        [(_KIT_CMD, "lint", "learnings")],
        id="uv-run-module-flag",
    ),
    pytest.param(
        # a quoted drive-letter interpreter path: Bash keeps its backslashes
        '"C:\\Python311\\python.exe" -m lemmi_ai_kit spec-check',
        [(_KIT_CMD, "spec-check", None)],
        id="windows-python-exe",
    ),
    pytest.param(
        "cd plugins && " + _CLI + " lint handoffs",
        [(_KIT_PROGRAM, "cd", None), (_KIT_CMD, "lint", "handoffs")],
        id="cd-then-lint",
    ),
    pytest.param(
        "(cd plugins && " + _CLI + " lint handoffs) | tee log",
        [
            (_KIT_PROGRAM, "cd", None),
            (_KIT_CMD, "lint", "handoffs"),
            (_KIT_PROGRAM, "tee", None),
        ],
        id="a-subshell-is-no-program-its-commands-are",
    ),
    pytest.param(
        "ls; git diff || make test | grep ok",
        [
            (_KIT_PROGRAM, "ls", None),
            (_KIT_PROGRAM, "git", None),
            (_KIT_PROGRAM, "make", None),
            (_KIT_PROGRAM, "grep", None),
        ],
        id="list-and-or-pipe",
    ),
    pytest.param(
        "for f in a b; do python -B $f; done",
        [(_KIT_PROGRAM, "python", None)],
        id="reserved-words-are-no-program",
    ),
    pytest.param(
        "case $x in a|b) git status ;; *) ls ;; esac",
        [(_KIT_PROGRAM, "git", None), (_KIT_PROGRAM, "ls", None)],
        id="case-patterns-are-no-program",
    ),
    pytest.param(
        "uv run --no-project plugins/core/skills/sample-skill/scripts/run_it.py",
        [(_KIT_SCRIPT, "sample-skill/run_it.py", None)],
        id="uv-run-of-a-skill-script",
    ),
    pytest.param(
        "python -c 'import sys' && python -B -m pytest -q",
        [(_KIT_PROGRAM, "python", None), (_KIT_PROGRAM, "python", None)],
        id="python-without-the-kit-module",
    ),
    pytest.param("FOO=1 BAR=2", [], id="assignments-alone-run-nothing"),
]


@pytest.mark.parametrize(("command", "expected"), _TC23_MORE_SHAPES)
def test_tc23_more_shapes_of_a_command(command, expected):
    """More shapes: a module run through `uv run -m`, a Windows interpreter, a `cd` before
    a CLI run, a subshell, a list with `;`, `||` and a pipe, Bash's reserved words, a `case`
    branch's patterns, `uv run` of a skill script and Python with no kit module."""
    assert _uses(command) == expected


_TC24_WRAPPED = [
    "uv run pytest -q",
    "env -i FOO=1 BAR=2 pytest -q",
    "time pytest -q",
    "time -p pytest -q",
    "nice -n 10 pytest -q",
    "nice -10 pytest -q",
    "FOO=1 /usr/local/bin/env BAR=2 nice time uv --quiet run --no-sync pytest -q",
    "uv run --python 3.11 --with pytest-xdist -- pytest -q",
]


@pytest.mark.parametrize("command", _TC24_WRAPPED)
def test_tc24_a_wrapper_is_stripped_to_the_program_it_runs(command):
    """`uv run` with its options, `env` with its assignments, `time` and `nice` are
    stripped, and the program they run is counted."""
    assert _uses(command) == [(_KIT_PROGRAM, "pytest", None)]


def test_tc24_the_wrappers_alone_and_uv_without_run_are_programs():
    """Control: a wrapper that runs nothing, and `uv` with a command other than `run`, is
    itself the program, so the stripping above is what made pytest the program."""
    assert _uses("uv sync --dev") == [(_KIT_PROGRAM, "uv", None)]
    assert _uses("env") == [(_KIT_PROGRAM, "env", None)]
    assert _uses("uv run --no-project") == [(_KIT_PROGRAM, "uv", None)]


def test_tc24_each_uv_option_that_takes_a_value_consumes_it():
    """The table: every option UV_VALUE_OPTIONS names takes the next word as its value,
    so the program after it is counted; an option the table does not name takes none, so the
    word after it is the program, which is the control that shows the table is what reads the
    value."""
    for option in sorted(ex.UV_VALUE_OPTIONS):
        command = f"uv run {option} value-word pytest -q"
        assert _uses(command) == [(_KIT_PROGRAM, "pytest", None)], option
        assert _uses(f"uv {option} value-word run pytest") == [
            (_KIT_PROGRAM, "pytest", None)
        ], option
    assert _uses("uv run --zz-not-an-option value-word pytest") == [
        (_KIT_PROGRAM, "value-word", None)
    ]
    assert _uses("uv run --no-project pytest") == [(_KIT_PROGRAM, "pytest", None)]
    # 47 options (4 of them hidden), 6 of them with a short form too
    assert len(ex.UV_VALUE_OPTIONS) == 53


# The form the kit prints for its skill scripts, and the form it printed before.
_PRINTED_FORM = 'uv tool run --python "~=3.11" python -B -E'
_OLD_PRINTED_FORM = "uv run --no-project python -B"
_A_SKILL_SCRIPT = "plugins/core/skills/post-task-review/scripts/close_state.py"
_ITS_USE = [(_KIT_SCRIPT, "post-task-review/close_state.py", None)]


@pytest.mark.parametrize(
    "command",
    [
        f'{_PRINTED_FORM} "{_A_SKILL_SCRIPT}" --json',
        f'{_OLD_PRINTED_FORM} "{_A_SKILL_SCRIPT}" --json',
        f"uv --cache-dir c tool --quiet run --with x python -B {_A_SKILL_SCRIPT}",
    ],
    ids=["printed-form", "old-form", "uv-options-around-tool"],
)
def test_a_skill_script_counts_however_uv_started_it(command):
    """`uv tool run [options] python … <skill script>` is a run of that script, as the old
    printed form (_OLD_PRINTED_FORM) is: the retrospective counts kit scripts in both forms.
    uv's own options may stand before `tool` and between `tool` and `run`."""
    assert _uses(command) == _ITS_USE


def test_uv_tool_run_counts_the_tool_it_runs():
    """`uv tool run` of another tool counts that tool, so `python` is not assumed; `uv tool`
    with another command, and `uv tool run` with nothing to run, is uv itself (the control)."""
    assert _uses("uv tool run ruff check") == [(_KIT_PROGRAM, "ruff", None)]
    assert _uses("uv tool run --from ruff==0.1 ruff check") == [
        (_KIT_PROGRAM, "ruff", None)
    ]
    assert _uses("uv tool list") == [(_KIT_PROGRAM, "uv", None)]
    assert _uses("uv tool run") == [(_KIT_PROGRAM, "uv", None)]


def test_each_uv_tool_run_option_that_takes_a_value_consumes_it():
    """Every option UV_TOOL_RUN_VALUE_OPTIONS names takes the next word as its value, so the
    script after `python` is counted; an option it does not name takes none, so the word after
    it is the program: the control that shows the table is what reads the value. The table is
    UV_VALUE_OPTIONS and the seven that `uv tool run --help` (uv 0.13.13) adds."""
    for option in sorted(ex.UV_TOOL_RUN_VALUE_OPTIONS):
        command = f"uv tool run {option} value-word python -B {_A_SKILL_SCRIPT}"
        assert _uses(command) == _ITS_USE, option
    assert _uses(
        f"uv tool run --zz-not-an-option value-word python -B {_A_SKILL_SCRIPT}"
    ) == [(_KIT_PROGRAM, "value-word", None)]
    added = ex.UV_TOOL_RUN_VALUE_OPTIONS - ex.UV_VALUE_OPTIONS
    assert added == {
        "--from",
        "--constraints",
        "-c",
        "--overrides",
        "--build-constraints",
        "-b",
        "--torch-backend",
    }
    assert ex.UV_VALUE_OPTIONS <= ex.UV_TOOL_RUN_VALUE_OPTIONS


def test_a_kit_script_in_the_printed_form_is_no_build_or_test_loop():
    """TEST_BUILD_RE lists `uv run`, so a repeated kit script in the old printed form counted as a
    build or test loop (the control); the printed form names `uv tool run`, which it does not
    list, as the schema page says."""
    assert ex.TEST_BUILD_RE.search(f'{_OLD_PRINTED_FORM} "{_A_SKILL_SCRIPT}"')
    assert not ex.TEST_BUILD_RE.search(f'{_PRINTED_FORM} "{_A_SKILL_SCRIPT}"')


def test_tc25_an_error_result_counts_for_every_kit_command_of_the_call(
    tmp_path, monkeypatch
):
    """One Bash call running lint learnings and spec-check whose result is an error: lint
    (target learnings) 1 error and spec-check 1 error, not the last command only. The same call
    with a clean result, in a second session, counts no error."""
    command = f"{_CLI} lint learnings && {_CLI} spec-check"
    erred_sid = "kitu025a-0000-0000-0000-000000000000"
    clean_sid = "kitu025b-0000-0000-0000-000000000000"
    for sid, is_error in ((erred_sid, True), (clean_sid, False)):
        rows = [
            _kit_prompt("10:00:00"),
            _kit_call("b1", "Bash", "10:00:01", {"command": command}),
            _kit_result("b1", "10:00:02", is_error=is_error),
        ]
        sdir = _kit_store(tmp_path, rows, sid=sid)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg, erred_sid)["commands"] == {
        _LINT_ID: {
            "main": 1,
            "errors": 1,
            "targets": {"learnings": {"main": 1, "errors": 1}},
        },
        _SPEC_CHECK_ID: {"main": 1, "errors": 1},
    }
    assert _kit_usage_of(agg, clean_sid)["commands"] == {
        _LINT_ID: {"main": 1, "targets": {"learnings": {"main": 1}}},
        _SPEC_CHECK_ID: {"main": 1},
    }


def test_tc26_an_unterminated_quote_is_an_unparsed_command(tmp_path, monkeypatch):
    """A Bash command with an unterminated quote beside one readable Read call:
    unparsedCommands 1, the Read counted, nothing of the command counted, and the run exits as
    it does without the command. A closed quote (the control) is no unparsed command."""
    read = [
        _kit_call("r1", "Read", "10:00:03", {"file_path": "a.py"}),
        _kit_result("r1", "10:00:04"),
    ]
    codes, usages = {}, {}
    for name, command in (
        ("open", 'echo "unterminated'),
        ("closed", 'echo "terminated"'),
        ("none", None),
    ):
        rows = [_kit_prompt("10:00:00")]
        if command is not None:
            rows += [
                _kit_call("b1", "Bash", "10:00:01", {"command": command}),
                _kit_result("b1", "10:00:02"),
            ]
        sdir = _kit_store(tmp_path, rows + read, folder=name)
        out = tmp_path / f"out-{name}"
        codes[name] = _task_run(sdir, out, monkeypatch)
        agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
        usages[name] = _kit_usage_of(agg)
    assert codes == {"open": 0, "closed": 0, "none": 0}
    assert usages["open"]["notCounted"] == {"unparsedCommands": 1}
    assert usages["open"]["tools"]["main"] == {"Bash": 1, "Read": 1}
    assert usages["open"]["programs"] == {}
    assert usages["closed"]["notCounted"] == {}
    assert usages["closed"]["programs"] == {"echo": {"main": 1}}


_OPEN_AND_CLOSED = [
    ("Bash", "echo 'a", ["quote"]),
    ("Bash", "echo 'a'", []),
    ("Bash", "echo $'a\\'", ["quote"]),
    ("Bash", "echo $'a\\'b'", []),
    ("Bash", 'echo "a', ["quote"]),
    ("Bash", 'echo "a"', []),
    ("Bash", "echo $(ls", ["substitution"]),
    ("Bash", "echo $(ls)", []),
    ("Bash", "echo `ls", ["substitution"]),
    ("Bash", "echo `ls`", []),
    ("Bash", "(ls", ["substitution"]),
    ("Bash", "(ls)", []),
    ("Bash", "cat <<EOF\nbody", ["heredoc"]),
    ("Bash", "cat <<EOF", ["heredoc"]),
    ("Bash", "cat <<EOF\nbody\nEOF", []),
    ("Bash", "cat <<-EOF\n\tbody\n\tEOF\necho 'a", ["quote"]),
    ("PowerShell", "Write-Output 'a''", ["quote"]),
    ("PowerShell", "Write-Output 'a'''", []),
]


@pytest.mark.parametrize(("tool", "command", "left"), _OPEN_AND_CLOSED)
def test_tc26_the_scan_reports_what_it_leaves_open_and_lists_the_same(
    tool, command, left
):
    """The scan's out-argument: _shell_commands reports a quote, a substitution,
    a group or a heredoc body that never closes, and nothing for the closed control beside each;
    what it lists is the same with the out-argument and without it."""
    found = []
    assert ex._shell_commands(tool, command, found) == ex._shell_commands(tool, command)
    assert found == left


# The pairs below were written by running each pattern of the WORKFLOW_KINDS list, first match
# winning, over one name chosen for each pattern; the last five names carry the alternatives the
# classifier leaves out.
_TC27_PAIRS = [
    ("sample-build", "1 build code"),
    ("code-fix", "2 fix rounds (code)"),
    ("apply-changes", "4 write/edit specs"),
    ("runbook-check", "7 review PR texts/runbooks/stack"),
    ("readme-check", "6 review shipped docs"),
    ("plan-critic", "5 review specs/plans"),
    ("cold-read", "3 review code/branch"),
    ("wave-two", "4 write/edit specs"),
    ("research-sources", "8 research/analysis"),
    ("run2", "unclassified"),
    ("task7-cold", "unclassified"),
    ("merge-stack", "unclassified"),
    ("stack", "unclassified"),
    ("rows-3", "unclassified"),
]


def test_tc27_each_workflow_name_gets_the_kind_of_its_first_matching_pattern():
    """One name per generic pattern of WORKFLOW_KINDS gets that pattern's kind, in the
    list's order; run2, task7-cold and merge-stack (and stack and rows-) are unclassified,
    because their alternatives were left out; a run with no name is unnamed. Each of the nine
    patterns is the first match of exactly one name, so a reordered list fails."""
    assert [(name, ex.workflow_kind(name)) for name, _ in _TC27_PAIRS] == _TC27_PAIRS
    assert ex.workflow_kind(None) == ex.workflow_kind("") == "unnamed"
    assert ex.workflow_kind("SAMPLE-BUILD") == "1 build code"
    first = [
        next(i for i, (p, _) in enumerate(ex.WORKFLOW_KINDS) if re.search(p, name))
        for name, kind in _TC27_PAIRS
        if kind != "unclassified"
    ]
    assert first == list(range(len(ex.WORKFLOW_KINDS)))


def _kit_workflow_result(call_id, clock, **result):
    """The result of a Workflow call, with the record-level toolUseResult `result`."""
    return {**_kit_result(call_id, clock), "toolUseResult": result}


def test_tc28_a_workflow_run_is_counted_by_the_kind_of_its_name(tmp_path, monkeypatch):
    """Three runs: the result's workflowName sample-build (the inline script's meta names
    sample-review, and the result's name wins), workflowName null with the meta name
    sample-review, and neither: the build kind 1, the review kind 1, unnamed 1, and no run name
    anywhere in kitUsage, though the transcript holds both."""
    meta = "export const meta = {\n  name: 'sample-review',\n  description: 'x',\n}\n"
    rows = [
        _kit_prompt("10:00:00"),
        _kit_call("w1", "Workflow", "10:00:01", {"script": meta}),
        _kit_workflow_result(
            "w1", "10:00:02", workflowName="sample-build", runId="wf_r1"
        ),
        _kit_call("w2", "Workflow", "10:00:03", {"script": meta, "args": {}}),
        _kit_workflow_result("w2", "10:00:04", workflowName=None, runId="wf_r2"),
        _kit_call("w3", "Workflow", "10:00:05", {"scriptPath": "wf/run.js"}),
        _kit_workflow_result("w3", "10:00:06", runId="wf_r3"),
    ]
    sdir = _kit_store(tmp_path, rows)
    usage = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))
    assert usage["workflows"] == {
        "1 build code": {"main": 1},
        "3 review code/branch": {"main": 1},
        "unnamed": {"main": 1},
    }
    text = (sdir / f"{_KIT_SID}.jsonl").read_text(encoding="utf-8")
    written = json.dumps(usage)
    for name in ("sample-build", "sample-review"):
        assert name in text, name
        assert name not in written, name


def test_tc28_calls_are_counted_in_the_thread_that_made_them(tmp_path, monkeypatch):
    """Threads: a Bash call and a Workflow run in an Agent-tool helper, a Bash call in a
    Workflow agent, and a main-thread Bash call that has no result record: each in its thread,
    and the call with no result counts no error."""
    main = [
        _kit_prompt("10:00:00"),
        _kit_call("m1", "Bash", "10:00:01", {"command": "ls"}),
    ]
    agent = [
        _A_TASK,
        _kit_call("a1", "Bash", "10:00:02", {"command": "git status"}),
        _kit_result("a1", "10:00:03", is_error=True),
        _kit_call("a2", "Workflow", "10:00:04", {"scriptPath": "wf/b.js"}),
        _kit_workflow_result("a2", "10:00:05", workflowName="x-build", runId="wf_a"),
    ]
    workflow = [
        _A_TASK,
        _kit_call("f1", "Bash", "10:00:06", {"command": "pytest -q"}),
        _kit_result("f1", "10:00:07"),
    ]
    sdir = _kit_store(tmp_path, main, agents={"a": agent}, workflows={"b": workflow})
    usage = _kit_usage_of(_run(sdir, tmp_path / "out", monkeypatch))
    assert usage["programs"] == {
        "git": {"agent": 1, "errors": 1},
        "ls": {"main": 1},
        "pytest": {"workflow": 1},
    }
    assert usage["workflows"] == {"1 build code": {"agent": 1}}


def test_tc29_a_resumed_run_is_counted_once(tmp_path, monkeypatch):
    """A run, then its resume (resumeFromRunId set to it, the same runId): 1 run, not 2.
    A second call whose result repeats the runId is 1 run too; two runs with two runIds (the
    control) are 2."""
    shapes = {
        "kitu029a-0000-0000-0000-000000000000": (
            {"resumeFromRunId": "wf_r1", "scriptPath": "wf/a.js"},
            "wf_r1",
            1,
        ),
        "kitu029b-0000-0000-0000-000000000000": ({"scriptPath": "wf/a.js"}, "wf_r1", 1),
        "kitu029c-0000-0000-0000-000000000000": ({"scriptPath": "wf/a.js"}, "wf_r2", 2),
    }
    for sid, (second, run_id, _) in shapes.items():
        rows = [
            _kit_prompt("10:00:00"),
            _kit_call("w1", "Workflow", "10:00:01", {"scriptPath": "wf/a.js"}),
            _kit_workflow_result(
                "w1", "10:00:02", workflowName="sample-build", runId="wf_r1"
            ),
            _kit_call("w2", "Workflow", "10:00:03", second),
            _kit_workflow_result(
                "w2", "10:00:04", workflowName="sample-build", runId=run_id
            ),
        ]
        sdir = _kit_store(tmp_path, rows, sid=sid)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    for sid, (_, _, runs) in shapes.items():
        assert _kit_usage_of(agg, sid)["workflows"] == {"1 build code": {"main": runs}}


def test_tc34_a_listed_session_that_cannot_be_read_is_named_in_unmeasured(
    tmp_path, monkeypatch
):
    """Task mode with A (present), B (no file) and D (a folder named as a transcript, which
    cannot be opened): unmeasured names B (no transcript) and D (unreadable) in the order given,
    A is counted, and the run exits 5 as the task-mode test of a missing session pins. With A
    and C both present (the control) the list is empty and the run exits 0."""
    sid_a = "kitu034a-0000-0000-0000-000000000000"
    sid_b = "kitu034b-0000-0000-0000-000000000000"
    sid_c = "kitu034c-0000-0000-0000-000000000000"
    sid_d = "kitu034d-0000-0000-0000-000000000000"
    rows = [
        _kit_prompt("10:00:00"),
        _kit_call("t1", "Bash", "10:00:01", {"command": "ls"}),
    ]
    sdir = _kit_store(tmp_path, rows, sid=sid_a)
    _kit_store(tmp_path, rows, sid=sid_c)
    (sdir / f"{sid_d}.jsonl").mkdir()
    out = tmp_path / "out"
    listed = ("--session", sid_a, "--session", sid_b, "--session", sid_d)
    code = _task_run(sdir, out, monkeypatch, *listed)
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    assert code == ex.EXIT_UNMEASURED == 5
    assert agg["unmeasured"] == [
        {"sessionId": sid_b, "reason": "no transcript"},
        {"sessionId": sid_d, "reason": "unreadable"},
    ]
    assert [s["sessionId"] for s in agg["sessions"]] == [sid_a]
    assert _kit_usage_of(agg, sid_a)["programs"] == {"ls": {"main": 1}}
    control = tmp_path / "control"
    listed = ("--session", sid_a, "--session", sid_c)
    assert _task_run(sdir, control, monkeypatch, *listed) == 0
    agg = json.loads((control / "aggregate.json").read_text(encoding="utf-8"))
    assert agg["unmeasured"] == []


def test_tc35_a_window_session_with_no_user_message_is_named_in_unmeasured(
    tmp_path, monkeypatch
):
    """Window mode with C (no user message) and D (one): C is in unmeasured and not in
    sessions, D is counted and absent from unmeasured. E, with no user message and outside the
    window, was not asked for and is not listed."""
    sid_c = "kitu035c-0000-0000-0000-000000000000"
    sid_d = "kitu035d-0000-0000-0000-000000000000"
    sid_e = "kitu035e-0000-0000-0000-000000000000"
    sdir = _kit_store(
        tmp_path, [_kit_call("t1", "Bash", "10:00:01", {"command": "ls"})], sid=sid_c
    )
    _kit_store(
        tmp_path,
        [
            _kit_prompt("10:00:00"),
            _kit_call("t1", "Bash", "10:00:01", {"command": "ls"}),
        ],
        sid=sid_d,
    )
    early = _kit_call("t1", "Bash", "10:00:01", {"command": "ls"})
    _kit_store(tmp_path, [{**early, "timestamp": "2026-11-01T10:00:01Z"}], sid=sid_e)
    out = tmp_path / "out"
    assert _task_run(sdir, out, monkeypatch, "--since", "2026-12-01") == 0
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    assert agg["unmeasured"] == [{"sessionId": sid_c, "reason": "no user message"}]
    assert [s["sessionId"] for s in agg["sessions"]] == [sid_d]


# SCHEMA_KEYS at commit 85baa25, the base of the kit-usage build : the keys before v10.
_BASE_SCHEMA_KEYS = {
    "top": [
        "schemaVersion",
        "generatedFor",
        "stats",
        "errorTaxonomy",
        "subAgentErrorTaxonomy",
        "sessions",
        "deepDiveCandidates",
        "subAgentDeepDiveCandidates",
    ],
    "session": [
        "sessionId",
        "title",
        "gitBranch",
        "startTime",
        "endTime",
        "counts",
        "transcriptBytes",
        "toolsUsed",
        "errorsByCategory",
        "behavior",
        "skillInvocations",
        "askUserQuestions",
        "subAgents",
        "transcriptPath",
        "backtrackingMarkers",
        "slashCommands",
        "models",
        "compactions",
        "userRejected",
        "hookDenials",
        "environmentShapes",
        "knowledgeUse",
        "transcriptOmittedBytes",
    ],
}


def test_tc37_the_aggregate_holds_the_base_keys_plus_kit_usage_and_unmeasured(
    tmp_path, monkeypatch
):
    """On test_end_to_end's own store (that test is run here, so its assertions hold
    too), the aggregate's keys are the base commit's plus the top-level unmeasured, each
    session's are the base commit's plus kitUsage and v14's cutReplies, and the schema version is
    above 8. The
    store's session with no user message, which that test has the walk skip, is the one
    unmeasured item."""
    test_end_to_end(tmp_path, monkeypatch)
    agg = json.loads((tmp_path / "out" / "aggregate.json").read_text(encoding="utf-8"))
    assert set(agg) == set(_BASE_SCHEMA_KEYS["top"]) | {"unmeasured"}
    assert agg["sessions"]
    for sess in agg["sessions"]:
        added = {"kitUsage", "cutReplies"}
        assert set(sess) == set(_BASE_SCHEMA_KEYS["session"]) | added
    assert agg["schemaVersion"] == ex.SCHEMA_VERSION > 8
    assert agg["unmeasured"] == [
        {"sessionId": "bbbbbbbb-0000", "reason": "no user message"}
    ]
    # The extractor's own schema check fires at a planted aggregate that lacks the new top-level
    # key (round 2, item 13 d: the comparison that stood here could never fail).
    planted = {key: value for key, value in agg.items() if key != "unmeasured"}
    with pytest.raises(ValueError, match="unmeasured"):
        ex._validate_schema(planted)
    ex._validate_schema(agg)  # the control: the aggregate as written passes


def test_tc23_a_name_that_does_not_fit_a_counts_key_is_counted_under_other(
    tmp_path, monkeypatch
):
    """Keys: a program name of 81 characters, one that starts
    with `~` and one that holds `..` are counted under _other, with their uses and errors; one of
    80 characters keeps its name; `lint --help` has no target (round 2, item 11: an option is no
    target); a subcommand that does not fit goes to unregistered.commands as _other, beside
    zz-sample-sub, which fits."""
    long_ok = "q" * 80
    commands = [
        ("p" * 81 + " -x", True),
        ("~tool run", False),
        ("tool..x run", False),
        (long_ok, False),
        (f"{_CLI} lint --help", False),
        ("python -m lemmi_ai_kit ..x", False),
        ("python -m lemmi_ai_kit zz-sample-sub table", False),
    ]
    rows = [_kit_prompt("10:00:00")]
    for i, (command, is_error) in enumerate(commands):
        rows += [
            _kit_call(f"b{i}", "Bash", f"10:00:{2 * i + 1:02d}", {"command": command}),
            _kit_result(f"b{i}", f"10:00:{2 * i + 2:02d}", is_error=is_error),
        ]
    usage = _kit_usage_of(
        _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    )
    assert usage["programs"] == {
        "_other": {"main": 3, "errors": 1},
        long_ok: {"main": 1},
    }
    assert usage["commands"] == {_LINT_ID: {"main": 1}}
    assert usage["unregistered"]["commands"] == {"_other": 1, "zz-sample-sub": 1}
    assert usage["notCounted"] == {"unmappedNames": 2}
    keyed = ("programs", "commands", "scripts")
    keys = [key for part in keyed for key in _kit_keys(usage[part])]
    keys += list(usage["unregistered"]["commands"])
    assert keys and all(ex.KIT_KEY_RE.fullmatch(key) for key in keys), keys
    for name in ("p" * 81, "~tool", "tool..x", "..x"):
        assert ex._kit_key(name) == "_other", name


def test_tc36_an_unreadable_registry_keeps_the_cli_runs_by_name(tmp_path):
    """Commands: with the manifest absent, the support-CLI runs are kept by subcommand
    name in commandsByName, lint with its target, and neither commands nor unregistered is
    written; with it present (the control) they are keyed by id, and zz-sample-sub, which the registry
    does not hold, is unregistered."""
    rows = [
        _kit_prompt("10:00:00"),
        _kit_call("b1", "Bash", "10:00:01", {"command": f"{_CLI} lint learnings"}),
        _kit_result("b1", "10:00:02"),
        _kit_call(
            "b2",
            "Bash",
            "10:00:03",
            {"command": "python -m lemmi_ai_kit zz-sample-sub x"},
        ),
        _kit_result("b2", "10:00:04"),
    ]
    sdir = _kit_store(tmp_path, rows)
    plugin = tmp_path / "layout" / "plugins" / "core"
    scripts = plugin / "skills" / "task-learnings" / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / "extract_sessions.py"
    shutil.copyfile(ex.__file__, script)
    manifest = plugin / ex.KIT_MANIFEST
    manifest.parent.mkdir(parents=True)
    shutil.copyfile(Path(ex.__file__).parents[3] / ex.KIT_MANIFEST, manifest)
    code, present = _kit_run_copy(script, sdir, tmp_path / "cwd")
    assert code == 0
    read = _kit_usage_of(present)
    assert read["commands"] == {
        _LINT_ID: {"main": 1, "targets": {"learnings": {"main": 1}}}
    }
    assert read["unregistered"]["commands"] == {"zz-sample-sub": 1}
    manifest.unlink()
    code, absent = _kit_run_copy(script, sdir, tmp_path / "cwd")
    assert code == 0
    usage = _kit_usage_of(absent)
    assert usage["commandsByName"] == {
        "lint": {"main": 1, "targets": {"learnings": {"main": 1}}},
        "zz-sample-sub": {"main": 1},
    }
    assert not {"commands", "unregistered"} & set(usage)
    assert usage["programs"] == read["programs"] == {}


# --- kit usage: the second fix round's cases -----------------------------------------
# Each case below failed, or could not fail, on the pass before the round; the comment of each names
# the item of the round's findings list it answers. A drive-letter Windows path names no real user: `someone`.
_SOMEONE = "C:\\Users\\someone"


def _kit_usage_without_registry(tmp_path, sdir):
    """sessions[].kitUsage of every session over `sdir`, from a copy of the extractor whose plugin
    has no manifest, so that the registry reads "not read" and loads are kept by name."""
    scripts = tmp_path / "bare" / "plugins" / "core" / "skills" / "x" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copyfile(ex.__file__, scripts / "extract_sessions.py")
    code, agg = _kit_run_copy(scripts / "extract_sessions.py", sdir, tmp_path / "cwd")
    assert code == 0
    usages = {s["sessionId"]: s["kitUsage"] for s in agg["sessions"]}
    assert {u["registryReason"] for u in usages.values()} == {"manifest absent"}
    return usages


def test_kit_usage_a_held_command_at_the_end_or_before_an_assistant_record_is_a_load(
    tmp_path, monkeypatch
):
    """Item 2: an unmapped slash command that is the transcript's last record, or that only an
    assistant record follows, is a load: odd-cmd 1 under unregistered.skills in each session;
    with the registry not read its spans are [0, 0, 0] and [1, 11, 0]."""
    command = {**_command("/odd-cmd"), "timestamp": _kit_clock("10:00:10")}
    end_sid = "kitu2a01-0000-0000-0000-000000000000"
    next_sid = "kitu2a02-0000-0000-0000-000000000000"
    stores = {
        end_sid: [_kit_prompt("10:00:00"), command],
        next_sid: [
            _kit_prompt("10:00:00"),
            command,
            _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
            _kit_result("c1", "10:00:21"),
        ],
    }
    for sid, rows in stores.items():
        sdir = _kit_store(tmp_path, rows, sid=sid)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    for sid in stores:
        usage = _kit_usage_of(agg, sid)
        assert usage["unregistered"] == {"skills": {"odd-cmd": 1}}, sid
        assert usage["notCounted"] == {"unmappedNames": 1}, sid
    by_name = _kit_usage_without_registry(tmp_path, sdir)
    assert {sid: usage["skillsByName"] for sid, usage in by_name.items()} == {
        end_sid: {"odd-cmd": {"loads": {"operator": 1}, "spans": [[0, 0, 0]]}},
        next_sid: {"odd-cmd": {"loads": {"operator": 1}, "spans": [[1, 11, 0]]}},
    }


def test_kit_usage_a_mapped_command_is_a_load_though_local_output_follows(
    tmp_path, monkeypatch
):
    """Item 3: a slash command the registry maps opens its load at once, so a built-in's local
    output after it does not undo the load: plan-critic 1 operator load, span [1, 11, 0]."""
    rows = [
        _kit_prompt("10:00:00"),
        {**_command("/plan-critic"), "timestamp": _kit_clock("10:00:10")},
        _kit_local_output("10:00:11"),
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:21"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    usage = _kit_usage_of(agg)
    assert usage["skills"] == {
        _PLAN_CRITIC_ID: {"loads": {"operator": 1}, "spans": [[1, 11, 0]]}
    }
    assert usage["unregistered"] == {"skills": {}}


def test_kit_usage_a_load_with_no_timestamp_is_timed_from_the_next_stamped_record(
    tmp_path, monkeypatch
):
    """Item 4: a Skill load with no timestamp starts its span at the first stamped record after
    it: a call at 10:00:20 and its result at 10:00:41 give 21 seconds, not 0."""
    load = _kit_skill("k1", "plan-critic", "10:00:10")
    del load["timestamp"]
    rows = [
        _kit_prompt("10:00:00"),
        load,
        _kit_call("c1", "Bash", "10:00:20", {"command": "ls"}),
        _kit_result("c1", "10:00:41"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    assert _kit_usage_of(agg)["skills"][_PLAN_CRITIC_ID]["spans"] == [[1, 21, 0]]


def test_kit_usage_unmapped_names_are_distinct_names_before_the_key_rule(
    tmp_path, monkeypatch
):
    """Item 5: two subcommands that are no key (..x and ..y) are two unmapped names though both
    count under _other; zz-a twice is one: unmappedNames 3."""
    rows = [_kit_prompt("10:00:00")]
    for i, sub in enumerate(("..x", "..y", "zz-a", "zz-a")):
        command = f"python -m lemmi_ai_kit {sub}"
        rows += [
            _kit_call(f"b{i}", "Bash", f"10:00:{2 * i + 1:02d}", {"command": command}),
            _kit_result(f"b{i}", f"10:00:{2 * i + 2:02d}"),
        ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    usage = _kit_usage_of(agg)
    assert usage["unregistered"]["commands"] == {"_other": 2, "zz-a": 2}
    assert usage["notCounted"] == {"unmappedNames": 3}


def test_validate_schema_lets_only_a_session_listed_unmeasured_lack_kit_usage():
    """Item 6: a session with no kitUsage passes the schema check only when `unmeasured` lists
    it; the same aggregate with the list empty is refused."""
    session = dict.fromkeys(ex.SCHEMA_KEYS["session"])
    del session["kitUsage"]
    session["sessionId"] = _KIT_SID
    agg = dict.fromkeys(ex.SCHEMA_KEYS["top"])
    agg["sessions"] = [session]
    agg["unmeasured"] = [{"sessionId": _KIT_SID, "reason": "unreadable"}]
    ex._validate_schema(agg)
    agg["unmeasured"] = []
    with pytest.raises(ValueError, match="kitUsage"):
        ex._validate_schema(agg)


def test_unmeasured_is_grouped_by_reason_each_group_in_the_order_given():
    """Item 15 (the order the schema reference states): task-mode items, sessions whose
    kit-usage pass failed and dropped sessions are grouped by reason (no transcript, unreadable,
    no user message), each group in the order given."""
    task = [
        ("x", f"{ex.UNMEASURED_PROCESSING_ERROR} (RuntimeError)"),
        ("y", ex.UNMEASURED_NO_TRANSCRIPT),
        ("z", ex.UNMEASURED_UNREADABLE),
        ("w", ex.UNMEASURED_NO_TRANSCRIPT),
    ]
    got = ex.unmeasured_sessions(task, ["v"], ["k"])
    assert [(item["sessionId"], item["reason"]) for item in got] == [
        ("y", "no transcript"),
        ("w", "no transcript"),
        ("x", "unreadable"),
        ("z", "unreadable"),
        ("k", "unreadable"),
        ("v", "no user message"),
    ]


_WINDOWS_PYTHON = _SOMEONE + "\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
_WINDOWS_PATH_ROWS = [
    pytest.param(
        _WINDOWS_PYTHON + " -m lemmi_ai_kit lint learnings",
        [(_KIT_CMD, "lint", "learnings")],
        id="unquoted-python-exe",
    ),
    pytest.param(
        f'"{_WINDOWS_PYTHON}" -m lemmi_ai_kit lint learnings',
        [(_KIT_CMD, "lint", "learnings")],
        id="quoted-python-exe",
    ),
    pytest.param(
        _SOMEONE + "\\tools\\mytool.exe --flag",
        [(_KIT_PROGRAM, "mytool.exe", None)],
        id="unquoted-tool",
    ),
    pytest.param(
        # a drive-letter path
        "D:\\tools\\mytool.exe && git status",
        [(_KIT_PROGRAM, "mytool.exe", None), (_KIT_PROGRAM, "git", None)],
        id="another-drive",
    ),
    pytest.param(
        "\\\\host\\share\\tools\\mytool.exe -x",
        [(_KIT_PROGRAM, "mytool.exe", None)],
        id="unc-path",
    ),
    pytest.param(
        # a drive-letter path
        'echo "C:\\dir\\" && git status"',
        [(_KIT_PROGRAM, "echo", None)],
        id="a-drive-path-inside-a-quoted-string-is-left-alone",
    ),
]


@pytest.mark.parametrize(("command", "expected"), _WINDOWS_PATH_ROWS)
def test_kit_usage_an_unquoted_windows_path_keeps_its_separators(command, expected):
    """Item 9: an unquoted drive-letter or UNC path loses no separator to Bash's escape, so the
    interpreter is Python and a tool is its file name; a quoted string is left as Bash reads
    it, an escaped quote inside it included."""
    assert _uses(command) == expected


def test_kit_usage_a_drive_or_a_backslash_in_a_name_counts_under_other(
    tmp_path, monkeypatch
):
    """Item 9: a name that starts with a drive letter or holds a backslash is no key of any
    kind, and no key of a session's kitUsage holds the user name of a Windows path."""
    for name in ("C:UserssomeoneAppData", "C:tool.exe", "a\\b", "d:x"):
        for kind in (ex.KIT_PROGRAM, ex.KIT_SCRIPT, ex.KIT_SKILL, ex.KIT_COMMAND):
            assert ex._kit_key(name, kind) == "_other", (name, kind)
    commands = [
        _WINDOWS_PYTHON + " -m lemmi_ai_kit lint learnings",
        _SOMEONE + "\\tools\\mytool.exe --flag",
        "C:someone.exe -x",
        "python -m lemmi_ai_kit lint " + _SOMEONE + "\\notes.md",
    ]
    rows = [_kit_prompt("10:00:00")]
    for i, command in enumerate(commands):
        rows += [
            _kit_call(f"b{i}", "Bash", f"10:00:{2 * i + 1:02d}", {"command": command}),
            _kit_result(f"b{i}", f"10:00:{2 * i + 2:02d}"),
        ]
    usage = _kit_usage_of(
        _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    )
    assert usage["programs"] == {"_other": {"main": 1}, "mytool.exe": {"main": 1}}
    assert usage["commands"] == {
        _LINT_ID: {
            "main": 2,
            "targets": {"_other": {"main": 1}, "learnings": {"main": 1}},
        }
    }
    assert "someone" not in json.dumps(usage)


def test_kit_key_a_skill_or_command_name_follows_the_strict_rule_a_program_the_ledgers(
    tmp_path, monkeypatch
):
    """Item 10: one key rule per kind. A skill or subcommand name named _other or starting with
    `_`, `[` or `-`, or holding `(` or `@`, counts under _other (no name merges with the
    bucket); the same names but the one with `@` (an address shape, no key of any kind), `[`,
    `g++` and `python3.11` are a program's keys."""
    names = ["_other", "a(b)", "[x]", "-x", "foo@bar"]
    for name in names:
        assert ex._kit_key(name, ex.KIT_SKILL) == "_other", name
        assert ex._kit_key(name, ex.KIT_COMMAND) == "_other", name
    for name in [*names[:-1], "[", "g++", "python3.11"]:
        assert ex._kit_key(name, ex.KIT_PROGRAM) == name, name
    assert ex._kit_key("foo@bar", ex.KIT_PROGRAM) == "_other"
    assert ex._kit_key("lemmi-ai-kit-core:plan-critic", ex.KIT_SKILL) != "_other"
    assert _uses("[ -f a ] && g++ -o a a.c && python3.11 -V") == [
        (_KIT_PROGRAM, "[", None),
        (_KIT_PROGRAM, "g++", None),
        (_KIT_PROGRAM, "python3.11", None),
    ]
    rows = [_kit_prompt("10:00:00")]
    for i, name in enumerate(names):
        rows.append(_kit_skill(f"k{i}", name, f"10:00:{10 + i:02d}"))
    usage = _kit_usage_of(
        _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    )
    assert usage["unregistered"] == {"skills": {"_other": len(names)}}
    assert usage["notCounted"] == {"unmappedNames": len(names)}


_LINT_TARGET_ROWS = [
    ("--project x learnings", "learnings"),
    ("--project=x learnings", "learnings"),
    ("--since 2026-01-01 --list-entries handoffs", "handoffs"),
    ("--stand-in 'a b=c' --print-digest p handoffs FILE", "handoffs"),
    ("--resolve-anchors --check-digests -- handoffs", "handoffs"),
    ("learnings --project x", "learnings"),
    ("--project x", None),
    ("--help", None),
    ("-h", None),
]


@pytest.mark.parametrize(("rest", "target"), _LINT_TARGET_ROWS)
def test_kit_usage_lint_target_is_the_first_word_past_lints_options(rest, target):
    """Item 11: lint's options, and the value of each option that takes one, are no target; the
    first word left is, and with none left there is none."""
    for runner in (_CLI, "python -m lemmi_ai_kit"):
        assert _uses(f"{runner} lint {rest}") == [(_KIT_CMD, "lint", target)], runner


def test_kit_lint_options_are_the_cli_parsers_own(monkeypatch):
    """Item 11: KIT_LINT_OPTIONS names every option of the support CLI's `lint` parser, and says
    of each whether it takes a value, as cli._build_parser() builds them."""
    # Sets an input the import reads: the package sits inside the plugin payload.
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.syspath_prepend(str(_CORE_SRC))
    cli = importlib.import_module("lemmi_ai_kit.cli")
    subcommands = cli._build_parser()._subparsers._group_actions[0].choices
    actions = subcommands["lint"]._actions
    parsed = {s: action.nargs != 0 for action in actions for s in action.option_strings}
    assert parsed == ex.KIT_LINT_OPTIONS
    assert {"--project": True, "--list-entries": False}.items() <= parsed.items()


def test_tc27_a_name_two_patterns_find_gets_the_first_and_review_fix_is_no_fix_round():
    """Item 13 a: readme-review is found by the shipped-docs pattern and, later, by the
    code-review pattern (listed below by running the list), and the first wins; review-fix holds
    `fix`, but the fix-rounds pattern refuses a name that holds `review`, so it is a code
    review. code-fix (the control) is a fix round."""
    found = [k for p, k in ex.WORKFLOW_KINDS if re.search(p, "readme-review")]
    assert found == ["6 review shipped docs", "3 review code/branch"]
    assert ex.workflow_kind("readme-review") == "6 review shipped docs"
    assert ex.workflow_kind("review-fix") == "3 review code/branch"
    assert ex.workflow_kind("code-fix") == "2 fix rounds (code)"


def test_tc29_a_resume_with_no_run_id_or_a_new_one_is_not_a_second_run(
    tmp_path, monkeypatch
):
    """Item 13 b: a resume whose result carries no runId, or a runId not seen before, counts no
    second run: 1 run each, where only the resume flag tells it apart."""
    results = {
        "kitu029d-0000-0000-0000-000000000000": {"workflowName": "sample-build"},
        "kitu029e-0000-0000-0000-000000000000": {
            "workflowName": "sample-build",
            "runId": "wf_r9",
        },
    }
    for sid, result in results.items():
        rows = [
            _kit_prompt("10:00:00"),
            _kit_call("w1", "Workflow", "10:00:01", {"scriptPath": "wf/a.js"}),
            _kit_workflow_result(
                "w1", "10:00:02", workflowName="sample-build", runId="wf_r1"
            ),
            _kit_call("w2", "Workflow", "10:00:03", {"resumeFromRunId": "wf_r1"}),
            _kit_workflow_result("w2", "10:00:04", **result),
        ]
        sdir = _kit_store(tmp_path, rows, sid=sid)
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    for sid in results:
        assert _kit_usage_of(agg, sid)["workflows"] == {"1 build code": {"main": 1}}


def test_tc35_a_session_only_the_full_parse_dates_is_not_unmeasured_outside_the_window(
    tmp_path, monkeypatch
):
    """Item 13 c: F, with no user message, dated 2026-11-01 and ending in a record longer than
    the pre-scan's tail with no timestamp, is not settled by the pre-scan; the full parse dates
    it outside the window, so it is not listed. G, the same shape dated in the window (the
    control), is listed as `no user message`."""
    sid_f = "kitu035f-0000-0000-0000-000000000000"
    sid_g = "kitu035g-0000-0000-0000-000000000000"
    pad = {"type": "summary", "summary": "x" * (ex.PRESCAN_TAIL_BYTES + 1000)}
    sdir = None
    for sid, day in ((sid_f, "2026-11-01"), (sid_g, "2026-12-10")):
        call = _kit_call("t1", "Bash", "10:00:01", {"command": "ls"})
        rows = [{**call, "timestamp": f"{day}T10:00:01Z"}, pad]
        sdir = _kit_store(tmp_path, rows, sid=sid)
        first, last = ex.prescan_date_range(sdir / f"{sid}.jsonl")
        assert (first[:10], last) == (day, None), sid
    out = tmp_path / "out"
    assert _task_run(sdir, out, monkeypatch, "--since", "2026-12-01") == 0
    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    assert agg["unmeasured"] == [{"sessionId": sid_g, "reason": "no user message"}]
    assert agg["sessions"] == []


_FUNCTION_AND_EMPTY_ROWS = [
    pytest.param("f() { echo hi; git status; }", [("git",)], id="function-on-one-line"),
    pytest.param(
        "f()\n{\n  echo hi\n}\nf", [("echo",), ("f",)], id="function-on-lines"
    ),
    pytest.param("ls; \\", [("ls",)], id="a-lone-backslash"),
    pytest.param('"" && ls', [("ls",)], id="an-empty-quoted-word"),
    pytest.param("f x", [("f",)], id="control-a-program"),
]


@pytest.mark.parametrize(("command", "programs"), _FUNCTION_AND_EMPTY_ROWS)
def test_kit_usage_a_function_definition_and_an_empty_word_run_nothing(
    command, programs
):
    """Item 16: a function definition `name()` runs no program (the body's first command on its
    line is joined to it by the scan, see _kit_simple_commands), and neither does an empty
    program word; a function called by name later is a program like any other."""
    assert _uses(command) == [(_KIT_PROGRAM, name, None) for (name,) in programs]


# --- kit usage: the third fix round's cases --------------------------------------------
# Each case below failed on the pass before the round; its docstring names the fix it answers.


def test_kit_usage_of_a_hostile_session_passes_the_ledgers_gate_and_loses_no_use(
    tmp_path, monkeypatch
):
    """Fix 1: tool names with a space, a `/`, a leading `(` and 81 characters, a record of type
    `a b/c`, a record with no type and a version `1.0 beta (x)`. Every key and ccVersions item of
    the session's kitUsage passes the usage ledger's gate, and no use is lost: _other holds the
    four tools' uses, each unknown type is counted, and the dropped version is an unknown shape."""
    hostile = ["my tool", "a/b", "(odd)", "t" * 81]
    rows = [{**_kit_prompt("10:00:00"), "version": "2.1.341"}]
    for i, name in enumerate([*hostile, "Read"]):
        rows.append(_kit_call(f"h{i}", name, f"10:00:{i + 1:02d}"))
    rows += [
        {"type": "a b/c", "timestamp": _kit_clock("10:00:20")},
        {"timestamp": _kit_clock("10:00:21")},
        {**_kit_prompt("10:00:22", "go on"), "version": "1.0 beta (x)"},
    ]
    usage = _kit_usage_of(
        _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    )
    assert usage["tools"]["main"] == {"Read": 1, "_other": len(hostile)}
    assert usage["ccVersions"] == ["2.1.341"]
    assert usage["notCounted"] == {
        "unknownShapes": 1,
        "unknownTypes": {"_no_type": 1, "_other": 1},
    }
    # The one check that imports the package: the gate is the usage ledger's own, which the
    # extractor, a skill script, cannot import. Sets an input the import reads: the package sits
    # inside the plugin payload.
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.syspath_prepend(str(_CORE_SRC))
    ledger = importlib.import_module("lemmi_ai_kit.usage_ledger")
    counts = {k: v for k, v in usage.items() if k not in ("ccVersions", "notCounted")}
    assert ledger.counts_problem(counts) is None
    record = ledger.session_record(
        session=_KIT_SID,
        slug="sample-task",
        event="close",
        date="2026-12-10",
        at="2026-12-10T10:00:30Z",
        measured=True,
        kit="0.0.0",
        cc=usage["ccVersions"],
        counts=counts,
        not_counted=usage["notCounted"],
    )
    assert ledger.record_problem(record) is None


def test_kit_usage_an_escaped_quote_outside_quotes_opens_no_quoted_string():
    """`don\\'t` escapes its quote, so the drive-letter path after it is unquoted and
    keeps its separators: the program is t2.exe, and no name holds the path's user name."""
    # a drive-letter path after an escaped quote
    command = "echo don\\'t; " + _SOMEONE + "\\bin\\t2.exe; echo 'y'"
    uses = _uses(command)
    assert uses == [
        (_KIT_PROGRAM, "echo", None),
        (_KIT_PROGRAM, "t2.exe", None),
        (_KIT_PROGRAM, "echo", None),
    ]
    assert "someone" not in repr(uses)


def test_kit_usage_a_lint_option_written_as_a_unique_prefix_takes_its_value():
    """The support CLI's parser takes a unique prefix of an option (argparse's
    allow_abbrev), so `--proj x` is `--project x` and the target is `learnings`, not `x`."""
    for runner in (_CLI, "python -m lemmi_ai_kit"):
        uses = _uses(f"{runner} lint --proj x learnings")
        assert uses == [(_KIT_CMD, "lint", "learnings")], runner


# --- a window walk never drops a session whose processing raises ------------------------------

_WALK_CLEAN = "walk0001-0000-0000-0000-000000000000"
_WALK_SURROGATE = "walk0002-0000-0000-0000-000000000000"
_WALK_DEEP = "walk0003-0000-0000-0000-000000000000"
# A JSON line nested deeper than the parser reads on any Python from 3.11: from 3.12 the
# limit is no longer the recursion limit, and from 3.14 it is the stack the parser has used.
_DEEP_LINE = "[" * 1_000_000 + "]" * 1_000_000


def _walk_rows(text="please do the task"):
    """One operator turn and one Bash call, on the cases' one day."""
    return [
        _kit_prompt("10:00:00", text),
        _kit_call("w1", "Bash", "10:00:01", {"command": "git status"}),
        _kit_result("w1", "10:00:02"),
    ]


def _window_run(sdir, out, monkeypatch, since="2026-12-10", until="2026-12-10"):
    """A window walk as the usage sweep runs it: --since and --until, no session named."""
    argv = [
        "extract_sessions.py",
        str(sdir),
        _relative_out(monkeypatch, out),
        "--since",
        since,
        "--until",
        until,
        "--self-check",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    ex.main()
    return json.loads((out / "aggregate.json").read_text(encoding="utf-8"))


def test_a_window_walk_lists_a_session_whose_processing_raises_as_unmeasured(
    tmp_path, monkeypatch
):
    """A lone surrogate in an operator turn: the session's processing raises, since its
    transcript cannot be written as UTF-8. A window walk lists it in `unmeasured` as unreadable,
    leaves it out of `sessions` and leaves no digest of it behind; the clean session of the same
    store reads as it does in a store of its own. Guard: processing the plant alone raises."""
    lone = "zz " + chr(0xD800) + " zz"
    sdir = _kit_store(tmp_path, _walk_rows(), sid=_WALK_CLEAN)
    _kit_store(tmp_path, _walk_rows(lone), sid=_WALK_SURROGATE)
    alone = _kit_store(tmp_path, _walk_rows(), sid=_WALK_CLEAN, folder="alone")

    agg = _window_run(sdir, tmp_path / "out", monkeypatch)
    control = _window_run(alone, tmp_path / "control", monkeypatch)

    assert agg["unmeasured"] == [
        {
            "sessionId": _WALK_SURROGATE,
            "reason": ex.UNMEASURED_REASON_UNREADABLE,
            "startTime": "2026-12-10T10:00:00Z",
            "endTime": "2026-12-10T10:00:02Z",
        }
    ]
    assert [s["sessionId"] for s in agg["sessions"]] == [_WALK_CLEAN]
    assert not (tmp_path / "out" / "sessions" / f"{_WALK_SURROGATE}.md").exists()
    assert _kit_usage_of(agg, _WALK_CLEAN) == _kit_usage_of(control, _WALK_CLEAN)
    assert agg["sessions"][0]["counts"] == control["sessions"][0]["counts"]
    probe = tmp_path / "probe"
    probe.mkdir()
    with pytest.raises(UnicodeEncodeError):
        ex.process_session(sdir / f"{_WALK_SURROGATE}.jsonl", probe)


def test_a_line_nested_deeper_than_the_parser_reads_is_one_unreadable_line(
    tmp_path, monkeypatch
):
    """A line nested a million deep makes the parser raise RecursionError, which is no ValueError:
    iter_jsonl counts it as an unreadable line and goes on, so a window walk measures its
    session from its other lines (one unreadable line not counted), in no `unmeasured` item, and
    the clean session beside it reads as it does alone. Guard: the parser raises on the line."""
    with pytest.raises(RecursionError):
        json.loads(_DEEP_LINE)
    sdir = _kit_store(tmp_path, _walk_rows(), sid=_WALK_CLEAN)
    _kit_store(tmp_path, _walk_rows(), sid=_WALK_DEEP)
    with (sdir / f"{_WALK_DEEP}.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(_DEEP_LINE + "\n")
    unreadable = []
    read = list(ex.iter_jsonl(sdir / f"{_WALK_DEEP}.jsonl", unreadable=unreadable))
    alone = _kit_store(tmp_path, _walk_rows(), sid=_WALK_CLEAN, folder="alone")

    agg = _window_run(sdir, tmp_path / "out", monkeypatch)
    control = _window_run(alone, tmp_path / "control", monkeypatch)

    assert (len(read), unreadable) == (3, [4])
    assert agg["unmeasured"] == []
    assert [s["sessionId"] for s in agg["sessions"]] == [_WALK_CLEAN, _WALK_DEEP]
    deep = _kit_usage_of(agg, _WALK_DEEP)
    assert deep["notCounted"] == {"unreadableLines": 1}
    assert deep["tools"] == _kit_usage_of(control, _WALK_CLEAN)["tools"]
    assert _kit_usage_of(agg, _WALK_CLEAN) == _kit_usage_of(control, _WALK_CLEAN)


_WALK_OLD = "walk0004-0000-0000-0000-000000000000"


def _dated_rows(day, text="please do the task"):
    """`_walk_rows` on `day` instead of the cases' one day."""
    return [
        {**row, "timestamp": row["timestamp"].replace("2026-12-10", day)}
        for row in _walk_rows(text)
    ]


def test_a_raising_session_carries_its_prescan_times_and_is_listed_only_in_its_window(
    tmp_path, monkeypatch
):
    """Two sessions whose processing raises (a lone surrogate in an operator turn), one on
    2027-01-08 and one on 2026-11-01, and a clean one on 2027-01-09. A window walk of 2027-01-04
    to 2027-01-17 lists the first in `unmeasured` with the first and last timestamp of its
    transcript, as `startTime` and `endTime` (the keys of a `sessions[]` entry), so that a reader
    dates it by its own day; the second lies outside the window and is not listed, as `sessions`
    keeps no session outside it."""
    lone = "zz " + chr(0xD800) + " zz"
    sdir = tmp_path / "src"
    _write_rows_deep(sdir / f"{_WALK_SURROGATE}.jsonl", _dated_rows("2027-01-08", lone))
    _write_rows_deep(sdir / f"{_WALK_OLD}.jsonl", _dated_rows("2026-11-01", lone))
    _write_rows_deep(sdir / f"{_WALK_CLEAN}.jsonl", _dated_rows("2027-01-09"))

    agg = _window_run(sdir, tmp_path / "out", monkeypatch, "2027-01-04", "2027-01-17")

    assert agg["unmeasured"] == [
        {
            "sessionId": _WALK_SURROGATE,
            "reason": ex.UNMEASURED_REASON_UNREADABLE,
            "startTime": "2027-01-08T10:00:00Z",
            "endTime": "2027-01-08T10:00:02Z",
        }
    ]
    assert [s["sessionId"] for s in agg["sessions"]] == [_WALK_CLEAN]


# --- a credential or an address typed as a command's first word is never a key ----------------


def _planted_words():
    """Three first words no key may hold, each joined from fragments at run time so that no
    token-shaped text sits in this file: a GitHub token's shape, an Anthropic key's shape and an
    address."""
    body = "".join(("Zq8", "Lm4", "Xw2")) * 4  # 36 characters
    return (
        "gh" + "p_" + body,
        "sk" + "-ant-" + "api03-" + body,
        "zz.someone" + "@" + "example." + "org",
    )


def test_a_credential_or_an_address_as_a_first_word_counts_under_other(
    tmp_path, monkeypatch
):
    """A Bash command whose first word has a GitHub token's shape, an Anthropic key's shape or
    an address, and a lint run naming each as its target: each counts under _other in
    `programs` and among the lint targets, none appears anywhere in the aggregate, and the run's
    leak gate passes (exit 0). `git`, `python3.11`, `g++` and `[` stay their own keys. Guard:
    each plant fits the program rule's pattern, so only the new check keeps it out."""
    planted = _planted_words()
    for word in planted:
        assert ex.KIT_KEY_RE.fullmatch(word) and " " not in word and "/" not in word
    commands = [f"{word} --version" for word in planted]
    commands += [f"python -m lemmi_ai_kit lint {word}" for word in planted]
    commands += ["git status", "python3.11 -V", "g++ -o a a.c", "[ -f a ]"]
    rows = [_kit_prompt("10:00:00")]
    for i, command in enumerate(commands):
        rows += [
            _kit_call(f"c{i}", "Bash", f"10:00:{2 * i + 1:02d}", {"command": command}),
            _kit_result(f"c{i}", f"10:00:{2 * i + 2:02d}"),
        ]
    out = tmp_path / "out"

    try:
        agg = _run(_kit_store(tmp_path, rows), out, monkeypatch)
        code = 0
    except SystemExit as stopped:
        agg, code = None, stopped.code

    assert code == 0
    usage = _kit_usage_of(agg)
    assert usage["programs"] == {
        "[": {"main": 1},
        "_other": {"main": 3},
        "g++": {"main": 1},
        "git": {"main": 1},
        "python3.11": {"main": 1},
    }
    assert usage["commands"][_LINT_ID]["targets"] == {"_other": {"main": 3}}
    text = (out / "aggregate.json").read_text(encoding="utf-8")
    assert [word for word in planted if word in text] == []


# --- kit usage: tokens per response and the plugin version of each load -------------------------
# Each case calls the pass on a store written to tmp_path; every expected number is counted by
# hand from the records the case writes. A response's records carry its message.id, model and
# usage, as Claude Code writes them; the records of the other kit-usage cases carry neither id nor
# usage, so they are no response.
_KT_MODEL = "claude-a-1"


def _kt_usage(fresh, write, read, output, **detail):
    """A message.usage: the four API quantities, then any detail keys given."""
    return {
        "input_tokens": fresh,
        "cache_creation_input_tokens": write,
        "cache_read_input_tokens": read,
        "output_tokens": output,
        **detail,
    }


def _kt_record(message, clock="10:00:05", blocks=None, **record):
    """An assistant record whose message holds the keys of `message` and the content `blocks`
    (one text block when none are given)."""
    return {
        "type": "assistant",
        "timestamp": _kit_clock(clock),
        "message": {"content": blocks or [_text("ok")], **message},
        **record,
    }


def _kt_response(message_id, usage, model=_KT_MODEL, **record):
    """A record of the response `message_id` of `model`, which carries `usage`."""
    return _kt_record({"id": message_id, "model": model, "usage": usage}, **record)


def _kt_pass(tmp_path, main_rows, agents=None, workflows=None):
    """kitUsage of the store written to tmp_path (an operator's prompt, then `main_rows`), from a
    direct call of the pass."""
    rows = [_kit_prompt("10:00:00"), *main_rows]
    sdir = _kit_store(tmp_path, rows, agents=agents, workflows=workflows)
    return ex.kit_usage_for_session(sdir / f"{_KIT_SID}.jsonl")


def _kt_leaf(
    responses, fresh=0, write5m=0, write1h=0, write=0, read=0, thinking=0, out=0
):
    """The figures of one model key as the pass writes them: its non-zero quantities only."""
    leaf = {
        "responses": responses,
        "input": fresh,
        "cacheWrite5m": write5m,
        "cacheWrite1h": write1h,
        "cacheWriteOther": write,
        "cacheRead": read,
        "outputThinking": thinking,
        "outputOther": out,
    }
    return {key: n for key, n in leaf.items() if n}


def test_kit_tokens_count_a_response_written_as_three_records_once(tmp_path):
    """One response written as a thinking, a text and a tool_use record, each record with the
    response's usage, counts once: responses 1, input 2, cache write 30, cache read 400 and
    output 50, not three times each. The tool_use block is still read as a call."""
    usage = _kt_usage(2, 30, 400, 50)
    blocks = (
        [{"type": "thinking", "thinking": "a plan"}],
        [_text("listing the folder")],
        [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}],
    )
    rows = [
        _kt_response("m1", usage, blocks=list(b), uuid=f"r{i}")
        for i, b in enumerate(blocks)
    ]
    kit = _kt_pass(tmp_path, rows)
    # The guard: the transcript written holds three records of the one response.
    written = (tmp_path / "src" / f"{_KIT_SID}.jsonl").read_text(encoding="utf-8")
    ids = [
        record.get("message", {}).get("id")
        for record in map(json.loads, written.splitlines())
    ]
    assert ids.count("m1") == 3
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=2, write=30, read=400, out=50)}
    }
    assert kit["tools"]["main"] == {"Bash": 1}


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no permission bits for a group or for others"
)
def test_a_run_leaves_nothing_another_account_can_read(short_tmp):
    """The host keeps transcripts in a folder closed to other accounts, and a digest quotes them.
    Run as a process under the usual umask, 022, the extractor leaves no file or folder with a
    group or other bit, and closes a file that an older run left open."""
    home, project = _fake_home_and_project(short_tmp)
    store = _kit_tc11_store(short_tmp)
    older = project / "out" / "aggregate.json"
    older.parent.mkdir(mode=0o700)
    older.write_text("{}", encoding="utf-8")
    older.chmod(0o644)

    args = (str(store), "out", "--session", _KIT_SID, "--digest")
    done = _run_installed_copy(home, project, *args, umask=0o022)

    assert done.returncode == 0, done.stderr
    written = {path.relative_to(project).as_posix(): path for path in older.parent.rglob("*")}
    files = {name for name, path in written.items() if path.is_file()}
    assert {
        "out/aggregate.json",
        "out/interaction-digest.md",
        f"out/sessions/{_KIT_SID}.md",
    } < files
    assert any(name.startswith(f"out/sessions/sub/{_KIT_SID}/") for name in files), files
    assert {name: oct(p.stat().st_mode) for name, p in written.items() if p.stat().st_mode & 0o077} == {}


def test_kit_tokens_add_the_responses_of_one_model(tmp_path):
    """Two responses of one model in one transcript: each quantity is the sum of the two, and
    responses 2."""
    rows = [
        _kt_response("m1", _kt_usage(2, 30, 400, 50)),
        _kt_response("m2", _kt_usage(3, 7, 500, 70), clock="10:00:06"),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(2, fresh=5, write=37, read=900, out=120)}
    }


def test_an_output_folder_that_holds_transcripts_is_refused_before_anything_is_cleared(
    short_tmp, monkeypatch, capsys
):
    """The two folders given the other way round: the session folder is then the output folder, and
    a run clears `sessions/` in its output folder and writes its files there. The run is refused
    with exit 2 and the session folder is left as it was; given in the right order, it runs."""
    store = short_tmp / "store"
    out = short_tmp / "out"
    out.mkdir()
    _write_rows_deep(store / f"{_KIT_SID}.jsonl", [_kit_prompt("10:00:00")])
    (store / "sessions").mkdir()
    (store / "sessions" / "kept.md").write_text("a note", encoding="utf-8")

    def state():
        return {p.relative_to(store): p.read_bytes() for p in store.rglob("*") if p.is_file()}

    before = state()
    monkeypatch.chdir(short_tmp)
    monkeypatch.setattr(sys, "argv", ["extract_sessions.py", str(out), "store"])
    with pytest.raises(SystemExit) as refused:
        ex.main()

    assert refused.value.code == 2
    message = capsys.readouterr().err
    assert "the output folder holds *.jsonl files" in message
    assert "session folder first" in message
    assert state() == before
    agg = _run(store, out, monkeypatch)
    assert [sess["sessionId"] for sess in agg["sessions"]] == [_KIT_SID]


def test_kit_tokens_count_a_response_in_two_transcripts_once_under_the_thread_read_first(
    tmp_path,
):
    """A response in the main transcript and again, with the same id and usage, in an Agent-tool
    helper counts once, under main. The helper's own response counts under agent, which shows
    the helper is read."""
    replayed = _kt_response("m1", _kt_usage(2, 30, 400, 50))
    helper = [_A_TASK, replayed, _kt_response("m2", _kt_usage(3, 7, 500, 70))]
    kit = _kt_pass(tmp_path, [replayed], agents={"a": helper})
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=2, write=30, read=400, out=50)},
        "agent": {_KT_MODEL: _kt_leaf(1, fresh=3, write=7, read=500, out=70)},
    }


# A forked session starts its transcript with copies of the records of the session it was forked
# from, as Claude Code writes them: each copy has a new uuid, the fork's sessionId and
# `forkedFrom`, which names the source session and record. The cases write a source A and its fork
# B to one store. Every quantity of a response is a distinct bit times a power of ten (a1 1, a2 2,
# a3 4, b1 8), so a sum shows which responses it holds.
_FORK_SOURCE = "kitf0001-0000-0000-0000-000000000000"
_FORK = "kitf0002-0000-0000-0000-000000000000"
_FORK_SKILL = "lemmi-ai-kit-core:plan-critic"


def _fork_usage(bit):
    return _kt_usage(bit, bit * 10, bit * 100, bit * 1000)


def _fork_call(message_id, bit, clock, uuid, call_id, name, tool_input):
    """A record of the response `message_id` that holds one tool call."""
    block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
    return _kt_response(
        message_id, _fork_usage(bit), clock=clock, uuid=uuid, blocks=[block]
    )


def _fork_source_rows():
    """A's records up to the fork, then its own: a skill listing, the operator's /plan-critic, a
    prompt, response a1 as a text record and a record with a Skill call, response a2 with a Bash
    call, both results; then a prompt and response a3."""
    shared = [
        {**_kit_listing("09:59:59", _FORK_SKILL), "uuid": "s0"},
        {
            **_command("/plan-critic"),
            "timestamp": _kit_clock("09:59:59"),
            "uuid": "s0c",
        },
        {**_kit_prompt("10:00:00"), "uuid": "s1"},
        _kt_response("msg_a1", _fork_usage(1), clock="10:00:05", uuid="s2"),
        _fork_call(
            "msg_a1", 1, "10:00:06", "s3", "toolu_1", "Skill", {"skill": _FORK_SKILL}
        ),
        {**_kit_result("toolu_1", "10:00:07"), "uuid": "s4"},
        _fork_call("msg_a2", 2, "10:00:08", "s5", "toolu_2", "Bash", {"command": "ls"}),
        {**_kit_result("toolu_2", "10:00:09"), "uuid": "s6"},
    ]
    own = [
        {**_kit_prompt("10:10:00", "go on here"), "uuid": "s7"},
        _kt_response("msg_a3", _fork_usage(4), clock="10:10:05", uuid="s8"),
    ]
    return shared, own


def _fork_rows(shared, marked=True):
    """B's records: `shared` as the fork copies them (marked with forkedFrom, or not when
    `marked` is False), then its own prompt and response b1, whose forkedFrom is null."""
    copies = []
    for row in shared:
        copy = {**row, "uuid": f"f-{row['uuid']}", "sessionId": _FORK}
        if marked:
            copy["forkedFrom"] = {"sessionId": _FORK_SOURCE, "messageUuid": row["uuid"]}
        copies.append(copy)
    own = [
        {**_kit_prompt("11:00:00", "try another way"), "uuid": "b1"},
        {
            **_kt_response("msg_b1", _fork_usage(8), clock="11:00:05", uuid="b2"),
            "forkedFrom": None,
        },
    ]
    return [*copies, *own]


def test_kit_usage_counts_what_a_fork_copied_only_in_the_session_it_came_from(tmp_path):
    """A holds responses a1, a2 and a3, two loads of plan-critic (the operator's command and a
    Skill call) and a Bash call; its fork B starts with marked copies of A's records up to a2, then
    makes b1. A counts 3 responses (input 7, cache write 70, cache read 700, output 7,000), the
    loads and the call; B counts b1 alone (1 response, output 8,000; a null forkedFrom marks no
    copy), no load and no call, so A and B add up to 4 responses and output 15,000, each response
    once. B's copied skill listing still gives its exposure, the only listing B holds. Guard: B's
    file holds the 8 marked copies, and the same copies without the marker count as B's (3
    responses, the loads and the call), so the marker alone leaves them out."""
    shared, own = _fork_source_rows()
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK_SOURCE}.jsonl", [*shared, *own])
    _write_rows_deep(store / f"{_FORK}.jsonl", _fork_rows(shared))
    unmarked_store = tmp_path / "unmarked"
    _write_rows_deep(
        unmarked_store / f"{_FORK}.jsonl", _fork_rows(shared, marked=False)
    )

    source = ex.kit_usage_for_session(store / f"{_FORK_SOURCE}.jsonl")
    fork = ex.kit_usage_for_session(store / f"{_FORK}.jsonl")
    unmarked = ex.kit_usage_for_session(unmarked_store / f"{_FORK}.jsonl")

    written = (store / f"{_FORK}.jsonl").read_text(encoding="utf-8").splitlines()
    assert sum(json.loads(line).get("forkedFrom") is not None for line in written) == 8
    assert source["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(3, fresh=7, write=70, read=700, out=7000)}
    }
    assert fork["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=8, write=80, read=800, out=8000)}
    }
    both = [
        side["tokens"]["main"][_KT_MODEL][quantity]
        for side in (source, fork)
        for quantity in ("responses", "outputOther")
    ]
    assert (both[0] + both[2], both[1] + both[3]) == (4, 15000)
    assert source["tools"]["main"] == {"Bash": 1, "Skill": 1}
    assert source["skills"][_PLAN_CRITIC_ID]["loads"] == {"model": 1, "operator": 1}
    assert list(source["programs"]) == ["ls"]
    assert fork["tools"]["main"] == {}
    assert fork["skills"] == {}
    assert fork["programs"] == {}
    assert source["exposure"] == fork["exposure"] == [_PLAN_CRITIC_ID]
    assert fork["notCounted"] == {}
    assert unmarked["tokens"]["main"][_KT_MODEL]["responses"] == 3
    assert unmarked["tools"]["main"] == {"Bash": 1, "Skill": 1}
    assert unmarked["skills"][_PLAN_CRITIC_ID]["loads"] == {"model": 1, "operator": 1}


def test_a_fork_whose_source_transcript_is_gone_counts_only_its_own_records(
    tmp_path, monkeypatch
):
    """B of the case above, alone in its store: A's transcript is not on disk (deleted after
    Claude Code's retention period, or never there). The pass never looks for the source, so B
    reads as it does with A present: measured, b1 alone (1 response, output 8,000), no load, no
    call, nothing under notCounted, and nothing in the aggregate's unmeasured. What B copied counts
    in A's record when A was recorded, and nowhere when it was not: a fork's figures never depend
    on which other transcripts are still on disk, so a ledger record of A written before its
    transcript was deleted is never counted a second time through B."""
    shared, _ = _fork_source_rows()
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK}.jsonl", _fork_rows(shared))

    agg = _run(store, tmp_path / "out", monkeypatch)

    assert [sess["sessionId"] for sess in agg["sessions"]] == [_FORK]
    assert agg["unmeasured"] == []
    kit = _kit_usage_of(agg, _FORK)
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=8, write=80, read=800, out=8000)}
    }
    assert kit["tools"]["main"] == {}
    assert kit["skills"] == {}
    assert kit["exposure"] == [_PLAN_CRITIC_ID]
    assert kit["notCounted"] == {}


def _fork_source_rows_with_an_error():
    """`_fork_source_rows` with the shared Bash call failed, so that the errors a run counts show
    whether the copy of it is counted too."""
    shared, own = _fork_source_rows()
    shared[-1] = {**_kit_result("toolu_2", "10:00:09", is_error=True), "uuid": "s6"}
    return shared, own


def _session_of(agg, sid):
    (sess,) = [s for s in agg["sessions"] if s["sessionId"] == sid]
    return sess


def _digest_of(agg, sid):
    return Path(_session_of(agg, sid)["transcriptPath"]).read_text(encoding="utf-8")


def test_a_run_over_a_fork_and_its_source_counts_what_the_fork_copied_once(
    tmp_path, monkeypatch, capsys
):
    """A holds 2 operator turns, 2 calls and 1 failed result; its fork B holds copies of the first
    turn, the calls and the results, then a turn of its own. The run counts A's figures and B's
    one turn, B's digest shows nothing it copied, and stderr says how many records were left
    out."""
    shared, own = _fork_source_rows_with_an_error()
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK_SOURCE}.jsonl", [*shared, *own])
    _write_rows_deep(store / f"{_FORK}.jsonl", _fork_rows(shared))

    agg = _run(store, tmp_path / "out", monkeypatch)

    source, fork = (_session_of(agg, sid) for sid in (_FORK_SOURCE, _FORK))
    counted = ("userMsgs", "toolUse", "toolResult")
    assert [source["counts"][key] for key in counted] == [2, 2, 2]
    assert [fork["counts"][key] for key in counted] == [1, 0, 0]
    assert sum(source["errorsByCategory"].values()) == 1
    assert sum(fork["errorsByCategory"].values()) == 0
    assert sum(entry["count"] for entry in agg["errorTaxonomy"]["byCategory"].values()) == 1
    assert (fork["toolsUsed"], fork["skillInvocations"], fork["slashCommands"]) == ({}, [], [])
    assert fork["startTime"] == _kit_clock("11:00:00")
    assert "USER: please do the task" in _digest_of(agg, _FORK_SOURCE)
    digest = _digest_of(agg, _FORK)
    assert "USER: try another way" in digest
    assert "please do the task" not in digest and "[Bash]" not in digest
    assert "left out 8 record(s) that 1 session(s) copied" in capsys.readouterr().err


def test_a_forks_own_answer_to_a_question_it_copied_stays_the_operators(tmp_path, monkeypatch):
    """The session was forked while a question was open: B copied the call and holds the answer as
    a record of its own. The call is left out with the other copies, and the answer is still the
    operator's turn in B's digest."""
    shared, own = _fork_source_rows()
    question = "Which file is it?"
    asked = {**_question("toolu_3", question), "timestamp": _kit_clock("10:00:10"), "uuid": "s9"}
    answer = {**_answered("toolu_3", question, "no, this is wrong"), "uuid": "b0"}
    rows = _fork_rows([*shared, asked])
    rows.insert(len(shared) + 1, {**answer, "timestamp": _kit_clock("10:59:00")})
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK_SOURCE}.jsonl", [*shared, asked, *own])
    _write_rows_deep(store / f"{_FORK}.jsonl", rows)

    agg = _run(store, tmp_path / "out", monkeypatch)

    assert _session_of(agg, _FORK)["toolsUsed"] == {}
    assert "USER: no, this is wrong" in _digest_of(agg, _FORK)


@pytest.mark.parametrize(("flag", "own_day"), [("--until", "2026-12-11"), ("--since", "2026-12-09")])
def test_a_fork_outside_the_window_by_its_own_records_leaves_no_digest(
    flag, own_day, tmp_path, monkeypatch
):
    """B's copies are of the window's day and its own records of another, so B passes the pre-scan
    and is then not in the run: neither its digest nor a helper's stays, because the search for
    corrections and the analyst read what the output folder holds."""
    shared, own = _fork_source_rows()
    rows = _fork_rows(shared)
    for row in rows[len(shared) :]:
        row["timestamp"] = row["timestamp"].replace("2026-12-10", own_day)
    helper = [_A_TASK, _kit_call("g1", "Bash", "11:00:01"), _kit_result("g1", "11:00:02", True)]
    store = _kit_store(tmp_path, rows, agents={"a": helper}, sid=_FORK, folder="store")
    _write_rows_deep(store / f"{_FORK_SOURCE}.jsonl", [*shared, *own])
    out = tmp_path / "out"
    argv = [str(store), _relative_out(monkeypatch, out), flag, "2026-12-10"]
    monkeypatch.setattr(sys, "argv", ["extract_sessions.py", *argv])

    ex.main()

    agg = json.loads((out / "aggregate.json").read_text(encoding="utf-8"))
    assert [sess["sessionId"] for sess in agg["sessions"]] == [_FORK_SOURCE]
    assert [path.name for path in (out / "sessions").rglob("*.md")] == [f"{_FORK_SOURCE}.md"]


def test_a_run_over_one_fork_keeps_what_it_copied(tmp_path, monkeypatch, capsys):
    """B alone: no other transcript of the run counts the copied records, so the digest and the
    counts hold them, and stderr says how many were kept."""
    shared, _ = _fork_source_rows_with_an_error()
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK}.jsonl", _fork_rows(shared))

    agg = _run(store, tmp_path / "out", monkeypatch)

    fork = _session_of(agg, _FORK)
    assert [fork["counts"][key] for key in ("userMsgs", "toolUse")] == [2, 2]
    assert sum(fork["errorsByCategory"].values()) == 1
    digest = _digest_of(agg, _FORK)
    assert "USER: please do the task" in digest and "USER: try another way" in digest
    assert "kept 8 record(s) that 1 session(s) copied" in capsys.readouterr().err


def test_forks_whose_source_is_not_in_the_run_keep_what_they_copied_and_count_it_once(
    tmp_path, monkeypatch, capsys
):
    """Two forks of A, whose own transcript is not in the run (deleted, or a task whose hand-offs
    do not name it), beside a session of its own. No other session counts the copied records, so
    the first fork keeps them, and leaving them out would lose 2 calls and 1 failure without a
    word; the second fork leaves its copies of the same records out."""
    shared, _ = _fork_source_rows_with_an_error()
    second, other = "kitf0004-0000-0000-0000-000000000000", "kitf0005-0000-0000-0000-000000000000"
    store = tmp_path / "store"
    for sid in (_FORK, second):
        _write_rows_deep(store / f"{sid}.jsonl", _fork_rows(shared))
    _write_rows_deep(store / f"{other}.jsonl", [_kit_prompt("12:00:00", "something else")])

    agg = _run(store, tmp_path / "out", monkeypatch)

    counted = ("userMsgs", "toolUse", "toolResult")
    figures = {sid: [_session_of(agg, sid)["counts"][key] for key in counted] for sid in (_FORK, second)}
    assert figures == {_FORK: [2, 2, 2], second: [1, 0, 0]}
    assert sum(entry["count"] for entry in agg["errorTaxonomy"]["byCategory"].values()) == 1
    assert "USER: please do the task" in _digest_of(agg, _FORK)
    assert "please do the task" not in _digest_of(agg, second)
    said = capsys.readouterr().err
    assert "left out 8 record(s) that 1 session(s) copied" in said
    assert "kept 8 record(s) that 1 session(s) copied" in said


def test_a_fork_that_cannot_be_measured_takes_no_copy_from_the_next_one(tmp_path, monkeypatch):
    """Two forks of an absent A. The first is read first, and half a surrogate pair in its own
    prompt stops its processing after its copies were read, so it is not in the run. What it copied
    must still count in the second."""
    shared, _ = _fork_source_rows_with_an_error()
    second = "kitf0004-0000-0000-0000-000000000000"
    broken = [*_fork_rows(shared), {**_kit_prompt("11:10:00", "half \ud83d"), "uuid": "b3"}]
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK}.jsonl", broken)
    _write_rows_deep(store / f"{second}.jsonl", _fork_rows(shared))

    agg = _run(store, tmp_path / "out", monkeypatch)

    assert [sess["sessionId"] for sess in agg["sessions"]] == [second]
    assert [entry["sessionId"] for entry in agg["unmeasured"]] == [_FORK]
    assert agg["sessions"][0]["counts"]["toolUse"] == 2


def test_a_forks_project_root_is_the_folder_the_session_began_in(tmp_path, monkeypatch):
    """A began in the project, moved into a folder below it and was then forked. B's own records
    name that folder alone; its root is still the project, the first folder its transcript
    records, although the copies that say so are left out of its counts."""
    shared, own = _fork_source_rows()
    project = tmp_path / "project"
    rows = _fork_rows([{**row, "cwd": str(project)} for row in shared])
    for row in rows[len(shared) :]:
        row["cwd"] = str(project / "sub")
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK_SOURCE}.jsonl", [*shared, *own])
    _write_rows_deep(store / f"{_FORK}.jsonl", rows)

    agg = _run(store, tmp_path / "out", monkeypatch)

    root = _session_of(agg, _FORK)["knowledgeUse"]["homeReads"]["main"]["root"]
    assert Path(root).name == "project"


def test_a_fork_stays_when_anything_in_it_is_its_own_and_is_dropped_when_nothing_is(
    tmp_path, monkeypatch
):
    """Two forks of A. One holds, beside the copies, a message typed while the model worked (an
    attachment, no user record), a call and its result: it stays, and its digest holds the
    message. The other holds the copies alone, and a copied helper: it is listed under `unmeasured`,
    as a session with no user message, and the helper leaves no digest."""
    shared, own = _fork_source_rows_with_an_error()
    copies = _fork_rows(shared)[: len(shared)]
    queued = [
        {**_midturn("use the other file"), "timestamp": _kit_clock("11:00:00"), "uuid": "q1"},
        {**_kit_call("toolu_9", "Read", "11:00:01", {"file_path": "b.py"}), "uuid": "q2"},
        {**_kit_result("toolu_9", "11:00:02"), "uuid": "q3"},
    ]
    empty = "kitf0003-0000-0000-0000-000000000000"
    store = tmp_path / "store"
    _write_rows_deep(store / f"{_FORK_SOURCE}.jsonl", [*shared, *own])
    _write_rows_deep(store / f"{_FORK}.jsonl", [*copies, *queued])
    _write_rows_deep(store / f"{empty}.jsonl", copies)
    helper = [_A_TASK, _kit_call("g1", "Bash", "10:00:05")]
    _write_rows_deep(store / empty / "subagents" / "agent-a.jsonl", helper)

    agg = _run(store, tmp_path / "out", monkeypatch)

    assert [sess["sessionId"] for sess in agg["sessions"]] == [_FORK_SOURCE, _FORK]
    fork = _session_of(agg, _FORK)
    assert (fork["counts"]["userMsgs"], fork["toolsUsed"]) == (0, {"Read": 1})
    assert "USER: use the other file" in _digest_of(agg, _FORK)
    assert agg["unmeasured"] == [{"sessionId": empty, "reason": "no user message"}]
    assert not (tmp_path / "out" / "sessions" / "sub" / empty).exists()


def _of_session(sid, *rows):
    """`rows` as Claude Code writes them in a helper's transcript: each names its session."""
    return [{**row, "sessionId": sid} for row in rows]


def _fork_with_helpers(tmp_path):
    """A and its fork B, and the helpers in their folders. A ran helper `a` (response h1 with a Bash
    call that failed) and helper `b` (response h2, a Skill load). B's folder holds both files as
    copies, whose records still name A and carry no forkedFrom; B then went on with `b`, which made
    response h3 with a Bash call that failed, and got the late failure of a call A's `b` had made."""
    shared, own = _fork_source_rows()
    helper_a = _of_session(
        _FORK_SOURCE,
        {**_A_TASK, "uuid": "ha0"},
        _fork_call("msg_h1", 1, "10:01:00", "ha1", "toolu_h1", "Bash", {"command": "ls"}),
        {**_kit_result("toolu_h1", "10:01:01", is_error=True), "uuid": "ha2"},
    )
    helper_b = _of_session(
        _FORK_SOURCE,
        {**_A_TASK, "uuid": "hb0"},
        _fork_call("msg_h2", 2, "10:02:00", "hb1", "toolu_h2", "Skill", {"skill": _FORK_SKILL}),
        {**_kit_result("toolu_h2", "10:02:01"), "uuid": "hb2"},
        {**_kit_call("toolu_h3", "Bash", "10:02:02", {"command": "true"}), "uuid": "hb3"},
    )
    went_on = _of_session(
        _FORK,
        {**_kit_result("toolu_h3", "11:01:00", is_error=True), "uuid": "hb4"},
        _fork_call("msg_h3", 4, "11:01:01", "hb5", "toolu_h4", "Bash", {"command": "ls"}),
        {**_kit_result("toolu_h4", "11:01:02", is_error=True), "uuid": "hb6"},
    )
    store = _kit_store(
        tmp_path,
        [*shared, *own],
        agents={"a": helper_a, "b": helper_b},
        sid=_FORK_SOURCE,
        folder="store",
    )
    _kit_store(
        tmp_path,
        _fork_rows(shared),
        agents={"a": helper_a, "b": [*helper_b, *went_on]},
        sid=_FORK,
        folder="store",
    )
    return store


def test_kit_usage_counts_a_helper_a_fork_copied_only_in_the_session_that_ran_it(tmp_path):
    """The helpers' part of A holds h1 and h2 (output 3,000), two Bash calls and the Skill load; B's
    holds h3 alone (output 4,000) and its one call. Read alone or beside A, B reads the same. Guard:
    a helper's records with no sessionId, or with B's own, are B's."""
    store = _fork_with_helpers(tmp_path)

    source = ex.kit_usage_for_session(store / f"{_FORK_SOURCE}.jsonl")
    fork = ex.kit_usage_for_session(store / f"{_FORK}.jsonl")

    assert source["tokens"]["agent"] == {
        _KT_MODEL: _kt_leaf(2, fresh=3, write=30, read=300, out=3000)
    }
    assert fork["tokens"]["agent"] == {
        _KT_MODEL: _kt_leaf(1, fresh=4, write=40, read=400, out=4000)
    }
    assert source["tools"]["agent"] == {"Bash": 2, "Skill": 1}
    assert fork["tools"]["agent"] == {"Bash": 1}
    assert source["skills"][_PLAN_CRITIC_ID]["loads"]["agent"] == 1
    assert fork["skills"] == {}

    unnamed = [_A_TASK, _kt_response("msg_h1", _fork_usage(1), clock="10:01:00")]
    for name, rows in {"unnamed": unnamed, "named": _of_session(_KIT_SID, *unnamed)}.items():
        kit = _kt_pass(tmp_path / name, [], agents={"a": rows})
        assert kit["tokens"]["agent"][_KT_MODEL]["responses"] == 1, name


def test_kit_usage_reads_a_main_transcript_by_the_fork_key_alone(tmp_path):
    """A main transcript's record that names another session but carries no forkedFrom still counts:
    only a helper's record is told by the session it names."""
    rows = _of_session(_FORK_SOURCE, _kt_response("msg_m1", _fork_usage(1), clock="10:01:00"))

    kit = _kt_pass(tmp_path, rows)

    assert kit["tokens"]["main"][_KT_MODEL]["responses"] == 1


def test_a_helper_with_no_message_still_counts_beside_the_copied_ones(tmp_path, monkeypatch):
    """B's folder also holds a helper of its own that wrote an attachment and no message. It counts
    as it does in a session that is no fork; only a file that is copies and nothing more is left
    out. It is read after the copied files, so the copies are those of each file, not of the run."""
    store = _fork_with_helpers(tmp_path)
    own = _of_session(_FORK, {"type": "attachment", "timestamp": _kit_clock("11:02:00")})
    (store / _FORK / "subagents" / "agent-c.jsonl").write_text(
        json.dumps(own[0]) + "\n", encoding="utf-8"
    )

    agg = _run(store, tmp_path / "out", monkeypatch)

    fork = _session_of(agg, _FORK)["subAgents"]
    assert [fork[key] for key in ("count", "msgs")] == [2, 3]


def test_a_run_over_a_fork_and_its_source_counts_a_copied_helper_once(
    tmp_path, monkeypatch, capsys
):
    """A counts its two helpers, one with a failed call. B counts one helper, the one it went on
    with, by its own three records: both failures are Bash's, the late one too, whose call is in a
    copied record. B's digest of it shows no copied line, and stderr counts the 8 records of the
    main transcript and the 7 of the helpers."""
    store = _fork_with_helpers(tmp_path)

    agg = _run(store, tmp_path / "out", monkeypatch)

    source, fork = (_session_of(agg, sid)["subAgents"] for sid in (_FORK_SOURCE, _FORK))
    counted = ("count", "msgs", "agentsWithErrors")
    assert [source[key] for key in counted] == [2, 7, 1]
    assert [fork[key] for key in counted] == [1, 3, 1]
    assert (len(source["agents"]), len(fork["agents"])) == (2, 1)
    assert source["errorsByCategory"] == {"runtime-exit": 1}
    assert fork["errorsByCategory"] == {"runtime-exit": 2}
    assert (len(source["skillInvocations"]), fork["skillInvocations"]) == (1, [])
    assert agg["subAgentErrorTaxonomy"]["byCategory"]["runtime-exit"]["count"] == 3
    (emitted,) = fork["highSignal"]
    assert emitted["file"] == "agent-b.md"
    assert "do the task" not in Path(emitted["transcriptPath"]).read_text(encoding="utf-8")
    assert not (tmp_path / "out" / "sessions" / "sub" / _FORK / "agent-a.md").exists()
    assert "left out 15 record(s) that 1 session(s) copied" in capsys.readouterr().err


def test_a_run_over_one_fork_keeps_the_helpers_it_copied(tmp_path, monkeypatch, capsys):
    """B alone: no other transcript of the run counts what its folder copied, so its figures hold
    both helpers whole, and stderr says how many records were kept. Its kit usage still holds its
    own alone, because the usage table adds sessions up over runs."""
    store = _fork_with_helpers(tmp_path)
    (store / f"{_FORK_SOURCE}.jsonl").unlink()

    agg = _run(store, tmp_path / "out", monkeypatch)

    fork = _session_of(agg, _FORK)["subAgents"]
    assert [fork[key] for key in ("count", "msgs", "agentsWithErrors")] == [2, 10, 2]
    assert fork["errorsByCategory"] == {"runtime-exit": 3}
    assert _kit_usage_of(agg, _FORK)["tools"]["agent"] == {"Bash": 1}
    assert "kept 15 record(s) that 1 session(s) copied" in capsys.readouterr().err


def test_two_forks_of_an_absent_source_count_the_helpers_they_copied_once(tmp_path, monkeypatch):
    """A's transcript is gone and two forks hold copies of its helpers. The run counts each copied
    helper in the first fork alone; the second keeps only what it did with `b` itself."""
    store = _fork_with_helpers(tmp_path)
    (store / f"{_FORK_SOURCE}.jsonl").unlink()
    twin = _FORK[:-1] + ("0" if _FORK[-1] != "0" else "1")
    for path in [store / f"{_FORK}.jsonl", *(store / _FORK / "subagents").glob("*.jsonl")]:
        copy = store / path.relative_to(store).as_posix().replace(_FORK, twin)
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(
            path.read_text(encoding="utf-8").replace(_FORK, twin), encoding="utf-8"
        )

    agg = _run(store, tmp_path / "out", monkeypatch)

    first, second = (_session_of(agg, sid)["subAgents"] for sid in sorted((_FORK, twin)))
    counted = ("count", "msgs", "agentsWithErrors")
    assert [first[key] for key in counted] == [2, 10, 2]
    assert [second[key] for key in counted] == [1, 3, 1]


def test_kit_tokens_split_cache_writes_and_thinking_into_buckets_that_never_overlap(
    tmp_path,
):
    """A cache write of 30 split 10 for five minutes and 20 for an hour, and an output of 50 of
    which 40 is thinking: the buckets are input 2, cacheWrite5m 10, cacheWrite1h 20, cacheRead
    400, outputThinking 40 and outputOther 10, with no cacheWriteOther, and they sum to 482, the
    response's four API quantities. An iterations list of double the figures adds nothing."""
    split = {"ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 20}
    doubled = _kt_usage(
        4,
        60,
        800,
        100,
        cache_creation={
            "ephemeral_5m_input_tokens": 20,
            "ephemeral_1h_input_tokens": 40,
        },
        output_tokens_details={"thinking_tokens": 80},
    )
    usage = _kt_usage(
        2,
        30,
        400,
        50,
        cache_creation=split,
        output_tokens_details={"thinking_tokens": 40},
        iterations=[doubled],
    )
    kit = _kt_pass(tmp_path, [_kt_response("m1", usage)])
    leaf = kit["tokens"]["main"][_KT_MODEL]
    assert leaf == {
        "responses": 1,
        "input": 2,
        "cacheWrite5m": 10,
        "cacheWrite1h": 20,
        "cacheRead": 400,
        "outputThinking": 40,
        "outputOther": 10,
    }
    buckets = sum(n for key, n in leaf.items() if key != "responses")
    assert buckets == 482 == sum(usage[key] for key in ex.KIT_API_QUANTITIES)


def test_kit_tokens_read_an_absent_or_null_detail_as_no_split(tmp_path):
    """Three responses of cache write 30 and output 50: one with no detail objects, one with
    both null, one with every split and thinking value null. Each is readable and wholly
    cacheWriteOther and outputOther: responses 3, cacheWriteOther 90, outputOther 150."""
    null_values = {
        "cache_creation": {
            "ephemeral_5m_input_tokens": None,
            "ephemeral_1h_input_tokens": None,
        },
        "output_tokens_details": {"thinking_tokens": None},
    }
    rows = [
        _kt_response("m1", _kt_usage(1, 30, 2, 50)),
        _kt_response(
            "m2",
            _kt_usage(1, 30, 2, 50, cache_creation=None, output_tokens_details=None),
        ),
        _kt_response("m3", _kt_usage(1, 30, 2, 50, **null_values)),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(3, fresh=3, write=90, read=6, out=150)}
    }
    assert "unreadableUsage" not in kit["notCounted"]


def test_kit_tokens_keep_each_model_apart(tmp_path):
    """Responses of claude-a-1 (two) and claude-b-2 (one) are two keys, each with its own sums."""
    rows = [
        _kt_response("m1", _kt_usage(2, 30, 400, 50)),
        _kt_response("m2", _kt_usage(3, 7, 500, 70), model="claude-b-2"),
        _kt_response("m3", _kt_usage(5, 0, 0, 10)),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {
            "claude-a-1": _kt_leaf(2, fresh=7, write=30, read=400, out=60),
            "claude-b-2": _kt_leaf(1, fresh=3, write=7, read=500, out=70),
        }
    }


def test_kit_tokens_count_a_missing_or_unfit_model_under_other(tmp_path):
    """A response with no model and one whose model holds a blank and a slash are both counted
    under _other of their thread, summed."""
    rows = [
        _kt_record({"id": "m1", "usage": _kt_usage(2, 30, 400, 50)}),
        _kt_response("m2", _kt_usage(3, 7, 500, 70), model="claude a/1"),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {"_other": _kt_leaf(2, fresh=5, write=37, read=900, out=120)}
    }


def test_kit_tokens_append_each_pricing_flag_that_differs_from_its_default(tmp_path):
    """Six responses of claude-a-1: the default flags; speed fast; tier priority with geo us;
    speed fast with tier priority; no speed and a null tier; the tier "a b". The keys are the
    model name for the first and the fifth, then :fast, :priority:us and :fast:priority in the
    flags' order, and _other for the tier that fits no key."""
    flags = [
        {"speed": "standard", "service_tier": "standard", "inference_geo": "global"},
        {"speed": "fast"},
        {"service_tier": "priority", "inference_geo": "us"},
        {"speed": "fast", "service_tier": "priority"},
        {"service_tier": None},
        {"service_tier": "a b"},
    ]
    rows = [
        _kt_response(f"m{i}", _kt_usage(1, 0, 0, 1, **flag))
        for i, flag in enumerate(flags)
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {
            "_other": _kt_leaf(1, fresh=1, out=1),
            "claude-a-1": _kt_leaf(2, fresh=2, out=2),
            "claude-a-1:fast": _kt_leaf(1, fresh=1, out=1),
            "claude-a-1:fast:priority": _kt_leaf(1, fresh=1, out=1),
            "claude-a-1:priority:us": _kt_leaf(1, fresh=1, out=1),
        }
    }


def test_kit_tokens_read_a_flag_that_is_not_a_string_as_its_default(tmp_path):
    """A response whose speed is a number, whose tier is a boolean and whose geo is a list is
    keyed by its model name alone."""
    flags = {"speed": 1, "service_tier": True, "inference_geo": ["us"]}
    kit = _kt_pass(tmp_path, [_kt_response("m1", _kt_usage(1, 0, 0, 1, **flags))])
    assert kit["tokens"] == {"main": {_KT_MODEL: _kt_leaf(1, fresh=1, out=1)}}


def test_kit_tokens_leave_out_a_response_whose_quantities_are_all_zero(tmp_path):
    """A session whose only response is a <synthetic> one with all four quantities 0, and which
    loads no skill, is measured with tokens {} and loadVersions {}, and no <synthetic> or _other
    key is written anywhere. The control: the same response with an output of 1 is counted,
    under _other, so the key scan can fire."""
    synthetic = _kt_response("m1", _kt_usage(0, 0, 0, 0), model="<synthetic>")
    kit = _kt_pass(tmp_path / "zero", [synthetic])
    # The guard: the pass ran on the session.
    assert kit["registry"] == "read"
    assert kit["tokens"] == {}
    assert kit["loadVersions"] == {}
    assert not {"<synthetic>", "_other"} & set(_kit_keys(kit))
    assert "<synthetic>" not in json.dumps(kit)
    assert "unreadableUsage" not in kit["notCounted"]
    counted = _kt_response("m1", _kt_usage(0, 0, 0, 1), model="<synthetic>")
    control = _kt_pass(tmp_path / "one", [counted])
    assert control["tokens"] == {"main": {"_other": _kt_leaf(1, out=1)}}
    assert "_other" in _kit_keys(control)


def test_kit_tokens_count_each_unreadable_usage_and_leave_a_record_with_neither_key_alone(
    tmp_path,
):
    """One readable response beside eleven assistant records whose usage cannot be read, one per
    cause, and one record with neither message.id nor message.usage: unreadableUsage is 11 and
    tokens holds the readable response alone. The record with neither key adds to neither."""
    nothing = {"cache_creation_input_tokens": 1, "cache_read_input_tokens": 1}
    causes = [
        _kt_record({"model": _KT_MODEL, "usage": _kt_usage(1, 1, 1, 1)}),
        _kt_response("u2", "1 1 1 1"),
        _kt_response("u3", {"input_tokens": 1, **nothing}),
        _kt_response("u4", _kt_usage(-1, 1, 1, 1)),
        _kt_response("u5", _kt_usage(1, 1, True, 1)),
        _kt_response("u6", _kt_usage(1, 1, 1, "5")),
        _kt_response(
            "u7", _kt_usage(1, 1, 1, 50, output_tokens_details={"thinking_tokens": 60})
        ),
        _kt_response(
            "u8",
            _kt_usage(1, 1, 1, 50, output_tokens_details={"thinking_tokens": "40"}),
        ),
        _kt_response("u9", _kt_usage(1, 30, 1, 1, cache_creation=[10, 20])),
        _kt_response(
            "u10",
            _kt_usage(
                1,
                30,
                1,
                1,
                cache_creation={
                    "ephemeral_5m_input_tokens": -10,
                    "ephemeral_1h_input_tokens": 30,
                },
            ),
        ),
        _kt_response(
            "u11",
            _kt_usage(
                1,
                30,
                1,
                1,
                cache_creation={
                    "ephemeral_5m_input_tokens": 20,
                    "ephemeral_1h_input_tokens": 20,
                },
            ),
        ),
    ]
    neither = _kit_call("c1", "Bash", "10:00:20", {"command": "ls"})
    assert not {"id", "usage"} & set(neither["message"])
    rows = [_kt_response("m1", _kt_usage(2, 30, 400, 50)), *causes, neither]
    kit = _kt_pass(tmp_path, rows)
    assert kit["notCounted"]["unreadableUsage"] == 11
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=2, write=30, read=400, out=50)}
    }
    assert kit["tools"]["main"] == {"Bash": 1}


def test_kit_tokens_read_an_id_without_usage_or_a_usage_without_a_string_id_as_unreadable(
    tmp_path,
):
    """A record with only one of message.id and message.usage is unreadable, not no response:
    a numeric id beside a readable usage counts 1, and a response id with no usage counts 1 at
    its first record and nothing at its second, as a later record of a response adds nothing."""
    rows = [
        _kt_record({"id": 7, "model": _KT_MODEL, "usage": _kt_usage(1, 1, 1, 1)}),
        _kt_record({"id": "m9", "model": _KT_MODEL}, uuid="r1"),
        _kt_record({"id": "m9", "model": _KT_MODEL}, uuid="r2"),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["notCounted"]["unreadableUsage"] == 2
    assert kit["tokens"] == {}


def test_kit_tokens_read_a_float_or_a_boolean_where_a_count_belongs_as_unreadable(
    tmp_path,
):
    """One readable response beside three records whose usage cannot be read: an input of 2.0, a
    float though a whole one; a five-minute cache write of true; a thinking count of 40.0.
    unreadableUsage is 3 and tokens holds the readable response alone."""
    split = {"ephemeral_5m_input_tokens": True, "ephemeral_1h_input_tokens": 20}
    rows = [
        _kt_response("m1", _kt_usage(2, 30, 400, 50)),
        _kt_response("u1", _kt_usage(2.0, 30, 400, 50)),
        _kt_response("u2", _kt_usage(1, 30, 1, 1, cache_creation=split)),
        _kt_response(
            "u3",
            _kt_usage(1, 1, 1, 50, output_tokens_details={"thinking_tokens": 40.0}),
        ),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["notCounted"]["unreadableUsage"] == 3
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=2, write=30, read=400, out=50)}
    }


def test_kit_tokens_read_a_figure_above_the_bound_as_unreadable_and_one_at_it_as_a_count(
    tmp_path,
):
    """A count is at most 10**12. Six records are unreadable: four with one of the four API
    quantities at 10**12 + 1, one with a five-minute write and one with a thinking count of
    10**12 + 1, each larger than any whole the bound allows. A response with 10**12 in each of
    the four quantities, its five-minute write and its thinking count, and one with an input and
    a one-hour write of 10**12, are counted figure for figure, and their inputs add up to
    2 * 10**12: the bound holds for each figure, not for a sum."""
    top = 10**12
    at_top = _kt_usage(
        top,
        top,
        top,
        top,
        cache_creation={"ephemeral_5m_input_tokens": top},
        output_tokens_details={"thinking_tokens": top},
    )
    hour = {"ephemeral_1h_input_tokens": top}
    rows = [
        _kt_response("m1", at_top),
        _kt_response("m2", _kt_usage(top, top, 0, 1, cache_creation=hour)),
        _kt_response("u1", _kt_usage(top + 1, 0, 0, 1)),
        _kt_response("u2", _kt_usage(1, top + 1, 0, 1)),
        _kt_response("u3", _kt_usage(1, 0, top + 1, 1)),
        _kt_response("u4", _kt_usage(1, 0, 0, top + 1)),
        _kt_response(
            "u5",
            _kt_usage(
                1, top, 0, 1, cache_creation={"ephemeral_5m_input_tokens": top + 1}
            ),
        ),
        _kt_response(
            "u6",
            _kt_usage(1, 0, 0, top, output_tokens_details={"thinking_tokens": top + 1}),
        ),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["notCounted"]["unreadableUsage"] == 6
    leaf = _kt_leaf(
        2, fresh=2 * top, write5m=top, write1h=top, read=top, thinking=top, out=1
    )
    assert kit["tokens"] == {"main": {_KT_MODEL: leaf}}


def test_kit_tokens_two_huge_figures_under_one_key_leave_the_aggregate_written(
    tmp_path, monkeypatch
):
    """Two responses of one model whose input has 4,300 digits, the most Python reads from text:
    the sum of the two has more digits than Python writes as text, which stopped the whole run
    before it wrote its aggregate. Both are unreadable usage, and the run writes its aggregate
    with tokens {}."""
    big = 10**4300 - 1
    # The guard: the JSON writer refuses the sum the two would make.
    with pytest.raises(ValueError):
        json.dumps(2 * big)
    rows = [
        _kit_prompt("10:00:00"),
        _kt_response("m1", _kt_usage(big, 0, 0, 1)),
        _kt_response("m2", _kt_usage(big, 0, 0, 1), clock="10:00:06"),
    ]
    agg = _run(_kit_store(tmp_path, rows), tmp_path / "out", monkeypatch)
    kit = _kit_usage_of(agg)
    assert kit["notCounted"]["unreadableUsage"] == 2
    assert kit["tokens"] == {}


def test_kit_tokens_read_an_empty_flag_as_its_default(tmp_path):
    """An empty speed, service_tier or inference_geo reads as its default, as an absent one does:
    a tier of "" gives the model name alone, with no trailing `:`, and an empty speed beside the
    tier priority gives claude-a-1:priority, with no empty part between."""
    flags = [
        {"service_tier": ""},
        {"speed": "", "service_tier": "priority"},
        {"inference_geo": ""},
    ]
    rows = [
        _kt_response(f"m{i}", _kt_usage(1, 0, 0, 1, **flag))
        for i, flag in enumerate(flags)
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {
            _KT_MODEL: _kt_leaf(2, fresh=2, out=2),
            "claude-a-1:priority": _kt_leaf(1, fresh=1, out=1),
        }
    }


def test_kit_tokens_key_a_model_name_by_the_program_rule_not_a_skills_or_a_scripts(
    tmp_path,
):
    """The whole model key takes the program rule. A model name with a [1m] suffix and one with
    a + build part fit it, though not the name rule of a skill: each is counted under its own
    key. A model name with a / and no blank, claude/x-1, fits the rule of a skill script but not
    the program rule: it is counted under _other."""
    names = ["claude-x-1[1m]", "claude-x-1+b2"]
    slashed = "claude/x-1"
    # The guard: the name rule refuses the first two and the script rule keeps the third, so the
    # case tells the program rule apart from both.
    assert [ex._kit_key(name, ex.KIT_SKILL) for name in names] == ["_other", "_other"]
    assert ex._kit_key(slashed, ex.KIT_SCRIPT) == slashed
    rows = [
        _kt_response("m1", _kt_usage(1, 0, 0, 1), model=names[0]),
        _kt_response("m2", _kt_usage(2, 0, 0, 2), model=names[1]),
        _kt_response("m3", _kt_usage(4, 0, 0, 4), model=slashed),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["tokens"] == {
        "main": {
            "_other": _kt_leaf(1, fresh=4, out=4),
            "claude-x-1[1m]": _kt_leaf(1, fresh=1, out=1),
            "claude-x-1+b2": _kt_leaf(1, fresh=2, out=2),
        }
    }


def test_kit_load_versions_count_a_cache_segment_only_on_the_phrase_line_once_a_record(
    tmp_path,
):
    """A session whose only load is a project's own skill, whose body quotes a plugin-cache path,
    has loadVersions {}: only the base directory's own line is read. In a second session, a base
    directory under a folder named myplugins/cache and one under a folder named skillsx count
    nothing, as the segment is made of whole path parts; a record with two base-directory blocks
    counts its first, pack-i, once; and a record whose first block names a project's own folder
    counts nothing, though its second block names a plugin cache."""
    phrase = "Base directory for this skill:"
    cache = "/u/x/.claude/plugins/cache/m"
    own = f"{phrase} /u/proj-q/.claude/skills/own-skill"
    body = f"# Own skill\n\nOnce installed, the kit's copy is at {cache}/pack-g/7.0.0/skills/s."
    alone = _kt_pass(
        tmp_path / "own",
        _kt_load_blocks("k1", "own-skill", "10:00:10", f"{own}\n\n{body}"),
    )
    rows = [
        *_kt_load(
            "k2",
            "plan-critic",
            "10:00:20",
            "/u/x/myplugins/cache/m/pack-h/8.0.0/skills/s",
        ),
        *_kt_load("k3", "plan-critic", "10:00:30", f"{cache}/pack-k/1.0.0/skillsx/s"),
        *_kt_load_blocks(
            "k4",
            "plan-critic",
            "10:00:40",
            f"{phrase} {cache}/pack-i/9.0.0/skills/a\n\n# A",
            f"{phrase} {cache}/pack-j/9.1.0/skills/b\n\n# B",
        ),
        *_kt_load_blocks(
            "k5",
            "plan-critic",
            "10:00:50",
            f"{own}\n\n# Own skill",
            f"{phrase} {cache}/pack-l/1.2.0/skills/c\n\n# C",
        ),
    ]
    kit = _kt_pass(tmp_path / "rest", rows)
    # The guard: every load is counted, in skills or in unregistered.
    for usage, n in ((alone, 1), (kit, 4)):
        loads = sum(sum(entry["loads"].values()) for entry in usage["skills"].values())
        assert loads + sum(usage["unregistered"]["skills"].values()) == n
    assert alone["loadVersions"] == {}
    assert kit["loadVersions"] == {"pack-i": {"9.0.0": 1}}


def test_kit_tokens_read_an_empty_id_as_unreadable_and_an_empty_model_as_no_name(
    tmp_path,
):
    """Two records whose message.id is empty are unreadable, each counted, rather than one
    response that the second folds into. A response whose model name is empty is counted under
    _other, even with a flag that alone would make a key."""
    rows = [
        _kt_response("", _kt_usage(1, 0, 0, 1)),
        _kt_response("", _kt_usage(2, 0, 0, 2)),
        _kt_response("m1", _kt_usage(3, 0, 0, 3, speed="fast"), model=""),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["notCounted"]["unreadableUsage"] == 2
    assert kit["tokens"] == {"main": {"_other": _kt_leaf(1, fresh=3, out=3)}}


def _kt_base_dir(path, clock, as_block=True, lead=""):
    """The record that follows a skill load: it names the skill's base directory `path`, as a
    text block or as string content, after the blanks `lead`."""
    text = f"{lead}Base directory for this skill: {path}\n\n# A skill\n\nIts body."
    return {
        "type": "user",
        "isMeta": True,
        "timestamp": _kit_clock(clock),
        "message": {"role": "user", "content": [_text(text)] if as_block else text},
    }


def _kt_load(call_id, skill, clock, path, **shape):
    """A Skill-tool load, its result, and the base-directory record that follows it."""
    return [
        _kit_skill(call_id, skill, clock),
        _kit_result(call_id, clock),
        _kt_base_dir(path, clock, **shape),
    ]


def _kt_load_blocks(call_id, skill, clock, *texts):
    """A Skill-tool load and its result, then the record that follows it written with one text
    block for each text in `texts`, as given."""
    record = {
        "type": "user",
        "isMeta": True,
        "timestamp": _kit_clock(clock),
        "message": {"role": "user", "content": [_text(text) for text in texts]},
    }
    return [_kit_skill(call_id, skill, clock), _kit_result(call_id, clock), record]


def test_kit_load_versions_count_the_plugin_and_version_a_base_directory_names(
    tmp_path,
):
    """Six skill loads, each followed by its base-directory record: a text block; string content
    under a folder with a blank; a project's own skill; a Windows path after leading blanks; a
    version with a + in an Agent-tool helper; a version with an @ in a Workflow agent. And an
    operator's prompt that quotes a base-directory line after other text. loadVersions counts
    the four plugin-cache versions, the + kept and the @ one under _other, the quoted line
    counts nothing, and no other part of any path is written anywhere in kitUsage."""
    cache = "/u/x/.claude/plugins/cache/m"
    # A Windows load path, built from its parts so the file holds no absolute path.
    windows = "\\".join(
        ("C:", "Users", "x", ".claude", "plugins", "cache", "m", "pack-c", "3.0.0", "skills", "s")
    )
    quoted = "Base directory for this skill: /u/.claude/plugins/cache/m/pack-f/6.0.0/skills/s"
    main = [
        *_kt_load("k1", "plan-critic", "10:00:10", f"{cache}/pack-a/1.0.0/skills/s"),
        *_kt_load(
            "k2",
            "task-learnings",
            "10:00:20",
            "/u/a b/.claude/plugins/cache/m/pack-b/2.0.0/skills/s",
            as_block=False,
        ),
        *_kt_load("k3", "own-skill", "10:00:30", "/u/proj-q/.claude/skills/own-skill"),
        *_kt_load("k4", "plan-critic", "10:00:40", windows, lead="  "),
        _kit_prompt("10:00:50", f"see this line: {quoted}"),
    ]
    agent = [
        _A_TASK,
        *_kt_load("s1", "plan-critic", "10:01:00", f"{cache}/pack-d/4.0.0+b5/skills/s"),
    ]
    workflow = [
        _A_TASK,
        *_kt_load("w1", "plan-critic", "10:01:10", f"{cache}/pack-e/5.0.0@x/skills/s"),
    ]
    kit = _kt_pass(tmp_path, main, agents={"a": agent}, workflows={"b": workflow})
    # The guard: the six loads are counted, in skills or in unregistered.
    loads = sum(sum(entry["loads"].values()) for entry in kit["skills"].values())
    assert loads + sum(kit["unregistered"]["skills"].values()) == 6
    assert kit["loadVersions"] == {
        "pack-a": {"1.0.0": 1},
        "pack-b": {"2.0.0": 1},
        "pack-c": {"3.0.0": 1},
        "pack-d": {"4.0.0+b5": 1},
        "pack-e": {"_other": 1},
    }
    parts = ["/u/", "a b", "proj-q", "Users", ".claude", "plugins", "cache", "C:"]
    parts += ["pack-f", "6.0.0", "5.0.0@x"]
    # The scan can fire: every part is in the records the store holds.
    written = json.dumps([*main, *agent, *workflow])
    assert [part for part in parts if part in written] == parts
    assert [part for part in parts if part in json.dumps(kit)] == []


# --- kit usage: tokens per skill span and per Workflow kind ------------------------------------
# Each case calls the pass on a store written to tmp_path, as the token cases above do, and every
# expected number is counted by hand from the records the case writes. Each response's usage is
# _kt_usage(a, b, c, d) with no split and no thinking, so its buckets are input a,
# cacheWriteOther b, cacheRead c and outputOther d, and the digits tell the responses apart in
# any sum.


def _ks_block(call_id, name, tool_input):
    """A tool_use block."""
    return {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}


def _ks_load(message_id, usage, call_id, skill, clock):
    """A response that holds a Skill call of `skill`, and the call's result."""
    block = _ks_block(call_id, "Skill", {"skill": skill})
    return [
        _kt_response(message_id, usage, clock=clock, blocks=[block]),
        _kit_result(call_id, clock),
    ]


def _ks_bash(call_id, clock, response=None):
    """A Bash call at `clock`: made by a response when `response` is (message id, usage), else in
    the kit-usage cases' shape, with neither message.id nor message.usage."""
    if response is None:
        return _kit_call(call_id, "Bash", clock, {"command": "ls"})
    block = _ks_block(call_id, "Bash", {"command": "ls"})
    return _kt_response(*response, clock=clock, blocks=[block])


def _ks_two_records(message_id, usage, clock):
    """One response written as two records, a thinking one and a text one, each with a uuid of
    its own and the response's id and usage, as Claude Code writes a response of two blocks."""
    thinking = {"type": "thinking", "thinking": "a plan"}
    return [
        _kt_response(
            message_id, usage, clock=clock, blocks=[block], uuid=f"{message_id}-{n}"
        )
        for n, block in enumerate((thinking, _text("ok")))
    ]


def _ks_pass(tmp_path, main_rows, agents=None, runs=None, run_files=None):
    """kitUsage of the store written to tmp_path, from a direct call of the pass: an operator's
    prompt, then `main_rows`; each Agent-tool helper of `agents`; for each run folder of `runs`,
    {folder: rows}, one Workflow agent under subagents/workflows/<folder>/; and each Workflow
    agent of `run_files`, {its path under subagents/workflows/: rows}."""
    rows = [_kit_prompt("10:00:00"), *main_rows]
    sdir = _kit_store(tmp_path, rows, agents=agents)
    base = sdir / _KIT_SID / "subagents" / "workflows"
    for folder, agent_rows in (runs or {}).items():
        _write_rows_deep(base / folder / "agent-w.jsonl", agent_rows)
    for path, agent_rows in (run_files or {}).items():
        _write_rows_deep(base / path, agent_rows)
    return ex.kit_usage_for_session(sdir / f"{_KIT_SID}.jsonl")


def _ks_one_span_rows():
    """Responses r1 to r5 on the main thread: r2 holds a Skill call of plan-critic, r3 is written
    as two records, and an operator's prompt comes between r4 and r5."""
    return [
        _kt_response("r1", _kt_usage(1, 10, 100, 1000), clock="10:00:01"),
        *_ks_load("r2", _kt_usage(2, 20, 200, 2000), "k1", "plan-critic", "10:00:02"),
        *_ks_two_records("r3", _kt_usage(3, 30, 300, 3000), "10:00:03"),
        _kt_response("r4", _kt_usage(4, 40, 400, 4000), clock="10:00:04"),
        _kit_prompt("10:00:05", "next step please"),
        _kt_response("r5", _kt_usage(5, 50, 500, 5000), clock="10:00:06"),
    ]


# The one span of the store above holds r3 and r4, r3 once though it is written as two records:
# r2, which loads the skill, is counted before the span its call opens, and the operator's prompt
# ends the span before r5.
_KS_ONE_SPAN_TOKENS = {
    "responses": [2],
    "input": [7],
    "cacheWriteOther": [70],
    "cacheRead": [700],
    "outputOther": [7000],
}


def test_kit_span_tokens_hold_the_responses_in_a_span_not_the_one_that_opens_it(
    tmp_path,
):
    """r1, then r2 holding a Skill call of plan-critic, r3 written as two records, r4, an
    operator's prompt and r5: the skill's one span holds r3 once and r4 (responses 2, input 7,
    cacheWriteOther 70, cacheRead 700, outputOther 7000), r1, r2 and r5 are in no span, and
    tokens.main holds all five. Had r2 joined the span, responses would read 3 and input 9; had
    r5, input 12; had r3's second record added it again, responses 3 and input 10."""
    kit = _kt_pass(tmp_path, _ks_one_span_rows())
    entry = kit["skills"][_PLAN_CRITIC_ID]
    assert entry["spans"] == [[0, 2, 0]]
    assert entry["spanTokens"] == _KS_ONE_SPAN_TOKENS
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(5, fresh=15, write=150, read=1500, out=15000)}
    }


def test_kit_span_tokens_give_the_response_that_loads_the_next_skill_to_the_span_before(
    tmp_path,
):
    """r1 loads plan-critic, r2, r3 loads task-learnings, r4: plan-critic's span holds r2 and r3,
    since r3 is counted while that span is open, before its own call opens the next; the
    task-learnings span holds r4 alone."""
    rows = [
        *_ks_load("r1", _kt_usage(1, 10, 100, 1000), "k1", "plan-critic", "10:00:01"),
        _kt_response("r2", _kt_usage(2, 20, 200, 2000), clock="10:00:02"),
        *_ks_load(
            "r3", _kt_usage(3, 30, 300, 3000), "k2", "task-learnings", "10:00:03"
        ),
        _kt_response("r4", _kt_usage(4, 40, 400, 4000), clock="10:00:04"),
    ]
    kit = _kt_pass(tmp_path, rows)
    assert kit["skills"][_PLAN_CRITIC_ID]["spanTokens"] == {
        "responses": [2],
        "input": [5],
        "cacheWriteOther": [50],
        "cacheRead": [500],
        "outputOther": [5000],
    }
    assert kit["skills"][_TASK_LEARNINGS_ID]["spanTokens"] == {
        "responses": [1],
        "input": [4],
        "cacheWriteOther": [40],
        "cacheRead": [400],
        "outputOther": [4000],
    }
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(4, fresh=10, write=100, read=1000, out=10000)}
    }


def test_kit_span_tokens_keep_one_entry_per_span_and_leave_out_a_quantity_zero_in_all(
    tmp_path,
):
    """plan-critic loaded by r1, then again by r2, whose input is 0, then an operator's prompt and
    r3: spans keeps its two entries, every spanTokens list has two entries, the second 0 (r2 is
    in the first span, and the second span holds no response), and input, which r1 and r3 carry
    outside the spans, is left out."""
    rows = [
        *_ks_load("r1", _kt_usage(1, 10, 100, 1000), "k1", "plan-critic", "10:00:01"),
        *_ks_load("r2", _kt_usage(0, 20, 200, 2000), "k2", "plan-critic", "10:00:02"),
        _kit_prompt("10:00:03", "next step please"),
        _kt_response("r3", _kt_usage(3, 30, 300, 3000), clock="10:00:04"),
    ]
    kit = _kt_pass(tmp_path, rows)
    entry = kit["skills"][_PLAN_CRITIC_ID]
    assert entry["spans"] == [[0, 0, 0], [0, 0, 0]]
    assert entry["spanTokens"] == {
        "responses": [1, 0],
        "cacheWriteOther": [20, 0],
        "cacheRead": [200, 0],
        "outputOther": [2000, 0],
    }
    # The guard: the session's responses carry input, only outside the spans.
    assert kit["tokens"]["main"][_KT_MODEL]["input"] == 4


def test_kit_span_tokens_stand_beside_spans_in_skills_by_name_when_the_registry_is_not_read(
    tmp_path,
):
    """The one-span store, run by a copy of the extractor whose plugin has no manifest: the load
    is kept by name, and skillsByName's plan-critic holds the same spans and spanTokens as the
    registry's id does when the manifest is read; no skills key is written."""
    sdir = _kit_store(tmp_path, [_kit_prompt("10:00:00"), *_ks_one_span_rows()])
    usage = _kit_usage_without_registry(tmp_path, sdir)[_KIT_SID]
    assert usage["registry"] == "not read"
    assert "skills" not in usage
    entry = usage["skillsByName"]["plan-critic"]
    assert entry["spans"] == [[0, 2, 0]]
    assert entry["spanTokens"] == _KS_ONE_SPAN_TOKENS


def test_kit_span_tokens_of_a_helpers_span_hold_only_that_helpers_responses(tmp_path):
    """An Agent-tool helper: h1 loads plan-critic, then h2 and h3. The main thread: m1 loads
    task-learnings, m2, an operator's prompt at 10:00:15, between h1 and h2 by timestamp, and m3.
    The helper's span holds h2 and h3, uncut by the main thread's prompt; the main span holds m2
    alone, though h1 falls inside it by timestamp; tokens.agent holds h1 to h3, and workflows is
    {}: an Agent-tool helper's responses are in no Workflow kind."""
    main = [
        *_ks_load(
            "m1", _kt_usage(1, 10, 100, 1000), "k1", "task-learnings", "10:00:01"
        ),
        _kt_response("m2", _kt_usage(2, 20, 200, 2000), clock="10:00:12"),
        _kit_prompt("10:00:15", "next step please"),
        _kt_response("m3", _kt_usage(3, 30, 300, 3000), clock="10:00:16"),
    ]
    helper = [
        _A_TASK,
        *_ks_load("h1", _kt_usage(4, 40, 400, 4000), "s1", "plan-critic", "10:00:10"),
        _kt_response("h2", _kt_usage(5, 50, 500, 5000), clock="10:00:20"),
        _kt_response("h3", _kt_usage(6, 60, 600, 6000), clock="10:00:30"),
    ]
    kit = _kt_pass(tmp_path, main, agents={"a": helper})
    helper_entry = kit["skills"][_PLAN_CRITIC_ID]
    assert helper_entry["loads"] == {"agent": 1}
    assert helper_entry["spanTokens"] == {
        "responses": [2],
        "input": [11],
        "cacheWriteOther": [110],
        "cacheRead": [1100],
        "outputOther": [11000],
    }
    assert kit["skills"][_TASK_LEARNINGS_ID]["spanTokens"] == {
        "responses": [1],
        "input": [2],
        "cacheWriteOther": [20],
        "cacheRead": [200],
        "outputOther": [2000],
    }
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(3, fresh=6, write=60, read=600, out=6000)},
        "agent": {_KT_MODEL: _kt_leaf(3, fresh=15, write=150, read=1500, out=15000)},
    }
    assert kit["workflows"] == {}


def test_kit_workflow_tokens_add_up_every_run_of_a_kind(tmp_path):
    """Two Workflow calls, named review-x and review-y, one kind, each with a run folder of one
    agent with one response, the first written as two records: the kind's tokens are the two
    responses' sum, each response once, beside its 2 runs, and tokens.workflow holds both. The
    main-thread response that makes the first call counts under main only, in no kind."""
    call = _ks_block("w1", "Workflow", {"scriptPath": "wf/a.js"})
    main = [
        _kt_response(
            "m1", _kt_usage(7, 70, 700, 7000), clock="10:00:01", blocks=[call]
        ),
        _kit_workflow_result("w1", "10:00:02", workflowName="review-x", runId="wf_r1"),
        _kit_call("w2", "Workflow", "10:00:03", {"scriptPath": "wf/b.js"}),
        _kit_workflow_result("w2", "10:00:04", workflowName="review-y", runId="wf_r2"),
    ]
    first = _ks_two_records("f1", _kt_usage(1, 10, 100, 1000), "10:00:05")
    runs = {
        "wf_r1": [_A_TASK, *first],
        "wf_r2": [_A_TASK, _kt_response("f2", _kt_usage(2, 20, 200, 2000))],
    }
    kit = _ks_pass(tmp_path, main, runs=runs)
    assert kit["workflows"] == {
        "3 review code/branch": {
            "main": 2,
            "tokens": _kt_leaf(2, fresh=3, write=30, read=300, out=3000),
        }
    }
    assert kit["tokens"] == {
        "main": {_KT_MODEL: _kt_leaf(1, fresh=7, write=70, read=700, out=7000)},
        "workflow": {_KT_MODEL: _kt_leaf(2, fresh=3, write=30, read=300, out=3000)},
    }


def test_kit_workflow_tokens_add_up_every_agent_of_a_run_in_its_folder_or_below(
    tmp_path,
):
    """A Workflow call named review-x whose result names wf_r1, and three agents of that run,
    each with one response: two agent files in wf_r1 and one in a folder nested in it. The run
    id is the folder directly under subagents/workflows/, so all three are wf_r1's: the kind's
    tokens are the three responses' sum beside its 1 run, and no unnamed kind is written, which
    the nested agent would add were its own folder its run id."""
    main = [
        _kit_call("w1", "Workflow", "10:00:01", {"scriptPath": "wf/a.js"}),
        _kit_workflow_result("w1", "10:00:02", workflowName="review-x", runId="wf_r1"),
    ]
    responses = {
        "wf_r1/agent-v.jsonl": _kt_response("f1", _kt_usage(1, 10, 100, 1000)),
        "wf_r1/agent-w.jsonl": _kt_response("f2", _kt_usage(2, 20, 200, 2000)),
        "wf_r1/nested/agent-x.jsonl": _kt_response("f3", _kt_usage(4, 40, 400, 4000)),
    }
    run_files = {path: [_A_TASK, row] for path, row in responses.items()}
    kit = _ks_pass(tmp_path, main, run_files=run_files)
    leaf = _kt_leaf(3, fresh=7, write=70, read=700, out=7000)
    # The guard: all three agents are read, each response counted under tokens.workflow.
    assert kit["tokens"] == {"workflow": {_KT_MODEL: leaf}}
    assert kit["workflows"] == {"3 review code/branch": {"main": 1, "tokens": leaf}}


def test_kit_workflow_tokens_of_a_run_folder_no_result_names_go_to_unnamed(tmp_path):
    """A run sample-build whose result names wf_r1, which has no folder, and a folder wf_r7 that
    no Workflow result names, whose agent makes one response: that response's figures are the
    unnamed kind's tokens, with no thread count, and the build kind keeps its run and no
    tokens."""
    main = [
        _kit_call("w1", "Workflow", "10:00:01", {"scriptPath": "wf/a.js"}),
        _kit_workflow_result(
            "w1", "10:00:02", workflowName="sample-build", runId="wf_r1"
        ),
    ]
    runs = {"wf_r7": [_A_TASK, _kt_response("f1", _kt_usage(1, 10, 100, 1000))]}
    kit = _ks_pass(tmp_path, main, runs=runs)
    # The guard: the folder's agent made a counted response.
    leaf = _kt_leaf(1, fresh=1, write=10, read=100, out=1000)
    assert kit["tokens"] == {"workflow": {_KT_MODEL: leaf}}
    assert kit["workflows"] == {
        "1 build code": {"main": 1},
        "unnamed": {"tokens": leaf},
    }


def test_kit_workflow_tokens_of_an_agent_in_no_run_folder_go_to_unnamed(tmp_path):
    """A Workflow agent written directly under subagents/workflows/, in no run folder, has no run
    id for a result to name: its response counts under tokens.workflow and under the unnamed
    kind's tokens, so the kinds' tokens still add up to the workflow thread's."""
    sdir = _kit_store(tmp_path, [_kit_prompt("10:00:00")])
    path = sdir / _KIT_SID / "subagents" / "workflows" / "agent-w.jsonl"
    _write_rows_deep(path, [_A_TASK, _kt_response("f1", _kt_usage(1, 10, 100, 1000))])
    kit = ex.kit_usage_for_session(sdir / f"{_KIT_SID}.jsonl")
    leaf = _kt_leaf(1, fresh=1, write=10, read=100, out=1000)
    assert kit["tokens"] == {"workflow": {_KT_MODEL: leaf}}
    assert kit["workflows"] == {"unnamed": {"tokens": leaf}}


@pytest.mark.parametrize("own_name", [None, "review-z"], ids=["nameless", "named"])
def test_kit_workflow_tokens_of_a_run_only_a_resume_names_go_to_the_resumed_runs_kind(
    tmp_path, own_name
):
    """A run sample-build (the build kind) whose result names wf_r1, then a resume of wf_r1 whose
    result names wf_r9, with no name of its own or with the name review-z, and a folder wf_r9
    whose agent makes one response: either way the response is the build kind's tokens and the
    build kind keeps its 1 run. The kind the resume's own name would give, unnamed for the
    nameless one and a review kind for review-z, is not written, as the resumed run's kind comes
    first."""
    resume = {"resumeFromRunId": "wf_r1", "scriptPath": "wf/a.js"}
    named = {"workflowName": own_name} if own_name else {}
    main = [
        _kit_call("w1", "Workflow", "10:00:01", {"scriptPath": "wf/a.js"}),
        _kit_workflow_result(
            "w1", "10:00:02", workflowName="sample-build", runId="wf_r1"
        ),
        _kit_call("w2", "Workflow", "10:00:03", resume),
        _kit_workflow_result("w2", "10:00:04", runId="wf_r9", **named),
    ]
    runs = {"wf_r9": [_A_TASK, _kt_response("f1", _kt_usage(2, 20, 200, 2000))]}
    kit = _ks_pass(tmp_path, main, runs=runs)
    assert kit["workflows"] == {
        "1 build code": {
            "main": 1,
            "tokens": _kt_leaf(1, fresh=2, write=20, read=200, out=2000),
        }
    }


def test_kit_workflow_tokens_of_a_resume_of_a_run_not_made_here_go_to_its_own_names_kind(
    tmp_path,
):
    """A resume of wf_r0, a run no Workflow call of the session made, whose result names wf_r8
    and the name review-x, and a folder wf_r8 whose agent makes one response: the response is
    the review kind's tokens, and that kind holds no thread count, since a resume is not counted
    as a run."""
    resume = {"resumeFromRunId": "wf_r0", "scriptPath": "wf/a.js"}
    main = [
        _kit_call("w1", "Workflow", "10:00:01", resume),
        _kit_workflow_result("w1", "10:00:02", workflowName="review-x", runId="wf_r8"),
    ]
    runs = {"wf_r8": [_A_TASK, _kt_response("f1", _kt_usage(3, 30, 300, 3000))]}
    kit = _ks_pass(tmp_path, main, runs=runs)
    assert kit["workflows"] == {
        "3 review code/branch": {
            "tokens": _kt_leaf(1, fresh=3, write=30, read=300, out=3000)
        }
    }


def test_kit_workflow_tokens_of_a_resume_named_only_by_its_scripts_meta_go_to_that_kind(
    tmp_path,
):
    """A resume of wf_r0, a run no Workflow call of the session made, whose inline script's meta
    names review-x and whose result names wf_r8 but no workflowName, and a folder wf_r8 whose
    agent makes one response: the resume's own name is read as a counted run's is, the meta's
    name when the result gives none, so the response is the review kind's tokens, that kind
    holds no thread count, and no unnamed kind is written."""
    meta = "export const meta = {\n  name: 'review-x',\n  description: 'x',\n}\n"
    resume = {"resumeFromRunId": "wf_r0", "script": meta}
    main = [
        _kit_call("w1", "Workflow", "10:00:01", resume),
        _kit_workflow_result("w1", "10:00:02", runId="wf_r8"),
    ]
    runs = {"wf_r8": [_A_TASK, _kt_response("f1", _kt_usage(3, 30, 300, 3000))]}
    kit = _ks_pass(tmp_path, main, runs=runs)
    assert kit["workflows"] == {
        "3 review code/branch": {
            "tokens": _kt_leaf(1, fresh=3, write=30, read=300, out=3000)
        }
    }


def test_kit_workflow_tokens_of_a_run_named_only_by_its_scripts_meta_go_to_that_kind(
    tmp_path,
):
    """A Workflow call whose inline script's meta names sample-build and whose result names the
    run wf_r1 but no workflowName, and a folder wf_r1 whose agent makes one response: the meta's
    name gives the run its kind for its count and its tokens alike, so the build kind holds its
    1 run and the response's figures, and no unnamed kind is written."""
    meta = "export const meta = {\n  name: 'sample-build',\n  description: 'x',\n}\n"
    main = [
        _kit_call("w1", "Workflow", "10:00:01", {"script": meta}),
        _kit_workflow_result("w1", "10:00:02", runId="wf_r1"),
    ]
    runs = {"wf_r1": [_A_TASK, _kt_response("f1", _kt_usage(2, 20, 200, 2000))]}
    kit = _ks_pass(tmp_path, main, runs=runs)
    assert kit["workflows"] == {
        "1 build code": {
            "main": 1,
            "tokens": _kt_leaf(1, fresh=2, write=20, read=200, out=2000),
        }
    }


def test_kit_workflow_tokens_of_a_run_id_two_runs_name_go_to_the_first_runs_kind(
    tmp_path,
):
    """Two Workflow calls whose results both name wf_r1, the first with the name sample-build
    and the second with review-x, and a folder wf_r1 whose agent makes one response: the second
    run, of a run id already counted, is not counted, and the run id keeps the first run's kind,
    so the build kind holds the 1 run and the response's figures, and no review kind is
    written."""
    main = [
        _kit_call("w1", "Workflow", "10:00:01", {"scriptPath": "wf/a.js"}),
        _kit_workflow_result(
            "w1", "10:00:02", workflowName="sample-build", runId="wf_r1"
        ),
        _kit_call("w2", "Workflow", "10:00:03", {"scriptPath": "wf/b.js"}),
        _kit_workflow_result("w2", "10:00:04", workflowName="review-x", runId="wf_r1"),
    ]
    runs = {"wf_r1": [_A_TASK, _kt_response("f1", _kt_usage(1, 10, 100, 1000))]}
    kit = _ks_pass(tmp_path, main, runs=runs)
    assert kit["workflows"] == {
        "1 build code": {
            "main": 1,
            "tokens": _kt_leaf(1, fresh=1, write=10, read=100, out=1000),
        }
    }


def test_kit_span_and_workflow_tokens_hold_a_sum_past_the_bound_of_one_figure(tmp_path):
    """A count is at most 10**12, and nothing bounds a sum of counts. m1 loads plan-critic, and
    its span holds m2 and m3; a Workflow call named sample-build runs wf_r1, whose agent makes f1
    and f2; m2, m3, f1 and f2 each have an input of 10**12. The span's input is [2 * 10**12] and
    the build kind's input 2 * 10**12, each response counted figure for figure, as tokens adds
    them."""
    top = 10**12
    main = [
        *_ks_load("m1", _kt_usage(1, 0, 0, 1), "k1", "plan-critic", "10:00:01"),
        _kt_response("m2", _kt_usage(top, 0, 0, 1), clock="10:00:02"),
        _kt_response("m3", _kt_usage(top, 0, 0, 1), clock="10:00:03"),
        _kit_call("w1", "Workflow", "10:00:04", {"scriptPath": "wf/a.js"}),
        _kit_workflow_result(
            "w1", "10:00:05", workflowName="sample-build", runId="wf_r1"
        ),
    ]
    run = [
        _A_TASK,
        _kt_response("f1", _kt_usage(top, 0, 0, 1)),
        _kt_response("f2", _kt_usage(top, 0, 0, 1)),
    ]
    kit = _ks_pass(tmp_path, main, runs={"wf_r1": run})
    assert kit["skills"][_PLAN_CRITIC_ID]["spanTokens"] == {
        "responses": [2],
        "input": [2 * top],
        "outputOther": [2],
    }
    assert kit["workflows"] == {
        "1 build code": {"main": 1, "tokens": _kt_leaf(2, fresh=2 * top, out=2)}
    }


def _ks_quiet_pass(tmp_path, span_response=None, unnamed_response=None):
    """kitUsage of a store with a load of plan-critic and a Bash call in its span, a Workflow call
    named sample-build whose result names the run wf_a, whose agent makes a Bash call, and a
    folder wf_b that no result names, whose agent makes one too. The span's call and wf_b's are
    made by responses when `span_response` and `unnamed_response` are given; no other record
    carries message.id or message.usage."""
    main = [
        _kit_skill("k1", "plan-critic", "10:00:01"),
        _kit_result("k1", "10:00:01"),
        _ks_bash("c1", "10:00:02", span_response),
        _kit_result("c1", "10:00:03"),
        _kit_call("w1", "Workflow", "10:00:04", {"scriptPath": "wf/a.js"}),
        _kit_workflow_result(
            "w1", "10:00:05", workflowName="sample-build", runId="wf_a"
        ),
    ]
    runs = {
        "wf_a": [_A_TASK, _ks_bash("f1", "10:00:06"), _kit_result("f1", "10:00:07")],
        "wf_b": [
            _A_TASK,
            _ks_bash("g1", "10:00:08", unnamed_response),
            _kit_result("g1", "10:00:09"),
        ],
    }
    return _ks_pass(tmp_path, main, runs=runs)


def test_kit_token_figures_add_no_key_to_a_session_whose_records_carry_no_usage(
    tmp_path,
):
    """The kit-usage cases' shape, in which no assistant record carries message.id or
    message.usage: tokens is {}, no unreadableUsage is counted, the skill's entry holds its loads
    and its span [2, 4, 0] only, the build kind its run only, and no unnamed kind is written,
    though both run folders are read. The control, the same store with the span's Bash call and
    wf_b's made by responses, gets spanTokens and an unnamed kind, so each check can fire."""
    kit = _ks_quiet_pass(tmp_path / "quiet")
    assert kit["tokens"] == {}
    assert "unreadableUsage" not in kit["notCounted"]
    assert kit["skills"] == {
        _PLAN_CRITIC_ID: {"loads": {"model": 1}, "spans": [[2, 4, 0]]}
    }
    assert kit["workflows"] == {"1 build code": {"main": 1}}
    # The guard: both run folders' agents were read.
    assert kit["tools"]["workflow"] == {"Bash": 2}
    control = _ks_quiet_pass(
        tmp_path / "control",
        span_response=("c1m", _kt_usage(1, 10, 100, 1000)),
        unnamed_response=("g1m", _kt_usage(2, 20, 200, 2000)),
    )
    assert control["skills"][_PLAN_CRITIC_ID]["spanTokens"] == {
        "responses": [1],
        "input": [1],
        "cacheWriteOther": [10],
        "cacheRead": [100],
        "outputOther": [1000],
    }
    assert control["workflows"] == {
        "1 build code": {"main": 1},
        "unnamed": {"tokens": _kt_leaf(1, fresh=2, write=20, read=200, out=2000)},
    }


# --- replies cut off (v14) --------------------------------------------------------------------
# Synthetic records in the shape Claude Code writes them: a reply is one or more assistant records
# that share a message id, the cut is a user record of the harness's own (isMeta) in one of two
# wordings, and a cause is an assistant record marked isApiErrorMessage with a synthetic model.
_CUT_START = "Your response above was cut off mid-stream"
_CUT_WORDINGS = {
    "next-message": f"{_CUT_START} and only your next message is delivered.",
    "resume": f"{_CUT_START}. Resume directly from where it stops.",
}
_CUT_MODEL = "claude-a-1"
_SLEEP_TEXT = (
    "API Error: Your computer went to sleep mid-response. "
    "The response above may be incomplete."
)
_SIGN_IN_TEXT = (
    "Nothing was sent: this session can't continue on your current sign-in. "
    "To keep your current sign-in, start a new session."
)
_SIGNED_THINKING = {"type": "thinking", "thinking": "", "signature": "c2lnbmVk"}


def _cut(clock, wording="resume", **overrides):
    """The harness's record of a cut reply, at `clock`."""
    record = {
        "type": "user",
        "isMeta": True,
        "timestamp": _kit_clock(clock),
        "message": {"role": "user", "content": _CUT_WORDINGS[wording]},
    }
    return {**record, **overrides}


def _reply(clock, message_id, *blocks):
    """One assistant record of the reply `message_id`, at `clock`."""
    return _kt_record(
        {"id": message_id, "model": _CUT_MODEL}, clock=clock, blocks=list(blocks)
    )


def _stop(clock, text, error="server_error"):
    """A record that stops a turn: an API error with the harness's `text`, at `clock`."""
    return _limit_stop(text, error=error, timestamp=_kit_clock(clock))


def _cut_run(tmp_path, monkeypatch, main_rows, agents=None):
    """The aggregate of a store with one session: a prompt, `main_rows`, and its helpers."""
    rows = [_kit_prompt("10:00:00"), *main_rows]
    return _run(_kit_store(tmp_path, rows, agents), tmp_path / "out", monkeypatch)


def _cut_of(agg, thread="main", sid=_KIT_SID):
    return _session_of(agg, sid)["cutReplies"][thread]


def _near(**counts):
    """The aggregate's `nextTo` with every group at 0 but those given ("_" for "-")."""
    groups = ("usage-limit", "sleep", "access-error", "none", "noTime")
    given = {name.replace("_", "-"): n for name, n in counts.items()}
    assert set(given) <= set(groups)
    return {group: given.get(group, 0) for group in groups}


@pytest.mark.parametrize("wording", sorted(_CUT_WORDINGS))
def test_a_cut_next_to_a_sleep_names_the_reply_and_what_was_kept(
    tmp_path, monkeypatch, wording
):
    """A reply of two records, a signed thinking block with no text and 11 characters of text, a
    sleep record a minute later and the cut two minutes after that. The cut names the reply's own
    model, never the sleep record's synthetic one, the 11 characters, and the sleep 120 seconds
    before it. The case holds for both wordings of the cut record."""
    rows = [
        _reply("10:01:00", "m1", _SIGNED_THINKING),
        _reply("10:01:01", "m1", _text("half a line")),
        _stop("10:02:00", _SLEEP_TEXT),
        _cut("10:04:00", wording),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    assert _cut_of(agg) == {
        "cuts": 1,
        "sleeps": 1,
        "replies": [
            {
                "time": _kit_clock("10:04:00"),
                "model": _CUT_MODEL,
                "kept": {"text": 11},
                "nearestCause": {"kind": "sleep", "seconds": -120},
            }
        ],
    }
    assert _cut_of(agg, "subAgents") == {"cuts": 0, "sleeps": 0, "replies": []}
    stats = agg["stats"]["cutReplies"]
    assert stats["nextToSeconds"] == ex.CUT_CAUSE_NEAR_S
    assert stats["main"]["nextTo"] == _near(sleep=1)


def test_a_cut_next_to_a_usage_limit_counts_every_record_of_its_message(
    tmp_path, monkeypatch
):
    """The cut reply is three records of one message: 9 characters of thinking, 4 of text and a
    tool call whose input is 16 characters of JSON. The record of another message before it adds
    nothing. The limit stops the next request 3 seconds after the cut; a sleep an hour before is
    the farther cause and is not named."""
    rows = [
        _stop("09:04:00", _SLEEP_TEXT),
        _reply("10:01:00", "m0", _text("an earlier reply that was whole")),
        _reply("10:02:00", "m1", {"type": "thinking", "thinking": "nine char"}),
        _reply("10:02:01", "m1", _text("four")),
        _reply(
            "10:02:02",
            "m1",
            {
                "type": "tool_use",
                "id": "t1",
                "name": "Bash",
                "input": {"command": "ls"},
            },
        ),
        _cut("10:04:00"),
        _stop("10:04:03", _LIMIT_SENTENCE, error="rate_limit"),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    main = _cut_of(agg)
    (reply,) = main["replies"]
    assert reply["kept"] == {
        "thinking": 9,
        "text": 4,
        "toolCall": len('{"command": "ls"}'),
    }
    assert reply["nearestCause"] == {"kind": "usage-limit", "seconds": 3}
    assert (main["cuts"], main["sleeps"]) == (1, 1)
    assert agg["stats"]["cutReplies"]["main"]["nextTo"] == _near(usage_limit=1)


def test_a_cut_next_to_nothing_and_a_reply_of_which_nothing_was_kept(
    tmp_path, monkeypatch
):
    """Three cuts after one sleep. The first is as far from it as counts, the second is one second
    farther, so it is next to nothing and still names the sleep, and the third has no reply of its
    own, because the cut before it took the last one. Nothing readable was kept of any of the
    three: a signed thinking block without its text is nothing readable, and it is counted as
    such, with no size of 0."""
    near = ex.CUT_CAUSE_NEAR_S
    start = 10 * 3600

    def at(seconds):
        return f"{seconds // 3600:02}:{seconds % 3600 // 60:02}:{seconds % 60:02}"

    rows = [
        _stop(at(start), _SLEEP_TEXT),
        _reply(at(start + 1), "m1", _SIGNED_THINKING),
        _cut(at(start + near)),
        _reply(at(start + near), "m2", _SIGNED_THINKING),
        _cut(at(start + near + 1)),
        _cut(at(start + near + 60)),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    replies = _cut_of(agg)["replies"]
    assert [r["kept"] for r in replies] == [{}, {}, {}]
    assert [r["model"] for r in replies] == [_CUT_MODEL, _CUT_MODEL, None]
    distances = [r["nearestCause"]["seconds"] for r in replies]
    assert distances == [-near, -near - 1, -near - 60]
    main = agg["stats"]["cutReplies"]["main"]
    assert main == {
        "cuts": 3,
        "sleeps": 1,
        "keptNothing": 3,
        "nextTo": _near(sleep=1, none=2),
        "shares": {
            "usage-limit": 0.0,
            "sleep": 0.333,
            "access-error": 0.0,
            "none": 0.667,
            "noTime": 0.0,
        },
    }


def test_a_record_the_harness_wrote_itself_is_no_reply(tmp_path, monkeypatch):
    """Claude Code also writes an assistant record of its own that is no API error: a synthetic
    model and a fixed sentence. It stands after a reply of 4 characters, before the cut of that
    reply, and again before a second cut that has no reply. The first cut names the reply's own
    model and its 4 characters, and the second one no reply and nothing kept."""

    def own(clock, message_id):
        row = _reply(clock, message_id, _text("No response requested."))
        row["message"]["model"] = "<synthetic>"
        return row

    rows = [
        _reply("10:01:00", "m1", _text("half")),
        own("10:02:00", "s1"),
        _cut("10:03:00"),
        own("10:04:00", "s2"),
        _cut("10:05:00"),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    replies = [(r["model"], r["kept"]) for r in _cut_of(agg)["replies"]]
    assert replies == [(_CUT_MODEL, {"text": 4}), (None, {})]
    assert agg["stats"]["cutReplies"]["main"]["keptNothing"] == 1


def test_a_cut_in_a_sub_agent_counts_apart_and_sees_its_own_thread_only(
    tmp_path, monkeypatch
):
    """Helper `a` was cut twice and slept once, helper `b` slept once at the minute of a's first
    cut, and so did the main thread, which was not cut. The two cuts count under subAgents alone;
    the first names a's own sleep, 5 minutes after it, not the nearer ones of the other threads."""
    helper = [
        {**_A_TASK, "timestamp": _kit_clock("10:00:30")},
        _reply("10:01:00", "h1", _text("one")),
        _cut("10:05:00", "next-message"),
        _reply("10:06:00", "h2", _text("more")),
        _cut("10:09:00", "next-message"),
        _stop("10:10:00", _SLEEP_TEXT),
    ]
    other = [_A_TASK, _stop("10:05:00", _SLEEP_TEXT)]
    rows = [_reply("10:00:10", "m1", _text("ok")), _stop("10:05:00", _SLEEP_TEXT)]
    agg = _cut_run(tmp_path, monkeypatch, rows, agents={"a": helper, "b": other})
    assert _cut_of(agg) == {"cuts": 0, "sleeps": 1, "replies": []}
    sub = _cut_of(agg, "subAgents")
    assert (sub["cuts"], sub["sleeps"]) == (2, 2)
    assert [r["kept"] for r in sub["replies"]] == [{"text": 3}, {"text": 4}]
    assert [r["nearestCause"]["seconds"] for r in sub["replies"]] == [300, 60]
    stats = agg["stats"]["cutReplies"]
    assert [stats[part]["cuts"] for part in ("main", "subAgents", "all")] == [0, 2, 2]
    assert [stats[part]["sleeps"] for part in ("main", "subAgents", "all")] == [1, 2, 3]
    assert stats["subAgents"]["nextTo"] == stats["all"]["nextTo"] == _near(sleep=2)
    # No cut is no share, never a share of 0.
    assert stats["main"]["shares"] is None


def test_the_same_words_anywhere_else_are_no_cut_and_no_sleep(tmp_path, monkeypatch):
    """The sentences of both records in a tool result, a notification that quotes them further in,
    a request blob, a queued message, a person's own message and the agent's prose: none counts,
    on either thread. The control, one record of each kind among them, counts one of each."""
    words = f"{_CUT_WORDINGS['resume']} {_SLEEP_TEXT}"
    quoting = [
        _kit_call("t1", "Bash", "10:01:00", {"command": "ls"}),
        {
            **_tool_result("t1", words),
            "timestamp": _kit_clock("10:01:01"),
            "isMeta": True,
        },
        _cut(
            "10:01:02",
            message={"role": "user", "content": f"<task-notification>{words}"},
        ),
        {"type": "api-request-blob", "isMeta": True, "message": {"content": words}},
        {
            "type": "attachment",
            "attachment": {"type": "queued_command", "prompt": words},
        },
        _kit_prompt("10:01:03", words),
        _reply("10:01:04", "m1", _text(words)),
        _reply("10:01:05", "m2", _text(_SLEEP_TEXT)),
    ]
    agg = _cut_run(tmp_path / "quoted", monkeypatch, quoting, agents={"a": quoting})
    none = {"cuts": 0, "sleeps": 0, "replies": []}
    assert _cut_of(agg) == none
    assert _cut_of(agg, "subAgents") == none
    real = [*quoting, _stop("10:01:06", _SLEEP_TEXT), _cut("10:01:07")]
    agg = _cut_run(tmp_path / "control", monkeypatch, real, agents={"a": real})
    for thread in ("main", "subAgents"):
        counted = _cut_of(agg, thread)
        assert (counted["cuts"], counted["sleeps"]) == (1, 1), thread


@pytest.mark.parametrize(
    ("text", "error", "kind"),
    [
        ("Not logged in", "authentication_failed", "access-error"),
        (
            "Your organization has disabled access",
            "oauth_org_not_allowed",
            "access-error",
        ),
        ("Your account is on hold", "account_on_hold", "access-error"),
        ("Could not load credentials", "cloud_credential_error", "access-error"),
        (_SIGN_IN_TEXT, "invalid_request", "access-error"),
        ("Nothing was sent: the prompt is too long", "invalid_request", None),
        ("API Error: Connection lost mid-response.", "server_error", None),
        ("API Error", {"type": "authentication_failed"}, None),
    ],
)
def test_an_access_error_is_a_cause_and_another_api_error_is_none(
    tmp_path, monkeypatch, text, error, kind
):
    """The error code says sign-in, organisation, account or cloud credentials; the refusal to go
    on under another sign-in carries the general code invalid_request, so its text says it. An API
    error of another kind is no cause, and a code that is no string does not stop the run."""
    rows = [
        _reply("10:01:00", "m1", _text("ok")),
        _cut("10:02:00"),
        _stop("10:03:00", text, error=error),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    (reply,) = _cut_of(agg)["replies"]
    assert reply["nearestCause"] == (kind and {"kind": kind, "seconds": 60})
    near = agg["stats"]["cutReplies"]["all"]["nextTo"]
    assert near == (_near(access_error=1) if kind else _near(none=1))


def test_a_cut_whose_time_cannot_be_read_is_next_to_no_known_thing(
    tmp_path, monkeypatch
):
    """A cut without a time has no distance to a cause: it is counted under noTime, not among the
    cuts that stand next to none."""
    rows = [
        _reply("10:01:00", "m1", _text("ok")),
        _stop("10:01:30", _SLEEP_TEXT),
        _cut("10:02:00", timestamp=None),
        _reply("10:03:00", "m2", _text("ok")),
        _cut("10:04:00"),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    first, second = _cut_of(agg)["replies"]
    assert (first["time"], first["nearestCause"]) == (None, None)
    assert second["nearestCause"] == {"kind": "sleep", "seconds": -150}
    assert agg["stats"]["cutReplies"]["main"]["nextTo"] == _near(sleep=1, noTime=1)


def _cut_fork_store(tmp_path, with_source=True):
    """A source session with a reply, a sleep and a cut on its main thread and in helper `a`, and a
    fork of it: the main thread's copies are marked with forkedFrom, the helper's still name the
    source. The fork then goes on by itself on both threads and is cut there a minute later."""
    lost = [
        {**_reply("10:01:00", "m1", _text("lost")), "uuid": "c1"},
        {**_stop("10:02:00", _SLEEP_TEXT), "uuid": "c2"},
        {**_cut("10:03:00"), "uuid": "c3"},
    ]
    main = [{**_kit_prompt("10:00:00"), "uuid": "c0"}, *lost]
    helper = _of_session(
        _FORK_SOURCE,
        {**_A_TASK, "uuid": "h0"},
        *[{**row, "uuid": f"h-{row['uuid']}"} for row in lost],
    )
    own = [
        {**_kit_prompt("10:03:10", "go on"), "uuid": "o0"},
        {**_reply("10:03:20", "m2", _text("lost it")), "uuid": "o1"},
        {**_cut("10:04:00"), "uuid": "o2"},
    ]
    went_on = _of_session(_FORK, *[{**row, "uuid": f"h-{row['uuid']}"} for row in own])
    copies = [
        {
            **row,
            "uuid": f"f-{row['uuid']}",
            "forkedFrom": {"sessionId": _FORK_SOURCE, "messageUuid": row["uuid"]},
        }
        for row in main
    ]
    if with_source:
        _kit_store(tmp_path, main, {"a": helper}, sid=_FORK_SOURCE)
    return _kit_store(tmp_path, [*copies, *own], {"a": [*helper, *went_on]}, sid=_FORK)


def test_a_fork_does_not_count_the_cuts_and_sleeps_it_copied(tmp_path, monkeypatch):
    """Beside its source the fork counts its own cut alone, on each thread, and that cut still
    names the copied sleep 2 minutes before it, which stands on its thread; the run holds each cut
    and each sleep once. Alone in the run the fork keeps its copies, as every other count does."""
    agg = _run(
        _cut_fork_store(tmp_path / "both"), tmp_path / "both" / "out", monkeypatch
    )
    for thread in ("main", "subAgents"):
        source = _cut_of(agg, thread, _FORK_SOURCE)
        assert (source["cuts"], source["sleeps"]) == (1, 1), thread
        fork = _cut_of(agg, thread, _FORK)
        assert (fork["cuts"], fork["sleeps"]) == (1, 0), thread
        (reply,) = fork["replies"]
        assert reply["kept"] == {"text": 7}, thread
        assert reply["nearestCause"] == {"kind": "sleep", "seconds": -120}, thread
    total = agg["stats"]["cutReplies"]["all"]
    assert (total["cuts"], total["sleeps"]) == (4, 2)
    alone = _cut_fork_store(tmp_path / "alone", with_source=False)
    agg = _run(alone, tmp_path / "alone" / "out", monkeypatch)
    for thread in ("main", "subAgents"):
        fork = _cut_of(agg, thread, _FORK)
        assert (fork["cuts"], fork["sleeps"]) == (2, 1), thread


def test_the_schema_page_names_every_key_of_the_cut_replies(tmp_path, monkeypatch):
    """The keys the run writes, per session, per cut and in the totals, stand in the block of the
    page's own section, and the check fires at a planted copy that lacks one."""
    rows = [
        _reply("10:01:00", "m1", _text("ok")),
        _stop("10:01:30", _SLEEP_TEXT),
        _cut("10:02:00"),
    ]
    agg = _cut_run(tmp_path, monkeypatch, rows)
    stats = agg["stats"]["cutReplies"]
    assert set(stats) == {"nextToSeconds", "main", "subAgents", "all"}
    (reply,) = _cut_of(agg)["replies"]
    keys = {
        *stats,
        *stats["all"],
        *stats["all"]["nextTo"],
        *_cut_of(agg),
        *reply,
        *reply["nearestCause"],
        "thinking",
        "text",
        "toolCall",
    }
    doc = _learning_page(_SCHEMA_REFERENCE)
    heading = "### `sessions[].cutReplies`"
    assert _keys_missing_from_block(doc, heading, sorted(keys)) == []
    planted = doc.replace('"nearestCause":', '"cause":')
    assert _keys_missing_from_block(planted, heading, sorted(keys)) == ["nearestCause"]
    assert (
        '"cutReplies":'
        in doc[doc.index("### `stats`") : doc.index("### `errorTaxonomy`")]
    )


# --- what decides a case (v17): the end of an error, a dialog's questions, the short notes ----------
# A digest that cuts an error before the words that name its cause, prints a dialog without its
# question or a short note as a number sends its reader to the raw transcript. These lines carry
# more text than before, so the first test plants a key and an e-mail address in each of them.
_TOLD_KEY = _key("w")
_TOLD_ADDRESS = "mira.lindqvist" + _AT + "shop-example.com"
_LONG_ERROR = (
    "Exit code 1\n"
    + "copying shelf labels, still fine\n" * 30
    + "KeyError: 'price_per_kilo' is missing in labels.csv"
)


def _note(text):
    return {
        "type": "assistant",
        "message": {"content": [{"type": "thinking", "thinking": text}]},
    }


def _dialog(call_id, *questions):
    """One question call; each question is (its text, the labels of its options)."""
    asked = [
        {
            "question": question,
            "header": "Q",
            "options": [{"label": label, "description": "d"} for label in labels],
        }
        for question, labels in questions
    ]
    return _tool_call_with_input(call_id, "AskUserQuestion", {"questions": asked})


def _told_digests(tmp_path, monkeypatch, rows, sid="d1a10000-0000-0000-0000-000000000000"):
    """The digest of a session that holds `rows`, and that of a helper that holds the same."""
    sdir, out = tmp_path / "src", tmp_path / "out"
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows(extra=rows))
    _write_rows_deep(sdir / sid / "subagents" / "agent-a1.jsonl", [_A_TASK, *rows])
    agg = _run(sdir, out, monkeypatch)
    main = (out / "sessions" / f"{sid}.md").read_text(encoding="utf-8")
    (helper,) = agg["sessions"][0]["subAgents"]["highSignal"]
    return main, Path(helper["transcriptPath"]).read_text(encoding="utf-8")


def _lines_with(digest, opening):
    return [line for line in digest.split("\n") if line.startswith(opening)]


def test_a_key_or_an_address_in_the_new_lines_of_a_digest_is_masked(tmp_path, monkeypatch):
    """A key and an address in the end of an error, in an option of a dialog and in a short note.
    Each line is there, so the marks prove a masking and not a text left out."""
    told = f"token {_TOLD_KEY} of {_TOLD_ADDRESS}"
    rows = [
        _note(f"I use {told} next."),
        _dialog("q1", ("Which account?", [told, "None"])),
        *_tool_error_rows([("Bash", _LONG_ERROR + f" for {told}")]),
    ]
    for digest in _told_digests(tmp_path, monkeypatch, rows):
        assert "w" * 8 not in digest and "lindqvist" not in digest
        for opening in ("  [note] ", "  [AskUserQuestion] ", "    -> ERROR(runtime-exit): "):
            (line,) = _lines_with(digest, opening)
            assert "[REDACTED_KEY]" in line, line
            assert "[REDACTED_EMAIL_1]" in line, line


def test_a_key_that_a_cut_would_split_is_masked_before_the_cut(tmp_path, monkeypatch):
    """The start of the last ERROR_TAIL characters falls inside the key. What is left of it behind
    the cut has no prefix, so only a masking of the whole text finds it."""
    behind = "z" * (ex.ERROR_TAIL - 12)
    text = "Exit code 1 " + "a " * 200 + _TOLD_KEY + " " + behind
    for digest in _told_digests(
        tmp_path, monkeypatch, _tool_error_rows([("Bash", text)])
    ):
        (line,) = _lines_with(digest, "    -> ERROR(")
        assert line.endswith(behind) and "w" * 4 not in line, line


def test_an_address_behind_a_line_that_ends_in_a_git_word_is_masked(tmp_path, monkeypatch):
    """An address behind `commit:` on one line is git's own naming of its people and stands. With the
    lines joined before the masking, a word on the line above had that effect."""
    told = f"error: could not commit:\nThe owner <{_TOLD_ADDRESS}> has no signing rights"
    rows = [
        _note(told),
        _dialog("q1", (told, [told])),
        _tool_call_with_input("h1", "SubagentHandback", {"message": told}),
        _tool_call_with_input("h2", "StructuredOutput", {"found": told}),
        *_tool_error_rows([("Bash", "Exit code 1\n" + told)]),
    ]
    for digest in _told_digests(tmp_path, monkeypatch, rows):
        assert "lindqvist" not in digest
        for opening in (
            "  [note] ",
            "  [AskUserQuestion] ",
            "  [SubagentHandback] ",
            "  [StructuredOutput] ",
            "    -> ERROR(runtime-exit): ",
        ):
            (line,) = _lines_with(digest, opening)
            assert "[REDACTED_EMAIL_1]" in line, line


_QUOTED_BELOW = "Zq7xRt2mKp9w"


def test_a_secret_on_the_line_below_its_opening_quote_is_masked(tmp_path, monkeypatch):
    """Only with the lines joined does it stand behind its name, so the joined text is masked again."""
    told = f"the login is password='\n{_QUOTED_BELOW}' in the shop"
    rows = [
        _note(told),
        _dialog("q1", (told, [told])),
        _tool_call_with_input("h1", "SubagentHandback", {"message": told}),
        _tool_call_with_input("h2", "StructuredOutput", {"found": told}),
        *_tool_error_rows([("Bash", "Exit code 1\n" + told)]),
    ]
    for digest in _told_digests(tmp_path, monkeypatch, rows):
        assert digest.count("the login is password=") == 6
        assert _QUOTED_BELOW not in digest


def test_a_line_masked_twice_reads_as_one_masked_once():
    """A mark is no secret: the second masking leaves each one, and what stands beside it, alone."""
    told = [
        f"token {_TOLD_KEY} of {_TOLD_ADDRESS}",
        f"password='{_QUOTED_BELOW}' and DB_PASSWORD={_QUOTED_BELOW}",
        f"Authorization: Bearer {_QUOTED_BELOW * 2}",
        "-----BEGIN RSA PRIVATE" + f" KEY-----\n{_KEY_LINES}\n-----END RSA PRIVATE" + " KEY-----",
        "C:\\Users\\mira\\shop and /home/mira/shop",
    ]
    for text in (*told, " then ".join(told)):
        once = ex.redact(text)
        assert once != text
        assert ex._masked_line(text) == once, once


_KEY_LINES = "\n".join(["Zm9vYmFy" * 8] * 12) + "\nZm9v"
_KEY_EDGES = {
    "pem": ("-----BEGIN RSA PRIVATE" + " KEY-----", "-----END RSA PRIVATE" + " KEY-----"),
    "pgp": (
        "-----BEGIN PGP PRIVATE" + " KEY BLOCK-----",
        "-----END PGP PRIVATE" + " KEY BLOCK-----",
    ),
    "ssh2": (
        "---- BEGIN SSH2 PRIVATE" + " KEY ----",
        "---- END SSH2 PRIVATE" + " KEY ----",
    ),
    "putty": ("PuTTY-User-Key-File-" + "2: ssh-rsa", "Private-MAC: " + "0a1b" * 10),
}


@pytest.mark.parametrize("edge", [0, 1], ids=["first-line-only", "last-line-only"])
@pytest.mark.parametrize("form", sorted(_KEY_EDGES))
def test_a_private_key_with_one_end_missing_is_masked(tmp_path, monkeypatch, form, edge):
    """What `head` or `tail` of a key file prints: the end of the error held the key's own text."""
    line = _KEY_EDGES[form][edge]
    key = f"{line}\n{_KEY_LINES}" if edge == 0 else f"{_KEY_LINES}\n{line}\nno such file"
    text = "Exit code 1\n" + "reading the file, still fine\n" * 6 + key
    for shown in (text, json.dumps(text)):
        assert "Zm9v" not in ex.redact(shown), shown
    for digest in _told_digests(
        tmp_path, monkeypatch, _tool_error_rows([("Bash", text)])
    ):
        (error,) = _lines_with(digest, "    -> ERROR(")
        assert "Zm9v" not in error and "[REDACTED_PEM]" in error, error
        assert "still fine" in error, error
        assert edge == 0 or error.endswith("no such file"), error


def test_words_in_front_of_the_last_line_of_a_key_stay():
    for form, (_, last) in _KEY_EDGES.items():
        text = f"The file ends with this line, and nothing is left of it: {last}"
        assert ex.redact(text).startswith("The file ends with this line, and nothing"), form


def test_a_long_error_shows_its_start_and_its_end_on_one_line(tmp_path, monkeypatch):
    for digest in _told_digests(
        tmp_path, monkeypatch, _tool_error_rows([("Bash", _LONG_ERROR)])
    ):
        (line,) = _lines_with(digest, "    -> ERROR(")
        assert line.startswith("    -> ERROR(runtime-exit): Exit code 1 copying"), line
        assert line.endswith("KeyError: 'price_per_kilo' is missing in labels.csv")
        assert " [...] " in line
        assert "still fine" in line and len(line) < 480


@pytest.mark.parametrize("over", [0, 1])
def test_an_error_is_cut_only_when_something_is_left_out(over):
    whole = ex.ERROR_HEAD + ex.ERROR_TAIL
    text = ("x y " * whole)[: whole + over - 1] + "z"
    shown = ex.error_excerpt(text)
    if over:
        assert shown == text[: ex.ERROR_HEAD] + " [...] " + text[-ex.ERROR_TAIL :]
    else:
        assert shown == text


def test_the_end_of_an_error_is_never_taken_for_the_persons_words(tmp_path, monkeypatch):
    """The corrections sweep reads a line that opens with `USER: ` as the person's. An error, a note
    and a dialog that hold such a line print it inside their own."""
    planted = "\nUSER: that is wrong, undo it"
    rows = [
        _note("One look first." + planted),
        _dialog("q1", ("Which?" + planted, ["A"])),
        *_tool_error_rows([("Bash", _LONG_ERROR + planted)]),
    ]
    for digest in _told_digests(tmp_path, monkeypatch, rows):
        assert digest.count("that is wrong") == 3
        assert not _lines_with(digest, "USER: that is wrong")


def test_a_dialog_shows_each_question_with_its_options(tmp_path, monkeypatch):
    rows = [
        _dialog(
            "q1",
            ("Which shelf goes first?", ["Bread", "Milk"]),
            ("Close the shop at noon?", ["Yes", "No"]),
        )
    ]
    line = (
        "  [AskUserQuestion] 1: Which shelf goes first? (Bread / Milk); "
        "2: Close the shop at noon? (Yes / No)"
    )
    for digest in _told_digests(
        tmp_path, monkeypatch, [*rows, *_tool_error_rows([("Read", "x")])]
    ):
        assert _lines_with(digest, "  [AskUserQuestion]") == [line]


@pytest.mark.parametrize(
    "asked",
    [
        {},
        {"questions": None},
        {"questions": "Which?"},
        {"questions": ["Which?", 3, {"question": None}, {"question": 4, "options": 5}]},
        {"questions": [{"options": [None, {"label": 7}]}]},
    ],
)
def test_a_dialog_of_an_unexpected_shape_is_a_bare_line_and_stops_nothing(asked):
    assert ex.tool_input_summary("AskUserQuestion", asked) == ""


def test_four_long_questions_each_show_their_start():
    asked = [{"question": f"Q{n} " + "long " * 200, "options": []} for n in range(4)]
    line = ex.tool_input_summary("AskUserQuestion", {"questions": asked})
    assert len(line) <= ex.RETURN_PREVIEW_CAP
    assert all(f"{n + 1}: Q{n} long" in line for n in range(4)), line


def test_a_short_note_shows_its_text_and_a_long_one_its_length(tmp_path, monkeypatch):
    """At NOTE_TEXT_CAP a note is shown whole, a character more and it stands as its length: the
    host writes the model's long reasoning in the same block. A signed block without a text too."""
    short = ("I look at the till first. " * 40)[: ex.NOTE_TEXT_CAP - 1] + "."
    rows = [
        _note(short),
        _note(short + "."),
        _note(""),
        *_tool_error_rows([("Read", "x")]),
    ]
    for digest in _told_digests(tmp_path, monkeypatch, rows):
        assert _lines_with(digest, "  [note] ") == ["  [note] " + short]
        assert _lines_with(digest, "  [thinking ") == [
            f"  [thinking {ex.NOTE_TEXT_CAP + 1} chars]",
            "  [thinking 0 chars]",
        ]


def _limit_at(stamp, sentence=None):
    return {**_limit_stop(sentence or _LIMIT_SENTENCE), "timestamp": stamp}


_WEEKLY = "You've hit your weekly limit · resets 9am (UTC)"


@pytest.mark.parametrize(
    ("stops", "resets"),
    [
        ([("2026-06-20T10:00:00Z", None), ("2026-06-20T14:20:00Z", None)], 1),
        ([("2026-06-20T10:00:00Z", None), ("2026-06-21T10:00:00Z", None)], 2),
        (
            [
                ("2026-06-20T10:00:00Z", None),
                ("2026-06-20T10:01:00Z", _SESSION_LIMIT_SENTENCE),
            ],
            2,
        ),
        ([("2026-06-20T10:00:00Z", _WEEKLY), ("2026-06-21T06:00:00Z", _WEEKLY)], 1),
        ([("2026-06-20T10:00:00Z", _WEEKLY), ("2026-06-27T08:00:00Z", _WEEKLY)], 2),
        ([("2026-06-20T10:00:00Z", None), (None, None)], 1),
        (
            [
                ("2026-06-20T10:00:00Z", None),
                ("2026-06-20T10:01:00Z", _LIMIT_SENTENCE.replace("'", "\u2019")),
            ],
            1,
        ),
    ],
    ids=[
        "one-reset-hours-apart",
        "the-same-clock-time-a-day-later",
        "two-sentences",
        "one-weekly-reset-over-a-night",
        "the-weekly-reset-of-the-next-week",
        "a-stop-without-a-time",
        "a-curly-apostrophe",
    ],
)
def test_a_usage_limit_counts_once_for_each_reset(tmp_path, monkeypatch, stops, resets):
    rows = [_limit_at(stamp, sentence) for stamp, sentence in stops]
    sess = _process(tmp_path, _minimal_session_rows(extra=rows), name="resets")
    assert sess["errorsByCategory"] == {"environment": resets}
    assert sess["environmentShapes"] == {"usage-limit": resets}


def test_a_usage_limit_that_arrives_as_a_tools_result_counts_once_too(
    tmp_path, monkeypatch
):
    sdir, sid = tmp_path / "src", "d1a10004-0000-0000-0000-000000000000"
    rows = _tool_error_rows([("Agent", _LIMIT_SENTENCE)] * 3)
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows(extra=rows))
    _write_rows_deep(sdir / sid / "subagents" / "agent-a1.jsonl", [_A_TASK, *rows])
    sess = _run(sdir, tmp_path / "out", monkeypatch)["sessions"][0]
    (helper,) = sess["subAgents"]["highSignal"]
    for side in (sess, sess["subAgents"], helper):
        assert side["errorsByCategory"] == {"environment": 1}


def test_a_wave_and_two_sessions_that_one_limit_stopped_are_one_event(
    tmp_path, monkeypatch
):
    """Two sessions, each with three helpers, all stopped by one limit. Each session and each of
    its helpers still shows its stop; the two taxonomies, which add the sessions up, count one."""
    sdir = tmp_path / "src"
    sids = [f"d1a1000{n}-0000-0000-0000-000000000000" for n in (1, 2)]
    for at, sid in enumerate(sids):
        stop = _limit_at(f"2026-06-20T10:0{at}:00Z")
        _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows(extra=[stop]))
        for n in range(3):
            path = sdir / sid / "subagents" / f"agent-a{n}.jsonl"
            _write_rows_deep(path, [_A_TASK, stop])
    agg = _run(sdir, tmp_path / "out", monkeypatch)
    for sess in agg["sessions"]:
        assert sess["environmentShapes"] == {"usage-limit": 1}
        sub = sess["subAgents"]
        assert sub["environmentShapes"] == {"usage-limit": 1}
        assert sub["errorsByCategory"] == {"environment": 1}
        assert sub["agentsWithErrors"] == 3
        assert [h["errorsByCategory"] for h in sub["highSignal"]] == [{"environment": 1}] * 3
    for tax in (agg["errorTaxonomy"], agg["subAgentErrorTaxonomy"]):
        assert tax["byCategory"]["environment"]["count"] == 1
        assert tax["environmentShapes"]["usage-limit"] == 1
        assert tax["byCategory"]["environment"]["sessions"] == [s[:8] for s in sids]


# --- what the host refused or stopped (v17): classes of their own ---------------------------------
# Texts shaped like real ones, in invented words where a real one held a project's own.
_CLASSIFIER_DENIAL = (
    "Permission for this {what} was denied by {whom}. Reason: [Shared Shelf Changes]. If other "
    "work does not need it, go on with that."
).format(what="action", whom="the Claude Code auto mode classifier")
_SAFETY_DENIAL = (
    "Permission for this {what} was denied by {whom}, not by the user. It stops a removal that "
    "reaches too far."
).format(what="command", whom="a built-in Claude Code safety check")
_SEARCH_TIMEOUT = (
    f"Ripgrep search timed out after {20} seconds. Name a smaller folder."
)
_REPORT_REFUSAL = (
    "<tool_use_error>Subagents should return findings as text; {then}.</tool_use_error>"
).format(then="put them into your answer")
_HELPER_ENDED = (
    "Agent terminated early due to {why}: ".format(why="an API error")
    + _LIMIT_SENTENCE
    + " (error type rate_limit, HTTP 429)"
)
_CLOSED_DIALOG = (
    _DENIAL_OPENING
    + " The tool use was rejected (eg. if it was a file edit, the new_string was NOT written)."
)
_MESSAGE_FIRST = (
    "<tool_use_error>This call has not run, because {what} came first. Answer it, then "
    "call again.</tool_use_error>"
).format(what="a message for you")
_NO_VERDICT = (
    "The server-side auto mode classifier gave {what} for Bash: the shelf moved meanwhile."
).format(what="no verdict")
# case -> (tool, text, shape, the category version 16 gave it; "user-rejected" is its bucket)
_HOST_STOPS = {
    "classifier": (
        "Bash",
        _CLASSIFIER_DENIAL,
        "permission-denial (Shared Shelf Changes)",
        "runtime-exit",
    ),
    "classifier-on-a-tool-that-is-no-shell": (
        "Write",
        _CLASSIFIER_DENIAL,
        "permission-denial (Shared Shelf Changes)",
        "tool-error",
    ),
    "classifier-that-names-no-rule": (
        "Bash",
        _CLASSIFIER_DENIAL.replace("[Shared Shelf Changes]", "it looks risky"),
        "permission-denial",
        "runtime-exit",
    ),
    "safety-check": (
        "Bash",
        _SAFETY_DENIAL,
        "permission-denial (built-in safety check)",
        "runtime-exit",
    ),
    "search": ("Grep", _SEARCH_TIMEOUT, "search-timeout", "tool-error"),
    "file-search": ("Glob", _SEARCH_TIMEOUT, "search-timeout", "tool-error"),
    "report-file": ("Write", _REPORT_REFUSAL, "report-file-refusal", "tool-error"),
    "helper": ("Agent", _HELPER_ENDED, "helper-ended", "tool-error"),
    "dialog": ("AskUserQuestion", _CLOSED_DIALOG, "dialog-closed", "user-rejected"),
    "message": ("Bash", _MESSAGE_FIRST, "message-first", "runtime-exit"),
    "message-before-an-edit": ("Edit", _MESSAGE_FIRST, "message-first", "tool-error"),
    "no-verdict": ("Bash", _NO_VERDICT, "no-verdict", "runtime-exit"),
    "no-verdict-on-a-write": ("Write", _NO_VERDICT, "no-verdict", "tool-error"),
}


@pytest.mark.parametrize("name", sorted(_HOST_STOPS))
def test_what_the_host_refused_or_stopped_is_an_environment_result_of_its_own_shape(
    name,
):
    tool, text, shape, _ = _HOST_STOPS[name]
    assert ex.environment_shape(tool, True, text) == shape
    assert ex.classify_error(tool, True, text) == "environment"


@pytest.mark.parametrize("name", sorted(_HOST_STOPS))
def test_the_same_words_behind_other_text_or_in_data_keep_their_class(name):
    """Quoted further in, the words are somebody's text; in a result that is no error they are
    data. A helper that ended is the one exception to the second: see the test below."""
    tool, text, _, was = _HOST_STOPS[name]
    quoted = "Exit code 1\nthe log said: " + text
    assert ex.environment_shape(tool, True, quoted) is None
    expected = "tool-error" if was == "user-rejected" else was
    assert ex.classify_error(tool, True, quoted) == expected
    if name != "helper":
        assert ex.environment_shape(tool, False, text) is None
        assert ex.classify_error(tool, False, text) is None


@pytest.mark.parametrize("is_error", [True, False])
def test_a_helper_that_ended_without_its_return_shows_whether_the_host_marked_it_or_not(
    is_error,
):
    """Most such results carry no error mark, and the digest then said `ok` of a helper that never
    answered. Only the call that started a helper has one: a command may print the words."""
    assert ex.environment_shape("Agent", is_error, _HELPER_ENDED) == "helper-ended"
    assert ex.classify_error("Agent", is_error, _HELPER_ENDED) == "environment"
    assert ex.classify_error("Bash", False, _HELPER_ENDED) is None
    assert ex.classify_error("Agent", False, "All 4 shelves are labelled.") is None


def test_the_search_timeout_of_another_tool_keeps_its_class():
    assert ex.environment_shape("Bash", True, _SEARCH_TIMEOUT) is None


def test_a_denied_call_of_another_tool_stays_with_what_the_person_rejected():
    assert ex.classify_error("Bash", True, _CLOSED_DIALOG) == "user-rejected"


def test_a_rule_name_is_masked_and_an_odd_one_is_left_out():
    for name in (_TOLD_KEY, "x" * 200, "a\nb", ""):
        text = _CLASSIFIER_DENIAL.replace("Shared Shelf Changes", name)
        shape = ex.environment_shape("Bash", True, text)
        assert shape.startswith("permission-denial") and len(shape) < 90, shape
        assert "w" * 8 not in shape and "\n" not in shape


def test_the_host_stops_are_counted_by_shape_and_none_as_the_agents_error(
    tmp_path, monkeypatch
):
    """Every case in the main thread and in a helper: one `environment` count each, the closed
    dialog no longer among what the person rejected, and the digest names each on its line."""
    sid = "d1a10003-0000-0000-0000-000000000000"
    rows = _tool_error_rows([(tool, text) for tool, text, _, _ in _HOST_STOPS.values()])
    sdir, out = tmp_path / "src", tmp_path / "out"
    _write_rows_deep(sdir / f"{sid}.jsonl", _minimal_session_rows(extra=rows))
    _write_rows_deep(sdir / sid / "subagents" / "agent-a1.jsonl", [_A_TASK, *rows])
    agg = _run(sdir, out, monkeypatch)
    seen = {}
    for _, _, shape, _ in _HOST_STOPS.values():
        seen[shape] = seen.get(shape, 0) + 1
    sess = agg["sessions"][0]
    for side in (sess, sess["subAgents"]):
        assert side["errorsByCategory"] == {"environment": len(_HOST_STOPS)}
        assert side["environmentShapes"] == seen
    for tax in (agg["errorTaxonomy"], agg["subAgentErrorTaxonomy"]):
        shapes = tax["environmentShapes"]
        assert {shape: n for shape, n in shapes.items() if n} == seen
        assert set(ex.ENVIRONMENT_SHAPES) <= set(shapes)
    assert sess["userRejected"] == 0
    digest = (out / "sessions" / f"{sid}.md").read_text(encoding="utf-8")
    assert digest.count("    -> ERROR(environment): ") == len(_HOST_STOPS)
    assert "[Shared Shelf Changes]" in digest


def test_the_schema_page_names_every_shape():
    doc = _learning_page(_SCHEMA_REFERENCE)
    row = next(line for line in doc.split("\n") if line.startswith("  | `environment` |"))
    assert [s for s in ex.ENVIRONMENT_SHAPES if f"`{s}`" not in row] == []
