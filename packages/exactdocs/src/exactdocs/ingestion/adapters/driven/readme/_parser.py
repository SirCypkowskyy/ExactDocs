"""The README parser on markdown-it-py."""

from dataclasses import dataclass

from markdown_it import MarkdownIt

from exactdocs.ingestion.adapters.driven.readme._logos import readme_logos
from exactdocs.ingestion.adapters.driven.readme._text import inline_text
from exactdocs.ingestion.adapters.driven.readme._title import readme_title
from exactdocs.ingestion.constants import README_DESCRIPTION_MAX, README_TITLE_MAX
from exactdocs.ingestion.models import ReadmeSummary, parse_article

_readme_markdown = MarkdownIt("commonmark").enable("table")  # a table is not a description


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkdownReadmeParser:
    """Implements ``ports.driven.ReadmeParser``: a README is Markdown, MDX read as Markdown.

    It keeps no state, so one instance serves every import, in any thread.
    """

    def summarize(self, source: str) -> ReadmeSummary:
        """Take the title and the first paragraph after it from untrusted README text.

        The title is the first H1, Markdown or HTML: its text, or its image's ``alt`` when it is a
        logo. Without one it is the ``alt`` of the image the file opens with (before any heading or
        text, and not a badge), as in READMEs that start with a centered logo. A lower heading is a
        section, never the title: without both the title is ``None`` (the caller falls back to the
        repository name).

        Run through ``parse_article`` first, so invisible characters and front matter are gone. Only
        plain text is kept (no markup, images or HTML), whitespace is collapsed and the values are
        cut to ``README_TITLE_MAX`` / ``README_DESCRIPTION_MAX``. Paragraphs inside lists or quotes,
        paragraphs with no text (badges, images) and nav lines (links, alone or after short labels
        such as ``Documentation:``) are skipped. Without a title the first paragraph of the file is
        used.

        The images at its top that say "logo" are kept as ``logos`` (see ``readme_logos``).

        Args:
            source: The README's text.

        Returns:
            The title, the description and the logo images found.
        """
        tokens = _readme_markdown.parse(parse_article("README.md", source).body)
        title, start = readme_title(tokens)
        if title is not None:
            title = title[:README_TITLE_MAX].rstrip()
        description = None
        for index in range(start, len(tokens)):
            if (
                tokens[index].type == "paragraph_open"
                and tokens[index].level == 0
                and (text := inline_text(tokens[index + 1], skip_link_only=True))
            ):
                description = text[:README_DESCRIPTION_MAX].rstrip()
                break
        return ReadmeSummary(title=title, description=description, logos=readme_logos(tokens))
