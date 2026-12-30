# Skill Review Checklist — Quick Reference

Sources: Agent Skills spec (agentskills.io/specification), Claude Code docs (code.claude.com/docs/en/skills)
Facts verified 2026-07-02 — re-fetch both sources before editing numbers or field semantics here.
A row that opens with **audit** is read by the `audit-skills` subcommand of the support CLI, and a test of
the kit keeps these marks and the command's checks in step. Every other row is yours to read: the command
never sees whether a sentence is true, a count is right or a printed command runs.

## Structural Compliance (Blockers)

- [ ] **audit** File is named exactly `SKILL.md` (case-sensitive)
- [ ] **audit** It lies directly in its folder below `skills/`, not in a folder of skills between the two
- [ ] **audit** Folder name: lowercase letters, numbers, hyphens only (read where `name` is set)
- [ ] **audit** Name does not start or end with a hyphen
- [ ] **audit** Name does not contain consecutive hyphens (`--`)
- [ ] **audit** `name` field matches parent directory name (if set)
- [ ] **audit** `name` field is 1-64 characters (if set)
- [ ] **audit** YAML frontmatter has `---` delimiters on both sides
- [ ] The header loads: `claude plugin validate <folder>` reports no error and no warning that a link was
      not read. Give it the plugin's folder, the folder that holds the skill's own `.claude/` (in a
      repository of packages that can be a package, not the root), or, for a linked skill, the `skills/`
      folder it really lies in, or a copy placed under one (any other folder is refused: no manifest):
      a skill it was not pointed at passes unread. `audit-skills` reads a subset of YAML and passes a
      quote that is never closed and some lines that start with a tab; Claude Code then loads the skill with
      an empty header
- [ ] A SKILL.md that only explains injected commands holds no live one: Claude Code runs each when it loads the
      page, inside a code fence too, and where the shell is refused or the command fails, the skill does not
      load at all. ``grep -nE '(^|[[:space:]])!`|```!' SKILL.md`` lists them; an example goes into a page below

## Structural Compliance (Major — portability risk)

- [ ] `name` field exists (spec: required; Claude Code: optional, falls back to directory name)
- [ ] **audit** `description` field exists, 1-1024 characters (spec: required; Claude Code: recommended, falls back to first paragraph)
- [ ] **audit** `metadata.type` is one of task, reference, review, workflow (the kit's own taxonomy)

## Structural Compliance (Minor)

- [ ] **audit** No `README.md` in the skill directory (avoids entrypoint confusion)
- [ ] Description includes keywords / trigger phrases for agent matching

## Description Quality

- [ ] First sentence: WHAT the skill does (Agent Skills spec)
- [ ] Second sentence: WHEN to use it (Agent Skills spec)
- [ ] Includes specific keywords that help agents identify relevant tasks (Agent Skills spec)
- [ ] Includes phrases users would say, in quotes, where people ask for the skill; a skill that only the
      agent loads names the act just before which it loads (project convention)
- [ ] Specific enough to avoid false triggers
- [ ] Name is qualifier-free: no model/tool/vendor term unless functionally required — a
      name-level qualifier gates invocation before the body is read (measured: zero invocations
      across 47 sessions for a model-named skill whose content was model-agnostic)
- [ ] Mentions relevant file types if applicable
- [ ] **audit** `description` + `when_to_use` combined under 1,536 chars (listing cap)
- [ ] The fleet fits the listing budget (default 1% of context window; diagnose with `/doctor`)

## Invocation Model

- [ ] Only OUTWARD/DESTRUCTIVE timing-critical skills have `disable-model-invocation: true`
      (kit example: commit-message); repo-internal writers and workflows stay
      model-invocable — the AGENTS.md "don't auto-invoke" rule governs behavior, not the flag
- [ ] Background knowledge skills have `user-invocable: false`
- [ ] Internal pipeline skills have `user-invocable: false` only (NOT both flags — combining them makes the skill unreachable)
- [ ] **audit** Both flags are NEVER set simultaneously on the same skill
- [ ] `allowed-tools` grants are minimal — it PRE-APPROVES tools, it does NOT restrict the pool;
      restriction intent uses `disallowed-tools` (allowed-tools is experimental in the spec)
- [ ] If `user-invocable: false`, understand it only hides from menu (not from Skill tool)
- [ ] No name collision with skills at higher precedence scopes (enterprise > personal > project)

## Progressive Disclosure

- [ ] **audit** SKILL.md is 500 lines or fewer by `wc -l` (<5000 tokens recommended by spec)
- [ ] Detailed tables >50 lines are in `references/`
- [ ] Templates and examples are in supporting files
- [ ] Each reference is opened by the step of SKILL.md that needs it, not only linked
- [ ] **audit** Each link leads to a file and to a heading that is there, and so does each path in backticks
      (headings: in the pages below SKILL.md only; read those of SKILL.md yourself)
- [ ] If `context: fork`, skill has explicit task instructions (not just guidelines)

## Instruction Quality

- [ ] Steps are specific and actionable
- [ ] Error handling for common failures
- [ ] Good/bad examples as calibration anchors
- [ ] Critical instructions at the top, not buried
- [ ] Uses headings, numbered steps, tables (not prose)
- [ ] No IDE-specific references unless justified
- [ ] **audit** No path of one machine (a drive letter, a home folder); lines near a word such as
      `redact` stand in a NOTE, and you read each one
- [ ] Each script call the skill documents is run as written: read-only, or on a scratch copy when
      it writes, and read rather than run when the skill is not one you trust. A call not run is
      reported as not run. A warning the documented form itself triggers (degraded, unsound, an upper
      bound, "unless an argument is passed") is a documentation defect: the documented line carries
      the argument, and the text says what the degraded mode costs

## Claude Code Features (informational)

- [ ] Uses `$ARGUMENTS` / `$N` if skill accepts parameters
- [ ] Uses `argument-hint` for discoverability
- [ ] Considers `!`command`` for dynamic context injection
- [ ] Considers `${CLAUDE_SKILL_DIR}` / `${CLAUDE_PROJECT_DIR}` for bundled script paths, and never
  writes `${CLAUDE_SKILL_DIR}` into another skill's arguments: there it expands to the invoked
  skill's folder, not the caller's, so name such a path in words
- [ ] Considers `ultrathink` keyword for complex reasoning skills
- [ ] `hooks` field documented if lifecycle events are relevant
- [ ] Considers `when_to_use` for trigger phrases (preferred for new skills)
- [ ] Considers `paths` globs for subsystem-scoped reference skills
- [ ] Considers `disallowed-tools` where a tool must be hard-blocked (prose bans don't enforce)

## Composability

- [ ] Doesn't assume it's the only active skill
- [ ] No content overlap with other skills
- [ ] No trigger overlap with other skills
- [ ] No name collision across scopes (enterprise > personal > project)
- [ ] **audit** No name of a kit skill is used by a project's own skill, unless that is meant
- [ ] **audit** The skill stands in the `## Skills` list of the project's CLAUDE.md, and each skill listed there exists
- [ ] Accounts for nested directory discovery in monorepos
- [ ] Doesn't duplicate CLAUDE.md or AGENTS.md content
- [ ] If pipeline skill: connections to other skills are documented
- [ ] Agent-spawn templates restate host-env + read-only/git rules (sub-agents cannot be relied on to inherit AGENTS.md)
- [ ] Cross-references CONTAIN the cited rule (open the target; a resolving header is not verification)

## Common Issues (from past reviews)

1. No invocation control set (causes over/under-triggering)
2. Both `user-invocable: false` AND `disable-model-invocation: true` set (makes skill unreachable)
3. Description too vague ("helps with projects")
4. SKILL.md too long (>500 lines without references/)
5. Duplicate conventions across skills and AGENTS.md
6. IDE-specific tool references limiting portability
7. No good/bad examples for calibration
8. Overbroad `allowed-tools` grants (it pre-approves tools; it does not restrict the pool)
9. `context: fork` on guidelines-only skill (returns empty output)
10. Name collision with skill at higher precedence scope
