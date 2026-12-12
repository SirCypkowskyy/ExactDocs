# Which agentic answers stay in the cache

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Issue** | #812 |
| **Decided by** | ExactDocs maintainers |

## Decision

Keep at most **200 distinct questions per scope**. A scope is one manifest, model and
fingerprint. A lookup never borrows answers from another version. Memory also keeps its
existing ceiling of 2,000 entries across scopes.

1. Sort by creation time in UTC, newest first. For equal times, sort by hexadecimal
   question hash in descending order. Reads and eviction use the same order. For the
   memory ceiling only, break remaining ties by descending manifest, model and fingerprint.
2. Within a scope, keep the newer answer for a repeated question hash. An older write
   arriving late cannot overwrite it. At exactly the same instant, the last write wins.
3. A read-only process merges local and shared answers before limiting the result. The
   newer copy wins. If the hash and time match, prefer the local answer. Never write back
   to the shared cache.

SQLite serializes writers. On PostgreSQL, a transaction takes an advisory lock for the
scope before it writes and trims. Otherwise two writers can both remove the same old row,
leaving an extra answer behind. The read limit alone would hide the extra row.

## Consequences

The first equally similar candidate can win a lookup. That hit can change when a stale local
answer used to hide a newer shared one, or when several answers have the same timestamp.
The hash already exists on every entry, so the order needs no new column or question text.
