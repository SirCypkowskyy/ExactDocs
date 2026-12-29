"""Errors about size: what a fetch, a preview or an import may bring in, and a busy preview."""

from exactdocs.ingestion.constants._git import (
    FETCH_BYTES_SETTING,
    FETCH_FILES_SETTING,
    TREE_LISTING_SETTING,
)
from exactdocs.ingestion.constants._models import MAX_FILE_SECONDS
from exactdocs_kernel import BusyError, DomainError, ValidationError


def _size(limit: int) -> str:
    """Write a byte limit the way a person reads it: GiB, MiB or bytes.

    Args:
        limit: A number of bytes.

    Returns:
        ``2 GiB`` or ``512 MiB`` for a whole number of them, else the exact ``100000000 bytes``.
    """
    if limit >= 2**30 and limit % 2**30 == 0:
        return f"{limit // 2**30} GiB"
    if limit >= 2**20 and limit % 2**20 == 0:
        return f"{limit // 2**20} MiB"
    return f"{limit} bytes"


class RepositoryTooLargeError(ValidationError):
    """What a fetch brought in is bigger than ExactDocs accepts; the setting to raise is named."""

    code = "repository_too_large"

    def __init__(self, limit: int, *, files: bool = False) -> None:
        """Name the limit that was hit, a number of bytes or of files, and its setting.

        Args:
            limit: The most bytes (or files, with ``files``) accepted.
            files: Whether ``limit`` counts files, not bytes.
        """
        self.limit = limit
        self.files = files
        self.setting = FETCH_FILES_SETTING if files else FETCH_BYTES_SETTING
        if files:
            super().__init__(
                f"the fetch holds more than {limit} files ({FETCH_FILES_SETTING}): "
                "raise that setting, or import fewer paths"
            )
        else:
            super().__init__(
                f"the selected files are larger than {_size(limit)} ({FETCH_BYTES_SETTING}): "
                "raise that setting, or import fewer paths"
            )


class FilesOverBudgetError(ValidationError):
    """The files a caller fetched by path are more than its own budget for them.

    Not a setting's limit (that is ``RepositoryTooLargeError``): the importer turns the files
    away as over what is left of the version's image budget.
    """

    code = "files_over_budget"

    def __init__(self, budget: int) -> None:
        """Name the budget that was exceeded.

        Args:
            budget: The most bytes the files could add up to.
        """
        super().__init__(f"the files are larger than their budget of {_size(budget)}")
        self.budget = budget


class TreeTooLargeError(ValidationError):
    """The commit's file list is longer than a preview reads (``RepositoryTooLarge``'s code)."""

    code = "repository_too_large"

    def __init__(self, limit: int) -> None:
        """Name the listing limit that was hit and its setting.

        Args:
            limit: The most bytes of ``git ls-tree -r`` output a preview reads.
        """
        super().__init__(
            "the repository has too many files to preview: its file list is larger than "
            f"{_size(limit)} ({TREE_LISTING_SETTING}); raise that setting to add it"
        )


class PreviewBusyError(BusyError):
    """Every preview slot is taken: the caller may try again in a moment."""

    code = "preview_busy"

    def __init__(self, *, retry_after: int = 5) -> None:
        """Ask the caller to come back later.

        Args:
            retry_after: Seconds the caller should wait before it tries again.
        """
        super().__init__(
            "too many previews are running; try again in a moment", retry_after=retry_after
        )


class ImportTooLargeError(ValidationError):
    """The selected articles add up to more text than one import takes."""

    code = "import_too_large"

    def __init__(self, limit: int) -> None:
        """Name the size limit that was passed.

        Args:
            limit: The most bytes of text one import takes; the message names it in MiB.
        """
        super().__init__(
            f"the selected articles are larger than {limit // 2**20} MiB: narrow the paths"
        )


class FileTooSlowError(DomainError):
    """One file took longer to parse, convert or chunk than a file may: it is left out."""

    code = "file_too_slow"

    def __init__(self) -> None:
        """Name the time limit that was passed."""
        super().__init__(f"took longer than {MAX_FILE_SECONDS} seconds to parse or chunk")
