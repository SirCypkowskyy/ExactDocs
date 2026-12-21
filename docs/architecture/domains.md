# Domains and boundaries

!!! abstract "TL;DR"

    - Five domains (`catalog`, `identity`, `retrieval`, `ingestion`, `usage`) never import each
      other or `bootstrap`; they may import only the shared kernel.
    - Domains talk through **bridges** in `bootstrap`: the consumer declares a driven port, the
      bridge calls the provider's driving port. Bridges point one way, so the graph has no cycles.
    - Secrets are sealed by one secret box in `bootstrap`, with one HKDF context per use.
    - Every domain has the same fixed set of modules, and its core imports no framework.

## Domains and what may import what

```mermaid
flowchart TD
    boot["<b>bootstrap</b> (composition root)<br/>settings, adapters, bridges, HTTP / MCP / CLI"]
    subgraph domains [Domains: never import each other]
        direction LR
        catalog
        identity
        retrieval
        ingestion
        usage
    end
    kernel["<b>exactdocs_kernel</b><br/>shared kernel, standard library only"]
    boot --> catalog & identity & retrieval & ingestion & usage
    catalog & identity & retrieval & ingestion & usage --> kernel
    retrieval -. "bridges: SearchableVersions,<br/>article titles" .-> catalog
    ingestion -. "bridges: library sources,<br/>version publisher, logos, removals" .-> catalog
    ingestion -. "bridges: chunk index,<br/>version embedder" .-> retrieval
    catalog & retrieval & ingestion -. "bridge: AccessPolicy<br/>(library roles)" .-> identity
    usage -. "bridges: People (opt-in),<br/>LibraryAccess (library roles)" .-> identity
```

- Solid arrows are imports.
- Dotted arrows are runtime calls through a bridge that lives in `bootstrap`, so the domains stay
  unaware of each other.
- `identity` asks for nothing. The other four ask it what the caller may do with a library
  ([Library roles](identity/library-roles.md)).
- `usage` also asks who opted in to the people leaderboard ([Usage counts](usage.md)).

| From \ may import | own domain | other domain | `bootstrap` | `exactdocs_kernel` |
|---|---|---|---|---|
| a domain | yes | **no** | **no** | yes |
| `bootstrap` | yes (any domain) | yes | yes | yes |
| `exactdocs_kernel` | - | **no** | **no** | yes |

### How domains talk to each other

1. The consumer declares what it needs as a *driven port* in its own vocabulary
   (`retrieval.ports.driven.SearchableVersions`).
2. The composition root implements it with a **bridge** that calls the provider's *driving port*
   (`bootstrap/bridges/`: `CatalogSearchableVersions` uses `catalog.ports.driving.GetActiveManifest`
   and `GetLibrary`).
3. Group bridges by consumer in `bootstrap/connections/`. Retrieval gets its catalog bridges
   from `CatalogForRetrieval.of(catalog)`. Ingestion needs two providers, so
   `CatalogAndRetrievalForIngestion` combines both groups and wires removals across them.
4. Neither domain knows the other exists, so a domain can later move to its own package or service
   without touching the other.

### Bridges are one-way

Bridges point in one direction only:

- **retrieval → catalog**
- **ingestion → catalog / retrieval**
- **catalog / retrieval / ingestion → identity** (library roles)
- **usage → identity** (library roles and the people leaderboard's opt-in)

Identity and catalog call no domain for their own needs, and nothing calls ingestion or usage, so
the domain graph has no cycles.

An architecture test (`tests/architecture/test_bridge_direction.py`) reads the imports of every
bridge class in `bootstrap/bridges/`: the consumer's `models` / `ports.driven` on one side, the
provider's `ports.driving` / `dtos` on the other. Only the edges above pass. A bridge whose port
takes and returns plain values imports nothing of its consumer (`CatalogLibraryTexts`): the test
reads its consumer from the group it is filed under, so `bridges/_ingestion/` means ingestion.

Each bridge is filed under its consumer: `bridges/_retrieval/`, `bridges/_ingestion/`,
`bridges/_usage.py`. `IdentityAccessPolicy` serves three consumers, so it sits beside the groups.
The same test fails a bridge filed under another consumer, and one with a single consumer that
sits outside its group. Callers import every bridge from `exactdocs.bootstrap.bridges`.

### When the catalog's answer needs another domain's data

The composition root composes it instead of adding a bridge against the direction: it wraps the
catalog's driving port and asks the other domain's driving port once per page.

- `ListLibrariesByAi` (`bootstrap/operations/library_filters.py`) turns retrieval's AI switch into the IDs the
  catalog lists.
- `ListVersionsWithChunks` (`bootstrap/operations/version_counts.py`) adds retrieval's chunk and embedded-chunk
  counts of a whole page of versions (`CountVersionChunks`) to the catalog's list, which counts the
  articles itself (#513).

### Secrets: one box, one port per domain

The instance's secret box is `bootstrap/secrets/box.py:FernetSecretBox`:

- Fernet keyed from `EXACTDOCS_SECRET_KEY` with HKDF;
- rotation through `EXACTDOCS_SECRET_KEY_PREVIOUS`;
- or a generated `secret.key` in the data directory.

It lives in the composition root, not in a domain and not in the kernel: it needs `cryptography`,
and the kernel uses the standard library only. A domain that stores a secret declares its own small
`SecretBox` driven port (`ingestion.ports.driven.SecretBox` today), and a driven adapter takes it as
a field (`SqliteCredentialVault(box=...)`). No domain imports `cryptography` (an architecture test
checks it), so none depends on another's adapter to seal a secret.

- **One key, one context per use.**
    - Every box is built from the same secret key with a `purpose`: the HKDF `info` its Fernet key
      is derived for.
    - Bootstrap builds one box per use and passes it to that domain's adapter, so a text sealed
      for one use (a table, a domain) never opens in another. Each builder selects the purpose.
      `_wire/identity.py` handles sign-in, `_wire/ingestion/_pipeline.py` handles repository credentials
      and webhook secrets, and `_wire/ai_startup.py` handles provider keys.
    - Ingestion's repository credentials use `CREDENTIALS_KEY_PURPOSE`
      (`b"exactdocs credentials v1"`, in `bootstrap/secrets/constants.py`), the context they were always
      sealed with.
    - A new use takes a new context (`b"exactdocs <use> v1"`). One example is the push webhook
      secrets' `WEBHOOK_SECRETS_PURPOSE`, `b"exactdocs webhook secrets v1"`, sealed by
      `SqliteWebhookSecrets`.
    - Rotating the secret key covers every use at once.
- **A neutral error.**
    - `open` raises `exactdocs_kernel.SealedTextUnreadableError` for a text of another key or
      purpose, or one that was altered.
    - It is not a `DomainError` and never reaches a client: the adapter that opened the text
      translates it into its own domain's error (the credential vault: `CredentialsRequiredError`).
    - The box imports no domain.

!!! warning "Never change `CREDENTIALS_KEY_PURPOSE`"

    Changing it makes every stored credential unreadable.

### The `NOTICE` constant

The kernel `NOTICE` constant is the untrusted-content notice every MCP result carries (see the
*MCP-07* story). It is a reviewed kernel addition: it is shared text, not business logic, so it
lives in the kernel instead of being duplicated per domain.

### Outbound connections: one resolution, in the kernel (#538)

`exactdocs_kernel.OutboundNetwork` decides, for every outbound connection:

- which proxy it goes through;
- which hosts `NO_PROXY` keeps direct: names and the names under them, addresses, CIDR ranges,
  ports, `*`; loopback and link-local always;
- which CA bundle TLS trusts.

`resolve_outbound` builds it from the standard variables (`HTTP(S)_PROXY`, `ALL_PROXY`, `NO_PROXY`,
`SSL_CERT_FILE`...) and the `EXACTDOCS_` overrides (`Settings.outbound()`). It is a reviewed kernel
addition: standard library only, no business concept, and the domains' driven adapters need it as
much as bootstrap does.

Bootstrap resolves it once and hands it to every client:

| Client | How it gets the resolution |
|---|---|
| the CLI's, the sign-in providers' and the AI profiles' HTTP clients | `outbound.RoutedTransport`[^routed] |
| git | `GitCli.network`: its environment, with the CA as `GIT_SSL_CAINFO` |
| `exactdocs models pull` | `ai/hub.py` |
| the index backends' factories | `network=`, for the kinds marked `outbound` |
| the OpenTelemetry exporter | the same resolution |
| libraries that read only the environment | `cli.commands` writes the resolution into the process's standard variables (`outbound.publish`) |

Proxy credentials are never shown: `redact_url` and `OutboundNetwork.redact` mask them in reprs,
logs and errors.

[^routed]: An `httpx2` transport that picks the direct or proxied connection per request, never
    reads the environment, and turns a failure on the way through a proxy into an error naming the
    proxy and the host.

### Why not a `shared` domain?

Everything shared ends up there. The kernel is a separate *package* on purpose:

- adding to it is a visible, reviewed decision;
- it may only use the standard library;
- it cannot import the app.

If two domains need the same *business* concept, that is usually a missing domain, or a port plus
a bridge.

### When to make a domain its own package

When it gets its own release cadence, consumers outside the app, or heavy dependencies (e.g. ML
models for embeddings). Move `src/exactdocs/<domain>` to `packages/exactdocs-<domain>/`; the
structure stays the same.

## Inside a domain: the fixed module set

Every domain has exactly these modules. Each may start as a module (`models.py`) and grow into a
package (`models/__init__.py` + submodules) with the same name. No other top-level names.
For example, retrieval groups provider and role operations in `use_cases/_providers/`.
Its `use_cases/__init__.py` re-exports the public names so callers keep their imports.
`models` holds what a port, an adapter or another model names. A pure function or a record that
only use cases read sits in `use_cases/` instead, in the module or package named after its topic:
`_spend.py` prices model calls, `_results/` builds and reranks hits, `_providers/_binding/`
resolves a role's model. Name a package after what its code is about, not after its callers or a
word its contents share.
One exception is temporary: `SpendHistorySpan` stays in `models` until #916 types its scope.
Retrieval's `models` is a package whose `__init__.py` re-exports the names callers use. It has
five parts:

- `models/_access.py`: the library role required to read, import, administer or remove a library.
- `models/_index/`: what the full-text and vector indexes store, are asked and answer, the
  manifest chunks, embedding jobs, removals and how an index drifts from its versions.
- `models/_providers/`: provider profiles, model roles and the instance's roles.
- `models/_spend/`: the spend ledger, model prices, budgets and the LLM steps they price.
- `models/_search/`: how a search runs. That covers the version and library it targets, its
  pipeline request and answer, retrieval mode, reranking and judge prompts, the agent
  and its answer cache, and what the reading tools return.

The first four import nothing else from `models`. `_search` may import `_access` directly and
reads the three packages through their `__init__.py`. Its own parts import each other in one
order (the `LAYERS` in the test). A later part reads an earlier part through its public
interface. Code outside `models/`, tests and evals included, imports none of the five directly.
`tests/architecture/test_index_models.py` checks these rules.

| Module | Holds | May import |
|---|---|---|
| `constants.py` | every constant of the domain, `Final` and documented<br/>(or a `constants/` package) | kernel |
| `kinds.py` | closed value sets as `StrEnum`s (members only) and the `Final` sets made of them<br/>(no other class, no function, no method) | `constants`, kernel |
| `errors.py` | domain exceptions (subclasses of kernel errors) | `kinds`, kernel |
| `models.py` | entities, value objects: `@dataclass(frozen=True, slots=True, kw_only=True)`,<br/>`NewType` ids, pure logic that a port, an adapter or another model names | `errors`, `kinds`, kernel |
| `dtos.py` | boundary data: frozen Pydantic models (commands, queries, results)<br/>+ `from_model` mappers | `models`, `errors` |
| `ports/driving.py` | **driving (primary) ports**: `Protocol`s for use cases the outside world calls | `dtos`, `models`, `errors` |
| `ports/driven.py` | **driven (secondary) ports**: `Protocol`s for what the domain needs<br/>(repositories, gateways, other domains) | `models`, `errors` |
| `use_cases.py` or `use_cases/` | one frozen dataclass per use case, `async __call__`, implements a driving port;<br/>pure functions and records only use cases read, in topic modules | all of the above |
| `module.py` | `<Domain>Module`: `build(**driven_adapters)` returns the wired driving ports | all of the above |
| `adapters/driving/` | `http.py` (FastAPI router factory), `mcp.py` (FastMCP tool registration), `cli.py` | `ports`, `dtos`<br/>(never `use_cases`/`module`) |
| `adapters/driven/` | `memory.py`, `sqlite.py`, `postgres.py`, `http_client.py`...<br/>implement driven ports | `ports`, `models`<br/>(never driving adapters) |
| `__init__.py` | public API for `bootstrap`: the `Module` | |

- The core (`kinds`, `errors`, `models`, `dtos`, `ports`, `use_cases`, `module`) never imports FastAPI,
  FastMCP, Starlette, uvicorn, httpx, SQLAlchemy or DBOS.
- `kinds`, `models` and `errors` don't import Pydantic either.
- `kinds` is optional. A closed set of values is a type (`docs/decisions/closed-value-sets.md`,
  decision 11), and a set that `errors` needs has to live below it, where `constants` cannot hold
  a class. `kinds` may import `constants`, not the other way round. The derived
  sets (`IMPORT_KINDS`, `JOB_KINDS` and the like) stay next to the enum, and readers import them
  from `kinds`, never through `constants`. A `Final` there names one of the module's enums in its
  annotation. An enum there holds members only; one that needs a method stays in `models`.
- Frameworks live in adapters and `bootstrap`.

### Driving or driven?

Ask which side starts the call.

- **Driving** adapters start it. A request, a tool call, a CLI command or a queued job arrives
  from outside, and the adapter turns it into a call on a driving port. Example:
  `retrieval/adapters/driving/mcp.py` registers the `search_docs` tool and calls the
  `SearchDocsText` port.
- **Driven** adapters are called by the domain. A use case needs to store, fetch or compute
  something outside itself, so it calls a driven port, and an adapter implements that port on a
  real technology. Example: `retrieval/adapters/driven/lancedb_index.py` implements the
  `SearchBackend` and `VectorBackend` ports on LanceDB.
- A bridge in `bootstrap/bridges/` is both at once: it implements one domain's driven port by
  calling another domain's driving port.

Every `adapters/driving/__init__.py` and `adapters/driven/__init__.py` repeats this rule for its
domain, so the answer is next to the code.

!!! note "Naming"

    Naming follows Alistair Cockburn's own terms from *Hexagonal Architecture Explained* (2024):
    **driving** / **driven** ports and adapters, rather than primary/secondary or inbound/outbound.
