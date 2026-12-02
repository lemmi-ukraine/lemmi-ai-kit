# AGENTS.md

Rules of the orders repository: a Python service that takes orders and publishes OrderPlaced.

- Run the tests with `uv run pytest`.
- Source code lives under `src/orders/`, flow documents under `docs/flows/`.
- The consumer-driven contract tests other services write for orders' events live under
  `tests/contracts/`.
