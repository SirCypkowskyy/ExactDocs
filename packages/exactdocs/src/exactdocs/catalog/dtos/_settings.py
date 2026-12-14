"""Library settings: tag rules and chunking, as read and as set."""

from typing import Self

from pydantic import (
    Field,
)

from exactdocs.catalog.constants import (
    _HEADING_LEVELS,
    DEFAULT_MAX_CHARS,
    DEFAULT_SPLIT_LEVEL,
    MAX_TAG_RULES,
)
from exactdocs.catalog.dtos._base import Dto, FromModel
from exactdocs.catalog.models import (
    LibrarySettings,
)
from exactdocs_kernel import (
    MAX_TAG_LENGTH,
)


class TagRuleOut(FromModel):
    """Articles whose path matches `pattern` get `tag`."""

    pattern: str
    """Glob over article paths, e.g. `docs/api/**`."""
    tag: str
    """The tag a matching article gets."""


class ChunkingOut(FromModel):
    """How articles are cut into chunks."""

    split_level: int
    """The deepest heading that starts a chunk: 2 cuts at `#` and `##` only."""
    min_chars: int
    """A chunk shorter than this is merged with the next one, within `max_chars`; 0 merges none."""
    max_chars: int | None
    """A chunk longer than this is cut again at its deeper headings; null: no bound."""
    chunker: str
    """Which chunker cuts, e.g. `markdown`."""


class LibrarySettingsOut(FromModel):
    """A library's import settings."""

    include_paths: list[str]
    """Folders, files or globs to import; empty: every Markdown file."""
    exclude_paths: list[str]
    """Folders, files or globs to leave out; they win over `include_paths`."""
    tag_rules: list[TagRuleOut]
    """Tags given to articles by path, on top of their front-matter tags."""
    chunking: ChunkingOut
    """How the articles are cut into chunks."""

    @classmethod
    def from_model(cls, settings: LibrarySettings) -> Self:
        """Map the domain value object.

        Args:
            settings: The library's settings.

        Returns:
            The settings at the boundary.
        """
        return cls.model_validate(settings)


class TagRuleIn(Dto):
    """Articles whose path matches `pattern` get `tag` (already normalized by the importer)."""

    pattern: str = Field(min_length=1, max_length=256)
    """Glob over article paths, e.g. `docs/api/**`."""
    tag: str = Field(min_length=1, max_length=MAX_TAG_LENGTH)
    """The tag a matching article gets."""


class ChunkingIn(Dto):
    """How articles are cut (validated by the importer, which knows the chunkers)."""

    split_level: int = Field(default=DEFAULT_SPLIT_LEVEL, ge=1, le=_HEADING_LEVELS)
    """The deepest heading that starts a chunk."""
    min_chars: int = Field(default=0, ge=0)
    """A chunk shorter than this is merged with the next one."""
    max_chars: int | None = Field(default=DEFAULT_MAX_CHARS, ge=1)
    """A chunk longer than this is cut again; null: no bound."""
    chunker: str = Field(default="markdown", min_length=1, max_length=64)
    """Which chunker cuts."""


class SetLibrarySettingsCommand(Dto):
    """Replace a library's paths and tag rules, and the chunking unless it is left out (None).

    Validated and normalized by the importer.
    """

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    include_paths: list[str] = Field(default_factory=list)
    """Folders, files or globs to import; empty: every Markdown file."""
    exclude_paths: list[str] = Field(default_factory=list)
    """Folders, files or globs to leave out; they win."""
    tag_rules: list[TagRuleIn] = Field(default_factory=list, max_length=MAX_TAG_RULES)
    """Tags given to articles by path."""
    chunking: ChunkingIn | None = None
    """How articles are cut; null keeps the current chunking."""
