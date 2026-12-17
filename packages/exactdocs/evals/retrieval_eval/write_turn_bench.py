"""``just write-turn-bench``: how much of an import's time waits for the shared write turn (#700).

Storing, activating and indexing a version take turns on one write lock, SQLite's
``BEGIN IMMEDIATE`` or PostgreSQL's ``WRITE_LOCK`` (docs/architecture/persistence.md). This
imports the fixture docs repository (no network, no model) as 1, 2 and 4 libraries at once, each
library in a process of its own, as several servers sharing a database would, and reads each
import's wait for the turn and hold of it from the ``database.write_turn`` spans
(``bootstrap/storage/write_turns.py``) under the import's span. It runs on SQLite, and on
PostgreSQL when a server is given (``--postgres-url``, or ``EXACTDOCS_TEST_POSTGRES_URL`` as the
tests); a fresh database for every round. It writes ``write-turns.json`` and a Markdown summary;
``just bench-pages`` puts the summary on docs/benchmark/ingestion/write-turns.md.

A child process (``--child``) builds a model-free container on the shared database (named in its
environment, as the round's secret key), adds its library, says ``ready``, waits for ``go`` on
stdin so that every import of a round starts together, imports the fixture's three versions and
prints its times as JSON.
"""

import argparse
import asyncio
import json
import os
import platform
import secrets
import sqlite3
import statistics
import sys
import tempfile
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Final

import psycopg
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from psycopg import sql
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy.engine import make_url

from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    WRITE_TURN_HOLD_METRIC,
    WRITE_TURN_SPAN,
    WRITE_TURN_WAIT_METRIC,
)
from exactdocs.bootstrap.storage.database import migrate, open_database
from exactdocs.catalog.dtos import CreateLibraryCommand
from exactdocs.catalog.models import HostKind
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job, JobId
from exactdocs.retrieval.use_cases import NoModelRoles
from exactdocs_kernel import SystemClock
from fixture_import import EVERY_HEADING, VERSIONS, importer
from fixture_repo import build, git

REPORT_DIR: Final[Path] = Path("reports/evals")
"""Where ``write-turns.json`` and ``write-turns.md`` are written, by default."""
REPORT_NAME: Final[str] = "write-turns"
"""The report's file name, without the extension."""
SCHEMA_VERSION: Final[int] = 1
"""The JSON report's layout; bumped when a field is renamed or removed."""
LEVELS: Final[tuple[int, ...]] = (1, 2, 4)
"""How many libraries import at once, by default."""
ROUNDS: Final[int] = 3
"""How many times each level runs, by default, each on a fresh database."""
CHILD_TIMEOUT_SECONDS: Final[float] = 600
"""How long one round may take before the benchmark gives up on it."""
RUNNER: Final[Path] = Path(__file__).resolve().parents[1] / "run_write_turn_bench.py"
"""The script a round's processes run (``--child``)."""
REPOSITORY: Final[Path] = Path(__file__).resolve().parents[4]
"""The ExactDocs checkout, whose commit the report records."""
POSTGRES_URL_VARIABLE: Final[str] = "EXACTDOCS_TEST_POSTGRES_URL"
"""The variable naming a PostgreSQL server and a role that may create databases (as the tests)."""
READY: Final[str] = "ready"
"""What a child prints once its container runs and its library exists."""
SQLITE: Final[str] = "sqlite"
POSTGRESQL: Final[str] = "postgresql"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ImportRun(_Model):
    """One library's import of the fixture's versions, as its process timed it."""

    database: str
    """``sqlite`` or ``postgresql``."""
    level: int
    """How many libraries imported at once in its round."""
    round: int
    """The round, from 1."""
    library: str
    """The library it imported."""
    total_seconds: float
    """From the import's start to its end (the three versions, one after the other)."""
    wait_seconds: float
    """The sum of its write turns' waits."""
    hold_seconds: float
    """The sum of its write turns' holds."""
    turns: int
    """How many write turns it took."""
    longest_wait_seconds: float
    """Its longest single wait."""

    @property
    def waiting_share(self) -> float:
        """The share of the import's time spent waiting for the turn."""
        return self.wait_seconds / self.total_seconds if self.total_seconds else 0.0

    @property
    def holding_share(self) -> float:
        """The share of the import's time spent holding the turn."""
        return self.hold_seconds / self.total_seconds if self.total_seconds else 0.0


class Machine(_Model):
    """Where the run ran."""

    platform: str
    python: str
    cpus: int
    memory_gib: float
    """Total memory, from ``/proc/meminfo`` (0 where there is none)."""
    note: str = ""
    """What else the machine was doing (``--note``): a shared machine makes the times noisy."""


class WriteTurnReport(_Model):
    """The benchmark's JSON report (``write-turns.json``)."""

    schema_version: int = SCHEMA_VERSION
    started_at: str
    exactdocs: str
    """ExactDocs' version."""
    exactdocs_commit: str
    """The commit it ran at (``-dirty`` with uncommitted changes)."""
    machine: Machine
    databases: dict[str, str]
    """Each database it ran on, with its version."""
    skipped: dict[str, str] = {}
    """Each database it did not run on, and why."""
    corpus: str
    """What each process imported."""
    levels: list[int]
    rounds: int
    imports: list[ImportRun]


# ---------------------------------------------------------------- the child process


class _Quiet:
    """A ``JobProgress`` that keeps nothing: the benchmark times the import, not its progress."""

    async def report(self, *, done: int, total: int) -> None:
        """Drop a progress report.

        Args:
            done: Files done.
            total: Files in all.
        """

    async def problem(self, path: str, code: object, reason: str) -> None:
        """Drop a file's problem.

        Args:
            path: The file.
            code: The problem's code.
            reason: Why.
        """

    async def chunking(self, *, chunked: int, reused: int) -> None:
        """Drop a chunking count.

        Args:
            chunked: Files chunked.
            reused: Files whose chunks were reused.
        """

    async def parsing(self, *, parsed: int, taken: int) -> None:
        """Drop a parsing count.

        Args:
            parsed: Files parsed.
            taken: Files taken from an earlier version.
        """


def _settings(data_dir: Path, database_url: str, key: str) -> Settings:
    """The settings of the process that migrates a round's database.

    Args:
        data_dir: The process's data directory.
        database_url: The round's database.
        key: The round's secret key.

    Returns:
        The settings.
    """
    return Settings(data_dir=data_dir, database_url=database_url, secret_key=SecretStr(key))


async def child(data_dir: Path, library: str, repository: Path) -> str:
    """Import the fixture as ``library`` once the parent says ``go``; return the times as JSON.

    The database every process of the round shares, already migrated, and the round's secret key
    come from the environment (``EXACTDOCS_DATABASE_URL``, ``EXACTDOCS_SECRET_KEY``), never the
    command line, which ``ps`` shows to every user of the machine.

    Args:
        data_dir: This process's data directory.
        library: The library to add and import.
        repository: The built fixture repository.

    Returns:
        The import's total, wait, hold, turns and longest wait, as a JSON object.
    """
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)  # before the engine: its turns use the global provider
    container = Container.build(
        Settings(data_dir=data_dir), retrieval=RetrievalStandIns(model_roles=NoModelRoles())
    )
    async with container.running(jobs=False):
        await container.catalog.create_library(
            CreateLibraryCommand(
                id=library,
                title="Docs",
                source_url=repository.as_uri(),
                host=HostKind.GIT,
                default_branch="main",
                include_paths=["docs/"],
                chunking=EVERY_HEADING,
            )
        )
        run = importer(container)
        shas = commits_of(repository)
        sys.stdout.write(f"{READY}\n")
        sys.stdout.flush()
        await asyncio.to_thread(sys.stdin.readline)
        started = perf_counter()
        with provider.get_tracer(__name__).start_as_current_span("bench.import") as span:
            for ref, kind in VERSIONS.items():
                job = Job.queued(
                    job_id=JobId(f"bench-{library.rsplit('/', 1)[-1]}-{ref}"),
                    kind=JobKind.IMPORT,
                    library=library,
                    version=ref,
                    commit_sha=shas[ref],
                    ref_kind=kind,
                    now=SystemClock().now(),
                )
                await run(job, _Quiet())
        total = perf_counter() - started
    trace_id = span.get_span_context().trace_id
    waits, holds = [], []
    for turn in exporter.get_finished_spans():
        if turn.name != WRITE_TURN_SPAN or turn.context is None:
            continue
        if turn.context.trace_id != trace_id:
            continue  # a turn of something else the process did meanwhile
        attributes = turn.attributes or {}
        waited, held = (
            attributes.get(WRITE_TURN_WAIT_METRIC),
            attributes.get(WRITE_TURN_HOLD_METRIC),
        )
        waits.append(waited if isinstance(waited, float) else 0.0)
        holds.append(held if isinstance(held, float) else 0.0)
    return json.dumps(
        {
            "total_seconds": total,
            "wait_seconds": sum(waits),
            "hold_seconds": sum(holds),
            "turns": len(waits),
            "longest_wait_seconds": max(waits, default=0.0),
        }
    )


def commits_of(repository: Path) -> dict[str, str]:
    """The commit each imported version of the built fixture points at.

    Args:
        repository: The built fixture repository.

    Returns:
        The commits by ref.
    """
    return {ref: git("rev-parse", f"{ref}^{{commit}}", cwd=repository) for ref in VERSIONS}


# ---------------------------------------------------------------- the parent


@asynccontextmanager
async def sqlite_database(folder: Path, key: str) -> AsyncGenerator[str]:
    """A new SQLite file, migrated.

    Args:
        folder: An empty folder for it.
        key: The round's secret key.

    Yields:
        Its URL.
    """
    url = f"sqlite:///{(folder / 'exactdocs.db').as_posix()}"
    await _migrate(folder, url, key)
    yield url


@asynccontextmanager
async def postgres_database(admin_url: str, folder: Path, key: str) -> AsyncGenerator[str]:
    """A new PostgreSQL database on the server, migrated, dropped afterwards.

    Args:
        admin_url: A role on the server that may create databases.
        folder: A data directory for the migration's process.
        key: The round's secret key.

    Yields:
        Its URL.
    """
    name = f"exactdocs_bench_{secrets.token_hex(6)}"
    admin = make_url(admin_url).set(drivername="postgresql")
    plain = admin.render_as_string(hide_password=False)
    with psycopg.connect(plain, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.set(drivername="postgresql+psycopg", database=name)
    try:
        await _migrate(folder, url.render_as_string(hide_password=False), key)
        yield url.render_as_string(hide_password=False)
    finally:
        with psycopg.connect(plain, autocommit=True) as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


async def _migrate(folder: Path, url: str, key: str) -> None:
    """Bring a new database to the schema's head before the round's processes start.

    Args:
        folder: A data directory.
        url: The database.
        key: The round's secret key.
    """
    engine = open_database(_settings(folder, url, key))
    try:
        await migrate(engine)
    finally:
        await engine.dispose()


async def run_round(
    *, database: str, url: str, key: str, level: int, number: int, repository: Path, work: Path
) -> list[ImportRun]:
    """Import the fixture as ``level`` libraries at once, one process each, into ``url``.

    Args:
        database: ``sqlite`` or ``postgresql``.
        url: The migrated database.
        key: The round's secret key. It and ``url`` reach each process in its environment
            (``EXACTDOCS_SECRET_KEY``, ``EXACTDOCS_DATABASE_URL``), not on its command line.
        level: How many libraries import at once.
        number: The round's number, from 1.
        repository: The built fixture repository.
        work: A folder for the processes' data directories.

    Returns:
        Each library's import.

    Raises:
        RuntimeError: A process failed or did not get ready.
    """
    libraries = [f"/bench/library-{i + 1}" for i in range(level)]
    processes = [
        await asyncio.create_subprocess_exec(
            sys.executable,
            str(RUNNER),
            "--child",
            str(work / f"data-{i + 1}"),
            library,
            str(repository),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "EXACTDOCS_DATABASE_URL": url, "EXACTDOCS_SECRET_KEY": key},
        )
        for i, library in enumerate(libraries)
    ]
    async with asyncio.timeout(CHILD_TIMEOUT_SECONDS):
        for process in processes:
            line = b"-"
            while process.stdout and line and line.decode().strip() != READY:
                line = await process.stdout.readline()
            if line.decode().strip() != READY:
                _, err = await process.communicate()
                message = f"a benchmark process ended before it got ready:\n{err.decode()}"
                raise RuntimeError(message)
        for process in processes:  # every import of the round starts together
            if process.stdin:
                process.stdin.write(b"go\n")
                await process.stdin.drain()
        outputs = await asyncio.gather(*(p.communicate() for p in processes))
    runs = []
    for library, process, (out, err) in zip(libraries, processes, outputs, strict=True):
        if process.returncode:
            message = f"the import of {library} failed ({process.returncode}):\n{err.decode()}"
            raise RuntimeError(message)
        timed = json.loads(out.decode().strip().splitlines()[-1])
        runs.append(
            ImportRun(database=database, level=level, round=number, library=library, **timed)
        )
    return runs


def machine(note: str) -> Machine:
    """Describe this machine.

    Args:
        note: What else it was doing.

    Returns:
        The platform, Python, CPUs and memory.
    """
    memory = 0.0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text("utf-8").splitlines():
            if line.startswith("MemTotal:"):
                memory = round(int(line.split()[1]) / 1024 / 1024, 1)
    return Machine(
        platform=f"{platform.system()} {platform.machine()}",
        python=platform.python_version(),
        cpus=os.cpu_count() or 0,
        memory_gib=memory,
        note=note,
    )


def _postgres_version(admin_url: str) -> str:
    """The server's version.

    Args:
        admin_url: A role on the server.

    Returns:
        ``SHOW server_version``.
    """
    plain = make_url(admin_url).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(plain) as connection:
        row = connection.execute("SHOW server_version").fetchone()
    return str(row[0]) if row else "?"


def run(
    *,
    levels: Sequence[int],
    rounds: int,
    postgres_url: str | None,
    note: str = "",
    databases: Sequence[str] = (SQLITE, POSTGRESQL),
) -> WriteTurnReport:
    """Run every level ``rounds`` times on each database.

    Args:
        levels: How many libraries import at once, for each level.
        rounds: How many times each level runs.
        postgres_url: A PostgreSQL server and a role that may create databases; ``None``:
            PostgreSQL is skipped.
        note: What else the machine was doing.
        databases: The databases to run on.

    Returns:
        The report.
    """
    commit = git("rev-parse", "HEAD", cwd=REPOSITORY)
    dirty = git("status", "--porcelain", "--untracked-files=no", cwd=REPOSITORY)
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    ran: dict[str, str] = {}
    skipped: dict[str, str] = {}
    imports: list[ImportRun] = []
    with tempfile.TemporaryDirectory(prefix="write-turn-bench-") as temp:
        work = Path(temp)
        fixture = build(work / "docs-repo")
        for database in databases:
            if database == POSTGRESQL and postgres_url is None:
                skipped[database] = f"no server given (--postgres-url or {POSTGRES_URL_VARIABLE})"
                sys.stderr.write(f"PostgreSQL skipped: {skipped[database]}\n")
                continue
            ran[database] = (
                sqlite3.sqlite_version
                if database == SQLITE
                else _postgres_version(postgres_url or "")
            )
            for level in levels:
                for number in range(1, rounds + 1):
                    folder = work / f"{database}-{level}-{number}"
                    folder.mkdir()
                    runs = asyncio.run(
                        _round(
                            database=database,
                            postgres_url=postgres_url,
                            level=level,
                            number=number,
                            repository=fixture,
                            work=folder,
                        )
                    )
                    imports += runs
                    shares = ", ".join(f"{r.waiting_share:.0%}" for r in runs)
                    sys.stderr.write(
                        f"{database} {level} at once, round {number}: waiting {shares}\n"
                    )
    return WriteTurnReport(
        started_at=started_at,
        exactdocs=version("exactdocs"),
        exactdocs_commit=commit + ("-dirty" if dirty else ""),
        machine=machine(note),
        databases=ran,
        skipped=skipped,
        corpus=(
            "the fixture docs repository (packages/exactdocs/tests/fixtures/docs-repo): versions "
            f"{', '.join(VERSIONS)}, one after the other, every heading a chunk"
        ),
        levels=list(levels),
        rounds=rounds,
        imports=imports,
    )


async def _round(
    *,
    database: str,
    postgres_url: str | None,
    level: int,
    number: int,
    repository: Path,
    work: Path,
) -> list[ImportRun]:
    """One round on a fresh database: migrated, imported into, dropped (PostgreSQL).

    Args:
        database: ``sqlite`` or ``postgresql``.
        postgres_url: The PostgreSQL server, for ``postgresql``.
        level: How many libraries import at once.
        number: The round's number, from 1.
        repository: The built fixture repository.
        work: An empty folder for the round.

    Returns:
        Each library's import.
    """
    key = secrets.token_hex(32)  # every process of the round shares it, as a deployment's must
    opened = (
        sqlite_database(work, key)
        if database == SQLITE
        else postgres_database(postgres_url or "", work, key)
    )
    async with opened as url:
        return await run_round(
            database=database,
            url=url,
            key=key,
            level=level,
            number=number,
            repository=repository,
            work=work,
        )


# ---------------------------------------------------------------- the summary


def _median(values: Sequence[float]) -> float:
    """The median, 0 for none.

    Args:
        values: The values.

    Returns:
        Their median.
    """
    return statistics.median(values) if values else 0.0


def table(report: WriteTurnReport) -> str:
    """The summary table: per database and level, the medians over its imports.

    Args:
        report: The report.

    Returns:
        The Markdown table.
    """
    lines = [
        (
            "| database | at once | imports | total (s) | waiting (s) | holding (s) "
            "| waiting share (min to max) | holding share | turns | longest wait (s) |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for database, about in report.databases.items():
        for level in report.levels:
            runs = [r for r in report.imports if r.database == database and r.level == level]
            if not runs:
                continue
            shares = [r.waiting_share for r in runs]
            lines.append(
                f"| {database} {about.split(' ')[0]} | {level} | {len(runs)} "
                f"| {_median([r.total_seconds for r in runs]):.2f} "
                f"| {_median([r.wait_seconds for r in runs]):.2f} "
                f"| {_median([r.hold_seconds for r in runs]):.2f} "
                f"| {_median(shares):.1%} ({min(shares):.1%} to {max(shares):.1%}) "
                f"| {_median([r.holding_share for r in runs]):.1%} "
                f"| {round(_median([r.turns for r in runs]))} "
                f"| {max(r.longest_wait_seconds for r in runs):.2f} |"
            )
    return "\n".join(lines)


def page_block(report: WriteTurnReport) -> str:
    """The block of docs/benchmark/ingestion/write-turns.md: the run, then the table.

    Args:
        report: The report.

    Returns:
        The Markdown.
    """
    m = report.machine
    run_lines = [
        (
            f"- Started {report.started_at}; ExactDocs `{report.exactdocs}` at "
            f"`{report.exactdocs_commit[:12]}`."
        ),
        (
            f"- {m.platform}, {m.cpus} CPUs, {m.memory_gib:g} GiB of memory, Python {m.python}"
            + (f"; {m.note}" if m.note else "")
            + "."
        ),
        "- Databases: "
        + ", ".join(f"{name} {about}" for name, about in report.databases.items())
        + "".join(f"; {name} not run: {why}" for name, why in report.skipped.items())
        + ".",
        (
            f"- Each import: {report.corpus}. Each level ran {report.rounds} times, on a fresh "
            "database each time; one process per library."
        ),
    ]
    note = (
        "Medians over the imports of each level. *Waiting* and *holding* are the sums of the "
        "import's write turns (the `database.write_turn` spans under it); the shares are of the "
        "import's total time."
    )
    return "\n".join(run_lines) + "\n\n" + table(report) + "\n\n" + note


def markdown(report: WriteTurnReport) -> str:
    """The Markdown summary (``write-turns.md``).

    Args:
        report: The report.

    Returns:
        The summary.
    """
    return (
        "# Write turns\n\n"
        "How much of an import's time waits for the shared write turn (#700).\n\n"
        + page_block(report)
        + "\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark (or, with ``--child``, one of its processes).

    Args:
        argv: The arguments; ``None``: the command line's.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(prog="just write-turn-bench", description=__doc__)
    parser.add_argument("--levels", default=",".join(map(str, LEVELS)), help="e.g. 1,2,4")
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument(
        "--postgres-url",
        default=os.environ.get(POSTGRES_URL_VARIABLE) or None,
        help=(
            f"a server and a role that may create databases (or {POSTGRES_URL_VARIABLE}, "
            "which keeps a password off the command line)"
        ),
    )
    parser.add_argument("--only", choices=(SQLITE, POSTGRESQL), help="run on one database only")
    parser.add_argument("--note", default="", help="what else the machine was doing")
    parser.add_argument("--out", type=Path, default=REPORT_DIR, help="where the report goes")
    parser.add_argument("--child", nargs=3, metavar=("DATA", "LIBRARY", "REPO"))
    args = parser.parse_args(argv)
    if args.child:
        data, library, repository = args.child
        sys.stdout.write(asyncio.run(child(Path(data), library, Path(repository))) + "\n")
        return 0
    report = run(
        levels=[int(level) for level in args.levels.split(",")],
        rounds=args.rounds,
        postgres_url=args.postgres_url,
        note=args.note,
        databases=(args.only,) if args.only else (SQLITE, POSTGRESQL),
    )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{REPORT_NAME}.json").write_text(report.model_dump_json(indent=2) + "\n", "utf-8")
    summary = markdown(report)
    (args.out / f"{REPORT_NAME}.md").write_text(summary, "utf-8")
    sys.stdout.write(summary)
    return 0
