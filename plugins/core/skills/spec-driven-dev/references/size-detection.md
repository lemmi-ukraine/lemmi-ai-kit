# Task Size Detection — Detailed Reference

## Is it small, and may it start?

Four questions, before the first edit. "Not sure" is a yes. A count of files or lines is only a hint.

1. Area: does more than one part (page, service, skill) behave differently, or is a part new?
2. Blast radius: will anything outside the parts of 1 break, surprise somebody or have to follow? List what depends on the change. Unknown is what you did not open, other people's scripts, and whoever must follow later. Tests and texts that only follow count in neither.
3. Uncertainty: is the cause not shown (a failing test, a log line, the line of code)? Or do two sensible ways end differently for the person, and neither the request nor the code beside it decides? ("Who settles it?" is one; a name, a message or a retry count is not.)
4. Risk: does the change touch sign-in (a check of a session token too), permissions, secrets, money (a price too), personal data, deletion, or a change of already stored data; does it print a step that deletes, gives a right or shows a secret; or would a plain revert leave something behind (changed data, a sent message, a published version)?

| First that fits | Then |
|-|-|
| 3 or 4 "yes", or five lines cannot hold the plan | no small task. Ask: a spec (the score table below sizes it), a smaller change, or no documents? |
| uncertainty, risk, something unknown, or a project rule asks for it | Small: show the plan and wait for a yes, also after "fix it" |
| none of these | Small: show the plan, with what depends on the change, and start |

Another row fits later: stop, show the new plan. The answers stand in the plan, one line with a reason for each yes.
When the task is finished, `close_state.py --finished` of `post-task-review` measures its lines outside tests: from 300 on it is more than a small task.

## Classification Criteria

The score table of `SKILL.md` is read only after three times yes, or when five lines cannot hold the plan, to tell Medium from Large. Each dimension is scored 0 (small), 1 (medium), or 2 (large). Sum all scores for the final classification.

| Total Score | Size | Workflow |
|-------------|------|----------|
| 0–6 | Medium | Lightweight spec (spec + tasks + test plan) |
| 7+ | Large | Full spec (requirements + design + tasks + verification plan) |

## Concrete Examples

### Small Tasks (by the four questions)

The four questions made these tasks Small; their sums are only shown.

**"Add a new field to an existing feature's response model"**
- Questions: area no, blast radius no, uncertainty no, risk yes (a plain revert leaves the column behind) → Small, wait for a yes
- Features: 1 existing → 0
- DB migration: Simple add column → 1
- New endpoints: 0 → 0
- Cross-feature: None → 0
- Architecture: None → 0
- **Total: 1 → SMALL**

**"Fix logging in a single service"**
- Questions: none is yes → Small, start
- Features: 1 existing → 0
- DB migration: No → 0
- New endpoints: 0 → 0
- Cross-feature: None → 0
- Architecture: None → 0
- **Total: 0 → SMALL**

**"Add a new API endpoint to return stats for an existing feature"**
- Questions: none is yes → Small, start
- Features: 1 existing → 0
- DB migration: No → 0
- New endpoints: 1 → 1
- Cross-feature: None → 0
- Architecture: None → 0
- **Total: 1 → SMALL**

### Medium Tasks (Score 0–6)

**"Switch an AI provider's VAD mode from semantic_vad to server_vad with explicit silence gate"**
- Questions: area, blast radius and uncertainty yes (two features and their shared protocol change) → score table
- Features: 2 existing (both features share the realtime config protocol) → 1
- DB migration: No → 0
- New endpoints: 0 → 0
- Cross-feature: Shared protocol change both features must implement → 1
- Architecture: Minor (provider mode choice + new session parameter) → 1
- **Total: 3 → MEDIUM**
- **Note**: This would be wrongly classified as "configuration change" (exempt) without the
  clarification in SKILL.md. The mode switch changes session behavior fundamentally and
  touches a shared protocol — it IS subject to spec classification.

**"Add SSE support for a background job's progress"**
- Questions: area, blast radius and uncertainty yes (a new component, its consumers, a status store to choose) → score table
- Features: 1 with new components → 1
- DB migration: Maybe (job status tracking) → 1
- New endpoints: 1 SSE endpoint → 1
- Cross-feature: None → 0
- Architecture: Minor (SSE pattern) → 1
- **Total: 4 → MEDIUM**

**"Add usage limits to an existing feature"**
- Questions: all four yes (a new component, the shared core module, the limits to choose, a usage table that a revert leaves behind) → score table
- Features: 1 with new components → 1
- DB migration: Yes (usage tracking table) → 1
- New endpoints: 1 (usage status) → 1
- Cross-feature: Reads from a shared core module → 1
- Architecture: None → 0
- **Total: 4 → MEDIUM**

### Large Tasks (Score 7+)

**"Implement a new voice-based assessment feature"**
- Questions: all four yes → score table
- Features: New feature + integration with an existing feature → 2
- DB migration: New tables → 2
- New endpoints: 4+ (CRUD + WebSocket) → 2
- Cross-feature: Integrates with 3 existing features → 2
- Architecture: Major (voice pipeline) → 2
- **Total: 10 → LARGE**

**"Migrate a core feature from polling to WebSocket"**
- Questions: area, blast radius and uncertainty yes (the core feature and all its consumers change) → score table
- Features: Core feature + all consumers → 2
- DB migration: Session state changes → 1
- New endpoints: WebSocket endpoints → 2
- Cross-feature: All features using the migrated feature → 2
- Architecture: Major paradigm shift → 2
- **Total: 9 → LARGE**

## Edge Cases

**"I just want to try something quickly"**
→ User wants to skip spec. Respect the override: classify as Small regardless of heuristic score.

**"This looks small but I'm not sure"**
→ Answer yes to that question. Three times yes makes it no small task; one yes to uncertainty or risk means a plan and a wait for a yes before the first edit.

**"This is a prototype / spike"**
→ Classify as Small. Prototypes are exploratory and shouldn't be constrained by specs. If the prototype succeeds and becomes production work, create a spec then.

## Override Mechanism

The user can override the classification at any time:
- "This is small, skip the spec" → no spec: take the Small path of SKILL.md, with its go-ahead rule
- "Make this a full spec" → create the four Large documents (requirements, design, tasks, verification plan) regardless of score
- "Just do a lightweight spec" → create the three Medium documents (spec, tasks, test plan)

Always accept overrides without argument.
