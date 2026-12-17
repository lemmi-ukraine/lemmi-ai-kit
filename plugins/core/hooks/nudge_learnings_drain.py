"""SessionStart nudge: say once, when a session opens, that the learnings store is due for a drain,
that no retrospective has run for a while, or that the installed kit has an update waiting or was not
checked for updates lately.

It is OFF until a project turns it on. When it is on it prints at most one line per arm, and it has
three arms. The drain arm prints into the session

  intake at {N} entries, last drain {D} days ago -> run /lemmi-ai-kit-core:learning-consolidator

and only when the store is due: it holds MORE than 25 entries, or it holds any and the last drain is
7 or more days old. When a part of the store cannot be read it prints instead

  intake not counted: {path} cannot be read

The retrospective arm prints one of

  no retrospective in {D} days -> run /lemmi-ai-kit-core:session-retrospective
  no retrospective recorded -> run /lemmi-ai-kit-core:session-retrospective

the first when the newest report is 14 days old or more, the second when there is none. The update
arm prints to the person, not into the session, one of

  kit update waiting: Core {A} is loaded, {B} is fetched -> run claude plugin update
      lemmi-ai-kit-core@lemmi --scope {S}, then /reload-plugins or restart Claude Code

  kit not checked for updates in {D} days -> run claude plugin marketplace update lemmi, then
      claude plugin update lemmi-ai-kit-core@lemmi --scope {S}, then /reload-plugins or restart
      Claude Code

the first when the marketplace's copy of Core is another build than the one that runs ({A} runs,
{B} was fetched), the second when the two are the same and the marketplace was last fetched 14 or
more days ago. {S} is the scope of the install that runs. An arm that is not due prints nothing. The
drain and retrospective lines, when both are due, are one `additionalContext`, the drain line first;
the update line is the `systemMessage` of the same JSON object. No arm due prints nothing at all.

Why. The buffer-pressure check in `task-learnings` and the cadence guard in `learning-consolidator`
say the same thing, but only when those skills run, so a session that ends without either never shows
it and the store can pass the threshold unseen. This hook says it at the one moment every session
has, the start. The retrospective arm has no such counterpart: the cadence guard of
`session-retrospective` only stops a run that comes too soon after the newest report, and no skill
says that a retrospective is overdue. The hook only says: it never blocks and never writes a file.

THE SWITCH. `.ai/drain-nudge-hook.json` in the project folder: `CLAUDE_PROJECT_DIR`, or the `cwd` of
the payload when the variable is absent. The file is read at every session start, so nothing is cached
and a change needs no restart. It is a JSON object with one optional key:

  enabled   true switches the hook on. Absent or false: the hook prints nothing at all. Any value
            that is not a boolean makes the file unusable, as below. (default false)

A file the hook cannot use (not UTF-8 JSON, not an object, an unknown key, a value of the wrong
type) never blocks and never passes in silence: nothing else is checked, and one `systemMessage`
says what is wrong with the file.

WHAT IT READS. The store, listed in the order every reader of it uses: the legacy buffer
`.ai/learnings.md` when it is there, then every `*.md` file directly under `.ai/learnings/` except
`README.md`, that name exactly, sorted by path (a file in a subfolder is not a store file). The
count is the entries of all of them together, an entry being a line that starts with `### [`
outside a fenced block, as `lint learnings --list-entries` lists them: a `### ` heading without `[`,
or one inside a fence, is none. A file is read as the lint reads it: a byte order mark dropped, a
CRLF and a lone CR each the end of a line, and then a line ends at a newline alone, so a form feed
or a line separator inside a line does not start another. With neither the buffer nor the folder
there, there is no store, and the drain arm says nothing. A part of the store it cannot read is
never read as empty and never skipped, because either way the count would be wrong: a file it
cannot open (an `OSError`, a folder where the file is expected among them), a file where the
folder `.ai/learnings/` should be, a folder it cannot list, or a symbolic link that names nothing
at any of those paths. The drain arm
then prints the line above, naming the first such part in the listing order, and states no count.
The last drain, `.ai/ai-changelog.md`: a `CONSOLIDATION` entry whose
`- **Drained:** N` count is above 0; an entry without the line, or with a count that cannot be read,
counts as drained, so a changelog written before the marker keeps working. The entry's date is the
`## YYYY-MM-DD` heading it sits under. An entry under any other heading cannot be dated and is
skipped, as is a heading or entry inside a code fence (the changelog documents its own format in
fences), the same as in the lint. The newest date wins whatever order the sections are in. With no
drain recorded the age arm stays quiet, and a store over the entry threshold still speaks and says
`no drain recorded`. A changelog that is missing or cannot be read is no drain recorded.

The retrospective arm reads the names in `.ai/retrospectives/`, where `session-retrospective` writes
`{date}-retrospective.md`. Only a name of that form, `YYYY-MM-DD-retrospective.md` with a real day,
dates a report, and the newest date wins. The modification time is never read, because a copy or a
checkout gives every file one. Any other name is ignored, a dated one too: a kit report a consumer
project sent, or the `{date}-kit-report.md` the skill writes beside a consumer's retrospective, is
not this project's retrospective. A date after today counts as today. A folder that is missing,
empty or without such a name means no retrospective is recorded. A folder
that cannot be listed (the path is a file, for example) is a failure of this arm alone: it prints
nothing, the drain arm is not affected, and the exit code stays 0.

The update arm speaks only from an installed copy, whose path is
`<plugins root>/cache/<marketplace>/<plugin>/<version>/hooks/<script>`: the plugins root and both
names come from the script's own path, so it needs no environment variable. It reads four files and
nothing else: the running copy's `.claude-plugin/plugin.json`; the marketplace clone's
`marketplaces/<marketplace>/plugins/core/.claude-plugin/plugin.json`; `known_marketplaces.json`, for
the marketplace's `source`, `lastUpdated` and `autoUpdate`; and `installed_plugins.json`, for the
scope alone, of the first row under `<plugin>@<marketplace>` that is for every project or for this
one and names the running copy, the row Claude Code loads. A build counts only in the form
`<release>+codex.<14 digits>`, each of the release's three numbers at most six digits, and a scope
only as `user`, `project`, `local` or `managed`, so no other text of these files reaches the screen.
Two builds are compared for difference, never for order: a fetched build below the running one, an
undo, waits too. The second line is not printed for a marketplace pinned to a `ref` or whose record
says `autoUpdate: true`. Neither line is printed for a copy with no install row of its own (loaded
from a checkout or from the clone, or updated already and waiting to be loaded), for a plugins root
that `CLAUDE_CODE_PLUGIN_SEED_DIR` names, through a link too (read-only), or when any of the four
files is missing, cannot be read, has another shape or is no regular file (a pipe would hold the
session start until the hook's timeout). That is a failure of this arm alone, and its silence does
not mean "up to date".

THE FOUR NUMBERS, 25 and 7 for the drain arm, 14 for the retrospective arm and 14 for the update arm.
The first two are the ones `task-learnings` (the buffer-pressure check) and `learning-consolidator`
(the cadence guard) state, the first 14 is the default window of `session-retrospective`, and the
update arm takes the same window as a starting value, uncalibrated. A hook is one file that imports
only the standard library, so this file holds its own copy, and a test reads the three skills and
the README and fails when any of them disagrees: change a number in all of them together.

WHAT IT DELIBERATELY DOES NOT DO. It reads no stash, branch or backup, and a project cannot move any
of the four numbers. It runs nothing: a line only names the command. The update arm opens no
connection and keeps no state: it knows what the last fetch brought, not what the marketplace holds
now, and it names Core alone, because it reads no other pack's build. It prints no changelog. The
registration covers the `startup`, `resume` and `clear` sources of a session start and leaves out
`compact`, because a compaction continues the conversation that already saw the line (reasoned, not
tried).

NOT ESTABLISHED. The hooks reference says that a SessionStart hook's plain stdout and its
`additionalContext` are added to Claude's context. In the part read, it does not say whether the
operator sees them, so whether the drain and retrospective lines reach the operator depends on Claude
relaying them. It calls `systemMessage`, which carries the update line and the warning above, a
"Warning message shown to the user": in one live session of Claude Code 2.1.341 (2026-12-16) the
screen showed it as `SessionStart:startup says: ...`, and no request to the model held it. Not tried:
the VS Code panel and Codex. The reference does say that Claude's first response waits for
SessionStart hooks, so every session start pays one launcher start whether or not the switch is on.

Contract: reads the SessionStart payload on stdin and prints either one JSON object (the nudge, or the
warning about the switch file) or nothing. The nudge holds the session's lines in `additionalContext`
and the person's line in `systemMessage`. It exits 0 in every case. A payload it cannot use, or a
bug in the scan, is silence: a hook that crashes must not get in the way of a session. A store it
cannot read is the not-counted line, never silence and never a count. A failure in the retrospective
arm costs that arm alone, and the drain arm's line is still printed; so does a failure in the
update arm, which leaves both other lines as they are.
"""

import json
import os
import re
import sys
from collections.abc import Iterator, Mapping
from datetime import date, datetime
from typing import Any, cast

CONFIG_PARTS = (".ai", "drain-nudge-hook.json")
CONFIG_KEYS = ("enabled",)
LEARNINGS_PARTS = (".ai", "learnings.md")  # the legacy buffer
STORE_PARTS = (".ai", "learnings")  # the store folder: one file per task
STORE_SUFFIX = ".md"
# The folder's own README holds example headings, not lessons. Only this exact name is left out,
# so a `readme.md` is a store file: every reader of the store has to leave out the same name.
STORE_README = "README.md"
CHANGELOG_PARTS = (".ai", "ai-changelog.md")
RETROSPECTIVES_PARTS = (".ai", "retrospectives")

# The numbers `task-learnings`, `learning-consolidator` and `session-retrospective` state; a test
# fails when this file and they disagree.
PRESSURE_ABOVE = 25  # the buffer holds MORE than this many entries
DUE_AFTER_DAYS = 7  # the last drain is at least this many days old
RETROSPECTIVE_AFTER_DAYS = 14  # the newest report is at least this many days old
UPDATE_CHECK_AFTER_DAYS = 14  # the last fetch is at least this many days old

ROUTE = "run /lemmi-ai-kit-core:learning-consolidator"
RETROSPECTIVE_ROUTE = "run /lemmi-ai-kit-core:session-retrospective"
DRAIN_ENTRY_TYPE = "CONSOLIDATION"
DRAINED_FIELD = "Drained"

# An entry's heading, matched against one line outside a fenced block: the lines
# `lint learnings --list-entries` lists. A `### ` heading without `[` is not an entry.
ENTRY_RE = re.compile(r"### \[")

# The name `session-retrospective` gives its report, and the date it opens with. Any other file in
# the folder is not this project's retrospective: a kit report a consumer project sent, filed there
# under its own name, silenced this arm in every session after the 2026-12-02 install. The hook's
# own: the lint holds no copy of it.
REPORT_DAY_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})-retrospective\.md")

# Copied from the lint, so the changelog is read as the lint reads it; a test fails when one differs.
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
DATE_HEADING_RE = re.compile(r"^## (\d{4})-(\d{2})-(\d{2})\s*$")
TYPE_TAG_RE = re.compile(r"^([A-Z][A-Z-]+):")
FIELD_RE = re.compile(r"^- \*\*(.+?):?\*\*:?\s*(.*)$")
DRAINED_COUNT_RE = re.compile(r"^\d+(?:\s|$)")


# ----------------------------------------------------------------------------------- the switch


def load_switch(project_dir: str) -> tuple[bool, list[str]]:
    """Whether the project's switch file turns the hook on, and what is wrong with the file.

    (False, []) when there is no file, (False, problems) when it cannot be used. Read on every call.
    """
    path = os.path.join(project_dir, *CONFIG_PARTS)
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return False, []
    except OSError as error:
        return False, [f"it cannot be read ({type(error).__name__})"]
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return False, ["it is not UTF-8 text"]
    except RecursionError:
        return False, ["it is nested too deeply"]
    except ValueError as error:
        return False, [f"it is not valid JSON ({str(error)[:80]})"]
    if not isinstance(data, dict):
        return False, ["the top level must be a JSON object"]
    fields = cast(dict[str, Any], data)  # the keys of a JSON object are always strings
    problems: list[str] = []
    unknown = sorted(key for key in fields if key not in CONFIG_KEYS)
    if unknown:
        problems.append("unknown key(s): " + ", ".join(unknown[:5]))
    enabled = fields.get("enabled", False)
    if not isinstance(enabled, bool):
        problems.append("enabled must be true or false")
    if problems:
        return False, problems
    return enabled is True, []


# ----------------------------------------------------------------------------- the files it reads


def _decode(path: str) -> str:
    """A file as the lint's `read_text` reads it: a byte order mark dropped, bytes that are not
    UTF-8 replaced, and universal newlines, so a CRLF and a lone CR each become a newline.
    Raises `OSError` when it cannot be read."""
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _read(project_dir: str, parts: tuple[str, ...]) -> str | None:
    """A project file as the lint reads it, or None when it cannot be read."""
    try:
        return _decode(os.path.join(project_dir, *parts))
    except OSError:
        return None


def count_entries(text: str) -> int:
    """The entries of one store file: the lines that start with `### [` outside a fenced block, the
    entries `lint learnings --list-entries` lists. A fence line opens or closes a block, as the lint's
    `fence_mask` reads it. `text` is a file as `_decode` reads it, its CRLFs and lone CRs already
    newlines, and a line then ends at "\\n" alone, as the lint's `newline_lines` splits it:
    `str.splitlines()` would also end one at a form feed, a vertical tab or a line separator, and
    count a `### [` after one that the lint does not."""
    count = 0
    inside = False
    for line in text.split("\n"):
        if FENCE_RE.match(line) is not None:
            inside = not inside
        elif not inside and ENTRY_RE.match(line) is not None:
            count += 1
    return count


def count_store(project_dir: str) -> tuple[int, str | None]:
    """The entries of the whole store, and the first part of it that cannot be read, as a path
    relative to the project; None when every part was read, and the count is then the store's.

    The parts in the order every reader lists them: the legacy buffer, then the folder's top-level
    `*.md` files but its README, sorted by path. With neither there, there is no store: (0, None).
    Each file is read once. A part that cannot be read stops the count, because skipping it or
    reading it as empty would both give a count that is wrong: a file whose opening raises `OSError`
    (a folder where the file is expected among them), a file where the folder should be, a folder
    it cannot list, or a symbolic link that names nothing at any of those paths (`lstat` sees it,
    and opening or listing through it fails).
    """
    entries = 0
    legacy = os.path.join(project_dir, *LEARNINGS_PARTS)
    try:
        entries += count_entries(_decode(legacy))
    except FileNotFoundError:
        # A project that has moved to the store keeps no legacy buffer; a link that names
        # nothing at its path is a buffer that cannot be read.
        if os.path.lexists(legacy):
            return entries, "/".join(LEARNINGS_PARTS)
    except OSError:
        return entries, "/".join(LEARNINGS_PARTS)
    folder = os.path.join(project_dir, *STORE_PARTS)
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        # A link that names nothing at the folder's path cannot be listed: a store that cannot
        # be read, named as a file standing there is.
        return entries, "/".join(STORE_PARTS) if os.path.lexists(folder) else None
    except NotADirectoryError:
        return entries, "/".join(STORE_PARTS)  # a file where the folder should be
    except OSError:
        return entries, "/".join(STORE_PARTS) + "/"  # a folder it cannot list
    for name in sorted(names):
        if not name.endswith(STORE_SUFFIX) or name == STORE_README:
            continue
        try:
            entries += count_entries(_decode(os.path.join(folder, name)))
        except OSError:
            return entries, "/".join((*STORE_PARTS, name))
    return entries, None


def _heading_day(line: str) -> date | None:
    match = DATE_HEADING_RE.match(line)
    if match is None:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _entries(text: str) -> Iterator[tuple[date | None, str, list[str]]]:
    """Every `### ` entry as (the date of its section, its title, its body lines).

    A line inside a code fence is example text and never a heading, but it stays in the body of the
    entry it sits in. An entry above the first section, or under a heading that is not a real date,
    has no date. The headings are tested with `startswith`, not with the lint's patterns for them:
    those end in a lazy group before `\\s*$`, which a line of many spaces turns quadratic.
    """
    day: date | None = None
    title: str | None = None
    body: list[str] = []
    inside = False
    for line in text.splitlines():
        fence = FENCE_RE.match(line) is not None
        if fence:
            inside = not inside
        if fence or inside:
            if title is not None:
                body.append(line)
            continue
        if line.startswith("## ") and len(line) > 3:
            if title is not None:
                yield day, title, body
                title = None
            day = _heading_day(line)
        elif line.startswith("### ") and len(line) > 4:
            if title is not None:
                yield day, title, body
            title, body = line[4:], []
        elif title is not None:
            body.append(line)
    if title is not None:
        yield day, title, body


def _counts_as_drain(title: str, body: list[str]) -> bool:
    """A `CONSOLIDATION` entry whose `Drained` count is above 0, or that states no readable count."""
    tag = TYPE_TAG_RE.match(title)
    if tag is None or tag.group(1) != DRAIN_ENTRY_TYPE:
        return False
    value = None
    for line in body:
        match = FIELD_RE.match(line.strip())
        if match is not None and match.group(1).rstrip(":") == DRAINED_FIELD:
            value = match.group(2)
            break
    if value is None or DRAINED_COUNT_RE.match(value.strip()) is None:
        return True
    try:
        return int(value.split()[0]) > 0
    except ValueError:  # more digits than int() converts: a count, and not a small one
        return True


def last_drain(text: str) -> date | None:
    """The date of the newest drain in the changelog, or None when none is recorded."""
    return max(
        (
            day
            for day, title, body in _entries(text)
            if day is not None and _counts_as_drain(title, body)
        ),
        default=None,
    )


# ------------------------------------------------------------------------- the retrospectives


def _report_day(name: str) -> date | None:
    """The day a `YYYY-MM-DD-retrospective.md` name holds, or None for any other name or no real day."""
    match = REPORT_DAY_RE.fullmatch(name)
    if match is None:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:  # a month 13, a 30th of February, a year 0
        return None


def newest_report(project_dir: str) -> date | None:
    """The date of the newest report in `.ai/retrospectives/`, or None when there is none.

    The date is the one a `YYYY-MM-DD-retrospective.md` name holds, never the modification time. A
    folder that is not there, or that holds no such name, is no report. A folder that cannot be listed raises: that is
    a failure of the arm, which its caller turns into silence, and is not the same as no report.
    """
    try:
        names = os.listdir(os.path.join(project_dir, *RETROSPECTIVES_PARTS))
    except FileNotFoundError:
        return None
    return max(
        (day for day in map(_report_day, names) if day is not None), default=None
    )


# -------------------------------------------------------------------------------- the kit's build

# A build as the kit writes it. Any other string cannot be compared, so it is never reported. Six
# digits a part keep a build at most 41 characters, inside the 64 the usage ledger's `kit` takes.
BUILD_RE = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}\+codex\.[0-9]{14}")
MANIFEST_PARTS = (".claude-plugin", "plugin.json")
SCOPES = ("user", "project", "local", "managed")


def _json_object(*parts: str) -> dict[str, Any]:
    path = os.path.join(*parts)
    if not os.path.isfile(path):  # a pipe or a device would never end
        raise ValueError("not a regular file")
    with open(path, "rb") as handle:
        data = json.loads(handle.read().decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return cast(dict[str, Any], data)


def _build(*parts: str) -> str:
    version = _json_object(*parts, *MANIFEST_PARTS).get("version")
    if not isinstance(version, str) or BUILD_RE.fullmatch(version) is None:
        raise ValueError("no build that can be compared")
    return version


def _same_path(one: str, other: str) -> bool:
    return os.path.normcase(os.path.realpath(one)) == os.path.normcase(
        os.path.realpath(other)
    )


def _loaded_scope(root: str, plugin_id: str, copy: str, project: str) -> str:
    """The scope of the install that is running: the first row for this project, or for every project,
    that names the running copy. The host loads the first such row, while `plugin update` without
    `--scope` may update another one. Raises when there is none."""
    for row in _json_object(root, "installed_plugins.json")["plugins"][plugin_id]:
        here = row.get("projectPath") is None or _same_path(row["projectPath"], project)
        if here and row["scope"] in SCOPES and _same_path(row["installPath"], copy):
            return row["scope"]
    raise ValueError("no row for the running copy")


def update_line(
    script: str, project: str, environ: Mapping[str, str], today: date
) -> str | None:
    """The one line on the installed kit, or None: nothing waits, or nothing can be said. Raises when
    a file it needs cannot be read, which its caller turns into silence."""
    folders = os.path.abspath(script).split(os.sep)
    # An installed copy is <plugins root>/cache/<marketplace>/<plugin>/<version>/hooks/<script>. Any
    # other place has no install row below, so nothing is said there.
    marketplace, plugin = folders[-5], folders[-4]
    root = os.sep.join(folders[:-6])
    seeds = environ.get("CLAUDE_CODE_PLUGIN_SEED_DIR", "").split(os.pathsep)
    if any(_same_path(root, seed) for seed in seeds if seed):
        return None  # read-only: the person cannot update it
    copy = os.sep.join(folders[:-2])
    loaded = _build(copy)
    fetched = _build(root, "marketplaces", marketplace, "plugins", "core")
    scope = _loaded_scope(root, f"{plugin}@{marketplace}", copy, project)
    # The fourth file is read before either line is chosen: a line is printed only when all four
    # files read as Claude Code writes them, so a broken record silences a waiting update too.
    record = _json_object(root, "known_marketplaces.json")[marketplace]
    pinned_or_automatic = record.get("autoUpdate") is True or "ref" in record["source"]
    checked = datetime.fromisoformat(record["lastUpdated"]).astimezone().date()
    update = (
        f"claude plugin update {plugin}@{marketplace} --scope {scope}, "
        "then /reload-plugins or restart Claude Code"
    )
    if fetched != loaded:
        return f"kit update waiting: Core {loaded} is loaded, {fetched} is fetched -> run {update}"
    age = (today - checked).days
    if pinned_or_automatic or age < UPDATE_CHECK_AFTER_DAYS:
        return None
    return (
        f"kit not checked for updates in {age} days -> run claude plugin marketplace update "
        f"{marketplace}, then {update}"
    )


# ----------------------------------------------------------------------------------- the reply


def nudge_line(entries: int, drained_on: date | None, today: date) -> str | None:
    """The one line to print, or None when the store is not due."""
    age = None if drained_on is None else max(0, (today - drained_on).days)
    stale = entries > 0 and age is not None and age >= DUE_AFTER_DAYS
    if entries <= PRESSURE_ABOVE and not stale:
        return None
    since = "no drain recorded" if age is None else f"last drain {age} days ago"
    return f"intake at {entries} entries, {since} -> {ROUTE}"


def _printable(text: str) -> str:
    """`text` with every character outside printable ASCII replaced by `?`. A file name comes from
    the disk and may hold a newline, which would split the one line the arm prints."""
    return "".join(char if " " <= char <= "~" else "?" for char in text)


def not_counted_line(path: str) -> str:
    """The drain arm's line when a part of the store cannot be read: no count, because none is known."""
    return f"intake not counted: {_printable(path)} cannot be read"


def retrospective_line(newest: date | None, today: date) -> str | None:
    """The one line to print, or None when the newest report is recent enough."""
    if newest is None:
        return f"no retrospective recorded -> {RETROSPECTIVE_ROUTE}"
    age = max(0, (today - newest).days)
    if age < RETROSPECTIVE_AFTER_DAYS:
        return None
    return f"no retrospective in {age} days -> {RETROSPECTIVE_ROUTE}"


def _warning(problems: list[str]) -> str:
    text = "; ".join(problems)[:600]
    return (
        f"drain-nudge hook: {'/'.join(CONFIG_PARTS)} is not usable ({text}); the store was not "
        "checked this session. Fix the file, or delete it to switch the hook off."
    )


def _drain_arm(project: str, today: date) -> str | None:
    """The drain arm's line: the not-counted line when a part of the store cannot be read, None
    when there is no store or it is not due."""
    entries, unreadable = count_store(project)
    if unreadable is not None:
        return not_counted_line(unreadable)
    changelog = _read(project, CHANGELOG_PARTS)
    drained_on = None if changelog is None else last_drain(changelog)
    return nudge_line(entries, drained_on, today)


def _retrospective_arm(project: str, today: date) -> str | None:
    """The retrospective arm's line. Any failure here is silence for this arm and for no other."""
    try:
        return retrospective_line(newest_report(project), today)
    except Exception:  # fail open: a folder that cannot be listed, or a bug in this arm
        return None


def _update_arm(project: str, environ: Mapping[str, str], today: date) -> str | None:
    """The update arm's line. Any failure here is silence for this arm and for no other."""
    try:
        return update_line(__file__, project, environ, today)
    except Exception:  # fail open: what cannot be measured is not reported
        return None


def decide(raw: bytes, environ: Mapping[str, str], today: date | None = None) -> str:
    """The text to print on stdout for one payload: the nudge (a line per arm that is due), a
    warning, or nothing at all."""
    try:
        payload: Any = json.loads(raw.decode("utf-8-sig", errors="replace"))
    except Exception:  # fail open: a payload that cannot be read is silence
        return ""
    if not isinstance(payload, dict):
        return ""
    cwd = cast(dict[str, Any], payload).get("cwd")
    project = environ.get("CLAUDE_PROJECT_DIR") or cwd
    if not isinstance(project, str) or not project or "\x00" in project:
        return ""
    enabled, problems = load_switch(project)
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    if not enabled:
        return ""
    day = today or date.today()
    lines = [
        line
        for line in (_drain_arm(project, day), _retrospective_arm(project, day))
        if line is not None
    ]
    reply: dict[str, Any] = {}
    if lines:
        reply["hookSpecificOutput"] = {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(lines),
        }
    update = _update_arm(project, environ, day)
    if update is not None:
        reply["systemMessage"] = update  # the person runs it, so the person is told
    return json.dumps(reply) if reply else ""


def main() -> None:
    try:
        out = decide(sys.stdin.buffer.read(), os.environ)
        if out:
            sys.stdout.write(out)  # ASCII only: json.dumps escapes everything else
            sys.stdout.flush()
    except Exception:  # fail open: a bug here must never get in the way of a session
        return


if __name__ == "__main__":
    main()
