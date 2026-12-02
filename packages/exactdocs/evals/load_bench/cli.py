"""``just load-bench``: search throughput of one SQLite process against PostgreSQL processes.

Writes the corpus (``corpus``), imports it into SQLite and, given a PostgreSQL server, into a
throwaway database there; then starts ``exactdocs serve`` on each (SQLite: one process;
PostgreSQL: each ``--processes`` count in turn, as ``WEB_CONCURRENCY``) and drives every transport
at every concurrency ``--repeats`` times, interleaved, writing ``load.json`` and ``load.md``. No
network beyond loopback and no model. See docs/evals/load.md.
"""

import argparse
import asyncio
import os
import platform
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, get_args

import httpx

from exactdocs import __version__
from exactdocs.bootstrap.settings import Settings
from fixture_repo import git
from load_bench.corpus import (
    CorpusSize,
    CorpusSpec,
    Query,
    import_corpus,
    queries,
    write_corpus,
)
from load_bench.load import TRANSPORTS, Transport, drive, rest_params, rest_path
from load_bench.report import (
    Cell,
    Database,
    LoadReport,
    Machine,
    RunStats,
    ServerResult,
    cell,
    markdown,
    run_stats,
)
from load_bench.servers import postgres_database, postgres_version, secret_key, serving

POSTGRES_VARIABLE: Final[str] = "EXACTDOCS_TEST_POSTGRES_URL"
"""Where the PostgreSQL server's URL comes from without ``--postgres-url``, as for the tests."""
REPORT_DIR: Final[Path] = Path("reports/evals")
"""Where ``load.json`` and ``load.md`` go by default."""
RESULTS_DIR: Final[Path] = Path(__file__).parents[1] / "results"
"""Where a recorded run goes (``--out packages/exactdocs/evals/results``)."""
CHECKED_QUERIES: Final[int] = 50
"""How many queries are checked to find something before a server is measured."""
REPO: Final[Path] = Path(__file__).resolve().parents[4]


def positive_ints(text: str) -> list[int]:
    """Read a comma-separated list of positive integers (``1,4,16``).

    Returns:
        The integers, in order, without repeats.

    Raises:
        argparse.ArgumentTypeError: Empty, not an integer, or below 1.
    """
    values: list[int] = []
    for part in text.split(","):
        try:
            value = int(part.strip())
        except ValueError:
            message = f"not an integer: {part.strip()!r}"
            raise argparse.ArgumentTypeError(message) from None
        if value < 1:
            message = f"must be at least 1: {value}"
            raise argparse.ArgumentTypeError(message)
        if value not in values:
            values.append(value)
    if not values:
        message = "give at least one number"
        raise argparse.ArgumentTypeError(message)
    return values


def choices[T: str](allowed: Sequence[T]) -> Callable[[str], list[T]]:
    """A reader of a comma-separated list of names out of ``allowed``.

    Returns:
        The reader; it raises ``argparse.ArgumentTypeError`` for an unknown or empty name.
    """

    def read(text: str) -> list[T]:
        picked: list[T] = []
        for part in (p.strip() for p in text.split(",")):
            match = next((a for a in allowed if a == part), None)
            if match is None:
                message = f"unknown {part!r}; choose from {', '.join(allowed)}"
                raise argparse.ArgumentTypeError(message)
            if match not in picked:
                picked.append(match)
        return picked

    return read


def positive_int(text: str) -> int:
    """Read one positive integer.

    Returns:
        The integer.

    Raises:
        argparse.ArgumentTypeError: Not an integer, or below 1.
    """
    values = positive_ints(text)
    if len(values) != 1 or "," in text:
        message = f"give one number, not {text!r}"
        raise argparse.ArgumentTypeError(message)
    return values[0]


def positive_seconds(text: str) -> float:
    """Read a positive number of seconds.

    Returns:
        The seconds.

    Raises:
        argparse.ArgumentTypeError: Not a number above 0.
    """
    try:
        value = float(text)
    except ValueError:
        message = f"not a number: {text!r}"
        raise argparse.ArgumentTypeError(message) from None
    if value <= 0:
        message = f"must be above 0: {text}"
        raise argparse.ArgumentTypeError(message)
    return value


def parser() -> argparse.ArgumentParser:
    """The command line.

    Returns:
        The parser.
    """
    spec = CorpusSpec()
    p = argparse.ArgumentParser(
        prog="just load-bench",
        description=(
            "Search throughput and latency of one SQLite process and of PostgreSQL with several "
            "processes, over REST and MCP search_docs, BM25 only (docs/evals/load.md)."
        ),
    )
    p.add_argument(
        "--postgres-url",
        default=os.environ.get(POSTGRES_VARIABLE) or None,
        help=f"a PostgreSQL server and a role that may create databases; a throwaway database "
        f"is created there and dropped after (default: ${POSTGRES_VARIABLE}; none: PostgreSQL "
        "is skipped)",
    )
    p.add_argument(
        "--databases",
        type=choices(get_args(Database.__value__)),
        default=["sqlite", "postgres"],
        help="comma-separated: sqlite, postgres (default: both)",
    )
    p.add_argument(
        "--processes",
        type=positive_ints,
        default=[1, 2, 4],
        help="PostgreSQL's server processes (WEB_CONCURRENCY), comma-separated (default: 1,2,4)",
    )
    p.add_argument(
        "--concurrency",
        type=positive_ints,
        default=[1, 4, 16],
        help="searches in flight, comma-separated (default: 1,4,16)",
    )
    p.add_argument(
        "--transports",
        type=choices(TRANSPORTS),
        default=list(TRANSPORTS),
        help="comma-separated: rest, mcp (default: both)",
    )
    p.add_argument("--warmup", type=positive_seconds, default=1.0, help="seconds (default: 1)")
    p.add_argument(
        "--duration", type=positive_seconds, default=5.0, help="measured seconds (default: 5)"
    )
    p.add_argument("--repeats", type=positive_int, default=3, help="runs per cell (default: 3)")
    for name in ("libraries", "versions", "articles", "sections", "queries"):
        p.add_argument(
            f"--{name}",
            type=positive_int,
            default=getattr(spec, name),
            help=f"the corpus's {name} (default: {getattr(spec, name)})",
        )
    p.add_argument(
        "--keep-alive",
        action="store_true",
        help="send every search of a task on one kept connection instead of a new one each; a "
        "kept connection stays with the process that accepted it, so several processes may not "
        "share the load evenly",
    )
    p.add_argument("--note", default="", help="the run's conditions, recorded in the report")
    p.add_argument(
        "--out",
        type=Path,
        default=REPORT_DIR,
        help="the directory load.json and load.md go to (default: %(default)s; "
        f"record a run with --out {RESULTS_DIR.relative_to(REPO)})",
    )
    p.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="where the repositories and data directories go (default: a temporary directory, "
        "removed after)",
    )
    return p


@dataclass(frozen=True, slots=True, kw_only=True)
class Options:
    """What the command line asked for."""

    spec: CorpusSpec
    databases: list[Database]
    postgres_url: str | None
    processes: list[int]
    concurrency: list[int]
    transports: list[Transport]
    warmup: float
    duration: float
    repeats: int
    note: str
    keep_alive: bool
    out: Path
    work_dir: Path | None


def options(argv: Sequence[str] | None = None) -> Options:
    """Read the command line.

    Returns:
        The options.
    """
    args = parser().parse_args(argv)
    spec = CorpusSpec(
        **{
            name: getattr(args, name)
            for name in ("libraries", "versions", "articles", "sections", "queries")
        }
    )
    return Options(
        spec=spec,
        databases=args.databases,
        postgres_url=args.postgres_url,
        processes=args.processes,
        concurrency=args.concurrency,
        transports=args.transports,
        warmup=args.warmup,
        duration=args.duration,
        repeats=args.repeats,
        note=args.note,
        keep_alive=args.keep_alive,
        out=args.out,
        work_dir=args.work_dir,
    )


def machine() -> Machine:
    """Describe this machine.

    Returns:
        Its platform, CPU, memory and Python.
    """
    model = platform.processor() or platform.machine()
    try:
        for line in Path("/proc/cpuinfo").read_text("utf-8").splitlines():
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    try:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except AttributeError, ValueError, OSError:
        memory = 0.0
    cpus = os.cpu_count() or 1
    usable = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else cpus
    return Machine(
        platform=f"{platform.system()} {platform.machine()}",
        cpu_model=model,
        cpus=cpus,
        usable_cpus=usable,
        memory_gb=round(memory, 1),
        python=platform.python_version(),
    )


def commit() -> str:
    """The ExactDocs commit, ``-dirty`` with uncommitted changes to tracked files.

    Returns:
        The SHA.
    """
    sha = git("rev-parse", "HEAD", cwd=REPO)
    dirty = git("status", "--porcelain", "--untracked-files=no", cwd=REPO)
    return sha + ("-dirty" if dirty else "")


def _say(text: str) -> None:
    sys.stderr.write(text + "\n")
    sys.stderr.flush()


def found(url: str, token: str, sample: Sequence[Query]) -> str:
    """Check the server finds something for the first queries, before it is measured.

    It also warms the server up: its first searches (cold caches, first connections to the
    database) are not in any measured window.

    Returns:
        ``<found> of <asked>``.
    """
    hits = 0
    headers = {"authorization": f"Bearer {token}"}
    with httpx.Client(base_url=url, headers=headers, timeout=60) as client:
        for query in sample:
            response = client.get(rest_path(query), params=rest_params(query))
            if response.status_code == httpx.codes.OK and response.json().get("results"):
                hits += 1
    return f"{hits} of {len(sample)}"


def measure(
    url: str,
    token: str,
    pid: int,
    qs: Sequence[Query],
    opts: Options,
    label: str,
) -> list[Cell]:
    """Run every transport at every concurrency ``opts.repeats`` times, interleaved.

    Returns:
        The cells, by transport then concurrency.
    """
    runs: dict[tuple[Transport, int], list[RunStats]] = {}
    for repeat in range(opts.repeats):
        for transport in opts.transports:
            for concurrency in opts.concurrency:
                measured = asyncio.run(
                    drive(
                        url,
                        token,
                        transport,
                        qs,
                        concurrency=concurrency,
                        warmup=opts.warmup,
                        duration=opts.duration,
                        server_pids=[pid],
                        offset=repeat * 97,
                        keep_alive=opts.keep_alive,
                    )
                )
                stats = run_stats(measured)
                runs.setdefault((transport, concurrency), []).append(stats)
                _say(
                    f"{label} {transport} x{concurrency} run {repeat + 1}: "
                    f"{stats.rate:.1f}/s p50 {stats.p50_ms} ms p95 {stats.p95_ms} ms "
                    f"errors {stats.errors} client CPU {stats.client_cpu:.2f} "
                    f"processes {stats.process_cpu}"
                )
    return [
        cell(transport, concurrency, runs[transport, concurrency])
        for transport in opts.transports
        for concurrency in opts.concurrency
    ]


def run(opts: Options, work: Path) -> LoadReport:
    """Write the corpus, import it, serve it and load it, per database.

    Returns:
        The report.

    Raises:
        SystemExit: Nothing ran: no SQLite, and PostgreSQL without a URL.
    """
    started = datetime.now(UTC).isoformat(timespec="seconds")
    key = secret_key()
    _say(f"writing the corpus ({opts.spec.libraries} libraries) under {work}")
    repos = write_corpus(opts.spec, work / "repos")
    qs = queries(opts.spec)
    servers: list[ServerResult] = []
    skipped: list[str] = []
    size: CorpusSize | None = None
    pg_version = None
    if "sqlite" in opts.databases:
        data = work / "sqlite" / "data"
        _say("importing into SQLite")
        size = asyncio.run(import_corpus(opts.spec, repos, Settings(data_dir=data, secret_key=key)))
        with serving(data, secret_key=key) as server:
            hits = found(server.url, server.token, qs[:CHECKED_QUERIES])
            cells = measure(server.url, server.token, server.pid, qs, opts, "sqlite x1")
            servers.append(
                ServerResult(
                    database="sqlite",
                    processes=server.processes,
                    search_engine=server.search_engine,
                    found=hits,
                    cells=cells,
                )
            )
    if "postgres" in opts.databases and opts.postgres_url is None:
        skipped.append(f"PostgreSQL: no URL given (--postgres-url or ${POSTGRES_VARIABLE}).")
    elif "postgres" in opts.databases and opts.postgres_url is not None:
        pg_version = postgres_version(opts.postgres_url)
        with postgres_database(opts.postgres_url) as database_url:
            _say("importing into PostgreSQL")
            settings = Settings(
                data_dir=work / "postgres-import" / "data",
                database_url=database_url,
                secret_key=key,
            )
            size = asyncio.run(import_corpus(opts.spec, repos, settings))
            for processes in opts.processes:
                data = work / f"postgres-{processes}" / "data"
                with serving(
                    data, database_url=database_url, processes=processes, secret_key=key
                ) as server:
                    label = f"postgres x{processes}"
                    hits = found(server.url, server.token, qs[:CHECKED_QUERIES])
                    cells = measure(server.url, server.token, server.pid, qs, opts, label)
                    servers.append(
                        ServerResult(
                            database="postgres",
                            processes=server.processes,
                            search_engine=server.search_engine,
                            found=hits,
                            cells=cells,
                        )
                    )
    if size is None:
        message = "nothing ran: choose sqlite, or postgres with a URL"
        raise SystemExit(message)
    return LoadReport(
        date=started,
        exactdocs_version=__version__,
        exactdocs_commit=commit(),
        machine=machine(),
        note=opts.note,
        sqlite_version=sqlite3.sqlite_version,
        postgres_version=pg_version,
        corpus=opts.spec,
        corpus_size=size,
        warmup=opts.warmup,
        duration=opts.duration,
        repeats=opts.repeats,
        keep_alive=opts.keep_alive,
        concurrency=opts.concurrency,
        transports=opts.transports,
        servers=servers,
        skipped=skipped,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark and write its report.

    Returns:
        0.
    """
    opts = options(argv)
    work = opts.work_dir or Path(tempfile.mkdtemp(prefix="exactdocs-load-bench-"))
    try:
        report = run(opts, work)
    finally:
        if opts.work_dir is None:
            shutil.rmtree(work, ignore_errors=True)
    for line in report.skipped:
        _say(f"skipped {line}")
    opts.out.mkdir(parents=True, exist_ok=True)
    (opts.out / "load.json").write_text(report.model_dump_json(indent=2) + "\n", "utf-8")
    summary = markdown(report)
    (opts.out / "load.md").write_text(summary, encoding="utf-8")
    sys.stdout.write(summary)
    sys.stdout.write(f"report: {opts.out / 'load.json'}, {opts.out / 'load.md'}\n")
    return 0
