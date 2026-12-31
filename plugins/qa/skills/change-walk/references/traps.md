# Traps: when a result of the walk cannot be explained

For Step 4 of [change-walk](../SKILL.md): read it when a row fails or holds and you cannot say why, before you call it
a fault of the app. Sorted by what you see. A trap of one app, its windows, services and settings, belongs on that
project's page, `.ai/screen-walk.md`: nobody can edit an installed skill.

**Several parts look wrong at once: read the console first.** One early error leaves half a page undrawn, and each
missing part then looks like a fault of its own.

## The page stays blank

| Cause | How to tell |
|---|---|
| The page is opened under a plain `http` name of a container. Browsers give some functions only to `https`, `localhost` and `127.0.0.1` | The console names a function that does not exist. Open it under a local address |
| A first answer is missing in the invented server | An unknown request stands in the result |
| The app was started without a setting | The running app's settings, read by name, show it empty |

## A click did something else, or nothing

| Cause | How to tell |
|---|---|
| The search for the control took a part of its name: "View" also finds "Review" | Count what the search finds. It has to be one, by its whole name |
| Another window lies over it, often one that opened by itself | The picture before the click. Is that window due for a real user too? Then it is a finding, not a trap |
| The page moved between finding and clicking, or the library scrolled it | The scroll position before and after. A jump that real users get too is a finding |
| A key press went nowhere, because nothing had the focus | Write down which element has the focus before each key |

## A row holds and proves nothing

| Cause | How to tell |
|---|---|
| "Must be gone" was asked before the page was drawn, when nothing is there yet | Ask first for something that must be there |
| The word that must be gone is misspelt in the row | No screen of the whole run shows it. Look it up in the code |
| The word is there, but outside the window or behind something | The picture |
| The invented server answers everything with an empty success | The count of unknown requests is zero from the first run on. Ask for a made-up one |
| The browser shows an older build that it kept | The commit read from the running app, in this profile |
| The step opened the page anew, and what was to be checked closed with it | Move inside the app by a click, not by its address |
| The row holds on the build before the fix too | Step 5 |

## A row fails and the app is right

| Cause | How to tell |
|---|---|
| The lock refused an address, and the browser wrote that to the console | The error names a refused address, on screens that the change never touched too. List it. Neither the lock nor the look at the console is switched off for it |
| A control is ready a moment after the answer, and was read once at once | It is ready in the picture. Wait for the state, not for a number of seconds |
| One window counts as two, because its frame and its content both carry the mark of a dialog | Count only the outer one |
| A request that the app repeats on its own was counted with the one of the click | List the requests with their times. Leave out the repeated ones by name |
| The invented server forgot what the user had done, so a message comes back after a reload | Its memory, by profile |
| Date, language or time zone of the container | The same row with the ones that the project page names |
| An earlier row failed, and this one goes on from it | It is `not walked`, and no `fault` |
| It stops at the same place on the build before the change | The set-up, more likely than the app |

Settled: write the trap on the project's page in one line, with what it looked like. Not settled: the row is a
`fault` with the open question beside it, not a trap.
