# PostgreSQL scenarios on changes to packages

!!! abstract "TL;DR"
    - A pull request that changes anything under `packages/` runs twelve PostgreSQL scenarios on
      ParadeDB, and so does every push to `develop` and `main`. The job is part of the required
      Python check.
    - Since #986 the same job also runs the pytest integration tests that need only PostgreSQL
      (and `pg_search`), about 980 of them.
    - This reverses #554 for these scenarios and tests only. PgBouncer, the other services, the
      images and the end-to-end jobs still run only when a maintainer starts them.
    - A skipped, missing or failed scenario fails the pull request, and so does a failed test.

| | |
|---|---|
| **Status** | Accepted, 2026-12-13; pytest's PostgreSQL tests added 2026-12-21 (#986) |
| **Scope** | `ci.yml`, job *PostgreSQL (behave scenarios, pytest)* |
| **Issue** | Refs #860, under #802, and #986; reverses #554 in part |
| **Decided by** | The owner, 2026-12-13 |

## Context

#554 took every integration test off pull requests. One run of `integration.yml` takes 45 to 60
minutes of runner time, and on 24 November labelled pull requests queued behind each other for
hours. Since then a change that could affect PostgreSQL was checked only if someone ran the
scenarios on their own machine. In #856 the reviewer ran the two pgvector scenarios by hand while
the pull request's Integration job was skipped.

The work under #802 moves wiring inside `packages/`. Several server processes share one
PostgreSQL database, and a wiring change anywhere in `packages/` can change what they see. The
SQLite tests of the fast jobs do not show that.

## Decision

CI runs the scenarios tagged `@postgres` and not `@pgbouncer` in four feature files:

| Feature file | Scenarios | What they cover |
|---|---|---|
| `postgres.feature` | 7 | Two processes on one database, sign-in throttling across processes, DBOS in the same database, ranking on `pg_search` and on PostgreSQL full-text search |
| `pgvector.feature` | 2 | The vector store on pgvector, and a database without it |
| `move_to_postgresql.feature` | 2 | Moving a SQLite instance to PostgreSQL |
| `pooler.feature` | 1 | A direct session gets no pooler warning |

**When they run.** On a pull request the job compares the tested tree with the base commit, under
`packages/` only. An added, removed or edited file there runs the scenarios, and so does either
side of a rename, and a base commit git cannot read. There is no selector by feature or domain,
because every domain keeps tables in that database and bootstrap wires them all.

A push to `develop` or `main` and a manual run always run them, whatever changed. CI cancels a
run when a newer push arrives, so a diff against the commit before the push would miss the
changes of a push whose run was cancelled.

**What fails.** The job sets `EXACTDOCS_REQUIRE_POSTGRES=1`, so a scenario without the server is
an error. behave exits 0 when a scenario is skipped, so `deploy/postgres_scenarios.py` then counts
behave's reports: each file must hold exactly its number of passed scenarios. A new scenario in
one of these files fails the job until its number is raised there.

**The server** is the ParadeDB image `integration.yml` pins by digest, with the same account and
health check. A test keeps the two definitions the same.

**pytest's PostgreSQL tests (#986).** The review of #985 found that the tests of the move to
PostgreSQL ran in no pull request's CI: rollback after a failed copy, the emptiness re-check
under the migration lock, the refusals, the pgvector copy, integers past 2^31, the check of ids,
types and sequences. The two move scenarios above cover only the happy path and one refusal. So
after the scenarios, and also when one failed, the job runs every pytest integration test whose
`integration` marker names only `EXACTDOCS_TEST_POSTGRES_URL` and `EXACTDOCS_TEST_PG_SEARCH`.
Those two are what this ParadeDB provides. The PostgreSQL cases of the adapter contract suites
are among them, since they are marked the same way, and so are DBOS and the API tests on
PostgreSQL. The pytest plugin `deploy/postgres_tests.py` deselects every other test, refuses to
start unless both variables are set, and fails a run that keeps none. With
`EXACTDOCS_REQUIRE_POSTGRES=1`, none of the kept tests can skip for want of the server. A test
newly marked for PostgreSQL joins the run with nothing to update. The selection is by marker,
not by file, for the same reason as the scenarios': every domain keeps tables in that database.

**Runners.** The job follows `RUNNER_MODE`, except in `ephemeral` mode: Cloud Run has no Docker,
so it runs on `ubuntu-24.04` there. A fork's pull request runs it on `ubuntu-24.04` too. The job
uses no secret.

**What stays on demand** (#554):

- the `@pgbouncer` scenario, which needs a second service;
- the load benchmark's PostgreSQL scenario, which is tagged `@postgres` but measures throughput;
- pytest's tests of PgBouncer and Supabase, and those that need another server, Docker or the
  network;
- every other job of `integration.yml`.

## Consequences

- A change to `packages/` costs one more job. On a GitHub-hosted runner it took between two and
  two and a half minutes in the runs on #866: about 20 seconds to start ParadeDB, 5 to install
  from the cache and 90 to 110 for the scenarios. The self-hosted VMs were not measured, since
  `RUNNER_MODE` was `hybrid`.
- The pytest tests (#986) made the job 11 to 17 minutes long on a GitHub-hosted runner, up from
  two to two and a half. In three runs on #1009 the pytest step took 9 min 10 s, 9 min 9 s and
  14 min 34 s (977 passed, 6 skipped by their own `skipif`, 1 xfail, of 984 selected). The
  slowest other job (behave) took about 9 to 10 minutes, so this job now sets the end of a pull
  request's CI. Its timeout went from 20 to 40 minutes, the pytest shards' timeout, since the
  2-vCPU VMs were not measured.
- A pull request that changes nothing under `packages/` still starts the job and its ParadeDB
  container. It reads the diff and ends without installing anything, which by the step times of
  those runs is about half a minute.
- Some changes outside `packages/` affect the run and are not tested on their own pull request: a
  `uv.lock` bump that touches no package file, a new ParadeDB digest, an edit to
  `deploy/postgres_scenarios.py` or `deploy/postgres_tests.py`, or to the job itself. A failure
  they cause shows on the push to `develop` after the merge, or on the next pull request that
  changes `packages/`.
- For these twelve scenarios nobody has to ask for an integration run. For everything else the
  rule of #554 stands: a maintainer starts it, an agent never does.
- To run them locally, start ParadeDB and set the variables as in
  [Fast and integration tests](../releasing/tests.md#the-postgresql-scenarios).
