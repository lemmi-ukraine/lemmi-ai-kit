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
4. It fails **open** on any malformed payload, and on an error of its own, which it reports once a
   session (`own_error`). A guard that crashes must not block unrelated work.
5. **On Codex it inspects no file edit.** By Codex's hooks page, read and not run, a file edit
   arrives there as `apply_patch`, a tool this guard does not inspect: such a call gets no
   decision, even one that removes entries. Only Codex's shell calls, which arrive as `Bash`, are
   judged. So there nothing but `learning-consolidator`'s own stop for approval stands between a
   file edit and the entries. The Core README's per-host table says the same.

Contract: reads the PreToolUse payload on stdin, prints a deny decision as JSON when the call
would remove entries, or would rewrite a file of the store it cannot read, without an approved
plan, prints nothing otherwise. Never raises. After that it leaves a line in the project's
`.ai/tmp/hooks.log` (`leave_a_line`) for a refusal, and for the first shell call of a session on
a day that it lets through. An edit that it lets through leaves none: to find the project can
take a tenth of a second beside many folders. Before a shell call the shell-prefix hook takes
that time as well, side by side with this one; before an edit this one runs alone.
"""

import datetime
import json
import os
import posixpath
import re
import shlex
import sys
import time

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
    """A file of the store (the legacy buffer or a store file), or today's gate record: bytes that
    are not UTF-8 replaced, and universal newlines, so a CRLF and a lone CR each end a line. A
    leading byte order mark is kept: the count drops one from every text it reads
    (`_as_the_lint_reads`), so the file loses one mark there, as the lint's `utf-8-sig` drops
    one, and not a second here. Raises `OSError` when it cannot be read, and for anything but a
    regular file: a named pipe is not waited on, since a gate the host kills denies nothing, and
    a link to the null device is no empty file."""
    data = _kp_bytes(path, None)
    if data is None:
        raise OSError(f"not a regular file: {path}")
    text = data.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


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
        return len(_read_store_file(path).strip()) >= 200, path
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
        "re-homed. Phase 3 of lemmi-ai-kit-learning:learning-consolidator (install the plugin "
        "lemmi-ai-kit-learning@lemmi if it is missing) requires the plan to be presented and "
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
        "  - add an entry: Edit appending under the entry's own category header\n"
        "  - change another file whose text mentions the lessons: Edit or Write on that file\n\n"
        "Retrying the same change through another route (another shell, an interpreter, a "
        "copy of the file, another spelling of its name) is the breach this gate exists to "
        "stop, not a way round it.\n\n"
        "If this really is a drain, Phase 3 of lemmi-ai-kit-learning:learning-consolidator "
        "(install the plugin lemmi-ai-kit-learning@lemmi if it is missing) requires the plan "
        "to be presented and APPROVED first:\n"
        "  1. Present the Phase 3 consolidation plan to the operator and WAIT.\n"
        f"  2. On approval, record it at: {path}\n"
        "  3. Re-run the call.\n\n"
        f"Appending to {_appending(target)} is never blocked when it is written as an "
        "append: only a call shaped like a rewrite or a removal is."
    )


# --- kit project: begin ---------------------------------------------------------------------------
# A copy of the support CLI's lemmi_ai_kit.workspace.kit_project, byte for byte the same in every
# standalone file that holds this block (skill scripts and hooks), each of which imports only the
# standard library. tests/test_kit_project.py names them, holds them equal to one another and their
# answers equal to the support CLI's. Edit all of them together, or none.
class KitProjectUnknown(Exception):
    """The kit project cannot be measured: `path` names what could not be read, `what` says why.
    Which project a session's lessons and usage belong in is then unknown."""

    def __init__(self, path: str, what: str) -> None:
        super().__init__(f"{path}: could not measure: {what}")
        self.path = path
        self.what = what


# A line: its number from 1, its text, and whether it is fenced.
_KpLine = tuple[int, str, bool]
_KP_MAP_PARTS = (".ai", "team-map.md")
_KP_COLUMNS = (
    "Service",
    "Owner",
    "Language",
    "Rules file",
    "Test command",
    "Produces",
    "Consumes",
)
_KP_NOT_OPENED = "it resolves outside the workspace or cannot be resolved; not opened"
_KP_MAP_BYTES = 4 * 1024 * 1024  # workspace.MAP_BYTES
_KP_POINTER = b"gitdir: "  # workspace.GIT_POINTER
_KP_POINTER_BYTES = 64 * 1024  # workspace.GIT_POINTER_BYTES
# The patterns of workspace.MARKER_RE and spec_tables' fence, delimiter-row and cell readers, kept
# as text and compiled by `re`'s own cache, so no file gains a compiled pattern of its own.
_KP_MARKER = r"\s*<!--\s*lemmi-ai-kit:(?P<edge>begin|end)\s+(?P<id>[A-Za-z0-9_-]+)(?:\s.*?)?-->\s*"
_KP_FENCE = r"\s*(?P<run>`{3,}+(?!.*`)|~{3,})(?P<rest>.*)"
_KP_DELIMITER = r"\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?"
_KP_PIPE = r"(?<!\\)\|"
# The working folders of a `.ai/`, and what macOS writes in a folder opened in Finder
# (workspace.WORKING_FOLDERS, workspace.FINDER_FILE).
_KP_WORKING = frozenset({"handoffs", "retrospectives", "tasks", "tmp"})
_KP_FINDER = ".DS_Store"


def _kp_marks(folder: str, entry: str) -> bool:
    """Whether `folder`'s `.ai` or `.git` entry marks it a project: `.ai` a folder, `.git` a
    folder or a worktree's file (checks.marks_a_project)."""
    path = os.path.join(folder, entry)
    return os.path.isdir(path) or (entry == ".git" and os.path.isfile(path))


def _kp_own(folder: str) -> bool:
    """Whether `folder` holds a `.ai/` folder of its own for rules 1 and 2: one that is empty,
    cannot be listed, or holds a name besides `.DS_Store` that is no working folder. One that
    holds only working folders is passed over (workspace._working_only)."""
    if not _kp_marks(folder, ".ai"):
        return False
    try:
        with os.scandir(os.path.join(folder, ".ai")) as entries:
            names = {entry.name for entry in entries} - {_KP_FINDER}
    except OSError:
        return True
    return not names or not names <= _KP_WORKING


def _kp_bytes(opened: str, limit: int | None) -> bytes | None:
    """The bytes of the file at `opened` when it is a regular file of at most `limit` bytes (any
    size with no limit), else None: opened without waiting and statted open, so a named pipe or
    a device never holds a hook, and read no further than one byte past `limit`
    (workspace._bytes_within). OSError when it cannot be opened or read."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(opened, flags)
    try:
        if os.fstat(descriptor).st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
            return None
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(-1 if limit is None else limit + 1)
    finally:
        os.close(descriptor)
    return data if limit is None or len(data) <= limit else None


def _kp_seen(path: str, named: str) -> bool:
    """Whether anything sits at `path`, a link not followed; could not measure naming `named` when
    the system refuses to say."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"it could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return True


def _kp_is_file(path: str, named: str) -> bool:
    """Whether `path` is a regular file, links followed; could not measure naming `named`."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return os.path.isfile(path)


def _kp_is_link(path: str) -> bool:
    """A symlink, or on Windows a junction (stat.IO_REPARSE_TAG_MOUNT_POINT)."""
    if os.path.islink(path):
        return True
    if sys.platform == "win32":
        try:
            return os.lstat(path).st_reparse_tag == 0xA0000003
        except OSError:
            return False
    return False


def _kp_same(first: str, second: str) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


def _kp_within(path: str, root: str) -> bool:
    path, root = os.path.normcase(path), os.path.normcase(root)
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive
        return False


def _kp_guard(workspace: str, path: str) -> str | None:
    """`path` resolved, when it stays inside `workspace` read lexically and after its links are
    followed; None when it leaves (workspace.guard)."""
    root = os.path.normpath(os.path.abspath(workspace))
    lexical = os.path.normpath(os.path.join(root, path))
    if not _kp_within(lexical, root):
        return None
    try:
        resolved = os.path.realpath(lexical)
        real_root = os.path.realpath(root)
    except (OSError, ValueError):
        return None
    return resolved if _kp_within(resolved, real_root) else None


def _kp_fence(text: str) -> tuple[str, str] | None:
    match = re.fullmatch(_KP_FENCE, text)
    return None if match is None else (match["run"], match["rest"].strip())


def _kp_closes(run: str, opening: str) -> bool:
    return run[0] == opening[0] and len(run) >= len(opening)


def _kp_spans(texts: list[str]) -> list[tuple[int, int | None]]:
    """The fenced blocks among `texts`, each its opening index and its closing one, None for a
    block that runs to the end (spec_tables._fence_spans)."""
    spans: list[tuple[int, int | None]] = []
    opened: tuple[int, str] | None = None
    for index, text in enumerate(texts):
        fence = _kp_fence(text)
        if fence is None:
            continue
        if opened is None:
            opened = (index, fence[0])
        elif _kp_closes(fence[0], opened[1]) and not fence[1]:
            spans.append((opened[0], index))
            opened = None
    if opened is not None:
        spans.append((opened[0], None))
    return spans


def _kp_refuse_open_fences(path: str, texts: list[str]) -> None:
    for first, last in _kp_spans(texts):
        if last is None:
            raise KitProjectUnknown(path, "a code block that is never closed")
        opening = _kp_fence(texts[first])
        for text in texts[first + 1 : last]:
            inner = _kp_fence(text)
            if opening and inner and _kp_closes(inner[0], opening[0]):
                why = "a code block that holds the opening fence of another block"
                raise KitProjectUnknown(path, why)


def _kp_read(path: str, opened: str, markdown: bool) -> list[_KpLine]:
    """The lines of the file at `opened`, named `path`: could not measure when it cannot be read
    or is not UTF-8 text, and for a Markdown file when a code block cannot be closed
    (spec_tables.read_document)."""
    try:
        data = _kp_bytes(opened, None)
    except FileNotFoundError:
        raise KitProjectUnknown(path, "the file is absent") from None
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(path, why) from None
    if data is None:
        raise KitProjectUnknown(path, "the file is no regular file; not read")
    body = data.removeprefix(b"\xef\xbb\xbf")
    if b"\0" in body:
        why = "the file holds a NUL character, so it is not UTF-8 text"
        raise KitProjectUnknown(path, why)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise KitProjectUnknown(path, "the file is not UTF-8 text") from None
    texts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if texts and not texts[-1]:
        texts.pop()
    if markdown:
        _kp_refuse_open_fences(path, texts)
    fenced = [False] * len(texts)
    for first, last in _kp_spans(texts):
        for index in range(first, len(texts) if last is None else last + 1):
            fenced[index] = True
    return [
        (number, line, mark)
        for number, (line, mark) in enumerate(zip(texts, fenced, strict=True), start=1)
    ]


def _kp_blocks(path: str, lines: list[_KpLine], block: str) -> list[list[_KpLine]]:
    """The bodies of every `block` block of `lines`; could not measure for a broken marker
    (workspace.blocks_in)."""
    found: list[list[_KpLine]] = []
    opened: int | None = None
    for number, text, fenced in lines:
        match = None if fenced else re.fullmatch(_KP_MARKER, text)
        if match is None or match["id"] != block:
            continue
        if match["edge"] == "begin":
            if opened is not None:
                why = f"a second begin marker of {block} before the end of the one at line {opened}"
                raise KitProjectUnknown(path, why)
            opened = number
            continue
        if opened is None:
            why = f"an end marker of {block} with no begin marker"
            raise KitProjectUnknown(path, why)
        found.append(lines[opened : number - 1])
        opened = None
    if opened is not None:
        raise KitProjectUnknown(path, f"a begin marker of {block} with no end marker")
    return found


def _kp_marked_blocks(workspace: str, path: str, block: str) -> list[list[_KpLine]]:
    """Every `block` block of the Markdown file at `path`; none when it is absent or no regular
    file (workspace.marked_blocks)."""
    if not _kp_seen(path, path):
        return []
    guarded = _kp_guard(workspace, path)
    if guarded is None:
        raise KitProjectUnknown(path, _KP_NOT_OPENED)
    if not _kp_is_file(guarded, path):
        return []
    return _kp_blocks(path, _kp_read(path, guarded, True), block)


def _kp_cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(_KP_PIPE, stripped)]


def _kp_is_row(line: _KpLine) -> bool:
    return not line[2] and "|" in line[1] and bool(line[1].strip())


def _kp_piped(line: _KpLine) -> bool:
    return line[1].lstrip().startswith("|")


def _kp_is_folder_name(name: str) -> bool:
    return bool(name) and name not in (".", "..") and not ({"/", "\\"} & set(name))


def _kp_values(cell: str) -> list[str]:
    """The values of a list cell, split at each comma outside parentheses
    (spec_tables.split_values with the empty token `-`)."""
    text = cell.strip()
    if not text or text == "-":
        return []
    values: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "," and depth == 0:
            values.append("".join(current).strip())
            current = []
            continue
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        current.append(char)
    values.append("".join(current).strip())
    return values


def _kp_table_starts(lines: list[_KpLine]) -> list[int]:
    starts: list[int] = []
    index = 0
    while index + 1 < len(lines):
        header, delimiter = lines[index], lines[index + 1]
        if (
            _kp_is_row(header)
            and _kp_is_row(delimiter)
            and re.fullmatch(_KP_DELIMITER, delimiter[1])
        ):
            starts.append(index)
            index += 2
            while index < len(lines) and _kp_is_row(lines[index]):
                index += 1
            continue
        index += 1
    return starts


def _kp_table(path: str, body: list[_KpLine]) -> tuple[list[str], list[list[str]]]:
    """The columns and the rows of the one table in a `team-map` block's body, with every refusal
    of the table reader (spec_tables.read_table)."""
    starts = _kp_table_starts(body)
    if len(starts) != 1:
        why = "no table" if not starts else "a second table"
        raise KitProjectUnknown(path, f"{why} under the team-map block")
    columns = _kp_cells(body[starts[0]][1])
    if len(_kp_cells(body[starts[0] + 1][1])) != len(columns):
        why = "the table under the team-map block has a delimiter row unlike its header"
        raise KitProjectUnknown(path, why)
    if len(set(columns)) != len(columns):
        why = "the table under the team-map block repeats a column"
        raise KitProjectUnknown(path, why)
    missing = [column for column in _KP_COLUMNS if column not in columns]
    if missing:
        why = f"the table under the team-map block has no {', '.join(missing)} column"
        raise KitProjectUnknown(path, why)
    rows: list[list[str]] = []
    after = starts[0] + 2
    while after < len(body) and _kp_is_row(body[after]):
        cells = _kp_cells(body[after][1])
        if len(cells) != len(columns):
            why = f"a row of the table under the team-map block has {len(cells)} cells"
            raise KitProjectUnknown(path, why)
        rows.append(cells)
        after += 1
    piped = all(_kp_piped(line) for line in body[starts[0] : after])
    for line in body[after:]:
        if _kp_is_row(line) and (_kp_piped(line) or not piped):
            why = "a row after the end of the table under the team-map block"
            raise KitProjectUnknown(path, why)
    return columns, rows


def _kp_services(path: str, body: list[_KpLine]) -> frozenset[str]:
    """The services a `team-map` block's table lists whose names each name one folder, with every
    refusal of the team map's reader (spec_tables.read_team_map_table)."""
    columns, rows = _kp_table(path, body)
    names: set[str] = set()
    for cells in rows:
        row = dict(zip(columns, cells, strict=True))
        service = row["Service"]
        if service in ("", "-") or "," in service:
            why = "the team-map block: a Service cell is empty or names more than one value"
            raise KitProjectUnknown(path, why)
        if "" in _kp_values(row["Produces"]) or "" in _kp_values(row["Consumes"]):
            why = "the team-map block: a list cell holds an empty value between two commas"
            raise KitProjectUnknown(path, why)
        if _kp_is_folder_name(service):
            names.add(service)
    return frozenset(names)


def _kp_names_listed(lines: list[_KpLine]) -> frozenset[str]:
    """The service names `lines` list, read leniently (workspace._names_listed)."""
    rows = [line[1] for line in lines if _kp_is_row(line)]
    header = next(
        (index for index, row in enumerate(rows) if "Service" in _kp_cells(row)), None
    )
    if header is None:
        return frozenset()
    column = _kp_cells(rows[header]).index("Service")
    names: set[str] = set()
    for row in rows[header + 1 :]:
        cells = _kp_cells(row)
        if re.fullmatch(_KP_DELIMITER, row) or column >= len(cells):
            continue
        if _kp_is_folder_name(cells[column]):
            names.add(cells[column])
    return frozenset(names)


def _kp_map_read_whole(parent: str, map_file: str) -> frozenset[str]:
    """The services of the map file `map_file` at `parent`, read with every refusal of the kit,
    a file with no `team-map` block or with two refused too (workspace._map_read_whole)."""
    blocks = _kp_marked_blocks(parent, map_file, "team-map")
    if len(blocks) != 1:
        why = f"the map file holds {len(blocks)} team-map blocks; it needs exactly one"
        raise KitProjectUnknown(map_file, why)
    return _kp_services(map_file, blocks[0])


def _kp_names_read_leniently(parent: str, map_file: str) -> frozenset[str]:
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        return frozenset()
    try:
        return _kp_names_listed(_kp_read(map_file, guarded, False))
    except KitProjectUnknown:
        return frozenset()


def _kp_has_repository(folder: str, services: frozenset[str]) -> bool:
    return any(os.path.lexists(os.path.join(folder, name, ".git")) for name in services)


def _kp_counts_at(parent: str, tracked: str, services: frozenset[str]) -> bool:
    """Whether a map at `tracked` listing `services` counts at `parent` (workspace._counts_at)."""
    if _kp_same(tracked, parent):
        return True
    return _kp_has_repository(parent, services) and not _kp_has_repository(
        tracked, services
    )


_KpJudged = tuple[tuple[str, frozenset[str]] | None, KitProjectUnknown | None]


def _kp_judged(parent: str, map_file: str) -> _KpJudged:
    """A map that reads and counts at `parent`, as its tracked location and services; or the
    refusal of a map of which nothing reads, as an entry that cannot be read; or neither. A map
    the kit refuses whose names, read leniently, count at `parent` raises its refusal
    (workspace._judged_map)."""
    tracked = os.path.dirname(os.path.dirname(map_file))
    try:
        services = _kp_map_read_whole(parent, map_file)
    except KitProjectUnknown as refusal:
        names = _kp_names_read_leniently(parent, map_file)
        if _kp_counts_at(parent, tracked, names):
            raise
        return (None, None) if names else (None, refusal)
    if not _kp_counts_at(parent, tracked, services):
        return None, None
    return (tracked, services), None


def _kp_folders_in(parent: str) -> list[str]:
    """The folders directly inside `parent` in name order, a dot-entry and a link never among them
    (workspace._folders_in)."""
    try:
        with os.scandir(parent) as entries:
            found = [
                entry.path
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
                and not _kp_is_link(entry.path)
            ]
    except OSError as error:
        why = f"the folder could not be listed ({type(error).__name__})"
        raise KitProjectUnknown(parent, why) from None
    return sorted(found, key=lambda path: os.path.normcase(os.path.basename(path)))


def _kp_map_file_of(parent: str, folder: str) -> str | None:
    """The map file of `folder` (`parent`, or a repository directly inside it), read whole, or None;
    could not measure for the entry, its `.ai/` or its map file, and for a map file that is no
    regular file or holds more than `_KP_MAP_BYTES` (workspace._map_file_of)."""
    kit = os.path.join(folder, ".ai")
    map_file = os.path.join(folder, *_KP_MAP_PARTS)
    if folder != parent and not _kp_seen(os.path.join(folder, ".git"), folder):
        return None
    if not _kp_seen(kit, folder) or not _kp_seen(map_file, kit):
        return None
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        raise KitProjectUnknown(map_file, _KP_NOT_OPENED)
    try:
        data = _kp_bytes(guarded, _KP_MAP_BYTES)
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(map_file, why) from None
    if data is None:
        why = f"the file is no regular file of at most {_KP_MAP_BYTES} bytes; not read"
        raise KitProjectUnknown(map_file, why)
    return map_file


def _kp_claude_holds_team_block(folder: str) -> bool:
    """Whether `folder`'s `CLAUDE.md` holds a `team-block` marker outside a code fence; a broken one
    counts (workspace._claude_holds_team_block)."""
    path = os.path.join(folder, "CLAUDE.md")
    try:
        guarded = _kp_guard(folder, path) if _kp_seen(path, path) else None
        if guarded is None or not _kp_is_file(guarded, path):
            return False
        lines = _kp_read(path, guarded, True)
    except KitProjectUnknown:
        return False
    try:
        return bool(_kp_blocks(path, lines, "team-block"))
    except KitProjectUnknown:
        return True


def _kp_listing(repository: str) -> str | None:
    """Rule 2: the tracked location of the one map at `repository`'s parent that counts there and
    lists its folder name (workspace.listing_team_project)."""
    parent = os.path.dirname(repository)
    if parent == repository:
        return None
    maps: list[str] = []
    unread: list[KitProjectUnknown] = []
    try:
        folders = [parent, *_kp_folders_in(parent)]
    except KitProjectUnknown as problem:
        unread.append(problem)
        folders = [parent]
    for folder in folders:
        try:
            found = _kp_map_file_of(parent, folder)
        except KitProjectUnknown as problem:
            unread.append(problem)
            continue
        if found is not None:
            maps.append(found)
    judged = [_kp_judged(parent, map_file) for map_file in maps]
    counting = [found for found, _ in judged if found is not None]
    unread += [problem for _, problem in judged if problem is not None]
    if unread and (
        counting
        or os.path.isdir(os.path.join(parent, ".ai"))
        or _kp_claude_holds_team_block(parent)
    ):
        raise unread[0]
    name = os.path.basename(repository)
    listing = [tracked for tracked, services in counting if name in services]
    if len(listing) > 1:
        files = " and ".join(
            os.path.join(tracked, *_KP_MAP_PARTS) for tracked in listing
        )
        why = f"{len(listing)} team maps list {name} as a service, {files}; no map is picked"
        raise KitProjectUnknown(os.path.join(listing[0], *_KP_MAP_PARTS), why)
    return listing[0] if listing else None


def _kp_main_worktree(top: str) -> str | None:
    """The main folder of the repository that `top` is a linked worktree of, read from its `.git`
    file and the `commondir` file that one leads to; None, never an error, for anything else
    (workspace.main_worktree)."""
    try:
        named = _kp_bytes(os.path.join(top, ".git"), _KP_POINTER_BYTES)
        if named is None or not named.startswith(_KP_POINTER):
            return None
        own = os.path.join(
            top, os.fsdecode(named.removeprefix(_KP_POINTER).rstrip(b"\r\n"))
        )
        shared = _kp_bytes(os.path.join(own, "commondir"), _KP_POINTER_BYTES)
        if shared is None:
            return None
        common = os.path.realpath(
            os.path.join(own, os.fsdecode(shared.rstrip(b"\r\n")))
        )
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else None


def _kp_find_project_root(chain: list[str]) -> str | None:
    """The nearest folder of `chain` holding `.ai/`, else `.git` (checks.find_project_root)."""
    for entry in (".ai", ".git"):
        for folder in chain:
            if _kp_marks(folder, entry):
                return folder
    return None


def kit_project(folder: str) -> str | None:
    """The folder whose `.ai/` the lessons and usage of a session at `folder` belong in, resolved,
    with `T` the git top, the nearest folder from `folder` up holding `.git`: (1) the nearest folder
    from `folder` up to `T` holding a `.ai/` of its own (`_kp_own`); (2) the tracked location of
    the one team map at `T`'s parent that counts there and lists `T`'s folder name, or, when none
    does and `T` is a linked worktree whose main folder holds no `.ai/` of its own, the same of
    its main folder; (3) else the nearest
    folder from `folder` up holding `.ai/`, else `.git`. None when no folder up holds either. Raises
    KitProjectUnknown where the support CLI's could not measure."""
    chain = [os.path.realpath(folder)]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    top = next((up for up in chain if _kp_marks(up, ".git")), None)
    if top is None:
        return _kp_find_project_root(chain)
    own = next((up for up in chain[: chain.index(top) + 1] if _kp_own(up)), None)
    if own is not None:
        return own
    found = _kp_listing(top)
    if found is None:
        main = _kp_main_worktree(top)
        if main is not None and not _kp_own(main):
            found = _kp_listing(main)
    return found or _kp_find_project_root(chain)


def kit_folder(folder: str, launched: str | None) -> str:
    """The folder a hook reads its `.ai/` files in: `kit_project(folder)` when `folder` is
    `launched`, the folder `CLAUDE_PROJECT_DIR` names, where the session started. Otherwise
    `folder` as given: a payload's `cwd`, which is where the shell stands now, is read as before;
    and so is `folder` when its kit project is the same place, when no folder up holds `.ai/` or
    `.git`, or when it cannot be measured or fails: a hook never blocks or goes quiet for its own
    failure."""
    if not launched or folder != launched:
        return folder
    try:
        found = kit_project(folder)
    except Exception:
        return folder
    if found is None or found == os.path.realpath(folder):
        return folder
    return found


# --- kit project: end -----------------------------------------------------------------------------


def decide(raw: bytes, seen: dict[str, str] | None = None) -> str:
    """The text to print on stdout for one payload: a deny reply, or nothing at all. `seen` is handed
    what `leave_a_line` needs."""
    seen = {} if seen is None else seen
    try:
        payload = json.loads(raw.decode("utf-8-sig", errors="replace"))
        tool = payload.get("tool_name", "")
        ti = payload.get("tool_input", {}) or {}
        seen["session"] = str(payload.get("session_id") or "")
    except Exception:
        return ""  # fail open

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    removed = 0
    shape = None
    target = LEGACY_NAME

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
                return ""
            removed = _store_edit_removes(file_path, edits)

    elif tool == "Write":
        file_path = ti.get("file_path")
        legacy = _targets_learnings(file_path)
        if not legacy:
            target = store_target(file_path)
            if target is None:
                return ""
        removed = _write_removes(file_path, ti.get("content"), legacy)

    elif tool in ("Bash", "PowerShell"):
        seen["outcome"] = LET_THROUGH
        cmd = ti.get("command", "")
        if not isinstance(cmd, str):
            return ""
        if _STORE_RE.search(cmd) is None and "learnings.md" not in cmd.lower():
            return ""
        match = _shell_match(cmd, tool)
        if match is None:
            return ""
        shape, where = match
        target = _shell_target(where)

    else:
        return ""

    if shape is None and removed == 0:
        return ""

    launched = os.environ.get("CLAUDE_PROJECT_DIR")
    folder = kit_folder(project_dir, launched)
    ok, path = _gate_record_exists(folder)
    if ok:
        return ""

    seen.update(folder=folder, outcome="refused")
    if shape:
        reason = _shell_reason(path, shape, target)
    else:
        reason = _reason(path, removed, target)
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    )


# --- own error: begin ---
# These lines stand in each hook script that can speak, and tests/test_hook_registration.py holds them
# equal: a hook script is one file that imports nothing of the kit.
def own_error(raw: bytes, error: Exception) -> str:
    """The reply when this script itself fails: the launcher's message for a missing script, so that a
    hook that judged nothing does not look like a clean pass. Once a session, kept by an empty folder in
    the temporary one; "" when the payload names no session or that folder cannot be made, for the
    message would then come with every call. It names the kind of the error only: its text can quote the
    call."""
    try:
        import hashlib  # not at the top: it takes 20 to 40 ms, and every call would pay that

        session = json.loads(raw.decode("utf-8-sig", errors="replace"))["session_id"]
        mark = hashlib.sha256((session + __file__).encode()).hexdigest()
        folder = os.environ.get("TMPDIR") or os.environ.get("TEMP") or "/tmp"
        os.mkdir(os.path.join("/", folder, f"lemmi-ai-kit-failed-hook-{mark}"))
    except Exception:
        return ""
    return json.dumps(
        {
            "systemMessage": "lemmi-ai-kit-core: this hook did nothing, because its script failed "
            f"({type(error).__name__}). Start a new session; if this message comes back, update or "
            f"reinstall the plugin. Failed: {__file__}"
        }
    )


# --- own error: end ---


# --- hook log: begin ---
# These lines stand in both guards, and tests/test_hook_log.py holds them equal: a hook script is one file that
# imports nothing of the kit.
LOG_PARTS = (".ai", "tmp", "hooks.log")
LOG_BYTES = 64 * 1024  # a longer file becomes hooks.log.1, in the place of an older one
LET_THROUGH, UNUSABLE = "let through", "switch file not usable"


def leave_a_line(seen: dict[str, str]) -> None:
    """One line in `.ai/tmp/hooks.log` of the project on what this call came to, `seen["outcome"]`, so that
    `hook-check` can say when the client last called this guard: the time, the guard, the outcome, the first
    characters of the session's id and the processor time of this process; no word of the call. That a call was
    let through is noted once a day for each session. The answer is out by then, so whatever fails here is passed
    over. No line where that folder is not there, where it or `.ai/` is a link, which can lead out of the project,
    and none where something else than a plain file stands in the log's place, a link too. Nor one in a folder
    without the `.gitignore` of set-up: git would list the log, and a commit could take it along."""
    try:
        outcome = seen.get("outcome")
        if not outcome:
            return
        launched = os.environ.get("CLAUDE_PROJECT_DIR")
        folder = seen.get("folder") or kit_folder(launched or os.getcwd(), launched)
        path = os.path.join(folder, *LOG_PARTS)
        place = os.path.dirname(path)
        if not os.path.isdir(place) or any(
            map(_kp_is_link, (place, os.path.dirname(place)))
        ):
            return
        if not os.path.isfile(os.path.join(place, ".gitignore")):
            return
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        guard = os.path.basename(__file__).removesuffix(".py")
        named = "".join(each for each in seen.get("session", "")[:8] if each.isalnum())
        said = f" {guard}: {outcome}, session {named or '-'}, "
        if os.path.lexists(path):
            found = os.lstat(path)
            if found.st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
                return
            if found.st_size > LOG_BYTES:
                os.replace(path, path + ".1")
            elif outcome in (LET_THROUGH, UNUSABLE):
                held = (_kp_bytes(path, None) or b"").decode("ascii", "replace")
                lines = held.splitlines()
                if any(line[:10] == now[:10] and said in line for line in lines):
                    return
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
        line = f"{now}{said}{round(time.process_time() * 1000)} ms\n"
        descriptor = os.open(path, flags, 0o666)
        try:
            os.write(descriptor, line.encode("ascii", "replace"))
        finally:
            os.close(descriptor)
    except Exception:
        return


# --- hook log: end ---


def main() -> None:
    raw = b""
    seen: dict[str, str] = {}
    try:
        # The bytes, as UTF-8: on Windows the text stream decodes in the console's code page.
        raw = sys.stdin.buffer.read()
        out = decide(raw, seen)
    except Exception as error:  # fail open: a bug here must never block unrelated work
        out = own_error(raw, error)
        seen["outcome"] = f"failed ({type(error).__name__})"
    sys.stdout.write(out)
    sys.stdout.flush()
    leave_a_line(seen)


if __name__ == "__main__":
    main()
