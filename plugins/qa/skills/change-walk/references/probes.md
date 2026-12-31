# Free probes: what people do beside the rows

For Step 4 of [change-walk](../SKILL.md): read it when the rows of the first changed screen are walked. The rows say
what was thought of. A probe tries what was not, on every changed screen.

**Every probe is written down as a row,** marked `probe`, with the action, what was seen and the outcome, so that
somebody else can repeat it. "Clicked around, looks fine" is none. A probe that does not fit the screen, or that there
was no time for, is named in the record under "Left out".

**First look at what a control does.** One that deletes, sends or pays is pressed only on invented answers, or on a
record that this walk made on the named test server. In doubt it is not pressed.

## 1. The awkward moves

What they are stands under "Commonly missed conditions" in `references/design-techniques.md` of the `test-planner`
skill. How each is tried on a running screen:

| Move | How | What to look for |
|---|---|---|
| Pressed twice | Two clicks as fast as you can, on each control that starts something. Then hold Enter on it for two seconds | one action and one request, not two; no second window |
| Back | After each step of a path, and once from the page after the last step | the step before, with what was typed, or a clear start; never a paid or sent thing offered again |
| Reload | On each screen, and while an answer is on its way | the same screen, or one that says what happened |
| The address typed in | The screen's own address in a fresh profile, with and without the invented sign-in | the screen, or a way to it; no blank page |
| A second tab | Change or delete the record there, then go on in the first tab | the first tab notices, or its next action fails with words that help |
| A slow answer | The invented server waits ten seconds | something says that it is working, and the way out stays open |
| A failed answer | It refuses once, then works | the message says what to do; trying again works and takes the message away |
| No answer | It never comes | the waiting ends by itself, with a way on |
| A late answer | Leave the screen or change the value while the request runs | the old answer changes nothing on the new screen |
| Keyboard only | Tab through the screen from its top, Enter and Space to press, Escape to close | everything is reached in a sensible order, the focus is visible, never on something hidden, and after a dialog it is back where it was |

## 2. While something stands on the screen

A message, a loader or a window that the change brings is the place where the next step was often forgotten. While it
stands, go on as a user would: repeat the action, close it, move to another screen, remove the entry it speaks about,
wait. Is it gone once its sentence has stopped being true? Can two of them stand over each other, and does the upper
one close first?

## 3. The screen left alone

Leave it open for two minutes without a touch, and count the requests in the result. Does the number grow the longer
it stands? Does something repeat faster than anybody could use it? Does the page still work afterwards? Do the same
with the page in a tab in the background.

## 4. A newcomer who stops half-way

An empty profile, no data, first visit. Begin the change's main path and break it off in the middle: close the tab.
Come back. Is it clear where one was? Is something half-finished in the way, and can it be thrown away? Then finish.
Whoever built the change has not been a newcomer for a long time.
