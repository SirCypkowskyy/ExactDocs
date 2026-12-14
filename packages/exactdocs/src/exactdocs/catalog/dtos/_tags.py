"""Tags: filters and counts, manual tags, imported tags and where a version's tags come from."""

import operator
from collections.abc import Mapping
from typing import Annotated, Any, Self

from pydantic import (
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from exactdocs.catalog.constants import (
    TAG_LIST_DESCRIPTION,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.models import (
    TagMatch,
    TagOrigin,
    TagSelection,
    TagSources,
)
from exactdocs_kernel import (
    MAX_PATH,
    MAX_TAG_INPUT,
    MAX_TAGS,
    NOTICE,
)


class TagSourcesIn(Dto):
    """An article's imported tags by source, as the import found them."""

    front_matter: list[str] = []
    """Declared in the front matter, normalized."""
    rules: list[str] = []
    """Given by the library's tag rules that match the article's path."""

    def to_model(self) -> TagSources:
        """Map to the model.

        Returns:
            The sources, duplicates dropped.
        """
        return TagSources(
            front_matter=tuple(dict.fromkeys(self.front_matter)),
            rules=tuple(dict.fromkeys(self.rules)),
        )


class TagFilter(Dto):
    """Keep articles tagged with any (default) or all of `tags`; no tags keeps every article.

    Values are normalized like tags (case, trimmed); a value that is no tag is refused.
    """

    tags: list[str] = Field(default_factory=list)
    """The tags, as typed; normalized when the filter is applied."""
    match: TagMatch = TagMatch.ANY
    """`any`: at least one of `tags`; `all`: every one."""

    def selection(self) -> TagSelection:
        """Return the domain filter; ``TagSelection.of`` refuses a value that is no tag.

        Returns:
            The normalized selection.
        """
        return TagSelection.of(self.tags, self.match)


class ListTagsQuery(Dto):
    """The tags of a version's articles; no `ref` means the default version."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null or blank: the default version."""

    @field_validator("ref", mode="before")
    @classmethod
    def _blank_ref_is_none(cls, value: object) -> object:
        """Treat a blank ref as none: the default version.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class TagCount(Dto):
    """A tag and how many articles of the version carry it."""

    tag: str
    """The tag in its normal form: case-folded, inner spaces as `-`."""
    count: int
    """How many articles of the version carry it."""


class TagList(Dto):
    """The most used tags of one manifest, for a tag filter."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the fields below."""

    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The exact ref that answered (the default version when none was asked)."""
    commit_sha: str
    """The commit the version was imported at."""
    tags: list[TagCount] = Field(description=TAG_LIST_DESCRIPTION)
    """The tags and their counts; its schema description is ``TAG_LIST_DESCRIPTION``."""
    truncated: bool
    """True when the version has more tags than are listed."""
    notes: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """How the request was read where it differs from what was sent: a ref read as the one
    imported version it names but for a leading `v`. Absent when it was read as sent."""


class ManualTagInfo(Dto):
    """A tag set by hand, and the article path it was set on."""

    tag: str
    """The tag in its normal form: case-folded, inner spaces as `-`."""
    path: str
    """Where the tag was set: this article's path, or an older one it was renamed from. Change or
    remove the tag on this path.
    """


class TagOriginsInfo(Dto):
    """One tag of an article, and every place it comes from."""

    tag: str
    """The tag, as in `tags`."""
    origins: list[TagOrigin]
    """Where it comes from, at least one: `front_matter`, `path_rule`, `imported` (front matter
    or a path rule, not recorded which: a version imported before origins were kept), `manual`
    (set by hand; `manual_tags` says on which path).
    """


class ManualTagsIn(Dto):
    """The tags to set by hand on an article path; they replace its earlier manual tags."""

    tags: list[Annotated[str, StringConstraints(max_length=MAX_TAG_INPUT)]] = Field(
        max_length=MAX_TAGS
    )
    """Normalized like every tag (lower-case, trimmed, deduplicated). Empty: none."""


class SetManualTagsCommand(ManualTagsIn):
    """Set the manual tags of `path` for every version of `library`."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The article path to tag; it need not be an article of every version."""


class ArticleTags(Dto):
    """Every tag an article carries now (`ManifestEntry.all_tags`)."""

    path: str
    """The article's path."""
    tags: list[str]
    """Its tags."""


class RetaggedManifest(Dto):
    """The articles of a manifest that have manual tags, or had some before: their tags now.

    Other domains keep copies of article tags (search filters by them) and refresh these.
    """

    manifest_id: str
    """The manifest."""
    articles: list[ArticleTags]
    """Its articles whose tags changed or may have, sorted by path."""

    @classmethod
    def of(cls, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> Self:
        """Map what the repository reports.

        Args:
            manifest_id: The manifest.
            tags: The tags of each touched article, by path.

        Returns:
            The manifest's touched articles, sorted by path.
        """
        return cls(
            manifest_id=manifest_id,
            articles=[ArticleTags(path=p, tags=list(t)) for p, t in sorted(tags.items())],
        )


class ManualTagsOut(Dto):
    """The manual tags of a path, as stored: every version's article at that path gets them."""

    library: str
    """Library ID, `/owner/repo`."""
    path: str
    """The article path tagged."""
    tags: list[str]
    """Its manual tags now, normalized and sorted."""
    retagged: list[RetaggedManifest]
    """The pending and active manifests whose articles' tags are touched."""


class ApplyManualTagsCommand(Dto):
    """Give a (pending) manifest the manual tags its library has now."""

    manifest_id: str = Field(min_length=1)
    """The manifest to tag."""


class GetVersionTagsQuery(Dto):
    """Ask for what the imported tags of a version's articles are derived from."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The exact ref."""


class ArticleTagSource(Dto):
    """An article's path, front matter and imported tags (manual ones are kept apart)."""

    path: str
    """The article's path."""
    front_matter: dict[str, Any]
    """Its parsed front matter."""
    tags: list[str]
    """Its imported tags."""


class VersionTags(Dto):
    """The active manifest of a version and its articles' tag sources (none while it has none)."""

    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The version's ref."""
    manifest_id: str | None
    """The active manifest; null while the version has none."""
    articles: list[ArticleTagSource]
    """Every article of the manifest; empty without one."""


class ImportedArticleTags(Dto):
    """An article's new imported tags, and where they come from."""

    path: str
    """The article's path."""
    tags: list[str]
    """Its imported tags: path rules and front matter (manual tags are kept apart)."""
    tag_sources: TagSourcesIn | None = None
    """Which of `tags` come from the front matter and which from path rules; null: not known."""


class SetImportedTagsCommand(Dto):
    """Replace the imported tags of some articles of a manifest."""

    manifest_id: str = Field(min_length=1)
    """The manifest."""
    articles: list[ImportedArticleTags]
    """The articles to retag; the others keep their tags."""
