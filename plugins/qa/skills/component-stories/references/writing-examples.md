# Writing an example

For Step 4 of [component-stories](../SKILL.md). The rules hold for any catalogue tool. Storybook is the worked
example, by its documentation for version 11.1 on 2026-12-31: read the tool's own pages for the version your project
has. The code below has the form CSF 3, which stays valid beside the newer CSF 4. One file holds one form: keep the
one your project's files have.

## The file

- One example file for each part, beside the part's own files.
- An example's name says the state: `Disabled`, `LongText`, `ClosesOnEscape`.
- The inputs a reader would want to try are set as the example's arguments, so that the catalogue can offer them.
- Several parts in one example stand in a plain wrapper that does the spacing.
- A helper or a wrapper that only the example needs is kept out of the library's exports. Its own text and controls
  have to pass the accessibility check too.

## The steps

| Do | Because |
|---|---|
| Find an element by its role and its name; then by label or text; by a test id only when nothing else is left | the search itself proves that the element has that role and that name |
| Reach a control by the keyboard: put a plain field in front of the part, click into it, press Tab, and check that the focus arrived; then press the key that operates it | a click also works on an element that the keyboard never reaches |
| Wait for what the action started: the text that appears, the panel that goes away | a fixed time is too short on a slow machine and wasted on a fast one |
| Look for a dialog, a menu or a hint in the whole page | such pieces are often drawn outside the example's own frame |
| Give each output a spy and check how often it was called and with what | a part that looks right can still report twice, or nothing. A disabled one must report nothing |
| Name the stages of a long test | the failure then says which stage broke |
| With very long text, check that it wraps or is cut, and that the pieces beside it keep their size | this is what breaks on the page |

A part that has no role, or that Tab does not reach, is a finding for the report. Until somebody repairs it, the steps
look for its text and leave out the role and the keyboard: a check of those would stay red.

```js
import { expect, fn } from 'storybook/test';
import { Disclosure } from './Disclosure';

export default {
  component: Disclosure,
  args: { label: 'Delivery details', onToggle: fn() },
};

export const Open = {
  play: async ({ args, canvas, step, userEvent }) => {
    const button = canvas.getByRole('button', { name: 'Delivery details' });
    await expect(button).toHaveAttribute('aria-expanded', 'false');
    await step('the keyboard reaches it and opens it, and it reports once', async () => {
      await userEvent.tab(); // nothing stands before the button here, so no extra field is needed
      await expect(button).toHaveFocus();
      await userEvent.keyboard('{Enter}');
      await expect(await canvas.findByRole('region', { name: 'Delivery details' })).toBeVisible();
      await expect(args.onToggle).toHaveBeenCalledTimes(1);
    });
  },
};
```

## The look

Check a look against the page that is running, never against a number or a color copied out of the style file. The copy
fails when a token changes on purpose, and it passes when the part has stopped using the token.

- **A color:** paint the token on a hidden helper element and compare the two computed colors.
- **A size:** work it out from the page's base font size, or check a relation, such as as wide as it is high.
- **The look under the pointer:** only a real pointer brings it about, moved by the program that drives the browser.
  Pointer events made by a script (Storybook's `userEvent.hover`, for example) start the handlers and never apply the
  hover style. The check, in this order:
  1. fails if the hover value is there before the pointer has moved, because then it could never fail
  2. moves the pointer in and waits for the value
  3. moves it away and waits for the old value

  Where no real pointer is at hand, as in the open catalogue, the look counts as not checked. In the test run a
  missing pointer fails the example.

## Accessibility

The accessibility check runs on every example after its steps, and what it finds fails the example. The project sets
this once for the whole library; one that has no such check yet: say so in the report. A test of the settings fails on
an example that turns the check down or off for itself. In Storybook, for example, `parameters.a11y.test`,
`globals.a11y.manual`, a rule or an element left out under `parameters.a11y`, and taking the tag `test` away all do.

An exception (rule 4 of the skill) is for a piece that the library draws, never for the example's own text. A clean
result does not show that a part works by keyboard or has the right role: the steps above show that.

## See it fail once

Run a new or changed test on the code as it was before your change: there it must fail. For a new part, take out the
line that brings the state about, run, and put it back. Name in the report what you took out and which check failed.
