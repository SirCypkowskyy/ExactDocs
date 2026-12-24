"""Refuse because there is no ``git``."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Never

from exactdocs.ingestion.errors import GitNotInstalledError


async def git_missing() -> Never:
    """Refuse: there is no ``git``.

    Raises:
        GitNotInstalledError: Always.
    """
    raise GitNotInstalledError


@asynccontextmanager
async def no_git() -> AsyncGenerator[Path]:
    """Refuse on entry: there is no ``git``.

    Yields:
        Never.

    Raises:
        GitNotInstalledError: Always, when entered.
    """
    raise GitNotInstalledError
    yield  # pragma: no cover
