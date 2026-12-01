# Search load results

!!! abstract "TL;DR"
    - Measured on 1 December 2026 on a 4-CPU container shared with other work, with PostgreSQL 16
      on the same machine and without `pg_search`. The numbers hold for that machine and this
      corpus (40 versions of 1,100 chunks), nothing larger.
    - One SQLite process answered about 18 BM25 searches per second one at a time (p50 about
      48 ms) and at most 32 (MCP) to 36 (REST) per second, with 4 in flight (p95 about 175 to
      185 ms). 16 in flight gave no more, only longer waits (p50 above 500 ms).
    - PostgreSQL's processes reached at most 46 (MCP) to 50 (REST) searches per second, with 2
      processes and 16 in flight: about 1.4 times one SQLite process. 4 processes, with the load
      spread evenly over them, reached 41: no more than 2.
    - One search at a time was slower on PostgreSQL's full-text search than on SQLite (11 to 13
      per second, p95 150 to 167 ms).

How many BM25 searches an instance answers per second, and how fast, over REST and MCP
`search_docs`, on one SQLite process and on 1, 2 and 4 PostgreSQL processes behind one address.
It is not measured on the golden set: the corpus is synthetic, written from one seed, so it can be
sized and rebuilt anywhere with no network. How it runs, and how to read each column, is in
[Search load benchmark](../../evals/load.md); every recorded cell is in [Every run](history.md).

The recorded run is `packages/exactdocs/evals/results/load.json`, recorded for #699. Each search
opened its own connection, so whichever server process was free took it: the *Busiest / idlest
process* column shows the load reached every PostgreSQL process about evenly at 4 and 16 in
flight (at 1 in flight one search at a time cannot keep several processes busy).

## What it shows

- **One SQLite process stopped gaining at about 4 searches in flight.** From 1 to 4 in flight its
  rate went from 18.2 to 36.4 searches per second over REST (18.4 to 32.2 over MCP); at 16 it
  fell slightly (31.4 and 28.4) and the median search waited about five times as long. The
  server process used about 2 cores at its peak while the machine as a whole used about 2.2, so
  that one process was busy, and the machine still had CPU to spare.
- **More PostgreSQL processes helped up to 2.** With 1 process, PostgreSQL peaked about where
  SQLite did (35.6 and 32.6); with 2 processes at 16 in flight it reached 49.8 and 46.2. With 4
  processes it reached 41.4 and 40.8. In the 4-process cells each server process used only about
  0.2 to 0.33 of a core, so the server's processes were mostly waiting, while the machine was
  nearly fully busy (3.4 to 4.0 cores of 4). What used the rest (PostgreSQL's own backends, the
  load generator, other work on the machine) was not measured separately, so this run does not
  say what limited 4 processes; it shows only that, on this machine, 4 did not beat 2. A machine
  with more CPUs, or PostgreSQL on another host, was not measured.
- **One search at a time costs more on PostgreSQL's full-text search** than on SQLite's FTS5:
  12.0 against 18.2 searches per second over REST at 1 in flight with one process, with a p95 of
  159 ms against 96 ms. `pg_search` (ParadeDB's BM25) was not installed and was not measured.
- **MCP answered fewer searches than REST** in 11 of the 12 cells, by 1.4 to 18.5%; in the other
  (SQLite, 1 in flight) it answered 1.1% more, within the noise.
- **The load generator was not the limit**: it used at most 0.10 of a core.
- **Latency follows from the closed loop.** A new search starts only when one ends, so once the
  rate stops growing, the median latency is about the searches in flight divided by the rate
  (16 / 31.4 per second is about 510 ms; measured 530 ms). An open loop, with more searches
  arriving per second than the rate, would make the waits grow without bound instead.
- **The machine was not quiet, and the servers ran at different times.** The servers were
  measured one after another (SQLite, then PostgreSQL with 1, 2 and 4 processes), minutes apart;
  only the runs of one server interleave. Other agents' builds and tests ran meanwhile: the load
  average rose from 1.5 to 6.3 during the run (the *Machine load* line below), and the three runs
  of a cell differ by up to a factor of two (PostgreSQL with 1 process, REST, 1 in flight: 11.6 to 23.8 per second). Read
  differences of a few searches per second, between servers too, as noise; a quiet machine is
  likely to give higher numbers.

## The recorded run

<!-- bench:load -->
- Started 2026-12-01T21:43:53+00:00; ExactDocs at commit `57d7e935f94c`.
- Machine: Linux x86_64, Intel(R) Xeon(R) Processor @ 2.10GHz, 4 CPUs (4 usable), 15.7 GB memory; Python 3.14.6. The load generator runs on the same machine.
- Databases: SQLite 3.53.1; PostgreSQL 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1).
- Search engines: SQLite's FTS5 (BM25); PostgreSQL's full-text search (`pg_search` not installed).
- Corpus (seed 699): 8 libraries of 5 versions each, 40 versions; 100 articles of 10 sections (80 words each) per version; 1,100 chunks per version, 16,027 distinct chunks stored; 400 queries.
- Load: BM25, 5 results per search, one exact version each; 1, 4, 16 searches in flight; 1 s warm-up then 5 s measured; 3 runs per cell; each search on a new connection.
- Order: one server at a time (SQLite, 1 process, then PostgreSQL, 1 process, then PostgreSQL, 2 processes, then PostgreSQL, 4 processes), each after the last; within a server, every cell's first run, then every second run, and so on. Servers are therefore compared across different moments of the machine.
- Closed loop: a new search starts only when one ends, so at saturation the latency is about the searches in flight divided by the rate; more arrivals than the rate (an open loop) would make it grow without bound. At 1 in flight a window held 52 to 119 searches, so its p99 is close to the slowest one.
- Machine load (1-minute load average at the end of each window): 1.5 at the first, 6.3 at the last, 1.5 to 6.3 over the run.
- Conditions: a 4-CPU cloud container shared with other agents' builds and tests during the run; PostgreSQL 16 is a private local cluster with default settings except max_connections=300, on the same machine

### Best rate per server

| Server | Transport | Best searches/s (median) | At in flight | p95 there (ms) |
|---|---|---|---|---|
| SQLite, 1 process | REST | 36.4 | 4 | 172.6 |
| SQLite, 1 process | MCP | 32.2 | 4 | 185.2 |
| PostgreSQL, 1 process | REST | 35.6 | 4 | 208.9 |
| PostgreSQL, 1 process | MCP | 32.6 | 4 | 215.9 |
| PostgreSQL, 2 processes | REST | 49.8 | 16 | 516.4 |
| PostgreSQL, 2 processes | MCP | 46.2 | 16 | 538.4 |
| PostgreSQL, 4 processes | REST | 41.4 | 16 | 644.2 |
| PostgreSQL, 4 processes | MCP | 40.8 | 16 | 664.1 |

### REST: `GET /api/v1/libraries/{owner}/{repo}/search`

| Server | In flight | Searches/s (median) | Lowest-highest run | p50 ms | p95 ms | p99 ms | Errors | Client CPU | Server CPU | Busiest / idlest process | Machine CPU |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SQLite, 1 process | 1 | 18.2 | 17.4-20.0 | 48.3 | 95.9 | 107.9 | 0 | 0.04 | 0.94 | - | 1.10 |
| SQLite, 1 process | 4 | 36.4 | 35.0-36.8 | 107.8 | 172.6 | 187.9 | 0 | 0.07 | 2.10 | - | 2.19 |
| SQLite, 1 process | 16 | 31.4 | 30.6-31.6 | 530.2 | 597.7 | 632.8 | 0 | 0.06 | 1.94 | - | 2.06 |
| PostgreSQL, 1 process | 1 | 12.0 | 11.6-23.8 | 59.3 | 159.3 | 173.8 | 0 | 0.05 | 0.32 | - | 1.22 |
| PostgreSQL, 1 process | 4 | 35.6 | 29.4-35.8 | 100.7 | 208.9 | 228.8 | 0 | 0.08 | 0.77 | - | 2.86 |
| PostgreSQL, 1 process | 16 | 33.0 | 31.2-35.2 | 451.9 | 700.6 | 803.1 | 0 | 0.07 | 0.75 | - | 3.13 |
| PostgreSQL, 2 processes | 1 | 13.2 | 11.6-14.2 | 53.8 | 150.5 | 171.5 | 0 | 0.03 | 0.35 | 0.27 / 0.09 | 1.20 |
| PostgreSQL, 2 processes | 4 | 40.8 | 39.4-43.2 | 82.9 | 177.1 | 196.7 | 0 | 0.08 | 0.92 | 0.49 / 0.42 | 3.14 |
| PostgreSQL, 2 processes | 16 | 49.8 | 47.6-50.0 | 317.1 | 516.4 | 575.0 | 0 | 0.09 | 1.02 | 0.52 / 0.50 | 3.85 |
| PostgreSQL, 4 processes | 1 | 12.8 | 11.4-12.8 | 65.0 | 157.7 | 176.5 | 0 | 0.03 | 0.39 | 0.22 / 0.03 | 1.25 |
| PostgreSQL, 4 processes | 4 | 40.0 | 37.6-40.4 | 83.9 | 187.5 | 223.3 | 0 | 0.08 | 0.96 | 0.28 / 0.21 | 3.36 |
| PostgreSQL, 4 processes | 16 | 41.4 | 39.4-48.2 | 372.7 | 644.2 | 700.9 | 0 | 0.08 | 1.00 | 0.26 / 0.24 | 3.94 |

### MCP: `search_docs` over Streamable HTTP

| Server | In flight | Searches/s (median) | Lowest-highest run | p50 ms | p95 ms | p99 ms | Errors | Client CPU | Server CPU | Busiest / idlest process | Machine CPU |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SQLite, 1 process | 1 | 18.4 | 15.6-19.4 | 47.4 | 98.0 | 106.1 | 0 | 0.05 | 0.96 | - | 1.13 |
| SQLite, 1 process | 4 | 32.2 | 31.0-33.8 | 121.1 | 185.2 | 199.4 | 0 | 0.07 | 1.99 | - | 2.11 |
| SQLite, 1 process | 16 | 28.4 | 27.0-28.6 | 574.7 | 666.2 | 687.8 | 0 | 0.06 | 1.91 | - | 2.01 |
| PostgreSQL, 1 process | 1 | 11.2 | 11.0-12.2 | 66.8 | 161.8 | 189.0 | 0 | 0.03 | 0.34 | - | 1.18 |
| PostgreSQL, 1 process | 4 | 32.6 | 31.0-34.8 | 111.4 | 215.9 | 250.3 | 0 | 0.08 | 0.82 | - | 2.79 |
| PostgreSQL, 1 process | 16 | 30.4 | 25.6-31.8 | 526.2 | 662.1 | 699.1 | 0 | 0.08 | 0.77 | - | 3.06 |
| PostgreSQL, 2 processes | 1 | 13.0 | 10.4-13.8 | 57.6 | 152.4 | 161.1 | 0 | 0.04 | 0.38 | 0.25 / 0.13 | 1.23 |
| PostgreSQL, 2 processes | 4 | 37.4 | 36.4-38.8 | 88.0 | 196.1 | 218.7 | 0 | 0.09 | 0.99 | 0.54 / 0.46 | 3.14 |
| PostgreSQL, 2 processes | 16 | 46.2 | 45.4-46.2 | 350.1 | 538.4 | 613.9 | 0 | 0.10 | 1.11 | 0.56 / 0.55 | 3.81 |
| PostgreSQL, 4 processes | 1 | 11.4 | 10.8-12.4 | 71.5 | 166.7 | 184.5 | 0 | 0.03 | 0.41 | 0.20 / 0.05 | 2.24 |
| PostgreSQL, 4 processes | 4 | 32.6 | 28.8-34.0 | 109.2 | 250.1 | 272.1 | 0 | 0.08 | 1.02 | 0.29 / 0.21 | 3.39 |
| PostgreSQL, 4 processes | 16 | 40.8 | 40.8-45.6 | 373.4 | 664.1 | 759.9 | 0 | 0.10 | 1.22 | 0.33 / 0.27 | 3.96 |

CPU is in cores (1.00: one core busy for the whole window): the load generator's own process; the server's process tree (not PostgreSQL's processes); the busiest and the idlest serving process, which show whether the load reached every process; and the whole machine, other work on it included. Queries that found something: SQLite, 1 process: 50 of 50; PostgreSQL, 1 process: 50 of 50; PostgreSQL, 2 processes: 50 of 50; PostgreSQL, 4 processes: 50 of 50.
<!-- /bench -->
