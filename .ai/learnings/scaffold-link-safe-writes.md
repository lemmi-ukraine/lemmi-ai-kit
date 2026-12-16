## Common Pitfalls

### [2026-12-16] `workspace.guard` compares spellings, so on a disk that ignores letter case it turns away a path inside the project that a link spells in other letters
- **Context**: scaffold-link-safe-writes (layer A1 of kit-safety-and-host-hardening), fix round 1, review 1's F4b: `.ai` linked by an absolute path that spelled the project folder in other letter case made the scaffold skip 17 files inside the project as `outside the project`
- **Finding**: `workspace.guard(root, path).path` is None when the resolved path's spelling does not start with the root's spelling, even when the disk says it is the same folder (macOS and Windows disks ignore letter case by default). The scaffold now asks the disk as well: `_inside` walks the resolved path's parent folders and compares each with the root by `os.path.samestat`. `accepted_findings.py`, `brief_check.py` and `cite_check.py` read `guard(...).path` the same way and were not measured for this layout; for them it is a false refusal, never a write outside
- **Impact**: when a containment check must accept every inside path, pair `guard` with a disk comparison (`os.path.samestat` on the parent folders), not a spelling one; a test of it skips on a case-sensitive disk (Linux CI), so only a Mac or Windows run of the suite proves it: never cite CI for it
- **Category**: pitfall
- **Entity**: LAK-C001, cc:Bash
- **Home**: comment:plugins/core/src/lemmi_ai_kit/workspace.py:guard
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/scaffold.py `_inside`
- **Scope**: durable

### [2026-12-16] A shipped module that cites a plan id (`D-01`, `TC-07`) fails `test_spec_check`, a test a targeted run of the changed module's own tests does not include
- **Context**: scaffold-link-safe-writes (layer A1), the first frozen-tree gates on 0cfe2839: `tests/test_spec_check.py::test_no_shipped_module_cites_an_id_of_the_plan_it_was_built_from` failed on a `(D-01)` in `scaffold.py`'s docstring after every targeted run had passed
- **Finding**: the test reads every module under `plugins/`, so it reads any docstring or comment you change, though nothing in its name ties it to the module. Missing it cost one full pytest run (9 min 14 s, `1 failed, 7023 passed, 50 skipped`) and two commits, the fix and a second Core restamp, because publish-check blocks a payload changed after its stamp. Test files may cite ids, written `<slug>#TC-nn`
- **Impact**: add `tests/test_spec_check.py` to the targeted run whenever a docstring or comment of a module under `plugins/` changes, and write no plan id in shipped code
- **Category**: pitfall
- **Entity**: LAK-C008, LAK-C005
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_spec_check.py `test_no_shipped_module_cites_an_id_of_the_plan_it_was_built_from`
- **Scope**: durable

## External Service Quirks

### [2026-12-16] `ELOOP` means a link that loops or a chain of links deeper than the system's limit, and a self-looping parent folder can raise it from `os.lstat`
- **Context**: scaffold-link-safe-writes (layer A1), fix round 1 (CH-07) and review 2's M2: `.ai/templates` linked to itself crashed the scaffold with `ELOOP` from `os.lstat` on Python 3.13 before the fix; after it, a chain of 41 links with no loop (macOS stops at 32) was reported as `is under a link that loops` for 17 files, re-measured at 828bff08 on 2026-12-16
- **Finding**: the errno does not tell a loop from a chain that is merely too deep, and how `Path.resolve` fails on a loop has changed between Python versions; `os.stat` on the parent folder gives one answer to test
- **Impact**: check a parent folder with `os.stat` and read `ELOOP` explicitly rather than relying on how `resolve` fails, and word what the user sees as "a link that loops or chains too deep" unless the code tells the two apart
- **Category**: external-api
- **Entity**: LAK-C001
- **Home**: comment:plugins/core/src/lemmi_ai_kit/scaffold.py:_link_reason
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/scaffold.py `_link_reason`
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] A write through a temporary file and `os.replace` keeps only what the code copies back from the old file
- **Context**: scaffold-link-safe-writes (layer A1), the atomic write of D-05 in `scaffold.py` `_write`; the same pattern is planned for the usage writers (initiative kit-safety-and-host-hardening, S01 step 6, deferred)
- **Finding**: the replace makes a new file: the scaffold copies the permission bits back (`os.chmod` from the old file's mode) and keeps the base's refusal of a read-only file (`os.access` before writing); the owner, ACLs, extended attributes and a hard-link pairing of the old file are not kept, and a folder that refuses new files now stops a write an in-place write made. A Ctrl-C needs `except BaseException` for the clean-up, because the temporary name holds the process id and no later run removes it
- **Impact**: in a spec that moves a writer to temporary file plus replace, decide each of those properties (mode, read-only refusal, owner, ACLs, extended attributes, hard links, a folder that refuses new files, a Ctrl-C) and test the ones kept
- **Category**: pattern
- **Entity**: LAK-C001
- **Home**: comment:plugins/core/src/lemmi_ai_kit/scaffold.py:_write
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/scaffold.py `_write`
- **Scope**: durable
