"""What a ref is, and the errors that name a ref by its kind."""

from enum import StrEnum

from exactdocs_kernel import ConflictError, ValidationError


class RefKind(StrEnum):
    """What a requested ref turned out to be."""

    __module__ = "exactdocs.ingestion.models"  # stored jobs and the OpenAPI key name it there
    TAG = "tag"
    BRANCH = "branch"
    COMMIT = "commit"


class NotATagError(ValidationError):
    """Only a tag version is re-imported on request: a branch follows its tip with a sync."""

    code = "not_a_tag"

    def __init__(self, ref: str, kind: RefKind) -> None:
        """Say what the ref is instead, and how such a version is kept current.

        Args:
            ref: The version's ref.
            kind: What the ref is: ``branch`` or ``commit``.
        """
        follow = (
            "a branch follows its tip with a sync" if kind == "branch" else "a commit never changes"
        )
        super().__init__(f"{ref!r} is a {kind}, not a tag: {follow}")
        self.ref = ref


class PushQueuedError(ConflictError):
    """A ``push`` job of this (library, ref, ref kind) already waits: the new push joins it."""

    code = "push_queued"

    def __init__(self, library: str, ref: str, kind: RefKind) -> None:
        """Name the library, the ref and its kind (a branch and a tag may share a name).

        Args:
            library: The library ID.
            ref: The pushed branch or tag.
            kind: ``branch`` or ``tag``.
        """
        super().__init__(f"a sync of {kind} {ref!r} in library {library!r} is already queued")
        self.library, self.ref, self.kind = library, ref, kind
