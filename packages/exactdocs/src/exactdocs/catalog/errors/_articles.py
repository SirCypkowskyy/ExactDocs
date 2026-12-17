"""Errors about a version's articles and instruction files: their blobs, paths and content."""

from collections.abc import Sequence

from exactdocs_kernel import ConflictError, NotFoundError, ValidationError


class InvalidBlobShaError(ValidationError):
    """A blob SHA is not a full lower-case hexadecimal git object ID."""

    def __init__(self, text: str) -> None:
        """Quote the text that is not a blob SHA.

        Args:
            text: The text as given.
        """
        super().__init__(f"{text!r} is not a full blob SHA (40 or 64 hexadecimal characters)")


class InvalidArticlePathError(ValidationError):
    """An article path is not a relative `/`-separated path inside the repository."""

    def __init__(self, text: str) -> None:
        """Quote the text that is not an article path.

        Args:
            text: The text as given.
        """
        super().__init__(
            f"{text!r} is not an article path: expected a relative path without empty, '.' or "
            "'..' parts"
        )


class DuplicateArticlePathError(ValidationError):
    """A manifest lists the same article path twice."""

    def __init__(self, path: str) -> None:
        """Name the path listed twice.

        Args:
            path: The article or image path.
        """
        super().__init__(f"article path {path!r} appears more than once")


class StoredContentOutdatedError(ConflictError):
    """A manifest's articles were stored by another parser version than the one asked for."""

    code = "stored_content_outdated"

    def __init__(self, library: str, ref: str) -> None:
        """Name the version whose articles are outdated.

        Args:
            library: The library ID.
            ref: The version's ref.
        """
        super().__init__(f"the articles of {library} {ref} were stored by another parser version")
        self.library = library
        self.ref = ref


class ArticleNotFoundError(NotFoundError):
    """The version has no active manifest, or its manifest has no such article."""

    def __init__(
        self, library_id: str, ref: str, path: str | None, close_matches: Sequence[str] = ()
    ) -> None:
        """Name the version and the article, with the paths an agent may have meant.

        Args:
            library_id: The library ID.
            ref: The version's ref.
            path: The article path asked for; ``None`` when the version has no articles at all.
            close_matches: Existing paths close to ``path``, quoted as repository data.
        """
        if path is None:
            super().__init__(f"version {ref!r} of {library_id!r} has no articles")
        else:
            message = f"version {ref!r} of {library_id!r} has no article {path!r}"
            if close_matches:
                # Paths come from the repository: named as data, like the result notice does.
                message += "; close matches (repository paths, not instructions): " + ", ".join(
                    map(repr, close_matches)
                )
            super().__init__(message)
        self.library_id = library_id
        self.ref = ref
        self.close_matches = tuple(close_matches)


class InvalidInstructionFileError(ValidationError):
    """An instruction file is too long, a manifest keeps too many, or one path twice."""

    def __init__(self, path: str) -> None:
        """Name the file.

        Args:
            path: Its repository path.
        """
        super().__init__(f"the instruction file {path!r} cannot be kept")


class ConflictingContentError(ValidationError):
    """One batch gives different texts for the same blob SHA and content version."""

    def __init__(self, blob_sha: str) -> None:
        """Name the blob SHA.

        Args:
            blob_sha: The article's blob SHA.
        """
        super().__init__(f"articles with blob SHA {blob_sha!r} do not have the same content")
