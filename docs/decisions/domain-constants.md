# A domain's constants facade re-exports what other packages read

!!! abstract "TL;DR"
    - `exactdocs.retrieval.constants` and `exactdocs.ingestion.constants` re-export the names
      that code outside the domain reads, not every public name.
    - Modules inside the domain import the other names from the topic module that defines them.
      A module over the size limit keeps its facade import when the split would lengthen it.
    - #897's rule that `from exactdocs.<domain>.constants import X` works for every name is
      relaxed: it holds for every name read outside the domain.

| | |
|---|---|
| **Status** | Accepted, 2026-12-21 |
| **Scope** | The `constants/` packages of `retrieval` and `ingestion`, and the modules of those domains that import from them |
| **Issue** | #897 |
| **Decided by** | Taken under the owner's request of 2026-12-21 to close every open issue. Listed for the owner's review in the PRs |

## Context

#897 turns constants modules over 300 lines into `constants/` packages whose `__init__.py`
re-exports the public names, so `from exactdocs.<domain>.constants import X` keeps working. Each
module stays under 300 lines, the facade included.

Ruff puts each re-exported name on its own line twice, once in the imports and once in
`__all__`. A facade under 300 lines therefore holds at most about 135 names. Star imports are not
an option: ruff reports `from x import *` in every module, and `__all__` must be a literal list.

- After #1006, retrieval's facade re-exported all 577 public names in 1,187 lines (a
  `module-size` row of 887).
- Ingestion's facade re-exported 151 names in 329 lines (a row of 29), and its `_models.py` had
  428 lines (a row of 128).

Bootstrap solved the same problem by moving each constant to the subpackage that reads it and
dropping its facade ([record](bootstrap-constants.md)). A domain is not the composition root:
bootstrap, the evals and the behave steps read its constants, and a module outside the domain may
not import a private module such as `constants/_queries.py`. So the facade has to stay for them.

### Measured before the cut

Each constant's readers, collected by parsing every Python file under `packages/` and resolving
each import to the topic module that defines the name. `deploy/`, `e2e/` and the workflows import
none of these constants.

| | retrieval | ingestion |
|---|---|---|
| Constants (public) | 679 (577) | 372 (151) |
| Read outside the domain | 121: bootstrap 39, tests 75, evals 17, behave steps 7 | 59: bootstrap 13, tests 56, evals 1, behave steps 5 |
| of which private (tests import them from the topic module) | 3 | 2 |
| Modules inside the domain that import constants | 132 | 33 |

## Decision

1. A domain's `constants/__init__.py` re-exports every name that a module outside the domain
   reads: bootstrap, the tests, the evals and the behave steps.
2. Every other module inside the domain imports from the topic module, the child of
   `constants/` that defines the name (`constants/_queries.py`, or `constants/_indexes/` for one
   of retrieval's backends). That is how private names were already imported. Where the facade
   already holds a name, a module may read it there when that keeps its import block from
   growing: retrieval's `libsql_index.py` reads the four FTS5 names from the facade on one line.
3. A module over the size limit that would grow if its import were split by topic module keeps
   its import from the facade, and the facade keeps the names it reads. A module with a
   `module-size` row cannot grow. Today that is:
    - retrieval's `adapters/driving/http.py`: 12 request limits and field descriptions
      nothing else reads;
    - ingestion's `adapters/driving/http.py` and `adapters/driving/dbos_worker.py`: 3 names;
    - ingestion's `models/_unsplit.py` and `use_cases/_unsplit.py`, which #886 and #885 are
      cutting into modules: 50 names. Their imports are left alone so that those cuts do not
      conflict with this one.

   When such a module is split under the limit, the names that only it read can leave the
   facade.
4. A constant that a module outside the domain starts to read is added to the facade. For
   bootstrap the architecture check enforces this, and ruff does for the evals: neither may
   import a private module.

## Consequences

- Retrieval's facade has 283 lines and 130 names (447 fewer). Ingestion's has 246 lines and
  110 names (41 fewer). Both `module-size` rows are gone.
- Ingestion's `_models.py` moved 43 public constants to the topic modules they belong to: the
  parser and chunker versions and the chunking defaults to `_chunker.py`; the job records, an
  import's limits and the auto-sync limits to `_jobs.py`; the known hosts and the ref prefixes to
  `_git.py`. It has 292 lines, and its row is gone. The private names the models read stayed, so
  `models/_unsplit.py` and the modules #886 cuts from it import them from `_models.py` as before.
  The package keeps its 14 modules, so its `package-width` row does not grow.
- No import outside the two domains changed. No constants module in `packages/*/src` is over 300
  lines.
- Code outside the repository that imported a domain-only name from the facade breaks. Those
  names were never read by another package.
- About eight more names fit in retrieval's facade before it reaches 300 lines. If more are
  needed, the next step is per-area constants modules, as bootstrap did.
