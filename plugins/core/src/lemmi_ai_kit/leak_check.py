"""What a content or a name that a push would send is refused for.

`reasons` judges the bytes of a file, a message or a text: a key or a token of a known form
(`secret_forms.py`), an http or https URL with user information, any URL with a password, and an
absolute home path. `name_reasons` judges a name, such as a branch's, and `masked` takes each value
out of a line before it is printed. `looked_for` says what all of this finds, and that it finds
nothing else. Which contents a push sends is read in `team_project.py`; this module opens nothing
and runs nothing.
"""

from __future__ import annotations

import codecs
import re
from bisect import bisect_left
from collections.abc import Iterator, Sequence

from lemmi_ai_kit import checks
from lemmi_ai_kit.secret_forms import (
    EXAMPLE_ENDINGS,
    FORMS,
    LIMITS,
    REFUSED_NAMES,
    SecretForm,
    _matches,  # pyright: ignore[reportPrivateUsage]
    secrets_in,
    secrets_in_name,
)

# The text checks of `preflight`: an http or https URL with user information, and any URL with a
# password. `git@host:path` and `ssh://git@host/path` hold neither, and neither does a regular
# expression that masks them, whose user information is only `.*`, `[^@]+` and the like, in groups
# or around a `:` (`_NOT_A_MASK`). The lengths are bounded only for the time a long line takes: a
# scheme is matched from any word it holds.
_SCHEME = r"[A-Za-z][A-Za-z0-9+.-]{0,40}://"
_NOT_A_MASK = (
    r"(?!(?:(?:\(\?:|[():])*(?:\.|\[[^\]\s]{1,40}\]|\\{1,2}[SDWsdw])[*+]\??)+\)*@)"
)
_USERINFO_RE = re.compile(rf"\bhttps?://{_NOT_A_MASK}[^\s/?#@]+@", re.IGNORECASE)
_PASSWORD_RE = re.compile(rf"\b{_SCHEME}{_NOT_A_MASK}[^\s/?#@:]*:[^\s/?#@]*@")
# A host that a variable names whole, or an IPv6 address, before a path. A port in a variable counts
# only when its name ends in the word port, as in `$port`, `$devPort` and `$VITE_PORT`: a password
# can begin with `$` too, behind a user in a variable, and end in those letters, as `$upport` does.
_NOT_A_HOST = (
    r"(?!(?:\$\w+|\$\{\w+\}|\[[0-9a-f:.]+\])"
    r"(?::(?:[0-9]+|\$\{[^\s{}]*\}|\$(?-i:port|\w*(?:_port|Port|PORT))))?[/?#])"
)
# A password with a `/`, `?` or `#` in it, which clients of other schemes than http take as it is.
# Digits before the first of these are a port, alone or with more `host:port` after commas, so a
# password that begins so is not found; nor is one that begins with a whole `${...}`, a port that a
# program fills in. A later host may lack its port only before a `/database?option=`, since a
# password can hold a comma and a `/`; one of that whole shape, as in `u:12,ab/c?d=e@`, is not found
# either. Nor is one that reads as an address in brackets with its user, as in `[ab:cd]/ef@`, or one
# in the query, as in `$HOST:$PORT/db?password=ab@cd`.
_RAW_PASSWORD_RE = re.compile(
    rf"\b(?!https?:){_SCHEME}{_NOT_A_MASK}{_NOT_A_HOST}[^\s/?#@:]*:"
    r"(?!(?:[0-9]+(?:,[^\s/?#@:,]+:[0-9]+)*|\$\{[^\s{}]*\})(?:[/?#]|$))"
    r"(?![0-9]+(?:,[^\s/?#@:,]+(?::[0-9]+)?)+/[^\s/?#@]*\?\w+=)"
    r"[^\s\"'`<>@]{0,4096}@",
    re.IGNORECASE,
)
_URL_PATTERNS = (_USERINFO_RE, _PASSWORD_RE, _RAW_PASSWORD_RE)

# What a content is refused for beside the forms of `secret_forms.py`.
HOLDS_A_URL = (
    "holds an http or https URL with user information, or a URL with a password"
)
HOLDS_A_PATH = "holds an absolute home path"
# The one form of `secret_forms.py` whose way out is not that of the others.
HOLDS_A_KEY_BLOCK = "holds a private key block"
# What of these two is not found, for the run to print beside `secret_forms.LIMITS`.
_WIDE_TEXTS = "A URL or a home path in a UTF-16 or UTF-32 text without a byte order mark is not found."
# A path that passes through a folder in which a system keeps the home folders: a person's own,
# when the path is absolute, and any folder named `home` when it is relative or a web address.
_HOME_RE = checks.PATH_PATTERNS[1]


# The words of a line of text, each from its first character, so that its first character says what
# path it is. `absolute` is one that starts with `/`: a `//host` too, as after the colon of a URL,
# and a volume of macOS, whose name can hold spaces, before a home folder.
# A relative path starts with a name, `.` or `~`, or stands behind `)`, `]` or `}`, the end of a part
# that is filled in or of a route's group; one that ends in `http` or `https` takes the web address
# after it. `@/` and `#/` start one only right behind a quote, as a bundler's alias or a JSON
# reference does: elsewhere an `@` names a file to import or to read, and the path is absolute.
# What a path can follow with no space is no part of one: an escape sequence, a colour code, an
# option of one letter, as in `-I/usr/include`, and Markdown's `_`. No repetition gives a character
# back, so a line is read once.
_PATH_WORDS = re.compile(
    r"""
        (?P<absolute>/
            (?:/[^\s\x00-\x1f"'`<>|,;=&\\/]*+
              |(?:System/)?Volumes/[^/\n]++(?=/(?:Users|home)/))?+
            (?:\\\ |[^\s\x00-\x1f"'`<>|:,;=&\\])*+)
        |\\++(?:x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|[0-7]{1,3}|[^\s/])?+
        |\[[0-9;]*+[mK](?=/)
        |(?:-\w?|__?)(?=/)
        |(?:[\w.~)\]}]|(?<=["'`])[@#])(?:\\\ |(?<=/)\*++|[\w.~@)\]}+/-])*+
            (?:(?:(?<=(?i:http))|(?<=(?i:https)))://[^\s\x00-\x1f"'`<>|,;=&\\]*+)?+
    """,
    re.VERBOSE,
)
# The other machine paths. In binary content a letter, a colon and a slash turn up by chance, so a
# drive letter counts there only before `Users`.
_PATH_PATTERNS = (checks.PATH_PATTERNS[0], *checks.PATH_PATTERNS[2:])
_BINARY_PATTERNS = (
    re.compile(checks.PATH_PATTERNS[0].pattern + r"[\\/]?(?i:users)[\\/]"),
    *_PATH_PATTERNS[1:],
)
# The size in bytes from which a content is cut at its next line end (`_texts`).
_PIECE = 1 << 20
# The byte order marks after which a content is read in another encoding too.
_ENCODINGS = (
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
)


def _texts(data: bytes) -> Iterator[tuple[int, str]]:
    """`data` as text, each part with the number of its first line: read as UTF-8, an undecodable
    byte replaced, in pieces that end at a line end, which no match crosses, so that a large file
    is never decoded whole; then, after a byte order mark of UTF-16 or UTF-32, in that encoding
    too, whole and so from line 1: a file with such a mark can hold lines another program added in
    UTF-8."""
    at, line = 0, 1
    while at < len(data):
        end = data.find(b"\n", at + _PIECE) + 1 or len(data)
        yield line, data[at:end].decode("utf-8", errors="replace")
        line += data.count(b"\n", at, end)
        at = end
    for mark, encoding in _ENCODINGS:
        if data.startswith(mark):
            yield 1, data.decode(encoding, errors="replace")


def _first(text: str, patterns: Sequence[re.Pattern[str]]) -> int | None:
    """Where the first match of any of `patterns` in `text` starts."""
    found = (pattern.search(text) for pattern in patterns)
    return min((match.start() for match in found if match is not None), default=None)


def _first_home_path(text: str) -> int | None:
    """Where the first absolute path of `text`, read as `_PATH_WORDS`, that passes through a home
    folder starts. Only a line that holds the name of one is read so."""
    at = 0
    while (found := _HOME_RE.search(text, at)) is not None:
        start = max(at, text.rfind("\n", at, found.start()) + 1)
        end = text.find("\n", found.end())
        at = len(text) if end < 0 else end
        for word in _PATH_WORDS.finditer(text, start, at):
            if _HOME_RE.search(word["absolute"] or ""):
                return word.start()
    return None


def reasons(data: bytes) -> dict[str, int]:
    """What the content `data` is refused for, each reason once and with the first line that gives
    it, counted from 1 in the whole content as an editor shows it. Content with a NUL byte and no
    byte order mark is binary (`_BINARY_PATTERNS`): any path through a home folder counts there,
    since the byte before a text is its length, or another text's last."""
    marks = (codecs.BOM_UTF8, *(mark for mark, _ in _ENCODINGS))
    binary = b"\0" in data and not data.startswith(marks)
    patterns = _BINARY_PATTERNS if binary else _PATH_PATTERNS
    url = path = 0
    for line, text in _texts(data):
        # JSON may escape each slash of a URL.
        plain = text.replace("\\/", "/")
        if not url and "://" in plain:
            at = _first(plain, _URL_PATTERNS)
            url = 0 if at is None else line + plain.count("\n", 0, at)
        if not path:
            home = _first(text, (_HOME_RE,)) if binary else _first_home_path(text)
            starts = (_first(text, patterns), home)
            at = min((start for start in starts if start is not None), default=None)
            path = 0 if at is None else line + text.count("\n", 0, at)
    found = {HOLDS_A_URL: url, HOLDS_A_PATH: path}
    for finding in secrets_in(data):
        found.setdefault(_holds(finding.form), finding.line)
    return {reason: line for reason, line in found.items() if line}


def _holds(form: str) -> str:
    """The reason that a value of `form` gives: an npm token, an AWS access key, a GitHub token."""
    return f"holds {'an' if form[0] in 'An' else 'a'} {form}"


def way_out(reason: str) -> str:
    """What the refusal of a content for `reason` ends with. Nothing skips a finding, so it says
    how a text can show the place of a value."""
    if reason == HOLDS_A_URL:
        return (
            "; write the URL without them, or <your token> in their place, which passes"
        )
    if reason == HOLDS_A_PATH:
        return "; write it relative to the project, or with ~ in the place of the home folder"
    way = "; a placeholder is written <your token>, which passes"
    if reason == HOLDS_A_KEY_BLOCK:
        # Its form is the BEGIN line, so the placeholder does not help below that.
        way += " in the place of the whole block, its BEGIN and END lines too"
    return way


def name_reasons(name: str) -> tuple[str, ...]:
    """What the name of a file or a branch is refused for: each known form it holds."""
    return tuple(_holds(form) for form in secrets_in_name(name))


def masked(line: str) -> str:
    """`line` with the name of the form in brackets in the place of each value it holds. A value
    that only shows once its neighbour is taken out is taken out too."""
    before = ""
    while line != before:
        before = line
        for form in FORMS:
            shown, at = "", 0
            for start, end in _places(form, line):
                shown += f"{line[at:start]}[{form.name}]"
                at = end
            line = shown + line[at:]
    return line


def _places(form: SecretForm, line: str) -> list[tuple[int, int]]:
    """Where the values of `form` in `line` start and end, in their order. The line is read as it
    stands and with each `\\_` as `_`, as `secrets_in` reads it. Where both readings show a value, the
    place is that of the two together: read as it stands, a key can end before its first `\\_`."""
    # Where the `_` of each `\\_` stands in the second reading; each before a place moves it by one.
    found = (match.start() for match in re.finditer(r"\\_", line))
    escaped = [at - count for count, at in enumerate(found)]
    places = [match.span() for match in _matches(form, line)]
    if escaped:
        for match in _matches(form, line.replace("\\_", "_")):
            start, end = match.span()
            places.append(
                (start + bisect_left(escaped, start), end + bisect_left(escaped, end))
            )
    joined: list[tuple[int, int]] = []
    for start, end in sorted(places):
        if joined and start < joined[-1][1]:
            start, last = joined.pop()
            end = max(end, last)
        joined.append((start, end))
    return joined


def looked_for(not_read: Sequence[str]) -> tuple[str, ...]:
    """The lines that say what the check finds, and what it does not: `secret_forms.LIMITS`,
    `_WIDE_TEXTS`, and the caller's sentences on what it does not read."""
    *endings, last = (f".{ending}" for ending in EXAMPLE_ENDINGS)
    return (
        "looked for: an http or https URL with user information, a URL with a password, an "
        "absolute home path, and a key or token of these forms: "
        + ", ".join(form.name for form in FORMS),
        f"refused by name: {', '.join(REFUSED_NAMES)}; a name that ends in "
        f"{', '.join(endings)} or {last} passes",
        "nothing else is looked for:",
        *(f"- {sentence}" for sentence in (*LIMITS, _WIDE_TEXTS, *not_read)),
    )
