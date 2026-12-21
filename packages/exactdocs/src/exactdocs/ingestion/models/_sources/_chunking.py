"""How a library cuts its articles into chunks, and the hash that keys a chunk set."""

from dataclasses import dataclass

from exactdocs.ingestion.constants._chunker import (
    CHUNKERS,
    DEFAULT_CHUNKER,
    DEFAULT_MAX_SECTION_CHARS,
    MAX_CHUNK_CHARS,
    MAX_HEADING_LEVEL,
)
from exactdocs.ingestion.errors import InvalidChunkingConfigError


@dataclass(frozen=True, slots=True, kw_only=True)
class ChunkingConfig:
    """How articles are cut (per library, LIB-09).

    ``split_depth`` is the deepest heading level that starts a chunk (``h1``...``h6``). The field
    defaults cut at every heading, unbounded: what a chunker does unless told otherwise, not what a
    new library gets, which is ``ChunkingIn``'s (``DEFAULT_SPLIT_LEVEL``, ``DEFAULT_MAX_CHARS``,
    #381) and is stored with the library. A section
    longer than ``max_chars`` is cut again at its deeper headings, and sections shorter than
    ``min_chars`` are merged with the next one (the last with the one before) while the merged
    chunk stays within ``max_chars``: never inside a block, never with the text before the first
    heading. ``max_section_chars`` bounds every chunk the same way, and a section still longer
    than it is split at its top-level blocks (#141): never inside a code fence, table or list, so
    a single block longer than it stays whole. ``None`` means no upper bound. ``chunker`` is one
    of ``CHUNKERS``. A ``max_chars`` or ``min_chars`` above ``max_section_chars`` has no effect:
    the settings API refuses one (``refuse_sizes_above_section_bound``), but a config stored
    before the bound existed still loads.
    """

    split_depth: int = MAX_HEADING_LEVEL
    """The deepest heading level that starts a chunk."""
    min_chars: int = 0
    """Shorter chunks are merged; 0 merges none."""
    max_chars: int | None = None
    """Longer chunks are cut again at deeper headings; ``None``: no bound."""
    max_section_chars: int | None = DEFAULT_MAX_SECTION_CHARS
    """Longer chunks are cut again at deeper headings, then at top-level blocks; ``None``: no
    bound."""
    chunker: str = DEFAULT_CHUNKER
    """Which chunker cuts."""

    def __post_init__(self) -> None:
        """Refuse settings out of range or a chunker that is not provided.

        Raises:
            InvalidChunkingConfigError: A setting is out of range, ``max_chars`` is below
                ``min_chars`` or the chunker is unknown.
        """
        if not 1 <= self.split_depth <= MAX_HEADING_LEVEL:
            raise InvalidChunkingConfigError
        if not 0 <= self.min_chars <= MAX_CHUNK_CHARS:
            reason = f"min_chars must be between 0 and {MAX_CHUNK_CHARS}"
            raise InvalidChunkingConfigError(reason)
        if self.max_chars is not None and not 1 <= self.max_chars <= MAX_CHUNK_CHARS:
            reason = f"max_chars must be between 1 and {MAX_CHUNK_CHARS}"
            raise InvalidChunkingConfigError(reason)
        if self.max_section_chars is not None and not (
            1 <= self.max_section_chars <= MAX_CHUNK_CHARS
        ):
            reason = f"max_section_chars must be between 1 and {MAX_CHUNK_CHARS}"
            raise InvalidChunkingConfigError(reason)
        if self.max_chars is not None and self.max_chars < self.min_chars:
            reason = "max_chars must not be smaller than min_chars"
            raise InvalidChunkingConfigError(reason)
        if self.chunker not in CHUNKERS:
            reason = f"chunker must be one of {', '.join(sorted(CHUNKERS))}"
            raise InvalidChunkingConfigError(reason)

    def refuse_sizes_above_section_bound(self) -> None:
        """Refuse a ``max_chars`` or ``min_chars`` that ``max_section_chars`` would make void.

        No chunk is longer than ``max_section_chars`` (but a single block), so a bigger
        ``max_chars`` never cuts and a bigger ``min_chars`` never merges. Only new settings are
        checked: a config stored before the bound existed is not refused when it is read.

        Raises:
            InvalidChunkingConfigError: ``max_chars`` or ``min_chars`` is above
                ``max_section_chars``.
        """
        bound = self.max_section_chars
        if bound is None:
            return
        for name, value in (("max_chars", self.max_chars), ("min_chars", self.min_chars)):
            if value is not None and value > bound:
                reason = (
                    f"{name} must be at most {bound}: no chunk is longer than that, unless a "
                    "single block is"
                )
                raise InvalidChunkingConfigError(reason)
