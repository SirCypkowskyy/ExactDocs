"""Adding a library: the command, its tag rules and chunking, the Context7 file, the preview."""

from typing import Literal, Self

from pydantic import Field

from exactdocs.ingestion.constants import (
    DEFAULT_CHUNKER,
    DEFAULT_MAX_CHARS,
    DEFAULT_SPLIT_LEVEL,
    MAX_CHUNK_CHARS,
    MAX_HEADING_LEVEL,
    MAX_TAG_RULES,
    PREVIEW_FILES_DESCRIPTION,
)
from exactdocs.ingestion.constants._dtos import (
    _CONTEXT7,
    _CONTEXT7_WARNING,
    _CREDENTIAL_DESCRIPTION,
)
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._repositories import CheckRepositoryCommand, CredentialIn
from exactdocs.ingestion.models import (
    ChunkingConfig,
    Context7Config,
    RefKind,
)


class TagRuleIn(Dto):
    """Articles whose path matches `pattern` (a glob like `docs/api/**`) get `tag`."""

    pattern: str = Field(min_length=1, max_length=256)
    """Glob over article paths, e.g. `docs/api/**`."""
    tag: str = Field(min_length=1, max_length=200)
    """The tag a matching article gets; normalized like every tag (lower-case, trimmed)."""


class AddLibraryCommand(Dto):
    """Create a library from a git repository, with its doc selection, and queue its import."""

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=CheckRepositoryCommand.model_fields["url"].description,
    )
    """The repository URL; its schema description is ``CheckRepositoryCommand.url``'s."""
    library_id: str | None = Field(default=None, min_length=1, max_length=200)
    """`/owner/repo`; omitted: the one proposed from the URL."""
    ref: str | None = Field(default=None, min_length=1, max_length=255)
    """A tag, a branch or a full or short commit SHA; omitted: the default branch."""
    include_paths: list[str] = Field(default_factory=list)
    """Folders, files or globs to import; empty: every `.md`/`.mdx`/`.rst`/`.adoc`/`.asciidoc`
    file (`.txt` only when a path names it)."""
    exclude_paths: list[str] = Field(default_factory=list)
    """Folders, files or globs to leave out; they win."""
    tag_rules: list[TagRuleIn] = Field(default_factory=list, max_length=MAX_TAG_RULES)
    """Tags for articles by path; they are added to the front-matter tags."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """The library's credential; its schema description is ``_CREDENTIAL_DESCRIPTION``."""
    chunking: ChunkingIn | None = Field(default=None)
    """How articles are cut into chunks; stored before the import is queued. Null: the
    defaults.
    """
    context7_paths: bool | None = Field(default=None)
    """Without paths, take those of the repository's root `context7.json` (null or true); false:
    no paths mean every `.md`/`.mdx`/`.rst`/`.adoc`/`.asciidoc` file.
    """


class PreviousVersionOut(Dto):
    """An older tag the repository's `context7.json` offers for import."""

    tag: str
    """The tag, as git names it."""
    title: str
    """Its display title; empty when the file gives none."""


class Context7Out(Dto):
    """What the repository's `context7.json` says (LIB-06). All of it is untrusted text.

    `include_paths` / `exclude_paths` are its folders and excludes as ExactDocs patterns: what a
    library added without paths imports.
    """

    project_title: str | None
    """Its `projectTitle`; null when it has none."""
    description: str | None
    """Its `description`; null when it has none."""
    folders: list[str]
    """Its `folders`: the folders to import."""
    exclude_folders: list[str]
    """Its `excludeFolders`."""
    exclude_files: list[str]
    """Its `excludeFiles`."""
    include_paths: list[str]
    """`folders` as ExactDocs include patterns."""
    exclude_paths: list[str]
    """`excludeFolders` and `excludeFiles` as ExactDocs exclude patterns."""
    rules: list[str]
    """Shown to agents with every `query-docs` answer."""
    previous_versions: list[PreviousVersionOut]
    """Older tags to offer for import (`POST .../versions` each)."""
    notes: list[str] = Field(default_factory=list)
    """What was left out of the file (a `previousVersions` entry whose tag git would not take), and
    why.
    """

    @classmethod
    def from_model(cls, config: Context7Config) -> Self:
        """Map a parsed file.

        Args:
            config: The parsed ``context7.json``.

        Returns:
            The file at the boundary.
        """
        selection = config.selection
        return cls(
            project_title=config.project_title,
            description=config.description,
            folders=list(config.folders),
            exclude_folders=list(config.exclude_folders),
            exclude_files=list(config.exclude_files),
            include_paths=list(selection.include) if selection else [],
            exclude_paths=list(selection.exclude) if selection else [],
            rules=list(config.rules),
            previous_versions=[
                PreviousVersionOut(tag=v.tag, title=v.title) for v in config.previous_versions
            ],
            notes=list(config.notes),
        )


class PreviewRepositoryCommand(Dto):
    """Ask which files an import would take (a dry run: nothing is fetched beyond the tree)."""

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=CheckRepositoryCommand.model_fields["url"].description,
    )
    """The repository URL; its schema description is ``CheckRepositoryCommand.url``'s."""
    ref: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
        description=AddLibraryCommand.model_fields["ref"].description,
    )
    """The ref to preview; its schema description is ``AddLibraryCommand.ref``'s."""
    include_paths: list[str] = Field(
        default_factory=list,
        description=AddLibraryCommand.model_fields["include_paths"].description,
    )
    """The paths to import; its schema description is ``AddLibraryCommand.include_paths``'."""
    exclude_paths: list[str] = Field(
        default_factory=list,
        description=AddLibraryCommand.model_fields["exclude_paths"].description,
    )
    """The paths to leave out; its schema description is ``AddLibraryCommand.exclude_paths``'."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """A credential for this preview only; its schema description is ``_CREDENTIAL_DESCRIPTION``."""


class RepositoryPreview(Dto):
    """The articles an import would take: the first ones, and how many there are in all."""

    ref: str
    """The tag or branch name, or the full SHA of a commit."""
    ref_kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The full SHA of the commit the ref names now: the tree that was listed."""
    files: list[str] = Field(description=PREVIEW_FILES_DESCRIPTION)
    """The first matching paths; its schema description is ``PREVIEW_FILES_DESCRIPTION``."""
    total: int
    """How many files match, also those not listed."""
    truncated: bool
    """True when `files` is cut (`total` is more than listed)."""
    include_paths: list[str] = Field(default_factory=list)
    """The paths applied: the ones sent, else those of `context7.json`."""
    exclude_paths: list[str] = Field(default_factory=list)
    """The exclusions applied: the ones sent, else those of `context7.json`."""
    context7: Context7Out | None = Field(default=None, description=_CONTEXT7)
    """The repository's `context7.json`; its schema description is ``_CONTEXT7``."""
    context7_warning: str | None = Field(default=None, description=_CONTEXT7_WARNING)
    """Why `context7.json` is ignored; its schema description is ``_CONTEXT7_WARNING``."""


class ChunkingIn(Dto):
    """How a library's articles are cut into chunks (defaults: `#` to `###`, 4,000 characters)."""

    split_level: int = Field(default=DEFAULT_SPLIT_LEVEL, ge=1, le=MAX_HEADING_LEVEL)
    """The deepest heading that starts a chunk: 2 cuts at `#` and `##` only, 6 at every heading."""
    min_chars: int = Field(default=0, ge=0, le=MAX_CHUNK_CHARS)
    """A chunk shorter than this is merged with the next one (the last with the one before), within
    `max_chars`; the text before the first heading is never merged. At most 8,000 when sent: no
    chunk is longer.
    """
    max_chars: int | None = Field(default=DEFAULT_MAX_CHARS, ge=1, le=MAX_CHUNK_CHARS)
    """A chunk longer than this is cut again at its deeper headings; never inside a code block or
    table. Left out: 4,000; null: no bound. At least `min_chars`, and at most 8,000 when sent:
    whatever the settings, a section longer than 8,000 characters is split between its top-level
    blocks.
    """
    chunker: Literal["markdown"] = Field(default=DEFAULT_CHUNKER)
    """`markdown`: cuts at headings with markdown-it-py (the only one supported)."""

    @classmethod
    def of(cls, config: ChunkingConfig) -> Self:
        """Map the domain value object.

        Args:
            config: The library's chunking settings.

        Returns:
            The settings at the boundary.
        """
        return cls.model_validate(
            {
                "split_level": config.split_depth,
                "min_chars": config.min_chars,
                "max_chars": config.max_chars,
                "chunker": config.chunker,
            }
        )
