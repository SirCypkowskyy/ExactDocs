"""Steps for the search load benchmark (packages/exactdocs/evals/load_bench): run in-process, as
`just load-bench` runs it, on a tiny corpus, with real `exactdocs serve` processes on loopback.
"""

import os
import re
import shutil
import tempfile
from pathlib import Path

from behave import then, when
from behave.runner import Context

from load_bench.cli import POSTGRES_VARIABLE, main
from load_bench.report import LoadReport

TINY_VERSIONS = 4
"""Two libraries of two versions."""
TINY = [
    "--libraries", "2", "--versions", "2", "--articles", "4", "--sections", "3",
    "--queries", "20", "--concurrency", "1,2", "--warmup", "0.2", "--duration", "0.5",
    "--repeats", "1", "--note", "a tiny run in the acceptance suite",
]  # fmt: skip


def _run(context: Context, *extra: str) -> None:
    out = Path(tempfile.mkdtemp(prefix="exactdocs-load-bench-out-"))
    context.add_cleanup(shutil.rmtree, out, ignore_errors=True)
    assert main([*TINY, "--out", str(out), *extra]) == 0
    context.report = LoadReport.model_validate_json((out / "load.json").read_text("utf-8"))
    context.summary = (out / "load.md").read_text("utf-8")


@when("the load benchmark runs on a tiny corpus without a PostgreSQL server")
def step_run_sqlite(context: Context) -> None:
    saved = os.environ.pop(POSTGRES_VARIABLE, None)
    if saved is not None:
        context.add_cleanup(os.environ.__setitem__, POSTGRES_VARIABLE, saved)
    _run(context)


@when("the load benchmark runs on a tiny corpus with a PostgreSQL server and 1 and 2 processes")
def step_run_postgres(context: Context) -> None:
    _run(context, "--postgres-url", os.environ[POSTGRES_VARIABLE], "--processes", "1,2")


def _cells(report: LoadReport) -> set[tuple[str, int, str, int]]:
    return {
        (s.database, s.processes, c.transport, c.concurrency)
        for s in report.servers
        for c in s.cells
    }


@then(
    "it reports searches per second and p50, p95 and p99 latency for one SQLite process "
    "over REST and MCP"
)
def step_sqlite_cells(context: Context) -> None:
    report: LoadReport = context.report
    assert _cells(report) == {
        ("sqlite", 1, transport, n) for transport in ("rest", "mcp") for n in (1, 2)
    }
    for c in report.servers[0].cells:
        assert c.rate > 0, c
        assert c.p50_ms is not None, c
        assert c.p95_ms is not None, c
        assert c.p99_ms is not None, c
        assert c.p50_ms <= c.p95_ms <= c.p99_ms, c
    assert "| SQLite, 1 process | 2 |" in context.summary, context.summary


@then("every search answered and the checked queries found something")
def step_no_errors(context: Context) -> None:
    for server in context.report.servers:
        assert all(c.errors == 0 for c in server.cells), server
        found, _, asked = server.found.partition(" of ")
        assert found == asked, server.found


@then("it says PostgreSQL was skipped because no server was given")
def step_skipped(context: Context) -> None:
    report: LoadReport = context.report
    assert report.postgres_version is None
    assert any("PostgreSQL: no URL given" in s for s in report.skipped), report.skipped
    assert "Skipped: PostgreSQL: no URL given" in context.summary


@then(
    "the report names the machine, the database versions, the corpus size and the ExactDocs commit"
)
def step_conditions(context: Context) -> None:
    report: LoadReport = context.report
    assert report.machine.cpus >= 1, report.machine
    assert report.machine.memory_gb > 0, report.machine
    assert re.fullmatch(r"\d+\.\d+\.\d+", report.sqlite_version), report.sqlite_version
    assert report.corpus_size.versions == TINY_VERSIONS, report.corpus_size
    assert report.corpus_size.chunks_per_version > 0, report.corpus_size
    assert re.fullmatch(r"[0-9a-f]{40}(-dirty)?", report.exactdocs_commit), report.exactdocs_commit
    assert "a tiny run in the acceptance suite" in context.summary


@then("it reports one SQLite process and 1 and 2 PostgreSQL processes over REST and MCP")
def step_postgres_cells(context: Context) -> None:
    report: LoadReport = context.report
    assert {(s.database, s.processes) for s in report.servers} == {
        ("sqlite", 1),
        ("postgres", 1),
        ("postgres", 2),
    }
    assert all(c.errors == 0 and c.rate > 0 for s in report.servers for c in s.cells)
    assert report.postgres_version, report
    assert not report.skipped, report.skipped


@then("PostgreSQL's full-text search or pg_search answered")
def step_engine(context: Context) -> None:
    engines = {s.search_engine for s in context.report.servers if s.database == "postgres"}
    assert engines, context.report
    assert engines <= {"postgres_fts", "pg_search"}, engines
