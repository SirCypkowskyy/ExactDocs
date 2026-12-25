"""The IDs of a library, a version and a manifest."""

from dataclasses import dataclass
from typing import NewType, Self

from exactdocs.catalog.constants import _ID_PARTS, _SEGMENT
from exactdocs.catalog.errors import InvalidLibraryIdError, InvalidVersionRefError


@dataclass(frozen=True, slots=True)  # conventions: allow-positional -- one-field value object
class LibraryId:
    """`/owner/repo`, exactly two segments. Stored lower-case, so matched case-insensitively."""

    value: str
    """The ID as given; stored lower-case."""

    def __post_init__(self) -> None:
        """Check the shape and store the ID lower-case.

        Raises:
            InvalidLibraryIdError: Not ``/owner/repo`` with two valid segments.
        """
        parts = self.value.split("/")
        if len(parts) != _ID_PARTS or parts[0] or not all(map(_SEGMENT.fullmatch, parts[1:])):
            raise InvalidLibraryIdError(self.value)
        object.__setattr__(self, "value", self.value.lower())

    def __str__(self) -> str:
        """Render as ``/owner/repo``.

        Returns:
            The ID, lower-case.
        """
        return self.value


@dataclass(frozen=True, slots=True)  # conventions: allow-positional -- one-field value object
class VersionRef:
    """A git ref as published (`v1.4.0`, `main`, `release/1.4`, a SHA). Case-sensitive.

    Follows the basics of `git check-ref-format` so a ref is safe to hand to git or a path later.
    """

    value: str
    """The ref as published; case-sensitive."""

    def __post_init__(self) -> None:
        """Check the ref against the basics of ``git check-ref-format``.

        Raises:
            InvalidVersionRefError: An empty part, ``..``, a leading ``-``, a part ending in
                ``.lock``, a space or a control character.
        """
        parts = self.value.split("/")
        if (
            "" in parts
            or ".." in self.value
            or self.value.startswith("-")
            or any(part.endswith(".lock") for part in parts)
            or not all(c.isprintable() and not c.isspace() for c in self.value)
        ):
            raise InvalidVersionRefError(self.value)

    def __str__(self) -> str:
        """Render as the ref.

        Returns:
            The ref as published.
        """
        return self.value


@dataclass(frozen=True, slots=True, kw_only=True)
class ParsedId:
    """A context7-style ID split into its library and the optional ref after it."""

    library: LibraryId
    """The library the ID names."""
    ref: VersionRef | None
    """The ref after the library; ``None`` when there is none (the default version)."""

    @classmethod
    def parse(cls, text: str) -> Self:
        """`/owner/repo` or `/owner/repo/<ref>`: everything after two segments is the ref.

        Args:
            text: The ID as given.

        Returns:
            The library and the optional ref.
        """
        parts = text.split("/", _ID_PARTS)
        library = LibraryId("/".join(parts[:_ID_PARTS]))
        return cls(library=library, ref=VersionRef(parts[-1]) if len(parts) > _ID_PARTS else None)


ManifestId = NewType("ManifestId", str)
