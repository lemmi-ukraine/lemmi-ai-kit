# Lemmi AI Kit Operations

For questions about what already runs.

| Skill | What it gives you |
|---|---|
| `analyze-logs` | the cause of a fault, from a log file or a pasted extract, with a task for the repair |
| `flow-mapping` | a page that shows how one flow goes through the code, checked against the code |
| `metric-validity-check` | whether a number, a score or a judge says anything about what users felt |

`analyze-logs` reads a live system only after a yes, or where a rule of your project allows it. Without one it writes
the queries into a file that a person runs.

## Flow mapping

Invoke `lemmi-ai-kit-operations:flow-mapping` to document scenarios, callers, invariants
and cross-flow dependencies. The `flow-mapping` skill includes
its schema, validation tools for Python, C#, Go and TypeScript code and synthetic
self-check fixtures. Pass the consumer project root and code directory; project
documents and overrides stay in the project.

Python is read with the standard library and downloads nothing. C#, Go and TypeScript
are read by tree-sitter parsers in a helper script that `uv` runs, so the first flow
check over code in one of them needs the network: `uv`
fetches four packages from PyPI, pinned in a lock file beside the script and checked
against its SHA-256 digests (about 9 MB in uv's cache), and downloads a CPython 3.11
to 3.14 when none is installed. Later runs reuse uv's cache, offline too. `uv` keeps
one script environment per installed copy of the plugin, and `uv cache prune` removes
the old ones. A first run without the network, a missing `uv` or a lock that no
longer matches its script leaves C#, Go and TypeScript unread, as does a language no
parser reads: a symbol that depends on unread code is reported NOT CHECKED with
exit 2, never as a pass, and so is a diagram word that resolves nowhere while any
code is unread. `--languages python` makes the flow validator, the register
validator and the projection generator read Python only, as they did before the other
parsers. `uv` is looked for in the absolute folders on the PATH only, never in the
current folder or a relative PATH entry, so a `uv` in the analysed repository is not
found through either.

Python gets symbol and comment-token checks. C#, Go and TypeScript get symbol checks, read by
parsers that `uv` fetches on the first run. A structural pass does not prove runtime claims.
Optional comment cleanup and parallel work require Orchestration.

## What it needs

Requires core 1.5.0 or newer. Claude Code installs it with this pack. On Codex, install and enable
`lemmi-ai-kit-core@lemmi` before `lemmi-ai-kit-operations@lemmi`. `metric-validity-check` and the self-check of
`flow-mapping` run one of core's scripts: set `KIT_CORE_PLUGIN_ROOT` to core's installed folder: in Claude Code the `installPath` of the enabled `lemmi-ai-kit-core@lemmi` in
`claude plugin list --json`, from the entry without `projectPath`, else from this project's; in Codex the path of
core's `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end. Write that folder
into each command.
