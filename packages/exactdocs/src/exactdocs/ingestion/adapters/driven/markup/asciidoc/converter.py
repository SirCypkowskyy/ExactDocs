"""The ``MarkupConverter`` for AsciiDoc (#752)."""

import logging

from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks import BlockWriter
from exactdocs.ingestion.adapters.driven.markup.asciidoc._context import Context
from exactdocs.ingestion.adapters.driven.markup.asciidoc._preprocessor import Preprocessor
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import fence
from exactdocs.ingestion.constants._asciidoc import _CONVERTER_VERSION, ASCIIDOC_SUFFIXES
from exactdocs.ingestion.models import ConvertedArticle
from exactdocs.ingestion.ports.driven import IncludedFiles

logger = logging.getLogger(__name__)


class AsciiDocConverter:
    """The ``MarkupConverter`` for AsciiDoc: Markdown out, nothing run (package docs)."""

    @property
    def version(self) -> str:
        """The converter's version (its own parser decides the output)."""
        return f"asciidoc {_CONVERTER_VERSION}"

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes it converts: ``.adoc``, ``.asciidoc``."""
        return ASCIIDOC_SUFFIXES

    def convert(self, path: str, source: str, files: IncludedFiles) -> ConvertedArticle:
        """Convert one AsciiDoc file; see the ``MarkupConverter`` port.

        Never raises for what the file holds: a file the parser fails on is kept verbatim as a
        code block, with a problem.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files its includes name.

        Returns:
            The Markdown body and the problems.
        """
        context = Context(path=path, files=files)
        try:
            lines = Preprocessor(context=context).lines(source, path, (), verbatim=False)
            body = BlockWriter(context).write(lines)
        except Exception:
            logger.warning("could not convert %s from AsciiDoc", path, exc_info=True)
            return ConvertedArticle(
                body=fence(source, "asciidoc") + "\n",
                problems=("not valid AsciiDoc; imported as plain text",),
            )
        return ConvertedArticle(body=body, problems=markup_problem("AsciiDoc", context.notes))
