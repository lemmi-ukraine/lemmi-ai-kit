#!/usr/bin/env python3
"""Print the post-task review's mechanical checks in one run, so the judgment steps start from facts.

WHY THIS EXISTS
---------------
The review's mechanical half was a list of commands a session had to remember at the end of a long
task, which is when context is scarcest: the dependents grep (Step 0), the diff stat against the
plan's file list, the line-ending check, the lint and format scope (Step 6) and the documentation
lookup (Step 7b). Under that pressure the review was skipped or shrunk, and the commands that did run
had known blind spots: plain `git grep` and `git diff HEAD` cannot see a file the task created,
`--stat` rescales its bars and abbreviates paths, and a zero printed without a count of what was
searched reads as clean. This script runs the commands in the forms the skill's references prescribe,
prints a denominator beside every zero, and ends each section with what it did not check. It prints
facts for the review to read. It judges nothing and edits nothing.

USAGE (from anywhere inside the repository)
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/review_core.py" [--base REF] [--tip REF] [--plan FILE]
        [--symbol NAME ...] [--roots PATH ...] [--matrix FILE] [--max-symbols N] [--tests PATH ...]
        [--assertion TOKEN ...] [--max-rows N]

    --base REF       compare the working tree with REF. Without it the base is the commit where HEAD left the
                     default branch of `origin`, so that committed and uncommitted work are read together, or
                     HEAD where that commit is not known: the first line says which. Give it when the branch
                     stands on another one, such as `dev`, or holds earlier tasks, and when the default
                     branch holds the work already
    --tip REF        review the change from the base to this commit or tree and nothing of the working
                     tree: a range of commits (`--base A --tip B`), or a tree id that `git write-tree`
                     printed for a private index or an export (base: HEAD). For a commit the change
                     starts where it and the base parted. The files are read from a temporary copy that
                     goes at the end; the repository is only read. One line counts the uncommitted
                     paths of the folder that were left out, one names each reviewed file that was
                     edited since. Ignored files are in no commit: a plan cannot cover one here, and
                     its paths are written relative to the root
    --plan FILE      the plan's file list, one path per line, absolute or relative to the
                     repository's root: a trailing `/` covers a directory, `#` starts a comment.
                     A line is read for each path in backticks that is there, one it only mentions
                     too, and for the first one also when it is not. Without backticks it is read
                     for the path it starts with after a bullet, a number (`1.`) or a checkbox
                     (`[x]`), and for the list that goes on from it (`a.py, b.py and c.py`). In a
                     table row, each cell is read so. The text around a path is ignored, and so is,
                     without backticks, a path further on in a sentence, in bold of its own or
                     behind an arrow, a `&` or a `/`. No path is read in a line that begins with `#`.
                     A name that nothing on disk or in git has is a path when its first folder is
                     there, when it ends like `.py` or in a `/`, when it is one such as Makefile, or
                     when it is typed `./NAME`. A folder in a list, in a table or in backticks behind the
                     first is written `src/`. What is a path by its form alone counts as a file that
                     is not there yet, also when it means one that is: a list without spaces
                     (`src/a.py,src/b.py`, `{a,b}.py`), a path with a mark at it (`src/a.py(new)`,
                     `@a.py`, `src/a.py::test_x`, `src/a.py#L3`), a name without its folder (`a.py`), a
                     pattern in another letter case (`*.PY`) or a name from the code (`Reader.load`).
                     The file that is meant is not reviewed then, and a plan of such names alone
                     passes: look for them under "in plan, not changed". A line with no path covers
                     nothing, and one output line counts those lines and shows the first ones.
                     A line is about its first path and the list that goes on from it. One that it
                     names further on (modify `src/a.py`, not `src/b.py`) is reviewed too, but it is
                     no sign that the plan's work was done. A file that the plan forbids is no such
                     sign either: a plan that covers no other change exits 2, and one output line
                     names each such file, also when another line plans it or only a folder above it
                     is forbidden. One form alone forbids: a label of its own (`Files NOT to modify:`,
                     `Do not touch:`), with the paths right behind it, else with the items directly
                     below it that begin with a path. The items are of one kind (`-`, `1.`, `- [ ]`,
                     table rows, lines without a bullet), none further left than the label. Blank
                     lines can stand between bullets, an item's reason can go on below it, further
                     right, and a line that is only a comment (`<!-- -->`) can stand between the label
                     and its list. The label needs no colon as a heading, or where a line without a
                     bullet or a table's cell holds no more; in a table's first row it forbids its
                     column.
                     `# Do not touch` with one `#` is read as a comment, `# Files NOT to modify` as a
                     heading. Any other wording decides nothing: a remark (`src/b.py` (read only)), a
                     sentence, a path with a word right behind it (`src/b.py` stays), words where the
                     paths should stand, an `except` or a `but`, a label for files, folders, paths,
                     modules or code that ends with such words (`Existing files NOT to modify:`). The
                     file counts as if the words were not there, and so does one that stands behind
                     such a list. A NOTE names it with the plan's line to check, unless a line without
                     such words plans the same path; words about a folder (`src/`) are told for each
                     changed file in it.
                     A heading, `Files to modify:` and, on a line without a bullet, the plan's next
                     field (`Files:`, `Tests:`, `Changes:`, `Steps:`, `Tasks:`) end the list, and no
                     NOTE tells of what stands behind them, so put no such line into the list. `none`
                     or a dash behind the label opens no list.
                     A readable plan limits every section to the changed paths it covers, plus the
                     git-ignored files it covers (listed as `!` and read as new files); every other
                     changed path is printed as one count, so another session's work in a shared
                     checkout is not listed
    --symbol NAME    add a name to the dependents search (a flag, a key, a message: anything the
                     definition patterns cannot derive); repeatable, matched as a fixed string in every
                     file, and the way to list the readers of a name the diff adds, or of one that you are
                     about to change, while nothing differs yet
    --roots PATH     limit the dependents search to these paths (default: the whole repository);
                     it narrows where names are searched, not which are derived (a plan limits those).
                     Git takes a `..` out by the text. Where a link before it leads elsewhere on
                     disk, a NOT CHECKED line says so
    --matrix FILE    the project's own code-to-docs matrix (markdown tables); default: the sample
    --max-symbols N  search at most N names (default 150): the --symbol names first, then the
                     derived ones by name, those that a keyword opens before the others, then those that
                     only test files give, and those that only a file git shows as binary gives last; the
                     rest are printed as NOT CHECKED, but names of test files alone are a plain count
    --max-files N    list at most N readers outside the diff per name (default 15); the rest are
                     counted as NOT CHECKED, so a long list is never silently cut
                     (a name whose body or value alone changed skips --max-symbols; past N its rest is a plain
                     count. A member that no keyword opens is often a common word: past N its readers are a
                     count alone, and --symbol NAME with a higher N lists them)
    --tests PATH     replace the printed rule for test paths with the project's own entries, written
                     as in --plan (a trailing `/` covers a directory, `*?[` makes a pattern); a
                     project directory such as MyApp.Tests/ is a test path only this way
    --assertion TOKEN  also count a line that holds this fixed string as an assertion; repeatable.
                     The built-in tokens are case-sensitive: a capitalised form such as C#'s
                     Assert.Equal( needs `--assertion Assert.`
    --max-rows N     list at most N removed or changed assertion rows, at most N added marks that
                     switch a test off and at most N added comments that silence a check (default
                     40); the rest are counted as NOT CHECKED

OUTPUT: a header, seven numbered sections (changed files, diff stat, dependents, line endings, lint
and format scope, documentation matrix, test changes), then one summary line. With nothing to
compare and no --symbol it stops behind section 1. Each section ends
with the limit of its own instrument. Section 3 reads a signature from the line that opens its
parentheses, so a parameter changed on a continuation line still labels its definition
"signature changed". Section 4 also counts the letter pairs that a wrong encoding leaves in a
changed file (`U+00C3 U+00A9` for an accented e), a report that sets no exit code. Section 7 also names
each test that a changed test file lost and each comment by which the change newly silences a linter, a
type checker or a scanner; where there is none it prints no line. In a name, a line
of a file or a message, a character that a terminal acts on is printed as its escape (`\\x1b`,
`\\n`), so that each name stays on its line. Of the options, --plan alone reads a name back in that
form.

The repository read is that of the folder the script is started in. Git's variables that name another
one, or another index (GIT_DIR and GIT_INDEX_FILE, as a git hook sets them), are not used, and the
first line says so when GIT_DIR is set.

A repository inside this one (a submodule, a clone, a service of a workspace) has its own git, so no
section reads its files. A changed path that is one, and a --plan, --roots or --tests path inside one
(a pattern, or a path with `..` in it, is not looked up), is a NOT CHECKED line that names it. Without
--plan, each one in a git-ignored folder, or directly inside such a folder, is named too, changed or
not: NOT CHECKED when nothing differs here, a NOTE when something does. Run this script in each one the
task changed.

EXIT CODES
    0  every section ran; what it found is printed for the review to judge
    2  something could not be measured (a NOT CHECKED line says what): not a git work tree, an
       unresolvable base, nothing to compare (but with --symbol), an unreadable plan or matrix, a plan
       that covers none of the changed paths,
       or only those it forbids or mentions (unless it holds a path relative to the root and none of its
       paths names a tracked file: they are git-ignored or not there yet; a line that names no path is
       no such path, and neither is one the plan forbids), a plan whose
       git-ignored files could not be listed, a plan path in another spelling than git's (in another
       letter case on a disk that ignores case, or through a link) where a change was missed or
       cannot be told (where nothing changed, a NOTE names git's spelling), a plan none of whose
       changes was read and a path of which a link leads out of the repository, a plan path behind
       links that lead to each other, no command in a Commands section (one in plain words, with no
       code block, passes unless it names a tool this script knows), a changed test file that git
       printed no hunk for, more names or rows than a cap allows, a --roots entry under which git
       lists no file on disk, that lies outside the repository or whose `..` a link leads elsewhere, a
       --tests entry that matches no such file and no changed path, a changed file or a folder this
       account may not open, or a repository inside this one that no section read (above). A blank
       --roots, --tests or --symbol is refused, exit 2 too, and so is any option given twice but --symbol
       and --assertion: argparse would keep the last one and drop the first unsaid.
       Cannot-measure is never a pass, so gate on `!= 0`.
"""

from __future__ import annotations

import argparse
import ast
import errno
import fnmatch
import glob
import ntpath
import os
import posixpath
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata
import warnings
from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Iterator
from itertools import islice
from pathlib import Path
from typing import NamedTuple, NoReturn

_SECTIONS = 7

# Definition syntax is read only in files with one of these extensions, so a markdown line that
# happens to start with "type" or "class" does not become a symbol.
_CODE_EXTENSIONS = frozenset(
    {
        ".py",
        ".pyi",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".cs",
    }
    | {".rb", ".php", ".swift"}
)
_MODIFIERS = r"(?:(?:export|default|async|public|private|protected|static|final|abstract|pub|unsafe)\s+|pub\([^)]*\)\s+)*"
_DEFINITION = re.compile(
    rf"^\s*{_MODIFIERS}(?:def|class|function|func|fn|struct|enum|trait|interface|type)\s+"
    r"(?:\([^)]*\)\s*)?([^\W\d]\w*)"
)


class _Defined(NamedTuple):
    """The definition that a line opens."""

    name: str
    end: int  # the column after the name
    function: bool  # it takes parameters: what is defined inside it counts for it
    keyword: bool  # a keyword opens it, not a modifier or its form alone


class _Grammar(NamedTuple):
    """How a language opens the members that no keyword opens. `opens` holds the modifiers that only a
    member starts with, `beside` those that a local value or a type can start with too. `types`
    finds the keywords of a type or a function, joined ones as one, and the name behind them, `marks`
    what stands before the modifiers: attributes, annotations, decorators. The words of `never` stand
    where a name does and are none."""

    opens: frozenset[str]
    beside: frozenset[str]
    types: re.Pattern[str]
    marks: re.Pattern[str]
    never: frozenset[str]


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


_NAME = r"(?:[^\W\d]|\$)[\w$]*"
_SCRIPT = _Grammar(
    _words(
        "public private protected static readonly abstract override declare accessor"
    ),
    _words("export default async get set"),
    re.compile(
        rf"(?:(?:class|interface|(?:const\s+)?enum|type|namespace|function)\s+|function\s*\*\s*)({_NAME})"
    ),
    re.compile(r"@[\w.]+(?:\([^()]*\))?\s*"),
    _words("constructor function global extends"),
)
_CSHARP = _Grammar(
    _words(
        "public private protected internal static readonly virtual override abstract sealed partial "
        "extern volatile required event"
    ),
    frozenset(),
    re.compile(
        rf"(?:class|struct|interface|enum|record(?:\s+(?:class|struct))?)\s+({_NAME})"
    ),
    re.compile(r"\[[^\]]*\]\s*"),
    _words("get set init this"),
)
_JAVA = _Grammar(
    _words(
        "public private protected static abstract synchronized native transient volatile default"
    ),
    _words("final strictfp sealed non-sealed"),
    re.compile(rf"(?:class|interface|enum|record|@interface)\s+({_NAME})"),
    re.compile(r"@(?!interface\b)[\w.]+(?:\([^()]*\))?\s*"),
    frozenset(),
)
_KOTLIN = _Grammar(
    _words("public private protected internal open override abstract lateinit const"),
    _words(
        "final sealed data enum inner value annotation companion suspend inline tailrec operator infix "
        "external expect actual"
    ),
    re.compile(rf"(?:class|interface|object|typealias|fun\s+interface)\s+({_NAME})"),
    re.compile(r"@(?:\w+:)?[\w.]+(?:\([^()]*\))?\s*"),
    frozenset(),
)
# The other languages of `_CODE_EXTENSIONS` open each member with a keyword of `_DEFINITION`.
_GRAMMARS: dict[str, _Grammar] = {
    **dict.fromkeys((".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"), _SCRIPT),
    ".cs": _CSHARP,
    ".java": _JAVA,
    ".kt": _KOTLIN,
}
# Words that open a statement and stand before a `(` as a method's name does.
_NO_NAME = _words("if for while switch catch with return")
_MODIFIER = re.compile(r"([a-z-]+)\s+")
_TOKEN = re.compile(rf"{_NAME}|=>|->|\S")
_KOTLIN_VALUE = re.compile(
    rf"(?:val|var)\s+(?:<[^=:({{]*>\s*)?(?:[\w<>?, ]*\.)?({_NAME})"
)
_METHOD = re.compile(rf"\*?\s*#?({_NAME})\s*(?:<[^()]*>)?\s*(?=\()")
_VALUE = re.compile(rf"(?:(?:const|let|var)\s+)?({_NAME})\s*(?=[:=])")
_GIVES = re.compile(r"(?<![=!<>])=(?![=>])")
_FUNCTION = re.compile(
    rf"\s*(?:async\b\s*)?(?:function\b|(?:<[^()]*>\s*)?(?:(?P<open>\()|{_NAME}\s*=>))"
)


def _word_before_sign(
    text: str, at: int, whole_line: bool
) -> tuple[str, int, bool] | None:
    """The word right before the first bracket, sign or colon from `at` on, the column after it, and
    whether that sign is `(`. What stands in `<...>` or `[...]` is part of a type, and so is a `(...)`
    that no word stands before. With `whole_line` the end of the line counts as a sign after two words,
    a type and a name: C# puts the brace on the next line."""
    depth, words, name, end, near = 0, 0, "", 0, False
    for token in _TOKEN.finditer(text, at):
        sign = token[0]
        if depth:
            depth += (sign in ("<", "(", "[")) - (sign in (">", ")", "]"))
        elif sign in ("<", "[") or (sign == "(" and not words):
            depth = 1
        elif sign in ("(", "{", "=", "=>", "->", ";", ":"):
            return (name, end, sign == "(") if near else None
        elif re.match(_NAME, sign):
            if sign == "operator":
                return None
            words, name, end, near = words + 1, sign, token.end(), True
        elif sign not in ("?", "!", "*"):
            near = False
    return (name, end, False) if near and whole_line and words > 1 else None


def _closing(text: str, at: int) -> int:
    """The column at which the parenthesis at `at` closes on this line, or -1."""
    depth = 0
    for found in re.compile(r"[()]").finditer(text, at):
        depth += 1 if found[0] == "(" else -1
        if not depth:
            return found.start()
    return -1


def _script_function(text: str, at: int, before: set[str]) -> tuple[str, int] | None:
    """The name, and the column after it, of a method with no modifier or of a function given to a name,
    in TypeScript or JavaScript. A call looks like a method until its line ends: only a method's
    parentheses are followed by `{`, with a type between them or none."""
    if method := _METHOD.match(text, at):
        close = _closing(text, method.end())
        rest = text[close + 1 :].strip() if close >= 0 else ""
        body = rest == "{" or (rest.startswith(":") and rest.endswith("{"))
        if body or before & {"async", "get", "set"}:
            return method[1], method.end(1)
    given = _VALUE.match(text, at)
    value = _GIVES.search(text, given.end()) if given else None
    head = _FUNCTION.match(text, value.end()) if value else None
    if given and head:
        close = _closing(text, head.start("open")) if head["open"] else -1
        # A `(` that this line leaves open has the parameters below it.
        if close < 0 or re.match(r"\s*(?::.*)?=>", text[close + 1 :]):
            return given[1], given.end(1)
    return None


def _member(text: str, grammar: _Grammar) -> _Defined | None:
    """What a line defines in a language of `_GRAMMARS`: after a keyword of a type or a function, else
    after a modifier that only a member starts with, else, in a script, by its form."""
    at = len(text) - len(text.lstrip())
    while mark := grammar.marks.match(text, at):
        at = mark.end()
    opens, before = False, set[str]()
    typed = grammar.types.match(text, at)
    while not typed and (word := _MODIFIER.match(text, at)):
        if word[1] not in grammar.opens and word[1] not in grammar.beside:
            break
        opens = opens or word[1] in grammar.opens
        before.add(word[1])
        at = word.end()
        typed = grammar.types.match(text, at)
    if typed:
        return _Defined(typed[1], typed.end(1), typed[0].startswith("function"), True)
    if grammar is _KOTLIN:
        if re.compile(r"fun\s").match(text, at):
            found = _word_before_sign(text, at + 3, False)
            return _Defined(*found, True) if found and found[2] else None
        value = _KOTLIN_VALUE.match(text, at) if opens else None
        return _Defined(value[1], value.end(1), False, False) if value else None
    if opens and (found := _word_before_sign(text, at, grammar is _CSHARP)):
        return _Defined(*found, False)
    if grammar is _SCRIPT and (made := _script_function(text, at, before)):
        return _Defined(*made, True, False)
    return None


def _defined(text: str, suffix: str) -> _Defined | None:
    """The definition that a line of a code file opens. `suffix` is the file's, in small letters."""
    grammar = _GRAMMARS.get(suffix)
    found = _member(text, grammar) if grammar else None
    if found is None and (line := _DEFINITION.match(text)):
        function = re.search(r"\b(?:def|fn|func|function) ", line[0]) is not None
        found = _Defined(line[1], line.end(1), function, True)
    if found and grammar and (found.name in _NO_NAME or found.name in grammar.never):
        return None
    return found


# The name, or the list of names (`A, B = 1, 2`), that a line at the left edge gives a value.
_ASSIGNMENT = re.compile(
    rf"^{_MODIFIERS}(?:(?:const|let|var|val)\s+)*((?:[^\W\d]\w*\s*[,=]\s*)*[^\W\d]\w*)\s*(?::[^=]+)?=(?![=>])"
)
_INSIDE = "body or value changed"
_SKIP_RULE = "dunder, test_/Test, under 3 characters"
_SKIPPED = re.compile(r"__\w*(?<=__)|test_\w*|Test\w*|\w{1,2}")
# Both "nothing differs" hints name this way out, since every diff here reads the working tree.
_ELSEWHERE = (
    "(built with a private index, or on a branch not checked out), pass --tip <that commit> "
    "and --base <its parent>"
)

# Tool -> the extensions it checks by default. A tool the commands name but this table lacks reads as
# "no tool", which sends the reviewer to look, not to assume.
_TOOLS: dict[str, frozenset[str]] = {
    "ruff": frozenset({".py", ".pyi"}),
    "black": frozenset({".py", ".pyi"}),
    "flake8": frozenset({".py"}),
    "pylint": frozenset({".py"}),
    "isort": frozenset({".py"}),
    "basedpyright": frozenset({".py", ".pyi"}),
    "pyright": frozenset({".py", ".pyi"}),
    "mypy": frozenset({".py", ".pyi"}),
    "eslint": frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}),
    "prettier": frozenset(
        {".js", ".jsx", ".ts", ".tsx", ".json", ".css", ".html", ".md", ".yaml", ".yml"}
    ),
    "tsc": frozenset({".ts", ".tsx"}),
    "biome": frozenset({".js", ".jsx", ".ts", ".tsx", ".json"}),
    "markdownlint": frozenset({".md"}),
    "shellcheck": frozenset({".sh", ".bash"}),
    "gofmt": frozenset({".go"}),
    "golangci-lint": frozenset({".go"}),
    "rustfmt": frozenset({".rs"}),
    "clippy": frozenset({".rs"}),
    "yamllint": frozenset({".yml", ".yaml"}),
    "taplo": frozenset({".toml"}),
    "rubocop": frozenset({".rb"}),
    "ktlint": frozenset({".kt"}),
}
# A file with no extension whose first line starts a shell (sh, bash, dash, zsh or ksh, by path or
# through env) gets a row of its own and no tool: a linter given `*.sh` never reads it, so crediting
# the `.sh` tools would claim a lint the command may never run. `env -S -u NAME sh` stays `(none)`.
_SHELL_LINE = re.compile(
    rb"#!\s*(?:\S*/)?(?:env\s+(?:-\S+\s+)*(?:[^\s=]+=\S*\s+)*(?:[^\s=]*/)?)?"
    rb"(?:ba|da|z|k)?sh(?:\s|$)"
)
_NO_EXTENSION = "(none)"
_SHELL_ROW = "(none: shell script)"
_SHELL_HINT = (
    "NO TOOL credited: no tool's default extensions match a file with no extension; "
    "check that a shell linter's command lists it"
)

_STYLE_ORDER = ("lf", "crlf", "mixed", "binary", "none", "empty")


def _as_windows_1252(first: int, last: int) -> str:
    """The characters that a program reads these bytes as when it takes UTF-8 for Windows-1252 or
    for Latin-1, which differ from 0x80 to 0x9F, as the inside of a pattern's `[...]`."""
    read = {bytes([byte]).decode("cp1252", "ignore") for byte in range(first, last + 1)}
    return "".join(sorted(read | {chr(byte) for byte in range(first, last + 1)}))


# A character of UTF-8 text that was read as Windows-1252 and written back: the first byte's letter,
# then one to three that only a later byte gives. The first bytes left out open letters of Asia, and
# 0xC9 to 0xCD, 0xD5 and 0xD6 phonetic signs, combining marks and Armenian. Their own letters end words
# of right text: a sharp s before a German closing quotation mark, an accented e before an ellipsis and
# a quotation mark, a capital E, I or O with an accent before a no-break space or a dash.
_LATER = f"[{_as_windows_1252(0x80, 0xBF)}]"
_WRONG_ENCODING_RE = re.compile(
    f"[\u00c2-\u00c8\u00ce-\u00d4\u00d7-\u00db]{_LATER}|[\u00e2\u00ef]{_LATER}{{2}}|\u00f0{_LATER}{{3}}"
)

# A test path has a directory named test, tests or __tests__ (any case) or a file name matching one
# of these; --tests replaces the rule with the project's own entries.
_TEST_DIRS = ("test", "tests", "__tests__")
_SCRIPT_EXTENSIONS = ("js", "jsx", "mjs", "cjs", "ts", "tsx")
_TEST_NAMES = (
    "test_*.py",
    "*_test.py",
    "*_test.go",
    "*_test.rb",
    "*_spec.rb",
    *(f"*.{kind}.{ext}" for kind in ("test", "spec") for ext in _SCRIPT_EXTENSIONS),
    "*Test.java",
    "*Tests.java",
    "*Test.kt",
    "*Tests.kt",
    "*Test.cs",
    "*Tests.cs",
)
_TEST_RULE = (
    f"a directory named {', '.join(_TEST_DIRS[:-1])} or {_TEST_DIRS[-1]}, "
    f"or a file named {', '.join(_TEST_NAMES)}"
)

# A line is an assertion when it holds one of these tokens (or a --assertion token) and is not a
# comment. The token floor sees an assertion by its first line only.
_ASSERTION = re.compile(
    r"\bassert\w*|\bexpect\w*|\bshould\b|\.to[A-Z]\w*\(|\bt\.(?:Error|Fatal|Fail)\w*|\braises\b"
)
# Cut from an assertion line before it is asked again: a name only given a value or passed on
# (`expected = 1`), and what stands before a helper's name (`_assert_rows(`).
_NAME_ONLY = re.compile(
    r"\b\w*_(?=(?:assert|expect)\w*\()|\bassert\w*\b(?=\s*(?:=[^=]|[,)\]]|$))|\bexpect\w*\b(?!\s*[({<.]|\s+do\b)"
)
_COMMENT_STARTS = ("#", "//", "/*", "*")
# A mark that skips a test, expects it to fail, or runs it alone, in the forms that the usual runners
# have. `#[ignore]` is Rust's and no comment.
_OFF_MARK = re.compile(
    r"\bmark\.(?:skip(?:if)?|xfail)\b|\bpytest\.(?:skip|xfail|importorskip)\("
    r"|@(?:unittest\.)?(?:skip(?:If|Unless)?|expectedFailure)\b|\.skipTest\(|\bSkipTest\b"
    r"|\b(?:it|test|describe|context|suite)(?:\.\w+)*"
    r"\.(?:skip|skipIf|runIf|todo|fixme|fails|failing|only)\b"
    r"|(?<![\w.])(?:x(?:it|test|describe)|(?<!def )f(?:it|describe))\(|\bthis\.skip\(\)|\bt\.Skip(?:f|Now)?\("
    r"|@(?:Disabled|Ignore)\b|\[Ignore\b|\bSkip\s*=(?!=)|#\[ignore\b"
    r"|\{[^{}]*\b(?:(?:skip|only|todo|fails)\s*:\s*true\b|skip\s*:\s*[\"'`])|\bt\.(?:skip|todo)\(|\bAssert\.Skip\w*\("
)
# Ruby has them as bare words, which are names in other languages.
_RUBY_OFF_MARK = re.compile(
    r"(?:skip|pending)(?:\(|\s+(?![\s=.,:)]|[-+*/%]?=)|$)|x(?:it|describe|context|specify)[\s(]+[\"']"
)
# What opens a test: a function by its name, a call by its first argument, or, behind or below an attribute
# that says so, any function.
_TEST_NAME = re.compile(
    rf"\s*{_MODIFIERS}(?:def|func|function|fun)\s+(?:\([^)]*\)\s*)?(?P<name>[tT]est\w*)"
    r"|\s*(?:it|test|specify|scenario)(?:\.\w+)*\s*(?:\(\s*)?(?P<mark>[\"'`])(?P<text>(?:\\.|(?!(?P=mark)|\\).)+)(?P=mark)"
)
_ESCAPED_QUOTE = re.compile(r"\\(?=[\"'`])")
# The start of an attribute; what its bracket holds can go on below the line.
_ATTRIBUTE = re.compile(r"\s*(?:@[\w.]+|#?(?=\[))")
_TEST_ATTRIBUTE = re.compile(
    r"@(?:Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate)\b"
    r"|[\[,]\s*(?:Fact|Theory|Test|TestCase|TestCaseSource|TestMethod|DataTestMethod)\b(?!\.)|#\[(?:\w+::)?test\b"
)
# A text that no quote closes ends with the line, so that a long one is read once.
_BRACKET_OR_TEXT = re.compile(
    r"\"(?:[^\"\\]|\\.)*(?:\"|\\?$)|'(?:[^'\\]|\\.)*(?:'|\\?$)|[()\[\]{}]"
)
_BEFORE_BRACKET = re.compile(r"(?<![\w`])(\w+|`[^`]+`)\s*(?:<[^()<>]*>)?\(")
# A comment by which a linter, a type checker or a scanner passes over a line or a file.
_MUTE = re.compile(
    r"(?:#|//|/\*)\s*(?:(?:(?:ruff|flake8)[:]\s*)?noqa\b|type[:]\s*ignore\b|pyright[:]\s*ignore\b|mypy[:]\s*ignore-errors\b"
    r"|nosec\b|pylint[:]\s*disable\b|eslint-disable\b|@ts-(?:ignore|expect-error|nocheck)\b|nolint\b|NOSONAR\b"
    r"|rubocop[:]\s*disable\b)|#pragma warning disable\b",
    re.I,
)
_WHOLE_FILE = re.compile(
    r"(?:ruff|flake8)[:]\s*noqa|mypy[:]\s*ignore-errors|@ts-nocheck|eslint-disable(?![-\w])",
    re.I,
)
# What stands behind such a mark, its blanks made single, when that gives no reason: names of rules at most.
_ONLY_RULES = re.compile(
    r"(?:-next-line|-line)?[ :=]*(?:\[[^\]]*\]|[\w@/-]+(?: ?, ?[\w@/-]+)*|[A-Z]+\d+(?:[ ,]+[A-Z]+\d+)*)?(?: ?\*/)?"
)
_TESTS_NAMED = 12
_ROW_KINDS = ("REMOVED", "CHANGED", "MOVED?", "DELETED")
_ROW_LINES = 5
_ROW_WIDTH = 120
_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
# The code files of the whole tree, matched without regard to case as the extension test is.
# `_code_diff` asks git for them only, so that --text (which makes git print hunks for a file an
# attribute marks `-diff`) is never applied to an image or an archive.
_CODE_PATHSPECS = tuple(
    f":(icase)*{extension}" for extension in sorted(_CODE_EXTENSIONS)
)
# Git finds no file under this one. With no pathspec at all it would read the whole tree.
_NO_FILE = ":(exclude)*"
# Python's parser takes about 280 MB of memory for each MB of dense code.
_PARSE_LIMIT_MB = 2
_LONE_RETURN = re.compile(rb"\r(?!\n)")
# How people write a line of a plan. What opens it: a bullet, a number, a checkbox, in any order.
_LINE_START = re.compile(r"^(?:(?:[-*+]|\d+[.)]|\[[ xX]\])\s+)+")
_WORD_GAP = re.compile(r"[,;]?(?:\s|$)")
_QUOTED = re.compile(r"`([^`]+)`")
_WORD_END = re.compile(r"(?:[.:,;]|:\d+(?:-\d+)?)+$")  # `a.py:12-40.`
# What `harmless` makes of a character that a file's name can hold: no NUL, no lone surrogate.
_ESCAPE = re.compile(r"\\(?:[nrt]|x(?!00)[0-9a-f]{2}|u20[26][0-9a-f])")
_LIST_GOES_ON = re.compile(r"\)?\s*(?:\([^()]*\)\s*)?(?:(?:[,;]|and\s)\s*)+")
# Not a name's own first letters: a quotation, and brackets that hold more than its first folder.
_IN_MARKS = re.compile(r"[\"'<]|[(\[](?![(\[]*[^()\[\]/]+[)\]]+/)")
# Files that carry no ending. Any other bare word is a path once it is on disk, or typed `./NAME`.
_BARE_NAMES = frozenset(
    {"Makefile", "Dockerfile", "Jenkinsfile", "Procfile", "LICENSE"}
)
# With one of these a name in backticks is a file's, there or not: `os.path` and `release/1.2.x` have none.
_FILE_ENDINGS = _CODE_EXTENSIONS | {
    *(".md", ".txt", ".json", ".toml", ".yml", ".yaml"),
    *(".sql", ".sh", ".log", ".css", ".html"),
}
_OTHER_LINES = 5
_OTHER_WIDTH = 60
# What a task must not change. Only one form forbids: a label of its own, and the paths right behind it or
# the items directly below it. Each word of a label can have emphasis, as in `Files **NOT** to modify`, and
# a sign such as an emoji can stand before it. Every other wording has too many readings to decide by.
_GAP = r"[*_]*\s+[*_]*"
_SIGN = r"[^\w\s\x00-\x7f]"  # no space: two ways to read a run of them would double with each one
_VERB = r"(?:modify|change|touch|edit)(?![^\W_])"
_DONE = r"(?:modified|changed|touched|edited)(?![^\W_])"
_NOT_THESE = re.compile(
    rf"(?:[#>*_+\s\d.)\"'-]|\[[ xX]\]|{_SIGN})*"
    rf"(?P<words>(?P<files>(?:shared{_GAP})?files{_GAP}(?:(?:not{_GAP}to|to{_GAP}not){_GAP}(?:{_VERB}|be{_GAP}{_DONE})"
    rf"|(?:that|which){_GAP}(?:must|should|may){_GAP}not{_GAP}(?:{_VERB}|be{_GAP}{_DONE})"
    rf"|(?:(?:that|which){_GAP})?we{_GAP}(?:(?:do|will|must|should|may){_GAP}not|(?:do|wo)n['’]t){_GAP}{_VERB}))"
    rf"|(?:(?:please{_GAP})?(?:not{_GAP}to|do{_GAP}not|don['’]t|never|must{_GAP}not){_GAP}{_VERB}"
    rf"|must{_GAP}not{_GAP}be{_GAP}{_DONE})(?:{_GAP}or{_GAP}[^\W\d_]+)?(?:{_GAP}any{_GAP}of)?"
    rf"(?:{_GAP}(?:these|the(?:{_GAP}following)?))?(?:{_GAP}(?:files|paths)(?:{_GAP}below)?)?)"
    r"(?P<more>(?(files)[^`:|]*|[*_\s\"']*(?:\([^()]*\)[*_\s]*|,[^`:|.()]*)?))"
    r"(?P<colon>:(?:[*_]*(?=\s|$))?\s*)?",
    re.IGNORECASE,
)
_NOTHING_MORE = re.compile(r"[*_\s\"'#]*(?:\([^()]*\)[*_\s#]*)?$")
_NO_FILES = re.compile(
    r"\W*(?:none|nothing|n/?a)\W*$|[*_\s]*[\u2013\u2014-][*_\s]*$", re.IGNORECASE
)
_BUT = re.compile(
    r"\b(?:but|except|unless|outside|other\s+than|apart\s+from)\b", re.IGNORECASE
)
# A path with a word right behind it is part of a sentence: `src/a.py gets the flag`, `src/a.py's version`.
_SAYS_MORE = re.compile(r"(?<![:,;.])[*_\s]*(?!and\s)['\u2019]?\w")
_NOTED = re.compile(r"(?<=:)|[*_\s]*:")
# Words that may say so of a path on their line, or below them. They only lead to a NOTE.
_MAY_FORBID = re.compile(
    r"(?<![^\W_])(?:read[ -]?only|unchanged|untouched|unmodified|as[ -]is|frozen|off[ -]limits|leave\s+alone"
    r"|(?:out\s+of|not\s+in)\s+scope|no\s+(?:changes?|edits?)|for\s+reference(?:\s+only)?|reference\s+only"
    rf"|(?:not|never|cannot|(?:do|does|must|should|wo|ca)n['’]t){_GAP}(?:to{_GAP})?"
    rf"(?:{_VERB}|be{_GAP}{_DONE}|{_DONE}))(?![^\W_])[:*_\s]*",
    re.IGNORECASE,
)
_FILES = re.compile(r"\b(?:files?|folders?|paths?|modules?|code)\b", re.IGNORECASE)
_LETTER = re.compile(r"[^\W_]")
# A label of any name, and one that begins what the plan does change. `src/a.py: ...` is a path with a note.
_LABELLED = re.compile(rf"(?:{_SIGN}\s*)*(?:\*\*|__|[A-Z])[^`:/.()]*:(?:\W|$)")
_NEXT_FIELD = re.compile(
    rf"(?:[#*_\s]|{_SIGN})*(?:(?P<change>(?:new|changed|modified)\s+files?|files?\s+(?:changed|modified)"
    r"|files?\s+to\s+(?:be\s+)?(?:modif|chang|edit|creat|add|updat|writ|delet|remov|mov|renam|touch)[^\W_]*"
    r"(?:[\s/,]+[^\W_]+){0,6}|(?:to\s+)?(?:modify|change|edit|create|add|update))"
    r"|files?|tests?|changes|steps|tasks|in\s+scope|will\s+modify)"
    r"[*_\s#]*(?:\([^()]*\)[*_\s#]*)?(?::|$)",
    re.IGNORECASE,
)
# Git's own words in the C locale. The name can hold an apostrophe or a line break.
_CLOSED_FOLDER = re.compile(r"could not open directory '(.*?/)': ", re.DOTALL)

# What git lists as local to one repository (`git rev-parse --local-env-vars`) and what changes how it
# reads a path, as `_GIT_REDIRECTING` in the support CLI's checks.py has them. A git hook sets some, and
# they win over the folder git runs in, so no git here gets one, nor GIT_DIFF_OPTS, which wins over -U0.
# The `GIT_CONFIG...` ones are kept: a container may mark its checkout as safe with them.
_REDIRECTING = re.compile(
    r"GIT_(?:DIR|WORK_TREE|IMPLICIT_WORK_TREE|PREFIX|COMMON_DIR|INDEX_FILE|OBJECT_DIRECTORY"
    r"|ALTERNATE_OBJECT_DIRECTORIES|SHALLOW_FILE|GRAFT_FILE|NO_REPLACE_OBJECTS|REPLACE_REF_BASE"
    r"|NAMESPACE|(?:LITERAL|GLOB|NOGLOB|ICASE)_PATHSPECS|DIFF_OPTS)"
)


class _GitError(Exception):
    pass


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


# The same function stands in mutant_run.py, probe_checker.py and review_core.py, kept equal by the kit's
# own tests: a skill script is copied alone.
def harmless(text: str) -> str:
    """`text` for one printed line. What a terminal, or the host that shows the output, acts on is
    written out as its escape (`\\x1b`, `\\n`): a control character, a line or paragraph separator, a
    mark that turns the direction of the text, and a byte of a name that is not UTF-8 (a lone
    surrogate). Nothing else changes, so this does not ask `str.isprintable`, which is false for the
    joiners and the wide spaces that other languages are written with. A line break or a tab that the
    caller prints itself is added after this."""
    return re.sub(
        r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]",
        lambda found: ascii(found[0])[1:-1],
        text,
    )


def _git(
    root: Path | None,
    *args: str,
    ok: tuple[int, ...] = (0,),
    warned: list[bytes] | None = None,
) -> bytes:
    """What git prints. What it says on stderr is added to `warned`, if one is given, and is in the
    C locale's words then: a translation can put a name in quotes of its own. No file monitor starts: the
    repository can name any program as one, and git believes what it says of the changed files."""
    env = {k: v for k, v in os.environ.items() if not _REDIRECTING.fullmatch(k)}
    if warned is not None:
        env["LC_ALL"] = "C"
    try:
        command = [
            find_program("git"),
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=",
            "-c",
            "core.quotePath=false",
            *args,
        ]
        proc = subprocess.run(
            command, cwd=root, capture_output=True, check=False, env=env
        )
    except OSError as exc:
        raise _GitError(f"git cannot run ({exc.strerror})") from exc
    if proc.returncode not in ok:
        # On one line, with blanks for its line breaks, so that a command in it can still be copied.
        said = proc.stderr.decode("utf-8", "replace").split("\n")
        detail = " ".join(line.strip() for line in said if line.strip())
        raise _GitError(detail or f"git {args[0]} exited {proc.returncode}")
    if warned is not None:
        warned.append(proc.stderr)
    return proc.stdout


def _split_nul(raw: bytes) -> list[str]:
    return [piece.decode("utf-8", "replace") for piece in raw.split(b"\0") if piece]


class _Report:
    """Prints the section frames and counts what could not be measured or was not asked for."""

    def __init__(self) -> None:
        self.section = 0
        self.failed: set[int] = set()
        self.not_checked = 0
        self.skipped = 0
        self.locked: list[
            str
        ] = []  # changed files and folders this account may not open

    def hides(self, entry: str) -> bool:
        """Whether a given path may lead to one this account may not open."""
        return any(_leads_to(entry, path) for path in self.locked)

    def open(self, number: int, title: str) -> None:
        self.section = number
        print(f"== {number}. {title} ==")

    def fail(self, message: str) -> None:
        print(f"NOT CHECKED: {harmless(message)}")
        self.not_checked += 1
        self.failed.add(self.section)

    def skip(self, message: str) -> None:
        print(f"SKIPPED (not asked): {message}")
        self.skipped += 1

    def finish(self, changed: int, ran: int, outside: int | None = None) -> int:
        print("== Summary ==")
        scope = (
            f"{changed} changed file(s)"
            if outside is None
            else f"{changed} changed file(s) in the plan, {outside} outside it (not listed)"
        )
        print(
            f"review_core: {scope}; {ran} of {_SECTIONS} sections ran; "
            f"{self.not_checked} NOT CHECKED; {self.skipped} skipped (not asked)"
        )
        return 2 if self.not_checked else 0


def _from_root(root: Path, path: Path) -> Path:
    """An absolute path under the root, relative to it, also when it is typed through a link: git
    prints the root with every link resolved. Any other path as given."""
    for above in (path, *path.parents) if path.is_absolute() else ():
        if os.path.isdir(above) and os.path.samefile(above, root):
            return path.relative_to(above)
    return path


def _root_to_git(root: Path, given: str) -> str:
    """A --roots entry relative to the root, each `..` in it taken out by the text, as git does it."""
    return _from_root(root, Path(os.path.normpath(given))).as_posix()


def _repository_of(root: Path, path: str) -> str | None:
    """The first folder below the root on the way down to `path` that holds a `.git`, if any."""
    folder = ""
    for part in path.split("/"):
        if part not in ("", "."):
            folder += f"{part}/"
            if os.path.lexists(root / folder / ".git"):
                return folder
    return None


def _ignored_repositories(root: Path) -> list[str]:
    """The repositories in a git-ignored folder, or directly inside one. No git runs in them; a
    worktree of this repository, and a clone under the kit's working folders, is left out."""
    listed = _git(root, "worktree", "list", "--porcelain").decode("utf-8", "replace")
    own = {
        os.path.realpath(line.removeprefix("worktree "))
        for line in listed.splitlines()
        if line.startswith("worktree ")
    }
    ignored = _split_nul(
        _git(root, "ls-files", "-zoi", "--exclude-standard", "--directory")
    )
    return sorted(
        {
            f"{at.relative_to(root).as_posix()}/"
            for name in ignored
            if not f"{name}/".startswith((".ai/", ".specs/", "tasks/"))
            and os.path.isdir(
                root / name
            )  # not by the slash: a link to a folder has none
            for at in (root / name, *(root / name).glob("*"))
            if os.path.lexists(at / ".git") and os.path.realpath(at) not in own
        }
    )


def _stored(file: Path) -> bytes:
    """What git stores for a changed path: a link's own text, since the link may lead to a folder or
    to nothing, else the file's content."""
    return os.fsencode(os.readlink(file)) if file.is_symlink() else file.read_bytes()


def _holds_lines(file: Path) -> bool:
    """Whether a path is a file with lines of its own. Those behind a link are another file's, which
    did not change with the link."""
    return not file.is_symlink() and file.is_file()


def _style(data: bytes) -> tuple[str, int, int]:
    if b"\0" in data[:8000]:
        return "binary", 0, 0
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if not lf and not crlf:
        return ("none" if data else "empty"), 0, 0
    if lf and crlf:
        return "mixed", lf, crlf
    return ("crlf" if crlf else "lf"), lf, crlf


def _letter_pairs(data: bytes) -> list[int] | None:
    """The line of each letter pair that a wrong encoding left, or None for a file that is not
    UTF-8, where such a pair cannot be told."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    lines: list[int] = []
    line, at = 1, 0
    for pair in _WRONG_ENCODING_RE.finditer(text):
        # On from the last pair: from the start of the file each time, a file full of them takes minutes.
        line += text.count("\n", at, pair.start())
        at = pair.start()
        lines.append(line)
    return lines


def _as_listed(root: Path, given: str) -> str:
    """A --plan or --tests entry in the form git prints paths in: with forward slashes, and an
    absolute one under the root made relative to it."""
    path = given.replace("\\", "/").removeprefix("./")
    inside = _from_root(root, Path(path))
    if inside == Path(path):
        return path
    return inside.as_posix() + ("/" if path.endswith("/") else "")


def _looks_like_a_path(text: str) -> bool:
    """Whether a name that nothing holds can be that of a file which is not there yet, by its form. A
    slash alone does not say so: `feature/x` is a branch, and `n/a` or `CI/CD` a word."""
    if "://" in text or text.startswith("-") or _IN_MARKS.match(text):
        return False
    if text.casefold() in ("e.g", "i.e"):
        return False
    ending = re.search(r"\.[^\W\d][\w-]*$", text) is not None
    if " " in text:  # a command more often than a name
        return ending and "/" in text.split(" ")[0]
    folder = re.search(r"/\**$", text) is not None
    return ending or folder or text.rpartition("/")[2] in _BARE_NAMES


class _Said(NamedTuple):
    """What a line of the plan says of an entry, by its number and its text."""

    entry: str
    number: int
    line: str


class _Plan(NamedTuple):
    """A plan's entries in the form git prints paths in; those that a line is about, those it says not to
    modify, those of which it may say so, and the first two, so without what a line only mentions; those
    of the first from the lines that name relative paths alone; and the number and text of each line that
    names no path."""

    entries: list[str]
    planned: list[str]
    forbidden: list[_Said]
    unclear: list[_Said]
    about: list[str]
    relative: set[str]
    other: list[tuple[int, str]]


class _PlanPath(NamedTuple):
    """One path of a plan's line: its entry, whether it was typed relative, its place, and that of the
    first path of its list."""

    entry: str
    relative: bool
    end: int
    start: int = 0
    head: int = 0


def _names_in(folder: Path) -> list[str]:
    try:
        return os.listdir(folder)
    except OSError:  # closed to this account
        return []


def _folders_above(paths: set[str]) -> set[str]:
    return {path[: at.start()] for path in paths for at in re.finditer("/", path)}


class _PlanReader:
    """Finds the paths in a plan's lines. `held` is every path git lists or the task changed: a text
    that is one, or a folder above one, is a path whatever it looks like."""

    def __init__(self, root: Path, held: set[str]) -> None:
        self.root = root
        self.files, self.listed = held, sorted(held)
        self.folders = {".", *_names_in(root), *_folders_above(held)}

    def holds(self, name: str) -> bool:
        name = name.rstrip("/") or name
        return name in self.files or name in self.folders

    def is_there(self, name: str) -> bool:
        """Whether git or the disk holds a path, or a file that a pattern matches."""
        pattern = any(char in name for char in "*?[") and _in_any(name, self.listed)
        return pattern or self.holds(name) or os.path.lexists(self.root / name)

    def name_of(self, path: _PlanPath) -> str:
        """A path without the marks behind it, such as the `:12.` of `a.py:12.`"""
        return path.entry if self.holds(path.entry) else _WORD_END.sub("", path.entry)

    def is_sure(self, path: _PlanPath) -> bool:
        """Whether a text is a path and no such name as `os.path`, be the file there or still to come."""
        name = path.entry
        return (
            not path.relative
            or self.is_there(name)
            or name.endswith("/")
            or ("/" in name and name.split("/")[0] in self.folders)
            or posixpath.splitext(name)[1] in _FILE_ENDINGS
            or posixpath.basename(name) in _BARE_NAMES
        )

    def entry(self, typed: str, end: int) -> _PlanPath:
        name = typed.replace("\\", "/").removeprefix("./")
        relative = _in_work_tree(name)
        return _PlanPath(
            name if relative else _as_listed(self.root, typed), relative, end
        )

    def word_at(self, text: str, start: int) -> _PlanPath:
        """What a text without backticks names at `start`: it ends at the first space, unless it is
        absolute and the root's own path holds one."""
        cuts: list[_PlanPath] = []
        for gap in _WORD_GAP.finditer(text, start):
            cut = self.entry(text[start : gap.start()], gap.start())
            # A cut at the root itself is no entry: the folder beside it can be named `<root> copy`.
            if cut.relative or not (cut.entry == "." or Path(cut.entry).is_absolute()):
                return cut
            cuts.append(cut)
        return next((cut for cut in cuts if cut.entry != "."), cuts[0])

    def path_at(self, text: str, start: int, loose: bool) -> _PlanPath | None:
        """The path that begins at `start`, or None. A folder's bare name, a bare glob and git's own
        `:` form are read as one if `loose`."""
        quoted = _QUOTED.match(text, start)
        if quoted:
            written = quoted[1].strip()
            path = self.entry(written, quoted.end())
        else:
            path = self.word_at(text, start)
            written = text[start : path.end]
        name = self.name_of(path)
        # A name can be copied from this script's output, with the escapes of `harmless` in it. But a path
        # typed with backslashes, `src\new.py`, looks the same, so this reading has to name something that
        # is there, and the other one nothing.
        raw = _ESCAPE.sub(lambda it: it[0].encode().decode("unicode_escape"), written)
        if written == harmless(raw) != raw and not self.is_there(name):
            copied = self.entry(raw, path.end)
            other = self.name_of(copied)
            # The disk is asked for a pattern too: git's list leaves out the git-ignored files.
            on_disk = glob.iglob(other, root_dir=self.root, include_hidden=True)
            if self.is_there(other) or any(on_disk):
                path, name = copied, other
        # A folder's name with a mark after it is a label, as in `docs: the guide`.
        loose = loose and name == path.entry
        found = not path.relative or (
            bool(name)
            and (
                name in self.files
                or written.startswith(("./", ".\\"))
                or _looks_like_a_path(name)
                or ("/" in name and name.split("/")[0] in self.folders)
                or (loose and (self.holds(name) or name.startswith(":")))
                or (
                    loose
                    and re.search(r"[*?[]", name)
                    # `**notes.log**` in bold is read as a pattern too.
                    and (self.is_there(name) or self.is_there(name.strip("*")))
                )
            )
        )
        return path._replace(entry=name or path.entry) if found else None  # `..` stays

    def list_at(self, text: str, start: int, loose: bool) -> list[_PlanPath]:
        """The path that begins at `start` and the list that goes on from it."""
        found: list[_PlanPath] = []
        head = start
        while path := self.path_at(text, start, loose and not found):
            found.append(path._replace(start=start, head=head))
            more = _LIST_GOES_ON.match(text, path.end)
            if more is None:
                break
            start = more.end()
        return found

    def line(self, line: str) -> list[_PlanPath]:
        """What a line names: each text in backticks that is a path and is there, and the first one that
        has the form of a path (a file to come, or a name such as `os.path`), else the path that the
        line starts with; and the list that goes on from each. In a table each cell is read so."""
        row = line.startswith("|")
        found: list[_PlanPath] = []
        loose, behind = True, 0
        for cell in line.split("|") if row else [line]:
            text = _LINE_START.sub("", cell.strip())
            named: list[_PlanPath] = []
            for tick in _QUOTED.finditer(text):
                paths = self.list_at(text, tick.start(), loose)
                loose = False
                if not named or any(self.is_there(path.entry) for path in paths):
                    named += paths
            named = named or self.list_at(text, 0, loose=not row and "`" not in line)
            shift = behind + len(cell.rstrip()) - len(text)
            found += [
                path._replace(
                    start=path.start + shift,
                    head=path.head + shift,
                    end=path.end + shift,
                )
                for path in named
            ]
            behind += len(cell) + 1
        return found


def _label_end(text: str) -> int | None:
    """Where a label such as `Files NOT to modify:` ends, or None if `text` begins with none. Without a
    colon it is one only where nothing else stands on its line, in its heading or in its cell, or `none`."""
    label = _NOT_THESE.match(text)
    if label is None:
        return None
    if not label["colon"] and _NO_FILES.match(text, label.end("words")):
        return label.end("words")
    alone = label["colon"] or _NOTHING_MORE.match(text, label.end("words"))
    return label.end() if alone else None


def _may_be_label(text: str, inside: bool = False) -> bool:
    """Whether a line or a heading begins with words that may forbid what stands below it, or is a label
    for files that ends with them, as in `Existing files NOT to modify:`. `inside` an open list such a
    line is an item: `the code of the reader stays as is`."""
    words = _LINE_START.sub("", text).lstrip("#*_ ")
    if _NOT_THESE.match(text) or _MAY_FORBID.match(words):
        return True
    field = _NEXT_FIELD.match(words)
    label = words.partition(":")[0].rstrip("#*_) ")
    return bool(
        not inside
        and _FILES.search(label)
        and not (field and field["change"])  # `Files to modify (tests unchanged):`
        and any(it.end() == len(label) for it in _MAY_FORBID.finditer(label))
    )


class _PlanLine(NamedTuple):
    """A plan's line as the reader of forbidden files needs it: its words behind the bullet, what that
    bullet is (`-`, `.` behind a number, with `[` for a checkbox, `|` for a table's row), and where the
    label of forbidden files on it ends."""

    text: str
    bare: str
    kind: str
    indent: int
    ends: int | None

    @classmethod
    def of(cls, raw: str) -> _PlanLine:
        text, wide = raw.strip(), raw.expandtabs(4)
        begins = _LINE_START.match(text)
        row = text.startswith("|")
        kind = "|" if row else ""
        if begins:
            kind = begins[0].lstrip("0123456789")[0] + ("[" if "[" in begins[0] else "")
        return cls(
            text,
            text[begins.end() :] if begins else text,
            kind,
            len(wide) - len(wide.lstrip()),
            None if row else _label_end(text),
        )

    def says_none(self) -> bool:
        """Whether the label is there and says that there is no such file."""
        return bool(self.ends is not None and _NO_FILES.match(self.text, self.ends))

    def begins_with(self, path: _PlanPath) -> bool:
        """Whether a path is the first thing behind the line's bullet or label, or in its cell."""
        start = len(self.text) - len(self.bare) if self.ends is None else self.ends
        if self.kind == "|":
            start = self.text.rfind("|", 0, path.head) + 1
        return path.head >= start and not _LETTER.search(self.text, start, path.head)


class _ForbiddenList:
    """What stands below a label such as `Files NOT to modify:`, line by line. It is `open` as long as the
    next item forbids its file: items of one kind directly below the label, none further left. Behind them
    it is in `doubt` whether a line still belongs to the list, until something says what the line is."""

    def __init__(self) -> None:
        self.open = self.doubt = self.gap = self.item = self.bold = False
        self.level = 0  # of the label's heading
        self.floor = 0  # a line further left ends the list
        self.kind: str | None = None  # None before the first item
        self.indent = 0

    def stop(self) -> None:
        self.open = self.doubt = False
        self.level = 0

    def end(self) -> None:
        self.open, self.doubt = False, self.open or self.doubt

    def start(
        self, clear: bool, indent: int = 0, item: bool = False, alone: bool = True
    ) -> None:
        inside = self.open or (self.doubt and not clear)
        if item and inside and indent >= self.floor:
            self.end()  # a label inside the list
            return
        self.open, self.doubt, self.item = clear, not clear, item
        self.bold = self.gap = False
        self.floor = indent + (item and not alone)
        self.kind = None

    def heading(self, text: str) -> None:
        level = len(text) - len(text.lstrip("#"))
        # One `#` can start a comment, as in `# DO NOT EDIT`.
        comment = level == 1 and self.level != 1 and "files" not in text.lower()
        above = self.level if self.open or self.doubt else 0
        ends = _label_end(text)
        if comment:
            self.end()
        elif ends is not None and _NO_FILES.match(text, ends):
            self.stop()
        elif _may_be_label(text):
            clear = ends is not None and _NOTHING_MORE.match(text, ends)
            self.start(bool(clear) and not _BUT.search(text))
            self.level = min(above or level, level)
        elif level <= (above or level) or _NEXT_FIELD.match(text):
            self.stop()
        else:
            self.end()

    def label(self, line: _PlanLine, names: bool) -> None:
        """Begins at a line with such a label, or with other words that may be one. Below an item and
        further right, only a clear label begins a list: the rest is that item's reason, which goes on
        in a second line or a sub-bullet, such as `code must stay unchanged`."""
        if line.says_none():
            self.stop()
            return
        end = line.text.rfind(":") + 1 if line.ends is None else line.ends
        alone = not _LETTER.search(line.text, end)
        colon = ":" in line.text[: line.ends]
        clear = (
            line.ends is not None
            and alone
            and not _BUT.search(line.text)
            and (colon or not line.kind)
        )
        first = _LETTER.search(line.bare)
        sure = clear and (colon or bool(first and not first[0].islower()))
        if self.says_more(line) and not sure:
            if names:
                self.end()
            return
        self.start(clear, line.indent, bool(line.kind), alone)
        self.bold = bool(line.kind) and line.bare.startswith("**")

    def has_items(self) -> bool:
        return self.open and self.kind is not None

    def says_more(self, line: _PlanLine) -> bool:
        """Whether a line stands further right than the open list's items: it is about the one above."""
        inside = (self.open or self.doubt) and self.kind is not None
        return inside and line.indent > self.indent + 1

    def has_inside(self, line: _PlanLine) -> bool:
        """Whether a line is an item of the open list, or stands below an item."""
        beside = self.open and bool(line.kind) and line.indent >= self.floor
        return beside or self.says_more(line)

    def takes(self, line: _PlanLine, begins: bool) -> bool:
        """Whether a line without such a label is an item that forbids the path it `begins` with."""
        gap, self.gap = self.gap, False
        first = self.kind is None
        if not (self.open or self.doubt):
            return False
        if self.open and self.says_more(line):
            return False
        if line.indent < self.floor and (self.item or self.doubt or not first):
            # Without a bullet it can be a remark between the label and its list.
            self.stop() if line.kind else self.end()
            return False
        beside = first and line.kind and line.indent == self.floor
        if self.bold and beside and line.bare.startswith("**") and not begins:
            self.stop()  # `- **Do not touch:**` left empty, then `- **Tests:** ...`
            return False
        field = _NEXT_FIELD.match(line.bare)
        if field and (field["change"] or not line.kind):
            if not _NO_FILES.match(line.bare[field.end() :]):
                self.stop()
                return False
        elif first and self.open and _NO_FILES.match(line.bare):
            self.stop()
            return False
        if first:
            goes_on = line.indent >= self.floor and (begins or line.kind == "|")
            if self.item and line.indent > self.floor:
                self.floor += 1  # the items beside the label are none of its list then
            self.kind, self.indent = line.kind, line.indent
            self.floor = min(self.floor, line.indent)
        elif line.kind in ("", "|"):
            goes_on = (
                line.kind == self.kind and not gap and (begins or line.kind == "|")
            )
        else:
            words = not begins and _LABELLED.match(line.bare)
            goes_on = line.kind == self.kind and not words
        if not goes_on:
            self.end()
        return self.open and begins


def _read_plan(path: Path, root: Path, held: set[str]) -> _Plan:
    reader = _PlanReader(root, held)
    plan = _Plan([], [], [], [], [], set(), [])
    clear: set[str] = set()
    files = _ForbiddenList()
    columns: set[int] | None = None
    # utf-8-sig drops the byte-order mark that Windows editors and `Out-File -Encoding utf8` write:
    # kept, it glues itself to the first entry, which then matches nothing.
    text = path.read_text(encoding="utf-8-sig")
    # Numbered as an editor does, which goes on in one line behind a form feed or a U+2028.
    lines = [
        (number, part)
        for number, whole in enumerate(text.split("\n"), start=1)
        for part in whole.splitlines() or [""]
    ]
    for number, raw in lines:
        line = raw.strip()
        if not line.startswith("|"):
            columns = None
        elif columns is None:  # the first row of a table
            cells = enumerate(line.split("|"))
            columns = {at for at, cell in cells if _label_end(cell) is not None}
        if line.startswith("#"):
            files.heading(line)
        files.gap = files.gap or not line
        if not line or line.startswith("#"):
            continue
        read = _PlanLine.of(raw)
        named = reader.line(line)
        if read.ends is not None and not read.says_none():
            behind = reader.list_at(line, read.ends, loose=True)
            at = {it.start for it in behind}
            named = behind + [it for it in named if it.start not in at]
        first = next((it.head for it in named if read.begins_with(it)), None)
        may = _MAY_FORBID.search(line)
        heads: set[int | None] = set()
        comment = line.startswith("<!--") and line.find("-->") == len(line) - 3
        if comment and not files.has_items():
            pass  # between the label and its list, as in the kit's `design.md`; behind an item it parts two
        elif read.ends is not None:
            begun = (it for it in named if read.begins_with(it))
            files.label(read, any(not _SAYS_MORE.match(line, it.end) for it in begun))
            heads.add(first)
        elif may and not named and _may_be_label(line, files.has_inside(read)):
            files.label(read, False)
        elif files.takes(read, first is not None):
            heads.add(first)
        below = {it for it in named if line.count("|", 0, it.start) in (columns or ())}
        heads |= {it.head for it in below if read.begins_with(it)}
        barred = {
            it
            for it in named
            if it.head in heads
            and not (_BUT.search(line) or _SAYS_MORE.match(line, it.end))
            # `Do not touch: src/b.py; src/a.py: add the flag`
            and (
                read.ends is None
                or it.start == it.head
                or not _NOTED.match(line, it.end)
            )
        }
        # A line is about its first path and the list that goes on from it. What it names further on is
        # reviewed as well, but a change there is no sign that the plan's work was done.
        free = [it for it in named if it not in below]
        own = next((it.head for it in free if reader.is_sure(it)), None)
        own = free[0].head if own is None and free else own
        ticked = next((it.head for it in named if line[it.start] == "`"), None)
        about = [it for it in named if it in barred or it.head in (own, ticked)]
        planned = [it.entry for it in about if it.head == own and it not in barred]
        doubtful = may or files.open or files.doubt
        doubt = [it for it in (named if doubtful else below) if it not in barred]
        if not doubtful:
            clear.update(planned)
        elif may and not named:
            # `Do not touch src/a.py` plans nothing, as any sentence, but a change there is told.
            for words in _MAY_FORBID.finditer(line):
                doubt += reader.list_at(line, words.end(), loose=False)
        plan.entries.extend(it.entry for it in [*named, *doubt])
        plan.planned.extend(planned)
        plan.forbidden.extend(_Said(it.entry, number, line) for it in barred)
        plan.unclear.extend(_Said(it.entry, number, line) for it in doubt)
        plan.about.extend(it.entry for it in about)
        # On one line with an absolute path, which may be a mistyped one, a relative one is no
        # sign of a file that is still to come.
        plan.relative.update(planned if all(it.relative for it in about) else [])
        if not named and re.search(r"\w", line):
            plan.other.append((number, line))
    return plan._replace(
        entries=list(dict.fromkeys(plan.entries)),
        unclear=[said for said in plan.unclear if said.entry not in clear],
    )


def _git_calls(entries: list[str]) -> list[list[str]]:
    """The entries that git is asked for in one call. One in its own `:` form is asked alone, because one
    such as `:!docs` takes away from what every other entry of its call finds. With no pathspec at all, a
    call would list every file in the tree."""
    plain = [entry for entry in entries if not entry.startswith(":")]
    alone = [[entry] for entry in entries if entry.startswith(":")]
    return [*alone, plain] if plain else alone


def _covers(entry: str, path: str) -> bool:
    # The literal path first: read as a pattern, `app/[id]/page.py` matches `app/i/page.py` and not
    # itself. A directory is named with or without its trailing slash.
    if path == entry or path.startswith(entry.rstrip("/") + "/"):
        return True
    if any(char in entry for char in "*?["):
        return fnmatch.fnmatchcase(path, entry)
    return False


def _leads_to(entry: str, path: str) -> bool:
    """Whether a given path may lead to a file or folder: one is the other, or lies in it. A pattern
    may match something in a folder nobody could list, unless the text it starts with rules it out;
    what a root in git's own `:(glob)` form reaches is not worked out, so it may lead anywhere."""
    if entry == "." or _covers(entry, path) or _covers(path, entry):
        return True
    start = re.split(r"^:|[*?[]", entry)[0]
    return start != entry and path.endswith("/") and path.startswith(start)


def _within(path: str, above: list[str]) -> bool:
    """Whether a path is one of these or lies in one, with no character read as a pattern."""
    return f"{path}/".startswith(tuple(f"{at.rstrip('/')}/" for at in above))


def _in_work_tree(entry: str) -> bool:
    """False for a plan entry git refuses as a pathspec: absolute, or climbing out of the tree."""
    return not (
        entry.startswith("/")
        or re.match(r"^[A-Za-z]:", entry) is not None
        or ".." in entry.split("/")
    )


def _in_inner_repository(root: Path, entry: str) -> bool:
    """Whether a plan entry, absolute or not, is in a repository inside this one. Section 1 names it
    as not read, so no comparison may list it as not changed."""
    path = _from_root(root, Path(entry)).as_posix()
    return _in_work_tree(path) and _repository_of(root, path) is not None


def _folded(path: str) -> str:
    return unicodedata.normalize("NFC", path).casefold()


def _loops(link: Path) -> bool:
    try:
        link.stat()
    except OSError as exc:
        return exc.errno == errno.ELOOP
    return False


def _on_disk(root: Path, entry: str) -> str | None:
    """A plan entry as the folders on its way list it, with every link on that way resolved, or None
    when nothing is there. A pattern is followed as far as its first part that is not on disk, and
    links that lead to each other lead to an empty text."""
    at = root
    parts = entry.split("/")
    for number, part in enumerate(parts):
        if not os.path.lexists(at / part):
            if number == 0 or not any(char in part for char in "*?["):
                return None
            return "/".join([_from_root(root, at).as_posix(), *parts[number:]])
        names = _names_in(at)
        if part not in names:
            alike = (name for name in names if _folded(name) == _folded(part))
            part = next(alike, part)
        # The link itself is git's to list, and nothing beyond it is.
        if number == len(parts) - 1:
            at = at / part
        elif _loops(at / part):
            return ""
        else:
            at = (at / part).resolve()
    return _from_root(root, at).as_posix()


def _respelled(root: Path, entries: list[str], held: set[str]) -> dict[str, str]:
    """The plan's entries that lead to a path which git or the disk has under another spelling, each
    with that spelling: in other letters where the disk ignores case, or through a link. Git lists
    nothing under such an entry, so a change there would pass for no change."""
    known = held | _folders_above(held)
    ignores_case = os.path.lexists(root / ".GIT") and ".GIT" not in _names_in(root)
    # A deleted file is on no disk, and git knows it still.
    spelled = {_folded(path): path for path in known} if ignores_case else {}
    found: dict[str, str] = {}
    for entry in entries:
        typed = entry.rstrip("/")
        if not typed or typed in known or entry.startswith(":"):
            continue
        other = spelled.get(_folded(typed)) or _on_disk(root, typed)
        if other is not None and other != typed:
            # A folder keeps its slash: behind another path of a line, its bare name is not read.
            folder = other and entry.endswith("/") and other not in held
            found[entry] = f"{other}/" if folder else other
    return found


def _right_spelling(entry: str, name: str) -> str:
    alike = unicodedata.normalize("NFC", entry) == unicodedata.normalize("NFC", name)
    return f"`{name}`, not `{entry}`" + (" (another Unicode form)" if alike else "")


def _in_plan(entries: list[str], path: str) -> bool:
    return any(_covers(entry, path) for entry in entries)


def _said_of(said: list[_Said], path: str) -> _Said | None:
    return next((at for at in said if _covers(at.entry, path)), None)


def _other_repository(root: Path, given: str) -> str | None:
    """The repository inside this one that holds a path, relative or absolute, as it was given."""
    path = _from_root(root, Path(given)).as_posix()
    return _repository_of(root, path) if _in_work_tree(path) else None


def _in_any(entry: str, paths: list[str]) -> bool:
    return any(_covers(entry, path) for path in paths)


def _definition(text: str, path: str) -> _Defined | None:
    suffix = Path(path).suffix.lower()
    return _defined(text, suffix) if suffix in _CODE_EXTENSIONS else None


def _closing_line(
    lines: list[str], number: int, opener: _Defined, suffix: str
) -> int | None:
    """The line on which the parentheses counted from the name of `opener` on line `number` balance, or
    None when another definition line or the end of the file comes first. A field is no such line,
    because among the parameters of a constructor one can be a field too, unless `opener` is a field
    itself: a lone parenthesis in the text of each of many fields would be read on to the file's end.
    A parenthesis in a string or a comment is counted like any other."""
    depth = 0
    field = not (opener.keyword or opener.function)
    for at in range(number, len(lines) + 1):
        text = lines[at - 1]
        other = _defined(text, suffix) if at > number else None
        if other and (field or other.keyword or other.function):
            return None
        for char in text[opener.end if at == number else 0 :]:
            if char in "()":
                depth += 1 if char == "(" else -1
                if not depth:
                    return at
    return None


def _signature_spans(text: str, suffix: str) -> list[tuple[int, int, _Defined]]:
    """(first line, last line, definition) of each definition whose parentheses open on its own line,
    after the name, and close on a later line."""
    lines = text.split("\n")
    spans: list[tuple[int, int, _Defined]] = []
    for number, line in enumerate(lines, start=1):
        found = _defined(line, suffix)
        if found is None or "(" not in line[found.end :]:
            continue
        last = _closing_line(lines, number, found, suffix)
        if last is not None and last > number:
            spans.append((number, last, found))
    return spans


def _inside_python(data: bytes, numbers: set[int], old: bool) -> set[str]:
    """`_changed_inside` for Python that parses: exact, with decorators and every assigned name."""
    names: set[str] = set()
    warnings.simplefilter("ignore", SyntaxWarning)  # the reviewed file's own
    todo: list[ast.AST] = [ast.parse(data)]
    for node in todo:  # grows as it is read; a nested function counts for the outer one
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            todo.extend(ast.iter_child_nodes(node))
        first, given = getattr(node, "lineno", 0), set[str]()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            given = {node.name} if first not in numbers else given
            first = min([first, *(part.lineno for part in node.decorator_list)])
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            found = [n for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)]
            if not node.col_offset and (old or first not in numbers):
                given = {name.id for name in found if isinstance(name.ctx, ast.Store)}
        if given and numbers & set(range(first, getattr(node, "end_lineno", 0) + 1)):
            names |= given
    return names


def _changed_inside(
    path: str, data: bytes, numbers: set[int], old: bool
) -> dict[str, bool]:
    """The definitions and left-edge assignments around the lines `numbers` of one version of a file
    whose own line did not change, and in the old version each left-edge name such a line sets. False
    beside a name says that a member has it which no keyword opens.
    Outside Python they are read by indentation: git's hunk header names a class for its method.
    So is a Python file its parser cannot read, or would number unlike git, whose lines these are."""
    lines = data.decode("utf-8", "replace").split("\n")
    numbers = {n for n in numbers if n <= len(lines) and lines[n - 1].strip()}
    if path.lower().endswith((".py", ".pyi")):
        why, left_out = "does not parse", ""
        if len(data) > _PARSE_LIMIT_MB * 1_000_000:
            why = f"is over {_PARSE_LIMIT_MB} MB"
        elif _LONE_RETURN.search(data):
            why = "holds a lone carriage return, a line end to Python and not to git"
            left_out = (
                "; a definition after such a return on one of git's lines can be missed, and a "
                "change in it put down to another name or to none"
            )
        else:
            try:
                return dict.fromkeys(_inside_python(data, numbers, old), True)
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                pass
        print(
            f"NOTE: {harmless(path)} ({'base' if old else 'changed'} version) {why}, so it is read by indentation{left_out}"
        )
    names: dict[str, bool] = {}
    suffix = Path(path).suffix.lower()
    around: list[tuple[int, dict[str, bool], bool]] = []
    for number, line in enumerate(lines, start=1):
        indent = len(line) - len(line.lstrip())
        if line.strip() and line[indent] not in ")]}{":
            around = [outer for outer in around if outer[0] < indent]
        if not any(function for _, _, function in around):
            found = _defined(line, suffix)
            given = None if found else _ASSIGNMENT.match(line)
            if found and number not in numbers:
                around.append((indent, {found.name: found.keyword}, found.function))
            elif given and (old or number not in numbers):
                held = dict.fromkeys(re.findall(r"\w+", given[1]), True)
                around.append((indent, held, False))
        if number in numbers:
            for _, held, _ in around:
                for name, keyed in held.items():
                    names[name] = keyed or names.get(name, False)
    return names


def _continued_signatures(
    root: Path, base: str, diff: str, keep: set[str], inside: dict[str, bool]
) -> set[tuple[_Defined, str]]:
    """Definitions whose signature a changed continuation line changes, each with its path: a removed or
    added line inside the parentheses that an unchanged definition line opens, read in the version
    the line belongs to (the base's blob for a removed line, the working tree's file for an added
    one)."""
    changed: dict[tuple[str, str], set[int]] = defaultdict(set)
    for hunk in _read_hunks(diff):
        if hunk.path in keep and Path(hunk.path).suffix.lower() in _CODE_EXTENSIONS:
            old, new = hunk.old_line, hunk.new_line
            changed[(hunk.path, "removed")].update(range(old, old + len(hunk.removed)))
            changed[(hunk.path, "added")].update(range(new, new + len(hunk.added)))
    names: set[tuple[_Defined, str]] = set()
    for (path, side), numbers in changed.items():
        if not numbers:
            continue
        if side == "removed":
            data = _git(root, "cat-file", "blob", f"{base}:{path}", ok=(0, 128))
        else:
            data = (root / path).read_bytes() if _holds_lines(root / path) else b""
        for name, keyed in _changed_inside(
            path, data, numbers, side == "removed"
        ).items():
            inside[name] = keyed or inside.get(name, False)
        suffix = Path(path).suffix.lower()
        for first, last, found in _signature_spans(
            data.decode("utf-8", "replace"), suffix
        ):
            if first not in numbers and any(first < n <= last for n in numbers):
                names.add((found, path))
    return names


def _code_diff(root: Path, base: str) -> str:
    """The changed lines of the tracked code files, as a `-U0` diff with fixed a/ and b/ prefixes.
    Sections 3 and 7 read it. A code file git would show as binary, as generated code marked
    `-diff` or `binary` is, has its lines here too: its names have readers like any other's.
    Read its lines with `split("\\n")`: the bytes of a binary file are lines of this diff, and
    `splitlines` would also end one at a form feed or a lone carriage return."""
    # No diff tool, text conversion or context lines of the user's own: they hide changed lines.
    # Fixed prefixes, so that a header holds the path itself under diff.mnemonicPrefix or
    # diff.noprefix.
    return _git(
        root,
        "diff",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--text",
        "-U0",
        "--inter-hunk-context=0",
        "--no-color",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        base,
        "--",
        *_CODE_PATHSPECS,
    ).decode("utf-8", "replace")


class _Derived(NamedTuple):
    """The names section 3 derives. `sides` holds them in the order to search them, each with the sides
    of the diff that hold it, `skipped` those that the skip rule dropped, `tested` those that only test
    files give. `loose` are the names that no keyword opens anywhere in the change, those of a changed
    body included."""

    sides: dict[str, set[str]]
    skipped: set[str]
    tested: set[str]
    loose: set[str]


def _derive_symbols(
    root: Path,
    base: str,
    untracked: list[str],
    keep: set[str],
    inside: dict[str, bool],
    marked: set[str],
    tests: set[str],
) -> _Derived:
    """Names a definition line adds or removes in a path of `keep` (the changed set), names whose
    signature a changed continuation line changes (both sides, so "signature changed"), and the
    names the skip rule dropped. Fills `inside` with what `_changed_inside` reads.
    They are searched by name, those that no keyword opens after the others, then those that only a file
    of `tests` gives, and those that only a file of `marked` (one git shows as binary) gives after all
    of them, so that neither a test's long names nor a large generated file push another name past
    --max-symbols."""
    seen: dict[str, set[str]] = {}
    skipped: set[str] = set()
    unmarked: set[str] = set()
    untested: set[str] = set()
    keyed: set[str] = set()

    def note(found: _Defined, side: str, path: str) -> None:
        name = found.name
        if _SKIPPED.fullmatch(name):
            skipped.add(name)
            return
        seen.setdefault(name, set()).add(side)
        if path not in marked:
            unmarked.add(name)
        if path not in tests:
            untested.add(name)
        if found.keyword:
            keyed.add(name)

    diff = _code_diff(root, base)
    current, in_header = "", False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            current, in_header = "", True
        elif in_header and line.startswith(("--- ", "+++ ")):
            # git appends a tab to a header path that holds a space; _read_hunks cuts it the same way
            target = line[4:].split("\t")[0]
            current = target[2:] if target != "/dev/null" else current
        elif line.startswith("@@"):
            in_header = False
        elif not in_header and line[:1] in ("+", "-") and current in keep:
            found = _definition(line[1:], current)
            if found:
                note(found, "added" if line[0] == "+" else "removed", current)
    # A formatter splits a long signature one parameter per line, so a parameter added there
    # changes no definition line; its function still has a changed signature.
    for found, path in _continued_signatures(root, base, diff, keep, inside):
        note(found, "added", path)
        note(found, "removed", path)
    for path in untracked:
        file = root / path
        if Path(path).suffix.lower() in _CODE_EXTENSIONS and _holds_lines(file):
            for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
                found = _definition(line, path)
                if found:
                    note(found, "added", path)
    keyed.update(name for name, opened in inside.items() if opened)
    loose = (seen.keys() | inside.keys()) - keyed
    tested = seen.keys() - untested
    order = sorted(
        seen,
        key=lambda name: (name not in unmarked, name in tested, name in loose, name),
    )
    sides = {name: seen[name] for name in order}
    return _Derived(sides, skipped, tested, loose)


# One line of `git grep -n -z`: the name, which can hold a line break, the number and the text.
_HIT = re.compile(r"([^\0]+)\0(\d+)\0([^\n]*)\n?")
# How many names one search asks for: starting git costs as much as the search, and a line that holds a
# common word costs as much as the names asked for.
_NAMES_A_SEARCH = 30


def _search(
    root: Path, names: list[str], roots: list[str], whole_word: bool
) -> list[tuple[str, int, str]]:
    """The path, the number and the text of each line that holds one of the names."""
    command = [
        "grep",
        "--no-color",  # `color.ui=always` would put codes into the names and numbers read below
        "-n",
        "-z",  # the name as it is: git would put one that holds `"`, `\` or a tab in quotes
        "--untracked",
        "-I",
        "-F",
        *(["-w"] if whole_word else []),
        *(part for name in names for part in ("-e", name)),
        "--",
        *roots,
    ]
    found = _git(root, *command, ok=(0, 1)).decode("utf-8", "replace")
    return [(path, int(number), text) for path, number, text in _HIT.findall(found)]


def _is_code(path: str) -> bool:
    return Path(path).suffix.lower() in _CODE_EXTENSIONS


def _search_words(
    root: Path, names: list[str], roots: list[str]
) -> dict[str, dict[str, list[int]]]:
    """For each name the lines that hold it as a word, by code file. Git finds the lines for many names
    at once; which of them a line holds is told here by git's own rule for a word: beside it stands no
    ASCII letter, digit or `_`."""
    hits: dict[str, dict[str, list[int]]] = {name: {} for name in names}
    for start in range(0, len(names), _NAMES_A_SEARCH):
        part = names[start : start + _NAMES_A_SEARCH]
        plain = {name for name in part if re.fullmatch(r"[A-Za-z0-9_]+", name)}
        other = {
            name: re.compile(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])")
            for name in part
            if name not in plain
        }
        for path, number, text in _search(root, part, roots, whole_word=True):
            if _is_code(path):
                held = plain.intersection(re.findall(r"[A-Za-z0-9_]+", text))
                held.update(name for name, word in other.items() if word.search(text))
                for name in held:
                    hits[name].setdefault(path, []).append(number)
    return hits


def _code_pathspecs(roots: list[str]) -> list[str]:
    """Pathspecs for a search of the code files under the roots: one glob per extension for the
    whole tree, any other root as it was given. A glob added to a file, a pattern or a folder
    named `[id]` matches nothing, so the caller keeps the code files with `_is_code` instead."""
    return [
        spec for root in roots for spec in (_CODE_PATHSPECS if root == "." else [root])
    ]


def _listed(root: Path, pathspecs: list[str]) -> list[str]:
    return _split_nul(
        _git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard", "--", *pathspecs)
    )


def _files(root: Path, pathspecs: list[str]) -> list[str]:
    """The files git lists there that are on disk, a link to a file included: the index still lists
    a folder that was moved away. `os.path`, because `Path.is_file` raises for a file in a folder
    this account may not enter, and one such folder would end the whole run."""
    return [path for path in _listed(root, pathspecs) if os.path.isfile(root / path)]


def _refused(path: Path) -> bool:
    """True for a file this account may not open, a folder it may not enter, and whatever is in one:
    a search passes over it, and git shows a tracked file there as deleted. A link is judged by
    itself: git stores its text, and no search follows it."""
    try:
        mode = path.lstat().st_mode
        if stat.S_ISREG(mode):
            path.open("rb").close()
        elif stat.S_ISDIR(mode):
            os.lstat(f"{path}/.")
    except PermissionError:
        return True
    except OSError:
        pass
    return False


def _closed_folders(root: Path, index: list[str], warned: list[bytes]) -> list[str]:
    """The outermost folders this account may not list or enter. Git exits 0 over them. It warned of
    those it could not list, but not of one that it lists and may not enter, nor of a submodule, so
    each folder of the index (`ls-files --stage`) is entered here. It warns as well of a folder the
    plan names that is not there, which hides nothing."""
    told = set(_CLOSED_FOLDER.findall(b"".join(warned).decode("utf-8", "replace")))
    held: set[str] = set()
    for entry in index:
        path = entry.partition("\t")[2] + ("/" if entry.startswith("160000 ") else "")
        held.update(path[: at.end()] for at in re.finditer("/", path))
    closed: list[str] = []
    for folder in sorted(told | held):
        at = root / folder
        shut = _refused(at) or (folder in told and os.path.isdir(at))
        if shut and not _within(folder, closed):
            closed.append(folder)
    return closed


def _scope(root: Path, pathspecs: list[str], *, code_only: bool = False) -> int:
    """How many files a search opens there: `git grep` follows no symbolic link."""
    return sum(
        not os.path.islink(root / path)
        for path in _files(root, pathspecs)
        if _is_code(path) or not code_only
    )


def _stored_ends(root: Path, path: str, style: str) -> str:
    """The line ends git would store for a new file: `lf` where adding it converts them
    (core.autocrlf, an attribute), else those it has. Git itself is asked, by the id it would give."""
    if style != "crlf":
        return style
    as_it_is = _git(root, "hash-object", "--no-filters", "--", path)
    return "lf" if _git(root, "hash-object", "--", path) != as_it_is else style


# What git reads as a pattern in a path. `?` stands for each, so the caller compares the folder itself.
_PATTERN_SIGNS = re.compile(r"[*?\[\]\\]")
# The answers so far, by folder and ending. None in place of a folder stands for the whole repository.
_Ends = dict[tuple[str | None, str], dict[str, int]]


def _stored_forms(
    root: Path, folder: str | None, ending: str, new: set[str]
) -> dict[str, int]:
    """How many tracked files of an ending git stores with LF and how many with CRLF, in one folder or,
    for None, in the repository. A file of `new` does not count, or two new files would vouch for each
    other, and neither does one that git stores with no line end, with both kinds or as binary."""
    inside = f"{_PATTERN_SIGNS.sub('?', folder)}/" if folder else ""
    start = "**/" if folder is None else inside
    spec = f":(icase,glob){start}*{_PATTERN_SIGNS.sub('?', ending)}"
    forms: dict[str, int] = {}
    for record in _split_nul(_git(root, "ls-files", "--eol", "-z", "--", spec)):
        told, _, other = record.partition("\t")
        form = told.split(" ")[0].removeprefix("i/")
        here = folder is None or other.rpartition("/")[0] == folder
        same = here and Path(other).suffix.lower() == ending and other not in new
        if same and form in ("lf", "crlf"):
            forms[form] = forms.get(form, 0) + 1
    return forms


def _neighbour_ends(
    root: Path, path: str, new: set[str], seen: _Ends
) -> tuple[str, dict[str, int]]:
    """Those counts for the folder of a path, else for the repository, and the words for which. A name
    without an ending is looked up in its folder only."""
    folder, ending = path.rpartition("/")[0], Path(path).suffix.lower()
    for at in (folder, None) if ending else (folder,):
        if (at, ending) not in seen:
            seen[at, ending] = _stored_forms(root, at, ending, new)
        if forms := seen[at, ending]:
            return "the repository" if at is None else "its folder", forms
    return "", {}


def _new_file_ends(
    root: Path, path: str, style: str, new: set[str], seen: _Ends
) -> str | None:
    """What is wrong with a new file's line ends, "" for nothing, and None when no neighbour, or
    neighbours of both kinds, say which are right."""
    where, forms = _neighbour_ends(root, path, new, seen)
    if len(forms) != 1:
        return None
    form = _stored_ends(root, path, style)
    if form in forms:
        return ""
    ((other, count),) = forms.items()
    kind = Path(path).suffix or "such"
    return f"NEW, git would store {form}; the {count} {kind} file(s) of {where} are stored {other}"


def _no_extension_row(file: Path) -> str:
    """A file with no extension: the shell row if its first line starts a shell. A link holds none."""
    first = _stored(file)[:256].split(b"\n")[0]
    return _SHELL_ROW if _SHELL_LINE.match(first) else _NO_EXTENSION


def _said(line: str, commented: bool) -> tuple[str, bool]:
    """What a line says outside HTML comments, "" for nothing, and whether a comment is open at its end.
    `commented` says that one was open before it. A stub that marks a gap (`TODO`) says nothing."""
    text = f"<!--{line}" if commented else line
    said = re.sub(r"<!--.*?(?:-->|$)", "", text).strip()
    if re.match(r"[>*\s-]*TODO\b", said):
        said = ""
    return said, text.rfind("<!--") > text.rfind("-->")


class _Commands(NamedTuple):
    """A Commands section: its file, its lines, and whether it is in plain words, with no code block."""

    source: str
    lines: list[str]
    plain: bool


def _commands(root: Path) -> _Commands | None:
    """The commands in the code blocks of AGENTS.md's Commands section, else of CLAUDE.md's, else the
    first of the two sections that is in plain words: a folder that has no command of its own says so
    in a sentence. An empty section, one of comments and stubs alone, or one whose code block holds no
    command, is none of these."""
    in_words: _Commands | None = None
    for name in ("AGENTS.md", "CLAUDE.md"):
        file = root / name
        if not file.is_file():
            continue
        lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        level = 0
        fence = ""
        commented = False
        blocks = 0
        found: list[str] = []
        words: list[str] = []
        for line in lines:
            mark = line.lstrip()[:3]
            heading = re.match(r"^(#{1,6})\s+(.*)$", line) if not fence else None
            if heading and level == 0 and re.match(r"Commands\b", heading.group(2)):
                level = len(heading.group(1))
            elif heading and level and len(heading.group(1)) <= level:
                break
            elif level and mark in ("```", "~~~") and fence in ("", mark):
                fence = "" if fence else mark
                blocks += 1
            elif level and fence and line.strip() and not line.strip().startswith("#"):
                found.append(line.strip())
            elif level and not fence and not heading:
                said, commented = _said(line, commented)
                words += [said] if said else []
        if found:
            return _Commands(name, found, False)
        if words and not blocks and in_words is None:
            in_words = _Commands(name, words, True)
    return in_words


def _matrix_rows(text: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if (
            len(cells) < 2
            or not cells[0]
            or set(cells[0]) <= set("-: ")
            or cells[0].lower().startswith("code path")
        ):
            continue
        rows.append((cells[0], cells[1]))
    return rows


def _path_regex(token: str) -> re.Pattern[str]:
    body = "[^/]+".join(re.escape(part) for part in re.split(r"\{[^}]*\}", token))
    return re.compile(f"^{body}.*" if token.endswith("/") else f"^{body}$")


def _is_test_path(path: str, entries: list[str] | None) -> bool:
    """The printed rule, or the project's own --tests entries when given (an entry ending in `/`
    covers a directory, one with `*?[` is a pattern, as in --plan)."""
    if entries is not None:
        return any(_covers(entry, path) for entry in entries)
    parts = path.rstrip("/").split("/")
    directory = path.endswith("/")
    if any(part.lower() in _TEST_DIRS for part in (parts if directory else parts[:-1])):
        return True
    return not directory and any(
        fnmatch.fnmatchcase(parts[-1], name) for name in _TEST_NAMES
    )


def _test_rule(root: Path, given: list[str] | None) -> list[str] | None:
    """The --tests entries as git lists them, or None, which stands for the printed rule."""
    return None if given is None else [_as_listed(root, entry) for entry in given]


def _is_assertion(text: str, tokens: list[str]) -> bool:
    line = text.strip()
    if not line or line.startswith(_COMMENT_STARTS):
        return False
    return bool(_ASSERTION.search(line)) or any(token in line for token in tokens)


class _Hunk(NamedTuple):
    """One `-U0` hunk: where it starts in the base and in the work tree, and its changed lines."""

    path: str
    old_line: int
    new_line: int
    removed: list[str]
    added: list[str]


class _Row(NamedTuple):
    """One printed row of section 7: kind, `path:line` in the base, what changed, detail lines."""

    kind: str
    where: str
    what: str
    lines: list[str]


def _read_hunks(diff: str) -> list[_Hunk]:
    """The hunks of a `-U0` diff made with fixed a/ and b/ prefixes, in the diff's own order."""
    hunks: list[_Hunk] = []
    path, in_header = "", False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            path, in_header = "", True
        elif in_header and line.startswith(("--- ", "+++ ")):
            name = line[4:].split("\t")[0]
            path = name[2:] if name != "/dev/null" else path
        elif line.startswith("@@"):
            in_header = False
            found = _HUNK_HEADER.match(line)
            if found is None:
                raise _GitError(f"unreadable hunk header {line[:40]!r}")
            hunks.append(_Hunk(path, int(found[1]), int(found[2]), [], []))
        elif not in_header and hunks and line[:1] in ("-", "+"):
            (hunks[-1].removed if line[0] == "-" else hunks[-1].added).append(line[1:])
    return hunks


def _added_text(
    hunks: list[_Hunk], root: Path, untracked: list[str], rule: list[str] | None
) -> dict[str, deque[tuple[str, int]]]:
    """Every line the diff adds to a code file and every line of an untracked test file, by its
    stripped text, with the place it was added at."""
    pool: dict[str, deque[tuple[str, int]]] = defaultdict(deque)
    for path, number, text in _added_lines(hunks, root, untracked, rule):
        pool[text.strip()].append((path, number))
    return pool


def _added_lines(
    hunks: list[_Hunk],
    root: Path,
    untracked: list[str],
    rule: list[str] | None,
    *,
    tests_only: bool = True,
) -> Iterator[tuple[str, int, str]]:
    """Path, line and text of what `_added_text` holds, in the order of the diff; of every new code file,
    and not of tests alone, where `tests_only` is off."""
    for hunk in hunks:
        if Path(hunk.path).suffix.lower() in _CODE_EXTENSIONS:
            for offset, text in enumerate(hunk.added):
                if text.strip():
                    yield hunk.path, hunk.new_line + offset, text
    for path in untracked:
        file = root / path
        if (
            Path(path).suffix.lower() in _CODE_EXTENSIONS
            and (not tests_only or _is_test_path(path, rule))
            and _holds_lines(file)
        ):
            data = file.read_bytes()
            if b"\0" in data[:8000]:
                continue
            for number, text in enumerate(
                data.decode("utf-8", "replace").splitlines(), start=1
            ):
                if text.strip():
                    yield path, number, text


def _is_off_mark(text: str, path: str) -> bool:
    line = text.strip()
    if line.startswith(_COMMENT_STARTS) and not line.startswith("#["):
        return False
    ruby = path.lower().endswith(".rb") and _RUBY_OFF_MARK.match(line)
    return bool(ruby or _OFF_MARK.search(line))


def _past_brackets(text: str, at: int, still: int) -> tuple[int, int]:
    """The column behind the bracket that closes the last of the `still` open ones, and 0; else the line's
    end and how many stay open. A bracket in a text between quotes does not count."""
    for found in _BRACKET_OR_TEXT.finditer(text, at):
        if found[0] in ("(", "[", "{"):
            still += 1
        elif found[0] in (")", "]", "}"):
            still -= 1
            if still <= 0:
                return found.end(), 0
    return len(text), still


def _tests_in(lines: list[str]) -> set[str]:
    """The name of each test that the lines of a file open, but for one in a block comment that starts on a
    line of its own."""
    names: set[str] = set()
    said = False  # by an attribute, on this line or above it, that the next function is a test
    still = 0  # open brackets of an attribute below the one that said so
    hidden = False  # by a block comment
    ends = max((n for n, text in enumerate(lines) if "*/" in text), default=0)
    for number, text in enumerate(lines):
        if hidden:
            hidden = "*/" not in text
            continue
        if still and _TEST_ATTRIBUTE.match(
            text.lstrip()
        ):  # the next test: one never closed
            said, still = False, 0
        at, still = _past_brackets(text, 0, still) if still else (0, 0)
        while not still and (mark := _ATTRIBUTE.match(text, at)):
            start, at = at, mark.end()
            if text[at : at + 1] in ("(", "["):
                at, still = _past_brackets(text, at, 0)
            said = said or _TEST_ATTRIBUTE.search(text, start, at) is not None
        text = text[at:]
        opened = text.lstrip()
        hidden = opened.startswith("/*") and "*/" not in opened and number < ends
        still = still if said else 0
        if still or not opened or opened.startswith(_COMMENT_STARTS):
            continue
        if found := _TEST_NAME.match(text):
            names.add(found["name"] or _ESCAPED_QUOTE.sub("", found["text"]))
        elif said and (opened := _BEFORE_BRACKET.search(text)):
            names.add(opened[1])
        said = False
    return names


def _print_tests_gone(
    root: Path, hunks: list[_Hunk], untracked: list[str], read: list[str]
) -> None:
    """One line for each test file of `read` with the tests that it held at the base and holds no more, but
    for those that another one gained: they moved there, and are only counted."""
    lost: dict[str, set[str]] = {}
    new: dict[str, int] = {}
    gained: set[str] = set()
    for path in read:
        file = root / path
        data = file.read_bytes() if _holds_lines(file) else b""
        now = data.decode("utf-8", "replace").split("\n")
        before = [] if path in untracked else list(now)
        # Its lines at the base are those it has now with each hunk taken back, the last one first.
        for hunk in reversed([hunk for hunk in hunks if hunk.path == path]):
            at = hunk.new_line - (1 if hunk.added else 0)
            before[at : at + len(hunk.added)] = hunk.removed
        here, there = _tests_in(now), _tests_in(before)
        lost[path], new[path] = there - here, len(here - there)
        gained |= here - there
    for path, names in lost.items():
        if gone := [f'"{harmless(_clip(name))}"' for name in sorted(names - gained)]:
            rest = len(gone) - _TESTS_NAMED
            more = f" and {rest} more" if rest > 0 else ""
            print(
                f"tests gone or renamed\t{harmless(path)}\t{', '.join(gone[:_TESTS_NAMED])}{more}"
                f"\t{new[path]} new in this file"
            )
    if moved := sum(len(names & gained) for names in lost.values()):
        print(f"tests that another changed test file holds now: {moved}")


def _muting(text: str) -> str:
    """The comment by which a line silences a check, from its sign to its end, or "" for none."""
    mark = _MUTE.search(text)
    said, end, _ = text[mark.start() :].partition("*/") if mark else ("", "", "")
    return f"{said}{end}".strip()


def _print_silenced(
    report: _Report,
    hunks: list[_Hunk],
    added: Iterable[tuple[str, int, str]],
    max_rows: int,
) -> None:
    """Each comment by which the change newly silences a linter, a type checker or a scanner, one row for the
    same words in one file. One whose words the same hunk took out is not new: its line changed around it.
    One whose whole line went from another place moved, and is only counted. Blanks make no difference."""
    new: dict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
    for path, number, text in added:
        if said := _muting(text):
            new[path][number] = said, "".join(text.split())
    left: Counter[str] = Counter()
    for hunk in hunks:
        lost = [text for text in hunk.removed if _muting(text)]
        here = new[hunk.path]
        stay: dict[str, deque[int]] = defaultdict(deque)
        for number in range(
            hunk.new_line, hunk.new_line + len(hunk.added) * bool(lost)
        ):
            if number in here:
                stay["".join(here[number][0].split())].append(number)
        for text in lost:
            line = "".join(text.split())
            if same := stay["".join(_muting(text).split())]:
                # Of several, the line most like it from its start on; twenty are looked at.
                alike = {
                    n: len(os.path.commonprefix((here[n][1], line)))
                    for n in islice(same, 20)
                }
                stayed = max(alike, key=lambda n: alike[n])
                same.remove(stayed)
                del here[stayed]
            else:
                left[line] += 1
    moved, rows = 0, list[str]()
    placed: dict[tuple[str, str], list[int]] = defaultdict(list)
    for path, here in new.items():
        for number, (said, line) in here.items():
            if left[line]:
                left[line] -= 1
                moved += 1
            else:
                placed[path, said].append(number)
    for (path, said), lines in placed.items():
        times = len(lines)
        behind = [" ".join(part.split()) for part in _MUTE.split(said)]
        words = ["no reason"] if all(map(_ONLY_RULES.fullmatch, behind)) else []
        words += ["whole file"] if _WHOLE_FILE.search(said) else []
        words += [f"{times} times in this file"] if times > 1 else []
        told = f"\t{', '.join(words)}" if words else ""
        rows.append(
            f"silenced\t{harmless(path)}:{lines[0]}\t{harmless(_clip(said))}{told}"
        )
    shown = rows[: max(max_rows, 0)]
    for row in shown:
        print(row)
    if moved:
        print(f"comments that silence a check and only moved: {moved}")
    if len(rows) > len(shown):
        report.fail(
            f"test changes: {len(rows) - len(shown)} more comment(s) that silence a check not listed "
            f"(--max-rows {max_rows})"
        )


def _print_off_marks(
    report: _Report,
    hunks: list[_Hunk],
    added: Iterable[tuple[str, int, str]],
    read: set[str],
    deleted: set[str],
    max_rows: int,
) -> None:
    """Each mark in `read`, the changed test files, that switches a test off and that the change
    adds. One added mark answers one identical removed one, also of a test file in `deleted` (the
    old name of a renamed one is such a file), and is printed with that place: in most languages the
    line does not name its test, so the same words can have moved with it or stand on another one."""
    gone: dict[str, deque[tuple[str, int]]] = defaultdict(deque)
    for hunk in hunks:
        if hunk.path in read or hunk.path in deleted:
            for number, text in enumerate(hunk.removed, hunk.old_line):
                if _is_off_mark(text, hunk.path):
                    gone[text.strip()].append((hunk.path, number))
    lost = {text: len(places) for text, places in gone.items()}
    alone: list[str] = []
    paired: list[str] = []
    for path, number, text in sorted(added):
        if path not in read or not _is_off_mark(text, path):
            continue
        row = f"{harmless(path)}:{number}\t{harmless(_clip(text.strip()))}"
        place = _take(gone, text)
        if place is None:
            alone.append(f"switched off\t{row}")
        else:
            others = lost[text.strip()] - 1
            more = f" and {others} other place(s)" if others else ""
            paired.append(
                f"switched off?\t{row}\tidentical text removed at {harmless(place)}{more} in the base"
            )
    marks = alone + paired
    listed = marks[: max(max_rows, 0)]
    for mark in listed:
        print(mark)
    print(
        f"added marks that switch a test off: {len(marks)} (switched off {len(alone)}, "
        f"switched off? {len(paired)}) in {len(read)} changed test file(s) read"
    )
    if len(marks) > len(listed):
        report.fail(
            f"test changes: {len(marks) - len(listed)} more mark(s) not listed "
            f"(--max-rows {max_rows})"
        )


def _take(pool: dict[str, deque[tuple[str, int]]], text: str) -> str | None:
    """The place in `pool` of an identical line, used up so that one added line answers one removed
    line."""
    places = pool.get(text.strip())
    if not places:
        return None
    path, number = places.popleft()
    return f"{path}:{number}"


def _clip(text: str) -> str:
    return text if len(text) <= _ROW_WIDTH else text[: _ROW_WIDTH - 3] + "..."


def _hunk_rows(
    path: str,
    hunks: list[_Hunk],
    pool: dict[str, deque[tuple[str, int]]],
    tokens: list[str],
) -> tuple[list[_Row], int]:
    """One row per hunk that removes an assertion line, and the count of the other removed lines."""
    rows: list[_Row] = []
    other = 0
    for hunk in hunks:
        gone = [
            (hunk.old_line + index, text.strip())
            for index, text in enumerate(hunk.removed)
            if _is_assertion(text, tokens)
        ]
        other += sum(
            1
            for text in hunk.removed
            if text.strip() and not _is_assertion(text, tokens)
        )
        if not gone:
            continue
        places = [_take(pool, text) for _, text in gone]
        unmatched = places.count(None)
        if not unmatched:
            kind = "MOVED?"
            where = ", ".join(place for place in places[:3] if place)
            more = f" and {len(places) - 3} more" if len(places) > 3 else ""
            what = f"{len(gone)} assertion line(s) removed, identical text added at {where}{more}"
        elif hunk.added:
            kind = "CHANGED"
            what = f"{len(gone)} assertion line(s) removed, {len(hunk.added)} line(s) added"
        else:
            kind = "REMOVED"
            what = f"{len(gone)} assertion line(s) removed, nothing added"
        shown = [
            f"- {_clip(text)}"
            + (f" (identical text added at {place})" if place and unmatched else "")
            for (_, text), place in zip(gone, places, strict=True)
        ]
        lines = shown[:_ROW_LINES]
        if len(shown) > _ROW_LINES:
            lines.append(
                f"... and {len(shown) - _ROW_LINES} more removed assertion line(s)"
            )
        if kind == "CHANGED":
            lines += [f"+ {_clip(text.strip())}" for text in hunk.added[:3]]
            if len(hunk.added) > 3:
                lines.append(f"... and {len(hunk.added) - 3} more added line(s)")
        # A token the session named itself is never questioned.
        asked = [text for _, text in gone if not any(token in text for token in tokens)]
        weak = sum(not _is_assertion(_NAME_ONLY.sub("", text), []) for text in asked)
        if weak:
            lines.append(
                f"NOTE: {weak} of {len(gone)} hold no assertion word but a name such as expected: a value, or the project's own check; open each"
            )
        rows.append(_Row(kind, f"{path}:{gone[0][0]}", what, lines))
    return rows, other


def _deleted_row(
    path: str,
    hunks: list[_Hunk],
    pool: dict[str, deque[tuple[str, int]]],
    tokens: list[str],
) -> _Row:
    gone = [
        text for hunk in hunks for text in hunk.removed if _is_assertion(text, tokens)
    ]
    again = sum(1 for text in gone if _take(pool, text) is not None)
    what = f"{len(gone)} assertion line(s) in the deleted file, {again} of {len(gone)} added again as identical text"
    return _Row("DELETED", path, what, [])


def _lost_lines(count: tuple[str, str] | None) -> bool:
    """True unless the diff stat says a path lost no line (`-` is a file git counted as binary)."""
    return count is not None and count[1] != "0"


def _held_tests(root: Path, rule: list[str] | None) -> int:
    return sum(_is_test_path(path, rule) for path in _files(root, []))


def _test_changes(
    report: _Report,
    root: Path,
    args: argparse.Namespace,
    tracked: list[tuple[str, str]],
    untracked: list[str],
    counts: dict[str, tuple[str, str]],
    entries: list[str] | None,
    outside: list[str] | None,
) -> None:
    """Section 7: the census of changed test paths, the plan over test paths only, one row for
    each hunk that removes or changes an assertion in an edited test or a shared test helper, the tests
    that are gone, the checks that were silenced and the tests that were switched off.
    `entries` is the plan read in main() (None when there is none or it was unreadable), and
    `outside` the changed paths it does not cover (None unless the plan is in effect)."""
    rule = _test_rule(root, args.tests)
    tokens: list[str] = args.assertion
    print(
        "test paths: "
        + (f"--tests entries only: {harmless(', '.join(rule))}" if rule else _TEST_RULE)
    )
    letters = {path: letter for letter, path in tracked}
    every = sorted(set(letters) | set(untracked))
    if rule:
        given: list[str] = args.tests or []
        known = [*_files(root, []), *every, *(outside or [])]
        for raw, entry in zip(given, rule, strict=True):
            if (
                not _other_repository(root, raw)
                and not _in_any(entry, known)
                and not report.hides(entry)
            ):
                report.fail(
                    f"test scope: no file git lists and no changed path matches --tests {raw} "
                    "(missing, empty, git-ignored, a link to a folder, or not written as in "
                    "--plan), so nothing there was counted"
                )
    changed = [path for path in every if _is_test_path(path, rule)]
    added = sum(1 for path in changed if letters.get(path, "?") in ("A", "?"))
    deleted = sum(1 for path in changed if letters.get(path) == "D")
    plus = minus = binary = 0
    for path in changed:
        more, fewer = counts.get(path, ("0", "0"))
        if more == "-":
            binary += 1
        else:
            plus, minus = plus + int(more), minus + int(fewer)
    try:
        held = str(_held_tests(root, rule))
    except _GitError as exc:
        report.fail(f"test changes: the test paths could not be listed ({exc})")
        held = "an unknown number of"
    print(
        f"census: {len(changed)} of {len(every)} changed path(s) are test paths "
        f"({added} added, {len(changed) - added - deleted} modified, {deleted} deleted; "
        f"+{plus} -{minus} lines{f', {binary} binary' if binary else ''}); "
        f"the repository holds {held} test path(s)"
    )
    readable = [p for p in changed if Path(p).suffix.lower() in _CODE_EXTENSIONS]
    print(
        f"read: {len(readable)} of {len(changed)} changed test path(s) have a code extension; "
        f"{len(changed) - len(readable)} not read"
    )

    if args.plan is None:
        print(
            "plan: comparison over test paths not run (no --plan given; counted once, in section 2)"
        )
    elif entries is None or outside is None:
        print(
            "plan: comparison over test paths not run (the plan was unreadable, see section 2)"
        )
    else:
        planned = [entry for entry in entries if _is_test_path(entry, rule)]
        elsewhere = sum(1 for path in outside if _is_test_path(path, rule))
        idle = [
            entry
            for entry in planned
            if not _in_any(entry, changed)
            and not report.hides(entry)
            and not _in_inner_repository(root, entry)
        ]
        print(f"plan: {len(planned)} of {len(entries)} plan path(s) are test paths")
        print(
            f"changed test paths not in plan: {elsewhere} (not listed; run without --plan to list them)"
        )
        print(
            f"planned test paths not changed ({len(idle)}): {harmless(', '.join(sorted(idle))) or 'none'}"
        )

    try:
        hunks = _read_hunks(_code_diff(root, args.base))
    except _GitError as exc:
        report.fail(f"test changes: the diff could not be read ({exc})")
        hunks = None
    if hunks is not None:
        if outside is not None:
            # Under a plan only its own paths' hunks are read, so a removed assertion is never
            # matched as MOVED? to identical text in a file outside it.
            kept = set(every)
            hunks = [hunk for hunk in hunks if hunk.path in kept]
        pool = _added_text(hunks, root, untracked, rule)
        rows: list[_Row] = []
        other: dict[str, int] = {}
        unread: list[str] = []
        modified_read = deleted_read = 0
        for path in readable:
            letter = letters.get(path, "?")
            if letter in ("A", "?"):
                continue
            mine = [hunk for hunk in hunks if hunk.path == path]
            if not mine and _lost_lines(counts.get(path)):
                unread.append(path)
                continue
            if letter == "D":
                deleted_read += 1
                rows.append(_deleted_row(path, mine, pool, tokens))
            else:
                modified_read += 1
                found, other[path] = _hunk_rows(path, mine, pool, tokens)
                rows += found
        listed = rows[: max(args.max_rows, 0)]
        if rows:
            print(
                "columns: kind, where (path:line in the base), what changed, what covers it now, "
                'a broken version that passes the old test and fails the new one (or "none")'
            )
        for row in listed:
            print(
                f"{row.kind}\t{harmless(row.where)}\t{harmless(row.what)}\tUNKNOWN\tUNKNOWN"
            )
            for line in row.lines:
                print(f"  {harmless(line)}")
        if rows:
            kinds = ", ".join(
                f"{kind} {sum(1 for row in rows if row.kind == kind)}"
                for kind in _ROW_KINDS
            )
            print(
                f"rows: {len(rows)} ({kinds}) over {modified_read} modified and "
                f"{deleted_read} deleted test file(s) read"
            )
        elif changed:
            print(
                f"no rows: {modified_read} modified and {deleted_read} deleted test file(s) read, "
                "none removes or changes an assertion line"
            )
        else:
            print("no rows: no test path changed")
        if len(rows) > len(listed):
            report.fail(
                f"test changes: {len(rows) - len(listed)} more row(s) not listed "
                f"(--max-rows {args.max_rows})"
            )
        if unread:
            more = f" and {len(unread) - 5} more" if len(unread) > 5 else ""
            report.fail(
                f"test changes: {len(unread)} changed test file(s) lost lines in the diff stat but "
                f"git printed no hunk for them, so they were not read (they may have changed while "
                f"this ran; run it again): {', '.join(unread[:5])}{more}"
            )
        counted = sorted((path, count) for path, count in other.items() if count)
        for path, count in counted:
            print(f"other removed lines: {harmless(path)}\t{count}")
        if not counted:
            print(
                f"other removed lines: none in {modified_read} modified test file(s) read"
            )
        alive = {path for path in readable if letters.get(path) != "D"}
        _print_tests_gone(root, hunks, untracked, readable)
        every_line = _added_lines(hunks, root, untracked, rule, tests_only=False)
        _print_silenced(report, hunks, every_line, args.max_rows)
        _print_off_marks(
            report,
            hunks,
            _added_lines(hunks, root, untracked, rule),
            alive - set(unread),
            set(readable) - alive,
            args.max_rows,
        )
    print(
        "LIMIT: a line is an assertion when it holds a token (assert*, expect*, should, .toX(, "
        "t.Error or t.Fatal calls, raises, all matched case-sensitively, plus each --assertion: "
        "a capitalised form such as Assert.Equal( needs --assertion Assert., and a project "
        "directory such as MyApp.Tests/ is a test path only through --tests) and is not a "
        "comment, so a "
        "data-driven pin, an assertion built by a helper and the later lines of a multi-line "
        "assertion are seen by their token lines only (a needle table shows in the other removed "
        "lines count: open it by hand); stronger or weaker is not judged. MOVED? means identical text was "
        "added elsewhere, not that it still guards the same thing; what covers it now and the broken version "
        "are for the review to fill in and stay UNKNOWN until read.\n"
        "LIMIT: a mark that switches a test off (skip, xfail, only, Ignore and the like) is seen in its usual "
        "forms; a test switched off by a setting, a condition, a build tag, a return above its checks, a "
        "later definition of its name or a file name is not, nor is a raised limit or a rule switched off in "
        "a settings file, nor a mark whose own line stayed while the test under it was deleted. switched "
        "off? means an identical mark was removed at the place named, not that it stood on the same test: "
        "read the test at both places.\n"
        "LIMIT: a gone test is known by the name on its own line, or behind or below an attribute, so a "
        "renamed one counts as gone; one of two that share a name does not, and neither does one whose cases "
        "stand before its name (it.each(...)), a sub-test (t.Run) or one named by a constant.\n"
        "LIMIT: a comment that silences a check is listed for every changed code file, also inside a text, in "
        "the forms of noqa, type: ignore, pyright: ignore, mypy: ignore-errors, nosec, pylint: disable, "
        "eslint-disable, @ts-ignore, @ts-expect-error, @ts-nocheck, nolint, NOSONAR, rubocop: disable and "
        "#pragma warning disable; another tool's (nosemgrep, biome-ignore, pragma: no cover, istanbul "
        "ignore) and an attribute that silences one are not."
    )


def _token(value: str) -> str:
    if not value:
        raise argparse.ArgumentTypeError("an assertion token cannot be empty")
    return value


def _name(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError(
            "a name cannot be blank, as a variable that is not set gives it"
        )
    return value


def _entry(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError(
            "a path cannot be blank, as a variable that is not set gives it"
        )
    return value


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the last value
    silently, so `--roots src --roots lib` would search `lib` alone."""

    given = False

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if self.given:
            every = ", with every path after it" if self.nargs else ""
            parser.error(f"argument {option_string}: given twice; pass it once{every}")
        self.given = True
        setattr(namespace, self.dest, values)


class _Parser(argparse.ArgumentParser):
    """Refuses an argument as argparse does, with what it quotes made harmless."""

    def error(self, message: str) -> NoReturn:
        super().error(harmless(message))


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = _Parser(description="Print the post-task review's mechanical checks.")
    parser.add_argument("--base", action=_Once)
    parser.add_argument("--tip", action=_Once)
    parser.add_argument("--plan", action=_Once)
    parser.add_argument("--symbol", action="append", default=[], type=_name)
    parser.add_argument("--roots", nargs="+", default=["."], type=_entry, action=_Once)
    parser.add_argument("--matrix", action=_Once)
    parser.add_argument("--max-symbols", type=int, default=150, action=_Once)
    parser.add_argument("--max-files", type=int, default=15, action=_Once)
    parser.add_argument("--tests", nargs="+", type=_entry, action=_Once)
    parser.add_argument("--assertion", action="append", default=[], type=_token)
    parser.add_argument("--max-rows", type=int, default=40, action=_Once)
    return parser.parse_args(argv)


class _Tip(NamedTuple):
    """The change that --tip names, laid out in a folder of its own."""

    root: Path
    base: str  # the commit it starts from
    told: list[str]  # what the header says of it, and of the work that is not in it


def _one_id(root: Path, name: str, kind: str) -> str | None:
    """The id of the commit or the tree that `name` stands for, None when it stands for none."""
    asked = (
        "rev-parse",
        "--verify",
        "--quiet",
        "--end-of-options",
        f"{name}^{{{kind}}}",
    )
    return _git(root, *asked, ok=(0, 1, 128)).decode().strip() or None


def _where_head_left(root: Path) -> tuple[str, str] | None:
    """The commit where HEAD left the default branch of `origin`, as `review_weight.size_base` finds it,
    and that branch with the number of commits since; None where git does not know the branch, or HEAD
    shares no commit with it, as in a shallow clone."""
    asked = ("for-each-ref", "--format=%(symref)", "refs/remotes/origin/HEAD")
    branch = _git(root, *asked, ok=(0, 128)).decode("utf-8", "replace").strip()
    if not branch.startswith("refs/remotes/origin/"):
        return None
    parted = _git(root, "merge-base", "HEAD", branch, ok=(0, 1, 128)).decode().strip()
    if not parted:
        return None
    since = _git(root, "rev-list", "--count", f"{parted}..HEAD").decode().strip()
    return parted, f"{branch.removeprefix('refs/remotes/')} ({since} commit(s) since)"


def _names(paths: list[str]) -> str:
    return ", ".join(paths[:12]) + (", ..." if paths[12:] else "")


def _lay_out(root: Path, base: str, tip: str, folder: Path) -> _Tip:
    """The files of `tip` in `folder`, as the working tree of a repository that borrows this one's
    objects and stands on the base, so that every section reads them as it reads a checkout.

    Nothing is written in the repository itself, not even a worktree's record. The copy has no hooks and
    no program that watches it, and its own attributes, which win over the project's, convert nothing and start no filter program,
    so its files are the bytes that git holds."""
    start = _one_id(root, base, "commit")
    if start is None:
        raise _GitError(f"base ref '{base}' does not resolve to a commit")
    commit = _one_id(root, tip, "commit") if tip.strip() else None
    tree = _one_id(root, tip, "tree") if tip.strip() else None
    if tree is None:
        raise _GitError(f"--tip '{tip}' names no commit and no tree")
    whole = commit or tree
    told = [f"tip={tip} ({whole[:7]})"]
    if commit is not None:
        parted = _git(root, "merge-base", start, commit, ok=(0, 1)).decode().strip()
        if not parted:
            raise _GitError(
                f"base ref '{base}' and --tip '{tip}' have no commit in common"
            )
        if parted != start:
            told.append(
                f"NOTE: '{base}' has moved on; the change is read from {parted[:7]}, where the two parted"
            )
            start = parted
    objects = root / _git(root, "rev-parse", "--git-path", "objects").decode().strip()
    # An empty template: the user's own could bring hooks with it. And a folder that is not there for the
    # hooks, in every call: a `core.hooksPath` in the user's own settings holds in a new repository too.
    hooks = os.fspath(folder / ".git" / "no-hooks")
    _git(folder, "-c", f"core.hooksPath={hooks}", "init", "-q", "--template=")
    borrowed = folder / ".git" / "objects" / "info"
    borrowed.mkdir(parents=True, exist_ok=True)
    (borrowed / "alternates").write_text(
        f"{objects.resolve().as_posix()}\n", encoding="utf-8", newline="\n"
    )
    for key, value in (
        ("core.hooksPath", hooks),
        ("core.fsmonitor", "false"),
        ("core.autocrlf", "false"),
        ("core.longpaths", "true"),
    ):
        _git(folder, "config", key, value)
    (folder / ".git" / "info").mkdir(exist_ok=True)
    (folder / ".git" / "info" / "attributes").write_text(
        "* -text -filter -ident !working-tree-encoding\n",
        encoding="utf-8",
        newline="\n",
    )
    _git(folder, "update-ref", "--no-deref", "HEAD", start)
    _git(folder, "read-tree", "--reset", "-u", tree)

    held = set(_split_nul(_git(root, "ls-tree", "-r", "-z", "--name-only", tree)))
    names = ("diff", "--no-renames", "--name-only", "-z")
    reviewed = set(_split_nul(_git(root, *names, start, tree, "--")))
    unlike = set(_split_nul(_git(root, *names, tree, "--")))
    new = set(
        _split_nul(_git(root, "ls-files", "-z", "--others", "--exclude-standard"))
    )
    # `git diff` never reads an untracked file, so one that the tip holds counts as taken away there: it is
    # unlike the tip's unless its bytes are the same.
    unlike -= {path for path in new & held if _same_as(root, tree, path)}
    open_work = set(_split_nul(_git(root, *names, "HEAD", "--"))) | new
    left = sorted(open_work - reviewed)
    told.append(
        f"left out: {len(left)} path(s) with uncommitted work in this folder that the reviewed "
        f"change does not hold{': ' + _names(left) if left else ''}"
    )
    since = sorted(open_work & reviewed & unlike)
    if since:
        told.append(
            f"NOTE: edited since, and read here as the change has them: {_names(since)}"
        )
    return _Tip(folder, start, told)


def _same_as(root: Path, tree: str, path: str) -> bool:
    """Whether the file on disk is stored as the blob that `tree` has at `path`."""
    try:
        now = _git(root, "hash-object", "--", path)
    except _GitError:
        return False
    return (
        now.decode().strip()
        == _git(root, "rev-parse", f"{tree}:{path}").decode().strip()
    )


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    if args.tip is None:
        return _review(args, None)
    if args.base is None:
        args.base = "HEAD"
    report = _Report()
    with tempfile.TemporaryDirectory(
        prefix="review-", ignore_cleanup_errors=True
    ) as made:
        try:
            top = _git(None, "rev-parse", "--show-toplevel").decode("utf-8").strip()
            tip = _lay_out(Path(top), args.base, args.tip, Path(os.path.realpath(made)))
        except (_GitError, OSError) as exc:
            report.fail(f"the change that --tip names could not be read ({exc})")
            return report.finish(0, 0)
        args.base = tip.base
        return _review(args, tip)


def _review(args: argparse.Namespace, tip: _Tip | None) -> int:
    report = _Report()
    warned: list[bytes] = []
    # It may name the project's own git folder, which cannot be told from a hook's of another one.
    unused = "; GIT_DIR is set and is not used" if "GIT_DIR" in os.environ else ""
    try:
        at = None if tip is None else tip.root
        root = Path(_git(at, "rev-parse", "--show-toplevel").decode("utf-8").strip())
    except _GitError as exc:
        report.fail(f"not inside a git work tree ({exc}){unused}")
        return report.finish(0, 0)
    left, start = None, ""
    if args.base is None:
        left = _where_head_left(root)
        args.base = left[0] if left else "HEAD"
        start = (
            f", where HEAD left {left[1]}"
            if left
            else "; where HEAD left the default branch of origin is not known, so committed work is "
            "not in this list: pass --base <commit before the work>"
        )
    try:
        sha = (
            _git(root, "rev-parse", "--verify", "--quiet", f"{args.base}^{{commit}}")
            .decode()
            .strip()
        )
        status = _split_nul(
            _git(root, "diff", "--no-renames", "--name-status", "-z", args.base, "--")
        )
        numstat = _split_nul(
            _git(root, "diff", "--no-renames", "--numstat", "-z", args.base, "--")
        )
        others = ("ls-files", "-z", "--others", "--exclude-standard")
        untracked = _split_nul(_git(root, *others, warned=warned))
        index = _split_nul(_git(root, "ls-files", "-z", "--stage"))
    except _GitError as exc:
        report.fail(
            f"base ref '{args.base}' does not resolve to a commit, or git failed ({exc}); pass --base <ref>{unused}"
        )
        return report.finish(0, 0)
    shown = sha[:7] if left else args.base
    header = f"review_core: base={shown}{'' if left else f' ({sha[:7]})'}{start}"
    print(harmless(f"{header}{' ' + tip.told[0] if tip else ''}{unused}"))
    for line in tip.told[1:] if tip else ():
        print(harmless(line))

    tracked = [(status[i], status[i + 1]) for i in range(0, len(status) - 1, 2)]
    # Every new file, one outside a plan too: section 4 holds none of them against another.
    new_files = {path for letter, path in tracked if letter == "A"} | set(untracked)
    entries: list[str] | None = None
    planned: list[str] = []
    forbidden: list[_Said] = []
    unclear: list[_Said] = []
    about: list[str] = []
    relative: set[str] = set()
    other: list[tuple[int, str]] = []
    known: set[str] = set()
    unreadable: OSError | None = None
    plan_name = ""
    if args.plan is not None:
        plan_name = Path(args.plan).name
        try:
            known = {path for _, path in tracked} | set(untracked)
            known |= {entry.partition("\t")[2] for entry in index}
            plan = _read_plan(Path(args.plan), root, known)
            entries, planned, forbidden, unclear, about, relative, other = plan
        except OSError as exc:
            unreadable = exc
        except (
            UnicodeDecodeError
        ) as exc:  # a UTF-16 plan, from Windows PowerShell's `>`
            unreadable = OSError(
                0, f"not UTF-8 text ({exc.reason}); save the plan as UTF-8"
            )
    # A readable plan scopes every section: the tracked diff and the untracked files it covers, plus
    # the git-ignored files it covers, read as new files. Every other changed path is only counted.
    outside: list[str] | None = None
    ignored: list[str] = []
    local: list[str] = []
    beyond: list[str] = []
    unlisted: _GitError | None = None
    if entries is not None:
        outside = sorted(
            path
            for path in {path for _, path in tracked} | set(untracked)
            if not _in_plan(entries, path)
        )
        tracked = [(ltr, path) for ltr, path in tracked if _in_plan(entries, path)]
        untracked = [path for path in untracked if _in_plan(entries, path)]
        local = [entry for entry in entries if _in_work_tree(entry)]
        beyond = [entry for entry in entries if entry not in local]
        for group in _git_calls(local):
            try:
                listed = _git(
                    root,
                    "ls-files",
                    "-z",
                    "--others",
                    "--ignored",
                    "--exclude-standard",
                    "--",
                    *group,
                    warned=warned,
                )
                found = {path for path in _split_nul(listed) if _in_plan(entries, path)}
                ignored = sorted(found | set(ignored))
            except _GitError as exc:
                unlisted = exc
        untracked = sorted(set(untracked) | set(ignored))
    changed = sorted({path for _, path in tracked} | set(untracked))
    deleted = {path for letter, path in tracked if letter == "D"}
    # Git shows a tracked file in a folder this account may not enter as deleted, a guess.
    locked = {path for path in changed if _refused(root / path)}
    # A submodule or a clone that git lists as one path: a folder, which no section can read.
    whole = {
        path
        for path in changed
        if path not in deleted | locked
        and not (root / path).is_symlink()
        and (root / path).is_dir()
    }
    unopened = whole | locked
    tracked = [(letter, path) for letter, path in tracked if path not in unopened]
    untracked = [path for path in untracked if path not in unopened]
    ignored = [path for path in ignored if path not in unopened]
    changed = [path for path in changed if path not in unopened]
    # A closed folder can hide a change and a reader alike, so it counts where either is looked for.
    places = ["."] if entries is None else local
    # A root counts as typed too: nobody can say whether a link stands before a `..` in a closed one.
    looked = [*places, *(_from_root(root, Path(at)).as_posix() for at in args.roots)]
    looked += [_root_to_git(root, at) for at in args.roots]
    closed = [
        folder
        for folder in _closed_folders(root, index, warned)
        if any(_leads_to(at, folder) for at in looked)
    ]
    report.locked = sorted([*closed, *(p for p in locked if not _within(p, closed))])
    # The task's own work may be in there.
    unknown = any(report.hides(at) for at in places)
    changed_set = set(changed)
    present = [path for path in changed if path not in deleted]

    report.open(1, "Changed files")
    for letter, path in sorted(tracked, key=lambda item: item[1]):
        print(f"{letter}\t{harmless(path)}")
    for path in sorted(untracked):
        print(
            f"!\t{harmless(path)}\tignored (not diffed)"
            if path in ignored
            else f"?\t{harmless(path)}"
        )
    if outside is None:
        print(
            f"changed: {len(changed)} ({len(tracked)} tracked, {len(untracked)} untracked) "
            f"of {len(index)} tracked and {len(untracked)} untracked files"
        )
    else:
        print(
            f"changed: {len(changed)} in the plan ({len(tracked)} tracked, "
            f"{len(untracked) - len(ignored)} untracked, {len(ignored)} git-ignored); "
            f"outside the plan: {len(outside)} changed path(s), not listed "
            "(run without --plan to list them)"
        )
    for entry in beyond:
        print(
            f"NOTE: plan entry outside the work tree, not looked up in it: {harmless(entry)}"
        )
    asked: list[str] = [*local, *beyond, *args.roots, *(args.tests or [])]
    homes = {f"{path.rstrip('/')}/" for path in whole}
    homes |= {home for path in asked if (home := _other_repository(root, path))}
    if homes:
        report.fail(
            "changed files: a changed or a given path is in a repository of its own, which no "
            f"section here reads: {', '.join(sorted(homes))}; run this script there, and here on "
            "this repository's own paths"
        )
    if report.locked:
        more = ", ..." if report.locked[12:] else ""
        report.fail(
            f"changed files: this account may not open {len(report.locked)} path(s), so no section "
            f"here reads them or finds a reader in them: {', '.join(report.locked[:12])}{more}"
        )
    unread: list[str] = []
    if args.plan is None:
        try:
            unread = [name for name in _ignored_repositories(root) if name not in homes]
        except (_GitError, OSError) as exc:
            report.fail(
                f"changed files: git-ignored folders could not be searched ({exc})"
            )
    if unread:
        told = (
            f"{len(unread)} in git-ignored folders, each a repository of its own, which no section "
            f"here reads: {', '.join(unread[:12])}{', ...' if unread[12:] else ''}; run this script "
            "in each one the task changed, or say in the review that it changed none"
        )
        if changed or homes:
            print(f"NOTE: not read: {harmless(told)}")
        else:
            report.fail(f"changed files: nothing differs here; not read: {told}")
    if not changed and not whole:
        scope = "nothing the plan covers differs" if outside else "nothing differs"
        seen = " in what this account may open" if unknown else ""
        told = (
            f"{scope} from {shown}{seen}; if the work is already committed, pass --base <commit before "
            f"the work>; if it is in a commit this working tree does not hold {_ELSEWHERE}"
        )
        if not outside and not args.symbol:
            report.fail(
                f"nothing to compare: {told}; before a change is made, --symbol <name> lists who reads "
                "that name"
            )
            return report.finish(0, 0)
        print(f"NOTE: {harmless(told)}")

    report.open(2, "Diff stat (raw counts; untracked files counted by lines)")
    counts: dict[str, tuple[str, str]] = {}
    for record in numstat:
        added, deleted_count, path = record.split("\t", 2)
        counts[path] = (added, deleted_count)
    added_total = deleted_total = binary = 0
    for path in changed:
        if path in untracked:
            data = _stored(root / path)
            if _style(data)[0] == "binary":
                counts[path] = ("-", "-")
            else:
                counts[path] = (
                    str(
                        data.count(b"\n")
                        + (1 if data and not data.endswith(b"\n") else 0)
                    ),
                    "0",
                )
        added, removed = counts.get(path, ("0", "0"))
        if added == "-":
            binary += 1
            print(f"binary\t{harmless(path)}")
        else:
            added_total, deleted_total = (
                added_total + int(added),
                deleted_total + int(removed),
            )
            print(f"+{added} -{removed}\t{harmless(path)}")
    print(
        f"total: +{added_total} -{deleted_total} in {len(changed)} file(s)"
        + (f" ({binary} binary)" if binary else "")
    )
    if unreadable is not None:
        report.fail(f"plan {plan_name} unreadable ({unreadable.strerror})")
    elif entries is None or outside is None:
        report.skip("plan comparison (no --plan given)")
    else:
        read = [
            entry
            for entry in entries
            if not report.hides(entry) and not _in_inner_repository(root, entry)
        ]
        respelled = _respelled(root, [entry for entry in read if entry in local], known)
        looped = sorted(entry for entry in respelled if not respelled[entry])
        away = [entry for entry, name in respelled.items() if not _in_work_tree(name)]
        missed = {
            entry: name
            for entry, name in respelled.items()
            if name
            and entry not in away
            and (_in_any(name, outside) or not _in_any(name, sorted(known)))
        }
        idle = [
            entry
            for entry in read
            if entry not in missed and not _in_any(respelled.get(entry, entry), changed)
        ]
        print(f"plan: {len(entries)} path(s) in {harmless(plan_name)}")
        if other:
            told = [
                f'{number} "{line[:_OTHER_WIDTH]}"'
                for number, line in other[:_OTHER_LINES]
            ]
            more = (
                f" and {len(other) - _OTHER_LINES} more"
                if len(other) > _OTHER_LINES
                else ""
            )
            print(
                f"plan: {len(other)} line(s) name no path and cover nothing: {harmless(', '.join(told))}{more} "
                "(start the line with the path, or put the path in backticks; ./NAME is always one; "
                "a line that begins with # is neither read nor counted)"
            )
        print(
            f"changed, not in plan: {len(outside)} (not listed; run without --plan to list them)"
        )
        print(
            f"in plan, not changed ({len(idle)}): {harmless(', '.join(sorted(idle))) or 'none'}"
        )
        if looped:
            report.fail(
                f"plan: {len(looped)} path(s) behind links that lead to each other, so nothing there can "
                f"be read; mend the link, or take the path out of the plan: {', '.join(looped)}"
            )
        diffable = {path for _, path in tracked} | (set(untracked) - set(ignored))
        done = any(_in_plan(planned, path) for path in diffable)
        if away:
            told = (
                f"plan: {len(away)} path(s) that a link leads out of this repository, where its git lists "
                "nothing; run this script in that repository, or take the path out of the plan: "
                f"{', '.join(sorted(away))}"
            )
            if done:
                print(f"NOTE: {harmless(told)}")
            else:
                report.fail(told)
        # A git-ignored file is listed whether or not it changed.
        paths = sorted(diffable | whole)
        against = {path: at for path in paths if (at := _said_of(forbidden, path))}
        if against:
            told = [f"{path} (line {at.number})" for path, at in against.items()]
            print(
                f"changed, though the plan says not to modify: {harmless(', '.join(told))}"
            )
        doubt = [
            f'{path} (line {at.number} "{at.line[:_OTHER_WIDTH]}")'
            for path in paths
            if path not in against and (at := _said_of(unclear, path))
        ]
        if doubt:
            print(
                "NOTE: plan: a line, or a label above it, may say that a changed file is not to be "
                f"modified; check it: {harmless(', '.join(doubt))}"
            )
        told = [_right_spelling(entry, name) for entry, name in sorted(missed.items())]
        if told:
            report.fail(
                f"plan: {len(told)} path(s) in another spelling than git's, where a change was not read "
                f"or cannot be told (a git-ignored file); write {'; '.join(told)}"
            )
        told = [
            _right_spelling(x, name)
            for x, name in sorted(respelled.items())
            if name and x not in missed and x not in away
        ]
        if told:
            print(
                f"NOTE: plan: {len(told)} path(s) in another spelling than git's; no change there was "
                f"missed, but write {harmless('; '.join(told))}"
            )
        if unlisted is not None:
            report.fail(
                f"plan: the git-ignored files it covers could not be listed ({unlisted})"
            )
        # A plan names the task's work; when none of it shows in what git can diff, every
        # section below ran over nothing of the task, and an exit 0 would read as a clean
        # review. A git-ignored file under a plan entry is listed whether or not it changed,
        # so it never stands in for that work; a plan that names only ignored files (a
        # planning task) names no tracked file that could have changed, and is read as it is.
        # So is a relative path to a file that is not there yet, and a line that names no path (a
        # heading, a sentence) stands for neither. An absolute path is read as it is
        # only beside a relative one: alone, a mistyped path would pass for the plan's work. A file that
        # the plan says not to modify is no work of it either, changed or not, and so is one that a line
        # only mentions, as in `modify src/a.py, not src/b.py`.
        if not done and not whole and not unknown:
            try:
                named = [
                    path
                    for group in _git_calls([x for x in about if _in_work_tree(x)])
                    for path in _split_nul(_git(root, "ls-files", "-z", "--", *group))
                ]
            except _GitError as exc:
                report.fail(
                    f"plan: the tracked files it names could not be listed ({exc})"
                )
            else:
                if named or not relative:
                    form = (
                        " (first correct a mistyped one; only if the file is git-ignored or not there "
                        f"yet, write the path relative to the repository's root, as `{local[0]}`)"
                        if local and not named
                        else ""
                    )
                    but = " but what it says not to modify" if against else ""
                    if diffable - set(against):
                        but = f"{but or ' but what'}{' or' if but else ''} its lines only mention"
                    way = ", reword the line that forbids one" if against else ""
                    if diffable - set(against):
                        way += ", put the one a line is about first in it"
                    report.fail(
                        f"plan {plan_name} covers none of the changed paths{but} ({len(outside)} "
                        "changed path(s) outside it), so none of the plan's work was "
                        f"reviewed; check the plan's paths{form}{way}, or pass --base <ref> if the work "
                        "is already committed, or if it is in a commit this working tree does "
                        f"not hold {_ELSEWHERE}"
                    )

    report.open(3, "Dependents of changed and given names")
    derived = _Derived({}, set(), set(), set())
    inside: dict[str, bool] = {}
    # An untracked file is read from disk whatever git would show of it.
    marked = {path for path, count in counts.items() if count[0] == "-"} - set(
        untracked
    )
    rule = _test_rule(root, args.tests)
    tests = {path for path in changed_set if _is_test_path(path, rule)}
    try:
        derived = _derive_symbols(
            root, args.base, untracked, changed_set, inside, marked, tests
        )
    except _GitError as exc:
        report.fail(f"dependents: the diff could not be read ({exc})")
    skipped = derived.skipped
    labels = {
        name: "signature changed" if sides == {"added", "removed"} else sorted(sides)[0]
        for name, sides in derived.sides.items()
    }
    given = [name for name in dict.fromkeys(args.symbol) if name not in labels]
    # Every name given with --symbol is searched first, one the diff also derives included, so
    # the derived names never push a name the session asked for past --max-symbols.
    names = list(dict.fromkeys([*args.symbol, *labels]))
    roots: list[str] = []
    for folder in args.roots:
        at = _root_to_git(root, folder)
        try:
            # Git is asked before `hides`, which a root that git refuses can satisfy too.
            held = (
                folder == "."
                or _other_repository(root, folder)
                or _scope(root, [folder])
                or report.hides(at)
            )
        except _GitError as exc:
            report.fail(
                f"dependents: git cannot list --roots {folder} ({exc}), so nothing there was searched"
            )
            continue
        roots.append(folder)
        if not held:
            report.fail(
                f"dependents: git lists no file on disk under --roots {folder} (missing, empty, "
                "git-ignored or a link), so nothing there was searched"
            )
        typed = os.path.join(root, folder)
        if os.path.realpath(typed) != os.path.realpath(os.path.normpath(typed)):
            report.fail(
                f"dependents: --roots {folder} was searched as `{at}`, as git reads it, and on disk a link "
                "before the `..` leads elsewhere; write the path without `..`"
            )
    roots = roots or [_NO_FILE]
    code_specs = _code_pathspecs(roots)
    scope_all = _scope(root, roots)
    scope_code = _scope(root, code_specs, code_only=True)
    refused = [
        path
        for path in _listed(root, roots)
        if not _within(path, report.locked) and _refused(root / path)
    ]
    if refused:
        report.fail(
            f"dependents: {len(refused)} file(s) git lists may not be read by this account "
            f"(the first: {refused[0]}), so nothing in them was searched"
        )
    print(
        f"scan: git grep -n --untracked -I -F; derived names over {scope_code} code files, "
        f"given names over {scope_all} files (roots: {harmless(' '.join(args.roots))})"
    )
    print(
        f"symbols: {len(labels)} derived from definition lines, {len(given)} given; "
        f"skipped by rule: {len(skipped)} ({_SKIP_RULE})"
    )
    # Names that only add lines to the run: an added name is another file's and can have readers here.
    beside = {n for n in inside if labels.get(n, "added") == "added"} - set(args.symbol)
    named = sorted(n for n in beside - labels.keys() if not _SKIPPED.fullmatch(n))
    quiet: list[str] = []
    searched = names[: max(args.max_symbols, 0)] + named
    asked = [name for name in searched if name not in args.symbol]
    as_words: dict[str, dict[str, list[int]]] = {}
    try:
        as_words = _search_words(root, asked, code_specs)
    except _GitError as exc:
        fail = report.fail if labels.keys() & set(asked) else print
        fail(
            f"dependents: the search for {len(asked)} derived name(s) failed ({harmless(str(exc))})"
        )
    # A property is often a word that half the code holds, so past the cap the first files of a name that
    # no keyword opens are any files. It gives its count alone, and ends no run with exit 2.
    common = derived.loose - set(args.symbol)
    for name in searched:
        label = labels.get(name, _INSIDE if name in beside else "given")
        everywhere = name in args.symbol
        hits: dict[str, list[int]] | None = as_words.get(name)
        if everywhere:
            hits = {}
            try:
                for path, number, _ in _search(root, [name], roots, whole_word=False):
                    hits.setdefault(path, []).append(number)
            except _GitError as exc:
                report.fail(f"dependents: the search for {name} failed ({exc})")
                continue
        if hits is None:
            continue
        outside_diff = sorted(path for path in hits if path not in changed_set)
        if label == _INSIDE and not outside_diff:
            quiet.append(name)
            continue
        print(
            f"{harmless(name)} ({label}): {sum(map(len, hits.values()))} hits in {len(hits)} files; "
            f"{len(outside_diff)} outside the changed set"
        )
        if label != "added" or everywhere or name in beside:
            more = len(outside_diff) - args.max_files
            if more > 0 and name in common:
                print(
                    f"dependents: {name}: {len(outside_diff)} outside file(s) not listed (over --max-files "
                    f"{args.max_files}): no keyword opens this name, which can be a common word; "
                    f"--symbol {name} with a higher --max-files lists them"
                )
                continue
            for path in outside_diff[: max(args.max_files, 0)]:
                print(f"  UNKNOWN\t{harmless(path)}\t{len(hits[path])} hit(s)")
            if more > 0:
                (print if name in beside else report.fail)(
                    f"dependents: {name}: {more} more outside file(s) not listed (--max-files {args.max_files})"
                )
        if not hits:
            surface = scope_all if everywhere else scope_code
            print(f"  none found over {surface} files in scope")
    left = names[max(args.max_symbols, 0) :]
    of_tests = [x for x in left if x in derived.tested and x not in args.symbol]
    rest = [name for name in left if name not in of_tests]
    cut = f"not searched (over --max-symbols {args.max_symbols})"
    if rest:
        report.fail(f"dependents: {len(rest)} symbol(s) {cut}: {', '.join(rest[:8])}")
    if of_tests:
        print(
            f"dependents: {len(of_tests)} symbol(s) that only test files give {cut}: {', '.join(of_tests[:8])}"
        )
    listing = ("ls-files", "-zoi", "--exclude-standard")
    # `.git`, which git never lists: a root deep in another repository alone makes git fail.
    roots = [*roots, ".git"] if homes else roots
    hidden: list[str] = []
    unsearched = "an unknown number of"
    try:
        hidden = _split_nul(_git(root, *listing, "--", *roots))
        unsearched = str(len(hidden))
    except _GitError as exc:
        report.fail(
            f"dependents: the git-ignored files under the roots could not be listed ({exc})"
        )
    top = set(_split_nul(_git(root, *listing, "--directory")))
    sizes: Counter[str] = Counter()
    for p in hidden:
        sizes.update([c for m in re.finditer("/", p) if (c := p[: m.end()]) in top][:1])
    print(
        f"also changed: {len(named)} name(s) with a changed body or module-level value and no changed definition "
        f"line; skipped by the same rule: {len(beside - labels.keys()) - len(named)}; no reader outside the changed "
        f"set: {len(quiet)} ({', '.join(quiet) or 'none'})",
        "LIMIT of the also changed names: read in code files only. A constant that is indented, or changed through an index or a method call, is "
        "not named, nor, in a file read by indentation (any but Python, and Python with a NOTE above), among others a function whose decorator alone changed, "
        "a field, an enum's member or a method with no modifier, a constant typed with no colon, changed by `+=`, or whose name holds a combining mark or stands in brackets or beside a starred name or an attribute, "
        "or a body below a left-edge line in it. "
        "An added constant is left out and a removed one reads as changed. A function nested in another counts for the outer one. Pass what is missing, or what other files may hold, with --symbol.",
        f"not searched: {unsearched} git-ignored file(s) under the roots; largest folders: {', '.join(f'{harmless(name)} {count}' for name, count in sizes.most_common(3)) or 'none'} (git grep --untracked --no-exclude-standard reads them)",
        sep="\n",
    )
    print(
        "LIMIT: a caller list from grep is a floor (dynamic dispatch, reflection, string-keyed lookup and "
        "config-driven wiring are invisible to it) and a common name over-counts. Derived names come only from "
        "definition lines and from changed lines inside the parentheses a definition line opens after its name "
        "(a parenthesis in a string or a comment is counted; a decorator and a parameter list that opens on a "
        "later line are not seen, and a name is read up to its first combining mark), and are searched only in code files. In TypeScript, JavaScript, C#, Java and "
        "Kotlin a member that no keyword opens is read by its modifier, in the first two a function also by its form: a field, an enum's member or a method with no modifier is not "
        "seen, nor is a script's method whose parameters begin on the next line or whose line goes on behind its `{`; pass each with --symbol. A name given with --symbol is searched in every "
        "file as a fixed string, so add a flag, a key or a message that way. An added name prints counts only, "
        "its own definition among them, so 1 hit means that nothing found here uses it: "
        "nothing written earlier can have read a name that did not exist, so its outside hits are collisions "
        "(list them with --symbol NAME). Record each UNKNOWN as checked and unaffected, checked and updated, "
        "or leave it UNKNOWN."
        + (
            ""
            if outside is None
            else " Readers inside git-ignored files are not searched, and "
            "git grep --untracked --no-exclude-standard reaches them."
        )
    )

    report.open(4, "Line endings (worktree against the base's stored form)")
    tally: dict[str, int] = dict.fromkeys(_STYLE_ORDER, 0)
    flagged = 0
    unjudged: list[str] = []
    neighbours: _Ends = {}
    status_of = {path: letter for letter, path in tracked}
    garbled: dict[str, list[int]] = {}
    not_utf_8 = 0
    for path in present:
        data = _stored(root / path)
        style, lf, crlf = _style(data)
        tally[style] += 1
        if style != "binary":
            pairs = _letter_pairs(data)
            if pairs is None:
                not_utf_8 += 1
            elif pairs:
                garbled[path] = pairs
        if style == "binary":
            print(f"{harmless(path)}\tbinary (skipped)")
        elif style == "mixed":
            flagged += 1
            print(f"{harmless(path)}\tmixed (lf={lf} crlf={crlf})\tMIXED")
        else:
            stored = ""
            wrong: str | None = ""
            if path in new_files and style in ("lf", "crlf"):
                try:
                    wrong = _new_file_ends(root, path, style, new_files, neighbours)
                except _GitError as exc:
                    report.fail(f"line endings: git could not compare {path} ({exc})")
            elif status_of.get(path, "A") not in ("A", "?"):
                blob = _git(root, "cat-file", "blob", f"{sha}:{path}", ok=(0, 128))
                stored = _style(blob)[0]
            if stored in ("lf", "crlf") and style in ("lf", "crlf") and stored != style:
                flagged += 1
                eol = re.search(
                    r"i/(\S+)\s+w/(\S+)",
                    _git(root, "ls-files", "--eol", "--", path).decode(
                        "utf-8", "replace"
                    ),
                )
                print(
                    f"{harmless(path)}\t{style}\tCHANGED stored {stored}, now {style} [i/{eol.group(1) if eol else '?'} w/{eol.group(2) if eol else '?'}]"
                )
            elif wrong:
                flagged += 1
                print(f"{harmless(path)}\t{style}\t{harmless(wrong)}")
            else:
                if wrong is None:
                    unjudged.append(path)
                print(f"{harmless(path)}\t{style}")
    more = files = 0
    for path, pairs in garbled.items():
        # A path that the base does not hold has no blob there, and so no pair.
        blob = _git(root, "cat-file", "blob", f"{sha}:{path}", ok=(0, 128))
        before = len(_letter_pairs(blob) or ())
        if len(pairs) > before:
            more += len(pairs) - before
            files += 1
            at = ", ".join(map(str, pairs[:5])) + (", ..." if pairs[5:] else "")
            print(
                f"wrong encoding: {harmless(path)}: {len(pairs)} letter pair(s), {before} at the base; lines {at}"
            )
    print(
        f"wrong encoding: {more} more letter pair(s) than at the base, in {files} of "
        f"{len(present) - tally['binary'] - not_utf_8} text file(s) read; "
        f"not read: {tally['binary']} binary, {not_utf_8} not UTF-8"
    )
    kinds = ", ".join(f"{kind} {tally[kind]}" for kind in _STYLE_ORDER if tally[kind])
    print(f"endings: {kinds or 'no files'}; flagged {flagged} of {len(present)}")
    named = harmless(", ".join(unjudged[:5])) + (", ..." if unjudged[5:] else "")
    print(
        "LIMIT: a letter pair is UTF-8 read as Windows-1252. Right text counts as one where a "
        "multiplication sign, or a capital such as O with a stroke or A with two dots, stands right before a "
        "no-break space, a dash, a quotation mark, an ellipsis, or an S or Z with a caron. Not looked for: "
        "Chinese, Japanese, Korean, Indian, Thai, Georgian, Ethiopic and Armenian text, most letters that "
        "only Vietnamese has, phonetic signs. A file that was only moved counts as new. "
        "'stored' is the blob at the base; core.autocrlf or .gitattributes can explain a CHANGED row. "
        "A new file has no blob there: what git would store for it is held against the tracked files of its "
        "ending in its folder, else in the repository, other new files apart. Without such files, or with "
        f"some of each kind, it is not judged: {f'{len(unjudged)} ({named})' if unjudged else 'none'}"
    )

    report.open(5, "Lint and format scope")
    commands = None
    missing = "no AGENTS.md or CLAUDE.md with a command in its Commands section"
    try:
        commands = _commands(root)
    except OSError as exc:
        missing = f"{Path(str(exc.filename)).name} unreadable ({exc.strerror})"
    text = "\n".join(commands.lines) if commands else ""
    named = {
        tool: ext
        for tool, ext in _TOOLS.items()
        if re.search(rf"(?<![\w-]){re.escape(tool)}(?![\w-])", text)
    }
    if commands is None:
        report.fail(f"lint scope ({missing})")
    elif commands.plain and named:
        report.fail(
            f"lint scope ({commands.source} names {', '.join(sorted(named))} in its Commands section "
            "outside a code block; put each command into one, or leave the tool's name out where it is no command)"
        )
    else:
        form = "is in plain words " if commands.plain else ""
        size = f"{len(commands.lines)} line(s){', no code block' if commands.plain else ''}"
        print(
            f'commands: {commands.source} section "Commands" {form}({size}); tools named: {", ".join(sorted(named)) or "none"}'
        )
        by_extension: dict[str, list[str]] = {}
        for path in present:
            row = Path(path).suffix.lower() or _no_extension_row(root / path)
            by_extension.setdefault(row, []).append(path)
        covered = 0
        for extension in sorted(by_extension):
            tools = sorted(tool for tool, exts in named.items() if extension in exts)
            covered += len(by_extension[extension]) if tools else 0
            none = (
                _SHELL_HINT
                if extension == _SHELL_ROW
                else "NO TOOL named in the commands covers it"
            )
            print(
                f"{harmless(extension)}\t{len(by_extension[extension])} file(s)\t{', '.join(tools) or none}"
            )
        print(
            f"lint scope: {covered} of {len(present)} changed file(s) have a named tool; {len(present) - covered} have none"
        )
        print(
            "LIMIT: scope is read from the commands' text and a built-in table of each tool's default "
            "extensions (a newer default missing from it reads as NO TOOL); no linter was run and no "
            "tool config was read, so a file a tool excludes still reads as covered."
        )

    report.open(6, "Documentation matrix")
    sample = (
        Path(__file__).resolve().parent.parent / "references" / "doc-impact-matrix.md"
    )
    matrix = Path(args.matrix) if args.matrix else sample
    try:
        rows = _matrix_rows(matrix.read_text(encoding="utf-8"))
    except OSError as exc:
        report.fail(f"documentation matrix {matrix.name} unreadable ({exc.strerror})")
    else:
        path_rows = [
            (cell, docs, [_path_regex(t) for t in re.findall(r"`([^`]+)`", cell)])
            for cell, docs in rows
        ]
        event_rows = sum(1 for _, _, patterns in path_rows if not patterns)
        label = (
            "SAMPLE (the skill's reference, one backend's layout; pass --matrix with the project's own)"
            if not args.matrix
            else harmless(matrix.name)
        )
        print(
            f"matrix: {label} ({len(rows) - event_rows} path row(s), {event_rows} event row(s) judged by hand)"
        )
        matched = 0
        for path in changed:
            hit = [
                (cell, docs)
                for cell, docs, patterns in path_rows
                if any(p.match(path) for p in patterns)
            ]
            matched += 1 if hit else 0
            for cell, docs in hit:
                print(f"{harmless(path)}\t-> {harmless(docs)}\t(row: {harmless(cell)})")
            if not hit:
                print(
                    f'{harmless(path)}\tNO MATRIX ROW (UNKNOWN, not "no doc affected")'
                )
        print(
            f"matrix: {matched} of {len(changed)} changed file(s) matched a row; {len(changed) - matched} have no row"
        )
        print(
            "LIMIT: a match names the docs to open, not whether they are stale; event rows are judged by hand."
        )

    report.open(7, "Test changes")
    _test_changes(report, root, args, tracked, untracked, counts, entries, outside)

    return report.finish(
        len(changed),
        _SECTIONS - len(report.failed),
        None if outside is None else len(outside),
    )


if __name__ == "__main__":
    sys.exit(main())
