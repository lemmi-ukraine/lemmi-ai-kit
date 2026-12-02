# Reviewing test-automation code

Read this when a change adds or edits test code: unit, integration, API or end-to-end tests, and the
page objects, screen components, API clients, fixtures and data builders under them. It is
language-neutral. Where the project's language test conventions or its own seam rules speak, they
win; this file covers what they leave open. Each review skill keeps its own bar for what it does
with a finding: `pr-review-concise` posts only what its step 3 admits, `scout-review` reports only
what survives its disprove-it pass, and `branch-diff-review` records every verified finding.

## Test files get their own pass

In more than 300,000 reviews across three open-source projects, a production file in a mixed change
had 1.90 times the odds of drawing a review comment that a test file had, while file type was not
associated with later defects; reviewers said they treat test code as secondary (Spadini et al.,
ICSE 2018). Test files get less attention, not fewer defects. So in a change that mixes test and
production code the test files are a named pass, and the coverage block says so when they were
skimmed or not read.

## Reading order: the case first, then the mechanics it calls

1. Read every changed spec, the file that holds the test cases, whole, and judge each case as a test
   case before reading anything under it.
2. Follow each call the spec makes into its implementation (page object, component, API client,
   helper) and judge that code against the need that brought it in. Mechanics no spec calls is a
   finding of its own.
3. Close with an explicit maintainability pass over the helpers and the production code. In an
   experiment, reviewers who read the tests first found as many production defects and more test
   defects, but fewer maintainability issues in production code (Spadini et al., ICSE 2019,
   abstract); the closing pass pays that cost back.

## The spec states what is verified; the layers below state how

- **The spec is judged for clarity, not reuse.** A test body holds what a reader needs to understand
  it, and "a little bit of duplication is OK in tests so long as that duplication makes the test
  simpler and clearer" (*Software Engineering at Google*, ch. 12). Readable repetition across specs
  is not a finding; a helper that hides **what is verified** is.
- **The layers below are judged as production code:** one responsibility each, no second copy of a
  mechanic another layer already has, composition over deep inheritance, and no parameter, option or
  abstraction without a caller that needs it now.
- **Assertions live in the spec, or in a helper that checks one conceptual fact.** A page object or
  an API client holds how to find and drive the system and asserts nothing, apart from confirming
  that the page or screen it stands for has loaded (M. Fowler, *PageObject*, favours no assertions in
  page objects at all).
- **A page object keeps its interface when the control under it changes**, so a redesigned button
  touches one layer, not every spec.

## Areas, as consequences

Name the consequence in a finding, not a test-smell label. A hand-annotated re-assessment found
smells, such as many unexplained assertions in one test or one test exercising several methods, that
were ubiquitous in developer-written tests yet virtually never went with semantic or maintainability
flaws, and an older detector that misclassified over 70 % of the smells in generated test suites,
missing real ones and flagging clean tests (Panichella et al., *Empirical Software Engineering*
27:170, 2022). "One assertion per test" is not a rule.

| Area | A finding when | Not a finding |
|---|---|---|
| The spec as a case | its name does not say the behaviour; it holds loops, branches or computed expectations; a reader cannot tell what one check is for | a long but straight-line test |
| Assertions | a failure would not show which expectation broke and why (wanted, got, the inputs that matter); an assertion is looser than the behaviour it names | several assertions about one behaviour |
| Would it fail? | the new or changed test still passes with the behaviour it names broken: no assertion on the outcome, or an expected value computed by the code under test | a coverage number that did not rise |
| Test doubles | a test mocks what it could run (fast, deterministic, simple dependencies); it checks calls where it could check state; it pins arguments more tightly than the behaviour needs; it stubs a type that has an owned fake | a fake installed at the project's sanctioned seam |
| Waiting, isolation, order | a fixed delay synchronizes with the system; state is shared between tests; a test needs another to run first; it depends on wall-clock time, randomness or an external service it does not control | a wait on a visible condition, with a timeout |
| Locators | an element is found by page structure, or by text matched across the whole page | a locator by what the user perceives, or an explicit test id, narrowed by a stable container |
| Names, comments, values | a name or a comment says something other than what the code does; a magic value with no named constant in the layers; a parameter, option or runner project no test needs | a literal that is the case's own data, in the spec |
| Edits to shared test code | a changed helper, fixture or base class alters behaviour for callers the change does not show; a modified line that neither the description nor the code explains | an edit whose callers the change updated |

The evidence behind the rows:

- The largest group of defects reviewers raise in test code is wrong initialisation, wrong file paths
  and incorrect use of mocks, then missing test configuration, then wrong assertions; an assertion
  should be as specific as possible, so its failure shows why (Spadini et al., ICSE 2018).
- Prefer the real implementation when it is fast, deterministic and has simple dependencies, then a
  fake its owners maintain and test, then stubs; "overuse of stubbing leads to tests that are unclear
  and brittle", and interaction checks belong only to state-changing calls (*Software Engineering at
  Google*, ch. 13). The project's own seam rules win over this order.
- In 201 fixes of flaky tests across 51 open-source projects, 78 % of the tests were flaky when first
  written; asynchronous waits, concurrency and test-order dependence made up 77 % of the classified
  causes, and the most common fix for an asynchronous wait was to wait for a condition instead of a
  delay (Luo et al., FSE 2014). The common browser-automation frameworks' best-practice guides say
  the same: wait on the condition, isolate each test's data, and test only what you control.
- Tests that depend on page structure break when it changes; locate by user-facing attributes or an
  explicit test contract, and narrow the search to a part of the page (the same guides), which is the
  page-object rule above applied to one element.
- Covered is not verified: coverage "is not a good indicator of test suite effectiveness" and should
  not be a target (Inozemtseva and Holmes, ICSE 2014); code can be covered by tests that would not
  detect its faults (Niedermayr, Juergens and Wagner, 2016). Ask what Google's review guide asks:
  "Will the tests actually fail when the code is broken?" Answer it by reading for an assertion on
  the outcome; when the review may run the change, break the behaviour in a scratch copy and watch
  the test fail.

## Worked example (synthetic)

A spec with its mechanics inline:

```text
test "discount":
    click("#app > div:nth-child(3) > button")
    sleep(2000)
    type("input[name=code]", "SAVE10")
    click(text("Apply"))
    assert page_text().contains("10")
```

Findings, by consequence: the name does not say the behaviour; a fixed two-second sleep synchronizes
with the system; the button is found by page structure and "Apply" by text across the whole page;
and the assertion passes on any page that shows "10" anywhere, so the test survives a broken discount.

The same case, layered:

```text
test "a valid discount code lowers the total by its percentage":
    checkout = open_checkout(cart_with(item_priced(100.00)))
    checkout.apply_discount_code("SAVE10")
    expect(checkout.total()).to_equal(90.00)

CheckoutPage.apply_discount_code(code):
    form = within(test_id("discount-form"))
    form.field(label("Discount code")).fill(code)
    form.button(role("button", name="Apply")).click()
    wait_until(form.shows_status("applied"))
```

The spec says what is verified in domain terms and fails with the expected and the actual total. The
page object holds the locators, scoped to the form, waits on a visible condition and asserts nothing.

## Sources

- D. Spadini, M. Aniche, M.-A. Storey, M. Bruntink, A. Bacchelli, *When Testing Meets Code Review*,
  ICSE 2018.
- D. Spadini et al., *Test-Driven Code Review: An Empirical Study*, ICSE 2019 (abstract read).
- *Software Engineering at Google*, ch. 12 "Unit Testing" and ch. 13 "Test Doubles".
- M. Fowler, *PageObject*, martinfowler.com, 2013.
- Q. Luo, F. Hariri, L. Eloussi, D. Marinov, *An Empirical Analysis of Flaky Tests*, FSE 2014.
- Panichella et al., *Test smells 20 years later*, Empirical Software Engineering 27:170, 2022.
- L. Inozemtseva, R. Holmes, *Coverage Is Not Strongly Correlated with Test Suite Effectiveness*,
  ICSE 2014.
- R. Niedermayr, E. Juergens, S. Wagner, *Will My Tests Tell Me If I Break This Code?*, CSED 2016.
- Google engineering practices, *What to look for in a code review*.
