"""What an import reads other markups and the root README with."""

from exactdocs.ingestion import MarkupReaders
from exactdocs.ingestion.adapters.driven.asciidoc import AsciiDocConverter
from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser
from exactdocs.ingestion.adapters.driven.restructuredtext import RestructuredTextConverter


def markup_readers() -> MarkupReaders:
    """Choose the markup adapters: reStructuredText and AsciiDoc converters, a Markdown README.

    Returns:
        The readers every import gets.
    """
    return MarkupReaders(
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
        readme=MarkdownReadmeParser(),
    )
