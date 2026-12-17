"""Sign-in: how long a stopping server waits for it, what Google is asked, MCP OAuth's folder."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

SIGN_IN_STOP_SECONDS: Final[float] = 5.0
"""How long stopping the server waits for a revalidation pass to stop once cancelled."""
GOOGLE_AUTHORIZATION_PARAMS: Final[Mapping[str, str]] = MappingProxyType({"access_type": "offline"})
"""Google sends a refresh token only when asked this way (OIDC's ``offline_access`` scope is
refused there), and only at the person's first consent."""
MCP_OAUTH_SUBDIR: Final[str] = "mcp-oauth"
"""Under the data directory: the MCP OAuth proxy's encrypted registrations and tokens."""
