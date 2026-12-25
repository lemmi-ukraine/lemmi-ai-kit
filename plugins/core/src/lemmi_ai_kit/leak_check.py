"""What the bytes of a file or of a message that a push would send are refused for.

`reasons` judges one content: an http or https URL with user information, any URL with a password,
and an absolute home path. Which contents a push sends is read in `team_project.py`; this module
opens nothing and runs nothing.
"""

from __future__ import annotations

import codecs
import re
from collections.abc import Iterator

from lemmi_ai_kit import checks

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
# A password with a `/`, `?` or `#` in it, which clients of other schemes than http take as it is.
# Digits before the first of these are a port, alone or with more `host:port` after commas, so a
# password that begins so is not found; nor is one that begins with a whole `${...}`, a port that a
# program fills in.
_RAW_PASSWORD_RE = re.compile(
    rf"\b(?!https?:){_SCHEME}{_NOT_A_MASK}[^\s/?#@:]*:"
    r"(?!(?:[0-9]+(?:,[^\s/?#@:,]+:[0-9]+)*|\$\{[^\s{}]*\})(?:[/?#]|$))"
    r"[^\s\"'`<>@]{0,4096}@",
    re.IGNORECASE,
)
_URL_PATTERNS = (_USERINFO_RE, _PASSWORD_RE, _RAW_PASSWORD_RE)

# What a file's content is refused for, in the order it is printed.
HOLDS_A_URL = (
    "holds an http or https URL with user information, or a URL with a password"
)
HOLDS_A_PATH = "holds an absolute home path"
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


def _texts(data: bytes) -> Iterator[str]:
    """`data` as text: read as UTF-8, an undecodable byte replaced, in pieces that end at a line
    end, which no match crosses, so that a large file is never decoded whole; then, after a byte
    order mark of UTF-16 or UTF-32, in that encoding too: a file with such a mark can hold lines
    another program added in UTF-8."""
    at = 0
    while at < len(data):
        end = data.find(b"\n", at + _PIECE) + 1 or len(data)
        yield data[at:end].decode("utf-8", errors="replace")
        at = end
    for mark, encoding in _ENCODINGS:
        if data.startswith(mark):
            yield data.decode(encoding, errors="replace")


def _holds_home_path(text: str) -> bool:
    """Whether an absolute path of `text`, read as `_PATH_WORDS`, passes through a home folder. Only
    a line that holds the name of one is read so."""
    at = 0
    while (found := _HOME_RE.search(text, at)) is not None:
        start = max(at, text.rfind("\n", at, found.start()) + 1)
        end = text.find("\n", found.end())
        at = len(text) if end < 0 else end
        if any(
            _HOME_RE.search(word["absolute"] or "")
            for word in _PATH_WORDS.finditer(text, start, at)
        ):
            return True
    return False


def reasons(data: bytes) -> frozenset[str]:
    """What a file with the content `data` is refused for. Content with a NUL byte and no byte
    order mark is binary (`_BINARY_PATTERNS`): any path through a home folder counts there, since
    the byte before a text is its length, or another text's last."""
    marks = (codecs.BOM_UTF8, *(mark for mark, _ in _ENCODINGS))
    binary = b"\0" in data and not data.startswith(marks)
    patterns = _BINARY_PATTERNS if binary else _PATH_PATTERNS
    found: set[str] = set()
    for text in _texts(data):
        # JSON may escape each slash of a URL.
        plain = text.replace("\\/", "/")
        if "://" in plain and any(pattern.search(plain) for pattern in _URL_PATTERNS):
            found.add(HOLDS_A_URL)
        if any(pattern.search(text) for pattern in patterns) or (
            _HOME_RE.search(text) is not None if binary else _holds_home_path(text)
        ):
            found.add(HOLDS_A_PATH)
    return frozenset(found)
