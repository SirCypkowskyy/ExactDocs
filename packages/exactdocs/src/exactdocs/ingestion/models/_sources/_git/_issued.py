"""What a GitHub App reads a repository with: a short-lived token and where it is valid."""

from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.ingestion.models._sources._git._credentials import AccessToken
from exactdocs.ingestion.models._sources._git._urls import RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuedAccess:
    """A token GitHub issued for one repository; kept in memory only."""

    repository: RepositoryUrl
    """Where that repository is now, over https: it may have been renamed since it was added."""
    token: AccessToken = field(repr=False)
    """The token; never printed."""
    expires_at: datetime
    """When GitHub stops accepting it."""
    client_id: str
    """The app GitHub issued it to: only that one's GitHub is ever sent the token."""
    installation_id: int
    """The installation it is for."""
