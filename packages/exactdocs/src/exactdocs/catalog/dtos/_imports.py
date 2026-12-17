"""What an import writes: storing, activating and copying a manifest; stored articles."""

from typing import Any, Literal, Self

from pydantic import (
    Field,
)

from exactdocs.catalog.constants import (
    MAX_INSTRUCTION_FILE_CHARS,
    MAX_INSTRUCTION_FILES,
    MAX_STORED_ARTICLE_FILES,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.dtos._renames import RenameIn
from exactdocs.catalog.dtos._tags import TagSourcesIn
from exactdocs.catalog.dtos._versions import ResolvedVersion
from exactdocs.catalog.errors import ManifestState
from exactdocs.catalog.models import (
    Manifest,
    RefKind,
    VersionOrigin,
)
from exactdocs_kernel import (
    MAX_PATH,
)


class ArticleIn(Dto):
    """One article to store: where it lives, its git blob SHA, its metadata and its Markdown."""

    path: str = Field(min_length=1)
    """Repository-relative, `/`-separated."""
    blob_sha: str
    """Git blob SHA of the file."""
    content_version: int = Field(ge=0)
    """Opaque version of the text derived from the blob (the importer's parser version). Articles
    with the same blob SHA and content version share one stored text.
    """
    title: str
    """The article's title."""
    tags: list[str] = Field(default=[])
    """Tags from front matter and the library's path rules."""
    tag_sources: TagSourcesIn | None = None
    """Which of `tags` come from the front matter and which from path rules; null: not known."""
    front_matter: dict[str, Any] = Field(default={})
    """The parsed front matter; untrusted repository data."""
    content: str
    """The article's Markdown, as it will be served."""


class ImageIn(Dto):
    """One image to store: the repository path articles reference, and its bytes."""

    path: str = Field(min_length=1, max_length=MAX_PATH)
    """Repository-relative."""
    blob_sha: str
    """Git blob SHA of the file; equal SHAs share one copy."""
    content_type: Literal["image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"]
    """Media type sniffed from the bytes."""
    data: bytes = Field(repr=False)
    """The image's bytes."""


class InstructionFileIn(Dto):
    """An instruction file of the commit (`AGENTS.md` / `CLAUDE.md`), kept with the manifest."""

    path: str = Field(min_length=1, max_length=MAX_PATH)
    """Repository-relative."""
    content: str = Field(max_length=MAX_INSTRUCTION_FILE_CHARS, repr=False)
    """Its text; untrusted repository content."""


class StoreManifestCommand(Dto):
    """Store the articles of `ref` at `commit_sha` as a new, pending manifest."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The ref imported."""
    kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The full commit SHA the ref resolved to."""
    articles: list[ArticleIn]
    """Every article of the version, one per path."""
    images: list[ImageIn] = Field(default=[])
    """The images the articles reference, one per path."""
    must_exist: bool = Field(default=False)
    """Refuse (VersionNotFoundError) unless the library already has this version."""
    renames: list[RenameIn] = Field(default=[])
    """Files moved since an earlier version; kept and replaced with the manifest."""
    renamed_from: str | None = Field(default=None, min_length=1)
    """The version the renames were detected against, also when nothing moved; null: the
    `from_ref` of the renames (none without renames)."""
    origin: VersionOrigin = Field(default=VersionOrigin.MANUAL)
    """Given to the version if this manifest's activation creates it."""
    instructions: list[InstructionFileIn] = Field(default=[], max_length=MAX_INSTRUCTION_FILES)
    """The commit's instruction files, kept for agentic retrieval (only with repo guidance on)."""


class StoredManifest(Dto):
    """A stored manifest; pass `manifest_id` to `ActivateManifest`."""

    manifest_id: str
    """The new manifest's ID."""
    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The version's ref."""
    commit_sha: str
    """The commit the articles are from."""
    state: ManifestState
    """`pending` until it is activated."""
    article_count: int
    """How many articles it holds."""

    @classmethod
    def from_model(cls, manifest: Manifest) -> Self:
        """Map a domain entity.

        Args:
            manifest: The stored manifest.

        Returns:
            The manifest's ID, version and article count.
        """
        return cls(
            manifest_id=manifest.id,
            library=str(manifest.library),
            ref=str(manifest.ref),
            commit_sha=manifest.commit_sha,
            state=manifest.state,
            article_count=len(manifest.entries),
        )


class ActivateManifestCommand(Dto):
    """Make this pending manifest what its version serves."""

    manifest_id: str = Field(min_length=1)
    """The pending manifest to activate."""


class ActivatedManifest(Dto):
    """The version after the swap: its commit is the manifest's commit."""

    manifest_id: str
    """The manifest now serving the version."""
    version: ResolvedVersion
    """The version as it is now."""


class StoredFileIn(Dto):
    """A file of a commit, named by its path and git blob SHA."""

    path: str = Field(min_length=1)
    """The file's path in the repository."""
    blob_sha: str = Field(min_length=1)
    """Its git blob SHA."""


class FindStoredArticlesQuery(Dto):
    """Ask what the catalog stored for these files, so an import need not parse them again."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = Field(default=None)
    """The version being imported: its active manifest is read first."""
    content_version: int
    """The importer's parser version: part of the key."""
    files: list[StoredFileIn] = Field(max_length=MAX_STORED_ARTICLE_FILES)
    """The files of the commit being imported."""


class StoredArticleOut(Dto):
    """What an import stored for a file: its title, front matter and text (tags are derived)."""

    path: str
    """The file's path, as asked."""
    blob_sha: str
    """Its git blob SHA, as asked."""
    title: str
    """The stored title."""
    front_matter: dict[str, Any]
    """The stored front matter."""
    content: str
    """The stored text."""


class StoredArticles(Dto):
    """The asked files the catalog holds; the others are left out."""

    articles: list[StoredArticleOut]
    """One per file found."""


class CopyManifestCommand(Dto):
    """Copy a version's active manifest into a new pending one (to re-chunk what it serves)."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The version to copy."""
    content_version: int
    """The parser version the articles must be stored by, else nothing is copied."""


class CopiedArticle(Dto):
    """An article of the copy with its stored text; `tags` are the imported ones."""

    path: str
    """The article's path."""
    blob_sha: str
    """Its git blob SHA."""
    title: str
    """Its title."""
    front_matter: dict[str, Any]
    """Its front matter."""
    tags: list[str]
    """Its imported tags."""
    content: str
    """Its stored text."""


class CopiedManifest(Dto):
    """The pending copy: activate it with `ActivateManifest`, or discard it."""

    manifest_id: str
    """The pending copy."""
    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The version's ref."""
    kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The commit the articles are from."""
    articles: list[CopiedArticle]
    """Every article of the copy."""
