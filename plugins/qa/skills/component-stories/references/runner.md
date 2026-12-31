# The runner of the library's tests

For Step 5 of [component-stories](../SKILL.md): what the project's own script has to do. The kit ships no program that
drives a browser. How a container tool or a browser image works stands in their own documentation; this page only says
what the script owes. Rules here are for a project that runs these tests in a container, which stored pictures need:
the same example is drawn differently on another machine.

## 1. Look before you write

The script makes these checks in this order, before it writes, deletes or installs anything. The last one runs inside
the container, as its first act:

| Check | Stop when |
|---|---|
| The container engine | its command is missing, or it does not answer |
| The kind of containers | it runs Windows containers and the image is a Linux one |
| The processor and the system | they are not those of the stored pictures, and the engine cannot run the image as if they were |
| The image | it is not here and cannot be fetched. Print the disk space in use before you fetch it |
| The dependency folder inside the container | it holds the host's packages. They were built for another system |

Each stop names what is wrong and what to do about it, ends with a line that nothing was written, and leaves with the
exit code for "could not run".

## 2. What runs inside

- **One image, pinned by its digest,** with the browser version that the project's test tool expects. Its name stands
  in one constant. (The kit's rules file asks for a digest for every image that a job runs in.) A new image can
  draw differently, so the change that moves it also renews the stored pictures.
- **Fresh dependencies from the lock file.** An empty volume lies over the host's dependency folder, so that neither
  side sees the other's packages. The download cache has a named volume of its own, which keeps the next run short.
- **The pipeline's command and its settings.** The script exports the command and the environment once. A self-test of
  the pipeline compares them, and the image, with what the pipeline's file says.
- **An import starts nothing.** The script runs only when it is called as a program; otherwise that self-test would
  start a container.

## 3. What comes out

Three results, three exit codes: `0` passed, `1` an example failed, `2` could not run. A run that found no example is
a `2`, and so is a test command that broke before the first example, or an engine that fails to start the container,
whatever code they end with. No clean-up and no list printed afterwards turns a `1` or a `2` into a `0`.

Where no container can run, the tests are reported as not run, with the check that stopped them. When the project's
rules keep browsers in containers, a browser on the person's computer is no way round that.

## 4. A question about how a page draws

"Does this wrap?", "which color wins?": settle it in this container and not by reading styles. Serve the page over
HTTP, because a page opened from a file address may be refused its fonts, and measure once the fonts have loaded.

## 5. Show that it stops

A small script in place of the engine's command, first on the search path, answers as planned: no engine, the wrong
kind of containers, no image, another processor, the host's packages in the dependency folder. For each, the test asks
for exit code `2`, the message, and a tree in which no file changed. A sixth answer, a healthy engine, has to get
through, or the five prove nothing.
