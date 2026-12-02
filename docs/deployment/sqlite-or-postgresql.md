# SQLite or PostgreSQL

!!! abstract "TL;DR"

    - SQLite runs the whole instance in one process. PostgreSQL adds several processes or hosts,
      keeps serving when one process dies, and is a database you may already run and back up.
    - Moving does not make imports faster: the writes that store and index a version take turns on
      one lock on both databases.
    - One measurement of search throughput exists, on one 4-CPU machine: one SQLite process served
      at most 32 to 36 searches per second, PostgreSQL's processes at most 46 to 50
      ([Measured search throughput](#measured-search-throughput)). No limit of SQLite in users,
      libraries, chunks or database size has been measured.
    - There is no migration path: a PostgreSQL instance starts empty and imports its libraries
      again from git.

A new instance needs nothing but the SQLite file in its data directory. This page is for an
operator deciding whether to move it to [PostgreSQL](postgresql.md), and what that changes.

## What each one runs

| | SQLite (the default) | PostgreSQL 14 or newer |
|---|---|---|
| Server processes | One: `serve` starts one worker whatever `WEB_CONCURRENCY` says | Any number: in one container (`WEB_CONCURRENCY`), in several, or on several hosts behind a load balancer |
| Jobs (imports, syncs, re-processing) | Run by that process, two at a time, one per library | Run by every process, two at a time each, still one per library across all of them |
| When a process dies | Nothing serves until the restart policy brings it back; its jobs then resume at their last completed step | The other processes keep serving; its jobs resume in the next process that starts or, after about 30 s, in any running one |
| Writes that store, activate or index a version | Take turns (`BEGIN IMMEDIATE`) | Take turns across every process (one advisory lock) |
| Search | FTS5, BM25 | `pg_search` (BM25) when the database has it, else PostgreSQL's full-text search |
| Vectors for hybrid search | sqlite-vec, in the same database file | pgvector, which a superuser creates once |
| Durable job steps | `jobs.sqlite` in the data directory | The schema `dbos` of the same database |
| Backups | `exactdocs backup` and `restore` | `pg_dump` and `pg_restore`, or the provider's own |
| Secret key | Generated in the data directory unless `EXACTDOCS_SECRET_KEY` is set | `EXACTDOCS_SECRET_KEY` is required, the same in every process |
| Upgrades | Start the new version on the same data directory | Stop every process first, then start the new version |

The details are in [PostgreSQL](postgresql.md), [Background jobs](../architecture/jobs/index.md)
and [Several processes on PostgreSQL](../architecture/jobs/postgresql.md).

## Imports do not get faster

Every transaction that must not interleave with another (storing and activating a version, writing
its search index, the first admin) takes turns on one key. On SQLite that is the file's single
writer; on PostgreSQL it is one advisory lock that every process shares. So:

- several processes serve more readers, but imports are not faster for it: their writes still
  take turns. In the [write-turn benchmark](../benchmark/ingestion/write-turns.md), an import of a
  small local repository spent a median 4% (SQLite) to 7% (PostgreSQL) of its time waiting for
  the turn when it ran alone. With two imports at once it was 16% on both, and with four at once
  21% on SQLite and 30% on PostgreSQL. That machine was a shared 4-CPU one, so the numbers are
  noisy. A real import also spends time fetching its repository, outside the turn;
- a writer that waits more than 30 s for its turn fails with an error, on both databases;
- if imports or syncs already queue up or time out waiting for that turn on SQLite, moving to
  PostgreSQL does not fix it.

Reads do not wait for that turn: in SQLite's WAL mode readers never wait for the writer, and on
PostgreSQL only those writing transactions take the advisory lock. How the trade-off is built, and
what would lift it (a key per library, on PostgreSQL only), is in
[Persistence](../architecture/persistence.md#turn-taking). The measurements above do not justify
that change yet. To see the share on your own instance, turn metrics on and compare
`exactdocs_write_turn_wait_seconds` with `exactdocs_job_duration_seconds`
([Observability](observability.md#prometheus-metrics)).

## When to move

Move to PostgreSQL when one of these is true:

- One process no longer serves your readers. On one 4-CPU machine one SQLite process stopped
  gaining at about 4 searches in flight, 32 to 36 per second
  ([Measured search throughput](#measured-search-throughput)); your corpus and hardware decide
  where your point is, so watch it on your instance: with `EXACTDOCS_METRICS=true`,
  `http_server_request_duration_seconds` and `http_server_active_requests` show whether requests
  wait ([Observability](observability.md#prometheus-metrics)).
- The instance must keep serving while one process is down, after a crash or during a host's
  maintenance. An upgrade still stops every process.
- You already run PostgreSQL, or want a managed one ([Supabase](supabase.md) or another
  provider), with its backups, monitoring and access rules instead of a file in a volume.

These are not reasons the project has evidence for:

- The amount of documentation. No benchmark or test imports a corpus large enough to show a
  limit of SQLite in libraries, versions, chunks or database size. The vector search benchmark
  (#242: 50,000 vectors of one version, timed on both sqlite-vec and pgvector, see
  [Embeddings](../architecture/embeddings.md)), the [write-turn benchmark](../benchmark/ingestion/write-turns.md)
  and the [search load benchmark](#measured-search-throughput) each use one fixed, small corpus;
  the other benchmarks measure what retrieval finds, not how the database holds up.
- The number of users. The one load measurement counts searches in flight, not users, on one
  machine; how many searches your users keep in flight is yours to watch.
- Search quality. The shared ranking suite passes on FTS5, `pg_search` and PostgreSQL's
  full-text search with no listed difference
  ([Persistence](../architecture/persistence.md#search-postgresql-full-text-search)).

Besides the [measured search throughput](#measured-search-throughput) below, what is tested is
that several processes work correctly together:
two processes share one PostgreSQL database in
[`postgres.feature`](https://github.com/SirCypkowskyy/ExactDocs/blob/develop/packages/exactdocs/features/postgres.feature),
and CI runs the [compose example](postgresql.md#example) with two processes.

!!! note "A DuckDB index backend keeps one process"
    The [DuckDB](../configuration/index-backends/duckdb.md) search and vector backend lets only one
    process open its file. With it, PostgreSQL still needs `WEB_CONCURRENCY=1` and one container.

ExactDocs' own database can also live on a [libSQL server](../configuration/advanced.md#exactdocs-own-database-on-libsql),
where several processes share it too. Each process keeps its running jobs in its own data
directory there, so a job runs only on the process that took it.

## Measured search throughput

The [search load benchmark](../evals/load.md) (`just load-bench`) sends BM25 searches over REST
and MCP `search_docs` to `exactdocs serve`, a fixed number in flight at a time, each on a new
connection so that every process gets its share, and counts the searches per second and their
latency. It was recorded once, with these conditions:

- one 4-CPU container (Intel Xeon, 2.1 GHz, 15.7 GB) shared with other work during the run; the
  server, the load generator and PostgreSQL all on it;
- SQLite 3.53.1 (FTS5) and PostgreSQL 16.15 with its own full-text search: `pg_search` was not
  installed, so PostgreSQL's BM25 was not measured;
- a synthetic corpus of 8 libraries of 5 versions, 1,100 chunks per version (16,027 distinct
  chunks), each search on one exact version, 5 results, no model;
- several PostgreSQL processes as `WEB_CONCURRENCY` in one server; each cell run three times for
  5 s, the median kept; the servers measured one after another, minutes apart, so they did not
  share the same moments of the machine;
- a closed loop: a new search starts only when one ends, so past the best rate more searches in
  flight only lengthen each one's wait.

| Server | 1 in flight | Best | Searches in flight at best | p95 at best |
|---|---|---|---|---|
| SQLite, 1 process | 18.2/s REST, 18.4/s MCP | 36.4/s REST, 32.2/s MCP | 4 | 173 ms, 185 ms |
| PostgreSQL, 1 process | 12.0/s, 11.2/s | 35.6/s, 32.6/s | 4 | 209 ms, 216 ms |
| PostgreSQL, 2 processes | 13.2/s, 13.0/s | 49.8/s, 46.2/s | 16 | 516 ms, 538 ms |
| PostgreSQL, 4 processes | 12.8/s, 11.4/s | 41.4/s, 40.8/s | 16 | 644 ms, 664 ms |

What this run says, and no more:

- One SQLite process stopped gaining at about 4 searches in flight; more only made each search
  wait longer (median above 500 ms at 16).
- On this machine, 2 PostgreSQL processes served about 1.4 times what one SQLite process did.
  4 processes, with the load spread evenly over them, served no more than 2; the machine was then
  nearly fully busy, but the run does not separate PostgreSQL's share of it from the other work,
  so it does not tell why. More CPUs, or PostgreSQL on its own host, were not measured. Each
  search opened its own connection; a few long-lived MCP clients keep theirs, and a kept
  connection stays with the process that accepted it, so the gain of a second process assumes
  many clients or a load balancer that spreads requests
  ([Connections](../evals/load.md#connections)).
- One search at a time was slower on PostgreSQL's full-text search than on SQLite.
- The runs of one cell differed by up to a factor of two because the machine was shared: read
  differences of a few searches per second as noise.

Every cell, the CPU each part used and the run's details are in
[Search load results](../benchmark/load/index.md).

## Moving an existing instance

There is no migration path from SQLite to PostgreSQL yet.

- No command copies a SQLite instance into PostgreSQL.
- `exactdocs backup` and `exactdocs restore` work on a SQLite file only: `restore` refuses a
  PostgreSQL `EXACTDOCS_DATABASE_URL` ([Backup and restore](backup.md)).
- Copying the tables with a generic tool is not tested or documented.

What you can do is start a new instance on PostgreSQL and declare its libraries again with a
[sources file](../sources.md), which is also how a second instance is rebuilt
([Declare and sync libraries](../getting-started/sync.md)):

1. Back up the SQLite instance with `exactdocs backup`, so you can go back to it.
2. Write the sources file from the old instance, signed in to it as an operator so it sees
   every library: `exactdocs sources export --output exactdocs.sources.yaml`
   ([Export](../sources.md#export)). It declares each library's settings and scheduled check,
   keeps its `id` when it differs from the one its URL gives (so MCP clients' library IDs still
   work), and lists only the versions with `origin: manual` under `refs`: those with
   `origin: auto` came from a scheduled check, which adds them again from its tag pattern. Read
   the comments it writes: a private library is marked, and what a sources file cannot declare
   (a library with no manual version, a pinned default version, for two) is left out with the
   reason. Export once no import is queued or running, or its version is missing from the file.
3. Start the new instance on PostgreSQL ([Connecting](postgresql.md#connecting)), create its
   first admin and sign in to it with `exactdocs login <new instance URL>`.
4. Add each private library in the UI with its credential, under the same URL and ID as its
   sources entry (otherwise `apply` reports `source_mismatch`): the sources file has no credential
   field. Adding it imports one version straight away.
5. Run `exactdocs sources plan exactdocs.sources.yaml`, then
   `exactdocs sources apply exactdocs.sources.yaml`.

Every declared ref is imported again from git. A branch is imported at its current commit, which
may be newer than the old instance's copy, and a configured embedding model embeds every version
again. A version git can no longer supply (a deleted tag or branch, a commit gone upstream, a
repository that moved or went private) fails to import, and its content is lost with the old
instance. A force-pushed branch imports at its new commit, and the old commit's content is not
kept. What the old instance held besides its libraries does not come across:

| From the old instance | On the new one |
|---|---|
| Libraries, the versions you declare and the settings a sources file manages | Imported again by `sources apply` |
| Versions a scheduled check added | Added again by the check, from its tag pattern, when it next runs |
| Repository credentials | Added again in the UI |
| Pinned default version, retrieval settings, manual tags, webhooks | Set again by hand (a sources file does not manage them) |
| AI providers and model roles set in the UI or over REST | Added again by hand; until then no embedding model is configured, so versions are not embedded |
| Role rules added in the UI | Added again by hand (rules from the configuration file apply as before) |
| Local accounts, their roles, who private libraries are shared with, API tokens | Created again; clients need new tokens. A library becomes private again when its credential is added |
| Accounts of an identity provider | Created again at each person's first sign-in when `auto_create_users` is on |
| Job history, usage counts, AI spend, cached answers | Not carried over |

!!! tip "Decide before the instance grows"
    Moving costs a full re-import and new tokens for every client. If you already expect to need
    several processes, start on PostgreSQL.
