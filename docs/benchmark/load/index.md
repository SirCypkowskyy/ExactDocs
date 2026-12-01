# Search load results

!!! abstract "TL;DR"
    - Measured once, on 1 December 2026, on a 4-CPU container shared with other work, with
      PostgreSQL 16 on the same machine and without `pg_search`: the numbers hold for that
      machine and this corpus (40 versions of 1,100 chunks), nothing larger.
    - One SQLite process answered 16.6 (MCP) to 19.6 (REST) BM25 searches per second one at a
      time (p50 about 50 ms) and at most 31 (MCP) to 35 (REST) per second, with 4 in flight (p95 about 180 to
      200 ms). 16 in flight gave no more, only longer waits (p50 above 500 ms).
    - PostgreSQL's processes reached at most 44 (MCP) to 49 (REST) searches per second, with 2
      processes and 16 in flight: about 1.4 times one SQLite process. 4 processes gave no more
      than 2 (40 to 41 per second), because the machine's 4 CPUs were then busy (3.4 to 3.9
      cores) with the server, PostgreSQL and other work.
    - One search at a time is slower on PostgreSQL's full-text search than on SQLite (11.6 to 14.0
      per second, p95 133 to 162 ms).

How many BM25 searches an instance answers per second, and how fast, over REST and MCP
`search_docs`, on one SQLite process and on 1, 2 and 4 PostgreSQL processes behind one address.
It is not measured on the golden set: the corpus is synthetic, written from one seed, so it can be
sized and rebuilt anywhere with no network. How it runs, and how to read each column, is in
[Search load benchmark](../../evals/load.md); every recorded cell is in [Every run](history.md).

The recorded run is `packages/exactdocs/evals/results/load.json`, recorded for #699.

## What it shows

- **One SQLite process stops gaining at about 4 searches in flight.** From 1 to 4 in flight its
  rate went from 19.6 to 34.6 searches per second over REST (16.6 to 31.0 over MCP); at 16 it
  fell slightly (31.0 and 25.6) and the median search waited about five times as long. The server
  process used about 2 cores at its peak, so the single process, not the machine, was the limit
  there (the machine had about 1.3 cores to spare).
- **More PostgreSQL processes helped only until the machine was full.** With 1 process,
  PostgreSQL peaked about where SQLite did (38.0 and 33.8); with 2 processes at 16 in flight it
  reached 49.4 and 44.0. With 4 processes it did not go higher (41.0 and 39.6): the whole
  machine was busy (3.4 to 3.9 cores of 4), and the server's processes used only about 1 core of
  it, the rest going to PostgreSQL's own backends, the load generator and other work. On a
  machine with more CPUs, or with PostgreSQL on another host, 4 processes may give more; that
  was not measured.
- **One search at a time costs more on PostgreSQL's full-text search** than on SQLite's FTS5:
  12.8 against 19.6 searches per second over REST at 1 in flight, with a p95 of 162 ms against
  93 ms. `pg_search` (ParadeDB's BM25) was not installed and was not measured.
- **MCP answered somewhat fewer searches than REST** in most cells (10 to 17% fewer); in two
  cells it answered more, within the noise.
- **The load generator was not the limit**: it used at most 0.08 of a core.
- **The machine was not quiet.** At 1 in flight the server and the client used about 1 core, but
  the machine was busy 1.2 to 2.2 cores: other agents' builds and tests ran during the run. The
  three runs of a cell differ by up to 31% (PostgreSQL with 4 processes, REST, 16 in flight:
  38.2 to 50.0 per second). Read differences of a few searches per second as noise; a quiet
  machine is likely to give higher numbers than these.

## The recorded run

<!-- bench:load -->
- Started 2026-12-01T21:13:41+00:00; ExactDocs `0.0.0.post222.dev0+7ccfa95` at `7d8dcbda920b`.
- Machine: Linux x86_64, Intel(R) Xeon(R) Processor @ 2.10GHz, 4 CPUs (4 usable), 15.7 GB memory; Python 3.14.6. The load generator runs on the same machine.
- Databases: SQLite 3.53.1; PostgreSQL 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1).
- Search engines: SQLite's FTS5 (BM25); PostgreSQL's full-text search (`pg_search` not installed).
- Corpus (seed 699): 8 libraries of 5 versions each, 40 versions; 100 articles of 10 sections (80 words each) per version; 1,100 chunks per version, 16,027 distinct chunks stored; 400 queries.
- Load: BM25, 5 results per search, one exact version each; 1, 4, 16 searches in flight; 1 s warm-up then 5 s measured; 3 runs per cell, interleaved.
- Conditions: a 4-CPU cloud container shared with other agents' builds and tests during the run; PostgreSQL 16 is a private local cluster with default settings except max_connections=300, on the same machine

### Best rate per server

| Server | Transport | Best searches/s (median) | At in flight | p95 there (ms) |
|---|---|---|---|---|
| SQLite, 1 process | REST | 34.6 | 4 | 177.2 |
| SQLite, 1 process | MCP | 31.0 | 4 | 204.2 |
| PostgreSQL, 1 process | REST | 38.0 | 16 | 537.3 |
| PostgreSQL, 1 process | MCP | 33.8 | 4 | 199.0 |
| PostgreSQL, 2 processes | REST | 49.4 | 16 | 565.4 |
| PostgreSQL, 2 processes | MCP | 44.0 | 16 | 651.5 |
| PostgreSQL, 4 processes | REST | 41.0 | 4 | 184.1 |
| PostgreSQL, 4 processes | MCP | 39.6 | 16 | 687.2 |

### REST: `GET /api/v1/libraries/{owner}/{repo}/search`

| Server | In flight | Searches/s (median) | Lowest-highest run | p50 ms | p95 ms | p99 ms | Errors | Client CPU | Server CPU | Machine CPU |
|---|---|---|---|---|---|---|---|---|---|---|
| SQLite, 1 process | 1 | 19.6 | 18.0-20.0 | 46.8 | 92.6 | 100.2 | 0 | 0.03 | 0.93 | 2.15 |
| SQLite, 1 process | 4 | 34.6 | 32.6-37.8 | 112.5 | 177.2 | 198.6 | 0 | 0.05 | 2.02 | 2.66 |
| SQLite, 1 process | 16 | 31.0 | 28.8-33.4 | 524.5 | 596.8 | 642.6 | 0 | 0.05 | 1.79 | 3.08 |
| PostgreSQL, 1 process | 1 | 12.8 | 12.2-15.8 | 54.2 | 162.1 | 176.7 | 0 | 0.03 | 0.33 | 1.25 |
| PostgreSQL, 1 process | 4 | 37.6 | 36.4-39.2 | 89.6 | 201.1 | 226.3 | 0 | 0.05 | 0.75 | 2.94 |
| PostgreSQL, 1 process | 16 | 38.0 | 37.0-40.8 | 390.2 | 537.3 | 572.4 | 0 | 0.08 | 0.78 | 3.34 |
| PostgreSQL, 2 processes | 1 | 14.0 | 11.8-14.2 | 57.6 | 139.9 | 159.8 | 0 | 0.02 | 0.35 | 1.18 |
| PostgreSQL, 2 processes | 4 | 40.4 | 38.0-41.8 | 87.7 | 181.7 | 200.2 | 0 | 0.06 | 0.88 | 3.11 |
| PostgreSQL, 2 processes | 16 | 49.4 | 40.6-52.6 | 324.6 | 565.4 | 627.9 | 0 | 0.07 | 1.00 | 3.82 |
| PostgreSQL, 4 processes | 1 | 13.0 | 12.6-13.6 | 60.6 | 146.8 | 166.6 | 0 | 0.02 | 0.39 | 1.58 |
| PostgreSQL, 4 processes | 4 | 41.0 | 37.4-47.6 | 80.3 | 184.1 | 208.4 | 0 | 0.06 | 1.05 | 3.39 |
| PostgreSQL, 4 processes | 16 | 39.0 | 38.2-50.0 | 393.1 | 561.6 | 629.5 | 0 | 0.07 | 0.91 | 3.91 |

### MCP: `search_docs` over Streamable HTTP

| Server | In flight | Searches/s (median) | Lowest-highest run | p50 ms | p95 ms | p99 ms | Errors | Client CPU | Server CPU | Machine CPU |
|---|---|---|---|---|---|---|---|---|---|---|
| SQLite, 1 process | 1 | 16.6 | 16.0-18.4 | 52.9 | 109.2 | 125.4 | 0 | 0.03 | 0.95 | 2.09 |
| SQLite, 1 process | 4 | 31.0 | 29.8-32.6 | 122.6 | 204.2 | 229.8 | 0 | 0.05 | 1.81 | 2.60 |
| SQLite, 1 process | 16 | 25.6 | 24.6-28.8 | 634.1 | 764.4 | 868.5 | 0 | 0.05 | 1.66 | 3.63 |
| PostgreSQL, 1 process | 1 | 13.8 | 13.6-16.8 | 52.5 | 132.9 | 155.5 | 0 | 0.03 | 0.36 | 1.24 |
| PostgreSQL, 1 process | 4 | 33.8 | 33.2-38.2 | 104.3 | 199.0 | 224.4 | 0 | 0.06 | 0.77 | 2.95 |
| PostgreSQL, 1 process | 16 | 32.0 | 30.2-33.0 | 493.4 | 640.8 | 713.6 | 0 | 0.06 | 0.76 | 3.06 |
| PostgreSQL, 2 processes | 1 | 12.8 | 11.0-13.6 | 62.4 | 142.8 | 160.7 | 0 | 0.03 | 0.38 | 1.23 |
| PostgreSQL, 2 processes | 4 | 38.8 | 33.4-39.4 | 91.5 | 186.9 | 255.6 | 0 | 0.06 | 0.92 | 3.05 |
| PostgreSQL, 2 processes | 16 | 44.0 | 43.8-46.4 | 397.1 | 651.5 | 714.5 | 0 | 0.07 | 1.04 | 3.70 |
| PostgreSQL, 4 processes | 1 | 11.6 | 11.2-12.2 | 70.2 | 157.4 | 171.1 | 0 | 0.03 | 0.44 | 1.34 |
| PostgreSQL, 4 processes | 4 | 36.2 | 33.6-40.6 | 96.3 | 198.3 | 232.7 | 0 | 0.07 | 1.03 | 3.43 |
| PostgreSQL, 4 processes | 16 | 39.6 | 38.0-40.6 | 413.0 | 687.2 | 768.7 | 0 | 0.07 | 1.00 | 3.83 |

CPU is in cores (1.00: one core busy for the whole window): the load generator's own process, the server's processes (not PostgreSQL's), and the whole machine, other work on it included. Queries that found something: SQLite, 1 process: 50 of 50; PostgreSQL, 1 process: 50 of 50; PostgreSQL, 2 processes: 50 of 50; PostgreSQL, 4 processes: 50 of 50.
<!-- /bench -->
