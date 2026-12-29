"""The files one article's includes read from the checkout."""

from dataclasses import dataclass, field
from pathlib import Path

from exactdocs.ingestion.constants import MAX_INCLUDES
from exactdocs.ingestion.models import IncludeRefused, PathSelection
from exactdocs.ingestion.use_cases._imports._reading._files import load_file, through_a_link
from exactdocs.ingestion.use_cases._imports._skips import Skip


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- counts what it read
class CheckoutFiles:
    """Implements ``IncludedFiles`` over the checkout: the files one article's includes read.

    Each file is read as an article is (a plain file, decoded the same way, at most ``limit``
    bytes); together they may take at most ``limit`` bytes and ``MAX_INCLUDES`` files. A file
    outside the checkout (the selected paths, the root README and ``context7.json``) is not fetched.
    """

    folder: Path
    """The checkout's folder."""
    limit: int
    """The most bytes one file, and all of them together, may have."""
    within: PathSelection = field(default_factory=PathSelection)
    """The paths a file must be inside, by default any: a DocFX include reads no root README that
    only the checkout brought. reStructuredText and AsciiDoc includes have always read it."""
    read_files: list[tuple[str, str]] = field(default_factory=list)
    """``(path, text)`` of every file read, in order."""
    used: int = 0
    """Bytes read."""

    def read(self, path: str) -> str | IncludeRefused:
        """Return a file's text, or why it is not read; see the ``IncludedFiles`` port.

        Args:
            path: A repository path.

        Returns:
            The text, or the refusal.
        """
        refused = self._refused(path)
        loaded = load_file(self.folder, path, self.limit) if refused is None else None
        if isinstance(loaded, Skip):
            refused = loaded.reason
        elif loaded is not None and self.used + loaded[2] > self.limit:
            refused = f"includes add up to more than {self.limit} bytes"
        if refused is not None or not isinstance(loaded, tuple):
            return IncludeRefused(reason=refused or "unreadable")
        _, text, size = loaded
        self.used += size
        self.read_files.append((path, text))
        return text

    def _refused(self, path: str) -> str | None:
        """Say why a file is not even looked at: too many included already, absent, a link.

        Args:
            path: A repository path.

        Returns:
            The reason, or None when it may be read.
        """
        if len(self.read_files) >= MAX_INCLUDES:
            return f"more than {MAX_INCLUDES} files included"
        try:
            if through_a_link(self.folder, path):
                return "not a regular file"
            if not (self.within.covers(path) and (self.folder / path).is_file()):
                return "not among the imported files"
        except OSError:
            return "unreadable"
        return None
