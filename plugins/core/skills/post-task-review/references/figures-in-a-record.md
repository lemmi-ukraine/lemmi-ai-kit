# Figures in a record: more ways a figure, a population or a set stood in for the whole

Each of these was true of what it examined, as in [claim-boundaries.md](claim-boundaries.md), and each
was seen at least once, in a project that uses the kit. The gap is between that and what it was taken to cover.

- **A number you worked out by reading a printout is a typed number.** A command shown beside a
  figure is evidence only if it was run and its output is what you wrote. A sum made in your head
  over a list of rows is typed, and so is a value copied from the wrong line of a printout that
  shows several similar values; nothing about either looks remembered, so a review passes it. Have
  the script print the one value you will quote, with its label, and copy that line.
- **A count, a time or a status is read by a command in the step that writes it,** also when another
  document states it already. In four of eight sessions read closely a count typed from memory proved
  wrong, two months after this kit had its first rules on counts. How a command writes the time stands in
  `references/hand-back-and-stamps.md` of the `agent-delegate` skill (Orchestration pack).
- **The search behind a count is not cut short.** With a first-lines filter (`head`) or a cap for each
  file (`grep -m`) in it, the count is the cap's: a 6 was read off a cut list where 11 was right, and
  went into three documents. Write a long result to a file and count there.
- **A figure check reads the digits, not the words around them.** Write out the number that each
  fraction, range and "times" states, and name those phrases in the reviewer's brief, because no
  script reads them: a script held 0.349 and 0.509 and stayed green over "a third and a half of",
  which says five sixths.
- **Probe the claims that something is there as hard as the claims that something is absent.** An
  absence claim ("no row covers it") feels risky, so it gets probes and one-by-one reads, while the
  presence claims of the same document get none. A false presence claim closes a gap that is still
  open; a false absence claim reports one that is not there and costs a recheck. Say which
  population each probe covered, because one combined number hides the asymmetry.
  A folder's name is such a claim, not its content: `ls -d .cursor .agents` became "they keep host
  rules", told to the operator, while one folder held only plan files, the other only a marketplace
  file, and one of the repositories did not use the kit at all. List what the folder holds
  (`find <dir> -maxdepth 2`) and check that the repository uses the kit
  (`grep -c lemmi-ai-kit AGENTS.md`), or report that the folder is there and no more.
- **Editing the entries stales a document's own summary, and every check that walks the entries is
  blind to it.** Id uniqueness, required fields, row resolution and a backup-to-live diff all
  iterate entries; a header count, a histogram or a status table above them is prose. After any
  per-entry edit, re-derive every count and status above the entries, from the entries.
- **A claim about what was already documented is only as good as its stated corpus.** Derive the
  corpus from the project's own statement of where such notes live (the homes its instructions file
  names), not from the files you happened to open, and print the corpus size beside any share or
  novelty claim. A narrower corpus than the project's own list makes "not written down before" look
  stronger than it is.
- **"Every file the citations point at" is not "every file in the write set".** A check that starts
  from what is already known to be relevant (the files a sentence cites, the files a search matched)
  cannot ask what else lives in the directory you were told you own. When the write set is a
  directory (a skill's tree, a fixtures folder, a references folder), list it once near the end and
  ask of each file whether this change made it wrong.
- **A count with no command beside it cannot be reproduced.** Write the exact command next to every
  count: the revision, `-F` or `-E`, the path filter, the exclusions. The flags change the number:
  under `-E` a `.` matches any character, so a dotted name also matches its underscored sibling,
  where `-F` matches the literal only. A count written from a prose list of the symbols searched can
  match neither form. Where others keep changing the thing, or no commit holds it (the index, an
  untracked file, a list of open work), the day goes beside the count too, and the hour on a busy one:
  the next free numbers that one plan had noted were taken before the plan was carried out.
- **A zero for a character is a zero for one way of writing it.** A search for the long dash itself
  found none in a component that shows two on the screen, because the source writes them `\u2014`.
  Search the character (pattern read from a file, out of any shell's reach) and then every escape
  spelling of it, whole: `\uXXXX`, `\u{XXXX}`, `&name;`, `&#NNNN;` and `&#xHHHH;`. Only a bare name takes
  a word boundary (ignoring case, `mdash` also matched `fromDasharray`): `grep -w` on `\u2014` or
  `&mdash;` misses it where a letter follows. Report each spelling's count beside
  how many files it covered, and name the spellings you tried. Never base the sweep on the phrases
  seen on screen: four of them matched 10 of 11 lines, as code assembles one of the texts.
- **A count that mixes two kinds says nothing about either, so report each kind apart.** What a text's
  printed steps do is one, what its reader is likely to do next another: together they read as 47 leaks
  where the printed steps made 10. A value that is present is one, a value that a program acts on another:
  of 15 frontmatter values left in one copy, 13 were live for one YAML parser and 2 for none.
- **A claim about another skill is checked in its text and by running it, not from a reading of its
  prose.** Three review rounds each found claims about other skills written from their prose, not
  their code. Before you write what another skill writes, reads or classifies, grep that skill for
  the file's name, run its script on a planted layout and cite the line; re-derive a fact about the
  kit's own workflows or skills from the committed text, `git show HEAD:<path>`, at the moment you
  write it (a plan written from
  memory said a workflow has two approval gates when it has one). A git count has the same gap: run
  it from the repository root, or with `git -C <root>`, and print its scan surface
  (`git ls-files .specs` run inside `.specs/` found no tracked spec file; from the root the count was
  21 by `git ls-files` and by `git ls-tree`).
