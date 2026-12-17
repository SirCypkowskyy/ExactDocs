"""What an import reads other markups and the root README with."""

from exactdocs.ingestion import MarkupReaders
from exactdocs.ingestion.adapters.driven.markup import (
    AsciiDocConverter,
    DocBookConverter,
    RestructuredTextConverter,
)
from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser


def markup_readers() -> MarkupReaders:
    """Choose the markup adapters: reST, AsciiDoc and DocBook converters, a Markdown README.

    Returns:
        The readers every import gets.
    """
    return MarkupReaders(
        converters=(RestructuredTextConverter(), AsciiDocConverter(), DocBookConverter()),
        readme=MarkdownReadmeParser(),
    )
