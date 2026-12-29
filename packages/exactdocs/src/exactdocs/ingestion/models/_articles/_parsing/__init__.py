"""How an article's text is read.

Its front matter and the Markdown parsers, the article one file makes, the images it references
and where they are, and the files converted to Markdown first.
"""

from exactdocs.ingestion.models._articles._parsing._article import (
    ParsedArticle,
    parse_article,
    strip_invisible,
)
from exactdocs.ingestion.models._articles._parsing._conversion import (
    Conversion,
    ConvertedArticle,
    ExpandedSource,
    IncludeRefused,
    NotThisMarkup,
    converted_article,
    converted_key,
    needs_conversion,
)
from exactdocs.ingestion.models._articles._parsing._front_matter import (
    front_matter_tags,
    malformed_front_matter_length,
)
from exactdocs.ingestion.models._articles._parsing._markdown import (
    commonmark_parser,
    markdown_include_problems,
    token_text,
)
from exactdocs.ingestion.models._articles._parsing._time_limit import check_time, time_limit

__all__ = [
    "Conversion",
    "ConvertedArticle",
    "ExpandedSource",
    "IncludeRefused",
    "NotThisMarkup",
    "ParsedArticle",
    "check_time",
    "commonmark_parser",
    "converted_article",
    "converted_key",
    "front_matter_tags",
    "malformed_front_matter_length",
    "markdown_include_problems",
    "needs_conversion",
    "parse_article",
    "strip_invisible",
    "time_limit",
    "token_text",
]
