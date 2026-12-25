"""SKILL.md §4e full-corpus user-corrections sweep.

Scans every ``USER:`` block in the extractor's emitted ``sessions/*.md`` transcripts
(main sessions only — ``sessions/sub/`` holds orchestrator briefs, not the human) for
correction / change-demand markers, and writes the candidates to
``user_corrections_sweep.txt`` in the retro output dir. The analyst then classifies
the hits BY HAND, applying SKILL.md §4e's false-positive filters ("no need for X" is
a design decision, technical terms aren't feedback, questions are clarifications).

The deep-dives do NOT substitute for this sweep: in a measured run, deep-diving a
subset was substituted for it and several >=2-occurrence correction patterns sat
unread in the unscanned sessions until the user asked.

Pure stdlib, Python 3.9+. No hardcoded paths.

Usage:
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/sweep_user_corrections.py" [retro-dir]    # default: .ai/tmp/retro
The default is relative to the folder it runs in; the skill passes the folder the extractor wrote,
which lies under the kit project the extractor names (`kit project: <path>`), else the project root.
Exit codes: 0 ok (count printed), 2 sessions dir missing.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

MARKERS = re.compile(
    r"(wrong|incorrect|mistake|why (have|did|do|are|is|was) |you (haven|didn|did not|havent|missed|forgot|lost|broke)"
    r"|haven'?t you|have you .{0,30}(fix|chang|commit|push|answer|done|complete)"
    r"|\bfix\b|\bfixed\b|chang|revert|undo|\bredo\b|remove|delete|\bstop\b|don'?t|do not\b|\bmust\b|never|always"
    r"|instead|rather|not what|\bno[,!]|nope|properly|make sure|again\b|actually|wait\b|re-?check|re-?do"
    r"|didn'?t work|doesn'?t work|not work|still (not|the same|broken|fails)|missing|forgot"
    r"|don'?t (get|understand)|do not (get|understand)|undert?stand|rephrase|rehpase)",
    re.I,
)

# Misspelling-tolerant markers. The operator types fast: on the 2026-12-03 run MARKERS missed 5 of 8
# lines saying a question or problem was not understood, on doubled spaces ("do  not") and spelling
# ("udnertand", "undertand"). Whitespace runs are collapsed before MARKERS is tried, and a word
# within its target's edit limit (a swap of two neighbouring letters is one edit) is a marker too.
# Each target with its edit limit and the letters a misspelling of it ends with: "explain" takes
# one edit, so "exploit" and "exclaim" stay out (the cold read of 2026-12-03 fired both), and a
# misspelled "understand" ends in d or n ("undertadn"), so "understate" stays out.
FUZZY_TARGETS = (("understand", 2, "dn"), ("explain", 1, "n"))
WORD = re.compile(r"[a-z]{5,12}")


def edits(a: str, b: str) -> int:
    """Optimal string alignment distance: insertions, deletions, substitutions and swaps."""
    before: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], before[j - 2] + 1)
        before, prev = prev, cur
    return prev[len(b)]


def is_candidate(text: str) -> bool:
    """A marker in the whitespace-collapsed text, or a word close to a fuzzy target."""
    flat = " ".join(text.split())
    if MARKERS.search(flat):
        return True
    return any(
        word[-1] in endings and abs(len(word) - len(target)) <= limit and edits(word, target) <= limit
        for word in WORD.findall(flat.lower())
        for target, limit, endings in FUZZY_TARGETS
    )


# USER blocks that are injected machinery, not the human speaking. Mirrors HARNESS_USER_PREFIXES
# in extract_sessions.py: the two lists must move together, and test_sweep_user_corrections.py
# imports both by path and fails when they differ as sets.
SKIP_PREFIX = (
    "<",
    "Base directory for this skill",
    "[Request interrupted",
    "Caveat:",
    "ARGUMENTS:",
    "# Workflow authoring reference",
    "This session is being continued from a previous conversation",
    "Another Claude session sent a message",
    "Your response above was stopped by a safety classifier",
)


def digest_lines(path: Path) -> list[str]:
    """The lines of a digest, numbered the way ripgrep and the Read tool number them: by LF alone.

    Both `read_text` and `splitlines` break lines at more than LF. Universal newlines ends a line
    at a lone CR and again at the CR of a CR CR LF (the shape an older extractor wrote on Windows
    for a CRLF inside a message), and `splitlines` also breaks at a form feed and at the other
    Unicode separators. A citation counted through either points at a different line than a Grep or
    a Read of the same file, so read the bytes and split on LF. A CR left at the end of a line is
    stripped, so a digest written with CRLF line endings reads cleanly as well.
    """
    raw = path.read_bytes().decode("utf-8", errors="replace")
    return [ln.rstrip("\r") for ln in raw.split("\n")]


def sweep(retro_dir: Path) -> list[str]:
    root = retro_dir / "sessions"
    if not root.is_dir():
        raise FileNotFoundError(f"sessions dir not found: {root}")
    results: list[str] = []
    for f in sorted(root.glob("*.md")):
        sid = f.name[:8]
        lines = digest_lines(f)
        blocks: list[tuple[int, str]] = []
        cur_start, cur_buf = None, []
        for i, ln in enumerate(lines, 1):
            if ln.startswith("USER: "):
                if cur_start is not None:
                    blocks.append((cur_start, " ".join(cur_buf)))
                cur_start, cur_buf = i, [ln[6:]]
            elif cur_start is not None:
                if ln.startswith(("ASSISTANT", "HOST: ", "  [", "---", "===")):
                    blocks.append((cur_start, " ".join(cur_buf)))
                    cur_start, cur_buf = None, []
                else:
                    cur_buf.append(ln.strip())
        if cur_start is not None:
            blocks.append((cur_start, " ".join(cur_buf)))

        for start, text in blocks:
            # a CR inside a line (an older digest) would break the one-line citation below
            t = text.replace("\r", " ").strip()
            if not t or t.startswith(SKIP_PREFIX):
                continue
            if is_candidate(t):
                results.append(f"[{sid}:{start}] {t[:260]}")
    return results


def main(argv: list[str]) -> int:
    # The kit prints this script with `python -E`, which ignores PYTHONUTF8: text that the
    # console's character set cannot show must not stop the run.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    retro_dir = Path(argv[1]) if len(argv) > 1 else Path(".ai/tmp/retro")
    try:
        results = sweep(retro_dir)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    out_path = retro_dir / "user_corrections_sweep.txt"
    # bytes, so the file holds LF only: write_text would turn each line break into CR LF on Windows
    out_path.unlink(missing_ok=True)  # a file written into would keep an older, open mode
    out_path.write_bytes("\n".join(results).encode("utf-8"))
    print(f"{len(results)} candidate USER messages with correction/change markers -> {out_path}")
    return 0


if __name__ == "__main__":
    os.umask(0o077)  # as the extractor: the sweep quotes the operator's messages
    raise SystemExit(main(sys.argv))
