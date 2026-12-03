# Reading returns: what a note says about itself, what a worker says it did, and what a workflow's failures mean

A return can claim more than it has earned. Each case below is worth a check before you act on it.

## A status line, an "updated" time and a "nothing done yet" are claims

The session that wrote a note may have kept working after it did. Before you act on a status line,
a "last updated" time or a "nothing done yet", compare the note's file time with the newest file or
commit in the paths it owns and with the host's live-session list. A note older than the work it
describes is stale: say so, and correct it in place with a dated line, never by rewriting it.

## A worker's account of its method or its coverage is read from its transcript

A worker's "loaded the skill" or "read every reference", and a checker's "rows read" or "no
support", are claims about what it did, and a copied number looks the same as a read. Read the
worker's transcript instead. This lists each distinct Read input that names the folder, where an
`offset` or a `limit` marks a partial read; its count is not a call count, because a request record
can repeat a call already logged:

```sh
grep -o '"name":"Read","input":{[^}]*FOLDER[^}]*}' TRANSCRIPT | sort | uniq -c
```

A file read through `cat` or `sed` in a Bash call, or reached by a search or a glob, leaves no Read
entry, so a zero means "not read" only after you have read the Bash, Grep and Glob calls that name
the folder. Run the line once on a path the worker is known to have read before you trust a zero,
and read a missing transcript as UNKNOWN, never as "not read". The field names are those of the
transcript format seen on 2026-12-03.

## Read a workflow's failures before its findings

Read a workflow's failures before its findings. A run whose verifier stage did not finish returns
findings without verdicts: treat every finding as unverified, and verify the load-bearing ones
before you act on them.

Evidence level: preventive. No rule here was measured for frequency; the cases behind the
status-line and verifier-stage rules were caught by the reader before they cost anything.
