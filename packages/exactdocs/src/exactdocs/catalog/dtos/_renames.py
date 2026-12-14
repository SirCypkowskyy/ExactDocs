"""Renamed paths: resolving and listing them, and replacing a version's renames."""

from typing import Self

from pydantic import (
    Field,
    field_validator,
)

from exactdocs.catalog.constants import (
    SIMILARITY_DESCRIPTION,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.dtos._tags import RetaggedManifest
from exactdocs.catalog.models import (
    ManifestRename,
    RenameDirection,
)
from exactdocs_kernel import (
    MAX_PATH,
)


class RenameIn(Dto):
    """A file git saw moved: in version `from_ref`, `old_path` became `new_path` (an article)."""

    from_ref: str = Field(min_length=1)
    """The version `old_path` is from."""
    old_path: str = Field(min_length=1, max_length=MAX_PATH)
    """The path in `from_ref`."""
    new_path: str = Field(min_length=1, max_length=MAX_PATH)
    """The path in the version being stored: one of its articles."""
    similarity: int = Field(ge=1, le=100)
    """Percent of the content kept."""


class ResolveRenamedPathQuery(Dto):
    """Follow `path` across renames into `ref` (default version without one).

    With `from_ref`: `path` is from that version, and the rename maps of every version between
    the two are followed hop by hop, whichever of them was imported first. Without it, one hop
    by `direction`: the map of `ref` covers the version before it only (a branch: its syncs so
    far).
    """

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null or blank: the default version."""
    path: str = Field(min_length=1, max_length=MAX_PATH)
    """With `from_ref`: a path of `from_ref`. Otherwise `forward`: a path of the version before
    `ref`; `back`: an article of `ref`."""
    direction: RenameDirection = RenameDirection.FORWARD
    """`forward`: old to new path; `back`: new to old. Ignored with `from_ref`."""
    from_ref: str | None = None
    """Exact imported ref `path` is from; null or blank: one hop by `direction`."""

    @field_validator("ref", "from_ref", mode="before")
    @classmethod
    def _blank_ref_is_none(cls, value: object) -> object:
        """Treat a blank ref as none: the default version, or no `from_ref`.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class RenamedPath(Dto):
    """`old_path` of version `from_ref` is `new_path` in `ref`, as git saw it.

    Asked with `from`, the move may span several versions, in either order of import:
    `old_path` is the path asked about and `new_path` its path in `ref`.
    """

    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The version whose import saw the move; with `from`, the version asked about."""
    from_ref: str
    """The version `old_path` is from; for a branch, the branch itself."""
    old_path: str
    """The path in `from_ref`."""
    new_path: str
    """The path in `ref`."""
    similarity: int = Field(description=SIMILARITY_DESCRIPTION)
    """How much of the content the move kept; its schema description is ``SIMILARITY_DESCRIPTION``.
    Across several versions, the lowest of their moves.
    """

    @classmethod
    def from_model(cls, library: str, ref: str, rename: ManifestRename) -> Self:
        """Map a domain value object.

        Args:
            library: The library ID.
            ref: The version whose renames hold the move.
            rename: The move.

        Returns:
            The move at the boundary.
        """
        return cls(
            library=library,
            ref=ref,
            from_ref=str(rename.from_ref),
            old_path=rename.old_path,
            new_path=rename.new_path,
            similarity=rename.similarity,
        )


class RenameAnswer(Dto):
    """The answer to a rename lookup: `renamed` is `null` when git saw no move of that path."""

    renamed: RenamedPath | None
    """The move; null when git saw none for that path."""


class ListRenamesQuery(Dto):
    """List the renames stored with the active manifest of `ref` (default version without one)."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null or blank: the default version."""

    @field_validator("ref", mode="before")
    @classmethod
    def _blank_ref_is_none(cls, value: object) -> object:
        """Treat a blank ref as none: the default version.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class RenameList(Dto):
    """Every rename of a version, by old path."""

    renames: list[RenamedPath]
    """The renames, sorted by old path."""


class ReplaceRenamesCommand(Dto):
    """Give the active manifest of `ref` a new rename map, then its library's manual tags again.

    For a newer version whose previous version was imported after it: its renames are then
    detected against that one. Renames into a path that is not an article of the manifest are
    left out.
    """

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The version whose active manifest gets the renames."""
    renames: list[RenameIn]
    """The new rename map; it replaces the old one."""
    renamed_from: str | None = Field(default=None, min_length=1)
    """The version the map was detected against, also when nothing moved; null: the `from_ref`
    of the renames (none without renames)."""


class RenamesReplaced(Dto):
    """The manifest whose renames were replaced, and every manifest whose tags that touched."""

    manifest_id: str
    """The manifest whose renames were replaced."""
    retagged: list[RetaggedManifest]
    """The pending and active manifests whose articles carry or carried manual tags."""
