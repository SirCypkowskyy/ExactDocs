"""Run an app for the length of a test: its lifespan, or its container alone.

``serving`` runs the lifespan for the length of an async fixture (#203). The lifespan is the
container's one run (``Container.running()``) plus the MCP session manager. pytest-asyncio sets a
fixture up and tears it down in different tasks, and the session manager's anyio task group must
be left in the task that entered it, so the lifespan gets a task of its own.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import Any

import pytest
from fastapi import FastAPI

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.serving.probes import Probes, _app

PATIENT_SECONDS = 30.0
"""How long a probe waits for the database where a test is about its answer, not its speed."""


@asynccontextmanager
async def serving(app: FastAPI) -> AsyncGenerator[FastAPI]:
    """Start the app's lifespan in its own task, yield the started app, then stop it.

    Yields:
        The app, its lifespan started.
    """
    started: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    stop = asyncio.Event()

    async def run() -> None:
        try:
            async with app.router.lifespan_context(app):
                if not started.done():  # cancelled while starting: nobody waits for it any more
                    started.set_result(None)
                await stop.wait()
        except BaseException as exc:
            if started.done():
                raise
            started.set_exception(exc)  # startup failed: raised where the fixture awaits it

    task = asyncio.create_task(run())
    try:
        await started
        yield app
    finally:
        stop.set()
        if not started.done() or started.cancelled():
            # Interrupted while starting: stop the startup instead of waiting for it. The
            # cancellation that got us here is already on its way out.
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        else:
            await task


@asynccontextmanager
async def without_lifespan(
    container: Container, *, jobs: bool = True, budget: float = PATIENT_SECONDS
) -> AsyncGenerator[FastAPI]:
    """Run the container alone, without the MCP session manager, and yield its app.

    The lifespan also settles the probes' checks before the engine is disposed. Without it, a
    check that outlasted its budget on a slow machine stranded its connection, which failed a
    later test (#1169). So the checks are settled here, and by default a probe waits long enough
    for its answer not to depend on the machine.

    Args:
        container: The instance to run.
        jobs: Whether it runs its job worker and nightly upkeep.
        budget: Seconds each probe waits for the database.

    Yields:
        The app.
    """
    built: list[Probes] = []

    def kept(**fields: Any) -> Probes:
        built.append(Probes(**fields))
        return built[-1]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_app, "Probes", kept)
        app = create_app(container)
    [probes] = built
    for check in probes.checks:
        check.budget = budget
    async with container.running(jobs=jobs):
        try:
            yield app
        finally:
            await probes.settle(PATIENT_SECONDS)
