# Write turns

How much of an import's time waits for the shared write turn (#700).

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
