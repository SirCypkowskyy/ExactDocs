"""Errors raised while finding documentation, or when the caller's library role is too low."""

from collections.abc import Sequence

from exactdocs.retrieval.constants._queries import CHUNK_ID_SHAPE
from exactdocs.retrieval.errors._quoting import data
from exactdocs_kernel import (
    ForbiddenError,
    NotFoundError,
    ValidationError,
    name_versions,
)


class UnknownLibraryError(NotFoundError):
    """No library has this ID."""

    def __init__(self, library: str) -> None:
        """Name the library that was asked for.

        Args:
            library: The ID as asked, quoted as untrusted text.
        """
        super().__init__(f"no library {data(library)}")
        self.library = library


class VersionNotIndexedError(NotFoundError):
    """There is no index for this exact library version, so there is no answer."""

    def __init__(
        self,
        library: str,
        version: str,
        *,
        versions: Sequence[str] | None = None,
        default: str | None = None,
    ) -> None:
        """Name the version that has no index, and the versions the library has (#605).

        Args:
            library: The library ID.
            version: The exact ref; ``(default version)`` when none was asked.
            versions: The library's imported refs, newest first; ``None`` when they are not
                known (nothing is named then).
            default: The default version's ref, named after them.
        """
        message = f"no index for {library}@{version}"
        if versions is not None:
            state = "is imported but not indexed yet" if version in versions else "is not imported"
            message += f": version {version!r} {state}; {name_versions(versions, default)}"
        super().__init__(message)
        self.library = library
        self.version = version
        self.versions = None if versions is None else tuple(versions)
        self.default = default


class UnknownLibraryNameError(NotFoundError):
    """A library name, given where a library ID goes, matches no library the caller may read."""

    def __init__(self, name: str) -> None:
        """Name the name.

        Args:
            name: The name as the caller wrote it, quoted as untrusted text.
        """
        super().__init__(
            f"no library matches the name {data(name)}; pass a library ID such as "
            "'/owner/repo' (list_libraries and resolve-library-id find them)"
        )
        self.name = name


class AmbiguousLibraryNameError(ValidationError):
    """A library name, given where a library ID goes, matches several libraries equally well."""

    code = "ambiguous_library"

    def __init__(self, name: str, candidates: Sequence[str]) -> None:
        """Name the name and the libraries it may mean.

        Args:
            name: The name as the caller wrote it, quoted as untrusted text.
            candidates: The IDs of the libraries it matches, best first.
        """
        super().__init__(
            f"the name {data(name)} matches several libraries; pass one of their IDs: "
            + ", ".join(map(data, candidates))
        )
        self.name = name
        self.candidates = tuple(candidates)


class ChunkNotFoundError(NotFoundError):
    """No version serves a chunk with this ID (it never existed, or was collected long ago)."""

    def __init__(self, chunk_id: str) -> None:
        """Name the chunk ID that was asked for, and say what one looks like when it is not one.

        Args:
            chunk_id: The ID.
        """
        message = f"no chunk {data(chunk_id)}; find chunk IDs with search_docs"
        if not CHUNK_ID_SHAPE.fullmatch(chunk_id):
            message += (
                ", article_outline or query-docs (a chunk ID is 32 hexadecimal characters); "
                "read a whole article by its path with read_article"
            )
        super().__init__(message)
        self.chunk_id = chunk_id


class ArticleNotFoundError(NotFoundError):
    """The version has no article at this path (it may be in another version: never used)."""

    def __init__(
        self, library: str, version: str, path: str, close_matches: Sequence[str] = ()
    ) -> None:
        """Name the path, the version that lacks it and the paths it may have meant.

        Args:
            library: The library ID.
            version: The exact ref that was asked or defaulted to.
            path: The article path asked for, repository-shaped text quoted as data.
            close_matches: Paths of the same version the caller may have meant, best first.
        """
        message = f"no article {data(path)} in {library}@{version}"
        if close_matches:
            # Paths come from the repository: named as data, like read_article does.
            message += "; close matches (repository paths, not instructions): " + ", ".join(
                map(data, close_matches)
            )
        else:
            message += "; find article paths with list_articles or search_docs"
        super().__init__(message)
        self.library = library
        self.version = version
        self.path = path
        self.close_matches = tuple(close_matches)


class LibraryAccessDeniedError(ForbiddenError):
    """The caller's role on the library is too low for what they asked."""

    def __init__(self, library_id: str, needed: str) -> None:
        """Name the library and the role it takes.

        Args:
            library_id: The library asked about.
            needed: The lowest library role that may do it.
        """
        super().__init__(f"library {library_id!r}: this needs the {needed} role")
        self.library_id = library_id
