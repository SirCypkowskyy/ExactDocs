"""Replaces DocFX's ``[!INCLUDE [title](path)]`` by the text of the file it names (#1201)."""

from dataclasses import dataclass

from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup.docfx._expansion import Expansion
from exactdocs.ingestion.constants._chunker import (
    DOCFX_MARKER,
    DOCFX_VERSION,
)
from exactdocs.ingestion.constants._models import _FRONT_MATTER
from exactdocs.ingestion.models import ExpandedSource
from exactdocs.ingestion.ports.driven import IncludedFiles


@dataclass(frozen=True, slots=True, kw_only=True)
class DocfxIncludes:
    """Implements ``IncludeExpander`` for DocFX's Markdown."""

    version: str = DOCFX_VERSION
    """See the port."""

    def expand(self, path: str, source: str, files: IncludedFiles) -> ExpandedSource | None:
        """Expand the includes of one article, nested ones too; see the port.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files the includes name.

        Returns:
            The text with its includes expanded, or None when it has no directive.
        """
        if DOCFX_MARKER not in source.lower():
            return None
        front = _FRONT_MATTER.match(source)
        start = front.end() if front else 0
        run = Expansion(files=files)
        body = run.expanded(source[start:], (path,))
        return ExpandedSource(
            text=source[:start] + body, problems=markup_problem("DocFX", run.notes)
        )
