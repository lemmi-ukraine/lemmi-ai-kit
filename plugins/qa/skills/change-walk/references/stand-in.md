# Servers and data for a walk

For Steps 1 and 3 of [change-walk](../SKILL.md): read it before the app is started for a walk. It says what the app
may talk to, and how that is shown and not assumed.

## 1. Lock the production servers out

A walk that only means to stay away from production gets there by one forgotten setting. So three things hold before
the first row, whatever the app is:

| Lock | How |
|---|---|
| The app is told other addresses | It is started with the invented server's address in every setting that names one. A setting left out can fall back to production's: read the start's own list of settings and account for each |
| Everything unnamed is refused | The browser's traffic goes through a list of allowed addresses, and any other request fails and is written down. A list of forbidden ones misses the next service somebody adds. A filter inside the browser library can miss live connections, background workers and a second tab: where the app or a row uses one, the browser also gets a network with no way out except to the servers of this walk. Does the app have a server part? That one calls out past the browser, so its container gets such a network too |
| No key of a real service is at hand | Neither the container nor the start command gets production's keys, tokens or connection strings, not even for one row |

**Show that the lock works,** for each build and after each start, before its first row:

1. In the walk's browser open, as a page of its own, an address that is on no list and that would answer if nothing
   stopped it, such as `https://example.com`. It has to fail and, where a list refuses it, to stand in the result as
   refused. A call from inside the app is no proof: it can fail for reasons of its own.
2. Do the same once in each fresh profile and in a second tab, before a row uses it.
3. The app has a server part: ask for that address from inside its container. It has to fail there too.

Anything else: the lock is not in place, and the walk does not start.

A **test server** takes the place of the invented answers only when the project page names it, and says that its data
is made up. It can send real mails and take real money all the same: the page says where both end, or nothing that sends
or pays is pressed there. A server whose data was copied from production is out, also when only the names were changed.

## 2. One shared file of invented answers

The answers stand in one file of the project that every walk and every walker uses. Where each writes their own, each
tests against another server. The file:

- **answers by name.** Each request that the walked screens make has its own answer, in the form the real server
  gives today. Take that form from the server's description or its tests, not from a recording of real traffic.
- **counts what it does not know.** An unknown request gets a failure and a line in the result, never an empty
  success. A general "yes, here is nothing" keeps the count at zero and hides half of the screen.
- **remembers.** What the user has seen, saved, paid or dismissed is still so after a reload and in a second tab. One
  store for each fresh browser profile, so that no walk begins with the leftovers of another.
- **can be slow, fail and be empty** for one named request, because a row asks for it.

People, companies, texts and pictures in it are invented and look like the real thing in length: a long name, a name
with an accent, an empty list, a list that needs scrolling. Mail addresses end in `example.com`.

## 3. Switches

First every switch stands as it does for users today. Read production's values where the project page says, each by
its name. That place can hold keys beside them, so ask for the names you need and never print the whole file. No
request to a production server is made for it: the values come from the project's own settings, or a person reads
them out.

Then turn over those switches that the changed code looks at, one at a time, and walk the
rows that each touches again. The record lists what stood how. A switch that the start does not know is ignored
without a word: check the value in the running app.

## 4. The browser's place

A container is the default: it has no profile of a person, no saved login, and only the network it was given. Name
each container for this walk, so that you can find it again. At the end, also of a walk that broke off, remove it, then
list the containers by that name, the stopped ones too; the empty list goes into the report.

The project's rule names another place? The refused addresses hold there as well, and so does the empty profile: the
start names a new, empty folder for it. No place can be had: the walk is not run. A browser on the person's own
computer is no replacement.

## 5. Things a page may need

| The page uses | In a walk |
|---|---|
| **A camera or a microphone** | The browser's own invented device and a permission given at the start. Take one row without the permission, as a first-time user has it, and one where it is refused. A real device is never opened |
| **A live connection** (messages that the server sends by itself) | The invented server plays its side from a short script: it opens, sends, falls silent, breaks off. Take one row in which the connection breaks in the middle |
| **A server that must be started by hand** | Only on this computer or in a container, on an empty store filled with invented records. Its own settings go through section 1 too: a server beside the app can call production itself |
| **Payment, sign-in or mail of another company** | Refused, and what the page then shows is not judged. The words around it are. A real run in that company's test mode is a case for a person, not for this walk |
| **Reports on its users** (counters, error reports, recordings) | Answered by the invented server, so that no invented visit reaches the real figures. Read what was sent when a row is about it; the names of the events are enough, an address can hold a key |
