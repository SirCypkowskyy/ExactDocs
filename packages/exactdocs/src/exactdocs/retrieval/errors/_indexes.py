"""Errors raised for embedding spaces and search or vector indexes."""

from exactdocs.retrieval.errors._quoting import data
from exactdocs_kernel import ConflictError, DomainError, NotFoundError, ValidationError


class InvalidEmbeddingSpaceError(ValidationError):
    """An embedding space cannot be described this way (no model, or dimensions out of range)."""

    def __init__(self, reason: str) -> None:
        """Say what is wrong.

        Args:
            reason: Which part of the description is invalid.
        """
        super().__init__(f"invalid embedding space: {reason}")
        self.reason = reason


class UnknownEmbeddingSpaceError(NotFoundError):
    """No embedding space has this ID."""

    def __init__(self, space_id: int) -> None:
        """Name the space that was asked for.

        Args:
            space_id: The ID as asked.
        """
        super().__init__(f"no embedding space {space_id}")
        self.space_id = space_id


class RetiredEmbeddingSpaceError(ConflictError):
    """The embedding space was retired: its vectors are gone and it takes no new ones."""

    def __init__(self, space_id: int) -> None:
        """Name the retired space.

        Args:
            space_id: The space's ID.
        """
        super().__init__(f"embedding space {space_id} is retired")
        self.space_id = space_id


class VectorDimensionError(ValidationError):
    """A vector does not have the dimensions of its space: it was made by another model."""

    def __init__(self, expected: int, got: int) -> None:
        """Say how many dimensions the space has and how many the vector had.

        Args:
            expected: The space's dimensions.
            got: The vector's length.
        """
        super().__init__(f"the vector has {got} dimensions; the embedding space has {expected}")
        self.expected = expected
        self.got = got


class InvalidVectorError(ValidationError):
    """A vector has no direction (all zeros) or a value that is not a finite number."""

    def __init__(self) -> None:
        """Say what a vector must be."""
        super().__init__("a vector must hold finite numbers, not all zero")


class VectorStoreUnavailableError(DomainError):
    """The vector store cannot search here (its extension cannot be loaded); BM25 still can."""

    code = "vector_store_unavailable"

    def __init__(self, reason: str = "sqlite-vec cannot be loaded by this Python") -> None:
        """Say why the store cannot search.

        Args:
            reason: What is missing, and what the operator can do about it.
        """
        super().__init__(f"the vector store is unavailable: {reason}")
        self.reason = reason


class IndexBackendUnavailableError(DomainError):
    """An external search or vector backend did not answer (unreachable, refused, timed out).

    The database still holds every chunk and vector: a write that failed is retried by the job
    that made it, and ``exactdocs index rebuild`` restores whatever the backend lost.
    """

    code = "index_backend_unavailable"

    def __init__(self, backend: str, reason: str) -> None:
        """Name the backend and what went wrong.

        Args:
            backend: The backend's registered name (``qdrant``, ``memory``...).
            reason: A short reason (an error type, a status), never a credential.
        """
        super().__init__(f"the index backend {backend!r} is unavailable: {data(reason)}")
        self.backend = backend
        self.reason = reason


class UnknownIndexVersionError(NotFoundError):
    """``exactdocs index rebuild --version`` named a version retrieval holds no chunks of."""

    code = "unknown_version"

    def __init__(self, library: str | None, ref: str) -> None:
        """Name what was asked for.

        Args:
            library: The library, if one was given.
            ref: The version.
        """
        where = f" of {data(library)}" if library else ""
        super().__init__(f"no indexed version {data(ref)}{where}")


for _error in (
    InvalidEmbeddingSpaceError,
    UnknownEmbeddingSpaceError,
    RetiredEmbeddingSpaceError,
    VectorDimensionError,
    InvalidVectorError,
    VectorStoreUnavailableError,
    IndexBackendUnavailableError,
    UnknownIndexVersionError,
):
    _error.__module__ = "exactdocs.retrieval.errors"
