"""Errors about libraries and versions as an import creates, replaces or re-processes them."""

from collections.abc import Sequence

from exactdocs.ingestion.constants._models import ARTICLE_SUFFIXES
from exactdocs.ingestion.constants._restructuredtext import EXPLICIT_SUFFIXES
from exactdocs_kernel import ConflictError, DomainError, NotFoundError, ValidationError


class LibraryIdTakenError(ConflictError):
    """Another library already uses the ID this repository would get."""

    code = "library_id_taken"

    def __init__(self, library_id: str) -> None:
        """Name the library ID that is taken.

        Args:
            library_id: The ID another library already has.
        """
        super().__init__(f"library {library_id!r} already exists: choose another library ID")
        self.library_id = library_id


class VersionExistsError(ConflictError):
    """The library already has a version for this ref."""

    code = "version_exists"

    def __init__(self, library: str, ref: str) -> None:
        """Name the library and the ref it already has.

        Args:
            library: The library ID.
            ref: The ref of the existing version.
        """
        super().__init__(f"library {library!r} already has the version {ref!r}")
        self.library, self.ref = library, ref


class VersionImportingError(ConflictError):
    """An import of this ref is already queued or running."""

    code = "version_importing"

    def __init__(self, library: str, ref: str) -> None:
        """Name the library and the ref being imported.

        Args:
            library: The library ID.
            ref: The ref whose import is queued or running.
        """
        super().__init__(f"an import of {ref!r} into library {library!r} is already in progress")
        self.library, self.ref = library, ref


class CommitImportedError(ConflictError):
    """The commit a SHA names is already a version of the library, under another ref."""

    code = "commit_already_imported"

    def __init__(self, library: str, commit_sha: str, ref: str) -> None:
        """Name the commit and the version that already serves it.

        Args:
            library: The library ID.
            commit_sha: The commit that was asked for.
            ref: The ref of the version that serves it.
        """
        super().__init__(
            f"commit {commit_sha} is already the version {ref!r} of library {library!r}"
        )
        self.library, self.commit_sha, self.ref = library, commit_sha, ref


class ImportInProgressError(ConflictError):
    """An import of what is being removed is queued or running; retry when it has finished."""

    code = "import_in_progress"

    def __init__(self, library: str, version: str | None) -> None:
        """Name what is being imported.

        Args:
            library: The library ID.
            version: The version's ref, or None when the whole library is being removed.
        """
        what = f"library {library!r}" if version is None else f"version {version!r} of {library!r}"
        super().__init__(f"an import of {what} is queued or running: wait for it to finish")
        self.library = library
        self.version = version


class UnknownLibraryError(NotFoundError):
    """No library with this ID exists."""

    def __init__(self, library: str) -> None:
        """Name the library that does not exist.

        Args:
            library: The library ID as given.
        """
        super().__init__(f"library {library!r} not found")
        self.library = library


class UnknownVersionError(NotFoundError):
    """The library has no version with this ref."""

    def __init__(self, library: str, ref: str) -> None:
        """Name the library and the ref it lacks.

        Args:
            library: The library ID.
            ref: The ref as given.
        """
        super().__init__(f"library {library!r} has no version {ref!r}")
        self.library, self.ref = library, ref


class ImportNotPinnedError(ValidationError):
    """The import job names no version or no commit, so there is nothing exact to import."""

    code = "import_not_pinned"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the import job has no version or commit to import")


class NoArticlesError(ValidationError):
    """Nothing in the commit matched the library's paths; an empty version is not published."""

    code = "no_articles"

    def __init__(self) -> None:
        """Create the error with its fixed message, naming every format ExactDocs reads."""
        *first, last = [s for s in ARTICLE_SUFFIXES if s not in EXPLICIT_SUFFIXES]
        named = f"{', '.join(first)} or {last}"
        super().__init__(f"no {named} file of this commit matches the library's paths")


class ReprocessFailedError(DomainError):
    """Some versions could not be re-processed after a settings edit; they serve what they had.

    The others were re-processed. ``code`` is the failures' code when they share one (say
    ``repo_unreachable`` or ``no_articles``), else ``reprocess_failed``.
    """

    code = "reprocess_failed"

    def __init__(self, failures: Sequence[tuple[str, str, str]]) -> None:
        """List each version that failed and why; share the failures' code when they have one.

        Args:
            failures: ``(ref, code, reason)`` for each version that could not be re-processed.
        """
        listed = "; ".join(f"{ref}: {reason}" for ref, _, reason in failures)
        super().__init__(
            f"{len(failures)} version(s) could not be re-processed and keep what they served: "
            f"{listed}"
        )
        codes = {code for _, code, _ in failures}
        if len(codes) == 1:
            self.code = codes.pop()
        self.refs = tuple(ref for ref, _, _ in failures)


class StoredTextOutdatedError(DomainError):
    """A version's articles were stored by an older parser: re-chunking needs them re-imported."""

    code = "stored_text_outdated"

    def __init__(self, library: str, ref: str) -> None:
        """Name the version whose text is outdated.

        Args:
            library: The library ID.
            ref: The version's ref.
        """
        super().__init__(
            f"{library} {ref} was stored by another parser version; it is re-imported instead"
        )


class EmbeddingUnavailableError(DomainError):
    """The embedding model did not answer for now (a timeout, a rate limit, a 5xx): try again."""

    code = "embedding_unavailable"

    def __init__(self, reason: str) -> None:
        """Keep retrieval's reason (the model and the error type, never a key).

        Args:
            reason: Why the batch was not embedded.
        """
        super().__init__(reason)


class LibraryExistsError(ConflictError):
    """The library ID a URL proposes belongs to another repository's library, or a hidden one."""

    code = "library_exists"

    def __init__(self, library_id: str) -> None:
        """Name the library that has the ID.

        Args:
            library_id: The existing library's ID.
        """
        super().__init__(
            f"the library ID {library_id} belongs to another repository, or to a library you "
            "cannot see; nothing was changed"
        )
        self.library_id = library_id
