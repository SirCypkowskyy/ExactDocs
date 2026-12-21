"""The root README read as Markdown: the ``ReadmeParser`` adapter (#887).

``MarkdownReadmeParser`` takes the title, the description and the logo images from a README's
text with markdown-it-py and the standard library's HTML parser. The tokens never leave this
package: the import gets a ``ReadmeSummary`` and nothing else.
"""

from exactdocs.ingestion.adapters.driven.readme._parser import MarkdownReadmeParser

__all__ = ["MarkdownReadmeParser"]
