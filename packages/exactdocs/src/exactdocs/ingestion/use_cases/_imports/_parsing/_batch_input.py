"""What one parse-and-chunk step of an import needs, all of it fixed by the steps before it."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exactdocs.ingestion.models import ArticleChunk, ImportSource
from exactdocs.ingestion.ports.driven import Chunker
from exactdocs.ingestion.use_cases._imports._reading._converters import VersionConverters


@dataclass(frozen=True, slots=True, kw_only=True)
class BatchInput:
    """What one parse-and-chunk step needs, all of it fixed by the steps before it."""

    paths: Sequence[str]
    """The files of this step, in order."""
    first: int
    """How many files the steps before this one took."""
    total: int
    """How many files the import takes in all."""
    used: int
    """Bytes of text taken by the steps before this one."""
    known: Mapping[str, tuple[ArticleChunk, ...]]
    """Chunks of the blobs the steps before this one took."""
    source: ImportSource
    """The library's settings."""
    config_hash: str
    """The chunker's ``config_hash``."""
    chunker: Chunker
    """Cuts with the chunking the import read first."""
    converters: VersionConverters
    """Write the version's articles in other markups as Markdown."""
    library: str
    """The library ID."""
    ref: str
    """The version's ref."""
