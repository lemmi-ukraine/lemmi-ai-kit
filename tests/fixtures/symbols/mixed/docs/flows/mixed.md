# Flow — Place an order and report it (MX)

## Provenance

- **Flow / session:** MX · placing one order across three languages
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/orders/service.py`, `src/web/cart.ts`
- **Authority:** authoritative for placing an order
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| MX-01 | main | a shopper places an order | `service.OrderService.place_order` → `cart.Cart.add` → `Report.render` | PASS | `code: src/orders/service.py places the order the cart in src/web/cart.ts holds` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | MX-01 | _none_ | `code: src/orders/service.py declares one entry point` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `service.OrderService.place_order` | `src/orders/service.py` | MX-01 | `external: the order's caller` | INV-01 |
| `cart.Cart.add` | `src/web/cart.ts` | MX-01 | `service.OrderService.place_order` | — |
| `Report.render` | `src/legacy/Report.java` | MX-01 | `cart.Cart.add` | — |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `service.OrderService` | one order should be placed once | a second call places the order twice |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the order's caller` | `service.OrderService.place_order` | `src/orders/service.py` | MX-01 |
| `service.OrderService.place_order` | `cart.Cart.add` | `src/orders/service.py` | MX-01 |
| `cart.Cart.add` | `Report.render` | `src/web/cart.ts` | MX-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/orders/service.py` | MX-01 | read in full; declares the order service |
| `src/web/cart.ts` | MX-01 | read in full; declares the cart |
| `src/legacy/Report.java` | MX-01 | read in full; declares the report |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0
