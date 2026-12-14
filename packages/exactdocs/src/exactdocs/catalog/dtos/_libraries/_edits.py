"""Creating a library and changing its title, description and rules."""

import unicodedata
from typing import Annotated, Self

from pydantic import (
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from exactdocs.catalog.constants import (
    MAX_DESCRIPTION,
    MAX_LIBRARY_RULE_CHARS,
    MAX_LIBRARY_RULES,
    MAX_TAG_RULES,
    MAX_TITLE,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.dtos._libraries._text import clean
from exactdocs.catalog.dtos._settings import ChunkingIn, TagRuleIn
from exactdocs.catalog.models import (
    HostKind,
)


class CreateLibraryCommand(Dto):
    """Add an empty library; its versions arrive with imports."""

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`."""
    title: str = Field(min_length=1)
    """Display name."""
    source_url: str = Field(min_length=1)
    """Where the repository is cloned from."""
    host: HostKind
    """What kind of server hosts the repository."""
    default_branch: str | None = None
    """The repository's default branch, when known."""
    include_paths: list[str] = Field(default_factory=list)
    """Folders, files or globs to import; empty: every Markdown file."""
    exclude_paths: list[str] = Field(default_factory=list)
    """Folders, files or globs to leave out; they win."""
    tag_rules: list[TagRuleIn] = Field(default_factory=list, max_length=MAX_TAG_RULES)
    """Tags given to articles by path."""
    chunking: ChunkingIn | None = None
    """How articles are cut; null: the defaults."""


_Title = Annotated[str, Field(min_length=1, max_length=MAX_TITLE)]
_Description = Annotated[str, Field(max_length=MAX_DESCRIPTION)]
_Rule = Annotated[str, Field(min_length=1, max_length=MAX_LIBRARY_RULE_CHARS)]


class LibraryPatch(Dto):
    """The fields a user may change; at least one must be given."""

    title: Annotated[str, StringConstraints(min_length=1, max_length=MAX_TITLE)] | None = Field(
        default=None
    )
    """A single line of text. Null or absent: unchanged."""
    description: Annotated[str, StringConstraints(max_length=MAX_DESCRIPTION)] | None = Field(
        default=None
    )
    """Empty is allowed: no description. Null or absent: unchanged."""

    @field_validator("title")
    @classmethod
    def _single_line(cls, title: str | None) -> str | None:
        """Refuse a title on several lines; drop invisible characters and collapse spaces.

        Args:
            title: The title as sent; ``None`` when absent.

        Returns:
            The cleaned title, or ``None``.

        Raises:
            ValueError: The title has a line break, or no visible text.
        """
        if title is None:
            return None
        if any(unicodedata.category(c) in {"Zl", "Zp"} or c in "\n\r\v\f\x85" for c in title):
            message = "the title must be a single line"
            raise ValueError(message)
        title = " ".join(clean(title).split())
        if not title:
            message = "the title must have visible text"
            raise ValueError(message)
        return title

    @field_validator("description")
    @classmethod
    def _plain(cls, description: str | None) -> str | None:
        """Drop invisible characters and surrounding whitespace from the description.

        Args:
            description: The description as sent; ``None`` when absent.

        Returns:
            The cleaned description, or ``None``.
        """
        return None if description is None else clean(description).strip()

    @model_validator(mode="after")
    def _says_something(self) -> Self:
        """Refuse a patch that changes nothing.

        Returns:
            The patch unchanged.

        Raises:
            ValueError: Neither a title nor a description is given.
        """
        if self.title is None and self.description is None:
            message = "give a title or a description"
            raise ValueError(message)
        return self


class UpdateLibraryCommand(LibraryPatch):
    """Set the title and/or description of a library by hand; they are then kept for good."""

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""


class ApplyReadmeCommand(Dto):
    """What an imported version says about its library; used only if it is the default version.

    Title and description come from its ``context7.json``, else its root README. A missing value
    means: the repository name as title, no description. ``rules`` replace the library's rules
    (empty: the version has none).
    """

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The version imported; nothing changes unless it is the default."""
    title: _Title | None = None
    """The title it gives; null: the repository name."""
    description: _Description | None = None
    """The description it gives; null: none."""
    rules: list[_Rule] = Field(default_factory=list, max_length=MAX_LIBRARY_RULES)
    """Its `context7.json` rules; they replace the library's."""
