"""PreToolUse guard: a learnings DRAIN may not run without its approved plan.

Why this exists (measured, not theoretical): `learning-consolidator` Phase 3 ends with
"**STOP and wait for user approval before proceeding.**" — prose. The 2026-09-13 drain
removed **263** entries from `.ai/learnings.md` without ever presenting that plan. Prose
already said to; prose is what failed, so the rule is enforced here instead.

WHAT IT BLOCKS, AND WHAT IT DELIBERATELY DOES NOT
-------------------------------------------------
Only **removal** of entries from the learnings store is gated: the legacy buffer
`.ai/learnings.md` and the store's files, `.ai/learnings/<slug>.md`, one per task. A store file
is a top-level `*.md` file of `.ai/learnings/` other than its `README.md`: the files every
reader lists after the legacy buffer, so the gate judges exactly the files they count (a `*.md`
in a subfolder is none). Appends are the intake path — `task-learnings` writes to these files
constantly and must stay frictionless — so a call that adds entries, creates a store file, or
leaves every count below unchanged (on the legacy buffer every `### ` heading also counts), is
never blocked. The gate fires on the one irreversible act:
deleting entries that a promotion is supposed to have re-homed.

How entries are counted. An entry is a line that starts with `### [` outside a fenced block, as
`lint learnings --list-entries` lists them, in the legacy buffer and in every store file. Lines
are the store's one line model, the lint's: one leading byte order mark dropped, a CRLF and a
lone CR each the end of a line, then a line ends at the newline alone, so a line separator or a
form feed inside a line ends nothing; a Write's content and the text an Edit leaves are read the
same way, each losing one leading mark, as the lint drops one from the file the call leaves. The
Edit and MultiEdit arms count the file the call writes, and only that file, before and after
each edit. An edit whose old text is not in the file, or a file that cannot be read, cannot be
counted after the call, so its removed text is counted instead, every `### ` heading in it
(cannot-measure is never a pass). On the legacy buffer that fragment count, the one this gate
has always used, is also taken beside the file's count, and a fall in either is a removal. A
Write counts the file it replaces against the new content; only a file that does not exist is
new, and one that exists and cannot be read is denied, since it cannot be counted: a symbolic
link that names nothing, at the file's path or at the store folder's, is such a file. The
legacy buffer's path matches in any letter case and with either slash, as a store file's
does. On the
legacy buffer a Write also counts every `### ` heading, in the whole file and outside fenced
blocks, beside its entries, and a fall in any of the three is a removal.

THE GATE RECORD
---------------
`.ai/consolidation-gates/<YYYY-MM-DD>-plan-approved.md`, containing the Phase 3 plan the
operator approved. Absent or empty -> the drain is denied with the path it needs.

HONEST LIMITS — read these before trusting the guard
----------------------------------------------------
1. **The record is forgeable.** Nothing here proves a human approved anything; a model can
   Write that file itself. What the guard changes is the SHAPE of the failure: skipping the
   gate stops being an omission (invisible, deniable, what happened on 2026-09-13) and
   becomes a conspicuous written claim in a dated file, which `consolidation-critic` and the
   changelog can be audited against afterwards. That is a real improvement and it is not
   enforcement. Closing it properly needs the stamp to come from a `UserPromptSubmit` hook —
   which sees the operator's own message and the model never gets to author — carrying a
   nonce this guard verifies. Sketched, deliberately not built: it is a bigger change than
   the defect warrants today.
2. **The shell arm is best-effort.** It cannot count entries, so it reads the command the way
   a shell does (quotes, comments, heredoc bodies, `;` `&&` `||` `|` and a lone `&`) and
   denies a command that names the file when the command word and its arguments are a shape
   that can rewrite or delete it. "The file" is `learnings.md`, or a store path: the folder
   `.ai/learnings` with or without its trailing slash, or a name at its top level that ends in
   `.md` or in a glob `*`, other than `README.md`; either slash, any letter case. A pre-drain
   copy beside the buffer (`.ai/learnings-pre-drain-<date>.md`), a `learnings/` folder outside
   `.ai/`, a file in a subfolder of the store and a longer name (`x.md.bak`) are other paths.
   The shapes: `sed -i`, a `>` redirect whose target is the file, `rm`,
   `mv` whose destination is the file, `tee` without `-a`, `xargs rm` or `find -exec rm` on
   it, an inline python script (`-c`, a lone `-`, a heredoc, or no script argument) whose code
   writes, and, for the PowerShell tool, `Set-Content`, `Clear-Content`, `Remove-Item`,
   `Out-File` without `-Append` (aliases included) and `Get-Item | Remove-Item`. A name held in
   a variable assigned on the same command is followed. Appends (`>>`, `tee -a`,
   `Add-Content`, `Out-File -Append`) and reads are never matched. A line over `_MAX_LINE`
   characters is denied rather than guessed at (cannot-measure is never a pass).
   It is still text matching, so a rephrasing reaches it. Known gaps, not decisions to allow
   them: `truncate`, `perl -i`, `awk -i inplace`, `cp` over the file, `git checkout`, `git
   restore` or `git stash` of the file, `mv` or `Move-Item` of the file away, `.NET` file
   calls, `ed` and `vim -es`, `pwsh -c` and `ipython -c`, a script file that holds the path (`bash x.sh`, `python x.py`),
   a path built in pieces (`cd .ai/learnings && rm x.md` among them), a glob that names store
   files without ending in `.md` or `*` (`.ai/learnings/x.m?`), a store file whose name holds
   a space, a quote, a parenthesis or a shell operator, even quoted
   (`rm '.ai/learnings/my task.md'`), `bash -c "..."` and `eval`,
   and every command that removes the file without naming it (`rm -rf .ai`, `git reset
   --hard`). Known false positives: a python script that reads the file and writes some OTHER
   file is denied, because the write is not tied to the file; and `mv` of any file into the
   store folder is denied as `mv` onto the file. The Edit/Write arms are exact because they
   see the content; the shell arm is a speed bump.
3. **Hook config snapshots at session start**, so registering this engages next session; the
   plugin documentation says `/reload-plugins` loads a change into a session that is already open,
   which was not tried here.
4. It fails **open** on any malformed payload. A guard that crashes must not block unrelated
   work.
5. **On Codex it inspects no file edit.** By Codex's hooks page, read and not run, a file edit
   arrives there as `apply_patch`, a tool this guard does not inspect: such a call gets no
   decision, even one that removes entries. Only Codex's shell calls, which arrive as `Bash`, are
   judged. So there nothing but `learning-consolidator`'s own stop for approval stands between a
   file edit and the entries. The Core README's per-host table says the same.

Contract: reads the PreToolUse payload on stdin, prints a deny decision as JSON when the call
would remove entries, or would rewrite a file of the store it cannot read, without an approved
plan, prints nothing otherwise. Never raises.
"""

import datetime
import json
import os
import posixpath
import re
import shlex
import sys

LEGACY_NAME = ".ai/learnings.md"
# The legacy buffer's count: every `### ` heading at the start of a line.
ENTRY_RE = re.compile(r"^### ", re.MULTILINE)

# The store: one file per task in `.ai/learnings/`. Its files are the folder's top-level `*.md`
# files but its README, which holds example headings, not lessons.
STORE_PARTS = (".ai", "learnings")
STORE_SUFFIX = ".md"
STORE_README = "README.md"
STORE_FOLDER_NAME = ".ai/learnings/"
# What a shell denial names when the part of the command its shape was found in names both the
# legacy buffer and a store path.
BOTH_TARGETS = (LEGACY_NAME, STORE_FOLDER_NAME)
# A store entry, matched against one line outside a fenced block: the lines
# `lint learnings --list-entries` lists. A `### ` heading without `[` is not an entry.
STORE_ENTRY_RE = re.compile(r"### \[")
# Any `### ` heading, matched the same way: the legacy Write arm's count outside fenced blocks.
HEADING_RE = re.compile(r"### ")
# A line that opens or closes a fenced block, as the lint's `fence_mask` reads it.
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
# The byte order mark the lint drops once from the start of a file it reads (`utf-8-sig`).
BOM = chr(0xFEFF)

# A line this long is not judged: the call is denied with that reason. A guard that cannot
# measure must not report a pass. The longest line of a real command that named the file, over
# a month of transcripts, was 3.5 KB.
_MAX_LINE = 10000

# The file as a command names it: the whole name, in any case (the file system may not care).
# A longer name that ends in it (`seed-learnings.md`), starts with it (`learnings.md.bak`) or is
# an editor backup of it (`learnings.md~`) is another file.
_FILE_RE = re.compile(r"(?<![\w.\-])learnings\.md(?![\w.\-~])", re.IGNORECASE)

# A store path as a command names it: `.ai`, a slash, `learnings`, then either a name at the
# folder's top level that ends in `.md` or in a glob `*`, other than the README (matched by its
# exact name, as the readers match it), or nothing more than slashes (the folder itself). Either
# slash, any letter case. `.ai/learnings-pre-drain-<date>.md`, `.ai/learnings.md` (the legacy
# buffer: `_FILE_RE`), `docs/learnings/x.md`, a file in a subfolder and a longer name
# (`x.md.bak`, `x.md~`) are not one. A backslash may follow a file name, so an escaped quote
# (`\"`) ends it as a quote does.
_STORE_PATTERN = (
    r"(?<![\w.\-])\.ai[\\/]+learnings"
    r"(?:[\\/]+(?!(?-i:README\.md)(?![\w.\-~]))[^\s\"'`|;&<>()\\/]*(?:\.md|\*)(?![\w.\-~/*?])"
    r"|[\\/]*(?![\w.\-~\\/*?]))"
)
_STORE_RE = re.compile(_STORE_PATTERN, re.IGNORECASE)
# The legacy buffer or a store path: what every shape below is matched against.
_TARGET_RE = re.compile(_FILE_RE.pattern + "|" + _STORE_PATTERN, re.IGNORECASE)

# A backslash before a newline continues a command; so does a backtick in PowerShell.
_CONTINUATION = re.compile(r"\\\r?\n")
_CONTINUATION_POWERSHELL = re.compile(r"(?:\\|`)\r?\n")

# `< file` feeds the file to a command; it never writes it.
_INPUT_REDIRECT = re.compile(r"<\s*[^\s|;&<>]+")
# A redirect whose TARGET is the file: `>`, `N>` or `>|`. Not `>>` (an append), not `>&` (a
# descriptor copy such as `2>&1`), and not a `>` inside quoted code (`NR>=3`): the target must
# start right after the operator and be one word that ends in the file name or a store path.
_REDIRECT_ONTO_FILE = re.compile(
    r"(?<![>\\])>(?:&(?![\d\s-]))?\|?\s*[\"']?[^\s\"'|;&<>]{0,500}"
    r"(?:(?<![\w.\-])learnings\.md(?![\w.\-~])|" + _STORE_PATTERN + ")",
    re.IGNORECASE,
)
# A redirect inside a command's own arguments: the operator alone (the target is the next
# word) or with its target attached.
_REDIRECT_ALONE = re.compile(r"^(?:\d*>>?|&>>?|\d*<)$")
_REDIRECT_ATTACHED = re.compile(r"^(?:\d*>>?|&>>?|\d*<{1,3}|\d*>&|\d*<&)\S")
_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*([\"']?)([A-Za-z_]\w*)\1")

# `NAME=path-to-the-file` (or a store path) on the command line: later `$NAME` and `${NAME}`
# are that path.
_BASH_ASSIGNMENT = re.compile(
    r"(?<![\w$])([A-Za-z_]\w*)=([\"']?)([^\s\"';|&]*(?:learnings\.md|"
    + _STORE_PATTERN
    + r"))\2",
    re.IGNORECASE,
)
_POWERSHELL_ASSIGNMENT = re.compile(
    r"\$([A-Za-z_]\w*)\s*=\s*([\"'])([^\"']*(?:learnings\.md|"
    + _STORE_PATTERN
    + r"))\2",
    re.IGNORECASE,
)

# Words that run another command: `sudo rm file` is `rm file`.
_WRAPPERS = frozenset(
    {"sudo", "command", "builtin", "exec", "time", "nohup", "env", "nice"}
    | {"timeout", "ionice"}
    | {"then", "do", "else", "if", "while", "until", "!", "{"}
)
_LAUNCHERS = frozenset({"uv", "uvx", "poetry", "pipenv", "pyenv", "conda", "winpty"})
_POWERSHELL_SET = frozenset({"set-content", "sc"})
_POWERSHELL_CLEAR = frozenset({"clear-content", "clc"})
_POWERSHELL_REMOVE = frozenset({"remove-item", "ri", "del", "erase", "rmdir", "rd"})
_POWERSHELL_LISTERS = frozenset({"get-item", "gi", "get-childitem", "gci", "ls", "dir"})

# `tee -a` appends; the short flags tee takes are a, i and p, alone or combined, and a long
# option may be shortened to any unambiguous prefix. PowerShell takes -Append, shortened.
_TEE_APPEND = re.compile(
    r"^(?:-[aip]{0,3}a[aip]{0,3}|--a(?:p(?:p(?:e(?:n(?:d)?)?)?)?)?)$"
)
_POWERSHELL_APPEND = re.compile(
    r"^-a(?:p(?:p(?:e(?:n(?:d)?)?)?)?)?(?::\$true)?$", re.IGNORECASE
)
# `-i` takes an attached suffix (`-i.bak`); `--in-place` may be shortened to `--in`.
_SED_IN_PLACE = re.compile(r"^(?:-(?!-)[A-Za-z]*i|--in(?:-[A-Za-z-]*)?(?:=.*)?$)")
_PYTHON_WORD = re.compile(r"^(?:python[0-9.]*|py)$")
_PYTHON_DASH_C = re.compile(r"^-[A-Za-z]*c(?:[\"'].*)?$")

# What inline python does that writes. The mode is a short string, so it is matched in a short
# window (a longer one is quadratic); a backslash before the quote is a quote escaped inside a
# double-quoted `python -c "..."`.
_PYTHON_WRITES = re.compile(
    r"""\b(?:os\.)?open\s*\((?:[^()\n]|\([^()\n]*\)){0,300}?,\s*(?:mode\s*=\s*)?\\?["'](?!a)[^"']{0,8}?[wx+]"""
    r"""|\.open\s*\(\s*(?:mode\s*=\s*)?\\?["'](?!a)[^"']{0,8}?[wx+]"""
    r"|\.write_text\s*\(|\.write_bytes\s*\(|\.truncate\s*\(|\.unlink\s*\("
    r"""|\.(?:replace|rename)\s*\(\s*\\?["'][^"']*(?:learnings\.md|"""
    + _STORE_PATTERN
    + r""")\\?["']\s*\)"""
    r"|\bos\.(?:replace|rename|remove|unlink|truncate)\s*\("
    r"|\bos\.open\s*\([^)]{0,200}O_(?:TRUNC|WRONLY|RDWR)"
    r"|\bfileinput\b[^\n]{0,300}inplace"
    r"""|\\?["']--?in(?:-place)?\\?["']"""
    r"|\bshutil\.(?:copy\w*|move|rmtree)\s*\(",
    re.IGNORECASE,
)


def _targets_learnings(path):
    """Whether `path` names the legacy buffer: a path that ends in `.ai/learnings.md` in any
    letter case, either slash separating and `..` resolved, as `store_target` matches a store
    file (a case-insensitive file system resolves `.ai/Learnings.md` to the buffer)."""
    if not isinstance(path, str):
        return False
    normal = posixpath.normpath(path.replace("\\", "/")).lower()
    return normal.endswith(LEGACY_NAME)


def _as_the_lint_reads(text):
    """`text` as the lint's `read_text` reads a file: one leading byte order mark dropped (its
    `utf-8-sig`), then each CRLF and each lone CR made a newline (universal newlines), the first
    half of the store's one line model. Every text the gate counts passes here once, a file's,
    a Write's content and an Edit's resulting text alike, so a file is read with its mark kept
    (`_read_store_file`) and loses it here, never twice."""
    return (text or "").removeprefix(BOM).replace("\r\n", "\n").replace("\r", "\n")


def _count(text, *, drop_mark=True):
    """The `### ` headings of `text` read as the lint reads a file; with `drop_mark=False` a
    leading byte order mark stays, since only a file's start may carry one."""
    read = (
        _as_the_lint_reads(text)
        if drop_mark
        else _as_the_lint_reads("x" + (text or ""))[1:]
    )
    return len(ENTRY_RE.findall(read))


def _fragment_removes(edits):
    """The legacy count for an Edit: the `### ` headings each edit's old text has beyond its new.

    Only a file's start may carry a byte order mark. An old text that opens with one may be
    that start, so it loses the mark and a heading behind it counts as removed. A new text loses
    its mark only when both texts open with one (the same start, kept); a new text alone
    opening with one is no file's start, so a heading behind it is not counted as added. Both
    lean toward a denial, and an edit that keeps a marked first heading removes nothing."""
    total = 0
    for edit in edits:
        old, new = edit.get("old_string"), edit.get("new_string")
        same_start = (
            isinstance(old, str)
            and isinstance(new, str)
            and old.startswith(BOM)
            and new.startswith(BOM)
        )
        total += max(0, _count(old) - _count(new, drop_mark=same_start))
    return total


def store_target(path):
    """`.ai/learnings/<name>` when `path` names a store file, else None.

    A store file is a top-level `*.md` file of `.ai/learnings/` other than its README: the files
    every reader lists after the legacy buffer, so the gate judges exactly the files they count.
    Either slash separates and `..` is resolved; the folder names and the suffix match in any
    letter case (the file system may not care), the README by its exact name, as the readers
    match it.
    """
    if not isinstance(path, str):
        return None
    parts = posixpath.normpath(path.replace("\\", "/")).split("/")
    if len(parts) < 3:
        return None
    root, folder, name = parts[-3:]
    if (root.lower(), folder.lower()) != STORE_PARTS:
        return None
    if not name.lower().endswith(STORE_SUFFIX) or name == STORE_README:
        return None
    return "/".join((*STORE_PARTS, name))


def count_entries(text, heading=STORE_ENTRY_RE):
    """The entries of one file of the store: the lines that start with `### [` outside a fenced
    block, the entries `lint learnings --list-entries` lists. A fence line opens or closes a
    block, as the lint's `fence_mask` reads it. With `heading=HEADING_RE`, every `### ` heading
    outside a fenced block (one of the legacy Write arm's counts).

    Lines are the store's one line model, the lint's (`read_text`, then `newline_lines`): one
    leading byte order mark dropped, a CRLF and a lone CR each end a line, and then a line ends
    at the newline alone, so a line separator, a form feed, a vertical tab or any other
    character `str.splitlines` breaks at ends nothing. The text is translated here, not when a
    file is read, because a Write's content and an Edit's resulting text reach this count as
    the payload gives them, and each text loses one mark, as the lint drops one from the file
    the call leaves."""
    count = 0
    inside = False
    for line in _as_the_lint_reads(text).split("\n"):
        if FENCE_RE.match(line) is not None:
            inside = not inside
        elif not inside and heading.match(line) is not None:
            count += 1
    return count


def _read_store_file(path):
    """A file of the store (the legacy buffer or a store file): bytes that are not UTF-8
    replaced, and universal newlines, so a CRLF and a lone CR each end a line. A leading byte
    order mark is kept: the count drops one from every text it reads (`_as_the_lint_reads`), so
    the file loses one mark there, as the lint's `utf-8-sig` drops one, and not a second here.
    Raises `OSError` when it cannot be read, a folder at its path among them."""
    with open(path, encoding="utf-8", errors="replace", newline=None) as fh:
        return fh.read()


def _absent(path, store):
    """Whether nothing stands at `path` once opening it raised `FileNotFoundError`: no link
    that names nothing at its path, nor, for a store file, at the store folder's path. A link
    that names nothing is there for `lstat` and opening it fails: a part that cannot be read,
    never an absent file, as the lint and `drain_audit.py` read it."""
    if os.path.lexists(path):
        return False
    folder = os.path.dirname(os.path.normpath(path))
    return not (store and os.path.lexists(folder) and not os.path.isdir(folder))


def _write_counts(text, legacy):
    """The counts a Write is judged by. A store file: its entries. The legacy buffer: its
    entries too, and beside them every `### ` heading, in the whole text (the count this arm has
    always used) and outside fenced blocks."""
    if legacy:
        return (count_entries(text), _count(text), count_entries(text, HEADING_RE))
    return (count_entries(text),)


def _write_removes(path, content, legacy):
    """The entries a Write of `content` over the file at `path` removes, the largest fall of
    any count; None when the file exists and cannot be read, so it cannot be counted
    (cannot-measure is never a pass). A file that does not exist is new: creating it removes
    nothing. A link that names nothing, at the file's path or at the store folder's, is a file
    that cannot be read (`_absent`). The content is counted first, so content that is not text
    raises before the file is read, and a malformed payload fails open whatever the file is."""
    after = _write_counts(content, legacy)
    try:
        before = _write_counts(_read_store_file(path), legacy)
    except FileNotFoundError:
        return 0 if _absent(path, store=not legacy) else None
    except OSError:
        return None
    return max(0, *(old - new for old, new in zip(before, after, strict=True)))


def _store_edit_removes(path, edits):
    """The entries an Edit or MultiEdit removes from the file of the store at `path`, the legacy
    buffer or a store file.

    Only that file is read. Each edit is applied to it as the tool applies it, and its entries
    are counted before and after that edit, so an edit that removes a lesson is a removal even
    when a later edit of the same call adds one. When the file cannot be read, or an edit's old
    text is not in it, the file after the call cannot be counted: the removed text is counted
    instead, every `### ` heading in it, as the legacy arm counts (cannot-measure is never a pass).
    """
    try:
        text = _read_store_file(path)
    except OSError:
        return _fragment_removes(edits)
    removed = 0
    before = count_entries(text)
    for e in edits:
        old, new = e.get("old_string"), e.get("new_string")
        if not (isinstance(old, str) and old and old in text and isinstance(new, str)):
            return _fragment_removes(edits)
        if e.get("replace_all"):
            text = text.replace(old, new)
        else:
            text = text.replace(old, new, 1)
        after = count_entries(text)
        removed += max(0, before - after)
        before = after
    return removed


def _expand_variables(text, tool):
    """Replace `$NAME` by the file when the command assigns the file name to NAME."""
    pattern = _POWERSHELL_ASSIGNMENT if tool == "PowerShell" else _BASH_ASSIGNMENT
    for match in list(pattern.finditer(text))[:8]:
        name, value = match.group(1), match.group(3)
        text = re.sub(
            r"\$\{?" + re.escape(name) + r"\}?(?!\w)",
            lambda _, value=value: value,
            text,
            flags=re.IGNORECASE if tool == "PowerShell" else 0,
        )
    return text


def _pipelines(text, tool):
    """Split a command into pipelines of segments the way a shell reads it.

    Quotes, comments and heredoc bodies are honoured: `;` `&&` `||` and a newline end a
    pipeline, `|` ends a segment inside one, a lone `&` ends both in a shell (it is the call
    operator in PowerShell), and none of them counts inside quotes. Heredoc body lines are
    text, not commands, so they are dropped here (the python check reads the raw text).
    """
    escape = "`" if tool == "PowerShell" else "\\"
    pipelines, segments, buf = [], [], []
    quote, pending = None, []
    i, n = 0, len(text)

    def end_segment():
        segment = "".join(buf).strip()
        buf.clear()
        if segment:
            segments.append(segment)

    def end_pipeline():
        end_segment()
        if segments:
            pipelines.append(segments[:])
        segments.clear()

    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if quote:
            buf.append(c)
            if c == escape and quote == '"' and nxt:
                buf.append(nxt)
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif c == escape and nxt:
            buf.append(c + nxt)
            i += 1
        elif c == "<" and nxt == "<" and tool != "PowerShell":
            marker = _HEREDOC.match(text, i)
            if marker:
                pending.append(marker.group(2))
            buf.append(c)
        elif c == "#" and (not buf or buf[-1].isspace()):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif c == "\n":
            end_pipeline()
            while pending and i + 1 < n:
                terminator = pending.pop(0)
                i += 1
                while i < n:
                    end = text.find("\n", i)
                    line = text[i : end if end != -1 else n]
                    i = end if end != -1 else n
                    if line.strip() == terminator:
                        break
                    i += 1
            pending.clear()
        elif c == ";":
            end_pipeline()
        elif c == "&" and nxt == "&":
            end_pipeline()
            i += 1
        elif c == "&" and (
            nxt == ">" or (buf and buf[-1] in "<>") or tool == "PowerShell"
        ):
            buf.append(c)
        elif c == "&":
            end_pipeline()
        elif c == "|" and nxt == "|":
            end_pipeline()
            i += 1
        elif c == "|" and buf and buf[-1] == ">":
            buf.append(c)
        elif c == "|":
            end_segment()
        else:
            buf.append(c)
        i += 1
    end_pipeline()
    return pipelines


def _words(segment):
    try:
        return shlex.split(segment, posix=False)
    except ValueError:
        return segment.split()


def _command(words):
    """The command word (lower case, no path, no .exe) and the words after it."""
    skipping = False
    for i, raw in enumerate(words):
        word = raw.lstrip("({")
        if skipping and (word.startswith("-") or re.fullmatch(r"\d+[smhd]?", word)):
            continue
        skipping = False
        if not word or re.fullmatch(r"[A-Za-z_]\w*=.*", word):
            continue
        if word.lower() in _WRAPPERS:
            skipping = word.lower() in {"timeout", "nice", "ionice"}
            continue
        name = re.split(r"[/\\]", word.strip("'\""))[-1].lower()
        return (name[:-4] if name.endswith(".exe") else name), words[i + 1 :]
    return "", []


def _strip_redirects(args):
    kept, skip = [], False
    for word in args:
        if skip:
            skip = False
        elif _REDIRECT_ALONE.match(word):
            skip = True
        elif not _REDIRECT_ATTACHED.match(word):
            kept.append(word)
    return kept


def _names_file(word):
    return _TARGET_RE.search(word) is not None


def _outside_parentheses(args):
    """The arguments that are not inside a parenthesised sub-expression (those are being read)."""
    depth, kept = 0, []
    for word in args:
        if depth <= 0:
            kept.append(word)
        depth += word.count("(") - word.count(")")
    return kept


def _python_arguments(cmd, args):
    if cmd in _LAUNCHERS:
        for j, word in enumerate(args):
            if _PYTHON_WORD.match(word.lower()):
                return args[j + 1 :]
        return None
    return args if _PYTHON_WORD.match(cmd) else None


def _is_inline_python(segment):
    """True when this segment runs python on a script it was given inline or on stdin."""
    cmd, args = _command(_words(segment))
    py_args = _python_arguments(cmd, args)
    if py_args is None:
        return False
    positional = [a for a in py_args if not a.startswith("-")]
    return (
        any(_PYTHON_DASH_C.match(a) for a in py_args)
        or "-" in py_args
        or "<<" in segment
        or not positional
    )


def _segment_shape(segment, tool):
    """The first rewrite-or-delete shape of one command segment that names the file, or None."""
    if _REDIRECT_ONTO_FILE.search(_INPUT_REDIRECT.sub(" ", segment)):
        return "a redirect that overwrites the file (>)"
    cmd, args = _command(_words(segment))
    args = _strip_redirects(args)
    named = [a for a in args if _names_file(a)]
    if cmd in ("rm", "unlink") and named:
        return "rm on the file"
    if cmd == "mv":
        operands = [a for a in args if not a.startswith("-")]
        if len(operands) >= 2 and _names_file(operands[-1]):
            return "mv onto the file"
    if cmd == "sed" and named and any(_SED_IN_PLACE.match(a) for a in args):
        return "an in-place sed (sed -i)"
    append = _POWERSHELL_APPEND if tool == "PowerShell" else _TEE_APPEND
    if (
        cmd in ("tee", "tee-object")
        and named
        and not any(append.match(a) for a in args if a.startswith("-"))
    ):
        return "tee without -a on the file"
    if cmd == "find" and named:
        executed = [
            args[k + 1].lower() for k, a in enumerate(args[:-1]) if a == "-exec"
        ]
        if "-delete" in args or any(w in ("rm", "unlink", "mv") for w in executed):
            return "find deleting the file"
    if cmd == "git" and named and "rm" in args and "--cached" not in args:
        return "git rm on the file"
    if tool == "PowerShell":
        outside = [a for a in _outside_parentheses(args) if _names_file(a)]
        if outside and cmd in _POWERSHELL_SET:
            return "Set-Content on the file"
        if outside and cmd in _POWERSHELL_CLEAR:
            return "Clear-Content on the file"
        if outside and cmd in _POWERSHELL_REMOVE:
            return "Remove-Item on the file"
        if (
            outside
            and cmd == "out-file"
            and not any(_POWERSHELL_APPEND.match(a) for a in args if a.startswith("-"))
        ):
            return "Out-File without -Append on the file"
    return None


def _pipeline_shape(pipeline, tool):
    """The first shape of one pipeline with the text it was found in, or None: the segment, or
    the whole pipeline for a shape one segment feeds another (`ls file | xargs rm`)."""
    names_file = [_names_file(s) for s in pipeline]
    for index, segment in enumerate(pipeline):
        shape = _segment_shape(segment, tool)
        if shape:
            return shape, segment
        cmd, args = _command(_words(segment))
        if cmd == "xargs" and any(names_file):
            nested = [a.lower() for a in args if not a.startswith("-")]
            if any(a in ("rm", "unlink") for a in nested):
                return "rm fed the file by xargs", " | ".join(pipeline)
        if (
            tool == "PowerShell"
            and index > 0
            and cmd in _POWERSHELL_REMOVE | _POWERSHELL_CLEAR
            and any(names_file[:index])
            and _command(_words(pipeline[0]))[0] in _POWERSHELL_LISTERS
        ):
            return (
                "Remove-Item or Clear-Content fed the file by a pipeline",
                " | ".join(pipeline),
            )
    return None


def _shell_match(cmd, tool):
    """The first shape in a shell command that can rewrite or delete the file, with the text it
    was found in (a segment, a pipeline, or the whole command for the line limit and inline
    python), so the denial names the file that part names; None when there is no shape."""
    continuation = _CONTINUATION_POWERSHELL if tool == "PowerShell" else _CONTINUATION
    flat = continuation.sub(" ", cmd)
    if any(len(line) > _MAX_LINE for line in flat.splitlines()):
        return f"a line over {_MAX_LINE} characters, which the guard cannot judge", flat
    flat = _expand_variables(flat, tool)
    if not _TARGET_RE.search(flat):
        return None
    pipelines = _pipelines(flat, tool)
    if _PYTHON_WRITES.search(flat) and any(
        _is_inline_python(segment) for pipeline in pipelines for segment in pipeline
    ):
        return (
            "an inline python script that writes the file (python -c or a script on stdin)",
            flat,
        )
    for pipeline in pipelines:
        match = _pipeline_shape(pipeline, tool)
        if match:
            return match
    return None


def _shell_shape(cmd, tool):
    """Name the first shape in a shell command that can rewrite or delete the file, or None."""
    match = _shell_match(cmd, tool)
    return match[0] if match else None


def _shell_target(where):
    """The file a shell denial names: the legacy buffer, the store, or both, as `where`, the
    part of the command its shape was found in, names them. A part that names neither (a line
    too long to judge that holds only a longer name) is the legacy buffer, as before the store."""
    store = _STORE_RE.search(where) is not None
    if _FILE_RE.search(where) is None:
        return STORE_FOLDER_NAME if store else LEGACY_NAME
    return BOTH_TARGETS if store else LEGACY_NAME


def _gate_record_exists(project_dir):
    """A non-trivial gate record dated today. Empty or missing -> no gate."""
    today = datetime.date.today().isoformat()
    path = os.path.join(
        project_dir, ".ai", "consolidation-gates", f"{today}-plan-approved.md"
    )
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return len(fh.read().strip()) >= 200, path
    except OSError:
        return False, path


def _appending(target):
    """Who the closing sentence says is never blocked: the legacy buffer, a store file, or both."""
    if target == BOTH_TARGETS:
        return "learnings.md or a store file"
    return "learnings.md" if target == LEGACY_NAME else "a store file"


def _what_it_removes(removed, target):
    """What the call would do to `target`: remove a counted number of entries, or, when the file
    cannot be read (`removed` is None), rewrite a file whose entries cannot be counted."""
    if removed is None:
        return (
            f"would rewrite {target}, which cannot be read, so the entries it removes "
            "cannot be counted"
        )
    return (
        f"would remove {removed} entr"
        + ("y" if removed == 1 else "ies")
        + f" from {target}"
    )


def _reason(path, removed, target=LEGACY_NAME):
    return (
        f"BLOCKED: this call {_what_it_removes(removed, target)}, and no approved "
        "consolidation plan exists for today.\n\n"
        "A drain removes the only copy of knowledge that promotions are supposed to have "
        "re-homed. learning-consolidator Phase 3 requires the plan to be presented and "
        "APPROVED first; the 2026-09-13 drain removed 263 entries without one.\n\n"
        "To proceed:\n"
        "  1. Present the Phase 3 consolidation plan to the operator and WAIT.\n"
        f"  2. On approval, record it at: {path}\n"
        "  3. Re-run this edit.\n\n"
        f"Appending to {_appending(target)} is never blocked - only removal is."
    )


def _shell_reason(path, shape, target=LEGACY_NAME):
    """The text for the shell arm, which sees a command and not the entries it would touch."""
    store = f"a file of the learnings store under {STORE_FOLDER_NAME}"
    if target == BOTH_TARGETS:
        named = f"{LEGACY_NAME} or {store}"
    else:
        named = target if target == LEGACY_NAME else store
    return (
        "BLOCKED: this shell call may rewrite or delete "
        f"{named} ({shape}), and no approved consolidation plan exists for today.\n\n"
        "The guard reads the command text and cannot tell what the call does to the file: "
        "nothing is known to be removed.\n\n"
        "These routes are never blocked:\n"
        "  - count entries: Grep in count mode, pattern ^### \\[\n"
        "  - read entries: Read with offset and limit\n"
        "  - add an entry: Edit appending under the entry's own category header\n\n"
        "Retrying the same change through another route (another shell, an interpreter, a "
        "copy of the file, another spelling of its name) is the breach this gate exists to "
        "stop, not a way round it.\n\n"
        "If this really is a drain, learning-consolidator Phase 3 requires the plan to be "
        "presented and APPROVED first:\n"
        "  1. Present the Phase 3 consolidation plan to the operator and WAIT.\n"
        f"  2. On approval, record it at: {path}\n"
        "  3. Re-run the call.\n\n"
        f"Appending to {_appending(target)} is never blocked when it is written as an "
        "append: only a call shaped like a rewrite or a removal is."
    )


def main():
    try:
        payload = json.load(sys.stdin)
        tool = payload.get("tool_name", "")
        ti = payload.get("tool_input", {}) or {}
    except Exception:
        return  # fail open

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    removed = 0
    shape = None
    target = LEGACY_NAME

    try:
        if tool in ("Edit", "MultiEdit"):
            file_path = ti.get("file_path")
            edits = ti.get("edits") or [ti]
            if _targets_learnings(file_path):
                removed = max(
                    _fragment_removes(edits), _store_edit_removes(file_path, edits)
                )
            else:
                target = store_target(file_path)
                if target is None:
                    return
                removed = _store_edit_removes(file_path, edits)

        elif tool == "Write":
            file_path = ti.get("file_path")
            legacy = _targets_learnings(file_path)
            if not legacy:
                target = store_target(file_path)
                if target is None:
                    return
            removed = _write_removes(file_path, ti.get("content"), legacy)

        elif tool in ("Bash", "PowerShell"):
            cmd = ti.get("command", "")
            if not isinstance(cmd, str):
                return
            if _STORE_RE.search(cmd) is None and "learnings.md" not in cmd.lower():
                return
            match = _shell_match(cmd, tool)
            if match is None:
                return
            shape, where = match
            target = _shell_target(where)

        else:
            return
    except Exception:
        return  # fail open

    if shape is None and removed == 0:
        return

    ok, path = _gate_record_exists(project_dir)
    if ok:
        return

    if shape:
        reason = _shell_reason(path, shape, target)
    else:
        reason = _reason(path, removed, target)
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
