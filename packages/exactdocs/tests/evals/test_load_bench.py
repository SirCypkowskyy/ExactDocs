"""The search load benchmark's pure parts (#699): percentiles, the corpus, the report, the CLI.

The whole benchmark, with real servers, runs in ``features/load_bench.feature``.
"""

import math
import os
import re
from pathlib import Path

import pytest

from load_bench.cli import POSTGRES_VARIABLE, options
from load_bench.corpus import (
    CorpusSize,
    CorpusSpec,
    _weights,
    _Words,
    article_markdown,
    library_id,
    queries,
    section_revision,
    version_name,
    vocabulary,
)
from load_bench.load import (
    Measured,
    _Window,
    answered,
    cores_between,
    percentile,
    process_seconds,
    serving_processes,
)
from load_bench.report import (
    LoadReport,
    Machine,
    ServerResult,
    body,
    cell,
    markdown,
    run_stats,
)
from load_bench.servers import check_processes, server_environment, started_processes
from retrieval_eval.bench_history import load as load_rows
from retrieval_eval.bench_history import table

JUSTFILE = Path(__file__).resolve().parents[4] / "justfile"
SMALL = CorpusSpec(libraries=2, versions=3, articles=5, sections=4, words=20, vocabulary=300)


# ---------------------------------------------------------------- percentiles


@pytest.mark.parametrize(
    ("q", "expected"), [(0, 1.0), (50, 3.0), (95, 4.8), (99, 4.96), (100, 5.0)]
)
def test_a_percentile_interpolates_between_the_closest_ranks(q: float, expected: float) -> None:
    assert percentile([5.0, 1.0, 4.0, 2.0, 3.0], q) == pytest.approx(expected)


def test_a_percentile_of_one_value_is_that_value_and_of_none_is_nan() -> None:
    assert percentile([0.25], 99) == pytest.approx(0.25)
    assert math.isnan(percentile([], 50))


@pytest.mark.parametrize("q", [-1, 100.5])
def test_a_percentile_outside_0_to_100_is_refused(q: float) -> None:
    with pytest.raises(ValueError, match="between 0 and 100"):
        percentile([1.0], q)


# ---------------------------------------------------------------- what counts as answered


def test_a_search_is_answered_by_a_200_and_over_mcp_by_a_result_that_is_no_tool_error() -> None:
    result = b'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"isError":false}}'
    assert answered("rest", 200, b"{}")
    assert not answered("rest", 500, b"{}")
    assert answered("mcp", 200, result)
    assert not answered("mcp", 200, result.replace(b"false", b"true"))
    assert not answered("mcp", 200, b'data: {"jsonrpc":"2.0","id":1,"error":{"code":-32602}}')
    assert not answered("mcp", 401, result)


# ---------------------------------------------------------------- the window and the CPU


def test_only_searches_that_end_inside_the_window_count() -> None:
    window = _Window(start=10.0, end=15.0)
    window.record(9.0, 9.9, ok=True)  # ended in the warm-up: dropped
    window.record(9.5, 10.0, ok=True)  # ended at the start: counted, from when it was sent
    window.record(12.0, 12.25, ok=False)  # failed inside: an error
    window.record(14.0, 15.0, ok=True)  # ended at the end: counted
    window.record(14.5, 15.1, ok=True)  # ended after: dropped
    window.record(14.9, 15.2, ok=False)  # failed after: not an error of this window
    assert window.latencies == [pytest.approx(0.5), pytest.approx(1.0)]
    assert window.errors == 1


def test_cpu_is_per_process_over_the_window_and_a_vanished_process_is_left_out() -> None:
    before = {1: 10.0, 2: 20.0, 3: 5.0}
    after = {1: 12.0, 2: 20.5, 4: 1.0}  # 3 stopped, 4 started during the window
    assert cores_between(before, after, 2.0) == {1: pytest.approx(1.0), 2: pytest.approx(0.25)}


def test_a_process_that_is_gone_is_skipped_and_the_others_are_read() -> None:
    gone = 2**22 + 12345  # above Linux's largest PID
    seconds = process_seconds([os.getpid(), gone])
    assert gone not in seconds
    if Path("/proc").is_dir():
        assert seconds[os.getpid()] >= 0


def test_a_process_without_workers_serves_itself() -> None:
    assert serving_processes(os.getpid()) == [os.getpid()]


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="reads /proc")
def test_a_server_with_another_number_of_processes_is_refused() -> None:
    check_processes(os.getpid(), 1)
    with pytest.raises(RuntimeError, match="asked for 4 serving processes, found 1"):
        check_processes(os.getpid(), 4)


# ---------------------------------------------------------------- the corpus


def test_the_same_spec_gives_the_same_corpus_and_queries() -> None:
    assert vocabulary(SMALL) == vocabulary(SMALL)
    assert queries(SMALL) == queries(SMALL)
    assert queries(SMALL) != queries(SMALL.model_copy(update={"seed": 1}))


def test_an_article_has_a_title_and_its_sections() -> None:
    vocab = vocabulary(SMALL)
    text = article_markdown(SMALL, _Words(vocab, _weights(len(vocab))), 0, 0, 0)
    assert text.startswith("# ")
    assert len(re.findall(r"^## ", text, flags=re.MULTILINE)) == SMALL.sections


def test_a_section_changes_only_when_its_article_rewrites_it() -> None:
    spec = SMALL.model_copy(update={"versions": 8, "change_share": 0.5})
    for article in range(spec.articles):
        for section in range(spec.sections):
            revisions = [section_revision(spec, 0, article, section, v) for v in range(8)]
            assert revisions[0] == 0
            assert revisions == sorted(revisions)  # never goes back
    unchanged = spec.model_copy(update={"change_share": 0.0})
    assert all(section_revision(unchanged, 0, a, 0, 7) == 0 for a in range(spec.articles))


def test_every_query_names_a_version_and_takes_its_words_from_that_version() -> None:
    vocab = vocabulary(SMALL)
    words = _Words(vocab, _weights(len(vocab)))
    libraries = {library_id(i): i for i in range(SMALL.libraries)}
    versions = {version_name(v): v for v in range(SMALL.versions)}
    for query in queries(SMALL):
        library, version = libraries[query.library], versions[query.ref]
        text = "\n".join(
            article_markdown(SMALL, words, library, a, version) for a in range(SMALL.articles)
        ).lower()
        assert 2 <= len(query.text.split()) <= 3, query
        assert all(word in text for word in query.text.split()), query


# ---------------------------------------------------------------- the report


def _measured(
    rate_per_second: int, *, errors: int = 0, processes: tuple[float, ...] = ()
) -> Measured:
    return Measured(
        seconds=1.0,
        latencies=[0.010 * (i + 1) for i in range(rate_per_second)],
        errors=errors,
        client_cpu=0.1,
        server_cpu=0.9,
        machine_cpu=2.0,
        worker_cpu=list(processes),
        load_average=1.5,
    )


def test_a_run_gives_its_rate_and_percentiles_in_milliseconds() -> None:
    stats = run_stats(_measured(10, errors=1))
    assert stats.requests == 10
    assert stats.errors == 1
    assert stats.rate == pytest.approx(10.0)
    assert stats.p50_ms == pytest.approx(55.0)
    assert stats.p99_ms == pytest.approx(99.1)


def test_a_run_without_an_answer_has_no_percentiles() -> None:
    stats = run_stats(_measured(0, errors=3))
    assert stats.rate == 0
    assert stats.p50_ms is None
    assert stats.p99_ms is None


def test_a_cell_gives_the_median_of_its_runs_and_their_spread() -> None:
    runs = [run_stats(_measured(n, errors=1)) for n in (10, 30, 20)]
    c = cell("rest", 4, runs)
    assert (c.rate, c.rate_min, c.rate_max) == (20.0, 10.0, 30.0)
    assert c.p50_ms == runs[2].p50_ms
    assert c.errors == 3
    with pytest.raises(ValueError, match="at least one run"):
        cell("rest", 4, [])


def _report(*, postgres: bool) -> LoadReport:
    def server(database: str, processes: int, rate: int) -> ServerResult:
        spread = (0.9, 0.8, 0.1, 0.5) if processes > 1 else (0.9,)
        cells = [
            cell(t, n, [run_stats(_measured(rate * n, processes=spread))])
            for t in ("rest", "mcp")
            for n in (1, 4)
        ]
        engine = "fts5" if database == "sqlite" else "postgres_fts"
        return ServerResult.model_validate(
            {
                "database": database,
                "processes": processes,
                "search_engine": engine,
                "found": "50 of 50",
                "cells": cells,
            }
        )

    servers = [server("sqlite", 1, 10)]
    if postgres:
        servers += [server("postgres", 1, 8), server("postgres", 4, 20)]
    return LoadReport(
        date="2026-12-01T21:00:00+00:00",
        exactdocs_version="0.1.0",
        exactdocs_commit="a" * 40,
        machine=Machine(
            platform="Linux x86_64",
            cpu_model="Some CPU",
            cpus=4,
            usable_cpus=4,
            memory_gb=15.6,
            python="3.14.6",
        ),
        note="a shared machine",
        sqlite_version="3.53.1",
        postgres_version="16.15" if postgres else None,
        corpus=SMALL,
        corpus_size=CorpusSize(
            libraries=2, versions=6, articles=5, chunks_per_version=25, chunk_rows=90
        ),
        warmup=1.0,
        duration=5.0,
        repeats=1,
        concurrency=[1, 4],
        transports=["rest", "mcp"],
        servers=servers,
        skipped=[] if postgres else ["PostgreSQL: no URL given."],
    )


def test_the_report_names_the_conditions_and_tabulates_every_cell() -> None:
    text = markdown(_report(postgres=True))
    assert text.startswith("# Search load benchmark\n")
    for expected in (
        "`aaaaaaaaaaaa`",
        "4 CPUs (4 usable), 15.6 GB memory",
        "SQLite 3.53.1; PostgreSQL 16.15.",
        "PostgreSQL's full-text search (`pg_search` not installed)",
        "2 libraries of 3 versions each, 6 versions",
        "25 chunks per version, 90 distinct chunks stored",
        "1 run per cell; each search on a new connection.",
        (
            "Order: one server at a time (SQLite, 1 process, then PostgreSQL, 1 process, then "
            "PostgreSQL, 4 processes)"
        ),
        "Closed loop: a new search starts only when one ends",
        "At 1 in flight a window held 8 to 20 searches",
        "load average at the end of each window): 1.5 at the first, 1.5 at the last",
        "Conditions: a shared machine",
        "| SQLite, 1 process | 4 | 40.0 | 40.0-40.0 |",
        "| PostgreSQL, 4 processes | REST | 80.0 | 4 |",
        "### MCP: `search_docs` over Streamable HTTP",
        "| PostgreSQL, 4 processes | 4 | 80.0 | 80.0-80.0 |",
        "| 0.90 / 0.10 | 2.00 |",  # the busiest and the idlest of the four
        "| 0.90 | - | 2.00 |",  # one process: no spread
    ):
        assert expected in text, expected
    assert "Skipped" not in text
    assert "uncommitted" not in text


def test_a_run_with_uncommitted_changes_says_so() -> None:
    report = _report(postgres=False).model_copy(update={"exactdocs_commit": "b" * 40 + "-dirty"})
    assert "commit `bbbbbbbbbbbb` with uncommitted changes." in body(report)


def test_the_report_says_what_was_skipped() -> None:
    text = body(_report(postgres=False))
    assert "- Order: every cell's first run" in text
    assert "PostgreSQL did not run" in text
    assert "- Skipped: PostgreSQL: no URL given." in text
    assert "PostgreSQL, 1 process" not in text


def test_every_cell_becomes_a_history_row() -> None:
    report = _report(postgres=True)
    rows = load_rows(report.model_dump(mode="json"), "load")
    assert len(rows) == 3 * 2 * 2
    first = rows[0]
    assert first["date"] == "2026-12-01"
    assert (first["server"], first["transport"], first["concurrency"]) == (
        "SQLite, 1 process",
        "REST",
        1,
    )
    assert first["rate"] == pytest.approx(10.0)
    assert "| 2026-12-01 | PostgreSQL, 4 processes | MCP | 4 | 25 | 4 |" in table(rows, "load")


# ---------------------------------------------------------------- the command line


def test_the_defaults_measure_three_concurrencies_and_one_two_and_four_processes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(POSTGRES_VARIABLE, raising=False)
    opts = options([])
    assert opts.postgres_url is None
    assert opts.databases == ["sqlite", "postgres"]
    assert opts.processes == [1, 2, 4]
    assert opts.concurrency == [1, 4, 16]
    assert opts.transports == ["rest", "mcp"]
    assert opts.spec == CorpusSpec()


def test_the_postgres_url_comes_from_the_tests_variable_unless_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(POSTGRES_VARIABLE, "postgresql://postgres@db/postgres")
    assert options([]).postgres_url == "postgresql://postgres@db/postgres"
    given = options(["--postgres-url", "postgresql://other@db/postgres"])
    assert given.postgres_url == "postgresql://other@db/postgres"


def test_lists_corpus_sizes_and_a_note_with_spaces_are_read() -> None:
    opts = options([
        "--concurrency", "1, 8,8,32", "--processes", "2", "--transports", "mcp",
        "--databases", "postgres", "--articles", "7", "--repeats", "5",
        "--note", "a 4-CPU container shared with other work", "--duration", "2.5",
    ])  # fmt: skip
    assert opts.concurrency == [1, 8, 32]
    assert opts.processes == [2]
    assert opts.transports == ["mcp"]
    assert opts.databases == ["postgres"]
    assert opts.spec.articles == 7
    assert opts.repeats == 5
    assert opts.duration == pytest.approx(2.5)
    assert opts.note == "a 4-CPU container shared with other work"


@pytest.mark.parametrize(
    "argv",
    [
        ["--concurrency", "0"],
        ["--concurrency", "one"],
        ["--processes", ""],
        ["--transports", "grpc"],
        ["--databases", "mysql"],
        ["--repeats", "2,3"],
        ["--duration", "0"],
        ["--warmup", "soon"],
    ],
)
def test_a_bad_argument_is_refused(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        options(argv)
    assert "error: argument" in capsys.readouterr().err


def test_the_just_recipe_passes_every_argument_through_quoted() -> None:
    # `{{ args }}` would split `--note "a b"` into two words; "$@" keeps each argument whole.
    text = JUSTFILE.read_text("utf-8")
    recipe = re.search(r"\[positional-arguments\]\nload-bench \*args:\n(.+)\n", text)
    assert recipe is not None, "the load-bench recipe takes positional arguments"
    assert recipe[1].strip().endswith('run_load_bench.py "$@"'), recipe[1]


# ---------------------------------------------------------------- the servers


def test_the_server_gets_its_own_settings_and_none_of_the_machines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("EXACTDOCS_AI__EMBEDDING__MODEL", "some-model")
    monkeypatch.setenv("WEB_CONCURRENCY", "9")
    env = server_environment(
        tmp_path, database_url="postgresql://db/x", processes=4, secret_key="k"
    )
    assert env["EXACTDOCS_DATA_DIR"] == str(tmp_path)
    assert env["EXACTDOCS_DATABASE_URL"] == "postgresql://db/x"
    assert env["WEB_CONCURRENCY"] == "4"
    assert "EXACTDOCS_AI__EMBEDDING__MODEL" not in env
    sqlite = server_environment(tmp_path, database_url=None, processes=1, secret_key="k")
    assert "EXACTDOCS_DATABASE_URL" not in sqlite


def test_a_server_is_ready_once_every_process_logged_its_startup() -> None:
    log = "INFO: Started server process [1]\nINFO: Application startup complete.\n"
    assert started_processes(log) == 1
    assert started_processes(log * 4) == 4
    assert started_processes("INFO: Waiting for application startup.\n") == 0
