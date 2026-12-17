"""The adapters an import reads other markups and the root README with."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import MarkupConverter, ReadmeParser


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkupReaders:
    """What reads an import's files besides the Markdown article parser and the chunker."""

    readme: ReadmeParser
    """Summarizes the root README (#887): every import reads one, so it has no default."""
    converters: Sequence[MarkupConverter] = ()
    """Write articles in other markups as Markdown: reStructuredText (#435), AsciiDoc (#752),
    DocBook (#753); an article no converter takes is skipped, and so is a file its converter
    says is not in its markup."""
