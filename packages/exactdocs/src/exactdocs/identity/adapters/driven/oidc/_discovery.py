"""``Discovery``: what this adapter keeps of the discovery document."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Discovery:
    """The parts of the issuer's discovery document this adapter uses."""

    authorization_endpoint: str
    """Where the browser signs in."""
    token_endpoint: str
    """Where codes and refresh tokens are exchanged."""
    jwks_uri: str
    """The issuer's signing keys."""
    userinfo_endpoint: str | None
    """The claims of an access token's owner, if the issuer has the endpoint."""
    algorithms: frozenset[str]
    """The asymmetric ID token algorithms the issuer advertises (and this adapter accepts)."""
    basic_auth: bool
    """Whether the token endpoint takes ``client_secret_basic`` (else ``client_secret_post``)."""
    fetched_at: datetime
    """When the document was fetched."""
