"""The manifest of a version, its renames, and what a collection of old ones removed."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from exactdocs.catalog.constants import _OBJECT_ID, MAX_INSTRUCTION_FILES, MAX_SIMILARITY
from exactdocs.catalog.errors import (
    DuplicateArticlePathError,
    DuplicateRenameError,
    InvalidCommitShaError,
    InvalidInstructionFileError,
    InvalidSimilarityError,
    RenameLinkMismatchError,
    SelfRenameError,
)
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models._articles import ManifestEntry, ManifestInstruction
from exactdocs.catalog.models._ids import LibraryId, ManifestId, VersionRef
from exactdocs.catalog.models._images import ManifestImage
from exactdocs.catalog.models._paths import check_path
from exactdocs.catalog.models._versions import RefKind, VersionOrigin


class RenameDirection(StrEnum):
    """Which way a path is followed across the rename map of a version."""

    FORWARD = "forward"
    """`path` is from the version imported before `ref`; the answer is its path in `ref`."""
    BACK = "back"
    """`path` is an article of `ref`; the answer is its path in the version before."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestRename:
    """A file git saw moved: in version ``from_ref``, ``old_path`` became ``new_path`` here.

    Belongs to the manifest of the *newer* version (the one ``new_path`` is an article of), so it
    is replaced, collected and deleted together with it. A tag's renames come from the previous
    tag; a branch's build up over its syncs, and ``from_ref`` is the branch itself.
    """

    from_ref: VersionRef
    """The version ``old_path`` is from."""
    old_path: str
    """The path in ``from_ref``."""
    new_path: str
    """The path in this manifest's version."""
    similarity: int
    """Percent of the content kept; 1..100."""

    def __post_init__(self) -> None:
        """Check both paths and the similarity.

        Raises:
            InvalidSimilarityError: The similarity is not from 1 to ``MAX_SIMILARITY``.
        """
        check_path(self.old_path)
        check_path(self.new_path)
        if not 0 < self.similarity <= MAX_SIMILARITY:
            raise InvalidSimilarityError(self.similarity)


@dataclass(frozen=True, slots=True, kw_only=True)
class Manifest:
    """The articles of one version at one commit. Readers only ever see the active manifest.

    A manifest is stored `PENDING` (invisible), activated in one step (the previous one becomes
    `SUPERSEDED`), and collected after a grace period. Other domains hold its ID by value.
    """

    id: ManifestId
    """The manifest's ID."""
    library: LibraryId
    """The library."""
    ref: VersionRef
    """The version's ref."""
    kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The commit the articles are from."""
    created_at: datetime
    """When it was stored."""
    entries: tuple[ManifestEntry, ...] = ()
    """Its articles, one per path."""
    images: tuple[ManifestImage, ...] = ()
    """Its images, one per path."""
    state: ManifestState = ManifestState.PENDING
    """Pending, active or superseded."""
    superseded_at: datetime | None = None
    """When a newer manifest replaced it; starts the grace period before collection."""
    renames: tuple[ManifestRename, ...] = ()
    """Files moved since an earlier version; not loaded with the manifest (``find_rename``)."""
    renamed_from: VersionRef | None = None
    """The version ``renames`` were detected against, also when nothing moved: the version this
    one follows, a link in the chain a path is followed along across versions. ``None`` when no
    version was compared; a branch's is the branch itself (its map builds up over its syncs)."""
    origin: VersionOrigin = VersionOrigin.MANUAL
    """What its activation gives the version when it creates it (an existing one keeps its own)."""
    instructions: tuple[ManifestInstruction, ...] = ()
    """The commit's instruction files kept for agentic retrieval (RET-08); not loaded with the
    manifest (``list_instructions``)."""

    def __post_init__(self) -> None:
        """Check the instruction files, the commit SHA, and that no path or rename repeats.

        Raises:
            InvalidInstructionFileError: More than ``MAX_INSTRUCTION_FILES`` instruction files,
                or one path twice.
            InvalidCommitShaError: The SHA is not a full lower-case object ID.
            DuplicateArticlePathError: An article or image path is listed twice.
            DuplicateRenameError: An old path is renamed twice.
            SelfRenameError: A tag's renames come from the tag itself.
            RenameLinkMismatchError: A rename comes from another version than ``renamed_from``.
        """
        kept = [instruction.path for instruction in self.instructions]
        if len(kept) > MAX_INSTRUCTION_FILES:
            raise InvalidInstructionFileError(kept[MAX_INSTRUCTION_FILES])
        if len(set(kept)) != len(kept):
            raise InvalidInstructionFileError(next(p for p in kept if kept.count(p) > 1))
        if not _OBJECT_ID.fullmatch(self.commit_sha):
            raise InvalidCommitShaError(self.commit_sha)
        paths = [entry.path for entry in self.entries]
        if len(set(paths)) != len(paths):
            raise DuplicateArticlePathError(next(p for p in paths if paths.count(p) > 1))
        olds = [rename.old_path for rename in self.renames]
        if len(set(olds)) != len(olds):
            raise DuplicateRenameError(next(p for p in olds if olds.count(p) > 1))
        if self.kind is RefKind.TAG and (
            self.renamed_from == self.ref or any(r.from_ref == self.ref for r in self.renames)
        ):
            raise SelfRenameError(str(self.ref))  # a branch's map builds up over its syncs
        if self.renamed_from is not None and (
            stray := next((r for r in self.renames if r.from_ref != self.renamed_from), None)
        ):
            # The chain across versions follows ``renamed_from``: a rename of another version
            # would answer with a path that version has, not the one followed (#201).
            raise RenameLinkMismatchError(
                str(self.ref), str(stray.from_ref), str(self.renamed_from)
            )
        image_paths = [image.path for image in self.images]
        if len(set(image_paths)) != len(image_paths):
            raise DuplicateArticlePathError(
                next(p for p in image_paths if image_paths.count(p) > 1)
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class GarbageCollected:
    """What a collection removed."""

    manifests: int
    """Manifests removed."""
    contents: int
    """Article texts removed."""
    images: int = 0
    """Stored images removed."""
