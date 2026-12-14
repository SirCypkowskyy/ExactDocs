"""Versions: listing and resolving them, pinning the default, removing a version or a library."""

import operator
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Self

from pydantic import (
    ConfigDict,
    Field,
    field_validator,
)

from exactdocs.catalog.constants import (
    VERSION_SORT_FIELDS,
)
from exactdocs.catalog.dtos._base import Dto, Limit, Offset
from exactdocs.catalog.models import (
    Library,
    RefKind,
    Version,
    VersionOrigin,
)
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_NAME,
)


class VersionOut(Dto):
    """One imported version: the ref, what kind of ref it is, and the commit it stands for."""

    ref: str
    """The ref as imported, e.g. `v1.4.0`, `main` or a commit SHA; case-sensitive."""
    kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The full commit SHA the ref resolved to at its last import."""
    imported_at: datetime
    """When the version was last imported."""
    is_default: bool
    """True for the version `/owner/repo` resolves to."""
    origin: VersionOrigin = Field(default=VersionOrigin.MANUAL)
    """`auto` when the library's scheduled check imported it (retention may remove it), `manual`
    when someone added it.
    """

    @classmethod
    def from_model(cls, version: Version, *, is_default: bool) -> Self:
        """Map a domain entity.

        Args:
            version: The version.
            is_default: Whether it is the library's default version.

        Returns:
            The version at the boundary.
        """
        return cls(
            ref=str(version.ref),
            kind=version.kind,
            commit_sha=version.commit_sha,
            imported_at=version.imported_at,
            is_default=is_default,
            origin=version.origin,
        )


class ListedVersion(VersionOut):
    """A version as a library's version list shows it: with its size and embedding progress."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    articles: int = Field(default=0, ge=0)
    """The articles the version serves: the entries of its active manifest."""
    chunks: int = Field(default=0, ge=0)
    """The chunks its articles are cut into for search; 0 until it is indexed."""
    embedded_chunks: int = Field(default=0, ge=0)
    """Of `chunks`, those with a vector from the configured embedding model; 0 while no model
    is configured or nothing is embedded yet."""

    @classmethod
    def listed(cls, version: Version, *, is_default: bool, articles: int) -> Self:
        """Map a domain entity and its article count; the search index adds the chunk counts.

        Args:
            version: The version.
            is_default: Whether it is the library's default version.
            articles: The entries of its active manifest.

        Returns:
            The version at the boundary, with no chunk counted yet.
        """
        found = VersionOut.from_model(version, is_default=is_default)
        return cls(articles=articles, **found.model_dump())


class ResolvedVersion(VersionOut):
    """The version an ID resolved to; always states which one was used."""

    library: str
    """Library ID, `/owner/repo`."""
    notes: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """How the request was read where it differs from what was sent: a ref read as the one
    imported version it names but for a leading `v`. Absent when it was read as sent."""

    @classmethod
    def from_library(cls, library: Library, version: Version, *, notes: Sequence[str] = ()) -> Self:
        """Map the library and the chosen version.

        Args:
            library: The library.
            version: The version the ID resolved to.
            notes: How the ref was read, where it differs from what was sent.

        Returns:
            The version, naming its library.
        """
        found = VersionOut.from_model(version, is_default=version == library.default_version())
        return cls(library=str(library.id), notes=list(notes), **found.model_dump())


class VersionListQuery(Dto):
    """How a library's versions are filtered, sorted and paged."""

    q: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description="Only versions whose ref or commit SHA contains this text (any case).",
    )
    """Text filter on the ref and the commit SHA."""
    kind: list[RefKind] | None = Field(
        default=None, description="Only versions of one of these kinds; repeat for several."
    )
    """Only versions of one of these kinds (`tag`, `branch`, `commit`)."""
    origin: list[VersionOrigin] | None = Field(
        default=None, description="Only versions with one of these origins; repeat for several."
    )
    """Only versions with one of these origins (`manual`, `auto`)."""
    imported_after: datetime | None = None
    """Only versions last imported at or after this time (ISO 8601; no offset means UTC)."""
    imported_before: datetime | None = None
    """Only versions last imported before this time (ISO 8601; no offset means UTC)."""
    sort: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description=(
            f"Sort by one of {', '.join(VERSION_SORT_FIELDS)}; prefix `-` for descending. "
            "Default: `ref`. An unknown field is a 422."
        ),
    )
    """The sort field; its schema description names ``VERSION_SORT_FIELDS``."""
    limit: Limit = DEFAULT_LIMIT
    """How many versions per page."""
    cursor: str | None = None
    """Opaque: only ever a `next_cursor`; it only works with the `sort` and filters of the
    request that returned it."""
    offset: Offset | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""

    @field_validator("imported_after", "imported_before")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        """Read a time without an offset as UTC.

        Args:
            value: The time as sent.

        Returns:
            The time with an offset, or ``None``.
        """
        return value if value is None or value.tzinfo else value.replace(tzinfo=UTC)


class ListVersionsQuery(VersionListQuery):
    """One page of a library's versions."""

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""


class VersionList(Dto):
    """A page of a library's versions."""

    library: str
    """Library ID, `/owner/repo`."""
    versions: list[ListedVersion]
    """The versions of this page, in the requested order (by ref by default), each with its
    article, chunk and embedded-chunk counts."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many of the library's versions match the filters, across every page."""


class ResolveVersionQuery(Dto):
    """Resolve `/owner/repo` (its default version) or `/owner/repo/<ref>` (exactly that ref)."""

    id: str = Field(min_length=1)
    """`/owner/repo` (the default version) or `/owner/repo/<ref>`."""


class DefaultVersionPin(Dto):
    """The version to pin as a library's default."""

    ref: str = Field(min_length=1, max_length=MAX_NAME)
    """An imported ref, exactly as listed (case-sensitive), or a unique short SHA."""


class PinDefaultVersionCommand(Dto):
    """Pin the version `ref` names as the library's default; no `ref` unpins it."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str | None = Field(default=None, min_length=1, max_length=MAX_NAME)
    """An imported ref, or a unique short SHA; null unpins."""


class DiscardLibraryCommand(Dto):
    """Undo ``CreateLibrary`` for a library that has no versions."""

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""


class RemoveVersionCommand(Dto):
    """Remove one version of a library, with every manifest it ever had."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The exact ref to remove."""


class RemoveLibraryCommand(Dto):
    """Remove a library, all its versions and every manifest."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class Removal(Dto):
    """What a removal took out of the catalog.

    `manifest_ids` lets other domains drop what they hold under those IDs. `default_ref` is the
    version `/owner/repo` means after the removal (`None`: the library has no version left; always
    `None` after `RemoveLibrary`).
    """

    library: str
    """Library ID, `/owner/repo`."""
    ref: str | None
    """The version removed; null when the whole library was."""
    manifest_ids: list[str]
    """Every manifest removed, in any state."""
    default_ref: str | None
    """The default version now; null when none is left."""
