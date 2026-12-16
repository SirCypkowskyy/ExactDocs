"""Errors raised while finding libraries, versions and articles."""

from collections.abc import Sequence

from exactdocs.retrieval.constants import CHUNK_ID_SHAPE
from exactdocs.retrieval.errors._quoting import data
from exactdocs_kernel import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
    name_versions,
)


class EmptySearchTextError(ValidationError):
    """The search text is blank."""

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("search text must not be empty")


class UnavailableModeError(ValidationError):
    """The asked retrieval mode is unknown, or cannot run on this instance now.

    ``missing_roles`` names the model roles it needs that are not configured; it is empty for an
    unknown mode, or for one whose pipeline this build does not have yet. ``vector_store`` is
    False when the mode needs the vector store and it cannot be loaded here.
    """

    code = "mode_unavailable"

    def __init__(
        self,
        mode: str,
        available: list[str],
        missing_roles: list[str],
        *,
        vector_store: bool = True,
    ) -> None:
        """Name the mode, why it cannot run and the modes that can.

        Args:
            mode: The mode asked for, quoted as untrusted text.
            available: The modes that can run now.
            missing_roles: The model roles it needs that are not configured.
            vector_store: False when it needs the vector store and that cannot be loaded.
        """
        if missing_roles:
            plural = "s" if len(missing_roles) > 1 else ""
            why = f": it needs the {' and '.join(missing_roles)} role{plural}, not configured"
        elif not vector_store:
            why = (
                ": the vector store is unavailable (its database extension, sqlite-vec or"
                " pgvector, cannot be loaded here; /api/health names it)"
            )
        else:
            why = ""
        super().__init__(
            f"retrieval mode {data(mode)} is not available{why}; available modes: "
            f"{', '.join(available)}. Omit mode to use the default."
        )
        self.mode = mode
        self.available = available
        self.missing_roles = missing_roles
        self.vector_store = vector_store


class ModeNotAllowedError(ForbiddenError):
    """The asked retrieval mode is one the caller's account may not use (#731).

    An operator's mode rules for the account's role and groups leave it out. ``allowed`` names
    the modes the account may use that can run now.
    """

    code = "mode_not_allowed"

    def __init__(self, mode: str, allowed: list[str]) -> None:
        """Name the mode and the modes the account may use.

        Args:
            mode: The mode asked for, quoted as untrusted text.
            allowed: The modes the account may use that can run now.
        """
        super().__init__(
            f"retrieval mode {data(mode)} is not allowed for your account; allowed modes: "
            f"{', '.join(allowed)}. Omit mode to use the default."
        )
        self.mode = mode
        self.allowed = allowed


class InvalidModeRuleError(ValidationError):
    """A mode rule names nobody, no mode, or a mode or an account role that does not exist."""

    code = "invalid_mode_rule"


class UnknownModeRuleError(NotFoundError):
    """No stored mode rule is for that role or group."""

    code = "unknown_mode_rule"

    def __init__(self, kind: str, subject: str) -> None:
        """Name the rule that is not there.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group asked about.
        """
        super().__init__(f"no mode rule is stored for the {kind} {data(subject)}")


class ConfiguredModeRuleError(ConflictError):
    """The mode rule comes from the configuration file, so it is read-only here."""

    code = "configured_mode_rule"

    def __init__(self, kind: str, subject: str) -> None:
        """Name the rule and where to change it.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.
        """
        super().__init__(
            f"the mode rule of the {kind} {data(subject)} is set in the configuration "
            "([ai.mode_rules]); change it there"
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


class DuplicateChunkError(ValidationError):
    """Two chunks of one article would get the same chunk ID."""

    def __init__(self, article_path: str) -> None:
        """Name the article.

        Args:
            article_path: The article with two chunks of one ID.
        """
        super().__init__(f"article {article_path!r} has two chunks with the same ID")
        self.article_path = article_path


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


for _error in (
    EmptySearchTextError,
    UnavailableModeError,
    ModeNotAllowedError,
    InvalidModeRuleError,
    UnknownModeRuleError,
    ConfiguredModeRuleError,
    UnknownLibraryError,
    VersionNotIndexedError,
    UnknownLibraryNameError,
    AmbiguousLibraryNameError,
    DuplicateChunkError,
    ChunkNotFoundError,
    ArticleNotFoundError,
):
    _error.__module__ = "exactdocs.retrieval.errors"
