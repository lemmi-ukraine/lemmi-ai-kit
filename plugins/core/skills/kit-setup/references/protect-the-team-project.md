# Protect the team project

For the team lead, between Publish and Share ([team-project.md](team-project.md)): before a second person can push. Every member's
agent loads the rules of this repository, so whoever can change its default branch can change what all these agents do.

You switch the protections on yourself, on the web page of the git host. The agent only reads back whether they are on: they
decide what the agent itself may do.

- [What to switch on](#what-to-switch-on)
- [Switch them on at GitHub](#switch-them-on-at-github)
- [Read back that they are on](#read-back-that-they-are-on)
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
free plan the three are an agreement between people, and nothing holds them. Tell the team so.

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
   Add yourself, by your role, to the **Bypass list**, and change **Always allow** to **For pull requests only**. You still open a
   pull request for each change, and can merge it without an approval. Take the entry out when a second person can approve.
7. Save the ruleset.

## Read back that they are on

Two reads, because GitHub has two kinds of protection, and each read shows what the other does not. Fill in the default branch; one
with a `/` in its name works as it is.

```bash
gh api --hostname github.com --paginate "repos/<owner>/<repository>/rules/branches/<default>" --jq '.[] | "\(.type) \(.parameters.required_approving_review_count // "")"'
gh api --hostname github.com "repos/<owner>/<repository>/branches/<default>" --jq .protected
```

Both were run on public repositories on 2026-12-25, one with these rules, one with the older kind of protection and one with none.
They were not run on a private one (unverified).

| The first prints | The second prints | It means |
|---|---|---|
| `pull_request 1`, `non_fast_forward`, perhaps more | `true` | all three are on |
| `pull_request 0` | `true` | a pull request is needed, and no approval |
| nothing, or not these lines | `true` | a branch protection rule of the older kind, or other rules: look at **Settings**, **Branches** |
| nothing | `false` | nothing is on |
| `Not Found` | | a wrong name, or you are signed in with a login that cannot see the repository: nothing is known |

- The first read shows only rules in force, never a ruleset that is disabled.
- **Neither read shows who may bypass the rules.** That is the **Bypass list** on the ruleset's page. With **Always allow** there, that
  person can still push directly.

## Who approves what

| A change to | Is approved by |
|---|---|
| `.ai/team-rules.md`, `.ai/team-kit.toml`, `AGENTS.md`, `CLAUDE.md`, `.claude/` | the team lead: every member's agent follows these |
| a doc | its owner, the login in its `Owner` line; for a decision that replaces another, the owner of the old one |
| a task, `PROGRESS.md`, the team map, a spec | any other member |
| who has access, and these protections | the team lead; they are settings of the git host, in no pull request |

The agent asks a doc's owner for the review, after the member's yes. The rest of the table is an agreement: **one approval by
anybody with write access is enough for GitHub.**

**Optional: let GitHub hold the first row.** Add a file `CODEOWNERS` at the top of the repository, with a team or logins that can push
here, and in step 4 also select the setting that requires a review from code owners. Not in the folder `.github/`: the parent layout
ignores it. When the repository has such a file already, add the lines at the end of that one: the last line that matches a file
counts.

```text
/.ai/team-rules.md   @your-organisation/leads
/.ai/team-kit.toml   @your-organisation/leads
/.claude/            @your-organisation/leads
/CODEOWNERS          @your-organisation/leads
AGENTS.md            @your-organisation/leads
CLAUDE.md            @your-organisation/leads
```

The last two have no `/` in front, so in a monorepo they count for the service folders too; put one there if each service approves its
own. GitHub skips a line with a mistake in it. This prints the mistakes, and `[]` when there are none (run on public
repositories on 2026-12-25; without such a file it says `Not Found`):

```bash
gh api --hostname github.com "repos/<owner>/<repository>/codeowners/errors" --jq .errors
```

A lead who is the only code owner needs the entry of step 6 for their own changes.

## What changes for the lead

A push to the default branch is refused from now on, yours too. A new set-up run, a new team release and new team rules go on a
branch, and by a pull request. Publish does the same with a repository that holds a branch already.

## Another git host

The steps and the reads above are for `github.com`. Elsewhere, look for the same three in the settings of the repository, and read
them back on the same page (unverified: no other host was looked at). The skills `team-progress` and `team-docs` open pull requests on
`github.com` only: on another host the agent pushes the branch after the member's yes, and the member opens the request in the browser.
