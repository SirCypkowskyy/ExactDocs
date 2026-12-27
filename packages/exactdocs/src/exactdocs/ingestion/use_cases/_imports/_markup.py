"""The adapters an import reads other markups and the root README with."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import (
    IncludeExpander,
    MarkupConverter,
    MarkupIndexer,
    ReadmeParser,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkupReaders:
    """What reads an import's files besides the Markdown article parser and the chunker."""

    readme: ReadmeParser
    """Summarizes the root README (#887): every import reads one, so it has no default."""
    converters: Sequence[MarkupConverter] = ()
    """Write articles in other markups as Markdown: reStructuredText (#435), AsciiDoc (#752); an
    article no converter takes is skipped, and so is a file its converter says is not in its
    markup."""
    includes: IncludeExpander | None = None
    """Expands the includes of Markdown articles (#1201); without it they stay as written."""
    indexers: Sequence[MarkupIndexer] = ()
    """Read all of a version's articles in a markup whose files refer to each other, and give its
    converter: DocBook (#753, #1094, #863)."""
