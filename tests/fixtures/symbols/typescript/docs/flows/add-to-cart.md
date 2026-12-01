# Flow — Add to a cart (CT)

## Provenance

- **Flow / session:** CT · adding one item to a cart
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/cart.ts`, `src/view.tsx`
- **Authority:** authoritative for adding an item to a cart
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| CT-01 | main | a shopper adds an item | `cart.Cart.add` | PASS | `code: src/cart.ts adds the item the view in src/view.tsx shows` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | CT-01 | _none_ | `code: src/cart.ts declares one entry point` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `cart.Cart.add` | `src/cart.ts` | CT-01 | `external: the cart's caller` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `cart.Cart` | one item should be added once | a second call adds the item twice |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the cart's caller` | `cart.Cart.add` | `src/cart.ts` | CT-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/cart.ts` | CT-01 | read in full; declares the cart and its add method |
| `src/view.tsx` | CT-01 | read in full; declares the view of the cart |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0
