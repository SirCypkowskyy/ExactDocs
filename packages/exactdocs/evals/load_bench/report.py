"""The load benchmark's report: what ran where, each cell's runs, and its Markdown.

A cell is one server (a database and a number of processes), one transport (REST or MCP
``search_docs``) and one concurrency. It ran ``repeats`` times; the report keeps every run and
gives the median of the runs' rates and latency percentiles, with the lowest and highest rate, so
the spread between runs on a shared machine is in the table rather than hidden by one number.
"""

import statistics
from collections.abc import Sequence
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from load_bench.corpus import CorpusSize, CorpusSpec
from load_bench.load import LIMIT, Measured, Transport, percentile

type Database = Literal["sqlite", "postgres"]

MS: Final[float] = 1000.0
ENGINES: Final[dict[str, str]] = {
    "fts5": "SQLite's FTS5 (BM25)",
    "postgres_fts": "PostgreSQL's full-text search (`pg_search` not installed)",
    "pg_search": "ParadeDB's `pg_search` (BM25)",
}
"""How the report names each search engine ``/healthz`` reports."""
TRANSPORT_TITLES: Final[dict[str, str]] = {
    "rest": "REST: `GET /api/v1/libraries/{owner}/{repo}/search`",
    "mcp": "MCP: `search_docs` over Streamable HTTP",
}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RunStats(_Model):
    """One run of a cell."""

    requests: int
    """Searches that succeeded inside the window."""
    errors: int
    """Searches that failed inside the window."""
    rate: float
    """Searches that succeeded per second."""
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    client_cpu: float
    """The load generator's CPU, in cores."""
    server_cpu: float | None
    """The server's processes' CPU, in cores (``None``: not measured)."""
    machine_cpu: float | None
    """The whole machine's busy CPU, in cores, other work included (``None``: not measured)."""
    process_cpu: list[float] = []
    """Each serving process's CPU, in cores, in PID order (empty: not measured)."""
    load_average: float | None
    """The machine's 1-minute load average at the end of the window."""


def run_stats(measured: Measured) -> RunStats:
    """Summarize one run.

    Returns:
        Its counts, rate, percentiles (milliseconds) and CPU.
    """

    def ms(q: float) -> float | None:
        return round(percentile(measured.latencies, q) * MS, 2) if measured.latencies else None

    def cores(value: float | None) -> float | None:
        return None if value is None else round(value, 2)

    return RunStats(
        requests=len(measured.latencies),
        errors=measured.errors,
        rate=round(measured.rate, 2),
        p50_ms=ms(50),
        p95_ms=ms(95),
        p99_ms=ms(99),
        client_cpu=round(measured.client_cpu, 2),
        server_cpu=cores(measured.server_cpu),
        machine_cpu=cores(measured.machine_cpu),
        process_cpu=list(measured.worker_cpu),
        load_average=cores(measured.load_average),
    )


def _median(values: Sequence[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return round(statistics.median(present), 2) if present else None


class Cell(_Model):
    """One server, transport and concurrency: every run and their medians."""

    transport: Transport
    concurrency: int
    """Searches in flight at once."""
    runs: list[RunStats]
    rate: float
    """The median of the runs' rates."""
    rate_min: float
    rate_max: float
    p50_ms: float | None
    """The median of the runs' p50; likewise p95 and p99."""
    p95_ms: float | None
    p99_ms: float | None
    errors: int
    """Failed searches over every run."""
    client_cpu: float
    """The highest client CPU of any run, in cores."""
    server_cpu: float | None
    """The median server CPU, in cores."""
    machine_cpu: float | None
    """The median machine CPU, in cores."""
    busiest_process_cpu: float | None = None
    """The median over the runs of the busiest serving process's CPU, in cores."""
    idlest_process_cpu: float | None = None
    """The median over the runs of the idlest serving process's CPU: far below the busiest one,
    the load did not reach every process evenly."""


def cell(transport: Transport, concurrency: int, runs: Sequence[RunStats]) -> Cell:
    """A cell from its runs.

    Returns:
        The cell, with the medians over the runs.

    Raises:
        ValueError: No run.
    """
    if not runs:
        message = "a cell needs at least one run"
        raise ValueError(message)
    rates = [r.rate for r in runs]
    return Cell(
        transport=transport,
        concurrency=concurrency,
        runs=list(runs),
        rate=round(statistics.median(rates), 2),
        rate_min=min(rates),
        rate_max=max(rates),
        p50_ms=_median([r.p50_ms for r in runs]),
        p95_ms=_median([r.p95_ms for r in runs]),
        p99_ms=_median([r.p99_ms for r in runs]),
        errors=sum(r.errors for r in runs),
        client_cpu=max(r.client_cpu for r in runs),
        server_cpu=_median([r.server_cpu for r in runs]),
        machine_cpu=_median([r.machine_cpu for r in runs]),
        busiest_process_cpu=_median([max(r.process_cpu, default=None) for r in runs]),
        idlest_process_cpu=_median([min(r.process_cpu, default=None) for r in runs]),
    )


class ServerResult(_Model):
    """One server: a database, a number of processes, and its cells."""

    database: Database
    processes: int
    """Server processes behind the one address."""
    search_engine: str
    """What answered: ``fts5``, ``postgres_fts`` or ``pg_search``."""
    found: str
    """How many of the first queries found something: a check that searches hit (``50 of 50``)."""
    cells: list[Cell]

    @property
    def name(self) -> str:
        """The server, for a table.

        Returns:
            ``SQLite, 1 process`` or ``PostgreSQL, 4 processes``.
        """
        database = "SQLite" if self.database == "sqlite" else "PostgreSQL"
        return f"{database}, {self.processes} process{'es' if self.processes > 1 else ''}"


class Machine(_Model):
    """Where it ran."""

    platform: str
    """``Linux x86_64``."""
    cpu_model: str
    cpus: int
    """``os.cpu_count()``."""
    usable_cpus: int
    """CPUs this process may run on (its affinity)."""
    memory_gb: float
    python: str


class LoadReport(_Model):
    """A whole run of ``just load-bench``."""

    date: str
    """When it started, ISO 8601 UTC."""
    exactdocs_version: str
    exactdocs_commit: str
    """``-dirty`` with uncommitted changes."""
    machine: Machine
    note: str = ""
    """What the operator said about the conditions (``--note``)."""
    sqlite_version: str
    postgres_version: str | None
    """``None``: PostgreSQL did not run."""
    corpus: CorpusSpec
    corpus_size: CorpusSize
    mode: str = "bm25"
    limit: int = LIMIT
    """Results per search."""
    warmup: float
    """Seconds of load before each window."""
    duration: float
    """Each window's length, in seconds."""
    repeats: int
    """Runs per cell."""
    keep_alive: bool = False
    """Whether each search reused a kept connection (``--keep-alive``) or opened its own."""
    concurrency: list[int]
    transports: list[Transport]
    servers: list[ServerResult]
    skipped: list[str]
    """What did not run, and why."""


def _num(value: float | None, digits: int = 1) -> str:
    return "-" if value is None else f"{value:,.{digits}f}"


def _cores(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def _commit(commit: str) -> str:
    """A commit for the report, saying when the run had uncommitted changes.

    Returns:
        Its first 12 characters in backticks, then "with uncommitted changes" for a dirty run.
    """
    sha = commit.removesuffix("-dirty")
    return f"`{sha[:12]}`" + (" with uncommitted changes" if commit.endswith("-dirty") else "")


def _spread(c: Cell, processes: int) -> str:
    if processes <= 1 or c.busiest_process_cpu is None or c.idlest_process_cpu is None:
        return "-"
    return f"{c.busiest_process_cpu:.2f} / {c.idlest_process_cpu:.2f}"


def _order_line(report: LoadReport) -> str:
    """In what order the servers ran, from the report's servers.

    Returns:
        A Markdown list item.
    """
    within = "every cell's first run, then every second run, and so on"
    if len(report.servers) <= 1:
        return f"- Order: {within}."
    names = ", then ".join(s.name for s in report.servers)
    return (
        f"- Order: one server at a time ({names}), each after the last; within a server, "
        f"{within}. Servers are therefore compared across different moments of the machine."
    )


def _loop_line(report: LoadReport) -> str:
    """The closed loop's consequence, and how many searches a window at 1 in flight held.

    Returns:
        A Markdown list item.
    """
    line = (
        "- Closed loop: a new search starts only when one ends, so at saturation the latency is "
        "about the searches in flight divided by the rate; more arrivals than the rate (an open "
        "loop) would make it grow without bound."
    )
    held = [
        r.requests for s in report.servers for c in s.cells if c.concurrency == 1 for r in c.runs
    ]
    if held:
        line += (
            f" At 1 in flight a window held {min(held)} to {max(held)} searches, so its p99 is "
            "close to the slowest one."
        )
    return line


def _load_line(report: LoadReport) -> str:
    """The machine's load average over the run, from every run's.

    Returns:
        A Markdown list item; empty when it was not measured.
    """
    loads = [
        r.load_average
        for s in report.servers
        for c in s.cells
        for r in c.runs
        if r.load_average is not None
    ]
    if not loads:
        return ""
    return (
        f"- Machine load (1-minute load average at the end of each window): {loads[0]:.1f} at the "
        f"first, {loads[-1]:.1f} at the last, {min(loads):.1f} to {max(loads):.1f} over the run."
    )


def run_lines(report: LoadReport) -> list[str]:
    """What ran: the commit, machine, databases, corpus and load.

    Returns:
        Markdown list items.
    """
    m, c, s = report.machine, report.corpus, report.corpus_size
    engines = sorted({server.search_engine for server in report.servers})
    pg = (
        f"PostgreSQL {report.postgres_version}"
        if report.postgres_version
        else "PostgreSQL did not run"
    )
    concurrency = ", ".join(str(n) for n in report.concurrency)
    lines = [
        (f"- Started {report.date}; ExactDocs at commit {_commit(report.exactdocs_commit)}."),
        (
            f"- Machine: {m.platform}, {m.cpu_model}, {m.cpus} CPUs ({m.usable_cpus} usable), "
            f"{m.memory_gb:.1f} GB memory; Python {m.python}. The load generator runs on the same "
            "machine."
        ),
        f"- Databases: SQLite {report.sqlite_version}; {pg}.",
        "- Search engines: "
        + ("; ".join(ENGINES.get(e, f"`{e}`") for e in engines) or "none")
        + ".",
        (
            f"- Corpus (seed {c.seed}): {s.libraries} libraries of {c.versions} versions each, "
            f"{s.versions} versions; {s.articles} articles of {c.sections} sections "
            f"({c.words} words each) per version; {s.chunks_per_version:,} chunks per version, "
            f"{s.chunk_rows:,} distinct chunks stored; {c.queries} queries."
        ),
        (
            f"- Load: {report.mode.upper()}, {report.limit} results per search, one exact version "
            f"each; {concurrency} searches in flight; {report.warmup:g} s warm-up then "
            f"{report.duration:g} s measured; {report.repeats} "
            f"run{'s' if report.repeats > 1 else ''} per cell; "
            + (
                "each search on a connection kept open (`--keep-alive`)."
                if report.keep_alive
                else "each search on a new connection."
            )
        ),
        _order_line(report),
        _loop_line(report),
        _load_line(report),
    ]
    lines = [line for line in lines if line]
    if report.note:
        lines.append(f"- Conditions: {report.note}")
    lines += [f"- Skipped: {reason}" for reason in report.skipped]
    return lines


def best_table(report: LoadReport) -> list[str]:
    """The highest median rate each server reached per transport, and at what concurrency.

    Returns:
        Markdown table lines.
    """
    lines = [
        "| Server | Transport | Best searches/s (median) | At in flight | p95 there (ms) |",
        "|---|---|---|---|---|",
    ]
    for server in report.servers:
        for transport in report.transports:
            cells = [c for c in server.cells if c.transport == transport]
            if not cells:
                continue
            best = max(cells, key=lambda c: c.rate)
            lines.append(
                f"| {server.name} | {transport.upper()} | {_num(best.rate)} "
                f"| {best.concurrency} | {_num(best.p95_ms)} |"
            )
    return lines


def transport_table(report: LoadReport, transport: Transport) -> list[str]:
    """Every cell of one transport.

    Returns:
        Markdown table lines.
    """
    lines = [
        (
            "| Server | In flight | Searches/s (median) | Lowest-highest run | p50 ms | p95 ms "
            "| p99 ms | Errors | Client CPU | Server CPU | Busiest / idlest process | Machine CPU |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for server in report.servers:
        for c in server.cells:
            if c.transport != transport:
                continue
            lines.append(
                f"| {server.name} | {c.concurrency} | {_num(c.rate)} "
                f"| {_num(c.rate_min)}-{_num(c.rate_max)} | {_num(c.p50_ms)} "
                f"| {_num(c.p95_ms)} | {_num(c.p99_ms)} | {c.errors} | {_cores(c.client_cpu)} "
                f"| {_cores(c.server_cpu)} | {_spread(c, server.processes)} "
                f"| {_cores(c.machine_cpu)} |"
            )
    return lines


def body(report: LoadReport) -> str:
    """The report without its title and introduction: what a benchmark page shows.

    Returns:
        The Markdown.
    """
    parts = ["\n".join(run_lines(report))]
    if report.servers:
        parts += ["### Best rate per server", "\n".join(best_table(report))]
        for transport in report.transports:
            parts += [
                f"### {TRANSPORT_TITLES[transport]}",
                "\n".join(transport_table(report, transport)),
            ]
        found = "; ".join(f"{s.name}: {s.found}" for s in report.servers)
        parts.append(
            "CPU is in cores (1.00: one core busy for the whole window): the load generator's "
            "own process; the server's process tree (not PostgreSQL's processes); the busiest and "
            "the idlest serving process, which show whether the load reached every process; and "
            f"the whole machine, other work on it included. Queries that found something: {found}."
        )
    return "\n\n".join(parts) + "\n"


def markdown(report: LoadReport) -> str:
    """The whole report, as ``just load-bench`` writes it.

    Returns:
        The Markdown.
    """
    intro = (
        "Searches per second and latency of BM25 search over REST and MCP `search_docs` at "
        "fixed numbers of searches in flight, on one SQLite process and on PostgreSQL with "
        "several processes behind one address (docs/evals/load.md)."
    )
    return f"# Search load benchmark\n\n{intro}\n\n{body(report)}"
