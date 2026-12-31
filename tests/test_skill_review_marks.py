"""Each row of the skill review's checklist marked `**audit**` is one that `audit-skills` reads.

The checklist said that a command does the mechanical rows and marked none, so a reviewer could
not tell which rows still had to be read, and a check added to the command had no row. `_ROWS`
joins the two sides: the opening words of a marked row, a planted fault of its kind, and words of
the finding that the command then prints. A row that stands for several findings has one entry with
a fault of its own for each, so a check that stops working fails here even while its neighbour on
the row still works. A mark without a check fails too, and so does a check without a row: every
`AuditFinding` that `checks.py` builds is named by an entry, or in `_NO_ROW` with the reason why a
reviewer has nothing to tick for it.
"""

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from lemmi_ai_kit import checks

_ROOT = Path(__file__).resolve().parent.parent
_CHECKLIST = (
    _ROOT
    / "plugins/skill-authoring/skills/skill-reviewer/references/review-checklist.md"
)
_MARKED = re.compile(r"^\s*- \[ \] \*\*audit\*\* (.+)$", re.MULTILINE | re.IGNORECASE)
_PAGE = """---
name: {name}
description: Checks a label. Use when the user says "check the label".
{header}metadata:
  type: {kind}
---

# Label check

{body}
"""


@dataclass(frozen=True)
class _Row:
    """A marked row by its opening words, a fault it names, and what the command says of that.
    `files` are further files of the project's skills folder, by their path below it."""

    opens: str
    says: str
    folder: str = "label-check"
    file: str = "SKILL.md"
    name: str = ""
    header: str = ""
    kind: str = "task"
    body: str = "1. Read the label."
    page: str = ""
    listed: tuple[str, ...] = ()
    files: dict[str, str] = field(default_factory=dict[str, str])


_CHARSET = "violates the spec charset or length rules"
_LINK = "Each link leads to"
_NO_TYPE = "---\nname: {}\ndescription: Checks a label.\n---\n"
_ROWS: tuple[_Row, ...] = (
    _Row("File is named exactly", "SKILL.md missing (the name is", file="skill.md.txt"),
    _Row("It lies directly in", "a folder of skills, not a skill", file="in/SKILL.md"),
    _Row("Folder name: lowercase", _CHARSET, folder="Label_Check"),
    _Row("Name does not start", _CHARSET, name="label-check-"),
    _Row("Name does not contain", _CHARSET, name="label--check"),
    _Row("`name` field matches", "does not match the directory name", name="label"),
    _Row("`name` field is 1-64", _CHARSET, name="l" * 65),
    _Row("YAML frontmatter has", "frontmatter unparseable", page="# Label check\n"),
    _Row(
        "`description` field exists",
        "description missing",
        page="---\nname: label-check\nmetadata:\n  type: task\n---\n",
    ),
    _Row(
        "`description` field exists",
        "(spec max)",
        page=f"---\nname: label-check\ndescription: {'label ' * 200}\n---\n",
    ),
    _Row("`metadata.type` is one of", "is off-vocabulary", kind="helper"),
    _Row(
        "`metadata.type` is one of",
        "metadata.type missing",
        page=_NO_TYPE.format("label-check"),
    ),
    _Row(
        "`metadata.type` is one of",
        "no skill has a type",
        page=_NO_TYPE.format("label-check"),
        listed=("label-check", "label-print"),
        files={"label-print/SKILL.md": _NO_TYPE.format("label-print")},
    ),
    _Row("No `README.md` in", "README.md in the skill directory", file="README.md"),
    _Row(
        "`description` + `when_to_use`",
        "listing cap",
        header=f"when_to_use: {'label ' * 300}\n",
    ),
    _Row(
        "Both flags are NEVER",
        "unreachable by anyone",
        header="disable-model-invocation: true\nuser-invocable: false\n",
    ),
    _Row("SKILL.md is 500 lines", "-line cap", body="Read the label.\n" * 501),
    _Row(_LINK, "links to a missing file", body="Open [the rows](references/rows.md)."),
    _Row(
        _LINK,
        "lead to a missing file",
        files={"label-check/references/rows.md": "Open [more](more.md)."},
    ),
    _Row(
        _LINK,
        "name a heading that is not on the page",
        files={
            "label-check/references/rows.md": "Open [more](more.md#colours).",
            "label-check/references/more.md": "# Sizes\n",
        },
    ),
    _Row(
        _LINK,
        "name a heading that could not be judged",
        files={
            "label-check/references/rows.md": "Open [more](more.md#colours).",
            "label-check/references/more.md": "<!-- a comment left open\n# Sizes\n",
        },
    ),
    _Row(_LINK, "in backticks name no file", body="Open `references/rows.md`."),
    _Row(
        "No path of one machine",
        "hardcoded absolute path shape",
        body="Read `D:/labels/list.csv`.",
    ),
    _Row(
        "No path of one machine",
        "path-shaped line(s) not counted",
        body="Redact `D:/labels/list.csv` in the answer.",
    ),
    _Row("The skill stands in", "on disk but NOT listed in", listed=("label-print",)),
    _Row(
        "The skill stands in",
        "(ghost listing)",
        listed=("label-check", "label-print"),
    ),
    _Row("No name of a kit skill", "name with a kit skill", folder="plan-critic"),
)

# A finding that asks a reviewer for no tick, by words of its message, and why.
_NO_ROW: dict[str, str] = {
    "no skills directory, so there is nothing": "nothing was read",
    "left out, as asked": "the caller's own choice",
    "lines by wc -l,  characters": "the size of each skill, no fault",
    "at the project root, so registration": "the listing could not be read",
    "the plugin catalog could not be read": "the listing could not be read whole",
    "so whether they are installed is unchecked": "the listing could not be read whole",
    "the kit's skill catalog could not be read": "the names could not be compared",
    "skills; description+when_to_use total": "the size of all listings, no fault",
    "No list item in lines": "the listing could not be read whole",
}


def _audit(root: Path, row: _Row) -> list[str]:
    """Plants `row`'s fault in a project with one skill and returns what the command says."""
    skill = root / "skills" / row.folder
    page = row.page or _PAGE.format(
        name=row.name or row.folder, header=row.header, kind=row.kind, body=row.body
    )
    file = skill / row.file
    file.parent.mkdir(parents=True)
    file.write_text(page, encoding="utf-8")
    if row.file == "README.md":
        (skill / "SKILL.md").write_text(page, encoding="utf-8")
    for place, content in row.files.items():
        extra = root / "skills" / place
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_text(content, encoding="utf-8")
    listed = "".join(f"- {name}\n" for name in row.listed or (row.folder,))
    index = root / "CLAUDE.md"
    index.write_text(f"## Skills\n\n{listed}", encoding="utf-8")
    found = checks.audit_skills(root / "skills", index, frozenset())
    return [finding.message for finding in found]


def _built_findings() -> list[str]:
    """The fixed words of each finding that `checks.py` builds. A message that is put together
    before the call counts by the words of each value that its variables can take, and one whose
    words are not found counts as no words at all, which no entry names."""
    tree = ast.parse(Path(checks.__file__).read_text(encoding="utf-8"))
    found: list[str] = []
    for function in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
        for call in ast.walk(function):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "AuditFinding"
            ):
                continue
            words = _words(call.args[2])
            if re.search(r"[a-z]{4}", words):
                found.append(words)
                continue
            names = {n.id for n in ast.walk(call.args[2]) if isinstance(n, ast.Name)}
            texts = (ast.Constant, ast.JoinedStr)
            given = _values(function, names)
            values = [_words(value) for value in given if isinstance(value, texts)]
            found += [v for v in values if re.search(r"[a-z]{4}", v)] or [""]
    return found


def _values(function: ast.FunctionDef, names: set[str]) -> list[ast.AST]:
    """What `function` gives the variables `names`: by `=`, or as a place in the rows of a loop."""
    found: list[ast.AST] = []
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
                found.append(node.value)
        elif (
            isinstance(node, ast.For | ast.comprehension)
            and isinstance(node.target, ast.Tuple)
            and isinstance(node.iter, ast.Tuple)
        ):
            for place, target in enumerate(node.target.elts):
                if isinstance(target, ast.Name) and target.id in names:
                    rows = [r for r in node.iter.elts if isinstance(r, ast.Tuple)]
                    found += [row.elts[place] for row in rows]
    return found


def _words(node: ast.AST) -> str:
    return "".join(
        part.value
        for part in ast.walk(node)
        if isinstance(part, ast.Constant) and isinstance(part.value, str)
    )


def test_the_marked_rows_are_those_with_a_check() -> None:
    marked = _MARKED.findall(_CHECKLIST.read_text(encoding="utf-8"))
    rows = {row.opens for row in _ROWS}
    assert len(marked) == len(rows), marked
    for text, opens in zip(sorted(marked), sorted(rows), strict=True):
        assert text.startswith(opens)


@pytest.mark.parametrize("row", _ROWS, ids=lambda row: f"{row.opens}: {row.says}")
def test_the_command_finds_the_fault_that_a_marked_row_names(
    row: _Row, tmp_path: Path
) -> None:
    said = _audit(tmp_path / "planted", row)
    assert any(row.says in message for message in said), said
    # The control: a sound skill does not draw the finding.
    sound = _audit(tmp_path / "sound", _Row("", ""))
    assert not [message for message in sound if row.says in message]


def test_each_check_of_the_command_has_a_row() -> None:
    known = [*(row.says for row in _ROWS), *_NO_ROW]
    built = _built_findings()
    assert [text for text in built if not any(words in text for words in known)] == []
    assert [words for words in known if not any(words in text for text in built)] == []
