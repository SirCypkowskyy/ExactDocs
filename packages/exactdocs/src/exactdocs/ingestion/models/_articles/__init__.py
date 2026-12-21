"""What an import takes from a repository's files.

Its articles and their chunks and tags, its images and instruction files, what its README says
and the files git saw renamed.
"""

from exactdocs.ingestion.models._articles._chunks import ArticleChunk, ChunkHeading
from exactdocs.ingestion.models._articles._images import ImportedImage, sniff_image
from exactdocs.ingestion.models._articles._imported import ImportedArticle
from exactdocs.ingestion.models._articles._instructions import (
    ImportedInstruction,
    InstructionPolicy,
)
from exactdocs.ingestion.models._articles._readme import ReadmeSummary
from exactdocs.ingestion.models._articles._renames import GitRename
from exactdocs.ingestion.models._articles._tags import (
    ImportedTags,
    TagRule,
    article_tags,
    imported_tags,
)

__all__ = [
    "ArticleChunk",
    "ChunkHeading",
    "GitRename",
    "ImportedArticle",
    "ImportedImage",
    "ImportedInstruction",
    "ImportedTags",
    "InstructionPolicy",
    "ReadmeSummary",
    "TagRule",
    "article_tags",
    "imported_tags",
    "sniff_image",
]
