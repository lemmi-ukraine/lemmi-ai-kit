## Common Pitfalls

### [2026-12-16] A script whose exit 1 means a finding must catch every exception and flush before it returns, or a crash and a closed pipe read as the finding
- **Context**: worker-stall-watcher, a script a Monitor waits on, with exit 0 for nothing, 1 for a stalled worker and 2 for "could not measure".
- **Finding**: Python exits 1 on an uncaught exception, which the waiter would read as a stall, and 120 when the flush at exit meets a closed pipe, whatever code the script returned. A catch-all around the run did not help with the second, and with unbuffered output its own message raised again and gave 1. Two blind reviewers found it by piping the report to a command that reads nothing.
- **Impact**: Give "could not measure" its own code, catch every exception in `main`, flush standard output inside that guard, and after a failed write leave with `os._exit`. Prove it with a register the parser cannot decode and with a pipe whose reader is gone, with and without `PYTHONUNBUFFERED`.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: script-comment
- **Enforce-via**: test
- **Verify-at**: plugins/orchestration/skills/orchestrate/scripts/watch_workers.py (main)
- **Scope**: durable

### [2026-12-16] A guide for a tool passed every gate while following it exactly would have stopped workers that had finished
- **Context**: worker-stall-watcher, four bullets that tell a coordinating agent how to use the new script; the script's arithmetic was right and its 68 tests were green.
- **Finding**: A reader asked to act from the guide alone, through the whole life of a worker, found what no test could: nothing said to take a returned worker out of the register, so it would read STALLED later and be stopped and resumed; nothing updated the register after a relaunch; two workers in one folder hid each other's death; and after the machine slept every worker read STALLED. Three of these were gaps in the text and one in the script's input rules.
- **Impact**: When a change ships a tool with instructions for an agent, brief one reviewer to act from the instructions alone at each stage: before, while running, when one ends, when one is replaced, after a pause, and when two share something. Review the script and its guide as one product.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fresh-context-review.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] A race between a listing and a stat can be tested without threads, sleeps or mocks
- **Context**: worker-stall-watcher, the case "a file vanishes after the folder was listed and before its time is read".
- **Finding**: A driver run as `python -c` installs `sys.addaudithook`, which sees each `os.scandir` with its path, and `sys.setprofile`, which sees each call of `DirEntry.stat` with its entry. It moves the file away at that moment and then runs the unchanged script with `runpy`. The test also asserts that the file did move, so a hook that stops firing turns the test red instead of letting it pass. It ran on Python 3.11, 3.12 and 3.13.
- **Impact**: Use an audit hook or a profile hook in a driver process to act at one exact moment of a script under test, and assert that the hook fired. Keep it for a window a real run hits too rarely: here 2 of 60 runs under heavy churn.
- **Category**: pattern
- **Entity**: LAK-S028
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: tests/test_watch_workers.py
- **Scope**: durable
