# Which tests to run

**Run the tests of the affected area here and leave the whole suite to CI.** This is the default for a change of any size, in any project;
nobody has to write a line for it. What CI does not run, run once yourself before you call the work done; without CI that is the whole suite.
A rule of the project or of the person that asks for more or for less wins.

This page is about tests only: lint, types and build run as the project's rules say. A whole suite known to end within a minute may simply run.
A suite that Step 6 of `post-task-review` does not let you start without a person stays not run, and the report says so.

## 1. The area

1. **What changed:** every changed file, new and deleted ones too, and the tests you changed or added.
2. **Who uses it:** go on from each user to its own users, until you reach a test or an outer edge: a route, a command, a page, a job, a
   library's public function. Search by name: `git grep -lF --untracked -e "<name>"`. A tool of the project ([section 4](#4-the-command)) does this step for you.
3. **At an edge search by its address:** the route's path, the command, the page's URL, the job's name. A test that comes from outside names no
   function, and a tool that follows imports can miss it. Leave out files that only list the edges, such as the app's start file: through them you reach everything.
4. **The area** is every test you reached, those that `AGENTS.md` names for a changed path, and those that read the whole repository, such as a check that scans every file.

**The area never shrinks silently.** Not sure whether a test belongs to it: take it. Not sure which tests reach a file, no test does, or more
than about 30 files on the way: go one step wider, from the file's tests to its folder or feature, to its package or service, to everything,
until the step holds every test you reached and what the table below asks for. The report names the step, the reason, and each changed file
that no test reaches.

**Only text changed that no program and no test reads, such as a README:** nothing runs, with CI or without, and the report says so.

These changes start wider:

| Changed | Run at least |
|---|---|
| set-up that tests share (`conftest.py`, a fixture, a base class) | every test below it or built on it |
| dependencies, the lock file, build or tool settings (not the project's own version number) | the packages whose dependencies or settings changed; not clear which: everything |
| configuration that is read at run time | the tests of each reader of the changed key; no reader found: its package |
| the database (a migration, a column) | the migration itself, and every test that reaches the table: search for its name and for the model that stands for it |
| generated code, or what it is made from | generate it again, then the tests of whoever uses the result |
| a contract with others (an API description, a message, a shared schema, a library's public function) | the contract tests here. Name each consumer you know; its tests run in its own repository, or the report says that they did not |

In several repositories each one has its own area, its own answer on CI and its own line in the report.

## 2. When

- **Plan:** write down who depends on the change, the tests that reach it, and what runs here and what in CI.
- **While you build:** after each step the nearest tests: the new one, red and then green, and those of the file you are in.
- **Before "done":** the area, once, after the last edit, found again from the real diff. Several patches joined: the area of the joined diff.

## 3. Does CI run the rest?

Look once, when you first need the answer. `AGENTS.md` may hold it already: `Tests in CI: all, by …`. Take that line while no file it names has
changed since its date (`git log --first-parent -1 --format=%cs -- <files>`; the command prints a day only, so a change on that very day counts
as changed, and you look again), for the paths and branches it speaks of; for any other change the answer is `none`. A line that names no file
counts only when a person told it. No line that counts: search.

```bash
git ls-files ':/.github/workflows' ':/.gitlab*' ':/*azure-pipelines*' ':/.circleci' ':/*Jenkinsfile*' ':/*bitbucket-pipelines*' ':/.buildkite' ':/.travis.yml' ':/.teamcity' ':/*buildspec*' ':/*cloudbuild*' ':/.woodpecker*' ':/.drone.yml'
```

Follow each step down to the test command, through scripts and templates. A check's name and its green colour prove nothing. Judge the change in
hand. Whoever changes these files corrects the line in the same change.

| Answer | It means | Before "done" |
|---|---|---|
| `all` | before this change is in the branch it goes to, a step runs everything the project's test command runs, **and the check turns red when a test fails**. Also when CI itself picks the tests by what a change affects (`nx affected`), and for a request that stands on another one and is tested later | the area |
| `part` | it runs some of the tests only | the area, and once everything that CI leaves out; you cannot tell what that is: the whole suite |
| `none` | no step does that for this change: CI only builds, starts for other paths or branches, after the merge or by hand, or lets tests fail (`continue-on-error`, `allow_failure`); or you cannot find or read it: ask the person once | the whole suite, once |

**A check that a merge waits for has no filter on paths at its trigger:** where the filter does not fit it never reports, and the merge stays
blocked ([GitHub](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks), read 2027-01-01).
It always starts, compares the change with its paths first, and ends green with a line that says so when there is nothing to do.

## 4. The command

Use what the project has and install nothing for this. Keep the prefix and the options of its own test command (`npx`, `uv run`, a config file).
`<main>` is the branch your change goes to, such as `origin/main`.

| Tests run with | The area | Good to know |
|---|---|---|
| Jest | `jest --findRelatedTests <changed files>` | follows imports, but no path that is put together at run time; `--listTests` shows the choice |
| Vitest | `vitest related <changed files> --run` | the same |
| Nx, Turborepo, pnpm | `nx affected -t test --base=<main>`; `turbo run test --filter="...[<main>]"`; `pnpm --filter "...[<main>]" test` | whole packages, with those that depend on them. A changed lock file makes Nx take every package: `nx run-many -t test -p <packages>` names yours. pnpm sees a new file only after `git add -N <file>` |
| pytest | `pytest <test files>`; where it is installed `pytest --testmon` | the first run of testmon runs everything |
| .NET | `dotnet test <test project>` for each one that references the changed project, directly or through others | narrower: `--filter "FullyQualifiedName~<class>"` |
| Go | `go test <packages>`; `go list -test -f '{{if .ForTest}}{{.ForTest}} {{.Deps}}{{end}}' ./...` starts each line with a package to test and then names what it uses | `go test ./...` skips what its cache holds |
| Gradle, Maven | `./gradlew :<module>:test` for the module and each one that depends on it; `mvn -pl <module> -amd test` adds those itself | narrower: `--tests <class>`, `-Dtest=<class>` |
| Cargo | `cargo test -p <package>` for the package and those that `cargo tree --workspace -i <package>` shows | |

**A run that chose no test proves nothing,** and some tools call it a success (`vitest related`, `pnpm --filter`, `dotnet test --filter`, `go test -run`). Read how many tests ran.

## 5. The report

One line for each repository, with what really ran:

- `Tests here: the affected area, <n> tests in <a> of <b> test files, 0 failed. The rest has NOT run yet: <check> runs it in CI <when>. Look at it before you merge.`
- `Tests here: the whole suite, <n> tests, 0 failed. I found no CI that runs these tests.`

CI runs a part: the first line, with "the affected area and what CI leaves out". Add `Widened to <step>: <reason>.` and
`Not run: <tests> (<reason>).` where they apply. Never write "all tests pass" for a part. When you had to look at CI yourself, give the line for
`AGENTS.md`; write it there only on a yes. "Ready to merge" needs that check green, and its log must show that tests ran: a skipped job is green too.

## 6. After the push

Look at the check once, before you report (`gh pr checks`, `glab ci status`), never in a loop. It still runs, or you do not push: the report hands
it to the person, and whoever takes the task up later looks at it first. It is red:

1. Read the failed test and its message. It broke before any test began (a runner, the network)? Start it again once, and report both runs.
2. The same test is red on the main branch without your change? Say so, and repair it only when asked.
3. Else it is yours, and the work is not done. Find the way from your change to the test, repair it, and run the area again with this test in it.
4. The area had left it out? Save a lesson: the test, the changed file, and the link between them that your search did not see. And offer one line
   for the project's rules: `A change in <path> also runs <test>.` Section 1 reads it.
