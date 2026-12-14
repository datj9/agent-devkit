---
paths:
  - "**/*.py"
  - "**/*.pyi"
---

# Python Type Safety

> Extends [common/rules/coding-style.md](../../common/rules/coding-style.md) for regulus (Django), alcor (LangChain), phobos (MCP), ai-backoffice. See [common/rules/meaningful-names.md](../../common/rules/meaningful-names.md) for naming.

Generated and human-written code is fully type-safe. Untyped or loosely-typed code is not acceptable. Type errors are fixed, not suppressed.

## Required Python version

Rules assume **Python 3.10+** for `X | None` syntax. Prefer 3.12+ for `type` aliases and PEP 695 generic syntax. For older code, add `from __future__ import annotations` at the top of every file to enable the modern syntax.

## Type hints — mandatory

- Every function signature has type hints for **every parameter** and the **return value** (use `-> None` explicitly when there is no return).
- Every module-level variable annotated.
- Every class attribute annotated (class-level or in `__init__`).
- Every Pydantic field, dataclass field, and TypedDict key has a type.

Modern syntax only:

| Use | Don't use |
|---|---|
| `list[int]` | `List[int]` |
| `dict[str, int]` | `Dict[str, int]` |
| `tuple[int, str]` | `Tuple[int, str]` |
| `X \| None` | `Optional[X]` |
| `X \| Y` | `Union[X, Y]` |
| `type Foo = ...` (3.12+) | `Foo: TypeAlias = ...` |

## Forbidden — `Any` and friends

- **NEVER** use `Any` from `typing`. If the type is genuinely unknown, use `object` and narrow with `isinstance`, or refactor the API.
- **NEVER** use bare `dict`, `list`, `tuple` without parameters. Always specify element types: `dict[str, int]`, never `dict`.
- **NEVER** use `**kwargs: Any`. Use `TypedDict` with `Unpack` (PEP 692) for typed kwargs.
- **NEVER** use `cast()` to bypass real type errors. `cast` is acceptable only when the type checker can't infer something you can prove correct after a runtime check.
- **NEVER** use `# type: ignore` without a specific error code AND a written reason:
  ```python
  result = legacy_call()  # type: ignore[no-untyped-call]  # third-party lacks stubs, tracked in LT-1234
  ```

## Pyright strict mode

Pyright is the required type checker. Codebase passes `pyright --strict` with zero errors and zero warnings.

`pyproject.toml`:
```toml
[tool.pyright]
include = ["src", "tests"]
exclude = ["**/__pycache__", "**/.venv", "**/build", "**/dist"]
pythonVersion = "3.12"
typeCheckingMode = "strict"

reportMissingTypeStubs = "error"
reportUnknownParameterType = "error"
reportUnknownArgumentType = "error"
reportUnknownVariableType = "error"
reportUnknownMemberType = "error"
reportUnknownLambdaType = "error"
reportMissingParameterType = "error"
reportMissingTypeArgument = "error"
reportImplicitOverride = "error"
reportUninitializedInstanceVariable = "error"
reportUnnecessaryTypeIgnoreComment = "error"
reportPrivateUsage = "error"
```

Run pyright locally before every commit. CI blocks merges on errors. Treat `# type: ignore` comments as technical debt — track them with a ticket.

## Pydantic v2 — runtime validation at trust boundaries

Use **Pydantic v2** for all data crossing a trust boundary: API requests/responses, config files, environment variables, external data sources, raw DB queries, message-queue payloads. Static type hints alone don't validate at runtime.

### Strict by default

```python
from pydantic import BaseModel, ConfigDict

class User(BaseModel):
    model_config = ConfigDict(
        strict=True,        # no implicit type coercion
        extra="forbid",     # reject unknown fields
        frozen=True,        # immutable by default
    )

    id: int
    email: str
    name: str
```

### Field constraints — at the type level

```python
from typing import Annotated
from pydantic import BaseModel, Field

class Product(BaseModel):
    sku: Annotated[str, Field(pattern=r"^[A-Z]{3}-\d{4}$")]
    price_cents: Annotated[int, Field(ge=0, le=10_000_000)]
    name: Annotated[str, Field(min_length=1, max_length=200)]
    tags: Annotated[list[str], Field(max_length=10)]
```

`Annotated[T, Field(...)]` is preferred over `field: T = Field(...)` because it preserves the type as `T` rather than `FieldInfo`.

### Validators

```python
from pydantic import BaseModel, field_validator, model_validator
from typing_extensions import Self

class DateRange(BaseModel):
    start: int
    end: int

    @field_validator("start", "end")
    @classmethod
    def must_be_positive(cls, v: int) -> int:
        if v < 0:
            raise ValueError("must be non-negative")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> Self:
        if self.end < self.start:
            raise ValueError("end must be >= start")
        return self
```

### Parsing input

```python
user = User.model_validate(request_json)              # from dict
user = User.model_validate_json(raw_bytes)            # from JSON bytes — faster
data = user.model_dump()                              # to dict
json_str = user.model_dump_json()                     # to JSON
```

Never use the deprecated v1 methods (`parse_obj`, `parse_raw`, `dict()`, `json()`, `@validator`, `Config` class).

### Settings management

For env vars and config files, use `pydantic-settings`:

```python
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="APP_",
        extra="forbid",
    )

    database_url: str
    api_key: str = Field(min_length=20)
    debug: bool = False
```

In Django code, prefer the existing `get_settings()` helper over `os.getenv()` — see [coding-style.md](./coding-style.md).

### When to use what

| Need | Tool |
|---|---|
| Runtime validation of external data | **Pydantic** |
| Config / env vars | **Pydantic** (`pydantic-settings`) |
| Internal-only validated structure | **Pydantic** |
| Internal-only, no validation, mutable | `@dataclass` |
| Internal-only, no validation, immutable | `@dataclass(frozen=True)` or `NamedTuple` |
| Static typing for existing dict-shaped data | `TypedDict` |
| Variant types (different shapes per case) | **Discriminated union** (see below) |

## TypedDict — static typing for dicts

Use `TypedDict` for internal dict-shaped data and typed `**kwargs`. **No runtime validation** — for external data, use Pydantic.

```python
from typing import TypedDict, NotRequired, Required, Unpack

class UserDict(TypedDict):
    id: int
    name: str
    email: NotRequired[str]
    avatar_url: NotRequired[str]

# Mostly-optional with required fields
class PatchUser(TypedDict, total=False):
    id: Required[int]
    name: str
    email: str

# Typed **kwargs (PEP 692, Python 3.12+)
class RequestOptions(TypedDict, total=False):
    timeout: float
    retries: int
    headers: dict[str, str]

def send(url: str, **kwargs: Unpack[RequestOptions]) -> bytes: ...

send("https://example.com", timeout=5.0, retries=3)   # ✓
send("https://example.com", typo=5.0)                  # ✗ pyright error
```

Forbidden: `dict[str, Any]` when the shape is known — define a `TypedDict`.

## Literal types — fixed value sets

Use `Literal` for any value drawn from a fixed, known set. Catches typos at type-check time and enables exhaustiveness checking.

```python
from typing import Literal

# Python 3.12+
type LogLevel = Literal["debug", "info", "warning", "error"]
type HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]

# Older
LogLevel: TypeAlias = Literal["debug", "info", "warning", "error"]

def log(message: str, level: LogLevel = "info") -> None: ...

log("hello", level="info")     # ✓
log("hello", level="INFO")     # ✗ wrong case
log("hello", level="warn")     # ✗ typo
```

**Literal vs Enum**: prefer `Literal` for lightweight, JSON-friendly cases. Use `Enum` when you need methods, iteration, or richer behavior. For LLM structured-output schemas, prefer `Literal` over `Enum`.

## Union types — modern `|` syntax

```python
def find_user(id: int | str) -> User | None: ...

def parse(input: bytes | str) -> dict[str, int | float]: ...
```

- `Optional[X]` is just `X | None`. Always write `X | None` directly.
- `None` goes at the end of the union: `str | int | None`, not `None | str | int`.
- Default values must match the type — if default is `None`, type must include `None`.

For "any sequence" / "any mapping" / "any iterable" — prefer ABCs from `collections.abc` (`Sequence[T]`, `Mapping[K, V]`, `Iterable[T]`) over unions of concrete types.

### Narrowing

```python
def length(value: str | bytes | None) -> int:
    if value is None:
        return 0
    if isinstance(value, str):
        return len(value)            # narrowed to str
    return len(value)                # narrowed to bytes
```

For reusable predicates, use `TypeGuard` (or `TypeIs` in Python 3.13+):

```python
from typing import TypeIs   # Python 3.13+

def is_non_empty_str(value: object) -> TypeIs[str]:
    return isinstance(value, str) and len(value) > 0
```

## Discriminated unions — variant shapes

When a value can take one of several **distinct shapes** (not just types), model it as a discriminated union with a literal-typed tag field. Makes invalid states unrepresentable; enables exhaustiveness checking.

### With Pydantic (validated data)

```python
from typing import Annotated, Literal
from pydantic import BaseModel, Field, TypeAdapter

class SuccessResult(BaseModel):
    status: Literal["success"]
    data: dict[str, int]

class ErrorResult(BaseModel):
    status: Literal["error"]
    message: str
    code: int

class PendingResult(BaseModel):
    status: Literal["pending"]
    eta_seconds: int

Result = Annotated[
    SuccessResult | ErrorResult | PendingResult,
    Field(discriminator="status"),
]
```

### With dataclasses (internal value objects)

```python
from dataclasses import dataclass
from typing import Literal

@dataclass(frozen=True)
class Loading:
    status: Literal["loading"] = "loading"

@dataclass(frozen=True)
class Loaded:
    status: Literal["loaded"]
    items: list[str]

@dataclass(frozen=True)
class Failed:
    status: Literal["failed"]
    error: str

State = Loading | Loaded | Failed
```

### Exhaustiveness — required

Always combine `match` with `assert_never` so adding a new variant produces a type error wherever it isn't handled:

```python
from typing import assert_never

def render(state: State) -> str:
    match state:
        case Loading():
            return "Loading…"
        case Loaded(items=items):
            return f"{len(items)} items"
        case Failed(error=error):
            return f"Error: {error}"
        case _:
            assert_never(state)
```

If `Refreshing` gets added to `State` later, every `match` lacking that case produces a Pyright error at `assert_never`.

**Forbidden**: a single class with optional fields modeling multiple states (`published_at: datetime | None`). Use separate variants — the type system then prevents accessing fields that don't exist in the current state.

## Generics — preserve type info

Modern syntax (Python 3.12+, PEP 695):

```python
def first[T](items: list[T]) -> T | None:
    return items[0] if items else None

class Stack[T]:
    def __init__(self) -> None:
        self._items: list[T] = []

    def push(self, item: T) -> None:
        self._items.append(item)

    def pop(self) -> T | None:
        return self._items.pop() if self._items else None
```

Older (3.10–3.11):

```python
from typing import TypeVar, Generic

T = TypeVar("T")

def first(items: list[T]) -> T | None:
    return items[0] if items else None
```

**Bounded generics** — constrain to a hierarchy or capability:

```python
def largest[T: (int, float)](items: list[T]) -> T:
    return max(items)
```

**`Self`** for fluent APIs (Python 3.11+):

```python
from typing import Self

class QueryBuilder:
    def where(self, condition: str) -> Self:
        ...
        return self

    def limit(self, n: int) -> Self:
        ...
        return self
```

## Protocols — structural typing

Use `Protocol` for "anything with this shape" — Python's equivalent of TypeScript interfaces:

```python
from typing import Protocol

class Closable(Protocol):
    def close(self) -> None: ...

def safely_close(resource: Closable) -> None:
    resource.close()
```

`safely_close` accepts any object with a `close()` method — no inheritance required.

**Generic protocols**:

```python
class Repository[T](Protocol):
    def get(self, id: int) -> T | None: ...
    def save(self, item: T) -> None: ...
    def list(self) -> list[T]: ...

class UserService:
    def __init__(self, repo: Repository[User]) -> None:
        self._repo = repo
```

**Protocol vs ABC vs concrete class**:

| Use | When |
|---|---|
| `Protocol` | You want structural compatibility (third-party classes can satisfy it without modification) |
| `abc.ABC` | You want enforced inheritance and shared default implementations |
| Concrete class | One specific implementation |

Default to `Protocol` for interface boundaries; `ABC` only when you need shared logic.

## Third-party libraries without types

In priority order:

1. **Install stubs**: `pip install types-requests` (check [typeshed](https://github.com/python/typeshed))
2. **Write a local stub**: `stubs/<package>/__init__.pyi` with the signatures you use; set `stubPath = "stubs"` in pyright config
3. **Wrap the library**: thin typed wrapper module so the rest of your code stays clean
4. **Last resort**: `# type: ignore[<specific-code>]  # <reason and tracking ticket>`

Don't sprinkle `# type: ignore` at every call site.

## Examples

❌ Bad:
```python
def process(data, options=None):
    return data["value"] * options.get("multiplier", 1)

def fetch(url: str) -> Any:
    return httpx.get(url).json()

class Session:
    def __init__(self, user_id):
        self.user_id = user_id
        self.tags = []                     # untyped
        self.created_at = datetime.now()

def handle(event):                          # untyped union
    if event["type"] == "click":
        ...
```

✅ Good:
```python
from datetime import datetime
from typing import Literal, TypedDict, assert_never

class ProcessOptions(TypedDict, total=False):
    multiplier: int

def process(data: dict[str, int], options: ProcessOptions | None = None) -> int:
    multiplier = (options or {}).get("multiplier", 1)
    return data["value"] * multiplier

class FetchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Item]

def fetch(url: str) -> FetchResponse:
    return FetchResponse.model_validate(httpx.get(url).json())

class Session:
    user_id: int
    tags: list[str]
    created_at: datetime

    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.tags = []
        self.created_at = datetime.now()

class ClickEvent(TypedDict):
    type: Literal["click"]
    target: str

class HoverEvent(TypedDict):
    type: Literal["hover"]
    target: str

Event = ClickEvent | HoverEvent

def handle(event: Event) -> None:
    match event["type"]:
        case "click":
            ...
        case "hover":
            ...
        case _:
            assert_never(event["type"])
```

## Enforcement

When generating, refactoring, or reviewing Python code:

1. Before finalizing, scan for: `Any`, bare `dict`/`list`/`tuple`, `# type: ignore` without code/reason, `cast()`, `**kwargs: Any`, `Optional[`, `Union[`, `List[`, `Dict[`, missing return type annotations.
2. Replace with the correct alternative from the table above.
3. Run `pyright --strict` — must pass with zero errors.
4. The `/review` skill flags violations as **MEDIUM** by default and **HIGH** when the offender is in a public API (Django REST view, Pydantic schema, alcor agent type, phobos `en_*` tool, exported function).
5. The reviewer agent enforces these checklist items without exception.
