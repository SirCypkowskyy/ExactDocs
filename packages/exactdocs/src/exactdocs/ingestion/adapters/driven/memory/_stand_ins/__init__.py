"""Stand-ins for ports a test does not use."""

from exactdocs.ingestion.adapters.driven.memory._stand_ins._copier import NoCopier
from exactdocs.ingestion.adapters.driven.memory._stand_ins._index import NoIndex
from exactdocs.ingestion.adapters.driven.memory._stand_ins._removals import NoRemovals
from exactdocs.ingestion.adapters.driven.memory._stand_ins._stored_tags import NoStoredTags

__all__ = ["NoCopier", "NoIndex", "NoRemovals", "NoStoredTags"]
