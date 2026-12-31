# Overview: {task-name}

> Read this first. It indexes the spec: one-line gists and links, never the content itself.

<!-- Rules: references/overview-and-changes.md in the spec-driven-dev skill. Rows are one line each.
     Keep everything above "Changes after approval" within about 60 lines: when a refresh would pass
     60, shorten the gists of approved rows first, and never drop a row. Delete each comment once its
     section is filled. -->

## What and why

<!-- At most five plain lines, the last one the size: what this work delivers and why it is needed. -->

{What the work delivers and why it is needed.}

Size: {Medium or Large}, judged {YYYY-MM-DD} by {who}, because {the answers or the score that decided it}

## Documents

<!-- One row per spec document, in reading order. Approval records an event, never a state: empty until the document is approved. -->

| Document | What it holds | Approval |
| --- | --- | --- |
| [{document}.md]({document}.md) | {Its content in one line} | {approved YYYY-MM-DD by who} |

## Key decisions

<!-- Detail links the section that holds the decision. Gate is the document under review when it was proposed (spec for a Medium spec, implementation after approval). Approval stays empty while it is proposed. -->

| Id | Decision | Detail | Gate | Approval |
| --- | --- | --- | --- | --- |
| D-01 | {The decision in one line} | {Link to the section that holds the detail} | {gate} | {approved YYYY-MM-DD by who} |

## Main risks

<!-- Up to five R- ids from the risk table (design.md; spec.md for a Medium spec). Before a design exists, write only: Set at the design gate. -->

| Id | Risk | Detail |
| --- | --- | --- |
| R-01 | {The risk in one line} | [design.md, Risk Assessment](design.md#risk-assessment) |

## Open questions

<!-- Blocks names what waits for the answer. Gate is the document under review when the question was raised. Answer stays empty while the question is open. -->

| Id | Question | Who answers | Blocks | Gate | Answer |
| --- | --- | --- | --- | --- | --- |
| Q-01 | {The question} | {Who} | {What waits for the answer} | {gate} | {The answer, who gave it and when} |

## Changes after approval

<!-- One row per change found after approval; no row before the first. Kind is detail, design or scope: when unsure, take the higher kind. -->

| Id | Date | Was → now | Why | Kind | Agreed | Updated |
| --- | --- | --- | --- | --- | --- | --- |
| CH-01 | {YYYY-MM-DD} | {Was} → {now} | {Why} | {detail / design / scope} | {none needed, agreed YYYY-MM-DD by who, or delegated (ruling, date)} | {Documents and sections, tasks, tests} |

## Human docs to update

<!-- One line that links the spec's Documentation Impact table (design.md; spec.md for a Medium spec). Before a design exists, write only: Set at the design gate. -->

See [design.md, Documentation Impact](design.md#documentation-impact).
