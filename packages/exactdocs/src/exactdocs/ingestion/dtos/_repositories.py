"""A repository before it is imported: access, credentials, checks, refs and the preview."""

from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr

from exactdocs.ingestion.constants._dtos import (
    _CONTEXT7,
    _CONTEXT7_WARNING,
    _CREDENTIAL_DESCRIPTION,
    _EXCLUDE_PATHS_DESCRIPTION,
    _INCLUDE_PATHS_DESCRIPTION,
    _REF_DESCRIPTION,
    _URL_DESCRIPTION,
    PREVIEW_FILES_DESCRIPTION,
    REFS_TRUNCATED_DESCRIPTION,
)
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.kinds import CredentialKind
from exactdocs.ingestion.models import (
    AccessToken,
    Context7Config,
    DeployKey,
    RefKind,
    RepositoryHost,
)


class GetLibraryAccessQuery(Dto):
    """Ask whether a library needs a credential to be read from its repository."""

    library: str = Field(min_length=1)
    """The library ID, `/owner/repo`."""


class LibraryAccess(Dto):
    """Whether the library's repository is private: it is read with a credential."""

    private: bool
    """True when a token, a deploy key or the GitHub App reads the library's repository."""
    credential: CredentialKind | None
    """Which of them, never the secret itself; null when the library is not private, or when what
    is stored cannot be read any more (the server's secret key changed).
    """


class AccessTokenIn(Dto):
    """An HTTPS access token for a private repository. Write-only: no response repeats it."""

    kind: Literal["token"]
    """Always `token`."""
    token: SecretStr = Field(max_length=8192)
    """The token, on one line."""
    username: str | None = Field(default=None, max_length=100)
    """What the host expects next to the token; default `x-access-token` (GitHub, GitLab). Bitbucket
    repository tokens use `x-token-auth`.
    """

    def to_model(self) -> AccessToken:
        """Validate and convert to the domain value.

        Returns:
            The access token.
        """
        extra = {} if self.username is None else {"username": self.username}
        return AccessToken(token=self.token.get_secret_value(), **extra)


class DeployKeyIn(Dto):
    """An SSH deploy key (private part, no passphrase). Write-only: no response repeats it."""

    kind: Literal["ssh_key"]
    """Always `ssh_key`."""
    private_key: SecretStr = Field(max_length=32768)
    """The private key as its file holds it, BEGIN and END lines included."""

    def to_model(self) -> DeployKey:
        """Validate and convert to the domain value.

        Returns:
            The deploy key.
        """
        return DeployKey(private_key=self.private_key.get_secret_value())


class GitHubAppIn(Dto):
    """Read the repository with the instance's GitHub App. For instance admins only."""

    kind: Literal["github_app"]
    """Always `github_app`."""


CredentialIn = Annotated[AccessTokenIn | DeployKeyIn | GitHubAppIn, Field(discriminator="kind")]


class CheckRepositoryCommand(Dto):
    """Ask whether a git URL works, before anything is saved."""

    url: str = Field(min_length=1, max_length=2048, description=_URL_DESCRIPTION)
    """The repository URL; its schema description is ``_URL_DESCRIPTION``."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """A credential to try the URL with; its schema description is ``_CREDENTIAL_DESCRIPTION``."""


class CheckedRepository(Dto):
    """A reachable git repository and what a new library from it would look like."""

    host: RepositoryHost
    """The hosting service, for source links."""
    library_id: str
    """The proposed `/owner/repo` library ID."""
    default_branch: str | None
    """The branch `HEAD` points at; null for an empty repository."""
    host_key_fingerprint: str | None = Field(default=None)
    """For an SSH URL, the `SHA256:...` fingerprint of the server's host key (first seen now, or
    pinned): compare it with the host's published one.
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


class ListRepositoryRefsQuery(Dto):
    """Ask a repository for its tags and branches (a private one with a credential)."""

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=_URL_DESCRIPTION,
    )
    """The repository URL; its schema description is ``_URL_DESCRIPTION``."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """The credential of a private repository; it is used for this call only, never stored."""
    library: str | None = Field(default=None, min_length=1, max_length=200)
    """The library that comes from it, if there is one: with a GitHub App, the refs are those of the
    repository the library is read from, also when it was renamed and `url` is another one's now."""


class RefOut(Dto):
    """A tag or branch and the commit it points at."""

    name: str
    """The tag or branch name, without `refs/tags/` or `refs/heads/`."""
    commit_sha: str
    """The full SHA of the commit it points at; for an annotated tag, the tagged commit."""


class RepositoryRefs(Dto):
    """What a repository offers as a ref, for the picker: its branches and its tags, by name."""

    default_branch: str | None
    """The branch `HEAD` points at; null when the repository has none."""
    branches: list[RefOut]
    """The branches, sorted by name."""
    tags: list[RefOut]
    """The tags, sorted by name."""
    truncated: bool = Field(description=REFS_TRUNCATED_DESCRIPTION)
    """Whether a list was cut; its schema description is ``REFS_TRUNCATED_DESCRIPTION``."""


class PreviewRepositoryCommand(Dto):
    """Ask which files an import would take (a dry run: nothing is fetched beyond the tree)."""

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=_URL_DESCRIPTION,
    )
    """The repository URL; its schema description is ``_URL_DESCRIPTION``."""
    ref: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
        description=_REF_DESCRIPTION,
    )
    """The ref to preview; its schema description is ``_REF_DESCRIPTION``."""
    include_paths: list[str] = Field(
        default_factory=list,
        description=_INCLUDE_PATHS_DESCRIPTION,
    )
    """The paths to import; its schema description is ``_INCLUDE_PATHS_DESCRIPTION``."""
    exclude_paths: list[str] = Field(
        default_factory=list,
        description=_EXCLUDE_PATHS_DESCRIPTION,
    )
    """The paths to leave out; its schema description is ``_EXCLUDE_PATHS_DESCRIPTION``."""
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
