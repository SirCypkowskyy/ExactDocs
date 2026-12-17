"""Errors about a library's versions: their refs, commits and import times."""

from collections.abc import Sequence

from exactdocs_kernel import NotFoundError, ValidationError, name_versions


class InvalidVersionRefError(ValidationError):
    """A version ref breaks the basic rules of `git check-ref-format`."""

    def __init__(self, text: str) -> None:
        """Quote the text that is not a version ref.

        Args:
            text: The text as given.
        """
        super().__init__(
            f"{text!r} is not a version ref: no blank or empty parts, '..', control characters, "
            "spaces, leading '-' or trailing '.lock'"
        )


class InvalidCommitShaError(ValidationError):
    """A commit SHA is not a full lower-case hexadecimal object ID."""

    def __init__(self, text: str) -> None:
        """Quote the text that is not a commit SHA.

        Args:
            text: The text as given.
        """
        super().__init__(f"{text!r} is not a full commit SHA (40 or 64 hexadecimal characters)")


class InvalidImportTimeError(ValidationError):
    """A version's import time has no time zone, so it cannot be ordered against others."""

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("imported_at must be timezone-aware")


class DuplicateVersionRefError(ValidationError):
    """A library lists the same ref twice."""

    def __init__(self, ref: str) -> None:
        """Name the ref listed twice.

        Args:
            ref: The ref.
        """
        super().__init__(f"version ref {ref!r} appears more than once")


class AmbiguousCommitError(ValidationError):
    """A short commit SHA matches more than one commit version."""

    def __init__(self, prefix: str) -> None:
        """Name the short SHA.

        Args:
            prefix: The short SHA, lower-case.
        """
        super().__init__(f"commit {prefix!r} is ambiguous: use more characters of the SHA")
        self.prefix = prefix


class VersionNotFoundError(NotFoundError):
    """The library has no such version (or, without a ref, no version at all)."""

    def __init__(
        self,
        library_id: str,
        ref: str | None,
        *,
        versions: Sequence[str] = (),
        default: str | None = None,
    ) -> None:
        """Name the library and the ref, and the versions it does have (#605).

        Args:
            library_id: The library ID.
            ref: The ref asked for; ``None`` when the default version was asked for.
            versions: The library's imported refs, newest first; the first
                ``MAX_NAMED_VERSIONS`` are named. None named when empty.
            default: The default version's ref, named after them.
        """
        if ref is None:
            super().__init__(f"library {library_id!r} has no imported version")
        elif versions:
            super().__init__(
                f"library {library_id!r} has no version {ref!r}; {name_versions(versions, default)}"
            )
        else:
            super().__init__(f"library {library_id!r} has no version {ref!r}")
        self.library_id = library_id
        self.ref = ref
        self.versions = tuple(versions)
        self.default = default
