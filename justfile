# ExactDocs task runner. `just` lists recipes; `just check` runs everything CI runs.
# Requires: uv, Node 26 + pnpm 12, Docker (for docker-*). Recipes are bash; on Windows they run
# in Git Bash at its default install path (plain `bash` there is usually WSL's).

set shell := ["bash", "-euo", "pipefail", "-c"]
set windows-shell := ["C:/Program Files/Git/bin/bash.exe", "-euo", "pipefail", "-c"]
set dotenv-load := true

image := "exactdocs:build"
web := "web"

# List recipes
default:
    @just --list --unsorted

# ---------------------------------------------------------------- setup

# Install Python (all groups) and web dependencies
setup:
    uv sync --all-groups
    cd {{ web }} && pnpm install

# ---------------------------------------------------------------- run

# Backend with auto-reload on :3000 (API, /mcp, and the UI if it was built)
[positional-arguments]
serve *args:
    uv run exactdocs serve --reload "$@"

# MCP over stdio, as an agent would launch it
serve-stdio:
    uv run exactdocs serve --stdio

# Vite dev server on :5173, proxying /api and /mcp to :3000
web-dev:
    cd {{ web }} && pnpm dev

# Backend and web dev server together (Ctrl+C stops both)
dev:
    trap 'kill 0' EXIT; uv run exactdocs serve --reload & (cd {{ web }} && pnpm dev) & wait

# New Alembic revision in the one history owned by bootstrap: `just migration "add jobs table"`
migration message:
    uv run alembic -c packages/exactdocs/alembic.ini revision -m "{{ message }}"

# ---------------------------------------------------------------- quality

# Format Python and web code
fmt:
    uv run ruff format .
    uv run ruff check --fix .
    cd {{ web }} && pnpm format

# Lint without changing files (ruff, ty, biome, fallow, react-doctor)
lint:
    uv run ruff format --check .
    uv run ruff check .
    uv run ty check
    cd {{ web }} && pnpm lint

# Python tests: unit, in-process integration, architecture (pass extra pytest args; `just test -m eval`: the slow eval tests)
[positional-arguments]
test *args:
    uv run pytest "$@"

# Python tests with the integration tests too: they need PostgreSQL, a search or vector server, Docker or the network, each named by an EXACTDOCS_TEST_<NAME>_URL (docs/releasing/tests.md); `just test-integration -m integration`: only them
[positional-arguments]
test-integration *args:
    uv run pytest --integration "$@"

# Refresh .test_durations, which CI's pytest shards are balanced by (the default suite, timed)
test-durations:
    uv run pytest --store-durations --clean-durations -q

# Report source architecture debt without suppressing existing checks
arch-report:
    uv run python packages/exactdocs/tests/architecture/report_modules.py
    cd {{ web }} && node scripts/architecture.mjs

# Check the snapshot offline. Add --base <commit> to also enforce the ratchet.
[positional-arguments]
arch-debt *args: arch-report
    uv run python packages/exactdocs/tests/architecture/check_debt.py "$@"

# Look for anything a move of top-level Python statements would not do: `just prove-move --base origin/develop`
[positional-arguments]
prove-move *args:
    uv run python packages/exactdocs/tests/architecture/prove_move.py "$@"

# Architecture rules only (ArchUnitPython)
arch:
    uv run pytest packages/exactdocs/tests/architecture -q

# Compare the offline results of two trusted local commits with the current fixture
compare-revisions base head="HEAD":
    uv run --frozen python packages/exactdocs/tests/fixtures/compare_revisions.py {{quote(base)}} {{quote(head)}}

# Acceptance scenarios (behave); e.g. `just bdd packages/exactdocs/features/search.feature`
[positional-arguments]
bdd *args:
    uv run behave "$@"

# Refresh .behave_durations, which CI's behave shards are balanced by (every scenario but the @integration ones, timed)
bdd-durations:
    rm -rf reports/behave-durations
    uv run behave --format=progress --junit --junit-directory=reports/behave-durations
    uv run python deploy/behave_shards.py --store reports/behave-durations

# Acceptance scenarios with the @integration ones too (their services: docs/releasing/tests.md); `just bdd-integration --tags=@integration`: only them
[positional-arguments]
bdd-integration *args:
    EXACTDOCS_INTEGRATION=1 uv run behave "$@"

# Retrieval eval suite (runs on releases, not in CI): modes compared on the fixture docs repository (docs/evals/suite.md); `just eval --help`
[positional-arguments]
eval *args:
    uv run python packages/exactdocs/evals/run_retrieval_eval.py "$@"

# Golden set: fetch the pinned corpus and check every case's sections exist (docs/evals/golden-set.md)
[positional-arguments]
golden-validate *args:
    uv run python packages/exactdocs/evals/run_golden.py validate "$@"

# Golden set: fetch and import every pinned version with the real importer; records the commits
[positional-arguments]
golden-import *args:
    uv run python packages/exactdocs/evals/run_golden.py import "$@"

# Golden set: draw the tuning and held-out split again and record it in evals/golden/split.yaml (docs/evals/golden-set.md)
[positional-arguments]
golden-split *args:
    uv run python packages/exactdocs/evals/run_golden.py split "$@"

# Golden set review: `sample` draws the seeded review sample and its sheet, `checks` measures the whole set's wording, `summary` (docs/evals/golden-set.md)
[positional-arguments]
golden-review *args:
    uv run python packages/exactdocs/evals/run_golden_review.py "$@"

# Ingestion benchmark: chunking configurations measured on the golden corpus, with BM25 recall (docs/evals/ingestion.md)
[positional-arguments]
ingestion-bench *args:
    uv run python packages/exactdocs/evals/run_ingestion_bench.py "$@"

# Write-turn benchmark: the fixture imported as 1, 2 and 4 libraries at once, on SQLite and on PostgreSQL (`--postgres-url`), with each import's wait for the shared write turn (docs/benchmark/ingestion/write-turns.md); arguments are passed on as given, quotes kept
[positional-arguments]
write-turn-bench *args:
    uv run python packages/exactdocs/evals/run_write_turn_bench.py "$@"

# Retrieval benchmark: modes, models, rerankers and chunking measured on the golden set (docs/evals/retrieval-benchmark.md)
[positional-arguments]
retrieval-bench *args:
    uv run python packages/exactdocs/evals/run_retrieval_bench.py "$@"

# Retrieval grid: chunking, context and embedding variants and plain baselines on the golden set, resumable (docs/evals/retrieval-grid.md)
[positional-arguments]
retrieval-grid *args:
    uv run python packages/exactdocs/evals/run_retrieval_grid.py "$@"

# Retrieval variants: eval-only changes to the default search (query, tokens, weights, rerankers, fusion, result size), each tested against it on one part of the golden set (docs/evals/retrieval-variants.md)
[positional-arguments]
retrieval-variants *args:
    uv run python packages/exactdocs/evals/run_retrieval_variants.py "$@"

# Text scorer: calibrate scoring from a result's text against chunk-ID scoring on BM25 (docs/evals/text-scoring.md)
[positional-arguments]
text-bench *args:
    uv run python packages/exactdocs/evals/run_text_bench.py "$@"

# Grounded Docs (never in CI): a pinned docs-mcp-server indexes the golden corpus, answers the golden set, scored next to ExactDocs' BM25 (docs/evals/grounded-docs.md); needs Node.js 22
[positional-arguments]
grounded-bench *args:
    uv run python packages/exactdocs/evals/run_grounded_bench.py "$@"

# Context7 (never in CI): its REST API answers the golden set where it serves the pinned versions, scored next to ExactDocs' BM25 (docs/evals/context7.md); needs CONTEXT7_API_KEY, or --from-cache
[positional-arguments]
context7-bench *args:
    uv run python packages/exactdocs/evals/run_context7_bench.py "$@"

# Agent benchmark (never in CI): an agent with no docs, or with only the MCP tools of ExactDocs, Context7 or Grounded Docs, answers the golden set (docs/evals/agent-bench.md); `just agent-bench run --offline`
[positional-arguments]
agent-bench *args:
    uv run python packages/exactdocs/evals/run_agent_bench.py "$@"

# Version-pinned coding tasks (docs/evals/coding-tasks.md): `list`, `prepare`, `check` (CI: every reference passes, every other-version solution fails; no model), `run` (agents, never in CI)
[positional-arguments]
coding-tasks *args:
    uv run python packages/exactdocs/evals/run_coding_tasks.py "$@"

# Coding-agent CLIs (never in CI): Claude Code, Codex, Gemini CLI and OpenCode run headless in containers on the coding tasks and golden questions, with and without a docs MCP server (docs/evals/harnesses.md); needs Docker
[positional-arguments]
harness-bench *args:
    uv run python packages/exactdocs/evals/run_harness_bench.py "$@"

# Search load benchmark (never in CI): searches/s and latency over REST and MCP on one SQLite process and on 1, 2 and 4 PostgreSQL processes (docs/evals/load.md); PostgreSQL needs --postgres-url or EXACTDOCS_TEST_POSTGRES_URL
[positional-arguments]
load-bench *args:
    uv run python packages/exactdocs/evals/run_load_bench.py "$@"

# Benchmark pages (docs/benchmark/): refill their tables from evals/results/*.json and the golden set; `--check` fails when one is out of date
[positional-arguments]
bench-pages *args:
    uv run python packages/exactdocs/evals/run_bench_pages.py "$@"

# Web unit tests (vitest)
web-test:
    cd {{ web }} && pnpm test

# Regenerate web/openapi.json from the app, then the web's TypeScript types from it (commit both)
api:
    uv run python -c "import tempfile; from pathlib import Path; from exactdocs.bootstrap.container import Container; from exactdocs.bootstrap.http import create_app; from exactdocs.bootstrap.serving.rest import v1_openapi_json; from exactdocs.bootstrap.settings import Settings; print(v1_openapi_json(create_app(Container.build(Settings(data_dir=Path(tempfile.mkdtemp()))))), end='')" > {{ web }}/openapi.json
    cd {{ web }} && pnpm gen:api

# Regenerate each domain's README.md from its package docstrings (commit them; CI checks)
readmes:
    uv run python packages/exactdocs/tests/architecture/write_readmes.py

# Regenerate docs/schemas/exactdocs.sources.schema.json from the sources file's model (commit it)
sources-schema:
    uv run python -c "import json; from exactdocs.ingestion.dtos import sources_json_schema; print(json.dumps(sources_json_schema(), indent=2))" > docs/schemas/exactdocs.sources.schema.json

# Everything CI runs, in CI order
check: lint arch-debt test bdd web-test web-build docs-build

# ---------------------------------------------------------------- build

# Production build of the web UI into web/dist
web-build:
    cd {{ web }} && pnpm build

# Wheels + sdists for both packages, UI bundled; version from git unless given: `just build 0.2.0`
build version="": web-build
    rm -rf packages/exactdocs/src/exactdocs/_web dist
    cp -r {{ web }}/dist packages/exactdocs/src/exactdocs/_web
    if [ -n "{{ version }}" ]; then export UV_DYNAMIC_VERSIONING_BYPASS="{{ version }}"; fi;       uv build --all-packages --out-dir dist

# Build the Docker image for the local platform: variant base, ai or local (tag exactdocs:build, -ai, -local)
docker-build version="0.0.0.dev0" variant="base":
    docker build -f deploy/Dockerfile --target {{ variant }} --build-arg VERSION={{ version }} \
      -t {{ image }}{{ if variant == "base" { "" } else { "-" + variant } }} .

# Check a built variant's size budget, packages and models, as CI does (docs/releasing/images.md)
docker-check variant="base":
    python3 deploy/check_artifacts.py image {{ image }}{{ if variant == "base" { "" } else { "-" + variant } }} {{ variant }}

# Run the local image on :3000 with a named data volume, hardened like CI and the Team compose example
docker-run: docker-build
    docker run --rm -it -p 3000:3000 -v exactdocs-data:/data --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges {{ image }}

# ---------------------------------------------------------------- docs

# Live preview of the documentation site on :8000
docs:
    uv run --only-group docs zensical serve

# Build the documentation site into site/ (strict, like CI)
docs-build:
    pnpm --dir deploy/mermaid-check install --frozen-lockfile
    pnpm --dir deploy/mermaid-check check
    uv run --only-group docs zensical build --clean --strict

# ---------------------------------------------------------------- repo

# Sync GitHub labels from .github/labels.yml
labels:
    .agents/skills/working-on-issues/scripts/sync-labels.sh

# Show whether an issue can be claimed (see .agents/skills/claiming-issues)
issue-status number:
    .agents/skills/claiming-issues/scripts/status.sh {{ number }}

# Tag a release on the current branch after checks: `just release 0.2.0` (main) or `0.2.0.dev1` (develop)
release version: check
    case "{{ version }}" in *.dev*) want=develop ;; *) want=main ;; esac;       branch=$(git rev-parse --abbrev-ref HEAD);       [ "$branch" = "$want" ] || { echo "v{{ version }} must be tagged on $want, not $branch" >&2; exit 1; };       git fetch origin "$want" --quiet;       [ "$(git rev-parse HEAD)" = "$(git rev-parse "origin/$want")" ] || { echo "local $want differs from origin/$want" >&2; exit 1; }
    git tag -a "v{{ version }}" -m "v{{ version }}"
    git push origin "v{{ version }}"
    @echo "Release workflow: gh run list --workflow release.yml --limit 1"

# Remove build outputs and caches
clean:
    rm -rf dist site reports {{ web }}/dist packages/exactdocs/src/exactdocs/_web .pytest_cache .ruff_cache

# Browser end-to-end test against `uv run exactdocs serve` (builds the UI into the package first)
e2e: web-build
    rm -rf packages/exactdocs/src/exactdocs/_web
    cp -r {{ web }}/dist packages/exactdocs/src/exactdocs/_web
    cd e2e && pnpm install --frozen-lockfile && pnpm exec playwright install chromium
    uv run python e2e/run.py

# Screenshots of the README and the docs from the real UI, light and dark, into docs/assets/screenshots/ (e2e/screenshots.py)
[positional-arguments]
screenshots *args: web-build
    rm -rf packages/exactdocs/src/exactdocs/_web
    cp -r {{ web }}/dist packages/exactdocs/src/exactdocs/_web
    cd e2e && pnpm install --frozen-lockfile && pnpm exec playwright install chromium
    uv run python e2e/screenshots.py "$@"

# Record the scenes of the walkthrough videos from the running product: all videos, or the ones named (e2e/videos.py)
[positional-arguments]
videos-record *args: web-build
    rm -rf packages/exactdocs/src/exactdocs/_web
    cp -r {{ web }}/dist packages/exactdocs/src/exactdocs/_web
    cd e2e && pnpm install --frozen-lockfile && pnpm exec playwright install chromium
    uv run python e2e/videos.py "$@"

# Render the recorded walkthrough videos and their captions into videos/out/, for YouTube (videos/README.md); needs ffmpeg
[positional-arguments]
videos *args:
    cd videos && pnpm install --frozen-lockfile && node render.ts "$@"
