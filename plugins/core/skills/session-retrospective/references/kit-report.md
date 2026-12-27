# The kit-facing report

Phase 6 writes this file beside the report, in a project that consumes the kit, when at least one
finding is owned by an installed kit plugin, alone or with the project: its fix lands in a kit
skill, script, template or hook. The file travels to the kit's maintainers apart from the report,
once a person sends it, so it holds those findings and nothing else.

- **Copy each finding whole from its full record,** never from a digest or a per-owner split cut to
  a length: the first such report, from a consumer project, rebuilt all 20 of its statements
  because its split had cut them at 300 to 900 characters.
- **Ids are stable:** `KR-01`, `KR-02` and on, in the order written; a revision keeps every id and
  never renumbers, because the kit's learnings cite them. Every kit report starts at `KR-01`, so
  outside its own file cite an item with its report's date (`<date> KR-07`).
- **The build is the one the sessions ran,** named by the transcripts' plugin cache path (Phase 5,
  item 2), not the one installed today.
- **Name no project, person, machine or session id;** write "the consuming project". Gate the file
  with the extractor's `--check-file`, as Phase 6 gates the report.

````markdown
# Kit report: {window} ({N} sessions)

## KR-01 {the defect in one line}
- **Owner:** kit | shared; **Plugin / skill:** {plugin} / {skill}
- **Kit file:** {path inside the plugin}, heading '{heading}', build {build}
- **Evidence:** {counts, sessions, and the check that produced them}
- **Proposed change:** {the exact text or behaviour}
- **Measure:** {what to count in the next window, with this window's value}
- **Priority:** high | medium | low
- **Learning candidate:** {one sentence the kit can put in its learnings buffer}

## Machine-readable
```json
[{"id": "KR-01", "owner": "kit", "plugin": "", "skill": "", "file": "", "heading": "", "build": "",
  "problem": "", "change": "", "measure": "", "priority": "", "learning": ""}]
```
````
