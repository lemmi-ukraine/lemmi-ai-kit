# New style lines take their values from the tokens

For Step 4 of [component-stories](../SKILL.md), before you write a style for the library, and when you write or change
the check described below. A design token is a named value, such as the color of an error text.

## Writing a style

Take colors, text sizes, weights and spacing from the token **for that role**. A token that happens to hold the same
value for another role is no match: the two part ways the next time one of them changes. No token for the role: ask
whether to add one or to keep the literal value, and add no token on your own. A width or a height that belongs to this
one part may stay a literal.

## The check

A test of the project that reads only the style lines a change adds since it left its base. Older lines keep their
values until somebody touches them, so the check can start today in a library full of old ones.

| Case | Result |
|---|---|
| An added line with a literal color, in any notation that the project's styles use | fails, with the file, the line and each token that holds the same value |
| The same line with the marker for a deliberate value and a reason | passes |
| The marker without a reason | fails |
| A literal color on a line that the change did not touch, or only removed | passes |
| The file that defines the tokens | left out by its path: the values have to stand somewhere |
| Something that only looks like a color, such as an id `#fade` in a selector | passes |
| The base cannot be found | "could not run", with an exit code of its own |

The log names the two commits it compared and how many files it read, zero included. The check names a token, and a
person decides whether its role fits. Sizes, weights and spacing are left to the reviewer, because a literal length is
often right.

Plant each row of the table once in the check's own tests.
