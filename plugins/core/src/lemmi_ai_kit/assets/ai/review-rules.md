# Review Rules

> The team's own review rules: what a reviewer, a person or a review skill, applies on top of the
> project's conventions, each with the reason behind it and an example from a real review. A
> reviewer reads the whole file before a review starts, and every finding a rule backs cites the
> rule's id.
>
> **Owner:** {the one person, by name or role, who accepts and retires rules}
>
> **What belongs here:** an agreement the team applies when it reviews a change. **What does not:**
> how a review is run, which is the review skill's own procedure, and a rule every change must
> follow whether or not anyone reviews it, which belongs in the project's `AGENTS.md` or its
> conventions.
>
> **Severity:** the kit's four levels, Blocker, Major, Minor and Question. A Minor that is cosmetic
> or a matter of taste also carries the `nit` flag: it is optional for the author, and it is the
> first class a reviewer drops when choosing what to post. A Question records doubt, so it names
> the severity the finding would have if confirmed and is sorted by that severity, not listed last.
>
> **How a rule arrives:** someone proposes it, or a review skill proposes one after a human
> reviewer made a comment the skill did not make; the owner accepts it before it counts. Where git
> holds this file, a rule counts from the change after the one that brings it: a reviewer reads the
> rules as they stood before the change under review. Every rule carries a bad and a good example
> taken from a real review, because a rule without one is applied differently from one review to the
> next. It names its check too: the command or the search by which the author of a change can try it
> before the review, or "a reader" where there is none. A rule that fires where it should not records
> the case under Known false positives, or the owner retires it.
>
> While the Rules section has no rule, the project has no review rules of its own yet.

## Rules

<!-- One block per rule, in this shape. An id is never reused: a retired rule keeps its block and
     adds "Retired: <date>, <why>". The block below only shows the shape; delete it.

### RULE-01 — Name the unit of a duration in its identifier

- **Area:** configuration values in service code
- **Severity:** Minor, nit
- **Reason:** a bare number hides its unit, and two readers guess two different units.
- **Bad:** `timeout = 30`
- **Good:** `timeout_seconds = 30`
- **Check:** `git grep --untracked -nwE 'timeout|delay|interval' -- '*.py'` lists the names without a unit
- **Provenance:** {the review it came from: a link, or the date and who raised it}
- **Known false positives:** {where it looks as if it applies but does not, or "none known"}
-->
