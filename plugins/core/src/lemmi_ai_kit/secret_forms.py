"""The keys and tokens whose form is known, and the names of files that must never be pushed.

`secrets_in` says which of the forms a content holds, and on which line. `secrets_in_name` does so for
one name, such as a branch's. `refused_name` says why a file is refused for its name alone. This module
opens nothing and runs nothing: it judges the bytes and names it is given. Four rules hold:

1. **A value is never given back.** A finding is the name of a form and a line, so no message, `repr`
   or error made from it can show a value or a part of one.
2. **The patterns are those of the session report's script**, `LEAK_PATTERNS` in `extract_sessions.py`.
   That script runs alone and cannot import this module, so there are two copies, and
   tests/test_secret_forms.py compares them. Not taken over is what the script masks and what is no
   key: home folders, long hexadecimal texts, `Bearer` lines.
3. **The time grows with the length of the content, whatever it holds.** Two patterns would not keep
   to that by themselves: see `SecretForm.starts`.
4. **A content is searched whatever its encoding, and also when it is no text.** See `secrets_in`.

Not found: a key of any other form, one that is split over two lines, and one inside a compressed file
(an archive, an office document) or in base64. So a caller prints the names of `FORMS` and
`REFUSED_NAMES`, and that nothing else is looked for.
"""

from __future__ import annotations

import codecs
import re
from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase


@dataclass(frozen=True)
class SecretForm:
    """One kind of key or token: the name to print, and the pattern of its text.

    `harmless` is what fits the pattern and is no key. `starts` and `run` are for a pattern that reads
    a whole run of characters before it can fail: where a match can start, and the run after it. When
    such a pattern fails, it fails from each later start in the same run too, so it is tried once in a
    run. Tried from every start, one line of a million characters would take hours."""

    name: str
    pattern: re.Pattern[str]
    harmless: re.Pattern[str] | None = None
    starts: re.Pattern[str] | None = None
    run: re.Pattern[str] | None = None


# The more exact a name is, the earlier its form stands: a value that two forms match gets the first
# name. A letter or digit before most prefixes means the tail of a word, so it is no key.
#
# Where a comment says "read on", that page was read on 2026-12-25. GitHub's list of the secrets it
# scans for (docs.github.com, "Supported secret scanning patterns") names each of those seven kinds
# too, but gives no prefix and no length.
FORMS: tuple[SecretForm, ...] = (
    SecretForm(
        "GitHub token", re.compile(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{36,}")
    ),
    SecretForm(
        "GitHub fine-grained token",
        re.compile(
            r"(?<![A-Za-z0-9])github_pat_(?=[A-Za-z0-9_]*[A-Z])[A-Za-z0-9_]{36,}"
        ),
        starts=re.compile(r"(?<![A-Za-z0-9])github_pat_"),
        run=re.compile(r"[A-Za-z0-9_]*"),
    ),
    # Read on docs.gitlab.com/security/tokens, "Token prefixes": every prefix it lists. The least
    # length is that of GitLab's own rules for secret detection (on gitlab.com, the project
    # secret-detection-rules). `glimt` is a word in some languages, so its value holds no hyphen, as
    # in those rules. A prefix that an administrator chose is not known here.
    SecretForm(
        "GitLab token",
        re.compile(
            r"(?<![A-Za-z0-9])gl(?:(?:pat|oas|dt|rtr?|cbt|jsrt|ptt|ft|agent|wt|soat|ffct|hcat)"
            r"-[A-Za-z0-9_\-]{20,}|imt-[a-z0-9]{20,})"
        ),
    ),
    # Read on docs.slack.dev, "Tokens" and "Using token rotation": xoxb, xoxp, xoxe, xapp and xwfp;
    # xoxa, xoxc, xoxr and xoxs are kinds that those pages do not name. In each example a number
    # follows the prefix, which a placeholder such as `xoxb-your-bot-token` has not, and the shortest
    # has 18 characters after the prefix.
    SecretForm(
        "Slack token",
        re.compile(
            r"(?<![A-Za-z0-9])(?:xox[abceprs]|xapp|xwfp)-[0-9][A-Za-z0-9\-]{16,}"
        ),
    ),
    # Read on github.blog, "Announcing npm's new access token format": `npm`, an underscore, and then
    # as in a GitHub token letters and digits, the last six a checksum.
    SecretForm("npm token", re.compile(r"(?<![A-Za-z0-9])npm_[A-Za-z0-9]{36,}")),
    # Read on huggingface.co/docs/hub/security-tokens: `hf_` and `hf_oauth_`. No page gives a length;
    # 34 characters are usual, and a snake_case name has no run of 30.
    SecretForm(
        "Hugging Face token",
        re.compile(r"(?<![A-Za-z0-9])hf_(?:oauth_)?[A-Za-z0-9]{30,}"),
    ),
    # Read on docs.pypi.org/api/secrets: `pypi-` and at least 85 characters, a macaroon in base64.
    # PyPI's source (pypi/warehouse, macaroons/services.py) writes version 2 of that format, which
    # begins with `AgE`; a long name that begins with `pypi-` does not.
    SecretForm(
        "PyPI token", re.compile(r"(?<![A-Za-z0-9])pypi-AgE[A-Za-z0-9_\-]{82,}")
    ),
    SecretForm(
        "Stripe key",
        re.compile(r"(?<![A-Za-z0-9])(?:[sr]k_(?:test|live)|whsec)_[A-Za-z0-9]{16,}"),
    ),
    SecretForm("AWS access key", re.compile(r"AKIA[A-Z0-9]{12,}")),
    # Read in the IAM user guide (docs.aws.amazon.com), "Understanding unique ID prefixes": `ASIA`. The
    # guide's examples have 16 characters after it. Exactly 16, else a word in capitals would be a key.
    SecretForm(
        "temporary AWS access key",
        re.compile(r"(?<![A-Za-z0-9])ASIA[A-Z0-9]{16}(?![A-Za-z0-9])"),
    ),
    SecretForm("Google API key", re.compile(r"AIza[A-Za-z0-9_\-]{20,}")),
    # Read on codelabs.developers.google.com/generate_creatives_google_ads: `GOCSPX-` and a made-up
    # value of 26 characters. No page of Google gives a length; 28 are usual.
    SecretForm(
        "Google client secret",
        re.compile(r"(?<![A-Za-z0-9])GOCSPX-[A-Za-z0-9_\-]{24,}"),
    ),
    SecretForm("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    SecretForm(
        "JSON web token",
        re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}"),
        starts=re.compile(r"eyJ"),
        run=re.compile(r"[A-Za-z0-9_\-]*"),
    ),
    # Lower-case words and whole numbers with hyphens between them are a name, such as that of a task
    # about `sk-learn`.
    SecretForm(
        "key that begins with sk-",
        re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{16,}"),
        harmless=re.compile(r"sk-(?:[a-z]++|[0-9]++)(?:-(?:[a-z]++|[0-9]++))*+"),
    ),
    # Last, because it knows a value only by the name of its field.
    SecretForm(
        "private_key field in JSON", re.compile(r'"private_key"\s*:\s*"[^"\]]{8,}"')
    ),
)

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
    """A key or token that a content holds: the name of its form, and its line, counted from 1."""

    form: str
    line: int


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
    """Each form that `content` holds, with its line, in the order of the lines. Two values of one form
    on one line are one finding.

    A form is made of ASCII characters only, and UTF-8 and the older encodings write each of those as
    its one byte. So the bytes are searched as they are, also in a file that is no text: a program or a
    database can hold a key. UTF-16 puts a zero byte beside each such character. So a content with a
    zero byte is read as UTF-16 too, whether or not a byte order mark says that it is, in both byte
    orders and from an even and an odd position, because such a text can lie anywhere in a file. UTF-32
    is read only after its byte order mark: without the mark its forms are not found.
    """
    found = _findings(content.decode("latin-1"))
    if b"\0" in content:
        for text in _wide_readings(content):
            if wide := _findings(text):
                # A further reading can find the same value again, with another count of the lines
                # above it.
                found += wide
                break
    return tuple(sorted(dict.fromkeys(found), key=lambda finding: finding.line))


def _wide_readings(content: bytes) -> Iterator[str]:
    """`content` read in the encodings that write an ASCII character with more than one byte."""
    if content.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        yield content.decode("utf-32", errors="replace")
    for start in (0, 1):
        for encoding in ("utf-16-le", "utf-16-be"):
            yield content[start:].decode(encoding, errors="replace")


def _findings(text: str) -> list[Finding]:
    """Each value of a known form in `text`, in its order, named by the first of `FORMS` it matches."""
    taken: list[list[tuple[int, int]]] = []
    for form in FORMS:
        spans = [match.span() for match in _matches(form, text)]
        taken.append([span for span in spans if not _overlaps(span, taken)])
    values = sorted(
        (start, form.name)
        for form, spans in zip(FORMS, taken, strict=True)
        for start, _ in spans
    )
    found: list[Finding] = []
    line, at = 1, 0
    for start, name in values:
        line += text.count("\n", at, start)
        at = start
        found.append(Finding(name, line))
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
    """The matches of `form` in `text`, as `finditer` finds them, but for the harmless ones."""
    for match in _tried(form, text):
        if form.harmless is None or not form.harmless.fullmatch(match[0]):
            yield match


def _tried(form: SecretForm, text: str) -> Iterator[re.Match[str]]:
    if form.starts is None or form.run is None:
        yield from form.pattern.finditer(text)
        return
    at = 0
    while (start := form.starts.search(text, at)) is not None:
        match = form.pattern.match(text, start.start())
        run = form.run.match(text, start.end())
        if match is not None:
            yield match
            at = match.end()
        else:
            at = start.end() if run is None else run.end()
