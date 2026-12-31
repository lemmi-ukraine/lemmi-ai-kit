"""The keys and tokens whose form is known, and the names of files that must never be pushed.

`secrets_in` says which of the forms a content holds, and on which line. `secrets_in_name` does so for
one name, such as a branch's. `refused_name` says why a file is refused for its name alone. This module
opens nothing and runs nothing: it judges the bytes and names it is given. Four rules hold:

1. **A value is never given back.** A finding is the name of a form and a line, so no message, `repr`
   or error made from it can show a value or a part of one.
2. **The patterns are those of the session report's script**, `LEAK_PATTERNS` in `extract_sessions.py`.
   That script runs alone and cannot import this module, so there are two copies, and
   tests/test_secret_forms.py compares them. Not taken over is what the script masks by the words
   around it: a value after `Bearer`, and one after a name with KEY, TOKEN, SECRET or PASSWORD in it and
   a `=` or `:`. Such a value can be a key, but its form is not known. Nor are home folders and long
   hexadecimal texts, which are masked too. Both read a `_` with backslashes before it as a plain one as
   well, see `further_readings`. One pattern is here only, `KEY_TAIL`.
3. **The time grows with the length of the content, whatever it holds.** Two patterns would not keep
   to that by themselves: see `SecretForm.run`.
4. **A content is searched whatever its encoding, and also when it is no text.** See `secrets_in`.

What is not found of these stands in `LIMITS`. So a caller prints the names of `FORMS`,
`REFUSED_NAMES` and `LIMITS`, and that nothing else is looked for.
"""

from __future__ import annotations

import codecs
import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from fnmatch import fnmatchcase


@dataclass(frozen=True)
class SecretForm:
    """One kind of key or token: the name to print, and the pattern of its text.

    `letters` are what every text that the pattern matches begins with, one of them. They are searched
    first and the pattern is tried only there, which takes about a thirtieth of the time.
    tests/test_secret_forms.py proves for each form that no match can begin otherwise.

    `harmless` is what fits the pattern and is no key; for every form a placeholder is none either, see
    `_PLACEHOLDER`.

    `run` is for a pattern that reads a whole run of characters before it can fail: that run, from the
    place where the pattern is tried. When such a pattern fails, it fails from each later place in the
    same run too, so it is tried once in a run. Tried at every place, one line of a million characters
    would take minutes."""

    name: str
    pattern: re.Pattern[str]
    letters: tuple[str, ...]
    harmless: re.Pattern[str] | None = None
    run: re.Pattern[str] | None = None


# What is not found, for a caller to print, one sentence on a line. None of them holds a value.
LIMITS: tuple[str, ...] = (
    "A key of a form that is not in the list is not found.",
    "A key that is split over two lines is not found.",
    "A key in a compressed file (an archive, an office document) or in base64 is not found.",
    "Most keys right after another letter or digit are not found, as in a column of a database file or"
    " after a double-byte character of Shift-JIS, GBK or Big5.",
    "A Google API key or a temporary AWS key is not found when more characters of its kind follow it"
    " directly, such as those of a second key.",
    "A key in a UTF-32 text without a byte order mark is not found.",
    "These pass on purpose: words or numbers after sk-, small words after glpat- or GOCSPX-, and a"
    " value that ends in 12 equal characters.",
    "In a private_key field these pass too: a value in <...> or ${...}, most paths, a short value, and"
    " a key in short groups with a colon, a hyphen, a space or backslashes between them, as in hex.",
)

# What stands before most prefixes. After a letter or digit the prefix is as a rule the tail of a word,
# so no key begins there. The four exceptions are texts that end in a letter or digit and stand right
# before a value: a written escape sequence such as `\n`, one such as `\u003d`, a sign in an address such
# as `%3D`, and a colour code of a terminal, which ends in `m`.
_START = (
    r"(?:(?<![A-Za-z0-9])|(?<=\\[nrtbf])|(?<=\\u[0-9A-Fa-f]{4})|(?<=%[0-9A-Fa-f]{2})"
    r"|(?<=[0-9;\[]m))"
)
# A value that is, after at most 14 characters, one repeated character to its end, at least 12 times.
_PLACEHOLDER = re.compile(r"(?s).{0,14}?(.)\1{11,}+")
# The example keys in the pages of AWS (the IAM user guide, the STS API reference) end so.
_AWS_EXAMPLE = re.compile(r"A[KS]IA[A-Z0-9]{9}EXAMPLE")
# A word of a name: at most 20 letters, small, in capitals, with one capital at the start or in camel
# case, and up to 3 digits after them; or a whole number. So a run of 24 letters and digits, the
# shortest `sk-` key in use, is a word only when it holds nothing but digits. Of a million made-up keys
# of each usual shape a few read as such words, those that are UUIDs.
_WORD = (
    r"(?:(?=[A-Za-z]{1,20}(?![A-Za-z]))(?:[A-Z]?[a-z]++(?:[A-Z][a-z]++)*+|[A-Z]++)"
    r"[0-9]{0,3}+(?![0-9])|[0-9]++)"
)
# What the field `private_key` can hold and is no key: a value in `<...>` or `${...}`, and one without
# 20 characters of base64 or hexadecimal in a row, as a sentence is. The same signs write a path, so a
# run of words, or of parts with at most 5 letters and digits such as `k8s`, with `/`, `-` or `_`
# between them does not count, however long it is; a whole number is a word here only up to 19 digits,
# since a key can be written as one. JSON may write a `/` as `\/` and any character as `\u00` and two
# digits, as some programs do a `+`: that is one character. Of a million made-up keys of 32 bytes in
# base64 for URLs about one reads as such a path, and of those in the other spellings none.
_ESCAPED = r"/|u00[0-9A-Fa-f]{2}"
_KEY_SIGN = rf"(?:[A-Za-z0-9+/_-]|\\(?:{_ESCAPED}))"
_PART = rf"(?:(?![0-9]{{20}}){_WORD}|[A-Za-z0-9]{{1,5}})(?![A-Za-z0-9])"
_GAP = r"(?:[-_/]|\\/)"
_PATH = rf"{_GAP}*+{_PART}(?:{_GAP}++{_PART})*+{_GAP}*+(?!{_KEY_SIGN})"
_NO_KEY = (
    r"(?:<[^<>\"]*>|\$\{[^{}\"]*\}"
    rf"|(?:[^\"\\A-Za-z0-9+/_-]++|\\(?!{_ESCAPED})|{_PATH}|{_KEY_SIGN}{{1,19}}+(?!{_KEY_SIGN}))*+)"
)

# The more exact a name is, the earlier its form stands: a value that two forms match gets the first
# name.
#
# Where a comment says "read on", that page was read on 2026-12-25. GitHub's list of the secrets it
# scans for (docs.github.com, "Supported secret scanning patterns") names each of those seven kinds
# too, but gives no prefix and no length.
FORMS: tuple[SecretForm, ...] = (
    SecretForm(
        "GitHub token",
        re.compile(_START + r"gh[pousr]_[A-Za-z0-9]{36,}"),
        letters=("ghp_", "gho_", "ghu_", "ghs_", "ghr_"),
    ),
    SecretForm(
        "GitHub fine-grained token",
        re.compile(_START + r"github_pat_(?=[A-Za-z0-9_]*[A-Z])[A-Za-z0-9_]{36,}"),
        letters=("github_pat_",),
        run=re.compile(_START + r"github_pat_[A-Za-z0-9_]*"),
    ),
    # Read on docs.gitlab.com/security/tokens, "Token prefixes": every prefix it lists but
    # `_gitlab_session=`, the cookie of a signed-in browser. The least length is that of GitLab's own
    # rules for secret detection (on gitlab.com, the project secret-detection-rules). `glimt` is a word
    # in some languages, so its value holds no hyphen, as in those rules. After the other prefixes small
    # words with single hyphens are a placeholder. A prefix that an administrator chose is not known
    # here.
    SecretForm(
        "GitLab token",
        re.compile(
            _START + r"gl(?:(?:pat|oas|dt|rtr?|cbt|jsrt|ptt|ft|agent|wt|soat|ffct|hcat)"
            r"-[A-Za-z0-9_\-]{20,}|imt-[a-z0-9]{20,})"
        ),
        letters=("gl",),
        harmless=re.compile(r"gl(?!imt)[a-z]++(?:-[a-z]++)++"),
    ),
    # Read on docs.slack.dev, "Tokens" and "Using token rotation": xoxb, xoxp, xoxe, xapp and xwfp;
    # xoxa, xoxc, xoxr and xoxs are kinds that those pages do not name. In each example a number
    # follows the prefix, which a placeholder such as `xoxb-your-bot-token` has not, and the shortest
    # has 18 characters after the prefix.
    SecretForm(
        "Slack token",
        re.compile(_START + r"(?:xox[abceprs]|xapp|xwfp)-[0-9][A-Za-z0-9\-]{16,}"),
        letters=("xox", "xapp-", "xwfp-"),
    ),
    # Read on github.blog, "Announcing npm's new access token format": `npm`, an underscore, and then
    # as in a GitHub token letters and digits, the last six a checksum.
    SecretForm(
        "npm token",
        re.compile(_START + r"npm_[A-Za-z0-9]{36,}"),
        letters=("npm_",),
    ),
    # Read on huggingface.co/docs/hub/security-tokens: `hf_` and `hf_oauth_`. No page gives a length;
    # 34 characters are usual, and a snake_case name has no run of 30.
    SecretForm(
        "Hugging Face token",
        re.compile(_START + r"hf_(?:oauth_)?[A-Za-z0-9]{30,}"),
        letters=("hf_",),
    ),
    # Read on docs.pypi.org/api/secrets: `pypi-` and at least 85 characters, a macaroon in base64.
    # PyPI's source (pypi/warehouse, macaroons/services.py) writes version 2 of that format, which
    # begins with `AgE`; a long name that begins with `pypi-` does not.
    SecretForm(
        "PyPI token",
        re.compile(_START + r"pypi-AgE[A-Za-z0-9_\-]{82,}"),
        letters=("pypi-AgE",),
    ),
    SecretForm(
        "Stripe key",
        re.compile(_START + r"(?:[sr]k_(?:test|live)|whsec)_[A-Za-z0-9]{16,}"),
        letters=("sk_", "rk_", "whsec_"),
    ),
    SecretForm(
        "AWS access key",
        re.compile(_START + r"AKIA[A-Z0-9]{12,}"),
        letters=("AKIA",),
        harmless=_AWS_EXAMPLE,
    ),
    # Read in the IAM user guide (docs.aws.amazon.com), "Understanding unique ID prefixes": `ASIA`. The
    # guide's examples have 16 characters after it. Exactly 16, else a word in capitals would be a key.
    SecretForm(
        "temporary AWS access key",
        re.compile(_START + r"ASIA[A-Z0-9]{16}(?![A-Za-z0-9])"),
        letters=("ASIA",),
        harmless=_AWS_EXAMPLE,
    ),
    # Read on docs.cloud.google.com/docs/authentication/api-keys: the example has 35 characters after
    # `AIza`, and the scanner gitleaks asks for the same number (github.com/gitleaks/gitleaks,
    # config/gitleaks.toml, `gcp-api-key`). Exactly 35, because the base64 text of a picture holds
    # `AIza` by chance. The session report's masking takes 20 and more: masking too much harms nobody.
    SecretForm(
        "Google API key",
        re.compile(r"AIza[A-Za-z0-9_\-]{35}(?![A-Za-z0-9_\-])"),
        letters=("AIza",),
    ),
    # Read on codelabs.developers.google.com/generate_creatives_google_ads: `GOCSPX-` and a made-up
    # value of 26 characters. No page of Google gives a length; 28 are usual. Small words with single
    # hyphens are a placeholder.
    SecretForm(
        "Google client secret",
        re.compile(_START + r"GOCSPX-[A-Za-z0-9_\-]{24,}"),
        letters=("GOCSPX-",),
        harmless=re.compile(r"GOCSPX(?:-[a-z]++)++"),
    ),
    # The first line of a file with a private key. The name of a kind can hold a digit (ED25519), and in
    # PGP `BLOCK` follows. SSH2 has four hyphens and a space, as in OpenSSH's source (ssh-keygen.c), and
    # PuTTY a line of its own (its manual, appendix C, "PPK file format").
    SecretForm(
        "private key block",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
            r"|---- BEGIN SSH2 [A-Z0-9 ]*PRIVATE KEY ----"
            r"|PuTTY-User-Key-File-[0-9]+:"
        ),
        letters=("-----BEGIN ", "---- BEGIN SSH2 ", "PuTTY-User-Key-File-"),
    ),
    SecretForm(
        "JSON web token",
        re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}"),
        letters=("eyJ",),
        run=re.compile(r"eyJ[A-Za-z0-9_\-]*"),
    ),
    # Words and whole numbers with hyphens or underscores between them are a name, such as that of a
    # task about `sk-learn`. So is one key type of SSH, that of a certificate for a security key, whose
    # five digits no word has.
    SecretForm(
        "key that begins with sk-",
        re.compile(_START + r"sk-[A-Za-z0-9_\-]{16,}"),
        letters=("sk-",),
        harmless=re.compile(
            rf"sk-(?:ssh-ed25519-cert-v01|{_WORD}(?:[-_]++{_WORD})*+[-_]*+)"
        ),
    ),
    # Last, because it knows a value only by the name of its field.
    SecretForm(
        "private_key field in JSON",
        re.compile(r'"private_key"\s*:\s*"[^"\]]{8,}"'),
        letters=('"private_key"',),
        # `_NO_KEY`, and the placeholder of the other forms, inside the quotes.
        harmless=re.compile(
            rf'"private_key"\s*:\s*"(?:{_NO_KEY}|[^"]{{0,14}}?([^"])\1{{11,}}+)"'
        ),
    ),
)
# A key file that has lost its first line: the END line of an SSH2 key, and the lines of a PuTTY key
# file that head its private part and end it, each with its number or code (PuTTY's manual, appendix
# C). Behind a `-` or `_` the word is part of another name, as in an HTTP header `X-Private-Hash`.
# It is searched beside `FORMS` under the name of their key block and is not one of them: those are
# the session report's too, whose script masks a key file from its first line to its last.
KEY_TAIL = SecretForm(
    "private key block",
    re.compile(
        r"---- END SSH2 [A-Z0-9 ]*PRIVATE KEY ----|" + _START + r"(?<![-_])Private-"
        r"(?:Lines:[ \t]*[0-9]+|(?:MAC|Hash):[ \t]*[0-9A-Fa-f]{16,})"
    ),
    letters=("---- END SSH2 ", "Private-"),
)
# What a content is searched for.
_SEARCHED: tuple[SecretForm, ...] = (*FORMS, KEY_TAIL)
# What stands on the last line of a key block. The first line is the same in every key of a kind, so
# whoever asks whether two blocks are one key compares them down to here (`Finding.lines`).
_BLOCK_END = re.compile(
    r"-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|---- END SSH2 [A-Z0-9 ]*PRIVATE KEY ----"
    r"|Private-(?:MAC|Hash):"
)
# How many lines belong to half a block: below a first line that no last one follows, and above a last
# line that no first one precedes. Two keys differ within them, whatever heads their text. Not the whole
# rest of the file: a test or a page about keys names a first line alone, and then no later change to it
# could be told from a new key.
_NEAR = 10
_NEXT_LINES = re.compile(rf"[^\n]*(?:\n[^\n]*){{0,{_NEAR}}}")
# What a program can add to lines, or take away, when it saves a file: the mark of an encoding before the
# first one, three characters where UTF-8 is read byte by byte, and a `\r` behind each.
_SAVED_WITH = re.compile(r"\A(?:\ufeff|\xef\xbb\xbf)|\r+(?=\n|\Z)")

# Every backslash before a `_`. A match begins only at the first of them: tried from each, a long run
# would take minutes. The pattern looks behind that one only after it, which is several times as fast.
_EVERY_BACKSLASH_RE = re.compile(r"\\(?<!\\\\)\\*(?=_)")
# The last backslash before a `_`, and a `_` with only one.
_LAST_BACKSLASH_RE = re.compile(r"\\(?=_)")
_ONE_BACKSLASH_RE = re.compile(r"\\(?<!\\\\)_")
# The name of the field `private_key`, written plain, before a value with a `\\_`.
_PLAIN_FIELD_RE = re.compile(r'"private_key"(?=\s*:\s*"[^"]*\\\\_)')

# A file whose name ends in one of these after a dot, such as `.env.example`, is an example without
# secrets.
EXAMPLE_ENDINGS = ("example", "sample", "template", "dist")
_SETTINGS = "a file of this name holds settings, often with passwords and keys"
_CONSOLE = "a cloud console hands out keys in a file of this name"
_LOGIN = "a program keeps logins and passwords in a file of this name"
_SSH = "a private SSH key has this name"
_STORE = "a file with this ending is a store of private keys"
# Each refused name, in small letters, with the reason; `*` stands for any text. A key or certificate
# in text form (`pem`, `crt`, `key`) and the settings file of npm are often public, so there the
# content decides.
_NAMES: tuple[tuple[str, str], ...] = (
    (".env", _SETTINGS),
    (".env.*", _SETTINGS),
    ("credentials.json", _CONSOLE),
    ("client_secret.json", _CONSOLE),
    ("client_secrets.json", _CONSOLE),
    ("client_secret_*.json", _CONSOLE),
    (".netrc", _LOGIN),
    ("_netrc", _LOGIN),
    (".pgpass", _LOGIN),
    ("pgpass.conf", _LOGIN),
    (".pypirc", _LOGIN),
    (".git-credentials", _LOGIN),
    ("id_rsa", _SSH),
    ("id_dsa", _SSH),
    ("id_ecdsa", _SSH),
    ("id_ed25519", _SSH),
    ("*.p12", _STORE),
    ("*.pfx", _STORE),
    ("*.jks", _STORE),
    ("*.keystore", _STORE),
)
REFUSED_NAMES: tuple[str, ...] = tuple(name for name, _ in _NAMES)


@dataclass(frozen=True)
class Finding:
    """A key or token that a content holds: the name of its form, and its line, counted from 1.

    `lines` is a number for the lines that it takes, those of a key block down to its last one. The same
    lines give the same number, so a caller can tell a key that an older version of a file held from a
    new one, and is given neither. Python salts the number anew in each run, and it is no part of what
    makes two findings equal."""

    form: str
    line: int
    lines: int = field(default=0, compare=False, repr=False)


class Lines:
    """The lines of `text`, for places in it that are asked for in their order."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._line, self._at = 1, 0
        # The start, the end and the number of the last line asked for: one line can hold many values.
        self._known = (0, -1, 0)

    def number(self, at: int) -> int:
        """The number of the line that holds the place `at`, counted from 1."""
        self._line += self._text.count("\n", self._at, at)
        self._at = at
        return self._line

    def same(self, start: int, end: int) -> int:
        """What `Finding.lines` holds for the lines from the place `start` to the place `end`. How their file
        was saved makes them no other lines (`_SAVED_WITH`)."""
        first, last, same = self._known
        if not first <= start <= end <= last:
            first = self._text.rfind("\n", 0, start) + 1
            last = self._text.find("\n", end)
            lines = self._text[first : last if last >= 0 else None]
            same = hash(_SAVED_WITH.sub("", lines))
            if "\n" not in lines:
                self._known = (first, first + len(lines), same)
        return same


def refused_name(path: str) -> str | None:
    """Why the file at `path` is refused for its name, or None. Only the last part of the path is
    judged, whatever folder it is in, and letter case makes no difference."""
    name = path.rpartition("/")[2].lower()
    if name.rpartition(".")[2] in EXAMPLE_ENDINGS:
        return None
    return next((why for shape, why in _NAMES if fnmatchcase(name, shape)), None)


def secrets_in_name(name: str) -> tuple[str, ...]:
    """The name of each form that `name` holds, such as the name of a branch."""
    return tuple(dict.fromkeys(finding.form for finding in _findings(name)))


def secrets_in(content: bytes) -> tuple[Finding, ...]:
    """The keys that `content` holds, each with its form and line, in the order of the lines. Two values
    of one form on one line are one finding. A line ends at a line feed, so a file with only carriage
    returns has one line."""
    return tuple(dict.fromkeys(each_secret_in(content)))


def each_secret_in(content: bytes) -> list[Finding]:
    """`secrets_in`, with each of the values that are one finding there: of two that begin on one line, one
    can go on below it (`Finding.lines`).

    A form is made of ASCII characters only, and UTF-8 and the older encodings write each of those as
    its one byte. So the bytes are searched as they are, also in a file that is no text, such as a
    program or a database; what is missed there stands in `LIMITS`. UTF-16 puts a zero byte beside each
    such character. So a content with a zero byte is read as UTF-16 too, whether or not a byte order
    mark says that it is, in both byte orders and from an even and an odd position, because such a text
    can lie anywhere in a file. Of these readings the first with a finding counts, and with it the one of
    the same byte order from the other position: a line that another program added in single bytes can
    leave what follows at an odd one. A key that only the other byte order shows is found when the
    others are gone. UTF-32 is read only after its byte order mark.

    Markdown can write a `_` as `\\_`, and its page shows the key all the same. So each reading that
    holds a `\\_` is searched again, see `further_readings`.
    """
    found = _findings(content.decode("latin-1"))
    if b"\0" in content:
        shown_by = ""
        for encoding, text in _wide_readings(content):
            # The other byte order can show the same value again, with another count of the lines above it.
            if shown_by in ("", encoding) and (wide := _findings(text)):
                found += wide
                shown_by = encoding
    return sorted(found, key=lambda finding: finding.line)


def _wide_readings(content: bytes) -> Iterator[tuple[str, str]]:
    """The name of each encoding that writes an ASCII character with more than one byte, and `content` read
    in it. A line end that stands at the other position, or in the other byte order, reads as U+0A00, which
    is no character, so it ends a line all the same."""
    if content.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        yield "utf-32", content.decode("utf-32", errors="replace")
    for start in (0, 1):
        for encoding in ("utf-16-le", "utf-16-be"):
            text = content[start:].decode(encoding, errors="replace")
            yield encoding, text.replace("\u0a00", "\n")


def further_readings(text: str) -> Iterator[tuple[str, re.Pattern[str]]]:
    """`text` as Markdown shows it, with the pattern of what is left out. None without a `\\_`.

    First without every backslash before a `_`, since JSON doubles them, as in a notebook. Where the
    field `private_key` has its plain name, no Markdown wrote it, and two backslashes before a `_` in
    its value are those of a Windows path. So that name is changed, to one of the same length, and its
    form passes over the field.

    Then, when a `_` with one backslash and one with more are there, without the last backslash of
    each: next to such a value the first reading can add a character to it, or pass over its field."""
    if "\\_" not in text:
        return
    named = _PLAIN_FIELD_RE.sub('"private-key"', text)
    yield _EVERY_BACKSLASH_RE.sub("", named), _EVERY_BACKSLASH_RE
    if "\\\\_" in text and _ONE_BACKSLASH_RE.search(text):
        yield from one_backslash_less(text)


def one_backslash_less(text: str) -> Iterator[tuple[str, re.Pattern[str]]]:
    """`text` without the last backslash before each `_`, as `further_readings` gives its readings."""
    if "\\_" in text:
        yield text.replace("\\_", "_"), _LAST_BACKSLASH_RE


def _findings(text: str) -> list[Finding]:
    """The values of `text`, then those of its further readings. One that two hold is given twice."""
    found = _values(text)
    for reading, _ in further_readings(text):
        found += _values(reading)
    return found


def _values(text: str) -> list[Finding]:
    """Each value of a known form in `text`, in its order, named by the first of `_SEARCHED` it matches."""
    taken: list[list[tuple[int, int]]] = []
    for form in _SEARCHED:
        spans = [match.span() for match in _matches(form, text)]
        taken.append([span for span in spans if not _overlaps(span, taken)])
    values = sorted(
        (start, end, form.name)
        for form, spans in zip(_SEARCHED, taken, strict=True)
        for start, end in spans
    )
    lines = Lines(text)
    blocks = _blocks(text, [each[:2] for each in values if each[2] == KEY_TAIL.name])
    return [
        Finding(name, lines.number(start), lines.same(*blocks.get(start, (start, end))))
        for start, end, name in values
    ]


def _blocks(text: str, marks: list[tuple[int, int]]) -> dict[int, tuple[int, int]]:
    """Where the key block starts and ends that each of `marks` belongs to, by the start of the mark: the
    places in `text` that the finder knows a block by, in their order. A block goes down to its last
    line, but not over the first line of the next one. For half a block see `_NEAR`."""
    firsts = [start for start, _ in marks if not _BLOCK_END.match(text, start)]
    found: dict[int, tuple[int, int]] = {}
    above = 0
    for start, end in marks:
        if _BLOCK_END.match(text, start):
            first = start
            for _ in range(_NEAR):
                first = min(start, max(above, text.rfind("\n", above, first)))
            above = max(above, end)
            found[start] = first, end
        else:
            after = bisect_right(firsts, start)
            below = firsts[after] if after < len(firsts) else len(text)
            closing = _BLOCK_END.search(text, end, below) or _NEXT_LINES.match(
                text, end, below
            )
            above = closing.end() if closing else end
            found[start] = start, above
    return found


def _overlaps(span: tuple[int, int], taken: list[list[tuple[int, int]]]) -> bool:
    """Whether `span` shares a character with one of `taken`, which holds the spans of each form in
    their order; those of one form never overlap."""
    start, end = span
    for spans in taken:
        before = bisect_left(spans, (end, 0))
        if before and spans[before - 1][1] > start:
            return True
    return False


def _matches(form: SecretForm, text: str) -> Iterator[re.Match[str]]:
    """The matches of `form` in `text`, as `finditer` finds them, but for what is no key."""
    for match in _tried(form, text):
        value = match[0]
        if _PLACEHOLDER.fullmatch(value) or (
            form.harmless and form.harmless.fullmatch(value)
        ):
            continue
        yield match


def _tried(form: SecretForm, text: str) -> Iterator[re.Match[str]]:
    """The matches of the pattern of `form` in `text`, the same as those of `finditer`."""
    letters = re.compile("|".join(map(re.escape, form.letters)))
    at = 0
    while (begun := letters.search(text, at)) is not None:
        start = begun.start()
        match = form.pattern.match(text, start)
        if match is not None:
            yield match
            at = match.end()
            continue
        run = None if form.run is None else form.run.match(text, start)
        at = start + 1 if run is None else run.end()
