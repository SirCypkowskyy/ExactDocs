"""DocFX includes in Markdown articles, replaced by the text of the files they name (#1201).

- ``expander``: ``DocfxIncludes``, the ``IncludeExpander`` an import uses.
- ``_expansion``: one article's expansion, its nested includes and what was not read.
- ``_code``: where a text holds code, whose directives are examples.
- ``_front_matter``: how long a file's front matter is.
- ``_place``: how an included text takes a directive's place, its links still right.
"""

from exactdocs.ingestion.adapters.driven.markup.docfx.expander import DocfxIncludes

__all__ = ["DocfxIncludes"]
