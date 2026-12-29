"""What an import takes from a repository's files.

Its articles and their chunks and tags, its images and instruction files, what its README says
and the files git saw renamed. How an article's text is read, what an import keeps of it, what
one version brings and what removing one leaves.
"""

from exactdocs.ingestion.models._articles._chunks import ArticleChunk, ChunkHeading
from exactdocs.ingestion.models._articles._images import ImportedImage, sniff_image
from exactdocs.ingestion.models._articles._imported import ImportedArticle
from exactdocs.ingestion.models._articles._instructions import (
    ImportedInstruction,
    InstructionPolicy,
)
from exactdocs.ingestion.models._articles._parsing import (
    Conversion,
    ConvertedArticle,
    ExpandedSource,
    IncludeRefused,
    NotThisMarkup,
    ParsedArticle,
    check_time,
    commonmark_parser,
    converted_article,
    converted_key,
    front_matter_tags,
    malformed_front_matter_length,
    markdown_include_problems,
    needs_conversion,
    parse_article,
    strip_invisible,
    time_limit,
    token_text,
)
from exactdocs.ingestion.models._articles._readme import ReadmeSummary
from exactdocs.ingestion.models._articles._renames import GitRename
from exactdocs.ingestion.models._articles._stored import (
    ArticleTags,
    CopiedArticle,
    CopiedVersion,
    StoredArticle,
    StoredArticleTags,
    StoredTags,
    TaggedPath,
)
from exactdocs.ingestion.models._articles._tags import (
    ImportedTags,
    TagRule,
    article_tags,
    imported_tags,
)
from exactdocs.ingestion.models._articles._versions import (
    Collected,
    ImportedVersion,
    Removed,
    compose_renames,
    git_blob_sha,
    instruction_candidates,
)

__all__ = [
    "ArticleChunk",
    "ArticleTags",
    "ChunkHeading",
    "Collected",
    "Conversion",
    "ConvertedArticle",
    "CopiedArticle",
    "CopiedVersion",
    "ExpandedSource",
    "GitRename",
    "ImportedArticle",
    "ImportedImage",
    "ImportedInstruction",
    "ImportedTags",
    "ImportedVersion",
    "IncludeRefused",
    "InstructionPolicy",
    "NotThisMarkup",
    "ParsedArticle",
    "ReadmeSummary",
    "Removed",
    "StoredArticle",
    "StoredArticleTags",
    "StoredTags",
    "TagRule",
    "TaggedPath",
    "article_tags",
    "check_time",
    "commonmark_parser",
    "compose_renames",
    "converted_article",
    "converted_key",
    "front_matter_tags",
    "git_blob_sha",
    "imported_tags",
    "instruction_candidates",
    "malformed_front_matter_length",
    "markdown_include_problems",
    "needs_conversion",
    "parse_article",
    "sniff_image",
    "strip_invisible",
    "time_limit",
    "token_text",
]
