"""Bases every identity DTO builds on: the immutable model, paging and library selection."""

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
)

from exactdocs_kernel import (
    DEFAULT_LIMIT,
    LIBRARY_ID_PATTERN,
    MAX_LIMIT,
    MAX_NAME,
    MAX_OFFSET,
)


class Dto(BaseModel):
    """Base of every identity DTO: frozen, no unknown fields, field docstrings as descriptions."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)


class PageQuery(Dto):
    """One page of a list: ``limit`` items after the opaque ``cursor`` of the previous page."""

    limit: Annotated[int, Field(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT
    """How many items per page."""
    cursor: str | None = None
    """Opaque: only ever a `next_cursor`; absent for the first page. It only works with the
    `sort` and filters of the request that returned it."""
    offset: Annotated[int, Field(ge=0, le=MAX_OFFSET)] | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""
    q: str | None = Field(default=None, max_length=MAX_NAME)
    """Only items whose name contains this text, any case: a user's username, a token's name, a
    grant's username or group."""


LibraryId = Annotated[str, Field(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)]
SortedLibraryIds = Annotated[list[LibraryId], Field(json_schema_extra={"uniqueItems": True})]


class LibrarySelection(Dto):
    """An optional, canonical selection of libraries; an empty selection allows none."""

    library_ids: frozenset[LibraryId] | None = None
    """Selected library IDs; omit or use null for all libraries the user can access."""

    @field_validator("library_ids")
    @classmethod
    def _canonical_libraries(cls, value: frozenset[str] | None) -> frozenset[str] | None:
        """Normalize the library selection.

        Args:
            value: The optional selected IDs.

        Returns:
            Casefolded unique IDs, preserving unrestricted and empty selections.
        """
        return None if value is None else frozenset(library.casefold() for library in value)

    @field_serializer("library_ids")
    def _sorted_libraries(self, value: frozenset[str] | None) -> SortedLibraryIds | None:
        """Serialize the selection in a stable order (a set's order varies per process).

        Args:
            value: The canonical selected IDs.

        Returns:
            The IDs sorted, or ``None`` for an unrestricted selection.
        """
        return None if value is None else sorted(value)
