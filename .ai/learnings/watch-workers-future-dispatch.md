## Common Pitfalls

### [2026-12-23] A clock value in a `parametrize` list is fixed at collection, so a long suite reaches the case after the value has expired
- **Context**: watch-workers-future-dispatch, the case `future-dispatch` of `test_tc07_an_invalid_register_reads_nothing_and_names_the_key`, which failed in full runs of more than an hour and passed alone
- **Finding**: `_iso(-3600)` stood in the module-level list the cases come from, so "an hour ahead" was counted from the import of the module. A run that reached the case more than an hour later gave the script a past time, which it rightly accepted. No wait is needed to see it: a pytest plugin that sets `time.time` 3,700 seconds back during `pytest_collection` only, and puts it back before the tests run, failed the old case in seconds and passes the new one
- **Impact**: In a parametrized case, pass a function that reads the clock when the test calls it, never the time itself. A module-level time is safe only where the code under test accepts it however late the test runs. To check a suspected case, collect it with the clock set back instead of waiting out a long run
- **Category**: pitfall
- **Entity**: none
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_watch_workers.py `_dispatched_in_an_hour`
- **Scope**: durable
