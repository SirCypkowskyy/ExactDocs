"""A version's articles in one markup, read from the checkout one at a time."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from exactdocs.ingestion.errors import ImportTooLargeError
from exactdocs.ingestion.use_cases._imports._reading._files import load_file
from exactdocs.ingestion.use_cases._imports._skips import Skip


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckoutSources:
    """Each article's path and text, read again from the checkout every time it is iterated.

    A file that would be skipped as an article is left out.
    """

    folder: Path
    """The checkout's folder."""
    paths: Sequence[str]
    """The articles, in the order they are read."""
    max_article_bytes: int
    """The most bytes one article may have."""
    max_import_bytes: int
    """The most bytes they may add up to."""

    def __iter__(self) -> Iterator[tuple[str, str]]:
        """Read the articles.

        Yields:
            Each one's path and text.

        Raises:
            ImportTooLargeError: They add up to more than ``max_import_bytes``.
        """
        used = 0
        for path in self.paths:
            loaded = load_file(self.folder, path, self.max_article_bytes)
            if isinstance(loaded, Skip):
                continue
            used += loaded[2]
            if used > self.max_import_bytes:
                raise ImportTooLargeError(self.max_import_bytes)
            yield path, loaded[1]
