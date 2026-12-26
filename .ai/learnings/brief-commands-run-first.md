## Performance Insights

### [2026-12-22] A full suite in a fresh `--no-local` clone took over an hour to reach 83% on this Mac
- **Context**: brief-commands-run-first, the patch reviewer added the whole suite to the plan's checks in its own clone, beside other sessions' runs.
- **Finding**: The reviewer stopped its run after about 62 minutes at 83% by pytest's progress line; the batch's gates run the suite again on the integrated tree anyway.
- **Impact**: A reviewer brief that asks for the plan's checks does not add the whole suite; the targeted tests and `-m whole_surface` cover a text patch, and the freeze runs the full gates once.
- **Category**: performance
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

