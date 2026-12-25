"""The forms and file names of the leak check: what is found, where, and what is no key.

The module is what stands between a key and a push, and nobody can switch it off, so it can be wrong in
two ways, and each case is fired at one of them:

- a key that is there passes: every form in every kind it documents, in every encoding, beside every
  character it can stand next to, and in a file that is no text;
- a harmless text is refused: names and placeholders that begin like a key, and values that are one
  character short of one.

Every made-up value is joined from parts at run time, so that no file of this repository holds a text
that a scanner takes for a key. A failing assertion shows findings, which hold no value, or says which
row it was. The case ids are those of the spec's `test-cases.md` (`team-progress-and-docs#TC-55` and
on). They are tried here on the module alone, without git and without the command.
"""

import base64
import codecs
import importlib.util
import random
import re
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

from lemmi_ai_kit.secret_forms import (
    EXAMPLE_ENDINGS,
    FORMS,
    REFUSED_NAMES,
    Finding,
    refused_name,
    secrets_in,
    secrets_in_name,
)

_EXTRACTOR = (
    Path(__file__).resolve().parents[1]
    / "plugins/core/skills/session-retrospective/scripts/extract_sessions.py"
)

# --- the made-up values ---------------------------------------------------------------------------


def _run(length: int, of: str = "Qz7Wm4") -> str:
    """A run of `length` characters, by default letters and digits."""
    return (of * (length // len(of) + 1))[:length]


def _segment(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


_JWT = ".".join(
    (_segment('{"alg":"RS256","typ":"JWT"}'), _segment('{"iss":"12345"}'), _run(60))
)
_FIELD = '"private' + '_key"'
_PEM = "-----BEGIN {}" + "PRIVATE KEY-----"
_GITLAB = (
    *("pat", "oas", "dt", "rt", "rtr", "cbt", "jsrt", "ptt", "ft", "agent", "wt"),
    *("soat", "ffct", "hcat"),
)
_SLACK = (
    "xoxb-",
    "xoxp-",
    "xoxe-",
    "xapp-",
    "xwfp-",
    "xoxa-",
    "xoxc-",
    "xoxr-",
    "xoxs-",
)

# For each form the kinds it documents, each with a value of the least length that is a key.
_KINDS: Mapping[str, Mapping[str, str]] = {
    "GitHub token": {f"gh{kind}_": f"gh{kind}_" + _run(36) for kind in "pousr"},
    "GitHub fine-grained token": {
        "unbroken": "github" + "_pat_" + _run(36),
        "with an underscore": "github" + "_pat_" + _run(22) + "_" + _run(59),
    },
    "GitLab token": {
        **{f"gl{kind}": f"gl{kind}-" + _run(20, "Qz7-m_") for kind in _GITLAB},
        "glimt": "glimt" + "-" + _run(20, "q7z"),
        "with a payload, a version and a checksum": "gl"
        + f"pat-{_run(27)}.01.{_run(9, 'a7')}",
    },
    "Slack token": {
        **{prefix: prefix + "1" + _run(16, "2345-6") for prefix in _SLACK},
        "rotated": "xoxe." + "xoxb-1-" + _run(40),
        "the shortest example of the page": "xoxp" + "-111-222-333-" + _run(6, "a7"),
    },
    "npm token": {"npm_": "npm" + "_" + _run(36)},
    "Hugging Face token": {
        "hf_": "hf" + "_" + _run(30),
        "hf_oauth_": "hf" + "_oauth_" + _run(30),
    },
    "PyPI token": {"AgE": "pypi" + "-AgE" + _run(82, "Qz7-m_")},
    "Stripe key": {
        prefix: prefix + _run(16)
        for prefix in ("sk_live_", "sk_test_", "rk_live_", "rk_test_", "whsec_")
    },
    "AWS access key": {"AKIA": "AKIA" + _run(16, "Q7Z2")},
    "temporary AWS access key": {"ASIA": "ASIA" + _run(16, "Q7Z2")},
    "Google API key": {"AIza": "AIza" + _run(35)},
    "Google client secret": {"GOCSPX": "GOCSPX" + "-" + _run(24, "Qz7-m_")},
    "private key block": {
        kind or "plain": _PEM.format(kind)
        for kind in ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED ")
    },
    "JSON web token": {"three segments": _JWT},
    "key that begins with sk-": {
        "plain": "sk" + "-" + _run(24),
        "of a project": "sk" + "-proj-" + _run(40),
        "of small letters and digits": "sk" + "-" + _run(32, "a7c3"),
    },
    "private_key field in JSON": {
        "close": f'{_FIELD}:"{_run(8)}"',
        "apart": f'{_FIELD} : "{_run(40)}"',
    },
}
_EVERY_KIND = [(form, kind) for form, kinds in _KINDS.items() for kind in kinds]
_ONE_EACH = {form: next(iter(kinds.values())) for form, kinds in _KINDS.items()}
_NEW = (  # the forms of CH-10
    *("GitLab token", "Slack token", "npm token", "Hugging Face token"),
    *("PyPI token", "temporary AWS access key", "Google client secret"),
)


def _page(line_7: str) -> str:
    """A doc whose line 7 is `line_7`."""
    return f"# Payments\n\nWho calls it.\n\n## Settings\n\n{line_7}\n\nThe end.\n"


def _shows(findings: object, value: str) -> bool:
    """Whether `findings`, printed in any way, show the middle ten characters of `value`."""
    at = len(value) // 2 - 5
    said = f"{findings!r} {findings}"
    return value in said or value[at : at + 10] in said


# --- what is found --------------------------------------------------------------------------------


def test_the_tables_of_this_file_hold_every_form_and_every_kind() -> None:
    """The surface in numbers: a form or a kind that drops out of a table cannot pass unseen."""
    names = [form.name for form in FORMS]
    assert len(names) == len(set(names)) == 16
    assert set(_KINDS) == set(names)
    assert set(_NEW) < set(names) and len(_NEW) == 7
    assert (
        len(_EVERY_KIND)
        == 5 + 2 + 16 + 11 + 1 + 2 + 1 + 5 + 1 + 1 + 1 + 1 + 5 + 1 + 3 + 2
    )
    assert all(name.isprintable() and name.strip() == name != "" for name in names)


@pytest.mark.parametrize(("form", "kind"), _EVERY_KIND)
def test_each_kind_is_found_on_its_line_and_never_shown(form: str, kind: str) -> None:
    """team-progress-and-docs#TC-55, without the command"""
    value = _KINDS[form][kind]
    for around in (
        "{}",
        "the value is {}, keep it",
        "TOKEN={}",
        '  "token": "{}",',
        "`{}`",
    ):
        found = secrets_in(_page(around.replace("{}", value)).encode())
        assert found == (Finding(form, 7),), around
        assert not _shows(found, value)
    assert secrets_in(_page("the value is payments, keep it").encode()) == ()


@pytest.mark.parametrize("form", sorted(_ONE_EACH))
def test_a_name_that_holds_a_form_is_found_without_a_line(form: str) -> None:
    value = _ONE_EACH[form]
    found = secrets_in_name(f"feature/{value}")
    assert found == (form,)
    assert not _shows(found, value)
    assert secrets_in_name("feature/online-payment") == ()


def test_each_line_with_a_value_is_a_finding_in_the_order_of_the_lines() -> None:
    npm, slack = _ONE_EACH["npm token"], _ONE_EACH["Slack token"]
    text = f"{slack}\n{npm} and {npm}\r\n\r\n{slack} {npm}\n\n{npm}"
    assert secrets_in(text.encode()) == (
        Finding("Slack token", 1),
        Finding("npm token", 2),  # two values of one form on one line are one finding
        Finding("Slack token", 4),
        Finding("npm token", 4),
        Finding("npm token", 6),
    )


# A value that two forms match, or that holds another, with the form that names it.
_TWO_FORMS: Mapping[str, tuple[str, str]] = {
    "installation token of GitHub that is a JSON web token": (
        "ghs" + "_" + _JWT,
        "GitHub token",
    ),
    "job token of GitLab that is a JSON web token": (
        "glcbt" + "-" + _JWT,
        "GitLab token",
    ),
    "sign-in token of Hugging Face that is a JSON web token": (
        "hf" + "_oauth_" + _JWT,
        "Hugging Face token",
    ),
    "service account": (
        f'{_FIELD}: "{_PEM.format("")}\\n{_run(64)}\\n"',
        "private key block",
    ),
    "another token in the field": (
        f'{_FIELD}: "{_ONE_EACH["GitLab token"]}"',
        "GitLab token",
    ),
    "sk- in the field": (
        f'{_FIELD}: "{_ONE_EACH["key that begins with sk-"]}"',
        "key that begins with sk-",
    ),
}


@pytest.mark.parametrize("name", sorted(_TWO_FORMS))
def test_one_value_that_two_forms_match_has_the_more_exact_name(name: str) -> None:
    value, form = _TWO_FORMS[name]
    matching = [each.name for each in FORMS if each.pattern.search(value)]
    assert len(matching) == 2 and form in matching, matching
    assert secrets_in(_page(value).encode()) == (Finding(form, 7),)


def test_two_values_that_only_stand_side_by_side_are_two_findings() -> None:
    """The control of the case above: only a shared character makes one value of two."""
    sides = sorted(_ONE_EACH)
    text = " ".join(_ONE_EACH[form] for form in sides)
    assert {finding.form for finding in secrets_in(text.encode())} == set(sides)
    assert len(secrets_in(text.encode())) == len(sides) == 16


def test_a_field_that_goes_on_over_lines_hides_no_other_value() -> None:
    npm = _ONE_EACH["npm token"]
    text = f'{_FIELD}: "not closed\n\n{npm}\n\n" and {npm}\n'
    assert secrets_in(text.encode()) == (
        Finding("npm token", 3),
        Finding("npm token", 5),
    )


# --- what is no key -------------------------------------------------------------------------------

_SLUG = "sk-learn-2-" + "migration-plan"
_HARMLESS: Mapping[str, str] = {
    "slug": _SLUG,
    "slug in a file name": f"tasks/FEATURE-{_SLUG}.md",
    "prefixes only": "A key begins with `sk-`, `ghp_`, `glpat-`, `npm_`, `hf_` or `pypi-`.",
    "placeholder of Slack": "xoxb-your-" + "bot-token-here",
    "long name that begins with pypi-": "pypi-" + "publish-" * 6 + "package",
    "word in capitals": "ASIA" + "PACIFICREGIONCODES",
    "longer text in capitals": "ASIA" + _run(17, "Q7Z2"),
    "words that end in sk": "ta" + "sk-" + _run(24),
    "hugs": "xoxo" + "-2026-valentine-campaign-plan",
    "word glimt": "glimt" + "-of-the-second-quarter-plan",
    "snake case after npm_": "npm" + "_config_" + "registry_for_all_of_the_team",
    "snake case after hf_": "hf" + "_transfer_" + "enabled_for_all_of_the_downloads",
    "snake case after github_pat_": "github"
    + "_pat_"
    + "expiration_notification_settings",
    "placeholder of Google": "GOCSPX" + "-your-client-secret-here",
    "public key": "-----BEGIN PUBLIC KEY-----",
    "empty field": f'{_FIELD}: ""',
}


@pytest.mark.parametrize("name", sorted(_HARMLESS))
def test_a_harmless_text_passes(name: str) -> None:
    """team-progress-and-docs#TC-58, the first group, without the command"""
    text = _HARMLESS[name]
    assert secrets_in(_page(f"see {text} here").encode()) == ()
    assert secrets_in_name(text) == ()


def test_a_name_and_the_same_beginning_with_a_key_after_it_are_told_apart() -> None:
    """team-progress-and-docs#TC-58, the second group, without the command"""
    sk = (Finding("key that begins with sk-", 7),)
    mixed = _run(24)
    assert len(_HARMLESS["long name that begins with pypi-"]) == 60
    for value in ("sk" + "-" + mixed, "sk-learn-2-" + mixed, _SLUG + "-" + mixed):
        assert secrets_in(_page(value).encode()) == sk
        assert secrets_in_name(value) == (sk[0].form,)


# What stands before the last character of the shortest value: without it no form is complete.
_CUT = {form: value[:-1] for form, value in _ONE_EACH.items() if form in _NEW}


@pytest.mark.parametrize("form", sorted(_CUT))
def test_a_value_one_character_short_is_no_key_and_whole_it_is(form: str) -> None:
    whole = _ONE_EACH[form]
    assert secrets_in(_CUT[form].encode()) == ()
    assert secrets_in(whole.encode()) == (Finding(form, 1),)


@pytest.mark.parametrize("form", _NEW)
def test_a_letter_or_digit_before_the_prefix_is_the_tail_of_a_word(form: str) -> None:
    value = _ONE_EACH[form]
    for before in "xX7":
        assert secrets_in((before + value).encode()) == (), before
    for before in "_-=/.:\"'` \t(":
        assert secrets_in((before + value).encode()) == (Finding(form, 1),), before


# --- encodings, and files that are no text ----------------------------------------------------------

_CYRILLIC = "\u043a\u043b\u044e\u0447"  # `key` in Ukrainian; it ends in a letter
_CJK = "\u5bc6\u94a5\u4e2d"  # its last character holds the byte of a capital N
_WIDE: Mapping[str, Callable[[str], bytes]] = {
    "utf-16 as a program writes it": lambda text: text.encode("utf-16"),
    "utf-16, small end first": lambda text: (
        codecs.BOM_UTF16_LE + text.encode("utf-16-le")
    ),
    "utf-16, big end first": lambda text: (
        codecs.BOM_UTF16_BE + text.encode("utf-16-be")
    ),
    "utf-16, small end first, no mark": lambda text: text.encode("utf-16-le"),
    "utf-16, big end first, no mark": lambda text: text.encode("utf-16-be"),
    "utf-32 as a program writes it": lambda text: text.encode("utf-32"),
    "utf-32, big end first": lambda text: (
        codecs.BOM_UTF32_BE + text.encode("utf-32-be")
    ),
}


@pytest.mark.parametrize("before", ["", " ", _CYRILLIC, _CJK])
@pytest.mark.parametrize("encoding", sorted(_WIDE))
def test_a_wide_encoding_hides_no_form(encoding: str, before: str) -> None:
    """The lines above the value end in letters that are not ASCII: read with the bytes paired wrongly,
    such a line end is another character, and the value would be given another line."""
    for form, value in _ONE_EACH.items():
        text = f"{_CYRILLIC}\n" * 3 + "\n\n" + f"{_CJK}\n{before}{value}\n{_CJK}\n"
        content = _WIDE[encoding](text)
        assert value.encode() not in content, (
            "the control: the value is there in single bytes"
        )
        assert secrets_in(content) == (Finding(form, 7),), form


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1251"])
def test_an_encoding_of_single_bytes_hides_no_form(encoding: str) -> None:
    for form, value in _ONE_EACH.items():
        content = _page(f"{_CYRILLIC}{value}{_CYRILLIC}").encode(encoding)
        assert secrets_in(content) == (Finding(form, 7),), form


@pytest.mark.parametrize("junk", [b"\x89PNG\r\n\x1a\n\0\0", b"\x89PNG\r\n\x1a\n\0\0\0"])
@pytest.mark.parametrize("encoding", ["ascii", "utf-16-le", "utf-16-be"])
def test_a_value_inside_a_file_that_is_no_text_is_found(
    encoding: str, junk: bytes
) -> None:
    """At an even and at an odd position: `junk` has 10 bytes, or 11."""
    for form, value in _ONE_EACH.items():
        content = junk + value.encode(encoding) + b"\xff\xfe\0\x01"
        assert [found.form for found in secrets_in(content)] == [form]


def test_a_line_added_in_single_bytes_to_a_utf_16_file_is_read_too() -> None:
    first, second = _ONE_EACH["npm token"], _ONE_EACH["PyPI token"]
    content = f"a\n{first}\n".encode("utf-16") + f"{second}\n".encode()
    assert set(secrets_in(content)) >= {Finding("npm token", 2)}
    assert {found.form for found in secrets_in(content)} == {"npm token", "PyPI token"}


def test_a_content_of_any_bytes_is_judged_without_an_error() -> None:
    drawn = random.Random(6)
    for size in (0, 1, 2, 3, 5, 4096):
        assert secrets_in(drawn.randbytes(size)) == ()
    assert secrets_in(bytes(range(256)) * 16) == ()


# --- time -------------------------------------------------------------------------------------------

_MILLION = 1_000_000
# What is repeated for a line of a million characters, and what stands before it.
_LONG_LINES: Mapping[str, tuple[str, str]] = {
    **{
        f"the prefix {prefix}": (prefix, "")
        for prefix in (
            *(
                "ghp_",
                "glpat-",
                "xoxb-1",
                "npm_",
                "hf_",
                "pypi-AgE",
                "sk_live_",
                "AKIA",
            ),
            *("ASIA", "AIza", "GOCSPX-", "-----BEGIN ", "sk-", _FIELD),
        )
    },
    "the start of a fine-grained token": ("github" + "_pat_", ""),
    "the start of a JSON web token": ("eyJ", ""),
    "a JSON web token without its end": ("eyJaaaaaaaaa.aaaaaa", ""),
    "a private key block without its end": ("PRIVATE KEY ", "-----BEGIN "),
    "a field without its value": (" ", _FIELD),
    "a field with a colon and no value": (" ", _FIELD + ":"),
    "a name that is a key in its last character": ("-a", "sk" + "-a"),
    "one letter": ("a", ""),
    "line ends": ("\n", ""),
}


@pytest.mark.parametrize("name", sorted(_LONG_LINES))
def test_a_line_of_a_million_characters_takes_no_more_than_seconds(name: str) -> None:
    """Measured at a tenth of a second and less. A pattern that reads the rest of the line from every
    start needs minutes for the start of a JSON web token, so the limit is far from both."""
    unit, before = _LONG_LINES[name]
    content = (before + unit * (_MILLION // len(unit)) + "_").encode()
    start = time.perf_counter()
    secrets_in(content)
    assert time.perf_counter() - start < 10


def test_many_values_take_no_more_than_seconds() -> None:
    content = " ".join([*_ONE_EACH.values()] * 5000).encode()
    start = time.perf_counter()
    assert len(secrets_in(content)) == 16
    assert time.perf_counter() - start < 20


def test_the_two_patterns_tried_once_in_a_run_find_what_finditer_finds() -> None:
    """Short texts drawn from the pieces that decide such a match, one on each line."""
    pieces = {
        "JSON web token": ("eyJ", *("aB3_-aaaaa",) * 3, ".", ".", "a", " "),
        "GitHub fine-grained token": (
            *("github" + "_pat_", "_", "a" * 12, "a" * 24, "B", " ", "-", "7"),
        ),
    }
    drawn = random.Random(20261225)
    once = {form.name: form.pattern for form in FORMS if form.starts is not None}
    assert set(once) == set(pieces)
    for name, pattern in once.items():
        lines = ["".join(drawn.choices(pieces[name], k=9)) for _ in range(20_000)]
        expected = [
            Finding(name, number)
            for number, line in enumerate(lines, 1)
            if next(pattern.finditer(line), None) is not None
        ]
        print(f"{name}: {len(expected)} of {len(lines)} lines hold one")
        assert 100 < len(expected) < 19_000
        assert secrets_in("\n".join(lines).encode()) == tuple(expected)


# --- the names of files -----------------------------------------------------------------------------

# Each name on the list with files that it stands for.
_REFUSED: Mapping[str, tuple[str, ...]] = {
    ".env": (".env",),
    ".env.*": (".env.local", ".env.production", ".env.example.local", ".env.json"),
    "credentials.json": ("credentials.json",),
    "client_secret.json": ("client_secret.json",),
    "client_secrets.json": ("client_secrets.json",),
    "client_secret_*.json": ("client_secret_1234-abc.apps.example.test.json",),
    ".netrc": (".netrc",),
    "_netrc": ("_netrc",),
    ".pgpass": (".pgpass",),
    "pgpass.conf": ("pgpass.conf",),
    ".pypirc": (".pypirc",),
    "id_rsa": ("id_rsa",),
    "id_dsa": ("id_dsa",),
    "id_ecdsa": ("id_ecdsa",),
    "id_ed25519": ("id_ed25519",),
    "*.p12": ("signing.p12",),
    "*.pfx": ("signing.pfx",),
    "*.jks": ("upload.jks",),
    "*.keystore": ("release.keystore", ".keystore"),
}
_PASSES = (
    *(f".env.{ending}" for ending in ("example", "sample", "template", "dist")),
    *(".env.local.example", ".ENV.Example", ".environment", ".envrc", "env", "my.env"),
    *("site.crt", "site.pem", "site.key", ".npmrc", "id_rsa.pub", "id_ed25519.pub"),
    *(
        "credentials.example.json",
        "credentials.md",
        "client_secret.md",
        "p12",
        "a.p12.md",
    ),
    *(".env/settings.md", "id_rsa/README.md", "docs/card-limits.md", ""),
)


def test_the_table_of_this_file_holds_every_refused_name() -> None:
    assert set(_REFUSED) == set(REFUSED_NAMES)
    assert len(REFUSED_NAMES) == len(set(REFUSED_NAMES)) == 19
    assert EXAMPLE_ENDINGS == ("example", "sample", "template", "dist")
    assert all(name.isprintable() and name == name.lower() for name in REFUSED_NAMES)


@pytest.mark.parametrize("shape", sorted(_REFUSED))
def test_a_file_is_refused_for_its_name_in_any_folder_and_letter_case(
    shape: str,
) -> None:
    """team-progress-and-docs#TC-156, without git"""
    for name in _REFUSED[shape]:
        for path in (
            name,
            f"docs/{name}",
            f"a/.b/c d/{name}",
            name.upper(),
            f"X/{name.title()}",
        ):
            why = refused_name(path)
            assert why is not None and why.strip(), path
            assert "\n" not in why


@pytest.mark.parametrize("path", _PASSES)
def test_a_file_with_another_name_passes(path: str) -> None:
    """team-progress-and-docs#TC-157, without git"""
    assert refused_name(path) is None
    assert refused_name(f"docs/{path}") is None


# --- the twin in the session report's script -----------------------------------------------------------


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


def _differences(script: Path, name: str) -> list[str]:
    """Each pattern that only one of the two lists has, with the list that has it."""
    twin = cast("list[re.Pattern[str]]", _load(script, name).LEAK_PATTERNS)
    here = sorted((form.pattern.pattern, form.pattern.flags) for form in FORMS)
    there = sorted((pattern.pattern, pattern.flags) for pattern in twin)
    return [f"only here: {each}" for each in here if each not in there] + [
        f"only in the script: {each}" for each in there if each not in here
    ]


def test_the_forms_are_those_of_the_session_report(tmp_path: Path) -> None:
    """team-progress-and-docs#TC-61: equal as they are; in a copy of the script one form is changed,
    then one is taken out, and each time the comparison names it."""
    assert _differences(_EXTRACTOR, "extract_sessions_forms") == []
    source = _EXTRACTOR.read_text(encoding="utf-8")
    for number, (old, new, only) in enumerate(
        (
            ("npm_[A-Za-z0-9]{36,}", "npm_[A-Za-z0-9]{35,}", 2),
            ("    GITHUB_FINE_GRAINED_PAT_RE,\n", "", 1),
        )
    ):
        assert source.count(old) == 1, old
        copy = tmp_path / f"extract_sessions_{number}.py"
        copy.write_text(source.replace(old, new), encoding="utf-8")
        assert len(_differences(copy, copy.stem)) == only
