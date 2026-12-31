## What this changes

<!-- One or two sentences. If it adds or changes a skill, name it. -->

## Why

<!-- Link the issue if there is one. If there isn't, say what prompted this. -->

---

## Checklist

Run `uv run ruff check . && uv run ruff format --check . && uv run basedpyright && uv run pytest`
before ticking these. CI runs those on every PR regardless of base branch, plus the
skill audit, the publish check, the ledger lint and the tests on the newest Python — see
`.github/workflows/ci.yaml` for the current list rather than a count written here,
which would go stale.

- [ ] The checks above pass locally
- [ ] The closing lines are pasted here as printed, and the reader's or reviewer's verdict with them, when one was owed; for a tiny change its one line `Tiny: …`
- [ ] No absolute paths — no `/Users/…`, `/home/…`, or drive-letter paths in **any** file you touched, not only under `plugins/core/src/lemmi_ai_kit/assets/`
- [ ] No reference to a private source project or to dated history that does not ship
- [ ] If this changes files under `plugins/<pack>/`: both host manifests of each such pack carry one new version, or the publish check blocks
- [ ] Each new `CHANGELOG.md` entry has exactly one `- **Adopter action:**` line (`none` is valid)
- [ ] If this changes how the kit starts Python: the `Interpreter trap test` step's log was read on Windows and macOS ([the portability report](https://github.com/lemmi-ukraine/lemmi-ai-kit/blob/main/docs/working-on-the-kit.md#the-portability-report))

**If this adds or renames a skill:**

- [ ] `SKILL.md` opens with YAML frontmatter whose `name:` matches the directory exactly
- [ ] Frontmatter has a `description:`
- [ ] Registered in `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` with `name`, `id`, `aliases`, `profile`, `phase` (a workflow also `runs`), `invocation`, `summary`
- [ ] `profile` is a value that exists in `PROFILES` in `plugins/core/src/lemmi_ai_kit/manifest.py`
- [ ] Every `references/…` link in the `SKILL.md` points at a file that ships
- [ ] No hand-written skill count added anywhere — counts come from the manifest

**If this changes what an adopter receives** (`assets/templates/**`, `kit-setup`):

- [ ] Scaffolded into a throwaway directory and the output inspected, not just read from the template

**If this adds or edits prose under `plugins/`** — read the diff, do not skim it. This
text is not documentation: an agent loads it and acts on it, in someone else's
repository, with that person's files in reach. `tests/test_content_safety.py` rejects
the shapes that are never legitimate, but it cannot tell whether a plausible-sounding
instruction is honest. That part is the reviewer's, and it is the reason a
one-line-looking diff in a `references/` file deserves the same attention as code.

- [ ] Every added instruction is something you would be content for an agent to do unsupervised in your own repository
- [ ] Nothing tells the agent to read a file outside the working repository, or to send anything anywhere
- [ ] Nothing weakens an existing check, allowlists a pattern, or widens an exemption without saying why in the diff
- [ ] Long `references/` additions were read in full, not judged by their heading

## Anything a reviewer should know

<!-- Tradeoffs you made, alternatives you rejected, parts you are unsure about.
     "I wasn't sure about X" is genuinely useful and will not count against the PR. -->

---

<sub>By opening this PR you agree your contribution is licensed under the
[MIT License](https://github.com/lemmi-ukraine/lemmi-ai-kit/blob/main/LICENSE) — inbound equals outbound. No CLA, no sign-off
trailer.</sub>
