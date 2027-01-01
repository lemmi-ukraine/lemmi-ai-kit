# Protect the team project

For the team lead, between Publish and Share ([team-project.md](team-project.md)): before a second person can push. Every member's
agent loads the rules of this repository, so whoever can change its default branch can change what all these agents do.

You switch the protections on yourself, on the web page of the git host. The agent only reads back whether they are on, because
they are what holds the agent too: it pushes with the login of the member it works for, so to the host the two are one. That it
asks for a yes, and never merges, is a rule in the skills it follows. The protections hold also when an agent breaks a rule, unless
the member may bypass them.

- [What to switch on](#what-to-switch-on)
- [Switch them on at GitHub](#switch-them-on-at-github)
- [Read back that they are on](#read-back-that-they-are-on)
- [Try the lock once](#try-the-lock-once)
- [Who approves what](#who-approves-what)
- [What changes for the lead](#what-changes-for-the-lead)
- [Another git host](#another-git-host)

## What to switch on

All three are for the default branch.

| Protection | What goes wrong without it | Its name in the read-back |
|---|---|---|
| No direct push: each change comes by a pull request | a rule or a task changes, and nobody else has seen it | `pull_request` |
| One approval before the merge | the pull request is there, and its author merges it unread | the number after `pull_request` |
| No push with force | commits of others disappear from the branch | `non_fast_forward` |

**A private repository needs a paid plan** for this: GitHub Pro for a person, GitHub Team or Enterprise for an organisation. On the
free plan the three are an agreement between people, and nothing holds them. Users report that GitHub lets you create the ruleset
there all the same and does not enforce it (a [discussion](https://github.com/orgs/community/discussions/184363) of its community, not
tried here), so there trust neither the word **Active** nor the read-back below: [one try](#try-the-lock-once) shows it. Pay for a plan, or tell the team in words what is
agreed: nobody pushes to the default branch, and nobody merges their own change unread.

## Switch them on at GitHub

It needs admin rights on the repository. The words are those of GitHub's documentation on 2026-12-25; the page itself was not
opened for this text (unverified).

1. On the page of the repository: **Settings**, then **Rulesets** in the list on the left, then **New ruleset**, then **New branch
   ruleset**. Give it a name.
2. Set the enforcement status to **Active**. A ruleset that is disabled protects nothing.
3. Under **Target branches**, add the default branch.
4. Select **Require a pull request before merging**, and set the number of approvals to 1. Take **Dismiss stale pull request
   approvals when new commits are pushed** too: what was approved is then what is merged.
5. Leave **Block force pushes** and **Restrict deletions** selected.
6. **While you are alone, or the only one who can approve:** nobody can approve their own pull request, so you could merge nothing.
   Add the role you have in the repository, such as repository admin, or a team that you are in, to the **Bypass list**, and change
   **Always allow** to **For pull requests only**. You still open a pull request for each change, and can merge it without an approval.
   So can everybody else with that role: take the entry out as soon as a second person can approve your changes.
7. Click **Create**.

## Read back that they are on

Ask your agent to run these two reads, or run them in a terminal yourself. They change nothing. There are two because GitHub has two
kinds of protection, rulesets and the older branch protection rules, and the first read shows rulesets only. Fill in the default
branch; one with a `/` in its name works as it is.

```bash
gh api --hostname github.com --paginate "repos/<owner>/<repository>/rules/branches/<default>" \
  --jq '.[] | select(.type == "pull_request" or .type == "non_fast_forward") | "\(.type) \(.parameters.required_approving_review_count // "") \(if .parameters.require_code_owner_review then "code-owners" else "" end)"'
gh api --hostname github.com "repos/<owner>/<repository>/branches/<default>" --jq '"\(.protected) \(.protection.enabled)"'
```

Both were run on public repositories on 2026-12-25: with a ruleset, with the older kind, with both and with none. They were not run on a
private one (unverified).

| The first prints | The second prints | It means |
|---|---|---|
| `non_fast_forward`, and `pull_request` with 1 or more; of several such lines the strictest counts | `true`, and any second word | all three are on, unless the repository is private and on the free plan: there the reads can show this and nothing holds it, so ask the lead which plan it is, or [try the lock](#try-the-lock-once). Who may go around them, neither read shows: see below |
| `pull_request 0` | `true false` | a pull request is needed, and no approval |
| nothing, a line is missing, or `pull_request 0` | `true true` | the older kind is on too, and these reads do not show what it holds. Look under **Settings**, **Branches** |
| nothing, or a line is missing | `true false` | what is missing is not on; there are only other rules |
| nothing | `false false` | nothing is on |
| anything | `Branch not found` | a wrong branch name: nothing is known |
| `Not Found` | `Not Found` | a wrong name, or a login that cannot see the repository: nothing is known |
| an error that speaks of an upgrade | | a private repository on the free plan, where nothing holds them (unverified: from memory) |

- The first read shows only rules in force, never a ruleset that is disabled.
- **Neither read shows who may bypass the rules.** That is the **Bypass list** on the ruleset's page. With **Always allow** there, that
  person can still push directly.

## Try the lock once

The reads show what is set, not that anything holds it. One pull request that must not go in shows that, and then the set-up is done.
**Nobody has tried it for this page:** go by what GitHub lets you do, not by the words here.

1. **Stand in no bypass list for the try.** Whoever stands there may merge all the same: "The actor can then choose to bypass any branch
   protections and merge that pull request" ([GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository), read 2027-01-01). So take your entry out on
   the ruleset's page and save, or leave step 6 out at first and click **Create** without it: before that click there is nothing to try. It
   works while you are alone, because nobody can approve their own pull request.
2. **Open a pull request** that changes one word in a doc, and not as a draft: nobody can merge a draft, with or without a lock. Your agent
   can make the branch and open it, after your yes.
3. **Look whether you could merge it, and do not merge.** Look at the page of the pull request, or ask in a terminal:

   ```bash
   gh pr view <number> --repo github.com/<owner>/<repository> --json mergeStateStatus,reviewDecision
   ```

4. **Put your entry back if you need it,** whatever you found, as step 6 says: a new entry starts at **Always allow**, with which you can push
   directly, so change it to **For pull requests only** again.

| What you find | It means |
|---|---|
| it cannot be merged: `BLOCKED`, "The merge is blocked", and `REVIEW_REQUIRED`, "A review is required before the pull request can be merged" | the lock holds. After step 4 merge the pull request or close it |
| it could be merged: `CLEAN`, `UNSTABLE` or `HAS_HOOKS` | nothing holds the three, whatever the reads say. Close it. Go through steps 2 to 7 of [Switch them on](#switch-them-on-at-github) once more, and look at the plan: [a private repository needs a paid one](#what-to-switch-on) |
| `UNKNOWN` | GitHub does not know yet: ask again |
| anything else, such as `BLOCKED` without `REVIEW_REQUIRED` | something other than the missing approval stops it, such as a draft, a conflict or a check: clear that and look again |

The quoted meanings are those of [GitHub's reference](https://docs.github.com/en/graphql/reference/pulls), read on the same day.

## Who approves what

| A change to | Is approved by |
|---|---|
| `.ai/team-rules.md`, `.ai/team-kit.toml`, `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.mcp.json` | the team lead: every member's agent follows these |
| the team map, `.ai/team-map.md` | the team lead: it holds commands that agents run, and the addresses they clone from |
| `.gitignore` | the team lead: it decides what can be committed here at all, a service's folder or a private file too |
| a doc | its owner, the login in its `Owner` line; for a decision that replaces another, the owner of the old one |
| a task, `PROGRESS.md`, a spec | any other member |
| who has access, and these protections | the team lead; they are settings of the git host, in no pull request |

**Nobody can approve their own pull request.** When the person in the table wrote the change, another member approves it, for the
lead's changes too.

The agent asks a doc's owner for the review, after the yes of the member who changed the doc. Everybody else is asked only when that
member names them. The table is an agreement: **one approval by anybody with write access is enough for GitHub.**

**"Anybody" can be a program, and the approval that is meant here is a person's.** GitHub says of its own reviewer that, where approvals are
switched on, "Copilot can submit an approving review that satisfies your repository's required-approval rule the same way a teammate's
approval would" ([Copilot code review](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-code-review), read 2027-01-01; they are off by default). A
workflow can approve where **Allow GitHub Actions to create and approve pull requests** is on, under **Settings**, **Actions**, **General**
([GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository),
same day). Of other apps no page says it, and none was tried: take it that their approval counts. Leave both switches off (Copilot's stands in the
settings of the enterprise, the organisation or the repository; the other one also keeps workflows from opening pull requests), and look now and
then who gave the last approvals. For one pull request:

```bash
gh api --hostname github.com --paginate "repos/<owner>/<repository>/pulls/<number>/reviews" --jq '.[] | [.submitted_at, .state, .user.type, .user.login] | @tsv'
```

`User` in the third column is a person's login, `Bot` is a program (seen in GitHub's public data, 2027-01-01). An agent that approves with
its member's login reads as `User`, and nothing tells the two apart: agree that no agent approves.

**Optional: let GitHub hold the first three rows.** Three steps:

1. Add a file `CODEOWNERS` with the lines below at the top of the repository, with logins, or a visible team, that can push here. Not in
   `.github/`, which the parent layout keeps out of the repository. When there is a `CODEOWNERS` file already, add the lines at its end,
   with that file's path in place of `/CODEOWNERS`: the last line that matches a file counts.
2. In step 4 above, also select the setting that requires a review from code owners. The first read then prints `code-owners`.
3. Name two people or a team. A lead who is the only code owner cannot approve their own changes, and then needs the entry in the
   bypass list (step 6 above) for good.

```text
/.ai/team-rules.md   @your-organisation/leads
/.ai/team-kit.toml   @your-organisation/leads
/.ai/team-map.md     @your-organisation/leads
/.gitignore          @your-organisation/leads
/.claude/            @your-organisation/leads
/.mcp.json           @your-organisation/leads
/CODEOWNERS          @your-organisation/leads
AGENTS.md            @your-organisation/leads
CLAUDE.md            @your-organisation/leads
```

In the parent layout the line for `/.claude/` holds nothing until the `.gitignore` lets that folder in. The last two have no
`/` in front, so in a monorepo they count for the service folders too; put one there if each service approves its own. GitHub skips a
line with a mistake in it. This prints the mistakes, and `[]` when there are none (run on public
repositories on 2026-12-25; without such a file it says `Not Found`):

```bash
gh api --hostname github.com "repos/<owner>/<repository>/codeowners/errors" --jq .errors
```

## What changes for the lead

A push to the default branch is refused from now on, yours too. A new set-up run, a new team release and new team rules go on a
branch, and in by a pull request that another member approves. Publish works that way when the host's repository holds a branch already:
the agent pushes a new branch after your yes, and you open the pull request on the host's page.

## Another git host

The steps and the reads above are for `github.com`. Elsewhere, look for the same three in the settings of the repository, and read
them back on the same page (unverified: no other host was looked at). The skills `team-progress` and `team-docs` open pull requests on
`github.com` only: on another host the agent pushes the branch after the member's yes, and the member opens the request in the browser.
