"""What ``build_identity`` returns: the identity domain with the resources the server owns."""

from dataclasses import dataclass

import httpx2

from exactdocs.bootstrap.bridges import IdentityAccessPolicy, IdentitySearchers
from exactdocs.identity import IdentityModule


@dataclass(frozen=True, slots=True, kw_only=True)
class WiredIdentity:
    """The identity domain, wired, with the HTTP client its identity providers use."""

    module: IdentityModule
    """The domain."""
    access: IdentityAccessPolicy
    """Library permissions shared by every domain."""
    searchers: IdentitySearchers
    """Who is searching, for retrieval's mode rules (#731)."""
    client: httpx2.AsyncClient | None
    """Calls the identity providers; ``None`` when none is configured."""
