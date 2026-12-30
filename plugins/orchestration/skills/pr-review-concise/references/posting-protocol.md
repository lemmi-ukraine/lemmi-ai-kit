# Posting protocol

SKILL.md step 8, in order. The anchor check and the choice of mode come before the approval table,
so the operator approves exactly what will be sent; the rest runs between the approval and the line
that reports success, and § 7 is a later, read-only step. The host is GitHub, the one this skill posts
to; the calls are its REST API (version 2026-03-10) through `gh`.

## Before any call

`gh` uses its stored login: before a run's first call to the host, probe `gh auth status`, and on a
failure report UNKNOWN and ask the operator to run `gh auth login`. Never put a token on a command
line or in a file, never turn off TLS verification, and when the host cannot be reached or its name
does not resolve, stop and ask the operator to connect instead of working around the network.
`--slurp` needs gh 2.48 or later (`gh --version`): an older one refuses it, so have it updated first.

When the pull request's repository is not the checkout's, the call that compares them failed, or
`GH_REPO` is set (SKILL.md, "When this skill activates"), every `gh api` call below takes
`--hostname <host>` and the link's owner and repository in place of `{owner}/{repo}`, and § 4's
`gh pr view` takes the link in place of `<n>`.

What `gh` refuses on the way:

- **`--slurp` with `--jq` or `--template`.** Write the `--paginate --slurp` output to a file, then count
  or filter that file; `--jq` needs `--slurp` left off, and double quotes in a filter are mangled when
  PowerShell wraps the call.
- **A job's log**, until `--allow-escape-sequences` is passed
  ([reading-the-change.md](reading-the-change.md#a-claim-about-a-check-is-settled-by-the-jobs-log)).
- **`gh pr edit` with a token that lacks `read:org`**: `pr-comment-resolver`'s auth note says what works.

## 1. Check every anchor against the frozen patch, before the table

For each inline comment, against the patch frozen with the input
([reading-the-change.md](reading-the-change.md)):

- its `path` is a file in the patch;
- its `line` falls inside a hunk on the side it names: a hunk header `@@ -a,b +c,d @@` covers
  new-side lines `c` to `c+d-1` (`RIGHT`) and old-side lines `a` to `a+b-1` (`LEFT`), and a count
  left out of the header means 1;
- `side` is set explicitly, because it defaults to `RIGHT`, and `LEFT` is only for a finding about a
  deleted line;
- the first line of the finding's quoted code (its anchor, SKILL.md step 5) equals the frozen patch's
  line at that `path`, `line` and `side`, with the leading `+`, `-` or space dropped: the host accepts
  any line inside a hunk, so a wrong number is posted without complaint. On a mismatch, find the
  quoted code in the frozen patch and correct the number;
- an added line is preferred to an unchanged context line.

A finding about an untouched line that the change affects (SKILL.md step 3) is written from the
start against the nearest touched line and names the affected `path:line` in its text; that anchor is
checked like any other. A finding whose anchor fails the check goes into the summary body as its
`path:line` and its comment, and the approval table shows it there. Never move it to another line to
make it fit.

## 2. Choose the mode with the operator, at the table

| Mode | `event` in the payload | Who publishes | Use when |
|---|---|---|---|
| Comment review, the default | `"COMMENT"` | the create call | the operator approved the table as it stands |
| Pending review | left out | the human, by submitting the review on the host | the operator wants to read, edit or drop comments in place first |

The pending mode is taken from the host's documentation and has not been run by this kit (last
section), so say so when offering it. A pending review is visible only to its author until they
submit it, and its comments can be edited or discarded until then. This skill never calls the submit
endpoint (`.../reviews/{review_id}/events`) and never approves or requests changes. The approval
table is still shown first: a pending review moves publication to the human, not the approval. If the
operator already has a pending review open on the pull request, the host may refuse a second one:
stop and ask, and never delete, submit or add to a pending review that does not carry this run's
marker.

## 3. Mark the run when the operator approves

Fix a run id at the approval (its UTC time) and end the summary body with:

```text
Reviewed head: <headRefOid> · run <run id>
```

A retry of the same approval keeps the same run id, which is what lets § 4 recognise it.

## 4. Pin the head and look for the mark, just before the create call

```bash
gh pr view <n> --json headRefOid,baseRefName,state
gh api --paginate --slurp repos/{owner}/{repo}/pulls/{n}/reviews
```

If `state` is not `OPEN`, stop and tell the operator: a submitted comment review cannot be deleted
(§ 6). If `baseRefName` is not the branch in `meta.json`, the pull request now shows another
change: stop as for a moved head. If the head moved, stop: line numbers may have shifted. Freeze the input again, repeat § 1, show
the operator the new table and ask again, because the approval covered the old head. The recorded
head is the review's `commit_id`; left out, it defaults to the newest commit, and the host's
documentation warns that a review on an older commit "may render your review comment outdated if a
subsequent commit modifies the line".

A stack that is being merged moves under the review: freeze each pull request again and repeat § 1, as
above, right before its create call, and post on the live head; a layer merged in the meantime stops as
above. In one run the replayed layers got fresh head ids while their patch stayed the same; layers already
merged and retargeted to the trunk, with a larger diff, still showed the reviewed lines as added ones, so all 16
anchors resolved. Of its 64 `COMMENT` reviews 31 went onto pull requests that were merged already: the host
takes such a review, so only that stop keeps one off a merged layer. Where the trunk demands that
conversations be resolved, let the person who merges know which layers will get inline comments: each open thread
holds that merge until it is resolved or the operator says to merge over it, and in that run the admin
override they had allowed covered only the review rule.

If a review body already ends with this run's marker, an earlier attempt landed: do not post again,
and go to § 6 with that review's id. The host's writes are not idempotent, and its own guidance
tells clients to retry rate-limited requests, so a blind retry is how a review appears twice.

## 5. Post in one call

```bash
gh api repos/{owner}/{repo}/pulls/{n}/reviews --input review.json
# review.json: { "commit_id": "<headRefOid>", "event": "COMMENT",    (leave "event" out for a pending review)
#                "body": "<the summary body of SKILL.md step 6, ending with the run marker>",
#                "comments": [ {"path": "...", "line": 42, "side": "RIGHT", "body": "issue (blocking): ..."} ] }
```

One call carries the summary body and every inline comment. An anchor the host rejects is expected
to fail the whole request with 422, "Validation failed"; the documentation gives only that status, so
confirm with § 4's listing that nothing was created. The same payload would fail again: the retry
moves the rejected comment into the summary body (§ 1) and shows the changed table for approval
again, because the approval covered the table as it was.

## 6. Read back before reporting success

```bash
gh api --paginate --slurp repos/{owner}/{repo}/pulls/{n}/reviews/{review_id}/comments
gh api --paginate --slurp repos/{owner}/{repo}/pulls/{n}/comments
```

The first lists the review's own comments; in the one run recorded below it carried `path` and `body`
but no `line` or `side`, although the host's schema lists them. The second lists the pull request's
comments with `line`, `side` and `pull_request_review_id`, so take line and side from it, keeping the
comments that carry the new review's id. Compare them with the approved table: the same number of
comments, each with its approved path, line and side and its body byte for byte as sent in
`review.json`, no body twice, and no `line` that is null (the host stores a comment it no longer
places on the diff with `line` null and its old line in `original_line`). Compare the review's own
body, in § 4's listing of reviews, with the one sent the same way. Print every mismatch; a bare
"posted" is not a result. For a pending review, if
the second list does not show its comments (unverified, see the last section), compare the number,
paths and bodies from the first list, and say that line and side are left to the human's read
before they submit.

With `--slurp` each of the two answers is one array of pages: count the entries inside them
(`jq 'map(length) | add'`), never with a plain `length`, which gives 1 for any list that fits one
page, however many comments it holds. With no `jq` on the computer let `gh` print one id a line and
count the lines (`--jq` does not go together with `--slurp`):
`gh api --paginate repos/{owner}/{repo}/pulls/{n}/comments --jq '.[].id' | wc -l`

On a mismatch:

- **Pending review:** delete it, only when it carries this run's marker, and create it once more; a
  second mismatch stops and goes to the operator:
  `gh api -X DELETE repos/{owner}/{repo}/pulls/{n}/reviews/{review_id}`
- **Comment review:** a submitted review cannot be deleted. Report the mismatch with the review's
  link, and never post a second review to repair the first.

## 7. After the human submits: propose rules from what they added

Run this later, read-only, when the operator asks to close the loop on a review this skill posted.

1. Fetch every comment surface, as `pr-comment-resolver`'s "Getting the comments" paragraph does.
2. Drop each comment that matches a finding this run posted, by anchor and by text, allowing for the
   human's edits. Authorship cannot separate them: this skill posts under the operator's account.
   Then set aside each comment that matches a report-only question in this run's operator report:
   the human chose to post it, which is the evidence a maintainer needs before the probes' questions
   may post, so count it on its own and never as a miss. Without that report, say the count cannot
   tell the two apart.
3. For each remaining comment a human reviewer made, decide whether it states a reusable team
   agreement or a fact about this change only. For an agreement, draft a rule block in the
   register's shape in the operator report: area, severity, reason, a bad example (the reviewed code)
   and a good one (what the comment asked for), provenance (the pull request's link and the date),
   known false positives, and no id, which the owner assigns. Count the comprehension questions among
   the remaining comments, for the falsification test in [reading-the-change.md](reading-the-change.md).
4. Never write `.ai/review-rules.md`. The register's owner accepts a proposal and writes it; one miss
   proposes a rule and never creates one.

## What has and has not been run

- Run on 2026-12-01 without authentication, through `curl` against the same endpoints of a public
  repository: the listings of a pull request's reviews, of one review's comments, of the pull
  request's comments and of its files. The review-scoped list carried no `line` or `side`, and an
  outdated comment had `line` null with `original_line` set.
- Taken from the host's REST documentation and not yet run by this kit: the `gh` forms of the calls
  above, creating a review with `commit_id` and `side`, creating a pending review by leaving `event`
  out, its listing by its author, the DELETE, whether a pending review's comments appear in the pull
  request's list, whether a user may hold only one pending review per pull request, and what a create
  call with one rejected anchor leaves behind. They are unverified: tell the operator so before they
  choose a pending review.
- Reported by a consumer's run of 2026-11-11 and not run by this kit: the anchor text check and the
  byte compare of bodies found nothing wrong in 14 inline comments, and the files listing left out
  `patch` for one large file on three pull requests. Whether `patch.diff` holds such a file's hunks,
  and whether the host accepts an inline comment on them, has not been run.
- Reported by consumers' runs of December 2026 and not run by this kit: the refusals listed under "Before
  any call", and § 4's paragraph on a stack that is being merged.
