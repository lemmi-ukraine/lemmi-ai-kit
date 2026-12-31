# The facts set-up writes about a project

The steps named here are those of [kit-setup](../SKILL.md).

## The test command and CI

In the `commands` block, give the test command a line of its own, `Test command: <command>`,
with the command exactly as Step 1 found it. A `package.json` test script, written `npm test`
(or the lockfile's manager), or a Makefile `test` target, written `make test`, counts as found
only under Step 1's rule: it succeeded here, or CI runs it verbatim. `service-index` reads that line to fill a workspace's team map. Where Step 1 established no test command, write no such line: the map then takes the next source in [references/workspace-mode.md](workspace-mode.md).
Below it write whether CI runs these tests, judged as [does CI run the rest?](../../post-task-review/references/tests-by-area.md#3-does-ci-run-the-rest) says, in one of these forms. `<files>` are the CI file and each script or template that decides which tests run; where CI starts only for some paths or branches, name them after the files and end the line with `For any other change run the whole suite once here.` No file found, or one you cannot read: ask the user once whether a CI runs all tests before a merge, and write `, told by <role>` or `, no file found` in place of ` in <files>`. A refresh keeps the date while the answer and the files are the same:
`Tests in CI: all, by <check> in <files> (looked <YYYY-MM-DD>). Here run only the tests a change can reach.` or `Tests in CI: part, <what runs> by <check> in <files> (looked <YYYY-MM-DD>). Run the rest once here before a change is done, unless only text changed that nothing reads.` or `Tests in CI: none in <files> (looked <YYYY-MM-DD>). Run the whole suite once here before a change is done, unless only text changed that nothing reads.`

## The browser that agents steer

With it an agent looks at a running page instead of guessing from the code. One line in the `conventions` block:
`Browser for agents: <tool>, <in the container <image or command> | started beside the session>, with a fresh profile; opens only <local or development address>.`

Draft it from the project's list of tool servers (`.mcp.json`, for Codex `.codex/config.toml`), its scripts and its
rules. Two of them disagree, such as a tool server that starts a browser beside the session and a rule that keeps
browsers in containers: quote both and ask which one holds. The line names the tool and the place, never the tool's
options, which change faster. None found: write no line, and say so in Step 6's report.

The fresh profile holds no stored login. A tool that attaches to the person's own browser acts in every account they
are signed in to there: say so when you ask, and when they want it all the same, write `the person's own browser, only
on their yes for that session` in place of the fresh profile.
