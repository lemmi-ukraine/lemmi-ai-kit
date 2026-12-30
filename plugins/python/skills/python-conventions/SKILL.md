---
name: python-conventions
user-invocable: false
metadata:
  type: reference
description: |
  Enforce Python coding conventions for a Python backend. Covers one-class-per-file,
  no local imports, no magic strings, no anonymous types, cognitive complexity limits,
  typed models over dicts, constants extraction, feature-scoped dependencies, and
  comment discipline (what code carries vs what belongs in a doc).

  Use when: writing Python backend code, adding services/models/routes, reviewing
  Python code quality, or troubleshooting convention violations in PR reviews.
---

# Python Convention Examples — Python Backend

**Code examples** for the conventions that AGENTS.md § Conventions defines; the rules themselves stand there.

## When This Skill Activates

- Writing or editing any Python file under `backend/`, a new class, enum, model, service or route too
- Reviewing code for convention compliance

**Read [references/coding-patterns.md](references/coding-patterns.md) too, before you write or review one of
these:** a migration (on a table in use: `lock_timeout` first), an optional database read, work nobody awaits, a
socket, a timeout or health check, a route or its schema, a provider's error, a value tested against an enum.

## File Organization Examples

```python
# GOOD: backend/app/features/jobs/enums/job_status.py — one class per file
from enum import StrEnum


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"

# GOOD: backend/app/features/jobs/entities/job.py
class Job(Base):
    ...

# BAD: backend/app/features/jobs/enums.py (multiple enums in one file)
class JobStatus(StrEnum): ...
class JobType(StrEnum): ...
```

```python
# GOOD: backend/app/schemas/order_patch_accepted_response.py
class OrderPatchAcceptedResponse(BaseModel):
    job_id: str
    status: str

# BAD: Stuffed into backend/app/schemas/order.py alongside other schemas
```

When creating a new entity, enum, or model:
1. Create a dedicated file named after the class (`snake_case`)
2. Place it in the correct subdirectory (`entities/`, `enums/`, `models/`)
3. Re-export from the package `__init__.py`

## Import Examples

```python
# GOOD: module-scope, absolute, from package API
from app.features.orders.storage.entities import Order
from app.features.billing.services import BillingService
from app.core.config import settings
from app.features.billing.storage.enums import InvoiceCategory

# BAD: local import
class OrderPatchJob:
    def execute(self):
        from app.features.orders.storage.entities import Order  # NO

# BAD: relative import
from ..services import BillingService

# BAD: deep file path
from app.features.billing.storage.enums.invoice_category import InvoiceCategory
```

### No `TYPE_CHECKING` import guards

Do **not** reach for `if TYPE_CHECKING:` to silence an import cycle. Each guard
is a smell that two modules are coupled the wrong way — usually feature-layer
logic holding a concrete back-reference to its owner. Resolve the cycle
structurally instead: define a narrow `Protocol` the consumer depends on (the
owner satisfies it by duck-typing), move the shared type to a neutral module, or
invert the dependency.

```python
# BAD: a deferred import guard to dodge a cycle (tool ↔ session)
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.features.realtime_chat.services.chat_session import (
        ChatSession,
    )

class EndChatTool:
    def __init__(self, session: "ChatSession") -> None:  # NO
        self._session = session

# GOOD: depend on a Protocol that captures only what is needed.
# session_end_host.py imports neither side concretely; the session satisfies it.
from app.features.realtime_chat.services.session_end_host import SessionEndHost

class SessionEndCoordinator:
    def __init__(self, host: SessionEndHost) -> None:  # no cycle, no TYPE_CHECKING
        self._host = host
```

Mirror the owner's method signatures exactly in the `Protocol` so basedpyright
strict accepts the structural match (e.g. an `end_session(final_status=None,
reason=None)` host method needs the same defaults on the protocol stub). The one
narrow exception — a package `__init__` that defers heavy re-exports purely for
import-time/perf reasons — must carry a comment explaining why, not a silent
guard.

### Import-cycle hygiene in core packages

- Lint and basedpyright never catch order-sensitive import cycles — only `import app.main` does.
  After touching imports in core packages with deep adapter chains (e.g. `core/ai/**` or
  `core/realtime/**`), run at least one test that imports `app.main`.
- Keep a package `__init__` re-export to the LOWEST layer (DTOs/value objects). Do NOT
  eager-re-export an adapter/service that imports a sibling the DTO consumers also import — it
  drags the whole chain in and creates a cycle. Import that adapter directly from its submodule at
  the one wiring site. When a leaf must reference a heavy core dep, prefer a function-local (lazy)
  import with `# noqa: PLC0415` + a comment over restructuring `__init__`.

## Type Safety Examples

### Typed Models Over Dicts

```python
# GOOD
class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    progress: dict | None

def get_job_status(self, job_id: str) -> JobStatusResponse:
    return JobStatusResponse(job_id=job_id, status=status, progress=progress)

# BAD
def get_job_status(self, job_id: str) -> dict:
    return {"job_id": job_id, "status": status, "progress": progress}
```

### Constants Over Magic Strings

```python
# GOOD: constants at module level or in constants file
STAGE_PARSE_SOURCE = "parse_source"
STAGE_RESOLVE_RECORD = "resolve_record"
DETAIL_FETCHING = "fetching"

progress.update(stage=STAGE_PARSE_SOURCE, detail=DETAIL_FETCHING)

# BAD: inline string literals
progress.update(stage="parse_source", detail="fetching")
```

Where to put constants:
- Feature-scoped: `features/{feature}/constants.py`
- Core-scoped: `core/{module}/constants/{name}.py` (e.g. `core/jobs/constants/timing.py`)
- Module-level in the consuming file is acceptable for single-consumer constants
- Before adding a module-level constant to an existing module, run `grep -n '^<NAME>' <file>`: Python
  rebinds a name silently, so the new constant can replace an older one that another check still
  reads. A probe of the new check shows that it can see; only the suite shows that nothing else broke.

## basedpyright Compliance Patterns

### ORM Entity Assertions in Tests

```python
# GOOD: cast to Any for ORM entity attribute comparisons
from typing import cast, Any

entity = await repo.get_by_id(some_id)
entity_any = cast(Any, entity)
assert entity_any.status == "active"
assert entity_any.name == "expected"

# BAD: direct attribute access triggers basedpyright ColumnElement errors
assert entity.status == "active"  # reportOperatorIssue
```

### Missing-Field Validation Tests

```python
# GOOD: use model_validate with dict for missing-field tests
with pytest.raises(ValidationError):
    MyModel.model_validate({"field_a": "value"})  # field_b missing

# BAD: incomplete constructor call (basedpyright flags missing args)
with pytest.raises(ValidationError):
    MyModel(field_a="value")  # type error: missing field_b
```

### Aliased Pydantic Model Construction

```python
# Model with Field(alias=...) + populate_by_name (another service's camelCase contract):
class PlanLimit(BaseModel):
    limit_type: int = Field(alias="limitType")
    model_config = {"populate_by_name": True}

# GOOD: construct with the ALIAS kwargs — basedpyright synthesizes __init__
# from aliases, not field names
PlanLimit(limitType=11)

# BAD: valid at runtime (populate_by_name), but basedpyright reports an unknown argument
PlanLimit(limit_type=11)
```

### Partial DI Test Doubles — Double-Cast

```python
# House idiom: a minimal fake that implements only part of the target's surface
validator = cast(ResponseValidator, cast(object, fake_validator))
```

Both hops are always-valid casts, so the idiom needs no `# type: ignore` and stays clean
under any diagnostic config — basedpyright's `reportInvalidCast` is off under `strict`
but active in `recommended`/`all`, so an idiom that needs no cast suppression survives a
tightened config unchanged.

### `asyncio.gather(return_exceptions=True)` Result Partitioning

```python
results = await asyncio.gather(*tasks, return_exceptions=True)  # list[T | BaseException]
for result in results:
    if isinstance(result, AnalysisResult):  # narrow on the success type
        successful.append(result)
    elif isinstance(result, Exception):       # narrow failures on Exception
        log_exception(self.logger, result, ...)
```

Partition positively — once on the success type, once on `Exception`: the positive checks
type both branches, and the failure payload is always an `Exception` in practice because
BaseException-only exceptions (KeyboardInterrupt, CancelledError) propagate out of `gather`
rather than being captured.

### Optional Dev-Only Imports

```python
# GOOD: importlib for optional packages
import importlib

try:
    tasks_module = importlib.import_module("tasks")
except ModuleNotFoundError:
    tasks_module = None

# BAD: direct import (basedpyright flags even inside try/except)
try:
    from tasks import ns  # basedpyright still resolves this
except ImportError:
    ns = None
```

Dev-only LIBRARIES belong in `[dependency-groups].dev`, not `[project.dependencies]` — prod
`uv sync --locked` then drops them (dev and test environments keep them). Any code path
importing a prod-absent dep must degrade gracefully (`try/except ImportError` → 404, not a 500).
Run `uv lock` after moving a dep between groups.

### Consolidated Typing & Extraction Gotchas (2026-07-16 drain)

- **Pydantic `Field()` defaults must use the keyword**: `x: bool = Field(default=False, …)`, never
  positional `Field(False, …)`/`Field(None, …)` — basedpyright's Pydantic integration treats a
  positional first arg as not-a-default, so every construction site errors "argument missing" even
  though runtime accepts omission. When a "field is required" error hits a field that visibly has a
  default, check for the positional form before touching call sites.
- **A whole-tree type check can be structurally red in a local environment** whose venv lacks
  native or observability deps that the container image has. Where that is true, the meaningful
  local gate is the SCOPED run over touched files, compared to a recorded scoped baseline; when
  recording a baseline, state its scope.
- **Type-checker probes go under the configured `include` roots** (`backend/`, `tests/`) — pyright-family
  checkers skip dot-dirs (`.ai/tmp/` probes silently analyze NOTHING and report 0/0/0). Put one
  `reveal_type()` in every probe: zero information notes = the checker never ran, not "no findings".
- **Changing a return type? Sweep EVERY `return`** including bare `return` inside mid-function
  `try/except` — a bare return means `return None` and only the type checker reliably catches it.
- **Extracting state/helpers across a class/module boundary makes private names a contract** — drop the
  leading underscore in the same pass (definition + all readers/writers). Type extension-point Protocol
  methods as `def …(…) -> Awaitable[X]` (not `async def`) so decorated/wrapped implementations satisfy
  them structurally.
- **Extracting a method that participates in a recursion/retry cycle: map where the cycle TERMINATES
  first** — a decorator (`@handle_errors()`, retry wrappers) on the re-entrant call is often the
  load-bearing bound; calling the extracted undecorated inner method turns a bounded loop infinite.
  Preserve the exact re-entry path, not just the body.
- **Never key a lifecycle hook on `isinstance(x, ConcreteType)`** — a later wrapper/composite changes
  the runtime type and the hook silently never fires. Put the lifecycle method on the shared Protocol
  (or forward it through the wrapper) and broaden the hook.
- **A Protocol's behavioral contract ("never raises", idempotent) is unenforced** — nothing fails when
  one implementation violates it. Review all implementations side by side (scrutinize the newest and
  the production default) and add a conformance test parametrized over every implementation.
- **A boolean env-var parse must agree with the field's declared default**: default-False opt-in →
  `value in ("1","true","yes","on")`; default-True → `not in ("0","false","no")`. Copying the
  wrong-polarity parse silently enables a kill switch on garbage/empty input; add a regression test
  feeding `{"", typo, true, false}`.

### Thin Typed Wrappers Expose Explicit Methods

A wrapper that forwards everything via `__getattr__` returning `Any` erases method signatures for
static analysis — downstream `get_session`/`send_message`/`connect` become `Unknown` and strict
basedpyright errors spread far beyond the wrapper. Declare explicit pass-through methods for the
APIs the feature actually uses; keep `__getattr__` only as a fallback, never as the primary typed
surface. If such a wrapper must satisfy a `Protocol` at a boundary before its explicit methods
exist, a single `cast(ProtocolName, wrapper)` at the one wiring site is the accepted stopgap —
never a cast per call site, and never a reason to skip the explicit methods.

## Method Design Examples

### Cognitive Complexity — Split by Stage

```python
# GOOD: split into stages
class OrderPatchJob:
    async def execute(self):
        source = await self._parse_source()
        record = await self._resolve_record(source)
        await self._patch_order(record)

    async def _parse_source(self) -> SourceData: ...
    async def _resolve_record(self, source: SourceData) -> RecordData: ...
    async def _patch_order(self, record: RecordData) -> None: ...

# BAD: one long method with all stages inline
class OrderPatchJob:
    async def execute(self):
        # 80 lines of source parsing...
        # 60 lines of record resolving...
        # 40 lines of order patching...
```

## Comments — Edit-Time Invariants Only

A comment earns its place by telling whoever edits **this line** what they need in order not to break
it; everything else has a better home. The four things that clear that bar, the security-prose KEEP
default, why a comment the code contradicts is corrected rather than trimmed, and the symbol-not-line
citation rule: [references/comment-discipline.md](references/comment-discipline.md).

## Dependency Injection Examples

### Feature-Scoped Dependencies

```python
# GOOD: backend/app/features/jobs/dependencies.py
def get_job_service(db: AsyncSession = Depends(get_db)) -> JobService:
    return JobService(db)

# BAD: backend/app/dependencies.py
def get_job_service(...) -> JobService:  # feature-specific, doesn't belong in global deps
    ...
```

A FastAPI DI factory is just a callable — a pass-through wrapper in `app/dependencies.py` that only
`return create_feature_X()` is dead indirection. `Depends(create_feature_X)` directly from the
route. Tests never override it: an external dependency is faked at its sanctioned seam (see the
pack's testing conventions), and everything between the route and that seam runs for real. Put
something in `app/dependencies.py` only when it composes feature-crossing concerns or needs FastAPI
`Request`/`WebSocket` context.

### Protocol-Based Injection

```python
# GOOD
class StorageProtocol(Protocol):
    async def get(self, key: str) -> bytes: ...

class MyService:
    def __init__(self, storage: StorageProtocol): ...

# BAD
class MyService:
    def __init__(self):
        self.storage = GCSClient()  # hard-coded, untestable
```

### `Request` Parameters on Depends Targets

Never annotate a `Depends` target's parameter as `Request | None` — FastAPI treats only a
bare `Request` annotation as the special request injection; with a union it tries to model
the parameter as a body/query field and the app fails at startup. Keep `Request`, and at
manual call sites that have no HTTP request (WebSocket flows) pass `request=cast(Any, None)`.
Plain helper functions that are never `Depends` targets may take `Request | None` freely.
The body/query binding above also lets a client choose who it is: never declare the caller (a user id, a caller model) as a plain parameter of a route or a `Depends` target; take it only from what verified the token, such as `request.state` set by the auth middleware. Why, and a test that walks every route: [references/coding-patterns.md](references/coding-patterns.md), Auth Token Flow.

## Route Handler Examples

```python
# GOOD: thin handler
@router.post("/orders/{id}/invoices")
async def generate_invoice(
    id: str,
    service: BillingService = Depends(get_billing_service),
):
    return await service.generate(id)

# BAD: business logic in handler
@router.post("/orders/{id}/invoices")
async def generate_invoice(id: str, db = Depends(get_db)):
    order = await db.execute(select(Order).where(...))
    result = process_invoice(order)
    return result
```

Use the project's shared exceptions (`NotFoundError`, `UnauthorizedError`, `BadRequestError`,
`ConflictError` from `app.services.utils.errors`) in routes — never raw `HTTPException` for standard
400/401/404/409, which bypasses the middleware error-shaping pipeline and yields inconsistent error
bodies. Reserve `HTTPException` for non-standard status codes.

## Async I/O Examples

```python
# GOOD
data = await client.fetch(url)
result = await repository.get_by_id(id)

# BAD
data = requests.get(url)           # blocking
result = repository.get_by_id(id)  # sync in async context
```

### Async Task Lifecycle & Concurrency

Fire-and-forget awaiting, `BackgroundTaskRegistry` vs raw `create_task`, self-guarding task
bodies (the failure of work nobody awaits is stored, its loading steps too), idempotency-flag placement,
lock-reentrancy in callbacks, `asyncio.Event` as a gate, and `ContextVar` mutable defaults:
[references/coding-patterns.md § Async Task Lifecycle](references/coding-patterns.md#async-task-lifecycle--concurrency).

## Settings Examples

```python
# GOOD
from app.core.config import settings
api_key = settings.openai_api_key

# BAD
import os
api_key = os.getenv("OPENAI_API_KEY")
```

### Settings Inheritance

To share fields across settings classes that read different env namespaces, extract a base class
with **no** `model_config`; each subclass sets its own `model_config = SettingsConfigDict(env_prefix="…")`.
Inherited fields are then read under the *subclass's* effective prefix at instantiation. Override only
the fields that actually differ.

### Lazy Settings Proxies

A config module that exports a lazy proxy under a union annotation
(`settings: Settings | _LazySettingsProxy`) can be imported without requiring env vars
at import time. When a consumer needs the concrete typed surface, declare ONE
module-level alias — `_settings = cast(Settings, settings)` — never `cast(Any, …)` at
each call site.

## Linting Scope

Run `ruff check --fix` / `ruff format` in the version the project pins (`uv run`; a one-off runner's newest
one gave 74 findings of a rule that one project had dropped) on the EXACT files you edited, never on a parent
directory: that silently reformats unrelated files and folds them into your changeset. At review time,
`git status` every change and revert edits to files outside the task's scope.

**The verdict depends on the scope you pass**: the project's lint command (AGENTS.md § Commands)
can exit 0 over its own scope while a wider scope exits 1 on pre-existing violations. Always
REPORT ruff with its scope spelled out, and confirm violations outside that scope predate your
branch before treating them as yours.

## Hot Paths & Logging Boundaries

`asyncio.to_thread` does not fix pure-Python CPU work (GIL-bound, `--cpu 1` on dev) — use a
strided/bulk rewrite guarded by the old implementation as an oracle. Client-supplied free text
destined for logs must be truncated and non-printable-stripped at the receive site. Worked examples:
[references/coding-patterns.md § Hot Paths](references/coding-patterns.md#hot-paths-gil-bound-work-and-bulk-rewrites).

## Leaf Packages Must Not Import `app.core.*`

In `app/schemas/` and `app/constants/`, log with stdlib `logging.getLogger(__name__)`, **never**
`log_event` — `app/core/__init__.py:18` re-exports the whole core package, so one such import pulls
`numpy` into a leaf module. `backend/app/schemas/` has **zero** `app.*` imports today; keep it that way.
Mechanism, the grep, and the detector: [references/coding-patterns.md](references/coding-patterns.md).

## Call-Site and Serialization Traps

Two defect classes a reviewer reading one function cannot see, plus one serialization rule:
a function that grows a parameter its only caller never passes is dead code with a passing
gate (`if <new_param> is not None:` is a review flag); a validator that gains a check can start
failing its own caller's in-progress state; and never build YAML/JSON/TOML by f-string
interpolation — use `json.dumps(value)`, whose escapes are valid in both. Mechanisms and measured
instances: [references/coding-patterns.md](references/coding-patterns.md).

## Shared Helpers

When a utility function is used by a single consumer, it can stay local to that module. Extract to a shared location (`core/` or `utils/`) only when a second consumer appears.
