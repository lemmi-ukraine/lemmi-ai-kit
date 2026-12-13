"""Turn a skill's `evals/evals.json` into the case folders `claude plugin eval` runs.

The runner does not read skill-creator's `evals/evals.json`. It reads one folder per case,
a `prompt.md` and `graders/<name>.md`, below the plugin's eval folder, and its documentation
says the two formats are not interchangeable. This script is the bridge. It is maintainer
tooling, so it lives here and not in the payload an adopter installs, and it uses the
standard library only.

    python tests/eval_suite.py SKILL_DIR OUT_DIR

reads `SKILL_DIR/evals/evals.json` and writes one folder per eval under OUT_DIR, named
`<skill_name>-<id>`:

    prompt.md                    the prompt as the body; 25 turns, 600 seconds, and the
                                 tools Read, Glob, Grep and Skill (no shell)
    graders/expected.md          an `llm` grader: pass when the final answer shows the
                                 eval's expected behaviour
    graders/assertion-<n>.md     one for each entry of `assertions`, n from 1 in list order:
                                 an `llm` grader that reads the run's trace (`focus: trace`),
                                 pass when the run shows that one sentence's behaviour
    graders/skill-fired.md       only when `expected_output` starts with "Trigger": a
                                 `tool_used` grader that the Skill tool named the skill
    graders/skill-not-fired.md   only when it starts with "Do not trigger": the same grader
                                 with `min: 0` and `max: 0`

An eval holds `id`, `prompt` and `expected_output`, and may also hold `files` and
`assertions`. Any other key is refused, because a key dropped without a word is a sentence
its author meant to be graded that never is. `assertions` is a non-empty list of sentences,
each stating what the run does or never does, and each is judged on its own, so each has a
verdict of its own. `expected_output` is graded as well, by `graders/expected.md`.

`files` is a non-empty list of the fixtures the prompt names, each a path relative to
SKILL_DIR. Each is checked and none is copied: a path must stay inside SKILL_DIR once `.`
and `..` are taken out, name a file that exists, and appear once in its eval. A converted
run receives no fixtures. It starts in an empty folder, no `case.yaml` is written, and the
prompts name paths relative to that folder, so no fixture layout is fixed here before a run
shows where fixtures must go.

What an assertion cannot show, from the runner's documentation (its plugin-evals page:
"What a grader can look at", "Grant tools" and "Remove a built-in tool from runs") and from
the shape of a converted case.

A trace-focused judge sees only the first 12 and the last 12 messages of a run, while a case
may run `MAX_TURNS` turns, so an action taken in between is not seen.

A prohibition of an action the case's tools (`ALLOWED_TOOLS`) cannot take, such as writing,
editing or posting, passes in both arms, so it cannot tell the plugin from none: the runner
removes a tool that needs a grant the case was not given ("Grant tools"). `Agent` is the
exception, since leaving it out of `ALLOWED_TOOLS` does not stop Claude calling it (see
"Remove a built-in tool from runs"), so a prohibition of launching a sub-agent can fail. Such
sentences stay in the data for a run that grants the tool.

A converted run is one prompt, so it stops at the skill's first stop for a person's decision,
so an assertion about what happens after such a decision cannot tell the plugin from none: a
positive one fails in both arms, and a prohibition usually passes in both.

Exit 0 when every case was written. Exit 2, with one line on stderr and nothing written,
when it could not: `<file>: could not measure: <what>`, or `<file>: eval <id or #position>:
<what>` for one eval. Cannot-measure is never a pass, so no path exits 0 with an empty
suite, and the converter never overwrites: a case folder that already exists is a refusal.
A prompt, an expected output, an assertion or a file path of only whitespace counts as empty.

Four decisions, each replacing something that looks more obvious and is wrong.

**The whole file is judged before the first write.** A converter that writes each case as
soon as its eval is valid leaves half a suite behind when a later eval is malformed, and the
next run then refuses because a case folder "already exists". When a write itself fails,
the folders this run created are removed, so a refusal leaves OUT_DIR as it found it.

**The prompt is only ever the body.** Frontmatter values are generated from the skill name
and the id, never copied from the eval, because a prompt may hold a `---` line or a
`key: value` line that a reader of the frontmatter would take for its own.

**A skill name is matched whole.** `skill_name` goes into a folder name, a YAML value and a
regular expression, so it is checked with `fullmatch`: a `$` anchor also accepts a trailing
newline.

**Files are written as bytes.** The layout is UTF-8 with LF newlines on every platform, and
a Windows text-mode write turns each LF into CRLF. The eval file is read as bytes too, so
its encoding is JSON's, not the locale's.
"""

import argparse
import json
import os
import re
import shutil
import stat
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import cast

EXIT_WRITTEN = 0
EXIT_REFUSED = 2

# Matched with `fullmatch`, never with `^...$`: `$` also matches before a trailing newline.
SKILL_NAME = re.compile(r"[a-z0-9-]+")

# The keys of an eval the converter reads. Any other key is refused, never skipped.
EVAL_KEYS = ("id", "prompt", "expected_output", "files", "assertions")

# How an eval's expected output says whether the skill fires. Case-sensitive, from the first
# character: " Trigger" and "trigger" start otherwise.
TRIGGER = "Trigger"
NO_TRIGGER = "Do not trigger"

MAX_TURNS = 25
TIMEOUT_SECONDS = 600
# No shell tool: a Bash grant needs an OS sandbox that native Windows lacks.
ALLOWED_TOOLS = "[Read, Glob, Grep, Skill]"

PROMPT_FILE = "prompt.md"
GRADER_FOLDER = "graders"
EXPECTED_GRADER = "expected.md"
# Numbered from 1 in list order: `assertion-1.md`, `assertion-2.md`, and so on.
ASSERTION_GRADER = "assertion-{number}.md"
FIRED_GRADER = "skill-fired.md"
NOT_FIRED_GRADER = "skill-not-fired.md"


@dataclass(frozen=True)
class Eval:
    """One entry of the eval file, checked. Its `files` are checked while it is read and
    not kept: nothing is copied."""

    id: int
    prompt: str
    expected_output: str
    assertions: tuple[str, ...]


@dataclass(frozen=True)
class Suite:
    skill: str
    evals: tuple[Eval, ...]


@dataclass(frozen=True)
class CaseFile:
    path: str
    """Posix path inside the case folder."""
    content: bytes


@dataclass(frozen=True)
class Case:
    name: str
    files: tuple[CaseFile, ...]


class Refusal(Exception):
    """A run that cannot go on. The message is the one line to print; nothing is written."""


def _could_not_measure(subject: Path, what: str) -> Refusal:
    return Refusal(f"{subject}: could not measure: {what}")


def _about_eval(evals_file: Path, who: str, what: str) -> Refusal:
    return Refusal(f"{evals_file}: eval {who}: {what}")


def _reason(error: OSError) -> str:
    return error.strerror or type(error).__name__


def _one_line(error: Exception) -> str:
    return " ".join(str(error).split())


# --- reading and judging the eval file -------------------------------------------------


def _read_document(evals_file: Path) -> object:
    """The eval file parsed as JSON; a file that is missing, unreadable or not JSON refuses."""
    try:
        raw = evals_file.read_bytes()
    except FileNotFoundError:
        raise _could_not_measure(evals_file, "no such file") from None
    except OSError as error:
        reason = f"cannot be read ({_reason(error)})"
        raise _could_not_measure(evals_file, reason) from None
    try:
        document: object = json.loads(raw)
    except (ValueError, RecursionError) as error:
        reason = f"not valid JSON ({_one_line(error)})"
        raise _could_not_measure(evals_file, reason) from None
    return document


def _parse_suite(skill_dir: Path, evals_file: Path, document: object) -> Suite:
    if not isinstance(document, dict):
        raise _could_not_measure(evals_file, "the top level is not a JSON object")
    top = cast("dict[str, object]", document)
    skill = top.get("skill_name")
    if not isinstance(skill, str) or SKILL_NAME.fullmatch(skill) is None:
        raise _could_not_measure(
            evals_file,
            '"skill_name" must be a string of lowercase letters, digits and hyphens',
        )
    listed = top.get("evals")
    if listed is None:
        raise _could_not_measure(evals_file, '"evals" is missing')
    if not isinstance(listed, list):
        raise _could_not_measure(evals_file, '"evals" is not a list')
    entries = cast("list[object]", listed)
    if not entries:
        raise _could_not_measure(evals_file, '"evals" is empty')
    first_position: dict[int, int] = {}
    parsed = [
        _parse_eval(skill_dir, evals_file, position, entry, first_position)
        for position, entry in enumerate(entries, start=1)
    ]
    return Suite(skill, tuple(parsed))


def _parse_eval(
    skill_dir: Path,
    evals_file: Path,
    position: int,
    entry: object,
    first_position: dict[int, int],
) -> Eval:
    """One eval, named by its position until its id is known to be a usable one."""
    where = f"#{position}"
    if not isinstance(entry, dict):
        raise _about_eval(evals_file, where, "is not a JSON object")
    fields = cast("dict[str, object]", entry)
    eval_id = fields.get("id")
    # A bool is an int in Python, and `true` is not an id.
    if isinstance(eval_id, bool) or not isinstance(eval_id, int):
        raise _about_eval(evals_file, where, '"id" must be an integer')
    if eval_id in first_position:
        repeated = f'"id" {eval_id} repeats eval #{first_position[eval_id]}'
        raise _about_eval(evals_file, where, repeated)
    first_position[eval_id] = position
    _refuse_unknown_keys(evals_file, eval_id, fields)
    prompt = _text_field(evals_file, eval_id, fields, "prompt")
    expected_output = _text_field(evals_file, eval_id, fields, "expected_output")
    _check_files(skill_dir, evals_file, eval_id, fields)
    assertions = _assertions(evals_file, eval_id, fields)
    return Eval(eval_id, prompt, expected_output, assertions)


def _refuse_unknown_keys(
    evals_file: Path, eval_id: int, fields: dict[str, object]
) -> None:
    """A key this converter does not read is refused, because skipping it would drop what
    its author meant to be graded without a word. Only the first one is named, as every
    refusal here names only the first problem."""
    for key in fields:
        if key not in EVAL_KEYS:
            known = ", ".join(f'"{name}"' for name in EVAL_KEYS)
            raise _about_eval(
                evals_file,
                str(eval_id),
                f"unknown key {json.dumps(key)}; the keys read are {known}",
            )


def _text_field(
    evals_file: Path, eval_id: int, fields: dict[str, object], key: str
) -> str:
    value = fields.get(key)
    if not isinstance(value, str) or not value.strip():
        raise _about_eval(
            evals_file, str(eval_id), f'"{key}" must be a non-empty string'
        )
    _require_utf8(evals_file, eval_id, f'"{key}"', value)
    return value


def _require_utf8(evals_file: Path, eval_id: int, what: str, value: str) -> None:
    try:
        # A lone surrogate escape is valid JSON and cannot be written to a UTF-8 file.
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise _about_eval(
            evals_file, str(eval_id), f"{what} holds a character UTF-8 cannot write"
        ) from None


def _string_list(
    evals_file: Path, eval_id: int, fields: dict[str, object], key: str
) -> list[str] | None:
    """The entries of an optional list of strings, or None when `key` is absent.

    A key that is there and is not a non-empty list of strings that are not blank refuses,
    `null` and `[]` included: each is a value its author wrote, and reading it as nothing
    would grade less than was asked."""
    if key not in fields:
        return None
    who = str(eval_id)
    value = fields[key]
    if not isinstance(value, list) or not value:
        raise _about_eval(
            evals_file, who, f'"{key}" must be a non-empty list of strings'
        )
    entries: list[str] = []
    for number, entry in enumerate(cast("list[object]", value), start=1):
        if not isinstance(entry, str) or not entry.strip():
            raise _about_eval(
                evals_file, who, f'"{key}" entry {number} must be a non-empty string'
            )
        entries.append(entry)
    return entries


def _assertions(
    evals_file: Path, eval_id: int, fields: dict[str, object]
) -> tuple[str, ...]:
    sentences = _string_list(evals_file, eval_id, fields, "assertions")
    if sentences is None:
        return ()
    for number, sentence in enumerate(sentences, start=1):
        _require_utf8(evals_file, eval_id, f'"assertions" entry {number}', sentence)
    return tuple(sentences)


def _check_files(
    skill_dir: Path, evals_file: Path, eval_id: int, fields: dict[str, object]
) -> None:
    """Refuse an eval whose `files` is malformed or names a fixture that is not there.

    A listed file is only looked for below `skill_dir`: it is neither read nor copied, and
    a duplicate is judged on the normalised path, so `a.md` and `./a.md` are one file."""
    listed = _string_list(evals_file, eval_id, fields, "files")
    if listed is None:
        return
    who = str(eval_id)
    first_listed: dict[tuple[str, ...], int] = {}
    for number, text in enumerate(listed, start=1):
        about = f'"files" entry {number} ({json.dumps(text)})'
        if not _is_relative(text):
            raise _about_eval(
                evals_file,
                who,
                f"{about} is absolute, and a fixture is named relative to the skill folder",
            )
        parts = _normalised(text)
        if parts is None:
            raise _about_eval(evals_file, who, f"{about} leaves the skill folder")
        if parts in first_listed:
            raise _about_eval(
                evals_file, who, f"{about} repeats entry {first_listed[parts]}"
            )
        first_listed[parts] = number
        _require_file(skill_dir.joinpath(*parts), evals_file, who, about)


def _is_relative(text: str) -> bool:
    """True when `text` has neither a drive nor a root.

    Read as a Windows path on every platform, so `/` and `\\` both separate and `C:\\x`,
    `\\x` and `/x` are all absolute: the verdict on a path must not depend on the machine
    that converts it, and `..\\x` must not slip past a check that splits on `/` alone."""
    parsed = PureWindowsPath(text)
    return not parsed.drive and not parsed.root


def _normalised(text: str) -> tuple[str, ...] | None:
    """The parts of a relative path once `.` and `..` are taken out, or None when a `..`
    climbs out of the folder the path is relative to."""
    kept: list[str] = []
    for part in PureWindowsPath(text).parts:
        if part != "..":
            kept.append(part)
        elif kept:
            del kept[-1]
        else:
            return None
    return tuple(kept)


def _require_file(target: Path, evals_file: Path, who: str, about: str) -> None:
    """Refuse unless `target` is a regular file; a path that cannot be looked at refuses."""
    try:
        mode = target.stat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        raise _about_eval(evals_file, who, f"{about} does not exist") from None
    except (OSError, ValueError) as error:
        # A ValueError is a path the operating system refuses to look at, such as one
        # holding a NUL character, which is valid JSON.
        reason = _reason(error) if isinstance(error, OSError) else _one_line(error)
        raise _about_eval(
            evals_file, who, f"{about} cannot be checked ({reason})"
        ) from None
    if stat.S_ISDIR(mode):
        raise _about_eval(evals_file, who, f"{about} names a folder, not a file")
    if not stat.S_ISREG(mode):
        raise _about_eval(evals_file, who, f"{about} is not a regular file")


# --- rendering one case ----------------------------------------------------------------


def _frontmatter(*pairs: tuple[str, str]) -> str:
    return "---\n" + "".join(f"{key}: {value}\n" for key, value in pairs) + "---\n"


def _input_match(skill: str) -> str:
    """The `input_match` value: a Skill call that names the skill, with or without a plugin
    prefix. A YAML single-quoted string, so the backslashes stay backslashes."""
    return "'" + r'"skill"\s*:\s*"(?:[\w-]+:)?' + skill + '"' + "'"


def _tool_grader(skill: str, *counts: tuple[str, str]) -> bytes:
    pairs = (
        ("type", "tool_used"),
        ("tool", "Skill"),
        ("input_match", _input_match(skill)),
        *counts,
    )
    return _frontmatter(*pairs).encode("utf-8")


def _assertion_grader(sentence: str) -> bytes:
    """An `llm` grader that reads the run's trace, not only its last message, and judges
    this one sentence."""
    return (
        _frontmatter(("type", "llm"), ("focus", "trace"))
        + f"PASS if the run shows this expected behaviour: {sentence}\n"
        "FAIL if it does not, or if it does the opposite.\n"
    ).encode("utf-8")


def _render_case(skill: str, item: Eval) -> Case:
    name = f"{skill}-{item.id}"
    description = (
        f"Generated by tests/eval_suite.py from {skill}'s evals.json, eval {item.id}."
    )
    prompt = _frontmatter(
        ("name", name),
        ("description", description),
        ("tags", f"[{skill}]"),
        ("max_turns", str(MAX_TURNS)),
        ("timeout_seconds", str(TIMEOUT_SECONDS)),
        ("allowed_tools", ALLOWED_TOOLS),
    )
    expected = _frontmatter(("type", "llm")) + (
        "\n"
        f"PASS if the final answer shows this expected behaviour: {item.expected_output}\n"
        "FAIL if it does not, or if it does the opposite.\n"
    )
    files = [
        CaseFile(PROMPT_FILE, f"{prompt}\n{item.prompt}\n".encode()),
        CaseFile(f"{GRADER_FOLDER}/{EXPECTED_GRADER}", expected.encode()),
    ]
    if item.expected_output.startswith(NO_TRIGGER):
        # `min` defaults to 1, so `max: 0` alone can never pass: both are written.
        grader = _tool_grader(skill, ("min", "0"), ("max", "0"))
        files.append(CaseFile(f"{GRADER_FOLDER}/{NOT_FIRED_GRADER}", grader))
    elif item.expected_output.startswith(TRIGGER):
        files.append(CaseFile(f"{GRADER_FOLDER}/{FIRED_GRADER}", _tool_grader(skill)))
    for number, sentence in enumerate(item.assertions, start=1):
        path = f"{GRADER_FOLDER}/{ASSERTION_GRADER.format(number=number)}"
        files.append(CaseFile(path, _assertion_grader(sentence)))
    return Case(name, tuple(files))


# --- writing ---------------------------------------------------------------------------


def _check_free(out_dir: Path, cases: Sequence[Case]) -> None:
    """Refuse when any case folder, or anything of its name, is already there."""
    for case in cases:
        target = out_dir / case.name
        if os.path.lexists(target):
            raise _could_not_measure(
                target, "already exists, and the converter never overwrites"
            )


def _first_missing(folder: Path) -> Path | None:
    """The folder `mkdir(parents=True)` creates first, or None when `folder` exists."""
    first = None
    for candidate in (folder, *folder.parents):
        if os.path.exists(candidate):
            break
        first = candidate
    return first


def _write_cases(out_dir: Path, cases: Sequence[Case]) -> None:
    """Write every case, or none: a failure part-way removes what this run created."""
    created: list[Path] = []
    first_made = _first_missing(out_dir)
    doing = "create the output folder"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        for position, case in enumerate(cases, start=1):
            doing = f"write the case for eval #{position}"
            folder = out_dir / case.name
            folder.mkdir()
            created.append(folder)
            for file in case.files:
                target = folder / file.path
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(file.content)
    except OSError as error:
        for folder in reversed(created):
            shutil.rmtree(folder, ignore_errors=True)
        if first_made is not None:
            shutil.rmtree(first_made, ignore_errors=True)
        raise _could_not_measure(
            out_dir, f"could not {doing}: {_reason(error)}"
        ) from None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eval_suite.py",
        description="Turn a skill's evals/evals.json into the folders `claude plugin eval` runs.",
    )
    _ = parser.add_argument("skill_dir", type=Path, help="the skill folder")
    _ = parser.add_argument(
        "out_dir", type=Path, help="where the case folders go (created when absent)"
    )
    args = parser.parse_args(argv)
    skill_dir = cast(Path, args.skill_dir)
    out_dir = cast(Path, args.out_dir)
    evals_file = skill_dir / "evals" / "evals.json"
    try:
        suite = _parse_suite(skill_dir, evals_file, _read_document(evals_file))
        cases = tuple(_render_case(suite.skill, item) for item in suite.evals)
        _check_free(out_dir, cases)
        _write_cases(out_dir, cases)
    except Refusal as refusal:
        print(refusal, file=sys.stderr)
        return EXIT_REFUSED
    for case in cases:
        print(f"wrote {case.name}")
    print(f"{len(cases)} {'case' if len(cases) == 1 else 'cases'} written")
    return EXIT_WRITTEN


if __name__ == "__main__":
    sys.exit(main())
