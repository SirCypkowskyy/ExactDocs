"""The articles and instruction files of a version, and an article as a reader gets it."""

from dataclasses import dataclass, field
from typing import Any

from exactdocs.catalog.constants import _OBJECT_ID, MAX_INSTRUCTION_FILE_CHARS
from exactdocs.catalog.errors import (
    InvalidArticlePathError,
    InvalidBlobShaError,
    InvalidInstructionFileError,
)
from exactdocs.catalog.models._ids import ManifestId
from exactdocs.catalog.models._paths import check_path
from exactdocs.catalog.models._tags import ImportedTags, ManualTag, TagOrigin, TagSources

type ContentKey = tuple[str, int]  # (git blob SHA, content version)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestEntry:
    """One article of a manifest: where it lives, and which shared content it points at.

    The content is keyed by blob SHA *and* content version: an opaque number the importer
    raises when it would produce another text from the same blob (a parser fix), so the new
    text is stored next to the old one instead of being ignored.
    """

    path: str
    """Repository path of the article."""
    blob_sha: str
    """Git blob SHA."""
    content_version: int
    """The importer's content version: a new one stores a new text for the same blob."""
    title: str
    """The article's title."""
    tags: tuple[str, ...] = ()
    """Imported: from front matter and the library's path rules."""
    front_matter: dict[str, Any] = field(default_factory=dict)
    """The article's front matter, parsed; untrusted repository data."""
    size: int = 0
    """Bytes of the content."""
    manual_tags: tuple[ManualTag, ...] = ()
    """Set by hand for this path, or for a path it was renamed from (see ``ManualTags``)."""
    sources: TagSources | None = None
    """Where ``tags`` come from; ``None`` in a manifest stored before that was recorded."""

    def __post_init__(self) -> None:
        """Check the path and the blob SHA.

        Raises:
            InvalidBlobShaError: The SHA is not a full lower-case object ID.
        """
        check_path(self.path)
        if not _OBJECT_ID.fullmatch(self.blob_sha):
            raise InvalidBlobShaError(self.blob_sha)

    @property
    def all_tags(self) -> tuple[str, ...]:
        """What readers see and filter by: the imported tags, then the manual ones they lack."""
        manual = dict.fromkeys(t.tag for t in self.manual_tags if t.tag not in self.tags)
        return (*self.tags, *manual)

    @property
    def tag_origins(self) -> tuple[tuple[str, tuple[TagOrigin, ...]], ...]:
        """Every tag of ``all_tags``, in that order, with where it comes from.

        The origins of a tag are in ``TagOrigin`` order. Only a tag among the imported ``tags``
        has a source (one the cap left out has none); an imported tag no recorded source names
        (``sources`` is ``None``, or does not list it) is ``IMPORTED``.
        """
        sources = self.sources or TagSources()
        manual = {t.tag for t in self.manual_tags}
        found: list[tuple[str, tuple[TagOrigin, ...]]] = []
        for tag in self.all_tags:
            imported = tag in self.tags
            origins = [
                TagOrigin.FRONT_MATTER if imported and tag in sources.front_matter else None,
                TagOrigin.PATH_RULE if imported and tag in sources.rules else None,
            ]
            if imported and not any(origins):
                origins.append(TagOrigin.IMPORTED)
            origins.append(TagOrigin.MANUAL if tag in manual else None)
            found.append((tag, tuple(o for o in origins if o is not None)))
        return tuple(found)

    @property
    def imported(self) -> ImportedTags:
        """The imported tags with their sources."""
        return ImportedTags(tags=self.tags, sources=self.sources)

    @property
    def content_key(self) -> ContentKey:
        """Where the article's text is stored."""
        return (self.blob_sha, self.content_version)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestInstruction:
    """An instruction file (``AGENTS.md`` / ``CLAUDE.md``) the version's commit holds (RET-08).

    Kept with the manifest, even outside the selected paths, only when the library's repo
    guidance is on; untrusted repository text, never shown as an article.
    """

    path: str
    """Repository-relative, e.g. ``AGENTS.md`` or ``docs/guide/CLAUDE.md``."""
    content: str
    """Its text, as the commit holds it (decoded, at most ``MAX_INSTRUCTION_FILE_CHARS``)."""

    def __post_init__(self) -> None:
        """Refuse a path that is not a plain repository path, or an oversized text.

        Raises:
            InvalidArticlePathError: An empty, ``.``, ``..`` or ``.git`` segment.
            InvalidInstructionFileError: The text is longer than ``MAX_INSTRUCTION_FILE_CHARS``.
        """
        check_path(self.path)
        if any(part.lower() == ".git" for part in self.path.split("/")):
            raise InvalidArticlePathError(self.path)
        if len(self.content) > MAX_INSTRUCTION_FILE_CHARS:
            raise InvalidInstructionFileError(self.path)


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredArticle:
    """An article as a reader gets it: its manifest entry and the shared content."""

    manifest_id: ManifestId
    """The active manifest it was read from."""
    commit_sha: str
    """The commit the article is from."""
    entry: ManifestEntry
    """Its manifest entry."""
    content: str
    """Its text."""
