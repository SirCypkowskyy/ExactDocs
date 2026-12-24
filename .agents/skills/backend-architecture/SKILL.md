---
name: backend-architecture
description: Use when adding or changing Python code in ExactDocs - a new domain, use case, port, adapter, or cross-domain interaction. Gives the module set, Protocol-based ports & adapters patterns and the wiring steps that keep the architecture tests green.
---

# Backend architecture (modular monolith + hexagonal)

Full reasoning: `docs/architecture/` (start at `docs/architecture/domains.md`). Reference implementation: `packages/exactdocs/src/exactdocs/catalog/`.

## Non-negotiables

- A domain never imports another domain or `bootstrap`. Only `exactdocs_kernel` is shared.
- Ports are `typing.Protocol`. No adapter or use case inherits from a port (no `abc.ABC`, ruff
  bans it).
- Compose classes. Cutting one long class into a line of private base dataclasses in its own
  package is the last resort: no overrides, only the last class is exported, and past three
  classes the PR says why (`docs/decisions/inheritance.md`).
- The core (`kinds`, `errors`, `models`, `dtos`, `ports`, `use_cases`, `module`) imports no
  framework. `kinds`/`models`/`errors` don't import Pydantic.
- Driving adapters depend on driving ports; driven adapters implement driven ports. Adapters
  never import `use_cases` or `module`, nor each other.
- Only these names at a domain's top level: `__init__`, `constants`, `kinds`, `errors`, `models`, `dtos`, `ports/`
  (`driving`, `driven`), `use_cases`, `module`, `adapters/` (`driving/`, `driven/`). Any of the
  modules may become a package of the same name when it grows.

## Conventions the tests check (`tests/architecture/test_conventions.py`)

- Constants only in the package's `constants.py` (or `constants/` topic modules), as
  `NAME: Final[T] = value` followed by a `"""docstring"""`. `constants` imports only the kernel
  and the standard library. A `constants/` package's `__init__` re-exports only what other
  packages read; inside the domain, import a constant from its topic module
  (`docs/decisions/domain-constants.md`).
  In bootstrap, a constant goes in the `constants.py` of the subpackage that reads it, with no
  re-exports; see `docs/decisions/bootstrap-constants.md`.
- Closed value sets are `StrEnum`s (`docs/decisions/closed-value-sets.md`). One that `errors`
  needs goes in the optional `kinds.py`, with the `Final` sets made of it, and
  nothing else. An enum there holds members only (an enum with methods stays in `models`), and
  a `Final` there names one of its enums in its annotation. Use the members, not aliases.
- Every `@dataclass(frozen=True, slots=True, kw_only=True)`; otherwise a marker with a reason on
  the decorator line: `# conventions: allow-mutable-dataclass|allow-positional|allow-dict -- why`.
- Every function and method, private and nested ones too, has a Google docstring with `Args:`
  for each parameter and `Returns:`/`Yields:` when it returns something; `Raises:` for domain
  errors it raises.
- Every dataclass and pydantic field has an attribute docstring; DTO bases set
  `use_attribute_docstrings=True`, so it becomes the OpenAPI / MCP description.
- Private by default (`_name`); public API re-exported from `__init__.py` / `__all__`.
- `test_conventions.py` fails on any function in `packages/*/src` without a complete docstring.
  Ruff (pydoclint `DOC201`/`DOC501`) fails on any docstring in `packages/*/src`, `deploy/` and
  `evals/` that omits a returned value or a raised exception. Tests and behave features are
  exempt from `DOC` along with the other `D` rules (`per-file-ignores` in `pyproject.toml`).

## Add a use case to an existing domain

1. `models.py`: new entities/value objects that a port, an adapter or another model names (frozen, slotted,
   keyword-only dataclasses), invariants in `__post_init__` raising errors from `errors.py`. A pure function or
   record that only use cases read goes in a topic module under `use_cases/` instead.
2. `dtos.py`: query/command + result as frozen Pydantic models; `from_model` classmethods.
3. `ports/driving.py`: `class DoThing(Protocol): async def __call__(self, query: DoThingQuery) -> DoThingResult: ...`
4. `ports/driven.py`: any new needs (`async` methods, domain types in and out).
5. `use_cases.py` or `use_cases/`: `@dataclass(frozen=True, slots=True, kw_only=True) class DoThingUseCase` with driven ports
   as fields and `async def __call__`.
6. `module.py`: add the field `do_thing: DoThing` and build it in `build(...)`.
7. Adapters: route in `adapters/driving/http.py`, tool in `adapters/driving/mcp.py`
   (read-only tools get `annotations=READ_ONLY`), each taking the driving port as a keyword argument.
8. `bootstrap/http.py` / `bootstrap/mcp.py`: pass `container.<domain>.do_thing` to the adapters.

## Add a domain

```
src/exactdocs/<domain>/
  __init__.py          from exactdocs.<domain>.module import <Domain>Module; __all__ = [...]
  constants.py  errors.py  models.py  dtos.py  use_cases.py  module.py
  ports/__init__.py  ports/driving.py  ports/driven.py
  adapters/__init__.py  adapters/driving/__init__.py  adapters/driven/__init__.py
```

Large domains can split `use_cases.py` into a `use_cases/` package, as retrieval does.
Keep public imports stable by re-exporting the names in `__init__.py` and listing them in
`__all__`.

Then build it in bootstrap (pick its driven adapters) and expose it in `bootstrap/http.py` and
`bootstrap/mcp.py`. Put the wiring in that area's module in `bootstrap/_wire/` (`ingestion.py`,
`identity.py`, `generation.py`, ...) or a new one there, and connect cross-domain bridges through
`bootstrap/connections/`. Bootstrap has no flat `_x.py` modules: every other module goes into
the subpackage whose docstring names its job (`access/`, `ai/`, `cli/`, `indexes/`, `network/`,
`operations/`, `secrets/`, `serving/`, `storage/`, `telemetry/`), each with at most nine modules.
A use case that needs two domains goes into `bootstrap/operations/`. Keep `bootstrap/container.py` to composing those pieces: the debt check
fails a PR that adds imports to it. The architecture tests pick the new folder up
automatically.

## Persist something (SQLite)

See `docs/architecture/persistence.md`: tables prefixed with the domain, an Alembic revision
in `bootstrap/migrations/versions` (`just migration "..."`), a `sqlite.py` driven adapter that
takes the `AsyncEngine`, and a case in the adapter contract test next to the memory adapter.

## One domain needs another

Don't import it. In the **consumer**, declare a driven port in its own words:

```python
# retrieval/ports/driven/_catalog.py
class SearchableVersions(Protocol):
    async def find(self, library: str, ref: str | None) -> SearchableVersion | None: ...
```

In **bootstrap/bridges/**, implement it with the provider's *driving* port, in a module of its
own under the consumer's group (`_retrieval/`), and re-export it from the group and from
`bridges/__init__.py`. Add it to the consumer's connection in **bootstrap/connections/** and
pass it to the consumer in its builder. Retrieval uses `CatalogForRetrieval` in
`bootstrap/_wire/read_side.py` (see `CatalogSearchableVersions`). Ingestion uses
`CatalogAndRetrievalForIngestion` in `bootstrap/_wire/ingestion.py`.

## Shared code

Generic, stable, framework-free building blocks (error base classes, `Clock`) go in
`packages/exactdocs-kernel`. Business concepts don't; they belong to a domain. When in doubt,
duplicate a small type rather than couple two domains.

## Patterns we use

- Structural typing: a test double or adapter is any class with the right methods.
- `NewType` ids, `typing.Self` factories (`InMemoryLibraryRepository.of(...)`).
- Explicit composition root; no DI container, no globals, no module-level singletons.
- Domain errors subclass kernel errors; HTTP mapping lives only in `bootstrap/http.py`.
- Python 3.14: no `from __future__ import annotations`, no `TYPE_CHECKING` imports.
