"""What a content or a name that a push would send, or a commit would keep, is refused for.

`reasons` judges the bytes of a file, a message or a text: a key or a token of a known form
(`secret_forms.py`), an http or https URL with user information, any URL with a password, a
password, a token or a secret in the query of an address, and an absolute home path. `places` gives
each of these values but the paths, where `reasons` gives the first of a kind, and `stand_ins` the
addresses that pass because a placeholder stands for the password. `name_reasons`
judges a name, such as a branch's, and `masked` takes each value out of a line before it is printed,
`masked_name` out of the name of a file before it is put into a line. `notes` is no refusal: it gives what a
colleague cannot open, or what is a person's own, in a text that a team shares.
`looked_for` says what all of this finds, and that it finds nothing else. Which contents a push sends
is read in `team_project.py`, and which a commit holds in `commit_keys.py`; this module opens nothing
and runs nothing.
"""

from __future__ import annotations

import codecs
import re
from bisect import bisect_left
from collections.abc import Callable, Iterator, Sequence
from typing import NamedTuple

from lemmi_ai_kit import checks
from lemmi_ai_kit.secret_forms import (
    EXAMPLE_ENDINGS,
    FORMS,
    LIMITS,
    REFUSED_NAMES,
    Lines,
    SecretForm,
    _matches,  # pyright: ignore[reportPrivateUsage]
    each_secret_in,
    further_readings,
    one_backslash_less,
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
# A host that a variable names whole, or an IPv6 address, before a path. The address holds at least two
# colons: with one, the brackets can hold a user and the start of a password. A port in a variable
# counts only when its name ends in the word port, as in `$port`, `$devPort` and `$VITE_PORT`: a
# password can begin with `$` too, behind a user in a variable, and end in those letters, as `$upport`
# does.
_NOT_A_HOST = (
    r"(?!(?:\$\w+|\$\{\w+\}|\[[0-9a-f]*:[0-9a-f]*:[0-9a-f:.]*\])"
    r"(?::(?:[0-9]+|\$\{[^\s{}]*\}|\$(?-i:port|\w*(?:_port|Port|PORT))))?[/?#])"
)
# A password with a `/`, `?` or `#` in it, which clients of other schemes than http take as it is.
# Digits before the first of these are a port, alone or with more `host:port` after commas, so a
# password that begins so is not found; nor is one that begins with a whole `${...}`, a port that a
# program fills in. A later host may lack its port only before a `/database?option=`, since a
# password can hold a comma and a `/`; one of that whole shape, as in `u:12,ab/c?d=e@`, is not found
# either. Nor is one that reads as an IPv6 address with its user, as in `[ab:cd:ef]/gh@`, or one in
# the query under a name that `_QUERY_NAME` does not hold, as in `$HOST:$PORT/db?pass=ab@cd`.
_RAW_PASSWORD_RE = re.compile(
    rf"\b(?!https?:){_SCHEME}{_NOT_A_MASK}{_NOT_A_HOST}[^\s/?#@:]*:"
    r"(?!(?:[0-9]+(?:,[^\s/?#@:,]+:[0-9]+)*|\$\{[^\s{}]*\})(?:[/?#]|$))"
    r"(?![0-9]+(?:,[^\s/?#@:,]+(?::[0-9]+)?)+/[^\s/?#@]*\?\w+=)"
    r"[^\s\"'`<>@]{0,4096}@",
    re.IGNORECASE,
)
_URL_PATTERNS = (_USERINFO_RE, _PASSWORD_RE, _RAW_PASSWORD_RE)
# What people write in the place of a password: `<password>`, `${DB_PASSWORD}`, `$DB_PASSWORD`, `$(a command)`,
# `{password}`, `{{ password }}`, `***`. Each only as the whole of it, since a password can begin with any of these
# signs, and never with a default behind the name, which is a value. The pattern is `_PLACEHOLDER_RE` of the session
# report's script, which runs alone and cannot import this module; tests/test_leak_check_dev_addresses.py compares them.
_STAND_IN_RE = re.compile(
    r"<[\w .,:'/\\-]+>|\$\{[\w.\\]+(?::?[-=?+])?\}|\$[A-Z_\\][A-Z0-9_\\]*"
    r"|\$\((?:[^()]|\((?:[^()]|\([^()]*\))*+\))*+\)"
    r"|\{\{\s*[\w.\\]+\s*\}\}|\{[A-Za-z_][\w.\\]*\}|\*+|\.{3,}|\u2026|\[REDACTED[A-Z0-9_\\]*\]"
)
# One more `@` before the path: a client reads the password up to the last one, so what stood before the first is its
# beginning alone.
_MORE_PASSWORD_RE = re.compile(r"[^\s/?#\"'`<>@]*@")
# This computer by one of its names, with a port or without, and with no second server behind a comma.
_THIS_COMPUTER_RE = re.compile(
    r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]+)?+(?!\.?[\w-]|,)", re.IGNORECASE
)
# The same in a line that is printed, where the user stands behind the empty group. The name of a file has
# one slash for the two of an address, on Windows a backslash, and the four signs that JSON can write are
# read as four slashes, so that no place moves. A scheme has two letters: one before a slash is a drive.
_SHOWN_URL_PATTERNS = tuple(
    re.compile(
        each.pattern.replace("://", r":[\\/]{1,4}(?P<user>)").replace(
            "{0,40}", "{1,40}"
        ),
        each.flags,
    )
    for each in _URL_PATTERNS
)

# What stands in a query, or in a regular expression that reads one, in the place of a value: a text
# in `<...>`, `{...}`, `${...}`, `$(...)`, `\(...)` or `[...]`, a `$NAME`, a `%s`, `%q`, `%[1]s`, `%1`
# or `%NAME%` that a program fills in, a run of `x`, a word such as `REDACTED`, `YOUR_TOKEN`, `TOKEN`
# or `undefined`, an ellipsis that is written `\u2026`, and a class such as `\w`. What stands beside
# one is still a value, as in `$1abc`. The lengths are bounded for the time alone.
_BRACKETS = r"\[(?:\\.|[^\[\]\\\n]){0,200}\]"
_STANDS_FOR_A_VALUE = (
    r"(?:<(?!/)(?:[=-]>|[^<>\n]){1,200}>"
    r"|\$?\{(?:[^{}\n]|\{[^{}\n]{0,80}\}){0,200}\}"
    r"|[$\\@]\((?:[^()\n]|\([^()\n]{0,80}\)){0,200}\)"
    r"|\$(?:env:)?[a-z_]\w*|\$[0-9]"
    r"|%(?:\(\w{1,80}\)|[0-9]\$|\[[0-9]\])?[sdvq]|%[a-z_]\w{0,80}%|%[0-9]"
    rf"|{_BRACKETS}|\?P(?=<)|\(\?:\w*|\\{{1,2}}(?:u2026|[a-z])"
    r"|x{3,}|redacted|undefined|null|none|your[-_][a-z_-]*"
    r"|(?-i:[A-Z_]{0,40}(?:TOKEN|PASSWORD|SECRET)))"
)
# One of four names, whole, behind the `?` or `&` before it, and its value; `==` compares two values
# in code. An address inside another writes those signs and the `=` as `%3F`, `%26` and `%3D`, XML
# the `&` as `&amp;` and JSON as `\u0026`. A shell such as zsh writes an address pasted at its prompt
# with a `\` before each of them, two as JSON writes it. A value ends at a space, a quote, `<`, `>`,
# `&`, `#`, `|`, `,`, `;`, `)` or `]`, a line end that is written `\n`, or the next such name. So a
# password that begins with one of these signs is not found, nor is one whose name stands behind a
# `;`, which parts no names for today's clients.
_QUERY_NAME = (
    r"(?:[?&]|%3F|%26|&amp;|\\u00(?:3f|26))"
    r"(?P<{0}>password|pwd|token|secret)(?:\\{{0,2}}=(?!=)|%3D|\\u003d)"
)
_QUERY_RE = re.compile(
    _QUERY_NAME.format("name") + rf"(?P<value>(?:(?!{_QUERY_NAME.format('next')})"
    r"(?!\\(?:(?-i:[nrt])|u00(?:2[267]|3[ce])))"
    rf"(?:{_STANDS_FOR_A_VALUE}|[^\s\x00-\x1f\"'`<>&#|,;)\]]))*+)",
    re.IGNORECASE,
)
_STANDS_FOR_A_VALUE_RE = re.compile(_STANDS_FOR_A_VALUE, re.IGNORECASE)
# A `:name` of a route or an `@Model.Name` of a page. It stands for a value only as the whole of it, or
# with the flags of `sed` behind it: a password can hold a `:` or an `@` too, as in `@Summer!24`.
_NAME_RE = re.compile(
    r"[:@][a-z_]\w*(?:\.[a-z_]\w*)*(?:/[gimpsuy]{1,3})?", re.IGNORECASE
)
# The value that a shell takes where a variable is not set, as in `${NAME:-value}` and `${NAME=value}`. One can stand in
# another; each level costs a reading of the whole value, so what stands deeper than this counts as a value unread.
_DEFAULT_RE = re.compile(r"\$\{\w+:?[-=]([^{}\n]*)\}")
_DEFAULTS_DEEP = 3
_ENCODED_RE = re.compile(r"%([2-7][0-9A-Fa-f])")
# An encoded `$`, `:` or `@`.
_ENCODED_SIGN_RE = re.compile(r"%(?:24|3[Aa]|40)")
# How the text of a regular expression begins: with a class that is repeated, as in `[^&]*`, `\w+`
# and `ey[A-Z]{20}`, also in a group and with the `\` that `sed` writes before `(`, `+` and `{`, or
# with its end, as in `/\?token=/i.test(url)`, also when a `$` stands before that last `/`.
# Whatever follows is its next part or its flags, so a password that begins so is not found.
_EXPRESSION_RE = re.compile(
    r"(?:\\{0,2}\((?:\?(?::|P?<\w{1,80}>))?)?"
    rf"(?:\.|\\{{1,2}}[dsw]|\w{{0,20}}{_BRACKETS})(?:\*|\\{{0,2}}(?:\+|\{{[0-9]))"
    r"|\$?/[gimsuy]{0,6}\.(?:exec|test)\(",
    re.IGNORECASE,
)
# The flags behind what `sed` writes in the place of a value, as in `<your token>/g`, and behind the
# signs that close an expression in other places of a `/`.
_FLAGS_RE = re.compile(r"[/~!@}][0-9gimpsuy]{1,3}\Z", re.IGNORECASE)
# Where a printed line shows again what stands behind such a value: before that it can be its rest. A
# space is a part of a name, so in one only the next `&` counts.
_BEHIND_A_VALUE_RE = re.compile(r"[\s&]")
_BEHIND_A_VALUE_IN_A_NAME_RE = re.compile("&")

# `one_backslash_less` or `further_readings`.
_Readings = Callable[[str], Iterator[tuple[str, re.Pattern[str]]]]

# What a content is refused for beside the forms of `secret_forms.py`.
HOLDS_A_URL = (
    "holds an http or https URL with user information, or a URL with a password"
)
HOLDS_A_QUERY = "holds a password, a token or a secret in the query of an address"
HOLDS_A_PATH = "holds an absolute home path"
# The one form of `secret_forms.py` whose way out is not that of the others.
HOLDS_A_KEY_BLOCK = "holds a private key block"
# What a text is not refused for, and what `notes` names in it.
NAMES_A_LOCAL_FILE = "names a file in a folder of `.ai/` that stays on one computer"
NAMES_A_HOME_FILE = "names a file below the home folder of one computer"
NAMES_A_MAIL = "holds a mail address"
# The folders of `.ai/` whose content is never committed. The same names as
# `scaffold._LOCAL_ONLY_FOLDERS`; tests/test_team_project.py holds them equal.
LOCAL_ONLY_FOLDERS = (
    "tmp",
    "handoffs",
    "retrospectives",
    "usage",
    "consolidation-gates",
)
# A file in one of them and not the folder alone, since a rule may well name the folder.
_LOCAL_FILE_RE = re.compile(
    rf"(?<![\w-])\.ai[\\/](?:{'|'.join(LOCAL_ONLY_FOLDERS)})[\\/](?!\.gitignore\b)\.?[\w-]",
    re.IGNORECASE,
)
# Not `~/.gitconfig` and its like: what begins with a dot lies there on every computer.
_HOME_FILE_RE = re.compile(r"(?<![\w.~/\\^-])~[\\/]\w")
_MAIL_RE = re.compile(
    r"(?:(?<=mailto:)|(?<![\w.+/:@-]))(?P<user>[\w.+-]+)@"
    r"(?P<host>[a-z](?:[\w-]*\.)+[a-z]{2,})(?![\w@]|:\S)",
    re.IGNORECASE,
)
# The hosts that documents use for an example, and those of addresses that nobody reads.
_NOBODY_RE = re.compile(
    r"(?:.*\.)?(?:example(?:\.(?:com|org|net))?|test|invalid|localhost|noreply\..*)",
    re.IGNORECASE,
)
# What of these is not found, for the run to print beside `secret_forms.LIMITS`.
_ADDRESSES = (
    "An address passes whose password, or whose user where it has no password, is as a whole a placeholder"
    " ($NAME, ${NAME}, <a name>, {name}, {{ name }}, $(a command), ***), and so does changeme at localhost:"
    " a real password of that form is not found, nor a token that stands as the user before one."
)
_QUERIES = (
    "In a query a value passes that reads as a variable ($NAME, $NAME!24, :name, @Name), begins as a regular"
    " expression or with one of , ; ) ] ' \" ` | < > = & #, or stands behind &#38;token=."
)
_WIDE_TEXTS = "A URL, a query or a home path in a UTF-16 or UTF-32 text without a byte order mark is not found."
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


def _in_urls(text: str) -> Iterator[re.Match[str]]:
    """Each match of `_URL_PATTERNS` in `text`, line by line. They try every word, which takes most of the
    time of a look, so only a line that holds a `://` is read; no match goes on over its end."""
    at = 0
    while (at := text.find("://", at)) >= 0:
        start = text.rfind("\n", 0, at) + 1
        end = text.find("\n", at)
        at = len(text) if end < 0 else end
        for pattern in _URL_PATTERNS:
            yield from pattern.finditer(text, start, at)


def _is_stand_in(match: re.Match[str]) -> bool:
    """Whether the address that `match` of `_in_urls` begins holds no password: a placeholder stands in its
    place, or in that of the user where there is none. And `changeme` at this computer, which tells
    whoever reads it what to do, and opens nothing to anybody else."""
    user, colon, password = match[0].partition("://")[2][:-1].partition(":")
    held = password if colon else user
    if _MORE_PASSWORD_RE.match(match.string, match.end()):
        return False
    if held.lower() == "changeme":
        return _THIS_COMPUTER_RE.match(match.string, match.end()) is not None
    return _STAND_IN_RE.fullmatch(held) is not None


def _in_queries(text: str) -> Iterator[re.Match[str]]:
    """Each name in a query of `text` whose value is no placeholder and no regular expression: a
    letter or a digit stays of it, its `%xx` and Markdown's `\\_` read, when what stands for a value is
    taken out. An encoded `$`, `:` or `@` opens no name, since no program fills one in there. In an
    address inside another, whose `=` is encoded, an encoded `&` ends the value."""
    for match in _QUERY_RE.finditer(text):
        if _EXPRESSION_RE.match(match["value"]):
            continue
        value = _ENCODED_SIGN_RE.sub(" ", match["value"].replace("\\_", "_"))
        value = _ENCODED_RE.sub(lambda sign: chr(int(sign[1], 16)), value)
        if text[match.end("name")] == "%":
            value = value.partition("&")[0]
        if _NAME_RE.fullmatch(value):
            continue
        for _ in range(_DEFAULTS_DEEP):
            value = _DEFAULT_RE.sub(r" \1 ", value)
        # A space for each, so that the signs on its two sides do not read as flags together.
        rest = _FLAGS_RE.sub("", _STANDS_FOR_A_VALUE_RE.sub(" ", value))
        if _DEFAULT_RE.search(value) or any(map(str.isalnum, rest)):
            yield match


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
    url = query = path = 0
    for line, text in _texts(data):
        # JSON may escape each slash of a URL.
        plain = text.replace("\\/", "/")
        if not url:
            held = (each for each in _in_urls(plain) if not _is_stand_in(each))
            at = next((each.start() for each in held), None)
            url = 0 if at is None else line + plain.count("\n", 0, at)
        if not query and (value := next(_in_queries(text), None)) is not None:
            query = line + text.count("\n", 0, value.start())
        if not path:
            home = _first(text, (_HOME_RE,)) if binary else _first_home_path(text)
            starts = (_first(text, patterns), home)
            at = min((start for start in starts if start is not None), default=None)
            path = 0 if at is None else line + text.count("\n", 0, at)
    found = {HOLDS_A_URL: url, HOLDS_A_QUERY: query, HOLDS_A_PATH: path}
    for finding in secrets_in(data):
        found.setdefault(_holds(finding.form), finding.line)
    return {reason: line for reason, line in found.items() if line}


def _mails(text: str) -> Iterator[re.Match[str]]:
    for match in _MAIL_RE.finditer(text):
        nobody = match["user"].casefold() in ("git", "noreply", "no-reply")
        if not nobody and not _NOBODY_RE.fullmatch(match["host"]):
            yield match


def notes(data: bytes) -> dict[str, int]:
    """What a colleague cannot open, or what is a person's own, in the text `data`, each kind once and
    with its first line. Nothing is refused for it: a person knows whether it is meant."""
    found: dict[str, int] = {}
    for line, text in _texts(data):
        for note, matches in (
            (NAMES_A_LOCAL_FILE, _LOCAL_FILE_RE.finditer(text)),
            (NAMES_A_HOME_FILE, _HOME_FILE_RE.finditer(text)),
            (NAMES_A_MAIL, _mails(text)),
        ):
            if note not in found and (match := next(matches, None)) is not None:
                found[note] = line + text.count("\n", 0, match.start())
    return found


class Place(NamedTuple):
    """A value that a content is refused for: its line, the reason, and the number of the lines it takes
    (`secret_forms.Finding.lines`), which is the same for the same lines of another content."""

    line: int
    reason: str
    lines: int


def places(data: bytes) -> list[Place]:
    """Each value that `reasons` refuses the content `data` for, and not only the first of a kind, in the
    order of the lines. A home path is left out."""
    return look_through(data)[0]


def stand_ins(data: bytes) -> list[Place]:
    """Each address in `data` that is no reason because a placeholder stands for its password, in the order
    of the lines: a real password can look like one, so a caller says how many it let pass."""
    return look_through(data)[1]


def look_through(data: bytes) -> tuple[list[Place], list[Place]]:
    """`places` and `stand_ins` of the content `data`, from one reading."""
    passed: list[Place] = []
    found = [
        Place(each.line, _holds(each.form), each.lines) for each in each_secret_in(data)
    ]
    for line, text in _texts(data):
        # JSON may escape each slash of a URL.
        plain = text.replace("\\/", "/")
        urls: list[re.Match[str]] = []
        stand_in: dict[int, re.Match[str]] = {}
        for match in _in_urls(plain):
            if _is_stand_in(match):
                # Two patterns can know one address, and then both end at its `@`.
                stand_in[match.end()] = match
            else:
                urls.append(match)
        for reason, read, matches, into in (
            (HOLDS_A_URL, plain, urls, found),
            (HOLDS_A_URL, plain, stand_in.values(), passed),
            (HOLDS_A_QUERY, text, _in_queries(text), found),
        ):
            lines = Lines(read)
            for start, end in sorted(match.span() for match in matches):
                at = line - 1 + lines.number(start)
                into.append(Place(at, reason, lines.same(start, end)))
    return sorted({*found}), passed


def _holds(form: str) -> str:
    """The reason that a value of `form` gives: an npm token, an AWS access key, a GitHub token."""
    return f"holds {'an' if form[0] in 'An' else 'a'} {form}"


def way_out(reason: str) -> str:
    """What the refusal of a content for `reason`, or a note, ends with. Nothing skips a finding, so it
    says how a text can show the place of a value."""
    if reason == HOLDS_A_URL:
        return (
            "; write the URL without them. A placeholder passes when it is the whole password: <password>, "
            "${DB_PASSWORD} or $DB_PASSWORD (without braces in capitals only), with no default value behind the name"
        )
    if reason == HOLDS_A_QUERY:
        return "; write <your token> in the place of the value, which passes"
    if reason == HOLDS_A_PATH:
        return "; write it relative to the project, or say in words what lies there"
    if reason in (NAMES_A_LOCAL_FILE, NAMES_A_HOME_FILE):
        return (
            "; no colleague can open it: say in words what it holds, or share the file"
        )
    if reason == NAMES_A_MAIL:
        return "; a login or a role says as much, unless everybody may have the address"
    way = "; a placeholder is written <your token>, which passes"
    if reason == HOLDS_A_KEY_BLOCK:
        # A line of the block is found, so a placeholder for part of the block does not help.
        way += " in the place of the whole block, its BEGIN and END lines too"
    return way


def name_reasons(name: str) -> tuple[str, ...]:
    """What the name of a file or a branch is refused for: each known form it holds, and a value in
    a query, as in the name `wget` gives the file it saves."""
    query = (HOLDS_A_QUERY,) if any(_in_queries(name)) else ()
    return (*(_holds(form) for form in secrets_in_name(name)), *query)


def masked_name(name: str) -> str:
    """`name`, that of a file or a folder, `masked` before it is put into a line, where nobody can tell
    its end."""
    return masked(name, _BEHIND_A_VALUE_IN_A_NAME_RE)


def masked(line: str, behind: re.Pattern[str] = _BEHIND_A_VALUE_RE) -> str:
    """`line` with the name of the form in brackets in the place of each value it holds, for a value
    in a query the name before it, and `user` for what stands before the `@` of an address. All values
    are taken out together: one that goes before the next is looked for can take the head of that one
    along, and its tail is no value any more. Of values that share a character, the first and longest
    gives the name. A value that only shows once its neighbour is taken out is taken out too."""
    before = ""
    while line != before:
        before = line
        taken: list[tuple[int, int, str]] = []
        for match in _in_queries(line):
            rest = behind.split(line[match.end() :], maxsplit=1)[0]
            taken.append((match.start("value"), match.end() + len(rest), match["name"]))
        for form in FORMS:
            found = _places(form, line, further_readings)
            taken += ((*place, form.name) for place in found)
        for readings in (one_backslash_less, further_readings):
            taken += _one_by_one(line, readings)
        plain = line.replace("\\/", "//")
        for pattern in _SHOWN_URL_PATTERNS:
            for match in pattern.finditer(plain):
                taken.append((match.start("user"), match.end() - 1, "user"))
        shown, at = "", 0
        for start, end, name in sorted(taken, key=lambda place: (place[0], -place[1])):
            if start >= at:
                shown += f"{line[at:start]}[{name}]"
            at = max(at, end)
        line = shown + line[at:]
    return line


def _one_by_one(line: str, readings: _Readings) -> Iterator[tuple[int, int, str]]:
    """Where the values in `line` start and end, with the name of their form, when each form is looked
    for in what those before it have left. That can show a value which another one hides in the whole
    line. As many `]` stand for what is taken out: no value goes on over one."""
    before = ""
    while line != before:
        before = line
        for form in FORMS:
            left, at = "", 0
            for start, end in _places(form, line, readings):
                yield start, end, form.name
                left += line[at:start] + "]" * (end - start)
                at = end
            line = left + line[at:]


def _places(form: SecretForm, line: str, readings: _Readings) -> list[tuple[int, int]]:
    """Where the values of `form` in `line` start and end, in their order. The line is read as it
    stands and in its further `readings`. Where two show a value, the place is that of the two
    together: read as it stands, a key can end before its first `\\_`."""
    places = [match.span() for match in _matches(form, line)]
    for reading, backslashes in readings(line):
        # Where each `_` that lost its backslashes stands in the reading, and how many are left out up
        # to there: a place behind it moves by their number.
        escaped: list[int] = []
        left_out = [0]
        for run in backslashes.finditer(line):
            escaped.append(run.start() - left_out[-1])
            left_out.append(left_out[-1] + len(run[0]))
        for match in _matches(form, reading):
            start, end = match.span()
            start += left_out[bisect_left(escaped, start)]
            places.append((start, end + left_out[bisect_left(escaped, end)]))
    joined: list[tuple[int, int]] = []
    for start, end in sorted(places):
        if joined and start < joined[-1][1]:
            start, last = joined.pop()
            end = max(end, last)
        joined.append((start, end))
    return joined


def looked_for(not_read: Sequence[str]) -> tuple[str, ...]:
    """The lines that say what the check finds, and what it does not: `secret_forms.LIMITS`, `_ADDRESSES`,
    `_QUERIES`, `_WIDE_TEXTS`, and the caller's sentences on what it does not read."""
    *endings, last = (f".{ending}" for ending in EXAMPLE_ENDINGS)
    return (
        "looked for: an http or https URL with user information, a URL with a password, a value "
        "behind ?password=, ?pwd=, ?token= or ?secret= in an address, or behind & and one of these "
        "names, an absolute home path, and a key or token of these forms: "
        + ", ".join(form.name for form in FORMS),
        f"refused by name: {', '.join(REFUSED_NAMES)}; a name that ends in "
        f"{', '.join(endings)} or {last} passes",
        "nothing else is looked for:",
        *(
            f"- {sentence}"
            for sentence in (*LIMITS, _ADDRESSES, _QUERIES, _WIDE_TEXTS, *not_read)
        ),
    )
