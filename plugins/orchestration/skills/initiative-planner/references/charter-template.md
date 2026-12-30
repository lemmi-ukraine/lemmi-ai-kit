# Charter template — the level-1 document

The document that must exist **before** an initiative is decomposed. It states what is believed,
what it is worth, and what would prove it wrong.

**Two shapes, one per initiative — never both.** Pick by what a *rejection* would argue about:

| | **PDR** — product requirements | **ADR** — architecture decision |
|---|---|---|
| Rejection argues about | what users get, whether it is worth building | how the system is built, whether the trade is right |
| Lands in | `tasks/FEATURE-{slug}.md` | `tasks/TECH-{slug}.md` |
| Authored by | **`/lemmi-ai-kit-planning:product-brief`**, then add §A below | this template, §A + §C |

**Neither goes in `.specs/`.** That is level 2 (decomposition) and level 3 (slices). A charter that
lands inside a spec directory stops being findable as the initiative's own document.

**The bar for both shapes** is `/lemmi-ai-kit-planning:product-brief`'s Dimension 1 (Problem Strength): *falsifiable,
arguable, carrying at least one concrete number*. If a reasonable colleague could not disagree with
the Goal section, it is not yet a goal.

---

## §A — Shared charter block (BOTH shapes, none optional)

`/lemmi-ai-kit-planning:product-brief` does **not** emit three of these — its template is Decisions · Problem · Behavior ·
Result · UX Content · Out of Scope · Implementation Notes. On the PDR path, run that skill first, then append this block.

```markdown
## Goal

{What is true for a USER when this is done. Two sentences. Not what gets built.}

## Hypothesis

{The causal claim: because <mechanism>, changing <X> moves <metric> <direction> by <amount>.
State the metric's current value, its source, and the window it was measured over.}

## Expected value

{Who benefits · how many · how often. One number with its source and window.
If unknown, write UNKNOWN and name what would retrieve it — do not estimate.}

## Falsifiers

| Falsifier | How it gets measured | Who reads it, by which day | Verdict if it holds, and what undoing costs then |
|---|---|---|---|
| {claim that would kill or redirect this} | {the deliverable that measures it, the bar as a number, and the cases its window needs} | {a person or a named session} by {YYYY-MM-DD} | {close · narrow to lane X · re-file against BACKLOG-Y}; {what has landed by that day, and what taking it back costs} |

## Definition of done

1. {Checkable. Numeric targets may be deferred to a named gate — say which.}
2. {No-regression clause: what must NOT get worse, and the budget.}

## Minimal viable initiative

{The smallest subset that plausibly moves the metric, named as deliverables.
A legitimate stopping point, not a degraded one.}

## Non-goals

{What this deliberately excludes, and why. An empty section is a failure.}

## Operator rules in force

| Rule | Stated or expected | Measured by | Enforced by | Slips counted by |
|---|---|---|---|---|
| {the rule, in the operator's words} | {stated: who said it, and when · expected: the fact that makes it obvious} | {the command run at every landing, its value on the current tree with the commit it was read at, and the fixtures it was fired at} | {a hook switched on for this initiative, a tool grant, or "prose only"} | {who counts a break, and where the count is kept} |

{No rule stated: write "none stated, asked on {YYYY-MM-DD}", never nothing.}

## Open questions

{Each names its gate and its decider.}
```

## §B — PDR-only

Owned by `/lemmi-ai-kit-planning:product-brief` — Decisions · Problem · Behavior · Result · **UX Content** · Out of
Scope · Implementation Notes, plus its mandatory 2–3 assumption challenges. Do not re-author those sections here; run the
skill and append §A.

## §C — ADR-only

```markdown
**Type:** Architecture decision   **Status:** proposed | accepted at Gate {X} | superseded by {doc}

## Context — the forces

{What in the system makes a decision necessary NOW. Coupling, a failure class, a cost curve, a
constraint that blocks something else. Name the code: symbols, not line numbers.}

## Decision

{The architectural choice, stated in one paragraph, in the active voice.}

## Alternatives considered

| Alternative | Why rejected |
|---|---|
| {the obvious one} | {the specific reason, not "worse"} |
| {do nothing} | {always list this one: the best reason for it, then what outweighs that reason} |

## Consequences — split by reversibility

**Easier after this:** {…}
**Harder after this:** {…}
**Hard to undo (one-way doors):** {migrations, published contracts, deployed artifacts with no
review surface, anything with data loss on rollback}
```

> **The one-way-doors list is load-bearing, not decoration.** Irreversibility is the first
> discriminator in `SKILL.md` step 5's tier table, so an ADR that names its one-way doors has
> already routed its own riskiest sessions to `judgment` tier. An ADR with no rejected alternative
> was not a decision; an ADR with no one-way doors is either trivial or has not been thought through.

---

## Structure description — what each field is for

### Goal
User-observable outcome. **"Ship the typed contract" is not a goal; "customers see a delivery date
they can plan around" is.** If the sentence survives unchanged after the implementation approach changes
entirely, it is a goal. This holds for an ADR too — a technical initiative still ends at a user.

### Hypothesis
The **causal** claim, and the only field that can be wrong in an interesting way. Three parts, all
required: mechanism, the metric, the predicted direction and size. Without a current value there is
nothing to compare against later, and the initiative can never be evaluated — only declared done.

> **Weak:** "Improving date coverage will make estimates better."
> **Strong:** "Because the region resolves to `default` for 100% of orders (measured in production,
> a one-month window, n=54), remote orders get the default lead time; restoring the signal should move
> the region distribution off 100% `default` and raise the share of orders delivered on the quoted date."

An ADR's hypothesis is usually about a **cost or a failure rate**, not a product metric: "because
every read path re-fetches the customer profile, p95 grows with item count; caching at the request scope
should flatten it." Same three parts.

### Expected value
Who, how many, how often — with a source. **UNKNOWN is a legitimate value** when paired with what
would retrieve it (the API, the query, the credential, the person). An estimate written where a
measurement belongs becomes load-bearing in later documents and nobody re-checks it.

Read the volume honestly in both directions. A lane covering 12.7% of rows but 37.6% of sessions is
neither the majority case nor a niche, and writing only the flattering number decides scope by
omission.

**Past volume measures the exposure that produced it.** Before a value estimate or a falsifier leans
on past volume (uses, views, requests), ask whether exposure (discoverability, gating, a paywall, a
pending release) has changed or is about to. If it has, past volume measures the old exposure and
says nothing about the new one: set an absolute target, measured forward from the change, and make
the release sequencing a gate decision. A falsifier of "fewer than N uses in D days, park the rest"
would park most of the remaining deliverables in the very window in which a change makes the feature
visible. Evidence level: observed in one project's notes, not yet repeated; an uncalibrated default.

### Falsifiers
**The first deliverable should be able to kill the initiative.** Each falsifier names the deliverable
that measures it and the verdict it forces — including "re-file this against another backlog", which
is a success for the process even though it reads like a failure.

A falsifier nobody has scheduled a measurement for is a disclaimer, not a falsifier. So its row names
who reads the result and the last day for it: a falsifier that nobody has read by that day goes to the
operator as unread, never as passed. Where the day hangs on a release, write the event and the latest
day beside it. The last cell says what will have landed by then and what taking it back costs, because
that price decides whether the verdict can still be carried out. Evidence level: of the last three
charters of one project none named all three; one named a reader and a day, for one falsifier of three.

**A bar is a number with a decision rule.** A bar worded "rare" or "near zero" lets a zero on a thin
window read as a pass while the interval around it still holds the rate the work was meant to
change. Write the bar as a rate or a count and read the measurement's 95% interval against it: the
falsifier holds only when the whole interval lies on the side of the bar its claim names, fails when
the whole interval lies on the other side, and is otherwise undecided, which extends the window or
goes to the operator and is never read as a pass. For a proportion the Wilson interval takes one
line: zero events in n cases still allow up to 3.84/(n + 3.84), so 0 of 30 still allows 11.35%, and
a zero shows a rate below the bar only once n exceeds 3.84 × (1 − bar)/bar (73 cases for a 5% bar).
Size the window from traffic to that count when the measurement is scheduled. The
`metric-validity-check` skill calls the same state UNDERPOWERED: an underpowered null is not a null.
Evidence level: one project's plan, whose four falsifiers said "rare" and "near zero"; an
uncalibrated default.

A falsifier built on past volume needs the exposure check from Expected value first.

### Definition of done
Checkable statements. Numeric targets may be set later **at a named gate** from a baseline rather
than guessed now — say which gate. Always include the no-regression clause: an initiative that
improves its target metric while degrading a neighbouring one has not succeeded, and without a
recorded budget nobody will notice. A goal that names several parts gets a count for each of them: in
one project a single total looked good while dozens of open items lay in the parts the goal had named.

### Minimal viable initiative
Present it so the operator chooses **UP** from the smallest scope rather than **DOWN** from the
elaborate one. Name the elective deliverables explicitly so a gate approves them rather than
inheriting them.

### Non-goals
Every initiative has boundaries. The useful ones are the boundaries someone **will** try to cross
during implementation. If a non-goal conflicts with the chosen build order, say so here rather than
letting the conflict surface as a surprise at a gate — that is a decision for the operator, not for
whoever notices first.

### Operator rules in force
The rules the operator has stated about how this initiative may run, and the rules the operator
would state if asked. A **stated** rule is one the operator has already said. An **expected** rule
follows from a fact about the work: a public repository means nothing private may reach anything
pushed, a shared tree means disjoint file sets, a consumer that installs the work means it must run
from a fresh copy. Ask for the expected ones at the charter, because a rule that arrives after the
gates are green meets gates that cannot see it (observed, 2026-11-03: the operator ruled that a
repository was public, and must carry no project information, on the eighth day of an initiative,
with every gate green and the forbidden content already tracked).

**Measure the rule itself.** A green gate says nothing about a rule it does not encode. Each row
names the command that measures its rule on every landing, written as a comparison with its
baseline: run it once on the current tree and record the value with the commit it was read at,
because a check that expects one entry from `git worktree list` already fails in a checkout that
lists three. Before its first reading, fire it in a scratch folder, with synthetic values, at a
planted violation, at a clean document and, when it matches text, at a document that only states
the rule: a measure that cannot tell that last document from the first reads every page that quotes
the rule as a slip (post-task-review's fixture-design reference in the Core pack, the section "A
checker keyed on text cannot tell a mention from a use"). A public repository, for example, means a
forbidden-content scan on every landing, built with a planted control. Run each row's command before
asking the operator for a push; the gates that ran are not evidence for it.

- **Anchor a measure to the violating shape**, a trailer line, an import line or a command at the
  start of a line, never to the rule's keyword or a bare path; where no syntax tells use from
  mention (a tool name), print the matching lines with `grep -n` and read them. Under cmd.exe `^` is
  an escape character, so quote an anchored pattern there.
- **A document that records its own checks matches its own record.** Spell the needle with a
  one-character bracket class (`n[o]ne`), in the command run and in the command recorded.
- **Git changes what a measure reads.** A staged check reads only the index that `GIT_INDEX_FILE`
  names, so point it at the private index when layers are built in one, setting the variable inside
  the script that runs it ([12m](../../parallel-session-safety/references/shared-index-protocol.md)
  has the recipe); test `git merge-base --is-ancestor` for exactly exit 1, because 128 means a ref
  did not resolve; strip the two-character prefix of `git branch` output before comparing it.

Evidence level: measured at planted and clean fixtures in one project's scratch repository and met
again in a second charter two days later; an uncalibrated default.

**Name what enforces the rule, and who counts the slips.** A rule that only a brief states gets
broken ([dispatch-economics.md](dispatch-economics.md) section 2 gives the measured rate), so each
row names the hook, tool grant or gate that enforces it for this initiative. Where that is a hook,
switch it on before the first wave: Core's shell-prefix hook does nothing until
`.ai/shell-prefix-hook.json` says `{"enabled": true}`, and the switch is flipped while no peer
session is mid-task. Each row also names who counts a break of the rule, and where the count is
kept, so a slip is a number and not a memory.

### Alternatives considered (ADR)
"Do nothing" is always an alternative and always listed, with the best case that somebody who wants it
would make: the person who approves the work has a right to its strongest objection, and two charters of
one project gave only the reasons against doing nothing. A rejection reason must be specific enough
that someone could argue with it — "worse performance" is not a reason, "adds a second round-trip on
every question, and questions are the hot path at ~1,500/month" is.

### Consequences (ADR)
The **Harder after this** column is the one people skip, and it is where the honest cost lives. The
**one-way doors** list feeds step 5's tier routing and step 7's gate design — anything on it should
have an operator gate in front of it.

---

## Aging — charters are claims, not facts

A charter older than **~1 week** is re-verified before anything is planned on it:

- Re-anchor every claim **by symbol** (`grep -n` the symbol now) — never by a line number the
  document recorded. Anchors drift even when quotes are perfect.
- Re-measure every frequency claim against fresh data and **state the window**.
- Record which conclusions were **falsified**, so the next reader does not re-trust them.

Docs age in a specific direction: severity inflates (written at peak alarm, never re-measured) while
mechanism claims go stale under refactors. One audit of a doc in this state found **4 load-bearing
conclusions false**, including a prescribed fix that crashes on a unique constraint — and measuring
inverted the priority rather than confirming it.
