"""A GitHub token is redacted wherever it sits, and the leak gate sees one that was not.

The extractor's KEY/TOKEN assignment pattern masks a token only where such a name sits right
before "=" or ":". A GitHub token after a command-line flag, or in an "Authorization: token"
header, reached the output as it was, and the leak gate that --self-check and --check-file share
(check_file) could not see it, because no pattern in either list was keyed to the token's shape.
The shapes and the pages they come from are in the comment above GITHUB_PREFIXED_TOKEN_RE in
extract_sessions.py.

Four kinds of fixture: one per POSITION a token was seen to survive in, one per documented
SHAPE, CONTROLS that worked before the shapes were added (green on the old code too, which
proves the loader before any red is trusted), and NEGATIVES shaped like real text that a pattern
too wide would rewrite. Every fake token is joined from fragments at run time: no file in the
repository holds a contiguous one, only the code that makes one. A failing assertion prints each
long run of letters and digits as its length, so it never prints a token either.

At the end: seven kinds of other providers, which both lists hold for the same reason. What counts as
one of them, character by character, is tried in tests/test_secret_forms.py on the leak check's copy
of the same patterns; here each kind is masked, seen, and told from a text that only begins like it.
Then the same for a key whose underscores Markdown escaped, in one text and in the files of a run, and
that no rule hides the name of a password from the rule for its value. Then a value that stands in
quotes behind its name.
"""

import base64
import importlib.util
import itertools
import json
import random
import re
import string
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_EXTRACTOR = (
    _REPO_ROOT
    / "plugins"
    / "core"
    / "skills"
    / "session-retrospective"
    / "scripts"
    / "extract_sessions.py"
)


def _load(script: Path, name: str) -> ModuleType:
    """Import a script by path, without leaving bytecode inside the pack payload."""
    spec = importlib.util.spec_from_file_location(name, script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


_EXTRACT = _load(_EXTRACTOR, "extract_sessions_token_redaction")
_redact = cast(Callable[[str], str], _EXTRACT.redact)
_check_file = cast(Callable[[Path], list[str]], _EXTRACT.check_file)
_self_check = cast(Callable[[Path], tuple[list[str], int]], _EXTRACT.self_check)
_kit_key = cast(Callable[[str], str], _EXTRACT._kit_key)
_shell_uses = cast(
    Callable[[str], tuple[list[tuple[str, str, str | None]], list[str]]],
    _EXTRACT.kit_shell_uses,
)

_MARK = "[REDACTED_GITHUB_TOKEN]"
_FILL = "Qz7Wm4"  # letters and digits, none of them hex, so the hex rule never reads a run of it
_LONG_RUN = re.compile(r"[A-Za-z0-9]{12,}")


def _run(length: int) -> str:
    """A run of `length` base62 characters."""
    return (_FILL * (length // len(_FILL) + 1))[:length]


def _shown(text: str) -> str:
    """`text` with each long run of letters and digits replaced by its length."""
    return _LONG_RUN.sub(lambda match: f"<{len(match.group(0))} chars>", text)


def _base64url(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


# The prefixes GitHub documents under "GitHub's token formats" (docs.github.com).
_PREFIXES = {
    "classic": "ghp_",
    "oauth": "gho_",
    "app-user": "ghu_",
    "app-installation": "ghs_",
    "app-refresh": "ghr_",
}
_FINE_GRAINED = "github_pat_"
_SHAPES = (*_PREFIXES, "fine-grained", "fine-grained-unbroken")


def _token(shape: str, length: int = 36) -> str:
    """A fake token of `shape`, joined at run time."""
    if shape == "fine-grained":
        # GitHub documents this prefix and nothing more. The body holds an underscore because
        # GitHub's token alphabet allows one; the 22/59 split is the commonly cited one, which no
        # GitHub page confirms, and the pattern does not depend on it.
        return _FINE_GRAINED + _run(22) + "_" + _run(59)
    if shape == "fine-grained-unbroken":
        return _FINE_GRAINED + _run(length)
    return _PREFIXES[shape] + _run(length)


# A stateless installation token is a ghs_-prefixed JWT (GitHub changelog, 2026-05-15); the docs
# also show it as ghs_APPID_JWT. The JWT pattern masks both forms, so they are controls here.
_JWT = ".".join(
    (
        _base64url('{"alg":"RS256","typ":"JWT"}'),
        _base64url('{"iss":"12345"}'),
        _run(342),
    )
)

# position -> (shape, text around the token, whether the new marker replaces exactly the token)
_POSITIONS: dict[str, tuple[str, str, bool]] = {
    "classic-after-a-flag": (
        "classic",
        "docker login ghcr.io -u octocat -p {token}",
        True,
    ),
    "classic-in-an-authorization-token-header": (
        "classic",
        'curl -H "Authorization: token {token}" https://api.github.com/user',
        True,
    ),
    "fine-grained-after-a-flag": (
        "fine-grained",
        "git push --token {token} origin main",
        True,
    ),
    # The bearer pattern runs first and owns this replacement; what was missing here is the leak
    # gate, which could not see the token in the text before redaction.
    "classic-in-an-authorization-bearer-header": (
        "classic",
        'curl -H "Authorization: Bearer {token}" https://api.github.com/user',
        False,
    ),
}

# control -> (the secret, the raw text, whether the leak gate must see the raw text)
_CONTROLS: dict[str, tuple[str, str, bool]] = {
    "bare-key-with-the-sk-prefix": ("sk-" + _run(24), "key {secret} end", True),
    "assignment-to-a-token-name": (
        _token("classic"),
        "export GITHUB_TOKEN={secret}",
        False,
    ),
    "url-userinfo-after-x-access-token": (
        _token("classic"),
        "git clone https://x-access-token:{secret}@github.com/owner/repo.git",
        False,
    ),
    "stateless-installation-token": (_JWT, "use ghs_{secret} now", True),
    "stateless-installation-token-with-an-app-id": (
        _JWT,
        "use ghs_12345_{secret} now",
        True,
    ),
}

_HYPHENATED = "Qz7-" * 9  # 36 characters, with a hyphen that no GitHub token body holds
_NEGATIVES: dict[str, str] = {
    "branch-name-with-the-classic-prefix": "git checkout -b fix/ghp_rotation-and-expiry",
    "branch-name-with-the-fine-grained-prefix": (
        "git push origin feature/github_pat_expiry-warning"
    ),
    "prose-that-names-the-prefixes": (
        "Classic tokens start with ghp_ and fine-grained ones with github_pat_."
    ),
    # longer than the minimum after the prefix, with no uppercase letter: only the lookahead
    # refuses it, and it is joined at run time so the source holds no long prefixed name
    "snake-case-name-with-the-fine-grained-prefix": "def test_"
    + _FINE_GRAINED
    + "_".join(("expiration", "notification", "settings", "page"))
    + "():",
    "file-name-with-the-installation-prefix": (
        "edited src/ghs_installation_token_refresh_handler.py"
    ),
    "uuid-after-the-installation-prefix": "ghs_0f8e2a4c-6b1d-4e3f-9a7b-5c2d1e0f3a4b",
    "letter-before-the-classic-prefix": "x" + _token("classic"),
    "digit-before-the-classic-prefix": "7" + _token("classic"),
    "letters-before-the-fine-grained-prefix": "my" + _token("fine-grained"),
    **{
        f"one-character-short-{shape}": f"login -p {_token(shape, 35)} done"
        for shape in (*_PREFIXES, "fine-grained-unbroken")
    },
    **{
        f"wrong-alphabet-{shape}": f"login -p {prefix}{_HYPHENATED} done"
        for shape, prefix in (*_PREFIXES.items(), ("fine-grained", _FINE_GRAINED))
    },
}


def _every_fixture() -> dict[str, str]:
    fixtures = {
        f"position-{name}": template.format(token=_token(shape))
        for name, (shape, template, _) in _POSITIONS.items()
    }
    fixtures |= {
        f"shape-{shape}": f"login -p {_token(shape)} done" for shape in _SHAPES
    }
    fixtures |= {
        f"control-{name}": raw.format(secret=secret)
        for name, (secret, raw, _) in _CONTROLS.items()
    }
    fixtures |= {f"negative-{name}": text for name, text in _NEGATIVES.items()}
    return fixtures


_EVERY_FIXTURE = _every_fixture()


def _leaks(tmp_path: Path, text: str) -> int:
    """How many findings the leak gate reports for a digest holding `text`."""
    digest = tmp_path / "digest.md"
    digest.write_text(f"USER: {text}\n", encoding="utf-8", newline="\n")
    return len(_check_file(digest))


def test_the_fixture_tables_are_the_ones_the_tests_state() -> None:
    """The surface in numbers: a fixture that drops out of a table cannot pass unseen."""
    assert sorted(_PREFIXES.values()) == ["gho_", "ghp_", "ghr_", "ghs_", "ghu_"]
    assert len(_SHAPES) == 7
    assert len(_POSITIONS) == 4
    assert len(_CONTROLS) == 5
    assert len(_NEGATIVES) == 21
    assert len(_EVERY_FIXTURE) == 4 + 7 + 5 + 21


@pytest.mark.parametrize("position", sorted(_POSITIONS))
def test_a_github_token_is_redacted_at_each_position(position: str) -> None:
    shape, template, exact = _POSITIONS[position]
    token = _token(shape)
    out = _redact(template.format(token=token))
    survived = token in out
    assert not survived, f"the token survived redaction: {_shown(out)!r}"
    if exact:
        assert out == template.format(token=_MARK)
    else:
        assert "[REDACTED]" in out


@pytest.mark.parametrize("position", sorted(_POSITIONS))
def test_the_leak_gate_sees_a_github_token_at_each_position(
    position: str, tmp_path: Path
) -> None:
    shape, template, _ = _POSITIONS[position]
    raw = template.format(token=_token(shape))
    seen = _leaks(tmp_path, raw)
    assert seen > 0, "the leak gate did not see the token in the text before redaction"
    left = _leaks(tmp_path, _redact(raw))
    assert left == 0, f"the leak gate flagged the redacted text {left} time(s)"


@pytest.mark.parametrize("shape", _SHAPES)
def test_every_documented_shape_is_redacted_and_seen_by_the_leak_gate(
    shape: str, tmp_path: Path
) -> None:
    token = _token(shape)
    out = _redact(f"login -p {token} done")
    survived = token in out
    assert not survived, f"the token survived redaction: {_shown(out)!r}"
    assert out == f"login -p {_MARK} done"
    seen = _leaks(tmp_path, f"login -p {token} done")
    assert seen > 0, "the leak gate did not see the token in the text before redaction"


@pytest.mark.parametrize("control", sorted(_CONTROLS))
def test_a_control_that_worked_before_the_shapes_still_does(
    control: str, tmp_path: Path
) -> None:
    secret, raw, gate_sees_raw = _CONTROLS[control]
    raw = raw.format(secret=secret)
    out = _redact(raw)
    survived = secret in out
    assert not survived, f"the secret survived redaction: {_shown(out)!r}"
    if gate_sees_raw:
        seen = _leaks(tmp_path, raw)
        assert seen > 0, (
            "the leak gate did not see the secret in the text before redaction"
        )
    left = _leaks(tmp_path, out)
    assert left == 0, f"the leak gate flagged the redacted text {left} time(s)"


@pytest.mark.parametrize("negative", sorted(_NEGATIVES))
def test_text_that_only_resembles_a_github_token_is_left_alone(
    negative: str, tmp_path: Path
) -> None:
    text = _NEGATIVES[negative]
    out = _redact(text)
    unchanged = out == text
    assert unchanged, f"rewritten: {_shown(text)!r} -> {_shown(out)!r}"
    flagged = _leaks(tmp_path, text)
    assert flagged == 0, f"the leak gate flagged it {flagged} time(s)"


@pytest.mark.parametrize("fixture", sorted(_EVERY_FIXTURE))
def test_redacting_twice_changes_nothing(fixture: str) -> None:
    once = _redact(_EVERY_FIXTURE[fixture])
    stable = _redact(once) == once
    assert stable, f"a second pass changed {_shown(once)!r}"


# --- seven kinds of other providers ----------------------------------------------------------------

# kind -> (a fake token joined at run time, the marker that replaces it, a text that begins like one)
_OTHERS: dict[str, tuple[str, str, str]] = {
    "gitlab": (
        "glpat" + "-" + _run(20),
        "[REDACTED_KEY]",
        "the prefix glpat- of a token",
    ),
    "slack": (
        "xoxb" + "-1234567890-" + _run(24),
        "[REDACTED_KEY]",
        "xoxb-your-" + "bot-token-goes-here",
    ),
    "npm": (
        "npm" + "_" + _run(36),
        "[REDACTED_KEY]",
        "npm" + "_config_registry_of_the_whole_company",
    ),
    "hugging-face": (
        "hf" + "_" + _run(34),
        "[REDACTED_KEY]",
        "hf" + "_hub_download_with_all_of_its_options",
    ),
    "pypi": (
        "pypi" + "-AgE" + _run(160),
        "[REDACTED_KEY]",
        "pypi-" + "publish-" * 12 + "package",
    ),
    "aws-temporary": (
        "ASIA" + _run(16).upper(),
        "[REDACTED_AWS_KEY]",
        "ASIA" + "PACIFICREGIONCODES",
    ),
    "google-client-secret": (
        "GOCSPX" + "-" + _run(28),
        "[REDACTED_GOOGLE_KEY]",
        "GOCSPX" + "-your-client-secret-here",
    ),
}


def test_there_are_seven_other_kinds() -> None:
    assert len(_OTHERS) == 7


@pytest.mark.parametrize("kind", sorted(_OTHERS))
def test_a_token_of_another_provider_is_masked_and_seen_by_the_leak_gate(
    kind: str, tmp_path: Path
) -> None:
    token, marker, _ = _OTHERS[kind]
    raw = f"login -p {token} done"
    out = _redact(raw)
    assert out == f"login -p {marker} done", _shown(out)
    assert _redact(out) == out
    assert _leaks(tmp_path, raw) == 1
    assert _leaks(tmp_path, out) == 0


@pytest.mark.parametrize("kind", sorted(_OTHERS))
def test_text_that_only_begins_like_such_a_token_is_left_alone(
    kind: str, tmp_path: Path
) -> None:
    token, _, resembles = _OTHERS[kind]
    for text in (f"see {resembles} there", f"see x{token} there"):
        out = _redact(text)
        assert out == text, f"rewritten: {_shown(text)!r} -> {_shown(out)!r}"
        assert _leaks(tmp_path, text) == 0


# --- a key that Markdown shows whole though each `_` in it is written `\_` ---------------------------

# Markdown writes one backslash before the `_`, a JSON text that holds such Markdown two.
_BACKSLASHES = ("\\", "\\\\")
_PRIVATE_KEY = '"private' + '_key"'

# kind -> (a key with a `_` in it, joined at run time, what stands in its place in the output)
_WITH_UNDERSCORES: dict[str, tuple[str, str]] = {
    **{shape: (_token(shape), _MARK) for shape in _SHAPES},
    "npm": _OTHERS["npm"][:2],
    "hugging-face": _OTHERS["hugging-face"][:2],
    "stripe": ("sk" + "_live_" + _run(24), "[REDACTED_KEY]"),
    # From here on a key can be long enough before its first `_` to be found, and to end, there.
    "sk": ("sk" + "-" + _run(20) + "_" + _run(12), "[REDACTED_KEY]"),
    "sk-ant": ("sk" + "-ant-" + _run(20) + "_" + _run(12), "[REDACTED_KEY]"),
    "gitlab": ("glpat" + "-" + _run(20) + "_" + _run(12), "[REDACTED_KEY]"),
    "google-api-key": (
        "AIza" + _run(22) + "_" + _run(12),
        "[REDACTED_GOOGLE_KEY]",
    ),
    "google-client-secret": (
        "GOCSPX" + "-" + _run(24) + "_" + _run(12),
        "[REDACTED_GOOGLE_KEY]",
    ),
    "json-web-token": (
        "eyJ" + ".".join((_run(12), _run(12), _run(12) + "_" + _run(12))),
        "[REDACTED_JWT]",
    ),
    "private-key-field": (
        f'{_PRIVATE_KEY}: "{_run(20)}_{_run(12)}"',
        f'{_PRIVATE_KEY}:"[REDACTED]"',
    ),
}


def _escaped(text: str, backslashes: str = "\\") -> str:
    return text.replace("_", f"{backslashes}_")


def test_the_table_of_keys_with_underscores_is_the_one_the_tests_state() -> None:
    assert len(_WITH_UNDERSCORES) == 7 + 10
    assert all("_" in key for key, _ in _WITH_UNDERSCORES.values())


@pytest.mark.parametrize("backslashes", _BACKSLASHES)
@pytest.mark.parametrize("kind", sorted(_WITH_UNDERSCORES))
def test_a_key_with_escaped_underscores_is_masked_whole_and_seen_by_the_leak_gate(
    kind: str, backslashes: str, tmp_path: Path
) -> None:
    """Masked as the plain key is, and nothing of the text around it moves: a Windows path holds a
    backslash and a `_` too."""
    key, marker = _WITH_UNDERSCORES[kind]
    text = "in D:\\_in\\a\\_b: {} and D:\\\\_out"
    raw = text.format(_escaped(key, backslashes))
    assert _redact(text.format(key)) == text.format(marker), "the control"
    out = _redact(raw)
    assert out == text.format(marker), _shown(out)
    assert _redact(out) == out
    assert _leaks(tmp_path, raw) > 0, "the leak gate did not see the key"
    assert _leaks(tmp_path, out) == 0


def test_a_value_after_a_name_with_escaped_underscores_is_masked() -> None:
    """The name says that it is a secret, here only as Markdown shows it. It stays as it is written."""
    out = _redact(f"set APP\\_KEY\\_PROD={_FILL} in D:\\_in")
    assert out == "set APP\\_KEY\\_PROD=[REDACTED] in D:\\_in"
    assert _redact(out) == out


@pytest.mark.parametrize(
    "text",
    (
        "D:\\_work\\_build\\_out\\x.md",
        "\\_\\_init\\_\\_.py",
        're.sub(r"\\_", "_", name)',
        "npm" + "\\_config\\_registry\\_of\\_the\\_whole\\_company",
        "gh" + "p\\_rotation\\_and\\_expiry",
        "\\" * 40 + "_" + "\\_" * 40,
    ),
)
def test_a_text_with_a_backslash_before_an_underscore_and_no_key_is_left_alone(
    text: str, tmp_path: Path
) -> None:
    assert _redact(f"see {text} there") == f"see {text} there"
    assert _leaks(tmp_path, text) == 0


def test_a_key_with_escaped_underscores_right_after_another_key_is_masked() -> None:
    """It begins only where the other is gone, which has no `_`."""
    raw = f"AKIA{_run(16).upper()}{_escaped(_token('classic'))} {_escaped('a_b')}"
    assert _redact(raw) == f"[REDACTED_AWS_KEY]{_MARK} a\\_b"


def test_an_escaped_underscore_right_after_a_key_keeps_its_backslash() -> None:
    raw = f"{_escaped(_token('classic'))}\\_old"
    assert _redact(raw) == f"{_MARK}\\_old"


def test_a_folder_after_a_home_folder_keeps_its_name() -> None:
    """Read a second time, the name of the home folder would go on through the next one."""
    home = "C:" + "\\Users\\someone"
    assert _redact(f"{home}\\_build\\x") == "~\\_build\\x"


def test_the_leak_gate_sees_a_key_with_escaped_underscores_in_json(
    tmp_path: Path,
) -> None:
    """aggregate.json writes each backslash of a text twice."""
    for backslashes in _BACKSLASHES:
        text = json.dumps({"title": _escaped(_token("classic"), backslashes)})
        assert _leaks(tmp_path, text) == 1, backslashes


def test_an_example_the_gate_lets_pass_hides_no_key_with_escaped_underscores(
    tmp_path: Path,
) -> None:
    example = next(iter(_EXTRACT.DOC_EXAMPLE_ALLOWLIST))
    key = _escaped(_WITH_UNDERSCORES["sk"][0])
    assert _leaks(tmp_path, f"see {example}") == 0
    assert _leaks(tmp_path, f"see {example}, D:\\_in") == 0
    assert _leaks(tmp_path, f"see {example}, {key}") == 1


def test_a_long_run_of_backslashes_takes_no_more_than_seconds(tmp_path: Path) -> None:
    """Tried from each backslash of the run, the second reading would take minutes."""
    text = "\\" * 300_000 + " \\_"
    start = time.monotonic()
    assert _redact(text) == text
    assert _leaks(tmp_path, text) == 0
    assert time.monotonic() - start < 10


# --- a match never hides a name from the rule for its value -------------------------------------------

_SPELLINGS = ("", *_BACKSLASHES)
_VALUE = "Zebra77Quartz"
_SECRET_KEY = "sk" + "-" + _run(20)
# Each holds a name such as db_password that another rule takes, for the value of the name before it or
# for a part of a key.
_SWALLOWED_NAMES = (
    f"token_settings:\n  db_password: {_VALUE}",
    f"token_settings:\r\n  db_password: {_VALUE}",
    f"token_name: db_password = {_VALUE}",
    f"token_a: token_b: token_c: {_VALUE}",
    f"token_dir: x/y/db_password: {_VALUE}",
    f"bearer access_token={_VALUE}",
    f"Bearer client_secret: {_VALUE}",
    f"Authorization: Bearer client_secret: {_VALUE}",
    f"{_SECRET_KEY}_api_key={_VALUE}",
)


@pytest.mark.parametrize("backslashes", _SPELLINGS)
@pytest.mark.parametrize("text", _SWALLOWED_NAMES)
def test_a_value_is_masked_though_another_rule_takes_its_name(
    text: str, backslashes: str
) -> None:
    out = _redact(_escaped(text, backslashes))
    assert _VALUE not in out, out
    assert _redact(out) == out


@pytest.mark.parametrize("backslashes", _BACKSLASHES)
@pytest.mark.parametrize("key", (_JWT, _SECRET_KEY))
def test_a_web_token_after_a_key_and_an_escaped_underscore_is_masked_whole(
    key: str, backslashes: str
) -> None:
    """Read as one text, the key would end at the first dot of the token."""
    out = _redact(f"{key}{backslashes}_{_JWT} end")
    assert re.fullmatch(r"(?:\[REDACTED_(?:KEY|JWT)\][\\_]*)+ end", out), _shown(out)


def test_a_private_key_after_a_name_is_masked_to_its_last_line() -> None:
    lines = (f"-----{edge} PRIVATE KEY-----" for edge in ("BEGIN", "END"))
    assert _redact(f"MY\\_PASSWORD={f'{_VALUE}'.join(lines)}\nnext") == (
        "MY\\_PASSWORD=[REDACTED]\nnext"
    )


def _generated(rng: random.Random) -> tuple[str, list[str]]:
    """A text of names, values, keys and what stands between them, and the values that stand directly
    after a name such as db_password. No two values in it are the same."""
    pieces: list[str] = []
    values: list[str] = []
    for number in range(rng.randint(2, 7)):
        value = f"Zq{number}x{rng.randint(1000, 9999)}"
        name = rng.choice(
            ("db_password", "API_KEY", "my_token_name", "secret", "a_b_CRED", "TOKEN_")
        )
        separator = rng.choice((":", "=", ": ", " = ", " :", ":\n  ", ":\r\n\t", "=\r"))
        long = _run(16) + value  # what a key is made of
        kind = rng.randrange(9)
        if kind < 3:
            values.append(value)
            quote = rng.choice(("", "", '"', "'", '\\"'))
            if quote:  # only on one line
                separator = separator.split("\n")[0].strip("\r")
            pieces += name, separator, quote
            pieces += value + rng.choice(("", "_b", "-c", "/d.e")), quote
        else:
            pieces += rng.choice(
                (
                    (name, separator),
                    (rng.choice(("bearer ", "Authorization: Bearer ")), value * 2),
                    (rng.choice(("bearer ", "Authorization: bearer ")),),
                    ("sk" + "-", long),
                    ("gh" + "p_", long * 2),
                    ("eyJ", long, ".", long, ".", long),
                    ("AKIA", _run(16).upper()),
                    ("ab12" * 9,),
                    ("/home/", value, "/x"),
                    ("snake_case_word", value),
                )
            )
        pieces.append(
            rng.choice((" ", "\n", "\r\n", "_", ", ", '"', "/", "", "; ", " _"))
        )
    return "".join(pieces), values


def _rules_alone(text: str) -> str:
    """`text` as the rules leave it, one after the other on the text as it stands."""
    for pattern, mark in cast(list[tuple[re.Pattern[str], str]], _EXTRACT.REDACTIONS):
        text = pattern.sub(mark, text)
    return text


@pytest.mark.parametrize(
    ("text", "out"),
    (
        (
            f"my_keyAuthorization: Bearer {_run(16)} end",
            "my_keyAuthorization=[REDACTED] [REDACTED] end",
        ),
        (
            f'my_token: Bearer {_run(16)}"type": "service_account"',
            'my_token=[REDACTED] [REDACTED]"type":"[REDACTED_SA]"',
        ),
    ),
)
def test_a_mark_that_a_later_rule_cuts_reads_as_the_rules_alone_write_it(
    text: str, out: str
) -> None:
    assert _redact(text) == out == _rules_alone(text)


def _left(text: str) -> list[str]:
    """The runs of letters and digits that a masked text still shows, in small letters: a mark writes
    `bearer` with a capital."""
    rest = re.sub(r"\[REDACTED[A-Z_]*\]", " ", text).lower()
    return re.findall(r"[a-z0-9]{3,}", rest)


def test_no_text_shows_more_than_the_rules_alone_leave_or_a_value_after_its_name() -> (
    None
):
    """The rules alone, one after the other on the text as it stands, are the least that is masked:
    whatever the second reading finds comes on top. 12000 texts, the same in each run."""
    rng = random.Random(12)
    more = named = 0
    for _ in range(4000):
        plain, values = _generated(rng)
        for backslashes in _SPELLINGS:
            text = _escaped(plain, backslashes)
            alone, out = _rules_alone(text), _redact(text)
            shown = [run for run in _left(out) if run not in alone.lower()]
            assert not shown, (text, alone, out)
            kept = [value for value in values if value in out]
            assert not kept, (text, out)
            more += out != alone
            named += len(values)
    assert more > 1000 and named > 10_000, "the texts no longer try what they are for"


@pytest.mark.parametrize("end", ("", "= x"))
@pytest.mark.parametrize("backslashes", _SPELLINGS)
def test_a_long_name_takes_no_more_than_seconds(backslashes: str, end: str) -> None:
    """Tried from each KEY in it to its end, one of this length takes about a minute."""
    text = f"KEY{backslashes}_" * 40_000 + end
    start = time.monotonic()
    assert _redact(text) == text
    assert time.monotonic() - start < 10


# --- a value in quotes behind its name ----------------------------------------------------------------

_SECOND = "Lemon42Violet"
_IN_QUOTES = (
    f'db_password="{_VALUE}" next',
    f"db_password='{_VALUE}' next",
    f'"db_password": "{_VALUE}"',
    f"{{'db_password': '{_VALUE}', 'user': 'me'}}",
    f'user: me\n  db_password: "{_VALUE}"\n  port: 1',
    f'os.environ["DB_PASSWORD"] = b"{_VALUE}"',
    f"'db_password' => '{_VALUE}'",
    f'db_password := "{_VALUE}"',
    f"DB_PWD='{_VALUE}'",
    f'"db_password"\t:\t"{_VALUE}"',
    f'"stripe_key": "{_VALUE}{_SECOND}"',
    # two side by side, and one that an unquoted name before it takes for its own value
    f'{{"db_password": "{_VALUE}","client_secret":"{_SECOND}", "port": 1}}',
    f"DB_PASSWORD='{_VALUE}' API_KEY=\"{_SECOND}\" ./run",
    f'my_secret="{_VALUE}",access_token="{_SECOND}"',
    f'x_dirs:\n  db_password="{_VALUE}"',
)
# What stands between the quotes, with a value at each end.
_WHOLE_VALUES = (
    '"{} and {}"',
    '" {}, {}"',
    '",{};{}"',
    '"{}\\"{}"',
    '"{}\\\\{}\\\\"',
    "'{}\\'{}'",
    "'{}''{}'",
    "'{}'\\''{}'",
    '"{}\'{}"',
    '"""{} {}"""',
    '"<{}> <{}>"',
    '"<{}&{}>"',
    '"${{{}}}{}"',
    '"{{{}&{}}}"',
    '"$({})({})"',
    '"$({}) {}"',
    '"{{7{}{}}}"',
)
# What may stand in quotes instead of a value, each only as all that stands there.
_PLACEHOLDERS = (
    "<password>",
    "<the password of the test user>",
    "${DB_PASSWORD}",
    "${DB_PASSWORD:-}",
    "$DB_PASSWORD",
    "$(read-it --from store)",
    "$(read-it --at $(where (it) is) --quiet)",
    "{{ password }}",
    "{password}",
    "***",
    "********",
    "...",
    "\u2026",
    "[REDACTED]",
    "[REDACTED_KEY]",
)
# How a shell writes a single quote inside a command that stands in single quotes itself.
_SHELL_QUOTES = ("'\\''", "'\"'\"'")
# Commands with a password in single quotes, before a shell puts single quotes around them.
_INNER_COMMANDS = (
    "mysql -u root --password='{}' -e 'select 1'",
    "PGPASSWORD='{}' psql -c 'select 1'",
    "mysql -u root --password='{}'",
    "export DB_PASSWORD='{}'; run",
    "python3 -c \"connect(password='{}', port=1)\"",
    "node -e \"go({{'user': 'me', 'password': '{}', 'port': 1}})\"",
)
# Every sign a password can begin with.
_FIRST_SIGNS = string.punctuation + " "
# Where a password stands, with a quote in the text before it that may or may not begin a string.
_PLACES = (
    'password="{}"',
    '"password": "{}"',
    "it's my password='{}'",
    "the users' password: '{}'",
    'a 5" disk, password="{}"',
    'say "yes", password="{}"',
    'x"${{H}}" password="{}"',
    'curl x"${{H}}" --password="{}"',
    "the '90s password='{}'",
    'an "open one password="{}"',
    '"?password="{}"',
    'API_KEY="{}"',
    '"token": "{}"',
)
# Nothing here is a secret, and people need to read it.
_NO_SECRET_IN_QUOTES = (
    'password=""',
    '"password": ""',
    '"max_tokens": "4096"',
    '"max_output_tokens":"128000"',
    'token: str = "a type hint, 1"',
    '"key": "Enter"',
    '"sort_key": "created_at"',
    '"cache_key": "notes-of-2026-12-26"',
    '"Key": "uploads/2026/12/photo1.png"',
    '"tokenizer": "words-100k-base"',
    '"token": "color.primary"',
    '"credit": "Photo by a friend"',
    'fetch(url, { credentials: "include" })',
    '{"credentials": "same-origin"}',
    "credentials: 'omit'",
    "Now type the password:",
    'Now type the password:\n"Next" goes on.',
    '{"label":"password:","next":"other"}',
)


def _in_json(text: str, times: int) -> str:
    """`text` as a string of JSON holds it, which stands in a string of JSON itself when `times` is 2."""
    for _ in range(times):
        text = json.dumps(text)[1:-1]
    return text


@pytest.mark.parametrize("times", (0, 1, 2))
@pytest.mark.parametrize("backslashes", _SPELLINGS)
@pytest.mark.parametrize("text", _IN_QUOTES)
def test_a_value_in_quotes_is_masked_and_its_name_and_quotes_stay(
    text: str, backslashes: str, times: int
) -> None:
    text = _in_json(_escaped(text, backslashes), times)
    out = _redact(text)
    for value in (_VALUE + _SECOND, _VALUE, _SECOND):
        text = text.replace(value, "[REDACTED]")
    assert out == text
    assert _redact(out) == out


@pytest.mark.parametrize("times", (0, 1, 2))
@pytest.mark.parametrize("start", ("password=", '"password": ', "password: "))
@pytest.mark.parametrize("value", _WHOLE_VALUES)
def test_a_value_in_quotes_is_masked_to_its_end(
    value: str, start: str, times: int
) -> None:
    text = f"{start}{value.format(_VALUE, _SECOND)}"
    out = _redact(_in_json(f"{text}, more", times))
    assert _VALUE not in out and _SECOND not in out, out
    assert out.startswith(_in_json(start, times)) and out.endswith(", more"), out


def _in_single_quotes(command: str, quotes: tuple[str, ...]) -> str:
    """`command` in single quotes, and what comes of it in them again, once for each of `quotes`."""
    for quote in quotes:
        command = "'" + command.replace("'", quote) + "'"
    return command


@pytest.mark.parametrize("times", (0, 1, 2))
@pytest.mark.parametrize("backslashes", _SPELLINGS)
@pytest.mark.parametrize(
    "quotes",
    (
        *itertools.product(_SHELL_QUOTES),
        *itertools.product(_SHELL_QUOTES, repeat=2),
        *((quote,) * 3 for quote in _SHELL_QUOTES),
    ),
)
@pytest.mark.parametrize("command", _INNER_COMMANDS)
def test_a_value_in_single_quotes_is_masked_in_a_command_in_single_quotes(
    command: str, quotes: tuple[str, ...], backslashes: str, times: int
) -> None:
    before, behind = command.format("\n").split("\n")
    for value in (_VALUE, f"{_VALUE} {_SECOND}", f' ,;{_VALUE}\\"&$( {_SECOND}|!'):
        text = f"ssh h {_in_single_quotes(command.format(value), quotes)} && next"
        out = _redact(_in_json(_escaped(text, backslashes), times))
        assert _VALUE not in out and _SECOND not in out, out
        for part in (f"ssh h {before}", f"{behind} && next"):  # its words stay
            words = re.findall(r"[a-z0-9]+", part)
            assert [word for word in words if word not in out] == [], out


@pytest.mark.parametrize("outer", _SHELL_QUOTES)
@pytest.mark.parametrize("behind", ("", " -e 1", "; echo 'it'", ')"'))
@pytest.mark.parametrize("value", (_VALUE, f"{_VALUE} {_SECOND}", f"{_VALUE}'\\''s 1"))
def test_a_value_in_a_command_in_single_quotes_ends_at_its_own_quote(
    value: str, behind: str, outer: str
) -> None:
    command = _in_single_quotes(f"mysql --password='<>'{behind}", (outer,))
    text = f"ssh h {command} 'x'"
    inner = value.replace("'", outer)
    assert _redact(text.replace("<>", inner)) == text.replace("<>", "[REDACTED]")


@pytest.mark.parametrize("quote", _SHELL_QUOTES)
def test_a_value_is_not_masked_beyond_the_command_it_stands_in(quote: str) -> None:
    """A quote that ends a string looks like one that opens a value, and the next one can be far away."""
    behind = f" $w' && echo 'so it goes' && echo 'it{quote}s'"
    text = f"ssh h 'echo {quote}the password:{quote}"
    assert _redact(f"{text}{_VALUE}{behind}") == f"{text}[REDACTED]{behind}"


@pytest.mark.parametrize("quotes", [*itertools.product(_SHELL_QUOTES, repeat=2)])
def test_a_value_is_masked_in_a_command_that_a_program_shows_in_single_quotes(
    quotes: tuple[str, ...],
) -> None:
    """Python puts single quotes around a text with both kinds, and a backslash before each in it."""
    for times in (1, 2):
        command = f"mysql --password='{_VALUE} {_SECOND}' -e \"select 1\""
        command = f"Command {_in_single_quotes(command, quotes[:times])!r} failed"
        assert "\\'" in command
        for text in (command, json.dumps(command), repr(command)):
            out = _redact(text)
            assert _VALUE not in out and _SECOND not in out, out


@pytest.mark.parametrize("quote", _SHELL_QUOTES)
@pytest.mark.parametrize(
    "command",
    (
        "echo 'it is the {} day'; awk '{{print $2}}'",
        "mysql --password='$DB_PASSWORD' -e 'select {}'",
        "mysql --password='<password>' -e 'select {}'",
        "run --max-tokens='4096' --name='{}'",
        "jq '.password' '{}.json'",
        "grep -c 'password' '{}'",
    ),
)
def test_a_command_in_single_quotes_with_no_secret_is_left_alone(
    command: str, quote: str
) -> None:
    text = f"ssh h {_in_single_quotes(command.format(_VALUE), (quote,))}"
    assert _redact(text) == text


@pytest.mark.parametrize(
    "before",
    (
        '5" wide, "password": ',
        'see "this, "password-": ',  # a string that never ends
        f'"{"w" * 3000} ", password=',  # one longer than what is looked through
    ),
)
def test_an_odd_quote_before_a_name_does_not_hide_its_value(before: str) -> None:
    assert _redact(f'{before}", {_VALUE}"') == f'{before}"[REDACTED]"'


def test_the_words_of_a_browser_stay_only_after_credentials() -> None:
    for name, value in (
        ("credentials", f"include{_VALUE}"),
        ("credentials", "includes"),
        ("db_credentials", "include"),
        ("password", "same-origin"),
    ):
        assert _redact(f'{name}: "{value}"') == f'{name}: "[REDACTED]"'


@pytest.mark.parametrize("before", ("b", "rb", "f", "U", "$", "@", "$@"))
@pytest.mark.parametrize("quote", ('"', "'"))
def test_what_a_language_writes_before_a_quote_does_not_hide_the_value(
    before: str, quote: str
) -> None:
    for start in ("password=", "password: ", '"password": '):
        text = f"{start}{before}{quote}{{}}{quote};"
        assert _redact(text.format(_VALUE)) == text.format("[REDACTED]")
        text = _in_json(text, 1)
        assert _redact(text.format(_VALUE)) == text.format("[REDACTED]")


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("sign", _FIRST_SIGNS)
def test_a_value_is_masked_whatever_sign_it_begins_with(sign: str, place: str) -> None:
    if sign in (place[-1], "\\"):
        sign = f"\\{sign}"
    for value in (sign + _VALUE, sign * 2 + _VALUE, f"{sign}{_VALUE}{sign}!"):
        out = _redact(place.format(value))
        assert out == place.format("[REDACTED]"), out


@pytest.mark.parametrize("backslashes", _SPELLINGS)
@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("placeholder", _PLACEHOLDERS)
def test_a_placeholder_stays_only_as_the_whole_value(
    placeholder: str, place: str, backslashes: str
) -> None:
    text = _escaped(place.format(placeholder), backslashes)
    assert _redact(text) == text
    for value in (
        *(placeholder + _VALUE, _VALUE + placeholder, f"{placeholder} {_VALUE}"),
        *(f"{placeholder[:-1]}{_VALUE}", f"{placeholder}{_VALUE}{placeholder}"),
    ):
        out = _redact(_escaped(place.format(value), backslashes))
        assert _VALUE not in out, out


@pytest.mark.parametrize(
    ("name", "least"),
    (
        *(("password", 4), ("DB_PWD", 4), ("my_secret", 4), ("aws_cred", 4)),
        *(("credentials", 4), ("token", 8), ("API_KEY", 8), ("access-key", 8)),
        *(("authKey", 8), ("PRIVATE_KEY", 8), ("stripe_key", 16), ("key", 16)),
    ),
)
def test_a_name_says_from_which_length_its_value_is_masked(
    name: str, least: int
) -> None:
    value = f"a7B!{'c?' * 20}"
    for quote in ('"', "'"):
        text = f"{name}={quote}{value[:least]}{quote}"
        assert _redact(text) == f"{name}={quote}[REDACTED]{quote}"
        short = f"{name}={quote}{value[: least - 1]}{quote}"
        assert _redact(short) == short


@pytest.mark.parametrize(
    ("name", "values"),
    (
        ("token", ("abcdefgh-ijklmnop", "12345678.90")),
        ("api_key", ("abcdefgh-ijklmnop", "1234567890")),
        ("key", ("abcdefghijklmnop12", "ABCDEFGHIJKLMNOP12", "abcdefghijkLMNOPqr")),
    ),
)
def test_after_key_and_token_a_value_with_no_look_of_a_key_stays(
    name: str, values: tuple[str, ...]
) -> None:
    for value in values:
        text = f'"{name}": "{value}"'
        assert _redact(text) == text


@pytest.mark.parametrize("quote", ('"', "'"))
@pytest.mark.parametrize("first", ("", "a", "abc ", "a b ", " "))
def test_a_value_whose_quote_is_cut_off_is_masked_to_a_blank(
    first: str, quote: str
) -> None:
    """Nobody knows where it ends, so it is masked to the first blank after its fourth sign."""
    value = f"{first}{_VALUE},;{_SECOND}"
    text = f"password={quote}{value} and more\nthe next line"
    assert _redact(text) == text.replace(value, "[REDACTED]")
    assert _redact(f"password={quote}ab1c") == f"password={quote}[REDACTED]"


@pytest.mark.parametrize("times", (0, 1, 2))
@pytest.mark.parametrize(
    "text",
    (
        "password='{}\\' --user=me",  # a shell: the backslash is a sign like any other
        "password = '{}\\\\'; next()",  # Python and JavaScript: it stands for one
        "password=$'{}\\\\' run",
        "ssh h 'mysql --password='\\''{}\\'\\'' -e 1'",
        '$env:DB_PASSWORD = "{}\\"; run',  # PowerShell
    ),
)
def test_a_value_that_ends_in_a_backslash_is_masked_to_its_end(
    text: str, times: int
) -> None:
    before, behind = text.split("{}")
    quote = "'\\''" if text.startswith("ssh") else "'"
    for value in (f"{_VALUE} {_SECOND}", f"a b c {_VALUE}\\{quote} {_SECOND}"):
        out = _redact(_in_json(text.format(value), times))
        assert _VALUE not in out and _SECOND not in out, out
        # JSON's backslashes can be masked too
        assert out.startswith(_in_json(before, times).rstrip("\\\"'")), out
        assert out.endswith(_in_json(behind, times).lstrip("\\\"'")), out


@pytest.mark.parametrize("times", (0, 1, 2))
def test_a_value_with_no_end_is_not_masked_into_the_next_line(times: int) -> None:
    """In JSON the lines of a text are one line, with `\\n` between them."""
    behind = _in_json(' cd\nsay \\"it\\" and go on', times)
    out = _redact(_in_json(f'password="{_VALUE}', times) + behind)
    assert _VALUE not in out and out.endswith(f"[REDACTED]{behind}"), out


@pytest.mark.parametrize("backslashes", (31, 32, 200))
def test_a_value_behind_many_backslashes_is_masked(backslashes: int) -> None:
    """JSON in JSON, five times over, has 31. Behind more of them the rest of the line is masked."""
    quote = "\\" * backslashes + '"'
    out = _redact(f"password={quote}{_VALUE} {_SECOND}{quote} and more\nthe next line")
    assert _VALUE not in out and _SECOND not in out, out
    assert (" and more" in out) == (backslashes == 31)
    assert out.endswith("\nthe next line")
    assert _redact(f"password={quote}\nnext").endswith('"\nnext')


@pytest.mark.parametrize(
    ("text", "masked"),
    (
        ('u = "?password=" + word + "&next=" + more', " + word + "),
        ('label = f("password:", first, "second")', ", first, "),
        ('found = ("password=") or "nothing"', ") or "),
        ('grep "password:" notes.md "other notes.md"', " notes.md "),
        # the text it takes can hold the next name, whose value is masked all the same
        ("'password=' + \"db_password='ab1c'", ' + "db_password='),
    ),
)
def test_a_quote_behind_a_name_opens_a_value_though_it_may_end_a_string(
    text: str, masked: str
) -> None:
    """Nobody can tell the two apart in half a line, and a password is worth more than such text."""
    masked_text = text.replace(masked, "[REDACTED]").replace("ab1c", "[REDACTED]")
    assert _redact(text) == masked_text


@pytest.mark.parametrize("backslashes", _SPELLINGS)
@pytest.mark.parametrize("text", _NO_SECRET_IN_QUOTES)
def test_what_is_no_secret_in_quotes_is_left_alone(text: str, backslashes: str) -> None:
    text = _escaped(text, backslashes)
    assert _redact(text) == text


@pytest.mark.parametrize(
    "text",
    (
        'password=", ' * 20_000,
        'password="' + '\\"' * 50_000,
        "password=" + "\\" * 200_000 + '"' + "\\" * 200_000 + "x",
        "password-" * 40_000 + '="',
        ('"x" ' * 400 + 'password=", y"\n') * 200,
        'password="$(' + "(" * 200_000,
        "password" + "\\t" * 100_000,
        "password='\\''" * 25_000,
        "password=" + "'\\" * 100_000 + "'" * 200_000,
        "password='\\''" + "\\" * 400_000 + "'",
        "".join("password=" + "\\" * n + "'" for n in range(600)) + "a" * 400_000,
    ),
    ids=(
        *("quotes", "escaped quotes", "backslashes", "name", "strings", "open", "tabs"),
        *("a shell's quotes", "a shell's quotes in one another", "a shell's quote"),
        "runs of backslashes",
    ),
)
def test_a_long_line_of_names_and_quotes_takes_no_more_than_seconds(text: str) -> None:
    start = time.monotonic()
    _redact(text)
    assert time.monotonic() - start < 10


def _planted_session(folder: Path, key: str) -> str:
    """A session with `key` in what the person, the agent, its tools and a helper wrote."""
    session = "aaaaaaaa-1111-2222-3333-444444444444"
    records: list[dict[str, object]] = []

    def add(kind: str, *blocks: dict[str, object]) -> None:
        records.append(
            {
                "type": kind,
                "timestamp": "2026-06-20T10:00:00Z",
                "message": {"content": list(blocks)},
            }
        )

    calls: tuple[tuple[str, Mapping[str, object]], ...] = (
        *[("Bash", {"command": f"login -p {key}"})] * 3,
        *[("Read", {"file_path": f"/repo/{key}.md"})] * 3,
        ("StructuredOutput", {"plain": key, "nested": {"inner": [key]}}),
    )
    records.append({"type": "ai-title", "aiTitle": f"Try {key}"})
    add("user", {"type": "text", "text": f"please use {key} now"})
    for number, (name, given) in enumerate(calls):
        add(
            "assistant",
            {"type": "text", "text": f"I use {key}"},
            {"type": "tool_use", "id": f"t{number}", "name": name, "input": given},
        )
        add(
            "user",
            {
                "type": "tool_result",
                "tool_use_id": f"t{number}",
                "content": f"Exit code 1\nrefused: {key}",
                "is_error": True,
            },
        )
    lines = "".join(f"{json.dumps(record)}\n" for record in records)
    helpers = folder / session / "subagents"
    helpers.mkdir(parents=True)
    for path in (folder / f"{session}.jsonl", helpers / "agent-1.jsonl"):
        path.write_text(lines, encoding="utf-8", newline="\n")
    (helpers / "agent-1.meta.json").write_text(
        json.dumps({"agentType": "general-purpose", "description": f"use {key}"}),
        encoding="utf-8",
    )
    return session


@pytest.mark.parametrize("backslashes", ("", *_BACKSLASHES))
def test_no_file_of_a_run_holds_a_key_with_escaped_underscores(
    backslashes: str, tmp_path: Path
) -> None:
    source = tmp_path / "source"
    session = _planted_session(source, _escaped(_token("classic"), backslashes))
    done = subprocess.run(
        [
            *(sys.executable, "-B", "-E", str(_EXTRACTOR), str(source), "out"),
            *("--session", session, "--digest", "--self-check"),
        ],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, _shown(done.stderr)
    assert "SELF-CHECK PASSED" in done.stderr
    written = [path for path in (tmp_path / "out").rglob("*") if path.is_file()]
    assert sorted(path.name for path in written) == [
        f"{session}.md",
        "agent-1.md",
        "aggregate.json",
        "interaction-digest.md",
    ]
    for path in written:
        text = path.read_text(encoding="utf-8")
        assert _MARK in text, path.name
        kept = text.count(_run(36))
        assert kept == 0, f"{path.name} holds the key {kept} time(s)"


@pytest.mark.parametrize(
    "text",
    (
        f'password="{_VALUE}"',
        f'"password": "{_VALUE}"',
        f'\\"password\\": \\"{_VALUE}\\"',
        f"db\\_password: '{_VALUE}'",
        f'password\t=\t"{_VALUE}"',
        f'"token": "1|{_VALUE}"',
        f"ssh h 'mysql --password='\\''{_VALUE}'\\'' -e 1'",
        f"ssh h 'mysql --password='\"'\"'{_VALUE}'\"'\"' -e 1'",
    ),
)
def test_no_file_of_a_run_holds_a_value_in_quotes_behind_its_name(
    text: str, tmp_path: Path
) -> None:
    source = tmp_path / "source"
    session = _planted_session(source, text)
    done = subprocess.run(
        [
            *(sys.executable, "-B", "-E", str(_EXTRACTOR), str(source), "out"),
            *("--session", session, "--digest", "--self-check"),
        ],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    written = [path for path in (tmp_path / "out").rglob("*") if path.is_file()]
    held = {path.name: path.read_text(encoding="utf-8") for path in written}
    assert len(held) == 4
    assert {name: text.count(_VALUE) for name, text in held.items()} == dict.fromkeys(
        held, 0
    )
    assert all("[REDACTED]" in text for text in held.values())


def _usage_and_files(
    command: str, tmp_path: Path
) -> tuple[dict[str, Any], dict[str, str]]:
    """The `kitUsage` of a session whose one Bash call is `command`, and every file of the run."""
    record = {
        "type": "assistant",
        "timestamp": "2026-06-20T10:00:00Z",
        "message": {
            "content": [
                {
                    "type": "tool_use",
                    "id": "t1",
                    "name": "Bash",
                    "input": {"command": command},
                }
            ]
        },
    }
    prompt = {
        "type": "user",
        "timestamp": "2026-06-20T09:59:00Z",
        "message": {"content": [{"type": "text", "text": "run it"}]},
    }
    session = "aaaaaaaa-1111-2222-3333-444444444444"
    source = tmp_path / "source"
    source.mkdir()
    (source / f"{session}.jsonl").write_text(
        "".join(f"{json.dumps(line)}\n" for line in (prompt, record)), encoding="utf-8"
    )
    done = subprocess.run(
        [
            *(sys.executable, "-B", "-E", str(_EXTRACTOR), str(source), "out"),
            *("--session", session, "--digest", "--self-check"),
        ],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    files = [path for path in (tmp_path / "out").rglob("*") if path.is_file()]
    held = {path.name: path.read_text(encoding="utf-8") for path in files}
    usage = json.loads(held["aggregate.json"])["sessions"][0]["kitUsage"]
    return usage, held


@pytest.mark.parametrize(
    "command",
    (
        f'\'"password": "ab1/{_VALUE}\' run',
        f'"x\n--password=ab/{_VALUE}" run',
        f'my-secret="a,{_VALUE}" run',
        f'db.password="{_VALUE}"',
        f"db.password:{_VALUE}",
    ),
)
def test_a_password_that_begins_a_command_is_no_name_of_a_program(
    command: str, tmp_path: Path
) -> None:
    """The first word of a command names a program in the aggregate, with no quotes around it."""
    usage, held = _usage_and_files(command, tmp_path)
    assert usage["programs"]["_other"]["main"] == 1, usage["programs"]
    assert [name for name, text in held.items() if _VALUE in text] == []


@pytest.mark.parametrize(
    "command",
    (
        f'args=(\n  --password="{_VALUE}"\n)\nrun "${{args[@]}}"',
        f'args=(\n  --password={_VALUE}\n)\nrun "${{args[@]}}"',
        f'args=(\n  --api-key="ab1/{_VALUE}"\n)',
        f"args=(\n  --api-key=ab1/{_VALUE}\n)",
        f'args=(\n  --api-key-prod="{_VALUE}"\n)',
        f'args=(\n  --api-key-prod="ab1/{_VALUE}"\n)',
    ),
)
def test_a_password_in_a_list_of_a_shell_is_no_program_at_all(
    command: str, tmp_path: Path
) -> None:
    """A value in an array is no command, so a password there is counted under no name, not even
    `_other`; the command after the array still counts."""
    usage, held = _usage_and_files(command, tmp_path)
    expected: set[str] = {"run"} if "run " in command else set()
    assert set(usage["programs"]) == expected, usage["programs"]
    assert [name for name, text in held.items() if _VALUE in text] == []


@pytest.mark.parametrize("target", (f"password={_VALUE}", f"my-secret:{_VALUE}"))
def test_a_password_in_the_target_of_a_lint_is_no_key(target: str) -> None:
    uses, _ = _shell_uses(f"python -m lemmi_ai_kit lint {target}")
    assert uses == [("command", "lint", target)]
    assert _kit_key(target) == "_other"


@pytest.mark.parametrize(
    "name", ("aggregate.json", "interaction-digest.md", "sessions/a.md")
)
def test_the_self_check_fails_on_a_key_with_escaped_underscores_in_each_file(
    name: str, tmp_path: Path
) -> None:
    path = tmp_path / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps([_escaped(_token("classic"))]), encoding="utf-8")
    leaks, scanned = _self_check(tmp_path)
    assert (len(leaks), scanned) == (1, 1)
