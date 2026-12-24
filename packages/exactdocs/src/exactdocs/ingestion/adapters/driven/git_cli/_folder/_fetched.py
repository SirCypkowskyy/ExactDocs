"""``Trees``: a fetched commit without its blobs."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._process._output import Output


@dataclass(frozen=True, slots=True, kw_only=True)
class Trees:
    """A blob-less fetch of one commit: its folder, and ``git`` steps under its deadline."""

    git: Callable[..., Awaitable[Output]]
    """Runs one git step in the folder, under the fetch's deadline."""
    ssh: bool
    """Whether the repository is reached over ssh."""
    folder: Path
    """The fetch's folder."""
    deadline: float
    """Loop time by which every step must have finished."""
