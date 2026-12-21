# Bootstrap's constants live with their subpackage

!!! abstract "TL;DR"
    - Each bootstrap subpackage keeps the constants only it reads in its own `constants.py`.
    - A constant two subpackages read lives with the one that defines its concept.
    - `bootstrap/constants.py` keeps what the root modules read. It re-exports nothing.
    - #897's rule that the old import path keeps working does not apply to bootstrap.
      Every importer was rewritten instead.

| | |
|---|---|
| **Status** | Accepted, 2026-12-16 |
| **Scope** | `packages/exactdocs/src/exactdocs/bootstrap`, and everything that imports its constants: tests, evals, behave steps, `deploy/check_artifacts.py` and the `eval.yml` and `retrieval-grid.yml` workflows |
| **Issue** | #946, part of #897, under #802 |
| **Decided by** | The owner relaxed #897's import-path criterion for bootstrap on 2026-12-16. The layout below was decided under the owner's standing autonomy |

## Context

#897 turned constants modules over 300 lines into packages. A package's `__init__.py`
re-exports the public names, so `from exactdocs.<domain>.constants import X` keeps working.
That fits a domain, whose layers share one owner. #942 did it for bootstrap: nine private
topic modules behind a facade that re-exported 239 names. At two lines per name, the facade
had 506 lines, over the 300-line limit, and the ledger kept it as a `module-size` row.

Bootstrap is the composition root. It has fifteen subpackages, each with its own job, and
219 of its 242 constants were read by one of them. A single constants package for all of them
bent ownership: network constants sat in the CLI module, and the catalog manifest states for
one bridge sat with the index backends.

A subpackage's own module cannot be re-exported from `bootstrap/constants`, because that is
not its parent package. The architecture check reports a second path to a name as
`duplicate-export`. So moving the constants to their owners means the old import path stops
working.

## Decision

1. A bootstrap subpackage that reads constants has a `constants.py`, public by name, so that
   tests and other subpackages can import from it. It holds the constants only that
   subpackage reads.
2. A constant that two or more subpackages read lives with the subpackage that defines the
   concept: `MIGRATIONS` and `MIGRATION_LOCK` in `storage`, `KEY_FILE` and every HKDF
   purpose in `secrets`, the `LOCAL_*` model constants in `ai`, `DEFAULT_PORTS` in
   `network`, `INDEX_BACKENDS` in `indexes`, `V1_PREFIX` in `serving`.
3. `bootstrap/constants.py` is a flat module with no re-exports. It holds what only the root
   modules read (`container.py`, `mcp.py`, `settings.py`), and what `_wire` reads apart from the
   HKDF purposes and the local model profile: `_wire` already holds nine modules and has no
   room for a tenth. The container's files (`KNOWN_HOSTS_FILE`, `JOBS_FILE`) and the skill
   (`SKILL_PATH`) stay here too, though the CLI reads them, because the root defines them.
   The module imports nothing from a subpackage.
4. Builder origins decide a tie. `builder-origins` counts every constants module a builder
   names, so a builder near the limit of 15 keeps the same count:
    - The HKDF purposes stay together in `secrets`, because `build_identity`,
      `build_ingestion` and `MOVE_SEALED_COLUMNS` read them.
    - The `MOVE_*` constants stay with `MIGRATIONS` in `storage`. In `cli/constants.py` they
      would give `move_to_postgres` a sixteenth origin.
    - `http.py` reads its four constants (`WEB_DIST`, `MCP_PATH`, `_UNSAFE_METHODS`,
      `OPENAPI_PATH`) from `serving/constants.py`. `OPENAPI_PATH` has to sit beside
      `V1_PREFIX` and `SETUP_EXEMPT`, and with the other three in the root module `create_app`
      would name one more module.
    - `POSTGRES_DRIVERS` and `LIBSQL_SCHEME`, which only `settings.py` reads, sit in `storage`
      beside `POSTGRES_DRIVER` and `LIBSQL_DRIVER`, the names they stand for. `settings.py` reads
      each pair together, so its database URL builders name one constants module.
5. A constant that no source module reads does not stay in the source. `LOCAL_COMMANDS` is
   read only by tests, so it moved to `tests/fixtures/local_commands.py`.
6. For bootstrap, #897's criterion that "the old import path keeps working for every name" is
   relaxed. Every importer in `src`, the tests, the evals, the behave steps, `deploy/` and the
   two workflows now imports from the owning module. Domains keep #897's rule: their
   `constants/` packages re-export their topic modules. Retrieval's and ingestion's facades re-export
   what other packages read ([record](domain-constants.md)).

## Consequences

- No bootstrap module re-exports constants, and no constants module is over 300 lines. The
  `module-size` row of the facade is gone from the ledger.
- A new bootstrap constant goes in the `constants.py` of the subpackage that reads it. If a
  second subpackage starts reading it, it stays where its concept is defined.
- Code outside the repository that imported a moved name from `exactdocs.bootstrap.constants`
  breaks. Bootstrap is the composition root, not an interface other code builds on.
- `tests/fixtures/archcompare/capture.py` keeps a marked fallback to the old path, so
  `just compare-revisions` still runs on a base from before #946. #955 tracks removing it.
