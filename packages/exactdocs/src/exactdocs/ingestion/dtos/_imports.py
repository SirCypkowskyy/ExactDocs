"""Starting an import: adding a library or a version, and re-importing one."""

from typing import Self

from pydantic import Field

from exactdocs.ingestion.constants._dtos import (
    _CONTEXT7,
    _CONTEXT7_WARNING,
    _CREDENTIAL_DESCRIPTION,
    _EXCLUDE_PATHS_DESCRIPTION,
    _INCLUDE_PATHS_DESCRIPTION,
    _REF_DESCRIPTION,
    _TAG_RULES_DESCRIPTION,
    _URL_DESCRIPTION,
)
from exactdocs.ingestion.constants._models import MAX_TAG_RULES
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._jobs._summaries import JobSummary
from exactdocs.ingestion.dtos._repositories import Context7Out, CredentialIn
from exactdocs.ingestion.dtos._settings import ChunkingIn, TagRuleIn
from exactdocs.ingestion.models import (
    RefKind,
    ResolvedRef,
)


class AddLibraryCommand(Dto):
    """Create a library from a git repository, with its doc selection, and queue its import."""

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=_URL_DESCRIPTION,
    )
    """The repository URL; its schema description is ``_URL_DESCRIPTION``."""
    library_id: str | None = Field(default=None, min_length=1, max_length=200)
    """`/owner/repo`; omitted: the one proposed from the URL."""
    ref: str | None = Field(
        default=None, min_length=1, max_length=255, description=_REF_DESCRIPTION
    )
    """The ref to import; its schema description is ``_REF_DESCRIPTION``."""
    include_paths: list[str] = Field(default_factory=list, description=_INCLUDE_PATHS_DESCRIPTION)
    """The paths to import; its schema description is ``_INCLUDE_PATHS_DESCRIPTION``."""
    exclude_paths: list[str] = Field(default_factory=list, description=_EXCLUDE_PATHS_DESCRIPTION)
    """The paths to leave out; its schema description is ``_EXCLUDE_PATHS_DESCRIPTION``."""
    tag_rules: list[TagRuleIn] = Field(
        default_factory=list, max_length=MAX_TAG_RULES, description=_TAG_RULES_DESCRIPTION
    )
    """Tags for articles by path; its schema description is ``_TAG_RULES_DESCRIPTION``."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """The library's credential; its schema description is ``_CREDENTIAL_DESCRIPTION``."""
    chunking: ChunkingIn | None = Field(default=None)
    """How articles are cut into chunks; stored before the import is queued. Null: the
    defaults.
    """
    context7_paths: bool | None = Field(default=None)
    """Without paths, take those of the repository's root `context7.json` (null or true); false:
    no paths mean every `.md`/`.mdx`/`.rst`/`.adoc`/`.asciidoc`/`.sgml` file.
    """


class _PinnedImport(Dto):
    """A ref pinned to its commit and the import queued for it."""

    library_id: str
    """The library ID, `/owner/repo`."""
    ref: str
    """The tag or branch name, or the full SHA of a commit."""
    ref_kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The full SHA of the commit the ref was pinned to: what the import takes."""
    job_id: str
    """The queued import (`/jobs/{id}`)."""

    @classmethod
    def of(cls, library_id: str, resolved: ResolvedRef, job: JobSummary) -> Self:
        """Combine the pieces of a queued import.

        Args:
            library_id: The library ID.
            resolved: The ref and its commit.
            job: The queued import.

        Returns:
            The pinned import.
        """
        return cls(
            library_id=library_id,
            ref=resolved.name,
            ref_kind=resolved.kind,
            commit_sha=resolved.commit_sha,
            job_id=job.id,
        )


class AddedLibrary(_PinnedImport):
    """The new library, the commit its ref was pinned to, and the queued import."""

    include_paths: list[str] = Field(default_factory=list)
    """The library's paths: the ones sent, else those of `context7.json`."""
    exclude_paths: list[str] = Field(default_factory=list)
    """The library's exclusions: the ones sent, else those of `context7.json`."""
    context7: Context7Out | None = Field(default=None, description=_CONTEXT7)
    """The repository's `context7.json`; its schema description is ``_CONTEXT7``."""
    context7_warning: str | None = Field(default=None, description=_CONTEXT7_WARNING)
    """Why `context7.json` is ignored; its schema description is ``_CONTEXT7_WARNING``."""


class AddVersionBody(Dto):
    """The request body of adding a version; the library is in the path."""

    ref: str = Field(min_length=1, max_length=255)
    """A tag, a branch or a full or short commit SHA."""
    credential: CredentialIn | None = Field(
        default=None,
        description=_CREDENTIAL_DESCRIPTION + " Replaces the library's stored credential; "
        "needed again when it answers `credentials_required`.",
    )
    """A credential for the version's import; its schema description is built from
    ``_CREDENTIAL_DESCRIPTION``.
    """


class AddVersionCommand(AddVersionBody):
    """Import another version of an existing library, with the library's own settings."""

    library: str = Field(min_length=1, max_length=200)
    """The canonical `/owner/repo`."""
    include_paths: list[str] | None = Field(default=None, min_length=1)
    """Replace include paths for a retry before the library has an imported version."""


class ReplaceCredentialBody(Dto):
    """The request body of replacing a library's credential; the library is in the path."""

    credential: CredentialIn = Field(description=_CREDENTIAL_DESCRIPTION)
    """The new credential; its schema description is ``_CREDENTIAL_DESCRIPTION``."""


class ReplaceCredentialCommand(ReplaceCredentialBody):
    """Read an existing library's repository with another credential from now on."""

    library: str = Field(min_length=1, max_length=200)
    """The canonical `/owner/repo`."""


class AddedVersion(_PinnedImport):
    """The existing library, the commit the new version's ref was pinned to, and its import."""


class ReimportVersionBody(Dto):
    """The request body of re-importing a version; the library is in the path."""

    ref: str = Field(min_length=1, max_length=255)
    """The tag version to re-import, e.g. `v1.4.0`."""


class ReimportVersionCommand(ReimportVersionBody):
    """Re-import a tag version that moved upstream, at the commit the tag names now."""

    library: str = Field(min_length=1, max_length=200)
    """The canonical `/owner/repo`."""


class ReimportedVersion(Dto):
    """The tag version whose re-import is queued, and the commits it moves between."""

    library_id: str
    """The library ID, `/owner/repo`."""
    ref: str
    """The tag."""
    ref_kind: RefKind
    """Always `tag`: only a tag version is re-imported."""
    previous_commit_sha: str
    """The commit the version served until now."""
    commit_sha: str
    """The commit the tag names now, which the import takes."""
    job_id: str
    """The queued import (`/jobs/{id}`)."""
