#!/usr/bin/env python3
"""Behavioral extractor for Claude Code JSONL session transcripts.

Reads a project's Claude session directory and emits TWO artifacts into <output-dir>:

  aggregate.json    cross-session error taxonomy + per-session behavioral metrics
  sessions/<id>.md  per-session readable, size-capped, redacted transcript (for deep reading); the
                    operator's turns the cap cut off follow it in a section of their own

Design (see extractor-output-schema.md of session-retrospective, in the learning pack):
  * tool_result is paired to its originating tool_use by id; errors are classified by ORIGIN
    tool. Content-producing tools (Read/Grep/Glob/WebFetch/WebSearch/ToolSearch/NotebookRead)
    are DATA, never errors, unless the tool itself set is_error. This is what kills the
    substring-on-content false-positive class — do NOT reintroduce substring matching on it.
  * Secrets and e-mail addresses are masked in every emitted string; --self-check greps outputs with
    the same high-confidence patterns to prove nothing leaked. Names and free text stay.
  * Each event is counted once: a resumed or compacted session can write earlier events into its
    transcript again, and iter_jsonl keeps the first occurrence of each uuid (a run that left any
    out says how many on stderr).
  * Robust: streams line by line, guards malformed lines / huge files / unknown types, skips
    sessions with zero real user messages, never aborts the whole run on one bad file.

Usage:
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/extract_sessions.py" [<session-dir>] <output-dir> [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--self-check]
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/extract_sessions.py" [<session-dir>] <output-dir> --session <id|current> [--digest] [--self-check]
  uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/extract_sessions.py" [<session-dir>] <output-dir> [--session <id> ...] [--sessions-from <hand-off> ...] [--digest] [--self-check]

The last form is task mode (two or more --session, or any --sessions-from): it measures exactly
the sessions a task's hand-offs list, and their helpers, and exits 5 when one of them could not be
measured (see the task-mode comment above read_handoff_ledger, and the Session scoping section of
extractor-output-schema.md). Every form takes --digest-cap <KB>, the size at which a digest is cut.

<session-dir> is OPTIONAL — when omitted it is derived from the working directory plus
~/.claude/projects/, or projects/ in CLAUDE_CONFIG_DIR when that is set (see
_derive_session_dir), so the skill works for any engineer on any machine
without a hardcoded path. The working directory must be the project root, the directory Claude
Code was launched in, and that project must have a session folder of its own. The script's own
location says nothing about the project (an installed plugin sits under the home directory's
.claude/), so it is not used. From anywhere else (a subdirectory, the home directory, a folder
Claude Code never ran in) the run is refused and <session-dir> is required as the first argument:
no corpus is ever guessed. <output-dir> MUST be repo-relative
(e.g. .ai/tmp/retro/), never the system /tmp (shells and platforms resolve /tmp inconsistently).
A relative <output-dir> lands under the kit project of the working directory (`kit_project`: for a
service a team map lists, with no .ai/ of its own, its team project), which stderr names when it is
another folder; when that kit project cannot be measured the run exits 2 and writes nothing.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import json
import os
import re
import shutil
import sys
import tomllib
from bisect import bisect_left
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 17

# --- schema contract (machine source of truth; mirrored in extractor-output-schema.md) ---
# v4 is ADDITIVE-ONLY over v3: existing keys/shapes unchanged (other consumers — the SKILL.md
# phases and any downstream analysis skill — keep working); new keys listed at the end.
# v5 renames and removes no key, but it MOVES counts: the `environment` category takes the results
# the harness or a hook refused or stopped out of the behavioural categories (see
# environment_shape), and a slash command the harness typed counts under `harness`, not `user`.
# v6 renames and removes no key. It adds the helpers' hook denials, counted beside their categories
# as the main thread's are (sessions[].subAgents.hookDenials, subAgentErrorTaxonomy.hookDenials),
# and it MOVES one count: the kit gate's move text behind the harness's hook-error prefix is
# `environment` (cd-denial), no longer `runtime-exit`. It also adds the Skill tool's loads inside
# sub-agent transcripts (sessions[].subAgents.skillInvocations, stats.subAgentSkillInvocations);
# skillsUsed, skillInvocationModes and skillsBlocked stay main-thread.
# v7 renames and removes no key and moves no count. It adds sessions[].knowledgeUse: the reads of
# the kit's homes, main thread and sub-agents apart, counted beside the classes (see the
# knowledge-use comment below walk_subagents).
# v8 renames and removes no key and moves no count. It adds sessions[].transcriptOmittedBytes, the
# bytes of transcript lines the 120 KB cap left out of the session digest (0 under the cap), and
# the cut's marker says how many lines and KB it left out: a deep-dive must know it read part of a
# session.
# v9 renames and removes no key and moves no count. It adds sessions[].knowledgeUse.ruleActions
# beside homeReads, so SCHEMA_KEYS gains no key: the shell commands that the rules of the project
# the run is started from forbid (its .ai/rule-actions.json), main thread and sub-agents apart,
# counted beside the classes (see the rule-action comment below knowledge_use).
# v10 renames and removes no key and moves no count. It adds sessions[].kitUsage: the session's
# tool calls by thread, its skill loads by source with their spans, the kit skills listed to it,
# each mapped to its registry id, and what could not be counted (see the kit-usage comment above
# kit_usage_for_session), with its support-CLI runs, skill-script runs, programs and Workflow runs
# (the comment above kit_shell_uses). It also adds the top-level `unmeasured`: the sessions a
# task-mode run was given and could not read, those whose kit-usage pass failed, and those a window
# walk drops for having no user message, each with a fixed reason (unmeasured_sessions).
# v11 renames and removes no key. Two fixes of 2026-12-16 lowered some of its counts without a new
# version: a forked session's kitUsage no longer counts the records it copied, and a shell error
# count no longer counts a successful command whose output only quotes an exit code (see
# extractor-output-schema.md, where the paragraph on v11 says so). Inside sessions[].kitUsage v11
# adds the tokens of each API response, counted once per response: kitUsage.tokens by thread and
# model key, each skill's spanTokens beside its spans and each Workflow kind's tokens;
# kitUsage.loadVersions, the plugin version each skill load names; and notCounted.unreadableUsage,
# the assistant records whose usage could not be read. SCHEMA_KEYS gains no key (see the comment
# above KIT_API_QUANTITIES).
# v12 renames, adds and removes no key. It MOVES counts: the records a fork's main transcript copied
# are left out of its counts and digest when the run was given the source's transcript or another
# fork kept its copy (counted_elsewhere), as its kitUsage left them out before in every run.
# v13 renames, adds and removes no key. It MOVES counts: the records a fork's folder holds as copies
# in the source's helper transcripts are left out as v12 leaves out the main transcript's, and out
# of kitUsage in every run (copied_helper_record).
# v14 renames and removes no key and moves no count. It adds sessions[].cutReplies, the replies the
# harness says were cut off while they were written, with what the transcript kept of each and the
# nearest record of a cause, main thread and sub-agents apart, and stats.cutReplies, their totals
# (see the comment above CUT_REPLY_OPENING).
# v15 renames and removes no key. Inside sessions[].knowledgeUse.homeReads it adds skillFiles, the
# reads of each skill's SKILL.md by the skill's name, and it MOVES counts of a session that started
# in a folder above the run's project: that project is then the root its reads are measured
# against, no longer the folder above it (_home_root).
# v16 renames and removes no key, and SCHEMA_KEYS gains none. It adds a shape to every
# environmentShapes for each refusal of the kit's shell-prefix gate but the one it had, and it
# MOVES their counts to `environment`, from `test-failure` and `runtime-exit` (GATE_DENIAL_ANCHORS).
# The build that brought v16 also MOVES home reads: the run's project is where the run was started,
# not a specs repository beside it nor a worktree inside its checkout (run_places).
# v17 renames and removes no key, and SCHEMA_KEYS gains none. It MOVES counts to `environment`: what
# the host refused or stopped, each class with a shape of its own (HOST_STOP_ANCHORS,
# PERMISSION_DENIAL), which stood in `tool-error`, `runtime-exit` and `userRejected`, or, for a
# helper that ended without its return, mostly nowhere. A usage limit counts once for each reset
# (limit_resets). The digests show more: the end of an error, a dialog's questions, short notes.
# Inside sessions[].knowledgeUse.homeReads it adds flowDocs, the reads of the project's flow
# documents beside the runs of their check (_flow_docs).
# A fix of 2026-12-27 lowered kitUsage.programs, scripts and commands without a new version: a value
# in an array, a glob, a case pattern or [[ ... ]] is no longer counted as a command.
SCHEMA_KEYS = {
    "top": [
        "schemaVersion",
        "generatedFor",
        "stats",
        "errorTaxonomy",
        "subAgentErrorTaxonomy",
        "sessions",
        "deepDiveCandidates",  # v4: deterministic Phase-3 selection
        "subAgentDeepDiveCandidates",  # v4: deterministic Phase-3b selection
        "unmeasured",  # v10: sessions asked for and not measured, with the reason
    ],
    "session": [
        "sessionId",
        "title",
        "gitBranch",
        "startTime",
        "endTime",
        "counts",
        "transcriptBytes",
        "toolsUsed",
        "errorsByCategory",
        "behavior",
        "skillInvocations",
        "askUserQuestions",
        "subAgents",
        "transcriptPath",
        "backtrackingMarkers",
        "slashCommands",  # v4: user-typed /skill invocations
        "models",  # v4: assistant model ids seen -> msg count
        "compactions",  # v4: context-compaction boundary count
        "userRejected",  # v4 (additive): TRUE count of user-rejected results (samples are capped)
        "hookDenials",  # v4 (additive): TRUE count of results a PreToolUse hook blocked, main thread
        "environmentShapes",  # v5: environment shape -> count, main thread
        "knowledgeUse",  # v7: home reads, main thread and sub-agents apart
        "transcriptOmittedBytes",  # v8: bytes the 120 KB cap left out of the digest
        "kitUsage",  # v10: kit use by registry id, tools by thread, not-counted figures
        "cutReplies",  # v14: replies cut off while written, main thread and sub-agents apart
    ],
}

# A class added here, or a shape that moves results from one class to another, is additive in
# classify_error and nowhere else: every count summed over the classes, and every "has errors" or
# rank taken from that sum, changes meaning with it. Before it lands, decide for each consumer
# whether the moved results belong there: agentsWithErrors, the emission order and
# errorAgentsNotEmitted (walk_subagents), errorCount and the rank (select_subagent_deep_dive), the
# digest gate (_qualifying), and _errors_outside_environment, which keeps `environment` out of the
# emission order and the rank. Then plant more of the moved results than a cap holds beside one
# old-class result and check that the old one still shows. A measure that must move none of these
# is counted beside the classes instead, as userRejected and hookDenials are.
ERROR_CATEGORIES = [
    "path-not-found",
    "edit-stale-read",
    "build-compile",
    "test-failure",
    "skill-blocked",
    "runtime-exit",
    "tool-error",
    "environment",
    "other",
]

# Tools whose tool_result is content (data), never an error unless is_error is set.
CONTENT_TOOLS = {
    "Read",
    "Grep",
    "Glob",
    "WebFetch",
    "WebSearch",
    "ToolSearch",
    "NotebookRead",
}
SHELL_TOOLS = {"Bash", "PowerShell"}
# The .NET commands that count as a build or a test run, with the restore, publish and format runs
# around them, beside the tools TEST_BUILD_RE already listed. This list builds the .NET half of
# the pattern, and extractor-output-schema.md names the same commands where it says what
# buildTestLoops holds, so a command is added here and in that sentence together. What else the
# program does (run, new, tool, pack, clean, --info) is no build or test run and stays out.
DOTNET_BUILD_TEST_COMMANDS = (
    "dotnet build",
    "dotnet test",
    "dotnet restore",
    "dotnet publish",
    "dotnet msbuild",
    "msbuild",
    "nuget restore",
    "dotnet format",
)


def _command_pattern(command):
    """The pattern for one command as it is typed, never as a word inside another name.

    The program may carry ".exe", its words are apart by blanks on ONE line (a newline ends a
    command), and no word character, dot or hyphen sits before it, nor one of those, a slash or
    a backslash after it. So "msbuild.log", "nuget.config", "tools/msbuild/bin" and
    "dotnet build-server" are no runs, while "MSBuild.exe", "nuget.exe restore" and
    "/usr/share/dotnet/dotnet test" are.
    """
    program, *words = command.split()
    return (
        r"(?<![\w.-])"
        + re.escape(program)
        + r"(?:\.exe)?"
        + "".join(r"[ \t]+" + re.escape(word) for word in words)
        + r"(?![\w.\\/-])"
    )


TEST_BUILD_RE = re.compile(
    "|".join(
        [
            r"(pytest|docker compose.*test|ruff|basedpyright|mypy|alembic|npm test|uv run)",
            *map(_command_pattern, DOTNET_BUILD_TEST_COMMANDS),
        ]
    ),
    re.I,
)

# Text that marks an IDE/system-injected pseudo-user message (not real user input).
SYSTEM_PREFIXES = (
    "<ide_",
    "<system-reminder>",
    "<command-name>",
    "<command-message>",
    "<local-command",
    "The user opened the file",
    "Caveat:",
    "[Request interrupted",
)

PER_MESSAGE_TEXT_CAP = 2000
# The characters a digest shows of what a helper handed back, on the line of the call that handed
# it back: a hand-back's message, or each top-level key of a structured-output call with the start
# of its value. More than the 100 any other call's summary gets, because a helper's return is the
# evidence a retrospective audits. A starting value, not calibrated.
RETURN_PREVIEW_CAP = 600
# What a digest shows of an error: its first characters, which name the tool's complaint, and its
# last, where a traceback or a test run says what went wrong. In one window 89 of 119 errors had
# their telling words behind the first 120 characters; with the last 300 shown, 5 would have.
ERROR_HEAD = 120
ERROR_TAIL = 300
ERROR_GAP = " [...] "
# A thinking block up to this long is shown with its text, as a note: the host shows a person such
# short notes between two steps. Those of one window had 90 to 482 characters. A longer block is
# the model's reasoning and stands as its length. A starting value, not calibrated.
NOTE_TEXT_CAP = 500
TRANSCRIPT_BYTE_CAP = 120 * 1024
# Opens the section of operator turns a session digest keeps after the byte cap (outside it). It
# starts with a rule on purpose: sweep_user_corrections.py ends a USER block at a line that begins
# with "---", so the block before the section does not absorb the heading.
OPERATOR_SECTION_RULE = "--- Operator turns after the cut ({n}): outside the byte cap, in transcript order ---"
SAMPLES_PER_CATEGORY = 3
RE_READ_THRESHOLD = 3
REPEAT_CMD_THRESHOLD = 2
# Sub-agent transcript emission: emit only the HIGH-SIGNAL ones (any error, or the largest few) so a
# retrospective can deep-read them without ever touching raw .jsonl. Bounded so a large fan-out
# can't explode the output; emitted-vs-total is logged (no silent truncation).
SUBAGENT_TOP_BYTES_EMIT = 2
MAX_SUBAGENT_EMIT_PER_SESSION = 8
# A helper's transcript is agent-<id>.jsonl, directly under <session>/subagents/ or under
# <session>/subagents/workflows/wf_<run>/. Nothing else under subagents/ is one: each workflow run
# leaves a journal.jsonl there too, the run's event log (no message, no uuid). The sidecar
# agent-<id>.meta.json is NOT part of the test, because real agent transcripts exist without one.
SUBAGENT_GLOB = "agent-*.jsonl"
# The folder under subagents/ that holds the Workflow runs; a helper anywhere else is native.
SUBAGENT_WORKFLOWS_DIR = "workflows"

# Deep-dive candidate selection (v4): the Phase-3/3b ranking used to be done by the model
# (LLM arithmetic/sorting is a known error class; the 06-22 run hand-wrote an ad-hoc script for
# it). The extractor now emits the selections deterministically; the SKILL consumes the lists.
DEEP_DIVE_TOOLUSE_MIN = 15
DEEP_DIVE_USERMSGS_MIN = 6
DEEP_DIVE_CAP = 8
SUBAGENT_DEEPDIVE_CAP = 6
# A soft limit on one parent session's share of those sub-agent picks: its later candidates wait
# while any other candidate remains, and a slot still free after that pass is filled from the
# ones that waited, so one busy parent still fills every slot. A starting value, not calibrated.
SUBAGENT_DEEPDIVE_PER_PARENT_CAP = 4

# Slash-command capture (v4): user-typed "/skill" runs surface as <command-name> pseudo-user
# messages, which SYSTEM_PREFIXES filters out of user text — previously making the primary
# invocation path of user-invocable skills invisible to the skill-effectiveness analysis.
COMMAND_NAME_RE = re.compile(r"<command-name>\s*/?([^<\s]+)\s*</command-name>")
COMMAND_ARGS_RE = re.compile(r"<command-args>([\s\S]*?)</command-args>")
SLASH_COMMANDS_CAP = 40

# Date pre-scan (v4): bytes read from each end of a .jsonl to find first/last timestamps
# before committing to a full parse (sub-agent walks make full parses expensive).
PRESCAN_HEAD_LINES = 50
PRESCAN_TAIL_BYTES = 64 * 1024
TIMESTAMP_RE = re.compile(r'"timestamp"\s*:\s*"(\d{4}-\d{2}-\d{2}[^"]*)"')

# --- redaction -------------------------------------------------------------------------------
# GitHub tokens are matched by SHAPE. The KEY/TOKEN assignment pattern below masks a token only
# right after such a name and "=" or ":", so one after a flag ("-p <token>") or in an
# "Authorization: token <token>" header was emitted as it was, and the leak gate could not see it
# either. REDACTIONS and LEAK_PATTERNS hold the same compiled pattern, so the gate looks for
# exactly what the redaction masks. Shapes: "GitHub's token formats" in "About authentication to
# GitHub" (docs.github.com), and "Behind GitHub's new authentication token formats" (github.blog).
#   * ghp_ gho_ ghu_ ghs_ ghr_: base62, 30 random characters plus a 6-character checksum. The
#     bound is 36 or more with no maximum, because GitHub says lengths will likely grow. The class
#     holds no "_", "-" or ".", so "ghs_installation_token" and "fix/ghp_rotation-fix" are not
#     tokens.
#   * github_pat_: GitHub states no length. "_" is in its alphabet, so a snake_case name that
#     starts with the prefix would pass; the lookahead demands an uppercase letter, which such a
#     name never has and a random 36-character base62 body lacks about 3 times in a billion.
#   * The stateless ghs_ token (a ghs_-prefixed JWT) needs no pattern: the JWT pattern runs before
#     these and masks it.
# What stands before most prefixes, here and in both lists: no letter or digit, because after one the
# prefix is the tail of a word (measured on the sk- patterns, see below). Four texts end in one and
# still stand right before a value: a written escape sequence such as "\n", one such as "\u003d", a
# sign in an address such as "%3D", and a colour code of a terminal, which ends in "m".
_KEY_START = (
    r"(?:(?<![A-Za-z0-9])|(?<=\\[nrtbf])|(?<=\\u[0-9A-Fa-f]{4})|(?<=%[0-9A-Fa-f]{2})"
    r"|(?<=[0-9;\[]m))"
)
GITHUB_PREFIXED_TOKEN_RE = re.compile(_KEY_START + r"gh[pousr]_[A-Za-z0-9]{36,}")
GITHUB_FINE_GRAINED_PAT_RE = re.compile(
    _KEY_START + r"github_pat_(?=[A-Za-z0-9_]*[A-Z])[A-Za-z0-9_]{36,}"
)
# Seven more kinds, in both lists like the GitHub tokens and with the same `_KEY_START`. The pages
# were read on 2026-12-25. `secret_forms.py` of the support CLI (the leak check before a push)
# holds a second copy of every LEAK_PATTERNS entry, because this script runs alone; its comments say
# more, and tests/test_secret_forms.py fails when the two copies differ.
PROVIDER_TOKEN_REDACTIONS = [
    # GitLab, "Token prefixes" (docs.gitlab.com/security/tokens); at least 20 characters, as in
    # GitLab's own secret detection rules.
    (
        re.compile(
            _KEY_START + r"gl(?:(?:pat|oas|dt|rtr?|cbt|jsrt|ptt|ft|agent|wt|soat|ffct|hcat)"
            r"-[A-Za-z0-9_\-]{20,}|imt-[a-z0-9]{20,})"
        ),
        "[REDACTED_KEY]",
    ),
    # Slack, "Tokens" and "Using token rotation" (docs.slack.dev). A number follows the prefix; a
    # placeholder such as "xoxb-your-bot-token" has none.
    (
        re.compile(
            _KEY_START + r"(?:xox[abceprs]|xapp|xwfp)-[0-9][A-Za-z0-9\-]{16,}"
        ),
        "[REDACTED_KEY]",
    ),
    # npm, "Announcing npm's new access token format" (github.blog).
    (re.compile(_KEY_START + r"npm_[A-Za-z0-9]{36,}"), "[REDACTED_KEY]"),
    # Hugging Face, "User access tokens" (huggingface.co/docs/hub/security-tokens); no length there.
    (
        re.compile(_KEY_START + r"hf_(?:oauth_)?[A-Za-z0-9]{30,}"),
        "[REDACTED_KEY]",
    ),
    # PyPI, "Detecting the PyPI secret format" (docs.pypi.org/api/secrets): 85 characters or more.
    # "AgE" is how the format it uses begins; without it a long package name would be a token.
    (re.compile(_KEY_START + r"pypi-AgE[A-Za-z0-9_\-]{82,}"), "[REDACTED_KEY]"),
    # A temporary AWS key, "Understanding unique ID prefixes" (IAM user guide). Exactly 16 characters
    # after the prefix, as in its examples; else a word in capitals would be a key.
    (
        re.compile(_KEY_START + r"ASIA[A-Z0-9]{16}(?![A-Za-z0-9])"),
        "[REDACTED_AWS_KEY]",
    ),
    # A Google client secret, as a codelab of Google shows it
    # (codelabs.developers.google.com/generate_creatives_google_ads); no page gives a length.
    (
        re.compile(_KEY_START + r"GOCSPX-[A-Za-z0-9_\-]{24,}"),
        "[REDACTED_GOOGLE_KEY]",
    ),
]

# A value after a name with one of these words in it, such as DB_PASSWORD. The name is read whole and
# never in part (`++`): tried again from each word in it, a long one would take minutes. Whether a `=`
# or `:` follows comes first, because most words end there: a third of the time.
NAMED_VALUE_RE = re.compile(
    r"(?i)\b(?=[A-Z0-9_]++\s*[=:])(?=[A-Z0-9_]*?(?:KEY|TOKEN|SECRET|PASSWORD|PWD|CRED))"
    r"([A-Z0-9_]++)\s*[=:]\s*([^\s,;\"']{4,})"
)
_VALUE_MARK = "=[REDACTED]"
# The same in quotes: `password="<value>"`, `"password": "<value>"`, and in JSON inside JSON
# `\"password\": \"<value>\"`. The value ends on its line, at a quote like the one it began with and
# with as many backslashes. A quote with more of them or a doubled one is a part of it, and so is a
# shell's `'\''`. A run of backslashes is read once, never again from each: that would take minutes.
# One made-up line still does: `password=\'\'\'` again and again. Its three quotes read as one that ends
# nothing, so each name looks to the line's end: 50 KB take 3 seconds, twice as much four times that.
# JSON writes a tab between them as `\t`.
QUOTED_VALUE_RE = re.compile(
    r"(?i)(?<![A-Z0-9_\-])(?=[A-Z0-9_\-]++(?:\\*[\"'])?\]?[ \t]*+(?:[=:]|\\++t))"
    r"(?=[A-Z0-9_\-]*?(?:KEY|TOKEN|SECRET|PASSWORD|PWD|CRED))"
    r"(?P<name>[A-Z0-9_\-]++)(?:\\*[\"'])?\]?(?:[ \t]|\\++t)*+[=:]++>?(?:[ \t]|\\++t)*+"
    r"[BFRU@$]{0,2}"
    r"(?P<slashes>\\*)(?P<quote>[\"'])"
    r"(?P<value>(?:(?<!\\)(?P=slashes)\\++'|(?P=slashes)\\(?:(?P=slashes)[\\\"]|[^\r\n])"
    r"|(?P=slashes)(?P=quote)(?:\\++')?(?P=slashes)(?P=quote)"
    r"|(?!\\*+(?P=quote))(?:\\++|[^\\\r\n]))*+)(?P<end>(?P=slashes)(?P=quote))?"
)
_QUOTED_MARK = "[REDACTED]"
# A command in single quotes holds a single quote as `'\''` or `'"'"'`: the shell ends the quotes, takes
# one quote, and begins them again. So a password in single quotes in such a command begins and ends with
# that: `ssh h 'mysql --password='\''<value>'\'''`. In a command inside that command each of these quotes is
# written so once more; _SHELL_DEPTH says how many such commands are looked into. In a string of a program
# backslashes can stand before each of the signs, as in `\'"\'"\'`; read from each of a run of them, more
# than a few would take minutes.
_SHELL_QUOTE_RE = re.compile(
    r"(?P<quote>\\{0,7}')(?:\\+(?P=quote)|(?P<sign>\\*\")(?P=quote)(?P=sign))(?P=quote)"
)
_SHELL_DEPTH = 3
# Which value is a secret, by its name: the first name that fits says how a value has to look. In
# quotes KEY and TOKEN stand before much that is none (`"key": "Enter"`, `"max_tokens": "4096"`), so
# there it needs a length, a digit and a letter. Any sign may stand in it. `credentials` is also a
# setting of a browser's `fetch`, with three words.
_SECRETS_IN_QUOTES = (
    (
        re.compile(r"(?i)\Acredentials\Z"),
        re.compile(r"(?!(?:include|same-origin|omit)\Z).{4,}"),
    ),
    (
        re.compile(r"(?i)SECRET|PASSWORD|PWD|CRED(?!IT)"),
        re.compile(r".{4,}"),
    ),
    (
        re.compile(r"(?i)TOKEN(?!IZ)|(?:API|ACCESS|AUTH|PRIVATE)[_\-]?KEY"),
        re.compile(r"(?=.*[0-9])(?=.*[A-Za-z]).{8,}"),
    ),
    (
        re.compile(""),
        re.compile(r"(?=.*[0-9])(?=.*[a-z])(?=.*[A-Z]).{16,}"),
    ),
)
# What such quotes hold instead of a value, and people need to read: `<password>`, `${DB_PASSWORD}`,
# `$DB_PASSWORD`, `$(a command)`, `{{ password }}`, `{password}`, `***`, `...`, and a mark of this
# script. Each only as the whole value: a password can begin with any of these signs.
_PLACEHOLDER_RE = re.compile(
    r"<[\w .,:'/\\-]+>|\$\{[\w.\\]+(?::?[-=?+])?\}|\$[A-Z_\\][A-Z0-9_\\]*"
    r"|\$\((?:[^()]|\((?:[^()]|\([^()]*\))*+\))*+\)"
    r"|\{\{\s*[\w.\\]+\s*\}\}|\{[A-Za-z_][\w.\\]*\}|\*+|\.{3,}|\u2026|\[REDACTED[A-Z0-9_\\]*\]"
)

REDACTIONS = [
    # A private key from its first to its last line: PEM and PGP, whose lines end in "BLOCK-----", then
    # SSH2, then a key file of PuTTY. LEAK_PATTERNS looks for the first line of each.
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?"
            r"-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
            r"|---- BEGIN SSH2 [A-Z0-9 ]*PRIVATE KEY ----[\s\S]*?"
            r"---- END SSH2 [A-Z0-9 ]*PRIVATE KEY ----"
            r"|PuTTY-User-Key-File-[0-9]+:[\s\S]*?Private-(?:MAC|Hash):\s*[0-9A-Fa-f]+"
        ),
        "[REDACTED_PEM]",
    ),
    # Then a key of which only one end is there, as `head` or `tail` prints it: from its first line to
    # the end of the text, and the lines of base64 in front of its last line. 300 lines hold the longest
    # key, and the limit keeps a long base64 text without such a line from taking minutes. JSON writes
    # the end of a line as `\n`.
    (
        re.compile(
            r"(?:-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
            r"|---- BEGIN SSH2 [A-Z0-9 ]*PRIVATE KEY ----|PuTTY-User-Key-File-[0-9]+:)[\s\S]*"
        ),
        "[REDACTED_PEM]",
    ),
    (
        re.compile(
            r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/=]{16,}+"
            r"(?:[ \t]*+(?:[\r\n]|\\[nr])(?:\s|\\[nr])*+[A-Za-z0-9+/=]++){0,300}(?:\s|\\[nr])*+"
            r"(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
            r"|---- END SSH2 [A-Z0-9 ]*PRIVATE KEY ----|Private-(?:MAC|Hash):\s*[0-9A-Fa-f]+)"
        ),
        "[REDACTED_PEM]",
    ),
    (re.compile(r'"private_key"\s*:\s*"[^"]*"'), '"private_key":"[REDACTED]"'),
    (re.compile(r'"type"\s*:\s*"service_account"'), '"type":"[REDACTED_SA]"'),
    # The `sk-` patterns are guarded on the LEFT against a preceding alphanumeric. Unguarded, they
    # match the tail of any ordinary hyphenated word ending in "sk" — "ta|sk-generation",
    # "subta|sk-audit" — and the redaction then silently rewrites real paths. Measured on one
    # corpus: all 28 substitutions were false positives (20 preceded by "ta", 1 by "subta", 6 by
    # "a"), and ZERO were real keys.
    #
    # Why `_KEY_START` begins with `(?<![A-Za-z0-9])` and not with a plain `\b` — measured, not
    # reasoned: `\b` also rejects the "task-" case, but it rejects a REAL key prefixed by an
    # underscore too ("KEY_sk-<key>" -> no match), because `_` is a word character. The explicit
    # class refuses letters and digits while still redacting after `_`, `=`, `"` and friends.
    # Fixtures for both live in test_extract_sessions.py; keep the underscore-prefixed positive case
    # if this is ever retuned.
    #
    # NOTE: neither form can fix a key-SHAPED string sitting in ordinary prose (preceded by a
    # space) — e.g. documentation quoting an example. That class is handled by DOC_EXAMPLE_ALLOWLIST
    # below, deliberately as an exact-literal allow-list rather than a further regex relaxation.
    (re.compile(_KEY_START + r"sk-ant-[A-Za-z0-9_\-]{12,}"), "[REDACTED_KEY]"),
    (re.compile(_KEY_START + r"sk-[A-Za-z0-9_\-]{16,}"), "[REDACTED_KEY]"),
    # Stripe: secret and restricted API keys (sk_ or rk_, then test or live) and webhook signing
    # secrets (whsec_), then a run of letters and digits. Stripe keys hold nothing else, so the
    # class is narrower than the sk- one: with `_` in it, an identifier such as
    # `sk_live_flag_enabled_in_checkout` would be redacted whole. Same left-boundary guard as the
    # sk- patterns, for the same reason: "ta|sk_test_..." is the tail of a word, not a key.
    (
        re.compile(_KEY_START + r"(?:[sr]k_(?:test|live)|whsec)_[A-Za-z0-9]{16,}"),
        "[REDACTED_KEY]",
    ),
    (
        re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}"),
        "[REDACTED_JWT]",
    ),
    (
        re.compile(r"(?i)authorization:\s*bearer\s+\S+"),
        "Authorization: Bearer [REDACTED]",
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9_\-\.]{12,}"), "Bearer [REDACTED]"),
    (re.compile(r"AIza[A-Za-z0-9_\-]{20,}"), "[REDACTED_GOOGLE_KEY]"),
    # Without `_KEY_START`, unlike the leak list: a key after a letter is masked too, and that harms nobody.
    (re.compile(r"AKIA[A-Z0-9]{12,}"), "[REDACTED_AWS_KEY]"),
    (GITHUB_PREFIXED_TOKEN_RE, "[REDACTED_GITHUB_TOKEN]"),
    (GITHUB_FINE_GRAINED_PAT_RE, "[REDACTED_GITHUB_TOKEN]"),
    *PROVIDER_TOKEN_REDACTIONS,
    (NAMED_VALUE_RE, r"\1" + _VALUE_MARK),
    # Long hex runs are redacted EXCEPT exactly-40 and exactly-64, which are git SHA-1 and
    # sha256 digests. Those are citation anchors, not secrets, and blanket redaction destroys the
    # provenance the report exists to carry — one measured run lost 70 anchors. The exemption is
    # deliberately length-exact: a 39- or 41-char run is still redacted, so a real secret has to
    # land on one of two exact lengths to slip through, and hex of exactly those lengths is
    # overwhelmingly a digest in this corpus.
    (
        re.compile(r"\b(?![A-Fa-f0-9]{40}\b)(?![A-Fa-f0-9]{64}\b)[A-Fa-f0-9]{32,}\b"),
        "[REDACTED_HEX]",
    ),
    (re.compile(r"(?i)[a-z]:\\users\\[^\\/\s]+"), "~"),
    (re.compile(r"(?i)/(?:c/)?users/[^\\/\s]+"), "~"),
    (re.compile(r"/home/[^\\/\s]+"), "~"),
    # Separator-stripped Windows home path: when the Bash tool eats the backslashes a path collapses
    # to e.g. "c:UsersjdoeDocuments…" — the patterns above need separators and miss it, leaking the
    # username. Drive-letter-anchored so it won't match mid-word "…s:users…".
    (re.compile(r"(?i)\b[a-z]:users[a-z0-9._\-]+"), "~"),
]
# Markdown can write a `_` as `\_`, and its page shows a key all the same; a JSON text that holds such
# Markdown writes `\\_`. So the masking and the leak gate read a text that holds one a second time, with
# a plain `_` there. A match only from the first backslash of a run: tried from each, a long run would
# take minutes. One text of a key still does, in this reading as with a plain `_`: `eyJ` and 8 letters,
# again and again with a `_` between them and no dot. 100 KB of it take half a second, twice as much four
# times that.
_ESCAPED_UNDERSCORE_RE = re.compile(r"(?<!\\)\\+_")
# What the second reading masks: all but the home folders. In `C:\Users\name\_build` it would take the
# next folder for a part of the name.
_SECOND_READING_REDACTIONS = [rule for rule in REDACTIONS if rule[1] != "~"]
# High-confidence shapes whose presence in OUTPUT means a redaction miss (used by --self-check).
LEAK_PATTERNS = [
    re.compile(_KEY_START + r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(_KEY_START + r"(?:[sr]k_(?:test|live)|whsec)_[A-Za-z0-9]{16,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}"),
    # Exactly the length that Google gives a key: base64 text holds "AIza" and 20 more by chance. The
    # masking above stays wider, because masking too much harms nobody.
    re.compile(r"AIza[A-Za-z0-9_\-]{35}(?![A-Za-z0-9_\-])"),
    re.compile(_KEY_START + r"AKIA[A-Z0-9]{12,}"),
    GITHUB_PREFIXED_TOKEN_RE,
    GITHUB_FINE_GRAINED_PAT_RE,
    *(pattern for pattern, _ in PROVIDER_TOKEN_REDACTIONS),
    re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
        r"|---- BEGIN SSH2 [A-Z0-9 ]*PRIVATE KEY ----"
        r"|PuTTY-User-Key-File-[0-9]+:"
    ),
    re.compile(r'"private_key"\s*:\s*"[^"\]]{8,}"'),
]

# Exact literals that LOOK like secrets but are documentation examples — typically this project's
# own write-ups of a past false positive, which then become new false positives when the gate runs
# over a draft report. Measured: one such string tripped the gate 7x across a repo's `.ai/` files.
#
# This is an ALLOW-LIST, not a regex relaxation, and that distinction is the point: every entry is
# an exact full-match string, so adding one cannot silently widen what the gate accepts. A regex
# broad enough to excuse these would also excuse real keys, because the only thing distinguishing
# them is *which literal it is* — no amount of context-matching recovers that.
#
# Rules for adding an entry: it must be a string that is safe to publish, it must be quoted here in
# full (never a prefix or a pattern), and it should carry a one-line note saying where it comes
# from. If you cannot state why the literal is not a credential, it does not belong here.
DOC_EXAMPLE_ALLOWLIST = frozenset(
    {
        # A skills/docs slug quoted in write-ups of the original `sk-` false-positive bug. It is a
        # directory name, not a key; it trips the gate because it sits in prose after a space,
        # where no left-boundary guard can help.
        "sk-content-reduction-spec",
    }
)
# Note: home-dir paths are masked in all emitted CONTENT via REDACTIONS (home -> ~). The only
# unredacted absolute path is the functional `transcriptPath` field in the gitignored
# aggregate.json (sub-agents need it); it is never part of the report, so the leak gate
# below targets true secret shapes only, not the home username.

# E-mail addresses say who somebody is. They stand in a list of their own, because LEAK_PATTERNS is
# also what the check before a push reads, and a commit may name its author. The masking and both leak
# checks read this list through _addresses(), so a check finds what a masking missed and nothing else:
# one that stops at a line the masking lets stand would stop every run.
EMAIL_ADDRESS_RE = re.compile(
    r"(?<![\w.+\-])"
    # The end of a line or a sign, as JSON or an address bar writes it, is no part of the name behind
    # it: `\n`, `\u003c`, `%0A`, `%3D`, or `%253D` in an address inside another. Taken whole or not at
    # all, else the `n` of a line end would be the name in front of a decorator. Behind `%` a sign
    # begins with a digit: in a search, `like '%dana@...'`, the name's own `da` is none.
    r"(?:(?<=\\)(?:[nrtbf]|u[0-9A-Fa-f]{4})|(?<=%)(?:25)*(?:0[AaDd]|[2-7][0-9A-Fa-f]))?+"
    r"(?P<address>(?P<name>[\w.+\-]++)(?P<sign>@|%(?:25)*40)"
    # Neither the version of a package (`@1.2.3`) nor a picture for a sharper screen (`@2x.png`), whose
    # ending a digest can cut short (`@2x.pn`).
    r"(?!v?[0-9]+\.[0-9]|[1-9]x\.(?:png?|jpe?g?|web?p?|gif?|svg?)(?![\w\-]|\.\w))"
    r"(?:[\w\-]++\.)+[^\W\d_]{2,})"
)
PERSONAL_REDACTIONS = [(EMAIL_ADDRESS_RE, "[REDACTED_EMAIL_{}]")]
# The number in that mark: one for each address of a run, in the order they come up.
_ADDRESS_NUMBERS = {}
# What git writes about a commit names the people who work on the project, and these two mailboxes name
# nobody: git's own login on a server, and one that takes no answer.
_GIT_PERSON_RE = re.compile(
    r"(?i)(?:author|commit|committer|co-authored-by|signed-off-by):[^<>:\r\n]*<\Z"
)
_NOBODY_RE = re.compile(r"(?i)git\Z|(?:do[-_.]?)?not?[-_.]?reply")
_BEFORE_ADDRESS = 400  # characters read before one: a name in JSON takes 6 for a letter outside ASCII


def _reading(text, pattern, sign):
    """`text` with `sign`, one character, for each match of `pattern`, and the function that gives for a
    place in that reading the same place in `text`."""
    spots, left_out = [], [0]
    for run in pattern.finditer(text):
        spots.append(run.start() - left_out[-1])
        left_out.append(left_out[-1] + len(run[0]) - 1)

    def place_in_text(place):
        return place + left_out[bisect_left(spots, place)]

    return pattern.sub(sign, text), place_in_text


def _shown(text, places):
    """`text` with the mark of each of its `places` where that place was. A place is where it starts,
    where it ends, and its mark; places stand in their order and share no character."""
    parts, at = [], 0
    for start, end, mark in places:
        parts += text[at:start], mark
        at = end
    return "".join(parts) + text[at:]


def _then(places, found):
    """The places of a text once the places `found` in `_shown(text, places)` are masked too."""
    result, left = [], places[::-1]
    ahead = 0  # how much further on a character stands in the shown text than in the text itself
    for start, end, mark in found:
        first = None
        while left and left[-1][0] + ahead < end:
            old_start, old_end, old = left.pop()
            shown_start = old_start + ahead
            shown_end = shown_start + len(old)
            if shown_end <= start:
                result.append((old_start, old_end, old))
            elif shown_start < start:  # only the tail of this mark is masked
                result.append((old_start, old_end, old[: start - shown_start]))
                first = old_end
            elif first is None:
                first = start - ahead
            ahead = shown_end - old_end
            if shown_end > end:  # only the head of this mark is masked
                left.append((old_end, old_end, old[end - shown_start :]))
                ahead = end - old_end
        result.append((start - ahead if first is None else first, end - ahead, mark))
    return result + left[::-1]


def _joined(places):
    """`places`, in any order, as places that share no character. Of those that do, the first and
    longest gives the mark. A place of no length is the rest of a mark that `_then` cut."""
    result = []
    for start, end, mark in sorted(
        dict.fromkeys(places),
        key=lambda place: (place[0], place[0] < place[1], -place[1]),
    ):
        last_end, last_mark = result[-1][1:] if result else (0, None)
        if start < last_end or (start == last_end and mark == last_mark == _VALUE_MARK):
            result[-1] = (result[-1][0], max(end, last_end), last_mark)
        else:
            result.append((start, end, mark))
    return result


def _named_values(text):
    """The places of all values after a name (NAMED_VALUE_RE). A value can end in such a name itself:
    in `token_dirs:`, a line end and `db_password: <value>`, `db_password:` is the value of the first
    name. So the search goes on from the last word of a value, not from its end."""
    places, at = [], 0
    while match := NAMED_VALUE_RE.search(text, at):
        places.append((match.end(1), match.end(), _VALUE_MARK))
        at = match.end() - re.match(r"[=:]?\w*", match[2][::-1]).end()
    return places


def _quoted_values(text, depth=_SHELL_DEPTH):
    """The places of all secrets in quotes after a name (QUOTED_VALUE_RE, _SECRETS_IN_QUOTES). The
    quote after a name always opens a value, though it can end a string, as in `"password=" + word`:
    the two look alike, and a rule that tells them apart leaves some password readable. The search
    goes on inside a value, which can hold the next name. Then the places in the command inside the
    command, where each _SHELL_QUOTE_RE is one quote. They only add to those of the text as it is."""
    places, at = [], 0
    while match := QUOTED_VALUE_RE.search(text, at):
        at = match.start("value")
        if len(match["slashes"]) > 31:
            # JSON in JSON, five times over, has 31. Each longer run would be one more search for the end of
            # its value, to the end of the line: many of them would take minutes. So the line's rest is masked.
            end = re.compile(r"[^\r\n]*").match(text, at).end()
            if at < end:
                places.append((at, end, _QUOTED_MARK))
            at = end
            continue
        value = match["value"]
        if not match["end"]:
            # Cut off, so nobody knows its end: to the first blank after 4 characters, and on to the last
            # `\'` or `\"` if there is one, which can be a backslash and the end: `'<value>\'` in a shell.
            # But not beyond a `\n`, which ends a line of a text in JSON.
            value = re.match(
                rf"(?:.{{4}}\S*)?(?:(?:(?!\\n).)*\\(?={match['quote']}))?", value
            )[0]
        secret = next(
            secret for name, secret in _SECRETS_IN_QUOTES if name.search(match["name"])
        )
        if secret.fullmatch(value) and not _PLACEHOLDER_RE.fullmatch(value):
            places.append((at, at + len(value), _QUOTED_MARK))
    if depth and _SHELL_QUOTE_RE.search(text):
        inner, place_in_text = _reading(text, _SHELL_QUOTE_RE, "\0")
        # Any other single quote is one around the command, which begins or ends there: as a line does,
        # so that no value goes beyond it.
        inner = inner.replace("'", "\n").replace("\0", "'")
        places += [
            (place_in_text(start), place_in_text(end), mark)
            for start, end, mark in _quoted_values(inner, depth - 1)
        ]
    return places


def _secret_places(text, rules):
    """The places of `text` that `rules` mask, one rule after the other as `re.sub` would. Then the
    values after a name in the text as it came in, because a rule can take the name for a secret:
    `bearer access_token=<value>`. Those in quotes are looked for there alone, so they hide nothing
    from a rule."""
    places, shown = [], text
    for pattern, mark in rules:
        found = [
            (match.end(1), match.end(), mark.removeprefix(r"\1"))
            if pattern.groups
            else (match.start(), match.end(), mark)
            for match in pattern.finditer(shown)
        ]
        if found:
            places = _then(places, found)
            shown = _shown(text, places)
    # With no place at all the rule for values without quotes found none either.
    named = _named_values(text) if places else []
    return _joined(places + named + _quoted_values(text))


def _addresses(text):
    """Each e-mail address of `text` that can point to a person: where it starts and ends, its mark
    without the number, and the address in one spelling. What stays is told by the address itself and by
    what stands before it, never by what follows, because a digest cuts a long text off at its end."""
    if "@" not in text and "%" not in text:
        return []
    reading, place_in_text = _reading(text, _ESCAPED_UNDERSCORE_RE, "_")
    found = []
    for pattern, mark in PERSONAL_REDACTIONS:
        for match in pattern.finditer(reading):
            start, end = match.span("address")
            before = reading[max(0, start - _BEFORE_ADDRESS) : start]
            if (
                _NOBODY_RE.match(match["name"])
                or (match["sign"] == "@" and before.endswith("://"))  # a remote's user name
                or _GIT_PERSON_RE.search(before)
            ):
                continue
            address = match["address"].replace(match["sign"], "@").lower()
            found.append((place_in_text(start), place_in_text(end), mark, address))
    return found


def redact(text):
    """Mask secrets and e-mail addresses in any string before it is emitted. Safe on non-strings.
    Names, phone numbers and whatever else a text says about a person stay."""
    if not isinstance(text, str):
        text = str(text)
    places = _secret_places(text, REDACTIONS)
    if "\\_" in text:
        # Both readings are of the text as it came in. One after the other, the first could take the
        # name of a password for a secret, and the second would not find the password.
        reading, place_in_text = _reading(text, _ESCAPED_UNDERSCORE_RE, "_")
        places = _joined(
            places
            + [
                (place_in_text(start), place_in_text(end), mark)
                for start, end, mark in _secret_places(
                    reading, _SECOND_READING_REDACTIONS
                )
            ]
        )
    addresses = [
        (start, end, mark.format(_ADDRESS_NUMBERS.setdefault(address, len(_ADDRESS_NUMBERS) + 1)))
        for start, end, mark, address in _addresses(text)
    ]
    return _shown(text, _joined(places + addresses) if addresses else places)


# --- line endings ----------------------------------------------------------------------------
# Every file this script writes holds LF line endings and no carriage return at all. Text mode
# turns each LF into CR LF on Windows, and a CR LF already inside a message then reached the file
# as CR CR LF, so a reader that numbers lines as ripgrep and the Read tool do (LF only) and one
# that does not (universal newlines) cited different lines. Normalise the text, and write it with
# newline="\n" so that nothing translates it back.
_CR_LF_RE = re.compile(r"\r\n?")
_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")


def _lf(text):
    """`text` with every CR LF and every lone CR turned into LF."""
    return _CR_LF_RE.sub("\n", text)


def _write_lf(path, text):
    """Write `text` to `path` as UTF-8 with LF line endings, on every OS. An older file is removed
    first: a file written into keeps the mode it had, which may let other accounts read it."""
    Path(path).unlink(missing_ok=True)
    Path(path).write_text(_lf(text), encoding="utf-8", newline="\n")


# --- output path length ----------------------------------------------------------------------
# A sub-agent digest's path is the output folder, the session id and the helper's relative path
# joined with __, and under a long output root it passes Windows' path limit: the write raised
# FileNotFoundError, and a listed session read `processing error (FileNotFoundError)`, as if its
# transcript were missing. The length is never refused up front, because Windows with long paths
# enabled, macOS and Linux write such a path fine: only a write that FAILED with a path error, on
# a path that long, is renamed for its cause.
# Windows' MAX_PATH counts the closing NUL, so 259 characters is the longest path it can open.
WINDOWS_PATH_LIMIT = 260


class OutputPathTooLong(Exception):
    """A digest write failed with a path error on a path at or past the Windows path limit.

    The message names the path's length, the limit, the output folder and the original error, and
    says to run again with a shorter output folder; the original error is the `__cause__`.
    """


# The longest name one folder entry may have on macOS and Linux file systems.
NAME_LIMIT = 255


def _is_path_error(exc, full):
    """True for the errors a too-long path `full` raises: not found, a name too long for the
    file system, or Windows' ERROR_FILENAME_EXCED_RANGE (206). A name too long is one only when
    no part of the path passes NAME_LIMIT: one part that long is not cured by a shorter folder."""
    if isinstance(exc, FileNotFoundError) or getattr(exc, "winerror", None) == 206:
        return True
    return exc.errno == errno.ENAMETOOLONG and all(
        len(part) <= NAME_LIMIT for part in Path(full).parts
    )


def digest_cap(run):
    """The size in bytes at which a run cuts a digest: --digest-cap, else TRANSCRIPT_BYTE_CAP."""
    return (run or {}).get("cap") or TRANSCRIPT_BYTE_CAP


def _kilobytes(value):
    """The number of KB that --digest-cap names."""
    if not re.fullmatch(r"[0-9]{1,7}", value) or not int(value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number of KB from 1 on")
    return int(value)


def _write_digest(path, text, limit=WINDOWS_PATH_LIMIT):
    """`_write_lf`, except that a path error on a path of `limit` characters or more is raised
    as OutputPathTooLong. Every other error, and any error on a shorter path, is raised as it
    was."""
    try:
        _write_lf(path, text)
    except OSError as exc:
        full = os.path.abspath(path)
        if not _is_path_error(exc, full) or len(full) < limit:
            raise
        raise OutputPathTooLong(
            f"the output path is {len(full)} characters, at or past the path limit of {limit}"
            f" (Windows' MAX_PATH), in the output folder {os.path.dirname(full)} ({exc}); run"
            " again with a shorter output folder"
        ) from exc


# --- helpers ---------------------------------------------------------------------------------
def is_real_user_text(text):
    if not text or not text.strip():
        return False
    stripped = text.lstrip()
    return not any(stripped.startswith(p) for p in SYSTEM_PREFIXES)


def clean_user_text(text):
    text = re.sub(r"<system-reminder>[\s\S]*?</system-reminder>", "", text)
    text = re.sub(r"<ide_[^>]*>[\s\S]*?</ide_[^>]*>", "", text)
    return text.strip()


def result_text(content):
    """Flatten a tool_result content (string or list of blocks) to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if (
                isinstance(b, dict)
                and b.get("type") == "text"
                and isinstance(b.get("text"), str)
            ):
                parts.append(b["text"])
        return "\n".join(parts)
    return ""


# --- operator turns --------------------------------------------------------------------------
# The operator's own words reach a main-session transcript by three carriers, and only structure
# tells them from the text the harness injects on the same channel (skill bodies, task
# notifications, hand-backs, compaction summaries, resume nudges). This is the ONE definition of an
# operator turn: the section of operator turns after the byte cap and the interaction digest's list
# and header all read it, so the three cannot disagree.
#   * a user record the operator typed: origin.kind is "human" and no block is a tool_result;
#   * an attachment record of type queued_command, for a message typed while the model was working
#     (commandMode "prompt", origin.kind "human"). The text is attachment.prompt, never the
#     `rendered` copy of it, which sits in a system-reminder frame;
#   * the question tool's answer: a tool_result whose call was AskUserQuestion, with no is_error and
#     a record-level toolUseResult holding a dict `answers`. The result's own sentence repeats
#     every question, so the answer values are the operator's words and that sentence is not.
# Not carriers: queue-operation and last-prompt records, which only copy text one of the above
# already holds. Not operator flags: promptSource (a prompt a program sent carries it too),
# turnOrigin "human" (compaction summaries carry it) and the wording of an answer (it comes in two
# forms).
# A slash command the operator typed stays with sessions[].slashCommands: its wrapper is dropped
# with the other system-prefixed blocks.
ASK_TOOL = "AskUserQuestion"
ANSWER_SEPARATOR = " | "
# turnOrigin values of prompts a program or the harness sent. Consulted only for a record with no
# origin stamp, which is how a transcript written before the harness stamped one looks.
MACHINE_TURN_ORIGINS = frozenset(
    {"sdk", "system", "peer", "task_notification", "scheduled"}
)


def _record_blocks(content):
    """The blocks of a message content: a list as it is, a plain string as one text block."""
    if isinstance(content, list):
        return content
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return []


def _message_content(obj):
    """The content of a record's message, or None when there is no message or it is not a dict."""
    message = obj.get("message")
    return message.get("content") if isinstance(message, dict) else None


def _typed_text(blocks):
    """The operator's words in a record's text blocks: each block cleaned, a block that is only an
    IDE note dropped, pasted bodies kept, the blocks joined with a newline. Not yet redacted."""
    parts = []
    for b in blocks:
        if (
            isinstance(b, dict)
            and b.get("type") == "text"
            and isinstance(b.get("text"), str)
            and is_real_user_text(b["text"])
        ):
            cleaned = clean_user_text(b["text"])
            if cleaned:
                parts.append(cleaned)
    return "\n".join(parts)


def _is_human_origin(origin):
    return isinstance(origin, dict) and origin.get("kind") == "human"


def _sent_by_operator(obj):
    """What a record's stamps say about who sent it: True for an origin stamp of kind human, or
    for no origin stamp and none of the machine markers (isMeta, isCompactSummary, a turnOrigin
    of a program or the harness). The one stamp rule: operator_turn_text reads it for a user
    record and process_session for a slash command (sessions[].slashCommands[].by), so the two
    cannot disagree. What a caller adds on top (the injected-text prefixes) stays its own."""
    origin = obj.get("origin")
    if origin is not None:
        return _is_human_origin(origin)
    return not (
        obj.get("isMeta")
        or obj.get("isCompactSummary")
        or str(obj.get("turnOrigin")) in MACHINE_TURN_ORIGINS
    )


def _answer_text(obj, blocks, id_to_tool):
    """The answers the operator gave the question tool, or '' for any other tool result. The call
    must have been the question tool AND the record must carry the answers: structure alone would
    admit any tool whose result happens to hold an `answers` dict."""
    result = obj.get("toolUseResult")
    answers = result.get("answers") if isinstance(result, dict) else None
    if not isinstance(answers, dict):
        return ""
    for b in blocks:
        if (
            isinstance(b, dict)
            and b.get("type") == "tool_result"
            and b.get("is_error") is not True
            and isinstance(b.get("tool_use_id"), str)
            and id_to_tool.get(b.get("tool_use_id")) == ASK_TOOL
        ):
            values = [v.strip() for v in answers.values() if isinstance(v, str)]
            return ANSWER_SEPARATOR.join(v for v in values if v)
    return ""


def operator_turn_text(obj, id_to_tool):
    """The operator's own words carried by ONE transcript record, redacted, or '' when the record
    is not an operator turn. `id_to_tool` maps tool_use ids seen so far to their tool names (it
    pairs an answer with its question call). The text is not clipped: callers clip.

    A record that holds a tool_result block is read for that block alone: typed text beside an
    answer in the same record is not an operator turn, and process_session marks it `HOST:` in the
    digest. No transcript measured so far mixes the two, so this is a stated limit and not a handled
    case."""
    otype = obj.get("type")
    if otype == "attachment":
        att = obj.get("attachment")
        if (
            isinstance(att, dict)
            and att.get("type") == "queued_command"
            and att.get("commandMode") == "prompt"
            and _is_human_origin(att.get("origin"))
        ):
            return redact(_typed_text(_record_blocks(att.get("prompt"))))
        return ""
    if otype != "user":
        return ""
    blocks = _record_blocks(_message_content(obj))
    if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in blocks):
        return redact(_answer_text(obj, blocks, id_to_tool))
    if not _sent_by_operator(obj):
        return ""
    text = _typed_text(blocks)
    if obj.get("origin") is not None:
        return redact(text)
    # No origin stamp and no machine marker: the injected-text prefixes still apply (they are all
    # that tells such records apart).
    return redact(text) if _is_human_turn(text) else ""


def _learn_tool_names(obj, id_to_tool):
    """Add the name of each tool call of one assistant record to `id_to_tool`, by its id. An id is
    taken only when it is a string: it becomes a dict key, and an id of any other type must not
    stop the run."""
    content = _message_content(obj)
    for b in content if isinstance(content, list) else []:
        if (
            isinstance(b, dict)
            and b.get("type") == "tool_use"
            and isinstance(b.get("id"), str)
            and b["id"]
            and b.get("name")
        ):
            id_to_tool[b["id"]] = b["name"]


def iter_operator_turns(jsonl_path):
    """Yield the text of every operator turn of one main-session transcript, in file order.

    The interaction digest and the session identity call this outside main()'s per-file guard, so a
    record of an unexpected shape is read as "not an operator turn" and never raised on."""
    id_to_tool = {}
    for obj in iter_jsonl(jsonl_path):
        if obj.get("type") == "assistant":
            _learn_tool_names(obj, id_to_tool)
            continue
        text = operator_turn_text(obj, id_to_tool)
        if text:
            yield text


# The harness's own sentence when the user refuses a tool call, written at the START of the
# tool_result. What follows it differs by build (a trailing note, "To tell you how to proceed,
# the user said:", an older "provided the following reason"), so only the opening sentence is
# the anchor. It is anchored, never a substring: ripgrep's own usage errors say "rejected the
# pattern, glob, or file type", and any error that merely QUOTES a denial phrase (a log line, a
# commit message) carries it mid-text — a substring match filed both as a permission denial.
# The cancellation sentence ("... doesn't want to take this action right now") is the harness's
# stamp for a cancelled call, not a denial, and is deliberately not matched.
USER_REJECTED_SENTENCE = "The user doesn't want to proceed with this tool use."

# .NET build output counts as a build error, the class a ruff or mypy failure gets: MSBuild's
# "Build FAILED." stamp, its own errors ("error MSB" and four digits) and the C# compiler's
# ("error CS" and four digits, with or without the "file(line,col): " prefix in front). They are
# matched case-sensitively on the raw text and read BEFORE the generic "failed" rule, because the
# stamp itself holds the word "failed": read after it, a failed build that prints the stamp would
# file as a test failure. The dotnet test summary line ("Failed!  - Failed: ...") matches none of
# them and stays a test failure.
DOTNET_BUILD_SIGNATURES = (
    re.compile(r"\bBuild FAILED\."),
    re.compile(r"\berror MSB\d{4}\b"),
    re.compile(r"\berror CS\d{4}\b"),
)

# The `environment` category: a call the harness or a hook refused or stopped, which is no measure
# of the agent: give the rule a home, not an agent-quality count. Each shape is named by text
# the harness or the kit's own hook writes, and only where that text OPENS an error record (after
# leading whitespace and the harness's own <tool_use_error> tag, and for the hook's also right after
# the harness's hook-error prefix): the same words quoted inside a failed command, a log or a
# workflow's failure list keep their ordinary class, and a result that is not an error is data.
# Nothing else moves: a failed shell call opens with "Exit code N" whoever failed, so that opening
# names no shape. Measured on one transcript store (2026-11-09):
#   * sleep-denial: the harness refuses a long sleep put in front of a command, "Blocked: sleep N
#     followed by: <command>" for Bash and "Blocked: Start-Sleep N followed by: ..." for
#     PowerShell, in the tag, and a long sleep with nothing after it, "Blocked: standalone sleep
#     N." and "Blocked: standalone Start-Sleep N." (the store held none of these; the shape is
#     from a live refusal, 2026-11-09). One guard and one remedy, so one shape: two shapes would
#     split one habit's count, and the digest's twice-or-more bar counts per shape. A short sleep
#     runs, so the refusal is matched and never the word.
#   * usage-limit: the harness's limit sentence ("You've hit your 5-hour limit", "... session
#     limit"). It stops a turn as an assistant record marked isApiErrorMessage (is_usage_limit_stop),
#     and it is the shape too when it opens an error tool result.
#   * the refusals of the kit shell-prefix gate (hooks/gate_shell_prefix.py), which returns one of
#     its texts as the whole reason; each text asks for something else, so each is a shape.
#     GATE_DENIAL_ANCHORS holds the opening of each, and a test loads the hook by path and holds
#     the two equal. They are read at the opening and right after the harness's hook-error prefix
#     (HOOK_DENIAL_RE): the gate denies by JSON, and a JSON denial has come back in both forms,
#     bare in the store measured here and behind the prefix in every denial of a consumer
#     project's store (2026-11). Another hook's wording is not encoded here, and the other two
#     shapes are not read behind the prefix.
GATE_DENIAL_ANCHORS = {
    "cd-denial": "Do not move the shell's working directory",
    "shadow-denial": "Do not redefine, alias or replace cd",
    "assign-denial": "Drop the leading variable assignment",
    "modifier-denial": "Put braces around the name",
    "status-denial": "Read the result of the command itself, not of the pipeline",
    "pipestatus-denial": "zsh has no PIPESTATUS",
    "login-denial": "Do not read a stored sign-in",
    "inline-denial": "Write the script to a file with your file tool",
    "unfed-denial": "Nothing feeds this Python",
    "piped-denial": "Do not pipe this check into a filter",
    "skip-denial": "Do not skip a git hook",
}
# What else the host itself refused or stopped, each by the opening of the text it writes, read from
# one transcript store (2026-12-30, 6,238 files) and never behind a hook's prefix:
#   * permission-denial: auto mode's classifier, which names the rule it applied in brackets, and the
#     host's built-in safety check. The name stands behind the shape, "permission-denial (<rule>)",
#     so each rule is counted alone; the bare shape holds the denials that name none. A deny rule of
#     the settings has a wording of its own, which that store did not hold, so it is not read.
#   * search-timeout: Grep or Glob stopped by the host after its time.
#   * report-file-refusal: a helper's report file, which the host wants as the helper's return.
#   * helper-ended: the result of the call that started a helper which ended on an API error, without
#     its return. The host marks few of these as errors, so the opening alone decides. A helper that
#     ran in the background is reported in a notification, which is no result and is not counted.
#   * dialog-closed: a question dialog the person closed. It opens with USER_REJECTED_SENTENCE, and
#     from any other tool that sentence stays `user-rejected`.
#   * message-first: a call held back because a message for the agent had come in. Any tool.
#   * no-verdict: a call that did not run because auto mode's check ended without an answer. It is no
#     denial and names no rule, so it is kept apart from `permission-denial`. Any tool.
PERMISSION_DENIAL = "permission-denial"
PERMISSION_DENIAL_RE = re.compile(
    r"Permission for this (?:action|command) was denied by "
    r"(?:the Claude Code auto mode classifier\.(?: Reason: \[(?P<rule>\w[\w ,.&/'-]{0,59})\])?"
    r"|a (?P<check>built-in) Claude Code safety check)"
)
# shape -> (the tools it is read from, None for any tool; the opening of the host's text)
HOST_STOP_ANCHORS = {
    "search-timeout": ({"Grep", "Glob"}, "Ripgrep search timed out after "),
    "report-file-refusal": (
        {"Write", "Edit"},
        "Subagents should return findings as text",
    ),
    "helper-ended": (
        {"Agent", "Task"},
        "Agent terminated early due to ",
    ),
    "dialog-closed": ({ASK_TOOL}, USER_REJECTED_SENTENCE),
    "message-first": (None, "This call has not run, because"),
    "no-verdict": (None, "The server-side auto mode classifier gave"),
}
ENVIRONMENT_SHAPES = (
    "sleep-denial",
    "usage-limit",
    *GATE_DENIAL_ANCHORS,
    PERMISSION_DENIAL,
    *HOST_STOP_ANCHORS,
)
TOOL_USE_ERROR_TAG = "<tool_use_error>"
SLEEP_DENIAL_RE = re.compile(
    r"Blocked: (?:(?:sleep|Start-Sleep) \S+ followed by\b"
    r"|standalone (?:sleep|Start-Sleep) \S+\.)"
)
USAGE_LIMIT_RE = re.compile(r"You['\u2019]ve hit your (?:[\w-]+ ){0,2}limit\b")
# The label a usage-limit stop's sample carries where a tool result's carries its tool.
API_ERROR_SOURCE = "api-error"


def _opening(text):
    """The text an anchor is read against: leading whitespace and the harness's tag dropped."""
    head = text.lstrip()
    if head.startswith(TOOL_USE_ERROR_TAG):
        head = head[len(TOOL_USE_ERROR_TAG) :].lstrip()
    return head


def environment_shape(origin, is_error, text):
    """The environment shape of one tool result (one of ENVIRONMENT_SHAPES, a permission denial with
    its rule behind it), or None. Only an error result has one, but for a helper that ended; a
    refused sleep and the gate's (GATE_DENIAL_ANCHORS) only from a shell tool, and the gate's at
    the opening or right after the harness's hook-error prefix."""
    head = _opening(text)
    stopped = next(
        (
            shape
            for shape, (tools, anchor) in HOST_STOP_ANCHORS.items()
            if (tools is None or origin in tools) and head.startswith(anchor)
        ),
        None,
    )
    if not is_error:
        return stopped if stopped == "helper-ended" else None
    if stopped:
        return stopped
    if USAGE_LIMIT_RE.match(head):
        return "usage-limit"
    denial = PERMISSION_DENIAL_RE.match(head)
    if denial:
        rule = "built-in safety check" if denial["check"] else redact(denial["rule"] or "")
        return f"{PERMISSION_DENIAL} ({rule})" if rule else PERMISSION_DENIAL
    if origin in SHELL_TOOLS:
        if SLEEP_DENIAL_RE.match(head):
            return "sleep-denial"
        hook = HOOK_DENIAL_RE.match(head)
        reason = head[hook.end() if hook else 0 :]
        for shape, anchor in GATE_DENIAL_ANCHORS.items():
            if reason.startswith(anchor):
                return shape
    return None


# Several stops can come from one limit: a session that tries again before the reset, and each helper
# of a wave. The limit sentence names the kind of limit and its reset, mostly by the clock alone, so
# two stops with one sentence are one event while they lie nearer than two such resets can. A
# five-hour window comes back to one clock time after 19 hours at the earliest, a weekly one after
# 7 days less the day in which its sentence names no date.
LIMIT_SAME_RESET_S = 12 * 3600
WEEKLY_LIMIT_SAME_RESET_S = 6 * 86400


def limit_stop(text, stamp):
    """(the limit sentence, the seconds of its time or None) of a usage-limit stop."""
    sentence = _opening(text).split("\n", 1)[0].split("<", 1)[0]
    return " ".join(sentence.replace("\u2019", "'").split()), _kit_time(stamp)


def limit_resets(stops):
    """How many resets `stops` (limit_stop) waited for. A stop without a time is taken for one of
    the others with its sentence."""
    resets = 0
    begun = {}  # sentence -> the time of the first stop of its newest event, or None
    for sentence, when in sorted(stops, key=lambda stop: (stop[1] is None, stop[1] or 0)):
        first = begun.get(sentence)
        span = WEEKLY_LIMIT_SAME_RESET_S if "weekly" in sentence else LIMIT_SAME_RESET_S
        if sentence in begun and (when is None or first is None or when - first < span):
            continue
        begun[sentence] = when
        resets += 1
    return resets


def _is_new_reset(stops, text, stamp):
    """Add one usage-limit stop to `stops`; True when it waited for a reset no other did."""
    before = limit_resets(stops)
    stops.append(limit_stop(text, stamp))
    return limit_resets(stops) > before


def is_usage_limit_stop(obj):
    """True for the record a usage limit leaves: an assistant record the harness marks as an API
    error (isApiErrorMessage) whose text opens with the limit sentence. The agent's own prose that
    quotes the sentence carries no mark, and another API error carries another text."""
    if obj.get("type") != "assistant" or obj.get("isApiErrorMessage") is not True:
        return False
    return USAGE_LIMIT_RE.match(result_text(_message_content(obj)).lstrip()) is not None


def _errors_outside_environment(errors):
    """How many of `errors` (category -> count) are the agent's own: every class but
    `environment`, which a stop or a refusal by the harness or a hook fills."""
    return sum(n for category, n in errors.items() if category != "environment")


def _count_shape(shapes, shape):
    shapes[shape] = shapes.get(shape, 0) + 1


def _shapes_in_order(shapes):
    """A shape count as a plain dict in ENVIRONMENT_SHAPES order, the shapes never seen left out and
    the permission denials that name their rule last, by name."""
    named = sorted(set(shapes) - set(ENVIRONMENT_SHAPES))
    return {s: shapes[s] for s in (*ENVIRONMENT_SHAPES, *named) if shapes.get(s)}


def classify_error(origin, is_error, text):
    """Return an error category, 'user-rejected', or None. Classifies by ORIGIN tool.

    Content tools are never errors unless is_error is set. Shell tools may also error via a
    non-zero exit code that OPENS the result body, never one quoted further in. 'user-rejected'
    is USER_REJECTED_SENTENCE at the start of an is_error result and nothing looser, but for a
    closed question dialog, which has a shape; leading
    whitespace (but nothing else) is tolerated at either opening because
    a list-of-blocks result joins an empty first block into a leading newline. 'environment' is
    a result that opens with one of the shapes environment_shape names, read before every
    behavioural rule: a refused sleep put in front of a test run is no test failure.
    """
    if environment_shape(origin, is_error, text):
        return "environment"
    if is_error and text.lstrip().startswith(USER_REJECTED_SENTENCE):
        return "user-rejected"

    low = text.lower()
    is_shell = origin in SHELL_TOOLS
    # The harness writes a failed call's code as the result's first line, "Exit code N", and marks
    # the result is_error, so the code is read at the opening and nowhere else: further in, the
    # words are output (a search of a test file, a digest's error line) and the result is data.
    # Matched anywhere, 111 unmarked results were counted as errors (2026-12-15 retrospective);
    # in the store measured on 2026-12-16 every result that opened so was marked as well.
    nonzero_exit = re.match(r"exit code:?\s*[1-9]", low.lstrip()) is not None
    if not (is_error or (is_shell and nonzero_exit)):
        return None

    if origin in {"Read", "Edit", "Write"} and (
        "does not exist" in low or "no such file" in low
    ):
        return "path-not-found"
    if origin in {"Edit", "Write"} and (
        "modified since" in low or "not been read" in low or "has been modified" in low
    ):
        return "edit-stale-read"
    if is_shell:
        if (
            re.search(r"\b(ruff|basedpyright|mypy|pyright|syntaxerror)\b", low)
            or "compileerror" in low
            or any(signature.search(text) for signature in DOTNET_BUILD_SIGNATURES)
        ):
            return "build-compile"
        if re.search(r"\b(pytest|test session starts|failed|assertionerror)\b", low):
            return "test-failure"
        return "runtime-exit"
    if origin == "Skill":
        return "skill-blocked"
    # Non-shell catch-all. ("other" in ERROR_CATEGORIES is a reserved/forward-compat bucket and is
    # never produced here — tool-error and runtime-exit are the real catch-alls.)
    return "tool-error"


# A hook that blocks a tool call comes back as an error result that starts with the harness's own
# prefix, "PreToolUse:<Tool> hook error: ", and then whatever the hook wrote. It is anchored at
# the start and counted only on an error result: shell output, a log line or a quoted message
# carries the same words mid-text, and a hook that never answered says "did not respond" instead.
# The count sits BESIDE the error categories (the result keeps its category), in the main walk and
# in each helper's. A hook that denies by JSON has come back in two forms: behind this prefix
# (every denial in a consumer project's store, 2026-11, whose hooks deny by JSON), which is
# counted, and as its own reason alone, where nothing else in the record names a hook: the
# harness's denial stamp is shared with don't-ask mode, built-in safety checks and protected paths,
# so that bare form is deliberately not counted. extractor-output-schema.md says so too.
# (Two literals, so that no colon sits right before a backslash: the asset hygiene scan reads
# letter-colon-backslash-letter as a drive path.)
HOOK_DENIAL_RE = re.compile("PreToolUse:" r"\S+ hook error: ")


def is_hook_denial(is_error, text):
    """True for an error result carrying the harness's hook-error prefix at its start."""
    return bool(is_error) and HOOK_DENIAL_RE.match(text.lstrip()) is not None


def _masked_line(text):
    """`text` masked and on one line. Masked before its lines are joined, because some rules stop at the
    end of a line, and a word on the line above would leave an address readable; and once more after it,
    because a secret can stand on the line below its name and its opening quote."""
    return redact(_LINE_BREAK_RE.sub(" ", redact(text)))


def _structured_output_summary(inp):
    """A structured-output call's input: each top-level key with the start of its value, in the
    input's order, RETURN_PREVIEW_CAP characters in all. The values share what the keys leave: one
    shorter than its share is shown whole and passes the rest on, so every key shows however long
    a value before it is. Each value is redacted and put on one line before it is cut, so a cut
    never leaves part of a secret that the redaction would have masked whole."""
    values = {
        str(key): _masked_line(
            v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        )
        for key, v in inp.items()
    }
    left = RETURN_PREVIEW_CAP + len("; ") - sum(len(f"{key}: ; ") for key in values)
    starts = {}
    for n, key in enumerate(sorted(values, key=lambda k: len(values[k]))):
        starts[key] = values[key][: max(0, left // (len(values) - n))]
        left -= len(starts[key])
    return "; ".join(f"{key}: {starts[key]}" for key in values)


def error_excerpt(text):
    """An error for one line of a digest: whole when it is short, else its first ERROR_HEAD and its
    last ERROR_TAIL characters. On one line, because a line of the error that opens with `USER: `
    would read as the person's. Masked before the cut, which could split a key."""
    shown = _masked_line(text).strip()
    if len(shown) <= ERROR_HEAD + ERROR_TAIL:
        return shown
    return shown[:ERROR_HEAD] + ERROR_GAP + shown[-ERROR_TAIL:]


def note_line(block):
    """The digest's line for a thinking block: a note up to NOTE_TEXT_CAP characters with its text,
    masked and on one line, else its length alone. The label is the agent's own, two blanks and a
    bracket as before a tool call, so the corrections sweep never takes a note for the person's
    words."""
    think = block.get("thinking")
    think = think.strip() if isinstance(think, str) else ""
    if not think or len(think) > NOTE_TEXT_CAP:
        return f"  [thinking {len(think)} chars]"
    return f"  [note] {_masked_line(think)}"


def _dialog_summary(inp):
    """A question dialog's input: each question, numbered, with the labels of its options, the
    questions sharing the room as the values of a structured output do."""
    asked = {}
    questions = inp.get("questions")
    for q in questions if isinstance(questions, list) else []:
        if not isinstance(q, dict) or not isinstance(q.get("question"), str):
            continue
        options = q.get("options")
        labels = [
            o["label"]
            for o in (options if isinstance(options, list) else [])
            if isinstance(o, dict) and isinstance(o.get("label"), str)
        ]
        choices = f" ({' / '.join(labels)})" if labels else ""
        asked[len(asked) + 1] = q["question"] + choices
    return _structured_output_summary(asked)


def tool_input_summary(name, inp):
    """One-line, redacted summary of a tool_use input for the readable transcript: 100
    characters, and RETURN_PREVIEW_CAP for what a helper hands back and what a dialog asks."""
    if not isinstance(inp, dict):
        return ""
    cap = 100
    if name in {"Read", "Edit", "Write", "NotebookEdit"}:
        s = inp.get("file_path", "")
    elif name in SHELL_TOOLS:
        s = inp.get("command", "")
    elif name in {"Grep", "Glob"}:
        s = inp.get("pattern", "")
    elif name == "Skill":
        s = inp.get("skill", "")
    elif name == "Task" or name == "Agent":
        s = inp.get("description", "")
    elif name == "TodoWrite":
        s = f"{len(inp.get('todos', []))} todos"
    elif name == "SubagentHandback":
        s, cap = inp.get("message", ""), RETURN_PREVIEW_CAP
    elif name == "StructuredOutput":
        s, cap = _structured_output_summary(inp), RETURN_PREVIEW_CAP
    elif name == ASK_TOOL:
        s, cap = _dialog_summary(inp), RETURN_PREVIEW_CAP
    else:
        s = inp.get("description") or inp.get("prompt") or inp.get("query") or ""
    return _masked_line(str(s))[:cap]


# --- replies cut off (v14) -------------------------------------------------------------------
# When the stream of a reply ends before the reply does, the harness writes a user record of its own
# (isMeta) that opens with CUT_REPLY_OPENING and goes on in one of two wordings, and the model starts
# again. sessions[].cutReplies counts those records and stats.cutReplies totals them. It is
# report-only, counts beside the classes, and holds no text of a reply or a person.
#   * A record is judged by its own type and marks and by the start of its text. The same sentences
#     stand in tool results, notifications, request blobs and prose, and none of those is a cut.
#   * The reply is the last assistant record before the cut on the same thread that a model wrote.
#     The harness writes assistant records of its own, API errors among them, under HARNESS_MODEL,
#     and those are passed over. One reply is taken by one cut. `kept` is what the transcript holds
#     of it, over every record of its message id. It is never the reply's length: what was lost is
#     in no record. A thinking block is often signed and without its text, so nothing readable was
#     kept.
#   * A cause is a usage-limit stop, a sleep of the computer or a refused access on the same thread,
#     before or after the cut. Next to is a distance in time and proves no cause.
CUT_REPLY_OPENING = "Your response above was cut off mid-stream"
SLEEP_SENTENCE = "Your computer went to sleep"
HARNESS_MODEL = "<synthetic>"  # the model Claude Code names in a record it wrote itself
# The harness's error codes for a refused sign-in, organisation, account or cloud credential: the
# list of SDKAssistantMessageError in the Agent SDK reference (code.claude.com).
ACCESS_ERROR_CODES = frozenset(
    (
        "authentication_failed",
        "oauth_org_not_allowed",
        "account_on_hold",
        "cloud_credential_error",
    )
)
# A session that another sign-in began is refused under the general code invalid_request, so its
# text tells it.
SIGN_IN_REFUSAL_RE = re.compile(r"Nothing was sent: [^.]*\bsign-in\b")
CUT_CAUSES = ("usage-limit", "sleep", "access-error")
# The largest distance in seconds between a cut and a cause that counts as next to it. The cut record
# comes late: in one transcript store (334 cuts, 2026-12-25) up to 20 minutes after the last record
# of its reply, two in three of them 15 to 18, and what ended the stream can stand anywhere in
# between. A starting value, not calibrated.
CUT_CAUSE_NEAR_S = 1200
# The blocks of a reply that can be read back, by the name `kept` gives each.
KEPT_KINDS = {"thinking": "thinking", "text": "text", "tool_use": "toolCall"}


def is_cut_reply(obj):
    """True for the harness's record of a reply that was cut off while it was written."""
    if obj.get("type") != "user" or obj.get("isMeta") is not True:
        return False
    text = result_text(_message_content(obj))
    return text.lstrip().startswith(CUT_REPLY_OPENING)


def cut_cause(obj):
    """Which of CUT_CAUSES an API error is, or None. The caller has read the harness's mark of one
    (isApiErrorMessage): prose that quotes a cause carries no mark and never gets here."""
    if is_usage_limit_stop(obj):
        return "usage-limit"
    text = result_text(_message_content(obj)).lstrip()
    if SLEEP_SENTENCE in text:
        return "sleep"
    code = obj.get("error")
    if isinstance(code, str) and code in ACCESS_ERROR_CODES:
        return "access-error"
    return "access-error" if SIGN_IN_REFUSAL_RE.match(text) else None


def _kept_of(block):
    """What one block of a reply keeps, as (kind of KEPT_KINDS, characters), or None when nothing
    of it can be read. A tool call's characters are those of its input as JSON."""
    kind = block.get("type") if isinstance(block, dict) else None
    if kind == "tool_use":
        kept = json.dumps(block.get("input") or {}, ensure_ascii=False)
    else:
        kept = block.get(kind) if kind in ("thinking", "text") else None
    return (KEPT_KINDS[kind], len(kept)) if isinstance(kept, str) and kept else None


class _CutReplies:
    """The cut replies of one thread: `note` takes each record in order, `close` adds the thread's
    figures to a tally (new_cut_tally)."""

    def __init__(self):
        self.cuts = []  # (timestamp, reply or None) per cut
        self.causes = []  # (kind, seconds since the epoch)
        self.sleeps = 0
        self.replies = {}  # message id -> {"model", "kept"}
        self.reply = None  # the last reply, until a cut takes it

    def note(self, obj, copied=False):
        """`copied` marks a record another session counts (leave_copy_out): it is no cut and no
        sleep of this thread, but it can be the reply or the cause beside a cut that is."""
        if is_cut_reply(obj):
            if not copied:
                self.cuts.append((obj.get("timestamp"), self.reply))
            self.reply = None
        elif obj.get("type") != "assistant":
            return
        elif obj.get("isApiErrorMessage") is True:
            kind = cut_cause(obj)
            when = _kit_time(obj.get("timestamp"))
            if kind and when is not None:
                self.causes.append((kind, when))
            if kind == "sleep" and not copied:
                self.sleeps += 1
        else:
            self._note_reply(obj)

    def _note_reply(self, obj):
        message = obj.get("message")
        message = message if isinstance(message, dict) else {}
        model, name = message.get("model"), message.get("id")
        if model == HARNESS_MODEL:
            return
        new = {"model": model if isinstance(model, str) and model else None, "kept": {}}
        named = isinstance(name, str) and name
        self.reply = self.replies.setdefault(name, new) if named else new
        kept = self.reply["kept"]
        for block in _record_blocks(message.get("content")):
            found = _kept_of(block)
            if found:
                kept[found[0]] = kept.get(found[0], 0) + found[1]

    def _nearest(self, when):
        """The cause nearest to `when`, with its distance in whole seconds: below 0 when the cause
        stands before the cut. None when the thread has none, or the cut no time."""
        if when is None or not self.causes:
            return None
        kind, at = min(self.causes, key=lambda cause: abs(cause[1] - when))
        return {"kind": kind, "seconds": round(at - when)}

    def close(self, tally):
        tally["cuts"] += len(self.cuts)
        tally["sleeps"] += self.sleeps
        for stamp, reply in self.cuts:
            when = _kit_time(stamp)
            tally["replies"].append(
                {
                    "time": stamp if when is not None else None,
                    "model": reply["model"] if reply else None,
                    "kept": reply["kept"] if reply else {},
                    "nearestCause": self._nearest(when),
                }
            )


def new_cut_tally():
    """The cut replies of one side of a session, the main thread or its sub-agents."""
    return {"cuts": 0, "sleeps": 0, "replies": []}


def _cut_group(reply):
    """The group of stats.cutReplies' `nextTo` one cut counts in. A cut without a time has no
    distance, so it is not one that stands next to nothing."""
    if reply["time"] is None:
        return "noTime"
    cause = reply["nearestCause"]
    near = cause is not None and abs(cause["seconds"]) <= CUT_CAUSE_NEAR_S
    return cause["kind"] if near else "none"


def _cut_totals(tallies):
    """The totals of stats.cutReplies over `tallies` (new_cut_tally); no cut has no shares."""
    replies = [reply for tally in tallies for reply in tally["replies"]]
    near = dict.fromkeys((*CUT_CAUSES, "none", "noTime"), 0)
    for reply in replies:
        near[_cut_group(reply)] += 1
    cuts = sum(tally["cuts"] for tally in tallies)
    shares = {group: round(n / cuts, 3) for group, n in near.items()} if cuts else None
    return {
        "cuts": cuts,
        "sleeps": sum(tally["sleeps"] for tally in tallies),
        "keptNothing": sum(not reply["kept"] for reply in replies),
        "nextTo": near,
        "shares": shares,
    }


def cut_reply_stats(sessions):
    """stats.cutReplies: the totals of the main threads, of the sub-agents and of all."""
    main = [s["cutReplies"]["main"] for s in sessions]
    sub = [s["cutReplies"]["subAgents"] for s in sessions]
    return {
        "nextToSeconds": CUT_CAUSE_NEAR_S,
        "main": _cut_totals(main),
        "subAgents": _cut_totals(sub),
        "all": _cut_totals([*main, *sub]),
    }


# --- per-session processing ------------------------------------------------------------------
def iter_jsonl(path, left_out=None, unreadable=None):
    """Yield parsed objects from a JSONL file; skip malformed lines without aborting.

    Each event is yielded once. A session that was resumed or compacted can write earlier events
    into its transcript a second time: the repeat has the same top-level `uuid` (and the same
    message, parent and timestamp) as the original but a re-stamped slug and, usually, a shorter
    toolUseResult, so it is not the same line byte for byte, and counted as written every tool call
    in the replayed span counts twice. The key is the `uuid` alone, remembered per call, and the
    FIRST occurrence is the one kept. Other keys fail on measured transcripts: one API message is
    written as several lines that each carry a uuid of their own (a message-id key loses events),
    two real turns can read alike (a text key folds them), and a whole-line key never matches a
    repeat while it folds the state lines that have no uuid. A line whose uuid is absent, empty or
    not a string is always yielded: state lines and the rows of an older transcript carry none.
    When `left_out` is a list, the uuid of each repeat that was left out is appended to it, so that
    the caller can say that it happened. When `unreadable` is a list, the line number (from 1) of
    each non-blank line that is not a JSON object is appended to it in the same way: a line that
    is not JSON, one nested deeper than the parser's recursion limit, and a valid JSON value that
    is not an object (sessions[].kitUsage.notCounted)."""
    seen = set()
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for number, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except (ValueError, json.JSONDecodeError, RecursionError):
                    # RecursionError: a value nested deeper than the parser's limit
                    if unreadable is not None:
                        unreadable.append(number)
                    continue
                if not isinstance(obj, dict):
                    if unreadable is not None:
                        unreadable.append(number)
                    continue  # valid-but-non-object lines (bare strings/numbers)
                uid = obj.get("uuid")
                if isinstance(uid, str) and uid:
                    if uid in seen:
                        if left_out is not None:
                            left_out.append(uid)
                        continue
                    seen.add(uid)
                yield obj
    except OSError as exc:
        print(f"  ! cannot read {path}: {exc}", file=sys.stderr)


def copied_helper_record(obj, sid):
    """True for a record of a helper transcript in the folder of session `sid` that a fork copied
    with the folder of the session it was forked from. Such a copy carries no FORKED_FROM: it still
    names the session that made it in its `sessionId`, where a helper's own record names the session
    whose folder it is in. In a fork of a fork that is an older session than the one it was forked
    from. A record with no `sessionId` is the session's own."""
    owner = obj.get("sessionId")
    return isinstance(owner, str) and owner not in ("", sid)


def helper_origin(obj):
    """fork_origin for a copied helper record (copied_helper_record), which keeps its own ids."""
    uuid = obj.get("uuid")
    return obj["sessionId"], uuid if isinstance(uuid, str) else ""


def fork_origin(obj):
    """The ids (session, record) that a fork's copy names as its origin, each "" when the record
    does not give it as a string."""
    named = obj.get(FORKED_FROM)
    named = named if isinstance(named, dict) else {}
    ids = (named.get("sessionId"), named.get("messageUuid"))
    return tuple(value if isinstance(value, str) else "" for value in ids)


def counted_elsewhere(origin, run):
    """True when another session of the run counts the record a fork copied from `origin`
    (fork_origin): the session it came from is one of `run["ids"]`, or a fork measured before kept
    its own copy (`run["taken"]`). With neither, the copy is all this run has of that work, and
    leaving it out would lose the work without a word. A source that the run's dates or a read
    error leave out still holds: its records miss those dates too, or the run names it unmeasured."""
    return run is not None and (origin[0] in run["ids"] or origin in run["taken"])


def leave_copy_out(origin, run, copied):
    """Count in `copied` ({"left out", "kept", "origins"}) one record a fork copied from `origin`;
    True when the fork leaves it out (counted_elsewhere)."""
    if counted_elsewhere(origin, run):
        copied["left out"] += 1
        return True
    copied["kept"] += 1
    if all(origin):
        copied["origins"].add(origin)
    return False


def process_session(
    jsonl_path, sessions_dir, replays=None, rules=None, copies=None, run=None
):
    """Walk one main-session transcript and the transcripts of its helpers.

    `replays`, when given, is a dict that receives {session id: number of repeated events left out}
    for a session that had any (see iter_jsonl; a helper's repeats count for the session that ran
    it). The caller reports the number: it is not part of the returned session. `run`, when given, is
    {"ids": the ids of the run's sessions, "taken": the origins of the copies that forks already in
    the run kept, "places": the folders the run's project lies in (run_places), none when it could
    not be measured}: a record a fork copied is left out when another session counts it
    (counted_elsewhere); with none, every copy is kept; and the home reads of a session started
    above that project are measured against it (_home_root). `copies`, when given, receives
    {session id: {"left out": number, "kept": number, "origins": those of the kept ones}} for a
    fork, its helpers' transcripts included. `rules` is the
    run's rule-action file (load_rule_actions), which sessions[].knowledgeUse.ruleActions counts
    against; with none, the rule actions say that no file was given."""
    sid = jsonl_path.stem
    sess = {
        "sessionId": sid,
        "title": None,
        "gitBranch": None,
        "startTime": None,
        "endTime": None,
        "counts": {
            "userMsgs": 0,
            "assistantMsgs": 0,
            "toolUse": 0,
            "toolResult": 0,
            "thinking": 0,
        },
        "transcriptBytes": 0,
        "transcriptOmittedBytes": 0,
        "toolsUsed": defaultdict(int),
        "errorsByCategory": defaultdict(int),
        "behavior": {
            "reReads": [],
            "repeatedCommands": [],
            "buildTestLoops": [],
            "staleReadEdits": 0,
        },
        "skillInvocations": [],
        "askUserQuestions": [],
        "subAgents": {
            "count": 0,
            "bytes": 0,
            "msgs": 0,
            "agents": [],
            "errorsByCategory": {},
            "agentsWithErrors": 0,
            "errorSamples": {},
            "transcriptsEmitted": 0,
            "errorAgentsNotEmitted": 0,
            "highSignal": [],
            "environmentShapes": {},  # v5: environment shape -> count, over the helpers
            "workflowAgents": 0,  # v5: of `count`, the helpers a Workflow run started
            "hookDenials": 0,  # v6: every hook-blocked helper result, beside errorsByCategory
            "skillInvocations": [],  # v6: the helpers' Skill-tool loads, the main list's shape
        },
        "transcriptPath": None,
        "backtrackingMarkers": 0,
        "slashCommands": [],
        "models": defaultdict(int),
        "compactions": 0,
        "userRejected": 0,  # every user-rejected result; `user_rejected` below is a capped sample
        "hookDenials": 0,  # every hook-blocked result; `hook_denials` below is a capped sample
        "environmentShapes": {},  # v5: environment shape -> count; the category holds the total
        "cutReplies": {"main": new_cut_tally(), "subAgents": new_cut_tally()},  # v14
    }
    # cross-session error samples collected by the caller; here we collect locally then return
    local_errors = defaultdict(list)  # category -> [redacted sample]
    user_rejected = []  # [redacted sample], capped at SAMPLES_PER_CATEGORY — NOT the count
    hook_denials = []  # [redacted sample], capped at SAMPLES_PER_CATEGORY — NOT the count

    id_to_tool = {}
    skill_ids = {}  # tool_use_id -> skill name
    reads = defaultdict(int)
    cmds = defaultdict(int)
    transcript = []
    transcript_bytes = 0
    cap = digest_cap(run)
    truncated = False
    omitted = [0, 0]  # lines and bytes the cap left out, for the marker and transcriptOmittedBytes
    marker_at = []  # where the cut's marker sits, rewritten with the counts once they are known
    operator_tail = []  # operator turns the byte cap cut off: kept outside it, in a section
    left_out = []  # uuids of the repeated events iter_jsonl dropped, here and in the helpers
    uses, sub_uses = new_use_tally(), new_use_tally()  # v7: knowledgeUse tallies
    stops, sub_stops = [], []  # usage-limit stops (limit_stop), here and in the helpers

    def emit(line, operator=False):
        """Add a line to the capped transcript; False when the cap kept it out. An operator turn
        the cap keeps out goes to the section, so it is not counted as left out."""
        nonlocal transcript_bytes, truncated
        line = _lf(line)
        b = len(line.encode("utf-8", "replace")) + 1
        if not truncated and transcript_bytes + b > cap:
            marker_at.append(len(transcript))
            transcript.append(f"\n[...transcript truncated at {cap // 1024} KB...]")
            truncated = True
        if truncated:
            if not operator:
                omitted[0] += line.count("\n") + 1
                omitted[1] += b
            return False
        transcript.append(line)
        transcript_bytes += b
        return True

    def emit_operator(text):
        """An operator turn goes where it happened; one the cap has already cut off is kept in
        `operator_tail` instead, so the byte cap never costs the operator's own words."""
        line = f"USER: {text[:PER_MESSAGE_TEXT_CAP]}"
        if not emit(line, operator=True):
            operator_tail.append(_lf(line))

    cut_replies = _CutReplies()
    copied = {"left out": 0, "kept": 0, "origins": set()}
    for obj in iter_jsonl(jsonl_path, left_out):
        note_cwd(uses, obj)  # a copied record too: the first folder is the one the session began in
        if obj.get(FORKED_FROM) is not None and leave_copy_out(
            fork_origin(obj), run, copied
        ):
            # The fork's own result may answer a call it copied: a question that was open.
            if obj.get("type") == "assistant":
                _learn_tool_names(obj, id_to_tool)
            cut_replies.note(obj, copied=True)
            continue
        cut_replies.note(obj)
        otype = obj.get("type")
        ts = obj.get("timestamp")
        if ts:
            if not sess["startTime"] or ts < sess["startTime"]:
                sess["startTime"] = ts
            if not sess["endTime"] or ts > sess["endTime"]:
                sess["endTime"] = ts
        if obj.get("gitBranch") and not sess["gitBranch"]:
            sess["gitBranch"] = redact(obj["gitBranch"])
        if otype == "ai-title":
            title = obj.get("aiTitle")
            sess["title"] = redact(title) if title else title
            continue
        if otype == "system" and obj.get("subtype") == "compact_boundary":
            # context compaction event ({"type":"system","subtype":"compact_boundary",
            # "compactMetadata":…}) — a friction signal (v4)
            sess["compactions"] += 1
            emit("  [context compacted]")
            continue

        msg = obj.get("message") or {}
        content = msg.get("content")

        if otype == "assistant":
            if not isinstance(content, list):
                continue
            sess["counts"]["assistantMsgs"] += 1
            if isinstance(msg.get("model"), str) and msg["model"]:
                sess["models"][msg["model"]] += 1
            if is_usage_limit_stop(obj) and _is_new_reset(
                stops, result_text(content), ts
            ):
                sess["errorsByCategory"]["environment"] += 1
                _count_shape(sess["environmentShapes"], "usage-limit")
                if len(local_errors["environment"]) < SAMPLES_PER_CATEGORY:
                    local_errors["environment"].append(
                        f"[{sid[:8]}/{API_ERROR_SOURCE}] {redact(result_text(content))[:160]}"
                    )
            for b in content:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "text" and b.get("text", "").strip():
                    emit(
                        f"ASSISTANT: {redact(b['text'].strip())[:PER_MESSAGE_TEXT_CAP]}"
                    )
                elif bt == "thinking":
                    think = b.get("thinking", "") or ""
                    sess["counts"]["thinking"] += 1
                    sess["backtrackingMarkers"] += len(
                        re.findall(
                            r"\b(wait|actually|let me reconsider|on second thought)\b",
                            think,
                            re.I,
                        )
                    )
                    emit(note_line(b))
                elif bt == "tool_use":
                    name = b.get("name", "?")
                    sess["counts"]["toolUse"] += 1
                    sess["toolsUsed"][name] += 1
                    tid = b.get("id")
                    if tid and name:
                        id_to_tool[tid] = name
                    inp = b.get("input") or {}
                    tally_tool_use(uses, name, inp, obj)
                    if name == "Read" and inp.get("file_path"):
                        reads[inp["file_path"]] += 1
                    elif name in SHELL_TOOLS and inp.get("command"):
                        cmds[inp["command"].strip()] += 1
                    elif name == "Skill" and tid:
                        skill_ids[tid] = inp.get("skill", "?")
                    elif name == "AskUserQuestion":
                        for q in inp.get("questions") or []:
                            if isinstance(q, dict) and q.get("question"):
                                sess["askUserQuestions"].append(
                                    redact(q["question"])[:300]
                                )
                    emit(f"  [{name}] {tool_input_summary(name, inp)}")
            continue

        if otype == "user":
            # user entries carry EITHER real user text OR tool_result blocks (or both).
            blocks = (
                content
                if isinstance(content, list)
                else (
                    [{"type": "text", "text": content}]
                    if isinstance(content, str)
                    else []
                )
            )
            operator = operator_turn_text(obj, id_to_tool)
            had_user_text = False
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "text" and is_real_user_text(b.get("text", "")):
                    cleaned = clean_user_text(b["text"])
                    if cleaned:
                        had_user_text = True
                        if not operator:  # not shown to be the person's: a skill's text, say
                            emit(f"HOST: {redact(cleaned)[:PER_MESSAGE_TEXT_CAP]}")
                elif bt == "text":
                    # v4: user-typed slash invocations surface as <command-name>
                    # pseudo-user messages (filtered from user text; still not a userMsg).
                    cm = COMMAND_NAME_RE.search(b.get("text", ""))
                    if cm and len(sess["slashCommands"]) < SLASH_COMMANDS_CAP:
                        am = COMMAND_ARGS_RE.search(b.get("text", ""))
                        args = redact(am.group(1).strip())[:200] if am else ""
                        # v5: who typed it, by the stamps an operator turn is judged by
                        by = "operator" if _sent_by_operator(obj) else "harness"
                        sess["slashCommands"].append(
                            {"command": cm.group(1), "args": args, "by": by}
                        )
                        emit(f"  [slash] /{cm.group(1)} {args}".rstrip())
                elif bt == "tool_result":
                    sess["counts"]["toolResult"] += 1
                    origin = id_to_tool.get(b.get("tool_use_id"), "<unknown>")
                    is_err = b.get("is_error") is True
                    txt = result_text(b.get("content"))
                    cat = classify_error(origin, is_err, txt)
                    if is_hook_denial(is_err, txt):
                        sess["hookDenials"] += 1
                        if len(hook_denials) < SAMPLES_PER_CATEGORY:
                            hook_denials.append(
                                f"[{sid[:8]}/{origin}] {redact(txt)[:160]}"
                            )
                    if cat == "user-rejected":
                        sess["userRejected"] += 1
                        if len(user_rejected) < SAMPLES_PER_CATEGORY:
                            user_rejected.append(
                                f"[{sid[:8]}/{origin}] {redact(txt)[:160]}"
                            )
                    shape = environment_shape(origin, is_err, txt)
                    # The digest's line below still says it was an error; only the count is one.
                    again = shape == "usage-limit" and not _is_new_reset(stops, txt, ts)
                    if cat and cat != "user-rejected" and not again:
                        sess["errorsByCategory"][cat] += 1
                        if shape:
                            _count_shape(sess["environmentShapes"], shape)
                        if len(local_errors[cat]) < SAMPLES_PER_CATEGORY:
                            local_errors[cat].append(
                                f"[{sid[:8]}/{origin}] {redact(txt)[:160]}"
                            )
                        if cat == "edit-stale-read":
                            sess["behavior"]["staleReadEdits"] += 1
                    # blocked skill: a Skill result with is_error
                    if b.get("tool_use_id") in skill_ids:
                        sess["skillInvocations"].append(
                            {"skill": skill_ids[b["tool_use_id"]], "blocked": is_err}
                        )
                    status = "ok" if not cat else f"ERROR({cat}): {error_excerpt(txt)}"
                    emit(f"    -> {status}")
            if operator:
                emit_operator(operator)
            if had_user_text:
                sess["counts"]["userMsgs"] += 1
            continue

        if otype == "attachment":
            # a message the operator typed while the model was working: not a user record, so
            # not a userMsg either, but the operator's words all the same
            operator = operator_turn_text(obj, id_to_tool)
            if operator:
                emit_operator(operator)
            continue
        # other entry types (last-prompt, queue-operation, file-history-snapshot, mode) are
        # intentionally ignored for behavioral analysis.

    cut_replies.close(sess["cutReplies"]["main"])

    # behavioral aggregates
    sess["behavior"]["reReads"] = [
        {"file": redact(f), "count": n}
        for f, n in sorted(reads.items(), key=lambda x: -x[1])
        if n >= RE_READ_THRESHOLD
    ]
    rep = [
        {"cmd": redact(c)[:120], "count": n}
        for c, n in sorted(cmds.items(), key=lambda x: -x[1])
        if n >= REPEAT_CMD_THRESHOLD
    ]
    sess["behavior"]["repeatedCommands"] = rep
    sess["behavior"]["buildTestLoops"] = [
        r for r in rep if TEST_BUILD_RE.search(r["cmd"])
    ]

    # sub-agents (nested per parent session): aggregate metrics + an error taxonomy, and emit
    # redacted transcripts for the high-signal ones so they can be deep-dived without raw .jsonl.
    is_fork = copied["left out"] + copied["kept"] > 0  # by its main transcript alone
    fork = {"sid": sid, "run": run, "copied": copied}
    walk_subagents(
        jsonl_path.parent / sid, sess, sessions_dir, left_out, sub_uses, fork, sub_stops
    )
    if run is not None:
        run.setdefault("stops", {})[sid] = {"main": stops, "subAgents": sub_stops}
    places = () if run is None else run["places"]
    sess["knowledgeUse"] = knowledge_use(uses, sub_uses, rules, places)
    try:  # v10: a pass of its own, which never costs the session the keys above
        sess["kitUsage"] = kit_usage_for_session(jsonl_path)
    except Exception as exc:  # the class only: the message may hold a path or a name
        print(
            f"  ! kitUsage not measured for {sid[:8]}: {type(exc).__name__}",
            file=sys.stderr,
        )
    if replays is not None and left_out:
        replays[sid] = len(left_out)
    if copies is not None and copied["left out"] + copied["kept"]:
        copies[sid] = copied

    # finalize types
    sess["toolsUsed"] = dict(sess["toolsUsed"])
    sess["errorsByCategory"] = dict(sess["errorsByCategory"])
    sess["models"] = dict(sess["models"])
    sess["environmentShapes"] = _shapes_in_order(sess["environmentShapes"])

    # write per-session transcript
    sess["transcriptOmittedBytes"] = omitted[1]
    if marker_at:
        note = "; the operator's turns among them follow at the end" if operator_tail else ""
        transcript[marker_at[0]] = (
            f"\n[...transcript truncated at {cap // 1024} KB: {omitted[0]} lines after it "
            f"({omitted[1] // 1024} KB) are left out{note}...]"
        )
    # A fork is measured by its own records. One that holds no user record of its own still counts
    # when anything else in it is its own: a message typed while the model worked is an attachment.
    if sess["counts"]["userMsgs"] > 0 or (is_fork and transcript):
        header = f"# Session {sid}\nTitle: {redact(sess['title'] or '(none)')}\nBranch: {sess['gitBranch']}\n{sess['startTime']} -> {sess['endTime']}\n\n"
        body = header + "\n".join(transcript)
        if operator_tail:
            # The rule line ends the USER block before it for the corrections sweep, which would
            # otherwise absorb the section's title line into that candidate. A blank line precedes
            # the rule so the section reads apart from the truncation marker above it.
            body += (
                "\n\n"
                + OPERATOR_SECTION_RULE.format(n=len(operator_tail))
                + "\n"
                + "\n".join(operator_tail)
            )
        body = _lf(body)
        out = sessions_dir / f"{sid}.md"
        _write_lf(out, body)
        sess["transcriptPath"] = str(out.resolve())
        sess["transcriptBytes"] = len(body.encode("utf-8", "replace"))

    return sess, local_errors, user_rejected, hook_denials


def render_subagent(
    jf,
    left_out=None,
    shapes=None,
    hooks=None,
    skills=None,
    uses=None,
    fork=None,
    cuts=None,
    stops=None,
):
    """Parse one sub-agent transcript .jsonl → (redacted_text, msgs, errorsByCategory, samples).

    Mirrors process_session's message walk but lighter: no behavior metrics, just the readable
    redacted narrative + an error taxonomy (same classify_error, by ORIGIN tool, and a usage-limit
    stop counted as `environment` as the main walk counts it). `samples` is a list of (category,
    redacted_sample) tuples. Errors inside sub-agents were previously invisible.
    `left_out` is the list iter_jsonl appends the uuid of each repeated event to. `shapes`, when
    given, is a dict that receives {environment shape: count} for this transcript. `hooks`, when
    given, is a dict that receives {"hookDenials": count}, counted as the main walk counts the
    session's (is_hook_denial), beside the categories: a denial keeps its category in `errs`.
    `skills`, when given, is a list that receives one {"skill", "blocked"} per Skill-tool load,
    as the main walk fills the session's skillInvocations.
    `uses`, when given, is a tally (new_use_tally) that receives every tool call, as the main
    walk fills its own. `fork`, when given, is {"sid", "run", "copied"}: a record a fork
    copied here (copied_helper_record for the session `sid`) is counted in `copied` and left out
    or kept by the rule of the main walk (leave_copy_out, with process_session's `run`).
    `cuts`, when given, is a tally (new_cut_tally) that receives this thread's cut replies.
    `stops`, when given, is a list that receives each usage-limit stop (limit_stop); `errs` and
    `shapes` count this transcript's once for each reset.
    """
    id_to_tool = {}
    skill_ids = {}  # tool_use_id -> skill name
    lines = []
    nbytes = 0
    cap = digest_cap(fork["run"] if fork else None)
    truncated = False
    msgs = 0
    errs = defaultdict(int)
    samples = []
    own_stops = []

    def emit(line):
        nonlocal nbytes, truncated
        if truncated:
            return
        line = _lf(line)
        b = len(line.encode("utf-8", "replace")) + 1
        if nbytes + b > cap:
            lines.append(f"\n[...sub-agent transcript truncated at {cap // 1024} KB...]")
            truncated = True
            return
        lines.append(line)
        nbytes += b

    cut_replies = _CutReplies()
    for obj in iter_jsonl(jf, left_out):
        otype = obj.get("type")
        if (
            fork is not None
            and copied_helper_record(obj, fork["sid"])
            and leave_copy_out(helper_origin(obj), fork["run"], fork["copied"])
        ):
            # The helper's own result may answer a call it copied, as on the main thread.
            if otype == "assistant":
                _learn_tool_names(obj, id_to_tool)
            cut_replies.note(obj, copied=True)
            continue
        cut_replies.note(obj)
        if otype in ("user", "assistant"):
            msgs += 1
        content = (obj.get("message") or {}).get("content")
        if otype == "assistant":
            if not isinstance(content, list):
                continue
            if is_usage_limit_stop(obj) and _is_new_reset(
                own_stops, result_text(content), obj.get("timestamp")
            ):
                errs["environment"] += 1
                if shapes is not None:
                    _count_shape(shapes, "usage-limit")
                if len(samples) < SAMPLES_PER_CATEGORY * 2:
                    samples.append(
                        (
                            "environment",
                            f"{API_ERROR_SOURCE}: {redact(result_text(content))[:140]}",
                        )
                    )
            for b in content:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "text" and b.get("text", "").strip():
                    emit(
                        f"ASSISTANT: {redact(b['text'].strip())[:PER_MESSAGE_TEXT_CAP]}"
                    )
                elif bt == "thinking":
                    emit(note_line(b))
                elif bt == "tool_use":
                    name = b.get("name", "?")
                    tid = b.get("id")
                    if tid and name:
                        id_to_tool[tid] = name
                    inp = b.get("input") or {}
                    if uses is not None:
                        tally_tool_use(uses, name, inp, obj)
                    if name == "Skill" and tid and isinstance(inp, dict):
                        skill_ids[tid] = inp.get("skill", "?")
                    emit(f"  [{name}] {tool_input_summary(name, inp)}")
        elif otype == "user":
            blocks = (
                content
                if isinstance(content, list)
                else (
                    [{"type": "text", "text": content}]
                    if isinstance(content, str)
                    else []
                )
            )
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "text" and is_real_user_text(b.get("text", "")):
                    cleaned = clean_user_text(b["text"])
                    if cleaned:
                        emit(f"USER: {redact(cleaned)[:PER_MESSAGE_TEXT_CAP]}")
                elif bt == "tool_result":
                    origin = id_to_tool.get(b.get("tool_use_id"), "<unknown>")
                    is_err = b.get("is_error") is True
                    txt = result_text(b.get("content"))
                    if hooks is not None and is_hook_denial(is_err, txt):
                        _count_shape(hooks, "hookDenials")
                    cat = classify_error(origin, is_err, txt)
                    shape = environment_shape(origin, is_err, txt)
                    again = shape == "usage-limit" and not _is_new_reset(
                        own_stops, txt, obj.get("timestamp")
                    )
                    if cat and cat != "user-rejected" and not again:
                        errs[cat] += 1
                        if shape and shapes is not None:
                            _count_shape(shapes, shape)
                        if len(samples) < SAMPLES_PER_CATEGORY * 2:
                            samples.append((cat, f"{origin}: {redact(txt)[:140]}"))
                    if skills is not None and b.get("tool_use_id") in skill_ids:
                        skills.append(
                            {"skill": skill_ids[b["tool_use_id"]], "blocked": is_err}
                        )
                    status = "ok" if not cat else f"ERROR({cat}): {error_excerpt(txt)}"
                    emit(f"    -> {status}")
    if cuts is not None:
        cut_replies.close(cuts)
    if stops is not None:
        stops.extend(own_stops)
    return "\n".join(lines), msgs, dict(errs), samples


def walk_subagents(
    session_dir, sess, sessions_dir, left_out=None, uses=None, fork=None, stops=None
):
    """Aggregate nested sub-agent transcripts (<id>/subagents/agent-*.jsonl and
    .../workflows/wf_*/agent-*.jsonl: see SUBAGENT_GLOB), build a per-session sub-agent error
    taxonomy, and emit redacted transcripts for the HIGH-SIGNAL ones (any error, or the largest
    few) so they can be deep-dived without ever reading raw .jsonl. A workflow run's journal.jsonl
    is an event log, not a transcript, and is not counted. Uses agent-*.meta.json sidecars for
    type/goal (an agent without one is typed "?"). Mutates `sess`. `left_out` collects the repeated
    events the transcripts held (see iter_jsonl)."""
    # `uses`, when given, is the tally every helper's tool calls go to, summed per session (see
    # render_subagent): sessions[].knowledgeUse is counted from it. `fork` is render_subagent's too.
    sub_root = session_dir / "subagents"
    if not sub_root.is_dir():
        return
    sid8 = sess["sessionId"][:8]
    parsed = []
    shapes = {}  # environment shape -> count, over every helper of the session
    hooks = {}  # {"hookDenials": count}, over every helper of the session
    # the session's list of the helpers' Skill-tool loads, filled by every helper in turn
    skills = sess["subAgents"]["skillInvocations"]
    cuts = sess["cutReplies"]["subAgents"]  # filled by every helper in turn too
    stops = [] if stops is None else stops  # and the usage-limit stops of every helper
    for jf in sorted(sub_root.rglob(SUBAGENT_GLOB)):
        left = fork["copied"]["left out"] if fork else 0
        text, msgs, errs, samples = render_subagent(
            jf, left_out, shapes, hooks, skills, uses, fork, cuts, stops
        )
        if not msgs and fork and fork["copied"]["left out"] > left:
            continue  # copies and no message of its own: the helper is the source session's
        sess["subAgents"]["count"] += 1
        if jf.relative_to(sub_root).parts[0] == SUBAGENT_WORKFLOWS_DIR:
            sess["subAgents"]["workflowAgents"] += 1
        size = 0
        with contextlib.suppress(OSError):
            size = jf.stat().st_size
        sess["subAgents"]["bytes"] += size
        meta = jf.with_suffix(".meta.json")  # agent-X.jsonl -> agent-X.meta.json
        atype, goal = None, None
        if meta.is_file():  # sidecar is authoritative for agentType + description
            with contextlib.suppress(OSError, ValueError):
                m = json.loads(meta.read_text(encoding="utf-8", errors="replace"))
                atype = m.get("agentType")
                goal = m.get("description")
        sess["subAgents"]["msgs"] += msgs
        if len(sess["subAgents"]["agents"]) < 30:
            sess["subAgents"]["agents"].append(
                {"type": atype or "?", "goal": redact(goal or "?")[:120]}
            )
        parsed.append(
            {
                "rel": str(jf.relative_to(sub_root)),
                "type": atype or "?",
                "goal": redact(goal or "?")[:120],
                "bytes": size,
                "msgs": msgs,
                "errs": errs,
                "samples": samples,
                "text": text,
            }
        )

    # roll up the session-level sub-agent error taxonomy
    agg_errs = defaultdict(int)
    sample_by_cat = defaultdict(list)
    agents_with_errors = 0
    for p in parsed:
        if p["errs"]:
            agents_with_errors += 1
            for c, n in p["errs"].items():
                agg_errs[c] += n
            for c, txt in p["samples"]:
                if len(sample_by_cat[c]) < SAMPLES_PER_CATEGORY:
                    sample_by_cat[c].append(f"[{sid8}/sub] {txt}")
    # Each helper shows its own stop; a wave that one limit ended is one event of the session.
    repeats = shapes.get("usage-limit", 0) - limit_resets(stops)
    if repeats:
        shapes["usage-limit"] -= repeats
        agg_errs["environment"] -= repeats
    sess["subAgents"]["errorsByCategory"] = dict(agg_errs)
    sess["subAgents"]["agentsWithErrors"] = agents_with_errors
    sess["subAgents"]["errorSamples"] = dict(sample_by_cat)
    sess["subAgents"]["environmentShapes"] = _shapes_in_order(shapes)
    # Beside the categories, never in `errs`: a key there would make a helper error-bearing and
    # move agentsWithErrors, the emission order, errorAgentsNotEmitted and errorCount.
    sess["subAgents"]["hookDenials"] = hooks.get("hookDenials", 0)

    # select high-signal transcripts to emit: every error-bearing agent + the top-N by bytes,
    # de-duplicated and capped (bounded so a huge fan-out can't explode the output). An agent
    # with an error outside `environment` goes before one whose only errors are stops and
    # refusals, which are no measure of the agent: a wave the usage limit ended would fill the
    # cap with the agents it stopped, in path order, and leave out the one that failed.
    top_bytes = sorted(parsed, key=lambda p: -p["bytes"])[:SUBAGENT_TOP_BYTES_EMIT]
    own = [p for p in parsed if _errors_outside_environment(p["errs"])]
    stopped = [
        p for p in parsed if p["errs"] and not _errors_outside_environment(p["errs"])
    ]
    candidates = own + stopped + [p for p in top_bytes if not p["errs"]]
    seen, ordered = set(), []
    for p in candidates:
        if p["rel"] in seen:
            continue
        seen.add(p["rel"])
        ordered.append(p)
    ordered = ordered[:MAX_SUBAGENT_EMIT_PER_SESSION]
    # v4: error-bearing agents beyond the emission cap are taxonomy-only; record how many,
    # so "scanned via taxonomy only" is reportable (not derivable from agentsWithErrors −
    # transcriptsEmitted, since emitted also includes top-by-bytes non-error agents).
    emitted_rels = {p["rel"] for p in ordered}
    sess["subAgents"]["errorAgentsNotEmitted"] = sum(
        1 for p in parsed if p["errs"] and p["rel"] not in emitted_rels
    )
    if ordered:
        sub_dir = sessions_dir / "sub" / sess["sessionId"]
        sub_dir.mkdir(parents=True, exist_ok=True)
        for p in ordered:
            safe = (
                re.sub(r"\.jsonl$", "", p["rel"]).replace("\\", "__").replace("/", "__")
                + ".md"
            )
            # `bytes` is the RAW source transcript size; what lands on disk here is a
            # redacted, size-capped digest — routinely ~2% of it. Both numbers are stated
            # explicitly because the old header showed only the raw one under the bare label
            # "bytes", and 4 of 6 analysts in the 2026-08-01 retro budgeted their reads for a
            # 400-700 KB file that was actually 10-13 KB.
            body_bytes = len(p["text"].encode("utf-8", "replace"))
            header = (
                f"# Sub-agent {redact(safe)} (parent {sid8})\n"
                f"Type: {p['type']}\nGoal: {p['goal']}\n"
                f"raw source bytes: {p['bytes']}  |  THIS FILE (redacted digest): ~{body_bytes}"
                f"  msgs: {p['msgs']}  errors: {p['errs'] or 'none'}\n\n"
            )
            outp = sub_dir / safe
            _write_digest(outp, header + p["text"])
            sess["subAgents"]["highSignal"].append(
                {
                    "file": safe,
                    "type": p["type"],
                    "goal": p["goal"],
                    "bytes": p["bytes"],
                    "emittedBytes": outp.stat().st_size,
                    "msgs": p["msgs"],
                    "errorsByCategory": p["errs"],
                    "transcriptPath": str(outp.resolve()),
                }
            )
    sess["subAgents"]["transcriptsEmitted"] = len(sess["subAgents"]["highSignal"])


# --- knowledge use (v7): reads of the kit's homes ---------------------------------------------
# A lesson promoted to a module README, a skill or a rule file is used only when a session reads
# it. sessions[].knowledgeUse.homeReads counts those reads per session, on the main thread and in
# the sub-agents apart, beside the tool calls they were counted over. It is report-only: the
# counts sit beside the classes, as the comment above ERROR_CATEGORIES asks of a new measure, so
# no class, exit code or digest gate moves. Every count is a floor, and extractor-output-schema.md
# says where each one stops.
#   * The project root is the first `cwd` the main transcript records, or the project of the run
#     (run_places) when that lies below it: a session started in a folder that holds several
#     projects is measured against the one the run is for (_home_root). A Read is a home read when
#     it names a README.md inside the root (not the root's own), a SKILL.md or a file under a
#     skill's references/ inside the root or under the plugin cache (~/.claude/plugins), or a file
#     under .claude/rules/ inside the root. A file of those shapes anywhere else counts apart, as
#     outsideRoot.
#   * A shell read verb (SHELL_READ_VERBS, by shell in _SHELL_VERBS) that names a home counts
#     apart again, in shellReads. The verb counts only as the first word of a simple command,
#     which quoted text never is (_shell_commands), and a relative path is placed where the
#     command stands when the read runs: the record's cwd, then each move before it in the same
#     command (SHELL_MOVE_VERBS) that still holds there, because a move in a Bash subshell, in a
#     command of a pipeline or in a list sent to the background ends with it (_shell_places).
#     After a move whose target is not plain text the place is not known, and a relative path
#     read from there is not counted.
#   * skillFiles names the skills: each read of a SKILL.md by a Read, a shell read or a
#     `git show <revision>:<path>`, wherever the file lies, under the name of the folder that
#     holds it (_skill_file). A skill followed from its file is loaded by no Skill call, so
#     nothing else in the aggregate names it.
#   * flowDocs counts the reads of a page under docs/flows/ inside the root, by a Read or a shell
#     read, beside the commands that run the check of those pages (FLOW_CHECK): a page that is
#     checked at each change and read by nobody helps nobody.
#   * Every path is placed from its own text (_path_key): the root, a record's cwd, a path read
#     and a move's target alike. `$`, `%` and a backtick are legal in a folder's name, so text a
#     transcript records is placed as written; a word of a shell command that holds one is not
#     placed (_SHELL_UNKNOWN_RE), because the shell may put something else in its place. The one
#     thing asked of the machine that runs the extractor is its home directory (_host_home),
#     which `~` and the plugin cache are read from, so the same transcript counts the same on
#     Linux, macOS and Windows under the same home.
KNOWLEDGE_COUNTED = "counted"
KNOWLEDGE_NOT_COUNTED = "not-counted"
HOME_KINDS = ("readme", "skill", "rule")
FLOW_CHECK = "validate_flow_map.py"
NO_PROJECT_ROOT = "no project root"
NOT_COUNTABLE = "could not be counted"
# A placed path holds at most this many parts: no folder a session works in nests that deep, and
# the bound keeps a command that moves thousands of times from growing its place without end.
PATH_PARTS_CAP = 128
# The read verbs of a shell read. `sed` reads only with -n (SED_QUIET_RE); the others read what
# they name.
SHELL_READ_VERBS = frozenset(
    ("cat", "head", "tail", "sed", "less", "more", "get-content", "type")
)
SED_QUIET_RE = re.compile(r"-[A-Za-z]*n[A-Za-z]*|--quiet|--silent")
# The verbs that move a shell's working directory, the two of them that remember where they
# started, and the two that go back there.
SHELL_MOVE_VERBS = frozenset(("cd", "chdir", "pushd", "set-location", "push-location"))
SHELL_PUSH_VERBS = frozenset(("pushd", "push-location"))
SHELL_RETURN_VERBS = frozenset(("popd", "pop-location"))
# What each shell runs of them, as (read verbs, move verbs, return verbs). The cmdlets are
# PowerShell's alone, with their short names `gc` (Get-Content) and `sl` (Set-Location), and so
# is `type` as a read: in Bash `type` says what a name is and reads no file.
POWERSHELL_ONLY_VERBS = frozenset(
    ("get-content", "type", "set-location", "push-location", "pop-location")
)
_SHELL_VERBS = {
    "Bash": (
        SHELL_READ_VERBS - POWERSHELL_ONLY_VERBS,
        SHELL_MOVE_VERBS - POWERSHELL_ONLY_VERBS,
        SHELL_RETURN_VERBS - POWERSHELL_ONLY_VERBS,
    ),
    "PowerShell": (
        SHELL_READ_VERBS | {"gc"},
        SHELL_MOVE_VERBS | {"sl"},
        SHELL_RETURN_VERBS,
    ),
}
# Get-Content under each of its names in PowerShell. One that a pipe feeds reads none of the paths
# it names: with nothing piped in it never runs, and what is piped in (text, a number, a file or
# folder, a location) fails to bind. The lines of another Get-Content carry properties that do
# bind, so a read after one is missed: a floor.
POWERSHELL_GET_CONTENT = frozenset(("get-content", "gc", "cat", "type"))
# Bash's reserved words that stand before a command: the word after one is that command's verb.
SHELL_LEAD_WORDS = frozenset(
    ("if", "then", "else", "elif", "while", "until", "do", "{", "!", "time")
)
# Bash's reserved words that open a compound command, each with the word that closes it, and the
# ones inside it after which a new list of commands starts. A compound command is one command of
# a pipeline, so the walk has to know it from its first word to its last.
SHELL_COMPOUND_WORDS = {
    "if": "fi",
    "while": "done",
    "until": "done",
    "for": "done",
    "select": "done",
    "case": "esac",
    "{": "}",
}
SHELL_BRANCH_WORDS = frozenset(("then", "else", "elif", "do"))
# Bash's two words that run the command named after them, a move included (`command -v` and
# `command -V` only say what the name is), and an assignment, which Bash steps over the same way.
SHELL_RUN_WORDS = frozenset(("builtin", "command"))
_SHELL_ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")
# A command that holds no read verb of its shell as a word holds no shell read, and is not split
# at all.
_SHELL_READ_HINT_RE = {
    shell: re.compile(
        r"(?i)\b(?:" + "|".join(sorted(re.escape(verb) for verb in verbs[0])) + r")\b"
    )
    for shell, verbs in _SHELL_VERBS.items()
}
# What _shell_commands reads of each shell. A run of plain text ends at white space, a quote, the
# shell's escape character (a backslash in Bash, a backtick in PowerShell), `$`, a separator, a
# redirect or `#`; in Bash also at a backtick (a command substitution), in PowerShell also at `@`
# (a here-string) and at a brace (a script block). Inside double quotes it ends at the closing
# quote, the escape character and `$`, and in Bash at a backtick.
_SHELL_PLAIN_RE = {
    "Bash": re.compile(r"""[^\s'"\\$`;&|()<>#]+"""),
    "PowerShell": re.compile(r"""[^\s'"`$;&|(){}<>#@]+"""),
}
_SHELL_QUOTED_RE = {
    "Bash": re.compile(r"""[^"\\$`]+"""),
    "PowerShell": re.compile(r"""[^"`$]+"""),
}
_SHELL_PAREN_RE = re.compile(r"[()]")
# The `()` of `name ()` at the end of the text before a `(`; not `$()`, `<()` or `>()`.
_SHELL_EMPTY_PARENS_RE = re.compile(r"(?<![$<>])\(\s*\)\s*$")
# What ends a branch of a Bash `case` (the first two characters of `;;&` too), so patterns follow.
_CASE_BRANCH_ENDS = (";;", ";&", ";|")
# Inside ${...}: a quoted string or an escaped character is skipped, a brace is counted.
_SHELL_BRACE_RE = re.compile(r"""'[^']*'|"(?:[^"\\]|\\.)*"|\\.|[{}]""", re.S)
# $'...': a backslash escapes the next character, a quote included.
_ANSI_QUOTED_RE = re.compile(r"(?:[^'\\]|\\.)*", re.S)
# After `<<`: the `-` of `<<-`, which strips the leading tabs of each line of the body, and the
# word that names where the body ends, quoted or not.
_HEREDOC_MARK_RE = re.compile(
    r"""(-?)[ \t]*((?:'[^'\n]*'|"[^"\n]*"|\\.|[^\s'"\\;&|()<>])+)"""
)
_HEREDOC_QUOTING_RE = re.compile(r"""['"\\]""")
# A PowerShell here-string opens with @' or @" at the end of a line and closes with the same
# quote and @ at the start of a later one.
_HERE_STRING_OPEN_RE = re.compile(r"""@(['"])[ \t]*\r?\n""")
_HERE_STRING_CLOSE_RE = {
    "'": re.compile(r"^[ \t]*'@", re.M),
    '"': re.compile(r'^[ \t]*"@', re.M),
}
# In a word: text that cannot be known from the command (a substitution, a group, a here-string).
# No word that holds it is placed (_SHELL_UNKNOWN_RE).
_SHELL_OPAQUE = "$"
# A word of a shell command that holds one of these is not placed: each stands for a variable or
# a substitution in one shell or another, so the shell may put something else in its place when
# it runs the command. Text a transcript records (a root, a cwd, a Read's path) is never tested.
_SHELL_UNKNOWN_RE = re.compile(r"[$%`]")
# In the list _shell_commands returns, between the simple commands: the start and the end of a
# Bash subshell or substitution; a pipe (`|`, and Bash's `|&`); the end of a pipeline that its
# list goes on after (`&&`, `||`); the end of a list (`;`, the end of a line, and PowerShell's
# `&`); the end of a list that Bash sends to the background (`&`); and a `)` that closes nothing,
# which in Bash ends the patterns of a `case` branch.
_SCOPE_IN, _SCOPE_OUT = "(", ")"
_PIPE, _AND_OR, _LIST_END, _BACKGROUND, _PATTERN_END = "|", "&&", ";", "&", "in)"
# On the scan's stack: a double-quoted string, above the list of commands that owns its word.
_SHELL_QUOTED = "quoted"
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:(?=/|$)")
_MSYS_DRIVE_RE = re.compile(r"^/([A-Za-z])(?=/|$)")


def _host_home():
    """The home directory of the machine that runs the extractor, as text with `/` between its
    parts and none at its end, or None when it cannot be told. It is the one thing the
    knowledge-use counts ask of that machine: `~` and the plugin cache are read from it, and
    every other path is placed from its own text."""
    try:
        home = str(Path.home())
    except (RuntimeError, KeyError):
        return None
    return home.replace("\\", "/").rstrip("/")


def _path_key(text, base=None, home=None):
    """A path placed for comparison, as (windows, parts), or None when it cannot be placed as
    text: not a string, empty, `~` with no `home`, relative with no `base`, or deeper than
    PATH_PARTS_CAP. One rule places the root, a record's cwd, a path read and a move's target,
    and it keeps every character of a name: `$`, `%` and a backtick are legal in a folder's name,
    and only the shell scan knows a word that may stand for something else (_shell_word_key).
    Separators are normalised, `~` is `home` (_host_home), and `.` and `..` are resolved; `base`,
    a placed path, resolves a relative path. A path with a drive is a Windows path and compares
    without case: a drive-letter path (C:\\… or c:/…), the form Git Bash writes (/c/…, one
    letter as the first folder) or a UNC share (\\\\server\\share\\…). Any other path compares
    with case. Nothing here asks the machine that runs the extractor."""
    if not isinstance(text, str):
        return None
    path = text.strip().replace("\\", "/")
    if not path:
        return None
    if path == "~" or path.startswith("~/"):
        if home is None:
            return None
        path = (home + path[1:]) or "/"
    if path.startswith("//"):
        windows, parts, rest = True, ["//"], path
    else:
        path = _MSYS_DRIVE_RE.sub(r"\1:", path, count=1)
        drive = _WINDOWS_DRIVE_RE.match(path)
        if drive:
            windows, parts, rest = True, [drive.group(0)], path[drive.end() :]
        elif path.startswith("/"):
            windows, parts, rest = False, ["/"], path
        elif base is not None:
            windows, parts, rest = base[0], list(base[1]), path
        else:
            return None
    for part in rest.split("/"):
        if part == "..":
            if len(parts) > 1:
                parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    if len(parts) > PATH_PARTS_CAP:
        return None
    if windows:
        parts = [part.casefold() for part in parts]
    return windows, tuple(parts)


def _is_inside(path, root):
    """True when the placed `path` is the placed `root` or below it."""
    return (
        path is not None
        and root is not None
        and path[0] == root[0]
        and path[1][: len(root[1])] == root[1]
    )


def _home_shape(parts):
    """What the parts of a path say it is: 'rule' (a file under .claude/rules/), 'skill' (a
    SKILL.md, or a file under skills/<name>/references/), 'readme' (a README.md), or None. Names
    compare without case."""
    folded = [part.casefold() for part in parts]
    if not folded:
        return None
    if any(folded[i : i + 2] == [".claude", "rules"] for i in range(len(folded) - 2)):
        return "rule"
    if folded[-1] == "skill.md" or any(
        folded[i] == "skills" and folded[i + 2] == "references"
        for i in range(len(folded) - 3)
    ):
        return "skill"
    return "readme" if folded[-1] == "readme.md" else None


def _classify_home(path, root, cache, base, home):
    """What one read names: a home kind ('readme', 'skill', 'rule'); 'outside', a file of a home's
    shape outside the project root (a skill file in the plugin cache is a home all the same); or
    None, no home or a path that cannot be placed. Inside the root, or the cache, the shape is
    read from the part below it, so the folders above the root never make a home. `root` and
    `cache` are placed paths, `base` (placed, or None) resolves a relative path, and `home` is
    what `~` stands for."""
    key = _path_key(path, base, home)
    if key is None:
        return None
    if _is_inside(key, root):
        below = key[1][len(root[1]) :]
        shape = _home_shape(below)
        return None if shape == "readme" and len(below) == 1 else shape
    if _is_inside(key, cache) and _home_shape(key[1][len(cache[1]) :]) == "skill":
        return "skill"
    return None if _home_shape(key[1]) is None else "outside"


def run_places(kit, cwd):
    """The folders the project of a run started in `cwd` lies in, as text, the one to measure
    against first. The project is `kit`, the run's kit project (None when it has none), when that
    holds `cwd`, or the main checkout of the linked worktree `cwd` is in; else the repository `cwd`
    is in, because the kit project of a service can be a specs repository beside it. A project in a
    linked worktree lies in the main checkout too, which comes first when it holds the worktree."""
    here = Path(os.path.realpath(cwd))
    top = next((up for up in (here, *here.parents) if _kp_marks(str(up), ".git")), None)
    main = None if top is None else _kp_main_worktree(str(top))
    held = [here] if main is None else [here, Path(main)]
    if kit is not None and any(folder.is_relative_to(kit) for folder in held):
        project = Path(kit)
    else:
        project = top or here
    if top is None or main is None or not project.is_relative_to(top):
        return [str(project)]
    checkout = Path(main) / project.relative_to(top)
    if project.is_relative_to(checkout):
        return [str(checkout), str(project)]
    return [str(project), str(checkout)]


def _home_root(started, places, home):
    """(text, placed) of the one folder the home reads are measured against: the first of
    `places`, where the project of the run lies (run_places), that is below `started`, the folder
    the session started in. A folder that holds several projects is no project of its own to a run
    for one of them. A session that started in one of `places`, or anywhere else, keeps its own
    folder."""
    root = _path_key(started, home=home)
    for place in places:
        own = _path_key(place, home=home)
        if own == root:
            break
        if _is_inside(own, root):
            return place, own
    return started, root


def _skill_file(path, base, home):
    """The skill whose SKILL.md `path` names, as a key (_kit_key's rule for a skill's name), or
    None for any other file. It is the name of the folder that holds the file, read from the path's
    own text, so a path that starts with a variable still names its skill; a path that names no
    folder there (`SKILL.md`, `../SKILL.md`) is placed against `base` (placed, or None). A name
    that cannot be told is KIT_OTHER_KEY."""
    parts = path.strip().replace("\\", "/").split("/")
    if parts[-1].casefold() != "skill.md":
        return None
    name = parts[-2] if len(parts) > 1 else ""
    if name in ("", ".", ".."):
        key = None if _SHELL_UNKNOWN_RE.search(path) else _path_key(path, base, home)
        name = key[1][-2] if key is not None and len(key[1]) > 1 else ""
    return _kit_key(name, KIT_SKILL)


def _record_cwd(obj):
    """The working directory a transcript record carries, or None."""
    cwd = obj.get("cwd")
    return cwd if isinstance(cwd, str) and cwd.strip() else None


def new_use_tally():
    """An empty tally of one thread's tool calls (the main thread, or the sub-agents of a session
    together): note_cwd and tally_tool_use fill it while a walk goes, and knowledge_use reads it
    once the walk ends, when the project root is known."""
    return {"root": None, "toolCalls": 0, "reads": [], "commands": []}


def note_cwd(tally, obj):
    """Keep the first working directory a transcript records: the main thread's is the root."""
    if tally["root"] is None:
        tally["root"] = _record_cwd(obj)


def tally_tool_use(tally, name, inp, obj):
    """Count one tool call, and keep a Read's path or a shell command with its record's cwd."""
    tally["toolCalls"] += 1
    if not isinstance(inp, dict):
        return
    if name == "Read" and isinstance(inp.get("file_path"), str):
        tally["reads"].append((inp["file_path"], _record_cwd(obj)))
    elif name in SHELL_TOOLS and isinstance(inp.get("command"), str):
        tally["commands"].append((name, inp["command"], _record_cwd(obj)))


def _past_braces(text, start):
    """The index after the `}` that closes a `${` whose text starts at `start`, or the end of
    `text` when it never closes."""
    depth = 1
    for mark in _SHELL_BRACE_RE.finditer(text, start):
        if mark.group() == "{":
            depth += 1
        elif mark.group() == "}":
            depth -= 1
            if depth == 0:
                return mark.end()
    return len(text)


def _paren_pairs(text):
    """{the index of a `(`: the index of the `)` that closes it}, by nesting alone."""
    pairs, opened = {}, []
    for mark in _SHELL_PAREN_RE.finditer(text):
        if mark.group() == "(":
            opened.append(mark.start())
        elif opened:
            pairs[opened.pop()] = mark.start()
    return pairs


def _single_quoted(text, start, doubled, left_open=None):
    """(the text inside, the index after the closing quote) of a single-quoted string whose text
    starts at `start`. With `doubled` (PowerShell) two quotes inside stand for one. A string that
    never closes takes the rest of `text`, and adds "quote" to `left_open` when one is given."""
    parts = []
    while True:
        end = text.find("'", start)
        if end < 0:
            parts.append(text[start:])
            if left_open is not None:
                left_open.append("quote")
            return "".join(parts), len(text)
        parts.append(text[start:end])
        if not (doubled and text.startswith("''", end)):
            return "".join(parts), end + 1
        parts.append("'")
        start = end + 2


def _ansi_quoted(text, start, left_open=None):
    """(the text inside, the index after the closing quote) of a Bash $'...' string whose text
    starts at `start`; one that never closes takes the rest of `text`, and adds "quote" to
    `left_open` when one is given."""
    inside = _ANSI_QUOTED_RE.match(text, start)
    end = inside.end()
    if text.startswith("'", end):
        return inside.group(), end + 1
    if left_open is not None:
        left_open.append("quote")
    return text[start:], len(text)


def _past_heredoc_bodies(text, start, marks, left_open=None):
    """The index after the bodies of the heredocs that `marks` name, in the order opened, each
    as (the mark, whether `<<-` opened it). The first body starts with the line at `start`, and
    each ends with the line that is its mark exactly, after `<<-` strips the line's leading tabs,
    or with `text`: a mark that is indented any other way, or that a blank follows, is one more
    line of the body. A carriage return at a line's end is part of the line's end. A body that
    ends with `text` adds "heredoc" to `left_open` when one is given."""
    size = len(text)
    for mark, dashed in marks:
        while start < size:
            end = text.find("\n", start)
            end = size if end < 0 else end
            line = text[start:end].removesuffix("\r")
            start = min(end + 1, size)
            if (line.lstrip("\t") if dashed else line) == mark:
                break
        else:
            if left_open is not None:
                left_open.append("heredoc")
    return start


def _past_here_string(text, start):
    """The index after the mark that closes the PowerShell here-string opened at `start`, the end
    of `text` when none closes it, or None when no here-string opens there."""
    opened = _HERE_STRING_OPEN_RE.match(text, start)
    if opened is None:
        return None
    closed = _HERE_STRING_CLOSE_RE[opened.group(1)].search(text, opened.end())
    return len(text) if closed is None else closed.end()


def _shell_list(closer=None, values=None):
    """An open list of commands in a scan: what closes it (None: the end of the command), the
    words of its current simple command, the parts of the word being read (None between words),
    whether a redirect cut that command's words off, how many `case` are open in it, and what ends
    the values it is at (_shell_commands): None at a command, `]]`, `esac` at the patterns of a
    `case`, or True for a list that holds values alone."""
    return {
        "closer": closer,
        "words": [],
        "word": None,
        "cut": False,
        "cases": 0,
        "values": values,
    }


def _shell_commands(tool, command, unclosed=None):
    """The simple commands of one shell command, in the order written: a list whose items are the
    words of a simple command (strings, quotes removed, the verb first) and, for Bash, _SCOPE_IN
    and _SCOPE_OUT around the commands of a subshell or a substitution, whose moves end with it
    (PowerShell runs a group in the session it is written in). Between the commands stands the
    mark of what parts them: _PIPE, _AND_OR, _LIST_END, _BACKGROUND or _PATTERN_END.

    A simple command starts at the start of a line, after `;`, `&`, `|` and `(`, after one of
    Bash's SHELL_LEAD_WORDS (which is listed as a command of its own) and at a brace of a
    PowerShell script block, always outside quoted text, as a shell reads it: '...' and "..."
    with the shell's escape character (a backslash in Bash, a backtick in PowerShell, and a
    doubled quote there), Bash's $'...', a `#` comment, and the body of a heredoc or of a
    PowerShell here-string, which is data and left out. `$(...)` and Bash backticks are run even
    inside double quotes, so their commands are listed, before the command they are written in;
    that command's word holds _SHELL_OPAQUE in their place, as it does for `${...}`, arithmetic
    and a here-string. In Bash a `(` holds commands only where a command can start, in `<(...)` and
    `>(...)`, and as a function's body. Everywhere else, as in an array `M=(a b)`, a glob `*.(a|b)`
    or a `case` pattern, it holds values, and so does `[[ ... ]]`: no word there is a command, save
    in a substitution. The words after a redirect are not arguments and are left out. The scan is
    one pass that never fails: a quote, a group or a body that never closes takes the rest of the
    text. `unclosed`, a list when given, gets one item for each quote, substitution or subshell,
    or heredoc body the text leaves open ("quote", "substitution", which an open `(` is too, or
    "heredoc"); what is returned is the same with it or without it. Braces are not
    matched: an unbalanced `{` group is split and its commands are listed, and a `)` that closes
    nothing ends a `case` pattern (_PATTERN_END), so a reader that drops a pattern's words drops
    the commands before a stray one; neither is reported in `unclosed`."""
    powershell = tool == "PowerShell"
    leads = () if powershell else SHELL_LEAD_WORDS
    escape = "`" if powershell else "\\"
    plain = _SHELL_PLAIN_RE["PowerShell" if powershell else "Bash"]
    quoted = _SHELL_QUOTED_RE["PowerShell" if powershell else "Bash"]
    size = len(command)
    out, stack, heredocs = [], [_shell_list()], []
    pairs = None  # _paren_pairs(command), built on first need

    def arithmetic_end(inner):
        """`((` whose second parenthesis is at `inner`: the index after its `))` when the two
        closing marks stand together, which is what makes it arithmetic for Bash; the end of the
        text when the inner one never closes; None when they stand apart, which makes it a group
        inside a group or a substitution."""
        nonlocal pairs
        if pairs is None:
            pairs = _paren_pairs(command)
        close = pairs.get(inner)
        if close is None:
            return size
        return close + 2 if command.startswith(")", close + 1) else None

    def add(owner, part):
        if owner["word"] is None:
            owner["word"] = [part]
        else:
            owner["word"].append(part)

    def end_word(owner):
        if owner["word"] is not None:
            word = "".join(owner["word"])
            owner["word"] = None
            if owner["cut"]:
                return
            words, ends = owner["words"], owner["values"]
            if ends and ends not in ("]]", word):
                return
            if word in leads and not words:
                out.append([word])
                return
            words.append(word)
            if word == ends:
                owner["values"] = None
            if words == ["esac"] and owner["cases"]:
                owner["cases"] -= 1
            elif words == ["[["] and not powershell:
                owner["values"] = "]]"
            elif words[0] == "case" and words[2:] == ["in"] and not powershell:
                end_command(owner)
                owner["cases"] += 1
                owner["values"] = "esac"

    def end_command(owner):
        end_word(owner)
        if owner["words"]:
            out.append(owner["words"])
            owner["words"] = []
        owner["cut"] = False

    def holds_values(owner, at):
        """True when the `(` at `at`, outside quotes, opens values and no commands, else None."""
        if powershell or command[at - 1 : at] in ("<", ">"):
            return None
        if owner["values"] or owner["word"] is not None:
            return True
        # A coprocess's commands stand behind `coproc` and its optional name.
        if owner["words"][:1] == ["coproc"] and len(owner["words"]) <= 2:
            return None
        # A function's body can stand behind its `name()` or its `{`, behind `name ()` with
        # blanks around or inside the `()`, and behind `function name`, with no `()` too.
        words = owner["words"]
        last = words[-1] if words else "{"
        named = words[1:] if words[:1] == ["function"] else words
        body = (
            last[-1:] == "{"
            or _KIT_FUNCTION_DEF_RE.fullmatch(last)
            or (words[:1] == ["function"] and len(words) == 2)
            or (
                len(named) == 2
                and named[1] == _SHELL_OPAQUE
                and _SHELL_EMPTY_PARENS_RE.search(command, 0, at)
            )
        )
        return None if body else True

    def open_list(owner, closer, values=None):
        add(owner, _SHELL_OPAQUE)
        stack.append(_shell_list(closer, values))
        if not powershell:
            out.append(_SCOPE_IN)

    def close_list():
        end_command(stack.pop())
        if not powershell:
            out.append(_SCOPE_OUT)

    def cut_words(owner):
        """A redirect: the word it follows is kept, unless it is the file descriptor's number."""
        if owner["word"] is not None and "".join(owner["word"]).isdigit():
            owner["word"] = None
        end_word(owner)
        owner["cut"] = True

    def escaped(owner, at, in_quotes):
        """The escape character at `at`: the index after what it escapes."""
        after = command[at + 1 : at + 2]
        if after == "\r" and command[at + 2 : at + 3] == "\n":
            return at + 3
        if after in ("\n", "\r"):
            return at + 2
        if in_quotes and not powershell and after not in ('"', "\\", "$", "`"):
            add(owner, escape + after)
        else:
            add(owner, after)
        return at + 2

    def dollar(owner, at, in_quotes):
        """The `$` at `at`: the index after a substitution's opening, an expansion or the `$`."""
        if command.startswith("((", at + 1) and not powershell:
            after = arithmetic_end(at + 2)
            if after is not None:
                add(owner, _SHELL_OPAQUE)
                return after
        if command.startswith("(", at + 1):
            open_list(owner, ")")
            return at + 2
        if command.startswith("{", at + 1):
            add(owner, _SHELL_OPAQUE)
            return _past_braces(command, at + 2)
        if not (powershell or in_quotes):
            if command.startswith("'", at + 1):
                inside, after = _ansi_quoted(command, at + 2, unclosed)
                add(owner, inside)
                return after
            if command.startswith('"', at + 1):
                return at + 1
        add(owner, "$")
        return at + 1

    def in_quotes_step(owner, at):
        """One step inside double quotes: the index after it."""
        run = quoted.match(command, at)
        if run:
            add(owner, run.group())
            return run.end()
        c = command[at]
        if c == '"':
            if powershell and command.startswith('""', at):
                add(owner, '"')
                return at + 2
            stack.pop()
            return at + 1
        if c == "$":
            return dollar(owner, at, True)
        if c == escape:
            return escaped(owner, at, True)
        open_list(owner, "`")
        return at + 1

    def code_step(owner, at):
        """One step outside quotes: the index after it."""
        run = plain.match(command, at)
        if run:
            add(owner, run.group())
            return run.end()
        c = command[at]
        if owner["values"] and c in "\r\n;|&<>" and not heredocs:
            end_word(owner)
            if owner["values"]:  # else the word ended them
                return at + 1
        if c in "\r\n":
            end_command(owner)
            out.append(_LIST_END)
            if not heredocs:
                return at + 1
            after = _past_heredoc_bodies(command, at + 1, heredocs, unclosed)
            heredocs.clear()
            return after
        if c.isspace():
            end_word(owner)
            return at + 1
        if c == escape:
            return escaped(owner, at, False)
        if c == "'":
            inside, after = _single_quoted(command, at + 1, powershell, unclosed)
            add(owner, inside)
            return after
        if c == '"':
            add(owner, "")
            stack.append(_SHELL_QUOTED)
            return at + 1
        if c == "$":
            return dollar(owner, at, False)
        if c == "`":
            if owner["closer"] == "`":
                close_list()
            else:
                open_list(owner, "`")
            return at + 1
        if c == "(":
            starts = owner["word"] is None and not owner["words"]
            if starts and owner["values"] == "esac":  # `(` before a branch's patterns
                return at + 1
            if starts and not powershell and command.startswith("((", at):
                after = arithmetic_end(at + 1)
                if after is not None:
                    add(owner, _SHELL_OPAQUE)
                    return after
            open_list(owner, ")", holds_values(owner, at))
            return at + 1
        if c == ")":
            end_word(owner)
            if owner["values"] == "esac":  # the end of a branch's patterns
                owner["values"] = None
                out.append(_PATTERN_END)
            elif owner["closer"] == ")":
                close_list()
            else:
                end_command(owner)
                out.append(_PATTERN_END)
            return at + 1
        if c in ";|{}" or (c == "&" and not command.startswith("&>", at)):
            end_command(owner)
            if owner["cases"] and command[at : at + 2] in _CASE_BRANCH_ENDS:
                owner["values"] = "esac"
            return separator(at)
        if c in "<>&":
            return redirect(owner, at)
        if c == "#" and owner["word"] is None:
            end = command.find("\n", at)
            return size if end < 0 else end
        if c == "@":
            after = _past_here_string(command, at)
            if after is not None:
                add(owner, _SHELL_OPAQUE)
                return after
        add(owner, c)
        return at + 1

    def separator(at):
        """The separator at `at`, whose command has ended: its mark is listed, and the answer
        is the index after it. A brace of a PowerShell script block parts two commands and
        leaves no mark."""
        two = command[at : at + 2]
        if two in ("&&", "||"):
            out.append(_AND_OR)
            return at + 2
        c = command[at]
        if c == "|":
            out.append(_PIPE)
            return at + 2 if two == "|&" and not powershell else at + 1
        if c == ";":
            out.append(_LIST_END)
        elif c == "&":
            out.append(_LIST_END if powershell else _BACKGROUND)
        return at + 1

    def redirect(owner, at):
        """A redirect at `at` (`<`, `>`, `>>`, `>&`, `&>`, a heredoc's `<<WORD`, a PowerShell
        `<#` comment): the index after it."""
        if powershell and command.startswith("<#", at):
            end = command.find("#>", at + 2)
            return size if end < 0 else end + 2
        cut_words(owner)
        if command.startswith("<<", at) and not (
            powershell or command.startswith("<<<", at)
        ):
            mark = _HEREDOC_MARK_RE.match(command, at + 2)
            if mark:
                word = _HEREDOC_QUOTING_RE.sub("", mark.group(2))
                heredocs.append((word, bool(mark.group(1))))
                return mark.end()
        after = at + 1
        while command[after : after + 1] in ("<", ">"):
            after += 1
        return after + 1 if command[after : after + 1] in ("&", "|") else after

    i = 0
    while i < size:
        top = stack[-1]
        if top is _SHELL_QUOTED:
            after = in_quotes_step(stack[-2], i)
        else:
            after = code_step(top, i)
        i = after if after > i else i + 1
    if unclosed is not None:
        unclosed.extend(
            "quote" if top is _SHELL_QUOTED else "substitution" for top in stack[1:]
        )
        if heredocs:  # a heredoc opened on the last line: its body never starts
            unclosed.append("heredoc")
    while stack:
        top = stack.pop()
        if top is not _SHELL_QUOTED:
            end_command(top)
            if stack and not powershell:
                out.append(_SCOPE_OUT)
    return out


def _shell_word_key(word, place, home):
    """A word of a shell command placed as a path (_path_key), or None when it holds text the
    shell may replace when it runs the command (_SHELL_UNKNOWN_RE)."""
    return None if _SHELL_UNKNOWN_RE.search(word) else _path_key(word, place, home)


def _bash_runs(words):
    """The words of a Bash simple command from the verb it runs on: after the assignments
    before it, and after `builtin` and `command` (SHELL_RUN_WORDS) with their options, which
    run the command they name. Empty when nothing is run: `command -v` and `command -V` only say
    what a name is."""
    at, size = 0, len(words)
    while at < size and _SHELL_ASSIGNMENT_RE.match(words[at]):
        at += 1
    while at < size and words[at] in SHELL_RUN_WORDS:
        names_only = words[at] == "command"
        at += 1
        while at < size and words[at].startswith("-"):
            if names_only and words[at] != "--" and "v" in words[at].casefold():
                return []
            at += 1
    return words[at:]


def _shell_frame(state):
    """Where the walk of one list of commands is (_shell_places), each state being (the
    place, the chain of places to go back to). `scope` is the state the list started with,
    which a Bash subshell or substitution leaves with. `start` is the state its pipeline
    started with: once a pipe shows the pipeline has two commands, each of them starts there
    and the shell is back there after the last. `listed` is the state its list started with,
    which the shell is back in when Bash sends the list to the background. `piped` says the
    pipeline has a pipe, and `opened` holds the compound commands open in the list, each as the
    word that closes it and the `start`, `listed` and `piped` to take up again."""
    return {
        "scope": state,
        "start": state,
        "listed": state,
        "piped": False,
        "opened": [],
    }


def _shell_places(tool, command, place, home):
    """(words, place, fed, moves) for each simple command of one shell command, in the order
    written (_shell_commands): its words; the placed directory the command stands in when it
    runs, or None when that is not known; whether a PowerShell pipe feeds it; and whether it is a
    move or a return, which takes effect once it has been yielded. Bash's reserved words that
    open, part or close a compound command are no simple command and are not yielded. The walk
    starts at `place` (the record's cwd, placed) and follows each move before a command that still
    holds there: a target is resolved as text against the place it is reached from, a target that
    cannot be placed (or none) leaves the place unknown, and `popd` and `Pop-Location` go back to
    where the last `pushd` or `Push-Location` started. A move counts behind an assignment and
    behind Bash's `builtin` and `command` (_bash_runs). Bash runs a subshell, a substitution,
    each command of a pipeline of two or more (a compound command is one command) and a list it
    sends to the background apart from the shell that reads the command, so a move inside one
    ends with it. PowerShell runs them all where they are written. The shell reads
    (_shell_read_paths) and the rule actions (_rule_hits) are placed by this one walk."""
    shell = "PowerShell" if tool == "PowerShell" else "Bash"
    bash = shell == "Bash"
    _, moves, goes_back = _SHELL_VERBS[shell]
    # `state` is (the place, the chain of places to go back to, newest first: (place, the chain
    # before it), or None). A frame keeps states as they were, so going back to one copies
    # nothing. `waiting` says a pipe, `&&` or `||` has no command after it yet, so the end of a
    # line does not end its pipeline; `fed` says a PowerShell pipe feeds the next command.
    state = (place, None)
    frames = [_shell_frame(state)]
    waiting = fed = False

    def mark(item):
        """What parts two commands. After a pipe each command of a Bash pipeline starts where
        the pipeline started, and the shell is back there when the pipeline ends; it is back
        where the list started when the list goes to the background. The `|` before a
        _PATTERN_END stood between the patterns of a `case` and piped nothing, so nothing goes
        back there."""
        nonlocal state, waiting, fed
        frame = frames[-1]
        if item == _SCOPE_IN:
            frames.append(_shell_frame(state))
            waiting = False
        elif item == _SCOPE_OUT:
            if len(frames) > 1:
                state = frames.pop()["scope"]
        elif item == _PIPE:
            fed = not bash
            if bash:
                state, frame["piped"], waiting = frame["start"], True, True
        elif not (waiting and item == _LIST_END):
            if item == _BACKGROUND:
                state = frame["listed"]
            elif frame["piped"] and item != _PATTERN_END:
                state = frame["start"]
            frame["start"], frame["piped"], waiting = state, False, item == _AND_OR
            if not waiting:
                frame["listed"] = state

    def reserved(lead):
        """True when `lead` is a reserved word of Bash that opens a compound command, starts a
        list inside one or closes it. The word that closes it takes up the pipeline the
        compound command is a command of, so a pipe after it sends the shell back to where
        that pipeline started, before the compound command."""
        nonlocal state
        frame = frames[-1]
        closes = frame["opened"] and lead == frame["opened"][-1][0]
        if lead in SHELL_COMPOUND_WORDS:
            marks = (frame["start"], frame["listed"], frame["piped"])
            frame["opened"].append((SHELL_COMPOUND_WORDS[lead], *marks))
            frame["start"], frame["listed"], frame["piped"] = state, state, False
        elif closes or lead in SHELL_BRANCH_WORDS:
            if frame["piped"]:
                state = frame["start"]
            marks = frame["opened"].pop()[1:] if closes else (state, state, False)
            frame["start"], frame["listed"], frame["piped"] = marks
        else:
            return False
        return True

    def move(runs, verb):
        """A move or a return, once its simple command has been yielded."""
        nonlocal state
        if verb in moves:
            here, back = state
            named = [word for word in runs[1:] if word and not word.startswith("-")]
            if verb in SHELL_PUSH_VERBS:
                back = (here, back)
            state = (_shell_word_key(named[0], here, home) if named else None, back)
        elif verb in goes_back:
            state = state[1] or (None, None)

    for item in _shell_commands(tool, command):
        if isinstance(item, str):
            mark(item)
            continue
        if not (bash and reserved(item[0])):
            runs = _bash_runs(item) if bash else item
            verb = runs[0].casefold() if runs else ""
            yield item, state[0], fed, verb in moves or verb in goes_back
            move(runs, verb)
        waiting = fed = False


def _shell_read_paths(tool, command, place, home):
    """(path, place) for each path the read verbs of one shell command name: every word after a
    verb of the command's shell (_SHELL_VERBS) that is the first word of a simple command and is
    no option (`sed` names them only with -n), left out when it holds text the shell may replace
    (_SHELL_UNKNOWN_RE), with the placed directory the command stands in when the read runs, or
    None when that is not known. It starts at `place` (the record's cwd, placed) and follows each
    move before the read that still holds there, by the walk the rule actions use too
    (_shell_places). In PowerShell a Get-Content that a pipe feeds reads none of the paths it
    names. A command that holds no read verb of its shell as a word is not walked at all."""
    shell = "PowerShell" if tool == "PowerShell" else "Bash"
    if not _SHELL_READ_HINT_RE[shell].search(command):
        return []
    return [
        (word, here)
        for item, here, fed, _ in _shell_places(tool, command, place, home)
        for word in _shell_read_words(shell, item, fed)
        if not _SHELL_UNKNOWN_RE.search(word)
    ]


def _shell_read_words(shell, words, fed):
    """The words after the verb of one simple command that names files to read: every one that is
    no option, when the first word is a read verb of `shell` (_SHELL_VERBS; `sed` only with -n, and
    no Get-Content that a pipe feeds), else none."""
    first = words[0].casefold()
    if first not in _SHELL_VERBS[shell][0] or (fed and first in POWERSHELL_GET_CONTENT):
        return []
    if first == "sed" and not any(SED_QUIET_RE.fullmatch(word) for word in words[1:]):
        return []
    return [word for word in words[1:] if word and not word.startswith("-")]


def _shell_skill_files(tool, command, place, home):
    """The skill (_skill_file) of each SKILL.md one shell command, run at `place`, reads: with a
    read verb, as _shell_read_paths reads it but for a word that holds a variable, whose skill can
    still be plain text; and with `git show <revision>:<path>`, whose path starts at the top of the
    repository, or, with a leading dot, where git runs."""
    if "skill.md" not in command.casefold():
        return []
    shell = "PowerShell" if tool == "PowerShell" else "Bash"
    found = []
    for words, here, fed, _ in _shell_places(tool, command, place, home):
        named = [(word, here) for word in _shell_read_words(shell, words, fed)]
        ran, args = _git_run(words, here, home)
        if _is_git_word(words[0]) and args[:1] == ["show"]:
            shown = [word.rpartition(":")[2] for word in args[1:] if ":" in word]
            named += [(path, ran if path.startswith(".") else None) for path in shown]
        skills = (_skill_file(path, stands, home) for path, stands in named)
        found.extend(skill for skill in skills if skill is not None)
    return found


def _is_flow_doc(path, root, base, home):
    """Whether one read names a page under docs/flows/ of the project."""
    key = _path_key(path, base, home)
    if key is None or not _is_inside(key, root):
        return False
    below = [part.casefold() for part in key[1][len(root[1]) :]]
    return below[:2] == ["docs", "flows"] and below[-1].endswith(".md")


def _runs_flow_check(words):
    """Whether one simple command runs FLOW_CHECK: as its program, or as the script a Python starts,
    the first word behind that Python's options."""
    run = [_kit_basename(word) for word in _kit_unwrap(words)]
    python = next((at for at, word in enumerate(run) if KIT_PYTHON_RE.fullmatch(word)), None)
    script = 0 if python is None else _kit_past_options(run, python + 1, {"-X", "-W"})
    return run[script : script + 1] == [FLOW_CHECK]


def _flow_checks(tool, command, place, home):
    """How many simple commands of one shell command run FLOW_CHECK. A command that reads, stages
    or searches the script, or only names it, runs nothing."""
    if FLOW_CHECK not in command:
        return 0
    return sum(
        _runs_flow_check(words)
        for words, _, _, _ in _shell_places(tool, command, place, home)
    )


def _home_reads_not_counted(tool_calls, reason):
    """One thread's homeReads when they are not counted: the reason, the root and every count
    null, never 0, and the tool calls still a number, because counting them needs no root."""
    out = {
        "status": KNOWLEDGE_NOT_COUNTED,
        "reason": reason,
        "root": None,
        "toolCalls": tool_calls,
    }
    return {
        **out,
        **dict.fromkeys(
            (*HOME_KINDS, "outsideRoot", "shellReads", "skillFiles", "flowDocs")
        ),
    }


def _home_reads(thread, root_text, root, started, cache, home):
    """One thread's homeReads (`thread` from _prepared): its Read calls by home kind and outside
    the root, its shell reads by kind, the reads of each skill's SKILL.md by the skill's name, and
    the reads and checks of the flow documents, beside its tool calls; with no root, not counted. `started`, the placed folder the session
    started in, places a relative path of a record that carries no cwd."""
    if root is None:
        return _home_reads_not_counted(thread["toolCalls"], NO_PROJECT_ROOT)
    out = {
        "status": KNOWLEDGE_COUNTED,
        "reason": None,
        "root": redact(root_text),
        "toolCalls": thread["toolCalls"],
    }
    reads = dict.fromkeys((*HOME_KINDS, "outside"), 0)
    skills = defaultdict(int)
    flows = {"reads": 0, "checks": 0}
    for path, place in thread["reads"]:
        flows["reads"] += _is_flow_doc(path, root, place or started, home)
        kind = _classify_home(path, root, cache, place or started, home)
        if kind is not None:
            reads[kind] += 1
        skill = _skill_file(path, place or started, home)
        if skill is not None:
            skills[skill] += 1
    shell = dict.fromkeys(HOME_KINDS, 0)
    for tool, command, place in thread["commands"]:
        for path, stands in _shell_read_paths(tool, command, place, home):
            kind = _classify_home(path, root, cache, stands, home)
            if kind in shell:
                shell[kind] += 1
            flows["reads"] += _is_flow_doc(path, root, stands, home)
        flows["checks"] += _flow_checks(tool, command, place, home)
        for skill in _shell_skill_files(tool, command, place, home):
            skills[skill] += 1
    homes = {kind: reads[kind] for kind in HOME_KINDS}
    return {
        **out,
        **homes,
        "outsideRoot": reads["outside"],
        "shellReads": shell,
        "skillFiles": dict(sorted(skills.items())),
        "flowDocs": flows,
    }


def _prepared(uses, home):
    """A thread's tally made ready to count: each working directory placed once (_path_key)."""
    cwds = {cwd for _, cwd in uses["reads"]} | {cwd for _, _, cwd in uses["commands"]}
    places = {cwd: _path_key(cwd, home=home) for cwd in cwds}
    return {
        "toolCalls": uses["toolCalls"],
        "reads": [(path, places[cwd]) for path, cwd in uses["reads"]],
        "commands": [
            (tool, command, places[cwd]) for tool, command, cwd in uses["commands"]
        ],
    }


def _counted_home_reads(main, sub, places):
    """homeReads of both threads, each measured against one root (_home_root): the main thread's,
    or the one of `places` below it."""
    home = _host_home()
    started = _path_key(main["root"], home=home)
    text, root = _home_root(main["root"], places, home)
    cache = None if home is None else _path_key(home + "/.claude/plugins")
    threads = {"main": _prepared(main, home), "subAgents": _prepared(sub, home)}
    return {
        name: _home_reads(thread, text, root, started, cache, home)
        for name, thread in threads.items()
    }


def knowledge_use(main, sub, rules=None, places=()):
    """sessions[].knowledgeUse from the main thread's tally and the sub-agents' (new_use_tally),
    the run's rule-action file (load_rule_actions; None when the walk was given none) and the
    folders the run's project lies in (run_places; none when it is not known). It is report-only,
    so a count that cannot be made never costs the session its place in the run: both threads of
    that count then read not counted, with the error's name as the reason. The home reads and the
    rule actions are guarded apart, so either stands when the other fails."""
    try:
        reads = _counted_home_reads(main, sub, places)
    except Exception as exc:  # report-only: the session is measured without this count
        reason = f"{NOT_COUNTABLE} ({type(exc).__name__})"
        reads = {
            name: _home_reads_not_counted(tally["toolCalls"], reason)
            for name, tally in (("main", main), ("subAgents", sub))
        }
    try:
        actions = _counted_rule_actions(main, sub, rules)
    except Exception as exc:  # report-only, apart from the home reads
        reason = f"{NOT_COUNTABLE} ({type(exc).__name__})"
        actions = {
            name: _rule_actions_not_counted(rules or _RULES_NOT_GIVEN, reason)
            for name in ("main", "subAgents")
        }
    return {"homeReads": reads, "ruleActions": actions}


# --- knowledge use (v9): the actions a project's rules forbid ---------------------------------
# A rule works only when sessions stop doing what it forbids. sessions[].knowledgeUse.ruleActions
# counts, per session, on the main thread and in the sub-agents apart, the shell commands that
# the rules of the project the run is started from forbid. It is report-only, as homeReads is,
# and extractor-output-schema.md says where each count stops.
#   * The rules are RULE_ACTIONS_FILE under the kit project of the run's working directory (for a
#     listed service with no .ai/ of its own, its team project), read and compiled once
#     per run (load_rule_actions, from main()) and given to every session. The kit ships no rule:
#     one project's rules read as every project's would be wrong for the rest, so a project
#     writes its own.
#   * A rule reads each simple command of a Bash or PowerShell call as _shell_commands returns it:
#     its words, quotes removed, each cut at RULE_WORD_CAP characters, joined by single spaces.
#     `match` matches from the first word (re.match), so quoted text, a comment and the body of a
#     heredoc or a here-string never start an action; `unless` is searched in the same text, and
#     in no other simple command. A shell command counts at most once per rule.
#   * A rootOnly rule counts a command only where it runs inside the folder that holds the rule
#     file (that kit project, not the session's root): the record's cwd, then the moves
#     before it (_shell_places, the walk the shell reads use), and for a git command its own -C
#     options (_git_run). A command whose place is not known is tallied as unlocated.
#   * The cap bounds the text a pattern reads, not the time it takes: a pattern with nested
#     quantifiers can still stall a run.
KNOWLEDGE_NOT_CONFIGURED = "not-configured"
RULE_ACTIONS_FILE = (".ai", "rule-actions.json")
RULE_ACTIONS_ABSENT = (
    "no .ai/rule-actions.json in the kit project of the working directory of the run"
)
RULE_ACTIONS_NOT_GIVEN = "no rule-action file was given to this walk"
RULE_WORD_CAP = 2000
RULE_SAMPLES_PER_RULE = 2
RULE_SAMPLE_CHARS = 200
# A git word: its name, whatever folder holds it; and git's options before the subcommand that
# take the next word as their value.
GIT_NAMES = frozenset(("git", "git.exe"))
GIT_VALUE_OPTIONS = frozenset(
    ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")
)
_RULES_NOT_GIVEN = {
    "status": KNOWLEDGE_NOT_CONFIGURED,
    "reason": RULE_ACTIONS_NOT_GIVEN,
    "file": None,
    "root": None,
    "rules": [],
    "compiled": [],
}


def _rule_entries(data):
    """(reason, rules): the rules of a parsed rule-action file, or why the file is malformed."""
    if not isinstance(data, dict):
        return "the file is not a JSON object", []
    rules = data.get("rules")
    if not isinstance(rules, list):
        return "`rules` is not a list", []
    seen = set()
    for n, rule in enumerate(rules, 1):
        if not isinstance(rule, dict):
            return f"rule {n} is not a JSON object", []
        for key in ("id", "source", "match"):
            if not isinstance(rule.get(key), str) or not rule[key].strip():
                return f"rule {n}: `{key}` is not a non-empty string", []
        unless = rule.get("unless")
        if unless is not None and not (isinstance(unless, str) and unless):
            return f"rule {n}: `unless` is not a non-empty string", []
        if not isinstance(rule.get("rootOnly"), bool):
            return f"rule {n}: `rootOnly` is not true or false", []
        if rule["id"] in seen:
            return f"rule {n}: the id `{rule['id']}` is used twice", []
        seen.add(rule["id"])
    return None, rules


def _compiled_rule(rule):
    """(public, compiled): what the aggregate shows of a rule, and (id, match, unless, rootOnly)
    for the count, or None in its place when a pattern does not compile (re.error, or ValueError
    for flags that cannot go together): that rule alone is then not counted, named."""
    public = {
        "id": redact(rule["id"]),
        "source": redact(rule["source"]),
        "rootOnly": rule["rootOnly"],
        "status": KNOWLEDGE_COUNTED,
        "reason": None,
    }
    patterns = {}
    for key in ("match", "unless"):
        try:
            patterns[key] = None if rule.get(key) is None else re.compile(rule[key])
        except (re.error, ValueError, RecursionError, OverflowError) as exc:
            error = f"{type(exc).__name__}: {exc}"
            reason = f"the `{key}` pattern does not compile ({error})"
            public.update(status=KNOWLEDGE_NOT_COUNTED, reason=redact(reason))
            return public, None
    compiled = (public["id"], patterns["match"], patterns["unless"], rule["rootOnly"])
    return public, compiled


def load_rule_actions(directory):
    """The rule-action file of the project at `directory`, the run's kit project, read and
    compiled once per run: {status, reason, file, root, rules, compiled}. `file` is its path,
    redacted; `root` is `directory` placed (_path_key), the folder a rootOnly rule counts in;
    `rules` is what the aggregate shows of each rule and `compiled` what the count matches with.
    An absent file is not configured; one that cannot be read, is not UTF-8 JSON or is not in the
    format is not counted, each with a reason of its own; a rule whose pattern does not compile
    is not counted alone."""
    path = Path(directory).joinpath(*RULE_ACTIONS_FILE)
    config = {
        "status": KNOWLEDGE_NOT_COUNTED,
        "reason": None,
        "file": redact(str(path)),
        "root": _path_key(str(directory)),
        "rules": [],
        "compiled": [],
    }
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {
            **config,
            "status": KNOWLEDGE_NOT_CONFIGURED,
            "reason": RULE_ACTIONS_ABSENT,
        }
    except OSError as exc:
        return {**config, "reason": f"the file cannot be read ({type(exc).__name__})"}
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return {**config, "reason": "the file is not UTF-8 text"}
    except json.JSONDecodeError as exc:
        where = f"{exc.msg}, line {exc.lineno}, column {exc.colno}"
        return {**config, "reason": redact(f"the file is not JSON ({where})")}
    except RecursionError:
        return {**config, "reason": "the file is not JSON (nested too deep to read)"}
    reason, rules = _rule_entries(data)
    if reason is not None:
        return {**config, "reason": redact(reason)}
    for rule in rules:
        public, compiled = _compiled_rule(rule)
        config["rules"].append(public)
        if compiled is not None:
            config["compiled"].append(compiled)
    return {**config, "status": KNOWLEDGE_COUNTED}


def _git_run(words, here, home):
    """(place, args) of the simple command `words`, standing at `here` (placed, or None). The place
    is where it runs: `here`, or, when it runs git (its first word named git, GIT_NAMES), the folder
    git's -C options before the subcommand name, each placed against the one before it as git does;
    None when that is not known (a target that holds `$`, `%` or a backtick, or a relative one from
    nowhere). The args are git's words from the subcommand on, none when it runs no git."""
    at = next((i for i, word in enumerate(words) if _is_git_word(word)), None)
    if at is None:
        return here, []
    at += 1
    while at < len(words) and words[at].startswith("-") and words[at] != "--":
        option = words[at]
        if option in GIT_VALUE_OPTIONS and at + 1 < len(words):
            if option == "-C":
                here = _shell_word_key(words[at + 1], here, home)
            at += 2
        else:
            at += 1
    return here, words[at:]


def _is_git_word(word):
    return word.replace("\\", "/").rsplit("/", 1)[-1].casefold() in GIT_NAMES


def _rule_hits(tool, command, place, home, compiled, root):
    """What one shell command, run at `place`, does to each compiled rule: {rule id: (outcome,
    the matched simple command's text)}, where the outcome is 'counted', or 'unlocated' for a
    rootOnly rule whose command has no known place. A rule is tested against each simple command
    until one counts, so the shell command counts at most once per rule; a command placed outside
    `root` is left out."""
    hits = {}
    for words, here, _, _ in _shell_places(tool, command, place, home):
        text = " ".join(word[:RULE_WORD_CAP] for word in words)
        where = None
        placed = False
        for rid, match, unless, root_only in compiled:
            if hits.get(rid, ("",))[0] == "counted":
                continue
            if not match.match(text) or (unless is not None and unless.search(text)):
                continue
            outcome = "counted"
            if root_only:
                if not placed:
                    where, placed = _git_run(words, here, home)[0], True
                if where is None or root is None:
                    outcome = "unlocated"
                elif not _is_inside(where, root):
                    continue
            if rid not in hits or outcome == "counted":
                hits[rid] = (outcome, text)
    return hits


def _rule_actions_shell(config):
    """One thread's ruleActions before any count: the file's status, reason and path, what the
    aggregate shows of each rule, and no count."""
    return {
        "status": config["status"],
        "reason": config["reason"],
        "file": config["file"],
        "rules": [dict(rule) for rule in config["rules"]],
        "counts": {},
        "unlocated": {},
        "samples": {},
    }


def _rule_actions_failed(reason):
    """The run's rule-action file when reading it raised: not counted, with `reason`."""
    return {**_RULES_NOT_GIVEN, "status": KNOWLEDGE_NOT_COUNTED, "reason": reason}


def _rule_actions_not_counted(config, reason):
    """One thread's ruleActions when counting them raised: not counted, with `reason`."""
    out = _rule_actions_shell(config)
    return {**out, "status": KNOWLEDGE_NOT_COUNTED, "reason": reason}


def _rule_actions(thread, config, home):
    """One thread's ruleActions (`thread` from _prepared): per counted rule the shell commands it
    counted (counts), for a rootOnly rule the ones with no known place (unlocated), and up to
    RULE_SAMPLES_PER_RULE of the matched simple commands, redacted (samples). A file that is not
    counted, or not configured, gives its status and reason and no count."""
    out = _rule_actions_shell(config)
    if config["status"] != KNOWLEDGE_COUNTED:
        return out
    compiled = config["compiled"]
    for rid, _, _, root_only in compiled:
        out["counts"][rid] = 0
        out["samples"][rid] = []
        if root_only:
            out["unlocated"][rid] = 0
    for tool, command, place in thread["commands"] if compiled else ():
        hits = _rule_hits(tool, command, place, home, compiled, config["root"])
        for rid, (outcome, text) in hits.items():
            if outcome == "unlocated":
                out["unlocated"][rid] += 1
                continue
            out["counts"][rid] += 1
            if len(out["samples"][rid]) < RULE_SAMPLES_PER_RULE:
                out["samples"][rid].append(redact(text)[:RULE_SAMPLE_CHARS])
    return out


def _counted_rule_actions(main, sub, rules):
    """ruleActions of both threads, each counted against the run's rule-action file."""
    config = rules or _RULES_NOT_GIVEN
    home = _host_home()
    return {
        name: _rule_actions(_prepared(tally, home), config, home)
        for name, tally in (("main", main), ("subAgents", sub))
    }


# --- session-dir derivation -------------------------------------------------------------------
# Claude Code stores a project's sessions under ~/.claude/projects/<encoded> (in the folder that
# CLAUDE_CONFIG_DIR names, when it is set, in place of ~/.claude), where <encoded> is the
# project's ABSOLUTE path with every "/", "\", ":" and "." replaced by "-". That name is
# machine-specific (drive letter, username, clone location all differ per engineer), so it MUST be
# derived at runtime, never hardcoded — a hardcoded path is portable to exactly one person.
# The dot was measured in 2026-12 on project paths that hold one inside a folder name: each session
# folder had "-" where its path had the dot, and no folder kept a dot. A name cannot tell a dotted
# path from one with a "-" or a "/" in the dot's place (/w/a.b, /w/a-b and /w/a/b all give -w-a-b),
# so a folder found only by the second name below is used only when one of its sessions
# records this directory as the one it started in (_borrowed_folder): a dotted directory Claude Code
# never ran in, a dotted twin of the home directory among them, reads no folder that is only another
# directory's. When both ran there, Claude Code keeps their sessions in one folder, and all of them
# are read. A folder found by the first name is always used: a project that was moved may hold only
# sessions that started in its old place. So a directory with no dot in its path that Claude Code
# never ran in, with a "-" where its neighbour has a dot, reads that neighbour's; one warning line
# then says that no session started here (_derive_session_dir).
# A space, an underscore and an accented letter were measured on 2026-12-24 in one folder name: each
# came out as "-". So the second name replaces every character that is no ASCII letter or digit.
# Other punctuation, a dot that starts a folder name and an accent stored apart from its letter (as
# some macOS folder names hold it) are taken the same way, unmeasured: a wrong guess finds no
# folder, or one that _borrowed_folder refuses.
def _encode_repo_path(root):
    """Encode an absolute repo path with every "/", "\\" and ":" replaced by "-": the first name
    _session_dir_names gives."""
    return re.sub(r"[/\\:]", "-", str(root))


def _session_dir_names(root):
    """The names of a session folder to try for root, in order, each once: _encode_repo_path's,
    then that name with every character but an ASCII letter or digit replaced by "-" too, as Claude
    Code was measured to name a path that holds a dot, a space, an underscore or an accented letter.
    The name that keeps them stays first."""
    first = _encode_repo_path(root)
    second = re.sub(r"[^A-Za-z0-9]", "-", first)
    return [first] if second == first else [first, second]


def _projects_dir(home):
    """The folder that holds a session folder for each project: `projects` in the host's
    configuration folder, which is CLAUDE_CONFIG_DIR when that is set, else `.claude` in `home`.
    An empty value counts as not set and a relative one is taken as written, as Core's
    memory-lesson hook takes them (its `config_dir`)."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "projects"


def _find_session_dir(repo_root, projects_base):
    """Return the projects/<encoded> dir for repo_root, or None.

    For each name of _session_dir_names in turn, tries an exact match first, then a
    case-insensitive scan so a Windows drive-letter casing diff (Path.resolve() yields 'C:\\…' but
    the on-disk dir is 'c--…') still resolves. The folder is found by name only: _borrowed_folder
    says whether one found by the second name is repo_root's own.
    """
    for enc in _session_dir_names(repo_root):
        cand = projects_base / enc
        if cand.is_dir():
            return cand
        if projects_base.is_dir():
            for d in projects_base.iterdir():
                if d.is_dir() and d.name.casefold() == enc.casefold():
                    return d
    return None


def _first_recorded_cwd(transcript):
    """The first working directory a transcript's records carry (for a main thread, the root
    note_cwd keeps), or None when none carries one or the file cannot be read."""
    for obj in iter_jsonl(transcript):
        started = _record_cwd(obj)
        if started is not None:
            return started
    return None


def _recorded_starts(folder, cwd):
    """What the main-session transcripts in folder record as the first working directory they carry:
    (True, None) when one of them records cwd, else (False, the first one recorded, or None when
    none records any). Only an ordinary file is opened: a named pipe would wait for a writer."""
    elsewhere = None
    for transcript in sorted(folder.glob("*.jsonl")):
        started = _first_recorded_cwd(transcript) if transcript.is_file() else None
        if started is not None and _is_same_dir(Path(started), cwd):
            return True, None
        elsewhere = elsewhere or started
    return False, elsewhere


def _borrowed_folder(folder, cwd):
    """Why the session folder found for cwd is not shown to be cwd's own, or None when it is.

    A folder found by the first name (_encode_repo_path's) is never refused; it may be a twin's,
    and _derive_session_dir warns of that. One found only by the second name may be another
    directory's (the comment above), so it is cwd's own only when a main-session transcript in it
    records cwd as the first working directory it carries. When none of them records one, nothing
    shows whose the folder is, and it is refused as well: the derivation then does what it did
    before the second name existed, so no folder found before is lost and no other directory's
    sessions are read.
    """
    if folder.name.casefold() == _encode_repo_path(cwd).casefold():
        return None
    started_here, elsewhere = _recorded_starts(folder, cwd)
    if started_here:
        return None
    if elsewhere is not None:
        return (
            "holds no readable session that records this directory as the one it started in "
            "(those that record one started in another one)"
        )
    return "holds no readable session that records the directory it started in"


def _is_same_dir(a, b):
    """True when two paths name the same directory (case, links and short names aside)."""
    try:
        return a.samefile(b)
    except (OSError, ValueError):  # not there, or no path: compare the paths as written
        return a == b


def _derive_session_dir(cwd=None, home=None):
    """Derive the Claude session dir of the project this run was started in, from the WORKING
    DIRECTORY.

    The working directory must be the project root (the directory Claude Code was launched in): a
    session whose shell has moved into a repository below that folder derives the repository's
    folder and finds no session, so pass the launch folder's session dir as the first argument. It
    must have a session folder of its own in _projects_dir, found by _find_session_dir:
    the folder is the proof that Claude Code ran there. The script's own location is not used. An
    installed plugin sits under the home directory's .claude/, so a walk up from it ends at the home
    directory and either finds no folder or finds the home directory's, which holds everything ever
    started there and is not one project's corpus. Refused, with exit status 1 and a message that
    asks for the session dir as the first argument, and never guessed:
      * the home directory, even when a session folder for it exists;
      * a directory with no folder of its own: below the project root, beside it, a launch
        directory that is not the project root, or a folder Claude Code never ran in;
      * a directory whose folder is found only by the second name of _session_dir_names, when no
        session in it records that directory as the one it started in (_borrowed_folder).
    Used, with one warning line on stderr: a folder found by the first name when its sessions record
    only other directories as the one they started in. It is another directory's folder or that of a
    project that was moved, and the two look the same.
    CLAUDE_PROJECT_DIR is not set in tool calls, so it cannot stand in for the working directory.
    `cwd` and `home` default to the process's own; they exist so that a test patches neither.
    """
    cwd = Path.cwd() if cwd is None else Path(cwd)
    home = Path.home() if home is None else Path(home)
    projects_base = _projects_dir(home)
    is_home = _is_same_dir(cwd, home)
    found = None if is_home else _find_session_dir(cwd, projects_base)
    borrowed = None if found is None else _borrowed_folder(found, cwd)
    if found is None or borrowed is not None:
        avail = (
            sorted(p.name for p in projects_base.iterdir() if p.is_dir())
            if projects_base.is_dir()
            else []
        )
        if is_home:
            why = (
                "it is the home directory, and a session folder for the home directory is never "
                "used silently"
            )
        elif borrowed is not None:
            why = (
                "the session folder found for it, named with a dash for every character but an "
                f"ASCII letter or digit ({found}), {borrowed}; "
                "it must be the project root, the directory Claude Code was launched in"
            )
        else:
            looked = " or ".join(str(projects_base / name) for name in _session_dir_names(cwd))
            why = (
                f"no session folder is named for it (looked for {looked}); it must be the "
                "project root, the directory Claude Code was launched in"
            )
        raise SystemExit(
            "ERROR: could not derive the Claude session dir.\n"
            f"  working dir: {cwd}\n"
            f"  why:         {why}\n"
            f"  available:   {avail or '(none)'}\n"
            "  Pass the session dir explicitly as the first argument."
        )
    # One found by the second name got here because a session in it started in cwd.
    started_here, elsewhere = _recorded_starts(found, cwd)
    if not started_here and elsewhere is not None:
        print(
            "WARNING: the session folder may be another directory's: no session in it records this "
            f"directory as the one it started in, and one records {elsewhere!r}. Unless this "
            "project was moved from there, the sessions read are not its own.",
            file=sys.stderr,
        )
    return found


# --- date pre-scan (v4) -----------------------------------------------------------------------
def prescan_date_range(jsonl_path):
    """Cheaply estimate a session's (first_ts, last_ts) without a full parse.

    Reads the first PRESCAN_HEAD_LINES lines and the last PRESCAN_TAIL_BYTES bytes, extracting
    ISO timestamps by regex. Returns (first, last) — either may be None when undeterminable
    (the caller must then FULL-PARSE the session; never silently skip). JSONL lines are appended
    chronologically, but to be safe we take min(head matches) and max(tail matches).
    """
    head_ts, tail_ts = [], []
    try:
        with open(jsonl_path, encoding="utf-8", errors="replace") as fh:
            for _ in range(PRESCAN_HEAD_LINES):
                line = fh.readline()
                if not line:
                    break
                head_ts.extend(TIMESTAMP_RE.findall(line))
                if head_ts:
                    break
        size = jsonl_path.stat().st_size
        with open(jsonl_path, "rb") as fh:
            fh.seek(max(0, size - PRESCAN_TAIL_BYTES))
            tail = fh.read().decode("utf-8", errors="replace")
        tail_ts = TIMESTAMP_RE.findall(tail)
    except OSError:
        return None, None
    return (min(head_ts) if head_ts else None), (max(tail_ts) if tail_ts else None)


# --- deep-dive candidate selection (v4) --------------------------------------------------------
def select_deep_dive(sessions):
    """Deterministic Phase-3 selection: qualify by toolUse/userMsgs, rank, cap at DEEP_DIVE_CAP."""
    qualifiers = [
        s
        for s in sessions
        if s["counts"]["toolUse"] >= DEEP_DIVE_TOOLUSE_MIN
        or s["counts"]["userMsgs"] >= DEEP_DIVE_USERMSGS_MIN
    ]
    ranked = sorted(
        qualifiers,
        key=lambda s: (-s["counts"]["toolUse"], -s["transcriptBytes"], s["sessionId"]),
    )
    selected = [
        {
            "sessionId": s["sessionId"],
            "transcriptPath": s["transcriptPath"],
            "toolUse": s["counts"]["toolUse"],
            "userMsgs": s["counts"]["userMsgs"],
            "transcriptBytes": s["transcriptBytes"],
        }
        for s in ranked[:DEEP_DIVE_CAP]
    ]
    over_cap = [
        {"sessionId": s["sessionId"], "toolUse": s["counts"]["toolUse"]}
        for s in ranked[DEEP_DIVE_CAP:]
    ]
    return {
        "selectionRule": (
            f"toolUse>={DEEP_DIVE_TOOLUSE_MIN} OR userMsgs>={DEEP_DIVE_USERMSGS_MIN}; "
            f"rank toolUse desc, transcriptBytes desc, sessionId; top {DEEP_DIVE_CAP}"
        ),
        "selected": selected,
        "overCap": over_cap,
    }


def select_subagent_deep_dive(sessions):
    """Deterministic Phase-3b selection over emitted high-signal sub-agent transcripts.

    The rank reads the errors outside `environment` first, so an agent the harness stopped or
    refused, however often, follows one with an error of its own; then errorCount (every class),
    bytes and file, which is the whole rank when no agent has an `environment` error.
    Candidates are taken in rank order with a soft limit per parent session: a parent's
    candidates past SUBAGENT_DEEPDIVE_PER_PARENT_CAP wait while any other candidate remains, and
    a slot still free after that pass is filled from the ones that waited, in rank order. Both
    lists come out in rank order, so the limit decides who is picked, not how the lists read.
    """
    pool, own = [], []  # each candidate, and its count of errors outside `environment`
    for s in sessions:
        for hs in s["subAgents"].get("highSignal", []):
            errors = hs.get("errorsByCategory", {})
            own.append(_errors_outside_environment(errors))
            pool.append(
                {
                    "parentSessionId": s["sessionId"],
                    "file": hs["file"],
                    "transcriptPath": hs["transcriptPath"],
                    "errorCount": sum(errors.values()),
                    # `bytes` = raw source size (also the rank key, unchanged);
                    # `emittedBytes` = what the analyst will actually read. Both are carried
                    # so a Phase-3b spawn prompt can state the real read budget.
                    "bytes": hs.get("bytes", 0),
                    "emittedBytes": hs.get("emittedBytes", 0),
                }
            )
    order = sorted(
        range(len(pool)),
        key=lambda i: (
            -own[i],
            -pool[i]["errorCount"],
            -pool[i]["bytes"],
            pool[i]["file"],
        ),
    )
    ranked = [pool[i] for i in order]
    taken_per_parent = defaultdict(int)
    picked, waiting = [], []  # positions in `ranked`
    for position, p in enumerate(ranked):
        if len(picked) == SUBAGENT_DEEPDIVE_CAP:
            break
        parent = p["parentSessionId"]
        if taken_per_parent[parent] >= SUBAGENT_DEEPDIVE_PER_PARENT_CAP:
            waiting.append(position)
        else:
            taken_per_parent[parent] += 1
            picked.append(position)
    picked += waiting[: SUBAGENT_DEEPDIVE_CAP - len(picked)]
    chosen = set(picked)
    return {
        "selectionRule": (
            f"all emitted high-signal sub-agents; rank errors outside environment desc, "
            f"errorCount desc, bytes desc, file; "
            f"top {SUBAGENT_DEEPDIVE_CAP}; at most {SUBAGENT_DEEPDIVE_PER_PARENT_CAP} per "
            f"parent session while others remain"
        ),
        "selected": [p for position, p in enumerate(ranked) if position in chosen],
        "overCap": [
            {k: p[k] for k in ("parentSessionId", "file", "errorCount")}
            for position, p in enumerate(ranked)
            if position not in chosen
        ],
    }


# --- main ------------------------------------------------------------------------------------
def check_file(path, unreadable_is_leak=True, own=()):
    """Run LEAK_PATTERNS over one file (v4 — the Phase-6 report-privacy gate), and look for
    e-mail addresses that redact() would mask, other than those in `own`.

    Same code path as the --self-check artifact gate. Returns a list of leak descriptions.
    The CLI gate treats an unreadable target as a failure (fail-closed); self_check keeps its
    historical skip-on-OSError behavior via unreadable_is_leak=False.
    """
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [f"{path}: unreadable ({exc})"] if unreadable_is_leak else []
    readings = [text]
    if "\\_" in text:
        # Of the lines that hold one: no other line reads differently, and a large file has few.
        lines = "\n".join(line for line in text.split("\n") if "\\_" in line)
        readings.append(_ESCAPED_UNDERSCORE_RE.sub("_", lines))
    leaks = []
    for pat in LEAK_PATTERNS:
        # finditer, not search: `search` stops at the first hit, so a single allow-listed
        # documentation example at the top of a file would mask a real key further down.
        for m in (m for reading in readings for m in pat.finditer(reading)):
            hit = m.group(0)
            if hit in DOC_EXAMPLE_ALLOWLIST:
                continue
            leaks.append(
                f"{Path(path).name}: matched /{pat.pattern[:40]}/ -> {hit[:30]}"
            )
            break  # one finding per pattern is enough to fail the gate
    left = [start for start, _, _, address in _addresses(text) if address not in own]
    if left:  # the line, never the address: what is printed here lands in the next transcript
        line = text.count("\n", 0, left[0]) + 1
        leaks.append(f"{Path(path).name}: {len(left)} e-mail address(es), first in line {line}")
    return leaks


def self_check(output_dir, *folders):
    """Grep emitted artifacts for high-confidence secret shapes and for e-mail addresses. One in
    the path of the output folder or of another of the run's own `folders` is no leak: the
    aggregate holds those paths as they are, and a synced folder can be named after its owner.

    Returns `(leaks, files_scanned)`. The count is not decoration: a bare "0 leaks" cannot be
    distinguished from a gate that scanned nothing — an empty output dir, a `sessions/` tree that
    never materialised, or a path list that silently missed every emitted file all print exactly
    the same clean result. Callers must report the denominator beside the zero.
    """
    leaks = []
    scanned = 0
    folders = (output_dir.resolve(), *folders)
    own = {address for folder in folders for *_, address in _addresses(str(folder))}
    for path in [
        output_dir / "aggregate.json",
        # The interaction digest quotes USER MESSAGES verbatim, so it is the highest-risk
        # artifact this script emits and must never be outside the gate. Any new emitted file
        # belongs in this list — omission here is silent (the run still prints PASSED).
        output_dir / "interaction-digest.md",
        *(
            (output_dir / "sessions").rglob(
                "*.md"
            )  # rglob → also scans emitted sub-agent dirs
            if (output_dir / "sessions").is_dir()
            else []
        ),
    ]:
        if path.is_file():
            scanned += 1
            leaks.extend(check_file(path, unreadable_is_leak=False, own=own))
    return leaks, scanned


# --- session-scoped interaction digest -------------------------------------------------------
# `task-learnings` fires once per task and needs ONE session measured, not the 14-day corpus the
# retrospective walks. Two rules live HERE rather than in the calling skill, because prose in a
# SKILL.md cannot enforce them:
#
#   * Ambiguous "current session" FAILS CLOSED (exit 4). This checkout routinely runs parallel
#     sessions, so newest-mtime alone can silently select somebody ELSE's transcript — and the
#     resulting learnings entry would be confidently about work this session never did.
#   * The re-read threshold is a PARAMETER with a measured default, not a magic number.
#
# Threshold provenance (measured 2026-08-14, 90 sessions / 85 substantial): a re-read count of
# exactly 3 is the MODE (63 of 137 occurrences, 46%) and is most likely AGENTS.md-mandated
# read->edit->re-read COMPLIANCE, not thrash — the extractor never records a count below 3, so a
# ">=2 occurrences" filter is vacuous here. Session yield by threshold: 73% @>=3, 54% @>=4,
# 42% @>=5, 31% @>=6, 18% @>=8, 8% @>=10. The data localizes the honest cut to 4-8 and does not
# pick one value inside it, which is exactly why this is tunable rather than hardcoded.
DEFAULT_REREADS_MIN = 6
CURRENT_AMBIGUITY_WINDOW_S = 180
DIGEST_USER_MSG_CAP = 40
DIGEST_USER_MSG_CHARS = 220
DIGEST_MIN_OCCURRENCES = 2

# Injected machinery that arrives on the USER channel but is not the human speaking: skill
# bodies, task notifications, command wrappers, plain-text harness notices. Measured on a live
# session, 4 of 10 "user messages" were this noise (two skill payloads, one task-notification,
# one more skill payload) — enough to make the re-ask read useless, since a reader would be
# scanning skill prose.
#
# Deliberately SEPARATE from SYSTEM_PREFIXES rather than widening it: that tuple feeds
# is_real_user_text(), which drives counts.userMsgs and therefore deepDiveCandidates selection
# for the WHOLE retrospective — widening it would silently shift every session's metrics and
# change which sessions get deep-dived. This layer applies to the digest only.
#
# Which records are the operator is decided by operator_turn_text: a record with an origin stamp is
# told apart by the stamp, because a prefix cannot do it (the blanket "<" below also matches a
# pasted block the operator sent). This list still decides for a record with no stamp, and the
# sweep reads the same prefixes off the digest it is given.
#
# Mirrors SKIP_PREFIX in sweep_user_corrections.py (session-retrospective, in the learning pack; same noise class).
# The two lists must move together; they are duplicated because the scripts are invoked as
# stand-alone files from the repo root and cannot import each other without path juggling.
# test_sweep_user_corrections.py imports both by path and fails when they differ as sets.
HARNESS_USER_PREFIXES = (
    "<",
    "Base directory for this skill",
    "ARGUMENTS:",
    "[Request interrupted",
    "Caveat:",
    # Plain-text events the harness injects on the user channel. In real transcripts each is
    # machine-marked (isMeta, isCompactSummary or a non-human origin), never operator typing:
    # the workflow-authoring reference header, the notice that a compacted session continues,
    # a message relayed from a peer session, and the stop notice a safety classifier leaves.
    "# Workflow authoring reference",
    "This session is being continued from a previous conversation",
    "Another Claude session sent a message",
    "Your response above was stopped by a safety classifier",
)


def _is_human_turn(text):
    """True if this user-channel text is the human speaking, not injected machinery."""
    return bool(text) and not text.lstrip().startswith(HARNESS_USER_PREFIXES)


def _session_identity(path):
    """Identity fields a CALLER CAN FALSIFY — not just an opaque id.

    The point is that a wrong pick is detectable: an operator who sees a first-message they
    never sent knows immediately that the wrong session was measured.
    """
    mtime = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    first = next(iter_operator_turns(path), "")
    return {
        "sessionId": path.stem,
        "lastActivity": mtime.isoformat(timespec="seconds"),
        "firstUserMessage": first[:120],
    }


def resolve_session_scope(session_dir, selector):
    """Resolve --session <id|current> to exactly ONE transcript, or exit non-zero."""
    files = sorted(session_dir.glob("*.jsonl"))
    if not files:
        print(f"ERROR: no session transcripts under {session_dir}", file=sys.stderr)
        sys.exit(2)

    if selector != "current":
        matches = [f for f in files if f.stem == selector]
        if not matches:
            matches = [f for f in files if f.stem.startswith(selector)]
        if not matches:
            print(f"ERROR: no session matching id '{selector}'", file=sys.stderr)
            sys.exit(2)
        if len(matches) > 1:
            print(
                f"ERROR: id prefix '{selector}' matches {len(matches)} sessions:",
                file=sys.stderr,
            )
            for f in matches:
                print(f"    {f.stem}", file=sys.stderr)
            sys.exit(2)
        return matches[0]

    newest = max(files, key=lambda p: p.stat().st_mtime)
    newest_mtime = newest.stat().st_mtime
    rivals = [
        f
        for f in files
        if f != newest
        and newest_mtime - f.stat().st_mtime <= CURRENT_AMBIGUITY_WINDOW_S
    ]
    if rivals:
        print(
            f"ERROR: cannot identify the CURRENT session — {len(rivals) + 1} transcripts were "
            f"written within {CURRENT_AMBIGUITY_WINDOW_S}s of each other.",
            file=sys.stderr,
        )
        print(
            "  Parallel sessions are routine in this checkout, so picking the newest here could "
            "measure another session's work. Re-run with an explicit --session <id>:",
            file=sys.stderr,
        )
        for f in [newest, *rivals]:
            ident = _session_identity(f)
            print(
                f"    {ident['sessionId']}  last={ident['lastActivity']}  "
                f"first={ident['firstUserMessage'][:60]!r}",
                file=sys.stderr,
            )
        sys.exit(4)
    return newest


def _repetition_signals(sess, rereads_min):
    """(re-reads, repeated commands, build/test loops, stale-read retries) of one session, each
    at the digest's threshold."""
    b = sess.get("behavior") or {}
    rereads = [r for r in (b.get("reReads") or []) if r.get("count", 0) >= rereads_min]
    cmds = [
        c
        for c in (b.get("repeatedCommands") or [])
        if c.get("count", 0) >= DIGEST_MIN_OCCURRENCES
    ]
    loops = list(b.get("buildTestLoops") or [])
    stale = b.get("staleReadEdits") or 0
    return rereads, cmds, loops, stale


def _signal_count(signals):
    rereads, cmds, loops, stale = signals
    return (
        len(rereads)
        + len(cmds)
        + len(loops)
        + (1 if stale >= DIGEST_MIN_OCCURRENCES else 0)
    )


def _session_header_lines(sess, ident, msgs):
    """The lines that say which session this is and how much happened in it."""
    return [
        f"- Session: `{ident['sessionId']}`",
        f"- Last activity: {ident['lastActivity']}",
        f"- Branch: {sess.get('gitBranch') or 'unknown'}",
        f"- Volume: {len(msgs)} operator turns, "
        f"{sess['counts']['toolUse']} tool calls, {sess.get('compactions', 0)} compaction(s)",
        # counts.userMsgs is every user-channel record that carries text, injected text included,
        # so it is not the number of operator turns above; it stays, labelled, because it drives
        # selection.
        f"- User-channel records: {sess['counts']['userMsgs']} (counts.userMsgs; includes skill, "
        "hand-back and compaction text, so it is not a count of operator turns)",
    ]


def _signal_lines(heading, signals, rereads_min):
    rereads, cmds, loops, stale = signals
    L = [heading, ""]
    if rereads or cmds or loops or stale >= DIGEST_MIN_OCCURRENCES:
        for r in rereads:
            L.append(f"- re-read x{r['count']}: `{r.get('file', '?')}`")
        for c in cmds:
            L.append(f"- repeated command x{c['count']}: `{c.get('cmd', '?')}`")
        for lp in loops:
            L.append(f"- build/test loop: `{lp}`")
        if stale >= DIGEST_MIN_OCCURRENCES:
            L.append(f"- stale-read edit retries: {stale}")
    else:
        L.append(
            f"_None at or above the thresholds (re-read >={rereads_min}, others >={DIGEST_MIN_OCCURRENCES})._"
        )
    L.append("")
    return L


def _error_class_lines(heading, classes, none_line):
    """The main thread's error classes that qualify, most frequent first, and the note on how
    they were classified."""
    L = [heading, ""]
    if classes:
        L.extend(
            f"- {cat}: {n}" for cat, n in sorted(classes.items(), key=lambda kv: -kv[1])
        )
        L.append("")
        L.append(
            "> Classified by ORIGIN TOOL, which is content-blind by design. `environment` is "
            "the exception: calls the harness or a hook refused or stopped (by shape in "
            "aggregate.json `environmentShapes`), so give the rule a home, not an agent-quality "
            "count. Other harness-generated failures (hook denials, permission-stream aborts) "
            "still land in behavioral buckets and inflate these counts — decompose before "
            "treating any of this as an agent-quality finding."
        )
    else:
        L.append(none_line)
    L.append("")
    return L


def _subagent_lines(heading, sub, classes):
    """The sub-agent block of one session: the helpers walked (native and Workflow), how many
    failed, their environment refusals by shape, and each error class that qualifies with up to
    SUBAGENT_DIGEST_SAMPLES of its redacted samples. `sub` is the session's `subAgents`."""
    L = [heading, ""]
    count = sub.get("count", 0)
    if not count:
        L.append("_No sub-agent transcript under this session, native or Workflow._")
        L.append("")
        return L
    workflow = sub.get("workflowAgents", 0)
    L.append(
        f"- Walked: {count} ({count - workflow} native, {workflow} in Workflow runs), "
        f"{sub.get('agentsWithErrors', 0)} with errors"
    )
    shapes = sub.get("environmentShapes") or {}
    if shapes:
        L.append(
            "- Environment by shape: "
            + ", ".join(f"{shape}: {n}" for shape, n in shapes.items())
        )
    if not classes:
        L.append(f"- Error classes with {DIGEST_MIN_OCCURRENCES}+ occurrences: none")
        L.append("")
        return L
    samples = sub.get("errorSamples") or {}
    for cat, n in sorted(classes.items(), key=lambda kv: -kv[1]):
        L.append(f"- {cat}: {n}")
        for sample in (samples.get(cat) or [])[:SUBAGENT_DIGEST_SAMPLES]:
            flat = " ".join(str(sample).split())[:DIGEST_USER_MSG_CHARS]
            L.append(f"  - sample: {flat}")
    L.append("")
    L.append(
        "> The helpers' own results, classified as the main thread's are (by ORIGIN TOOL, "
        "content-blind; `environment` is a refusal or stop by the harness or a hook). The "
        "session that started a helper is the one that writes its lessons."
    )
    L.append("")
    return L


def _operator_turn_lines(heading, msgs, explain):
    L = [heading, ""]
    if explain:
        L.append(
            "Read these for RE-ASKS: the same request restated because the first attempt did not "
            "land. A re-ask needs >=2 occurrences to qualify, and paraphrase counts — no lexical "
            "marker exists, which is why this is a sequence to read and not a detector's output."
        )
        L.append("")
        L.append(
            "Operator turns only: typed messages, messages typed while the model was working, and "
            "the answers given to the question tool. Skill bodies, task notifications, hand-backs "
            "and compaction text are not listed."
        )
        L.append("")
    for i, t in enumerate(msgs[:DIGEST_USER_MSG_CAP], 1):
        flat = " ".join(t.split())[:DIGEST_USER_MSG_CHARS]
        L.append(f"{i}. {flat}")
    if len(msgs) > DIGEST_USER_MSG_CAP:
        L.append(f"…and {len(msgs) - DIGEST_USER_MSG_CAP} more (not shown).")
    L.append("")
    return L


def _qualifying(counts, shapes, minimum=DIGEST_MIN_OCCURRENCES):
    """The classes in `counts` seen `minimum` times or more. `environment` adds up unrelated
    rules (a refused sleep, a usage-limit stop, a gate denial), so it qualifies only when one
    of its shapes, counted in `shapes`, does: one of each is no pattern."""
    classes = {cat: n for cat, n in (counts or {}).items() if n >= minimum}
    if not any(n >= minimum for n in (shapes or {}).values()):
        classes.pop("environment", None)
    return classes


def _home_read_line(label, reads):
    """One thread's home reads by kind, beside the tool calls they were counted over, or the
    reason they were not counted."""
    if reads.get("status") != KNOWLEDGE_COUNTED:
        return f"- Home reads, {label}: not counted: {reads.get('reason')}"
    shell = reads.get("shellReads") or {}
    return (
        f"- Home reads, {label}: README {reads['readme']}, skill {reads['skill']}, "
        f"rule {reads['rule']}, over {reads['toolCalls']} tool calls; outside the project "
        f"root {reads['outsideRoot']}; shell reads: README {shell.get('readme')}, "
        f"skill {shell.get('skill')}, rule {shell.get('rule')}"
    )


def _flow_doc_lines(main, sub):
    """The line on the project's flow documents, by thread; none when nobody read or checked one."""
    counts = [reads.get("flowDocs") or {} for reads in (main, sub)]
    if not any(n for c in counts for n in c.values()):
        return []
    named = [f"read {c.get('reads', 0)}, checked {c.get('checks', 0)}" for c in counts]
    return [
        f"- Flow documents (`docs/flows/`): main thread {named[0]}; sub-agents {named[1]}"
    ]


def _skill_file_lines(main, sub):
    """The line that names the skills whose SKILL.md a session read, by thread; none when it read
    none, or the home reads were not counted."""
    counts = [reads.get("skillFiles") or {} for reads in (main, sub)]
    named = [", ".join(f"`{skill}` {n}" for skill, n in c.items()) for c in counts]
    if not any(named):
        return []
    return [
        f"- Skills whose SKILL.md was read: main thread {named[0] or 'none'}; sub-agents "
        f"{named[1] or 'none'} (followed, reviewed or edited: a read does not say which)"
    ]


def _rule_line(rule, main, sub):
    """One rule's line: its count on the main thread and in the sub-agents, and for a rootOnly
    rule the commands with no known place, or the reason it was not counted."""
    rid = rule.get("id")
    if rule.get("status") != KNOWLEDGE_COUNTED:
        return f"- `{rid}`: not counted: {rule.get('reason')}"
    counts = [(thread.get("counts") or {}).get(rid) for thread in (main, sub)]
    line = f"main thread {counts[0]}, sub-agents {counts[1]}"
    if not rule.get("rootOnly"):
        return f"- `{rid}`: {line}"
    lost = [(thread.get("unlocated") or {}).get(rid) for thread in (main, sub)]
    unlocated = f"unlocated: main thread {lost[0]}, sub-agents {lost[1]}"
    return f"- `{rid}` (root-only): {line}; {unlocated}"


def _rule_action_lines(main, sub):
    """The rule actions of one session (sessions[].knowledgeUse.ruleActions): the file and its
    number of rules, then each rule's line and up to two samples per thread; or the one line that
    says why no rule was counted. Both threads read the one file, so its status is the main
    thread's. The lines that are no rule's start with no bullet."""
    status = main.get("status")
    if status is None:
        return []
    if status == KNOWLEDGE_NOT_CONFIGURED:
        return [f"Rule actions: not configured: {main.get('reason')}"]
    if status != KNOWLEDGE_COUNTED:
        where = f" (`{main['file']}`)" if main.get("file") else ""
        return [f"Rule actions: not counted: {main.get('reason')}{where}"]
    rules = main.get("rules") or []
    size = f"{len(rules)} rule" + ("" if len(rules) == 1 else "s")
    L = [f"Rule actions from `{main.get('file')}` ({size}):"]
    for rule in rules:
        L.append(_rule_line(rule, main, sub))
        for label, thread in (("main thread", main), ("sub-agents", sub)):
            for sample in (thread.get("samples") or {}).get(rule.get("id")) or []:
                flat = " ".join(sample.split())[:DIGEST_USER_MSG_CHARS]
                L.append(f"  - sample, {label}: {flat}")
    return L


def _knowledge_use_lines(heading, use):
    """The Knowledge use block of one session (sessions[].knowledgeUse): its home reads by kind,
    on the main thread and in the sub-agents, then each rule's count. A status other than counted
    prints its reason and never a number."""
    use = use or {}
    homes = use.get("homeReads") or {}
    actions = use.get("ruleActions") or {}
    L = [heading, ""]
    root = (homes.get("main") or {}).get("root")
    if root:
        L.append(
            f"- Project root: `{root}` (the first working directory recorded, or this run's "
            "project when that lies below it)"
        )
    L.append(_home_read_line("main thread", homes.get("main") or {}))
    L.append(_home_read_line("sub-agents", homes.get("subAgents") or {}))
    L.extend(_skill_file_lines(homes.get("main") or {}, homes.get("subAgents") or {}))
    L.extend(_flow_doc_lines(homes.get("main") or {}, homes.get("subAgents") or {}))
    rules = _rule_action_lines(
        actions.get("main") or {}, actions.get("subAgents") or {}
    )
    if rules:
        L.append("")
        L.extend(rules)
    L.append("")
    L.append(
        "> Report-only, beside the error classes and never in them. A home read is a Read of a "
        "README inside the project (not the root's own), a skill file, or a file under "
        "`.claude/rules/`; such files read elsewhere are counted apart, and a shell read verb "
        "is counted apart again. Each home count is a floor. A rule counts each shell command "
        "it matches once, and a root-only rule only inside the project its file is in; a rule's "
        "count can miss a shape or take one in: see `knowledgeUse` in "
        "extractor-output-schema.md."
    )
    L.append("")
    return L


def write_interaction_digest(output_dir, sess, jsonl_path, rereads_min):
    """Write the per-task interaction digest that `task-learnings` Step 0 reads.

    Counted signals are computed here. RE-ASKS ARE DELIBERATELY NOT DETECTED: a re-ask is the
    same request restated in different words, and unlike a correction (which has lexical markers
    — "wrong", "no,", "actually" — that sweep_user_corrections.py greps) it has no marker at all.
    A token-overlap similarity score both false-positives on shared domain vocabulary and misses
    terse restatements. So this emits the user-message SEQUENCE and the reader classifies by
    reading it — judgment where judgment belongs.

    The sub-agent block carries what the session's helpers did, native and Workflow alike: the
    lessons of work a session handed off are this session's to write, and before the block they
    reached aggregate.json only, which this step never reads.
    """
    signals = _repetition_signals(sess, rereads_min)
    rereads, cmds, loops, stale = signals
    errors = _qualifying(sess.get("errorsByCategory"), sess.get("environmentShapes"))
    sub = sess.get("subAgents") or {}
    sub_errors = _qualifying(sub.get("errorsByCategory"), sub.get("environmentShapes"))
    msgs = list(iter_operator_turns(jsonl_path))

    signal_count = _signal_count(signals)
    gate = "SIGNAL" if signal_count or errors or sub_errors else "NO SIGNAL"
    ident = _session_identity(jsonl_path)

    L = []
    L.append(f"# Interaction digest — session {ident['sessionId'][:8]}")
    L.append("")
    L.extend(_session_header_lines(sess, ident, msgs))
    L.append(
        f"- Re-read threshold applied: >={rereads_min} (see DEFAULT_REREADS_MIN provenance)"
    )
    L.append(f"- Gate: {gate}")
    L.append("")
    L.extend(_signal_lines("## Counted repetition signals", signals, rereads_min))
    L.extend(
        _error_class_lines(
            "## Agent error classes (>=2 in this session)",
            errors,
            "_None with 2+ occurrences._",
        )
    )
    L.extend(_subagent_lines("## Sub-agents (>=2 in this session)", sub, sub_errors))
    L.extend(_knowledge_use_lines("## Knowledge use", sess.get("knowledgeUse")))
    L.extend(
        _operator_turn_lines(
            f"## User-message sequence ({len(msgs)} total, first {DIGEST_USER_MSG_CAP} shown)",
            msgs,
            explain=True,
        )
    )
    L.append("## Rules for anything written from this digest")
    L.append("")
    L.append(
        f"1. A candidate needs **>={DIGEST_MIN_OCCURRENCES} occurrences in THIS session**. One event is not a pattern."
    )
    L.append("2. **At most 2 entries per task.** Rank and drop the rest.")
    L.append(
        "3. Every count and quote you write **must be locatable in this file**. If it is not here, discard the claim — do not soften it."
    )
    L.append(
        "4. Cross-SESSION patterns are `session-retrospective`'s job, not this one. Report only what this session proves."
    )
    L.append("")

    path = Path(output_dir) / "interaction-digest.md"
    _write_lf(path, "\n".join(L))
    print(
        f"Wrote {path} — gate={gate}, "
        f"{signal_count} repetition signal(s), {len(errors)} error class(es), "
        f"{len(sub_errors)} sub-agent error class(es), {len(msgs)} operator turns",
        file=sys.stderr,
    )
    return path


# --- task mode: every session of one task, and nothing else ------------------------------------
# A task carried across a hand-off chain is measured as one: the sessions its hand-offs list on
# their `Sessions:` line, with every helper those sessions started (native and Workflow), and not a
# session of any other task, even one that ran beside it. The ids are the evidence set, so nothing
# here guesses one: `current` is refused, an id is matched by the exact name of a transcript in the
# ONE session folder this run reads (never by prefix, never in another project's folder on an id's
# say-so), and an id that cannot be measured is reported with its reason and never dropped. A
# listed session with no operator turn is measured all the same: its helpers did work.
#
# A hand-off is read as the kit's lint reads it (lemmi_ai_kit.checks: parse_handoff_ledger and
# handoff_session_ids): the header block is every line above the first `## ` heading, HTML
# comments blanked with their newlines kept, fenced lines skipped; a line is a ledger line when it
# starts with its key and a colon, its value is the rest of the line stripped, and a line written
# twice has no value. This file runs stand-alone and imports nothing of the kit, so the rule is
# restated here, and tests/test_handoff_ledger_agreement.py holds the two readers equal on the same
# notes. Each pattern below reads a line of many spaces in linear time: the lines are another
# session's text. Comments are blanked by a scan, not a pattern: `<!--.*?-->` scans to the end of
# the text again for every opener after the last closer, so its time grew with the square of them.
HANDOFF_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
HANDOFF_SECTION_RE = re.compile(r"^## (.+)$")
HANDOFF_LEDGER_KEYS = ("Task", "Sessions")
# The selector that picks a session by file time: a guess, so task mode refuses it.
CURRENT_SELECTOR = "current"
# Exit status of a run in which a listed session could not be measured; the digest is kept.
EXIT_UNMEASURED = 5
UNMEASURED_NO_TRANSCRIPT = "no transcript in this project's session folder"
UNMEASURED_UNREADABLE = "transcript unreadable"
UNMEASURED_PROCESSING_ERROR = "processing error"
# How many redacted samples the sub-agent block quotes for one class (the session carries 3).
SUBAGENT_DIGEST_SAMPLES = 2


def _blank_handoff_comments(text):
    """The text with every HTML comment blanked and its newlines kept, as the kit's lint blanks
    it (lemmi_ai_kit.checks: blank_html_comments): a comment runs from `<!--` to the first `-->`
    that starts after it, and an opener with no closer after it is left as text. Once no closer
    follows an opener none follows a later one, so each character is passed a bounded number of
    times."""
    parts = []
    position = 0
    while True:
        opener = text.find("<!--", position)
        if opener == -1:
            break
        closer = text.find("-->", opener + 4)
        if closer == -1:
            break
        parts.append(text[position:opener])
        parts.append("\n" * text.count("\n", opener, closer))
        position = closer + 3
    parts.append(text[position:])
    return "".join(parts)


def read_handoff_ledger(text):
    """{'Task': value or None, 'Sessions': value or None} from a hand-off's header block, read
    as the kit's lint reads it (see the comment above). None: no such line, or two."""
    text = _blank_handoff_comments(text)
    found = {key: [] for key in HANDOFF_LEDGER_KEYS}
    fenced = False
    for line in text.splitlines():
        if HANDOFF_FENCE_RE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        if HANDOFF_SECTION_RE.match(line):
            break
        for key in HANDOFF_LEDGER_KEYS:
            if line.startswith(f"{key}:"):
                found[key].append(line[len(key) + 1 :].strip())
                break
    return {key: (v[0] if len(v) == 1 else None) for key, v in found.items()}


def ledger_session_ids(sessions):
    """The ids a `Sessions:` value lists, in order and each once; () for None. The ids are
    separated by commas and stripped, and an empty item is skipped."""
    if sessions is None:
        return ()
    return tuple(
        dict.fromkeys(item.strip() for item in sessions.split(",") if item.strip())
    )


def _refusal(message):
    """The exit of a refused task-mode run, for the caller to raise: a task's evidence set is
    named, never guessed, so a run that cannot name it says why, measures nothing and writes
    nothing (exit 2)."""
    print(
        f"ERROR: {message} No session was measured and nothing was written.",
        file=sys.stderr,
    )
    return SystemExit(2)


def resolve_task_scope(selectors, notes):
    """The evidence set of a task-mode run: {'task': slug or None, 'ids': (...), 'notes': [...]}.

    The ids are the --session values in the order given, then each hand-off's Sessions ids, each
    id once. Exits 2 before anything is written on `current`, on a hand-off that does not exist
    or cannot be read, on one with no single Sessions line or no id on it, and on hand-offs that
    name different tasks: one run measures one task."""
    if CURRENT_SELECTOR in selectors:
        raise _refusal(
            f"`--session {CURRENT_SELECTOR}` is refused in task mode: it picks a session by file "
            "time, and a task's sessions are named by id."
        )
    ids = list(selectors)
    tasks = []
    for note in notes:
        path = Path(note)
        if not path.exists():
            raise _refusal(f"the hand-off {note} does not exist.")
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            raise _refusal(
                f"the hand-off {note} cannot be read ({type(exc).__name__})."
            ) from None
        ledger = read_handoff_ledger(text)
        if ledger["Sessions"] is None:
            raise _refusal(
                f"the hand-off {note} has no Sessions line in its header block (above the first "
                "`## ` heading, outside comments and fences), or has two; a v3 hand-off lists "
                "every session of its task there, and none is guessed in its place."
            )
        listed = ledger_session_ids(ledger["Sessions"])
        if not listed:
            raise _refusal(
                f"the Sessions line of the hand-off {note} lists no session id."
            )
        ids.extend(listed)
        if ledger["Task"] is not None and ledger["Task"] not in tasks:
            tasks.append(ledger["Task"])
    if len(tasks) > 1:
        raise _refusal(
            f"the hand-offs name {len(tasks)} tasks ({', '.join(tasks)}); one run measures one "
            "task."
        )
    ids = list(dict.fromkeys(ids))
    if CURRENT_SELECTOR in ids:
        raise _refusal(
            f"a hand-off lists `{CURRENT_SELECTOR}`, which is no session id."
        )
    return {
        "task": tasks[0] if tasks else None,
        "ids": tuple(ids),
        "notes": list(notes),
    }


def resolve_task_sessions(session_dir, ids):
    """([transcript], [(id, reason)]): each listed id's transcript, found by its exact file name
    in the listing of `session_dir` and nowhere else, or the reason it has none."""
    by_name = {f.stem: f for f in session_dir.glob("*.jsonl")}
    found, missing = [], []
    for sid in ids:
        path = by_name.get(sid)
        if path is None:
            missing.append((sid, UNMEASURED_NO_TRANSCRIPT))
            continue
        try:
            with open(path, "rb"):
                pass
        except OSError:
            missing.append((sid, UNMEASURED_UNREADABLE))
            continue
        found.append(path)
    return found, missing


def _drop_outputs(sessions_dir, sid):
    """Remove what process_session wrote for `sid`, so that a session it failed on, or one that is
    not in the run by its own records, leaves nothing in the outputs."""
    with contextlib.suppress(OSError):
        (sessions_dir / f"{sid}.md").unlink(missing_ok=True)
    shutil.rmtree(sessions_dir / "sub" / sid, ignore_errors=True)


def _shape_text(shapes):
    return ", ".join(f"{shape}: {n}" for shape, n in shapes.items() if n) or "none"


def _class_total_lines(label, totals, by_session):
    """One totals line for the classes that qualify across the task, each with its split by
    session, so that a count written from it can be found again in the sections below."""
    if not totals:
        return [f"- {label}: none"]
    L = [f"- {label}:"]
    for cat, n in sorted(totals.items(), key=lambda kv: -kv[1]):
        split = ", ".join(f"{sid8}: {k}" for sid8, k in by_session[cat])
        L.append(f"  - {cat}: {n} ({split})")
    return L


def write_task_digest(output_dir, task, sessions, inputs, unmeasured, rereads_min):
    """Write the task digest: one interaction digest for every session a task's hand-offs list.

    The header names the task and the listed ids; then come the totals over the measured
    sessions, the ids that were not measured with their reasons, and one section per measured
    session, oldest first, holding what a one-session digest holds, sub-agent block included. A
    class qualifies when it occurs twice or more across the task's sessions, the main threads and
    the helpers counted apart (`environment` when one of its shapes does), and each section lists
    its own session's count of it. `inputs`
    maps a session id to (identity, operator turns), read inside the run's per-file guard."""
    main_totals, sub_totals = defaultdict(int), defaultdict(int)
    main_by, sub_by = defaultdict(list), defaultdict(list)
    main_env = dict.fromkeys(ENVIRONMENT_SHAPES, 0)
    sub_env = dict.fromkeys(ENVIRONMENT_SHAPES, 0)
    turns = tools = compactions = walked = workflow = with_errors = 0
    for s in sessions:
        sid8 = s["sessionId"][:8]
        sub = s.get("subAgents") or {}
        for cat, n in (s.get("errorsByCategory") or {}).items():
            main_totals[cat] += n
            main_by[cat].append((sid8, n))
        for cat, n in (sub.get("errorsByCategory") or {}).items():
            sub_totals[cat] += n
            sub_by[cat].append((sid8, n))
        for shape, n in (s.get("environmentShapes") or {}).items():
            main_env[shape] = main_env.get(shape, 0) + n
        for shape, n in (sub.get("environmentShapes") or {}).items():
            sub_env[shape] = sub_env.get(shape, 0) + n
        turns += len(inputs[s["sessionId"]][1])
        tools += s["counts"]["toolUse"]
        compactions += s.get("compactions", 0)
        walked += sub.get("count", 0)
        workflow += sub.get("workflowAgents", 0)
        with_errors += sub.get("agentsWithErrors", 0)
    main_classes = _qualifying(main_totals, main_env)
    sub_classes = _qualifying(sub_totals, sub_env)
    signal_count = sum(
        _signal_count(_repetition_signals(s, rereads_min)) for s in sessions
    )
    gate = "SIGNAL" if signal_count or main_classes or sub_classes else "NO SIGNAL"
    slug = task["task"]

    L = [f"# Interaction digest — task {slug or '(not named)'}", ""]
    if slug:
        named_in = ", ".join(f"`{Path(note).name}`" for note in task["notes"])
        L.append(f"- Task: `{slug}`, from the `Task:` line of {named_in}")
    elif task["notes"]:
        L.append("- Task: not named: no hand-off given has a single `Task:` line")
    else:
        L.append("- Task: not named: the sessions were given by id, with no hand-off")
    L.append(
        f"- Sessions listed: {len(task['ids'])}: "
        + ", ".join(f"`{sid}`" for sid in task["ids"])
    )
    L.append(
        f"- Measured: {len(sessions)}, one section each below, oldest first; "
        f"unmeasured: {len(unmeasured)}"
        + (" (nothing in this file is about them)" if unmeasured else "")
    )
    L.append(
        f"- Re-read threshold applied: >={rereads_min} (see DEFAULT_REREADS_MIN provenance)"
    )
    L.append(f"- Gate: {gate}")
    L.append(
        "- Each user-message sequence lists operator turns only (typed messages, messages typed "
        "while the model was working, answers given to the question tool). Read them for "
        "RE-ASKS: the same request restated because the first attempt did not land; paraphrase "
        "counts, and no detector does this for you."
    )
    L.append("")
    L.append("## Totals across the measured sessions")
    L.append("")
    L.append(
        f"- Volume: {turns} operator turns, {tools} tool calls, {compactions} compaction(s)"
    )
    L.append(
        f"- Sub-agents: {walked} walked ({walked - workflow} native, {workflow} in Workflow "
        f"runs), {with_errors} with errors"
    )
    L.extend(
        _class_total_lines(
            "Agent error classes (>=2 across this task's sessions)",
            main_classes,
            main_by,
        )
    )
    L.extend(
        _class_total_lines(
            "Sub-agent error classes (>=2 across this task's sessions)",
            sub_classes,
            sub_by,
        )
    )
    L.append(
        f"- Environment by shape: main threads {_shape_text(main_env)}; "
        f"sub-agents {_shape_text(sub_env)}"
    )
    L.append("")
    L.append(f"## Unmeasured sessions ({len(unmeasured)})")
    L.append("")
    if unmeasured:
        L.extend(f"- `{sid}`: {reason}" for sid, reason in unmeasured)
        L.append("")
        L.append(
            "> Not read, so nothing here is about them and nothing written from this file may "
            "be. A session that ran in another project's folder is measured by a run of its own "
            "with that folder as the first argument."
        )
    else:
        L.append("_None: every listed session was measured._")
    L.append("")
    for s in sessions:
        ident, msgs = inputs[s["sessionId"]]
        sub = s.get("subAgents") or {}
        L.append(f"## Session {s['sessionId'][:8]}")
        L.append("")
        L.extend(_session_header_lines(s, ident, msgs))
        L.append("")
        L.extend(
            _signal_lines(
                "### Counted repetition signals",
                _repetition_signals(s, rereads_min),
                rereads_min,
            )
        )
        L.extend(
            _error_class_lines(
                "### Agent error classes (>=2 across this task's sessions)",
                {
                    cat: n
                    for cat, n in (s.get("errorsByCategory") or {}).items()
                    if cat in main_classes
                },
                "_None of the classes seen 2+ times across this task._",
            )
        )
        L.extend(
            _subagent_lines(
                "### Sub-agents (>=2 across this task's sessions)",
                sub,
                {
                    cat: n
                    for cat, n in (sub.get("errorsByCategory") or {}).items()
                    if cat in sub_classes
                },
            )
        )
        L.extend(_knowledge_use_lines("### Knowledge use", s.get("knowledgeUse")))
        L.extend(
            _operator_turn_lines(
                f"### User-message sequence ({len(msgs)} total, first {DIGEST_USER_MSG_CAP} shown)",
                msgs,
                explain=False,
            )
        )
    L.append("## Rules for anything written from this digest")
    L.append("")
    L.append(
        f"1. A candidate needs **>={DIGEST_MIN_OCCURRENCES} occurrences across this task's sessions**. One event is not a pattern."
    )
    L.append("2. **At most 2 entries per task.** Rank and drop the rest.")
    L.append(
        "3. Every count and quote you write **must be locatable in this file**. If it is not here, discard the claim — do not soften it."
    )
    L.append(
        "4. **Write nothing about an unmeasured session**: it was not read. Cross-TASK patterns are `session-retrospective`'s job, not this one. Report only what this task's sessions prove."
    )
    L.append("")

    path = Path(output_dir) / "interaction-digest.md"
    _write_lf(path, "\n".join(L))
    print(
        f"Wrote {path} — task {slug or '(not named)'}, gate={gate}, {len(sessions)} of "
        f"{len(task['ids'])} listed session(s) measured, {len(unmeasured)} unmeasured, "
        f"{len(main_classes)} error class(es), {len(sub_classes)} sub-agent error class(es)",
        file=sys.stderr,
    )
    return path


# --- kit usage (v10): sessions[].kitUsage --------------------------------------------------------
# What a session used of the kit, keyed by the registry ids of the Core plugin this script ships in
# (the manifest.toml beside the support CLI's package), counted beside the classes: no class, exit code, digest
# or other key moves. kit_usage_for_session is a pass of its own, run once per session after the
# walk: it reads the main transcript and every helper's again through iter_jsonl, so a repeated
# uuid is left out as the walk leaves it out, and it shares no state with the walk. Every object
# holds only non-zero counters, so a reader takes a missing one as 0.
#   * tools: each tool_use id once, from assistant records only, by thread: `main` (the session's
#     own transcript), `agent` (a helper the Agent tool started) and `workflow` (a helper under
#     subagents/workflows/, told apart as walk_subagents tells them). `main` equals toolsUsed but
#     when a tool_use id is written more than once (twice in one record, or in two records that
#     iter_jsonl both keeps: two uuids, or none), a block has no non-empty string name or a name
#     is no key (below), or a call is in a record a fork copied and the run kept (below): toolsUsed
#     counts every block by its name, a nameless one under "?", where a nameless block is an
#     unknown shape here and a name that is no key counts under `_other`.
#   * skills: each load by source. `operator` and `harness` are slash commands, read and told apart
#     as slashCommands[].by is but every one counted (slashCommands keeps 40); `model` is the Skill
#     tool on the main thread; `agent` and `workflow` are the Skill tool in a helper, its name
#     taken without one leading "/". A slash command is a load when the registry maps its name or
#     when the transcript's next user, assistant or system record does not begin with a built-in's
#     local output (LOCAL_COMMAND_OUTPUT): a built-in such as /context opens, ends and counts
#     nothing, and a skill or custom command, which expands into a prompt, is a load. Each load has
#     a span [calls, seconds, errors]: the tool calls after it, the seconds from the load's own
#     timestamp (the first stamped record after it when the load has none) to the latest record
#     (0 when no record of the span is stamped) and the results marked is_error,
#     up to the next operator
#     turn (operator_turn_text: a typed prompt or an answer; a task notification or a peer's message
#     is not one), the next load in the same transcript, or that transcript's end. The record that
#     ends a span is not in it. A helper's transcript holds no operator turn: only its next load or
#     its end ends a span there, and a helper's load never ends the main thread's span. The tokens
#     of the responses in each span are under spanTokens (the comment above KIT_API_QUANTITIES).
#   * exposure: the ids that skill_listing attachments name, once per session.
#   * mapping (map_kit_name): exact and case-sensitive, as Registry.lookup of lemmi_ai_kit.manifest
#     maps, which this script cannot import: a live name, then a live alias, then a retired name,
#     after one leading `lemmi-ai-kit-<pack>:` is stripped for every pack a skill row names. A
#     name the registry does not hold is counted under `unregistered`, bare, and one that is no key
#     (_kit_key, a skill name's rule) under `_other`; a Claude Code tool keeps its name. A registry
#     that cannot be read maps nothing: `registry` reads "not read" with a fixed reason, the loads
#     are kept by name in `skillsByName` (a name that is no key under `_other`), and no id-keyed key
#     is written.
#   * notCounted: records of a known type the pass cannot read (unknownShapes: a message content
#     of the wrong type, a tool_use block with no name, a Skill call whose skill is not a string, a
#     skill listing with no list of names; and each distinct `version` that does not fit
#     KIT_VERSION_RE, which ccVersions leaves out), records of a type in neither list below
#     (unknownTypes, by type name, a record with no type as NO_RECORD_TYPE), lines that are not a
#     JSON object, a valid JSON value that is not an object such as [1] included
#     (unreadableLines), and the number of distinct bare names under `unregistered`, counted
#     before the key rule sends some to `_other` (unmappedNames).
#   * A tool's name and an unknown type's name are keys by the program rule of _kit_key (part 2,
#     below): one that does not fit is counted under `_other` of the same map, uses added.
#   * A forked session's copies are not counted. Claude Code starts a fork's transcript with copies
#     of the records of the session it was forked from, each with a new uuid and FORKED_FROM, which
#     names the source session and record. The session that made a record counts its response, call,
#     load or result (in a fork of a fork not the source, which copied the record too), and the
#     usage table adds sessions up, so counting the copies too counted them twice.
#     A user or assistant record that carries FORKED_FROM, with any value but null, adds nothing:
#     no tool, load, span, command, token or load version, and it neither ends a span nor stamps
#     one. It is skipped whether or not the source's transcript is on disk, so a fork's figures do
#     not depend on which other transcripts are left, and a source recorded before its transcript
#     was deleted is never counted again through the fork; what the fork copied counts in the
#     record of the session that made it, or nowhere when that one was never recorded. An
#     attachment is still read, so a copied skill listing still gives the fork its exposure, and
#     every record's `version` still counts in ccVersions. The fork's folder also holds copies of
#     the source's helper transcripts. They lack the key and are told by the session they name
#     (copied_helper_record).
# A failure of the pass costs the session only its kitUsage key (process_session), and main lists
# the session in the aggregate's `unmeasured` as `unreadable` (unmeasured_sessions).
KIT_MANIFEST = Path("src", "lemmi_ai_kit", "assets", "manifest.toml")
# The key Claude Code writes on each record a fork copied from the session it was forked from.
FORKED_FROM = "forkedFrom"
KIT_PLUGIN_PREFIX = "lemmi-ai-kit-{}:"
REGISTRY_READ = "read"
REGISTRY_NOT_READ = "not read"
REGISTRY_ABSENT = "manifest absent"
REGISTRY_UNREADABLE = "manifest unreadable"
REGISTRY_NOT_TOML = "manifest not valid TOML"
REGISTRY_NO_SKILL_ROWS = "manifest holds no skill rows"
KIT_THREADS = ("main", "agent", "workflow")
LOAD_SOURCES = ("operator", "harness", "model", "agent", "workflow")
# What map_kit_name files a name under.
KIT_SKILL_ID = "id"
KIT_UNREGISTERED = "unregistered"
KIT_TOOL = "tool"
KIT_COMMAND = "command"
# map_kit_name's default kind; with KIT_COMMAND, the kind that _kit_key keys by the name rule
KIT_SKILL = "skill"
SKILL_TOOL = "Skill"
SKILL_LISTING = "skill_listing"
NO_RECORD_TYPE = "_no_type"
# A Claude Code version that ccVersions keeps: the ledger's version-string shape
# (lemmi_ai_kit.usage_ledger, _NAME_RE).
KIT_VERSION_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}")
# A skill name the model or the operator wrote becomes a key by the name rule of _kit_key (part 2,
# below); any other name is counted under KIT_OTHER_KEY.
# How a built-in slash command's local output begins: the system record (subtype local_command)
# of current builds and the user record of older ones (_local_command_output).
LOCAL_COMMAND_OUTPUT = ("<local-command-stdout>", "<local-command-stderr>")
# The record types the walk reads, and those it leaves alone on purpose: the ones its own comment
# names, the request blob its replay test plants, those a scan of a real store found (Claude Code
# 2.1.340 and 2.1.341, 2026-12-11) and those the kit-usage research's census of three stores
# skipped (isolation-latch, permission-mode, agent-name, pr-link, custom-title). Any other type
# is counted by name under notCounted.unknownTypes, so a type an upgrade renames shows up.
RECORD_TYPES_READ = frozenset(("user", "assistant", "attachment", "system", "ai-title"))
RECORD_TYPES_IGNORED = frozenset(
    (
        "last-prompt",
        "queue-operation",
        "file-history-snapshot",
        "file-history-delta",
        "mode",
        "permission-mode",
        "api-request",
        "api-request-blob",
        "api-request-route",
        "api-request-shape",
        "session-owner",
        "atis-latch",
        "isolation-latch",
        "tools-used",
        "cost-state",
        "agent-name",
        "custom-title",
        "pr-link",
        # Older builds' types, which process_session passes over as it passes over the rest.
        "summary",
        "progress",
    )
)
KNOWN_RECORD_TYPES = RECORD_TYPES_READ | RECORD_TYPES_IGNORED


def kit_registry_from_data(data):
    """The skill rows of a parsed manifest.toml as the pass maps by: {"ids": {name: id},
    "prefixes": (prefix, ...)}. Names are written as Registry._index writes them, weakest first,
    so that a live name wins over a live alias, which wins over a retired skill's name. A row
    whose name or id is not a string is left out; a manifest with no skill row raises
    ValueError."""
    rows = data.get("skills") if isinstance(data, dict) else None
    skills = [
        row
        for row in (rows if isinstance(rows, list) else [])
        if isinstance(row, dict)
        and isinstance(row.get("name"), str)
        and isinstance(row.get("id"), str)
    ]
    if not skills:
        raise ValueError(REGISTRY_NO_SKILL_ROWS)
    retired = data.get("retired")
    ids = {}
    for row in retired if isinstance(retired, list) else []:
        if (
            isinstance(row, dict)
            and row.get("kind") == "skill"
            and isinstance(row.get("name"), str)
            and isinstance(row.get("id"), str)
        ):
            ids[row["name"]] = row["id"]
    for row in skills:
        aliases = row.get("aliases")
        for alias in aliases if isinstance(aliases, list) else []:
            if isinstance(alias, str) and alias:
                ids[alias] = row["id"]
    for row in skills:
        ids[row["name"]] = row["id"]
    packs = sorted(
        {row["profile"] for row in skills if isinstance(row.get("profile"), str)}
    )
    return {
        "ids": ids,
        "prefixes": tuple(KIT_PLUGIN_PREFIX.format(p) for p in packs),
        "commands": _kit_command_ids(data),
    }


def _kit_command_ids(data):
    """{name: id} of the support CLI's subcommands in a parsed manifest.toml, written as the skills'
    are, weakest first: a retired command's name, then a live alias, then a live name. A row
    whose name or id is not a string is left out."""
    ids = {}
    retired = data.get("retired")
    for row in retired if isinstance(retired, list) else []:
        if (
            isinstance(row, dict)
            and row.get("kind") == KIT_COMMAND
            and isinstance(row.get("name"), str)
            and isinstance(row.get("id"), str)
        ):
            ids[row["name"]] = row["id"]
    rows = data.get("commands")
    commands = [
        row
        for row in (rows if isinstance(rows, list) else [])
        if isinstance(row, dict)
        and isinstance(row.get("name"), str)
        and isinstance(row.get("id"), str)
    ]
    for row in commands:
        aliases = row.get("aliases")
        for alias in aliases if isinstance(aliases, list) else []:
            if isinstance(alias, str) and alias:
                ids[alias] = row["id"]
    for row in commands:
        ids[row["name"]] = row["id"]
    return ids


def load_kit_registry():
    """(registry, None) from the manifest of the Core plugin this script ships in, three folders
    up, or (None, reason) when it cannot be read. The reason is a fixed phrase, never a path or
    the parser's own message. A copy fewer than four folders deep has no plugin three folders up
    (IndexError), which reads as an absent manifest."""
    try:
        with open(Path(__file__).parents[3] / KIT_MANIFEST, "rb") as fh:
            data = tomllib.load(fh)
    except (FileNotFoundError, IndexError):
        return None, REGISTRY_ABSENT
    except OSError:
        return None, REGISTRY_UNREADABLE
    except ValueError:  # tomllib.TOMLDecodeError, or bytes that are not UTF-8
        return None, REGISTRY_NOT_TOML
    try:
        return kit_registry_from_data(data), None
    except ValueError:
        return None, REGISTRY_NO_SKILL_ROWS


def map_kit_name(registry, name, kind="skill"):
    """Where a counted name is filed: (KIT_TOOL, name) for a Claude Code tool, which keeps its name
    and never maps; (KIT_SKILL_ID, id) for a skill name the registry holds; (KIT_UNREGISTERED,
    bare name) for one it does not, with its kit prefix stripped. A support-CLI
    subcommand (KIT_COMMAND) has no prefix: (KIT_SKILL_ID, its LAK-C id) or (KIT_UNREGISTERED,
    name)."""
    if kind == KIT_TOOL:
        return KIT_TOOL, name
    if kind == KIT_COMMAND:
        found = registry.get("commands", {}).get(name)
        return (KIT_SKILL_ID, found) if found else (KIT_UNREGISTERED, name)
    bare = name
    for prefix in registry["prefixes"]:
        if name.startswith(prefix):
            bare = name[len(prefix) :]
            break
    found = registry["ids"].get(bare)
    return (KIT_SKILL_ID, found) if found else (KIT_UNREGISTERED, bare)


def _kit_time(stamp):
    """A record's timestamp in seconds since the epoch, or None when it has none that parses."""
    if not isinstance(stamp, str):
        return None
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()


def _slash_command_name(block):
    """The command a slash-command text block names, read as the walk reads slashCommands: a text
    block that is not the operator's own text and holds <command-name>; else None."""
    text = block.get("text")
    if not isinstance(text, str) or is_real_user_text(text):
        return None
    found = COMMAND_NAME_RE.search(text)
    return found.group(1) if found else None


def _local_command_output(obj):
    """True for a record whose text block begins with a built-in slash command's local output
    marker (LOCAL_COMMAND_OUTPUT): a system record's own content, any other record's message."""
    content = obj.get("content") if obj.get("type") == "system" else None
    blocks = _record_blocks(content if content is not None else _message_content(obj))
    return any(
        isinstance(b, dict)
        and isinstance(b.get("text"), str)
        and b["text"].lstrip().startswith(LOCAL_COMMAND_OUTPUT)
        for b in blocks
    )


def _kit_helpers(jsonl_path):
    """(thread, path, run) for each helper transcript of a session, in walk_subagents' order. A
    Workflow agent's run is the folder directly under subagents/workflows/ that holds it, its run
    id (None for an agent with no such folder); any other helper's is None."""
    sub_root = jsonl_path.parent / jsonl_path.stem / "subagents"
    if not sub_root.is_dir():
        return []
    helpers = []
    for jf in sorted(sub_root.rglob(SUBAGENT_GLOB)):
        parts = jf.relative_to(sub_root).parts
        if parts[0] == SUBAGENT_WORKFLOWS_DIR:
            helpers.append(("workflow", jf, parts[1] if len(parts) > 2 else None))
        else:
            helpers.append(("agent", jf, None))
    return helpers


class _KitSpans:
    """The open span of one transcript: a load opens one and closes the one before it. A slash
    command the registry does not map is held until the transcript's next record shows whether it
    printed local output (not a load) or not (a load). The open span also sums the figures of the
    responses counted while it is open; closing it appends them to `figures`, a list parallel to
    `loads`."""

    def __init__(self, loads, figures):
        self.loads = loads  # the session's (source, name, span) list, in load order
        self.figures = figures  # each closed span's {quantity: n}, parallel to loads
        # [calls, errors, load's time, latest, out, sums] while a span is open
        self.span = None
        # (source, name, time) of a slash command not yet known to be a load
        self.held = None

    def open(self, source, name, when):
        self.settle(local=False)
        self.close()
        out = []
        self.loads.append((source, name, out))
        self.span = [0, 0, when, when, out, dict.fromkeys(KIT_TOKEN_KEYS, 0)]

    def hold(self, source, name, when):
        # A command after a command: the first printed nothing local, so it is a load.
        self.settle(local=False)
        self.held = (source, name, when)

    def settle(self, local):
        """Decide the held command: a built-in that printed local output opens, ends and counts
        nothing (its time is a record of the open span); any other command is a load."""
        if self.held is not None:
            source, name, when = self.held
            self.held = None
            if local:
                self.stamp(when)
            else:
                self.open(source, name, when)

    def stamp(self, when):
        # A record stamped before its load does not stretch the span backwards. A load with no
        # timestamp of its own starts its span at the first stamped record after it.
        if self.span is not None and self.held is None and when is not None:
            if self.span[2] is None:
                self.span[2] = when
            latest = self.span[3]
            self.span[3] = when if latest is None else max(latest, when)

    def call(self):
        if self.span is not None:
            self.span[0] += 1

    def error(self):
        if self.span is not None:
            self.span[1] += 1

    def add(self, figures):
        # A response's figures, counted at a record of this transcript, go to the span open then.
        if self.span is not None:
            _kit_add(self.span[5], figures)

    def close(self):
        if self.span is not None:
            calls, errors, start, latest, out, sums = self.span
            seconds = round(latest - start) if start is not None else 0
            out.extend((calls, seconds, errors))
            self.figures.append(sums)
            self.span = None


def _kit_assistant(obj, thread, tally, spans, id_to_tool, when):
    """Count one assistant record's tool calls and Skill loads."""
    content = _message_content(obj)
    if not isinstance(content, list):
        tally["shapes"] += 1
        return
    odd = False
    for b in content:
        if not isinstance(b, dict) or b.get("type") != "tool_use":
            continue
        name, tid = b.get("name"), b.get("id")
        if not isinstance(name, str) or not name:
            odd = True
            continue
        if isinstance(tid, str) and tid:
            if tid in tally["seen"]:
                continue
            tally["seen"].add(tid)
            id_to_tool[tid] = name
        tally["tools"][thread][name] += 1
        if name == SKILL_TOOL:
            inp = b.get("input")
            skill = inp.get("skill") if isinstance(inp, dict) else None
            # Any string is a load; a name that is no key is counted as KIT_OTHER_KEY.
            if isinstance(skill, str):
                source = "model" if thread == "main" else thread
                spans.open(source, skill.removeprefix("/"), when)
                continue
            odd = True
        spans.call()
    if odd:  # a record counts once, however many of its blocks could not be read
        tally["shapes"] += 1


def _kit_user(obj, main, tally, spans, when):
    """Count one user record's error results and, on the main thread, its slash commands."""
    content = _message_content(obj)
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    elif not isinstance(content, list):
        tally["shapes"] += 1
        return
    for b in content:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "tool_result" and b.get("is_error") is True:
            spans.error()
        elif main and b.get("type") == "text":
            name = _slash_command_name(b)
            if name:
                by = "operator" if _sent_by_operator(obj) else "harness"
                if tally["maps"](name):
                    spans.open(by, name, when)
                else:
                    spans.hold(by, name, when)


def _kit_thread(path, thread, tally, run=None):
    """Count one transcript of a session into `tally` (see the kit-usage comment); a Workflow
    agent's responses also into the figures of its run, `run` (_kit_helpers)."""
    main = thread == "main"
    unreadable = []
    id_to_tool = {}  # the main thread's tool_use ids, which pair an answer with its question
    spans = _KitSpans(tally["loads"], tally["spanFigures"])
    run_sums = (
        tally["shell"]["runTokens"].setdefault(run, dict.fromkeys(KIT_TOKEN_KEYS, 0))
        if thread == "workflow"
        else None
    )
    for obj in iter_jsonl(path, unreadable=unreadable):
        version = obj.get("version")
        if isinstance(version, str) and version:
            tally["versions"].add(version)
        otype = obj.get("type")
        when = _kit_time(obj.get("timestamp"))
        if not isinstance(otype, str) or otype not in KNOWN_RECORD_TYPES:
            tally["types"][otype if isinstance(otype, str) else NO_RECORD_TYPE] += 1
            spans.stamp(when)
            continue
        if otype in ("user", "assistant") and (
            obj.get(FORKED_FROM) is not None
            or (not main and copied_helper_record(obj, tally["session"]))
        ):
            # A fork's copy of a record another session made. That session counts the response,
            # its calls and its loads, and the table adds sessions up, so counting the copy here
            # too counted them twice. Skipped whether or not the source's transcript is on disk
            # (the kit-usage comment above KIT_MANIFEST).
            continue
        if spans.held is not None and otype in ("user", "assistant", "system"):
            spans.settle(local=_local_command_output(obj))
        # The record that ends a span is not in it: the span closes before the record is read,
        # and a load in the record closes it as it opens its own (_KitSpans.open).
        if (
            main
            and otype in ("user", "attachment")
            and operator_turn_text(obj, id_to_tool)
        ):
            spans.close()
        if otype == "assistant":
            # The response is counted before its tool blocks are read: a Skill call in it opens
            # its span after the response is counted, so the response belongs to the span open
            # before it, if any.
            figures = _kit_response(obj, thread, tally)
            spans.add(figures)
            if run_sums is not None:
                _kit_add(run_sums, figures)
            _kit_assistant(obj, thread, tally, spans, id_to_tool, when)
            _kit_shell_calls(obj, thread, tally)
        elif otype == "user":
            _kit_user(obj, main, tally, spans, when)
            _kit_shell_results(obj, tally)
            _kit_load_version(obj, tally)
        elif otype == "attachment":
            att = obj.get("attachment")
            if isinstance(att, dict) and att.get("type") == SKILL_LISTING:
                names = att.get("names")
                if isinstance(names, list):
                    tally["listed"].update(n for n in names if isinstance(n, str))
                else:
                    tally["shapes"] += 1
        spans.stamp(when)
    spans.settle(local=False)
    spans.close()
    tally["unreadable"] += len(unreadable)


def _kit_keyed(pairs):
    """{key: n} over (name, n) pairs, each name a key by the program rule of _kit_key, so names
    that fit no rule add their counts under KIT_OTHER_KEY; the keys sorted."""
    keyed = defaultdict(int)
    for name, n in pairs:
        keyed[_kit_key(name)] += n
    return dict(sorted(keyed.items()))


def _kit_loads(loads, figures, key_of):
    """{key: {"loads": {source: n}, "spans": [...], "spanTokens": {quantity: [n, ...]}}} over
    `loads` and `figures`, each load's span figures in the same order; a key from key_of(name)
    (None leaves the load out), the spans in load order, the keys sorted. spanTokens holds one
    list per quantity that is non-zero in some span, each as long as spans and in its order, and
    is left out when every quantity is 0 in every span."""
    out = {}
    for (source, name, span), sums in zip(loads, figures, strict=True):
        key = key_of(name)
        if key is None:
            continue
        entry = out.setdefault(
            key, {"loads": defaultdict(int), "spans": [], "sums": []}
        )
        entry["loads"][source] += 1
        entry["spans"].append(span)
        entry["sums"].append(sums)
    written = {}
    for key, entry in sorted(out.items()):
        written[key] = {
            "loads": {s: entry["loads"][s] for s in LOAD_SOURCES if entry["loads"][s]},
            "spans": entry["spans"],
        }
        lists = {
            quantity: [sums[quantity] for sums in entry["sums"]]
            for quantity in KIT_TOKEN_KEYS
        }
        span_tokens = {quantity: ns for quantity, ns in lists.items() if any(ns)}
        if span_tokens:
            written[key]["spanTokens"] = span_tokens
    return written


def kit_usage_for_session(jsonl_path):
    """sessions[].kitUsage of the session whose main transcript is `jsonl_path` (see the kit-usage
    comment above). It reads the transcripts itself and changes nothing the walk wrote."""
    registry, reason = load_kit_registry()
    tally = {
        "session": jsonl_path.stem,
        # Whether the registry maps a slash command's name: one it maps is a load at once.
        "maps": lambda name: (
            registry is not None and map_kit_name(registry, name)[0] == KIT_SKILL_ID
        ),
        "tools": {thread: defaultdict(int) for thread in KIT_THREADS},
        "seen": set(),  # tool_use ids counted so far, over every thread of the session
        "loads": [],  # (source, name, span) in load order: main first, then each helper
        "spanFigures": [],  # each load's span figures, {quantity: n}, parallel to loads
        "listed": set(),  # the names skill_listing attachments carry
        "versions": set(),
        "shapes": 0,
        "types": defaultdict(int),
        "unreadable": 0,
        "shell": _kit_shell_tally(),  # Bash and Workflow calls (see kit_shell_uses)
        # Tokens and load versions (the comment above KIT_API_QUANTITIES).
        "responses": set(),  # message ids met so far, over every thread of the session
        "tokens": {thread: {} for thread in KIT_THREADS},  # {thread: {model key: sums}}
        "unreadableUsage": 0,
        "loadVersions": defaultdict(lambda: defaultdict(int)),  # {plugin: {version: n}}
    }
    _kit_thread(jsonl_path, "main", tally)
    for thread, path, run in _kit_helpers(jsonl_path):
        _kit_thread(path, thread, tally, run)

    usage = {"registry": REGISTRY_NOT_READ if registry is None else REGISTRY_READ}
    if registry is None:
        usage["registryReason"] = reason
    versions = sorted(tally["versions"])
    usage["ccVersions"] = [v for v in versions if KIT_VERSION_RE.fullmatch(v)]
    usage["tools"] = {
        thread: _kit_keyed(
            (map_kit_name(registry, name, KIT_TOOL)[1], n)
            for name, n in tally["tools"][thread].items()
        )
        for thread in KIT_THREADS
    }
    unregistered = defaultdict(int)
    # the distinct bare names under unregistered.skills, before the key rule
    unmapped = set()
    if registry is None:
        usage["skillsByName"] = _kit_loads(
            tally["loads"], tally["spanFigures"], lambda name: _kit_key(name, KIT_SKILL)
        )
    else:

        def skill_id(name):
            verdict, key = map_kit_name(registry, name)
            if verdict == KIT_SKILL_ID:
                return key
            unmapped.add(key)
            unregistered[_kit_key(key, KIT_SKILL)] += 1
            return None

        usage["skills"] = _kit_loads(tally["loads"], tally["spanFigures"], skill_id)
        listed = (map_kit_name(registry, name) for name in tally["listed"])
        usage["exposure"] = sorted(
            {key for verdict, key in listed if verdict == KIT_SKILL_ID}
        )
        usage["unregistered"] = {"skills": dict(sorted(unregistered.items()))}
    unmapped_commands = _kit_shell_usage(tally["shell"], registry, usage)
    usage["tokens"] = _kit_tokens(tally["tokens"])
    usage["loadVersions"] = {
        plugin: dict(sorted(by_version.items()))
        for plugin, by_version in sorted(tally["loadVersions"].items())
    }
    figures = {
        "unknownShapes": tally["shapes"] + len(versions) - len(usage["ccVersions"]),
        "unknownTypes": _kit_keyed(tally["types"].items()),
        "unreadableLines": tally["unreadable"],
        "unparsedCommands": tally["shell"]["unparsed"],
        "unmappedNames": len(unmapped) + unmapped_commands,
        "unreadableUsage": tally["unreadableUsage"],
    }
    usage["notCounted"] = {key: value for key, value in figures.items() if value}
    return usage


# --- kit usage, part 2 (v10): commands, scripts, programs and Workflow runs ------------------------
# The kit-usage pass also reads each Bash call and each Workflow call of a session, in every thread,
# each tool_use id once. PowerShell calls are not read.
#   * A Bash call's command is walked by _shell_commands, which yields its simple commands outside
#     quotes and heredoc bodies; Bash's reserved words, the patterns of a `case` branch and a
#     function definition `name()` are no command, and an empty program word runs nothing
#     (_kit_simple_commands, kit_command_use). Before the walk, an unquoted Windows absolute path
#     (a drive letter, or a UNC `\\host\share`) and an unquoted path of a skill script's shape
#     have their backslashes made forward slashes (_kit_windows_paths), which Bash's escape would
#     otherwise remove. Each simple command is stripped of what runs its program
#     (_kit_unwrap): leading NAME=value assignments, `env` with its options and assignments, `time`,
#     `nice`, `uv [options] run [options]` and `uv [options] tool [options] run [options]` (the
#     form the kit prints for its skill scripts), where UV_VALUE_OPTIONS (UV_TOOL_RUN_VALUE_OPTIONS
#     after `tool run`) names the options that take a value and any other option takes none.
#     kit_command_use then reads what is left as:
#       - a support-CLI run: a Python interpreter with `-m lemmi_ai_kit <sub>`, or the console
#         script KIT_CLI_PROGRAM followed by `<sub>`. The subcommand maps to its LAK-C id, `lint`
#         with its target, the first word left after lint's options and their values
#         (KIT_LINT_OPTIONS, an option written as a unique prefix of one, as argparse reads
#         `--proj`, included); one the registry does not hold is counted by name under
#         unregistered.commands, with its uses over all threads;
#       - a skill-script run: an interpreter, or the script itself, whose path is
#         .../skills/<skill>/scripts/<file>.py with either separator, keyed
#         "<skill>/<file>.py";
#       - any other program, by its name with its path stripped and no argument kept. A shell,
#         `eval`, `xargs` or `sudo` is itself the program: the quoted command it runs is text.
#     A call whose result is marked is_error gives one error to each use the call made; a
#     call with no result gives none. A call whose text leaves a quote, a substitution or
#     subshell, or a heredoc body open is not read for uses: it is counted once under
#     notCounted.unparsedCommands.
#   * Every name that becomes a key is kept only when it fits the rule of its kind (_kit_key); any
#     other is counted under KIT_OTHER_KEY, so no use or error is lost and the ledger never refuses
#     the session's record.
#   * A Workflow call is a run, counted by kind in the thread that made it: the kind of the first
#     WORKFLOW_KINDS pattern found in its name, in lower case, where the name is the result
#     record's toolUseResult.workflowName, else the `name` of the `meta` object of the inline
#     script (WORKFLOW_META_NAME_RE; the script is never run); `unnamed` with no name and
#     `unclassified` when no pattern matches. The kinds are a heuristic over run names. A resume
#     (resumeFromRunId set) and a runId already counted in the session are not counted again. No
#     run name and no run id is kept. A kind's tokens, the figures of its runs' agents, are
#     described in the comment above KIT_API_QUANTITIES.
BASH_TOOL = "Bash"
WORKFLOW_TOOL = "Workflow"
KIT_CLI_PROGRAM = "lemmi-ai-kit"
KIT_CLI_MODULE = "lemmi_ai_kit"
KIT_LINT = "lint"
# What kit_command_use files a simple command under (KIT_COMMAND for a support-CLI run).
KIT_SCRIPT = "script"
KIT_PROGRAM = "program"
# The key rules of _kit_key, one place for every kitUsage map. A skill's or a subcommand's name
# fits KIT_NAME_RE, a subset of the ledger's pattern whose first character is a letter or a
# digit, so that no name can be or merge with KIT_OTHER_KEY. A program's name, a script's key and
# a lint target fit KIT_KEY_RE, the key pattern of the usage ledger's `counts`
# (lemmi_ai_kit.usage_ledger, _COUNTS_KEY_RE). Neither kind holds `..`, a backslash, a leading
# drive letter (KIT_DRIVE_RE: what Bash leaves of an unquoted Windows path), an `@` or a shape of
# LEAK_PATTERNS, and a program's name or a lint target holds no blank, no `/` and no `=`: Bash
# takes `MY-KEY=value` for a program's name, and the value must not stay. No key of the second
# kind holds a name such as `--password` with a `=` or `:` anywhere behind it (KIT_SECRET_RE): in a
# list, `args=(--password="<value>")`, that is the first word. A name that fits no rule is counted
# under KIT_OTHER_KEY; a program named `_other` fits and is counted with them.
KIT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.-]{0,79}")
KIT_KEY_RE = re.compile(r"[A-Za-z0-9_\[.:-][A-Za-z0-9_.:()+/ \[\]@#=,-]{0,79}")
KIT_DRIVE_RE = re.compile(r"[A-Za-z]:")
KIT_SECRET_RE = re.compile(r"(?is)\A(?>.*?(?:KEY|TOKEN|SECRET|PASSWORD|PWD|CRED)).*[=:]")
KIT_OTHER_KEY = "_other"
# The options of the support CLI's `lint` (lemmi_ai_kit.cli, _build_parser's lint_p, with
# argparse's -h and --help), each with whether it takes a value; a test holds it equal to the
# parser's own.
KIT_LINT_OPTIONS = {
    "-h": False,
    "--help": False,
    "--project": True,
    "--since": True,
    "--list-entries": False,
    "--resolve-anchors": False,
    "--list-commands": False,
    "--stand-in": True,
    "--check-digests": False,
    "--print-digest": True,
    "--strict": False,
    "--no-attribution": False,
    "--names-from": True,
}
KIT_PYTHON_RE = re.compile(r"python(?:3(?:\.\d+)?)?(?:\.exe)?", re.I)
# Python's options that take a value: these letters take the rest of their word or the next word.
PYTHON_VALUE_LETTERS = "cmWX"
PYTHON_LONG_VALUE_OPTIONS = frozenset(("--check-hash-based-pycs",))
# The options of `uv` and `uv run` that take a value, from `uv run --help` (uv 0.13.13), with the
# four hidden ones that help does not print (the last four).
UV_VALUE_OPTIONS = frozenset(
    (
        "--extra",
        "--no-extra",
        "--group",
        "--no-group",
        "--only-group",
        "--no-editable-package",
        "--env-file",
        "-w",
        "--with",
        "--with-editable",
        "--with-requirements",
        "--package",
        "--python-platform",
        "--index",
        "--default-index",
        "-i",
        "--index-url",
        "--extra-index-url",
        "-f",
        "--find-links",
        "--index-strategy",
        "--keyring-provider",
        "-P",
        "--upgrade-package",
        "--upgrade-group",
        "--resolution",
        "--prerelease",
        "--prerelease-package",
        "--fork-strategy",
        "--exclude-newer",
        "--exclude-newer-package",
        "--no-sources-package",
        "--reinstall-package",
        "--link-mode",
        "-C",
        "--config-setting",
        "--config-settings-package",
        "--no-build-isolation-package",
        "--no-build-package",
        "--no-binary-package",
        "--cache-dir",
        "--refresh-package",
        "-p",
        "--python",
        "--color",
        "--allow-insecure-host",
        "--directory",
        "--project",
        "--config-file",
        "--python-preference",
        "--max-recursion-depth",
        "--python-fetch",
        "--preview-features",
    )
)
# The options of `uv tool run` that take a value: UV_VALUE_OPTIONS and the seven that
# `uv tool run --help` (uv 0.13.13) prints and `uv run --help` does not.
UV_TOOL_RUN_VALUE_OPTIONS = UV_VALUE_OPTIONS | frozenset(
    (
        "--from",
        "-c",
        "--constraints",
        "--overrides",
        "-b",
        "--build-constraints",
        "--torch-backend",
    )
)
# `uv run` flags after which the first word is a module, or a script, that python runs.
UV_MODULE_FLAGS = frozenset(("-m", "--module"))
UV_SCRIPT_FLAGS = frozenset(("-s", "--script", "--gui-script"))
# The wrappers other than `uv run`, each with its options that take a value.
KIT_WRAPPERS = {
    "env": frozenset(("-u", "--unset", "-C", "--chdir", "-S", "--split-string", "-P")),
    "time": frozenset(("-f", "--format", "-o", "--output")),
    "nice": frozenset(("-n", "--adjustment")),
}
# A simple command whose first word is one of these runs no program.
KIT_SHELL_RESERVED = (
    SHELL_LEAD_WORDS
    | frozenset(SHELL_COMPOUND_WORDS)
    | frozenset(SHELL_COMPOUND_WORDS.values())
    | frozenset(("function", "[["))
)
KIT_SKILL_SCRIPT_RE = re.compile(
    r"(?:^|[/\\])skills[/\\]([^/\\]+)[/\\]scripts[/\\]([^/\\]+\.py)$"
)
_KIT_BACKSLASH_SCRIPT_RE = re.compile(r"\\?skills\\[\w.-]+\\scripts\\[\w.-]+\.py\b")
# An unquoted Windows absolute path at the start of a word (a drive letter or a UNC `\\host`,
# then one or more `\part`), a backslash escape outside quotes, or a quoted string. The scan reads
# an escape before it can take the escaped character for a quote, so `don\'t` opens no quoted
# string; the path comes first so that a UNC path's `\\` is not read as an escape.
# _kit_windows_paths rewrites the path only, and leaves an escape and a string as they are.
_KIT_PATH_PART = r"[^\s\\;&|()<>'\"`$]+"
_KIT_WINDOWS_PATH_RE = re.compile(
    rf"(?P<path>(?<![^\s;&|()<>])(?:[A-Za-z]:|\\\\{_KIT_PATH_PART})(?:\\{_KIT_PATH_PART})+)"
    r"|\\."
    r"|'[^']*'"
    r'|"(?:\\.|[^"\\])*"'
)
# The first word of a function definition `name()`, as the scan writes it: the name, then the
# opaque mark that stands for the `()`.
_KIT_FUNCTION_DEF_RE = re.compile(r"[^\s$/\\=]+" + re.escape(_SHELL_OPAQUE))
WORKFLOW_META_NAME_RE = re.compile(
    r"""\bmeta\s*[=:]\s*\{[^{}]{0,2000}?\bname['"]?\s*:\s*(['"`])([^'"`\\\r\n]{1,200})\1"""
)
WORKFLOW_UNNAMED = "unnamed"
WORKFLOW_UNCLASSIFIED = "unclassified"
# The kind of a Workflow run by its name: the first pattern found in the name, in lower case,
# wins. The generic patterns of the kit-usage trial's classifier, in its order; the alternatives that name one machine's runs (`run2`,
# `task\d+-cold`, `merge-stack`, `stack`, `(^|-)rows?-`) are left out on purpose.
WORKFLOW_KINDS = (
    (r"build", "1 build code"),
    (
        r"^(?!.*(read|review|verify)).*((^|-)fix(es)?(-|$)|fix-round|skeptics-and-fix)",
        "2 fix rounds (code)",
    ),
    (r"^apply|^draft|plan-and", "4 write/edit specs"),
    (r"runbook|pr-text", "7 review PR texts/runbooks/stack"),
    (r"readme|docs?-(review|read)", "6 review shipped docs"),
    (
        r"critic|verify-.*findings|decisions|test-case-review|close-verify|verify-learnings",
        "5 review specs/plans",
    ),
    (r"review|cold-read|readers|lens|prober|mutation", "3 review code/branch"),
    (r"apply|draft|wave|test-cases|landing-texts|plan-and", "4 write/edit specs"),
    (
        r"research|sweep|census|triage|facts|understand|vs-|challenge|analysis|compare|claims|test$",
        "8 research/analysis",
    ),
)


def _kit_key(name, kind=KIT_PROGRAM):
    """`name` as a key of a kitUsage map, by the rule of its kind (the comment above KIT_NAME_RE):
    a skill's (KIT_SKILL) or a subcommand's (KIT_COMMAND) name fits KIT_NAME_RE; a script's key
    (KIT_SCRIPT) fits KIT_KEY_RE with no blank; a program's name or a lint target (any other
    kind) fits KIT_KEY_RE with no blank, no `/` and no `=`. No kind holds `..` or a backslash or starts
    with a drive letter, and none holds a shape the leak gate looks for (LEAK_PATTERNS) or an
    `@`, and a program's or a script's holds no password behind its name (KIT_SECRET_RE): such a
    credential or an address typed as the first word of a command is never a key, so it never
    reaches the aggregate or the ledger. A password with no such name in the same word looks like a
    program and does. Any other name is KIT_OTHER_KEY."""
    if (
        not isinstance(name, str)
        or ".." in name
        or "\\" in name
        or "@" in name
        or KIT_DRIVE_RE.match(name)
        or any(pattern.search(name) for pattern in LEAK_PATTERNS)
    ):
        return KIT_OTHER_KEY
    if kind in (KIT_SKILL, KIT_COMMAND):
        fits = KIT_NAME_RE.fullmatch(name)
    else:
        fits = (
            KIT_KEY_RE.fullmatch(name)
            and not KIT_SECRET_RE.search(name)
            and " " not in name
            and (kind == KIT_SCRIPT or not {"/", "="} & set(name))
        )
    return name if fits else KIT_OTHER_KEY


def _kit_basename(word):
    """A program's name: `word` with its path stripped, either separator."""
    return re.split(r"[/\\]", word)[-1]


def _kit_past_options(words, at, value_options):
    """The index of the first word at or after `at` that is no option: an option named in
    `value_options` takes the next word as its value, any other option takes none, and `--`
    ends the options."""
    while at < len(words) and words[at].startswith("-"):
        if words[at] == "--":
            return at + 1
        at += 2 if words[at] in value_options else 1
    return at


def _kit_uv_run(words, at):
    """The words that `uv`, at `at`, runs: with `run`, the program after uv's and run's options,
    with "python" put first for a module (-m), a script flag or a `.py` file; with `tool run`,
    the program after uv's, tool's and run's options, as it is; else, or when `uv run` or
    `uv tool run` names no program, `uv` itself is the program."""
    start = _kit_past_options(words, at + 1, UV_VALUE_OPTIONS)
    if words[start : start + 1] == ["tool"]:
        start = _kit_past_options(words, start + 1, UV_VALUE_OPTIONS)
        if words[start : start + 1] != ["run"]:
            return words[at:]
        after = _kit_past_options(words, start + 1, UV_TOOL_RUN_VALUE_OPTIONS)
        return words[after:] or words[at:]
    if words[start : start + 1] != ["run"]:
        return words[at:]
    after, python = start + 1, []
    while after < len(words) and words[after].startswith("-"):
        word = words[after]
        if word == "--":
            after += 1
            break
        if word in UV_MODULE_FLAGS:
            python = ["python", "-m"]
        elif word in UV_SCRIPT_FLAGS:
            python = ["python"]
        after += 2 if word in UV_VALUE_OPTIONS else 1
    rest = words[after:]
    if not rest:
        return words[at:]
    if not python and rest[0].casefold().endswith(".py"):
        python = ["python"]
    return python + rest


def _kit_unwrap(words):
    """The words of a simple command from the program it runs on: past leading NAME=value
    assignments and the wrappers (`uv run`, KIT_WRAPPERS) with their options and assignments. A
    wrapper that runs nothing is itself the program; empty when only assignments are made."""
    at, size, wrapper = 0, len(words), None
    while at < size:
        word = words[at]
        if _SHELL_ASSIGNMENT_RE.match(word):
            at += 1
            continue
        name = _kit_basename(word)
        if name == "uv":
            return _kit_uv_run(words, at)
        options = KIT_WRAPPERS.get(name)
        if options is None:
            return words[at:]
        wrapper, at = at, _kit_past_options(words, at + 1, options)
    return [] if wrapper is None else words[wrapper:]


def _kit_cli_use(words):
    """A support-CLI run whose subcommand is words[0], with `lint`'s target: the first word left
    after lint's options and the values of those that take one (KIT_LINT_OPTIONS), or None when
    no word is left. None when no subcommand is named (nothing, or an option such as --help
    first)."""
    if not words or words[0].startswith("-"):
        return None
    target = None
    if words[0] == KIT_LINT:
        values = frozenset(o for o, takes in KIT_LINT_OPTIONS.items() if takes)
        at = _kit_past_options([_kit_lint_option(w) for w in words], 1, values)
        target = words[at] if at < len(words) else None
    return KIT_COMMAND, words[0], target


def _kit_lint_option(word):
    """The KIT_LINT_OPTIONS entry `word` names: itself, or the one entry a `--` word is a prefix
    of, as argparse's allow_abbrev reads it (`--proj` is `--project`). Any other word, an
    ambiguous prefix such as `--p` included, is returned as it is: no option of the table."""
    if word in KIT_LINT_OPTIONS or not word.startswith("--") or word == "--":
        return word
    found = [option for option in KIT_LINT_OPTIONS if option.startswith(word)]
    return found[0] if len(found) == 1 else word


def _kit_script_use(path):
    """A skill-script run when `path` is .../skills/<skill>/scripts/<file>.py; else None."""
    found = KIT_SKILL_SCRIPT_RE.search(path)
    return (KIT_SCRIPT, f"{found.group(1)}/{found.group(2)}", None) if found else None


def _kit_python_use(words):
    """What a Python interpreter (words[0]) runs: a support-CLI run for `-m lemmi_ai_kit`, a
    skill-script run for a script that is one, else None (the interpreter is the program). The
    options are read as Python reads them: -c, -m, -W and -X take the rest of their word or the
    next word."""
    at, size = 1, len(words)
    while at < size and words[at].startswith("-") and words[at] != "-":
        word = words[at]
        at += 1
        if word == "--":
            break
        if word.startswith("--"):
            if word in PYTHON_LONG_VALUE_OPTIONS:
                at += 1
            continue
        for rest_at, letter in enumerate(word[1:], 2):
            if letter not in PYTHON_VALUE_LETTERS:
                continue
            value = word[rest_at:]
            if not value and at < size:
                value, at = words[at], at + 1
            if letter == "c":
                return None
            if letter == "m":
                return _kit_cli_use(words[at:]) if value == KIT_CLI_MODULE else None
            break
    return _kit_script_use(words[at]) if at < size else None


def kit_command_use(words):
    """(kind, name, target) of one simple command's words (see the comment above): KIT_COMMAND
    with the subcommand and, for `lint`, its target (else None); KIT_SCRIPT with
    "<skill>/<file>.py"; or KIT_PROGRAM with the program's name. None when nothing is run, an
    empty program word (a lone backslash, or "") included."""
    runs = _kit_unwrap(words)
    if not runs or not runs[0]:
        return None
    if KIT_SECRET_RE.search(runs[0]):  # asked of the whole word: a password can hold a `/`
        return KIT_PROGRAM, KIT_OTHER_KEY, None
    name = _kit_basename(runs[0])
    if KIT_PYTHON_RE.fullmatch(name):
        use = _kit_python_use(runs)
    elif name.casefold().removesuffix(".exe") == KIT_CLI_PROGRAM:
        use = _kit_cli_use(runs[1:])
    else:
        use = _kit_script_use(runs[0])
    return use or (KIT_PROGRAM, name, None)


def _kit_simple_commands(items):
    """The simple commands of a _shell_commands list that run a program: a reserved word of Bash
    (KIT_SHELL_RESERVED) starts none, a group or substitution standing alone (its one word the
    _SHELL_OPAQUE mark; its own commands are listed apart) is none, a function definition
    `name()` (_KIT_FUNCTION_DEF_RE) is none, a pipeline that ends a `case` branch's patterns
    (_PATTERN_END) holds none, and the command after a lone `time` keeps it, so that the
    wrapper's options are stripped with it. The scan joins the first command of a function's
    body to its definition (`f() { a; b; }` lists `f() { a` and `b`), so that command is not
    read, as with `function f { a; b; }`; a first word that is a name then a substitution, such
    as `foo$(bar)`, reads as a definition too (the substitution's commands are still read)."""
    out, pipeline, timed = [], [], False
    for item in items:
        if isinstance(item, str):
            if item != _PIPE:
                if item != _PATTERN_END:
                    out.extend(pipeline)
                pipeline = []
            continue
        if item == ["time"]:
            timed = True
            continue
        if (
            item[0] not in KIT_SHELL_RESERVED
            and item != [_SHELL_OPAQUE]
            and not _KIT_FUNCTION_DEF_RE.fullmatch(item[0])
        ):
            pipeline.append(["time", *item] if timed else item)
        timed = False
    out.extend(pipeline)
    return out


def _kit_windows_paths(command):
    """`command` with forward slashes for the backslashes of each unquoted Windows absolute path
    (_KIT_WINDOWS_PATH_RE) and of each path of a skill script's shape, quoted or not
    (_KIT_BACKSLASH_SCRIPT_RE), which Bash's escape would otherwise remove: an unquoted
    drive-letter path to python.exe is then a Python interpreter, and an unknown tool keeps only its file
    name. A quoted string is left as it is: Bash keeps its backslashes. So is a backslash escape
    outside quotes, which the scan reads first, so that an escaped quote opens no string."""

    def forward(found):
        return found.group().replace("\\", "/")

    def forward_path(found):
        return forward(found) if found.group("path") else found.group()

    text = _KIT_BACKSLASH_SCRIPT_RE.sub(forward, command)
    return _KIT_WINDOWS_PATH_RE.sub(forward_path, text)


def kit_shell_uses(command):
    """(uses, unclosed) of one Bash command (see the comment above): the (kind, name, target) of
    each of its simple commands that runs something, in the order written, and what its text
    leaves open (_shell_commands' `unclosed`). A command that leaves something open is not read
    for uses: its list of uses is empty."""
    unclosed = []
    items = _shell_commands(BASH_TOOL, _kit_windows_paths(command), unclosed)
    if unclosed:
        return [], unclosed
    uses = (kit_command_use(words) for words in _kit_simple_commands(items))
    return [use for use in uses if use], unclosed


def workflow_kind(name):
    """The kind of a Workflow run named `name` (WORKFLOW_KINDS, first match), WORKFLOW_UNCLASSIFIED
    when no pattern is found in it, WORKFLOW_UNNAMED when it has no name."""
    if not name:
        return WORKFLOW_UNNAMED
    lowered = name.lower()
    return next(
        (kind for pattern, kind in WORKFLOW_KINDS if re.search(pattern, lowered)),
        WORKFLOW_UNCLASSIFIED,
    )


def _kit_shell_tally():
    """An empty tally of a session's Bash and Workflow calls."""
    return {
        "seen": set(),  # the Bash and Workflow tool_use ids read so far, over every thread
        "calls": [],  # {"thread", "uses", "erred"} of each Bash call, in call order
        "runs": [],  # {"thread", "meta", "name", "runId", "resume"} of each Workflow call
        "byId": {},  # tool_use id -> its call's or run's entry, which its result fills in
        "unparsed": 0,  # Bash calls whose text leaves something open
        # run id -> {quantity: n} of the responses its Workflow agents made (_kit_helpers gives
        # the run id; None for an agent in no run folder)
        "runTokens": {},
    }


def _kit_shell_calls(obj, thread, tally):
    """Read one assistant record's Bash and Workflow calls into tally["shell"], each tool_use id
    once. A Bash call with no command text is an unknown shape, counted once per record."""
    content = _message_content(obj)
    if not isinstance(content, list):
        return  # _kit_assistant counted the record as an unknown shape
    shell, odd = tally["shell"], False
    for b in content:
        if not isinstance(b, dict) or b.get("type") != "tool_use":
            continue
        name, tid = b.get("name"), b.get("id")
        if name not in (BASH_TOOL, WORKFLOW_TOOL):
            continue
        if isinstance(tid, str) and tid:
            if tid in shell["seen"]:
                continue
            shell["seen"].add(tid)
        inp = b.get("input")
        inp = inp if isinstance(inp, dict) else {}
        if name == BASH_TOOL:
            command = inp.get("command")
            if not isinstance(command, str):
                odd = True
                continue
            uses, unclosed = kit_shell_uses(command)
            shell["unparsed"] += 1 if unclosed else 0
            entry = {"thread": thread, "uses": uses, "erred": False}
            shell["calls"].append(entry)
        else:
            script, resume = inp.get("script"), inp.get("resumeFromRunId")
            meta = (
                WORKFLOW_META_NAME_RE.search(script)
                if isinstance(script, str)
                else None
            )
            entry = {
                "thread": thread,
                "meta": meta.group(2) if meta else None,
                "name": None,
                "runId": None,
                # the run id a resume names (resumeFromRunId), else None
                "resume": resume if isinstance(resume, str) and resume else None,
            }
            shell["runs"].append(entry)
        if isinstance(tid, str) and tid:
            shell["byId"][tid] = entry
    if odd:
        tally["shapes"] += 1


def _kit_shell_results(obj, tally):
    """Read one user record's results of the session's Bash and Workflow calls: an is_error result
    marks its Bash call, and a Workflow call's result gives its run the record's
    toolUseResult.workflowName and runId."""
    content = _message_content(obj)
    if not isinstance(content, list):
        return
    by_id = tally["shell"]["byId"]
    for b in content:
        if not isinstance(b, dict) or b.get("type") != "tool_result":
            continue
        tid = b.get("tool_use_id")
        entry = by_id.get(tid) if isinstance(tid, str) else None
        if entry is None:
            continue
        if "uses" in entry:
            entry["erred"] = entry["erred"] or b.get("is_error") is True
            continue
        result = obj.get("toolUseResult")
        if isinstance(result, dict):
            name, run_id = result.get("workflowName"), result.get("runId")
            if isinstance(name, str) and name:
                entry["name"] = name
            if isinstance(run_id, str) and run_id:
                entry["runId"] = run_id


def _kit_use_leaf(leaf):
    """A use leaf as written: its non-zero threads and errors, and a lint leaf's targets."""
    out = {key: leaf[key] for key in (*KIT_THREADS, "errors") if leaf.get(key)}
    targets = leaf.get("targets")
    if targets:
        out["targets"] = {t: _kit_use_leaf(v) for t, v in sorted(targets.items())}
    return out


def _kit_count(leaf, call):
    """Count one use of a Bash call in `leaf`: its thread, and an error when the call erred."""
    leaf[call["thread"]] += 1
    if call["erred"]:
        leaf["errors"] += 1


def _kit_run_kinds(runs, counted):
    """{run id: kind} for each run id a Workflow result of the session names: `counted`, the id of
    each run _kit_workflows counted with the kind it counted the run under, and each run id that
    only a resume names, which takes the kind of the run the resume's resumeFromRunId names when
    that run was counted, else the kind of the resume's own name."""
    kinds = dict(counted)
    for run in runs:
        if run["resume"] and run["runId"] is not None and run["runId"] not in kinds:
            kinds[run["runId"]] = (
                counted[run["resume"]]
                if run["resume"] in counted
                else workflow_kind(run["name"] or run["meta"])
            )
    return kinds


def _kit_workflows(runs, run_tokens):
    """{kind: {thread: n, "tokens": {quantity: n}}} over the session's Workflow runs, a resume and
    a repeated runId left out of the thread counts. The loop that counts the runs also maps each
    counted run's id to the kind it counts the run under, so a repeated runId keeps its first
    run's kind. The figures of each run in `run_tokens` add to the kind of its run id
    (_kit_run_kinds); a run id no Workflow result names adds to WORKFLOW_UNNAMED. A kind holds
    tokens only when some quantity is non-zero, so no kind is added for an empty figure."""
    counted, kinds = {}, {}  # {run id: kind} of the counted runs; {kind: {thread: n}}
    for run in runs:
        if run["resume"] or run["runId"] in counted:
            continue
        kind = workflow_kind(run["name"] or run["meta"])
        if run["runId"] is not None:
            counted[run["runId"]] = kind
        by_thread = kinds.setdefault(kind, defaultdict(int))
        by_thread[run["thread"]] += 1
    written = {
        kind: {thread: by_thread[thread] for thread in KIT_THREADS if by_thread[thread]}
        for kind, by_thread in kinds.items()
    }
    kind_of, figures = _kit_run_kinds(runs, counted), {}
    for run_id, sums in run_tokens.items():
        kind = kind_of.get(run_id, WORKFLOW_UNNAMED)
        _kit_add(figures.setdefault(kind, dict.fromkeys(KIT_TOKEN_KEYS, 0)), sums)
    for kind, sums in figures.items():
        tokens = {quantity: n for quantity, n in sums.items() if n}
        if tokens:
            written.setdefault(kind, {})["tokens"] = tokens
    return dict(sorted(written.items()))


def _kit_shell_usage(shell, registry, usage):
    """Write the session's commands (commandsByName when the registry is not read), scripts,
    programs and workflows into `usage`, and unregistered.commands when a subcommand is not in
    the registry; the number of distinct names under unregistered.commands, counted before the
    key rule."""
    leaves = {KIT_COMMAND: {}, KIT_SCRIPT: {}, KIT_PROGRAM: {}}
    unregistered, unmapped = defaultdict(int), set()
    for call in shell["calls"]:
        for kind, name, target in call["uses"]:
            if kind == KIT_COMMAND and registry is not None:
                verdict, key = map_kit_name(registry, name, KIT_COMMAND)
                if verdict != KIT_SKILL_ID:
                    unmapped.add(name)
                    unregistered[_kit_key(name, KIT_COMMAND)] += 1
                    continue
            else:
                key = _kit_key(name, kind)
            leaf = leaves[kind].setdefault(key, defaultdict(int))
            _kit_count(leaf, call)
            if target is not None:
                targets = leaf.setdefault("targets", {})
                _kit_count(targets.setdefault(_kit_key(target), defaultdict(int)), call)
    written = {
        kind: {k: _kit_use_leaf(v) for k, v in sorted(leaves[kind].items())}
        for kind in leaves
    }
    usage["commandsByName" if registry is None else "commands"] = written[KIT_COMMAND]
    usage["scripts"] = written[KIT_SCRIPT]
    usage["programs"] = written[KIT_PROGRAM]
    usage["workflows"] = _kit_workflows(shell["runs"], shell["runTokens"])
    if unregistered:
        usage["unregistered"]["commands"] = dict(sorted(unregistered.items()))
    return len(unmapped)


# --- kit usage, part 3: tokens per response and the plugin version of each load ----------------
# The kit-usage pass also counts the tokens of each API response and the plugin version each skill
# load names. `tokens` and `loadVersions` are written for every session the pass reads, {} when
# empty, so their absence means a session that was not measured.
#   * One response is written as several assistant records (a thinking, a text and a tool_use
#     record, say) that share its message.id and repeat its usage, so a sum over records counts it
#     several times. A response is counted once per session, at the first record of its message.id
#     in the pass's reading order (the main transcript, then each helper, then each Workflow agent,
#     so a helper that replays its parent's responses adds nothing), before that record's tool
#     blocks are read; a later record of the same id adds nothing. An assistant record with
#     neither a message.id key nor a message.usage key is no response and adds nothing, and nor
#     does a record a fork copied, which the session that made it counts (the kit-usage comment
#     above KIT_MANIFEST).
#   * tokens is {thread: {model key: {quantity: n}}}, non-zero quantities only: `responses`, a
#     count, and seven buckets that never overlap and add up to the response's four API
#     quantities, so a sum over them counts each token once: `input` (input_tokens),
#     `cacheWrite5m` and `cacheWrite1h` (cache_creation's ephemeral_5m_input_tokens and
#     ephemeral_1h_input_tokens), `cacheWriteOther` (cache_creation_input_tokens less those two,
#     the whole when cache_creation is absent), `cacheRead` (cache_read_input_tokens),
#     `outputThinking` (output_tokens_details.thinking_tokens) and `outputOther` (output_tokens
#     less thinking). A detail object or value that is absent or null reads as absent, so as 0.
#     `iterations` is never read: it repeats the top level. A response whose four API quantities
#     are all 0 (Claude Code's own <synthetic> messages) is not counted.
#   * The model key is message.model with each flag of KIT_MODEL_FLAGS that differs from its
#     default appended after a `:`, in that order (`claude-opus-5-5:fast`); a flag that is absent,
#     null, empty or not a string reads as its default. The whole key then takes the program rule
#     of _kit_key, so a key that fits no rule, and a response with no model name, are counted
#     under KIT_OTHER_KEY of the thread. A key is never split at its `:`.
#   * notCounted.unreadableUsage counts each record whose usage cannot be read, which adds nothing
#     else: no non-empty string message.id, a usage that is not an object, one of the four API
#     quantities missing or not a count (an integer from 0 to KIT_TOKEN_COUNT_MAX; a boolean is
#     not one), a cache_creation or output_tokens_details that is neither null nor an object, a
#     split or thinking value that is neither null nor a count, or a split part, the split's sum
#     or a thinking count larger than its whole. A record of an id met before adds nothing here
#     either.
#   * spanTokens, beside each entry's `spans` (in `skills`, or `skillsByName` when the registry is
#     not read), is {quantity: [n, ...]}: a counted response's figures go to the span open in its
#     own transcript when it is counted, so the response that holds the Skill call opening a span
#     belongs to the span open before it, if any, and a helper's span holds only that helper's
#     responses. Each list is as long as `spans` and in its order; a quantity that is 0 in every
#     span is left out, and an entry whose spans held no counted response has no spanTokens.
#   * workflows[kind].tokens is {quantity: n} over the responses of every Workflow agent of every
#     run of the kind. The run id is the agent's folder directly under subagents/workflows/. A
#     counted run's id takes the kind the run is counted under, so a run id that a later run
#     names again keeps the first run's kind (_kit_workflows). A run id that only a resume names
#     takes the kind of the run it resumes when that run was counted, else the kind of the
#     resume's own name (_kit_run_kinds); a folder whose id no Workflow result names, and an
#     agent in no run folder, add to WORKFLOW_UNNAMED. A kind holds tokens only when some
#     quantity is non-zero, so it can hold tokens and no thread count (a resume of a run the
#     session did not count), and no kind is added for an empty figure.
#   * loadVersions is {plugin: {version: loads}}. A user record whose text (its string content, or
#     its first text block that begins so) begins, after leading blanks, with KIT_BASE_DIR_PHRASE,
#     as the record that follows a skill load does in any thread, is read on that line for a
#     plugins/cache/<marketplace>/<plugin>/<version>/skills segment, either separator. The plugin
#     and the version are keys by the program rule of _kit_key (a part that fits none is
#     KIT_OTHER_KEY) and nothing else of the path is kept; a skill from outside a plugin cache, a
#     project's own, counts nothing here.
KIT_API_QUANTITIES = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
KIT_TOKEN_BUCKETS = (
    "input",
    "cacheWrite5m",
    "cacheWrite1h",
    "cacheWriteOther",
    "cacheRead",
    "outputThinking",
    "outputOther",
)
KIT_TOKEN_KEYS = ("responses", *KIT_TOKEN_BUCKETS)  # the order tokens writes them in
# The largest figure read as a count. No response comes near it; a larger one, which only a
# hand-made transcript holds, is unreadable usage, so no sum of figures can grow past the digits
# Python writes as text, which would leave the whole run's aggregate unwritten.
KIT_TOKEN_COUNT_MAX = 10**12
# The pricing flags of a usage, each with its default, in the order a model key appends them.
KIT_MODEL_FLAGS = (
    ("speed", "standard"),
    ("service_tier", "standard"),
    ("inference_geo", "global"),
)
# How the record that follows a skill load begins: one of HARNESS_USER_PREFIXES, with its colon.
KIT_BASE_DIR_PHRASE = "Base directory for this skill:"
KIT_PLUGIN_CACHE_RE = re.compile(
    r"(?:^|[/\\])plugins[/\\]cache[/\\][^/\\]+[/\\]([^/\\]+)[/\\]([^/\\]+)[/\\]skills(?:[/\\]|$)"
)


def _kit_token_count(value):
    """True for a token count: an integer from 0 to KIT_TOKEN_COUNT_MAX. A boolean is not one."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= KIT_TOKEN_COUNT_MAX
    )


def _kit_detail(usage, key, parts):
    """The counts `parts` of the detail object usage[key], each 0 when the object or the value is
    absent or null; None when the object is neither null nor an object, or a value is neither
    null nor a count."""
    detail = usage.get(key)
    if detail is None:
        return [0] * len(parts)
    if not isinstance(detail, dict):
        return None
    values = [detail.get(part) for part in parts]
    if any(value is not None and not _kit_token_count(value) for value in values):
        return None
    return [value or 0 for value in values]


def _kit_token_figures(usage):
    """{quantity: n} over KIT_TOKEN_KEYS of one response, from its message.usage, or None when the
    usage cannot be read (the comment above KIT_API_QUANTITIES). The buckets add up to the four
    API quantities."""
    if not isinstance(usage, dict):
        return None
    whole = [usage.get(quantity) for quantity in KIT_API_QUANTITIES]
    split = _kit_detail(
        usage,
        "cache_creation",
        ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"),
    )
    thinking = _kit_detail(usage, "output_tokens_details", ("thinking_tokens",))
    if not all(_kit_token_count(n) for n in whole) or split is None or thinking is None:
        return None
    fresh, write, read, output = whole
    # Every part is a count, so a part larger than its whole makes the sum larger too.
    if sum(split) > write or thinking[0] > output:
        return None
    five, hour = split
    return {
        "responses": 1,
        "input": fresh,
        "cacheWrite5m": five,
        "cacheWrite1h": hour,
        "cacheWriteOther": write - five - hour,
        "cacheRead": read,
        "outputThinking": thinking[0],
        "outputOther": output - thinking[0],
    }


def _kit_model_key(model, usage):
    """The key a response's tokens are counted under: its model name with each flag of
    KIT_MODEL_FLAGS that differs from its default appended after a `:`, the whole by the program
    rule of _kit_key; KIT_OTHER_KEY for a response with no model name."""
    if not isinstance(model, str) or not model:
        return KIT_OTHER_KEY
    parts = [model]
    for flag, default in KIT_MODEL_FLAGS:
        value = usage.get(flag)
        if isinstance(value, str) and value and value != default:
            parts.append(value)
    return _kit_key(":".join(parts))


def _kit_response(obj, thread, tally):
    """Count one assistant record's response into tally["tokens"][thread], once per session at the
    first record of its message.id (the comment above KIT_API_QUANTITIES). The response's figures,
    {quantity: n} over KIT_TOKEN_KEYS, when it was counted at this record; else None."""
    message = obj.get("message")
    if not isinstance(message, dict) or (
        "id" not in message and "usage" not in message
    ):
        return None  # no response
    message_id = message.get("id")
    figures = None
    if isinstance(message_id, str) and message_id:
        if message_id in tally["responses"]:
            return None  # a later record of a response counted, or found unreadable, before
        tally["responses"].add(message_id)
        figures = _kit_token_figures(message.get("usage"))
    if figures is None:
        tally["unreadableUsage"] += 1
        return None
    if not any(figures[bucket] for bucket in KIT_TOKEN_BUCKETS):
        return None  # all four API quantities are 0
    key = _kit_model_key(message.get("model"), message["usage"])
    sums = tally["tokens"][thread].setdefault(key, dict.fromkeys(KIT_TOKEN_KEYS, 0))
    for quantity, n in figures.items():
        sums[quantity] += n
    return figures


def _kit_add(sums, figures):
    """Add `figures`, {quantity: n} over KIT_TOKEN_KEYS, to `sums`; None adds nothing."""
    if figures is not None:
        for quantity, n in figures.items():
            sums[quantity] += n


def _kit_tokens(tokens):
    """kitUsage.tokens from the tally's {thread: {model key: sums}}: the threads in KIT_THREADS'
    order and the keys sorted, each with its non-zero quantities; a thread with no counted
    response is left out, so a session with none has {}."""
    return {
        thread: {
            key: {quantity: n for quantity, n in sums.items() if n}
            for key, sums in sorted(by_key.items())
        }
        for thread, by_key in tokens.items()
        if by_key
    }


def _kit_load_version(obj, tally):
    """Count into tally["loadVersions"] the plugin and version that a user record naming a skill's
    base directory names (the comment above KIT_API_QUANTITIES), at most once a record."""
    content = _message_content(obj)
    if isinstance(content, str):
        texts = [content]
    elif isinstance(content, list):
        texts = [
            b.get("text")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        ]
    else:
        return  # _kit_user counted the record as an unknown shape
    for text in texts:
        if isinstance(text, str) and text.lstrip().startswith(KIT_BASE_DIR_PHRASE):
            path = text.lstrip()[len(KIT_BASE_DIR_PHRASE) :].split("\n", 1)[0].strip()
            found = KIT_PLUGIN_CACHE_RE.search(path)
            if found:
                plugin, version = (_kit_key(part) for part in found.groups())
                tally["loadVersions"][plugin][version] += 1
            return


# The reasons of the aggregate's top-level `unmeasured` (v10): fixed words, never a path
# or a message.
UNMEASURED_REASON_NO_TRANSCRIPT = "no transcript"
UNMEASURED_REASON_UNREADABLE = "unreadable"
UNMEASURED_REASON_NO_USER_MESSAGE = "no user message"
UNMEASURED_REASONS = (
    UNMEASURED_REASON_NO_TRANSCRIPT,
    UNMEASURED_REASON_UNREADABLE,
    UNMEASURED_REASON_NO_USER_MESSAGE,
)


def unmeasured_sessions(task_unmeasured, dropped, kit_failed=(), times=None):
    """The aggregate's top-level `unmeasured` (v10): [{"sessionId", "reason"}] for each
    session a task-mode run was given and could not measure (`no transcript`, or `unreadable`
    for a transcript that could not be opened or processed), each session of any run whose
    processing raised (`unreadable`), each session whose kit-usage pass
    failed (`unreadable`: it stays in `sessions` with no kitUsage), and each session a window
    walk dropped for having no user message (`no user message`); grouped by reason in the order
    of UNMEASURED_REASONS, each group in the order given. `times` maps the id of a session whose
    processing raised to the (first, last) timestamp the prescan found: each one found is on its
    item as `startTime` and `endTime`, the keys of a `sessions[]` entry."""
    times = times or {}
    out = []
    for sid, reason in task_unmeasured:
        item = {
            "sessionId": sid,
            "reason": UNMEASURED_REASON_NO_TRANSCRIPT
            if reason == UNMEASURED_NO_TRANSCRIPT
            else UNMEASURED_REASON_UNREADABLE,
        }
        first, last = times.get(sid, (None, None))
        if first:
            item["startTime"] = first
        if last:
            item["endTime"] = last
        out.append(item)
    out.extend(
        {"sessionId": sid, "reason": UNMEASURED_REASON_UNREADABLE} for sid in kit_failed
    )
    out.extend(
        {"sessionId": sid, "reason": UNMEASURED_REASON_NO_USER_MESSAGE}
        for sid in dropped
    )
    return sorted(out, key=lambda item: UNMEASURED_REASONS.index(item["reason"]))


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


def main():
    # The kit prints this script with `python -E`, which ignores PYTHONUTF8: text that the
    # console's character set cannot show must not stop the run.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    # v4: single-file leak gate — same LEAK_PATTERNS code path as --self-check; used by
    # the SKILL's Phase-6 report-privacy check on the draft report. Handled before argparse so
    # the extraction positionals are not required in this mode.
    if "--check-file" in sys.argv[1:]:
        i = sys.argv.index("--check-file")
        if i + 1 >= len(sys.argv):
            print("usage: extract_sessions.py --check-file <path>", file=sys.stderr)
            sys.exit(2)
        leaks = check_file(sys.argv[i + 1])
        if leaks:
            print("CHECK-FILE FAILED — possible leak:", file=sys.stderr)
            for lk in leaks:
                print("  " + lk, file=sys.stderr)
            sys.exit(3)
        print("CHECK-FILE PASSED — no secret shapes, no e-mail address to mask", file=sys.stderr)
        return

    ap = argparse.ArgumentParser(
        description="Behavioral extractor for Claude Code sessions"
    )
    ap.add_argument(
        "session_dir",
        nargs="?",
        help="Claude session dir under ~/.claude/projects/, or under projects/ in "
        "CLAUDE_CONFIG_DIR when that is set. When omitted it is derived from the "
        "working directory, which must be the project root (the directory Claude Code was "
        "launched in) with a session folder of its own; anywhere else the run is refused and "
        "this argument is required",
    )
    ap.add_argument(
        "output_dir", help="repo-relative output dir (e.g. .ai/tmp/retro/), never /tmp"
    )
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument(
        "--session",
        action="append",
        help="scope to ONE session: a session id (or unique prefix), or 'current' for the "
        "most-recently-written transcript. 'current' exits 4 if two transcripts were written "
        "close together, rather than guessing between parallel sessions. Given twice or more, "
        "or beside --sessions-from, it is task mode: each id must be the exact name of a "
        "transcript in the session dir, and 'current' is refused (exit 2).",
    )
    ap.add_argument(
        "--sessions-from",
        action="append",
        metavar="HAND-OFF",
        help="task mode: measure every session a v3 hand-off lists on its Sessions line, with "
        "their sub-agents, and nothing else (repeatable: one per note of the task received). "
        "A hand-off that does not exist or has no Sessions line exits 2; a listed session that "
        "cannot be measured is reported unmeasured with its reason, and the run exits 5 with "
        "the digest kept.",
    )
    ap.add_argument(
        "--digest",
        action="store_true",
        help="also write interaction-digest.md (requires --session or --sessions-from); "
        "consumed by task-learnings",
    )
    ap.add_argument(
        "--digest-cap",
        type=_kilobytes,
        metavar="KB",
        help=f"size at which a session's or a sub-agent's digest is cut (default "
        f"{TRANSCRIPT_BYTE_CAP // 1024}); what a larger one adds is masked like the rest. Run "
        "again with the same arguments: the marks of the e-mail addresses stay the same",
    )
    ap.add_argument(
        "--rereads-min",
        type=int,
        default=DEFAULT_REREADS_MIN,
        help=f"minimum re-read count treated as a signal (default {DEFAULT_REREADS_MIN}; "
        "measured range 4-8 — see DEFAULT_REREADS_MIN provenance comment)",
    )
    args = ap.parse_args()

    selectors = args.session or []
    notes = args.sessions_from or []
    # Task mode: the sessions of one task, named by id or by its hand-offs (see the comment
    # above read_handoff_ledger). One --session alone is the one-session mode it always was.
    task_mode = bool(notes) or len(selectors) > 1

    if args.digest and not (selectors or notes):
        print(
            "ERROR: --digest requires --session <id|current> or --sessions-from <hand-off>",
            file=sys.stderr,
        )
        sys.exit(2)
    # Read and checked before anything is written, so a refusal leaves no output behind.
    task = resolve_task_scope(selectors, notes) if task_mode else None

    session_dir = Path(args.session_dir) if args.session_dir else _derive_session_dir()
    print(f"Using session dir: {session_dir}", file=sys.stderr)
    output_dir = Path(args.output_dir)
    if str(output_dir).replace("\\", "/").lower().startswith("/tmp"):
        print(
            "ERROR: output-dir must be repo-relative (e.g. .ai/tmp/retro/), never the system /tmp",
            file=sys.stderr,
        )
        sys.exit(2)
    # The kit project of the working directory, a listed service's team project included: a
    # relative output belongs under it, and its rule-action file is the run's. The session folder
    # is still the working directory's.
    try:
        kit, unknown = kit_project(os.getcwd()), None
    except KitProjectUnknown as exc:
        kit, unknown = None, exc
    if not output_dir.is_absolute():
        if unknown is not None:
            print(
                f"ERROR: the kit project the output belongs in cannot be measured: {unknown}; "
                "nothing was written",
                file=sys.stderr,
            )
            sys.exit(2)
        if kit is not None and kit != os.path.realpath(os.getcwd()):
            output_dir = Path(kit) / output_dir
            print(f"kit project: {kit}", file=sys.stderr)
    if any(output_dir.glob("*.jsonl")):
        print(
            "ERROR: the output folder holds *.jsonl files, as a session folder does, and a run clears "
            "sessions/ in its output folder. Nothing was written. Give the session folder first and "
            "the output folder second; if they were given so, name another output folder",
            file=sys.stderr,
        )
        sys.exit(2)
    sessions_dir = output_dir / "sessions"
    # v4: output hygiene — out-of-range/stale transcripts from previous runs otherwise
    # accumulate forever and become a Phase-5 grep-verification foot-gun. Never clear silently
    # (a parallel session could be reading): always print what was removed.
    if sessions_dir.is_dir():
        stale = list(sessions_dir.rglob("*.md"))
        if stale:
            print(
                f"Clearing {len(stale)} stale transcript file(s) from a previous run "
                f"under {sessions_dir}",
                file=sys.stderr,
            )
            shutil.rmtree(sessions_dir, ignore_errors=True)
    sessions_dir.mkdir(parents=True, exist_ok=True)

    # An explicit --session overrides date filtering: the caller named the session, so a stale
    # --since would silently drop it and yield an empty digest that reads as "no signal". A
    # task's hand-offs name its sessions too.
    since = None if selectors or notes else args.since
    until = None if selectors or notes else args.until

    # The home reads of a session started above the project this run is for are measured against it
    # (_home_root). One that cannot be measured leaves each session its own folder.
    places = [] if unknown is not None else run_places(kit, os.getcwd())

    # v9: the rule-action file of the kit project of the folder the run is started from, read once
    # per run (see the rule-action comment below knowledge_use). Report-only: nothing in it stops
    # the run, a kit project that cannot be measured included.
    try:
        if unknown is not None:
            raise unknown
        rule_actions = load_rule_actions(Path(kit) if kit is not None else Path.cwd())
    except Exception as exc:  # report-only: the rule actions read not counted
        reason = f"{NOT_COUNTABLE} ({type(exc).__name__})"
        rule_actions = _rule_actions_failed(reason)

    # (session id, reason) for each listed id that was not measured (task mode) and for each
    # session whose processing raised (any mode)
    unmeasured = []
    dropped = []  # v10: the ids of the sessions in the window dropped for having no user message
    kit_failed = []  # v10: the ids of the kept sessions whose kit-usage pass failed
    if task is not None:
        files, unmeasured = resolve_task_sessions(session_dir, task["ids"])
        print(
            f"Task mode: {task['task'] or '(task not named)'}, {len(task['ids'])} listed "
            f"session(s), {len(files)} transcript(s) found by exact name",
            file=sys.stderr,
        )
    elif selectors:
        scoped = resolve_session_scope(session_dir, selectors[0])
        ident = _session_identity(scoped)
        print(
            f"Scoped to ONE session: {ident['sessionId']}\n"
            f"  last activity     : {ident['lastActivity']}\n"
            f"  first user message: {ident['firstUserMessage']!r}",
            file=sys.stderr,
        )
        files = [scoped]
    else:
        files = sorted(p for p in session_dir.glob("*.jsonl"))
        print(f"Found {len(files)} top-level session files", file=sys.stderr)

    sessions = []
    tax = {c: {"count": 0, "sessions": [], "samples": []} for c in ERROR_CATEGORIES}
    user_rejected = {"count": 0, "sessions": [], "samples": []}
    hook_denials = {"count": 0, "sessions": [], "samples": []}
    # v5: the `environment` category by shape, every shape listed as byCategory lists every class
    env_shapes = dict.fromkeys(ENVIRONMENT_SHAPES, 0)
    replays = {}  # session id -> repeated events left out of it: for stderr, not the aggregate
    copies = {}  # session id -> the records it copied when it was forked (process_session)
    run = {"ids": {f.stem for f in files}, "taken": set(), "places": places}
    if args.digest_cap is not None:
        run["cap"] = args.digest_cap * 1024
    _ADDRESS_NUMBERS.clear()  # the numbers of a run depend on what it reads alone
    # task mode: session id -> (identity, operator turns), read inside the per-file guard below so
    # that a transcript the digest cannot read makes its session unmeasured, never a crash
    digest_inputs = {}

    prescan_skipped = 0
    prescan_times = {}  # session id -> (first, last) prescan timestamp of a session that raised
    for f in files:
        # v4: timestamp pre-scan — skip clearly out-of-range sessions BEFORE the full
        # parse (the sub-agent walk is the expensive part; cost otherwise grows with project
        # age). Undeterminable dates → full parse; the exact overlap filter below still runs.
        if since or until:
            first_ts, last_ts = prescan_date_range(f)
            if (since and last_ts and last_ts[:10] < since) or (
                until and first_ts and first_ts[:10] > until
            ):
                prescan_skipped += 1
                continue
        try:
            sess, local_errors, rejected, hooked = process_session(
                f,
                sessions_dir,
                replays,
                rule_actions,
                copies,
                run,
            )
            if task is not None and args.digest:
                digest_inputs[sess["sessionId"]] = (
                    _session_identity(f),
                    list(iter_operator_turns(f)),
                )
        except Exception as exc:  # never abort the whole run on one file
            print(f"  ! error processing {f.name}: {exc}", file=sys.stderr)
            # A session is never dropped: a listed one, and in a window walk one the sweep would
            # otherwise never see, so that the totals do not read complete without it.
            unmeasured.append(
                (f.stem, f"{UNMEASURED_PROCESSING_ERROR} ({type(exc).__name__})")
            )
            if since or until:
                # In a window walk the prescan above dated it, and kept it out of the run when
                # those dates miss the window (the filter `sessions` uses): its item carries the
                # times, so that a reader dates its record by its own day, not by the run's.
                prescan_times[f.stem] = (first_ts, last_ts)
            _drop_outputs(sessions_dir, f.stem)
            continue
        # date overlap filter. A fork can pass the pre-scan by the times of what it copied and
        # lie outside the window by its own, and its digest is written by now.
        if (since and sess["endTime"] and sess["endTime"][:10] < since) or (
            until and sess["startTime"] and sess["startTime"][:10] > until
        ):
            _drop_outputs(sessions_dir, f.stem)
            continue
        # A listed session is measured whatever it holds: one with no operator turn may still
        # have started the helpers that did the task's work. Outside task mode a session in the
        # window with no user message is dropped, and named in `unmeasured` (v10).
        if sess["transcriptPath"] is None and task is None:
            dropped.append(sess["sessionId"])
            _drop_outputs(sessions_dir, f.stem)  # its helpers' digests
            continue
        sessions.append(sess)
        # Only now: the copies of a fork that is not in the run after all are counted nowhere.
        run["taken"] |= copies.get(sess["sessionId"], {}).get("origins", set())
        if "kitUsage" not in sess:  # process_session said so on stderr
            kit_failed.append(sess["sessionId"])
        for shape, n in sess["environmentShapes"].items():
            env_shapes[shape] = env_shapes.get(shape, 0) + n
        for cat, samples in local_errors.items():
            tax[cat]["count"] += sess["errorsByCategory"].get(cat, 0)
            if sess["errorsByCategory"].get(cat):
                tax[cat]["sessions"].append(sess["sessionId"][:8])
            for s in samples:
                if len(tax[cat]["samples"]) < 8:
                    tax[cat]["samples"].append(s)
        if sess["userRejected"]:
            # the TRUE number: `rejected` is a capped sample list, so its length undercounts
            user_rejected["count"] += sess["userRejected"]
            user_rejected["sessions"].append(sess["sessionId"][:8])
            for s in rejected:
                if len(user_rejected["samples"]) < 8:
                    user_rejected["samples"].append(s)
        if sess["hookDenials"]:
            # the TRUE number again: `hooked` is a capped sample list
            hook_denials["count"] += sess["hookDenials"]
            hook_denials["sessions"].append(sess["sessionId"][:8])
            for s in hooked:
                if len(hook_denials["samples"]) < 8:
                    hook_denials["samples"].append(s)

    _count_each_reset_once(tax, env_shapes, _stops_of(run, sessions, "main"))
    sessions.sort(key=lambda s: s["startTime"] or "")

    if task is not None:
        listed_at = {sid: i for i, sid in enumerate(task["ids"])}
        unmeasured.sort(key=lambda u: listed_at.get(u[0], len(listed_at)))
        for sid, reason in unmeasured:
            print(f"  ! unmeasured {sid}: {reason}", file=sys.stderr)
        if args.digest:
            write_task_digest(
                output_dir, task, sessions, digest_inputs, unmeasured, args.rereads_min
            )
    elif args.digest:
        if not sessions:
            print(
                "ERROR: the scoped session yielded no analyzable content (0 real user messages) — "
                "no digest written. Do NOT fall back to writing entries from recollection.",
                file=sys.stderr,
            )
            sys.exit(2)
        write_interaction_digest(output_dir, sessions[0], files[0], args.rereads_min)

    # cross-session sub-agent error taxonomy (rolled up from each session's walk_subagents pass)
    sub_tax = {c: {"count": 0, "sessions": [], "samples": []} for c in ERROR_CATEGORIES}
    sub_totals = {
        "totalAgents": 0,
        "agentsWithErrors": 0,
        "transcriptsEmitted": 0,
        "hookDenials": 0,  # v6
    }
    sub_env_shapes = dict.fromkeys(ENVIRONMENT_SHAPES, 0)
    for s in sessions:
        sa = s["subAgents"]
        sub_totals["totalAgents"] += sa.get("count", 0)
        sub_totals["agentsWithErrors"] += sa.get("agentsWithErrors", 0)
        sub_totals["transcriptsEmitted"] += sa.get("transcriptsEmitted", 0)
        sub_totals["hookDenials"] += sa.get("hookDenials", 0)
        for shape, n in sa.get("environmentShapes", {}).items():
            sub_env_shapes[shape] = sub_env_shapes.get(shape, 0) + n
        for c, n in sa.get("errorsByCategory", {}).items():
            sub_tax[c]["count"] += n
            sub_tax[c]["sessions"].append(s["sessionId"][:8])
        for c, lst in sa.get("errorSamples", {}).items():
            for smp in lst:
                if len(sub_tax[c]["samples"]) < 8:
                    sub_tax[c]["samples"].append(smp)
    _count_each_reset_once(sub_tax, sub_env_shapes, _stops_of(run, sessions, "subAgents"))

    stats = {
        "totalSessions": len(sessions),
        "dateRange": {
            "from": sessions[0]["startTime"] if sessions else None,
            "to": sessions[-1]["endTime"] if sessions else None,
        },
        "totalUserMessages": sum(s["counts"]["userMsgs"] for s in sessions),
        "totalToolCalls": sum(s["counts"]["toolUse"] for s in sessions),
        "totalThinkingBlocks": sum(s["counts"]["thinking"] for s in sessions),
        "subAgent": {
            "files": sum(s["subAgents"]["count"] for s in sessions),
            "bytes": sum(s["subAgents"]["bytes"] for s in sessions),
            "msgs": sum(s["subAgents"]["msgs"] for s in sessions),
        },
        "branchesWorkedOn": sorted(
            {s["gitBranch"] for s in sessions if s["gitBranch"]}
        ),
        # v4: union of model-invoked (Skill tool) and user-typed (/slash) names — same
        # list-of-names shape as v3; user-mode entries may include built-in commands (the
        # consumer cross-checks against `ls .claude/skills/`).
        "skillsUsed": sorted(
            {si["skill"] for s in sessions for si in s["skillInvocations"]}
            | {sc["command"] for s in sessions for sc in s["slashCommands"]}
        ),
        "skillInvocationModes": _invocation_modes(sessions),
        "skillsBlocked": sorted(
            {
                si["skill"]
                for s in sessions
                for si in s["skillInvocations"]
                if si["blocked"]
            }
        ),
        # v6: the Skill tool inside sub-agent transcripts; the three keys above stay main-thread
        "subAgentSkillInvocations": _subagent_skill_invocations(sessions),
        "allToolsUsed": _merge_tools(sessions),
        "cutReplies": cut_reply_stats(sessions),  # v14
    }

    deep_dive = select_deep_dive(sessions)
    sub_deep_dive = select_subagent_deep_dive(sessions)

    out = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedFor": {
            "sessionDir": str(session_dir),
            "since": since,
            "until": until,
            "generatedAt": datetime.now(UTC).isoformat(),
        },
        "stats": stats,
        "errorTaxonomy": {
            "byCategory": tax,
            "userRejected": user_rejected,
            "hookDenials": hook_denials,
            "environmentShapes": env_shapes,  # v5
        },
        "subAgentErrorTaxonomy": {
            "byCategory": sub_tax,
            **sub_totals,
            "environmentShapes": sub_env_shapes,  # v5
        },
        "deepDiveCandidates": deep_dive,
        "subAgentDeepDiveCandidates": sub_deep_dive,
        "sessions": sessions,
        "unmeasured": unmeasured_sessions(
            unmeasured, dropped, kit_failed, prescan_times
        ),  # v10
    }

    # validate schema contract before writing
    _validate_schema(out)

    _write_lf(output_dir / "aggregate.json", json.dumps(out, indent=2))
    print(
        f"Wrote aggregate.json ({len(sessions)} sessions) + {len(list(sessions_dir.glob('*.md')))} transcripts to {output_dir}",
        file=sys.stderr,
    )
    print(
        "Errors by category: "
        + ", ".join(
            f"{c}={tax[c]['count']}" for c in ERROR_CATEGORIES if tax[c]["count"]
        )
        + f" | user-rejected={user_rejected['count']} | hook-denials={hook_denials['count']}",
        file=sys.stderr,
    )
    sub_cat = ", ".join(
        f"{c}={sub_tax[c]['count']}" for c in ERROR_CATEGORIES if sub_tax[c]["count"]
    )
    print(
        f"Sub-agents: {sub_totals['totalAgents']} agents, "
        f"{sub_totals['agentsWithErrors']} with errors, "
        f"{sub_totals['transcriptsEmitted']} transcripts emitted"
        + (f" | {sub_cat}" if sub_cat else "")
        + f" | hook-denials={sub_totals['hookDenials']}",
        file=sys.stderr,
    )
    # Never silent: the counts above read each replayed event once, so a run over a replayed
    # transcript reads lower than one built before the extractor dropped repeats. Only the
    # sessions that reached the aggregate are counted, and only when there is something to say.
    kept = {s["sessionId"] for s in sessions}
    replayed = {sid: n for sid, n in replays.items() if sid in kept}
    if replayed:
        print(
            f"Replayed events: skipped {sum(replayed.values())} repeated event(s) in "
            f"{len(replayed)} session(s); each event is counted once, by its uuid",
            file=sys.stderr,
        )
    for done, why in (
        ("left out", "their own session, or another fork of it, was given to this run"),
        ("kept", "the session each names was not given to this run"),
    ):
        forked = [entry[done] for sid, entry in copies.items() if sid in kept and entry[done]]
        if forked:
            print(
                f"Forked sessions: {done} {sum(forked)} record(s) that {len(forked)} session(s) "
                f"copied when they were forked; {why}",
                file=sys.stderr,
            )
    if since or until:
        print(
            f"Pre-scan skipped {prescan_skipped} out-of-range session file(s) before parsing",
            file=sys.stderr,
        )
    print(
        f"Deep-dive candidates: {len(deep_dive['selected'])} sessions "
        f"(+{len(deep_dive['overCap'])} over cap), "
        f"{len(sub_deep_dive['selected'])} sub-agents "
        f"(+{len(sub_deep_dive['overCap'])} over cap)",
        file=sys.stderr,
    )

    if args.self_check:
        leaks, scanned = self_check(output_dir, session_dir)
        if leaks:
            print("SELF-CHECK FAILED — possible leak:", file=sys.stderr)
            for lk in leaks:
                print("  " + lk, file=sys.stderr)
            # The digest is a CONSUMED artifact: a caller that ignores the exit code would still
            # find it on disk and write learnings from leaked content. Removing it makes the
            # failure unmissable — a suppressed output cannot be read by accident.
            digest = output_dir / "interaction-digest.md"
            if digest.is_file():
                digest.unlink()
                print(
                    f"  Removed {digest} — a leaking digest must not remain readable.",
                    file=sys.stderr,
                )
            sys.exit(3)
        # Print the denominator: "no secret shapes" over an empty file list is a gate that never ran,
        # and without the count it is indistinguishable from a real pass.
        print(
            "SELF-CHECK PASSED — no secret shapes, no e-mail address to mask, across "
            f"{scanned} emitted file(s)",
            file=sys.stderr,
        )
        if not scanned:
            print(
                "  WARNING: zero files scanned — this is NOT a clean result.",
                file=sys.stderr,
            )

    # Task mode, last, so that a leak (exit 3, digest deleted) wins: a listed session that was
    # not measured is never silent. The digest is kept, and it names each such id with its reason.
    if task is not None and unmeasured:
        print(
            f"UNMEASURED: {len(unmeasured)} of {len(task['ids'])} listed session(s) could not "
            f"be measured ({', '.join(sid for sid, _ in unmeasured)}); exit {EXIT_UNMEASURED}. "
            "Write nothing about them.",
            file=sys.stderr,
        )
        sys.exit(EXIT_UNMEASURED)


def _stops_of(run, sessions, thread):
    """The usage-limit stops of the run's sessions on one side, their main threads or helpers."""
    kept = run.get("stops", {})
    return [stop for s in sessions for stop in kept[s["sessionId"]][thread]]


def _count_each_reset_once(taxonomy, shapes, stops):
    """Sessions that ran side by side and one limit stopped each count it; the taxonomy that adds
    them up counts the reset they all waited for once."""
    repeats = shapes["usage-limit"] - limit_resets(stops)
    shapes["usage-limit"] -= repeats
    taxonomy["environment"]["count"] -= repeats


def _merge_tools(sessions):
    merged = defaultdict(int)
    for s in sessions:
        for t, n in s["toolsUsed"].items():
            merged[t] += n
    return dict(sorted(merged.items(), key=lambda x: -x[1]))


def _invocation_modes(sessions):
    """Per-skill invocation counts by mode (v4; harness v5): user = a /slash command the
    operator typed, harness = one the harness typed (slashCommands[].by), model = Skill tool."""
    modes = defaultdict(lambda: {"user": 0, "model": 0, "harness": 0})
    for s in sessions:
        for si in s["skillInvocations"]:
            modes[si["skill"]]["model"] += 1
        for sc in s["slashCommands"]:
            modes[sc["command"]]["user" if sc["by"] == "operator" else "harness"] += 1
    return {k: dict(v) for k, v in sorted(modes.items())}


def _subagent_skill_invocations(sessions):
    """Per skill, the Skill-tool loads inside sub-agent transcripts (v6): `invoked` counts every
    load and `blocked` the ones whose result was an error."""
    counts = defaultdict(lambda: {"invoked": 0, "blocked": 0})
    for s in sessions:
        for si in s["subAgents"].get("skillInvocations", []):
            counts[si["skill"]]["invoked"] += 1
            if si["blocked"]:
                counts[si["skill"]]["blocked"] += 1
    return {k: dict(v) for k, v in sorted(counts.items())}


def _validate_schema(out):
    missing = [k for k in SCHEMA_KEYS["top"] if k not in out]
    if missing:
        raise ValueError(f"aggregate missing top-level keys: {missing}")
    # kitUsage is absent from a session whose kit-usage pass failed (process_session says so on
    # stderr), so that one failure does not cost the run its aggregate; main lists each such
    # session in `unmeasured`, and only a session listed there may lack it.
    listed = {item.get("sessionId") for item in out["unmeasured"]}
    for s in out["sessions"]:
        exempt = {"kitUsage"} if s.get("sessionId") in listed else set()
        miss = [k for k in SCHEMA_KEYS["session"] if k not in s and k not in exempt]
        if miss:
            raise ValueError(f"session {s.get('sessionId')} missing keys: {miss}")


if __name__ == "__main__":
    # The host keeps transcripts in a folder closed to other accounts; what is copied out of them
    # stays closed too. Set here and not in main(), so a caller of main() keeps its own mode.
    os.umask(0o077)
    main()
