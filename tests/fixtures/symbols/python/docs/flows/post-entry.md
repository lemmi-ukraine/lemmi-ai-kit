# Flow — Post a ledger entry (LE)

## Provenance

- **Flow / session:** LE · posting one ledger entry
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/ledger/entries.py`
- **Authority:** authoritative for posting an entry
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| LE-01 | main | a caller posts an entry | `entries.LedgerEntry.post` | PASS | `code: src/ledger/entries.py posts the entry it holds` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | LE-01 | _none_ | `code: src/ledger/entries.py declares one entry point` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `entries.LedgerEntry.post` | `src/ledger/entries.py` | LE-01 | `external: the ledger's caller` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `entries.LedgerEntry` | one entry should be posted once | a second post counts the entry twice |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the ledger's caller` | `entries.LedgerEntry.post` | `src/ledger/entries.py` | LE-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/ledger/entries.py` | LE-01 | read in full; declares the entry and its post method |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0
