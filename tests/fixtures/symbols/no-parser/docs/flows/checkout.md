# Flow — Check out a cart (CK)

## Provenance

- **Flow / session:** CK · checking out one cart
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/cart.js`
- **Authority:** authoritative for checking out a cart
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| CK-01 | main | a shopper checks out | `cart.Cart.checkout` | PASS | `code: src/cart.js checks the cart out` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | CK-01 | _none_ | `code: src/cart.js declares one entry point` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `cart.Cart.checkout` | `src/cart.js` | CK-01 | `external: the shop's checkout page` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `cart.Cart.checkout` | one cart should be checked out once | a second checkout charges the shopper twice |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the shop's checkout page` | `cart.Cart.checkout` | `src/cart.js` | CK-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/cart.js` | CK-01 | read in full; declares the cart and its checkout method |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0
