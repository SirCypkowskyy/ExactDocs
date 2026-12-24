"""What an import reads other markups and the root README with."""

from exactdocs.ingestion import MarkupReaders
from exactdocs.ingestion.adapters.driven.markup import (
    AsciiDocConverter,
    DocBookIndexer,
    RestructuredTextConverter,
)
from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser


def markup_readers() -> MarkupReaders:
    """Choose the markup adapters: reST and AsciiDoc converters, DocBook's indexer, a README parser.

    Returns:
        The readers every import gets.
    """
    return MarkupReaders(
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
        indexers=(DocBookIndexer(),),
        readme=MarkdownReadmeParser(),
    )
