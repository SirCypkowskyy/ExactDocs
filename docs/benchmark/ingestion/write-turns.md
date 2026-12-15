# Write turns

!!! abstract "TL;DR"
    - Measures how much of an import's time waits for the one write turn that every writing
      transaction takes, with 1, 2 and 4 libraries importing at once, on SQLite and on PostgreSQL
      (#700).
    - Alone, an import spends 4% (SQLite) to 7% (PostgreSQL) of its time in that wait. This is the
      cost of asking for the turn, since nothing else wants it.
    - With 2 at once (what one server's job queue runs), the wait is 16% on both databases. With 4
      at once (two servers or more, PostgreSQL only in practice), it is 21% on SQLite and 30% on
      PostgreSQL.
    - On a tiny local corpus and a shared 4-CPU machine, these numbers do not justify per-library
      write keys yet. [What they say](#what-they-say) explains why.

## What it measures

Storing, activating and indexing a version take turns on one write lock: SQLite's single writer,
or PostgreSQL's `WRITE_LOCK` advisory lock
([Persistence](../../architecture/persistence.md#turn-taking)). The code that takes the turn
(`bootstrap/storage/write_turns.py`) records two times for each writing transaction, as histograms and on
a `database.write_turn` span ([Telemetry](../../architecture/telemetry.md#write-turns)):

- the **wait**, from asking for the turn to holding it;
- the **hold**, from holding it to asking for the commit or rollback.

The benchmark imports the [fixture docs repository](https://github.com/SirCypkowskyy/ExactDocs/tree/develop/packages/exactdocs/tests/fixtures/docs-repo)
(three versions, one after the other) as 1, 2 and 4 different libraries at once. It uses no
network and no model.

- Each library imports in a process of its own, as several servers sharing one database would.
  Every process of a round starts its import at the same moment.
- An import's wait and hold are the sums over the `database.write_turn` spans under its own span.
  Its total is the wall-clock time of its three versions.
- Each level runs several rounds, each on a fresh database: a new SQLite file, or a new
  PostgreSQL database that is dropped afterwards.

```bash
just write-turn-bench                                       # SQLite; PostgreSQL is skipped
just write-turn-bench --postgres-url postgresql://postgres@127.0.0.1:5432/postgres --rounds 5 \
  --out packages/exactdocs/evals/results                    # the recorded run; then bench-pages
```

The PostgreSQL role must be allowed to create databases. `EXACTDOCS_TEST_POSTGRES_URL`, as the
tests use, works in place of `--postgres-url`. The report is `write-turns.json`, with every import
of every round, and a Markdown summary.

## The recorded run

<!-- bench:write-turns -->
- Started 2026-12-01T20:44:15+00:00; ExactDocs `0.0.0.post222.dev0+7ccfa95` at `7efa92816da4`.
- Linux x86_64, 4 CPUs, 15.7 GiB of memory, Python 3.14.6; a cloud container shared with other agents running builds and tests; PostgreSQL 16 is a private cluster with default settings on the same machine.
- Databases: sqlite 3.53.1, postgresql 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1).
- Each import: the fixture docs repository (packages/exactdocs/tests/fixtures/docs-repo): versions v1.3.0, v1.4.0, next, one after the other, every heading a chunk. Each level ran 5 times, on a fresh database each time; one process per library.

| database | at once | imports | total (s) | waiting (s) | holding (s) | waiting share (min to max) | holding share | turns | longest wait (s) |
|---|---|---|---|---|---|---|---|---|---|
| sqlite 3.53.1 | 1 | 5 | 0.54 | 0.02 | 0.09 | 3.6% (3.2% to 4.1%) | 15.6% | 51 | 0.00 |
| sqlite 3.53.1 | 2 | 10 | 0.53 | 0.09 | 0.07 | 16.4% (6.8% to 20.1%) | 13.4% | 51 | 0.08 |
| sqlite 3.53.1 | 4 | 20 | 0.80 | 0.18 | 0.08 | 21.3% (6.3% to 32.2%) | 9.1% | 51 | 0.14 |
| postgresql 16.15 | 1 | 5 | 0.85 | 0.04 | 0.14 | 6.6% (3.4% to 7.2%) | 20.1% | 51 | 0.00 |
| postgresql 16.15 | 2 | 10 | 0.74 | 0.14 | 0.13 | 16.5% (14.0% to 21.0%) | 15.5% | 51 | 0.03 |
| postgresql 16.15 | 4 | 20 | 1.51 | 0.46 | 0.16 | 30.1% (20.6% to 37.3%) | 9.9% | 51 | 0.07 |

Medians over the imports of each level. *Waiting* and *holding* are the sums of the import's write turns (the `database.write_turn` spans under it); the shares are of the import's total time.
<!-- /bench -->

## What they say

- **Alone, the wait is the cost of asking.** An import takes 51 turns. When nothing else wants the
  turn, they wait 0.02 s in all on SQLite (one `BEGIN IMMEDIATE` each) and 0.04 s on PostgreSQL
  (`SET LOCAL lock_timeout`, the advisory lock, and the reset, each a round trip). That is the
  floor the other levels are compared with.
- **Two imports at once wait for each other.** The median share goes from 3.6% to 16.4% on
  SQLite, and from 6.6% to 16.5% on PostgreSQL: 12.8 and 9.9 points of each import's time go to
  waiting for the other import's turns. One server runs two jobs at once, each of a different
  library, so this is what one instance sees.
- **Four imports at once wait more on PostgreSQL than on SQLite.** The median wait is 30% on
  PostgreSQL and 21% on SQLite. The longest single wait stays under 0.15 s, far from the 30 s
  limit. On PostgreSQL an import waited 0.46 s of 1.51 s. That is close to the three other imports'
  holds together (3 × 0.16 s): nearly all of their holds fell inside this import's waits, so its
  writes were all but fully serialized behind theirs.
- **Holding stays a small share.** Each turn is held for about 2 to 3 ms, 9% to 20% of an
  import's time. The rest is reading the repository, parsing and chunking, outside any turn.

### Per-library write keys

A key per library would let imports of different libraries write at the same time on PostgreSQL.
On SQLite it changes nothing, because the file has one writer. What it could save is at most the
wait beyond the alone floor:

- with 2 imports at once, about 10 points (9.9) on PostgreSQL. SQLite's 12.8 would stay;
- with 4 at once on PostgreSQL, about 0.42 s of 1.51 s, which is just over a quarter.

That is not enough to file the change now:

- **The corpus is small and local.** These imports take half a second to a second and a half,
  from a repository on the same disk. A real import also fetches its repository and reads far more
  files, and all of that happens outside the turn. The share of its time spent waiting would be
  smaller.
- **Four at once needs several servers.** One server runs two jobs at once, so 4 imports at once
  means two or more servers on PostgreSQL. With one server, at most about 10 points (9.9) could
  be saved.
- **The machine was shared.** Four importing processes and the PostgreSQL server ran on 4 CPUs,
  next to other agents' builds and tests. A holder that is descheduled while it holds the turn
  makes everyone behind it wait longer, so CPU contention inflates holds and waits. Per-library keys
  would not remove that contention. With 4 at once, single imports spread from 6% to 32% waiting on
  SQLite and from 21% to 37% on PostgreSQL, and the totals alone and with 2 at once are within each
  other's noise.

What would change the verdict is the same measurement on a real instance. With telemetry on,
`exactdocs.write_turn.wait` beside `exactdocs.job.duration`
([Observability](../../deployment/observability.md#prometheus-metrics)) shows how much of its
imports' time waits for the turn. If several servers on PostgreSQL see shares like the 4-at-once
row above, per-library keys are worth a separate issue.
