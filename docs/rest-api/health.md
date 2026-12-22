# Health

!!! abstract "TL;DR"
    - The probes sit outside `/api/v1` and answer `GET` and `HEAD` without sign-in.
    - `GET /healthz` (alias `GET /api/health`) is liveness: 200 while the process runs, with
      database and search details.
    - `GET /readyz` is readiness: 200 when the database answers at this version's schema
      revision, else 503.
    - Only exact `GET`/`HEAD` requests on these paths skip the `Host` check.
    - The latest release is reported to operators at `/api/v1/instance/release-check`, not here.

## Endpoints

| Method | Path | Purpose | Caller |
|---|---|---|---|
| `GET`, `HEAD` | `/healthz` | liveness | none |
| `GET`, `HEAD` | `/api/health` | alias of `/healthz` | none |
| `GET`, `HEAD` | `/readyz` | readiness | none |

## `GET /healthz`

Answers 200 while the process runs, giving the database about 0.3 s for its details.

| Field | Meaning |
|---|---|
| `status` | |
| `version` | |
| `database_reachable` | `false` when the database did not answer in time |
| `schema_revision` | the database's |
| `search_index_format` | the format the search index was built in;<br/>`null` if none is recorded |
| `reindex_required` | `true` when that format is older than this version's or not recorded,<br/>until `exactdocs reindex` has run (search keeps answering meanwhile) |
| `search_engine` | the engine that answers searches, below |
| `vector_store_missing` | once an embedding model is configured, the extension the vector store needs<br/>and cannot load (`sqlite-vec` on SQLite, `vector` on PostgreSQL), else `null` |
| `search_backend`, `vector_backend` | where full-text and vector searches run: `database`,<br/>or the external backend's name |
| `index_versions_missing` | how many versions differ between an external backend and the database, as last compared;<br/>`null` without an external backend or before the first comparison |

| `search_engine` | Engine |
|---|---|
| `fts5` | SQLite |
| `pg_search` | ParadeDB's BM25 on PostgreSQL |
| `postgres_fts` | PostgreSQL full-text search, when the database has no `pg_search` |
| `external` | the backend `search_backend` names |

- When the database did not answer in time, `database_reachable` is `false` and the database
  fields are `null`.
- A request whose `Host` the instance does not trust gets only `{"status": "ok"}`.

## `GET /readyz`

| Answer | When |
|---|---|
| 200 `{"status": "ready", "reason": null}` | the database file exists, answers within 2 s and is at this version's schema revision |
| 503 `{"status": "not_ready", "reason": ...}` | otherwise, with a fixed sentence |

Both probes keep their budget while a database statement is still running.

!!! note "`Host` check"
    Only exact `GET`/`HEAD` requests on these paths skip the `Host` check
    ([Deployment](../deployment/health-checks.md)).

## The latest release (operators)

The probes never say whether a newer release is out: they need no sign-in, and liveness must not
wait for a session lookup. Operators read it from the release check, with a signed-in session:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/instance/release-check` | `enabled`, `configured`, the `running` version, the `latest` stable release found (`null` while off), `update_available`, its `release_notes` and `checked_at` |
| `PUT` | `/api/v1/instance/release-check` | `{"enabled": true}` switches it on (and asks at once when due); 409 `release_check_configured` when `EXACTDOCS_UPDATE_CHECK` is set |

See [Hearing about a new release](../deployment/upgrading.md#hearing-about-a-new-release).
