"""What reads the markups of a repository's files: other markups as Markdown, the root README."""

from collections.abc import Iterable
from typing import Protocol

from exactdocs.ingestion.models import Conversion, ExpandedSource, IncludeRefused, ReadmeSummary


class IncludedFiles(Protocol):
    """Reads the repository files an article in another markup includes, within import limits."""

    def read(self, path: str) -> str | IncludeRefused:
        """Return a file's text, or why it is not read.

        A file outside the fetched files, not a plain file, too large, not text, or over the
        article's budget of includes is refused. Synchronous: it runs in the converter's thread.

        Args:
            path: A repository path (resolved, inside the repository).

        Returns:
            The text, or the refusal.
        """
        ...


class MarkupConverter(Protocol):
    """Writes an article in another markup (reST, AsciiDoc, DocBook) as Markdown to chunk."""

    @property
    def version(self) -> str:
        """The converter's identity: in a converted article's key, so a new one converts again."""
        ...

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes (lowercase) of the articles it converts."""
        ...

    def convert(self, path: str, source: str, files: IncludedFiles) -> Conversion:
        """Convert one file; never raises for what the file holds (a problem says what was lost).

        CPU-bound and synchronous: the import use case calls it through ``asyncio.to_thread``.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files its includes name.

        Returns:
            The Markdown body and the problems, or why the file is not in this markup (skipped).
        """
        ...


class IncludeExpander(Protocol):
    """Puts the text of other files into a Markdown article where its directives name them."""

    @property
    def version(self) -> str:
        """The expander's identity: in the key of an article it read other files for."""
        ...

    def expand(self, path: str, source: str, files: IncludedFiles) -> ExpandedSource | None:
        """Expand one article's includes; never raises for what a file holds.

        CPU-bound and synchronous, like ``MarkupConverter.convert``.

        Args:
            path: The article's repository path.
            source: Its text, front matter included.
            files: Reads the files its includes name.

        Returns:
            The text and what was not read, or None when the article includes nothing.
        """
        ...


class MarkupIndexer(Protocol):
    """Reads a version's articles in a markup whose files refer to each other (DocBook).

    What an article takes from another file is then in ``ConvertedArticle.used``.
    """

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes (lowercase) of the articles it reads."""
        ...

    def index(self, sources: Iterable[tuple[str, str]], files: IncludedFiles) -> MarkupConverter:
        """Read a version's articles, then give the converter that knows them all.

        Never raises for what a file holds. CPU-bound and synchronous, like ``convert``. The same
        sources give the same converter, so a resumed import may build it again.

        Args:
            sources: Each article's path and text, in a fixed order; reads the files again each
                time it is iterated, so an indexer keeps no text it does not need.
            files: Reads the other files their declarations name, for the whole version.

        Returns:
            The converter of this version's articles.
        """
        ...


class ReadmeParser(Protocol):
    """Takes what a repository's root README says about its library (#887).

    The import chooses and reads the file (``README.md``, else ``README.mdx``, a plain file of at
    most ``max_article_bytes``) and hands its text here; the parser never touches the checkout.
    How the text is read (Markdown tokens, HTML) stays inside the adapter: the import only sees
    the ``ReadmeSummary``.
    """

    def summarize(self, source: str) -> ReadmeSummary:
        """Take the title, the description and the logo images of one README.

        CPU-bound and synchronous: the import calls it through ``asyncio.to_thread``. The text is
        untrusted. It may raise on anything it cannot read; the import then takes nothing from
        the README and keeps its articles.

        Args:
            source: The README's text, decoded as UTF-8.

        Returns:
            What it says; ``ReadmeSummary()`` when it says nothing usable.
        """
        ...
