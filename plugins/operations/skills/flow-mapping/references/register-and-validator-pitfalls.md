# Register and validator pitfalls

Ways a flow-document edit looks finished and is not. Each is a check to run before calling
an edit done, not a statement about the validator's internals.

**An edit that drops a call edge, or cites a new file, cascades into other tables.** The validator
ties the Symbol index, the Call graph and the Coverage table together: a symbol row's `called by`
and scenarios must equal what the edges and the scenario paths say, and a file named in an evidence
cell needs a Coverage row. When an edit removes an edge, delete the callee's Symbol index row in the
same edit. Cite in an evidence cell only files that already have a Coverage row, or add the row. A
validator that prints zero findings may be blind to the region it was asked about: before quoting
its zero, run it on a deliberately broken copy of the document and see it report the break.

**Replacing a dead name with the live one can invent a call edge.** Before you put another symbol into an
edge or a path, check both ends' history (`git log -S"<symbol>"`), even if a plan names the new symbol
(if that misses an end, add `--all -m`, or merge commits are skipped). Keep the row only if one
revision had both ends; else remove that link and mark the row as stale. One edit
joined a removed provider to a resolver that had arrived in the commit that removed it: the edge never
existed, and the validator accepted it.

**A cell that is itself one backtick span cannot take backticked names.** An evidence cell built
from a `code:` span and a `test:` span ends its span at the first inner backtick and leaves the rest
as plain text between two broken spans. Read a cell's quoting grammar in the live document before
applying a spec's replacement text; where the cell is one span, write the names without backticks
and list that as a deliberate deviation in the hand-off.

**Coverage-note counts are pinned records.** A figure in a Coverage note is pinned to the commit it
was counted at, and other cells may sum it, so a later layer does not overwrite it: it appends a
`Re-measured at layer X` note beside the old figure. The derived rows a layer will change can be
named without regenerating anything in the shared tree: generate each derived artifact from the
layer's base export and from its changed export, scratch copies only, and diff the two outputs.
Prove a "no difference" with a control that must differ.

**A number in prose is not checked.** The validator checks that a cited symbol resolves, not that a
count an invariant quotes still holds: an invariant that says how many methods of a class take an
argument reads clean before and after one more is added. When a change adds, removes or re-signs a
method on a class a flow document describes, grep the document for the class name and for a number
or number word near it, re-run each derivation the claim quotes (the same walk or count that
produced it), and correct the claim in the same change.

**A verdict change leaves false sentences that no table holds.** After one, grep the entire document for
the earlier verdict word, for `only` and `used once`, and for the former distribution, then reread each
step text that a "re-verified" note covers. One edit cut the findings on a dead name from 20 to 0, yet a
sentence on provenance ("the document's only UNKNOWN"), a count ("is used once") and a step already
wrong before the edit all survived.

**Two branches' edits to one long paragraph or table row conflict, because git merges by lines.**
Merge only that line, word by word: write its base, ours and theirs versions one word per line
(`tr ' ' '\n'`), run `git merge-file -p <ours> <base> <theirs>`, join the words again
(`paste -sd ' '`), and resolve a true overlap by hand. That left 0 conflicts in a paragraph of 5,700
characters and in six rows of tables, where the same procedure on the whole file made 47 meaningless ones in
rows git had merged already. After a bad attempt, `git checkout --merge -- <file>` brings the
line-level conflict back. Then count again what the merge alters (verdict distribution, flow index
cells and total), rebuild the generated indexes in their own commit, pinned at the merge commit, run
the documentation validators over the result, and count only findings that neither parent
had. Other ways to try a merge: `.ai/git-stacked-pr-workflow.md` § *Trying a merge before making it*, in
Core's packaged copy where an older one lacks it.

**A register pass on a bullet that cites several scenarios proves one of them.** The `observed`
check passes an Observed bullet when at least one scenario id it names resolves in the entry's flow
document, so a pass never shows that each cited id exists. To claim that every cited scenario
exists, grep the document for each id's row, and run the same grep on a document that lacks the id
as the negative control.

**A pile of old findings is priced by reading, not by its count.** Before you plan work on a register
that has grown for months, or repeat its total, read every finding of the highest severity whole against
today's code, and a sample of the rest drawn by lot, a dozen or more. Write down for each group how many
still hold, `k of n`. In one register 63 of the 74 most serious findings were real, and below them 4 of
the 12 that were read: the total promised far more work than there was.

## What each parser leaves out

The code index lists declarations, and each language's parser skips some kinds, so a
cited name of a skipped kind is reported missing although the code has it. Before you
call a symbol missing, look its kind up here, and cite what is emitted in the forms
that section B of SKILL.md gives.

| Language | Declarations not emitted | Limits of a name |
|---|---|---|
| Python | names bound inside `if`, `try`, `with` or loops, nested classes, functions inside functions, unpacked, attribute and augmented targets, imports, `type` aliases (under Python 3.11, which cannot parse one, the file holding it is rejected whole, NOT CHECKED) | the module is the file stem, so no key holds a package path and two files with one stem share every `module.X` key |
| C# | constructors, destructors, operators, conversions, indexers, enum members, a record's positional parameters, local functions, top-level statements, declarations inside `#if` | a type in two namespaces shares `Type.Member`, so only `Namespace.Type.Member` tells the files apart; a partial class's type key names every file with a part; a suffix of a namespace matches loosely; an explicit interface implementation is `Type.Member`, with no interface part; overloads share one key with a location each, so `--report-symbols` prints a line per overload |
| Go | package-level `var`, struct fields, interface methods, embedded fields, functions held in variables, declarations inside functions | packages of one name in different folders share `pkg.X` keys, because a package name is not an import path |
| TypeScript | constructors, interface and enum members, namespace and module bodies (`namespace N {}`, `declare module`, `declare global`), anonymous default exports, destructured, computed and `#private` names, overload signatures (the implementation is emitted), object-literal members, re-exports, CommonJS exports | the module is the file name without its last extension (`foo.test.ts` is `foo.test`), so two `cart.ts` files in different folders share `cart.X`; a `declare` declaration counts as an ordinary one |

Three limits hold for every language. A name declared in several files resolves at the
existence checks with no count, so a duplicate is never reported. The file checks (a
Symbol index row's file, a call-graph site, a legend row's file) reject a wrong file
only when the cited name is an exact index key: a two-part or partly qualified citation
that is no exact key falls back to a suffix match and accepts any file that declares
its last two parts. Even an exact key names every file that declares it, so only a full
spelling whose module, namespace or package differs between the files tells them apart.
The callable test falls back to any callable whose name ends with the cited name (a Go
or C# struct and a record count as callable, as a Python class does), which can add a
`callable ... needs an incoming call edge or explicit external caller` finding to a row
whose name only ends that way: noise to disposition, never a false pass.

## What the index does not open

Every language's discovery passes over dot-folders, dot-files, `node_modules/` and
`__pycache__/` at any depth, and each language also skips its own build output, generated
code and declaration files, at any depth too: C# `bin/`, `obj/`, `*.g.cs` and
`*.designer.cs`; Go `vendor/`; TypeScript `build/`, `dist/` and the `.d.ts`, `.d.mts` and
`.d.cts` files, while it reads `.ts`, `.tsx`, `.mts` and `.cts`; JavaScript, which no parser
reads, `build/` and `dist/` in the search for unread code. A TypeScript source kept
under a folder named `build` (`src/features/build/runner.ts`) is therefore reported
missing: confirm with `--report-symbols` before calling such a symbol missing. Python is
read from every `*.py` file outside the folders every language passes over. Three more things are
passed over with no NOT CHECKED line: a folder your account may not list, a script whose name has no
ending, and a `.pyw` file. Open the cited file before calling a symbol there missing.

While any code is unread, a PascalCase word in a diagram that resolves nowhere may name a
symbol in that code, so the diagram gets one NOT CHECKED line and the run exits 2, even for a
participant the legend maps to `external:`. Where the unread files are no code the map cites,
`--languages python` reads Python only and looks for no other language.

A file of any language but Python under `venv/`, `site-packages/`, `htmlcov/` or a folder
holding a `pyvenv.cfg` is no part of the project's code: no parser reads it, and the search
for a language no parser reads, which turns a symbol NOT CHECKED rather than missing, does not
count it. Python still reads every `*.py` file there, as it always did. Outside those folders
and the skips at the top of this section, every file counts, build and report output included
(`bin/`, `docs/_build/`, `site/`, `coverage/`): JavaScript under `bin/` leaves a cited symbol
NOT CHECKED, and JavaScript under `dist/` does not. Where such files are no code the
map cites, `--languages python` reads Python only and looks for no other language.

`uv` is looked for in the absolute folders on the PATH only, never in the current folder or
a relative PATH entry, so a `uv` the analysed repository holds is not found through either;
put the repository's own folder on the PATH by its absolute path and its `uv` is the one
found. A `uv` that only a relative entry reaches leaves C#, Go and TypeScript NOT CHECKED
with `uv not found`.
