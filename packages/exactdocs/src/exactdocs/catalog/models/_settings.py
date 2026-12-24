"""A library's import settings: paths, tag rules and chunking."""

from dataclasses import dataclass, field

from exactdocs.catalog.constants import _HEADING_LEVELS, DEFAULT_MAX_CHARS, DEFAULT_SPLIT_LEVEL
from exactdocs.catalog.errors import InvalidSettingsError
from exactdocs_kernel import MAX_TAG_LENGTH


@dataclass(frozen=True, slots=True, kw_only=True)
class TagRule:
    """Articles whose path matches the glob get the tag (`docs/api/**` -> `api`)."""

    pattern: str
    """Glob over article paths, e.g. ``docs/api/**``."""
    tag: str
    """The tag a matching article gets."""

    def __post_init__(self) -> None:
        """Check the tag's shape.

        Raises:
            InvalidSettingsError: The tag is empty, too long, or holds a comma or a space.
        """
        # Shape only: rules stored under an older normal form must still load.
        if (
            not self.tag
            or len(self.tag) > MAX_TAG_LENGTH
            or "," in self.tag
            or any(c.isspace() for c in self.tag)
        ):
            message = f"{self.tag!r} is not a usable tag"
            raise InvalidSettingsError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChunkingConfig:
    """How articles are cut: new chunk at headings up to `split_level` (1-6), size bounds.

    The defaults are a new library's (#381): `#` to `###` start a chunk, and one longer than 4,000
    characters is cut again. Stored settings hold every field, so a library added with the defaults
    before #381 (split level 6, no bound) keeps them.
    """

    split_level: int = DEFAULT_SPLIT_LEVEL
    """Deepest heading level that starts a new chunk."""
    min_chars: int = 0
    """A chunk shorter than this is merged with the next one, within ``max_chars``."""
    max_chars: int | None = DEFAULT_MAX_CHARS
    """A chunk longer than this is cut again at deeper headings; ``None``: no bound."""
    chunker: str = "markdown"
    """Which chunker cuts; the importer knows which ones exist."""

    def __post_init__(self) -> None:
        """Check the level, the size bounds and the chunker name.

        Raises:
            InvalidSettingsError: The level is out of range, the bounds are inverted or negative,
                or no chunker is named.
        """
        if not 1 <= self.split_level <= _HEADING_LEVELS:
            message = f"split_level must be between 1 and 6, not {self.split_level}"
            raise InvalidSettingsError(message)
        if self.min_chars < 0 or (self.max_chars is not None and self.max_chars < self.min_chars):
            message = "chunk sizes must satisfy 0 <= min_chars <= max_chars"
            raise InvalidSettingsError(message)
        if not self.chunker:
            message = "a chunker must be named"
            raise InvalidSettingsError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class LibrarySettings:
    """Per-library import settings; they apply to every version of the library."""

    include_paths: tuple[str, ...] = ()
    """Folders, files or globs to import; empty: every Markdown file."""
    exclude_paths: tuple[str, ...] = ()
    """Folders, files or globs to leave out; they win over ``include_paths``."""
    tag_rules: tuple[TagRule, ...] = ()
    """Tags given to articles by path."""
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    """How articles are cut into chunks."""
