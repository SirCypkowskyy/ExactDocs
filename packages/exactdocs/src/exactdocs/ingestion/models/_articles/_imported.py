"""An article as an import parsed it, with its chunks and tags."""

from dataclasses import dataclass
from typing import Any

from exactdocs.ingestion.models._articles._chunks import ArticleChunk
from exactdocs.ingestion.models._articles._tags import ImportedTags


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedArticle:
    """An article ready to publish: its text, metadata and chunks."""

    path: str
    """The file's repository path."""
    blob_sha: str
    """The file's git blob SHA."""
    title: str
    """The article's title."""
    tags: tuple[str, ...]
    """The tags its chunks carry: imported (path rules first, then front matter), and once the
    catalog has the article, the manual ones too."""
    imported: ImportedTags
    """The imported tags, and which come from the front matter and which from path rules."""
    front_matter: dict[str, Any]
    """The front matter as loaded."""
    content: str
    """The body, verbatim (invisible characters removed)."""
    chunks: tuple[ArticleChunk, ...]
    """The body's chunks, in order."""
