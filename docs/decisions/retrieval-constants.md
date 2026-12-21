# Retrieval's constants facade re-exports what other packages read

!!! abstract "TL;DR"
    - `exactdocs.retrieval.constants` re-exports the names that code outside `retrieval` reads,
      and the request limits the REST adapter reads. That is 130 of 577 names.
    - Modules inside `retrieval` import the other names from the topic module that defines them.
    - #897's rule that `from exactdocs.retrieval.constants import X` works for every name is
      relaxed for retrieval: it holds for every name read outside the domain.

| | |
|---|---|
| **Status** | Accepted, 2026-12-21 |
| **Scope** | `packages/exactdocs/src/exactdocs/retrieval/constants/` and the modules of `retrieval` that import from it |
| **Issue** | #897 |
| **Decided by** | Taken under the owner's request of 2026-12-21 to close every open issue. Listed for the owner's review in the PR |

## Context

#1006 turned `retrieval/constants.py` (2,816 lines) into a `constants/` package. Its topic
modules are under 300 lines, but the facade re-exported all 577 public names. Ruff puts each
name on its own line twice, once in the imports and once in `__all__`, so the facade had 1,187
lines. It broke the 300-line rule, and the ledger kept it as a `module-size` row of 887.

At two lines per name, a facade stays under 300 lines with at most about 135 names. Star
imports are not an option: ruff reports `from x import *` in every module, and
`__all__` must be a literal list. A facade with all 577 names cannot fit.

Bootstrap solved the same problem by moving each constant to the subpackage that reads it and
dropping its facade ([record](bootstrap-constants.md)). Retrieval is a domain, not the
composition root: bootstrap, the evals and the behave steps read its constants, and other
packages may not import a private module such as `constants/_queries.py`. So the facade has to
stay for them.

Measured before the cut, across `packages/`, `deploy/`, `evals/` and `features/`:

- 679 constants, 577 of them public.
- 121 are read outside `exactdocs.retrieval`: 39 by bootstrap, 75 by the tests, 17 by the evals
  and 7 by the behave steps. Three of them are private names the tests import from their topic
  module. That leaves 118 public names.
- 132 modules inside `retrieval` import constants. The other 459 public names are read only by
  them, or by no module at all.
- `adapters/driving/http.py` (1,408 lines, over the limit) reads 18 public names from three
  topic modules, 12 of them read nowhere else. Split by topic module, its imports would take two
  more lines, and its ledger row cannot grow.

## Decision

1. `retrieval/constants/__init__.py` re-exports every name that a module outside
   `exactdocs.retrieval` reads: bootstrap, the tests, the evals and the behave steps.
2. It also re-exports the 12 request limits and field descriptions that only
   `adapters/driving/http.py` reads, so that module keeps its single import from the facade.
   When the REST adapter is split under the size limit, these 12 can leave the facade.
3. Every other module inside `retrieval` imports from the topic module, the child of
   `constants/` that defines the name (`constants/_queries.py`, or `constants/_indexes/` for a
   backend's constant). That is how private names were already imported. Where the facade
   already holds a name, a module may read it there when that keeps its import block from
   growing: `libsql_index.py` reads the four FTS5 names from the facade on one line.
4. A constant that a module outside `retrieval` starts to read is added to the facade. For
   bootstrap the architecture check enforces this, and ruff does for the evals: neither may
   import a private module.

## Consequences

- The facade has 283 lines and 130 names (447 fewer). The `module-size` row for
  `retrieval/constants/__init__.py` is gone, and no constants module is over 300 lines.
- No import outside `retrieval` changed. 121 modules inside it import from topic modules now.
  Eight modules over the size limit got shorter, and their ledger rows shrank. No row was added
  or raised.
- Code outside the repository that imported a domain-only name from
  `exactdocs.retrieval.constants` breaks. Those names were never read by another package.
- About eight more names fit before the facade reaches 300 lines. If more are needed, the next
  step is per-area constants modules, as bootstrap did.
