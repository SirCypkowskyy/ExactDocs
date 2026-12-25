"""Running a blocking model call off the event loop."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Executor


async def run[T](executor: Executor, call: Callable[[], T]) -> T:
    """Run a blocking model call on the executor.

    Args:
        executor: The local models' thread pool.
        call: The call.

    Returns:
        What it returned.
    """
    return await asyncio.get_running_loop().run_in_executor(executor, call)
