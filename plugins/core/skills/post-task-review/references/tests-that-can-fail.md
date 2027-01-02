# Tests that can fail

For whoever writes, changes or reviews a test, in any language: a test that stays green on wrong code proves nothing, and it never
turns red to say so (in one build of this kit 8 of 25 new cases passed on the old code). The project's own test rules win over this
page, then those of its language pack. A planned case has a list of its own: the empty shapes in Step 4 of the `test-planner` skill.

## 1. One good test

| Area | Weak when | Fine |
|---|---|---|
| The case | its name does not say the behaviour; it holds loops, branches or computed expectations; a reader cannot tell what one check is for | a long but straight-line test |
| Assertions | a failure would not show which expectation broke and why (wanted, got, the inputs that matter); an assertion is looser than the behaviour it names | several assertions about one behaviour |
| Would it fail? | it still passes with the behaviour it names broken: no assertion on the outcome, or an expected value computed by the code under test | a coverage number that did not rise |
| Test doubles | it mocks what it could run (fast, deterministic, simple dependencies); it checks calls where it could check state; it pins arguments more tightly than the behaviour needs; it stubs a type that has an owned fake | a fake at the project's sanctioned seam |
| Waiting, isolation, order | a fixed delay synchronizes with the system; state is shared between tests; it needs another test to run first; it depends on wall-clock time, randomness or an external service it does not control | a wait on a visible condition, with a timeout |
| Locators | an element is found by page structure, or by text matched across the whole page | a locator by what the user perceives, or an explicit test id, narrowed by a stable container |

## 2. The right red

1. **See the new test fail on today's code, on its own assertion.** A function that does not exist yet first gets a body that
   answers as the code does today: then the case fails on the value it asserts, not on a missing name. When somebody else writes
   the code, tell them that body instead of adding it.
2. **Count the reasons, not only the reds:** `12 red: 11 on their assertion, 1 on an import`. A case that is red for another reason
   has not been shown yet. A case that is green already guards today's behaviour, and step 3 is its proof, or it cannot fail.
3. **Plant one wrong version for each behaviour.** Name it ("the discount is taken off twice"), put it into a copy of the code, see
   the test fail with the message you expect, and take it back. The first wrong version to name is what the code does today.
   After a fix that version is there already: [fix-rounds.md](fix-rounds.md), note 2g, puts the old file back by its commit and says
   whether the test notices.
