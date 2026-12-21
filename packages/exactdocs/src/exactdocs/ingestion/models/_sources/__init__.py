"""What a library imports from.

Its chunking settings, the files it selects, its ``context7.json`` and the versions it has.
"""

from exactdocs.ingestion.models._sources._chunking import ChunkingConfig
from exactdocs.ingestion.models._sources._context7 import Context7Config, PreviousVersion
from exactdocs.ingestion.models._sources._selection import PathSelection
from exactdocs.ingestion.models._sources._versions import ImportedRef

__all__ = [
    "ChunkingConfig",
    "Context7Config",
    "ImportedRef",
    "PathSelection",
    "PreviousVersion",
]
