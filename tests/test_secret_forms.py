"""The forms and file names of the leak check: what is found, where, and what is no key.

The module is what stands between a key and a push, and nobody can switch it off, so it can be wrong in
two ways, and each case is fired at one of them:

- a key that is there passes: every form in every kind it documents, in every encoding, after the
  signs and escape sequences that text puts before a value, and in a file that is no text;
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
import io
import itertools
import json
import random
import re
import sys
import time
import uuid
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

from lemmi_ai_kit.leak_check import masked, masked_name
from lemmi_ai_kit.secret_forms import (
    EXAMPLE_ENDINGS,
    FORMS,
    KEY_TAIL,
    LIMITS,
    REFUSED_NAMES,
    Finding,
    SecretForm,
    _matches,  # pyright: ignore[reportPrivateUsage]
    _tried,  # pyright: ignore[reportPrivateUsage]
    _values,  # pyright: ignore[reportPrivateUsage]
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


def _in_groups(text: str) -> str:
    """`text` in groups of four with a hyphen between them, as a key to type in is shown."""
    return "-".join(text[at : at + 4] for at in range(0, len(text), 4))


def _segment(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


_JWT = ".".join(
    (_segment('{"alg":"RS256","typ":"JWT"}'), _segment('{"iss":"12345"}'), _run(60))
)
_FIELD = '"private' + '_key"'
# 32 bytes whose base64 text holds a `/` and a `+`, as the raw key of a curve has them.
_BYTES = bytes(range(3, 256, 8))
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

# For each form the kinds it documents. The first value of each form has the least length of a key.
_KINDS: Mapping[str, Mapping[str, str]] = {
    "GitHub token": {f"gh{kind}_": f"gh{kind}_" + _run(36) for kind in "pousr"},
    "GitHub fine-grained token": {
        "unbroken": "github" + "_pat_" + _run(36),
        "with an underscore": "github" + "_pat_" + _run(22) + "_" + _run(59),
    },
    "GitLab token": {
        **{f"gl{kind}": f"gl{kind}-" + _run(20, "Qz7-m_") for kind in _GITLAB},
        "glimt": "glimt" + "-" + _run(20, "q7z"),
        "glimt with letters only": "glimt" + "-" + _run(20, "qwz"),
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
    "AWS access key": {
        "least": "AKIA" + _run(12, "Q7Z2"),
        "as AWS gives it": "AKIA" + _run(16, "Q7Z2"),
    },
    "temporary AWS access key": {"ASIA": "ASIA" + _run(16, "Q7Z2")},
    "Google API key": {
        "AIza": "AIza" + _run(35),
        "with a hyphen and an underscore": "AIza" + _run(35, "Qz7-m_"),
    },
    "Google client secret": {"GOCSPX": "GOCSPX" + "-" + _run(24, "Qz7-m_")},
    "private key block": {
        kind or "plain": _PEM.format(kind)
        for kind in ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED ")
    },
    "JSON web token": {
        "least": "eyJ" + ".".join((_run(8), _run(6), _run(6))),
        "three segments": _JWT,
    },
    "key that begins with sk-": {
        "least": "sk" + "-" + _run(16),
        "plain": "sk" + "-" + _run(24),
        "of a project": "sk" + "-proj-" + _run(40),
        "of small letters and digits": "sk" + "-" + _run(32, "a7c3"),
    },
    "private_key field in JSON": {
        "least": f'{_FIELD}:"{_run(20)}"',
        "apart": f'{_FIELD} : "{_run(40)}"',
        "base64": f'{_FIELD}: "{base64.b64encode(_BYTES).decode()}"',
        "base64 for URLs": f'{_FIELD}: "{base64.urlsafe_b64encode(_BYTES).decode()}"',
        "base64 with each slash escaped": f'{_FIELD}: "'
        + base64.b64encode(_BYTES).decode().replace("/", "\\/")
        + '"',
        "base64 as .NET writes it": f'{_FIELD}: "'
        + base64.b64encode(_BYTES).decode().replace("+", "\\u002B")
        + '"',
        "hexadecimal": f'{_FIELD}: "{_BYTES.hex()}"',
        "a whole number": f'{_FIELD}: "{int.from_bytes(_BYTES, "big")}"',
        "words before it": f'{_FIELD}: "the key is {_run(20)}, keep it"',
    },
}
_EVERY_KIND = [(form, kind) for form, kinds in _KINDS.items() for kind in kinds]
_ONE_EACH = {form: next(iter(kinds.values())) for form, kinds in _KINDS.items()}
_NEW = (  # the forms of CH-10
    *("GitLab token", "Slack token", "npm token", "Hugging Face token"),
    *("PyPI token", "temporary AWS access key", "Google client secret"),
)
# The forms whose key is none right after a letter or digit. The other four stand anywhere.
_GUARDED = (
    *_NEW,
    *("GitHub token", "GitHub fine-grained token", "Stripe key", "AWS access key"),
    "key that begins with sk-",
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
    assert set(_GUARDED) < set(names) and len(set(_GUARDED)) == 12
    assert (
        len(_EVERY_KIND)
        == 5 + 2 + 17 + 11 + 1 + 2 + 1 + 5 + 2 + 1 + 2 + 1 + 5 + 2 + 4 + 9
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


# What a file with a private key is called, and its first and its last line. The first line alone is the
# form. The lines of SSH2 are those of OpenSSH's source (ssh-keygen.c), those of PuTTY stand in appendix
# C of its manual.
_KEY_FILES: Mapping[str, tuple[str, str]] = {
    **{
        name: (_PEM.format(name + " "), _PEM.format(name + " ").replace("BEGIN", "END"))
        for name in ("ED25519", "X25519", "SM2")
    },
    "PGP": (
        "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----",
        "-----END PGP " + "PRIVATE KEY BLOCK-----",
    ),
    "SSH2": (
        "---- BEGIN SSH2 ENCRYPTED " + "PRIVATE KEY ----",
        "---- END SSH2 ENCRYPTED " + "PRIVATE KEY ----",
    ),
    "SSH2, not encrypted": (
        "---- BEGIN SSH2 " + "PRIVATE KEY ----",
        "---- END SSH2 " + "PRIVATE KEY ----",
    ),
    **{
        f"PuTTY {version}": (
            f"PuTTY-User-Key-File{'-'}{version}: ssh-ed25519",
            f"Private-{last}: {'a7' * 20}",
        )
        for version, last in ((1, "Hash"), (2, "MAC"), (3, "MAC"))
    },
}


@pytest.mark.parametrize("name", sorted(_KEY_FILES))
def test_a_private_key_in_each_kind_of_key_file_is_found(name: str) -> None:
    first, _ = _KEY_FILES[name]
    for around in ("{}", "the value is {}, keep it", '  "key": "{}\\n",', "`{}`"):
        text = _page(around.replace("{}", first))
        assert secrets_in(text.encode()) == (Finding("private key block", 7),), around


@pytest.mark.parametrize(
    "name", ["SSH2", "SSH2, not encrypted", "PuTTY 1", "PuTTY 2", "PuTTY 3", "lines"]
)
def test_an_ssh2_or_putty_key_without_its_first_line_is_found(name: str) -> None:
    """A file can hold the lower part of a key alone: the END line of an SSH2 key, or the lines of a
    PuTTY file that head its private part and end it."""
    last = "Private-" + "Lines: 14" if name == "lines" else _KEY_FILES[name][1]
    for around in ("{}", '  "key": "...\\n{}\\n",', "`{}`"):
        text = _page(around.replace("{}", last))
        for content in (text.encode(), text.encode("utf-16")):
            assert secrets_in(content) == (Finding("private key block", 7),), around


@pytest.mark.parametrize(
    "text",
    [
        "the Private-Lines: <n> and Private-MAC: lines of a PuTTY file, and Private-Hash:",
        "X-" + "Private-Hash: " + "a7" * 20,
        "Non" + "Private-" + "Lines: 14",
        "Private-" + "MAC: " + "0" * 40,
        "---- END SSH2 PUBLIC KEY ----",
        "-----BEGIN PGP PUBLIC KEY BLOCK-----",
        "-----BEGIN PGP MESSAGE-----",
        "---- BEGIN SSH2 PUBLIC KEY ----",
        "a PuTTY-User-Key-File, or PuTTY-User-Key-File-<version>: <algorithm>",
        "a private key block, PRIVATE KEY BLOCK or -----BEGIN <kind> PRIVATE KEY-----",
    ],
)
def test_a_public_key_and_a_text_about_key_files_pass(text: str) -> None:
    assert secrets_in(_page(text).encode()) == ()


@pytest.mark.parametrize("line_end", ["\n", "\\n"], ids=["key file", "JSON"])
@pytest.mark.parametrize("name", sorted(_KEY_FILES))
def test_the_session_report_masks_a_key_file_from_its_first_to_its_last_line(
    name: str, line_end: str
) -> None:
    script = _load(_EXTRACTOR, "extract_sessions_key_files")
    leaks = cast("list[re.Pattern[str]]", script.LEAK_PATTERNS)
    redact = cast("Callable[[str], str]", script.redact)
    first, last = _KEY_FILES[name]
    text = f"see {line_end.join((first, _run(64), _run(20), last))}{line_end}the end"
    assert any(pattern.search(text) for pattern in leaks), "the control"
    assert redact(text) == f"see [REDACTED_PEM]{line_end}the end"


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


def test_two_values_of_different_forms_that_touch_are_two_findings() -> None:
    touching = _ONE_EACH["npm token"] + _ONE_EACH["private key block"]
    assert secrets_in(touching.encode()) == (
        Finding("npm token", 1),
        Finding("private key block", 1),
    )


def test_a_field_that_goes_on_over_lines_hides_no_other_value() -> None:
    npm = _ONE_EACH["npm token"]
    text = f'{_FIELD}: "not closed\n\n{npm}\n\n" and {npm}\n'
    assert secrets_in(text.encode()) == (
        Finding("npm token", 3),
        Finding("npm token", 5),
    )


# --- what is no key -------------------------------------------------------------------------------

_SLUG = "sk-learn-2-" + "migration-plan"
# Names that begin with `sk-`, without that beginning: of tasks and branches, of a kind of SSH key, of a
# voice, of classes on a web page, and of the variable that a placeholder names.
_AFTER_SK = (
    *("learn-2-migration-plan--close", "learn-v2-migration-plan"),
    *("learn-python3-upgrade", "learn-py312-upgrade", "learn_migration_plan"),
    *("ecdsa-sha2-nistp256", "SK-ViktoriaNeural", "toggleable__content"),
    *("cubeGridScaleDelay", "YOUR_OPENAI_API_KEY", "learn-migration-plan-"),
)
# What the field `private_key` holds in the place of a key.
_NO_KEYS = (
    *("<your token>", "<paste the private key of the service here>", "${PRIVATE_KEY}"),
    *("${PAYMENTS_PRODUCTION_PRIVATE_KEY_2026}", "REDACTED", "keys/site.pem"),
    *("config/keys/production/site.pem", "config\\/keys\\/production\\/site.pem"),
    *("keys/k8s/prod-eu1/site-a.pem", "C:\\\\keys\\\\production\\\\site.pem"),
    "The private key lies in the password store, never in this file.",
    "projects/online-shop/secrets/signing-key/versions/latest",
    # Without the signs around it, neither would be read as words.
    *("<32-byte-key-encoded-as-base64url>", "${PAYMENTS_PRODUCTION_ED25519_KEY}"),
)
_HARMLESS: Mapping[str, str] = {
    "slug": _SLUG,
    **{f"name sk + {name}": "sk" + "-" + name for name in _AFTER_SK},
    "key type of SSH": "sk" + "-ssh-ed25519-cert-v01",
    "key type of SSH with its domain": "sk" + "-ssh-ed25519-cert-v01@openssh.com",
    "words after glpat-": "glpat" + "-your-gitlab-access-token",
    "words after GOCSPX-": "GOCSPX" + "-your-google-client-secret",
    "placeholder of GitHub": "ghp" + "_" + "x" * 36,
    "placeholder of GitHub, fine-grained": "github" + "_pat_" + "X" * 60,
    "placeholder of GitLab": "glpat" + "-" + "x" * 20,
    "placeholder of Slack with a number": "xoxb" + "-" + "1" * 20,
    "placeholder of npm": "npm" + "_" + "0" * 36,
    "placeholder of Hugging Face": "hf" + "_oauth_" + "x" * 34,
    "placeholder of PyPI": "pypi" + "-AgE" + "x" * 90,
    "placeholder of Stripe": "sk" + "_live_" + "x" * 24,
    "placeholder of AWS": "AKIA" + "X" * 16,
    "placeholder of AWS, temporary": "ASIA" + "X" * 16,
    "placeholder of Google, API key": "AIzaSy" + "X" * 33,
    "placeholder of Google, client secret": "GOCSPX" + "-" + "x" * 28,
    "placeholder of sk-": "sk" + "-ant-api03-" + "x" * 40,
    "placeholder in the field": f'{_FIELD}: "{"x" * 40}"',
    "token's placeholder in the field": f'{_FIELD}: "ghp{"_" + "x" * 36}"',
    "example key of AWS": "AKIA" + "IOSFODNN7" + "EXAMPLE",
    "example key of AWS, temporary": "ASIA" + "IOSFODNN7" + "EXAMPLE",
    "country in capitals": "export/SLOV" + "AKIA20261225120000.csv",
    "longer text after AIza": "AIza" + _run(36),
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
    **{f"{value} in the field": f'{_FIELD}: "{value}"' for value in _NO_KEYS},
}


@pytest.mark.parametrize("name", sorted(_HARMLESS))
def test_a_harmless_text_passes(name: str) -> None:
    """team-progress-and-docs#TC-58, the first group, without the command"""
    text = _HARMLESS[name]
    assert secrets_in(_page(f"see {text} here").encode()) == ()
    assert secrets_in_name(text) == ()


@pytest.mark.parametrize("form", sorted(_ONE_EACH))
def test_a_placeholder_in_the_place_of_the_secret_passes(form: str) -> None:
    """A person who puts the `<your token>` of a refusal in the place of the whole value, or behind its
    beginning, is not refused again. The value of the field is what stands between its quotes."""
    value = _ONE_EACH[form]
    if form == "private_key field in JSON":
        texts = [f'{_FIELD}: "<your token>"', f'{_FIELD}:"<your token>"']
    else:
        (begun,) = (
            value[: len(each)]
            for each in next(x.letters for x in FORMS if x.name == form)
            if value.startswith(each)
        )
        texts = [f'"token": "{before}<your token>"' for before in ("", begun)]
    for text in texts:
        assert secrets_in(_page(text).encode()) == (), text


def test_a_value_of_the_field_is_a_key_only_with_20_of_its_characters_in_a_row() -> (
    None
):
    """Words with a sign between them are a path or a name, however long; with one part that is no word
    the whole run counts."""
    for run in (_run(19), _run(19, "/Q+7_z"), "0123456789abcdef012"):
        assert not _is_key(f'{_FIELD}: "{run}"')
        assert not _is_key(f'{_FIELD}: "{run} {run}.{run}"')
        assert _is_key(f'{_FIELD}: "{run}Q"')
        assert _is_key(f'{_FIELD}: "{run}.{run}Q.{run}"')
    path = "config/keys/production/"
    assert not _is_key(f'{_FIELD}: "{path}site.pem"')
    assert _is_key(f'{_FIELD}: "{path}{_run(20)}"')
    assert _is_key(f'{_FIELD}: "{path}{_run(20)}/site.pem"')
    # A slash is one of the 20, also as JSON may write it.
    for slash in ("/", "\\/"):
        assert _is_key(f'{_FIELD}: "{_run(10)}{slash}{_run(9)}"')
        assert not _is_key(f'{_FIELD}: "{_run(9)}{slash}{_run(9)}"')
    for signs in (
        "<32-byte-key-encoded-as-base64url>",
        "${PAYMENTS_PRODUCTION_ED25519_KEY}",
    ):
        assert _is_key(f'{_FIELD}: "{signs.strip("<>${}")}"'), "the control"
    # As .NET writes a plus. The six signs are one character, and other escapes are none.
    for sign, one in (
        ("\\u002B", True),
        ("\\u002b", True),
        ("\\n", False),
        ("\\u0430", False),
    ):
        assert _is_key(f'{_FIELD}: "{_run(10)}{sign}{_run(9)}"') == one, sign
        assert not _is_key(f'{_FIELD}: "{_run(9)}{sign}{_run(9)}"'), sign
    # A whole number is a word of a path only up to 19 digits.
    for around in ("{}", "vault/{}/key", "{}.pem"):
        assert not _is_key(f'{_FIELD}: "{around.format("1234567890123456789")}"'), (
            around
        )
        assert _is_key(f'{_FIELD}: "{around.format("1234567890" * 2)}"'), around
    for around in ("<{}", "{}>", "a <{}>", "<{}> a", "${{{}", "a ${{{}}}"):
        assert _is_key(f'{_FIELD}: "{around.format(_run(20))}"'), around


def test_a_name_and_the_same_beginning_with_a_key_after_it_are_told_apart() -> None:
    """team-progress-and-docs#TC-58, the second group, without the command"""
    sk = (Finding("key that begins with sk-", 7),)
    mixed = _run(24)
    assert len(_HARMLESS["long name that begins with pypi-"]) == 60
    for value in ("sk" + "-" + mixed, "sk-learn-2-" + mixed, _SLUG + "-" + mixed):
        assert secrets_in(_page(value).encode()) == sk
        assert secrets_in_name(value) == (sk[0].form,)


# The least value without its last character is not complete; the field needs its end, so there the value
# between the quotes is one shorter.
_CUT = {
    **{form: value[:-1] for form, value in _ONE_EACH.items()},
    "private_key field in JSON": f'{_FIELD}:"{_run(19)}"',
}


@pytest.mark.parametrize("form", sorted(_CUT))
def test_a_value_one_character_short_is_no_key_and_whole_it_is(form: str) -> None:
    whole = _ONE_EACH[form]
    assert len(whole) == len(_CUT[form]) + 1
    assert secrets_in(_CUT[form].encode()) == ()
    assert secrets_in(whole.encode()) == (Finding(form, 1),)


@pytest.mark.parametrize("form", _GUARDED)
def test_a_letter_or_digit_before_the_prefix_is_the_tail_of_a_word(form: str) -> None:
    value = _ONE_EACH[form]
    for before in ("x", "X", "7", "n", "t", "u003d", "\\x", "/m", " am"):
        assert secrets_in((before + value).encode()) == (), before
    for before in "_-=/.:\"'` \t(":
        assert secrets_in((before + value).encode()) == (Finding(form, 1),), before


# What a program writes for a line end, a tab, a sign or a colour. Each ends in a letter or digit.
_ESCAPES = (
    *("\\n", "\\r", "\\t", "\\b", "\\f", "\\u003d", "\\u003D", "\\u0447"),
    *("\x1b[0m", "\x1b[1;31m", "\x1b[m", "\\x1b[32m", "[;m"),
)


@pytest.mark.parametrize("form", sorted(_ONE_EACH))
def test_a_key_after_an_escape_sequence_or_a_colour_code_is_found(form: str) -> None:
    """As in a JSON file, in the text of a program and in a log with colours."""
    for before in _ESCAPES:
        text = f'{{"log": "the value:{before}{_ONE_EACH[form]}"}}'
        assert secrets_in(_page(text).encode()) == (Finding(form, 7),), before


@pytest.mark.parametrize("form", sorted(_ONE_EACH))
def test_a_key_after_a_sign_that_an_address_writes_with_a_percent_sign_is_found(
    form: str,
) -> None:
    """The control: a letter or digit that no such sign ends in is the tail of a word as before."""
    script = _load(_EXTRACTOR, "extract_sessions_percent")
    leaks = cast("list[re.Pattern[str]]", script.LEAK_PATTERNS)
    value = _ONE_EACH[form]
    for before in ("%3D", "%3d", "%22", "%2F"):
        text = f"https://example.test/a?b{before}{value}"
        assert secrets_in(_page(text).encode()) == (Finding(form, 7),), before
        assert any(pattern.search(text) for pattern in leaks), before
    for before in ("3D", "%D", "%G3D"):
        found = secrets_in(f"{before}{value}".encode())
        assert found == (() if form in _GUARDED else (Finding(form, 1),)), before


# How Markdown writes a `_`, how JSON writes that, as in a notebook, and JSON inside JSON.
_ESCAPED = pytest.mark.parametrize(
    "escaped", ["\\_", "\\\\_", "\\" * 4 + "_"], ids=["Markdown", "JSON", "JSON twice"]
)


@_ESCAPED
@pytest.mark.parametrize(
    ("form", "kind"), [each for each in _EVERY_KIND if "_" in _KINDS[each[0]][each[1]]]
)
def test_a_key_in_markdown_with_its_underscores_escaped_is_found(
    form: str, kind: str, escaped: str
) -> None:
    """The page shows the key as it is. No line that is printed shows it, a file's name with it too."""
    value = _KINDS[form][kind].replace("_", escaped)
    for encoding in ("utf-8", "utf-16"):
        found = secrets_in(_page(f"the value is {value}, keep it").encode(encoding))
        assert Finding(form, 7) in found and not _shows(found, value)
    assert form in secrets_in_name(f"docs/{value}.md")
    shown = masked(f"refused: docs/a\\_b/{value}.md:1")
    assert f"[{form}]" in shown and not _shows(shown, _KINDS[form][kind])
    assert not _shows(shown, value)


def test_a_key_in_the_markdown_of_a_notebook_is_found_on_its_line() -> None:
    value = "gh" + "p\\_" + _run(36)
    cell = {"cell_type": "markdown", "source": ["# Settings\n", f"It is {value}.\n"]}
    notebook = json.dumps({"cells": [cell], "nbformat": 4}, indent=1)
    (line,) = (at for at, text in enumerate(notebook.split("\n"), 1) if "It is" in text)
    assert secrets_in(notebook.encode()) == (Finding("GitHub token", line),)


@_ESCAPED
@pytest.mark.parametrize(
    "form",
    (
        "GitHub fine-grained token",
        "GitLab token",
        "Google client secret",
        "key that begins with sk-",
    ),
)
def test_no_tail_of_a_key_is_printed_that_is_long_enough_before_its_first_underscore(
    form: str, escaped: str
) -> None:
    """Read as it stands, such a key ends there."""
    start, tail = _ONE_EACH[form], _run(12, "Rk4t")
    google = _ONE_EACH["Google API key"]  # it shows only in the line as it stands
    before, value = f"docs/a{escaped}b/", escaped.join((start, tail, tail))
    shown = masked(f"{before}{value}.md, {google}{escaped}c, {start}")
    assert shown == f"{before}[{form}].md, [Google API key]{escaped}c, [{form}]"


def test_an_escaped_underscore_makes_no_key_of_a_harmless_text() -> None:
    script = "sk" + "-learn\\_2\\_migration\\_plan"
    for text in (
        script,
        "gh" + "p\\_" + "x" * 36,
        "npm\\_config\\_registry",
        "\\_" * 40,
        "C:\\_build\\sk" + "-learn\\_2\\_migration",
        "gh[pousr]\\_[A-Za-z0-9]{36,}",
        "$x\\_1 = \\text{hf\\_total}\\_{i}$",
        'He said \\"npm\\_token\\"',
    ):
        for written in (text, json.dumps(text), json.dumps(json.dumps(text))):
            assert secrets_in(_page(written).encode()) == (), written
            assert masked(written) == written
    # A key that ends before such an underscore is found in the text as it stands.
    google = _ONE_EACH["Google API key"]
    assert secrets_in(f"{google}\\_a".encode()) == (Finding("Google API key", 1),)


def test_a_windows_path_in_the_field_is_no_key_as_json_writes_it() -> None:
    """There a folder's name can begin with a `_`, and no Markdown has written the field's name."""
    key = _run(12) + "{}" + _run(12)
    for path in (
        "C:" + "\\certs\\_production-eu12026\\site.pem",
        "..\\agent7f3b2c1d9e\\_work\\1\\s\\site.pem",
        "certs\\_0f1e2d3c4b5a6978.key",
    ):
        text = json.dumps({"private" + "_key": path})
        assert secrets_in(text.encode()) == (), text
        assert masked(text) == text
        # The controls: a key under that name behind it, as it is and with a `\_`, and one whose field
        # Markdown has written.
        for field, sign in (
            (_FIELD, "_"),
            (_FIELD, "\\_"),
            (_FIELD.replace("_", "\\\\_"), "\\\\_"),
        ):
            after = f'{text}, {field}: "{key.format(sign)}"'
            assert {each.form for each in secrets_in(after.encode())} == {
                FORMS[-1].name
            }
            assert masked(after) == f"{text}, [{FORMS[-1].name}]"


_GOOGLE_WITH_ONE = "AIza" + _run(20) + "_" + _run(14)


def test_a_text_that_mixes_the_spellings_is_refused_for_all_that_one_backslash_shows() -> (
    None
):
    """Two values side by side, each `_` of them in a spelling of its own. Whatever is found with one
    backslash taken from each `\\_` alone is found, on its line, and no printed line shows it. The
    count is of the texts in which only that reading shows a value."""
    drawn = random.Random(20261227)
    values = [
        *(value for kinds in _KINDS.values() for value in kinds.values()),
        *(text for text in _HARMLESS.values() if "_" in text),
        # The two in which one character more, or another name of the field, makes a value none.
        *[f'{_FIELD}: "{_run(15)}_{_run(15)}_{_run(4)}"', _GOOGLE_WITH_ONE] * 20,
    ]
    spellings = ["_", *("\\" * count + "_" for count in (1, 1, 2, 2, 3, 4))]
    between = ["", " ", "_", "/", '"', ", ", "\n", "\\n", "a", "C:\\\\"]
    only_there = 0
    for _ in range(10_000):
        first, second = drawn.choices(values, k=2)
        parts = [first, drawn.choice(between), second, drawn.choice(between)]
        text = "".join(
            drawn.choice(spellings) if sign == "_" else sign for sign in "".join(parts)
        )
        whole = {*_values(text)}
        one_less = {*_values(text.replace("\\_", "_"))}
        found = {*secrets_in(text.encode())}
        assert whole | one_less <= found, text
        every_less = {*_values(re.sub(r"\\+_", "_", text))}
        only_there += not one_less <= whole | every_less
        for line in text.split("\n"):
            assert secrets_in(masked(line).encode()) == (), line
    print(f"{only_there} of 10000 texts show a value to that reading only")
    assert only_there > 20


def test_a_key_that_only_one_backslash_less_shows_is_masked_from_its_first_to_its_last_sign() -> (
    None
):
    before, value = "docs/a\\\\_b/", _GOOGLE_WITH_ONE.replace("_", "\\_")
    shown = masked(f"{before}{value}\\\\_c.md")
    assert shown == f"{before}[Google API key]\\\\_c.md"


def _hidden_form_by_form(line: str) -> str:
    """`line` with a NUL for each character that the mask hid while it knew no `\\\\_`: it looked for one
    form after the other in what was left, as it stands and without one backslash before each `_`."""
    before = ""
    while line != before:
        before = line
        for form in FORMS:
            kept = [at for at in range(len(line)) if not line.startswith("\\_", at)]
            spans = [match.span() for match in _matches(form, line)]
            for match in _matches(form, line.replace("\\_", "_")):
                spans.append((kept[match.start()], kept[match.end() - 1] + 1))
            for start, end in spans:
                line = line[:start] + "\0" * (end - start) + line[end:]
    return line


_A_MARK = re.compile(
    rf"\[(?:{'|'.join(re.escape(form.name) for form in FORMS)}|token)\]"
)


@pytest.mark.parametrize(
    "spelling", ["_", "\\_", "\\\\_"], ids=["plain", "Markdown", "JSON"]
)
def test_of_two_values_side_by_side_none_hides_the_head_of_the_other(
    spelling: str,
) -> None:
    """Taken out one after the other, the first took the `_eyJ` of a web token behind it along, and the
    rest of the token was printed."""
    a_field = f'{_FIELD}: "{_run(12)} {_run(20)}"'
    aws, token = _ONE_EACH["AWS access key"], _ONE_EACH["JSON web token"]
    sk, slack = "sk" + "-" + _run(20), _ONE_EACH["Slack token"]
    values = {
        **_ONE_EACH,
        "a query": f"?token={_run(9)}",
        "a field": a_field,
        # The second of the two shows only when the first is gone, and is looked for after it, or before.
        "two keys": aws + sk,
        "two keys, the other way": aws + slack,
    }
    for (first, one), (second, other) in itertools.permutations(values.items(), 2):
        name = f"docs/{one}_{other}.md".replace("_", spelling)
        hidden = _hidden_form_by_form(name)
        for shown in (masked(name), masked_name(name)):
            # Each piece between two marks stands in the name where nothing was hidden.
            pieces = ".+".join(map(re.escape, _A_MARK.split(shown)))
            assert re.fullmatch(pieces, hidden, re.DOTALL), (first, second)

    for form in ("GitLab token", "Google client secret"):
        assert masked_name(f"{_ONE_EACH[form]}{spelling}{token}.md") == f"[{form}].md"
    shown = masked_name(f"{aws}{sk}{spelling}{_run(4)}.md")
    assert shown == "[AWS access key][key that begins with sk-].md"
    # Two that begin at one place: the longest gives the name.
    assert masked_name(f"a?token={token}/b.md") == "a?token=[token]"
    # A field without its end goes on to the first `"` of the next one, but not over a key.
    google = f"{_ONE_EACH['Google client secret']}{spelling}"
    a_field = a_field.replace("_", spelling)
    shown = masked_name(f"{a_field[:-1]} {google}{a_field}.md")
    assert shown == "[private_key field in JSON].md"
    # And it hides that one until the query before it is taken out.
    shown = masked(f'?token={_run(9)}{_FIELD}: "{_run(9)} {a_field}')
    assert shown == f'?token=[token] "{_run(9)} [private_key field in JSON]'


# --- where a name ends and a key begins -------------------------------------------------------------


def _is_key(value: str) -> bool:
    found = secrets_in(value.encode())
    assert len(found) <= 1
    return bool(found)


def test_a_word_after_sk_has_at_most_20_letters_and_3_digits() -> None:
    """So a run of 24 letters and digits, the shortest key in use, is never a word."""
    letters = _run(21, "qwz")
    sk = "sk" + "-"
    assert not _is_key(sk + letters[:20] + "123")
    assert _is_key(sk + letters)
    assert _is_key(sk + letters[:16] + "1234")
    assert _is_key(sk + letters[:10] + "7" + letters[:10])


def test_one_key_type_of_ssh_passes_and_nothing_that_only_begins_like_it() -> None:
    key_type = "sk" + "-ssh-ed25519-cert-v01"
    assert not _is_key(key_type)
    for longer in ("x", "1", "-", "-" + _run(24)):
        assert _is_key(key_type + longer), longer
    assert _is_key(key_type[:-1] + "2")


def test_made_up_keys_of_each_usual_shape_are_found() -> None:
    """2,000 of each. Measured on a million of each: a few are taken for words, those that are UUIDs."""
    drawn = random.Random(20261225)
    small, mixed = "0123456789abcdef", "abcdefghijklmnopqrstuvwxyz0123456789"
    mixed += mixed[:26].upper()
    shapes: Mapping[str, Callable[[], str]] = {
        "24": lambda: "".join(drawn.choices(mixed, k=24)),
        "32": lambda: "".join(drawn.choices(mixed, k=32)),
        "48": lambda: "".join(drawn.choices(mixed, k=48)),
        "32 hex": lambda: "".join(drawn.choices(small, k=32)),
        "uuid": lambda: str(uuid.UUID(int=drawn.getrandbits(128), version=4)),
        "proj-": lambda: "proj-" + "".join(drawn.choices(mixed + "-_", k=48)),
        "ant-": lambda: "ant-api03-" + "".join(drawn.choices(mixed + "-_", k=95)),
        "or-v1-": lambda: "or-v1-" + "".join(drawn.choices(small, k=64)),
    }
    for shape, value in shapes.items():
        missed = sum(not _is_key("sk" + "-" + value()) for _ in range(2000))
        assert missed == 0, shape


def test_made_up_keys_in_the_field_are_found() -> None:
    """2,000 of each. Measured on three million of each: one is taken for a path, in base64 for URLs. Of
    keys with 16 bytes in that spelling one in about a thousand is."""
    drawn = random.Random(20261225)
    shapes: Mapping[str, Callable[[bytes], str]] = {
        "base64": lambda key: base64.b64encode(key).decode(),
        "base64 for URLs": lambda key: base64.urlsafe_b64encode(key).decode(),
        "escaped": lambda key: base64.b64encode(key).decode().replace("/", "\\/"),
        "as .NET writes it": lambda key: (
            base64.b64encode(key).decode().replace("+", "\\u002B")
        ),
        "hexadecimal": bytes.hex,
        "a whole number": lambda key: str(int.from_bytes(key, "big")),
    }
    for shape, written in shapes.items():
        values = (written(drawn.randbytes(32)) for _ in range(2000))
        assert not sum(not _is_key(f'{_FIELD}: "{value}"') for value in values), shape


def test_a_placeholder_is_one_repeated_character_to_the_end() -> None:
    """At least 12 of it, after at most 14 characters; and an example key of AWS has its exact length."""
    beginning = "sk" + "-" + _run(12)
    assert len(beginning) == 15
    assert not _is_key(beginning[:14] + "x" * 12)
    assert _is_key(beginning[:14] + "x" * 11)
    assert _is_key(beginning + "x" * 12)
    assert _is_key(beginning[:14] + "x" * 12 + "y")
    assert _is_key("AKIA" + _run(16, "Q7Z2") + "EXAMPLE")
    assert _is_key("AKIA" + _run(8, "Q7Z2") + "EXAMPLE")


# For each of `LIMITS` contents that hold a key and pass.
_ZIPPED = io.BytesIO()
with zipfile.ZipFile(_ZIPPED, "w", zipfile.ZIP_DEFLATED) as _archive:
    _archive.writestr("notes.md", _page(_ONE_EACH["npm token"]))
_MISSED: tuple[tuple[bytes, ...], ...] = (
    (("AGE-SECRET" + "-KEY-1" + _run(58, "QZ7W")).encode(),),
    ((_ONE_EACH["npm token"][:20] + "\n" + _ONE_EACH["npm token"][20:]).encode(),),
    (_ZIPPED.getvalue(), base64.b64encode(_ONE_EACH["npm token"].encode())),
    (
        ("payments" + _ONE_EACH["npm token"]).encode(),
        *(
            sign.encode(encoding) + _ONE_EACH["npm token"].encode()
            for sign, encoding in (
                ("\u30a2", "shift_jis"),
                ("\u4e04", "gbk"),
                ("\u4e59", "big5"),
            )
        ),
    ),
    (
        (_ONE_EACH["temporary AWS access key"] * 2).encode(),
        (_ONE_EACH["Google API key"] + "7").encode(),
        (_ONE_EACH["Google API key"] + "_").encode(),
    ),
    (_ONE_EACH["npm token"].encode("utf-32-le"),),
    tuple(
        text.encode()
        for text in (
            *("sk" + "-my-company-prod-master-key", "sk" + "-" + "1234567890" * 2),
            *(
                "glpat" + "-correct-horse-battery",
                "GOCSPX" + "-correct-horse-battery-pin",
            ),
            "npm" + "_" + _run(6) + "x" * 30,
        )
    ),
    tuple(
        f'{_FIELD}: "{value}"'.encode()
        for value in (
            *(f"<{_run(40)}>", f"${{PRIVATE_KEY:-{_run(40)}}}"),
            *("correct-horse-battery-staple", _run(19)),
            *(_BYTES.hex(sign) for sign in ":- "),
            *(_BYTES.hex(sign, 2) for sign in ":- "),
            _in_groups(base64.b32encode(_BYTES).decode().rstrip("=")),
            # As JSON writes a path of Windows.
            *(sign.join((_run(14), _run(15), _run(13))) for sign in ("\\\\_", "\\\\")),
        )
    ),
)


def test_each_limit_that_is_printed_is_true() -> None:
    assert len(LIMITS) == len(_MISSED) == 8
    for limit, contents in zip(LIMITS, _MISSED, strict=True):
        for content in contents:
            assert secrets_in(content) == (), limit
        assert limit.isprintable() and limit.endswith(".") and len(limit) < 200
        assert secrets_in(limit.encode()) == ()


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


def test_the_findings_of_two_encodings_are_in_the_order_of_the_lines() -> None:
    """The single bytes are searched first, and here their value stands below the other one."""
    above, below = _ONE_EACH["PyPI token"], _ONE_EACH["npm token"]
    content = f"{above}\n\n\n".encode("utf-16-le") + below.encode()
    assert secrets_in(content) == (Finding("PyPI token", 1), Finding("npm token", 4))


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
    **{
        f"{unit} again and again in the field": (unit, _FIELD + ': "')
        for unit in (
            *("a", "a/", "ab1-", "\\/", "\\", "<", "a ", "x1", "Qz7W"),
            *("7", "7/", "\\u002B", "\\u00", "a\\u002B"),
        )
    },
    "one letter": ("a", ""),
    "line ends": ("\n", ""),
}


@pytest.mark.parametrize("name", sorted(_LONG_LINES))
def test_a_line_of_a_million_characters_takes_no_more_than_seconds(name: str) -> None:
    """Measured at a tenth of a second and less. A pattern that reads the rest of the line from every
    start needs minutes for the start of a JSON web token, so the limit is far from both."""
    unit, before = _LONG_LINES[name]
    content = (before + unit * (_MILLION // len(unit)) + "_").encode()
    if before.endswith('"'):
        content += b'."'  # the field is complete, so what it holds is read to its end
    start = time.perf_counter()
    secrets_in(content)
    assert time.perf_counter() - start < 10


@pytest.mark.parametrize(
    ("before", "unit"),
    [
        ("", "---- BEGIN SSH2 "),
        ("---- BEGIN SSH2 ", "PRIVATE KEY "),
        ("-----BEGIN ", "7"),
        ("", "PuTTY-User-Key-File-"),
        ("PuTTY-User-Key-File-", "7"),
        ("", "---- END SSH2 "),
        ("---- END SSH2 ", "PRIVATE KEY "),
        ("", "Private-" + "Lines:"),
        ("Private-" + "MAC:", " "),
        ("", "gh" + "p\\_"),
        ("", "gh" + "p\\\\_"),
        ("\\_", "\\"),
        ("", "%3Dsk-"),
    ],
)
def test_a_long_line_of_a_beginning_takes_no_more_than_seconds(
    before: str, unit: str
) -> None:
    content = (before + unit * (_MILLION // len(unit))).encode()
    start = time.perf_counter()
    assert secrets_in(content) == ()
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
            *("github" + "_pat_", "_", "ab" * 6, "ab" * 12, "B", " ", "-", "7"),
        ),
    }
    drawn = random.Random(20261225)
    once = {form.name: form.pattern for form in FORMS if form.run is not None}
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


# --- the letters that are searched first -------------------------------------------------------------


def _other_beginning(form: SecretForm) -> str | None:
    """How a text can begin that the pattern of `form` matches, but with none of its letters; None when
    there is no such text.

    The parsed pattern is walked, one character at a time, until each way through it has begun with some
    of the letters. What only looks around is passed over: it leaves texts out and adds none. A part
    that is not known here counts as another beginning, so the answer None is always a proof."""
    parse = cast("Callable[[str], Any]", importlib.import_module("re._parser").parse)
    assert form.pattern.flags == re.UNICODE, "letter case and the like are not walked"
    ways: list[tuple[str, list[Any]]] = [("", list(parse(form.pattern.pattern)))]
    while ways:
        begun, parts = ways.pop()
        if begun.startswith(form.letters):
            continue
        if not parts or not any(each.startswith(begun) for each in form.letters):
            return begun
        (kind, what), *rest = parts
        match repr(kind):
            case "LITERAL":
                ways.append((begun + chr(what), rest))
            case "IN" if {repr(each) for each, _ in what} <= {"LITERAL", "RANGE"}:
                for each, sign in what:
                    first, last = sign if repr(each) == "RANGE" else (sign, sign)
                    ways += [(begun + chr(c), rest) for c in range(first, last + 1)]
            case "BRANCH":
                ways += [(begun, [*each, *rest]) for each in what[1]]
            case "SUBPATTERN":
                ways.append((begun, [*what[3], *rest]))
            case "MAX_REPEAT":
                least, most, each = what
                if least == 0:
                    ways.append((begun, rest))
                if most > 0:
                    again = (kind, (max(least - 1, 0), most - 1, each))
                    ways.append((begun, [*each, again, *rest]))
            case "AT" | "ASSERT" | "ASSERT_NOT":
                ways.append((begun, rest))
            case _:
                return begun + "?"
    return None


@pytest.mark.parametrize("form", (*FORMS, KEY_TAIL), ids=lambda form: form.name)
def test_every_text_that_a_pattern_matches_begins_with_the_letters_of_its_form(
    form: SecretForm,
) -> None:
    """Only where the letters stand is the pattern tried, so a pattern that grew past them would miss
    keys without a word. The controls are such patterns: one more kind, and one more character that can
    stand before."""
    assert form.letters and all(len(each) >= 2 for each in form.letters)
    assert _other_beginning(form) is None
    text = form.pattern.pattern
    for grown, beginning in ((f"(?:{text})|#key", "#"), (f"#?(?:{text})", "#")):
        assert _other_beginning(replace(form, pattern=re.compile(grown))) == beginning


def test_a_form_with_the_wrong_letters_is_blind_and_the_proof_says_so() -> None:
    """The control in full: a kind is added to the pattern of Slack and forgotten in its letters."""
    slack = next(form for form in FORMS if form.name == "Slack token")
    text = slack.pattern.pattern
    assert text.count("|xwfp)") == 1
    planted = replace(slack, pattern=re.compile(text.replace("|xwfp)", "|xwfp|xnew)")))
    value = "xnew" + "-1" + _run(16)
    assert planted.pattern.search(value) and not list(_tried(planted, value))
    assert _other_beginning(planted) == "xn"
    whole = replace(planted, letters=(*slack.letters, "xnew-"))
    assert list(_tried(whole, value)) and _other_beginning(whole) is None


@pytest.mark.parametrize("form", FORMS, ids=lambda form: form.name)
def test_the_letters_first_find_what_the_pattern_finds_alone(form: SecretForm) -> None:
    """The same places as `finditer`, in texts drawn from values of the form, its letters and what can
    stand around them. Many values hold a second beginning: the search goes on after the whole value."""
    values = list(_KINDS[form.name].values())
    pieces = (*values * 2, *(value[:-1] for value in values), *form.letters * 3)
    pieces += (
        " ",
        "\n",
        "-",
        "_",
        ".",
        "x",
        "7",
        '"',
        ":",
        "\\n",
        "\xe9",
        "." + _run(6),
    )
    drawn = random.Random(form.name)
    several = 0
    for _ in range(3000):
        text = "".join(drawn.choices(pieces, k=drawn.randrange(1, 9)))
        expected = [match.span() for match in form.pattern.finditer(text)]
        assert [match.span() for match in _tried(form, text)] == expected
        several += len(expected) > 1
    assert several > 20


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
    ".git-credentials": (".git-credentials",),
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
    assert len(REFUSED_NAMES) == len(set(REFUSED_NAMES)) == 20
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


@pytest.mark.parametrize("before", ["", *_ESCAPES])
@pytest.mark.parametrize("form", sorted(_ONE_EACH))
def test_the_session_report_masks_what_its_leak_list_finds(
    form: str, before: str
) -> None:
    """Its masking list holds most forms a third time, so a copy that asks for one character more would
    let a key through. The masking wants a private key whole, with its end."""
    script = _load(_EXTRACTOR, "extract_sessions_masking")
    leaks = cast("list[re.Pattern[str]]", script.LEAK_PATTERNS)
    redact = cast("Callable[[str], str]", script.redact)
    value = _ONE_EACH[form]
    if form == "private key block":
        value += f"\n{_run(64)}\n" + value.replace("BEGIN", "END")
    text = f"see {before}{value} here"
    assert any(pattern.search(text) for pattern in leaks), "the control"
    masked = redact(text)
    assert not any(pattern.search(masked) for pattern in leaks)
    assert not _shows(masked, value)


def test_the_session_report_masks_an_aws_key_after_a_letter_too() -> None:
    """There masking too much harms nobody. Its leak list keeps the guard, as the control shows."""
    script = _load(_EXTRACTOR, "extract_sessions_aws")
    leaks = cast("list[re.Pattern[str]]", script.LEAK_PATTERNS)
    redact = cast("Callable[[str], str]", script.redact)
    for value in _KINDS["AWS access key"].values():
        for before in "xZ7":
            text = f"see {before}{value} here"
            assert not any(pattern.search(text) for pattern in leaks)
            assert redact(text) == f"see {before}[REDACTED_AWS_KEY] here"
