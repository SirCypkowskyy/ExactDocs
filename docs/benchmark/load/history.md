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
| 2026-12-01 | SQLite, 1 process | REST | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 18.2 | 48.3 | 95.9 | 107.9 | 0 |
| 2026-12-01 | SQLite, 1 process | REST | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 36.4 | 107.8 | 172.6 | 187.9 | 0 |
| 2026-12-01 | SQLite, 1 process | REST | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 31.4 | 530.2 | 597.7 | 632.8 | 0 |
| 2026-12-01 | SQLite, 1 process | MCP | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 18.4 | 47.4 | 98.0 | 106.1 | 0 |
| 2026-12-01 | SQLite, 1 process | MCP | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 32.2 | 121.1 | 185.2 | 199.4 | 0 |
| 2026-12-01 | SQLite, 1 process | MCP | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 28.4 | 574.7 | 666.2 | 687.8 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | REST | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 12.0 | 59.3 | 159.3 | 173.8 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | REST | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 35.6 | 100.7 | 208.9 | 228.8 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | REST | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 33.0 | 451.9 | 700.6 | 803.1 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | MCP | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 11.2 | 66.8 | 161.8 | 189.0 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | MCP | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 32.6 | 111.4 | 215.9 | 250.3 | 0 |
| 2026-12-01 | PostgreSQL, 1 process | MCP | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 30.4 | 526.2 | 662.1 | 699.1 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | REST | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 13.2 | 53.8 | 150.5 | 171.5 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | REST | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 40.8 | 82.9 | 177.1 | 196.7 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | REST | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 49.8 | 317.1 | 516.4 | 575.0 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | MCP | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 13.0 | 57.6 | 152.4 | 161.1 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | MCP | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 37.4 | 88.0 | 196.1 | 218.7 | 0 |
| 2026-12-01 | PostgreSQL, 2 processes | MCP | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 46.2 | 350.1 | 538.4 | 613.9 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | REST | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 12.8 | 65.0 | 157.7 | 176.5 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | REST | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 40.0 | 83.9 | 187.5 | 223.3 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | REST | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 41.4 | 372.7 | 644.2 | 700.9 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | MCP | 1 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 11.4 | 71.5 | 166.7 | 184.5 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | MCP | 4 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 32.6 | 109.2 | 250.1 | 272.1 | 0 |
| 2026-12-01 | PostgreSQL, 4 processes | MCP | 16 | 1,100 | 4 | [`57d7e93`](https://github.com/SirCypkowskyy/ExactDocs/commit/57d7e935f94c16231db7d9c0d080a4ce4743f7b3) | 40.8 | 373.4 | 664.1 | 759.9 | 0 |

</div>
<!-- /bench -->
