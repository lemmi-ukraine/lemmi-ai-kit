"""The eval-suite converter, run the way a maintainer runs it.

`tests/eval_suite.py SKILL_DIR OUT_DIR` turns a skill's `evals/evals.json` into the
one-folder-per-case layout that `claude plugin eval` reads. Every case here builds a
throwaway skill folder under pytest's `tmp_path`, runs the converter as a subprocess with
the interpreter that runs the suite, and reads back the bytes it left. Nothing is imported
from the converter and nothing is mocked. The layout, the trigger rule and the refusals are
spelled out below as the contract, so these tests state it instead of echoing the module.
The runner itself is never started: a test that calls a model is a real external API call.

What makes a green case mean something:

* **A positive control.** A refusal test shows a folder is empty because the converter
  refused, so `converter_can_write` first runs a valid file into a fresh folder and expects
  its cases; every refusal test depends on it. Python also exits 2 for a script it cannot
  open, which is the converter's refusal code, so each refusal test reads the one line the
  converter prints and checks what that line names.
* **The bad input comes second.** A converter that writes each case as soon as its eval is
  valid leaves the first case behind when a later eval is malformed or a later case folder
  already exists. The refusal tests put the valid eval, or the free folder, first.
* **Bytes, not text.** Files are compared as bytes: a Windows text-mode write turns every LF
  into CRLF and the contract is LF. The subprocess runs without `PYTHONUTF8`, so a converter
  that reads the eval file in the locale's encoding fails on the non-ASCII prompt wherever
  that encoding is not UTF-8.
* **The keys `files` and `assertions`.** A test that lists a fixture reads the whole output
  tree, so a copy of the fixture or a stray `case.yaml` fails it. Each refusal puts an
  existing file or folder where only the rule under test can refuse it: a file outside the
  skill folder is refused for where it is, a folder for being one, a file listed twice for
  the repeat.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest

_THIS_FILE = Path(__file__).resolve()
_CONVERTER = _THIS_FILE.with_name("eval_suite.py")
_REAL_SKILL = (
    _THIS_FILE.parents[1] / "plugins" / "operations" / "skills" / "flow-mapping"
)

_SKILL = "demo-skill"

# The kit's exit codes as this tool uses them: 0 written, 2 could not measure.
_WRITTEN = 0
_REFUSED = 2

# A bound that turns a hang into a failure instead of a stuck suite.
_TIMEOUT_SECONDS = 60

# The prompt.md frontmatter keys that never vary; the two that name the case do.
_CASE_CAPS = {
    "max_turns": "25",
    "timeout_seconds": "600",
    "allowed_tools": "[Read, Glob, Grep, Skill]",
}

# Two evals whose expected outputs start with neither "Trigger" nor "Do not trigger", so
# their cases hold the llm grader alone.
_PLAIN = (
    (
        1,
        "Map the cancellation flow.",
        "Use the installed skill tools with an explicit root.",
    ),
    (
        2,
        "Can I claim the runtime behaviour is correct?",
        "Explain the structural limits and check the tests.",
    ),
)

# What follows `<file>: ` in a refusal: an eval named by its id or its position, or the
# file as a whole.
_ABOUT_EVAL_2 = r"eval #?2: "
_ABOUT_THE_FILE = r"could not measure: "


@dataclass(frozen=True)
class _Outcome:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class _Job:
    """One conversion: a skill folder, the eval file inside it and an output folder."""

    skill_dir: Path
    evals_file: Path
    out_dir: Path


def _environment() -> dict[str, str]:
    """The converter's environment: no bytecode written, and no UTF-8 mode.

    `PYTHONUTF8` is removed on purpose: with it set, `open()` defaults to UTF-8 and hides
    a converter that reads the eval file in the locale's encoding.
    """
    env = {name: value for name, value in os.environ.items() if name != "PYTHONUTF8"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _run(skill_dir: Path, out_dir: Path) -> _Outcome:
    assert _CONVERTER.is_file(), f"the converter is missing: {_CONVERTER}"
    # Text mode decodes the child's output with this process's locale encoding, which is
    # the one the child encodes it with, and turns Windows' CRLF line ends into LF.
    done = subprocess.run(
        [sys.executable, str(_CONVERTER), str(skill_dir), str(out_dir)],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        env=_environment(),
        timeout=_TIMEOUT_SECONDS,
    )
    return _Outcome(done.returncode, done.stdout, done.stderr)


def _job(root: Path, content: str | bytes | None, *, out_exists: bool = True) -> _Job:
    """A skill folder whose `evals/evals.json` holds `content` (no file when it is None)."""
    skill_dir = root / "skill"
    evals_file = skill_dir / "evals" / "evals.json"
    skill_dir.mkdir(parents=True)
    if content is not None:
        evals_file.parent.mkdir()
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        evals_file.write_bytes(data)
    out_dir = root / "suite"
    if out_exists:
        out_dir.mkdir()
    return _Job(skill_dir, evals_file, out_dir)


def _eval(eval_id: int, prompt: str, expected_output: str) -> dict[str, object]:
    return {"id": eval_id, "prompt": prompt, "expected_output": expected_output}


def _doc(*evals: object, skill: object = _SKILL) -> str:
    """An eval file's text, as raw UTF-8: a non-ASCII prompt reaches the converter as
    bytes it has to decode."""
    return json.dumps({"skill_name": skill, "evals": list(evals)}, ensure_ascii=False)


_FIRST = _eval(*_PLAIN[0])
_SECOND = _eval(*_PLAIN[1])


def _tree(root: Path) -> dict[str, str]:
    """Every path under `root`, posix and relative, mapped to `dir` or the file's SHA-256."""
    found: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        digest = (
            "dir" if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()
        )
        found[path.relative_to(root).as_posix()] = digest
    return found


def _split(text: str) -> tuple[list[str], str]:
    """The lines between the first two `---` lines, and the text after the second one."""
    lines = text.split("\n")
    assert lines[0] == "---", f"does not open with a fence: {lines[:3]!r}"
    try:
        closing = lines.index("---", 1)
    except ValueError:
        pytest.fail("the frontmatter is never closed")
    return lines[1:closing], "\n".join(lines[closing + 1 :])


def _keys(frontmatter: list[str]) -> dict[str, str]:
    """The `key: value` lines as raw value text; a line of any other shape fails the test."""
    keys: dict[str, str] = {}
    for line in frontmatter:
        key, separator, value = line.partition(": ")
        assert separator and key not in keys, (
            f"not a single `key: value` line: {line!r}"
        )
        keys[key] = value
    return keys


def _case_file(job: _Job, eval_id: int, relative: str) -> str:
    """A written file's text, decoded from its bytes so no newline is translated."""
    path = job.out_dir / f"{_SKILL}-{eval_id}" / relative
    return path.read_bytes().decode("utf-8")


def _graders(job: _Job, eval_id: int) -> set[str]:
    folder = job.out_dir / f"{_SKILL}-{eval_id}" / "graders"
    return {path.name for path in folder.iterdir()}


def _grader_keys(job: _Job, eval_id: int, name: str) -> dict[str, str]:
    return _keys(_split(_case_file(job, eval_id, f"graders/{name}"))[0])


def _prompt_md(eval_id: int, prompt: str, skill: str = _SKILL) -> str:
    """prompt.md as the contract spells it: the generated keys, a blank line, the prompt
    byte for byte, one final newline."""
    return (
        "---\n"
        f"name: {skill}-{eval_id}\n"
        f"description: Generated by tests/eval_suite.py from {skill}'s evals.json, "
        f"eval {eval_id}.\n"
        f"tags: [{skill}]\n"
        "max_turns: 25\n"
        "timeout_seconds: 600\n"
        "allowed_tools: [Read, Glob, Grep, Skill]\n"
        "---\n"
        "\n"
        f"{prompt}\n"
    )


def _input_match_text(skill: str = _SKILL) -> str:
    """The `input_match` value as the contract writes it: a YAML single-quoted string, so
    the backslashes stay backslashes."""
    return "'" + r'"skill"\s*:\s*"(?:[\w-]+:)?' + skill + '"' + "'"


def _assert_skill_call_pattern(raw: str, skill: str = _SKILL) -> None:
    """`raw` is the contract's text, and its pattern matches a Skill call that names the
    skill, with or without a plugin prefix, and no other skill."""
    assert raw == _input_match_text(skill), raw
    pattern = re.compile(raw[1:-1])
    assert pattern.search(f'"skill": "{skill}"')
    assert pattern.search(f'"skill": "lemmi-ai-kit-core:{skill}"')
    assert pattern.search(f'{{"skill":"{skill}"}}')
    assert not pattern.search(f'"skill": "{skill}-x"')
    assert not pattern.search(f'"skill": "other-{skill}"')


def _refusal(result: _Outcome, subject: Path) -> str:
    """What follows `<subject>: ` in the one line a refusal prints: exit 2, stdout empty."""
    assert result.returncode == _REFUSED, result
    assert result.stdout == "", result
    lines = result.stderr.splitlines()
    assert len(lines) == 1, lines
    prefix = f"{subject}: "
    assert lines[0].startswith(prefix), lines[0]
    return lines[0][len(prefix) :]


@pytest.fixture(scope="module")
def converter_can_write(tmp_path_factory: pytest.TempPathFactory) -> None:
    """The positive control every refusal test leans on: a valid file, the same shape of
    job, is written."""
    job = _job(tmp_path_factory.mktemp("control"), _doc(_FIRST, _SECOND))
    result = _run(job.skill_dir, job.out_dir)
    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    written = sorted(path.name for path in job.out_dir.iterdir())
    assert written == [f"{_SKILL}-1", f"{_SKILL}-2"]


# --- C-01: one runnable case per eval --------------------------------------------------


def test_tc01_each_eval_becomes_a_case_with_a_prompt_and_an_llm_grader(
    tmp_path: Path,
) -> None:
    job = _job(tmp_path, _doc(*(_eval(*row) for row in _PLAIN)))

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    # One line per case written, in file order, then a total line.
    lines = result.stdout.splitlines()
    assert len(lines) == 3, lines
    assert f"{_SKILL}-1" in lines[0] and f"{_SKILL}-2" in lines[1], lines
    assert re.search(r"\b2\b", lines[2]) and _SKILL not in lines[2], lines
    # Exactly two folders, each with a prompt and an llm grader and nothing else.
    expected_paths = {
        f"{_SKILL}-{eval_id}{tail}"
        for eval_id in (1, 2)
        for tail in ("", "/graders", "/graders/expected.md", "/prompt.md")
    }
    assert set(_tree(job.out_dir)) == expected_paths
    for eval_id, prompt, expected_output in _PLAIN:
        written = (job.out_dir / f"{_SKILL}-{eval_id}" / "prompt.md").read_bytes()
        assert b"\r" not in written, "the contract's newlines are LF"
        assert written == _prompt_md(eval_id, prompt).encode("utf-8")
        caps = _keys(_split(written.decode("utf-8"))[0])
        assert caps["allowed_tools"] == "[Read, Glob, Grep, Skill]"
        assert all(
            shell not in caps["allowed_tools"] for shell in ("Bash", "PowerShell")
        )
        frontmatter, body = _split(_case_file(job, eval_id, "graders/expected.md"))
        assert _keys(frontmatter) == {"type": "llm"}
        assert body.strip("\n").split("\n") == [
            f"PASS if the final answer shows this expected behaviour: {expected_output}",
            "FAIL if it does not, or if it does the opposite.",
        ]


_PROMPTS = [
    pytest.param(
        "Before the fence.\n---\nname: injected\n"
        'She said "map it" and \'then\' left: a "quoted" tail.\n'
        "Café — 日本語 ✓\nafter",
        id="fence-key-quotes-and-non-ascii",
    ),
    pytest.param("---\nname: injected\n---\nhello", id="starts-with-a-fence"),
    pytest.param("line one\r\nline two\rline three", id="crlf-and-a-lone-cr"),
    pytest.param("a final newline of its own\n", id="ends-with-a-newline"),
    pytest.param("  padded on both sides  ", id="padded-with-spaces"),
]


@pytest.mark.parametrize("prompt", _PROMPTS)
def test_tc02_the_prompt_stays_in_the_body_byte_for_byte(
    tmp_path: Path, prompt: str
) -> None:
    job = _job(tmp_path, _doc(_eval(7, prompt, "Use the installed skill tools.")))

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    written = (job.out_dir / f"{_SKILL}-7" / "prompt.md").read_bytes()
    assert written == _prompt_md(7, prompt).encode("utf-8")
    # Read back with the first two `---` lines as its bounds, the frontmatter holds the
    # generated keys and nothing from the prompt.
    frontmatter, _ = _split(written.decode("utf-8"))
    assert _keys(frontmatter) == {
        "name": f"{_SKILL}-7",
        "description": f"Generated by tests/eval_suite.py from {_SKILL}'s evals.json, eval 7.",
        "tags": f"[{_SKILL}]",
        **_CASE_CAPS,
    }


def _expected_graders(expected_output: str) -> set[str]:
    """The decision table of the contract, spelled out: which graders a start earns."""
    if expected_output.startswith("Do not trigger"):
        return {"expected.md", "skill-not-fired.md"}
    if expected_output.startswith("Trigger"):
        return {"expected.md", "skill-fired.md"}
    return {"expected.md"}


def test_tc03_the_real_flow_mapping_eval_file_converts_one_case_per_eval(
    tmp_path: Path,
) -> None:
    evals_file = _REAL_SKILL / "evals" / "evals.json"
    original = evals_file.read_bytes()
    document = cast("dict[str, object]", json.loads(original))
    evals = cast("list[dict[str, object]]", document["evals"])
    assert len(evals) > 0, "an eval file with no evals must not pass for the real one"
    out_dir = tmp_path / "suite"  # absent: the converter creates it

    result = _run(_REAL_SKILL, out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    names = sorted(path.name for path in out_dir.iterdir())
    assert names == sorted(f"flow-mapping-{item['id']}" for item in evals)
    assert len(names) == len(evals) > 0
    for item in evals:
        eval_id = cast(int, item["id"])
        case = out_dir / f"flow-mapping-{eval_id}"
        graders = {path.name for path in (case / "graders").iterdir()}
        assert graders == _expected_graders(cast(str, item["expected_output"])), (
            case.name
        )
        expected = _prompt_md(eval_id, cast(str, item["prompt"]), "flow-mapping")
        assert (case / "prompt.md").read_bytes() == expected.encode("utf-8"), case.name
    assert evals_file.read_bytes() == original, "the conversion changed the payload"


# --- C-02: the trigger rule -------------------------------------------------------------


def test_tc04_a_trigger_start_adds_a_skill_fired_grader(tmp_path: Path) -> None:
    job = _job(
        tmp_path,
        _doc(
            _eval(1, "Prompt one.", "Trigger. Explain the structural limits."),
            _eval(2, "Prompt two.", "Trigger, then explain the limits."),
        ),
    )

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    for eval_id in (1, 2):
        assert _graders(job, eval_id) == {"expected.md", "skill-fired.md"}
        keys = _grader_keys(job, eval_id, "skill-fired.md")
        assert set(keys) == {"type", "tool", "input_match"}
        assert keys["type"] == "tool_used"
        assert keys["tool"] == "Skill"
        _assert_skill_call_pattern(keys["input_match"])


def test_tc05_a_do_not_trigger_start_adds_a_skill_not_fired_grader(
    tmp_path: Path,
) -> None:
    job = _job(
        tmp_path,
        _doc(
            _eval(1, "Prompt one.", "Trigger. Explain the structural limits."),
            _eval(2, "Review this pull request.", "Do not trigger; route to review."),
        ),
    )

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    assert _graders(job, 1) == {"expected.md", "skill-fired.md"}
    assert _graders(job, 2) == {"expected.md", "skill-not-fired.md"}
    fired = _grader_keys(job, 1, "skill-fired.md")
    not_fired = _grader_keys(job, 2, "skill-not-fired.md")
    # `max: 0` alone can never pass, because `min` defaults to 1: both are written. The
    # grader names the same tool and the same `input_match` as the skill-fired grader.
    assert not_fired == {
        "type": "tool_used",
        "tool": "Skill",
        "input_match": fired["input_match"],
        "min": "0",
        "max": "0",
    }
    _assert_skill_call_pattern(not_fired["input_match"])


def test_tc06_another_start_adds_no_tool_grader_while_a_trigger_start_does(
    tmp_path: Path,
) -> None:
    job = _job(
        tmp_path,
        _doc(
            _eval(
                1, "Prompt one.", "Use the installed skill tools with an explicit root."
            ),
            _eval(2, "Prompt two.", "Trigger. Explain the structural limits."),
        ),
    )

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    assert _graders(job, 1) == {"expected.md"}
    assert _graders(job, 2) == {"expected.md", "skill-fired.md"}


# --- C-03: refusals write nothing -------------------------------------------------------


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize(
    "layout",
    [
        "no-skill-folder",
        "no-evals-folder",
        "no-evals-file",
        "evals-file-is-a-folder",
    ],
)
def test_tc07_a_missing_or_unreadable_eval_file_refuses_and_writes_nothing(
    tmp_path: Path, layout: str
) -> None:
    job = _job(tmp_path, None)
    skill_dir = job.skill_dir
    if layout == "no-skill-folder":
        skill_dir = tmp_path / "absent-skill"
    elif layout == "no-evals-file":
        (skill_dir / "evals").mkdir()
    elif layout == "evals-file-is-a-folder":
        (skill_dir / "evals" / "evals.json").mkdir(parents=True)
    evals_file = skill_dir / "evals" / "evals.json"

    result = _run(skill_dir, job.out_dir)

    line = _refusal(result, evals_file)
    assert line.startswith("could not measure: "), line
    assert "not valid JSON" not in line, "told apart from a file that is there"
    assert _tree(job.out_dir) == {}


_NOT_JSON = [
    pytest.param(b"this is not json\n", id="plain-text"),
    pytest.param(b"", id="empty-file"),
    pytest.param(b'{"skill_name": "demo-skill", "evals": [', id="truncated"),
    pytest.param(b"{'skill_name': 'demo-skill'}", id="single-quotes"),
    pytest.param(b"\xff\xff\xff", id="not-utf-8"),
]


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize("content", _NOT_JSON)
def test_tc08_a_file_that_is_not_json_says_so_and_writes_nothing(
    tmp_path: Path, content: bytes
) -> None:
    job = _job(tmp_path, content)

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, job.evals_file)
    assert line.startswith("could not measure: "), line
    assert "not valid JSON" in line, line
    assert _tree(job.out_dir) == {}


# A JSON string with a lone surrogate escape: valid JSON, but no UTF-8 file can hold it.
_LONE_SURROGATE = (
    '{"skill_name": "demo-skill", "evals": ['
    + json.dumps(_FIRST)
    + ', {"id": 2, "prompt": "\\ud800", "expected_output": "Expected."}]}'
)

_MALFORMED = [
    pytest.param(
        _doc(_FIRST, _eval(2, "", "Expected.")),
        _ABOUT_EVAL_2,
        '"prompt"',
        id="empty-prompt",
    ),
    pytest.param(
        _doc(_FIRST, _eval(2, " \t\n", "Expected.")),
        _ABOUT_EVAL_2,
        '"prompt"',
        id="blank-prompt",
    ),
    pytest.param(
        _doc(_FIRST, {"id": 2, "prompt": 7, "expected_output": "Expected."}),
        _ABOUT_EVAL_2,
        '"prompt"',
        id="prompt-is-a-number",
    ),
    pytest.param(
        _doc(_FIRST, {"id": 2, "prompt": "Prompt."}),
        _ABOUT_EVAL_2,
        '"expected_output"',
        id="no-expected-output",
    ),
    pytest.param(
        _doc(_FIRST, _eval(2, "Prompt.", "")),
        _ABOUT_EVAL_2,
        '"expected_output"',
        id="empty-expected-output",
    ),
    pytest.param(
        _doc(_FIRST, {"id": "2", "prompt": "Prompt.", "expected_output": "Expected."}),
        _ABOUT_EVAL_2,
        '"id"',
        id="id-is-a-string",
    ),
    pytest.param(
        # `false`, not `true`: True == 1 would collide with the first eval's id and be
        # refused as a repeat even by a converter that took a bool for an integer.
        _doc(
            _FIRST, {"id": False, "prompt": "Prompt.", "expected_output": "Expected."}
        ),
        _ABOUT_EVAL_2,
        '"id"',
        id="id-is-a-boolean",
    ),
    pytest.param(
        _doc(_FIRST, {"id": 2.0, "prompt": "Prompt.", "expected_output": "Expected."}),
        _ABOUT_EVAL_2,
        '"id"',
        id="id-is-a-float",
    ),
    pytest.param(
        _doc(_FIRST, {"prompt": "Prompt.", "expected_output": "Expected."}),
        _ABOUT_EVAL_2,
        '"id"',
        id="no-id",
    ),
    pytest.param(
        _doc(_FIRST, _eval(1, "Prompt.", "Expected.")),
        _ABOUT_EVAL_2,
        '"id"',
        id="repeated-id",
    ),
    pytest.param(
        _doc(_FIRST, "not an object"),
        _ABOUT_EVAL_2,
        "object",
        id="eval-is-not-an-object",
    ),
    pytest.param(
        _LONE_SURROGATE,
        _ABOUT_EVAL_2,
        '"prompt"',
        id="prompt-cannot-be-written-as-utf-8",
    ),
    pytest.param(
        _doc(_FIRST, _SECOND, skill="Flow_Mapping"),
        _ABOUT_THE_FILE,
        '"skill_name"',
        id="skill-name-has-a-capital-and-an-underscore",
    ),
    pytest.param(
        _doc(_FIRST, _SECOND, skill="demo-skill\n"),
        _ABOUT_THE_FILE,
        '"skill_name"',
        id="skill-name-has-a-trailing-newline",
    ),
    pytest.param(
        _doc(_FIRST, _SECOND, skill=5),
        _ABOUT_THE_FILE,
        '"skill_name"',
        id="skill-name-is-a-number",
    ),
    pytest.param(
        json.dumps({"evals": [_FIRST, _SECOND]}),
        _ABOUT_THE_FILE,
        '"skill_name"',
        id="no-skill-name",
    ),
    pytest.param(
        json.dumps({"skill_name": _SKILL, "evals": []}),
        _ABOUT_THE_FILE,
        '"evals"',
        id="empty-evals-list",
    ),
    pytest.param(
        json.dumps({"skill_name": _SKILL}),
        _ABOUT_THE_FILE,
        '"evals"',
        id="no-evals-key",
    ),
    pytest.param(
        json.dumps({"skill_name": _SKILL, "evals": _FIRST}),
        _ABOUT_THE_FILE,
        '"evals"',
        id="evals-is-not-a-list",
    ),
    pytest.param("[]", _ABOUT_THE_FILE, "object", id="top-level-is-a-list"),
]


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize(("text", "where", "mentions"), _MALFORMED)
def test_tc09_a_malformed_eval_refuses_and_writes_nothing_even_after_a_valid_one(
    tmp_path: Path, text: str, where: str, mentions: str
) -> None:
    job = _job(tmp_path, text)

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, job.evals_file)
    assert re.match(where, line), line
    assert mentions in line, line
    # Not even the first, valid eval's case: the whole file is judged before a write.
    assert _tree(job.out_dir) == {}


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize(
    ("clash", "as_file"),
    [
        pytest.param(1, False, id="first-case-is-a-folder"),
        pytest.param(2, False, id="second-case-is-a-folder"),
        pytest.param(2, True, id="second-case-is-a-file"),
    ],
)
def test_tc10_an_existing_case_is_never_overwritten_and_nothing_is_added(
    tmp_path: Path, clash: int, as_file: bool
) -> None:
    job = _job(tmp_path, _doc(_FIRST, _SECOND))
    existing = job.out_dir / f"{_SKILL}-{clash}"
    if as_file:
        existing.write_bytes(b"a file where the case folder would go\n")
    else:
        (existing / "graders").mkdir(parents=True)
        (existing / "prompt.md").write_bytes(b"hand-written prompt\n")
        (existing / "graders" / "expected.md").write_bytes(b"hand-written grader\n")
    before = _tree(job.out_dir)

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, existing)
    assert line.startswith("could not measure: "), line
    assert _tree(job.out_dir) == before


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize("out_exists", [True, False], ids=["out-exists", "out-absent"])
def test_a_write_that_fails_part_way_leaves_nothing_behind(
    tmp_path: Path, out_exists: bool
) -> None:
    # The second case's folder name is 311 characters, longer than any file system takes
    # (255), so creating it fails after the first case was written.
    too_long = _eval(10**300, "Prompt two.", "Expected two.")
    job = _job(tmp_path, _doc(_FIRST, too_long), out_exists=out_exists)

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, job.out_dir)
    assert line.startswith("could not measure: "), line
    if out_exists:
        assert _tree(job.out_dir) == {}
    else:
        assert not job.out_dir.exists()


# --- C-04: the payload is never written -------------------------------------------------


def test_tc11_a_conversion_changes_nothing_outside_the_output_folder(
    tmp_path: Path,
) -> None:
    job = _job(
        tmp_path,
        _doc(_FIRST, _eval(2, "Prompt two.", "Trigger. Then explain the limits.")),
    )
    (job.skill_dir / "SKILL.md").write_bytes(b"# Demo skill\n")
    (job.skill_dir / "references").mkdir()
    (job.skill_dir / "references" / "notes.md").write_bytes(b"Notes.\n")
    before = _tree(tmp_path)

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    after = _tree(tmp_path)
    out_prefix = job.out_dir.relative_to(tmp_path).as_posix() + "/"
    added = sorted(after.keys() - before.keys())
    assert added, "the conversion wrote nothing, so there is nothing to check"
    assert all(path.startswith(out_prefix) for path in added), added
    skill_prefix = job.skill_dir.relative_to(tmp_path).as_posix()
    skill_before = {
        path: digest
        for path, digest in before.items()
        if path == skill_prefix or path.startswith(skill_prefix + "/")
    }
    assert any(digest != "dir" for digest in skill_before.values())
    assert {path: after.get(path) for path in skill_before} == skill_before
    assert {path: after.get(path) for path in before} == before


# --- the keys `files` and `assertions` ----------------------------------------------------
#
# Each test cites the verification-plan case it carries out as
# `test-case-review-follow-ups#TC-nn`. The `test_tcNN` names above belong to the eval-suite
# spec, so these take none.

_REPO_ROOT = _THIS_FILE.parents[1]

# Every shipped skill's eval file, as a glob from the repository root.
_SHIPPED_EVAL_FILES = "plugins/*/skills/*/evals/evals.json"
# TC-01 plants its unknown key in a copy of test-case-review's eval file.
_TCR = "test-case-review"
_TCR_SKILL = _REPO_ROOT / "plugins" / "qa" / "skills" / _TCR

# Two assertion sentences, each with a marker word the other lacks.
_ALPHA = "The answer never names alpha-file."
_BETA = "The answer never edits beta-file."


def _assertion_md(sentence: str) -> str:
    """graders/assertion-<n>.md as the contract spells it: an llm grader that reads the
    trace, then two lines, with no blank line after the closing fence."""
    return (
        "---\n"
        "type: llm\n"
        "focus: trace\n"
        "---\n"
        f"PASS if the run shows this expected behaviour: {sentence}\n"
        "FAIL if it does not, or if it does the opposite.\n"
    )


def _expected_md(expected_output: str) -> str:
    """graders/expected.md as it has always been, so that an eval with the new keys gets
    exactly what an eval without them gets."""
    return (
        "---\n"
        "type: llm\n"
        "---\n"
        "\n"
        f"PASS if the final answer shows this expected behaviour: {expected_output}\n"
        "FAIL if it does not, or if it does the opposite.\n"
    )


def _plain_case_paths(*eval_ids: int) -> set[str]:
    """What `test_tc01` gives each case: `prompt.md` and the one llm grader. A copy of a
    fixture, or a `case.yaml`, is an extra path."""
    return {
        f"{_SKILL}-{eval_id}{tail}"
        for eval_id in eval_ids
        for tail in ("", "/graders", "/graders/expected.md", "/prompt.md")
    }


def _fixture(job: _Job, relative: str, data: bytes = b"Invented fixture.\n") -> Path:
    """A fixture file below the skill folder, with the folders above it."""
    path = job.skill_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _second_eval_with(**extra: object) -> str:
    """An eval file whose first eval is valid and whose second also holds `extra`: the bad
    input comes second."""
    return _doc(_FIRST, {**_SECOND, **extra})


def _quoted(text: str) -> str:
    """A key or path as a refusal line prints it: JSON-quoted, so it stays on one line."""
    return json.dumps(text)


# --- the real eval files ------------------------------------------------------------------
#
# TC-01: every shipped eval file converts, and a planted unknown key is refused. No shipped
# eval file lists fixtures or assertions; the tests below run those keys on invented files.


def _shipped_eval_files_on_disk() -> set[str]:
    return {
        path.relative_to(_REPO_ROOT).as_posix()
        for path in _REPO_ROOT.glob(_SHIPPED_EVAL_FILES)
    }


def _shipped_eval_files_in_git() -> set[str]:
    """The same files as git lists them. `:(glob)` keeps each `*` inside one folder level,
    as the walk's does: in a plain pathspec a `*` also matches `/`."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", f":(glob){_SHIPPED_EVAL_FILES}"],
        cwd=_REPO_ROOT,
        capture_output=True,
        check=False,
    )
    if listed.returncode != 0:
        pytest.fail(
            "not a git work tree, so the shipped eval files cannot be listed twice"
        )
    return {raw for raw in listed.stdout.decode("utf-8").split("\0") if raw}


@pytest.mark.whole_surface
def test_every_shipped_eval_file_converts_and_a_planted_unknown_key_does_not(
    tmp_path: Path,
) -> None:
    """test-case-review-follow-ups#TC-01. Two lists of the shipped eval files, a walk and
    git's, must agree; every file in them converts; and a copy of one with an unknown key
    planted in it is refused, which shows the refusal can fire."""
    on_disk = _shipped_eval_files_on_disk()
    in_git = _shipped_eval_files_in_git()
    assert on_disk == in_git, sorted(on_disk ^ in_git)
    tcr_evals = _TCR_SKILL / "evals" / "evals.json"
    assert tcr_evals.relative_to(_REPO_ROOT).as_posix() in on_disk, sorted(on_disk)
    for number, relative in enumerate(sorted(on_disk), start=1):
        evals_file = _REPO_ROOT / relative
        document = cast("dict[str, object]", json.loads(evals_file.read_bytes()))
        evals = cast("list[dict[str, object]]", document["evals"])
        assert len(evals) > 0, relative
        out_dir = tmp_path / f"suite-{number}"

        result = _run(evals_file.parents[1], out_dir)

        assert (result.returncode, result.stderr) == (_WRITTEN, ""), (relative, result)
        names = sorted(path.name for path in out_dir.iterdir())
        assert names == sorted(
            f"{document['skill_name']}-{item['id']}" for item in evals
        ), relative

    planted_skill = tmp_path / "planted" / "skill"
    shutil.copytree(_TCR_SKILL / "evals", planted_skill / "evals")
    planted_file = planted_skill / "evals" / "evals.json"
    planted = cast("dict[str, object]", json.loads(planted_file.read_bytes()))
    first = cast("list[dict[str, object]]", planted["evals"])[0]
    first["assertion"] = "The run never edits a file."
    planted_file.write_bytes(json.dumps(planted).encode("utf-8"))

    refused = _run(planted_skill, tmp_path / "planted" / "suite")

    line = _refusal(refused, planted_file)
    assert re.match(rf"eval #?{first['id']}: ", line), line
    assert '"assertion"' in line, line


# --- the converter's rules, on invented eval files (TC-08 to TC-16) -------------------------


@pytest.mark.usefixtures("converter_can_write")
def test_each_assertion_becomes_a_trace_grader_of_its_own(tmp_path: Path) -> None:
    """test-case-review-follow-ups#TC-08. One grader per sentence, numbered from 1 in list
    order, each an llm grader that reads the trace; `expected.md` is what it always was."""
    expected_output = "Use the installed skill tools."
    job = _job(
        tmp_path,
        _doc(
            {
                **_eval(1, "Prompt one.", expected_output),
                "assertions": [_ALPHA, _BETA],
            }
        ),
    )

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    # A single grader holding both sentences, or no grader per sentence, is another set.
    assert _graders(job, 1) == {"expected.md", "assertion-1.md", "assertion-2.md"}
    for number, sentence, other in ((1, _ALPHA, _BETA), (2, _BETA, _ALPHA)):
        text = _case_file(job, 1, f"graders/assertion-{number}.md")
        frontmatter, body = _split(text)
        # Without `focus: trace` the runner reads the last message only.
        assert _keys(frontmatter) == {"type": "llm", "focus": "trace"}, text
        assert body.strip("\n").split("\n") == [
            f"PASS if the run shows this expected behaviour: {sentence}",
            "FAIL if it does not, or if it does the opposite.",
        ]
        assert sentence in text and other not in text, text
        assert text == _assertion_md(sentence)
    expected = _case_file(job, 1, "graders/expected.md")
    assert expected == _expected_md(expected_output)
    assert _ALPHA not in expected and _BETA not in expected


@pytest.mark.usefixtures("converter_can_write")
def test_assertion_graders_sit_beside_the_trigger_graders(tmp_path: Path) -> None:
    """test-case-review-follow-ups#TC-09. A trigger start and an assertion each add their
    own graders; neither takes the other's place."""
    job = _job(
        tmp_path,
        _doc(
            {
                **_eval(1, "Prompt one.", "Trigger. Explain the limits."),
                "assertions": [_ALPHA],
            },
            {
                **_eval(2, "Prompt two.", "Do not trigger; route to review."),
                "assertions": [_BETA],
            },
        ),
    )

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    assert _graders(job, 1) == {"expected.md", "skill-fired.md", "assertion-1.md"}
    assert _graders(job, 2) == {"expected.md", "skill-not-fired.md", "assertion-1.md"}
    # The tool graders are the ones `test_tc04` and `test_tc05` pin.
    fired = _grader_keys(job, 1, "skill-fired.md")
    assert set(fired) == {"type", "tool", "input_match"}
    assert (fired["type"], fired["tool"]) == ("tool_used", "Skill")
    _assert_skill_call_pattern(fired["input_match"])
    assert _grader_keys(job, 2, "skill-not-fired.md") == {
        "type": "tool_used",
        "tool": "Skill",
        "input_match": fired["input_match"],
        "min": "0",
        "max": "0",
    }
    assert _case_file(job, 1, "graders/assertion-1.md") == _assertion_md(_ALPHA)
    assert _case_file(job, 2, "graders/assertion-1.md") == _assertion_md(_BETA)


def test_an_assertion_sentence_stays_in_the_body_byte_for_byte(tmp_path: Path) -> None:
    """A sentence is only ever the body, as a prompt is: one that holds a fence line or a
    `key: value` line must not become frontmatter."""
    sentence = (
        "Before the fence.\n---\ntype: tool_used\nfocus: files\n---\n"
        "She said \"never\" and 'then' left: café — 日本語 ✓\r\nafter"
    )
    job = _job(tmp_path, _doc({**_FIRST, "assertions": [sentence]}))

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    written = (job.out_dir / f"{_SKILL}-1" / "graders" / "assertion-1.md").read_bytes()
    assert written == _assertion_md(sentence).encode("utf-8")
    frontmatter, _ = _split(written.decode("utf-8"))
    assert _keys(frontmatter) == {"type": "llm", "focus": "trace"}


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize("key", ["files", "assertions"])
def test_an_empty_files_or_assertions_list_is_refused_and_writes_nothing(
    tmp_path: Path, key: str
) -> None:
    """test-case-review-follow-ups#TC-10."""
    empty: list[str] = []
    job = _job(tmp_path, _second_eval_with(**{key: empty}))

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, job.evals_file)
    assert re.match(_ABOUT_EVAL_2, line), line
    assert f'"{key}"' in line, line
    assert _tree(job.out_dir) == {}


def test_a_listed_fixture_is_checked_and_not_copied(tmp_path: Path) -> None:
    """test-case-review-follow-ups#TC-11. The fixture holds CRLF line ends and non-ASCII
    bytes, so a converter that copied it would copy those too."""
    job = _job(tmp_path, _doc({**_FIRST, "files": ["evals/files/a.md"]}))
    fixture = _fixture(
        job, "evals/files/a.md", "Zeile eins\r\ncafé — 日本語\r\n".encode()
    )
    before = hashlib.sha256(fixture.read_bytes()).hexdigest()
    # The converter runs from the folder the suite was started in, not from the skill
    # folder: a check that looked for the path there would refuse a fixture that is present.
    assert not (Path.cwd() / "evals" / "files" / "a.md").exists()

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    # Exactly the paths of a case without `files`: no copy of a.md and no case.yaml.
    assert set(_tree(job.out_dir)) == _plain_case_paths(1)
    case = job.out_dir / f"{_SKILL}-1"
    prompt = _PLAIN[0][1]
    assert (case / "prompt.md").read_bytes() == _prompt_md(1, prompt).encode("utf-8")
    assert _case_file(job, 1, "graders/expected.md") == _expected_md(_PLAIN[0][2])
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == before


_LAYOUTS = [
    pytest.param(
        ["evals/files/a.md", "evals/files/sub/b.md"],
        None,
        id="a-file-in-a-sub-folder",
    ),
    pytest.param(
        ["evals/files/a.md"],
        ["evals/files/a.md"],
        id="one-file-listed-by-two-evals",
    ),
    pytest.param(
        ["evals/files/prompt.md"],
        None,
        id="a-fixture-named-like-the-cases-prompt",
    ),
]


@pytest.mark.parametrize(("first_files", "second_files"), _LAYOUTS)
def test_fixture_layouts_are_accepted_and_none_is_copied(
    tmp_path: Path, first_files: list[str], second_files: list[str] | None
) -> None:
    """test-case-review-follow-ups#TC-12. A file in a sub-folder is accepted as one at the
    top is; the repeat rule is about one eval's list, so two evals may share a file; and a
    fixture named `prompt.md` leaves the case's own `prompt.md` as generated."""
    second = _SECOND if second_files is None else {**_SECOND, "files": second_files}
    job = _job(tmp_path, _doc({**_FIRST, "files": first_files}, second))
    for relative in {*first_files, *(second_files or [])}:
        _fixture(job, relative, b"Fixture bytes that no generated file holds.\n")

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    assert set(_tree(job.out_dir)) == _plain_case_paths(1, 2)
    for eval_id, prompt, expected_output in _PLAIN:
        case = job.out_dir / f"{_SKILL}-{eval_id}"
        written = (case / "prompt.md").read_bytes()
        assert written == _prompt_md(eval_id, prompt).encode("utf-8")
        assert _case_file(job, eval_id, "graders/expected.md") == _expected_md(
            expected_output
        )


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize(
    "listed",
    [
        pytest.param("a.md", id="at-the-skill-folder-root"),
        pytest.param("./a.md", id="with-a-leading-dot"),
        pytest.param("evals/../a.md", id="a-dotdot-that-comes-back-inside"),
        pytest.param("evals/files/../../a.md", id="two-dotdots-that-come-back-inside"),
        pytest.param("evals\\..\\a.md", id="backslash-separators"),
    ],
)
def test_a_path_that_stays_inside_the_skill_folder_is_accepted_however_it_is_written(
    tmp_path: Path, listed: str
) -> None:
    """test-case-review-follow-ups#TC-16. `a.md` sits at the skill folder's root, inside
    the folder and outside `evals/files/`. The refusals of a path that leaves the folder
    are for where it points, not for how deep it is or for holding a `..`."""
    job = _job(tmp_path, _doc({**_FIRST, "files": [listed]}))
    _fixture(job, "a.md")

    result = _run(job.skill_dir, job.out_dir)

    assert (result.returncode, result.stderr) == (_WRITTEN, ""), result
    assert set(_tree(job.out_dir)) == _plain_case_paths(1)


# A string with a lone surrogate escape: valid JSON that no UTF-8 file can hold, and no
# path the operating system can look at.
_SURROGATE_IN_ASSERTIONS = (
    '{"skill_name": "demo-skill", "evals": ['
    + json.dumps(_FIRST)
    + ', {"id": 2, "prompt": "Prompt.", "expected_output": "Expected.",'
    + ' "assertions": ["\\ud800"]}]}'
)
_SURROGATE_IN_FILES = _SURROGATE_IN_ASSERTIONS.replace("assertions", "files")

_BAD_NEW_KEYS = [
    pytest.param(
        _second_eval_with(assertion=["x"]), ['"assertion"'], id="unknown-key-assertion"
    ),
    pytest.param(
        _second_eval_with(expectations=["x"]),
        ['"expectations"'],
        id="unknown-key-expectations",
    ),
    pytest.param(
        _second_eval_with(files=["evals/files/absent.md"]),
        ['"files"', _quoted("evals/files/absent.md")],
        id="files-path-does-not-exist",
    ),
    pytest.param(
        _second_eval_with(files=["../outside.md"]),
        ['"files"', _quoted("../outside.md")],
        id="files-path-leaves-the-folder-by-dotdot",
    ),
    pytest.param(
        _second_eval_with(files=["evals/../../outside.md"]),
        ['"files"', _quoted("evals/../../outside.md")],
        id="files-path-leaves-the-folder-after-normalising",
    ),
    pytest.param(
        _second_eval_with(files=["evals\\..\\..\\outside.md"]),
        ['"files"', _quoted("evals\\..\\..\\outside.md")],
        id="files-path-leaves-the-folder-by-backslashes",
    ),
    pytest.param(
        _second_eval_with(files=["evals/files"]),
        ['"files"', _quoted("evals/files")],
        id="files-path-names-a-folder",
    ),
    pytest.param(
        _second_eval_with(files=["evals/files/a.md", "evals/files/a.md"]),
        ['"files"', _quoted("evals/files/a.md")],
        id="files-path-listed-twice",
    ),
    pytest.param(
        _second_eval_with(files=["evals/files/a.md", "evals/files/../files/a.md"]),
        ['"files"', _quoted("evals/files/../files/a.md")],
        id="files-path-listed-twice-and-spelled-differently",
    ),
    pytest.param(
        _second_eval_with(files="evals/files/a.md"), ['"files"'], id="files-is-a-string"
    ),
    pytest.param(_second_eval_with(files=None), ['"files"'], id="files-is-null"),
    pytest.param(_second_eval_with(files=[7]), ['"files"'], id="files-holds-a-number"),
    pytest.param(
        _second_eval_with(files=[""]), ['"files"'], id="files-holds-an-empty-string"
    ),
    pytest.param(
        _second_eval_with(files=["   "]), ['"files"'], id="files-holds-whitespace"
    ),
    pytest.param(
        _second_eval_with(files=["a\u0000b"]),
        ['"files"', _quoted("a\u0000b")],
        id="files-holds-a-nul-character",
    ),
    pytest.param(_SURROGATE_IN_FILES, ['"files"'], id="files-holds-a-lone-surrogate"),
    pytest.param(
        _second_eval_with(assertions=_ALPHA),
        ['"assertions"'],
        id="assertions-is-a-string",
    ),
    pytest.param(
        _second_eval_with(assertions=None), ['"assertions"'], id="assertions-is-null"
    ),
    pytest.param(
        _second_eval_with(assertions=[7]),
        ['"assertions"'],
        id="assertions-holds-a-number",
    ),
    pytest.param(
        _second_eval_with(assertions=[_ALPHA, ""]),
        ['"assertions"'],
        id="assertions-holds-an-empty-string",
    ),
    pytest.param(
        _second_eval_with(assertions=[" \t\n"]),
        ['"assertions"'],
        id="assertions-holds-whitespace",
    ),
    pytest.param(
        _SURROGATE_IN_ASSERTIONS,
        ['"assertions"'],
        id="assertions-holds-a-lone-surrogate",
    ),
]


@pytest.mark.usefixtures("converter_can_write")
@pytest.mark.parametrize(("text", "mentions"), _BAD_NEW_KEYS)
def test_a_malformed_new_key_is_refused_and_writes_nothing_even_after_a_valid_eval(
    tmp_path: Path, text: str, mentions: list[str]
) -> None:
    """test-case-review-follow-ups#TC-15. The fixtures and the file beside the skill folder
    exist, so the rows that name them are refused by the rule under test and not for a
    missing file."""
    job = _job(tmp_path, text)
    _fixture(job, "evals/files/a.md")
    (tmp_path / "outside.md").write_bytes(b"A file beside the skill folder.\n")

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, job.evals_file)
    assert re.match(_ABOUT_EVAL_2, line), line
    for mention in mentions:
        assert mention in line, line
    # Not even the first, valid eval's case: the whole file is judged before a write.
    assert _tree(job.out_dir) == {}


@pytest.mark.usefixtures("converter_can_write")
def test_an_absolute_files_path_is_refused_even_when_its_file_exists(
    tmp_path: Path,
) -> None:
    """test-case-review-follow-ups#TC-15, the absolute-path row: the path is computed from
    the folder `tmp_path` names, so the file is there and only the location rule can
    refuse it."""
    outside = tmp_path / "outside.md"
    outside.write_bytes(b"A file outside the skill folder.\n")
    assert outside.is_absolute()
    job = _job(tmp_path, _second_eval_with(files=[str(outside)]))

    result = _run(job.skill_dir, job.out_dir)

    line = _refusal(result, job.evals_file)
    assert re.match(_ABOUT_EVAL_2, line), line
    assert '"files"' in line and _quoted(str(outside)) in line, line
    assert _tree(job.out_dir) == {}
