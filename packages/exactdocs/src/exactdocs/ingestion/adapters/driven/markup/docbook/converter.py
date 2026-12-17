"""The ``MarkupConverter`` for DocBook XML (#753): PostgreSQL's ``doc/src/sgml`` and the like."""

import logging
from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - see parsed

from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup.docbook._blocks import block
from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._outline import outline
from exactdocs.ingestion.adapters.driven.markup.docbook._source import parsed
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import fence
from exactdocs.ingestion.constants._markup import _DOCBOOK_SUFFIXES, _DOCBOOK_VERSION
from exactdocs.ingestion.models import ConvertedArticle, NotThisMarkup
from exactdocs.ingestion.ports import IncludedFiles

logger = logging.getLogger(__name__)


class DocBookConverter:
    """The ``MarkupConverter`` for DocBook XML: Markdown out, nothing fetched (package docs)."""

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

        Never raises for what the file holds: a file that is not well-formed XML (real SGML)
        is kept verbatim as a code block, with a problem. A file whose root element is not
        DocBook's (``pom.xml``, an SVG image) is not converted at all.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files its includes name (DocBook XML includes are not followed).

        Returns:
            The Markdown body and the problems, or why the file is no DocBook.
        """
        del files  # DocBook has no include ExactDocs follows; XInclude stays as written
        context = Context()
        try:
            root = parsed(source, context.notes)
            if isinstance(root, NotThisMarkup):
                return root
            outline(root, context)
            written = block(root, context)
        except ET.ParseError, RecursionError:
            logger.warning("could not convert %s from DocBook", path, exc_info=True)
            return ConvertedArticle(
                body=fence(source, "xml") + "\n",
                problems=("not valid DocBook XML; imported as plain text",),
            )
        notes = [f"[^{n}]: {text}" for n, text in enumerate(context.footnotes, 1)]
        body = "\n\n".join([*written, *notes])
        return ConvertedArticle(
            body=body + "\n" if body else "", problems=markup_problem("DocBook", context.notes)
        )
