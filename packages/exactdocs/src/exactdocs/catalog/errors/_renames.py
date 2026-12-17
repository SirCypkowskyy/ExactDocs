"""Errors about the renames a manifest records between two versions."""

from exactdocs_kernel import ValidationError


class InvalidSimilarityError(ValidationError):
    """A rename's similarity is not a percentage from 1 to 100."""

    def __init__(self, value: int) -> None:
        """Name the similarity.

        Args:
            value: The similarity, in percent.
        """
        super().__init__(f"similarity {value} is not a percentage from 1 to 100")


class SelfRenameError(ValidationError):
    """A tag's manifest lists renames from the tag itself; a tag has an earlier version only."""

    def __init__(self, ref: str) -> None:
        """Name the tag.

        Args:
            ref: The tag's ref.
        """
        super().__init__(f"renames of tag {ref!r} cannot come from {ref!r} itself")


class RenameLinkMismatchError(ValidationError):
    """A manifest's renames come from another version than the one it follows."""

    def __init__(self, ref: str, from_ref: str, renamed_from: str) -> None:
        """Name the version, where its renames come from and the version it follows.

        Args:
            ref: The manifest's ref.
            from_ref: The version a rename names.
            renamed_from: The version the manifest follows.
        """
        super().__init__(
            f"renames of {ref!r} cannot come from {from_ref!r}: {ref!r} follows {renamed_from!r}"
        )


class DuplicateRenameError(ValidationError):
    """A manifest renames the same old path twice."""

    def __init__(self, path: str) -> None:
        """Name the old path renamed twice.

        Args:
            path: The old path.
        """
        super().__init__(f"old path {path!r} is renamed more than once")
