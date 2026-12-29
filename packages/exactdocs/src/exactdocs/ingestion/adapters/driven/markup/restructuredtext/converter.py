"""The ``MarkupConverter`` for reStructuredText."""

import logging

import docutils

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import fence
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks import BlockWriter
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._context import Context
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import (
    parse,
    problems,
    source_root,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._registry import (
    file_roles,
    register,
)
from exactdocs.ingestion.constants._restructuredtext import (
    _CONVERTER_VERSION,
    RESTRUCTUREDTEXT_SUFFIXES,
)
from exactdocs.ingestion.models import ConvertedArticle
from exactdocs.ingestion.ports.driven import IncludedFiles

logger = logging.getLogger(__name__)


class RestructuredTextConverter:
    """The ``MarkupConverter`` for reStructuredText: docutils in, Markdown out (package docs)."""

    def __init__(self) -> None:
        """Register the Sphinx directives and roles with docutils (once per process)."""
        register()

    @property
    def version(self) -> str:
        """The converter's version and docutils' (its parse decides the output)."""
        return f"restructuredtext {_CONVERTER_VERSION}, docutils {docutils.__version__}"

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes it converts: ``.rst``, ``.txt``."""
        return RESTRUCTUREDTEXT_SUFFIXES

    def convert(self, path: str, source: str, files: IncludedFiles) -> ConvertedArticle:
        """Convert one reStructuredText file; see the ``MarkupConverter`` port.

        Never raises for what the file holds: a file docutils fails on is kept verbatim as a
        code block, with a problem.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files its includes name.

        Returns:
            The Markdown body and the problems.
        """
        context = Context(path=path, files=files)
        context.root, context.highlight = source_root(context)
        try:
            with file_roles():  # an unknown directive's content is parsed as it is written
                document = parse(source, context)
                body = BlockWriter(context, document).write()
        except Exception:
            logger.warning("could not convert %s from reStructuredText", path, exc_info=True)
            body = fence(source, "rst") + "\n"
            return ConvertedArticle(
                body=body, problems=("not valid reStructuredText; imported as plain text",)
            )
        return ConvertedArticle(body=body, problems=problems(context))
