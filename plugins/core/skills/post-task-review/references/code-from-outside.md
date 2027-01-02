# Code from outside: look before it runs

For the moment before you install a package that the project does not have yet, add an MCP server, or write a CI job that handles other
people's pull requests. Whoever reviews a finished change holds it against the same points. Every page of a vendor that is linked here was
read on 2027-01-01.

- [A package that is new to the project](#a-package-that-is-new-to-the-project)
- [Registries of your own, forks and addresses](#registries-of-your-own-forks-and-addresses)
- [A version that cannot move](#a-version-that-cannot-move)
- [A CI job that handles a stranger's files](#a-ci-job-that-handles-a-strangers-files)

## A package that is new to the project

New means that no manifest and no lock file of the project names it. Look first, because an install can already run the package's own program,
and the first test run does in any case; `npx` and `uvx` fetch and run one in a single step. Look up what you name yourself, not all that it
brings along; several go into one table. Ask in this order:

1. **Is it the name that was meant?** Take the name from the page of whoever makes it, its documentation or its source, never from memory,
   from an import line or from a search result. On PyPI `serial` is a framework for JSON and YAML; code that says `import serial` for a
   serial port needs `pyserial`.
2. **Who publishes it?** What a package says about itself, an author or an address, was written by whoever uploaded it. So check it from the
   other side: the maker's own page names this package.
3. **Since when, and how often?** The day of the first release, and the number of releases.

| Registry | Read this, it installs nothing |
|---|---|
| npm | `npm view '<name>'` (maintainers, number of versions, who published the newest one), and `npm view '<name>' time.created repository.url`; single quotes, because in double ones a shell runs a `$(…)` that stands in a name, and without any PowerShell stops at a name such as `@scope/name` |
| PyPI | `https://pypi.org/pypi/<name>/json`: `ownership` (the accounts behind it), `releases` (each with its day), `project_urls`. The answer can have megabytes (6 for `ruff`): save it to a file and take these out of it, never print it whole |
| another | its page for the package shows the same (none was tried for this page) |

The web pages of npm and PyPI turn a program away; these answers do not. PyPI calls the key `releases` deprecated
([PyPI](https://docs.pypi.org/api/json/)): should it be gone, `https://pypi.org/simple/<name>/`, asked for with the header
`Accept: application/vnd.pypi.simple.v1+json`, has `versions` and the `upload-time` of each file.

**Little history** is a first release within the last three months, fewer than three releases, or no source that you can open. Nobody has
measured these bounds. A line under Project rules can set others.

- **Nothing odd:** install it, and say what you saw in one line of your reply: `<name> <version>, published by <who>, first release <day>,
  named on <page of the maker>`.
- **The maker's page does not name it, little history, or a git address, a URL or an index that the user did not name:** do not install it. Show the same line, say what it is
  for, and what would do without it: something the project has already, or the standard library. Then wait for a yes. Nobody to ask: leave
  it out and say so.
- **The registry does not know the name:** it was made up or mistyped. Go back to the first question, and try no name that sounds like it.
- **No answer,** because there is no network or the registry refuses: nobody has looked. Say that, and wait for a yes.
- **No question is needed** for a name that stands under Project rules, for a package of your own from a registry that the project's own
  settings name, and for an address that the user gave in the request. The public registry or a mirror of it in those settings is not meant:
  what comes from there is looked up like the rest.

## Registries of your own, forks and addresses

- **A private package must not be found under its name in the public registry.** pip has "no priority in the locations that are searched", and
  calls a private package from `--extra-index-url` "unsafe", because somebody can publish the same name in the public index
  ([pip](https://pip.pypa.io/en/stable/cli/pip_install/)). uv stops at the first index that has the name
  ([uv](https://docs.astral.sh/uv/concepts/indexes/)). In npm a scope, `@your-team/<name>`, points to one registry
  ([npm](https://docs.npmjs.com/cli/v12/using-npm/scope/)).
- **An installer that an address hands out** (a download that goes straight into a shell) is a program that nobody has seen yet. Take the address from the
  maker's own page, save the file, read what it fetches and changes, and only then run the saved file.
- **A fork or a git address is named by its full commit,** never by a branch or a tag. See that the commit stands on a branch of that very
  repository. GitHub asks the same of an action: "verify it is from the action's repository and not a repository fork"
  ([GitHub](https://docs.github.com/en/actions/reference/security/secure-use)).

## A version that cannot move

- **A tool that a CI step runs** comes out of the project's lock file (`uv sync --locked`, `npm ci`), else at one exact version:
  `uvx ruff@0.14.2`, `npx --yes prettier@3.0.0`. Without one, a release of tonight runs in the job of tomorrow.
- **An MCP server that starts from a package** gets one too, `npx -y <package>@<version>` or `uvx <package>@<version>`, also where its own
  page prints `@latest`. That holds this package alone. What it needs itself is asked for as a range, such as `^2.0.0`, and is looked up
  again on each computer and after each clearing of the cache. To hold that as well, make the server a dependency of the project, with
  its lock file, and start it from there: `npx --no -- <command>` after `npm ci`, or `uv run --locked <command>`. Without the two hyphens npx keeps
  the server's own options, such as `--read-only`, for itself and says nothing (npm 10.9.2).
- **An MCP server behind an address** has no version that you can hold: whoever runs it can change it at any time. Say so when you ask for
  the yes.

## A CI job that handles a stranger's files

Whatever builds, tests or installs the files of a pull request runs the code of whoever wrote them. On GitHub a run on `pull_request` for a
fork has by default a token that only reads, and no secret. A run on `pull_request_target`, `workflow_run` or `issue_comment` has the
repository's own token and its secrets, so it must not "check out, build, or run code from an untrusted pull request"
([GitHub](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)). When a job needs the files and also a
right or a secret, make two of it:

1. **A workflow on `pull_request`** reads, builds and tests, with `permissions: {contents: read}` and no secret. What the other one needs, it
   leaves as an artifact: a number, a result, a report.
2. **A workflow on `workflow_run`** has the right or the secret. It checks out nothing of the pull request and starts nothing out of the
   artifact, which a stranger can have written. It unpacks the artifact into a folder of its own below `${{ runner.temp }}`, never over files
   that it starts. It takes one value after the other, checks the form of the whole text and not of each line (a number in bash:
   `[[ $n =~ ^[0-9]+$ ]]`), and passes it on through `env:` or a step's output, never through `$GITHUB_ENV`.

A number that has the right form can still be that of another pull request: go on only when the head commit of that one is
`github.event.workflow_run.head_sha`. And a result in the artifact proves nothing, because the pull request can change the first workflow too:
no merge, label or deploy hangs on it.

A job that needs no file, such as a greeting or a label, checks out nothing of the pull request, and on `pull_request_target` it is one
job. In a public repository GitHub blocks that event by a default policy; the two workflows above do without it. From v7 on `actions/checkout`
refuses a fork's files there as well; an older one takes them. Never switch one of these off to get a job green (`allow-unsafe-pr-checkout: true`): that is the user's decision,
after you have said what it opens.
