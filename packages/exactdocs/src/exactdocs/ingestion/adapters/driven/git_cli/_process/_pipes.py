"""Read a git process's pipes within a cap, and end the process with its helpers."""

import asyncio
import os
import signal
import sys
from asyncio.subprocess import Process
from contextlib import suppress

from exactdocs.ingestion.constants._git import _DRAIN_SECONDS, MAX_STDERR


async def read(process: Process, stream: asyncio.StreamReader | None, cap: int | None) -> bytearray:
    """Read to the end keeping at most ``cap + 1`` bytes (``MAX_STDERR`` if no cap).

    Going over ``cap`` kills the process group, so a server that streams forever is cut off at
    once instead of when the timeout fires.

    Args:
        process: The process, killed when it prints too much.
        stream: Its stdout or stderr.
        cap: The most bytes it may print; None keeps ``MAX_STDERR`` bytes and never kills.

    Returns:
        What was kept: appended in place and returned as is, so a tree listing is never copied.
    """
    limit = MAX_STDERR if cap is None else cap
    kept = bytearray()
    while stream and (chunk := await stream.read(65536)):
        kept += chunk[: limit + 1 - len(kept)]
        if cap is not None and len(kept) > cap:
            kill_group(process)
    return kept


async def settle(process: Process) -> None:
    """Read a killed process's pipes to EOF, then wait for it, for at most ``_DRAIN_SECONDS``.

    After a timeout or a cancellation the process is killed while its output is still unread.
    Its transport (and the pipe file descriptors) only closes once every pipe has reached EOF
    and the exit has been seen, so without this they stay open until the event loop happens
    to run again. ``wait()`` itself only returns once the pipes are closed if the process was
    still running when it was called, so it sits inside the bound too: a helper that left the
    process group could keep a pipe open for as long as it lives. The child is reaped either
    way; only its transport then closes later, when that helper exits.

    Args:
        process: The process.
    """
    with suppress(TimeoutError):
        async with asyncio.timeout(_DRAIN_SECONDS):
            for stream in (process.stdout, process.stderr):
                while stream and await stream.read(65536):
                    pass
            await process.wait()


def kill_group(process: Process) -> None:
    """Kill the process and every helper in its process group (the process alone on Windows).

    Args:
        process: The process.
    """
    # macOS answers EPERM, not ESRCH, when only unreaped zombies are left in the group; the
    # group is our child's, so EPERM means nothing is left to kill.
    with suppress(ProcessLookupError, PermissionError):
        if sys.platform == "win32":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
