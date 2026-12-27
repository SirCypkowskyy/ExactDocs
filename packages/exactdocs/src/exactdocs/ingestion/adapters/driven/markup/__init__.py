"""Markup converters: reStructuredText, AsciiDoc and DocBook XML into Markdown; DocFX includes.

The converters share the Markdown writer, the repository path and include checks and the
one-line problem text, so they live together and import each other's helpers as one adapter.
"""

from exactdocs.ingestion.adapters.driven.markup.asciidoc import AsciiDocConverter
from exactdocs.ingestion.adapters.driven.markup.docbook import DocBookIndexer
from exactdocs.ingestion.adapters.driven.markup.docfx import DocfxIncludes
from exactdocs.ingestion.adapters.driven.markup.restructuredtext import RestructuredTextConverter

__all__ = ["AsciiDocConverter", "DocBookIndexer", "DocfxIncludes", "RestructuredTextConverter"]
