"""What an import reads other markups and the root README with."""

from exactdocs.ingestion import MarkupReaders
from exactdocs.ingestion.adapters.driven.markup import (
    AsciiDocConverter,
    DocBookIndexer,
    DocfxIncludes,
    RestructuredTextConverter,
)
from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser


def markup_readers() -> MarkupReaders:
    """Choose the markup adapters: reST, AsciiDoc and DocBook, DocFX includes, the README.

    Returns:
        The readers every import gets.
    """
    return MarkupReaders(
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
        includes=DocfxIncludes(),
        indexers=(DocBookIndexer(),),
        readme=MarkdownReadmeParser(),
    )
