"""What ``CatalogModule.build`` uses for an optional adapter it is not given.

A local process without accounts, and tests, leave these adapters out.
"""

from exactdocs.catalog.module._stand_ins._access import EveryoneMayDoAnything
from exactdocs.catalog.module._stand_ins._counts import ScannedArticleCounts
from exactdocs.catalog.module._stand_ins._entries import ScannedEntries
from exactdocs.catalog.module._stand_ins._instructions import NoInstructions
from exactdocs.catalog.module._stand_ins._logos import NoLogos
from exactdocs.catalog.module._stand_ins._titles import NoTitles

__all__ = [
    "EveryoneMayDoAnything",
    "NoInstructions",
    "NoLogos",
    "NoTitles",
    "ScannedArticleCounts",
    "ScannedEntries",
]
