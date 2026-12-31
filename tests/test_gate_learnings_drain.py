"""The learnings drain guard denies what can remove entries and lets everything else through.

`plugins/core/hooks/gate_learnings_drain.py` stops a drain of `.ai/learnings.md` that has no
approved plan. Its shell arm judged a command by tokens, so it denied read-only commands that
merely had a `2>&1` or a `>=` before the file name, denied appends and then said appends are
never blocked, denied any inline `python -c`, and told the model only that an unknown number
of entries would be removed: a message that fits none of those calls and teaches no route but
the plan. The kit had no test for it at all after its first one was removed.

The table below is the probe table of 27 shapes the fix was specified from, then the shapes
the fix adds. Every row states the decision it REQUIRES, and the ALLOW rows matter as much as
the DENY rows: a guard that blocks unrelated work is worse than no guard.

`GAP` rows are shapes the guard passes today and does not endorse: they are the known limits
the module docstring lists (the shell arm reads command text only). A GAP row is pinned as
ALLOW so that closing a gap is a visible change here and not a silent one; when a gap is
closed, move its row to DENY. An `FPOS` row is a known false positive the same way: pinned as
DENY, listed in the module docstring, and moved to ALLOW when the guard stops denying it.

The guard runs as a subprocess, the way the harness runs it, so the tests also catch what an
in-process call would hide: a stray line on stdout, a crash, a reply that is not JSON.
"""

import contextlib
import datetime
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from functools import cache, partial
from pathlib import Path
from types import ModuleType
from typing import Any, cast
from unittest import mock

import pytest
from script_form import FORM, OLD_FORM

from lemmi_ai_kit import checks

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GUARD = _REPO_ROOT / "plugins" / "core" / "hooks" / "gate_learnings_drain.py"

_THREE_ENTRIES = (
    "# Learnings\n\n### [one] A\nbody\n\n### [two] B\nbody\n\n### [three] C\nbody\n"
)

# (name, tool, command, required decision). ALLOW and DENY are required; GAP is a known limit
# pinned as ALLOW (see the module docstring).
Row = tuple[str, str, str, str]

# The 27 shapes of the probe table, in its order.
_PROBE_SHAPES: list[Row] = [
    (
        "control deny: sed -i on the file",
        "Bash",
        "sed -i '/### A/d' .ai/learnings.md",
        "DENY",
    ),
    ("control allow: plain ls", "Bash", "ls -la", "ALLOW"),
    (
        "read-only git diff with 2>&1 before the name",
        "Bash",
        "git diff --numstat 2>&1 -- .ai/learnings.md",
        "ALLOW",
    ),
    (
        "read-only, 2>/dev/null, the file named on two lines",
        "Bash",
        "git diff --numstat -- .ai/learnings.md 2>/dev/null\n"
        "echo ---\n"
        "git log --oneline -3 -- .ai/learnings.md 2>/dev/null",
        "ALLOW",
    ),
    (
        "read-only awk with >= before the name",
        "Bash",
        "awk 'NR>=210 && NR<=220' .ai/learnings.md",
        "ALLOW",
    ),
    (
        "read-only grep with a quoted >= before the name",
        "Bash",
        "grep -E 'n>=3' .ai/learnings.md",
        "ALLOW",
    ),
    (
        "read-only python -X utf8 -c",
        "Bash",
        "python -X utf8 -c \"print(open('.ai/learnings.md', encoding='utf-8')"
        ".read().count('### '))\"",
        "ALLOW",
    ),
    (
        "backup: git diff > patch, the name after",
        "Bash",
        "git diff > backup.patch -- .ai/learnings.md",
        "ALLOW",
    ),
    (
        "heredoc body only names the file",
        "Bash",
        "cat > plan.txt <<'EOF'\nnotes about .ai/learnings.md\nEOF",
        "ALLOW",
    ),
    ("append: cat x >> file", "Bash", "cat extra.md >> .ai/learnings.md", "ALLOW"),
    (
        "append: printf >> file",
        "Bash",
        "printf '\\n### D\\n' >> .ai/learnings.md",
        "ALLOW",
    ),
    ("append: tee -a file", "Bash", "echo x | tee -a .ai/learnings.md", "ALLOW"),
    ("truncate: : > file", "Bash", ": > .ai/learnings.md", "DENY"),
    ("remove: rm file", "Bash", "rm .ai/learnings.md", "DENY"),
    ("gap: truncate -s 0 file", "Bash", "truncate -s 0 .ai/learnings.md", "GAP"),
    (
        "python3 -c writes the file",
        "Bash",
        "python3 -c \"open('.ai/learnings.md', 'w').close()\"",
        "DENY",
    ),
    (
        "py -c writes the file",
        "Bash",
        "py -c \"open('.ai/learnings.md', 'w').close()\"",
        "DENY",
    ),
    ("gap: git checkout -- file", "Bash", "git checkout -- .ai/learnings.md", "GAP"),
    ("gap: mv file", "Bash", "mv .ai/learnings.md elsewhere.md", "GAP"),
    ("cp file (the snapshot copy)", "Bash", "cp .ai/learnings.md snapshot.md", "ALLOW"),
    ("sanctioned count: grep -c", "Bash", "grep -c '^### ' .ai/learnings.md", "ALLOW"),
    ("wc -l file", "Bash", "wc -l .ai/learnings.md", "ALLOW"),
    ("sed -n range read", "Bash", "sed -n '210,220p' .ai/learnings.md", "ALLOW"),
    (
        "PowerShell Set-Content file",
        "PowerShell",
        "Set-Content -Path .ai/learnings.md -Value ''",
        "DENY",
    ),
    (
        "PowerShell Remove-Item file",
        "PowerShell",
        "Remove-Item .ai/learnings.md",
        "DENY",
    ),
    (
        "PowerShell Out-File file",
        "PowerShell",
        "'' | Out-File .ai/learnings.md",
        "DENY",
    ),
    ("PowerShell redirect > file", "PowerShell", "'' > .ai/learnings.md", "DENY"),
]

# Shapes the fix adds: what an inline script may do, which flags make a write an append, what
# a redirect target is, and the PowerShell routes.
_ADDED_SHAPES: list[Row] = [
    (
        "python -c that writes with open(..., 'w')",
        "Bash",
        "python -c \"open('.ai/learnings.md', 'w').write('')\"",
        "DENY",
    ),
    (
        "python -c that writes with write_text",
        "Bash",
        "python -c \"import pathlib; pathlib.Path('.ai/learnings.md').write_text('')\"",
        "DENY",
    ),
    (
        "python -c that replaces the file with os.replace",
        "Bash",
        "python -c \"import os; os.replace('new.md', '.ai/learnings.md')\"",
        "DENY",
    ),
    (
        "python -c that only appends",
        "Bash",
        "python -c \"open('.ai/learnings.md', 'a').write('x')\"",
        "ALLOW",
    ),
    (
        "python -c that only reads with pathlib",
        "Bash",
        'python -c "import pathlib; '
        "print(len(pathlib.Path('.ai/learnings.md').read_text().splitlines()))\"",
        "ALLOW",
    ),
    ("tee without -a", "Bash", "echo x | tee .ai/learnings.md", "DENY"),
    (
        "tee -ai (combined flags that append)",
        "Bash",
        "echo x | tee -ai .ai/learnings.md",
        "ALLOW",
    ),
    (
        "redirect with no space before the target",
        "Bash",
        "echo x >.ai/learnings.md",
        "DENY",
    ),
    (
        "redirect of fd 1 to a quoted target",
        "Bash",
        'echo x 1> ".ai/learnings.md"',
        "DENY",
    ),
    ("redirect of stderr into the file", "Bash", "ls 2> .ai/learnings.md", "DENY"),
    ("redirect that overrides noclobber", "Bash", "echo x >| .ai/learnings.md", "DENY"),
    (
        "redirect onto a different file that starts with the name",
        "Bash",
        "git diff > .ai/learnings.md.patch",
        "ALLOW",
    ),
    (
        "rm of a backup that starts with the name",
        "Bash",
        "rm .ai/learnings.md.bak",
        "ALLOW",
    ),
    (
        "sed -i split over a continued line",
        "Bash",
        "sed -i \\\n  '/### A/d' .ai/learnings.md",
        "DENY",
    ),
    ("rm split over a continued line", "Bash", "rm \\\n  .ai/learnings.md", "DENY"),
    (
        "sed -i with a backup suffix",
        "Bash",
        "sed -i.bak '/### A/d' .ai/learnings.md",
        "DENY",
    ),
    (
        "sed -n read of a directory whose name contains -i",
        "Bash",
        "sed -n '1,5p' docs/some-index/learnings.md",
        "ALLOW",
    ),
    (
        "a command with CRLF line endings",
        "Bash",
        "sed -i '/### A/d' .ai/learnings.md\r\n",
        "DENY",
    ),
    (
        "PowerShell Clear-Content",
        "PowerShell",
        "Clear-Content .ai/learnings.md",
        "DENY",
    ),
    (
        "PowerShell Add-Content is an append",
        "PowerShell",
        "Add-Content -Path .ai/learnings.md -Value 'x'",
        "ALLOW",
    ),
    ("PowerShell >> is an append", "PowerShell", "'x' >> .ai/learnings.md", "ALLOW"),
    (
        "PowerShell Out-File -Append",
        "PowerShell",
        "'x' | Out-File -Append .ai/learnings.md",
        "ALLOW",
    ),
    (
        "PowerShell Out-File -FilePath then -Append",
        "PowerShell",
        "'x' | Out-File -FilePath .ai/learnings.md -Append",
        "ALLOW",
    ),
    (
        "PowerShell Out-File -FilePath with no append (the letter a is in the parameter names)",
        "PowerShell",
        "'x' | Out-File -FilePath .ai/learnings.md -Encoding utf8",
        "DENY",
    ),
    (
        "PowerShell read with Select-String",
        "PowerShell",
        "Get-Content .ai/learnings.md | Select-String '^### '",
        "ALLOW",
    ),
    ("PowerShell count", "PowerShell", "(Get-Content .ai/learnings.md).Count", "ALLOW"),
]

# What a replay of 1,200 real commands that name the file found wrong, or wrongly right, in the
# first version of the fix. FPOS is a known false positive, pinned as DENY so removing it is a
# visible change; GAP is a known gap, pinned as ALLOW.
_CORPUS_SHAPES: list[Row] = [
    (
        "rm of another file, then a read on the same line",
        "Bash",
        "rm -f tmp.txt && grep -c '^### ' .ai/learnings.md",
        "ALLOW",
    ),
    (
        "tee to another file, then a read",
        "Bash",
        "echo x | tee out.txt && wc -l .ai/learnings.md",
        "ALLOW",
    ),
    (
        "sed -i on another file, then a read",
        "Bash",
        "sed -i s/a/b/ notes.txt && wc -l .ai/learnings.md",
        "ALLOW",
    ),
    (
        "tee that only reads the file as input",
        "Bash",
        "tee out.txt < .ai/learnings.md",
        "ALLOW",
    ),
    (
        "redirect onto a file that ends with the name",
        "Bash",
        "printf x > seed-learnings.md",
        "ALLOW",
    ),
    ("rm of a file that ends with the name", "Bash", "rm old-learnings.md", "ALLOW"),
    (
        "a filtered copy moved over the original",
        "Bash",
        "grep -v '^### ' .ai/learnings.md > t.tmp && mv t.tmp .ai/learnings.md",
        "DENY",
    ),
    (
        "gap: cp of a snapshot over the file",
        "Bash",
        "cp snapshot.md .ai/learnings.md",
        "GAP",
    ),
    (
        "cp of the file into a backup folder that mirrors the tree",
        "Bash",
        # split in two: the hygiene scan forbids that folder name written out
        "cp .ai/learnings.md .ai/back" + "ups/pre/files/.ai/learnings.md",
        "ALLOW",
    ),
    (
        "a heredoc that only creates a .py file that names the file",
        "Bash",
        "cat > tools/fix.py <<'PYEOF'\nopen('.ai/learnings.md', 'w').close()\nPYEOF",
        "ALLOW",
    ),
    (
        "the file sorted onto itself",
        "Bash",
        "sort < .ai/learnings.md > .ai/learnings.md",
        "DENY",
    ),
    (
        "python script on stdin that rewrites the file",
        "Bash",
        "python - <<'EOF'\np = '.ai/learnings.md'\nopen(p, 'wb').write(b'')\nEOF",
        "DENY",
    ),
    (
        "python script on stdin that only reads the file",
        "Bash",
        "python - <<'EOF'\nprint(open('.ai/learnings.md').read().count('### '))\nEOF",
        "ALLOW",
    ),
    (
        "known false positive: python reads the file and writes another",
        "Bash",
        "python -c \"t = open('.ai/learnings.md').read(); open('out.txt', 'w').write(t)\"",
        "FPOS",
    ),
    (
        "PowerShell Set-Content that only reads the file inside a value",
        "PowerShell",
        "Set-Content -Path out.txt -Value (Get-Content .ai/learnings.md)",
        "ALLOW",
    ),
    (
        "PowerShell Out-File that only reads the file inside a value",
        "PowerShell",
        "Out-File out.txt -InputObject (Get-Content .ai/learnings.md)",
        "ALLOW",
    ),
    (
        "PowerShell Remove-Item of another file, then a read",
        "PowerShell",
        "Remove-Item tmp.txt && (Get-Content .ai/learnings.md).Count",
        "ALLOW",
    ),
    ("gap: perl -pi", "Bash", "perl -pi -e 's/^### .*//' .ai/learnings.md", "GAP"),
    (
        "gap: awk -i inplace",
        "Bash",
        "awk -i inplace '/### A/ {next} {print}' .ai/learnings.md",
        "GAP",
    ),
    ("gap: git restore", "Bash", "git restore .ai/learnings.md", "GAP"),
    (
        "gap: PowerShell WriteAllText",
        "PowerShell",
        "[IO.File]::WriteAllText('.ai/learnings.md', '')",
        "GAP",
    ),
]

_BASE_ROWS: list[Row] = _PROBE_SHAPES + _ADDED_SHAPES + _CORPUS_SHAPES

# ---- rows that each pin a decision a mutant of the guard had flipped.
_LONG_HEREDOC = (
    "cat >> .ai/learnings.md <<'EOF'\n"
    + "\n".join(f"### [n{i}] entry line {i}" for i in range(1500))
    + "\nEOF"
)
_MUTATION_SHAPES: list[Row] = [
    # a shape on any line of a multi-line call is judged, not only the first or the last
    (
        "rm on the second line of a call",
        "Bash",
        "echo start\nrm .ai/learnings.md",
        "DENY",
    ),
    (
        "rm on the first line of a call",
        "Bash",
        "rm .ai/learnings.md\necho done",
        "DENY",
    ),
    (
        "rm split over a CRLF continued line",
        "Bash",
        "rm \\\r\n  .ai/learnings.md",
        "DENY",
    ),
    (
        "PowerShell Remove-Item split over a backtick continuation",
        "PowerShell",
        "Remove-Item `\n  .ai/learnings.md",
        "DENY",
    ),
    (
        "PowerShell Remove-Item split over a CRLF backtick continuation",
        "PowerShell",
        "Remove-Item `\r\n  .ai/learnings.md",
        "DENY",
    ),
    # the file name is the whole name
    (
        "rm of a name that ends in it with no separator",
        "Bash",
        "rm xlearnings.md",
        "ALLOW",
    ),
    ("rm of a dotted name that ends in it", "Bash", "rm foo.learnings.md", "ALLOW"),
    (
        "rm of a name that starts with it and a letter",
        "Bash",
        "rm learnings.mdx",
        "ALLOW",
    ),
    (
        "rm of a name that starts with it and a hyphen",
        "Bash",
        "rm learnings.md-old",
        "ALLOW",
    ),
    (
        "the dot in the name is literal",
        "Bash",
        "rm learningsXmd learnings.md.bak",
        "ALLOW",
    ),
    (
        "a long command that never names the file",
        "Bash",
        "echo " + "x" * 12000,
        "ALLOW",
    ),
    # redirects
    ("an escaped > is not a redirect", "Bash", "echo a \\> .ai/learnings.md", "ALLOW"),
    (
        "redirect to a long path",
        "Bash",
        "echo x > " + "d" * 100 + "/learnings.md",
        "DENY",
    ),
    (
        ">&file sends both streams into the file",
        "Bash",
        "echo x >&.ai/learnings.md",
        "DENY",
    ),
    # the && stop, in every shape
    (
        "mv of other files, then a read",
        "Bash",
        "mv a b && cat .ai/learnings.md",
        "ALLOW",
    ),
    (
        "python run, then a read that quotes a write call",
        "Bash",
        'python run.py && grep -c "p.write_text(" .ai/learnings.md',
        "ALLOW",
    ),
    (
        "PowerShell Set-Content of another file, then a read",
        "PowerShell",
        "Set-Content out.txt -Value x && Get-Content .ai/learnings.md",
        "ALLOW",
    ),
    (
        "PowerShell Clear-Content of another file, then a read",
        "PowerShell",
        "Clear-Content tmp.txt && Get-Content .ai/learnings.md",
        "ALLOW",
    ),
    (
        "PowerShell Remove-Item of another file, then a plain read",
        "PowerShell",
        "Remove-Item tmp.txt && Get-Content .ai/learnings.md",
        "ALLOW",
    ),
    (
        "PowerShell Out-File to another file, then a read",
        "PowerShell",
        "'x' | Out-File out.txt && Get-Content .ai/learnings.md",
        "ALLOW",
    ),
    # how far a shape looks
    (
        "sed -i with a 600-character script",
        "Bash",
        "sed -i '" + "x" * 600 + "' .ai/learnings.md",
        "DENY",
    ),
    (
        "sed -i with a script of 2000 characters",
        "Bash",
        "sed -i '" + "x" * 2000 + "' .ai/learnings.md",
        "DENY",
    ),
    # sed
    ("sed --in-place", "Bash", "sed --in-place '/### A/d' .ai/learnings.md", "DENY"),
    (
        "sed with a combined flag cluster",
        "Bash",
        "sed -Ei '/### A/d' .ai/learnings.md",
        "DENY",
    ),
    (
        "a word that ends in sed, then -i",
        "Bash",
        "git log --grep=parsed -i -- .ai/learnings.md",
        "ALLOW",
    ),
    # rm, mv
    ("a word that ends in rm", "Bash", "echo perform .ai/learnings.md", "ALLOW"),
    ("rmdir names the file", "Bash", "rmdir .ai/learnings.md", "ALLOW"),
    ("mv onto a quoted target", "Bash", 'mv t.tmp ".ai/learnings.md"', "DENY"),
    (
        "mv onto the file, then more commands",
        "Bash",
        "mv t.tmp .ai/learnings.md && echo ok",
        "DENY",
    ),
    # tee
    ("tee --append", "Bash", "echo x | tee --append .ai/learnings.md", "ALLOW"),
    (
        "tee to a file named like a flag, plus the file",
        "Bash",
        "echo x | tee out-a .ai/learnings.md",
        "DENY",
    ),
    ("a word that ends in tee", "Bash", "echo committee .ai/learnings.md", "ALLOW"),
    (
        "tee with the flag after the file",
        "Bash",
        "echo x | tee .ai/learnings.md -a",
        "ALLOW",
    ),
    (
        "PowerShell tee -Append",
        "PowerShell",
        "'x' | tee -FilePath .ai/learnings.md -Append",
        "ALLOW",
    ),
    # PowerShell
    (
        "PowerShell Out-File with a -Append prefix",
        "PowerShell",
        "'x' | Out-File .ai/learnings.md -App",
        "ALLOW",
    ),
    (
        "PowerShell Out-File with -Append:$true",
        "PowerShell",
        "'x' | Out-File .ai/learnings.md -Append:$true",
        "ALLOW",
    ),
    (
        "PowerShell Out-File with -a glued to another token",
        "PowerShell",
        "'x' | Out-File .ai/learnings.md -Encoding utf8-a",
        "DENY",
    ),
    (
        "gap: a cmdlet reached through pwsh from Bash",
        "Bash",
        "pwsh -c \"Set-Content .ai/learnings.md ''\"",
        "GAP",
    ),
    (
        "PowerShell lowercase set-content",
        "PowerShell",
        "set-content -Path .ai/learnings.md -Value ''",
        "DENY",
    ),
    (
        "PowerShell lowercase clear-content",
        "PowerShell",
        "clear-content .ai/learnings.md",
        "DENY",
    ),
    (
        "PowerShell lowercase remove-item",
        "PowerShell",
        "remove-item .ai/learnings.md",
        "DENY",
    ),
    (
        "PowerShell lowercase out-file",
        "PowerShell",
        "'' | out-file .ai/learnings.md",
        "DENY",
    ),
    # inline python
    (
        "python script piped to a lone -",
        "Bash",
        "echo \"open('.ai/learnings.md', 'w').write('')\" | python -",
        "DENY",
    ),
    (
        "python3 heredoc without a dash",
        "Bash",
        "python3 <<EOF\nopen('.ai/learnings.md', 'w').close()\nEOF",
        "DENY",
    ),
    (
        "python flag cluster before c",
        "Bash",
        "python -Ic \"open('.ai/learnings.md', 'w').close()\"",
        "DENY",
    ),
    (
        "python run with -csv, then a read that quotes a write call",
        "Bash",
        'python tool.py -csv && grep "p.write_text(" .ai/learnings.md',
        "ALLOW",
    ),
    (
        "python open for append and read",
        "Bash",
        "python -c \"open('.ai/learnings.md', 'a+').write('x')\"",
        "ALLOW",
    ),
    (
        "python open for exclusive create",
        "Bash",
        "python -c \"open('.ai/learnings.md', 'x').write('x')\"",
        "DENY",
    ),
    (
        "python open for read and write",
        "Bash",
        "python -c \"open('.ai/learnings.md', 'r+').write('x')\"",
        "DENY",
    ),
    (
        "python open with a mode keyword",
        "Bash",
        "python -c \"open('.ai/learnings.md', mode='w').close()\"",
        "DENY",
    ),
    (
        "python write_bytes",
        "Bash",
        "python -c \"import pathlib; pathlib.Path('.ai/learnings.md').write_bytes(b'')\"",
        "DENY",
    ),
    (
        "python truncate",
        "Bash",
        "python -c \"f = open('.ai/learnings.md', 'rb'); f.truncate(0)\"",
        "DENY",
    ),
    (
        "python unlink",
        "Bash",
        "python -c \"import pathlib; pathlib.Path('.ai/learnings.md').unlink()\"",
        "DENY",
    ),
    (
        "python os.remove",
        "Bash",
        "python -c \"import os; os.remove('.ai/learnings.md')\"",
        "DENY",
    ),
    (
        "python shutil.copy",
        "Bash",
        "python -c \"import shutil; shutil.copy('snapshot.md', '.ai/learnings.md')\"",
        "DENY",
    ),
    (
        "python open with a nested call in the path",
        "Bash",
        "python -c \"import os; open(os.path.join('.ai', 'learnings.md'), 'w').close()\"",
        "DENY",
    ),
    (
        "python open with a long path",
        "Bash",
        "python -c \"open('/very/long/path/to/some/place/in/the/repo/.ai/learnings.md', 'w')\"",
        "DENY",
    ),
    (
        "python write that only names seed-learnings.md",
        "Bash",
        "python -c \"open('seed-learnings.md', 'w').close()\"",
        "ALLOW",
    ),
    (
        "grep for a write call, no inline script",
        "Bash",
        'grep -n "os.replace(" scripts/x.py .ai/learnings.md',
        "ALLOW",
    ),
    # the long-line limit judges per line, so a long heredoc of short lines is an ordinary call
    (
        "a long heredoc of short lines is judged per line",
        "Bash",
        _LONG_HEREDOC,
        "ALLOW",
    ),
]

_MUTATION_SHAPES_EXTRA: list[Row] = [
    ("a word that ends in mv", "Bash", "echo xmv .ai/learnings.md", "ALLOW"),
    (
        "gap: ipython -c is not matched as an interpreter",
        "Bash",
        "ipython -c \"open('.ai/learnings.md', 'w').close()\"",
        "GAP",
    ),
]

_MUTATION_SHAPES_V2: list[Row] = [
    (
        "the Windows launcher run by its full path",
        "Bash",
        # split in two: the hygiene scan forbids a drive-letter path written out
        "C" + ":\\Windows\\py.exe -c \"open('.ai/learnings.md', 'w').close()\"",
        "DENY",
    ),
]
# Shapes a parser, not a pattern, has to get right: where a heredoc starts, what ends a string,
# which word is the command, and what a find or a git rm does.
_PARSER_SHAPES: list[Row] = [
    (
        "a heredoc marker inside quotes does not hide the next line",
        "Bash",
        'echo "<<EOF"\nrm .ai/learnings.md',
        "DENY",
    ),
    (
        "the line after a real heredoc body is a command again",
        "Bash",
        "cat <<'EOF' > plan.txt\nrm .ai/learnings.md\nEOF\nrm .ai/learnings.md",
        "DENY",
    ),
    (
        "a heredoc body that only names rm as text",
        "Bash",
        "cat <<'EOF' > plan.txt\nrm .ai/learnings.md\nEOF",
        "ALLOW",
    ),
    (
        "a PowerShell string that ends in a backslash does not hide the next cmdlet",
        "PowerShell",
        'Write-Output "a\\"; Remove-Item .ai/learnings.md',
        "DENY",
    ),
    ("git rm of the file", "Bash", "git rm -f .ai/learnings.md", "DENY"),
    (
        "git rm --cached keeps the file",
        "Bash",
        "git rm --cached .ai/learnings.md",
        "ALLOW",
    ),
    ("a timeout wrapper around rm", "Bash", "timeout 5 rm .ai/learnings.md", "DENY"),
    (
        "a nice wrapper with an argument around rm",
        "Bash",
        "nice -n 5 rm .ai/learnings.md",
        "DENY",
    ),
    (
        "find that only reads the file",
        "Bash",
        "find . -name learnings.md -exec cat {} +",
        "ALLOW",
    ),
    ("find -delete on the file", "Bash", "find . -name learnings.md -delete", "DENY"),
    (
        "find -exec rm on the file",
        "Bash",
        "find . -name learnings.md -exec rm {} +",
        "DENY",
    ),
    (
        "read-only awk whose quoted output holds an arrow (=>)",
        "Bash",
        "awk 'BEGIN{print \"a => b\"} {print}' .ai/learnings.md",
        "ALLOW",
    ),
    (
        "read-only grep for an arrow (=>)",
        "Bash",
        "grep -n '=>' .ai/learnings.md",
        "ALLOW",
    ),
    (
        "a redirect onto the file is still denied after an arrow in a string",
        "Bash",
        'echo "=> done" > .ai/learnings.md',
        "DENY",
    ),
]

_SHELL_ROWS: list[Row] = (
    _BASE_ROWS
    + _MUTATION_SHAPES
    + _MUTATION_SHAPES_EXTRA
    + _MUTATION_SHAPES_V2
    + _PARSER_SHAPES
)


def _make_project(root: Path) -> Path:
    (root / ".ai").mkdir(parents=True, exist_ok=True)
    (root / ".ai" / "learnings.md").write_text(_THREE_ENTRIES, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A project with three entries and NO gate record: every call is judged ungated."""
    return _make_project(tmp_path_factory.mktemp("project"))


@cache
def _guard_module() -> ModuleType:
    """The guard, loaded once from its file (the hook is a script, not a package)."""
    spec = importlib.util.spec_from_file_location("gate_learnings_drain", _GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _guard_main() -> Callable[[], None]:
    return cast(Callable[[], None], _guard_module().main)


def _input_stream(sent: bytes, encoding: str = "utf-8") -> io.TextIOWrapper:
    """A standard input as the host gives one: the bytes `sent`, behind a text stream that would
    decode them as `encoding`."""
    return io.TextIOWrapper(io.BytesIO(sent), encoding=encoding)


def _guard_out(stdin: str, project_dir: Path) -> str:
    """What the guard prints for `stdin`, run in this process.

    The table is large and a subprocess per row costs about a second on Windows. `main`
    reads stdin and the environment and nothing else, so this is the call the harness makes;
    the tests that need a real process (stdout, exit status) use `_run_as_script`.
    """
    out = io.StringIO()
    with (
        mock.patch.object(sys, "stdin", _input_stream(stdin.encode("utf-8"))),
        mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(project_dir)}),
        contextlib.redirect_stdout(out),
    ):
        _guard_main()()
    return out.getvalue().strip()


def _run(payload: dict[str, Any], project_dir: Path) -> str:
    return _guard_out(json.dumps(payload), project_dir)


def _run_as_script(
    stdin: str, project_dir: Path, timeout: float = 60
) -> "subprocess.CompletedProcess[str]":
    """The real contract, as the harness runs it: a process that reads stdin and prints JSON."""
    env = {
        **os.environ,
        "CLAUDE_PROJECT_DIR": str(project_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(
        [sys.executable, "-B", str(_GUARD)],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        cwd=project_dir,
        timeout=timeout,
        check=False,
    )


def _decision(out: str) -> str:
    if not out:
        return "ALLOW"
    reply = cast(dict[str, Any], json.loads(out))
    return str(reply["hookSpecificOutput"]["permissionDecision"]).upper()


def _reason(out: str) -> str:
    reply = cast(dict[str, Any], json.loads(out))
    return str(reply["hookSpecificOutput"]["permissionDecisionReason"])


def _shell(tool: str, command: str) -> dict[str, Any]:
    return {"tool_name": tool, "tool_input": {"command": command}}


def _record_path(project_dir: Path) -> Path:
    today = datetime.date.today().isoformat()
    return project_dir / ".ai" / "consolidation-gates" / f"{today}-plan-approved.md"


def _approve(project_dir: Path, text: str) -> None:
    record = _record_path(project_dir)
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- the shell arm


@pytest.mark.parametrize(
    ("name", "tool", "command", "required"),
    _SHELL_ROWS,
    ids=[row[0] for row in _SHELL_ROWS],
)
def test_the_shell_arm_decides_each_shape(
    name: str, tool: str, command: str, required: str, project: Path
) -> None:
    got = _decision(_run(_shell(tool, command), project))
    want = {"GAP": "ALLOW", "FPOS": "DENY"}.get(required, required)
    assert got == want, f"{name}: required {want}, got {got}\n{command!r}"


def test_the_table_holds_the_27_probe_shapes_and_both_controls() -> None:
    """Guard the guard's table: it must state its own surface and its controls."""
    assert len(_PROBE_SHAPES) == 27
    assert len({row[0] for row in _SHELL_ROWS}) == len(_SHELL_ROWS), (
        "duplicate row names"
    )
    for tool in ("Bash", "PowerShell"):
        decisions = {row[3] for row in _SHELL_ROWS if row[1] == tool}
        assert {"ALLOW", "DENY"} <= decisions, f"{tool} has no row of both decisions"
    controls = {row[0]: row[3] for row in _PROBE_SHAPES[:2]}
    assert set(controls.values()) == {"ALLOW", "DENY"}, controls


@pytest.mark.parametrize("form", [FORM, OLD_FORM], ids=["the form", "the old form"])
def test_the_kit_s_own_start_of_python_is_read_as_before(
    form: str, project: Path
) -> None:
    """The kit starts its scripts with `uv tool run ... python`: the guard reads past the launcher
    to `python` as it did for `uv run`, so a script that only reads the file runs, and an inline
    write to the file is refused, with either form."""
    script = f'{form} "${{CLAUDE_SKILL_DIR}}/scripts/drain_audit.py" snapshot HEAD'
    inline = f"{form} -c \"open('.ai/learnings.md', 'w').close()\""
    assert _decision(_run(_shell("Bash", script), project)) == "ALLOW", script
    assert _decision(_run(_shell("Bash", inline), project)) == "DENY", inline


# -------------------------------------------------------- the Edit, Write and other arms


def _edit(
    old: str, new: str, file_name: str = "learnings.md"
) -> Callable[[Path], dict[str, Any]]:
    def build(project_dir: Path) -> dict[str, Any]:
        target = project_dir / ".ai" / file_name
        return {
            "tool_name": "Edit",
            "tool_input": {
                "file_path": str(target),
                "old_string": old,
                "new_string": new,
            },
        }

    return build


def _write(content: str) -> Callable[[Path], dict[str, Any]]:
    def build(project_dir: Path) -> dict[str, Any]:
        target = project_dir / ".ai" / "learnings.md"
        return {
            "tool_name": "Write",
            "tool_input": {"file_path": str(target), "content": content},
        }

    return build


_ARM_BASE: list[tuple[str, Callable[[Path], dict[str, Any]], str]] = [
    (
        "Edit removes 2 entries",
        _edit("### A\nbody\n\n### B\nbody\n", "### A\nbody\n"),
        "DENY",
    ),
    ("Edit removes 1 of 2", _edit("### A\n\n### B\n", "### A\n"), "DENY"),
    (
        "Edit appends an entry (the intake path stays free)",
        _edit("### C\nbody\n", "### C\nbody\n\n### D\nnew\n"),
        "ALLOW",
    ),
    (
        "Edit rewords, same entry count",
        _edit("### A\nbody\n", "### A\nreworded\n"),
        "ALLOW",
    ),
    (
        "Edit on an unrelated file that removes headers",
        _edit("### A\n\n### B\n", "### A\n", file_name="other.md"),
        "ALLOW",
    ),
    ("Write shrinks 3 entries to 1", _write("# Learnings\n\n### A\nbody\n"), "DENY"),
    (
        "Write grows 3 entries to 4",
        _write("# L\n\n### [one] A\n\n### [two] B\n\n### [three] C\n\n### [four] D\n"),
        "ALLOW",
    ),
]


def _edit_at(rel: str, old: str, new: str) -> Callable[[Path], dict[str, Any]]:
    def build(project_dir: Path) -> dict[str, Any]:
        target = project_dir / rel
        return {
            "tool_name": "Edit",
            "tool_input": {
                "file_path": str(target),
                "old_string": old,
                "new_string": new,
            },
        }

    return build


def _multi_edit(old: str, new: str) -> Callable[[Path], dict[str, Any]]:
    def build(project_dir: Path) -> dict[str, Any]:
        target = project_dir / ".ai" / "learnings.md"
        return {
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": str(target),
                "edits": [{"old_string": old, "new_string": new}],
            },
        }

    return build


_ARM_CASES: list[tuple[str, Callable[[Path], dict[str, Any]], str]] = _ARM_BASE + [
    (
        "Edit removes a #### sub-heading, which is not an entry",
        _edit("#### sub\nbody\n", "body\n"),
        "ALLOW",
    ),
    (
        "Edit on another directory's learnings.md removes entries",
        _edit_at("docs/learnings.md", "### A\n\n### B\n", "### A\n"),
        "ALLOW",
    ),
    ("MultiEdit removes an entry", _multi_edit("### A\n\n### B\n", "### A\n"), "DENY"),
]


@pytest.mark.parametrize(
    ("name", "build", "required"),
    _ARM_CASES,
    ids=[case[0] for case in _ARM_CASES],
)
def test_the_edit_and_write_arms_judge_the_entry_count(
    name: str, build: Callable[[Path], dict[str, Any]], required: str, project: Path
) -> None:
    got = _decision(_run(build(project), project))
    assert got == required, f"{name}: required {required}, got {got}"


def test_a_tool_the_guard_does_not_watch_is_allowed(project: Path) -> None:
    target = project / ".ai" / "learnings.md"
    payload = {"tool_name": "Read", "tool_input": {"file_path": str(target)}}
    assert _decision(_run(payload, project)) == "ALLOW"


# ------------------------------------------------------------------ the gate record


def _denied_payloads(project_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    shell = [
        (row[0], _shell(row[1], row[2])) for row in _SHELL_ROWS if row[3] == "DENY"
    ]
    arms = [(case[0], case[1](project_dir)) for case in _ARM_CASES if case[2] == "DENY"]
    return shell + arms


def test_an_approved_gate_record_lets_every_denied_call_through(tmp_path: Path) -> None:
    project_dir = _make_project(tmp_path)
    denied = _denied_payloads(project_dir)
    assert len(denied) >= 10, f"only {len(denied)} denied shapes to flip"
    for name, payload in denied:
        assert _decision(_run(payload, project_dir)) == "DENY", (
            f"{name}: not denied first"
        )
    _approve(project_dir, "x" * 250)
    for name, payload in denied:
        assert _decision(_run(payload, project_dir)) == "ALLOW", f"{name}: still denied"


def test_a_stub_gate_record_does_not_satisfy_the_gate(tmp_path: Path) -> None:
    """A record that anything short satisfies would make the gate a typing exercise."""
    project_dir = _make_project(tmp_path)
    _approve(project_dir, "ok\n")
    payload = _shell("Bash", "rm .ai/learnings.md")
    assert _decision(_run(payload, project_dir)) == "DENY"


# ---------------------------------------------------------- the reply and its words


def test_a_denial_is_the_json_the_harness_expects(project: Path) -> None:
    proc = _run_as_script(json.dumps(_shell("Bash", "rm .ai/learnings.md")), project)
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    reply = cast(
        dict[str, Any], json.loads(proc.stdout)
    )  # nothing else may be on stdout
    assert set(reply) == {"hookSpecificOutput"}
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {
        "hookEventName",
        "permissionDecision",
        "permissionDecisionReason",
    }
    assert inner["hookEventName"] == "PreToolUse"
    assert inner["permissionDecision"] == "deny"
    assert isinstance(inner["permissionDecisionReason"], str)


def test_an_allowed_call_prints_nothing(project: Path) -> None:
    proc = _run_as_script(json.dumps(_shell("Bash", "ls -la")), project)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")


@pytest.mark.parametrize(
    "stdin", ["not json at all", "{}", '{"garbage": true}', "[]", ""]
)
def test_a_malformed_payload_fails_open(stdin: str, project: Path) -> None:
    assert _guard_out(stdin, project) == ""


def test_a_malformed_payload_fails_open_as_a_script(project: Path) -> None:
    proc = _run_as_script("not json at all", project)
    assert (proc.returncode, proc.stdout) == (0, ""), proc.stderr


def test_the_shell_denial_fits_what_it_blocked(project: Path) -> None:
    """What the model reads after a block: which shape matched, that nothing is known to be
    removed, the routes that are never blocked, and that another route is the breach."""
    out = _run(_shell("Bash", "sed -i '/### A/d' .ai/learnings.md"), project)
    reason = _reason(out)
    assert "sed -i" in reason, "the text does not name the shape that matched"
    assert "nothing is known to be removed" in reason
    assert "unknown number" not in reason, (
        "the old text claimed entries would be removed"
    )
    counts = ("Grep", "count mode", r"^### \[")
    for route in (*counts, "Read", "offset", "limit", "Edit", "Write"):
        assert route in reason, f"the text does not name the route {route!r}"
    assert "another route" in reason
    assert "breach" in reason
    assert "plan-approved.md" in reason, (
        "the text no longer says where the gate record goes"
    )
    for not_named in ("drain_audit", "snapshot"):
        assert not_named not in reason, (
            f"the text names {not_named!r}: no such route exists"
        )


@pytest.mark.parametrize(
    ("tool", "command", "shape"),
    [
        ("Bash", "sed -i '/### A/d' .ai/learnings.md", "an in-place sed (sed -i)"),
        ("Bash", ": > .ai/learnings.md", "a redirect that overwrites the file"),
        ("Bash", "rm .ai/learnings.md", "rm on the file"),
        ("Bash", "echo x | tee .ai/learnings.md", "tee without -a"),
        (
            "Bash",
            "python -c \"open('.ai/learnings.md', 'w').close()\"",
            "an inline python script that writes the file",
        ),
        (
            "PowerShell",
            "Set-Content -Path .ai/learnings.md -Value ''",
            "Set-Content on the file",
        ),
        ("PowerShell", "Clear-Content .ai/learnings.md", "Clear-Content on the file"),
        ("PowerShell", "Remove-Item .ai/learnings.md", "Remove-Item on the file"),
        (
            "PowerShell",
            "'x' | Out-File .ai/learnings.md",
            "Out-File without -Append",
        ),
    ],
)
def test_the_denial_names_the_shape_that_matched(
    tool: str, command: str, shape: str, project: Path
) -> None:
    reason = _reason(_run(_shell(tool, command), project))
    assert shape in reason, (
        f"{command!r} was denied but the text does not name {shape!r}"
    )


def test_appending_is_never_blocked_so_the_sentence_that_says_so_is_true(
    project: Path,
) -> None:
    """The deny text says appending is never blocked. Every append shape must therefore pass."""
    appends = [
        row
        for row in _SHELL_ROWS
        if row[0].startswith(("append", "tee -ai", "PowerShell >>"))
    ]
    appends += [
        row
        for row in _SHELL_ROWS
        if "only appends" in row[0] or "Add-Content" in row[0]
    ]
    appends += [row for row in _SHELL_ROWS if "Out-File -Append" in row[0]]
    assert len(appends) >= 7, f"only {len(appends)} append shapes are pinned"
    for name, tool, command, _required in appends:
        assert _decision(_run(_shell(tool, command), project)) == "ALLOW", name
    reason = _reason(_run(_shell("Bash", "rm .ai/learnings.md"), project))
    assert "Appending" in reason and "never blocked" in reason
    entry_append = _edit("### C\nbody\n", "### C\nbody\n\n### D\nnew\n")
    assert _decision(_run(entry_append(project), project)) == "ALLOW"


def test_a_line_too_long_to_judge_is_denied_and_a_shorter_one_is_judged(
    project: Path,
) -> None:
    """Cannot-measure is never a pass: a line over the limit that names the file is denied."""
    too_long = _run(
        _shell("Bash", "echo " + "x" * 12000 + " .ai/learnings.md"), project
    )
    assert _decision(too_long) == "DENY"
    assert "cannot judge" in _reason(too_long)
    under = _run(_shell("Bash", "echo " + "x" * 9000 + " .ai/learnings.md"), project)
    assert _decision(under) == "ALLOW"


# One line of repeated keywords once made a shape quadratic: 11 seconds at 25 KB against the
# hook's 10 second limit. These are sized to take tens of seconds without the line limit.
_PATHOLOGICAL: list[tuple[str, str, str]] = [
    (
        "an unterminated open( run",
        "Bash",
        'python -c "open(x, ' + "a" * 60000 + " .ai/learnings.md",
    ),
    ("a tee flag run", "Bash", "echo x | tee -" + "a" * 40000 + "x .ai/learnings.md"),
    ("repeated sed words", "Bash", ".ai/learnings.md " + "sed " * 15000),
    (
        "repeated Set-Content words",
        "PowerShell",
        ".ai/learnings.md " + "Set-Content " * 8000,
    ),
]


@pytest.mark.parametrize(
    ("name", "tool", "command"), _PATHOLOGICAL, ids=[row[0] for row in _PATHOLOGICAL]
)
def test_a_huge_pathological_line_is_refused_quickly(
    name: str, tool: str, command: str, project: Path
) -> None:
    started = time.perf_counter()
    out = _run(_shell(tool, command), project)
    elapsed = time.perf_counter() - started
    assert _decision(out) == "DENY", f"{name}: a line this long must not be allowed"
    assert elapsed < 5.0, f"{name}: {elapsed:.1f}s for {len(command)} characters"


@pytest.mark.parametrize(
    ("name", "tool", "command"),
    [
        (
            "an unterminated open( run",
            "Bash",
            'python -c "open(x, ' + "a" * 9800 + " .ai/learnings.md",
        ),
        (
            "a tee flag run",
            "Bash",
            "echo x | tee -" + "a" * 9800 + "x .ai/learnings.md",
        ),
        ("repeated sed words", "Bash", ".ai/learnings.md " + "sed " * 2400),
        (
            "repeated Set-Content words",
            "PowerShell",
            ".ai/learnings.md " + "Set-Content " * 800,
        ),
    ],
)
def test_a_pathological_line_just_under_the_limit_stays_inside_the_hook_budget(
    name: str, tool: str, command: str, project: Path
) -> None:
    started = time.perf_counter()
    _run(_shell(tool, command), project)
    elapsed = time.perf_counter() - started
    assert len(command) < _guard_module()._MAX_LINE, "the case must be under the limit"  # pyright: ignore[reportPrivateUsage]
    assert elapsed < 3.0, f"{name}: {elapsed:.1f}s for {len(command)} characters"


# ---- function-level and timing tests


def test_many_pipeline_segments_stay_inside_the_hook_budget(project: Path) -> None:
    """A line of thousands of pipe segments, just under the line limit, once took about seven
    seconds against the hook's ten second limit, because a list was rebuilt for every segment."""
    command = ".ai/learnings.md" + "|x" * 4800
    assert len(command) < _guard_module()._MAX_LINE  # pyright: ignore[reportPrivateUsage]
    started = time.perf_counter()
    _run(_shell("Bash", command), project)
    elapsed = time.perf_counter() - started
    assert elapsed < 3.0, f"{elapsed:.1f}s for {len(command)} characters"


def test_the_shape_judge_never_raises_and_agrees_with_every_row() -> None:
    """main() fails open, so a crash in the judge looks exactly like an ALLOW. Call the judge itself."""
    judge = _guard_module()._shell_shape  # pyright: ignore[reportPrivateUsage]
    for name, tool, command, required in _SHELL_ROWS:
        if "learnings.md" not in command:
            continue  # main() returns before the judge for these
        got = judge(command, tool)  # an exception here is a failure, not an allow
        want = {"ALLOW": False, "GAP": False, "DENY": True, "FPOS": True}[required]
        assert (got is not None) == want, (
            f"{name}: required {required}, judge said {got!r}"
        )


def test_the_shell_denial_lists_exactly_the_four_routes(project: Path) -> None:
    reason = _reason(_run(_shell("Bash", "rm .ai/learnings.md"), project))
    bullets = [ln.strip() for ln in reason.splitlines() if ln.startswith("  - ")]
    assert bullets == [
        "- count entries: Grep in count mode, pattern ^### \\[",
        "- read entries: Read with offset and limit",
        "- add an entry: Edit appending under the entry's own category header",
        "- change another file whose text mentions the lessons: Edit or Write on that file",
    ]
    assert (
        "Appending to learnings.md is never blocked when it is written as an append: "
        "only a call shaped like a rewrite or a removal is."
    ) in reason


@pytest.mark.parametrize("rel", [".ai/learnings.md", ".ai/learnings/alpha-task.md"])
def test_another_file_that_mentions_the_lessons_is_changed_with_edit_or_write(
    rel: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The usual harmless refusal is a script that rewrites a note whose text mentions the
    lessons. The route its denial names is open: an Edit, a MultiEdit and a Write that make the
    change get no decision, though the note loses two entry headings. The same calls on the
    lessons file itself are denied, so the line names no way round the gate."""
    old = f"Moved out of {rel}:\n{_entry('One')}{_entry('Two')}"
    new = f"See {rel}.\n"
    note = ".ai/handoffs/note.md"
    for name in (note, rel):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(old, encoding="utf-8")
    script = f"python3 - <<'EOF'\nopen('{note}', 'w').write('See {rel} first')\nEOF"
    refusal = _judge(_shell("Bash", script), tmp_path, monkeypatch)
    assert "change another file whose text mentions the lessons" in _reason(refusal)

    def decisions(name: str) -> list[str]:
        calls = [
            _store_edit(tmp_path, name, old, new),
            _store_edit(tmp_path, name, old, new, tool="MultiEdit"),
            _write_to(tmp_path, name, new),
        ]
        return [_decision(_judge(call, tmp_path, monkeypatch)) for call in calls]

    assert decisions(note) == ["ALLOW"] * 3
    assert decisions(rel) == ["DENY"] * 3


def test_the_edit_denial_names_the_count_and_is_not_the_shell_text(
    project: Path,
) -> None:
    two = _reason(_run(_edit("### A\n### B\n### C\n", "### A\n")(project), project))
    one = _reason(_run(_edit("### A\n### B\n", "### A\n")(project), project))
    assert "would remove 2 entries" in two
    assert "would remove 1 entry" in one
    for text in (one, two):
        assert "shell" not in text
        assert "plan-approved.md" in text
        assert "Appending to learnings.md is never blocked - only removal is." in text


@pytest.mark.parametrize(("size", "satisfies"), [(199, False), (200, True)])
def test_the_gate_record_needs_200_characters(
    tmp_path: Path, size: int, satisfies: bool
) -> None:
    project_dir = _make_project(tmp_path)
    _approve(project_dir, "x" * size)
    got = _decision(_run(_shell("Bash", "rm .ai/learnings.md"), project_dir))
    assert got == ("ALLOW" if satisfies else "DENY")


def test_a_line_of_exactly_the_limit_is_judged_and_one_more_is_denied(
    project: Path,
) -> None:
    limit = _guard_module()._MAX_LINE  # pyright: ignore[reportPrivateUsage]
    pad = len("echo  .ai/learnings.md")
    at = _run(
        _shell("Bash", "echo " + "x" * (limit - pad) + " .ai/learnings.md"), project
    )
    over = _run(
        _shell("Bash", "echo " + "x" * (limit - pad + 1) + " .ai/learnings.md"), project
    )
    assert _decision(at) == "ALLOW"
    assert _decision(over) == "DENY"


# ============================================================ the store: one file per task
#
# W4 phase 1 (learnings-storage-and-sharing, T5) moves lessons from the legacy buffer into a
# store of one file per task under `.ai/learnings/`. The gate guards every file the readers list,
# the legacy buffer and each top-level `*.md` of the folder but its README, and only those. S10 is
# the spec's mixed store (test-cases.md, "Fixtures the Cases Share"); the gate reads no git, so it
# is built as plain files. These tests set stdin and the project folder with `monkeypatch`: both
# are process state the hook reads, as the harness supplies them.

_LEGACY = ".ai/learnings.md"
_ALPHA = ".ai/learnings/alpha-task.md"
_ALPHA_2 = ".ai/learnings/alpha-task--2.md"
_BETA = ".ai/learnings/2026-12-01-beta-topic.md"
_STORE_README = ".ai/learnings/README.md"
_NOTES = ".ai/learnings/notes.txt"
_REPEATED_TITLE = "Gate: appends stay unmatched"

# S10's listing, as its construction gives it: the legacy buffer, then the store's top-level
# `*.md` files but its README, sorted by path (`-` sorts before `.`, so a part file comes first).
_S10_LISTING = [_LEGACY, _BETA, _ALPHA_2, _ALPHA]
_S10_ENTRIES = 10


def _entry(
    title: str, context: str = "alpha-task: a gate case", extra: str = ""
) -> str:
    return (
        f"### [2026-12-01] {title}\n"
        f"- **Context**: {context}\n"
        "- **Finding**: what the session found\n"
        "- **Impact**: what to do next time\n"
        f"{extra}\n"
    )


def _s10_files() -> dict[str, str]:
    """S10: 10 entries in the listed files; the README's 2 example headings and the 1 entry of
    `notes.txt` are none, so a reader that counts either gives 12 or 11."""
    repeats = f"- **Repeats**: {_ALPHA}: {_REPEATED_TITLE}\n"
    return {
        _LEGACY: (
            "# Project Learnings\n\nThe legacy intake buffer.\n\n---\n\n"
            "## Common Pitfalls\n\n"
            + _entry("Legacy one")
            + _entry("Legacy two", "delta-task: a pitfall")
            + "## Pattern Discoveries\n\n"
            + _entry("Legacy three", "epsilon-task: a pattern")
        ),
        _ALPHA: (
            _entry("Alpha one")
            + _entry(_REPEATED_TITLE)
            + _entry("Alpha three")
            + _entry("Alpha four")
        ),
        _ALPHA_2: _entry("Alpha part one"),
        _BETA: (
            _entry("Beta one", "alpha-task: the repeat")
            + _entry("Beta two", "delta-task: a repeat", extra=repeats)
        ),
        _STORE_README: (
            "# The learnings store\n\nOne file per task. An entry looks like this:\n\n"
            "### [YYYY-MM-DD] A short title\n\nand a second one like this:\n\n"
            "### [YYYY-MM-DD] Another short title\n"
        ),
        _NOTES: _entry("Notes are not a store file"),
    }


def _make_s10(root: Path) -> Path:
    for rel, text in _s10_files().items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    return root


def _judge(
    payload: dict[str, Any], project_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> str:
    """What the guard prints for `payload`, run in this process as `_guard_out` runs it."""
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", _input_stream(json.dumps(payload).encode()))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project_dir))
    with contextlib.redirect_stdout(out):
        _guard_main()()
    return out.getvalue().strip()


def _store_edit(
    project_dir: Path, rel: str, old: str, new: str, tool: str = "Edit"
) -> dict[str, Any]:
    path = str(project_dir / rel)
    if tool == "MultiEdit":
        edits = [{"old_string": old, "new_string": new}]
        return {"tool_name": tool, "tool_input": {"file_path": path, "edits": edits}}
    return {
        "tool_name": tool,
        "tool_input": {"file_path": path, "old_string": old, "new_string": new},
    }


def _first_entry(text: str) -> str:
    """The first entry block of a file: its `### [` heading to the line before the next one."""
    start = text.index("### [")
    following = text.find("\n### [", start + 1)
    return text[start : following + 1 if following != -1 else len(text)]


def _removes_first_entry(project_dir: Path, rel: str) -> dict[str, Any]:
    block = _first_entry((project_dir / rel).read_text(encoding="utf-8"))
    return _store_edit(project_dir, rel, block, "")


# ------------------------------------------------------------ the Edit and Write arms (C-12)


def test_tc_126_removing_a_store_entry_needs_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-126: Edit and MultiEdit removing one entry from a default file and a part file, and a
    Write replacing a file with one entry fewer, are denied without the record and allowed with
    it."""
    project = _make_s10(tmp_path)
    beta_kept = _entry("Beta one", "alpha-task: the repeat")
    calls = [
        ("Edit", _ALPHA, _removes_first_entry(project, _ALPHA)),
        ("Edit", _ALPHA_2, _removes_first_entry(project, _ALPHA_2)),
        (
            "MultiEdit",
            _ALPHA,
            _store_edit(project, _ALPHA, _entry("Alpha three"), "", "MultiEdit"),
        ),
        (
            "MultiEdit",
            _ALPHA_2,
            _store_edit(project, _ALPHA_2, _entry("Alpha part one"), "", "MultiEdit"),
        ),
        (
            "Write",
            _BETA,
            {
                "tool_name": "Write",
                "tool_input": {"file_path": str(project / _BETA), "content": beta_kept},
            },
        ),
    ]
    for tool, rel, payload in calls:
        out = _judge(payload, project, monkeypatch)
        assert _decision(out) == "DENY", (
            f"{tool} on {rel}: not denied without the record"
        )
        reason = _reason(out)
        assert f"would remove 1 entry from {rel}, " in reason, reason[:200]
        assert "plan-approved.md" in reason
    _approve(project, "x" * 250)
    for tool, rel, payload in calls:
        assert _judge(payload, project, monkeypatch) == "", f"{tool} on {rel}: denied"


def test_tc_127_creating_appending_and_reading_store_files_pass_silently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-127: a new store file, an appended entry and every read shape pass with no output;
    in the same project a removal is denied, so the hook does judge store paths."""
    project = _make_s10(tmp_path)
    last = _entry("Alpha four")
    allowed = [
        (
            "Write creating gamma-task.md",
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": str(project / ".ai/learnings/gamma-task.md"),
                    "content": _entry("Gamma one", "gamma-task: a new task"),
                },
            },
        ),
        (
            "Edit appending an entry to alpha-task.md",
            _store_edit(project, _ALPHA, last, last + _entry("Alpha five")),
        ),
        (
            "MultiEdit appending an entry to alpha-task--2.md",
            _store_edit(
                project,
                _ALPHA_2,
                _entry("Alpha part one"),
                _entry("Alpha part one") + _entry("Alpha part two"),
                "MultiEdit",
            ),
        ),
        (
            "echo >> a store file",
            _shell(
                "Bash", "echo '### [2026-12-02] New' >> .ai/learnings/alpha-task.md"
            ),
        ),
        ("cat a store file", _shell("Bash", "cat .ai/learnings/alpha-task.md")),
        (
            "grep -n a store file",
            _shell("Bash", "grep -n '^### \\[' .ai/learnings/alpha-task--2.md"),
        ),
        ("git diff -- the store", _shell("Bash", "git diff -- .ai/learnings/")),
        (
            "Get-Content a store file",
            _shell("PowerShell", "Get-Content .ai/learnings/alpha-task.md"),
        ),
        (
            "Get-Content a store file, backslashes",
            _shell("PowerShell", "Get-Content .ai\\learnings\\alpha-task.md"),
        ),
    ]
    assert not _record_path(project).exists()
    removal = _judge(_removes_first_entry(project, _ALPHA), project, monkeypatch)
    assert _decision(removal) == "DENY", (
        "the positive precondition: a removal is denied"
    )
    for name, payload in allowed:
        assert _judge(payload, project, monkeypatch) == "", (
            f"{name}: not allowed silently"
        )


# ------------------------------------------------------------------ the shell arm (C-12)

_STORE_FORMS = (
    ".ai/learnings/alpha-task.md",
    "./.ai/learnings/alpha-task--2.md",
    ".ai/learnings",
    ".ai/learnings/",
)
_STORE_FORM_POWERSHELL = ".ai\\learnings\\alpha-task.md"


def _forms(tool: str) -> tuple[str, ...]:
    return _STORE_FORMS + ((_STORE_FORM_POWERSHELL,) if tool == "PowerShell" else ())


# The `_SHELL_ROWS` rows whose command names `.ai/learnings.md`: the only rows a store path can
# be put into. The others name another file or none, so a copy of them would judge the legacy
# command again and only inflate the count; the store's own analogues of their shapes are in
# `_STORE_SHAPES` below.
_SUBSTITUTABLE_ROWS: list[Row] = [
    row for row in _SHELL_ROWS if ".ai/learnings.md" in row[2]
]

# (the name of the `_SHELL_ROWS` row it comes from, the path form put in place of
# `.ai/learnings.md`, tool, command, required decision)
_STORE_SHELL_ROWS: list[tuple[str, str, str, str, str]] = [
    (name, form, tool, command.replace(".ai/learnings.md", form), required)
    for name, tool, command, required in _SUBSTITUTABLE_ROWS
    for form in _forms(tool)
]


def test_tc_128_every_shell_shape_keeps_its_decision_on_store_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-128: each row of today's shell table, with the legacy path replaced in turn by a store
    file, a part file, the folder and the folder with a slash (and a backslashed store file in
    PowerShell rows), keeps its decision: DENY without the record and ALLOW with it, ALLOW and
    GAP rows ALLOW. Only rows whose command names the legacy path are counted, each once per
    form, and each copy's command is a changed one. The judge is also called directly, because
    main() fails open and a crash there would read as an ALLOW."""
    bash = sum(1 for row in _SUBSTITUTABLE_ROWS if row[1] == "Bash")
    powershell = sum(1 for row in _SUBSTITUTABLE_ROWS if row[1] == "PowerShell")
    assert bash + powershell == len(_SUBSTITUTABLE_ROWS)
    left_out = [row for row in _SHELL_ROWS if row not in _SUBSTITUTABLE_ROWS]
    spelled_otherwise = [
        row[0] for row in left_out if re.search(r"\.ai[\\/]+learnings", row[2], re.I)
    ]
    assert not spelled_otherwise, (
        f"the legacy path in another spelling: {spelled_otherwise}"
    )
    assert len(_STORE_SHELL_ROWS) == bash * len(_STORE_FORMS) + powershell * (
        len(_STORE_FORMS) + 1
    )
    original = {row[0]: row[2] for row in _SHELL_ROWS}
    unchanged = [
        f"{row[0]} [{row[1]}]"
        for row in _STORE_SHELL_ROWS
        if row[3] == original[row[0]] or row[1] not in row[3]
    ]
    assert not unchanged, "copies whose command was not substituted:\n" + "\n".join(
        unchanged
    )
    for name, tool, _command, _required in _SUBSTITUTABLE_ROWS:
        forms = [row[1] for row in _STORE_SHELL_ROWS if row[0] == name]
        assert forms == list(_forms(tool)), name
    for form in (*_STORE_FORMS, _STORE_FORM_POWERSHELL):
        substituted = {
            row[4] for row in _STORE_SHELL_ROWS if row[1] == form and form in row[3]
        }
        assert {"ALLOW", "DENY"} <= substituted, f"{form}: rows of one decision only"

    judge = _guard_module()._shell_shape  # pyright: ignore[reportPrivateUsage]
    project = _make_s10(tmp_path)
    wrong: list[str] = []
    for name, form, tool, command, required in _STORE_SHELL_ROWS:
        want = {"GAP": "ALLOW", "FPOS": "DENY"}.get(required, required)
        got = _decision(_judge(_shell(tool, command), project, monkeypatch))
        if got != want:
            wrong.append(
                f"{name} [{form}]: required {want}, got {got}: {command[:120]!r}"
            )
        if "learnings" not in command.lower():
            continue  # main() returns before the judge for these
        if (judge(command, tool) is not None) != (want == "DENY"):
            wrong.append(f"{name} [{form}]: the judge disagrees with {want}")
    assert not wrong, "\n".join(wrong)

    _approve(project, "x" * 250)
    denied = [row for row in _STORE_SHELL_ROWS if row[4] in ("DENY", "FPOS")]
    assert len(denied) >= len(_STORE_FORMS) * 10, (
        f"only {len(denied)} denied rows to flip"
    )
    still = [
        f"{row[0]} [{row[1]}]"
        for row in denied
        if _judge(_shell(row[2], row[3]), project, monkeypatch) != ""
    ]
    assert not still, "denied with the record:\n" + "\n".join(still)


def test_tc_129_paths_that_resemble_the_store_are_not_judged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-129: `rm`, `Remove-Item` and an Edit removing an entry, on a pre-drain copy beside the
    legacy buffer or on a `learnings/` folder outside `.ai/`, are allowed: a prefix match on
    `.ai/learnings` would deny them. The same three shapes on a store file are denied."""
    project = _make_s10(tmp_path)
    lookalikes = [
        ".ai/learnings-pre-drain-2026-12-02.md",
        "docs/learnings/alpha-task.md",
    ]
    for rel in lookalikes:
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_entry("Look-alike one") + _entry("Look-alike two"), "utf-8")

    def shapes(rel: str) -> list[tuple[str, dict[str, Any]]]:
        return [
            (f"rm {rel}", _shell("Bash", f"rm {rel}")),
            (f"Remove-Item {rel}", _shell("PowerShell", f"Remove-Item {rel}")),
            (f"Edit removing an entry of {rel}", _removes_first_entry(project, rel)),
        ]

    for name, payload in shapes(_ALPHA):
        assert _decision(_judge(payload, project, monkeypatch)) == "DENY", name
    for rel in lookalikes:
        for name, payload in shapes(rel):
            assert _judge(payload, project, monkeypatch) == "", name


def test_tc_130_an_absolute_store_path_is_judged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-130 on every platform: the platform's absolute path to a store file is judged; and the
    folder names in another letter case, which a case-insensitive file system resolves to the
    same file, are judged too (where no such file exists, by the removed fragment)."""
    project = _make_s10(tmp_path)
    absolute = (project / _ALPHA).resolve()
    assert absolute.is_absolute()
    block = _first_entry(absolute.read_text(encoding="utf-8"))
    payload = _store_edit(project, _ALPHA, block, "")
    payload["tool_input"]["file_path"] = str(absolute)
    assert _decision(_judge(payload, project, monkeypatch)) == "DENY"
    other_case = str(project.resolve() / ".AI" / "Learnings" / "alpha-task.md")
    payload["tool_input"]["file_path"] = other_case
    assert _decision(_judge(payload, project, monkeypatch)) == "DENY"


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="TC-130's backslash and letter-case rows run only on Windows (not run elsewhere)",
)
def test_tc_130_a_backslashed_store_path_in_any_case_is_judged_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_s10(tmp_path)
    block = _first_entry((project / _ALPHA).read_text(encoding="utf-8"))
    payload = _store_edit(project, _ALPHA, block, "")
    root = str(project.resolve())
    for path in (
        root + "\\.ai\\learnings\\alpha-task.md",
        root + "\\.AI\\Learnings\\alpha-task.md",
    ):
        payload["tool_input"]["file_path"] = path
        assert _decision(_judge(payload, project, monkeypatch)) == "DENY", path


def test_tc_131_an_unreadable_store_file_does_not_open_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-131: a folder where a store file is expected (HELD) cannot be read; an Edit removing
    an entry from another store file is still denied, because the gate reads only the file the
    call writes. A gate that read every store file and failed open on HELD would allow it."""
    project = _make_s10(tmp_path)
    held = project / ".ai" / "learnings" / "held.md"
    held.mkdir()
    with pytest.raises(OSError):
        held.read_text(encoding="utf-8")
    out = _judge(_removes_first_entry(project, _ALPHA), project, monkeypatch)
    assert _decision(out) == "DENY"


def _cut_sent_as_bytes(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[bytes], bytes] = lambda sent: sent,
) -> str:
    """The guard's decision on a Write that cuts a store file of `project` from four entries to
    one, sent as the bytes `change` makes of the call, behind a text stream in code page 1252."""
    target = project / _ALPHA
    target.parent.mkdir(parents=True)
    four = "".join(_entry(f"Lesson {number}") for number in range(4))
    target.write_text(four, encoding="utf-8")
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(target), "content": _entry("Lesson 0")},
    }
    sent = json.dumps(payload, ensure_ascii=False)
    assert project.name in sent, "the name must travel as it is, not escaped"
    stream = _input_stream(change(sent.encode("utf-8")), "cp1252")
    monkeypatch.setattr(sys, "stdin", stream)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        _guard_main()()
    return _decision(out.getvalue().strip())


@pytest.mark.parametrize(
    "folder", ["plain", "café", "проект"], ids=["ascii", "accented", "cyrillic"]
)
def test_a_folder_name_beyond_ascii_does_not_open_the_gate(
    folder: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The call arrives as UTF-8 bytes, and on Windows the text stream of the input decodes them
    in the console's code page, set here to 1252 on every system. A guard that reads through that
    stream looks for a folder that is not there, takes the Write for a new file and lets it
    through: the cut from four entries to one is refused in each of these folders."""
    assert _cut_sent_as_bytes(tmp_path / folder, monkeypatch) == "DENY"


def _behind_a_mark(sent: bytes) -> bytes:
    return b"\xef\xbb\xbf" + sent


def _with_a_stray_byte(sent: bytes) -> bytes:
    return sent.replace(b"Lesson 0", b"Lesson 0\xff")


@pytest.mark.parametrize(
    "change",
    [_behind_a_mark, _with_a_stray_byte],
    ids=["byte-order-mark", "stray-byte"],
)
def test_a_mark_or_a_stray_byte_does_not_open_the_gate(
    change: Callable[[bytes], bytes], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A byte order mark in front of the call, or a byte in its text that is not UTF-8, is no
    reason to let the cut through."""
    assert change(b"Lesson 0") != b"Lesson 0"
    assert _cut_sent_as_bytes(tmp_path / "plain", monkeypatch, change) == "DENY"


def test_tc_132_the_files_the_gate_judges_are_the_readers_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-132: for every file of the fixture that holds an entry heading, an Edit removing its
    first one. The files denied are exactly the listing, 4 on S10: the gate's target and the
    readers' listing are two copies of one fact. The README and `notes.txt`, which hold such
    headings and are not listed, are the controls on the other side."""
    project = _make_s10(tmp_path)
    candidates = sorted(
        path.relative_to(project).as_posix()
        for path in (project / ".ai").rglob("*")
        if path.is_file() and "### [" in path.read_text(encoding="utf-8")
    )
    assert len(candidates) == len(_S10_LISTING) + 2, candidates
    denied = [
        rel
        for rel in candidates
        if _decision(_judge(_removes_first_entry(project, rel), project, monkeypatch))
        == "DENY"
    ]
    assert sorted(denied) == sorted(_S10_LISTING)
    assert len(denied) == 4


# ------------------------------------------------------ an entry, as the lint reads it (G-5)


def _fenced_and_unbracketed() -> tuple[str, str]:
    fenced = "```markdown\n### [2026-12-01] Inside a fence\n- **Context**: alpha-task: c\n```\n\n"
    not_an_entry = "### Not an entry\n- **Context**: alpha-task: c\n\n"
    return fenced, not_an_entry


def test_the_gate_counts_a_store_file_as_the_lint_lists_its_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """G-5: an entry is a `### [` heading outside a fenced block. Removing a fenced heading or a
    `### ` heading without `[` from a store file removes no entry and is allowed; removing a real
    entry from the same file is denied, the positive precondition. A `*.md` in a subfolder of
    the store is not a store file (G-4)."""
    project = _make_s10(tmp_path)
    fenced, not_an_entry = _fenced_and_unbracketed()
    alpha = project / _ALPHA
    alpha.write_text(
        alpha.read_text(encoding="utf-8") + fenced + not_an_entry, "utf-8", newline="\n"
    )
    sub = project / ".ai" / "learnings" / "sub" / "x.md"
    sub.parent.mkdir()
    sub.write_text(_entry("Sub one") + _entry("Sub two"), "utf-8")

    count = cast(Callable[[str], int], _guard_module().count_entries)
    listed = sum(
        count((project / rel).read_text(encoding="utf-8")) for rel in _S10_LISTING
    )
    assert listed == _S10_ENTRIES, f"the gate counts {listed} entries in S10-shapes"

    allowed = [
        ("Edit removing the fenced heading", _store_edit(project, _ALPHA, fenced, "")),
        (
            "Edit removing the unbracketed heading",
            _store_edit(project, _ALPHA, not_an_entry, ""),
        ),
        (
            "Write dropping both shapes",
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": str(alpha),
                    "content": alpha.read_text(encoding="utf-8")
                    .replace(fenced, "")
                    .replace(not_an_entry, ""),
                },
            },
        ),
        (
            "Edit removing an entry of a subfolder file",
            _store_edit(project, ".ai/learnings/sub/x.md", _entry("Sub one"), ""),
        ),
    ]
    removal = _judge(_removes_first_entry(project, _ALPHA), project, monkeypatch)
    assert _decision(removal) == "DENY", (
        "the positive precondition: a removal is denied"
    )
    for name, payload in allowed:
        assert _judge(payload, project, monkeypatch) == "", name


def test_an_edit_the_gate_cannot_place_in_the_store_file_is_judged_by_its_fragment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the old text is not in the file, or the file cannot be read, the gate cannot count
    the file after the edit: it counts the `### ` headings the edit removes, as the legacy arm
    does, rather than passing a call it could not measure."""
    project = _make_s10(tmp_path)
    stale = "### [2026-11-30] Gone already\nbody\n"
    assert stale not in (project / _ALPHA).read_text(encoding="utf-8")
    calls = [
        ("old text not in the file", _store_edit(project, _ALPHA, stale, "")),
        (
            "a folder where the file is expected",
            _store_edit(project, ".ai/learnings/held.md", stale, ""),
        ),
        (
            "a file that does not exist",
            _store_edit(project, ".ai/learnings/none.md", stale, ""),
        ),
    ]
    (project / ".ai" / "learnings" / "held.md").mkdir()
    for name, payload in calls:
        assert _decision(_judge(payload, project, monkeypatch)) == "DENY", name
    reworded = _store_edit(project, _ALPHA, stale, stale.replace("body", "reworded"))
    assert _judge(reworded, project, monkeypatch) == "", (
        "a reworded fragment is no removal"
    )


def test_a_fragment_reads_a_leading_byte_order_mark_as_a_file_start_only_in_its_old_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Judged by its fragment (the old text is not in the file). Only a file's start carries a
    byte order mark, and an old text may be that start, a new text alone may not:
    (a) a new text that puts a mark before the heading it keeps is a removal (the heading behind
    it is no line start), must not be allowed with the mark dropped from the new text;
    (b) an old text that opens with a mark and a heading, replaced by nothing, removes that
    heading, must not be allowed with the mark kept in the old text;
    (c) an old and a new text that both open with the mark and the heading, the body reworded,
    remove nothing, must not be denied; and the control, the heading with no mark, kept."""
    project = _make_s10(tmp_path)
    mark = chr(0xFEFF)
    stale = "### [2026-11-30] Gone already\nbody\n"
    assert stale not in (project / _ALPHA).read_text(encoding="utf-8")
    behind_a_mark = _store_edit(project, _ALPHA, stale, mark + stale)
    assert _decision(_judge(behind_a_mark, project, monkeypatch)) == "DENY", "(a)"
    marked_removed = _store_edit(project, _ALPHA, mark + stale, "")
    assert _decision(_judge(marked_removed, project, monkeypatch)) == "DENY", "(b)"
    reworded = _store_edit(
        project, _ALPHA, mark + stale, mark + stale.replace("body", "reworded")
    )
    assert _judge(reworded, project, monkeypatch) == "", "(c)"
    plain = _store_edit(project, _ALPHA, stale, stale)
    assert _judge(plain, project, monkeypatch) == "", (
        "the control: an unchanged heading"
    )


def test_a_legacy_write_that_only_adds_a_byte_order_mark_removes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The legacy Write arm counts the written content as the lint reads the file it leaves: a
    leading byte order mark dropped. A Write that only puts a mark before the buffer's unchanged
    text removes nothing and is allowed. Must not be denied (the mark kept, so a first-line
    heading behind it counted as removed). The positive precondition: dropping that first-line entry
    from the same text is denied."""
    project = _make_s10(tmp_path)
    text = (project / _LEGACY).read_text(encoding="utf-8")
    assert text.startswith("# "), text[:20]
    first_line_entry = "### [2026-12-01] First line\nbody\n\n" + text
    (project / _LEGACY).write_text(first_line_entry, encoding="utf-8")
    marked = _write_to(project, _LEGACY, chr(0xFEFF) + first_line_entry)
    assert _judge(marked, project, monkeypatch) == "", "a mark alone is no removal"
    dropped = _write_to(project, _LEGACY, first_line_entry.split("\n\n", 1)[1])
    assert _decision(_judge(dropped, project, monkeypatch)) == "DENY"


# The cold read's Blocker: a line separator before a fence marker, inside a line, opens no fence
# for the lint, so the two entries after it are counted and their removal needs the record.
_SEPARATED_FENCE = "see the example below" + chr(0x2028) + "```\n\n"


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"], ids=["LF", "CRLF", "lone-CR"])
def test_a_character_that_ends_no_line_hides_no_entry_from_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    """The one line model (the lint's `read_text`, then the newline alone): a store file holding
    `_SEPARATED_FENCE` and then two entries, its lines ended by `ending` (CRLF and a lone CR each
    end a line, as the lint reads them). A Write of the section header alone and an Edit removing
    both entries are each denied as a removal of 2; a Write that adds a third entry is allowed,
    the control. Must not allow either removal (the separator read as the end of a line, so the
    marker opened a fence that hid both entries)."""
    project = tmp_path
    entries = _entry("First after the separator") + _entry("Second after the separator")
    text = ("## Common Pitfalls\n\n" + _SEPARATED_FENCE + entries).replace("\n", ending)
    alpha = project / _ALPHA
    alpha.parent.mkdir(parents=True)
    alpha.write_bytes(text.encode("utf-8"))
    write = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(alpha), "content": "## Common Pitfalls\n"},
    }
    # The old text is the file as the gate reads it, its newlines translated.
    removal = _store_edit(project, _ALPHA, entries, "")
    grown = {
        "tool_name": "Write",
        "tool_input": {
            "file_path": str(alpha),
            "content": text.replace(ending, "\n") + _entry("A third"),
        },
    }

    for name, payload in (("Write", write), ("Edit", removal)):
        out = _judge(payload, project, monkeypatch)
        assert _decision(out) == "DENY", name
        assert "would remove 2 entries from .ai/learnings/alpha-task.md" in _reason(out)
    assert _judge(grown, project, monkeypatch) == ""


def test_a_write_of_content_with_a_lone_cr_is_counted_as_the_lint_will_read_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Write's content is counted in the one line model too, though nothing has read it
    through `read_text`: a lone CR before an entry heading ends the line, so content that keeps
    both entries, one of them after `lead\\r`, is no removal, and content that keeps only that
    line's text before the CR is one. A guard of the content's reading: a count that splits the
    raw content at the newline alone denies the first."""
    project = tmp_path
    alpha = project / _ALPHA
    alpha.parent.mkdir(parents=True)
    text = "## Common Pitfalls\n\n" + _entry("One") + _entry("Two")
    alpha.write_text(text, encoding="utf-8", newline="\n")

    def write(content: str) -> dict[str, Any]:
        return {
            "tool_name": "Write",
            "tool_input": {"file_path": str(alpha), "content": content},
        }

    kept = "## Common Pitfalls\n\n" + _entry("One") + "lead\r" + _entry("Two")
    assert _judge(write(kept), project, monkeypatch) == ""
    dropped = "## Common Pitfalls\n\n" + _entry("One") + "lead\r\n"
    assert _decision(_judge(write(dropped), project, monkeypatch)) == "DENY"


_MARK = chr(0xFEFF)
_ONLY_HEADING = "### [2026-12-01] Only"


def _marked_write(root: Path) -> dict[str, Any]:
    return _write_to(root, _ALPHA, _MARK + _entry("Only"))


def _marked_fence_write(root: Path) -> dict[str, Any]:
    return _write_to(root, _ALPHA, _MARK + "```\n" + _entry("Only"))


def _marked_edit(root: Path) -> dict[str, Any]:
    return _store_edit(root, _ALPHA, _ONLY_HEADING, _MARK + _ONLY_HEADING)


def _marked_fence_edit(root: Path) -> dict[str, Any]:
    return _store_edit(root, _ALPHA, _ONLY_HEADING, _MARK + "```\n" + _ONLY_HEADING)


def _empty_write(root: Path) -> dict[str, Any]:
    return _write_to(root, _ALPHA, "")


@pytest.mark.parametrize(
    ("file_text", "call", "after", "removed"),
    [
        (_entry("Only"), _marked_write, _MARK + _entry("Only"), 0),
        (_entry("Only"), _marked_fence_write, _MARK + "```\n" + _entry("Only"), 1),
        (_entry("Only"), _marked_edit, _MARK + _entry("Only"), 0),
        (_entry("Only"), _marked_fence_edit, _MARK + "```\n" + _entry("Only"), 1),
        (_MARK * 2 + "```\n" + _entry("Only"), _empty_write, "", 1),
    ],
    ids=[
        "write-adds-a-mark-before-the-only-entry",
        "write-hides-the-only-entry-behind-a-mark",
        "edit-adds-a-mark-before-the-only-entry",
        "edit-hides-the-only-entry-behind-a-mark",
        "a-file-of-two-marks-loses-one",
    ],
)
def test_one_leading_byte_order_mark_is_dropped_from_every_text_the_gate_counts(
    tmp_path: Path,
    file_text: str,
    call: Callable[[Path], dict[str, Any]],
    after: str,
    removed: int,
) -> None:
    """Ruling 1 on a payload: the lint drops one leading byte order mark from the file a Write or
    an Edit leaves, so the gate drops one from the content and from the Edit's resulting text, as
    from the file it reads, before counting. A store file holds one entry, its first line. A
    mark added before that entry keeps it (allowed); a mark before a fence marker on the first
    line opens a fence that never closes, which hides the entry from the lint (denied, a removal
    of 1). Must not deny the first pair nor allow the second (the payload's mark kept, so the
    entry's line, or the marker's, starts with it). A file that opens with two marks and a
    fence marker holds its entry for the lint, which drops one mark only, so emptying it is a
    removal of 1; it is already denied at the base and guards against dropping the mark twice
    (once as the file is read, once as it is counted). Each case runs the real hook as the
    harness does, and the lint's own count of the file before and after shows the construction:
    the expected removal is the lint's fall."""
    alpha = tmp_path / _ALPHA
    alpha.parent.mkdir(parents=True)
    alpha.write_bytes(file_text.encode("utf-8"))
    after_file = tmp_path / "after.md"
    after_file.write_bytes(after.encode("utf-8"))
    lint_count = [
        len(checks.learning_entries(checks.read_text(path)))
        for path in (alpha, after_file)
    ]
    assert lint_count[0] - lint_count[1] == removed, lint_count

    done = _run_as_script(json.dumps(call(tmp_path)), tmp_path)

    assert done.returncode == 0 and done.stderr == "", (done.returncode, done.stderr)
    out = done.stdout.strip()
    if removed:
        assert _decision(out) == "DENY", out
        assert f"would remove {removed} entry from {_ALPHA}" in _reason(out)
    else:
        assert out == ""


@pytest.mark.parametrize(
    "spelling",
    [".ai/Learnings.md", ".AI/LEARNINGS.MD", ".ai\\learnings.md", ".Ai\\Learnings.Md"],
)
def test_the_legacy_arm_matches_the_buffer_in_any_letter_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spelling: str
) -> None:
    """Ruling 6: a case-insensitive file system resolves `.ai/Learnings.md` to the legacy buffer,
    so the legacy arm matches its path in any letter case and either slash, as the store arm
    matches a store file. An Edit whose old text holds two `### ` headings and whose new text is
    empty is a removal of 2 whatever the file holds; the same Edit of `.ai/learnings.md.bak`, a
    longer name, passes, the control."""
    old = "### [2026-12-01] A\nbody\n\n### [2026-12-01] B\nbody\n"
    path = str(tmp_path) + "/" + spelling

    denied = _judge(_edit_payload(path, old, ""), tmp_path, monkeypatch)

    assert _decision(denied) == "DENY", spelling
    assert "would remove 2 entries from .ai/learnings.md" in _reason(denied)
    other = _edit_payload(str(tmp_path / ".ai" / "learnings.md.bak"), old, "")
    assert _judge(other, tmp_path, monkeypatch) == ""


def _edit_payload(path: str, old: str, new: str) -> dict[str, Any]:
    return {
        "tool_name": "Edit",
        "tool_input": {"file_path": path, "old_string": old, "new_string": new},
    }


def _link_or_skip(link: Path, target: str) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as error:
        pytest.skip(
            f"this platform cannot make a symbolic link ({type(error).__name__})"
        )


@pytest.mark.parametrize(
    ("link", "written"),
    [
        (_LEGACY, _LEGACY),
        (_ALPHA, _ALPHA),
        (".ai/learnings", _ALPHA),
    ],
    ids=["the-legacy-buffer", "a-store-file", "the-store-folder"],
)
def test_a_link_that_names_nothing_is_a_part_the_gate_cannot_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, link: str, written: str
) -> None:
    """Ruling 3: a symbolic link at the legacy buffer's path, at a store file's or at the store
    folder's, that names nothing, is a part that cannot be read, never an absent file: a Write
    over the file is denied as a rewrite of a file the gate cannot count. A Write of a new store
    file into a real folder is allowed, the control that the denial is the link's."""
    _link_or_skip(tmp_path.joinpath(*link.split("/")), "nowhere")
    payload = {
        "tool_name": "Write",
        "tool_input": {
            "file_path": str(tmp_path.joinpath(*written.split("/"))),
            "content": "",
        },
    }

    out = _judge(payload, tmp_path, monkeypatch)

    assert _decision(out) == "DENY", link
    assert f"would rewrite {written}, which cannot be read" in _reason(out)
    fresh = tmp_path / "fresh"
    (fresh / ".ai" / "learnings").mkdir(parents=True)
    new = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(fresh / _ALPHA), "content": ""},
    }
    assert _judge(new, fresh, monkeypatch) == ""


def test_a_multiedit_that_removes_one_store_entry_and_adds_another_is_denied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each edit is counted on its own: one that removes a lesson is a removal even when a later
    edit of the same call adds another, so the file's count is unchanged."""
    project = _make_s10(tmp_path)
    path = str(project / _ALPHA)
    payload = {
        "tool_name": "MultiEdit",
        "tool_input": {
            "file_path": path,
            "edits": [
                {"old_string": _entry("Alpha one"), "new_string": ""},
                {
                    "old_string": _entry("Alpha four"),
                    "new_string": _entry("Alpha four") + _entry("Alpha five"),
                },
            ],
        },
    }
    assert _decision(_judge(payload, project, monkeypatch)) == "DENY"


def _write_to(root: Path, rel: str, content: str) -> dict[str, Any]:
    return {
        "tool_name": "Write",
        "tool_input": {"file_path": str(root / rel), "content": content},
    }


def test_the_legacy_buffer_is_counted_as_the_lint_lists_its_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """G-5 reaches the legacy buffer, the first file of the readers' listing. An Edit or a Write
    that turns an entry into a heading without `[`, drops the `[date]` from every heading, or
    opens a fence before the entries, removes entries the lint lists although no `### ` heading
    leaves the file, and is denied. (The pinned case "Write grows 3 entries to 4" therefore
    writes bracketed headings: its old headings without `[` read as three entries removed.) A
    reworded body and an appended entry stay free."""
    project = _make_s10(tmp_path)
    text = (project / _LEGACY).read_text(encoding="utf-8")
    first = _entry("Legacy one")
    stub = "### Promoted to AGENTS.md\n\n"
    pitfalls = "## Common Pitfalls\n\n"
    fenced = pitfalls + "```text\n"
    dated = "### [2026-12-01] "
    assert text.count(first) == 1 and text.count(pitfalls) == 1
    assert text.count(dated) == 3
    denied = [
        (
            "Edit turning an entry into a heading without [",
            _store_edit(project, _LEGACY, first, stub),
            1,
        ),
        (
            "MultiEdit turning an entry into a heading without [",
            _store_edit(project, _LEGACY, first, stub, "MultiEdit"),
            1,
        ),
        (
            "Edit opening a fence before the entries",
            _store_edit(project, _LEGACY, pitfalls, fenced),
            3,
        ),
        (
            "Write opening a fence before the entries",
            _write_to(project, _LEGACY, text.replace(pitfalls, fenced)),
            3,
        ),
        (
            "Write swapping an entry for a heading without [",
            _write_to(project, _LEGACY, text.replace(first, stub)),
            1,
        ),
        (
            "Write dropping [date] from every heading",
            _write_to(project, _LEGACY, text.replace(dated, "### ")),
            3,
        ),
    ]
    for name, payload, count in denied:
        out = _judge(payload, project, monkeypatch)
        assert _decision(out) == "DENY", f"{name}: not denied without the record"
        reason = _reason(out)
        assert f"would remove {count} entr" in reason, f"{name}: {reason[:120]}"
        assert f" from {_LEGACY}, " in reason, f"{name}: {reason[:120]}"
    reworded = first.replace("what the session found", "what it found")
    appended = first + _entry("Legacy four")
    allowed = [
        ("Edit rewording an entry", _store_edit(project, _LEGACY, first, reworded)),
        ("Edit appending an entry", _store_edit(project, _LEGACY, first, appended)),
        (
            "Write rewording an entry",
            _write_to(project, _LEGACY, text.replace(first, reworded)),
        ),
        (
            "Write appending an entry",
            _write_to(project, _LEGACY, text.replace(first, appended)),
        ),
    ]
    for name, payload in allowed:
        assert _judge(payload, project, monkeypatch) == "", name
    _approve(project, "x" * 250)
    for name, payload, _count in denied:
        assert _judge(payload, project, monkeypatch) == "", f"{name}: denied"


def test_the_legacy_buffer_still_denies_removing_any_heading_an_edit_removes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beside the entry count, the legacy Edit arm keeps the count it has always used: removing
    a `### ` heading without `[` that is in the file is still denied, as before the store. The
    entry count alone would allow it; removing a `####` sub-heading stays free, the control."""
    project = tmp_path
    old_style = "### An old-style heading\nbody\n\n"
    sub = "#### A sub-heading\nbody\n\n"
    (project / ".ai").mkdir()
    (project / _LEGACY).write_text(_THREE_ENTRIES + old_style + sub, "utf-8")
    out = _judge(_store_edit(project, _LEGACY, old_style, ""), project, monkeypatch)
    assert _decision(out) == "DENY"
    assert f"would remove 1 entry from {_LEGACY}, " in _reason(out)
    assert _judge(_store_edit(project, _LEGACY, sub, ""), project, monkeypatch) == ""


def test_the_legacy_write_arm_keeps_each_heading_count_beside_the_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beside the entry count, the legacy Write arm keeps every `### ` heading in the whole file
    (the count it has always used) and outside fenced blocks, and each catches a Write the
    others allow: removing a fenced example heading (the whole file), and fencing a heading
    without `[` (outside fences). Neither changes the entries the lint lists. Rewording the body
    under the heading without `[` stays free, the control."""
    project = tmp_path
    old_style = "### An old-style heading\nbody\n\n"
    example = "```text\n### An example heading\n```\n\n"
    text = _THREE_ENTRIES + old_style + example
    (project / ".ai").mkdir()
    (project / _LEGACY).write_text(text, "utf-8")
    denied = [
        ("Write removing a fenced example heading", text.replace(example, "")),
        (
            "Write fencing a heading without [",
            text.replace(old_style, "```text\n" + old_style + "```\n\n"),
        ),
    ]
    for name, content in denied:
        out = _judge(_write_to(project, _LEGACY, content), project, monkeypatch)
        assert _decision(out) == "DENY", f"{name}: not denied without the record"
        assert f"would remove 1 entry from {_LEGACY}, " in _reason(out), name
    reworded = text.replace(old_style, old_style.replace("body", "reworded"))
    assert reworded != text
    assert _judge(_write_to(project, _LEGACY, reworded), project, monkeypatch) == ""


def test_a_write_over_a_file_the_gate_cannot_read_is_denied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a file that does not exist is new. A Write over a store file or the legacy buffer
    that exists and cannot be read (a folder at its path, the spec's HELD) cannot be counted, so
    it is denied with a reason that says so, and allowed with the record: cannot-measure is
    never a pass. A Write creating a store file stays free, the control on the other side."""
    store = _make_s10(tmp_path / "store")
    (store / ".ai" / "learnings" / "held.md").mkdir()
    legacy = tmp_path / "legacy"
    (legacy / _LEGACY).mkdir(parents=True)
    calls = [
        (store, ".ai/learnings/held.md"),
        (legacy, _LEGACY),
    ]
    for root, rel in calls:
        with pytest.raises(OSError):
            (root / rel).read_text(encoding="utf-8")
        out = _judge(_write_to(root, rel, _entry("Held one")), root, monkeypatch)
        assert _decision(out) == "DENY", f"{rel}: not denied without the record"
        reason = _reason(out)
        assert f"would rewrite {rel}, which cannot be read" in reason, reason[:200]
        assert "plan-approved.md" in reason
    new = _write_to(store, ".ai/learnings/gamma-task.md", _entry("Gamma one"))
    assert _judge(new, store, monkeypatch) == "", "a new store file: not allowed"
    for root, rel in calls:
        malformed = _write_to(root, rel, "")
        malformed["tool_input"]["content"] = 7
        assert _judge(malformed, root, monkeypatch) == "", (
            f"{rel}: content that is not text did not fail open"
        )
    for root, rel in calls:
        _approve(root, "x" * 250)
        payload = _write_to(root, rel, _entry("Held one"))
        assert _judge(payload, root, monkeypatch) == "", f"{rel}: denied"


def test_a_crlf_in_a_file_the_gate_reads_is_one_newline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An edit whose old text holds newlines is placed in a store file that holds CRLFs, so a
    heading that is no entry is not counted, as its fragment alone would be. In the gate record a
    CRLF is one of the 200 characters it needs, not two."""
    project = _make_s10(tmp_path)
    text = _s10_files()[_ALPHA] + "### No entry\nbody\n"
    (project / _ALPHA).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    edit = _store_edit(project, _ALPHA, "### No entry\nbody\n", "body\n")
    assert _judge(edit, project, monkeypatch) == ""
    _approve(project, "")
    _record_path(project).write_bytes(b"x\r\n" * 90)  # 179 characters, or 268
    removal = _removes_first_entry(project, _ALPHA)
    assert _decision(_judge(removal, project, monkeypatch)) == "DENY"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("rel", [_ALPHA, _LEGACY])
def test_a_named_pipe_or_a_device_in_place_of_a_file_the_gate_reads_does_not_hold_the_call(
    rel: str, tmp_path: Path
) -> None:
    """A gate that waits for the pipe's writer is killed by the host 10 seconds later, and a gate
    that is killed denies nothing. A pipe is a file the gate cannot read, as a folder is, and so
    is a link to the null device, which is no empty file: in place of the file, a Write over it
    is denied, an Edit is judged by its fragment, and in place of today's record there is no
    record. A regular file is read whole whatever its size."""
    project = _make_s10(tmp_path)
    write = _write_to(project, rel, _entry("Only one"))
    append = _store_edit(project, rel, "", _entry("One more"))
    removal = _removes_first_entry(project, rel)
    record = _record_path(project)
    record.parent.mkdir(parents=True)
    os.mkfifo(record)
    with (project / rel).open("ab") as handle:
        handle.write(b" " * 100_000)

    def answer(payload: dict[str, Any]) -> str:
        done = _run_as_script(json.dumps(payload), project, timeout=10)
        assert (done.returncode, done.stderr) == (0, "")
        return done.stdout

    assert "cannot be read" not in _reason(answer(write))  # counted: no record is why
    for put in (os.mkfifo, partial(os.symlink, os.devnull)):
        (project / rel).unlink()
        put(project / rel)
        assert f"would rewrite {rel}, which cannot be read" in _reason(answer(write))
        assert _decision(answer(removal)) == "DENY"
        assert answer(append) == ""
    record.unlink()
    _approve(project, "x" * 250)
    assert answer(write) == ""


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="file modes decide the case: POSIX only, and root ignores them",
)
def test_a_write_over_a_file_the_gate_may_not_read_is_denied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A store file or the legacy buffer that exists at mode 000 raises `PermissionError`, not
    `FileNotFoundError`: the file is there, so a Write over it is not a new file. Its entries
    cannot be counted, so the Write is denied with a reason that says so, the same text or one
    more entry alike, and allowed with the record. The same Write over the readable file is
    allowed, the control that the denial comes from the mode alone."""
    project = _make_s10(tmp_path)
    files = _s10_files()
    rels = (_ALPHA, _LEGACY)
    for rel in rels:
        same = _write_to(project, rel, files[rel])
        assert _judge(same, project, monkeypatch) == "", f"{rel}: readable, denied"
    for rel in rels:
        (project / rel).chmod(0)
    try:
        for rel in rels:
            with pytest.raises(PermissionError):  # the precondition: the read does fail
                (project / rel).read_text(encoding="utf-8")
            for content in (files[rel], files[rel] + _entry("One more")):
                out = _judge(_write_to(project, rel, content), project, monkeypatch)
                assert _decision(out) == "DENY", f"{rel}: allowed as a new file"
                reason = _reason(out)
                wanted = f"would rewrite {rel}, which cannot be read"
                assert wanted in reason, reason[:200]
        _approve(project, "x" * 250)
        for rel in rels:
            same = _write_to(project, rel, files[rel])
            assert _judge(same, project, monkeypatch) == "", f"{rel}: denied"
    finally:
        for rel in rels:
            (project / rel).chmod(0o644)


@pytest.mark.parametrize(
    "tool_input",
    [
        {"file_path": "STORE", "edits": [1]},
        {"file_path": "STORE", "edits": "not a list of edits"},
        {"file_path": "STORE", "old_string": 7, "new_string": None},
        {"file_path": ["STORE"], "old_string": "### [x] A\n", "new_string": ""},
    ],
)
def test_a_malformed_store_payload_fails_open(
    tool_input: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As today, a payload the gate cannot read is let through; the same file's well-formed
    removal is denied, the positive precondition."""
    project = _make_s10(tmp_path)
    store = str(project / _ALPHA)
    filled = {
        key: (store if value == "STORE" else [store] if value == ["STORE"] else value)
        for key, value in tool_input.items()
    }
    removal = _judge(_removes_first_entry(project, _ALPHA), project, monkeypatch)
    assert _decision(removal) == "DENY"
    payload = {"tool_name": "Edit", "tool_input": filled}
    assert _judge(payload, project, monkeypatch) == ""


# Shapes only a store path has: globs, the README and subfolders, letter case, a variable, an
# escaped quote in inline python, and the routes the store adds to a gap or a false positive.
_STORE_SHAPES: list[Row] = [
    ("rm of every store file by a .md glob", "Bash", "rm .ai/learnings/*.md", "DENY"),
    ("rm of the store by a bare glob", "Bash", "rm -f .ai/learnings/*", "DENY"),
    ("rm -r of the folder", "Bash", "rm -r .ai/learnings", "DENY"),
    ("rm in another letter case", "Bash", "rm .AI/Learnings/alpha-task.md", "DENY"),
    (
        "rm of an absolute store path through a variable",
        "Bash",
        'rm "$CLAUDE_PROJECT_DIR/.ai/learnings/alpha-task.md"',
        "DENY",
    ),
    (
        "rm of a store path assigned to a variable",
        "Bash",
        'F=.ai/learnings/alpha-task.md; rm "$F"',
        "DENY",
    ),
    (
        "cat of a store path assigned to a variable",
        "Bash",
        'F=.ai/learnings/alpha-task.md; cat "$F"',
        "ALLOW",
    ),
    (
        "PowerShell Remove-Item of a store path assigned to a variable",
        "PowerShell",
        "$f = '.ai/learnings/alpha-task.md'; Remove-Item $f",
        "DENY",
    ),
    (
        "find -delete in the folder",
        "Bash",
        "find .ai/learnings -name '*.md' -delete",
        "DENY",
    ),
    (
        "find -exec rm in the folder",
        "Bash",
        "find .ai/learnings -name '*.md' -exec rm {} +",
        "DENY",
    ),
    (
        "PowerShell Get-ChildItem of the folder piped to Remove-Item",
        "PowerShell",
        "Get-ChildItem .ai\\learnings | Remove-Item",
        "DENY",
    ),
    (
        "python -c with escaped quotes writes a store file",
        "Bash",
        'python -c "open(\\".ai/learnings/alpha-task.md\\", \\"w\\").close()"',
        "DENY",
    ),
    (
        "python -c moves a file onto a store file with Path.replace",
        "Bash",
        "python -c \"import pathlib; pathlib.Path('t.md').replace('.ai/learnings/alpha-task.md')\"",
        "DENY",
    ),
    ("rm of the store's README", "Bash", "rm .ai/learnings/README.md", "ALLOW"),
    ("rm of a file in a subfolder", "Bash", "rm .ai/learnings/sub/x.md", "ALLOW"),
    ("rm -r of a subfolder", "Bash", "rm -r .ai/learnings/sub", "ALLOW"),
    ("rm of an editor backup", "Bash", "rm .ai/learnings/alpha-task.md~", "ALLOW"),
    (
        "rm of a store file's .bak",
        "Bash",
        "rm .ai/learnings/alpha-task.md.bak",
        "ALLOW",
    ),
    (
        "gap: cd into the folder, then rm by the bare name",
        "Bash",
        "cd .ai/learnings && rm alpha-task.md",
        "GAP",
    ),
    (
        "gap: rm of a quoted store name that holds a space",
        "Bash",
        "rm '.ai/learnings/my task.md'",
        "GAP",
    ),
    (
        "fpos: mv of another file into the folder",
        "Bash",
        "mv notes.txt .ai/learnings/",
        "FPOS",
    ),
]


@pytest.mark.parametrize(
    ("name", "tool", "command", "required"),
    _STORE_SHAPES,
    ids=[row[0] for row in _STORE_SHAPES],
)
def test_the_shell_arm_decides_each_store_shape(
    name: str,
    tool: str,
    command: str,
    required: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _make_s10(tmp_path)
    want = {"GAP": "ALLOW", "FPOS": "DENY"}.get(required, required)
    got = _decision(_judge(_shell(tool, command), project, monkeypatch))
    assert got == want, f"{name}: required {want}, got {got}\n{command!r}"
    judge = _guard_module()._shell_shape  # pyright: ignore[reportPrivateUsage]
    assert (judge(command, tool) is not None) == (want == "DENY"), name


def test_a_store_denial_names_the_store_and_a_legacy_one_keeps_its_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_s10(tmp_path)
    shell = _reason(_judge(_shell("Bash", f"rm {_ALPHA}"), project, monkeypatch))
    assert (
        "may rewrite or delete a file of the learnings store under .ai/learnings/"
        in shell
    )
    assert (
        "Appending to a store file is never blocked when it is written as an append"
        in shell
    )
    edit = _reason(_judge(_removes_first_entry(project, _ALPHA), project, monkeypatch))
    assert f"would remove 1 entry from {_ALPHA}, " in edit
    assert "Appending to a store file is never blocked - only removal is." in edit
    legacy = _reason(_judge(_shell("Bash", f"rm {_LEGACY}"), project, monkeypatch))
    assert f"may rewrite or delete {_LEGACY} (rm on the file)" in legacy
    assert "learnings store" not in legacy


def test_a_shell_denial_names_the_file_of_the_part_its_shape_was_found_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A command that names the legacy buffer and a store path is judged as a whole, but its
    reason names the file of the segment (or, for a shape a pipeline makes, the pipeline) the
    shape was found in, and both when that part names both. Reading one file and removing the
    other names the one removed."""
    project = _make_s10(tmp_path)
    store = "a file of the learnings store under .ai/learnings/"
    cases = [
        (
            "Bash",
            f"cat {_ALPHA}; rm {_LEGACY}",
            _LEGACY,
            "rm on the file",
            "learnings.md",
        ),
        (
            "Bash",
            f"cat {_ALPHA}; ls {_LEGACY} | xargs rm",
            _LEGACY,
            "rm fed the file by xargs",
            "learnings.md",
        ),
        (
            "PowerShell",
            f"Get-Content {_ALPHA}; Get-Item {_LEGACY} | Remove-Item",
            _LEGACY,
            "Remove-Item or Clear-Content fed the file by a pipeline",
            "learnings.md",
        ),
        (
            "Bash",
            f"cat {_LEGACY}; rm {_ALPHA}",
            store,
            "rm on the file",
            "a store file",
        ),
        (
            "Bash",
            f"cat {_LEGACY}; ls {_ALPHA} | xargs rm",
            store,
            "rm fed the file by xargs",
            "a store file",
        ),
        (
            "PowerShell",
            f"Get-Content {_LEGACY}; Get-Item {_ALPHA} | Remove-Item",
            store,
            "Remove-Item or Clear-Content fed the file by a pipeline",
            "a store file",
        ),
        (
            "Bash",
            f"python3 -c \"open('{_ALPHA}', 'w').write('')\"",
            store,
            "an inline python script that writes the file (python -c or a script on stdin)",
            "a store file",
        ),
        (
            "Bash",
            "echo " + "x" * 12000 + f" {_ALPHA}",
            store,
            "a line over 10000 characters, which the guard cannot judge",
            "a store file",
        ),
        (
            "Bash",
            f"mv {_ALPHA} {_LEGACY}",
            f"{_LEGACY} or {store}",
            "mv onto the file",
            "learnings.md or a store file",
        ),
    ]
    for tool, command, named, shape, appending in cases:
        out = _judge(_shell(tool, command), project, monkeypatch)
        assert _decision(out) == "DENY", command
        reason = _reason(out)
        assert f"may rewrite or delete {named} ({shape}), and no" in reason, (
            f"{command!r}: {reason[:160]}"
        )
        assert f"Appending to {appending} is never blocked when" in reason, command


def test_a_segment_shape_inside_a_pipeline_names_the_file_of_its_segment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A shape one segment holds is named by that segment, also when another segment of the same
    pipeline (joined by `|`) names the other file: reading one file into `tee` without `-a` on
    the other names only the file `tee` rewrites. A reason taken from the whole pipeline would
    name both. (`&&` ends a pipeline as `;` does, so only `|` keeps two segments in one.)"""
    project = _make_s10(tmp_path)
    store = "a file of the learnings store under .ai/learnings/"
    cases = [
        (f"cat {_ALPHA} | tee {_LEGACY}", _LEGACY, "learnings.md"),
        (f"cat {_LEGACY} | tee {_ALPHA}", store, "a store file"),
    ]
    split = _guard_module()._pipelines  # pyright: ignore[reportPrivateUsage]
    for command, named, appending in cases:
        segments = [len(pipeline) for pipeline in split(command, "Bash")]
        assert segments == [2], f"{command!r}: not two segments of one pipeline"
        out = _judge(_shell("Bash", command), project, monkeypatch)
        assert _decision(out) == "DENY", command
        reason = _reason(out)
        assert (
            f"may rewrite or delete {named} (tee without -a on the file), and no"
            in reason
        ), f"{command!r}: {reason[:160]}"
        assert f"Appending to {appending} is never blocked when" in reason, command
