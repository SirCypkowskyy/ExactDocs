"""What a library is created from and imports from, how it is listed, who asks and may act."""

from dataclasses import dataclass, field
from enum import StrEnum

from exactdocs.ingestion.models._articles._tags import TagRule
from exactdocs.ingestion.models._sources._chunking import ChunkingConfig
from exactdocs.ingestion.models._sources._git._urls import ProposedId, RepositoryHost, RepositoryUrl
from exactdocs.ingestion.models._sources._selection import PathSelection


@dataclass(frozen=True, slots=True, kw_only=True)
class NewLibrary:
    """What a library is created from: its repository, default branch and doc selection."""

    library_id: ProposedId
    """The library ID."""
    title: str
    """The display title until an import finds a better one."""
    source_url: str
    """The repository URL, as git is given it."""
    host: RepositoryHost
    """The hosting service, for source links."""
    default_branch: str | None
    """The branch ``HEAD`` points at, if any."""
    selection: PathSelection
    """Which files are articles."""
    tag_rules: tuple[TagRule, ...] = ()
    """Tags given to articles by path."""
    chunking: ChunkingConfig | None = None
    """How articles are cut into chunks; ``None``: the defaults."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportSource:
    """Where a library's articles come from and which of them are taken."""

    url: RepositoryUrl
    """The library's repository."""
    selection: PathSelection
    """Which files are articles."""
    tag_rules: tuple[TagRule, ...] = ()
    """Tags given to articles by path."""
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    """How articles are cut into chunks."""
    title: str = ""
    """The library's title as stored (a sources file compares its declared title with it)."""
    description: str = ""
    """The library's description as stored."""


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownLibrary:
    """A library the instance has, as listed: its ID and where it comes from."""

    library_id: str
    """The canonical library ID."""
    source_url: str
    """The repository URL it was added with."""


class Access(StrEnum):
    """The library role a caller needs for an action; the values are the role names."""

    READ = "viewer"
    """Search and read."""
    CONTRIBUTE = "contributor"
    """Import content: add versions, sync, tag articles."""
    ADMINISTER = "admin"
    """Configure the library and remove versions."""
    OWN = "creator"
    """Remove the library."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Person:
    """The account of a person who asked for something, as it was when they asked.

    The name is kept with the ID, so a job still names who queued it after the account is gone.
    """

    id: str
    """The account's stable ID."""
    username: str
    """The account's user name, the name people see."""
    via: str | None = None
    """How the request came in when it was not the web UI or REST: ``mcp`` for an agent's
    ``add_docs`` (#613); ``None`` otherwise."""
