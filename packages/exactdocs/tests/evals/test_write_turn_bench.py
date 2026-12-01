"""The write-turn benchmark (#700): the summary from a report, and a small real run.

The run imports the fixture docs repository as two libraries at once, each in its own process,
on SQLite (PostgreSQL's run is an integration test); nothing needs the network or a model.
"""

from pathlib import Path

import psycopg
from sqlalchemy.engine import make_url

import integration
from databases import ADMIN_URL
from retrieval_eval.write_turn_bench import (
    ImportRun,
    Machine,
    WriteTurnReport,
    main,
    page_block,
    run,
    table,
)


def _run(level: int, total: float, wait: float, hold: float) -> ImportRun:
    return ImportRun(
        database="sqlite",
        level=level,
        round=1,
        library=f"/bench/library-{level}",
        total_seconds=total,
        wait_seconds=wait,
        hold_seconds=hold,
        turns=50,
        longest_wait_seconds=wait / 10,
    )


def _report(imports: list[ImportRun]) -> WriteTurnReport:
    return WriteTurnReport(
        started_at="2026-12-01T20:00:00+00:00",
        exactdocs="0.1.0",
        exactdocs_commit="0123456789abcdef",
        machine=Machine(platform="Linux x86_64", python="3.14.0", cpus=4, memory_gib=16, note=""),
        databases={"sqlite": "3.53.1"},
        skipped={"postgresql": "no server given"},
        corpus="the fixture",
        levels=[1, 2],
        rounds=1,
        imports=imports,
    )


def test_the_summary_gives_each_level_s_medians_and_waiting_share() -> None:
    report = _report([_run(1, 1.0, 0.05, 0.2), _run(2, 2.0, 0.5, 0.2), _run(2, 2.0, 1.0, 0.2)])

    rows = table(report).splitlines()[2:]

    assert rows == [
        "| sqlite 3.53.1 | 1 | 1 | 1.00 | 0.05 | 0.20 | 5.0% (5.0% to 5.0%) | 20.0% | 50 | 0.01 |",
        (
            "| sqlite 3.53.1 | 2 | 2 | 2.00 | 0.75 | 0.20 | 37.5% (25.0% to 50.0%) | 10.0% | 50 "
            "| 0.10 |"
        ),
    ]


def test_the_page_names_the_machine_the_databases_and_what_was_skipped() -> None:
    block = page_block(_report([_run(1, 1.0, 0.05, 0.2)]))

    assert "4 CPUs, 16 GiB of memory" in block
    assert "sqlite 3.53.1; postgresql not run: no server given." in block


def test_a_run_times_each_import_s_turns_and_skips_postgresql_without_a_server() -> None:
    report = run(levels=[2], rounds=1, postgres_url=None)

    assert report.skipped.keys() == {"postgresql"}
    assert [r.library for r in report.imports] == ["/bench/library-1", "/bench/library-2"]
    for imported in report.imports:
        assert imported.turns > 0
        assert 0 < imported.wait_seconds < imported.total_seconds
        assert 0 < imported.hold_seconds < imported.total_seconds


@integration.POSTGRES
def test_a_run_on_postgresql_creates_and_drops_its_databases(tmp_path: Path) -> None:
    assert ADMIN_URL is not None
    args = ["--only", "postgresql", "--levels", "1", "--rounds", "1", "--out", str(tmp_path)]

    assert main(args) == 0

    report = WriteTurnReport.model_validate_json((tmp_path / "write-turns.json").read_text())
    assert list(report.databases) == ["postgresql"]
    [imported] = report.imports
    assert imported.turns > 0
    url = make_url(ADMIN_URL).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(url) as admin:
        left = admin.execute(
            "SELECT count(*) FROM pg_database WHERE datname LIKE 'exactdocs_bench_%'"
        ).fetchone()
    assert left == (0,)
