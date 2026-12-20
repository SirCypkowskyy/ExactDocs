"""Searches: within one library version, and across libraries."""

from pydantic import Field, field_validator

from exactdocs.retrieval.constants import MAX_CHOSEN_LIBRARIES, MAX_QUERY, MAX_TAGS
from exactdocs.retrieval.dtos._base import Dto, LibraryId, Tag
from exactdocs.retrieval.dtos._tags import normalize_tags
from exactdocs.retrieval.models import ResultGrouping, TagMatch
from exactdocs_kernel import LIBRARY_ID_PATTERN, MAX_NAME, clean_path_prefix


class SearchDocsQuery(Dto):
    """Search within exactly one library version; no ``ref`` means the default version."""

    library: str = Field(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)
    """`/owner/repo`, any letter case; the version goes in `ref`."""
    ref: str | None = Field(default=None, max_length=MAX_NAME)
    """Exact imported ref; default version if empty."""
    query: str = Field(min_length=1, max_length=MAX_QUERY)
    """What to look for: an identifier, an error message or a question."""
    tags: list[Tag] = Field(default_factory=list, max_length=MAX_TAGS)
    """Only chunks of articles so tagged. Case-insensitive; a comma separates tags."""
    tags_match: TagMatch = Field(default=TagMatch.ANY)
    """`any`: at least one of `tags`; `all`: every one."""
    limit: int | None = Field(default=None, ge=1, le=50)
    """How many results to return, best first; none: 3 when a reranker reordered them, else 5."""
    mode: str | None = Field(default=None, max_length=MAX_NAME)
    """`bm25`, `vector`, `hybrid`, `hybrid_hyde` or `agentic`, if configured; default: the
    library's mode, else the instance's, else the best one configured.
    """
    path_prefix: str = Field(default="", max_length=MAX_NAME)
    """Only chunks of articles inside this directory, as `list_articles` filters: `guide` keeps
    `guide/install.md`, not `guide-old/x.md`; empty keeps every article."""
    group_by: ResultGrouping = Field(default=ResultGrouping.ARTICLE)
    """`article`: the same results, grouped by article (each result's `group`): the article of
    the best result first with all of its results, best first, then the next article. `chunk`:
    each result on its own, best first."""

    @field_validator("path_prefix")
    @classmethod
    def _clean_path_prefix(cls, value: str) -> str:
        """Drop `.` and empty segments; refuse `..` and backslashes.

        Args:
            value: The prefix as sent.

        Returns:
            The prefix, its segments joined by `/`.
        """
        return clean_path_prefix(value)

    @field_validator("ref", "mode", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """Treat a blank ref or mode as none.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("tags", mode="before")
    @classmethod
    def _split_tags(cls, value: object) -> object:
        """Split comma-separated tags and normalize them.

        Args:
            value: The tags as sent.

        Returns:
            The tags normalized, without blanks or repeats; any other value unchanged.
        """
        return normalize_tags(value)


class SearchAllQuery(Dto):
    """Search the default version of every library at once, or of the chosen ones."""

    query: str = Field(min_length=1, max_length=MAX_QUERY)
    """What to look for: an identifier, an error message or a question."""
    library: str | None = Field(default=None, pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)
    """`/owner/repo`: only its results (its default version); counts stay global."""
    libraries: list[LibraryId] = Field(default_factory=list, max_length=MAX_CHOSEN_LIBRARIES)
    """`/owner/repo` of each library to search (with `library`, if set); none: every library
    the caller may read. Counts stay global."""
    mode: str | None = Field(default=None, max_length=MAX_NAME)
    """`bm25` (the default), `vector` or `hybrid`; the vector modes need an embedding model."""
    tags: list[Tag] = Field(default_factory=list, max_length=MAX_TAGS)
    """Only chunks of articles so tagged. Case-insensitive; a comma separates tags."""
    tags_match: TagMatch = Field(default=TagMatch.ANY)
    """`any`: at least one of `tags`; `all`: every one."""
    limit: int = Field(default=10, ge=1, le=50)
    """How many results to return, best first."""
    path_prefix: str = Field(default="", max_length=MAX_NAME)
    """Only chunks of articles inside this directory of their library, as `list_articles`
    filters; empty keeps every article. The counts per library stay unfiltered."""
    group_by: ResultGrouping = Field(default=ResultGrouping.ARTICLE)
    """`article`: the same results, grouped by library and article (each result's `group`),
    the groups ordered by their best result. `chunk`: each result on its own, best first."""

    @field_validator("path_prefix")
    @classmethod
    def _clean_path_prefix(cls, value: str) -> str:
        """Drop `.` and empty segments; refuse `..` and backslashes.

        Args:
            value: The prefix as sent.

        Returns:
            The prefix, its segments joined by `/`.
        """
        return clean_path_prefix(value)

    @field_validator("tags", mode="before")
    @classmethod
    def _split_tags(cls, value: object) -> object:
        """Split comma-separated tags and normalize them.

        Args:
            value: The tags as sent.

        Returns:
            The tags normalized, without blanks or repeats; any other value unchanged.
        """
        return normalize_tags(value)

    @field_validator("libraries", mode="before")
    @classmethod
    def _split_libraries(cls, value: object) -> object:
        """Split comma-separated library IDs (a library ID never holds a comma); drop blanks.

        Args:
            value: The libraries as sent.

        Returns:
            One ID per item; any other value unchanged.
        """
        if not isinstance(value, list | tuple) or not all(isinstance(v, str) for v in value):
            return value
        return [part.strip() for v in value for part in v.split(",") if part.strip()]

    @property
    def chosen(self) -> list[str]:
        """The libraries to search, ``library`` first, each once (any letter case).

        Returns:
            The library IDs; empty for every library.
        """
        once: dict[str, str] = {}
        for library in [*([self.library] if self.library else []), *self.libraries]:
            once.setdefault(library.casefold(), library)
        return list(once.values())

    @field_validator("library", "mode", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """Treat a blank library or mode as none.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value
