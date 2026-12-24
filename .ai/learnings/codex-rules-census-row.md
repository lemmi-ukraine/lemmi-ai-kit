## Common Pitfalls

### [2026-12-23] A word shape that starts to allow a leading dash switches off every key check anchored at the word's start
- **Context**: codex-rules-census-row: Prior Art's names-only reader began to print the words of a team's Codex command rules, and its new word shape was the first in the program to admit flags.
- **Finding**: The older key check matches known prefixes at the start of the string and counts letters and digits only in a word with no dash, so `-p<password>`, a flag's dashes before a known key prefix and a dashed web token all printed, while the same values without the dash printed `-`. The builder's tests were green, because no plant had a dash in front; both blind readers found it at once.
- **Impact**: When a new shape is passed to an old filter, fire the old filter's known positives again with every new leading form in front (one dash, two dashes, a dash and a letter, a mark), in the test, before the shape ships.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (plain_word)
- **Scope**: durable

### [2026-12-23] A program with two lists of token shapes leaks wherever only the shorter list is asked
- **Context**: codex-rules-census-row, the first fix read: the program holds a short list of key prefixes for names and a full list of token shapes for file contents.
- **Finding**: A command rule's word was checked against the short list and a rule that wants a digit, so a letters-only token (`hf_` and 34 letters) printed whole, while in the same run the same token as a file's name was redacted and a file holding it was skipped. Asking the full list as well closed the class, and none of about 17,700 flag and program names was lost.
- **Impact**: At each place a program prints text somebody else wrote, fire every shape of its longest list, not of the list that place happens to use, and include a letters-only token, because a test that needs a digit misses it.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (NAME_SECRET, plain_word)
- **Scope**: durable

### [2026-12-23] A reader of configuration must refuse an argument it does not know, or a misspelt one reads as the default
- **Context**: codex-rules-census-row: the reader of `prefix_rule()` calls looked up the arguments it knew and ignored the rest.
- **Finding**: `decison="forbidden"` was listed as `allow`, the default and the most permissive decision, and a repeated `decision` gave the last one, because `ast.parse` accepts a repeated keyword that only the compiler refuses. The plan had promised "an unknown shape is unread, never a wrong row", and no test planted either.
- **Impact**: Give a reader of somebody else's settings the set of documented arguments, make a call with an unknown, repeated, positional or `**` argument unread, and plant one of each.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: comment:plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py:RULE_KEYS
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (command_rule)
- **Scope**: durable

### [2026-12-23] From Python 3.12 `ast.parse` prints a warning that quotes the parsed text on standard error
- **Context**: codex-rules-census-row, the second plan review: a program that promises to print nothing of a rules file but words and decisions.
- **Finding**: An invalid escape such as `"\d"` in the parsed text makes `ast.parse` write a `SyntaxWarning` with the file's own line; the interpreter flags `-I -S -B -E` do not silence it. The tests run on 3.11, where nothing shows.
- **Impact**: Parse text you must not echo inside `warnings.catch_warnings()` with `simplefilter("ignore")`, name only the exception's type on failure, and check standard error on 3.12 or newer.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: comment:plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py:command_rules
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (command_rules)
- **Scope**: durable

### [2026-12-23] A walk that follows links ends with one link back to its own folder and never ends with two
- **Context**: codex-rules-census-row: the walk of the person's own rules folder, where dotfiles tools leave links.
- **Finding**: With one link back, `os.walk(followlinks=True)` visited 33 folders and stopped at the system's limit on links in a path, so a test with one loop passes. With two it had visited 200,000 folders after 16 seconds and was stopped by hand, since every level doubles.
- **Impact**: Keep a set of visited device and inode pairs in any walk that follows links, and plant two links back to the same folder, not one.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (own_rules)
- **Scope**: durable

### [2026-12-23] A smaller size cap can move a crafted input out of the error its test expects, on newer Pythons only
- **Context**: codex-rules-census-row: the cap on a parsed rules file went from 256 KiB to 32 KiB, and the crafted files of the test were cut to fit.
- **Finding**: The chain of additions that still fits the smaller cap raises `RecursionError` on 3.11 to 3.13 and simply parses from 3.14 on, so the test's expected reason was wrong there while the default Python stayed green.
- **Impact**: After changing a cap, derive again what each crafted input raises on every supported Python, and assert the exact reason only where it holds.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py
- **Scope**: durable

## Performance Insights

### [2026-12-23] A byte cap does not bound `ast.parse`'s memory: a dotted name costs the square of its length, and one wide first character multiplies that by about four
- **Context**: codex-rules-census-row: a rules file from outside is parsed under a size cap, and two readers measured peak memory beside time.
- **Finding**: `import a.a.a...` of 256 KiB took 18 GB in 7 seconds; at 32 KiB it takes 0.33 GB. With a first letter outside the basic plane the same 32 KiB takes 1.52 GB on Python 3.11 and 3.12 and 1.25 GB on 3.13 to 3.15, because the parser keeps every partial name at the width of its widest character. The builder's time limit saw none of this: the file was fast.
- **Impact**: For a parser fed with text somebody else wrote, measure peak memory (`/usr/bin/time -l`), not only time, with an ASCII input and a wide-character one, and set the byte cap from the heavier.
- **Category**: performance
- **Entity**: LAK-S045
- **Home**: comment:plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py:RULES_CAP
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (RULES_CAP)
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] Whether a file is the person's own is a question about the file, not about its folder or the scope's name
- **Context**: codex-rules-census-row: the words of `~/.codex/rules` may never print, and a dotfiles checkout can hold the same files.
- **Finding**: The rule was tied first to the scope's name, then to the folder. Each time a common layout got round it: a repository rooted at the home folder, a package folder of a dotfiles tool, one linked file. Comparing the device and inode of the listed file with those below `~/.codex/rules`, links followed, closed all of them.
- **Impact**: Tie a privacy rule to the identity of the file whose bytes were read, and put a file that is not the person's beside it in the same test, so that a rule that hides everything fails too.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (own_rules)
- **Scope**: durable

### [2026-12-23] A check that searches anywhere in a word needs a plant that is not at the word's start
- **Context**: codex-rules-census-row, the second fix read: a token was planted bare and behind a short flag, where one of the checked forms starts with it.
- **Finding**: `match` and `fullmatch` in place of `search` both left the whole test file green, and each prints the token behind a dot again. One plant behind a mark (`zz.<token>`) turned both red.
- **Impact**: For a pattern used with `search`, plant the value once at the start, once behind another character and once before one.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py
- **Scope**: durable

### [2026-12-23] The file that tests a size cap must read cleanly without the cap
- **Context**: codex-rules-census-row, the second plan review of the test plan.
- **Finding**: The planned file over the cap held only comments, which the reader reports as unread for a reason of its own, so the test stayed green with the cap removed.
- **Impact**: Plant over a limit a valid input that the program would accept one byte below it, and assert the limit's own message.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py
- **Scope**: durable

### [2026-12-23] Two worst-case figures in one sentence must come from the same input
- **Context**: codex-rules-census-row: the comment at the size cap was corrected in a fix round after a reader found a heavier file.
- **Finding**: The correction raised the figure at the cap to the heavier file's and left the figure at the larger size, which came from the lighter one. Read together they give one law, and the larger size looked about five times cheaper than it is. The words were the ruling's own, and two readers found the slip independently.
- **Impact**: When a measured bound is corrected, measure every other figure of the sentence again on the same input, or drop it.
- **Category**: pattern
- **Entity**: none
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py (RULES_CAP)
- **Scope**: durable

### [2026-12-23] A mutant that survives a `-k` selection is a claim about the selection, not about the tests
- **Context**: codex-rules-census-row, the first fix read: a reader ran each mutant against the few tests that seemed to matter.
- **Finding**: One of the survivors was red on the whole script test folder and had to leave the finding it stood in; the others survived there too.
- **Impact**: Use a selection to find candidates quickly, and run every survivor on the whole test folder before reporting it.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md section "Mutants and planted controls"
- **Scope**: durable
