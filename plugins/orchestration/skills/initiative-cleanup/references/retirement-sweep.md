# Retirement sweep — what a retired file would take with it

A retired file takes more than its text with it. This sweep keeps five things: what another copy of
the file says and this one does not, the meaning of the ids the file defined and, for a shipped spec, the project's own say on whether it is deleted at
all, its decisions and changes, and a diagram or domain table that exists nowhere else.

## Another copy that says more

The file in front of you need not be the last word: a stash, a backup ref or a branch nobody merged can
hold a copy with a passage that never reached this branch, and neither `git status` nor a plain
`git log` shows it. Look before the file goes, from the repository root:

```bash
git log --all --reflog --full-history --format="%h %cs %s" -- <file or folder>
git diff <commit> -- <file or folder>
```

The first command names each commit that touched the path, in every branch, every hidden ref and every
stash, the untracked part of a stash included; without `--full-history` it leaves that part out. Run
the second for each row that this branch's own `git log` does not have: a line marked `-` stands only
in the other copy. Only `+` lines, the whole file: that commit deleted or moved it; look with
`git show --stat <commit>`.

- **Go by the lines, not by the dates.** The copy with the older date can be the one that says more.
- **What stands only there is handled like the rest of the file:** a lasting reason moves to its new home,
  an open point to a live task, and what you drop is named in the report.
- **The stash and the ref stay.** They belong to whoever made them: name them in the report.

## The ids a retired file defined

Step 4b repoints every reference to a retired file by its path or basename. A path grep cannot see
an id: text relocated out of the file can still say "see REQ-12" or "per DEC-3" after the file that
said what those ids are has gone, and no build fails over an id nobody can resolve.

Run this after the content has landed in its destination (a README, a test, a code comment, the
forward plan) and before the file is removed.

1. **Derive the id prefixes from the retired file**, not from memory. List the id-shaped tokens it
   contains, keep the letters before the number, and drop what is not an id (`UTF`, `SHA`):

   ```bash
   grep -oE '[A-Z]{1,5}-?[0-9]+' <retired file> | sed -E 's/-?[0-9]+$//' | sort -u
   ```

2. **Destination grep.** Search every destination for those prefixes, in files of every type:

   ```bash
   git grep --untracked --no-exclude-standard -I -n -E '(REQ|DEC)-?[0-9]+' -- <destination paths>
   ```

3. **Write what each id means where it now stands.** Each hit either gets a clause that says what
   the id required, decided or measured, or is replaced by the thing it named. A bare id is a
   pointer to a hole: the retired file was the only place that could resolve it. Re-run the
   destination grep; a hit still bare is not done.

4. **Run the reference sweep again right before the delete,** over the files actually deleted, and
   search short and section forms too (`program §5`). A sweep by file name missed 15 section citations
   into a removed file, and a task written after the census cited another. Before a finished task file
   goes, move each open item and open operator action that stands only in it to a live task.

## Shipped specs: the recorded choice

A project may record what happens to a spec once its work has shipped. The record is one line of
its AGENTS.md, below the `### Project rules` heading, that reads `Shipped specs: <label>`; a list
marker before it is allowed. Read it before Step 4's table dispositions a shipped spec: deleting is
only the default, and this line is where a project says otherwise. From the repository root:

```bash
grep -nE '^[[:space:]]*([-*+]|[0-9]+[.)])?[[:space:]]*Shipped specs:' AGENTS.md
```

| The command prints | What cleanup does with a shipped spec |
| --- | --- |
| nothing, and exits 1 | deletes it once Steps 4a, 4b and 4d pass: no line means the default |
| one line, `Shipped specs: delete` | deletes it once Steps 4a, 4b and 4d pass |
| one line, `Shipped specs: commit with the code` | keeps it |
| one line, `Shipped specs: keep untracked` | keeps it |
| one line, `Shipped specs: separate specs repository` | deletes nothing and reports the spec; the next line names the repository |
| one line with any other text after `Shipped specs:`, or two or more lines | asks the operator and deletes nothing |

A label counts only when it is the whole text after the colon, written exactly as above; a reason,
or the specs repository's name, goes on the next line. Exit 2 means grep could not read the file:
that is no answer, never "no line".

The pattern is strict so that a sentence that only mentions the line, such as an instruction on
how to record a choice, is not taken for a record. So look once at what it could have missed, with
`grep -n -i 'shipped specs' AGENTS.md`: a line meant as the record but written another way (in
bold, in lower case) is unclear, so ask and delete nothing.

The plan and the report quote the line that decided, or say that none is recorded.

## Before a shipped spec is deleted

Two things in a spec can exist nowhere else. Carry both out before the file goes, whether the line
says `delete` or there is no line.

- **Its decisions and changes.** Under the `delete` choice the spec leaves the tree when its work
  ships: its record stays in git history if it was ever committed, and nowhere if it was kept
  untracked, unless its decisions and changes were first copied into the PR description. So copy
  the D rows (Key decisions) and the CH rows (Changes after approval) of its `overview.md` into
  the description of the PR that ships the work, or of the cleanup's PR once that one has merged
  (the commit body when there is no PR), and say in the report where they went. A spec written
  before the overview existed has no such rows.
- **A diagram or a domain table that exists only in the spec**: a `mermaid` block in one of its
  documents, a file in its `diagrams/` folder, or a terms or data sources table (as the `post-task-review` skill's
  `references/human-docs.md` defines them), that no project doc holds. Move it, brought up to what
  was built, to the project doc it explains (the spec's Documentation Impact table names that doc,
  when the spec has one), or drop it on purpose. The report names each one and which of the two
  happened: one is never deleted silently.
