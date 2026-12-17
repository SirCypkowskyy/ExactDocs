"""What an import reads other markups and the root README with."""

from exactdocs.ingestion import MarkupReaders
from exactdocs.ingestion.adapters.driven.markup.asciidoc import AsciiDocConverter
from exactdocs.ingestion.adapters.driven.markup.restructuredtext import RestructuredTextConverter
from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser


def markup_readers() -> MarkupReaders:
    """Choose the markup adapters: reStructuredText and AsciiDoc converters, a Markdown README.

    Returns:
        The readers every import gets.
    """
    return MarkupReaders(
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
        readme=MarkdownReadmeParser(),
    )
