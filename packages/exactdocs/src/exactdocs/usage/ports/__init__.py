"""Ports of the usage domain, the ``Protocol`` types its use cases are written against.

- ``driving``: what the outside may ask of usage. Driving adapters and bridges call these.
- ``driven``: what usage needs from the outside. Driven adapters and bridges implement these.

This package re-exports both, so ``from exactdocs.usage.ports import X`` works for any port.
"""

from exactdocs.usage.ports.driven import LibraryAccess, People, UsageCounts
from exactdocs.usage.ports.driving import (
    FlushUsage,
    GetAccountUsage,
    GetLeaderboard,
    GetUsageSettings,
    GetUsageStats,
    PruneUsage,
    RecordUsage,
)

__all__ = [
    "FlushUsage",
    "GetAccountUsage",
    "GetLeaderboard",
    "GetUsageSettings",
    "GetUsageStats",
    "LibraryAccess",
    "People",
    "PruneUsage",
    "RecordUsage",
    "UsageCounts",
]
