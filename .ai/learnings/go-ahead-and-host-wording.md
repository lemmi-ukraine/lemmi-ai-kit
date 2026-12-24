## External Service Quirks

### [2026-12-23] `gh pr` takes its host from the remote, but `gh api` goes to github.com when the user is signed in to several hosts, and `--hostname` takes an ssh alias literally
- **Context**: go-ahead-and-host-wording, the patch review and the read of its fix: two pull request skills said that they work on a GitHub Enterprise host.
- **Finding**: Measured with gh 2.106.1 on a remote of a made-up Enterprise host, signed in to it and to github.com: `gh pr view` asked the Enterprise host, while `gh api repos/{owner}/{repo}/...`, a review post included, went to `api.github.com` with owner and repository filled from the Enterprise remote. With `--hostname <host>` each call went to the right host. `gh pr view` also resolves an ssh alias, but `gh auth status --hostname <alias>` answers "not logged into any accounts" for a host the user is signed in to. A `GH_TOKEN` is not sent to an Enterprise Server host: that takes `GH_ENTERPRISE_TOKEN`, with `GH_HOST` so that the placeholders are filled.
- **Impact**: A skill or script that supports Enterprise reads the host from `gh pr view <n or link> --json url`, never from `git remote -v` alone, and passes it as `--hostname` on every `gh api` and `gh auth` call. Without it a review of a private repository can be posted to github.com.
- **Category**: external-api
- **Entity**: cc:Bash, LAK-S035, LAK-S034
- **Home**: skill:pr-review-concise
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/pr-review-concise/SKILL.md section "When this skill activates"
- **Scope**: durable

### [2026-12-23] `gh` gives one message for every host it does not know, so its failure never shows whether a login would help, while its answer does show a GitHub host
- **Context**: go-ahead-and-host-wording: a skill asked for `gh auth login` whenever `gh auth status` failed, on GitLab remotes too.
- **Finding**: For GitLab, Bitbucket and an unknown company host `gh pr view` prints the same line, "none of the git remotes configured for this repository point to a known GitHub host", with the advice to log in, and exits 1. On GitHub Enterprise that advice is right, on the others a login changes nothing. With no login at all it asks for one, exit 4, whatever the remote. An ssh alias of github.com or of an Enterprise host it is signed in to gets an answer.
- **Impact**: Word a stop on another host by the host in the link or the remote. Where the name does not show the product, go on when `gh pr view` answers, and ask the user before a stop or a login request when it does not. Never branch on `gh`'s error text or exit code.
- **Category**: external-api
- **Entity**: cc:Bash, LAK-S034
- **Home**: skill:pr-comment-resolver
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/pr-comment-resolver/SKILL.md paragraph "Getting the comments, and posting replies"
- **Scope**: durable

## Common Pitfalls

### [2026-12-23] A sentence that says what a skill supports is a claim about every command already in it, and the patch that adds it changes none of them
- **Context**: go-ahead-and-host-wording: the plan's stop on other hosts said "github.com or a GitHub Enterprise host", and two plan reviews and the build passed it.
- **Finding**: The `gh api` commands were older than the patch and in none of its hunks, so no check of the diff read them. The patch review ran `gh pr view`, a comment read, a GraphQL query and the review post against an Enterprise remote and found the one Major of the patch: the `gh api` calls went to the wrong host. The fix read then found that an older note named a token variable such a host does not use.
- **Impact**: When a change says that a skill works on a platform, a host or a version, list every command of the skill and its references (`git grep -n 'gh ' -- <skill folder>`) and run each one there, or name in the sentence what was not run.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S035, LAK-S034
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/pr-review-concise/references/posting-protocol.md
- **Scope**: durable

### [2026-12-23] An example in a new rule can argue against a stricter rule that is always loaded
- **Context**: go-ahead-and-host-wording: the new line for Small tasks gives "fix it" as an example of a go-ahead.
- **Finding**: The seeded `AGENTS.md` wants a brief plan before a bug fix, and an approval above one file. "Fix it" is what a user says for a bug, so the example alone would have told the agent to skip that rule. The sweep for the sentence being replaced could not show this, because the stricter rule shares no words with it. One clause settles it: "A stricter project rule, such as a plan before a bug fix, still holds."
- **Impact**: For each example in a new rule, search the always-loaded files for a rule on the same situation, not only for the old wording, and say in the new rule which of the two wins.
- **Category**: pitfall
- **Entity**: LAK-S004
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md section "Small Tasks"
- **Scope**: durable

### [2026-12-23] A rule that says "ask" needs an answer for a run with nobody to ask at each "ask", and its fallback must repeat every condition that allowed the act
- **Context**: go-ahead-and-host-wording: one line that says when a Small task may start and when a branch may be created or switched.
- **Finding**: The line said what a run with nobody to ask does when there is no go-ahead, and was silent at its second "ask" (another task's branch is checked out), so a reader could take the difference as leave to choose; a reader who answered the cases from the line alone found it. Earlier the same line allowed a branch that the user or a project rule "asks for", but fell back to a question when none "was agreed", so a user who had just named a branch would have been asked again. Plan review found that with three cases outside the plan's table.
- **Impact**: Walk a permission rule one "ask" at a time with nobody there, and compare the fallback's condition word for word with the condition that allows the act. Give a fresh reader the cases without the answers, and let them add cases of their own: both gaps came from outside the plan's table.
- **Category**: pitfall
- **Entity**: LAK-S004, LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md section "Small Tasks"
- **Scope**: durable

### [2026-12-23] A limit added to a skill's description does not reach its two other summaries, and no test says so
- **Context**: go-ahead-and-host-wording: `pr-review-concise`'s description now says GitHub.
- **Finding**: The skill's line in the root `CLAUDE.md` catalog and its `summary` in `assets/manifest.toml` still say "a pull request" with no host, and the marked whole-surface tests, the README counts and `audit-skills` passed. Here both were left on purpose: the host picks a skill by its description, and a changed summary changes the skill index of every project that keeps one.
- **Impact**: When a description changes in meaning, read the catalog line and the registry summary by hand, and record whether each follows or stays, with the reason.
- **Category**: pitfall
- **Entity**: LAK-S035
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/manifest.toml
- **Scope**: durable

### [2026-12-23] A trial merge against another branch's tip misses the edits in its worktree, and an edit on the line next to one of those conflicts
- **Context**: go-ahead-and-host-wording: another task's worktree held uncommitted edits to the same `SKILL.md`, on lines beside the one the plan first wanted to change.
- **Finding**: `git merge-tree` against the branch tip showed no conflict in that file. `git merge-file` with the worktree's copy gave one as soon as line 77 was edited, because the worktree changes line 78: git reports neighbouring changed lines as one conflict although neither side touched the other's line. The plan left line 77 alone and put the rule on a line of its own.
- **Impact**: Before settling where an edit goes, list the worktrees that hold the file uncommitted (`git -C <worktree> diff -- <file>`, read only), run `git merge-file -p` on copies of the three versions, and keep the edit away from the lines next to theirs. Read those hunks again just before the build.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S037
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/stacked-pr-planner/SKILL.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] `gh`'s choice of host can be tested with nothing leaving the machine
- **Context**: go-ahead-and-host-wording: which host each `gh` call of two skills reaches, for an Enterprise remote, an ssh alias and a GitLab remote.
- **Finding**: Three parts are enough: a scratch `GH_CONFIG_DIR` whose `hosts.yml` holds made-up tokens, the proxy variables on a closed local port, and `GH_DEBUG=api`, which prints each request's address before it fails. To see what `gh` does after an answer, set `http_unix_socket` in the scratch `config.yml` and run a small local server on that socket that logs the `Host` header; the socket path is relative to the working folder, because the system's length limit is short. An ssh alias needs a wrapper named `ssh` first on the `PATH` that passes a scratch config file. A control call without `--hostname` showed that the log can see the wrong host.
- **Impact**: Use this before a skill's text says which host a `gh` command reaches. Unset every `GH_*` and `GITHUB_*` token variable first, and never read the real login.
- **Category**: pattern
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/pr-review-concise/SKILL.md section "When this skill activates"
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] A positive rule placed under `### Project rules` stands under `## Do not`, so it reads as a ban
- **Context**: go-ahead-and-host-wording: the changelog's Adopter action tells a project that wants a branch for each task to say so in its `AGENTS.md`.
- **Finding**: In the seeded file `### Project rules` is a subsection of `## Do not`, whose bullets name things not to do. "Make a branch for each task" written there says the opposite of what it means. The entry now gives the words as well as the place: "Never edit on the main branch: make a branch for each task first, so that two tasks do not mix."
- **Impact**: Text that asks an adopter to add a rule there quotes the rule, worded as a do-not with its reason, and does not only name the section.
- **Category**: convention
- **Entity**: LAK-S001
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md section "Project rules"
- **Scope**: durable
