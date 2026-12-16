"""What a ref is, and the errors about a ref: its kind, a tag, a commit or a missing ref."""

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
            kind: What the ref is, never ``tag``.

        Raises:
            ValueError: ``kind`` is a tag, which this error cannot be about.
        """
        if kind is RefKind.TAG:
            message = f"{ref!r} is a tag: NotATagError is only for a branch or a commit"
            raise ValueError(message)
        follow = (
            "a branch follows its tip with a sync"
            if kind is RefKind.BRANCH
            else "a commit never changes"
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
            kind: What the ref is, never ``commit``.
        """
        super().__init__(f"a sync of {kind} {ref!r} in library {library!r} is already queued")
        self.library, self.ref, self.kind = library, ref, RefKind(kind)

    def __setstate__(self, state: dict[str, object] | None) -> None:
        """Restore a pickled error; one stored before #916 holds ``kind`` as text.

        Unpickling restores the attributes without calling ``__init__`` (``_rebuild``), so the
        conversion to ``RefKind`` happens here too.

        Args:
            state: The pickled attributes, if any.
        """
        if state and "kind" in state:
            state = {**state, "kind": RefKind(str(state["kind"]))}
        super().__setstate__(state)


class CommitUnavailableError(ValidationError):
    """The repository no longer serves the commit a version is pinned to (a force-pushed branch)."""

    code = "commit_unavailable"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the repository does not serve the pinned commit any more")


class TagNotMovedError(ConflictError):
    """A re-import was asked for a tag that still names the commit its version serves."""

    code = "tag_not_moved"

    def __init__(self, library: str, ref: str, commit_sha: str) -> None:
        """Name the tag and the commit it still points at.

        Args:
            library: The library ID.
            ref: The tag.
            commit_sha: The commit the tag and the version both name.
        """
        super().__init__(
            f"the tag {ref!r} of library {library!r} still points at commit {commit_sha}, "
            "which the version serves: there is nothing to re-import"
        )
        self.library, self.ref, self.commit_sha = library, ref, commit_sha


class TagProblem(StrEnum):
    """Why a tag or a tag rule is refused."""

    INVALID = (
        "a tag is lower-case letters, digits, '.', '+', '-' and '_' (not first), "
        "at most 40 characters"
    )
    TOO_MANY = "too many tag rules"


class InvalidTagError(ValidationError):
    """A tag of a tag rule cannot be used."""

    code = "invalid_tag"

    def __init__(self, problem: TagProblem) -> None:
        """Say why the tag is refused.

        Args:
            problem: What is wrong with the tag or the rules.
        """
        super().__init__(f"invalid tag: {problem.value}")


class UnknownRefError(ValidationError):
    """The repository has no tag, branch or commit like the requested ref."""

    code = "unknown_ref"

    def __init__(self, ref: str | None) -> None:
        """Name the ref the repository lacks.

        Args:
            ref: The requested ref; None when the default branch was asked for and there is none.
        """
        if ref is None:
            super().__init__("the repository has no default branch: choose a tag or branch")
        else:
            super().__init__(f"the repository has no tag, branch or commit {ref!r}")


class AmbiguousRefError(ValidationError):
    """A short commit SHA starts more than one commit."""

    code = "ambiguous_ref"

    def __init__(self, prefix: str) -> None:
        """Name the short SHA that is ambiguous.

        Args:
            prefix: The short SHA as given.
        """
        super().__init__(f"commit {prefix!r} is ambiguous: use more characters of the SHA")


class RefDeletedError(ValidationError):
    """The tag a re-import was asked for is gone from the repository."""

    code = "ref_deleted"

    def __init__(self, ref: str) -> None:
        """Name the tag that is gone.

        Args:
            ref: The tag.
        """
        super().__init__(f"the tag {ref!r} no longer exists in the repository")
        self.ref = ref
