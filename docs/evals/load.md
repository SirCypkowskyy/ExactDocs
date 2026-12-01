# Search load benchmark

!!! abstract "TL;DR"
    - `just load-bench` measures searches per second and p50, p95 and p99 latency of BM25 search
      over REST and MCP `search_docs`, at several numbers of searches in flight.
    - It runs on one SQLite process and, given a PostgreSQL server, on 1, 2 and 4 PostgreSQL
      processes behind one address (`WEB_CONCURRENCY`). Without a server it says it skipped
      PostgreSQL.
    - No model, no network beyond loopback: a deterministic synthetic corpus is written as git
      repositories and imported with the real importer.
    - Full runs are by hand, never in CI; only a tiny SQLite run is part of the default acceptance
      suite (`load_bench.feature`). The recorded run and what it found are on
      [Search load results](../benchmark/load/index.md).

The other benchmarks measure what retrieval finds. This one measures how many searches an
instance answers and how fast, which is what an operator choosing between
[SQLite and PostgreSQL](../deployment/sqlite-or-postgresql.md) needs (#699). Imports during the
load are out of scope.

## Running it

```bash
just load-bench                                   # SQLite only, PostgreSQL skipped
just load-bench --postgres-url postgresql://postgres@127.0.0.1:5432/postgres
EXACTDOCS_TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1/postgres just load-bench
PGPASSWORD=... just load-bench --postgres-url postgresql://bench@db.internal/postgres
just load-bench --concurrency 1,8,32 --processes 2 --duration 10 --note "a quiet 8-CPU host"
```

`--postgres-url` (or `EXACTDOCS_TEST_POSTGRES_URL`, as for the tests) names a server and a role
that may create databases: the benchmark creates a throwaway database there and drops it at the
end. Keep a password out of `--postgres-url`, where it lands in the shell's history and the
process list: set `EXACTDOCS_TEST_POSTGRES_URL` instead, or `PGPASSWORD` (libpq reads it). With
the default sizes a run takes about ten minutes, most of it the measured windows.

| Option | Default | What it sets |
|---|---|---|
| `--postgres-url` | `$EXACTDOCS_TEST_POSTGRES_URL` | the PostgreSQL server; none: PostgreSQL is skipped |
| `--databases` | `sqlite,postgres` | which databases run |
| `--processes` | `1,2,4` | PostgreSQL's server processes, one server per count |
| `--concurrency` | `1,4,16` | searches in flight |
| `--transports` | `rest,mcp` | REST search, MCP `search_docs`, or both |
| `--warmup`, `--duration` | `1`, `5` | seconds of load before each window, and the window's length |
| `--repeats` | `3` | runs per cell, interleaved within one server: every cell's first run, then every second run |
| `--keep-alive` | off | send each task's searches on one kept connection instead of a new one each (see [Connections](#connections)) |
| `--libraries`, `--versions`, `--articles`, `--sections`, `--queries` | `8`, `5`, `100`, `10`, `400` | the corpus |
| `--note` | none | the run's conditions, recorded in the report |
| `--out` | `reports/evals` | where `load.json` and `load.md` go |
| `--work-dir` | a temporary directory | where the repositories and data directories go (kept when given) |

Each argument reaches the command whole: the recipe passes them as `"$@"`, so a quoted
`--note "a quiet host"` stays one argument.

## What it does

1. **Corpus.** Writes one git repository per library, with a tag per version. Every version holds
   `--articles` articles of `--sections` `##` sections of 80 words, drawn from a 20,000-word
   vocabulary whose word frequencies fall off as 1/rank, so a few words are in nearly every
   section and most are rare. From one version to the next about a fifth of the articles rewrite
   one section. Everything comes from one seed, so the same options give the same corpus, chunks
   and queries on any machine.
2. **Import.** Imports every version with the real importer and the default chunking (every
   `##` starts a chunk) into a new SQLite data directory and, with a URL, into the throwaway
   PostgreSQL database. The report gives the chunks per version and the distinct chunks stored.
3. **Serve.** Starts `exactdocs serve` as an operator would, on a free loopback port, with none of
   the machine's `EXACTDOCS_` settings and no model configured:
    - SQLite: one process (`serve` runs one on SQLite whatever `WEB_CONCURRENCY` says);
    - PostgreSQL: one server per `--processes` count with `WEB_CONCURRENCY` set to it, so uvicorn
      starts that many worker processes sharing the one port. This is how the
      [compose example](../deployment/postgresql.md#example) scales; several containers behind a
      load balancer are not measured.

    It waits until every process has logged its startup, creates the first admin and mints an
    API token, and checks that the first 50 queries find something, which also warms the server
    up before any window.
4. **Load.** For each transport and number of searches in flight, a closed loop: that many
   tasks share one HTTP client and send the next search as soon as the last one answered, each
   on a new connection ([Connections](#connections)), taking the queries in turn from a
   different place in each run of a cell (so a faster cell also reaches further into the 400). Each search names one library and
   one exact version, asks for BM25 and 5 results, and carries the token:
    - REST: `GET /api/v1/libraries/{owner}/{repo}/search?q=...&ref=...&mode=bm25&limit=5`;
    - MCP: one stateless JSON-RPC `tools/call` of `search_docs` on `/mcp` (the server runs MCP
      stateless, so no session is opened first).

    A query is its section's rarest word and one or two more drawn as often as they occur there,
    so most queries hold a word that matches most chunks of the version, as a question with "how"
    or "the" in it does.
5. **Measure.** Searches that end in the warm-up are dropped; those that end in the window count.
   A search fails on any status but 200, a JSON-RPC error or a tool error. Per run: searches per
   second, p50, p95 and p99 latency (send to last byte, linear interpolation between ranks),
   errors, and CPU in cores over the window:
    - the load generator's own process;
    - the server's process tree, and each serving process on its own (on Linux, from `/proc`; a
      process that is gone is left out; PostgreSQL's own processes are not in it);
    - the whole machine, other work on it included, with the load average.

    A cell's numbers are the medians of its runs, with the lowest and highest rate, so the spread
    of a noisy machine shows, and the busiest and idlest serving process's CPU, so an uneven
    spread over several processes shows.

## Connections

The processes of one server share its listening socket: the kernel hands a new connection to
whichever process accepts it first, and a kept-alive connection then stays with that process for
as long as it is open. With a few kept connections opened at once, one process can take several
of them and another none, so a "4 processes" cell may measure 2 or 3 (seen while #699 was
reviewed: 66 against 113 searches per second at 16 in flight, depending on which processes took
the connections).

So by default each search opens its own connection, and a process that is busy leaves the next
one to a free one; the *Busiest / idlest process* column shows how even the load was. That costs
a TCP connection per search on loopback (well under a millisecond against searches of tens of
milliseconds). `--keep-alive` measures the other case, closer to a few long-lived clients (an
agent's MCP client keeps its connection): expect several processes to share it unevenly. Behind a
load balancer that spreads requests rather than connections, neither applies.

At the higher rates every search leaves a closed connection in `TIME_WAIT` on loopback for about
a minute, each holding an ephemeral port: about 50 searches per second leave some 3,000, well
inside Linux's default range of about 28,000. A run thousands of times faster would run out of
ports; use `--keep-alive` there and read the per-process CPU.

## Reading the numbers

- The load generator runs on the same machine as the server, and PostgreSQL usually does too:
  they share its CPUs. The client's CPU column says how much it took; near a whole core it, not
  the server, would limit the rate (it stays far below that at these rates).
- The machine CPU column counts everything on the machine: with PostgreSQL on the same machine,
  its backends are in it as well as any other work. When it is well above the client's and the
  server's on SQLite, other work was running and the numbers are lower than a quiet machine
  gives.
- The servers run one after another, minutes apart; only the runs of one server interleave. On a
  shared machine, two servers' numbers may differ because the machine was busier for one.
- It is a closed loop: a new search starts only when one ends. Once the rate stops growing, the
  latency is about the searches in flight divided by the rate, and adding searches in flight
  only adds waiting. Searches arriving faster than the rate (an open loop, many independent
  clients) would make the waits grow without bound instead.
- At 1 in flight a window holds few searches (the report's *Closed loop* line says how many),
  so its p99 is close to the slowest one.
- Without `pg_search` (ParadeDB), PostgreSQL answers with its own full-text search
  (`postgres_fts`), which ranks differently and costs differently; the report names the engine
  that answered.
- The numbers hold for this corpus, these queries and this machine. They do not say what another
  corpus size, a vector or hybrid mode, a remote database or a busier write load gives.

## Recording a run

```bash
just load-bench --postgres-url postgresql://... --note "<the conditions>" \
  --out packages/exactdocs/evals/results
just bench-pages
```

`just bench-pages` refills [Search load results](../benchmark/load/index.md) from
`results/load.json` and adds its cells to [every run](../benchmark/load/history.md)
([Refreshing these pages](../benchmark/method/runs.md#refreshing-these-pages)). Update the prose
around the tables, and the numbers quoted in
[SQLite or PostgreSQL](../deployment/sqlite-or-postgresql.md#measured-search-throughput), in the
same pull request.

## Tests

- `tests/evals/test_load_bench.py`: the percentiles, what counts as answered, the corpus's
  determinism and queries, the report's tables and history rows, the command line, the recipe's
  quoting, and the server's environment.
- `features/load_bench.feature`: the whole benchmark on a tiny corpus with real servers on
  SQLite (in the default suite) and, as an `@integration @postgres` scenario, with 1 and 2
  PostgreSQL processes.
