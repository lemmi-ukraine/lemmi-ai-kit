"""Acquire a local folder for practice-inventory: list it, sort it, copy it by allowlist, read its settings by name only.

A local agent harness, or one scope of a team's own configuration (onboarding), holds
credentials beside the files a reader may see: settings `env`, hook commands, MCP server
arguments, token files, a home folder's credential files. This one program does the whole
acquisition, so no list of paths passes between tools that split a line differently, and no
value from the folder's configuration reaches a file the readers or the model read, but the
words of a project's or a harness's Codex command rules, each a plain word.

    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-inventory$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/acquire_local.py" harness '<harness folder>' "<tmp>")
    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-inventory$' SKILL.md && git -C '<repository root>' -c core.fsmonitor= ls-files -z --cached --others --exclude-standard > "<tmp>/project-files.z" && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/acquire_local.py" project '<repository root>' "<tmp>")
    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-inventory$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/acquire_local.py" user '<home folder>' "<tmp>" --project '<repository root>')
    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-inventory$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/acquire_local.py" personal '<repository root>' "<tmp>")

The line runs in a subshell that moves into the skill's own folder and checks that it is there
(with the variable unset, `cd "/"` finds no SKILL.md, and the name check stops the line before uv
starts), then runs this program in Python's isolated mode (`-I -S`) with only the search path and
the home folder passed on (`env -i`). Every folder is therefore given as an absolute path, in
single quotes, and a relative one stops the run.

**Listing.** A harness: every file below the folder, its paths starting with the folder's own
name; never a host's user-level folder (`.claude`, `.codex`, `.gemini`, `.kiro`, in any letter
case), the home folder or a folder above it. The project scope: the files the printed
`git ls-files -z` wrote
to `<tmp>/project-files.z` (NUL-separated, so no name is quoted or split; the repository's file
monitor off; deleted once read, as it holds every name raw), each checked below the root as any
other, that census rows 03 to 10 match
in any letter case, less the personal files, and each link where those rows name a folder's files
(`.claude/skills`), skipped as a link. The user scope: the user-level paths of
`USER_PATHS` below the home folder, of `.codex/rules` only the rules files. The personal scope:
every `CLAUDE.local.md` and
`settings.local.json` below the repository root, and every link there, listed and not
followed. A folder or file named `.git` is never listed, at any depth. Every folder is walked
one name at a time from the root, never through a link (on POSIX each folder is opened by a
descriptor relative to its parent, with `O_NOFOLLOW`; elsewhere each path is checked by
`lstat` and `realpath` before it is opened), so nothing outside the root is listed, read or
copied. A source folder that cannot be listed stops the run.

**Names.** A name holding a control character (C0, C1, DELETE, a tab, a line feed, a carriage
return), a line or paragraph separator, a backslash, bytes that are not UTF-8, or a quote, a
dollar sign or a backtick (shell syntax a printed line could run) is never read, copied or
walked: it is listed in escaped form (`\\uXXXX`, `\\xNN`) and skipped, so every list keeps one
path a line. A name holding a token of a known shape (also in its `visible()` form), a
`user:password@` or a credential word with a value (`NAME_CREDENTIAL`) is skipped the same way
and listed with that part (a credential word's from the word to the end of that name), or the
whole name, as `[redacted N]`.

**Sorting,** each listed path once, in this order: a settings or hook or MCP definition file
(census rows 09 and 10, Codex's `.rules` files under `.codex/rules/` among them, and
`DEFINITIONS`, also under a backup or example suffix such as
`.bak`, `~` or `.example`, and each listed file a plugin manifest names as its hooks, MCP or
LSP servers, the manifest's path in any letter case), matched in any letter case, is read by
name only; a path on one of the scope's copy rows (a harness: rows 03 to 08, 11 to 15 and 17;
the project: 03 to 08; the user and personal scopes: 03 to 07) or in a skill's folder (a
folder holding a `SKILL.md`: a skill takes its whole folder), and on no `NEVER_COPY` pattern
matched in any letter case, is on a copy row; every other path is left out. A harness's rows
are matched on its paths below its own folder, so the folder's name (`tools`, `src`) puts no
file on a row; the settings and never-copy patterns are matched with the name too, so a name
can only take a file out of the copy.

**Copying, by allowlist.** Only a Markdown or plain-text file (`.md`, `.mdc`, `.markdown`,
`.txt`, `.cursorrules`) on a copy row is copied, and only a regular file with one link, at most
`SIZE_CAP` bytes, opened without following a link and without blocking, the same file the walk
saw. A link, a folder reached through one, a hard link, a FIFO or other special file, a file
inside a git folder under any name (a folder holding `HEAD`, `objects` and `refs`), a file
whose bytes hold a private key, a cloud or registry credential, a token field or a token of a
known shape (`CREDENTIAL_CONTENT`, UTF-16 text decoded first, then each line again with its
zero-width and other invisible format characters removed, its tag characters read as the ASCII
they stand for and its `%xx` escapes decoded; the reason names the line), a text file that is
not UTF-8 (a UTF-16 or UTF-32 file, a NUL, bytes that do not decode), and a file of the bindings
file's name are skipped with the reason. A Markdown or text file that is structured data as a
whole (it parses as JSON, with comments and trailing commas, or TOML, into a table or an array
that is not empty, whatever its keys) or configuration (JSON5's bare keys or a YAML mapping,
holding a hook, MCP, LSP or settings key such as `env` or `apiKeyHelper`) is read by name only.
Every other file on a copy row (a
script, code, JSON, YAML, TOML, a file with no extension or a backup suffix) is never copied:
one that holds hooks, MCP or LSP servers (parsed as JSON or TOML whatever its name, else
searched for such a key) is read by name only, and the rest is skipped, "not a Markdown or
plain-text file". Each line of a copied file that looks like a credential of no known shape, as
written or in its `visible()` form (`WARNINGS`: a password, passphrase, secret, token or `_KEY`
with a value, a `user:password@` URL, a bearer token), is written to `warnings.txt` by path and
line, never its value: the copy keeps the team's text. Those warnings are best-effort: no
keyword list finds every credential a team pasted into its own text.

**A frontmatter is copied by allowlist too.** Of a file that opens with `---`, only a top-level
`name:` and `description:` line whose value is a one-line scalar is kept, and only while no
earlier line could leave a quoted scalar or a flow collection open; every other line becomes
one comment, and each dropped top-level key is named in the bindings file (a hook or MCP server
key by its first-level keys, a line that is no key printing `-`). A frontmatter that is not
plain lines (an indented start, a line at the margin that is not a plain key, `...`, an anchor,
alias, tag, quoted or explicit key at the margin, a control character, a line break YAML 1.1
reads, an opening line with more than `---`, a form feed or another character a host may trim
before it, a `---` right below the opening one) is left out of the copy whole. A quote, a `#` or a tag inside a flow on a key's line leaves it open. Each file is
written into a copy folder that was empty, created without following a link and refused when
its real path is not inside that folder.

**Reading by name only** writes the bindings file, a Markdown table `| Kind | Name | File |
Detail |`: per hook the event and the matcher, never its program; per MCP server its name,
transport, the program only when it is a known launcher (`LAUNCHERS`), and the names of its
environment variables; per settings file the names of its `env` entries and its
`enabledPlugins` keys with true or false; per Codex command rule (each `prefix_rule(...)` call
of a `.rules` file under `.codex/rules/`, parsed by `ast.parse` with its warnings silenced and
never run) its command words, each a plain word (`WORD`) or `-`, the whole name `-` when any word
or alternative is, and its decision, `allow` when it names none, never its justification or
examples, and of the person's own rules (the user scope's, and in any scope a file that is the
same file as one below `~/.codex/rules`, links followed) only the count of a file's rules and of
their decisions, never a word; from `.claude.json` the user's servers and those of
`--project`, never another project's (a line `left out: ...` on standard error gives their
count). Never a value, an argument (a command rule's words aside), a URL, a header or a link's
target: a name that is not a plain string or looks like a key prints `-`, and so does a command
rule's word that looks like one without its dashes, without a short flag's letter
(`-p<password>`) or in a piece between `.`, `_`, `+` and `-`, or that holds a credential word with
a value (`NAME_CREDENTIAL`). A file it cannot read or parse, an
entry of a shape it does not know (a `prefix_rule` call with an argument Codex does not document,
or one given twice), a file it finds nothing in, a rules file over `RULES_CAP` and a statement in
one that is no `prefix_rule` call get an `unread` row with the reason.

**Writes** `<tmp>/lists/<scope>/` (`listed.txt`, `copy.txt`, `settings.txt`, `left-out.txt`:
one path a line, each listed path in exactly one of the last three; `skipped.txt`: a path, a
tab and the reason, for every path not read for a reason other than the sort; `reduced.txt`:
each copied file whose frontmatter lost a line; `warnings.txt`: a path, `:`, the line in the
copy, a tab and the kind; `patterns.txt`: the patterns used), the copy in `<tmp>/src/<name>` (a
harness), `<tmp>/src/project`, `<tmp>/src/user` or `<tmp>/src/user/project` (the personal
files), and `bindings.md` in that copy folder. Each folder below `<tmp>` and each file is
created without following a link, in folders that were empty. Standard output: the counts and
the three places.

Exit codes: 0 acquired (each path skipped or left out is listed with its reason); 2 stopped:
a usage error, Python older than 3.11, a folder given as a relative path, a source or
temporary folder that is missing, cannot be listed or overlaps the other (a source given as a
link is followed: `/var` is one on macOS), a harness that is a user-level or home folder, a
home folder that cannot be found where a harness or a Codex rules file needs it, a
link or a file where the run makes a folder below `<tmp>`, a copy or lists folder that is not
empty, no git listing for the project scope, or an error the program did not foresee. Nothing
is printed from a file's contents.

Where the platform has no `O_NOFOLLOW` (Windows), the path-checked read looks at the path again
after the open and refuses a file that is now a link or another file, and a file whose identity
the walk could not take is refused; a link swapped in and out again between the open and that
look is the one case it cannot see.

The standard library only; it imports nothing from the source and starts no program: the
project's one git listing is the printed command's, run before it. Its tests, from the kit's
repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_acquire_local.py"
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import errno
import json
import os
import posixpath
import re
import shlex
import stat
import sys
import unicodedata
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import cast


def too_old(major: int, minor: int) -> bool:
    """Whether a Python version is older than 3.11, the oldest this program is written for."""
    return (major, minor) < (3, 11)


# An older interpreter stops here, before any line it would read differently: cannot-measure.
if too_old(sys.version_info.major, sys.version_info.minor):
    sys.stderr.write("stopped: Python 3.11 or later is needed\n")
    raise SystemExit(2)

GIT = ".git"
# Where the printed `git ls-files -z` writes the project's files, for the project scope.
PROJECT_LISTING = "project-files.z"
SIZE_CAP = 8 * 1024 * 1024
BINDINGS = "bindings.md"
HOST_FOLDERS = frozenset({".claude", ".codex", ".gemini", ".kiro"})
PERSONAL_NAMES = frozenset({"CLAUDE.local.md", "settings.local.json"})
# Matched in any letter case, as PROJECT_RE is: a host on a case-blind disk opens `claude.local.md`
# as its personal file, so the project scope never takes one and the personal scope lists it.
PERSONAL_FOLDED = frozenset(name.casefold() for name in PERSONAL_NAMES)
USER_PATHS = (
    ".claude/CLAUDE.md",
    ".claude/rules",
    ".claude/skills",
    ".claude/agents",
    ".claude/commands",
    ".codex/AGENTS.md",
    ".codex/AGENTS.override.md",
    ".gemini/GEMINI.md",
    ".kiro/steering",
    ".claude/settings.json",
    ".claude.json",
    ".codex/config.toml",
    ".codex/rules",
    ".gemini/settings.json",
    ".kiro/settings/mcp.json",
)
# The census rows of host-surfaces.md, section 4, numbers 03 to 17. A test keeps them equal
# to that table, so the census and the copy sort a path alike.
ROWS = {
    "03": r"(^|/)skills/|(^|/)SKILL\.md$",
    "04": r"(^|/)(AGENTS(\.override)?|CLAUDE(\.local)?|GEMINI)\.md$|(^|/)\.github/copilot-instructions\.md$",
    "05": r"(^|/)\.(claude|cursor)/rules/|(^|/)\.github/instructions/|(^|/)\.kiro/steering/|(^|/)\.cursorrules$",
    "06": r"(^|/)\.(claude|github|codex|gemini|kiro)/agents/|(^|/)agents/[^/]+\.md$",
    "07": r"(^|/)\.(claude|gemini|codex)/(commands|prompts)/|(^|/)\.github/prompts/|(^|/)commands/[^/]+\.(md|toml)$",
    "08": r"(^|/)hooks/|(^|/)hooks\.json$",
    "09": r"(^|/)\.?mcp\.json$|(^|/)\.lsp\.json$",
    "10": r"(^|/)\.claude/settings(\.local)?\.json$|(^|/)\.claude\.json$|(^|/)\.codex/config\.toml$|(^|/)\.codex/rules/.+\.rules$|(^|/)\.gemini/settings\.json$|(^|/)\.kiro/settings/|(^|/)\.[a-z]+-plugin/",
    "11": r"(^|/)\.github/workflows/|(^|/)\.gitlab-ci\.yml$|(^|/)\.circleci/|(^|/)Jenkinsfile$",
    "12": r"(^|/)(CHANGELOG|CHANGES|HISTORY|RELEASE[-_]?NOTES)[^/]*$",
    "13": r"(^|/)(tests?|evals?|__tests__)/|(^|/)test_[^/]+$|(^|/)[^/]+(_test|\.test|\.spec)\.[^/]+$",
    "14": r"(^|/)(scripts|bin|tools)/|(^|/)(Makefile|justfile)$",
    "15": r"(^|/)docs?/|(^|/)(README|CONTRIBUTING|SECURITY)[^/]*$|(^|/)(adr|decisions)/",
    "16": r"(^|/)[^/]+\.(toml|ya?ml|json|ini|cfg)$|(^|/)\.[^/]+rc$",
    "17": r"(^|/)(src|lib|pkg|cmd|internal|app)/|\.(py|ts|js|go|rs|java|rb|cs|kt|swift|c|cpp|h)$",
}
COPY_ROWS = {
    "harness": ("03", "04", "05", "06", "07", "08", "11", "12", "13", "14", "15", "17"),
    "project": ("03", "04", "05", "06", "07", "08"),
    "user": ("03", "04", "05", "06", "07"),
    "personal": ("03", "04", "05", "06", "07"),
}
PROJECT_ROWS = ("03", "04", "05", "06", "07", "08", "09", "10")
# Hook and MCP definition files under any name a host gives them, read by name only.
DEFINITIONS = (
    r"(^|/)[^/]*hooks[^/]*\.json$",
    r"(^|/)hooks/(.*/)?[^/]+\.(json|jsonc|json5|ya?ml|toml)$",
    r"\.hook$",
    r"(^|/)\.kiro/hooks/",
    r"(^|/)[^/]*mcp[^/]*\.(json|jsonc|ya?ml|toml)$",
    r"(^|/)gemini-extension\.json$",
)
# A backup, editor or example copy of a file: its name is matched again without the suffix.
BACKUP_SUFFIX = re.compile(
    r"(\.(bak|backup|old|orig|example|sample|dist|template|tmpl|save|swp)|~)$", re.I
)
# The only files ever copied: instruction and skill text (Markdown and plain text).
TEXT_NAME = re.compile(r"\.(md|mdc|markdown|txt)$|(^|/)\.cursorrules$", re.I)
# Codex's command rules, as census row 10 names them; a listed backup or example copy is read too.
RULES = re.compile(r"(^|/)\.codex/rules/.+\.rules$", re.I)
# Bounds the parse of any text: the parser's memory grows with the square of a dotted name's
# length, up to 1.5 GB for the heaviest file of this size found. A real rules file is tens of
# lines.
RULES_CAP = 32 * 1024
# The arguments Codex documents: a call with any other is unread, so a misspelled `decision` never
# reads as `allow`.
RULE_KEYS = frozenset({"pattern", "decision", "justification", "match", "not_match"})
# The decisions Codex documents; any other string is whatever the file's author wrote.
DECISIONS = frozenset({"allow", "prompt", "forbidden"})
# A command rule's word: a plain program, subcommand or flag name, so no path or URL. A host name
# still passes, and so can a password that is short, lacks letters or digits, or is broken up by
# marks such as dots or dashes (`plain_word`).
WORD = re.compile(r"-{0,2}[A-Za-z0-9][A-Za-z0-9._+-]{0,39}")
# Never copied, whatever row the path is on: credential, token, history and cache files.
NEVER_COPY = (
    r"(^|/)\.env[^/]*$",
    r"\.env$",
    r"\.env\.[^/]*$",
    r"(^|/)\.(npmrc|pypirc|netrc|pgpass|git-credentials|dockercfg|vault-token|yarnrc\.yml)$",
    r"(^|/)\.(s3cfg|terraformrc|my\.cnf|boto)$",
    r"(^|/)(terraform\.rc|rclone\.conf|settings-security\.xml)$",
    r"(^|/)\.m2/settings\.xml$",
    r"(^|/)_netrc$",
    r"(^|/)\.docker/config\.json$",
    r"(^|/)(gh[-_.]?)?hosts\.ya?ml$",
    r"(^|/)kubeconfig[^/]*$",
    r"(^|/)\.kube/",
    r"(^|/)\.(aws|ssh|gnupg)/",
    r"(^|/)\.claude\.json$",
    r"(^|/)auth\.json$",
    r"service[-_]?account[^/]*\.json$",
    r"(^|/)[^/]*(credential|secret|password|passwd|creds)[^/]*$",
    r"(^|/)[^/]*(token|api[-_]?key)[^/]*\.(json|txt|ya?ml|toml|ini|cfg|conf)$",
    r"(^|/)[^/]*(token|api[-_]?key)[^/.]*$",
    r"\.(pem|key|p8|p12|pfx|jks|keystore|ppk|tfvars|tfstate)$",
    r"(^|/)id_[^/]*$",
    r"\.jsonl$",
    r"(^|/)(history|transcripts?|sessions|cache|\.cache|logs)/",
    r"\.(log|sqlite3?|db)$",
    r"(^|/)\.(claude|codex|gemini|kiro)/(projects|plugins|todos|shell-snapshots|statsig|tmp|ide|backups)/",
)
# Contents that make a file a credential whatever its name; the reason is printed, never the bytes.
CREDENTIAL_CONTENT = (
    (rb"PRIVATE KEY( BLOCK)?-----", "holds a private key"),
    # The first and the last line of an SSH2 key; the first line of a PuTTY key, the one above its
    # private part and those below it. The number or the code behind a name is part of the shape, so
    # a text about these lines is copied.
    (
        rb"---- (?:BEGIN|END) SSH2 [A-Z0-9 ]*PRIVATE KEY ----|PuTTY-User-Key-File-[0-9]+:"
        rb"|(?<![\w-])Private-(?:Lines:[ \t]*[0-9]|(?:MAC|Hash):[ \t]*[0-9A-Fa-f]{16})",
        "holds a private key",
    ),
    (rb'"type"\s*:\s*"service_account"', "holds a service-account key"),
    (rb'"type"\s*:\s*"authorized_user"', "holds a cloud credential"),
    (rb'"auths"\s*:\s*\{', "holds a registry credential"),
    (rb'"private_key(_id)?"\s*:', "holds a private key field"),
    (rb'"(refresh_token|client_secret)"\s*:', "holds a token field"),
    # `[ \t]*`, not `\s*`, at a line's start: `\s` crosses line ends, which is quadratic on a run
    # of blank lines.
    (
        rb"(?m)^[ \t]*(oauth_token|npmAuthToken|client-key-data)\s*[:=]",
        "holds a token field",
    ),
    (rb"(?i)aws_secret_access_key\s*[:=]", "holds a token field"),
    (
        rb"(?i)authorization[\"']?\s*[:=]\s*[\"']?bearer\s+[A-Za-z0-9._~+/=-]{16,}",
        "holds a token field",
    ),
    (rb"_authToken\s*=", "holds a token field"),
    (
        rb"(?<![A-Za-z0-9])(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,}|glpat-[A-Za-z0-9_-]{20,})",
        "holds a token of a known shape",
    ),
    (
        rb"(?<![A-Za-z0-9])(xox[abprs]-[A-Za-z0-9-]{10,}|xoxe[.-][A-Za-z0-9-]{10,}|(AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35})",
        "holds a token of a known shape",
    ),
    (
        rb"(?<![A-Za-z0-9])(sk-[A-Za-z0-9]{20,}|sk-(proj|ant|svcacct|admin)-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36}|pypi-[A-Za-z0-9_-]{50,})",
        "holds a token of a known shape",
    ),
    (
        rb"(?<![A-Za-z0-9])((sk|rk)_(live|test)_[A-Za-z0-9]{16,}|hf_[A-Za-z0-9]{30,}|GOCSPX-[A-Za-z0-9_-]{10,})",
        "holds a token of a known shape",
    ),
    # DigitalOcean, SendGrid (69 characters: the key's ID has 22, so 43 are left for the second part).
    (
        rb"(?<![A-Za-z0-9])(do[opr]_v1_[A-Za-z0-9]{32,}|SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43})",
        "holds a token of a known shape",
    ),
    # Shopify: every prefix that its own CLI redacts. Shopify states 32 characters after the first
    # four, and none for the others: its scanner asks for 16. `atkn_` can hold dots.
    (
        rb"(?<![A-Za-z0-9])(shp(at|ca|pa|ss)_[A-Za-z0-9]{32,}|shp(rt|sb|tka|ua)_[A-Za-z0-9]{16,}|atkn_[A-Za-z0-9._~+/=-]{32,})",
        "holds a token of a known shape",
    ),
    (
        rb"(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
        "holds a JSON web token",
    ),
)
# A name holding a token of a known shape (the shapes above) or a `user:password@host`.
NAME_SECRET = re.compile(
    "|".join(
        pattern.decode("ascii")
        for pattern, reason in CREDENTIAL_CONTENT
        if reason in ("holds a token of a known shape", "holds a JSON web token")
    )
    + r"|[^/:@\s]+:[^/@\s]{3,}@[A-Za-z0-9.-]+"
)
NAME_SECRET_PROBLEM = "a credential of a known shape in its name"
# A name holding a credential word with a value: after `=` or `:`, or after `-`, `_` or a blank a
# run of six or more letters and digits holding both (`deploy-token-a1b2c3`, not `token-refresh`).
NAME_CREDENTIAL = re.compile(
    r"(?i)(?<![a-z])(passw(?:or)?d|pwd|pass(?:phrase)?|secret|token|api[-_]?key|key|creds?"
    r"|credentials?|auth)(?:[=:][^/]{3}|[-_ ](?=[a-z0-9]*[0-9])(?=[a-z0-9]*[a-z])[a-z0-9]{6})"
)
# What a list redacts of such a name: from the credential word to the end of that name (the path
# part up to the next `/`), its extension included, so no character of the value is listed. The
# match above stops a few characters into the value, enough to see one; redacting only that much
# listed `password=CorrectHorse9Battery.md` as `[redacted 1]rectHorse9Battery.md`.
NAME_CREDENTIAL_TO_END = re.compile(NAME_CREDENTIAL.pattern + r"[^/]*")
NAME_CREDENTIAL_PROBLEM = "a credential word and a value in its name"
# Shell syntax a printed line could run when a name is written into it: quotes, `$`, a backtick.
SHELL_SYNTAX = frozenset("'\"`$")
SHELL_PROBLEM = "a quote, a dollar sign or a backtick in its name"
# Lines of a copied file that look like a credential of no known shape; reported by line only.
# Each repeat is bounded or follows a fixed word, so a long line is read in linear time.
WARNINGS = (
    (
        re.compile(
            r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]{0,30}://[^\s/:@]*:[^\s/@]+@"
        ),
        "a password in a URL",
    ),
    (
        re.compile(
            r"(?i)(passw(or)?d|passphrase|pwd|(?<![a-z])pass(?![a-z])|secret|token|credential"
            r"|api[-_]?key|[a-z0-9]_key|auth[-_]?token|authorization)[a-z0-9_.-]{0,40}[\"']?"
            r"[ \t]*(:|=>?)[ \t]*[\"']?(?=[^\s\"'<>${}]*[A-Za-z])[^\s\"'<>${}]{4}"
        ),
        "a credential word with a value",
    ),
    # After a blank (a netrc line, a command's `--password` option), a value with a digit and a
    # letter, so prose (`the password is rotated`) is not warned.
    (
        re.compile(
            r"(?i)(?<![a-z])(passw(or)?d|passphrase|secret|token|api[-_]?key)[ \t]+"
            r"(?=[^\s\"'<>${}]*[A-Za-z])(?=[^\s\"'<>${}]*[0-9])[^\s\"'<>${}]{6}"
        ),
        "a credential word with a value",
    ),
    (re.compile(r"(?i)\bbearer[ \t]+[A-Za-z0-9._~+/=-]{8}"), "a bearer token"),
)
# A whole text file is configuration when its top level holds one of these keys (any letter case).
CONFIG_KEYS = frozenset(
    key.lower()
    for key in (
        "hooks",
        "mcpServers",
        "mcp_servers",
        "mcp-servers",
        "lspServers",
        "env",
        "apiKeyHelper",
        "awsAuthRefresh",
        "awsCredentialExport",
        "otelHeadersHelper",
        "statusLine",
        "permissions",
        "enabledPlugins",
        "extraKnownMarketplaces",
        "servers",
        "context_servers",
        "projects",
    )
)
# A key of a JSON5 object (quoted or bare), and a key line at a YAML document's margin. A key
# starts where no letter, digit or quote stands before it, so a long word is read once, not
# again from each of its letters.
FLOW_KEY = re.compile(
    r"(?<![A-Za-z0-9_\"'-])[\"']?([A-Za-z_][A-Za-z0-9_-]*)[\"']?[ \t]*:"
)
YAML_KEY_LINE = re.compile(r"[\"']?([A-Za-z_][A-Za-z0-9_.-]*)[\"']?[ \t]*:(?:[ \t]|$)")
# A token may be written with `%xx` escapes, or split by an invisible character: a format
# character (Cf), a variation selector, the combining grapheme joiner or a filler.
# This is the smallest of the pack's four sets of such characters; the comment at
# INVISIBLE_CATEGORIES in practice-fit's check_catalogue.py compares them: read it before a change.
PERCENT_ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")
IGNORABLE = (
    frozenset({0x34F, 0x115F, 0x1160, 0x3164, 0xFFA0})
    | frozenset(range(0xFE00, 0xFE10))
    | frozenset(range(0xE0100, 0xE01F0))
)
# A tag character U+E0020 to U+E007E stands for the ASCII character of its low byte, and renders
# as nothing: a token can be written in them whole.
TAG_ASCII = range(0xE0020, 0xE007F)
TAG_BASE = 0xE0000
# A JSON or TOML table with one of these keys at its top level, or a value holding an LSP
# server's `extensionToLanguage` or any server's `command`, defines hooks or servers; the
# patterns read a file that does not parse (YAML: such a key at any depth).
DEFINITION_KEYS = frozenset(
    {"hooks", "mcpServers", "mcp_servers", "mcp-servers", "lspServers"}
)
DEFINITION_WORDS = rb"(hooks|mcpServers|mcp_servers|mcp-servers|lspServers)"
TOML_DEFINITION = re.compile(
    rb"(?m)^[ \t]*(\[+[ \t]*)?[\"']?" + DEFINITION_WORDS + rb"[\"']?\s*[\].=]", re.I
)
JSON_DEFINITION = re.compile(rb'"' + DEFINITION_WORDS + rb'"\s*:', re.I)
MANIFEST = re.compile(r"(^|/)\.[a-z]+-plugin/[^/]+\.json$", re.I)
# Such a key anywhere a YAML mapping can hold it: after the indentation, a `{`, a `,`, a `- `,
# a `? ` or a tag. A tag ends at the next `!` too, so a run of them is read once.
NESTED_KEY = re.compile(
    r"(^|[{,]|[-?]\s|![^\s!]*\s)\s*[\"']?(hooks|mcpServers|mcp_servers|mcp-servers|lspServers)[\"']?\s*:",
    re.I,
)
# A key YAML reads differently from its text: an escaped double-quoted one, or an explicit `?` key.
# The text before the first backslash holds none, so a run of backslashes is read once.
HIDDEN_KEY = re.compile(r"(^|[{,]|-\s)\s*\"[^\"\\]*\\[^\"]*\"\s*:|^\s*\?(\s|$)")
# A first-level name of a frontmatter block: a key (`db:`), or a list item that is one; any other
# line (a plain scalar, a value) prints `-`.
BLOCK_NAME = re.compile(r"(?:-[ \t]+)?[\"']?([^\"':#\s]+)[\"']?[ \t]*:(?:[ \t].*)?")
YAML_NAME = re.compile(r"\.ya?ml$", re.I)
TOML_NAME = re.compile(r"\.toml$", re.I)
JSON_NAME = re.compile(r"\.(json|jsonc|json5|hook)$", re.I)

# A frontmatter, read as plain lines: YAML 1.2's line breaks, a plain key at the margin, the two
# keys kept, and the characters that open something other than a plain scalar.
LINE_BREAK = re.compile(rb"\r\n|\r|\n")
# The value is taken whole and its trailing blanks stripped after: a lazy value before `[ \t]*`
# is quadratic on a run of blanks.
PLAIN_KEY = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)[ \t]*:(?:[ \t]+(.*))?")
KEPT_KEYS = ("name", "description")
INDICATORS = frozenset("-?:,[]{}#&*!|>'\"%@`")
BLOCK_SCALAR = re.compile(r"[|>][0-9+-]*([ \t]+#.*)?")
TRAILING_COMMENT = re.compile(r"([ \t]+#.*)?")
# Inside a flow, a quote, a comment or a tag can hide its closing bracket (PyYAML reads `!t]` as
# one tag).
FLOW_HIDES = frozenset("\"'#!")
BYTE_ORDER_MARK = chr(0xFEFF)
HOOK_KEYS = frozenset({"hooks"})
SERVER_KEYS = frozenset({"mcpservers", "mcp_servers", "mcp-servers"})
KEY_ROW = "a frontmatter key, its value left out of the copy"
BLOCK_ROW = "in frontmatter, its values left out of the copy"

# Names in the bindings file: a plain shape, never a value (a command rule's words aside, each a
# plain word).
TRANSPORTS = frozenset({"stdio", "http", "sse", "streamable-http", "ws"})
# A hook entry's type, printed only from this list; its command never.
HOOK_TYPES = frozenset({"command", "prompt", "agent", "http", "askAgent", "runCommand"})
# An MCP server's program, printed only when it is one of these launchers.
LAUNCHERS = frozenset(
    {
        "npx",
        "npm",
        "pnpm",
        "pnpx",
        "yarn",
        "bun",
        "bunx",
        "deno",
        "node",
        "uv",
        "uvx",
        "pipx",
        "python",
        "python3",
        "docker",
        "podman",
        "java",
        "go",
        "ruby",
        "dotnet",
        "sh",
        "bash",
        "zsh",
        "pwsh",
        "powershell",
        "cmd",
    }
)
PLAIN = re.compile(r"[A-Za-z][A-Za-z0-9._+-]{0,39}")
NAME = re.compile(r"[A-Za-z0-9@][A-Za-z0-9._@/+-]{0,79}")
MATCHER = re.compile(r"[A-Za-z0-9_.*|()^$+-]{1,80}")
ENVNAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
KEYLIKE = re.compile(
    r"(sk|pk|rk|ghp|gho|ghs|ghu|github_pat|glpat|xox[abpr])[-_]|AKIA[0-9A-Z]{4}|AIza|eyJ"
)
EXTENSIONS = frozenset(
    {
        "sh",
        "bash",
        "zsh",
        "py",
        "js",
        "mjs",
        "cjs",
        "ts",
        "rb",
        "pl",
        "ps1",
        "cmd",
        "bat",
        "exe",
        "jar",
        "php",
        "lua",
    }
)

DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
READ_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
    | getattr(os, "O_BINARY", 0)
)
WRITE_FLAGS = (
    os.O_WRONLY
    | os.O_CREAT
    | os.O_EXCL
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_BINARY", 0)
)
# Folders opened by a descriptor relative to their parent, so no name is resolved twice.
FD_SAFE = (
    os.open in os.supports_dir_fd
    and os.stat in os.supports_dir_fd
    and os.mkdir in os.supports_dir_fd
    and os.scandir in os.supports_fd
    and hasattr(os, "O_NOFOLLOW")
    and hasattr(os, "O_DIRECTORY")
)
# Windows marks a junction, and every other reparse point, with this file attribute.
REPARSE_POINT = 0x400


class Stop(Exception):
    """The run cannot go on; the message says why and names no file's contents."""


class Unread(Exception):
    """A path that is not read, with the reason the lists give."""


def compiled(patterns: Sequence[str], flags: int = 0) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), flags)


SETTINGS_RE = compiled((ROWS["09"], ROWS["10"], *DEFINITIONS), re.I)
NEVER_COPY_RE = compiled(NEVER_COPY, re.I)
# In any letter case: a host on a case-blind disk opens `.claude/Settings.json` as its settings.
PROJECT_RE = compiled([ROWS[number] for number in PROJECT_ROWS], re.I)
COPY_RE = {
    scope: compiled([ROWS[n] for n in rows]) for scope, rows in COPY_ROWS.items()
}


# --- parsed JSON and TOML values ----------------------------------------------------------------


def mapping(value: object) -> dict[str, object] | None:
    """A parsed table as a dict, else None; JSON and TOML keys are always strings."""
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def array(value: object) -> list[object] | None:
    """A parsed array as a list, else None."""
    return cast("list[object]", value) if isinstance(value, list) else None


def items(value: object) -> list[object]:
    """A parsed array as a list, else an empty list."""
    return array(value) or []


def names_files(value: object) -> bool:
    """Whether a manifest's value names files: one path, or a list of them."""
    return isinstance(value, str) or array(value) is not None


# --- names --------------------------------------------------------------------------------------


def secret_in_name(name: str) -> str | None:
    """Why a name holds a credential, as written or once its hidden characters are read, or None."""
    for form in (name, visible(name)):
        if NAME_SECRET.search(form):
            return NAME_SECRET_PROBLEM
        if NAME_CREDENTIAL.search(form):
            return NAME_CREDENTIAL_PROBLEM
    return None


def name_problem(name: str) -> str | None:
    """Why a name cannot be carried one to a line, or None."""
    if name in ("", ".", ".."):
        return "an empty, . or .. name"
    for char in name:
        category = unicodedata.category(char)
        if category == "Cs":
            return "a name that is not UTF-8"
        if category in ("Cc", "Zl", "Zp") or char == "\\":
            return "a control character, a line break or a backslash in its name"
    found = secret_in_name(name)
    if found:
        return found
    if not SHELL_SYNTAX.isdisjoint(name):
        return SHELL_PROBLEM
    return None


# How many name parts the run has redacted, so each redacted name is listed apart.
REDACTED = [0]


def redaction() -> str:
    REDACTED[0] += 1
    return f"[redacted {REDACTED[0]}]"


def redact(_match: re.Match[str]) -> str:
    return redaction()


def escaped(name: str) -> str:
    """A name as the lists print it: a credential part as `[redacted N]` (a credential word with a
    value from the word to the end of its path part; the whole name when the credential shows
    only once its hidden characters are read), undecodable bytes as \\xNN, controls,
    backslashes, quotes, `$` and backticks as \\uXXXX."""
    shown = NAME_CREDENTIAL_TO_END.sub(redact, NAME_SECRET.sub(redact, name))
    if secret_in_name(shown):
        shown = redaction()
    out: list[str] = []
    for char in shown:
        code = ord(char)
        category = unicodedata.category(char)
        if category == "Cs" and 0xDC80 <= code <= 0xDCFF:
            out.append(f"\\x{code - 0xDC00:02x}")
        elif (
            category in ("Cc", "Zl", "Zp", "Cs") or char == "\\" or char in SHELL_SYNTAX
        ):
            out.append(f"\\u{code:04x}")
        else:
            out.append(char)
    return "".join(out)


def describe(error: BaseException) -> str:
    if isinstance(error, Unread):
        return str(error)
    strerror = error.strerror if isinstance(error, OSError) else None
    return strerror or type(error).__name__


def is_link(info: os.stat_result) -> bool:
    attributes: int = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & REPARSE_POINT)


def inside(path: str, folder: str) -> bool:
    """Whether `path` is `folder` or below it, both real paths."""
    path, folder = os.path.normcase(path), os.path.normcase(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def home_folder() -> str:
    """The person's home folder, or Stop: without it neither their own command rules nor a harness
    that is their home folder can be told. The printed line passes on `HOME` alone, empty when the
    shell has none. `expanduser` reads an empty one as `/`, so it is not asked then, and Python does
    not read `HOME` on Windows: `expanduser` gives `~` back there, so `HOME` is asked next."""
    given = os.environ.get("HOME")
    for path in (os.path.expanduser("~") if given != "" else "", given or ""):
        if os.path.isabs(path):
            return path
    raise Stop("the home folder cannot be found: HOME must hold its absolute path")


def same_folder(one: str, other: str) -> bool:
    """Whether two folder names from a settings file and the command line are the same real folder."""
    try:
        return os.path.normcase(os.path.realpath(one)) == os.path.normcase(
            os.path.realpath(other)
        )
    except (OSError, ValueError):
        return False


# --- reading below a root, never through a link ---------------------------------------------------


@dataclass
class Entry:
    """One listed path: its printed form, its names below the root, what the walk saw, and why it is not read."""

    shown: str
    parts: tuple[str, ...]
    device: int = 0
    inode: int = 0
    problem: str = ""


class Tree:
    """The files below one real folder, opened one name at a time and never through a link."""

    def __init__(self, root: str, fd_safe: bool) -> None:
        self.root = root
        self.fd_safe = fd_safe
        self.git_folders: dict[tuple[str, ...], bool] = {}

    def _folder_fd(self, parts: Sequence[str]) -> int:
        fd = os.open(self.root, DIR_FLAGS)
        try:
            for part in parts:
                child = os.open(part, DIR_FLAGS, dir_fd=fd)
                os.close(fd)
                fd = child
        except OSError as error:
            os.close(fd)
            if error.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK):
                raise Unread("a folder on its path is a link or not a folder") from None
            raise
        return fd

    def _folder_path(self, parts: Sequence[str]) -> str:
        path = self.root
        for part in parts:
            path = os.path.join(path, part)
            info = os.lstat(path)
            if is_link(info) or not stat.S_ISDIR(info.st_mode):
                raise Unread("a folder on its path is a link or not a folder")
        if os.path.normcase(os.path.realpath(path)) != os.path.normcase(path):
            raise Unread("its path leaves the source")
        return path

    def children(
        self, parts: Sequence[str]
    ) -> list[tuple[str, os.stat_result | OSError]]:
        found: list[tuple[str, os.stat_result | OSError]] = []

        def take(entries: Iterator[os.DirEntry[str]]) -> None:
            for entry in entries:
                try:
                    found.append((entry.name, entry.stat(follow_symlinks=False)))
                except OSError as error:
                    found.append((entry.name, error))

        if self.fd_safe:
            fd = self._folder_fd(parts)
            try:
                with os.scandir(fd) as entries:
                    take(entries)
            finally:
                os.close(fd)
        else:
            with os.scandir(self._folder_path(parts)) as entries:
                take(entries)
        return sorted(found, key=lambda item: item[0])

    def lstat(self, parts: Sequence[str]) -> os.stat_result:
        if self.fd_safe:
            fd = self._folder_fd(parts[:-1])
            try:
                return os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
            finally:
                os.close(fd)
        return os.lstat(os.path.join(self._folder_path(parts[:-1]), parts[-1]))

    def read(self, entry: Entry) -> bytes:
        """The bytes of the regular file the walk saw, at most SIZE_CAP of them."""
        parts = entry.parts
        if not entry.inode:
            raise Unread("its identity could not be taken, so a swap could not be seen")
        path = ""
        if self.fd_safe:
            folder = self._folder_fd(parts[:-1])
            try:
                fd = os.open(parts[-1], READ_FLAGS, dir_fd=folder)
            finally:
                os.close(folder)
        else:
            path = os.path.join(self._folder_path(parts[:-1]), parts[-1])
            fd = os.open(path, READ_FLAGS)
        with open(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise Unread("not a regular file")
            if (info.st_dev, info.st_ino) != (entry.device, entry.inode):
                raise Unread("changed since it was listed")
            if info.st_nlink > 1:
                raise Unread("a hard link")
            if path:
                # Where there is no O_NOFOLLOW (Windows), the open may have followed a link put in
                # the file's place: the path must still name this file, and not as a link.
                now = os.lstat(path)
                if is_link(now) or (now.st_dev, now.st_ino) != (
                    info.st_dev,
                    info.st_ino,
                ):
                    raise Unread("changed since it was listed")
            data = handle.read(SIZE_CAP + 1)
        if len(data) > SIZE_CAP:
            raise Unread(f"larger than {SIZE_CAP} bytes")
        return data

    def is_git_folder(self, parts: tuple[str, ...]) -> bool:
        if parts not in self.git_folders:
            try:
                kinds = dict(self.children(parts))
            except (OSError, Unread):
                kinds = {}
            self.git_folders[parts] = git_layout(kinds)
        return self.git_folders[parts]

    def git_folder_of(self, parts: tuple[str, ...]) -> tuple[str, ...] | None:
        for depth in range(1, len(parts) + 1):
            if self.is_git_folder(parts[:depth]):
                return parts[:depth]
        return None


def git_layout(kinds: dict[str, os.stat_result | OSError]) -> bool:
    """Whether a folder's entries are a git folder's: a file HEAD, folders objects and refs."""

    def kind(name: str, test: int) -> bool:
        info = kinds.get(name)
        return isinstance(info, os.stat_result) and stat.S_IFMT(info.st_mode) == test

    return (
        kind("HEAD", stat.S_IFREG)
        and kind("objects", stat.S_IFDIR)
        and kind("refs", stat.S_IFDIR)
    )


def entry_of(
    tree: Tree, shown: str, parts: tuple[str, ...], info: os.stat_result
) -> Entry:
    device, inode = info.st_dev, info.st_ino
    if not inode:
        # Windows: os.scandir gives no inode; the path's own lstat does.
        with contextlib.suppress(OSError, Unread):
            again = tree.lstat(parts)
            device, inode = again.st_dev, again.st_ino
    entry = Entry(shown, parts, device, inode)
    if is_link(info):
        # Never the target: a link's text is whatever its author wrote, a machine path included.
        entry.problem = "symlink, not followed"
    elif not stat.S_ISREG(info.st_mode):
        entry.problem = "not a regular file"
    elif info.st_nlink > 1:
        entry.problem = "a hard link"
    return entry


# --- listing ------------------------------------------------------------------------------------


@dataclass
class Walk:
    tree: Tree
    found: list[Entry] = field(default_factory=lambda: [])
    seen: set[str] = field(default_factory=lambda: set())
    keep: frozenset[str] | None = None  # names kept, casefolded; None keeps every name

    def add(self, entry: Entry) -> None:
        if entry.shown not in self.seen:
            self.seen.add(entry.shown)
            self.found.append(entry)

    def folder(self, parts: tuple[str, ...], shown: str, git_folder: str = "") -> None:
        try:
            children = self.tree.children(parts)
        except (OSError, Unread) as error:
            self.add(
                Entry(
                    shown,
                    (),
                    problem=f"a folder that cannot be listed: {describe(error)}",
                )
            )
            return
        if not git_folder and git_layout(dict(children)):
            git_folder = shown.rstrip("/")
        for name, info in children:
            if name == GIT:
                continue
            here, problem = (*parts, name), name_problem(name)
            if isinstance(info, OSError):
                self.add(
                    Entry(
                        shown + escaped(name),
                        (),
                        problem=f"cannot be read: {describe(info)}",
                    )
                )
            elif stat.S_ISDIR(info.st_mode) and not is_link(info):
                if problem:
                    self.add(
                        Entry(
                            f"{shown}{escaped(name)}/",
                            (),
                            problem=f"a folder not walked: {problem}",
                        )
                    )
                else:
                    self.folder(here, f"{shown}{name}/", git_folder)
            elif (
                self.keep is not None
                and name.casefold() not in self.keep
                and not is_link(info)
            ):
                # A link is listed whatever its name: it may stand for a folder of kept files.
                continue
            elif problem:
                self.add(Entry(shown + escaped(name), (), problem=problem))
            else:
                entry = entry_of(self.tree, shown + name, here, info)
                if git_folder and not entry.problem:
                    entry.problem = f"inside the git folder {git_folder}"
                self.add(entry)

    def path(self, parts: tuple[str, ...]) -> None:
        """One path below the root, each folder on it checked; a folder is walked whole."""
        for depth in range(1, len(parts) + 1):
            here = parts[:depth]
            shown = "/".join(here)
            try:
                info = self.tree.lstat(here)
            except FileNotFoundError:
                return
            except (OSError, Unread) as error:
                self.add(Entry(shown, (), problem=f"cannot be read: {describe(error)}"))
                return
            folder = stat.S_ISDIR(info.st_mode) and not is_link(info)
            if depth == len(parts) and folder:
                self.folder(here, shown + "/")
            elif depth == len(parts) or is_link(info):
                self.add(entry_of(self.tree, shown, here, info))
            if not folder:
                return


def project_listing(tmp: str) -> list[str]:
    """The paths the printed `git ls-files -z` wrote, NUL-separated, so none is quoted or split.

    The file is deleted once read: it holds every name as git wrote it, a credential in a name
    included, and the lists hold each such name redacted."""
    path = os.path.join(tmp, PROJECT_LISTING)
    try:
        fd = os.open(path, READ_FLAGS)
    except OSError as error:
        raise Stop(
            f"no git listing in <tmp>/{PROJECT_LISTING} ({describe(error)}): run the printed command whole"
        ) from None
    with open(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise Stop(f"<tmp>/{PROJECT_LISTING} is not a regular file")
        data = handle.read()
    os.unlink(path)
    return sorted(
        {raw.decode("utf-8", "surrogateescape") for raw in data.split(b"\0") if raw}
    )


def linked_folder(tree: Tree, shown: str, parts: tuple[str, ...]) -> bool:
    """Whether a path is a link where a census row names the files of a folder: git lists the link
    alone, as one path that no such row matches."""
    if not any(PROJECT_RE.search(shown + name) for name in ("/x.md", "/x.rules")):
        return False
    with contextlib.suppress(OSError, Unread):
        return is_link(tree.lstat(parts))
    return False


def list_project(walk: Walk, tmp: str) -> None:
    for path in project_listing(tmp):
        folder = path.endswith("/")
        parts = tuple(path.rstrip("/").split("/"))
        shown = "/".join(escaped(part) for part in parts) + ("/" if folder else "")
        if (
            GIT in parts
            or not (PROJECT_RE.search(shown) or linked_folder(walk.tree, shown, parts))
            or parts[-1].casefold() in PERSONAL_FOLDED
        ):
            continue
        problem = next((p for p in map(name_problem, parts) if p), None)
        if problem:
            walk.add(Entry(shown, (), problem=problem))
        elif folder:
            walk.add(
                Entry(
                    shown,
                    (),
                    problem="a folder git lists whole (an untracked nested repository), not walked",
                )
            )
        else:
            try:
                info = walk.tree.lstat(parts)
            except FileNotFoundError:
                walk.add(Entry(shown, (), problem="not found"))
                continue
            except (OSError, Unread) as error:
                walk.add(Entry(shown, (), problem=describe(error)))
                continue
            entry = entry_of(walk.tree, shown, parts, info)
            git_folder = walk.tree.git_folder_of(parts[:-1])
            if git_folder and not entry.problem:
                entry.problem = f"inside the git folder {'/'.join(git_folder)}"
            walk.add(entry)


# --- the names-only reader ----------------------------------------------------------------------


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def keyish(name: str) -> bool:
    stem = (
        name.rsplit(".", 1)[0]
        if name.rsplit(".", 1)[-1].lower() in EXTENSIONS
        else name
    )
    mixed = (
        len(name) >= 20 and re.search(r"[0-9]", name) is not None and "." not in name
    )
    word = (
        len(stem) >= 12
        and re.search(r"[0-9]", stem) is not None
        and re.search(r"[A-Za-z]", stem) is not None
        and re.search(r"[._/@+-]", stem) is None
    )
    return bool(KEYLIKE.match(name) or mixed or word)


def label(value: object, shape: re.Pattern[str] = NAME) -> str:
    if isinstance(value, str) and shape.fullmatch(value) and not keyish(value):
        return value.replace("|", "\\|")
    return "-"


def program(command: object) -> str:
    """A server's program: its first word after any `env` and `NAME=value` words, printed only
    when it is a known launcher, since any other word is whatever the file's author wrote."""
    try:
        words = shlex.split(command) if isinstance(command, str) else []
    except ValueError:
        return "-"
    while words and (
        words[0] == "env"
        or words[0].startswith("-")
        or re.match(r"[A-Za-z_][A-Za-z0-9_]*=", words[0])
    ):
        words = words[1:]
    name = PurePath(words[0]).name if words else ""
    return name if name in LAUNCHERS else "-"


def env(value: object) -> str:
    table = mapping(value)
    keys = [label(key, ENVNAME) for key in table] if table is not None else []
    keys = [key for key in keys if key != "-"]
    return ", env " + " ".join(keys) if keys else ""


def server(spec: dict[str, object]) -> str:
    kind = spec.get("type") or spec.get("transport")
    if not (isinstance(kind, str) and kind in TRANSPORTS):
        kind = "stdio" if "command" in spec else "http" if "url" in spec else "other"
    shown = kind + (
        ", program " + program(spec["command"]) if "command" in spec else ""
    )
    return shown + env(spec.get("env"))


Row = tuple[str, str, str]


def hook(where: str, entry: object) -> Row:
    """A hook entry's row: `command` when it runs one, never which, else its type from a list."""
    spec = mapping(entry)
    if spec is not None:
        if any(key in spec for key in ("command", "bash", "powershell")):
            return "hook", where, "command"
        if "type" in spec:
            kind = spec["type"]
            shown = kind if isinstance(kind, str) and kind in HOOK_TYPES else "-"
            return "hook", where, "type " + shown
    return "unread", where, "hook entry of an unknown shape"


def matcher(entry: object) -> str:
    spec = mapping(entry)
    value = spec.get("matcher", "*") if spec is not None else "*"
    return "*" if value == "" else label(value, MATCHER)


def hooks(event: object, entries: object) -> Iterator[Row]:
    listed = array(entries)
    if listed is None:
        yield "unread", label(event, PLAIN), "hook entries of an unknown shape"
        return
    for entry in listed:
        spec = mapping(entry)
        group = array(spec.get("hooks")) if spec is not None else None
        for one in group if group is not None else [entry]:
            yield hook(label(event, PLAIN) + " " + matcher(entry), one)


def named(path: str, key: str, value: object, files: set[str]) -> Iterator[Row]:
    base = posixpath.dirname(path)
    base = (
        posixpath.dirname(base)
        if re.search(r"(^|/)\.[a-z]+-plugin$", base, re.I)
        else base
    )
    folded = {path.casefold(): path for path in files}
    for item in [value] if isinstance(value, str) else items(value):
        found = (
            posixpath.normpath(posixpath.join(base, item))
            if isinstance(item, str)
            else None
        )
        if found is None:
            yield "unread", key, key + " of an unknown shape"
        elif found.casefold() in folded:
            kind = "hook" if key == "hooks" else "mcp"
            yield kind, "-", "in " + cell(folded[found.casefold()])
        else:
            yield "unread", key, "names a file outside the settings list"


def own_rules() -> set[tuple[int, int]]:
    """The device and inode of all that `~/.codex/rules` holds, links followed, each folder once."""
    found: set[tuple[int, int]] = set()
    waiting = [os.path.join(home_folder(), ".codex", "rules")]
    while waiting:
        path = waiting.pop()
        with contextlib.suppress(OSError):  # not there, or a link that leads nowhere
            info = os.stat(path)
            if (info.st_dev, info.st_ino) not in found:
                found.add((info.st_dev, info.st_ino))
                if stat.S_ISDIR(info.st_mode):
                    waiting += [os.path.join(path, name) for name in os.listdir(path)]
    return found


def plain_word(node: ast.expr) -> str:
    """One word, or `-`. A word may carry a value, so it is checked for a key without its dashes,
    without a short flag's letter (`-p<password>`) and piece by piece too, and for all that a
    file's name is refused for (`deploy-token-a1b2c3`)."""
    word = label(node.value, WORD) if isinstance(node, ast.Constant) else "-"
    forms = [word, word.lstrip("-"), re.sub(r"^-[^-]", "", word)]
    forms += re.split(r"[._+-]", word)
    return "-" if any(keyish(form) or secret_in_name(form) for form in forms) else word


def rule_word(node: ast.expr) -> str:
    """A pattern element: its word, or a union's words joined by `\\|`; `-` when any is not plain."""
    if isinstance(node, ast.List) and node.elts:
        words = [plain_word(item) for item in node.elts]
        return "-" if "-" in words else "\\|".join(words)
    return plain_word(node)


def command_rule(call: ast.Call) -> Row:
    """A `prefix_rule` call's row: its words and its decision; its other arguments are never read."""
    given = {keyword.arg: keyword.value for keyword in call.keywords}
    pattern = given.get("pattern")
    if (
        call.args
        or len(given) < len(call.keywords)  # one given twice
        or not given.keys() <= RULE_KEYS  # an unknown one, or a `**` argument
        or not isinstance(pattern, ast.List)
        or not pattern.elts
    ):
        return "unread", "-", "prefix_rule call of an unknown shape"
    words = [rule_word(node) for node in pattern.elts]
    named = given.get("decision")
    value = named.value if isinstance(named, ast.Constant) else None
    decision = value if isinstance(value, str) and value in DECISIONS else "-"
    return (
        "command rule",
        "-" if "-" in words else " ".join(words),
        "allow" if named is None else decision,
    )


def command_rules(data: bytes, counts_only: bool = False) -> list[Row]:
    """The rows of a Codex rules file, which is parsed and never run: one per `prefix_rule` call,
    or with `counts_only` one that counts them; then an `unread` row for what it cannot name."""
    if len(data) > RULES_CAP:
        return [("unread", "-", f"larger than {RULES_CAP} bytes")]
    try:
        # Decoded here: given bytes, the parser would take the codec the file's own text names.
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [("unread", "-", "not UTF-8 text")]
    try:
        # A parse warning would print the file's own text on standard error.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            body = ast.parse(text).body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        # The type alone: the message quotes the file.
        return [("unread", "-", type(error).__name__)]
    calls = [
        statement.value
        for statement in body
        if isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Call)
        and isinstance(statement.value.func, ast.Name)
        and statement.value.func.id == "prefix_rule"
    ]
    rows = [command_rule(call) for call in calls]
    rules = [row for row in rows if row[0] != "unread"]
    unread = [row for row in rows if row[0] == "unread"]
    others = len(body) - len(calls)
    if others:
        plural = "s" if others > 1 else ""
        unread.append(
            ("unread", "-", f"{others} statement{plural} other than a prefix_rule call")
        )
    if not calls:
        unread.append(("unread", "-", "no prefix_rule call"))
    if counts_only and rules:
        decisions = [row[2] for row in rules]
        plural = "s" if len(rules) > 1 else ""
        counts = (
            f"{len(rules)} rule{plural}: {decisions.count('allow')} allow, "
            f"{decisions.count('prompt')} prompt, {decisions.count('forbidden')} forbidden, "
            f"{decisions.count('-')} other"
        )
        rules = [("command rules", "-", counts)]
    return rules + unread


@dataclass
class Bindings:
    project: str
    files: set[str]
    rows: list[tuple[str, str, str, str]] = field(default_factory=lambda: [])
    notes: list[str] = field(default_factory=lambda: [])
    # The user scope. The person's own command rules are a log of what they allowed in any
    # repository, so in every scope they are counted and no word of them is printed.
    counts_only: bool = False

    def add(self, path: str, found: list[Row]) -> None:
        for kind, name, detail in found or [
            ("unread", "-", "no hook, MCP server, env or plugin entry")
        ]:
            self.rows.append((kind, name, cell(path), detail))

    def read(self, path: str, data: bytes, file: tuple[int, int]) -> None:
        """The rows of a settings file: its listed path, its bytes, and the device and inode they
        were read from."""
        name = without_backup_suffix(path)
        if RULES.search(name):
            own = self.counts_only or file in own_rules()
            self.add(path, command_rules(data, own))
            return
        try:
            if YAML_NAME.search(name):
                parsed: object = None
            elif TOML_NAME.search(name) or not JSON_NAME.search(name):
                parsed = parse_structured(data, toml_first=bool(TOML_NAME.search(name)))
            else:
                parsed = json.loads(data)
        except (ValueError, RecursionError) as error:
            self.add(path, [("unread", "-", type(error).__name__)])
            return
        table = mapping(parsed)
        if table is None:
            self.add(
                path,
                [
                    (
                        "unread",
                        "-",
                        "not JSON or TOML" if parsed is None else "not a table of keys",
                    )
                ],
            )
            return
        others = [0]
        self.add(path, list(self.table(path, table, others)))
        if others[0]:
            plural = "s" if others[0] > 1 else ""
            self.notes.append(
                f"left out: the MCP servers of {others[0]} other project{plural} in {path}"
            )

    def table(
        self, path: str, data: dict[str, object], others: list[int]
    ) -> Iterator[Row]:
        value = data.get("hooks")
        events = mapping(value)
        if events is not None:
            for event, entries in events.items():
                yield from hooks(event, entries)
        elif names_files(value):
            yield from named(path, "hooks", value, self.files)
        elif value is not None:
            yield "unread", "hooks", "hooks of an unknown shape"
        when, then = mapping(data.get("when")), mapping(data.get("then"))
        if when is not None and then is not None:
            yield hook(label(when.get("type"), PLAIN), then)
        value = data.get("mcpServers") or data.get("mcp_servers")
        servers: list[tuple[object, object, str]] = []
        table = mapping(value)
        if table is not None:
            servers = [(name, spec, "") for name, spec in table.items()]
        elif names_files(value):
            yield from named(path, "mcpServers", value, self.files)
        elif value is not None:
            yield "unread", "mcpServers", "mcpServers of an unknown shape"
        for key, entry in (mapping(data.get("projects")) or {}).items():
            mine = self.project != "-" and same_folder(key, self.project)
            project = mapping(entry)
            found = project.get("mcpServers") if project is not None else None
            found_table = mapping(found)
            if mine and found_table is not None:
                servers += [
                    (name, spec, " (this project)")
                    for name, spec in found_table.items()
                ]
            elif found and not mine:
                others[0] += 1
        for name, spec, where in servers:
            spec_table = mapping(spec)
            if spec_table is not None:
                yield "mcp", label(name) + where, server(spec_table)
            else:
                yield "unread", label(name) + where, "server of an unknown shape"
        for key in mapping(data.get("env")) or {}:
            yield "env", label(key, ENVNAME), "-"
        for key, on in (mapping(data.get("enabledPlugins")) or {}).items():
            yield "plugin", label(key), "true" if on is True else "false"

    def text(self) -> str:
        lines = ["| Kind | Name | File | Detail |", "|---|---|---|---|"]
        lines += [
            f"| {kind} | {name} | {path} | {detail} |"
            for kind, name, path, detail in self.rows
        ]
        return "\n".join(lines) + "\n"


# --- the content checks -------------------------------------------------------------------------


def text_forms(data: bytes) -> list[bytes]:
    """The bytes, and the same text as UTF-8 when it is UTF-16 (a byte-order mark, or a NUL in
    every other byte), so a content check sees a UTF-16 file's text too."""
    forms = [data]
    head = data[:64]
    for codec, mark, nuls in (
        ("utf-16-le", b"\xff\xfe", head[1::2]),
        ("utf-16-be", b"\xfe\xff", head[0::2]),
    ):
        if data.startswith(mark) or (len(head) >= 8 and set(nuls) == {0}):
            forms.append(data.decode(codec, "ignore").encode("utf-8", "ignore"))
    return forms


def visible(line: str) -> str:
    """A line with its `%xx` escapes decoded, its tag characters read as the ASCII they stand for,
    and its other invisible format characters removed."""
    line = PERCENT_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), line)
    out: list[str] = []
    for char in line:
        code = ord(char)
        if code in TAG_ASCII:
            out.append(chr(code - TAG_BASE))
        elif code not in IGNORABLE and unicodedata.category(char) != "Cf":
            out.append(char)
    return "".join(out)


def credential_in(data: bytes) -> str | None:
    """The reason a file's text holds a credential, with the line it is on; None when none."""
    forms = text_forms(data)
    for form in forms:
        for pattern, reason in CREDENTIAL_CONTENT:
            found = re.search(pattern, form)
            if found:
                line = len(LINE_BREAK.findall(form, 0, found.start())) + 1
                return f"{reason} (line {line})"
    for form in forms:
        text = form.decode("utf-8", "replace")
        if text.isascii() and "%" not in text:
            continue
        for number, line in enumerate(re.split(r"\r\n|\r|\n", text), 1):
            shown = visible(line).encode("utf-8", "replace")
            for pattern, reason in CREDENTIAL_CONTENT:
                if re.search(pattern, shown):
                    return f"{reason} (line {number})"
    return None


def without_backup_suffix(path: str) -> str:
    """A path less its backup, editor or example suffixes: `hooks.json.bak` reads as `hooks.json`."""
    while True:
        shorter = BACKUP_SUFFIX.sub("", path, count=1)
        if shorter == path or not shorter or shorter.endswith("/"):
            return path
        path = shorter


def without_comments(text: str) -> str:
    """JSON text less its `//` and `/* */` comments and its trailing commas (JSONC)."""
    out: list[str] = []
    at, size = 0, len(text)
    while at < size:
        char = text[at]
        if char == '"':
            end = at + 1
            while end < size and text[end] != '"':
                end += 2 if text[end] == chr(0x5C) else 1
            out.append(text[at : end + 1])
            at = end + 1
            continue
        if text.startswith("//", at):
            end = text.find("\n", at)
            at = size if end < 0 else end
            continue
        if text.startswith("/*", at):
            end = text.find("*/", at + 2)
            at = size if end < 0 else end + 2
            continue
        if char in "}]":
            while out and out[-1].isspace():
                out.pop()
            if out and out[-1] == ",":
                out.pop()
        out.append(char)
        at += 1
    return "".join(out)


def parse_structured(data: bytes, toml_first: bool = False) -> object:
    """The data parsed as JSON or as TOML, whichever reads it, else as JSON with comments and
    trailing commas; ValueError when none does."""
    import tomllib  # imported where used; the version check at the top makes it present

    def as_json() -> object:
        return json.loads(data)

    def as_toml() -> object:
        return tomllib.loads(data.decode("utf-8"))

    first, second = (as_toml, as_json) if toml_first else (as_json, as_toml)
    try:
        return first()
    except ValueError:
        pass
    try:
        return second()
    except ValueError:
        return json.loads(without_comments(data.decode("utf-8-sig")))


def defines_hooks_or_servers(data: bytes, search: bool) -> bool:
    """Whether a file holds hooks, MCP or LSP servers, whatever its name.

    The bytes are parsed as JSON or TOML, so an escaped key reads as the host reads it: a table
    with a definition key at its top level, or a value holding a server's `command` or an LSP
    server's `extensionToLanguage`, is one. With `search` (any file not copied as text), a file
    that does not parse is searched for such a key: a JSON or TOML key, a YAML key wherever a
    mapping can hold one (`NESTED_KEY`), or a key YAML reads differently from its text
    (`HIDDEN_KEY`).
    """
    try:
        parsed = parse_structured(data)
    except (ValueError, RecursionError):
        parsed = None
    table = mapping(parsed)
    if table is not None:
        if not DEFINITION_KEYS.isdisjoint(table):
            return True
        return any(
            not {"command", "extensionToLanguage"}.isdisjoint(mapping(value) or {})
            for value in table.values()
        )
    if not search or parsed is not None:
        return False
    if JSON_DEFINITION.search(data) or TOML_DEFINITION.search(data):
        return True
    lines = re.split(r"\r\n|\r|\n", data.decode("utf-8", "replace"))
    return any(NESTED_KEY.search(line) or HIDDEN_KEY.search(line) for line in lines)


def configuration_text(data: bytes) -> bool:
    """Whether a Markdown or text file is structured data or configuration as a whole.

    It is when it parses as JSON (comments and trailing commas allowed) or TOML into a table or
    an array that is not empty, whatever its keys: no instruction text does, and a server can sit
    under any key (`servers`, a project's, an array's item). It is when it opens with `{` and
    holds a `CONFIG_KEYS` key, bare or quoted (JSON5), or when every line at the margin is a YAML
    key, a comment or a list item, the first a key, and one key is such a key. A frontmatter
    opens with `---` and is the reducer's, so it is none of these.
    """
    try:
        parsed = parse_structured(data)
    except (ValueError, RecursionError):
        parsed = None
    table, listed = mapping(parsed), array(parsed)
    if table is not None or listed is not None:
        # An empty table is text of comments alone (Markdown headings read as TOML comments).
        return bool(table or listed)
    text = data.decode("utf-8", "replace").lstrip(BYTE_ORDER_MARK)
    if without_comments(text).lstrip().startswith("{"):
        return any(
            match.group(1).lower() in CONFIG_KEYS for match in FLOW_KEY.finditer(text)
        )
    keys: list[str] = []
    for line in re.split(r"\r\n|\r|\n", text):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in (" ", "\t") or line.startswith("- ") or line == "-":
            if not keys:
                return False
            continue
        match = YAML_KEY_LINE.match(line)
        if match is None:
            return False
        keys.append(match.group(1).lower())
    return any(key in CONFIG_KEYS for key in keys)


def utf8_text(data: bytes) -> bool:
    """Whether a file is UTF-8 text, after one UTF-8 byte-order mark: no NUL, every byte decoded.

    A UTF-16 or UTF-32 file holds a NUL beside every ASCII character, so no such file is copied
    whole with a frontmatter the reducer never saw."""
    body = data.removeprefix(b"\xef\xbb\xbf")
    if b"\0" in body:
        return False
    try:
        body.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def frontmatter_names(lines: list[str], inline: str) -> list[str]:
    """The names at the first level of a frontmatter block: hook events, or MCP server names."""
    inline = inline.strip()
    if inline and not inline.startswith("#"):
        return ["-"]
    body = [
        line for line in lines if line.strip() and not line.lstrip().startswith("#")
    ]
    if not body:
        return []
    first = min(indent(line) for line in body)
    names: list[str] = []
    for line in body:
        if indent(line) == first:
            match = BLOCK_NAME.fullmatch(line.strip())
            names.append(match.group(1) if match else "-")
    return names


@dataclass
class TopKey:
    """A key at a frontmatter's margin: its line, its value on that line, the lines below it, and
    whether no earlier line could have left a quoted scalar or a flow collection open."""

    name: str
    value: str
    index: int
    trusted: bool
    below: list[str] = field(default_factory=lambda: [])


class NotPlain(Exception):
    """A frontmatter the copy cannot read as plain lines; the message says why."""


def lines_of(data: bytes) -> list[tuple[bytes, bytes]]:
    """Each line and its ending, the line breaks YAML 1.2 knows: CR LF, LF and a lone CR."""
    found: list[tuple[bytes, bytes]] = []
    start = 0
    for match in LINE_BREAK.finditer(data):
        found.append((data[start : match.start()], match.group(0)))
        start = match.end()
    if start < len(data):
        found.append((data[start:], b""))
    return found


def one_line_scalar(value: str) -> bool:
    """Whether a value is a scalar that ends on its own line: plain, or quoted and closed.

    A double-quoted one holds no backslash, so no escape and no escaped line break joins it to
    the next line; after the closing quote only a comment may follow.
    """
    if not value:
        return False
    if value[0] == "'":
        at = 1
        while at < len(value):
            if value[at] == "'":
                if value[at + 1 : at + 2] == "'":
                    at += 2
                    continue
                return TRAILING_COMMENT.fullmatch(value[at + 1 :]) is not None
            at += 1
        return False
    if value[0] == '"':
        end = value.find('"', 1)
        if end < 0 or chr(0x5C) in value[:end]:
            return False
        return TRAILING_COMMENT.fullmatch(value[end + 1 :]) is not None
    return value[0] not in INDICATORS


def closes_on_its_line(value: str) -> bool:
    """Whether a key's value leaves nothing open for the next line to continue: none, a one-line
    scalar, a block scalar's indicator, or a flow collection that closes here and holds no
    quote, comment or tag, any of which can take a closing bracket into itself."""
    if not value or one_line_scalar(value) or BLOCK_SCALAR.fullmatch(value):
        return True
    if value[0] not in "[{":
        return False
    depth = 0
    for at, char in enumerate(value):
        if char in FLOW_HIDES:
            return False
        depth += (char in "[{") - (char in "]}")
        if depth < 0:
            return False
        if depth == 0:
            return TRAILING_COMMENT.fullmatch(value[at + 1 :]) is not None
    return False


def top_keys(opening: bytes, inner: list[bytes]) -> list[TopKey]:
    """The keys at a frontmatter's margin, each with the lines below it; NotPlain otherwise."""
    if opening.rstrip(b" \t") != b"---":
        raise NotPlain("an opening line with more than ---")
    try:
        texts = [line.decode("utf-8") for line in inner]
    except UnicodeDecodeError:
        raise NotPlain("a frontmatter that is not UTF-8") from None
    for text in texts:
        for char in text:
            category = unicodedata.category(char)
            if (category == "Cc" and char != "\t") or category in ("Zl", "Zp", "Cs"):
                raise NotPlain("a control character or a line break YAML 1.1 reads")
            if char == BYTE_ORDER_MARK:
                raise NotPlain("a byte-order mark inside the frontmatter")
    keys: list[TopKey] = []
    trusted = True
    for index, text in enumerate(texts):
        stripped = text.strip(" \t")
        if not stripped:
            continue
        margin = text[:1] not in (" ", "\t")
        if margin and stripped.startswith("#"):
            continue
        if not margin or stripped == "-" or stripped.startswith("- "):
            if not keys:
                raise NotPlain(
                    "a frontmatter that does not start with a key at the margin"
                )
            keys[-1].below.append(text)
            # A quote or a flow opened below a key may run on into a later line at the margin.
            if any(char in text for char in "\"'[{"):
                trusted = False
            continue
        match = PLAIN_KEY.fullmatch(text)
        if match is None:
            raise NotPlain("a line at the margin that is not a plain key")
        value = (match.group(2) or "").rstrip(" \t")
        keys.append(TopKey(match.group(1), value, index, trusted))
        if not closes_on_its_line(keys[-1].value):
            trusted = False
    return keys


def trimmed(line: bytes) -> str:
    """A line less its leading white space of any kind and byte-order marks."""
    text = line.decode("utf-8", "replace")
    at = 0
    while at < len(text) and (text[at].isspace() or text[at] == BYTE_ORDER_MARK):
        at += 1
    return text[at:]


def key_rows(key: TopKey) -> list[Row]:
    """A dropped key's rows: a hook or MCP server block by its first-level names, else the key."""
    lower = key.name.lower()
    if lower in HOOK_KEYS or lower in SERVER_KEYS:
        kind, shape = ("hook", PLAIN) if lower in HOOK_KEYS else ("mcp", NAME)
        names = frontmatter_names(key.below, key.value)
        return [(kind, label(name, shape), BLOCK_ROW) for name in names] or [
            (kind, "-", BLOCK_ROW)
        ]
    return [("frontmatter", label(key.name, PLAIN), KEY_ROW)]


def reduce_frontmatter(data: bytes) -> tuple[bytes, list[Row]]:
    """The file with its frontmatter copied by allowlist, and a row for each key left out.

    Kept: a `name:` and a `description:` line at the margin whose value is a one-line scalar,
    each the first of its name, with no line below it, and only while no earlier line could have
    left a quote or a flow collection open. Every other line of the frontmatter becomes one
    comment. A frontmatter that is not plain lines is left out whole. With no closing `---`, the
    whole file is the frontmatter: a value is never kept by mistake.
    """
    mark = b"\xef\xbb\xbf" if data.startswith(b"\xef\xbb\xbf") else b""
    lines = lines_of(data[len(mark) :])
    first = 0
    # A host may trim any white space and byte-order marks before it looks for `---`; an opening
    # line that still holds one is more than `---`, and the frontmatter is left out whole.
    while first < len(lines) and not trimmed(lines[first][0]):
        first += 1
    if first == len(lines) or not trimmed(lines[first][0]).startswith("---"):
        return data, []
    # The closing `---` is cut as the host cuts it, between line feeds: a `---` a lone carriage
    # return sets off stays inside, where it is a line at the margin that is not a plain key. The
    # host needs a line feed of its own before the closing `---`, so a `---` right below the
    # opening one is inside its frontmatter too, and the host reads on to the next one.
    close = next(
        (
            at
            for at in range(first + 2, len(lines))
            if lines[at][0].rstrip(b" \t") == b"---"
            and lines[at - 1][1] != b"\r"
            and lines[at][1] != b"\r"
        ),
        len(lines),
    )
    ending = lines[first][1] or b"\n"
    # The opening line is written as `---` alone: one with more on it may carry a value.
    head = b"".join(text + end for text, end in lines[:first]) + b"---" + ending
    tail = b"".join(text + end for text, end in lines[close:])
    inner = lines[first + 1 : close]
    try:
        keys = top_keys(lines[first][0], [text for text, _ in inner])
    except NotPlain as why:
        comment = f"# left out of the copy whole: {why}; see {BINDINGS}".encode()
        return mark + head + comment + ending + tail, [
            ("frontmatter", "-", f"left out of the copy whole: {why}")
        ]
    kept_names: set[str] = set()
    kept_lines: set[int] = set()
    rows: list[Row] = []
    for key in keys:
        if (
            key.name in KEPT_KEYS
            and key.name not in kept_names
            and key.trusted
            and not key.below
            and one_line_scalar(key.value)
        ):
            kept_names.add(key.name)
            kept_lines.add(key.index)
        else:
            rows += key_rows(key)
    dropped = sum(
        1
        for at, (text, _) in enumerate(inner)
        if text.strip(b" \t") and at not in kept_lines
    )
    if not dropped:
        return data, []
    body = b"".join(
        text + (end or ending)
        for at, (text, end) in enumerate(inner)
        if at in kept_lines
    )
    comment = (
        f"# {dropped} lines left out of the copy: every key but name and description, "
        f"named in {BINDINGS}"
    ).encode()
    return mark + head + body + comment + ending + tail, rows


# --- writing the copy ---------------------------------------------------------------------------


class Copy:
    """A copy folder that was empty; every file is created in it, never through a link."""

    def __init__(self, folder: str, fd_safe: bool) -> None:
        self.folder = folder
        self.fd_safe = fd_safe

    def write(self, parts: Sequence[str], data: bytes) -> None:
        target = os.path.join(self.folder, *parts)
        if self.fd_safe:
            fd = os.open(self.folder, DIR_FLAGS)
            try:
                for part in parts[:-1]:
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(part, 0o700, dir_fd=fd)
                    child = os.open(part, DIR_FLAGS, dir_fd=fd)
                    os.close(fd)
                    fd = child
                self.check(target)
                out = os.open(parts[-1], WRITE_FLAGS, 0o600, dir_fd=fd)
            finally:
                os.close(fd)
        else:
            os.makedirs(os.path.dirname(target), 0o700, exist_ok=True)
            self.check(target)
            out = os.open(target, WRITE_FLAGS, 0o600)
        with open(out, "wb") as handle:
            handle.write(data)

    def check(self, target: str) -> None:
        parent = os.path.realpath(os.path.dirname(target))
        if not inside(parent, self.folder) or os.path.normcase(
            parent
        ) != os.path.normcase(os.path.dirname(target)):
            raise Unread("its copy would land outside the copy folder")


# --- the run ------------------------------------------------------------------------------------


@dataclass
class Lists:
    copy: list[str] = field(default_factory=lambda: [])
    settings: list[str] = field(default_factory=lambda: [])
    left_out: list[str] = field(default_factory=lambda: [])
    skipped: list[str] = field(default_factory=lambda: [])
    reduced: list[str] = field(default_factory=lambda: [])
    warnings: list[str] = field(default_factory=lambda: [])


def manifest_named(tree: Tree, entries: list[Entry], listed: set[str]) -> set[str]:
    """Each listed file a plugin manifest names as its hooks, MCP or LSP servers, the path in any
    letter case, as a case-blind disk opens it."""
    folded = {path.casefold(): path for path in listed}
    found: set[str] = set()
    for entry in entries:
        if entry.problem or not MANIFEST.search(entry.shown):
            continue
        try:
            data = mapping(json.loads(tree.read(entry)))
        except (OSError, Unread, ValueError, RecursionError):
            continue
        root = posixpath.dirname(posixpath.dirname(entry.shown))
        for key in ("hooks", "mcpServers", "lspServers"):
            value = data.get(key) if data is not None else None
            for item in [value] if isinstance(value, str) else items(value):
                path = (
                    posixpath.normpath(posixpath.join(root, item))
                    if isinstance(item, str)
                    else ""
                )
                if path.casefold() in folded:
                    found.add(folded[path.casefold()])
    return found


@dataclass
class Copied:
    """What became of a file on a copy row: its bytes when it defines hooks or servers (read by
    name only instead), else the frontmatter rows of the copy, whether its frontmatter lost a
    line, and the copy's lines that look like a credential, each with its kind."""

    definition: bytes | None = None
    rows: list[Row] = field(default_factory=lambda: [])
    reduced: bool = False
    warnings: list[tuple[int, str]] = field(default_factory=lambda: [])


def warnings_in(data: bytes) -> list[tuple[int, str]]:
    """Each line of a copy that looks like a credential of no known shape, as written or once its
    hidden characters are read (`visible`): its number and kind."""
    found: list[tuple[int, str]] = []
    for number, line in enumerate(
        re.split(r"\r\n|\r|\n", data.decode("utf-8", "replace")), 1
    ):
        forms = (line,) if line.isascii() and "%" not in line else (line, visible(line))
        kind = next(
            (kind for shape, kind in WARNINGS for form in forms if shape.search(form)),
            None,
        )
        if kind is not None:
            found.append((number, kind))
    return found


def copy_one(tree: Tree, entry: Entry, copy: Copy) -> Copied:
    """Copy one file of a copy row by allowlist: Markdown and plain text only."""
    data = tree.read(entry)
    reason = credential_in(data)
    if reason is not None:
        raise Unread(reason)
    text = TEXT_NAME.search("/".join(entry.parts)) is not None
    if defines_hooks_or_servers(data, search=not text) or (
        text and configuration_text(data)
    ):
        return Copied(definition=data)
    if not text:
        raise Unread("not a Markdown or plain-text file")
    if not utf8_text(data):
        raise Unread("not UTF-8 text")
    if len(entry.parts) == 1 and entry.parts[0].lower() == BINDINGS:
        raise Unread("the name of the bindings file")
    reduced, rows = reduce_frontmatter(data)
    copy.write(entry.parts, reduced)
    return Copied(rows=rows, reduced=reduced != data, warnings=warnings_in(reduced))


def below(entry: Entry) -> str:
    """A listed path below its source folder: a harness's own name is not part of it."""
    return "/".join(entry.parts)


def skill_folders(entries: list[Entry]) -> set[tuple[str, ...]]:
    """Every folder holding a `SKILL.md`: a skill takes its whole folder (census row 03)."""
    return {
        entry.parts[:-1]
        for entry in entries
        if entry.parts and entry.parts[-1] == "SKILL.md" and not entry.problem
    }


def sort_and_copy(
    scope: str, tree: Tree, entries: list[Entry], copy: Copy, bindings: Bindings
) -> Lists:
    lists = Lists()
    listed = {entry.shown for entry in entries}
    named_files = manifest_named(tree, entries, listed)
    skills = skill_folders(entries)
    settings: list[Entry] = []
    contents: dict[str, bytes] = {}
    frontmatter: list[tuple[str, list[Row]]] = []

    def is_settings(entry: Entry) -> bool:
        # With the harness's name and without it, and less any backup suffix: a name only adds.
        forms = {entry.shown, below(entry)}
        forms |= {without_backup_suffix(form) for form in forms}
        return entry.shown in named_files or any(map(SETTINGS_RE.search, forms))

    def on_copy_row(entry: Entry) -> bool:
        # Below the harness's own folder only, so its name puts no file on a row.
        folders = entry.parts[:-1]
        in_skill = any(folders[:depth] in skills for depth in range(len(folders) + 1))
        never = NEVER_COPY_RE.search(entry.shown) or NEVER_COPY_RE.search(below(entry))
        return bool(COPY_RE[scope].search(below(entry)) or in_skill) and not never

    for entry in entries:
        if entry.problem:
            lists.skipped.append(f"{entry.shown}\t{entry.problem}")
        if not entry.parts:
            lists.left_out.append(entry.shown)
        elif is_settings(entry):
            settings.append(entry)
        elif on_copy_row(entry):
            if entry.problem:
                lists.copy.append(entry.shown)
                continue
            try:
                copied = copy_one(tree, entry, copy)
            except (OSError, Unread) as error:
                lists.skipped.append(f"{entry.shown}\t{describe(error)}")
                lists.copy.append(entry.shown)
                continue
            if copied.definition is not None:
                contents[entry.shown] = copied.definition
                settings.append(entry)
                continue
            if copied.rows:
                frontmatter.append((entry.shown, copied.rows))
            if copied.reduced:
                lists.reduced.append(entry.shown)
            lists.warnings += [
                f"{entry.shown}:{number}\t{kind}" for number, kind in copied.warnings
            ]
            lists.copy.append(entry.shown)
        else:
            lists.left_out.append(entry.shown)
    bindings.files = {entry.shown for entry in settings}
    for entry in settings:
        lists.settings.append(entry.shown)
        if entry.problem:
            bindings.add(entry.shown, [("unread", "-", entry.problem)])
            continue
        try:
            data = contents.get(entry.shown) or tree.read(entry)
        except (OSError, Unread) as error:
            bindings.add(entry.shown, [("unread", "-", describe(error))])
            continue
        bindings.read(entry.shown, data, (entry.device, entry.inode))
    for path, rows in frontmatter:
        bindings.add(path, rows)
    return lists


def write_list(folder: str, name: str, lines: Sequence[str]) -> None:
    """A new list in a folder made empty for it, created without following a link."""
    out = os.open(os.path.join(folder, name), WRITE_FLAGS, 0o600)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(line + "\n" for line in lines))


def patterns_used(scope: str) -> list[str]:
    lines = [
        "# read by name only (any letter case): census rows 09 and 10, then the definition files"
    ]
    lines += [ROWS["09"], ROWS["10"], *DEFINITIONS]
    lines += [f"# copied when on one of these rows: {', '.join(COPY_ROWS[scope])}"]
    lines += [ROWS[number] for number in COPY_ROWS[scope]]
    lines += ["# never copied (any letter case)", *NEVER_COPY]
    lines += ["# never copied, by content"]
    lines += [
        f"{pattern.decode('ascii')}\t{reason}" for pattern, reason in CREDENTIAL_CONTENT
    ]
    lines += ["# never read, and listed redacted: a name holding", NAME_SECRET.pattern]
    lines += ["# copied, and the line listed in warnings.txt"]
    lines += [f"{shape.pattern}\t{kind}" for shape, kind in WARNINGS]
    return lines


def prepare(scope: str, folder: str, tmp: str) -> tuple[str, str, str, tuple[str, ...]]:
    """The real source, its label, the shown prefix and the copy folder's names below the
    temporary folder; Stop when one is unsafe."""
    if not (os.path.isabs(folder) and os.path.isabs(tmp)):
        raise Stop(
            "give the source and the temporary folder as absolute paths: the printed line runs in the skill's folder"
        )
    if not os.path.isdir(folder) or not os.path.isdir(tmp):
        raise Stop("the source and the temporary folder must both be folders")
    root, tmp = os.path.realpath(folder), os.path.realpath(tmp)
    if inside(tmp, root) or inside(root, tmp):
        raise Stop("the temporary folder and the source overlap")
    name = os.path.basename(root)
    if scope != "harness":
        copy = {"project": ("project",), "user": ("user",)}.get(
            scope, ("user", "project")
        )
        return root, scope, "", ("src", *copy)
    home = os.path.realpath(home_folder())
    if name.casefold() in HOST_FOLDERS:
        raise Stop(
            f"{name} is a host's user-level folder: acquire it as the user scope, its parent the home folder"
        )
    if inside(home, root):
        raise Stop(
            "a harness is never the home folder or a folder above it: acquire the user scope"
        )
    if name_problem(name):
        raise Stop("the harness folder's name cannot be carried one to a line")
    return root, f"harness-{name}", name + "/", ("src", name)


def empty_folder(
    tmp: str, parts: Sequence[str], kept: frozenset[str] = frozenset()
) -> str:
    """A folder below the temporary folder, each name made or found without following a link,
    holding nothing but `kept`; Stop at a link, a file or a folder that holds anything else."""
    path = tmp
    for part in parts:
        path = os.path.join(path, part)
        with contextlib.suppress(FileExistsError):
            os.mkdir(path, 0o700)
        info = os.lstat(path)
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise Stop(
                f"<tmp>/{'/'.join(parts)} holds a link or a file where a folder goes: "
                "acquire into a fresh temporary folder"
            )
    if set(os.listdir(path)) - kept:
        raise Stop(
            f"<tmp>/{'/'.join(parts)} already holds files: acquire into a fresh temporary folder"
        )
    return path


def acquire(arguments: argparse.Namespace) -> int:
    scope: str = arguments.scope
    root, scope_label, prefix, copy_parts = prepare(
        scope, arguments.folder, arguments.tmp
    )
    if arguments.project != "-" and not os.path.isabs(arguments.project):
        raise Stop(
            "give --project as an absolute path: the printed line runs in the skill's folder"
        )
    tmp = os.path.realpath(arguments.tmp)
    tree = Tree(root, FD_SAFE)
    try:
        tree.children(())
    except (OSError, Unread) as error:
        # Cannot-measure, never an empty acquisition that exits 0.
        raise Stop(f"the source folder cannot be listed: {describe(error)}") from None
    walk = Walk(tree, keep=PERSONAL_FOLDED if scope == "personal" else None)
    if scope == "harness":
        walk.folder((), prefix)
    elif scope == "project":
        list_project(walk, tmp)
    elif scope == "user":
        for path in USER_PATHS:
            walk.path(tuple(path.split("/")))
        # Of `.codex/rules` only the rules files, a backup copy among them, and whatever could not be
        # looked at.
        walk.found = [
            entry
            for entry in walk.found
            if entry.problem
            or not entry.shown.startswith(".codex/rules/")
            or RULES.search(without_backup_suffix(entry.shown))
        ]
    else:
        walk.folder((), "")
    entries = sorted(walk.found, key=lambda entry: entry.shown)
    # The personal files land in `user/project`, so the user scope's folder may hold that one.
    kept: frozenset[str] = frozenset({"project"} if scope == "user" else ())
    copy_folder = empty_folder(tmp, copy_parts, kept)
    lists_folder = empty_folder(tmp, ("lists", scope_label))
    bindings = Bindings(arguments.project, set(), counts_only=scope == "user")
    copy = Copy(copy_folder, FD_SAFE)
    lists = sort_and_copy(scope, tree, entries, copy, bindings)
    copy.write((BINDINGS,), bindings.text().encode("utf-8", "backslashreplace"))
    write_list(lists_folder, "listed.txt", [entry.shown for entry in entries])
    write_list(lists_folder, "copy.txt", lists.copy)
    write_list(lists_folder, "settings.txt", lists.settings)
    write_list(lists_folder, "left-out.txt", lists.left_out)
    write_list(lists_folder, "skipped.txt", lists.skipped)
    write_list(lists_folder, "reduced.txt", lists.reduced)
    write_list(lists_folder, "warnings.txt", lists.warnings)
    write_list(lists_folder, "patterns.txt", patterns_used(scope))
    for note in bindings.notes:
        print(note, file=sys.stderr)
    print(
        f"{scope_label}: {len(entries)} listed; {len(lists.copy)} on a copy row, {len(lists.reduced)} of them "
        f"with frontmatter lines left out; {len(lists.settings)} read by name only; "
        f"{len(lists.left_out)} left out; {len(lists.skipped)} skipped; "
        f"{len(lists.warnings)} warnings (lines of the copy that look like a credential)"
    )
    print(f"lists: {lists_folder}")
    print(f"copy: {copy_folder}")
    print(f"bindings: {os.path.join(copy_folder, BINDINGS)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="List, sort and copy a local folder by allowlist; read its settings by name only."
    )
    parser.add_argument("scope", choices=("harness", "project", "user", "personal"))
    parser.add_argument(
        "folder", help="the harness folder, the repository root or the home folder"
    )
    parser.add_argument("tmp", help="the run's temporary folder, made by mktemp -d")
    parser.add_argument(
        "--project",
        default="-",
        help="the analysed repository root, whose MCP servers .claude.json may hold (default: none)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")
    arguments = build_parser().parse_args(argv)
    try:
        return acquire(arguments)
    except Stop as stop:
        print(f"stopped: {stop}", file=sys.stderr)
        return 2
    except Exception as error:  # an unforeseen error is cannot-measure, never a pass
        print(f"stopped: an unforeseen {type(error).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
