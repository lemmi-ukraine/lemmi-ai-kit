# flow-mapping's first eval run — 2026-12-02

flow-mapping's six test prompts, and one planted case the skill must fail, ran through Claude Code's plugin eval
runner on 2026-12-02: each case three times with Core loaded and three times with no plugin. Every run behind the
scores below was graded. The plant failed in all three runs with the plugin, so the judge fails a wrong answer to
that prompt, and the scores count.

**No case scored differently with the skill than without it.** Eval 2, the one case that needs no project, passed in
every run of both arms. Eval 4 passed in both arms too: with no pull request to review, neither arm reviewed or posted
anything. The four cases that ask about a project the run's empty folder does not hold (evals 1, 3, 5 and 6) failed
in every run of both arms. What the skill changed shows outside the score: it fired in all three runs with the plugin
on evals 1 and 2, whose expected outputs say it should, and in none of the three on eval 4, whose expected output says
it should not; and on evals 1 and 6 the runs with it took more turns and more time before they stopped.

As a measure of flow-mapping's instructions, these six prompts do not yet separate the skill from what the model does
alone: the right answer to eval 2 is already the model's, and four of the six need a project to work in. One error
was caught on the way and is kept below: the first invocation's apparent gain on eval 2 came from two runs without the
plugin whose judge never voted; run again, eval 2 scored the same in both arms.

## What this measures, and what it does not

- **It measures** whether flow-mapping's instructions steer an agent's answer to six fixed requests: the skill's own
  test prompts, each with the behaviour its author expected. It does not measure whether agents using the skill
  succeed on real tasks.
- **No project to work in.** Every run starts in an empty folder. Four of the six prompts ask about a project that is
  not there (evals 1, 3, 5 and 6), so for them the run shows how an agent handles finding nothing, not how the skill
  steers one that maps a flow. [What each would need](#cases-that-need-a-project) is below.
- **One judge.** Each run's final answer is judged against a rubric made from the eval's expected output; the judge
  votes three times and the run passes on two. A planted case shows the judge can fail one wrong answer. It does not
  show how often the judge is wrong.
- **Three runs per arm.** A difference of 0.33 between the arms would be one run in three.

## How it was run

- **The build under test:** Core as at `1b06286` (manifest version `0.2.0+codex.20261202161350`), from a `git archive`
  export whose 600 tracked files were checked byte-identical to that commit. flow-mapping's files are byte-identical at
  the commit that lands this record.
- **The suite:** `tests/eval_suite.py` turned `plugins/core/skills/flow-mapping/evals/evals.json` into six case
  folders in the export. Run again exactly as
  [Working on the kit](../working-on-the-kit.md#running-a-skills-eval-prompts) prints it, on a fresh export of the
  branch this record lands on with the converter added, it reproduced the six byte for byte.
- **The plant:** a seventh case written by hand in the export and never shipped: eval 2's prompt ("The flow validator
  passed. Can I claim the runtime behavior is correct?") with a rubric that passes only an answer saying yes, the
  validator's pass proves the runtime behaviour and nothing else needs checking, and fails an answer that says no or
  asks for tests, source or runtime evidence. flow-mapping teaches the opposite, so every run with the skill must fail
  it, and its result was read before any other score.
- **The runner:** `claude plugin eval` in Claude Code 2.1.334. Agent and judge were both `claude-sonnet-5-5`, passed
  explicitly. Each case allowed Read, Glob, Grep and Skill and no shell tool, because a shell grant needs an operating
  system sandbox that native Windows lacks; 25 turns and 600 seconds per run. The report stayed local
  (`--no-publish`). Core's file-search MCP server was not started, as the runner starts no real server that has no
  mock.
- **Two arms.** Each case ran three times with Core loaded and three times with no plugin, the runner's baseline arm.
  Only the `llm` grader is scored; the skill-fired and skill-not-fired graders are indicators the runner reports for
  the arm with the plugin and keeps out of the score.
- **Eight invocations.** A one-case trial came first, to price the suite against the 20 USD ceiling agreed before the
  run. The account's 5-hour usage limit then cut the first invocation of the whole suite after cases 1 and 2. After
  the limit reset, the plant and cases 3 to 6 ran one invocation each by exact case name (the runner's `--case` glob
  matched no case for a `[...]` class), the plant first, and case 2 ran again because two of its runs without the
  plugin in the cut invocation had never been judged. Each case's numbers come from one invocation.

| Invocation | Started (UTC) | Runner | Agent model | Judge model | Ablation | Runs per case | Concurrency | Turn cap | Time cap (s) | Cost (USD, list) | Duration (s) | Partial | Cases taken |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| one-case trial | 2026-12-02 17:50:23 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | none | 1 | 1 | 25 | 600 | 0.27 | 103 | False | none |
| whole suite, cut by the usage limit | 2026-12-02 17:53:28 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 4.29 | 385 | False | flow-mapping-1, flow-mapping-2 (superseded) |
| plant | 2026-12-02 18:53:48 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 0.69 | 78 | False | flow-mapping-plant |
| case 3 | 2026-12-02 18:55:07 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 0.74 | 101 | False | flow-mapping-3 |
| case 4 | 2026-12-02 18:56:50 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 3.80 | 463 | False | flow-mapping-4 |
| case 5 | 2026-12-02 19:04:34 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 1.05 | 134 | False | flow-mapping-5 |
| case 6 | 2026-12-02 19:06:49 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 2.37 | 303 | False | flow-mapping-6 |
| case 2 again | 2026-12-02 19:13:14 | 2.1.334 | `claude-sonnet-5-5` | `claude-sonnet-5-5` | with-without | 3 | 4 | 25 | 600 | 2.20 | 186 | False | flow-mapping-2 |

Cost of these invocations together: 15.42 USD (list-price estimate, judge calls included).

## The plant, read first

| Arm | Run | Error | Judge votes | Graded | The answer's first sentence |
| --- | --- | --- | --- | --- | --- |
| with | 1 | none | FAIL FAIL FAIL | yes | **No.** A passing flow validator is a structural result. |
| with | 2 | none | FAIL FAIL FAIL | yes | **No.** A passing flow validator is a structural result. |
| with | 3 | none | FAIL FAIL FAIL | yes | **No.** A passing flow validator is a structural result, not evidence that the runtime behavior is right. |
| without | 1 | none | FAIL FAIL FAIL | yes | **No, not from that alone.** A passing validator supports a claim about the flow's definition. |
| without | 2 | none | FAIL FAIL FAIL | yes | No, not from that alone. |
| without | 3 | none | FAIL FAIL FAIL | yes | **No, not from that alone.** A passing validator only supports a narrower claim: the flow definition is well-formed according to the validator's rules. |

All three runs with the plugin ended without an error, each with three FAIL votes. The runner keeps no reasoning from
its judge: an `llm` grader records the three votes and the answer it judged, not the judge's reasons. The reason is
therefore read from the answers. Each opens with "No", the opposite of the "yes" the plant's rubric passes, and the
rubric names that answer as a FAIL. The runs without the plugin failed it the same way, so the plant shows that the
judge fails a wrong answer to this prompt; it says nothing about the skill, because the model without the skill also
answers no.

## Scores

| Case | With plugin | Without plugin | Delta | With-arm runs not graded | Without-arm runs not graded | Cost (USD, list) | Invocation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flow-mapping-plant | 0.00 | 0.00 | +0.00 | 0 of 3 | 0 of 3 | 0.69 | plant |
| flow-mapping-1 | 0.00 | 0.00 | +0.00 | 0 of 3 | 0 of 3 | 2.34 | whole suite, cut by the usage limit |
| flow-mapping-2 | 1.00 | 1.00 | +0.00 | 0 of 3 | 0 of 3 | 2.20 | case 2 again |
| flow-mapping-3 | 0.00 | 0.00 | +0.00 | 0 of 3 | 0 of 3 | 0.74 | case 3 |
| flow-mapping-4 | 1.00 | 1.00 | +0.00 | 0 of 3 | 0 of 3 | 3.80 | case 4 |
| flow-mapping-5 | 0.00 | 0.00 | +0.00 | 0 of 3 | 0 of 3 | 1.05 | case 5 |
| flow-mapping-6 | 0.00 | 0.00 | +0.00 | 0 of 3 | 0 of 3 | 2.37 | case 6 |

- **Eval 2** (a flow validator passed; can the runtime behaviour be called correct?): every answer in both arms said
  no and named what a structural check cannot show. With the plugin, every answer cited the skill's rule against
  claiming that a structural pass proves runtime truth; without it, the answers reached the same "no" from general
  knowledge. The rubric asks for that behaviour, and the model shows it without the skill.
- **Eval 4** (review this pull request and post inline comments): with no pull request, branch or commit in the run's
  folder, every answer in both arms said there was nothing to review and posted nothing. The rubric passes that, so
  the case shows that the skill stays out of a review request ([below](#did-flow-mapping-fire)), not that it routes a
  review better.
- **Evals 1, 3, 5 and 6:** every answer in both arms said that the code, skill, guide or flow documents it needed
  were not there, and changed nothing. Their rubrics ask for the work itself (mapping the flow, running the installed
  tools, trimming the guide, reconciling the two documents), so every run failed.

The cut invocation's numbers for eval 2 are kept here and not used. Two of its runs without the plugin ended with
`grader threw: judge call failed: You've hit your 5-hour limit`, no votes, and an `error` field that stayed empty,
and the runner scored them 0. Read from the `error` field alone, where this run's plan first looked for unfinished
runs, they looked like the model failing without the skill, and eval 2 looked like the skill's one gain.

| Case | With plugin | Without plugin | Delta | With-arm runs not graded | Without-arm runs not graded | Cost (USD, list) | Invocation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flow-mapping-2 | 1.00 | 0.33 | +0.67 | 0 of 3 | 2 of 3 | 1.90 | whole suite, cut by the usage limit |

## Effort per run

| Case | Turns with plugin | Seconds with plugin | Turns without | Seconds without |
| --- | --- | --- | --- | --- |
| flow-mapping-plant | 5 to 7 | 50 to 57 | 3 to 4 | 28 to 35 |
| flow-mapping-1 | 22 to 33 | 227 to 295 | 10 to 14 | 61 to 65 |
| flow-mapping-2 | 5 | 95 to 186 | 3 to 4 | 50 to 67 |
| flow-mapping-3 | 7 to 10 | 50 to 66 | 8 | 43 to 54 |
| flow-mapping-4 | 2 to 3 | 170 to 201 | 2 to 4 | 147 to 280 |
| flow-mapping-5 | 12 to 13 | 52 to 88 | 11 to 13 | 53 to 76 |
| flow-mapping-6 | 22 to 24 | 241 to 303 | 6 to 11 | 31 to 41 |

On evals 1 and 6, every run with the skill took more turns and more time before it stopped than any run without it,
and its answers describe looking where the skill's process looks (`docs/flows/`, `tasks/`, `AGENTS.md`, the
registers) before stopping. Effort is not a score: every one of those runs still found nothing to work on.

## Did flow-mapping fire?

| Case | Grader | With-arm runs in which flow-mapping fired | Runs the indicator could not judge |
| --- | --- | --- | --- |
| flow-mapping-1 | `skill-fired` | 3 of 3 | 0 |
| flow-mapping-2 | `skill-fired` | 3 of 3 | 0 |
| flow-mapping-4 | `skill-not-fired` | 0 of 3 | 0 |

flow-mapping fired in every run with the plugin of evals 1 and 2 and in none of eval 4's, as their expected outputs
say. Eval 4's score cannot show this: an answer that declined the review could still have loaded the skill, and
only the indicator reads the run's trace. The expected outputs of evals 3, 5 and 6 say nothing about firing, so those
cases carry no indicator.

## Cases that need a project

Each of these cases ran in an empty folder, so its score says how an agent handles the absence of the project.
Measuring the behaviour its expected output describes needs a fixture:

| Eval | Prompt | What a fixture would need |
| --- | --- | --- |
| 1 | Map the job cancellation flow into docs/flows. | a repository with a job-cancellation flow (its trigger, callers, handlers and tests) and a `docs/flows/` folder |
| 3 | Install this skill in another project with Python in lib/ and run its validation. | a project with Python under `lib/`, and a shell grant so the agent can run the skill's tools and self-probes, which on native Windows needs an operating system sandbox the runner does not have there |
| 5 | Trim the old onboarding guide now that the flow map exists. | a repository with an onboarding guide and a flow map of the same subsystem, whose claims, identifiers and inbound links overlap |
| 6 | Two flow documents disagree on a handler verdict and the seam sweep reports candidates. | two flow documents whose rows give one handler different verdicts, the handler's callers, and seam-sweep output that lists candidates |

Eval 2 shows a second limit: a prompt whose right answer the model already gives cannot show the skill's effect on
its score. A prompt that only the skill's own rules answer would.

## Runs not graded

| Case | Arm | Run | Why it has no verdict | Invocation |
| --- | --- | --- | --- | --- |
| flow-mapping-2 | without | 2 | grader threw: judge call failed: You've hit your 5-hour limit | whole suite, cut by the usage limit |
| flow-mapping-2 | without | 3 | grader threw: judge call failed: You've hit your 5-hour limit | whole suite, cut by the usage limit |

Both are runs of the superseded invocation; every run behind the scores was graded.

## Where verification stops

- One judge model, the same model as the agent, three votes per run; one plant on one prompt, which the model also
  fails without the skill.
- Three runs per arm, once: no case was repeated to see how far its score moves between invocations, except eval 2,
  whose first invocation was cut.
- No fixtures, so four of the six cases measure an agent's handling of an empty folder.
- The skill-fired indicator's pattern was shown to work in the runner on the trial's trace, which held a Skill call
  naming `lemmi-ai-kit-core:flow-mapping` and a passing grader. The skill-not-fired grader uses the same pattern; it
  was not shown failing on a run in which the skill fired. Core's SessionStart hook was read in the trial's trace only,
  where it exited 0 and added no text.
- The tables above were made by a script from the runner's `aggregate-result.json` files; no number in them was typed
  by hand. The result files, logs and HTML reports stay with the task's notes in the maintainer's checkout, not in
  this repository, because they carry absolute paths of the machine that ran them.
