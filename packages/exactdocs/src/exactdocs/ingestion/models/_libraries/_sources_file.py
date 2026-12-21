"""What a sources file declares, what the instance has, and the changes applying it makes."""

from dataclasses import dataclass
from enum import StrEnum

from exactdocs.ingestion.models._articles._tags import TagRule
from exactdocs.ingestion.models._libraries._records import ImportSource
from exactdocs.ingestion.models._libraries._settings import SettingsChange
from exactdocs.ingestion.models._sources._chunking import ChunkingConfig
from exactdocs.ingestion.models._sources._git._urls import RepositoryUrl
from exactdocs.ingestion.models._sources._selection import PathSelection
from exactdocs.ingestion.models._sources._sync._triggers import AutoSync
from exactdocs.ingestion.models._sources._versions import ImportedRef


@dataclass(frozen=True, slots=True, kw_only=True)
class DeclaredLibrary:
    """A library as a sources file declares it, normalized the way the server stores it.

    A setting left ``None`` is not managed: plan never compares it and apply never changes it.
    ``manages_auto_sync`` says whether the scheduled check is managed; then ``auto_sync`` is the
    wanted schedule, ``None`` meaning off.
    """

    library_id: str
    """The canonical (lower-case) library ID."""
    url: RepositoryUrl
    """The repository."""
    refs: tuple[str, ...]
    """The versions to have, in the file's order: the first one is imported when it is created."""
    include: tuple[str, ...] | None = None
    """The paths to import; ``None``: not managed."""
    exclude: tuple[str, ...] | None = None
    """The paths to leave out; ``None``: not managed."""
    tag_rules: tuple[TagRule, ...] | None = None
    """The tag rules; ``None``: not managed."""
    chunking: ChunkingConfig | None = None
    """The chunking; ``None``: not managed."""
    title: str | None = None
    """The library's title, kept like an edit by hand; ``None``: not managed."""
    description: str | None = None
    """The library's description, kept like an edit by hand; ``None``: not managed. Empty is a
    declared "no description"."""
    manages_auto_sync: bool = False
    """Whether the scheduled check is managed."""
    auto_sync: AutoSync | None = None
    """The wanted schedule when managed; ``None`` turns it off."""

    @property
    def manages_paths(self) -> bool:
        """Whether either path list is managed: then empty lists mean every file."""
        return self.include is not None or self.exclude is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class CurrentLibrary:
    """What the instance has for a library, as far as a sources file can declare it."""

    library_id: str
    """The canonical library ID."""
    source: ImportSource
    """Its repository and settings."""
    versions: tuple[ImportedRef, ...] = ()
    """Its versions."""
    busy_refs: frozenset[str] = frozenset()
    """Refs whose import is queued or running: present already for a sources file."""
    auto_sync: AutoSync | None = None
    """Its scheduled check; ``None``: off."""


class SourcesField(StrEnum):
    """A library setting a sources file manages."""

    INCLUDE_PATHS = "include_paths"
    EXCLUDE_PATHS = "exclude_paths"
    TAG_RULES = "tag_rules"
    CHUNKING = "chunking"
    TITLE = "title"
    DESCRIPTION = "description"

    @property
    def is_text(self) -> bool:
        """Whether this is the library's text, stored apart from its import settings."""
        return self in {SourcesField.TITLE, SourcesField.DESCRIPTION}


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryUpdate:
    """How an existing library differs from its declaration, and what apply does about it."""

    declared: DeclaredLibrary
    """The declaration."""
    current: CurrentLibrary
    """The library as it is."""
    changed: tuple[SourcesField, ...] = ()
    """The managed settings that differ (as sets: order and spelling do not count)."""
    refs_to_add: tuple[str, ...] = ()
    """Declared refs that are neither versions nor being imported."""
    auto_sync_changes: bool = False
    """The scheduled check is turned on, off or changed."""
    reprocess: SettingsChange | None = None
    """What the settings change asks of the versions; ``None``: no re-processing job."""
    undeclared_versions: tuple[str, ...] = ()
    """``manual`` versions the file does not declare (``auto`` ones belong to the schedule)."""
    prune: bool = False
    """Whether apply removes ``undeclared_versions``."""

    @property
    def library_id(self) -> str:
        """The library ID."""
        return self.current.library_id

    @property
    def selection(self) -> PathSelection:
        """The paths to store: the declared ones, the stored ones where the file has none."""
        stored = self.current.source.selection
        include, exclude = self.declared.include, self.declared.exclude
        return PathSelection(
            include=stored.include if include is None else include,
            exclude=stored.exclude if exclude is None else exclude,
        )

    @property
    def tag_rules(self) -> tuple[TagRule, ...]:
        """The tag rules to store: the declared ones, else the stored ones."""
        declared = self.declared.tag_rules
        return self.current.source.tag_rules if declared is None else declared

    @property
    def settings_changed(self) -> bool:
        """Whether an import setting (paths, tag rules, chunking) differs."""
        return any(not name.is_text for name in self.changed)

    @property
    def text_changed(self) -> bool:
        """Whether the title or the description differs."""
        return any(name.is_text for name in self.changed)

    @property
    def writes(self) -> bool:
        """Whether apply calls any write port for the library."""
        return bool(
            self.changed
            or self.refs_to_add
            or self.auto_sync_changes
            or (self.prune and self.undeclared_versions)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceError:
    """A declared library that plan cannot reconcile; apply leaves it alone."""

    library_id: str
    """The declared library ID."""
    code: str
    """A stable machine code, e.g. ``source_mismatch``."""
    message: str
    """What is wrong, for people."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcesPlan:
    """The difference between a sources file and the instance (``plan_sources``)."""

    create: tuple[DeclaredLibrary, ...] = ()
    """Declared libraries that do not exist."""
    update: tuple[LibraryUpdate, ...] = ()
    """Existing libraries that differ from their declaration (or have undeclared versions)."""
    unchanged: tuple[str, ...] = ()
    """Existing libraries that match their declaration."""
    undeclared: tuple[CurrentLibrary, ...] = ()
    """Libraries the file does not declare."""
    errors: tuple[SourceError, ...] = ()
    """Declared libraries that cannot be reconciled."""
    prune: bool = False
    """Whether apply removes undeclared libraries and versions."""
