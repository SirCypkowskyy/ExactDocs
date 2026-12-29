"""The ``MarkupConverter`` for DocBook XML (#753): PostgreSQL's ``doc/src/sgml`` and the like."""

import logging
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - see parsed

from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup.docbook._blocks import block
from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._index._lookup import Lookup
from exactdocs.ingestion.adapters.driven.markup.docbook._index._version import VersionIndex
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import inline
from exactdocs.ingestion.adapters.driven.markup.docbook._outline import outline
from exactdocs.ingestion.adapters.driven.markup.docbook._source import parsed, too_deep
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import fence
from exactdocs.ingestion.constants._markup import (
    _DOCBOOK_SUFFIXES,
    _DOCBOOK_VERSION,
    _MAX_ELEMENT_DEPTH,
    _MAX_WRITTEN,
)
from exactdocs.ingestion.errors import FileTooSlowError
from exactdocs.ingestion.models import ConvertedArticle, NotThisMarkup
from exactdocs.ingestion.ports import IncludedFiles

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class DocBookConverter:
    """The ``MarkupConverter`` for DocBook XML: Markdown out, nothing fetched (package docs)."""

    index: VersionIndex = field(default_factory=VersionIndex)
    """What the version's files define for each other (``DocBookIndexer``)."""

    @property
    def version(self) -> str:
        """The converter's version (its own writer decides the output)."""
        return f"docbook {_DOCBOOK_VERSION}"

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes it converts: ``.sgml``, ``.xml``."""
        return _DOCBOOK_SUFFIXES

    def convert(
        self, path: str, source: str, files: IncludedFiles
    ) -> ConvertedArticle | NotThisMarkup:
        """Convert one DocBook file; see the ``MarkupConverter`` port.

        Never raises for what the file holds: a file that is not well-formed XML (real SGML),
        nests deeper than ``_MAX_ELEMENT_DEPTH`` or would be longer than ``_MAX_WRITTEN``
        characters as Markdown is kept verbatim as a code block, with a problem. A file whose
        root element is not DocBook's (``pom.xml``, an SVG image) is not converted at all.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files its includes name (DocBook XML includes are not followed; the
                index has read the parameter entity files).

        Returns:
            The Markdown body and the problems, or why the file is no DocBook.

        Raises:
            FileTooSlowError: The file ran out of time while it was indexed.
        """
        del files  # DocBook has no include ExactDocs follows; XInclude stays as written
        if path in self.index.slow:
            raise FileTooSlowError
        context, lookup = Context(), Lookup(path=path, index=self.index)
        try:
            root = parsed(source, context, lookup)
            if isinstance(root, NotThisMarkup):
                return root
            if too_deep(root):
                return self._verbatim(
                    source, f"elements nested more than {_MAX_ELEMENT_DEPTH} deep"
                )
            written = self._written(root, context, lookup)
        except ET.ParseError, RecursionError:
            logger.warning("could not convert %s from DocBook", path, exc_info=True)
            return self._verbatim(source, "not valid DocBook XML")
        body = "\n\n".join(written)
        if len(body) > _MAX_WRITTEN:
            return self._verbatim(source, f"longer than {_MAX_WRITTEN} characters as Markdown")
        return ConvertedArticle(
            body=body + "\n" if body else "",
            problems=markup_problem("DocBook", context.notes),
            used=tuple(lookup.used),
        )

    @staticmethod
    def _written(root: ET.Element, context: Context, lookup: Lookup) -> list[str]:
        """Write a file's headings, then its blocks and footnotes with what they take from others.

        A cross reference in a heading takes nothing: the title it would show would change the
        heading's anchor, which the index has already given to the files that refer to it.

        Args:
            root: The file's root element.
            context: The conversion's context.
            lookup: Finds what other files define.

        Returns:
            The blocks and the footnotes, as Markdown.
        """
        outline(root, context)
        context.lookup = lookup
        written = block(root, context)
        for n, note in enumerate(context.footnotes, 1):  # one may add another it refers to
            written.append(f"[^{n}]: {inline(note, context)}")
        return written

    @staticmethod
    def _verbatim(source: str, reason: str) -> ConvertedArticle:
        """Keep a file that cannot be written as Markdown as a code block of its text.

        Args:
            source: The file's text.
            reason: Why, in words for users.

        Returns:
            The article, with the problem.
        """
        return ConvertedArticle(
            body=fence(source, "xml") + "\n", problems=(f"{reason}; imported as plain text",)
        )
