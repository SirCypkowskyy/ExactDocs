"""Reading libraries: the summary and detail of one, and the libraries list."""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    ConfigDict,
    Field,
    StringConstraints,
    WithJsonSchema,
    field_validator,
)

from exactdocs.catalog.constants import (
    _PINNED,
    LIBRARY_SORT_FIELDS,
    MAX_SUMMARY_REFS,
)
from exactdocs.catalog.dtos._base import Dto, Limit, Offset
from exactdocs.catalog.dtos._settings import LibrarySettingsOut
from exactdocs.catalog.dtos._versions import VersionOut
from exactdocs.catalog.models import (
    HostKind,
    Library,
)
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_NAME,
    NOTICE,
    Page,
    sort_schema,
)

type LibrarySort = Annotated[
    str, StringConstraints(max_length=MAX_NAME), WithJsonSchema(sort_schema(LIBRARY_SORT_FIELDS))
]
"""A sort of libraries as a request names it, by a field of ``LIBRARY_SORT_FIELDS``. The value
stays the text that was sent, and the use case answers an unknown field with a 422."""


class LibrarySummary(Dto):
    """A library and its imported versions."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    """Library ID, `/owner/repo`."""
    title: str
    """Display name; untrusted repository text unless an owner typed it."""
    description: str
    """What the library is; untrusted repository text unless an owner typed it."""
    default_version: str | None
    """The ref `/owner/repo` resolves to; null while no version is imported."""
    default_pinned: bool = Field(description=_PINNED)
    """Whether an owner pinned the default version; its schema description is ``_PINNED``."""
    source_url: str
    """The repository's URL."""
    refs: list[VersionOut] = Field(
        description=(
            "The imported versions with kind, commit SHA and default flag: the default one, then "
            f"the most recently imported, at most {MAX_SUMMARY_REFS}, sorted by ref. "
            "Pass any ref as `ref` to `list_articles` or `search_docs`."
        )
    )
    """Some of the imported versions; its schema description names ``MAX_SUMMARY_REFS``."""
    version_count: int
    """How many versions are imported; `refs` may hold fewer."""
    tags: list[str]
    """The tags the library's tag rules give its articles."""
    last_imported_at: datetime | None
    """When any version was last imported; null while none is."""
    logo: str | None
    """Version of the library's project logo (hex digits of its SHA-256); null when the importer
    found none in the default version. The image is `GET /api/v1/libraries/{owner}/{repo}/logo`;
    with `?v=<logo>` a browser may keep it until the logo changes.
    """
    article_count: int = Field(default=0, ge=0)
    """The articles of the default version (its active manifest's entries); 0 while none is
    imported."""

    @classmethod
    def from_model(cls, library: Library, *, article_count: int = 0) -> Self:
        """Map a domain entity to its boundary representation.

        Args:
            library: The library.
            article_count: The articles of its default version.

        Returns:
            The summary: the default version and the newest ones, at most ``MAX_SUMMARY_REFS``.
        """
        default = library.default_version()
        newest = sorted(library.versions, key=lambda v: v.imported_at, reverse=True)
        shown = ([default] if default else []) + [v for v in newest if v != default]
        return cls(
            id=str(library.id),
            title=library.title,
            description=library.description,
            default_version=str(default.ref) if default else None,
            default_pinned=library.default_is_pinned(),
            source_url=library.source_url,
            refs=[
                VersionOut.from_model(v, is_default=v == default)
                for v in sorted(shown[:MAX_SUMMARY_REFS], key=lambda v: v.ref.value)
            ],
            version_count=len(library.versions),
            tags=sorted({rule.tag for rule in library.settings.tag_rules}),
            last_imported_at=max((v.imported_at for v in library.versions), default=None),
            logo=library.logo,
            article_count=article_count,
        )


class LibraryDetail(Dto):
    """Everything known about one library."""

    id: str
    """Library ID, `/owner/repo`."""
    title: str
    """Display name; untrusted repository text unless an owner typed it."""
    description: str
    """What the library is; untrusted repository text unless an owner typed it."""
    title_edited: bool
    """True when an owner typed the title (or a sources file declared it): imports keep it."""
    description_edited: bool
    """True when an owner typed the description, maybe empty (or a sources file declared it):
    imports keep it."""
    source_url: str
    """The repository's URL."""
    host: HostKind
    """What kind of server hosts the repository; `git` is any other one."""
    default_branch: str | None
    """The repository's default branch; null until an import finds it."""
    settings: LibrarySettingsOut
    """Import settings, for every version of the library."""
    versions: list[VersionOut]
    """Every imported version, sorted by ref."""
    default_version: str | None
    """The ref `/owner/repo` resolves to; null while no version is imported."""
    default_pinned: bool = Field(description=_PINNED)
    """Whether an owner pinned the default version; its schema description is ``_PINNED``."""
    rules: list[str] = Field(default_factory=list)
    """The rules of the default version's `context7.json`, shown to agents with every `query-docs`
    answer. Untrusted repository text.
    """
    logo: str | None
    """Version of the library's project logo (hex digits of its SHA-256); null when the importer
    found none in the default version. The image is `GET /api/v1/libraries/{owner}/{repo}/logo`;
    with `?v=<logo>` a browser may keep it until the logo changes.
    """

    @classmethod
    def from_model(cls, library: Library) -> Self:
        """Map a domain entity to its boundary representation.

        Args:
            library: The library.

        Returns:
            Everything known about it, every version included.
        """
        default = library.default_version()
        return cls(
            id=str(library.id),
            title=library.title,
            description=library.description,
            title_edited=library.title_edited,
            description_edited=library.description_edited,
            source_url=library.source_url,
            host=library.host,
            default_branch=str(library.default_branch) if library.default_branch else None,
            settings=LibrarySettingsOut.from_model(library.settings),
            versions=[
                VersionOut.from_model(v, is_default=v == default)
                for v in sorted(library.versions, key=lambda v: v.ref.value)
            ],
            default_version=str(default.ref) if default else None,
            default_pinned=library.default_is_pinned(),
            rules=list(library.rules),
            logo=library.logo,
        )


SyncState = Literal["queued", "running", "succeeded", "failed", "cancelled", "no_access"]
"""The state of a library's latest sync, or that nothing reads it (ingestion's ``SyncState``)."""


class ListLibrariesQuery(Dto):
    """One page of libraries: ``limit`` items after the opaque ``cursor`` of the previous page."""

    limit: Limit = DEFAULT_LIMIT
    """How many libraries per page."""
    cursor: str | None = None
    """Opaque: only ever a `next_cursor`; absent for the first page. It only works with the
    `sort` and filters of the request that returned it."""
    offset: Offset | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""
    sort: LibrarySort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. Default: `id`. An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists each field of ``LIBRARY_SORT_FIELDS``."""
    q: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description="Only libraries whose ID, title or description contains this text (any case).",
    )
    """Text filter on the ID, title and description."""
    has_versions: bool | None = None
    """`true`: only libraries with an imported version; `false`: only those without one."""
    ai_enabled: bool | None = None
    """`true`: only libraries that may use AI providers; `false`: only those with AI turned off."""
    sync_state: list[SyncState] | None = Field(
        default=None,
        description=(
            "Only libraries whose latest sync (their newest `import` or `refresh` job) is in one "
            "of these states; repeat for several. A library that never synced matches none. "
            "`no_access`, instead of `succeeded`: it synced, but the GitHub App that read it is "
            "not connected any more."
        ),
    )
    """Only libraries whose latest sync is in one of these states (resolved by the instance)."""
    updated_after: datetime | None = None
    """Only libraries whose latest import is at or after this time (ISO 8601)."""
    updated_before: datetime | None = None
    """Only libraries whose latest import is before this time (ISO 8601)."""

    @field_validator("updated_after", "updated_before")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        """Read a time without an offset as UTC.

        Args:
            value: The time as sent.

        Returns:
            The time with an offset, or ``None``.
        """
        return value if value is None or value.tzinfo else value.replace(tzinfo=UTC)


class LibraryList(Dto):
    """A page of the libraries visible to the caller, sorted by ID."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the fields below."""

    libraries: list[LibrarySummary]
    """The libraries of this page."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many libraries match the filters and are visible to the caller, across every page."""

    @classmethod
    def from_page(cls, page: Page[Library], *, article_counts: Mapping[str, int]) -> Self:
        """Map a page of domain entities.

        Args:
            page: The libraries and the cursor of the next page.
            article_counts: The articles of each library's default version, by library ID; a
                library left out counts 0.

        Returns:
            The page at the boundary.
        """
        return cls(
            libraries=[
                LibrarySummary.from_model(lib, article_count=article_counts.get(lib.id.value, 0))
                for lib in page.items
            ],
            next_cursor=page.next_cursor,
            total=len(page.items) if page.total is None else page.total,
        )


class GetLibraryQuery(Dto):
    """Look up one library by ID (`/owner/repo`, any letter case)."""

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
