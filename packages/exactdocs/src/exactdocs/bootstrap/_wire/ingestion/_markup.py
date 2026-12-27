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
    """Choose the markup adapters: reST and AsciiDoc converters, DocBook's indexer, a README parser.

    Markdown articles get DocFX's includes expanded.

    Returns:
        The readers every import gets.
    """
    return MarkupReaders(
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
        includes=DocfxIncludes(),
        indexers=(DocBookIndexer(),),
        readme=MarkdownReadmeParser(),
    )
