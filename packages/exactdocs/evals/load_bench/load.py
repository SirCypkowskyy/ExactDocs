"""The load: a fixed number of searches in flight, over REST or MCP, for a fixed time.

A closed loop: ``concurrency`` tasks share one HTTP client and each sends its next search as soon
as the last one answered, taking the queries in turn. By default each search opens a connection of
its own: the server's processes share one listening socket, and a kept connection stays with the
process that accepted it, so a few kept connections can leave some processes idle. Searches that
end during the warm-up are dropped; those that end inside the measured window are counted, with
their latency from send to the last byte of the answer. A search fails when the answer is not a
200, or (MCP) is a JSON-RPC error or a tool error.

The client runs in this process, on one core, so its own CPU time is measured too: near a whole
core, the client and not the server limits the rate. Where ``/proc`` exists, the CPU time of each
serving process, of the server's whole process tree and of the machine over the window is read
as well.
"""

import asyncio
import itertools
import json
import math
import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Literal

import httpx

from load_bench.corpus import Query

type Transport = Literal["rest", "mcp"]
TRANSPORTS: Final[tuple[Transport, ...]] = ("rest", "mcp")
LIMIT: Final[int] = 5
"""Results per search: ``search_docs``' default."""
MCP_ACCEPT: Final[str] = "application/json, text/event-stream"
TOOL_ERROR: Final[bytes] = b'"isError":true'
RPC_RESULT: Final[bytes] = b'"result":'
HUNDRED: Final[float] = 100.0
"""The largest percentile."""
REQUEST_SECONDS: Final[float] = 60.0
"""How long one search may take before it counts as failed."""


def percentile(values: Sequence[float], q: float) -> float:
    """The ``q``-th percentile, linearly interpolated between the closest ranks.

    The same as NumPy's default (``linear``): 0 is the smallest value, 100 the largest.

    Args:
        values: The sample; need not be sorted.
        q: The percentile, 0 to 100.

    Returns:
        The percentile; ``nan`` for an empty sample.

    Raises:
        ValueError: ``q`` is outside 0 to 100.
    """
    if not 0 <= q <= HUNDRED:
        message = f"a percentile is between 0 and 100, not {q}"
        raise ValueError(message)
    if not values:
        return math.nan
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / HUNDRED
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


@dataclass(frozen=True, slots=True, kw_only=True)
class Measured:
    """One run of one cell: what ended inside the measured window."""

    seconds: float
    """The window's length."""
    latencies: list[float]
    """Seconds per search that succeeded."""
    errors: int
    """Searches that failed."""
    client_cpu: float
    """This process's CPU time over the window, in cores (1.0: one core busy)."""
    server_cpu: float | None = None
    """The server's processes' CPU time over the window, in cores; ``None``: not measured."""
    worker_cpu: list[float] = field(default_factory=list)
    """Each serving process's CPU over the window, in cores, in PID order; empty: not measured.
    With several processes it shows whether the load reached every one."""
    machine_cpu: float | None = None
    """The whole machine's busy CPU over the window, in cores; ``None``: not measured."""
    load_average: float | None = None
    """The machine's 1-minute load average when the window ended."""

    @property
    def rate(self) -> float:
        """Searches that succeeded per second.

        Returns:
            The rate.
        """
        return len(self.latencies) / self.seconds


def rest_request(client: httpx.AsyncClient, query: Query, _: int) -> httpx.Request:
    """The REST search of one version, BM25.

    Returns:
        The request.
    """
    return client.build_request("GET", rest_path(query), params=rest_params(query))


def rest_path(query: Query) -> str:
    """The REST search's path for a query's library.

    Returns:
        ``/api/v1/libraries/<owner>/<repo>/search``.
    """
    return f"/api/v1/libraries{query.library}/search"


def rest_params(query: Query) -> dict[str, str | int]:
    """The REST search's query parameters: the words, the exact version, BM25 and the limit.

    Returns:
        The parameters.
    """
    return {"q": query.text, "ref": query.ref, "mode": "bm25", "limit": LIMIT}


def mcp_request(client: httpx.AsyncClient, query: Query, number: int) -> httpx.Request:
    """The MCP ``search_docs`` call, BM25, as one stateless JSON-RPC request.

    The server runs MCP stateless (``stateless_http``), so a call needs no session first.

    Returns:
        The request.
    """
    body = {
        "jsonrpc": "2.0",
        "id": number,
        "method": "tools/call",
        "params": {
            "name": "search_docs",
            "arguments": {
                "library": query.library,
                "query": query.text,
                "ref": query.ref,
                "mode": "bm25",
                "limit": LIMIT,
            },
        },
    }
    return client.build_request(
        "POST",
        "/mcp",
        content=json.dumps(body).encode(),
        headers={"content-type": "application/json", "accept": MCP_ACCEPT},
    )


def answered(transport: Transport, status: int, body: bytes) -> bool:
    """Tell whether a search succeeded.

    Args:
        transport: How it was sent.
        status: The HTTP status.
        body: The answer.

    Returns:
        True for a 200 that (MCP) holds a JSON-RPC result that is not a tool error.
    """
    if status != httpx.codes.OK:
        return False
    return transport == "rest" or (RPC_RESULT in body and TOOL_ERROR not in body)


REQUESTS: Final[dict[Transport, Callable[[httpx.AsyncClient, Query, int], httpx.Request]]] = {
    "rest": rest_request,
    "mcp": mcp_request,
}


@dataclass(slots=True)
class _Window:
    start: float
    end: float
    latencies: list[float] = field(default_factory=list)
    errors: int = 0

    def record(self, began: float, ended: float, *, ok: bool) -> None:
        if not self.start <= ended <= self.end:
            return
        if ok:
            self.latencies.append(ended - began)
        else:
            self.errors += 1


def process_seconds(pids: Sequence[int]) -> dict[int, float]:
    """The CPU seconds each process has used, from ``/proc``.

    A process that is gone (or a machine without ``/proc``) is left out; the others are kept.

    Returns:
        Seconds by PID.
    """
    hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    seconds = {}
    for pid in pids:
        try:
            stat = Path(f"/proc/{pid}/stat").read_text("ascii").rsplit(")", 1)[1].split()
            seconds[pid] = (int(stat[11]) + int(stat[12])) / hz  # utime, stime
        except OSError, IndexError, ValueError:
            continue
    return seconds


def cores_between(
    before: Mapping[int, float], after: Mapping[int, float], seconds: float
) -> dict[int, float]:
    """Each process's CPU over a window, in cores, for the processes sampled at both ends.

    Returns:
        Cores by PID (1.0: one core busy for the whole window).
    """
    return {pid: (after[pid] - before[pid]) / seconds for pid in before if pid in after}


def serving_processes(pid: int) -> list[int]:
    """The processes that serve requests: uvicorn's workers when it started some, else ``pid``.

    With several workers uvicorn's supervisor (``pid``) only watches them; each worker is a
    ``multiprocessing`` spawn child. Its resource tracker is not a worker.

    Returns:
        The workers' PIDs, or ``[pid]``.
    """
    workers = []
    for child in _tree([pid]):
        try:
            cmdline = Path(f"/proc/{child}/cmdline").read_bytes()
        except OSError:
            continue
        if b"spawn_main" in cmdline:
            workers.append(child)
    return sorted(workers) or [pid]


def _tree(pids: Sequence[int]) -> list[int]:
    """The processes and every descendant still running, from ``/proc``.

    Returns:
        The PIDs; only ``pids`` without ``/proc``.
    """
    children: dict[int, list[int]] = {}
    proc = Path("/proc")
    for entry in proc.iterdir() if proc.is_dir() else ():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text("ascii").rsplit(")", 1)[1].split()
        except OSError:
            continue
        children.setdefault(int(stat[1]), []).append(int(entry.name))
    found, todo = [], list(pids)
    while todo:
        pid = todo.pop()
        found.append(pid)
        todo += children.get(pid, [])
    return found


def _machine_busy() -> float | None:
    """The machine's busy CPU seconds since boot, over every core, from ``/proc/stat``.

    Returns:
        The seconds; ``None`` where ``/proc`` is missing.
    """
    try:
        fields = Path("/proc/stat").read_text("ascii").split("\n", 1)[0].split()[1:]
    except OSError:
        return None
    hz = os.sysconf("SC_CLK_TCK")
    user, nice, system, _idle, _iowait, irq, softirq, steal = (int(f) for f in fields[:8])
    return (user + nice + system + irq + softirq + steal) / hz


def _load_average() -> float | None:
    try:
        return os.getloadavg()[0]
    except OSError:
        return None


@dataclass(frozen=True, slots=True)
class _Snapshot:
    client: float
    """This process's CPU seconds."""
    server: dict[int, float]
    """Each server process's CPU seconds."""
    machine: float | None
    """The machine's busy CPU seconds."""


@dataclass(slots=True)
class _Cpu:
    """Reads the CPU time of the client, the server's processes and the machine (off the loop)."""

    server_pids: Sequence[int]
    tree: list[int] = field(default_factory=list)
    workers: list[int] = field(default_factory=list)

    def find(self) -> None:
        """Find the server's process tree and its serving processes, once, before the window."""
        if self.server_pids:
            self.tree = _tree(self.server_pids)
            self.workers = serving_processes(self.server_pids[0])

    def sample(self) -> _Snapshot:
        """Read every CPU time now.

        Returns:
            The snapshot.
        """
        return _Snapshot(time.process_time(), process_seconds(self.tree), _machine_busy())

    def measured(
        self, window: _Window, start: _Snapshot, end: _Snapshot, duration: float
    ) -> Measured:
        """What the window counted, with the CPU between two snapshots.

        Returns:
            The run's measurement.
        """
        per_process = cores_between(start.server, end.server, duration)
        machine = (
            None
            if start.machine is None or end.machine is None
            else (end.machine - start.machine) / duration
        )
        return Measured(
            seconds=duration,
            latencies=window.latencies,
            errors=window.errors,
            client_cpu=(end.client - start.client) / duration,
            server_cpu=sum(per_process.values()) if per_process else None,
            worker_cpu=[round(per_process[p], 2) for p in self.workers if p in per_process],
            machine_cpu=machine,
            load_average=_load_average(),
        )


async def drive(
    base_url: str,
    token: str,
    transport: Transport,
    queries: Sequence[Query],
    *,
    concurrency: int,
    warmup: float,
    duration: float,
    server_pids: Sequence[int] = (),
    offset: int = 0,
    keep_alive: bool = False,
) -> Measured:
    """Keep ``concurrency`` searches in flight for ``warmup`` + ``duration`` seconds.

    Args:
        base_url: The server, ``http://127.0.0.1:<port>``.
        token: An API token, sent as ``Authorization: Bearer``.
        transport: ``rest`` or ``mcp``.
        queries: The searches, taken in turn.
        concurrency: Searches in flight at once.
        warmup: Seconds before the window starts.
        duration: The window's length.
        server_pids: The server's processes, whose CPU time is read.
        offset: Where in ``queries`` to start, so runs of one cell do not repeat the same order.
        keep_alive: Keep each connection open across searches; off, each search opens its own.

    Returns:
        What ended inside the window.
    """
    build = REQUESTS[transport]
    # Without keep-alive each search opens its own connection, which whichever process is free
    # accepts; a kept connection stays with the process that accepted it (see docs/evals/load.md).
    limits = httpx.Limits(
        max_connections=concurrency, max_keepalive_connections=concurrency if keep_alive else 0
    )
    headers = {"authorization": f"Bearer {token}"}
    counter = itertools.count(offset)
    cpu = _Cpu(server_pids)
    await asyncio.to_thread(cpu.find)
    async with httpx.AsyncClient(
        base_url=base_url, headers=headers, limits=limits, timeout=REQUEST_SECONDS
    ) as client:
        now = time.perf_counter()
        window = _Window(start=now + warmup, end=now + warmup + duration)

        async def search() -> None:
            while (began := time.perf_counter()) < window.end:
                number = next(counter)
                request = build(client, queries[number % len(queries)], number)
                try:
                    response = await client.send(request)
                    ok = answered(transport, response.status_code, response.content)
                except httpx.HTTPError:
                    ok = False
                window.record(began, time.perf_counter(), ok=ok)

        async def first() -> _Snapshot:
            await asyncio.sleep(max(0.0, window.start - time.perf_counter()))
            return await asyncio.to_thread(cpu.sample)

        sampler = asyncio.create_task(first())
        searches = [asyncio.create_task(search()) for _ in range(concurrency)]
        start = await sampler
        await asyncio.sleep(max(0.0, window.end - time.perf_counter()))
        end = await asyncio.to_thread(cpu.sample)
        await asyncio.gather(*searches)
    return cpu.measured(window, start, end, duration)
