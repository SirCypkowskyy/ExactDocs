# Every search load run

!!! abstract "TL;DR"
    - Every cell of every recorded search load run, newest first: one row per server, transport
      and number of searches in flight.
    - Sort by any column, filter by its values or by date, and follow a number over time in the
      chart; the address keeps the state, so a filtered view can be linked.
    - Rows of different machines and corpora sit side by side: compare a row with another only
      when **CPUs** and **Chunks per version** match, and read the run's conditions on
      [Search load results](index.md).

Each row is one cell as its run recorded it in `packages/exactdocs/evals/results/load.json`: the
median over the cell's runs of the searches per second and of each latency percentile, and the
errors of all of them. The history of all of them is
[`results/history.json`](https://github.com/SirCypkowskyy/ExactDocs/blob/develop/packages/exactdocs/evals/results/history.json)
([Refreshing these pages](../method/runs.md#refreshing-these-pages)).

<!-- bench:history-load -->
<div class="bench-history" markdown>

| Date | Server | Transport | In flight | Chunks per version | CPUs | Commit | Searches/s | p50 ms | p95 ms | p99 ms | Errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-01 | SQLite, 1 process | REST | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 19.6 | 46.8 | 92.6 | 100.2 | 0 |
| 2026-12-01 | SQLite, 1 process | REST | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 34.6 | 112.5 | 177.2 | 198.6 | 0 |
| 2026-12-01 | SQLite, 1 process | REST | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 31.0 | 524.5 | 596.8 | 642.6 | 0 |
| 2026-12-01 | SQLite, 1 process | MCP | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 16.6 | 52.9 | 109.2 | 125.4 | 0 |
| 2026-12-01 | SQLite, 1 process | MCP | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 31.0 | 122.6 | 204.2 | 229.8 | 0 |
| 2026-12-01 | SQLite, 1 process | MCP | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 25.6 | 634.1 | 764.4 | 868.5 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | REST | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 12.8 | 54.2 | 162.1 | 176.7 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | REST | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 37.6 | 89.6 | 201.1 | 226.3 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | REST | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 38.0 | 390.2 | 537.3 | 572.4 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | MCP | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 13.8 | 52.5 | 132.9 | 155.5 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | MCP | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 33.8 | 104.3 | 199.0 | 224.4 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | MCP | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 32.0 | 493.4 | 640.8 | 713.6 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | REST | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 14.0 | 57.6 | 139.9 | 159.8 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | REST | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 40.4 | 87.7 | 181.7 | 200.2 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | REST | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 49.4 | 324.6 | 565.4 | 627.9 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | MCP | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 12.8 | 62.4 | 142.8 | 160.7 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | MCP | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 38.8 | 91.5 | 186.9 | 255.6 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | MCP | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 44.0 | 397.1 | 651.5 | 714.5 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | REST | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 13.0 | 60.6 | 146.8 | 166.6 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | REST | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 41.0 | 80.3 | 184.1 | 208.4 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | REST | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 39.0 | 393.1 | 561.6 | 629.5 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | MCP | 1 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 11.6 | 70.2 | 157.4 | 171.1 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | MCP | 4 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 36.2 | 96.3 | 198.3 | 232.7 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | MCP | 16 | 1,100 | 4 | `7d8dcbd` (uncommitted changes) | 39.6 | 413.0 | 687.2 | 768.7 | 0 |

</div>
<!-- /bench -->
