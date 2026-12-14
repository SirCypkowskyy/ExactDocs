"""Manual tags on an article."""

from typing import Annotated

from pydantic import Field

from exactdocs.ingestion.dtos._base import Dto
from exactdocs_kernel import (
    MAX_PATH,
    MAX_TAG_INPUT,
    MAX_TAGS,
)


class ManualTagsIn(Dto):
    """The tags to set by hand on an article path; they replace its earlier manual tags."""

    tags: list[Annotated[str, Field(max_length=MAX_TAG_INPUT)]] = Field(max_length=MAX_TAGS)
    """Normalized like every tag (lower-case, trimmed, deduplicated). Empty removes them."""


class TagArticleCommand(ManualTagsIn):
    """Set the manual tags of `path` for every version of `library`."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The article's repository path, e.g. `docs/install.md`."""


class TaggedArticle(Dto):
    """The manual tags of a path as stored: every version's article at that path carries them.

    So does, in a later version, the article git saw it renamed to.
    """

    library: str
    """The library ID, `/owner/repo`."""
    path: str
    """The article's repository path."""
    tags: list[str]
    """The path's manual tags, normalized; empty when it has none."""
