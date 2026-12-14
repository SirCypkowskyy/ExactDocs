# Which agentic answers stay in the cache

!!! abstract "TL;DR"
    - Each scope keeps its 200 newest answers. Equal times sort by descending question hash.
    - The newer copy wins. A read-only process prefers its own answer on an exact tie.

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Scope** | Agentic answer caches in SQL, memory and read-only processes |
| **Issue** | #812 |
| **Decided by** | ExactDocs maintainers |

## Context

A question can reuse answers only from the same manifest, model and retrieval settings.
A global 200-answer limit would let traffic on one version evict every answer for another
version, even though the two never compete for the same lookup. A limit per scope bounds
the work of a lookup while keeping independent sets of candidates.

SQL prunes expired answers by age. There is no global row cap, so the total depends on the
number of active scopes and the time between prunes. Memory also caps the total at 2,000.

## Decision

Keep at most **200 distinct questions per scope**. A scope is one manifest, model and
fingerprint. A lookup never borrows answers from another version.

1. Sort by creation time in UTC, newest first. For equal times, sort by hexadecimal
   question hash in descending order. Reads and eviction use the same order. For the
   memory ceiling only, break remaining ties by descending manifest, model and fingerprint.
2. Within a scope, keep the newer answer for a repeated question hash. An older write
   arriving late cannot overwrite it. At exactly the same instant, the last write wins.
3. A read-only process merges local and shared answers before limiting the result. The
   newer copy wins. If the hash and time match, prefer the local answer. Never write back
   to the shared cache.

Both SQL backends take the shared, time-limited write turn for the upsert and trim.
Otherwise two writers can both remove the same old row, leaving an extra answer behind.
The read limit alone would hide the extra row.

## Consequences

The first equally similar candidate can win a lookup. That hit can change when a stale local
answer used to hide a newer shared one, or when several answers have the same timestamp.
The hash already exists on every entry, so the order needs no new column or question text.
