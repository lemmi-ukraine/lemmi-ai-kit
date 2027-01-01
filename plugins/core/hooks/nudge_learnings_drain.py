"""SessionStart nudge: say once, when a session opens, that the learnings store is due for a drain,
that no retrospective has run for a while, that predictions wait for a verdict, or that the installed
kit has an update waiting or was not checked for updates lately.

It is OFF until a project turns it on, by its switch file or by a setting (below). When it is on it
prints at most one line per arm, and it has four arms. The drain arm prints into the session

  The lessons store holds {N} entries, last drain {D} days ago, so its sorting run,
      /lemmi-ai-kit-learning:learning-consolidator, is due (missing? install the plugin
      lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.

and only when the store is due: it holds MORE than 25 entries, or it holds any and the last drain is
7 or more days old. When a part of the store cannot be read it prints instead

  intake not counted: {path} cannot be read

The retrospective arm prints one of

  The newest retrospective is {D} days old, so a new one,
      /lemmi-ai-kit-learning:session-retrospective, is due (missing? install the plugin
      lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.
  No retrospective is recorded, so a first one, /lemmi-ai-kit-learning:session-retrospective, is due
      (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the
      first reply when a run is due.

the first when the newest report is 14 days old or more, the second when there is none. The verdict
arm prints one of

  {N} predictions are open and the newest verdict is {D} days old, so a run that gives verdicts, the
      skill lemmi-ai-kit-learning:hypothesis-validator, is due (missing? install the plugin
      lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.
  {N} predictions are open, the oldest for {D} days, and no verdict is recorded, so a run that gives
      verdicts, the skill lemmi-ai-kit-learning:hypothesis-validator, is due (missing? install the
      plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is
      due.

once those days are more than 25. Each of these lines ends with the person's wish because the host
shows them to the session alone: without it five of ten first replies named the run that was due, with
it all ten (Claude Code 2.1.358, 2026-12-30). It states facts and gives no order. The update
arm prints to the person, not into the session, one of

  kit update waiting: Core {A} is loaded, {B} is fetched -> run claude plugin update
      lemmi-ai-kit-core@lemmi --scope {S} and every other @lemmi plugin that claude plugin list
      shows, each at its own scope, then /reload-plugins or restart Claude Code

  kit not checked for updates in {D} days -> run claude plugin marketplace update lemmi, then
      claude plugin update lemmi-ai-kit-core@lemmi --scope {S} and every other @lemmi plugin that
      claude plugin list shows, each at its own scope, then /reload-plugins or restart Claude Code

the first when the marketplace's copy of Core is another build than the one that runs ({A} runs,
{B} was fetched), the second when the two are the same and the marketplace was last fetched 14 or
more days ago. {S} is the scope of the install that runs. An arm that is not due prints nothing. The
lines for the session, when more than one is due, are one `additionalContext` in the order above;
the update line is the `systemMessage` of the same JSON object. No arm due prints nothing at all.

An arm that cannot read what it looks at says so in its place, as the drain arm does:

  retrospective not dated: .ai/retrospectives cannot be read
  verdicts not dated: .ai/improvement-hypotheses.md cannot be read
  verdicts not dated: .ai/improvement-hypotheses.md holds no verdict with a date
  kit updates not checked: {file} below Claude Code's plugins folder cannot be read

Why. The buffer-pressure check in `task-learnings` and the cadence guard in `learning-consolidator`
say the same thing, but only when those skills run, so a session that ends without either never shows
it and the store can pass the threshold unseen. This hook says it at the one moment every session
has, the start. The retrospective arm has no such counterpart: the cadence guard of
`session-retrospective` only stops a run that comes too soon after the newest report, and no skill
says that a retrospective is overdue. The hook only says: it never blocks and never writes a file.

THE SWITCH. `.ai/drain-nudge-hook.json` in the project folder: the kit project of
`CLAUDE_PROJECT_DIR` (`kit_folder`, a listed service's team project), or the `cwd` of the payload,
as it is, when the variable is absent. The drain and retrospective arms read there too. The file is
read at every session start, so nothing is cached and a change needs no restart. It is a JSON
object with one optional key:

  enabled   true switches the hook on. Absent or false: the hook prints nothing at all. Any value
            that is not a boolean makes the file unusable, as below. (default false)

A file the hook cannot use (not UTF-8 JSON, not an object, an unknown key, a value of the wrong
type) never blocks and never passes in silence: nothing else is checked, and one `systemMessage`
says what is wrong with the file.

THE SETTINGS. After the switch, and only where that folder holds `.ai/`, the hook reads the kit's
settings (the block `kit settings`, copied from `lemmi_ai_kit.settings`): `remind-lessons` and
`remind-retrospective` below `[settings]` in `.ai/team-kit.toml` or `~/.lemmi-ai-kit.toml`. A value
counts over the switch for its own arm: a number switches the arm on with that number, `"off"`
switches it off, and not set leaves the arm to the switch. The number of `remind-lessons` replaces
both of the drain arm's (more entries than it, and no age); that of `remind-retrospective` the
retrospective arm's days. The verdict and update arms speak when at least one of the two is on. A line of
either file that does not count gives one more `systemMessage` line, before the update line:

  lemmi-ai-kit: a setting does not count: {first problem} (and {N} more). See
      /lemmi-ai-kit-core:kit-setup settings

With no line of either file and none that does not count, the switch alone decides.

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
that cannot be listed (the path is a file, for example) is a failure of this arm alone: it names the
folder, the other arms are not affected, and the exit code stays 0.

The verdict arm reads `.ai/improvement-hypotheses.md`, entry by entry as it reads the changelog. An
entry with the status `PENDING` is open, unless a line of it says `DORMANT until`, the mark for a
prediction that waits for an event. An entry with another status is a verdict, and the date is the one
its `- **Resolution (YYYY-MM-DD)` line holds; the newest wins, a date after today counts as today. With
no verdict at all the oldest open entry's date heading counts. With verdicts and not one date among
them no age is known, and the arm says that, never that a run is due. No ledger, or no open entry, and
it says nothing.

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
that `CLAUDE_CODE_PLUGIN_SEED_DIR` names, through a link too (read-only), or when one of the four
files is not there or holds no build that can be compared. One that is there and is no JSON object or
no regular file (a pipe would hold the session start until the hook's timeout), or a record without a
`source` and a time of the last fetch, is named in place of both lines. So silence does not mean
"up to date".

THE FIVE NUMBERS, 25 and 7 for the drain arm, 14 for the retrospective arm, 25 days for the verdict arm
and 14 for the update arm.
The first two are the ones `task-learnings` (the buffer-pressure check) and `learning-consolidator`
(the cadence guard) state, the first 14 is the default window of `session-retrospective`, and the
update arm takes the same window as a starting value, uncalibrated, as the verdict arm's 25 days are. A
hook is one file that imports
only the standard library, so this file holds its own copy, and a test reads the three skills and
the README and fails when any of them disagrees: change a number in all of them together.

WHAT IT DELIBERATELY DOES NOT DO. It reads no stash, branch or backup, and a project can set two of
the five numbers only, through the settings above. It runs nothing: a line only names the command. The update arm opens no
connection and keeps no state: it knows what the last fetch brought, not what the marketplace holds
now, and it judges Core alone, because it reads no other pack's build. It prints no changelog. The
registration covers the `startup`, `resume` and `clear` sources of a session start and leaves out
`compact`, because a compaction continues the conversation that already saw the line (reasoned, not
tried).

NOT ESTABLISHED. The hooks reference says that a SessionStart hook's plain stdout and its
`additionalContext` are added to Claude's context. In the part read, it does not say whether the
operator sees them, so whether the lines for the session reach the operator depends on Claude
relaying them. It calls `systemMessage`, which carries the update line and the warning above, a
"Warning message shown to the user": in one live session of Claude Code 2.1.341 (2026-12-16) the
screen showed it as `SessionStart:startup says: ...`, and no request to the model held it. Not tried:
the VS Code panel and Codex. The reference does say that Claude's first response waits for
SessionStart hooks, so every session start pays one launcher start whether or not the switch is on.
The registered command passes the runner's exit code on, where a guard's ends with 0: so in the terminal
the start of a session can show the person that `uv` does not work and no hook runs, whether or not the
switch is on. It shows nothing when `uv` needs longer than this hook's 10 seconds, or in the VS Code panel
(the Core README, "When `uv` does not work").

Contract: reads the SessionStart payload on stdin and prints either one JSON object (the nudge, or the
warning about the switch file) or nothing. The nudge holds the session's lines in `additionalContext`
and the person's lines in `systemMessage`. It exits 0 in every case: a hook that crashes must not get
in the way of a session. A payload it cannot use is silence, and a bug in it is one message a session
(`own_error`). A store it cannot read is the not-counted line, never silence and never a count. A
failure in one of the other arms costs that arm alone, and the other lines are printed as they are.
"""

import json
import os
import re
import stat
import sys
import tomllib
from collections.abc import Iterable, Iterator, Mapping
from datetime import date, datetime
from typing import Any, NamedTuple, cast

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
PREDICTIONS_PARTS = (".ai", "improvement-hypotheses.md")

# The numbers `task-learnings`, `learning-consolidator` and `session-retrospective` state; a test
# fails when this file and they disagree.
PRESSURE_ABOVE = 25  # the buffer holds MORE than this many entries
DUE_AFTER_DAYS = 7  # the last drain is at least this many days old
RETROSPECTIVE_AFTER_DAYS = 14  # the newest report is at least this many days old
UPDATE_CHECK_AFTER_DAYS = 14  # the last fetch is at least this many days old
VERDICT_AFTER_DAYS = 25  # the newest verdict is MORE than this many days old

# The three skills are in a plugin of their own, which a person may not have.
CURE = "(missing? install the plugin lemmi-ai-kit-learning@lemmi)"
# The host shows these lines to the session alone, and this sentence is what has it pass them on.
WISH = "The person wants to hear in the first reply when a run is due."
ROUTE = f"/lemmi-ai-kit-learning:learning-consolidator, is due {CURE}. {WISH}"
RETROSPECTIVE_ROUTE = (
    f"/lemmi-ai-kit-learning:session-retrospective, is due {CURE}. {WISH}"
)
# No slash: a person cannot type this skill's name, but can ask for it.
VERDICT_ROUTE = (
    f"the skill lemmi-ai-kit-learning:hypothesis-validator, is due {CURE}. {WISH}"
)
OPEN_STATUS = "PENDING"
WAITS_FOR_AN_EVENT = "DORMANT until"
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

# The line that `hypothesis-validator` writes under a verdict's status.
RESOLUTION_RE = re.compile(r"^- \*\*Resolution \((\d{4}-\d{2}-\d{2})\)")


# ----------------------------------------------------------------------------------- the switch


def load_switch(project_dir: str) -> tuple[bool, list[str]]:
    """Whether the project's switch file turns the hook on, and what is wrong with the file.

    (False, []) when there is no file, (False, problems) when it cannot be used. Read on every call.
    """
    path = os.path.join(project_dir, *CONFIG_PARTS)
    try:
        raw = _kp_bytes(path, None)  # no wait for a writer when it is a named pipe
    except (FileNotFoundError, NotADirectoryError):
        return False, []
    except OSError as error:
        return False, [f"it cannot be read ({type(error).__name__})"]
    if raw is None:
        return False, ["it cannot be read (not a regular file)"]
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
    Raises `OSError` when it cannot be read, and for anything but a regular file: a named pipe is
    not waited on, and a link to the null device is no empty file."""
    data = _kp_bytes(path, None)
    if data is None:
        raise OSError(f"not a regular file: {path}")
    text = data.decode("utf-8-sig", errors="replace")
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
    value = _field(body, DRAINED_FIELD)
    if value is None or DRAINED_COUNT_RE.match(value) is None:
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
    a failure of the arm, which its caller names, and is not the same as no report.
    """
    try:
        names = os.listdir(os.path.join(project_dir, *RETROSPECTIVES_PARTS))
    except FileNotFoundError:
        return None
    return max(
        (day for day in map(_report_day, names) if day is not None), default=None
    )


# ------------------------------------------------------------------------------ the predictions


class Predictions(NamedTuple):
    """The open entries of the ledger, and what dates the last verdict."""

    open: int
    newest_verdict: date | None
    oldest_open: date | None
    undated: bool  # verdicts, and not one of them with a date


def _field(body: list[str], name: str) -> str | None:
    """The value of an entry's first `- **<name>:** <value>` line."""
    for line in body:
        match = FIELD_RE.match(line.strip())
        if match is not None and match.group(1).rstrip(":") == name:
            return match.group(2).strip()
    return None


def read_predictions(text: str) -> Predictions:
    waiting: list[date | None] = []
    verdicts: list[date | None] = []
    for day, _title, body in _entries(text):
        status = _field(body, "Status")
        if status == OPEN_STATUS:
            if not any(WAITS_FOR_AN_EVENT in line for line in body):
                waiting.append(day)
        elif status is not None:
            verdicts.append(_resolution_day(body))
    dated = [day for day in verdicts if day is not None]
    return Predictions(
        open=len(waiting),
        newest_verdict=max(dated, default=None),
        oldest_open=min((day for day in waiting if day is not None), default=None),
        undated=bool(verdicts) and not dated,
    )


def _resolution_day(body: list[str]) -> date | None:
    for line in body:
        match = RESOLUTION_RE.match(line)
        if match is not None:
            try:
                return date.fromisoformat(match.group(1))
            except ValueError:  # a month 13
                return None
    return None


# -------------------------------------------------------------------------------- the kit's build

# A build as the kit writes it. Any other string cannot be compared, so it is never reported. Six
# digits a part keep a build at most 41 characters, inside the 64 the usage ledger's `kit` takes.
BUILD_RE = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}\+codex\.[0-9]{14}")
MANIFEST_PARTS = (".claude-plugin", "plugin.json")
SCOPES = ("user", "project", "local", "managed")


class NotRead(Exception):
    """A file of Claude Code's that is there and cannot be read as it writes it; the text names it."""


def _json_object(*parts: str) -> dict[str, Any]:
    """The JSON object in the file `parts` name, the first a folder. No file there is no record, a
    `FileNotFoundError`; a file that cannot be read as an object is a `NotRead`."""
    path = os.path.join(*parts)
    if not os.path.lexists(path):
        raise FileNotFoundError(path)
    try:
        if not os.path.isfile(path):  # a pipe or a device would never end
            raise ValueError("not a regular file")
        with open(path, "rb") as handle:
            data = json.loads(handle.read().decode("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError, RecursionError) as error:
        raise NotRead("/".join(parts[1:])) from error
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
    """The one line on the installed kit, or None: nothing waits, or nothing can be said. Raises
    `NotRead` for a file that is there and cannot be read, which its caller names, and any other error
    where there is nothing to compare, which its caller turns into silence."""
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
    # files read as Claude Code writes them, so a broken record stands in for a waiting update too.
    marketplaces = "known_marketplaces.json"
    record = _json_object(root, marketplaces)[marketplace]
    try:
        pinned_or_automatic = (
            record.get("autoUpdate") is True or "ref" in record["source"]
        )
        checked = datetime.fromisoformat(record["lastUpdated"]).astimezone().date()
    except (
        AttributeError,
        KeyError,
        OSError,
        OverflowError,
        TypeError,
        ValueError,
    ) as error:
        raise NotRead(marketplaces) from error
    update = (
        f"claude plugin update {plugin}@{marketplace} --scope {scope} and every other "
        f"@{marketplace} plugin that claude plugin list shows, each at its own scope, "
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


def nudge_line(
    entries: int,
    drained_on: date | None,
    today: date,
    above: int = PRESSURE_ABOVE,
    due_after: int | None = DUE_AFTER_DAYS,
) -> str | None:
    """The one line to print, or None when the store is not due: it holds more than `above`
    entries, or any and the last drain is `due_after` days old or more. The setting
    `remind-lessons` gives its own `above` and no `due_after`: its number counts alone."""
    age = None if drained_on is None else max(0, (today - drained_on).days)
    stale = (
        entries > 0 and age is not None and due_after is not None and age >= due_after
    )
    if entries <= above and not stale:
        return None
    since = "no drain recorded" if age is None else f"last drain {age} days ago"
    return f"The lessons store holds {entries} entries, {since}, so its sorting run, {ROUTE}"


def _printable(text: str) -> str:
    """`text` with every character outside printable ASCII replaced by `?`. A file name comes from
    the disk and may hold a newline, which would split the one line the arm prints."""
    return "".join(char if " " <= char <= "~" else "?" for char in text)


def not_counted_line(path: str) -> str:
    """The drain arm's line when a part of the store cannot be read: no count, because none is known."""
    return f"intake not counted: {_printable(path)} cannot be read"


def retrospective_line(
    newest: date | None, today: date, after_days: int = RETROSPECTIVE_AFTER_DAYS
) -> str | None:
    """The one line to print, or None when the newest report is younger than `after_days` (the
    setting `remind-retrospective` gives its own)."""
    if newest is None:
        return f"No retrospective is recorded, so a first one, {RETROSPECTIVE_ROUTE}"
    age = max(0, (today - newest).days)
    if age < after_days:
        return None
    return f"The newest retrospective is {age} days old, so a new one, {RETROSPECTIVE_ROUTE}"


def verdict_line(
    waiting: int, newest: date | None, oldest_open: date | None, today: date
) -> str | None:
    """The one line to print, or None when no prediction is open, or the newest verdict, with none the
    oldest open prediction, is no more than `VERDICT_AFTER_DAYS` days old."""
    since = newest or oldest_open
    if not waiting or since is None or (today - since).days <= VERDICT_AFTER_DAYS:
        return None
    age = (today - since).days
    if newest is None:
        return (
            f"{waiting} predictions are open, the oldest for {age} days, and no verdict is "
            f"recorded, so a run that gives verdicts, {VERDICT_ROUTE}"
        )
    return (
        f"{waiting} predictions are open and the newest verdict is {age} days old, so a run that "
        f"gives verdicts, {VERDICT_ROUTE}"
    )


def _warning(problems: list[str]) -> str:
    text = "; ".join(problems)[:600]
    return (
        f"drain-nudge hook: {'/'.join(CONFIG_PARTS)} is not usable ({text}); the store was not "
        "checked this session. Fix the file, or delete it to switch the hook off."
    )


def _drain_arm(project: str, today: date, above: int | None = None) -> str | None:
    """The drain arm's line: the not-counted line when a part of the store cannot be read, None
    when there is no store or it is not due. `above` is the setting's number, which counts alone."""
    entries, unreadable = count_store(project)
    if unreadable is not None:
        return not_counted_line(unreadable)
    changelog = _read(project, CHANGELOG_PARTS)
    drained_on = None if changelog is None else last_drain(changelog)
    if above is not None:
        return nudge_line(entries, drained_on, today, above, None)
    return nudge_line(entries, drained_on, today)


def _retrospective_arm(
    project: str, today: date, after_days: int = RETROSPECTIVE_AFTER_DAYS
) -> str | None:
    """The retrospective arm's line. A failure here costs no other arm, and it is named: silence
    would read as a report that is recent."""
    try:
        return retrospective_line(newest_report(project), today, after_days)
    except Exception:  # fail open: a folder that cannot be listed, or a bug in this arm
        return (
            f"retrospective not dated: {'/'.join(RETROSPECTIVES_PARTS)} cannot be read"
        )


def _verdict_arm(project: str, today: date) -> str | None:
    """The verdict arm's line, a failure named as in the retrospective arm."""
    path = os.path.join(project, *PREDICTIONS_PARTS)
    if not os.path.lexists(path):
        return None
    not_dated = f"verdicts not dated: {'/'.join(PREDICTIONS_PARTS)}"
    try:
        found = read_predictions(_decode(path))
        if found.open and found.undated:
            return f"{not_dated} holds no verdict with a date"
        return verdict_line(found.open, found.newest_verdict, found.oldest_open, today)
    except Exception:  # fail open: a file that cannot be read, or a bug in this arm
        return f"{not_dated} cannot be read"


def _update_arm(project: str, environ: Mapping[str, str], today: date) -> str | None:
    """The update arm's line. A failure here costs no other arm. A file that is there and cannot be
    read is named; where there is nothing to compare, it is silence."""
    try:
        return update_line(__file__, project, environ, today)
    except NotRead as error:
        named = f"{_printable(str(error))} below Claude Code's plugins folder"
        return f"kit updates not checked: {named} cannot be read"
    except Exception:  # fail open: a copy that is not installed, or no build to compare
        return None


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

# --- the settings of a project at a session start ---------------------------------------------------
# `remind-lessons` and `remind-retrospective`, read from the team's and the person's file. See the
# page `references/settings.md` of the `kit-setup` skill.

# --- kit settings: begin (the same text in each file that has it; tests/test_settings.py)
SETTINGS = {  # each setting, and what it takes
    "small-tasks": '"short", "reader" or "full"',
    "risk-paths": "a list of paths",
    "locked": 'a list of names such as ["small-tasks"]',
    "remind-lessons": 'a whole number or "off"',
    "remind-retrospective": 'a whole number of days or "off"',
    "close-steps": 'when = ["<path>"] and do = "<one line>"',
}
SETTINGS_PERSON = ("small-tasks", "remind-lessons", "remind-retrospective")


class KitSettings(NamedTuple):
    """The lines that can be used, and the others in words."""

    team: dict[str, Any]
    person: dict[str, Any]
    problems: list[str]
    unsure: bool  # a line of the team's file cannot be used: its wish is not known

    def value(self, name: str, kit: Any = None) -> tuple[Any, str]:
        """The value that counts, and whose it is. `kit` is the kit's own."""
        if self.unsure and name == "small-tasks":
            return "full", "the team's file has a mistake"
        locked = self.unsure or name in self.team.get("locked", ())
        if name in self.person and not locked:
            return self.person[name], "yours"
        if name in self.team:
            return self.team[name], "the team's"
        return kit, "the kit's own"


def settings_match(path: str, pattern: str) -> bool:
    """`*` is any text; without one: that file, or all that is below that folder. The parts
    between the stars are looked for from the left, each once, so that no pattern can make the
    match take longer than one pass over the path."""
    path = path.lower()
    pattern = pattern.strip().removeprefix("./").strip("/").lower()
    if "*" not in pattern:
        return f"{path}/".startswith(f"{pattern}/")
    first, *middle, last = pattern.replace("**/", "*").split("*")
    end = len(path) - len(last)
    if end < len(first) or not path.startswith(first) or not path.endswith(last):
        return False
    at = len(first)
    for part in middle:
        found = path.find(part, at, end)
        if found < 0:
            return False
        at = found + len(part)
    return True


def _settings_fit(name: str, value: object) -> bool:
    if name == "small-tasks":
        return value in ("short", "reader", "full")
    if name.startswith("remind-"):
        return value == "off" or (type(value) is int and value >= 0)
    some = cast("list[object]", value) if isinstance(value, list) else [""]
    if name == "locked":
        return all(one in SETTINGS_PERSON for one in some)
    if name == "close-steps":
        return all(map(_settings_step, some))
    return all(isinstance(one, str) and one.strip("./ ") != "" for one in some)


def _settings_step(step: object) -> bool:
    fields = cast("dict[str, object]", step) if isinstance(step, dict) else {}
    do = fields.get("do")
    if not isinstance(do, str) or not do.isprintable() or not do.strip():
        return False
    return _settings_fit("risk-paths", fields.get("when"))


def _settings_read(
    path: str, shown: str, names: Iterable[str], problems: list[str], link: bool = True
) -> dict[str, Any]:
    """The lines below `[settings]` that can be used; the others go into `problems`. Only a regular
    file is read, opened without waiting, so that a named pipe or a device never holds a script;
    with `link=False` a link is refused too. The text is UTF-8 without a byte-order mark, as the
    commands of a team project read it."""
    if not os.path.lexists(path):
        return {}
    if not link and os.path.islink(path):
        problems.append(f"{shown}: is a link; only the file itself is read")
        return {}
    try:
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with open(os.open(path, flags), "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise OSError(0, "not a regular file")
            text = file.read().decode("utf-8")
        whole = tomllib.loads(text)
    except (OSError, ValueError, RecursionError) as error:
        problems.append(f"{shown}: {getattr(error, 'strerror', None) or error}")
        return {}

    def refuse(name: str, why: str) -> None:
        # The line of the key: a table's head, a key, or a key of an inline table, never a value.
        key = rf"{re.escape(name)}['\"]?\s*"
        found = (
            rf"\s*\[+\s*['\"]?(settings\.)?{key}[\].]"
            rf"|\s*['\"]?(settings\.)?{key}[=.]"
            rf"|.*[{{,]\s*['\"]?{key}[=.]"
        )
        lines = enumerate(text.split("\n"), 1)
        at = next((n for n, one in lines if re.match(found, one)), "?")
        problems.append(f"{shown}, line {at}: {name!r:.40} {why}")

    found = whole.pop("settings", {})
    table = (
        cast("dict[str, Any]", found) if isinstance(found, dict) else {"settings": 0}
    )
    for name in whole:
        if name not in ("release", "packs", "docs-home"):
            refuse(name, "is not known here")
    good: dict[str, Any] = {}
    for name, value in table.items():
        if name not in names:
            refuse(name, "is not known here")
        elif not _settings_fit(name, value):
            refuse(name, f"takes {SETTINGS[name]}")
        else:
            good[name] = value
    for step in good.get("close-steps", ()):
        for name in sorted(step.keys() - {"when", "do"}):
            refuse(name, "is not known here")
    return good


def load_settings(kit_project: str) -> KitSettings:
    """Both files, read anew at each call. It does not raise for what a file holds."""
    problems: list[str] = []
    shown, own = ".ai/team-kit.toml", "~/.lemmi-ai-kit.toml"
    # A link's target can change where git sees no change of the team's file: refused.
    team = _settings_read(f"{kit_project}/{shown}", shown, SETTINGS, problems, False)
    unsure = bool(problems)
    person = _settings_read(os.path.expanduser(own), own, SETTINGS_PERSON, problems)
    return KitSettings(team, person, problems, unsure)


# --- kit settings: end

SETTINGS_OFF = "off"
SETTINGS_PAGE = "/lemmi-ai-kit-core:kit-setup settings"


def start_settings(kit: str) -> KitSettings | None:
    """The settings of the kit project `kit`, or None where it has no `.ai/` folder: a person's
    file must not bring the reminders into every folder of the computer. The block opens each
    file without waiting and reads only a regular file, so a named pipe or a device in place of
    one never holds the session start: the notice names that file, and the other still counts."""
    if not os.path.isdir(os.path.join(kit, ".ai")):
        return None
    try:
        return load_settings(kit)
    except (
        Exception
    ):  # fail open: a bug in the reader leaves the hook as it was before it
        return None


def settings_notice(problems: list[str]) -> str | None:
    """The one line on the screen when a line of the settings does not count, or None."""
    if not problems:
        return None
    more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
    first = _printable(problems[0])[:300]
    return f"lemmi-ai-kit: a setting does not count: {first}{more}. See {SETTINGS_PAGE}"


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
    kit = kit_folder(project, environ.get("CLAUDE_PROJECT_DIR"))
    enabled, problems = load_switch(kit)
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    # A reminder's own setting counts over the switch file: a number switches it on, "off" off.
    settings = start_settings(kit)
    lessons = None if settings is None else settings.value("remind-lessons")[0]
    retrospective = (
        None if settings is None else settings.value("remind-retrospective")[0]
    )
    drain_on = enabled if lessons is None else lessons != SETTINGS_OFF
    retrospective_on = (
        enabled if retrospective is None else retrospective != SETTINGS_OFF
    )
    notice = None if settings is None else settings_notice(settings.problems)
    if not (drain_on or retrospective_on or notice):
        return ""
    day = today or date.today()
    drain = _drain_arm(kit, day, lessons) if drain_on else None
    after = RETROSPECTIVE_AFTER_DAYS if retrospective is None else retrospective
    retro = _retrospective_arm(kit, day, after) if retrospective_on else None
    # Without a switch or a setting of its own, as the update arm.
    verdicts = _verdict_arm(kit, day) if drain_on or retrospective_on else None
    lines = [line for line in (drain, retro, verdicts) if line is not None]
    reply: dict[str, Any] = {}
    if lines:
        reply["hookSpecificOutput"] = {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(lines),
        }
    # The person reads both: the notice first, then the update line, which they run.
    shown = [notice] if notice else []
    if drain_on or retrospective_on:
        update = _update_arm(project, environ, day)
        shown += [update] if update is not None else []
    if shown:
        reply["systemMessage"] = "\n".join(shown)
    return json.dumps(reply) if reply else ""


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


def main() -> None:
    raw = b""
    try:
        raw = sys.stdin.buffer.read()
        out = decide(raw, os.environ)
    except Exception as error:
        # Fail open: a bug here must never get in the way of a session.
        out = own_error(raw, error)
    try:
        if out:
            sys.stdout.write(out)  # ASCII only: json.dumps escapes everything else
            sys.stdout.flush()
    except OSError:  # nobody reads the reply
        return


if __name__ == "__main__":
    main()
