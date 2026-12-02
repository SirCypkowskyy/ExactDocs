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
    - `exactdocs move-to-postgresql` moves a stopped SQLite instance into an empty PostgreSQL
      database: libraries, accounts, API tokens and repository credentials come along, and nothing
      is imported again.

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

`exactdocs move-to-postgresql` copies a SQLite instance into an empty PostgreSQL database, row by
row and with every ID kept, so nothing is imported again and no client needs a new token. It runs
where the SQLite instance runs, with its settings, while every ExactDocs process is stopped.

1. Back up the SQLite instance with `exactdocs backup`, so you can go back to it
   ([Backup and restore](backup.md)). The command never writes to the SQLite database either.
2. Create an empty UTF8 database for the instance ([Connecting](postgresql.md#connecting)). If
   the instance uses an embedding model, have a superuser run `CREATE EXTENSION vector` in it,
   unless the role the command connects as may create it itself.
3. Let running imports and syncs finish, or cancel them (`exactdocs jobs cancel`), then stop
   every ExactDocs process: the server and every `serve --stdio` MCP client. The command refuses an
   instance with an unfinished job, or one any ExactDocs process still uses.
4. Run the command with the PostgreSQL database's URL, from the release the instance runs and with
   the environment it runs with (its `EXACTDOCS_DATA_DIR`, and `EXACTDOCS_SECRET_KEY` if it sets
   one; not an `EXACTDOCS_DATABASE_URL` naming PostgreSQL). Keep the password off the command
   line, where shell history and the process list would show it: the URL can leave it out, and
   PostgreSQL's client reads it from `PGPASSWORD` or `~/.pgpass`.

    === "Docker"

        ```bash
        docker stop exactdocs
        read -rs PGPASSWORD && export PGPASSWORD     # the role's password, not echoed
        # The same image tag the instance runs (docker inspect exactdocs shows it), the same
        # environment (here its env file) and the same volume:
        docker run --rm --env-file exactdocs.env -e PGPASSWORD -v exactdocs-data:/data \
          ghcr.io/sircypkowskyy/exactdocs:<the instance's version> \
          move-to-postgresql 'postgresql://exactdocs@db.example.com:5432/exactdocs'
        ```

    === "uvx"

        ```bash
        read -rs PGPASSWORD && export PGPASSWORD
        uvx exactdocs@<the instance's version> move-to-postgresql \
          'postgresql://exactdocs@db.example.com/exactdocs'
        ```

5. Start every process on PostgreSQL with `EXACTDOCS_DATABASE_URL` set to that database and
   `EXACTDOCS_SECRET_KEY` set to the SQLite instance's key: the `EXACTDOCS_SECRET_KEY` it ran with,
   or, when it generated its own, the content of `secret.key` in its data directory
   (`EXACTDOCS_SECRET_KEY=$(cat /data/secret.key)`). The stored credentials open only with that
   key, and PostgreSQL requires the variable. Keep `EXACTDOCS_SECRET_KEY_PREVIOUS` too if you set
   it; the command says when some stored values open only with it.

The command checks before it writes anything, and refuses:

- an instance some ExactDocs process still uses: the server, `serve --stdio` and the local
  commands that start the instance (`reindex`, `admin`, `user`, `index`, `ai`) hold a shared lock
  on `exactdocs.db-instance.lock` next to the database for as long as they run, and the command
  takes it exclusively. While the command copies, none of them starts. `backup` only reads the
  database and takes no lock; `restore` writes into an empty data directory. The operating
  system releases the lock of a process that dies, so a crash leaves nothing to clean up;
- a PostgreSQL database that already holds ExactDocs tables or DBOS's schema (`dbos`), checked
  again once the command holds the migration lock;
- rows that reference a row that does not exist (SQLite checks foreign keys only when asked;
  PostgreSQL would reject them): the command names them, so they can be fixed or deleted first;
- a SQLite database at another schema revision than the command's release: run the same release
  on both sides (start `exactdocs serve` of the new release on the SQLite instance once to upgrade
  it first);
- an unfinished job;
- a secret key that does not open every stored credential, AI provider key, webhook secret and
  identity provider token.

Then, in one PostgreSQL transaction, it migrates the empty database to the same schema revision,
copies every table in foreign-key order, sets every ID sequence past the copied IDs, and compares
the row count of every table with the SQLite one. If anything fails, the transaction rolls back and
the database is empty again, so the command can run again once the cause is fixed (only a pgvector
extension it created stays). A value that does not fit (text SQLite cannot read as UTF-8, a number
too large for its column) is named by its table, column and row. After the commit it updates the
planner's statistics of the copied tables (`ANALYZE`) and builds the search index from the copied
chunks, as `exactdocs reindex` does, so the first search works. If only that step fails, the
command says so and exits with 1: run `exactdocs reindex` with the PostgreSQL settings before
serving.

Searches find the same chunks after the move, but PostgreSQL ranks them with its own engine
(`pg_search`'s BM25, or its full-text search), not FTS5: the best match stays first on the shared
ranking suite, while results further down a list may come in another order.

| From the SQLite instance | On PostgreSQL |
|---|---|
| Libraries, versions, articles, chunks, images, logos, settings, pinned default versions, retrieval settings, manual tags, scheduled checks, webhooks | Copied, with their IDs |
| Local accounts, roles, groups, sessions, who private libraries are shared with, API tokens, role rules, linked identity providers | Copied: the same passwords and tokens work |
| Repository credentials, AI providers and their keys, webhook secrets | Copied as they are stored, sealed: they open with the same secret key |
| Job history, usage counts, AI spend, cached answers | Copied |
| The search index (FTS5) | Built again from the copied chunks by the command, in PostgreSQL's format; when the database has `pg_search`, its BM25 index too |
| Vectors (sqlite-vec) | Copied into pgvector when the database has it. Without pgvector their embedding spaces are retired, and once pgvector is there the configured embedding model embeds every version again |
| DBOS's durable job steps (`jobs.sqlite`) | Not carried over: there is no unfinished job, and a finished one needs none of them |
| `known_hosts` and fetch folders in the data directory | Stay in the data directory; on PostgreSQL each process makes its own fetch folders |

An [external search or vector backend](../configuration/index-backends/index.md) lives outside the
database and is not touched. `exactdocs index check` with the PostgreSQL settings tells whether it
still matches the copied chunks, and `exactdocs index rebuild` writes it again if not.

Moving back from PostgreSQL to SQLite, and moving to or from a libSQL server, are not supported.

### Starting over instead

A new instance on PostgreSQL can also declare its libraries again with a
[sources file](../sources.md), which is how a second instance is rebuilt
([Declare and sync libraries](../getting-started/sync.md)). Every declared ref is then imported
again from git, so a version git can no longer supply is lost, and the instance starts with nothing
but those libraries: no accounts, tokens, credentials, settings outside the sources file, history
or usage. Use it to start clean, not to move.

1. Write the sources file from the old instance, signed in to it as an operator so it sees
   every library: `exactdocs sources export --output exactdocs.sources.yaml`
   ([Export](../sources.md#export)). It declares each library's settings and scheduled check,
   keeps its `id` when it differs from the one its URL gives (so MCP clients' library IDs still
   work), and lists only the versions with `origin: manual` under `refs`: those with
   `origin: auto` came from a scheduled check, which adds them again from its tag pattern. Read
   the comments it writes: a private library is marked, and what a sources file cannot declare
   (a library with no manual version, a pinned default version, for two) is left out with the
   reason. Export once no import is queued or running, or its version is missing from the file.
2. Start the new instance on PostgreSQL ([Connecting](postgresql.md#connecting)), create its
   first admin and sign in to it with `exactdocs login <new instance URL>`.
3. Add each private library in the UI with its credential, under the same URL and ID as its
   sources entry (otherwise `apply` reports `source_mismatch`): the sources file has no
   credential field. Adding it imports one version straight away.
4. Run `exactdocs sources plan exactdocs.sources.yaml`, then
   `exactdocs sources apply exactdocs.sources.yaml`.

A branch is imported at its current commit, which may be newer than the old instance's copy, and
a force-pushed branch at its new commit, so the old commit's content is not kept. Versions a
scheduled check added come back when the check next runs, from its tag pattern. A configured
embedding model embeds every version again, once its AI provider is added again by hand.

!!! tip "A move stops the instance for a while"
    The move copies every row while every process is stopped, so the instance is down for as long
    as the copy takes, which grows with the documentation it holds. If you already expect to need
    several processes, starting on PostgreSQL avoids it.
