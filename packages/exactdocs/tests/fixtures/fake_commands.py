"""Fake executables for tests that run a shell script: written once, first on ``PATH``.

The ``fake_commands`` fixture in ``tests/ci/conftest.py`` hands this to the tests there (#822).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class FakeCommands:
    """Fake executables written into one directory."""

    directory: Path
    """Where the executables are."""
    path: str
    """A ``PATH`` with ``directory`` first."""


class WriteFakeCommands(Protocol):
    """The ``fake_commands`` fixture: writes fake executables and returns where they are."""

    def __call__(
        self,
        commands: Mapping[str, str],
        *,
        directory: Path | None = None,
        rest: str | None = None,
    ) -> FakeCommands:
        """Write each command into ``directory`` and make it executable.

        Args:
            commands: Name to body. A body that starts with ``#!`` is written as it is (a Python
                stand-in, say); any other body is a ``/bin/sh`` script.
            directory: Where to write them; ``bin`` under the test's ``tmp_path`` when ``None``.
                Created if missing, and may already hold commands from an earlier call.
            rest: What follows ``directory`` in the returned ``PATH``; the caller's ``PATH``
                when ``None`` (pass ``/usr/bin:/bin`` to keep the host's other tools out).

        Returns:
            The directory and a ``PATH`` that finds these commands first.
        """
        ...


def fake_commands_in(tmp_path: Path) -> WriteFakeCommands:
    """Write fake executables under ``tmp_path``.

    Args:
        tmp_path: The test's temporary directory; commands go to its ``bin`` by default.

    Returns:
        The writer the ``fake_commands`` fixture returns.
    """

    def write(
        commands: Mapping[str, str],
        *,
        directory: Path | None = None,
        rest: str | None = None,
    ) -> FakeCommands:
        where = tmp_path / "bin" if directory is None else directory
        where.mkdir(parents=True, exist_ok=True)
        for name, body in commands.items():
            executable = where / name
            script = body if body.startswith("#!") else f"#!/bin/sh\n{body}\n"
            executable.write_text(script, encoding="utf-8")
            executable.chmod(0o755)
        tail = os.environ["PATH"] if rest is None else rest
        return FakeCommands(directory=where, path=f"{where}{os.pathsep}{tail}")

    return write
