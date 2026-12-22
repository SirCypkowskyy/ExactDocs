# Fast and integration tests

!!! abstract "TL;DR"
    - Pull requests and pushes to `develop` and `main` run the fast checks (#507): parallel jobs
      with no image build. One has a service container: a pull request that changes `packages/`,
      and every push, also runs twelve PostgreSQL scenarios (#860) and the pytest integration
      tests that need only PostgreSQL (#986).
    - Integration tests need a container, a service, the network or a download. pytest marks them
      `integration`, behave tags them `@integration`, and both leave them out by default.
    - `--integration` or `EXACTDOCS_INTEGRATION=1` turns them on. Each then runs when its
      service's `EXACTDOCS_TEST_<NAME>_URL` is set.
    - In CI the others run only when someone starts them by hand (#554), never from a pull
      request, push or tag. Agents never start them.

## The fast checks

The fast checks are the parallel jobs of `ci.yml`:

| Job | What it runs |
|---|---|
| *Lint (ruff, ty, hadolint)* | `ruff format --check`, `ruff check`, `ty check`, hadolint on `deploy/Dockerfile` |
| *pytest (1/6)* … *(6/6)* | `uv run pytest` in six groups of about the same time[^pytest]; each writes its coverage data |
| *behave (1/3)* … *(3/3)* | `uv run behave`, every scenario but the `@integration` ones, the feature files in three groups of about the same time[^behave] |
| *Coding tasks (references pass, other versions fail)* | `just coding-tasks check` (#496): installs each pinned environment of the [coding tasks](../evals/coding-tasks.md) from its lockfile (cached by the lockfiles' hash) and checks that every reference solution passes its hidden tests and every other-version solution fails, naming a forbidden API; no model |
| *PostgreSQL (behave scenarios, pytest)* | on a pull request that touches `packages/` and on every push: twelve `@postgres` scenarios and the pytest integration tests that need only PostgreSQL, on ParadeDB ([below](#the-postgresql-scenarios)) |
| *Python (ruff, ty, pytest, behave)* | waits for the jobs above and fails unless all passed; combines the shards' coverage into one report |
| *Web (biome, fallow, react-doctor, vitest, build)* | the web client |

[^pytest]: Split by [pytest-split](https://github.com/jerry-git/pytest-split) from the durations
    in `.test_durations`; two groups in `self-hosted` mode.

[^behave]: `deploy/behave_shards.py`, from the times in `.behave_durations`; one group in
    `self-hosted` mode.

*Python (ruff, ty, pytest, behave)* is the check branch protection requires. The coverage total is
in the job summary, and the data in the `python-reports` artifact.

No fast check builds the image, and ty reads only `packages/`. So the pytest suite reads every
file under `deploy/`, the workflows and the `justfile` for the ExactDocs modules they import by
name (a `python -c` one-liner, a script, `python -m`). It imports each one and checks that it has
the names taken from it. It also checks that the commands the Dockerfile runs (`exactdocs models
pull`, the default `serve`) are registered
(`packages/exactdocs/tests/ci/test_deploy_references.py`, #929). A move that misses one of these
names fails the pull request instead of the release's image build. Anything else a `RUN` step
does still shows up only when the image is built.

Every pull request also runs `audit.yml` (#784), on GitHub-hosted runners:

| Job | What it runs |
|---|---|
| *Workflow audit (zizmor)* | [zizmor](https://docs.zizmor.sh/) on `.github/workflows` and `.github/actions`; a finding fails the job and is annotated on its line. Fix it, or, when the pattern is intentional, ignore it inline with a reason (`# zizmor: ignore[<audit>] <why>`); a rule ignored for whole files goes in `.github/zizmor.yml` with its reason |
| *Dependency review* | [dependency-review-action](https://github.com/actions/dependency-review-action): a dependency the pull request adds or changes that has a high or critical advisory fails the job; exceptions cover chromadb's server (#622) and orjson's mixed lists (#1056) |

The optional vector clients keep strings and numbers in separate lists, so dependency review
allows [GHSA-gxwc-9pfr-x84p](https://github.com/advisories/GHSA-gxwc-9pfr-x84p).
Review still flags orjson's nested arrays and key cache. Chroma HTTP sends nested vectors and
decodes store responses. The released-memoryview and Pillow ImageMath findings are below
the high severity threshold. [Issue #1056](https://github.com/SirCypkowskyy/ExactDocs/issues/1056)
tracks the fixes and removal of the exception.

### macOS

Every job above runs on Linux. `macos.yml` (#783) runs the default pytest suite, as `just test`
does, on a GitHub-hosted `macos-15` runner with uv's own CPython 3.14 (`UV_PYTHON_PREFERENCE:
only-managed`, see [CONTRIBUTING.md](https://github.com/SirCypkowskyy/ExactDocs/blob/develop/CONTRIBUTING.md)).
Only pull requests changing `.github/workflows/macos.yml` run it. It runs nightly on develop, and on demand:
*Actions → macOS → Run workflow*, or `gh workflow run macos.yml --ref <branch>`. A failed nightly
run opens an issue titled *macOS pytest fails on develop*, or comments on the open one, with a link
to the run that names the failing tests. Timeouts also open or update the issue.
Scheduling and manual dispatch become available once a release brings the workflow to `main`.
Each nightly run uses the workflow from `main` to test `develop`, so later workflow changes
take effect nightly only after the next release. A manual run with `--ref develop` uses that
branch's workflow immediately once dispatch is available.

### The PostgreSQL scenarios

The job *PostgreSQL (behave scenarios, pytest)* runs, on the ParadeDB image `integration.yml` pins
([decision](../decisions/postgres-on-prs.md)):

- the scenarios tagged `@postgres` and not `@pgbouncer` in `postgres.feature` (7),
  `pgvector.feature` (2), `move_to_postgresql.feature` (2) and `pooler.feature` (1);
- then (#986), even after a failed scenario, every pytest integration test whose `integration`
  marker names only `EXACTDOCS_TEST_POSTGRES_URL` and `EXACTDOCS_TEST_PG_SEARCH`: the PostgreSQL
  cases of the adapter contract suites, the move to PostgreSQL, DBOS, and the API tests on
  PostgreSQL (about 980 tests). The pytest plugin `deploy/postgres_tests.py` picks them. It leaves
  out tests that need another server, PgBouncer, Supabase, Docker or the network, and the `eval`
  ones.

- On a pull request it runs them when the diff against the base has any change under
  `packages/` (an added, removed, edited or renamed file), or when git cannot read the base.
  Otherwise the job passes without running them.
- A push to `develop` or `main` and a manual run always run them.
- A change outside `packages/` that affects the run (a lock-only `uv.lock` bump, a new ParadeDB
  digest, an edit to `deploy/postgres_scenarios.py` or `deploy/postgres_tests.py`) is therefore
  first tested on the push to `develop`, or on the next pull request that changes `packages/`.
- A skipped, missing or failed scenario fails the job. `deploy/postgres_scenarios.py` counts
  behave's reports, so a scenario added to these files needs its file's number raised there.
- A failed pytest test fails the job. The plugin refuses to start unless both variables are set,
  and the job sets `EXACTDOCS_REQUIRE_POSTGRES=1`, so none of its tests can skip for want of the
  server. A new test marked `integration.POSTGRES` (or taking `on_postgres`) joins the run with
  nothing to update.
- The job takes 11 to 17 minutes on a GitHub-hosted runner, 9 to 15 of them for pytest (#986),
  and has a 40-minute timeout.
- In `ephemeral` mode the job runs on `ubuntu-24.04`, since Cloud Run has no Docker.

The same run on your machine, with a server from that image:

```bash
export EXACTDOCS_TEST_POSTGRES_URL=postgresql://exactdocs:<password>@127.0.0.1:<port>/exactdocs
export EXACTDOCS_REQUIRE_POSTGRES=1 EXACTDOCS_TEST_PG_SEARCH=1
just bdd-integration --tags='@postgres and not @pgbouncer' --junit --junit-directory=reports/behave \
  $(python3 deploy/postgres_scenarios.py)
python3 deploy/postgres_scenarios.py --check reports/behave
PYTHONPATH=deploy uv run pytest --integration -m "integration and not eval" -p postgres_tests
```

### Durations

- **`.test_durations`** holds the time of every fast test, from a default run with
  `--store-durations`.
- **`.behave_durations`** holds the time of every feature file.
- The shards are balanced by them, and a test or feature they do not know counts as the average.
- Refresh them with `just test-durations` and `just bdd-durations` (and commit them) when many
  tests were added or a shard runs much longer than the others.

## Integration tests

Integration tests are the ones that need a container, a service, the network or a download:

- PostgreSQL (with pg_search, pgvector, PgBouncer, Supabase);
- libSQL servers;
- every search or vector server (Elasticsearch, OpenSearch, Qdrant, Chroma, Redis, MongoDB,
  Milvus, Pinecone, Weaviate, Azure AI Search);
- the default local models.

pytest marks them `integration` and behave tags them `@integration`. Both leave them out by
default, and the run ends saying how many it left out and how to run them.

### How they are marked

Most are marked from what they take, so none is missed by hand
(`packages/exactdocs/tests/fixtures/integration.py`):

- a test on `on_postgres`, or a PostgreSQL case of `SQL_BACKENDS` / `SEARCH_BACKENDS`;
- every server case of `index_backends.BackendCase`.

A behave scenario with a service tag (`@postgres`, `@qdrant` …) must also carry `@integration`, or
the run stops.

Two checks prove the default:

- A test (`tests/ci/test_integration_tests.py`): with every service variable set, a default run
  collects no test that is marked, takes a service fixture or runs on a server case.
- The fast CI jobs set every `EXACTDOCS_TEST_<NAME>_URL` to a port where nothing listens, so a test
  that reached a service without the marker would fail there, not skip.

### Turning them on

| Switch | Where |
|---|---|
| `--integration` | pytest |
| `EXACTDOCS_INTEGRATION=1` | pytest and behave |
| `just test-integration`, `just bdd-integration` | set it |
| `-m integration`, `--tags=@integration` | narrow a run to them |

Then each runs when its service's variable is set, and is skipped, naming the variable, when it is
not. `EXACTDOCS_REQUIRE_<NAME>=1` turns that into an error, as CI does.

```bash
export EXACTDOCS_TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1/postgres  # may create databases
export EXACTDOCS_TEST_MILVUS_URL=$(deploy/milvus-test-server.sh exactdocs-milvus)
just test-integration -m integration           # pytest: only the integration tests
just bdd-integration --tags=@integration       # behave: only the @integration scenarios
```

### Service variables

CI's pinned images are in `.github/workflows/integration.yml`.

| Variable | Service |
|---|---|
| `EXACTDOCS_TEST_POSTGRES_URL`<br/>`EXACTDOCS_TEST_PG_SEARCH=1` | a PostgreSQL role that may create databases and roles; `pg_search` when the server has it (ParadeDB) |
| `EXACTDOCS_TEST_PGBOUNCER_URL` | PgBouncer in transaction mode in front of that server |
| `EXACTDOCS_TEST_SUPABASE_URL` | `deploy/supabase-test-db.sh` |
| `EXACTDOCS_TEST_LIBSQL_URL`, `_AUTH_TOKEN` | `deploy/libsql-test-server.sh` (the index backend) |
| `EXACTDOCS_TEST_LIBSQL_DATABASE_URL`, `_AUTH_TOKEN` | another, empty libSQL server (ExactDocs' own database; the SQLite cases move there) |
| `EXACTDOCS_TEST_MILVUS_URL` | `deploy/milvus-test-server.sh` |
| `EXACTDOCS_TEST_QDRANT_URL` (`_API_KEY`)<br/>`_ELASTICSEARCH_URL`, `_OPENSEARCH_URL`<br/>`_CHROMA_URL`, `_REDIS_URL`<br/>`_MONGODB_URL`, `_PINECONE_URL`<br/>`_WEAVIATE_URL` (`_GRPC_URL`, `_API_KEY`) | the server of that name ([Configuration](../configuration/index.md)) |
| `EXACTDOCS_TEST_AZURE_SEARCH_URL` | a real Azure AI Search service (the manual `azure-search.yml`) |
| `EXACTDOCS_TEST_MODELS_DIR` | the default local models, pulled by `exactdocs models pull` (the manual *Eval* workflow, `eval.yml`) |

## When CI runs them

The jobs are in `integration.yml`:

- the integration pytest and behave suites, with every service above as a container (and the
  ranking suite on Supabase, the persistence suite on libSQL);
- the Docker image build, scan and smoke tests, and the `-ai` and `-local` variants;
- uvx, with the upgrade check and the browser end-to-end test.

One run takes 45 to 60 minutes of runner time, so they run only when someone starts them by hand
(#554), on the branch they pick. The one exception is the twelve
[PostgreSQL scenarios](#the-postgresql-scenarios) above:

| Start | How |
|---|---|
| a manual run of CI with the input `integration` | *Actions → CI → Run workflow*, or `gh workflow run ci.yml --ref <branch> -f integration=true` |
| a manual run of Integration itself, on the same runners as from CI | *Actions → Integration → Run workflow*, or `gh workflow run integration.yml --ref <branch>` |
| a release dry run with the input `integration`, with the Python job on the self-hosted runner, where the eval runs ([Dry run](release-workflow.md#dry-run)) | *Actions → Release → Run workflow*, or `gh workflow run release.yml --ref <branch> -f integration=true` |

!!! warning "Who starts them"
    - No pull request, push or tag starts them, whatever its labels, and a release does not wait
      for them.
    - A maintainer starts them when a change touches PostgreSQL beyond the twelve scenarios (the
      adapter contract tests, PgBouncer, Supabase), an index backend on a server, the Dockerfile,
      the wheel or the end-to-end flow, or before tagging a release that has such changes.
    - Agents never start them.

Locally, `just test --integration` (pytest) and `EXACTDOCS_INTEGRATION=1` (pytest and behave) run
the same tests against the services you start, as above.
