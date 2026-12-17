"""Keep an exported library entry together with its explanatory notes."""

from dataclasses import dataclass
from typing import Any

# --- sources export ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportedLibrary:
    """One library as ``sources export`` writes it: its entry, or why it has none."""

    library: str
    """The library ID, as the instance spells it."""
    entry: dict[str, Any] | None
    """Its sources entry in the file's key order; ``None``: it cannot be declared (``notes``)."""
    notes: tuple[str, ...] = ()
    """What the entry cannot say, each after the library ID in a comment line above it."""
