"""Import paths that callers outside the source name, so the exposure rules leave them alone."""

from pathlib import Path
from typing import Final

STORED_TYPES: Final[Path] = Path(__file__).resolve().parents[3] / "ingestion"
"""Directory of the lists of import paths that stored job steps name."""
STORED_TYPE_LISTS: Final[tuple[str, ...]] = ("jobs-*-types.txt", "jobs-*-errors.txt")
"""File names of those lists. Each line is one path that must stay importable."""
EXTERNAL_CONTRACTS: Final[frozenset[str]] = frozenset(
    {
        # The ``exactdocs`` console script in packages/exactdocs/pyproject.toml.
        "exactdocs.bootstrap.cli.main",
    }
)
"""Names a caller outside the source reaches by path, next to the stored step types."""
