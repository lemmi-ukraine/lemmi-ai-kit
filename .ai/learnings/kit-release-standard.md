## Common Pitfalls

### [2026-12-16] Text that names the release it ships in is true for one landing order only, when the version layer is a sibling
- **Context**: kit-release-standard (layer R2): the release standard's criteria said "added in `1.4.0`"; review 1 (M1) found that the version layer (V1), which sets `1.4.0`, branches from `main` beside R2 in the initiative's topology, so nothing forces R2 to merge first. Two plan-critic runs and the build had passed the sentence.
- **Finding**: A sentence in one layer that names a later version, a date or another layer's result is a claim about merge order. Only the topology says whether that order is forced: it is forced when the other layer is this layer's base (an ancestor), never when the two are siblings, however the plan words it.
- **Impact**: Before writing a version number, a landing date or "after X lands" into a layer's text, look up in the topology whether the layer the claim depends on is its base; when it is a sibling, word the text so it holds in either order (name the release by what it holds, and leave the number to the entry the version layer writes), and put the wanted order in the hand-over.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S037
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-16] Two layers that each rule on one file can agree on paper and disagree on a timeline
- **Context**: kit-release-standard (layer R2): R1's changelog text says a `RELEASE` entry sits under its tag's date; R2's standard (RS-3) has the entry land before the tag. Each was planned and reviewed alone; review 1 (M3) found the conflict only by walking the days: a version pull request written days before it merges keeps the day it was written, and a published tag then fixes that date for good. Neither R1's test nor R2's command block reads dates.
- **Finding**: Rules on the same artifact from sibling layers of one initiative were each consistent with the file as it stood and inconsistent with each other once written day, merge day and tag day differ. A reading of each rule against the current file cannot see it.
- **Impact**: When a layer adds a rule about a file another layer of the same initiative also rules on (here `CHANGELOG.md`), read the other layer's text beside it and walk one case where the events fall on different days; settle which rule wins in the later layer's text, and say which part no check reads.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: CHANGELOG.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-16] A section that readers reach by its anchor must link what it calls "the command above"
- **Context**: kit-release-standard (layer R2): RS-4 and the release profile said "the command above" for the `git log` and `git describe` command, which sits in "Versioning and releasing", outside the `#release-standard` section that `release-readiness` is pointed at by `<path>#<heading>`; the nearest block above the profile holds no `git describe`. Review 1 (M2).
- **Finding**: "Above" is resolved by reading position, and a section named to a tool or linked by fragment is read from its own heading, so "above" points at whatever precedes the reader's starting point. A command whose text changes between releases also needs the commit it is read at, or a release check can run today's copy against an old candidate.
- **Impact**: In a section that is a link target or a skill's input, replace "above" or "below" that points outside the section with a link to the heading that holds the thing (the doc-link test then checks that it resolves), and say at which commit it is read when its text can change between releases.
- **Category**: convention
- **Entity**: LAK-S012
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable
