"""Errors about a library: its ID, its settings, and who may create or change it."""

from exactdocs_kernel import ConflictError, ForbiddenError, NotFoundError, ValidationError


class InvalidLibraryIdError(ValidationError):
    """A library ID is not `/owner/repo` with segments from `[a-z0-9._-]`."""

    def __init__(self, text: str) -> None:
        """Quote the text that is not a library ID.

        Args:
            text: The text as given.
        """
        super().__init__(
            f"{text!r} is not a library ID: expected /owner/repo, "
            "each segment made of letters, digits, '.', '_' or '-'"
        )


class InvalidSettingsError(ValidationError):
    """A library setting has a value outside its range."""


class LibraryNotFoundError(NotFoundError):
    """No library with this ID is in the catalog."""

    def __init__(self, library_id: str) -> None:
        """Name the library.

        Args:
            library_id: The library ID asked for.
        """
        super().__init__(f"library {library_id!r} is not in the catalog")
        self.library_id = library_id


class LibraryAlreadyExistsError(ConflictError):
    """A library with this ID is already in the catalog."""

    code = "library_id_taken"

    def __init__(self, library_id: str) -> None:
        """Name the library ID taken.

        Args:
            library_id: The library ID.
        """
        super().__init__(f"library {library_id!r} already exists: choose another library ID")
        self.library_id = library_id


class LibraryNotEmptyError(ConflictError):
    """A library with imported versions cannot be discarded as if it were new."""

    code = "library_not_empty"

    def __init__(self, library_id: str) -> None:
        """Name the library.

        Args:
            library_id: The library ID.
        """
        super().__init__(f"library {library_id!r} has imported versions")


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


class LibraryCreationDeniedError(ForbiddenError):
    """The caller lacks the instance-wide library creation permission."""

    code = "library_creation_denied"

    def __init__(self) -> None:
        """Report missing instance creation permission."""
        super().__init__("library creation is not permitted")
