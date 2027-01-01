# Layer mechanics — the fork base, where tests ride, committing a layer, comparing a split

## The fork base is a decision when HEAD sits on an unmerged chain

Before writing a new initiative's fork base, and again at the start of each session that builds on
the chain and at each dispatch round that builds a branch from it (a chain can land on the trunk as
new commits within the hour), list what HEAD carries that the trunk does not (fetch first: the range
reads the cached remote-tracking ref). The trunk is that of the repository the pull requests go to. In
a fork's clone that can be another one than `origin`, the fork, whose copy is often old: then, on this
page, read the trunk from that repository's remote (`git remote -v`). With no such remote, fetch with
`git fetch --no-tags <its url> +refs/heads/<trunk>:refs/link/<run>/<trunk>` every time, read
`refs/link/<run>/<trunk>`, and remove it at the end with
`git update-ref -d refs/link/<run>/<trunk>`. `<run>` is one word of this run's own, the same each
time, such as the start time and shell number that `date +%m%d-%H%M%S-$$` printed once: the worktrees
of a clone share these refs, and under one name the run that ends first removes the ref another still
reads.

```bash
git log --oneline origin/<trunk>..HEAD
```

When HEAD sits on another initiative's unmerged chain, "fork from the current branch" ties the new
initiative's merge path to that chain: its pull request carries the chain's commits until the chain
lands. Measure each option's side effect:

```bash
git diff --name-status --no-renames origin/<trunk> HEAD
```

Its `M` and `D` rows list the files that differ from the trunk: a landing that takes HEAD's tree
reverts those the trunk changed since the chain forked and removes those only the trunk has.

With no standing fork rule, put the fork base to the operator as a decision, with each option's
side effect. With a standing "fork from the current branch" rule, apply it and write its side
effect and merge path into the topology instead of asking: the layer merges only after the
chain below lands, never into that chain's open branch, which would put its commits into
the other initiative's pull request. The rule stays the operator's to waive, so do not
waive it for them. Ask only when the chain below has already landed on the trunk as new
commits: `git cherry origin/<trunk> HEAD` marks a commit landed by rebase or cherry-pick with `-`,
or with `+` when the trunk had changed a line beside its change, and a squash merge of several
commits leaves every row `+`: at a `+`, check whether the chain's pull requests are merged. Then
recommend the trunk, with the preview below as the cost of staying on the chain.

```bash
git merge-tree --write-tree --name-only origin/<trunk> HEAD
```

After the tree id on its first line, it lists the files a branch forked from HEAD would carry in
conflict with the trunk (git 2.38 or later). Read its own exit code, never through a pipe: 0 is
clean, 1 is conflicts, and an unresolvable trunk ref also exits 1
([12h](../../parallel-session-safety/references/shared-index-protocol.md)).

## Where the tests of unmerged layers ride

Where the tests of unmerged layers ride decides which heads can pass a gate that runs the base's
suite on each head. When each PR is signed off and merged alone, every layer carries the tests its
own change needs; put them in one PR on top only when the stack merges as a unit, and say so in that
PR's body. A test belongs to the layer whose code it imports, not to the layer of the task that wrote
it.

## Before committing a layer

- Before committing a layer without its test edits, diff each test file against HEAD
  (`git diff HEAD -- <test file>`). When an assertion, a fixture or a setup line changed, run the old
  test against the new code; if it fails, the test belongs in this layer.
- Two layers that edit one file need the first committed before the second starts, or the second
  layer's commit takes the first layer's hunks with it.
- Two edits with no unchanged line between them conflict, though each old text is found once. A clean
  `git merge-tree` against a branch's tip does not see the edits in its worktree, so first list the
  worktrees that hold the file uncommitted (`git -C <worktree> -c core.fsmonitor= diff-index -p HEAD --
  <file>`; `git diff` can rewrite a peer's index). Test every pair that shares a file with
  `git merge-file -p <ours> <base> <theirs>`, a peer's uncommitted copy included (give the file in the
  peer's worktree itself as `<theirs>`), keep your edit off the lines beside theirs, and on a conflict
  write the order into both plans and make the later builder's first check require the earlier text in
  its base. Read their hunks again before the build.

## After a split by theme or by file: still the whole change

Layers that were cut at commits keep each commit as it was (SKILL.md, Step 5), and can still end a commit
too early. Layers that were put together by theme or by file can lose a piece, and a lost test or page turns
nothing red. So print the tree that the top layer should hold, then the tree that it holds:

```bash
git merge-tree --write-tree <commit below the lowest layer> <commit before the split>
git rev-parse "<top layer>^{tree}"
```

- **The same id twice:** the layers together are the whole change, also where they stand on a newer trunk
  than the change did.
- **Two ids:** `git diff <first id> "<top layer>"` shows what was lost or added. What was changed on purpose
  is read and named in the record of the split; everything else goes back into its layer.
- **A part stands beside the stack, as a sibling off trunk:** it is in no layer, so all of it shows as lost, and
  a file that is really lost does not stand out. First join the top layer and each sibling, all of them on one
  commit of the trunk, to one commit (the first two commands of *Prove the composition, not only the merge* in
  `.ai/git-stacked-pr-workflow.md`), and put that commit where `<top layer>` stands.
- **Exit 1, and more lines than the id:** the change conflicts with that trunk, so this id counts for
  nothing. Put the layers on the commit that the change started from, compare there, and cascade
  afterwards.
