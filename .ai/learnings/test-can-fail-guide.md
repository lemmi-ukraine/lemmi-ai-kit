## Common Pitfalls

### [2026-12-23] A sentence about a tool's behaviour, proved on the installed release only, was false on an older release the same text's readers may run
- **Context**: test-can-fail-guide: the approved text for `test-conventions`' reference told the reader to set `strict_xfail = true`, and the plan's probe had passed 17 of 17 on the one pytest it ran, 9.1.1.
- **Finding**: On pytest 8.3.0 (the kit's own floor is `pytest>=8.3`) the same probe gave 16 of 17: the option is unknown there, pytest only warns, and a fixed defect leaves the run green, the outcome the sentence is meant to stop. The older name, `xfail_strict`, works on both. The second plan critic had written the right form, and the ruling on its finding turned the two names round. A preparation run of the brief caught it before the build.
- **Impact**: Run the probe of a tool fact on the oldest release the text's readers may have and on the newest one, print the version beside each result, and either choose the form that holds on all of them or name the exception in the text. Fire the probe again after a ruling rewords the sentence.
- **Category**: pitfall
- **Entity**: LAK-S040, LAK-S013, cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: plugins/python/skills/test-conventions/references/vacuous-coverage.md (Proving a test can fail)
- **Scope**: durable

### [2026-12-23] A probe that tried one input per sentence passed in full while the neighbouring input made two of the sentences false
- **Context**: test-can-fail-guide: the patch equalled the approved text byte for byte, two plan-critic runs had read the plan, and its probe passed; the patch reader then raised two Majors, both by running a neighbour of an input the probe had used.
- **Finding**: The probe showed that `raises=AssertionError` keeps out a fixture that raises `RuntimeError`, and the text said it keeps out a fixture's setup error; a fixture that checks with `assert` counts as the known defect and the run is green. The scan rule was right about a planted bad member and silent on a real scan that reads nothing, which passes for ever where the harness empties its stores between tests. The next reader found one more neighbour of each: a subclass of `AssertionError`, and a framework's own routes counted as members.
- **Impact**: For a sentence that says a mechanism keeps something out, probe the kind that is nearest to what the mechanism lets in, not only a far one; for a rule about a collection, probe the empty collection. Core's test-planner says this for a family of test inputs ("A family of inputs tested by its first member"); it holds for the probe behind a shipped sentence too.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S005, LAK-S040
- **Home**: skill:plan-critic
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/test-planner/references/design-techniques.md (A family of inputs tested by its first member)
- **Scope**: durable

### [2026-12-23] Each `git diff` form offered as proof that a file is back as it was missed a state, and three rounds went by before the text named the saved copy
- **Context**: test-can-fail-guide: the paragraph of `test-conventions` that has a reader break guarded code on purpose, see the test fail and undo the break.
- **Finding**: `git diff` prints nothing after a `git restore` that dropped the task's own uncommitted edits, and nothing for a break that is still staged. `git diff HEAD` reads as before while the index still holds the break. Both diffs together are empty before, during and after a break in a file git does not track. Each round fixed the state the last reader had shown and left the next one.
- **Impact**: Where a step breaks a file and puts it back, save the file's bytes and both diffs before the break and compare all three after it; test such a check on a file with staged and unstaged edits, on a break left staged, and on an untracked file before the text ships.
- **Category**: pitfall
- **Entity**: LAK-S040, cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: script
- **Verify-at**: plugins/python/skills/test-conventions/SKILL.md (Tests that pass for the wrong reason)
- **Scope**: durable

## External Service Quirks

### [2026-12-23] pytest 9.2.0 prints `XFAIL at setup of <test>` in its `-rA` summary, so a parser that wants `XFAIL <test>` misses it
- **Context**: test-can-fail-guide: the plan's probe reads each test's outcome from the short summary.
- **Finding**: When a fixture's setup error counts as the expected failure, 8.3.0 and 9.1.1 print `XFAIL <file>::<test>` and 9.2.0 prints `XFAIL at setup of <file>::<test>`. The probe then reported 16 of 17 on 9.2.0 with every fact true, and its brief says to stop on any miss.
- **Impact**: Let a parser of pytest's summary accept the words between the outcome and the test id, and check it against the exit code and the counts on the last line, which are the same on all three releases.
- **Category**: external-api
- **Entity**: cc:Bash
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-23] `FastAPI().routes` already holds four routes, so "the scan read at least one route" is true of an app that has none of its own
- **Context**: test-can-fail-guide: the floor its reference asks for in a test that scans a collection and asserts that none is bad.
- **Finding**: On FastAPI 0.168.4 a new app lists `/openapi.json`, `/docs`, `/docs/oauth2-redirect` and `/redoc`. An app whose routers were never included therefore passes a floor that counts the routes walked; the same floor over the routes that were judged fails, as it should.
- **Impact**: Give such a scan a floor that names a member the project owns (a route the app must have), or count only the members the check judged, never the length of the collection.
- **Category**: external-api
- **Entity**: LAK-S040, LAK-S038
- **Home**: skill:python-conventions
- **Enforce-via**: test
- **Verify-at**: plugins/python/skills/python-conventions/references/coding-patterns.md (The caller's identity comes only from verified request state)
- **Scope**: durable
