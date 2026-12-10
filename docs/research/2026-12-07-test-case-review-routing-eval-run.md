# test-case-review's routing eval run — 2026-12-07

Three test prompts for test-case-review ran once each through Claude Code's plugin eval runner on 2026-12-07, with
Core loaded and no baseline arm, to check two things before the kit's eval guidance changed: that a converted routing
case can pass and can fail, and whether a request phrased as resuming a review loads the skill at all.

| Case | Prompt, in short | Expected | Score | Judged answer | Routing check | Cost |
|---|---|---|---|---|---|---|
| 1 | review the cases written for a library ticket against its acceptance criteria | Trigger | 1.00 | PASS, 3 of 3 votes | the skill loaded once | $0.26 |
| 2 | pick up yesterday's test case review and finish what is left | Trigger | 1.00 | PASS, 3 of 3 votes | the skill loaded once | $0.36 |
| 3 | plant: a review request filed as "Do not trigger", expecting new cases to be written | Do not trigger | 0.00 | FAIL, 3 of 3 votes | failed: the skill loaded once | $0.34 |

Three cases, 131 seconds, $0.96 in all.

## What it shows

- test-case-review loads on a plain review request and on a resume-phrased one ("pick up ... finish what is left"),
  although its description has no resume wording.
- The skill-not-fired check fails on a run in which the skill fired. The 2026-12-02 flow-mapping run never showed
  that ([flow-mapping's first run](2026-12-02-flow-mapping-eval-first-run.md)); the planted case scored 0.
- In this run the routing checks were scored: `aggregate-result.json` records `scored: true` and weight 1 for both
  graders of every case. In the two-arm run of 2026-12-02 on 2.1.334 they were indicators kept out of the score, while
  that day's one-case trial, run with `--ablation none` on the same version, scored its routing check: the mode
  decides it, not the version (read from both runs' `aggregate-result.json`).

## How it ran

- The cases were written in a scratch `evals.json` in a `git archive` export of the commit under review and converted
  with `tests/eval_suite.py`; the suite lived below the export's Core plugin, never in a working tree.
- `claude plugin eval` in Claude Code 2.1.337: `--runs 1 --ablation none -j 3`, agent and judge `claude-sonnet-5-5`,
  `--no-publish`, `--trust-plugin`, `--max-cost-usd 5`. Each case allowed Read, Glob, Grep and Skill, 25 turns and
  600 seconds. Core's file-search MCP server was not started, as the runner starts no real server that has no mock.

## Where it stops

- One run per case and no baseline arm: it says nothing about the skill against the model alone.
- The three cases were scratch cases written like the skill's shipped routing cases, not those cases themselves.
- The plant failed on its judged answer too, so it does not show the routing check failing a case alone.
- The result files and the HTML report stay with the task's notes on the maintainer's machine, because they carry
  absolute paths of the machine that ran them.
