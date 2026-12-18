## Common Pitfalls

### [2026-12-17] An approved prototype can contradict its own plan's text: test each fault against every line the code prints
- **Context**: session-start-build-notice (layer N1 of kit-safety-and-host-hardening): the plan was approved with its prototype patch, whose cases ran each of 16 broken-file faults only against a root due for the "not checked" line
- **Finding**: The prototype read the marketplace record only on the way to the second line, so with that file missing, a list or without a fetch time, a waiting update was still printed, while the plan's Change 4 and AC-06 say any file that cannot be measured silences the arm. The prototype's own cases were green because none paired a fault with the other line; the build's cases, each fault against both lines, failed exactly those 5 cases on the prototype's hook
- **Impact**: When a plan ships with a prototype, read the prototype against the plan's acceptance criteria, not only its tests: for a fault table, run each fault against every output the code can produce (here both lines, 32 cases where the prototype had 16), and log the difference as a change row. A green prototype is evidence about the cases it wrote, not about the plan
- **Category**: pitfall
- **Entity**: none
- **Home**: skill:spec-driven-dev
- **Enforce-via**: test
- **Verify-at**: tests/test_nudge_learnings_drain.py::test_what_cannot_be_measured_is_not_reported_and_costs_no_other_arm
- **Scope**: durable

## Pattern Discoveries

### [2026-12-17] A builder's mutants miss the normalising calls: each needs the input that only it handles
- **Context**: session-start-build-notice (layer N1), review 1: the builder's script caught 17 of 17 mutants, the independent reviewer's caught 7 of 10, and the 3 survivors each removed one normalising call
- **Finding**: `fullmatch` to `match` survived because no case planted a build with a suffix; dating the fetch in UTC instead of the local zone survived because the tests ran with one zone, where both give the same day; dropping the seed path's normalisation survived because every case named the seed exactly as the root is written (and `abspath` itself was too weak: a seed named through a link got the line at every start). Each call was right or nearly right, and nothing would have shown a later edit breaking it
- **Impact**: For every normalising call in a guard (anchoring a match, converting a time zone, resolving a path, folding case), write the mutant that drops it and the case that only it handles: a suffixed value, a run in a zone five hours off UTC (`TZ` plus `time.tzset`, skipped where it is missing), a symbolic link. The close round added 3 such cases and 5 mutants (22 of 22 caught)
- **Category**: pattern
- **Entity**: none
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_nudge_learnings_drain.py::test_the_last_fetch_is_dated_in_the_persons_time_zone_as_today_is
- **Scope**: durable
