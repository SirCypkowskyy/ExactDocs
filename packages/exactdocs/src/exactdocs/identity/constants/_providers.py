"""Constants of the sign-in providers: OpenID Connect, OAuth, GitHub and Cloudflare Access."""

from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Final

ID_TOKEN_LEEWAY: Final[timedelta] = timedelta(seconds=60)
"""Clock skew allowed on an ID token's ``exp``, ``iat`` and ``nbf``."""
DISCOVERY_TTL: Final[timedelta] = timedelta(hours=1)
"""How long one process keeps an issuer's discovery document before it fetches it again."""
JWKS_REFETCH_INTERVAL: Final[timedelta] = timedelta(minutes=1)
"""An ID token signed by a key the cached JWKS does not hold fetches the JWKS again (key rotation),
at most this often: a flood of tokens with made-up ``kid`` values cannot flood the issuer."""
ASYMMETRIC_ALGORITHMS: Final[frozenset[str]] = frozenset(
    {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"}
)
"""The ID token signatures accepted, when the issuer advertises them: never ``none``, never an
``HS*`` MAC (whose key would be the client secret, or worse, the issuer's public key)."""
SIGNING_KEY_TYPES: Final[Mapping[str, str]] = MappingProxyType(
    {"RS": "RSA", "PS": "RSA", "ES": "EC", "Ed": "OKP"}
)
"""The JWK key type each family of ``ASYMMETRIC_ALGORITHMS`` signs with, by the algorithm name's
first two letters (a token without a ``kid`` is tried with the keys of that type)."""
NUMERIC_DATE_CLAIMS: Final[tuple[str, ...]] = ("exp", "iat", "nbf")
"""The ID token's times: when present, each must be an integer (JSON booleans, fractions,
``NaN`` and infinities are refused)."""
TENANT_PLACEHOLDER: Final[str] = "{tenantid}"
"""Stands for the token's own ``tid`` in a multi-tenant issuer (Microsoft's ``common`` and
``organizations`` discovery name ``https://login.microsoftonline.com/{tenantid}/v2.0``)."""
TENANT_ID_PATTERN: Final[str] = (
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
"""What a token's ``tid`` must look like before it is put in a multi-tenant issuer: a GUID."""
OIDC_TIMEOUT: Final[float] = 10.0
"""Seconds one call to an identity provider may take (discovery, JWKS, token, userinfo)."""
MAX_PROVIDER_RESPONSE_BYTES: Final[int] = 1 * 2**20
"""An identity provider's answer above this size is refused unread to the end (checked while it
streams in, decoded)."""
_BAD_REQUEST: Final[int] = 400
"""The token endpoint's status for a refused grant (RFC 6749 section 5.2)."""
_UNAUTHORIZED: Final[int] = 401
"""The token endpoint's status for a refused client."""
_SUCCESS: Final[range] = range(200, 300)
"""Statuses of a usable answer."""


ACCESS_ALGORITHMS: Final[tuple[str, ...]] = ("RS256",)
"""Cloudflare Access signs its application tokens with RS256 only; nothing else is accepted."""
ACCESS_TOKEN_LEEWAY: Final[timedelta] = timedelta(seconds=60)
"""Clock skew allowed on an Access token's ``exp``, ``iat`` and ``nbf``."""
ACCESS_CERTS_REFETCH_INTERVAL: Final[timedelta] = timedelta(minutes=1)
"""A token signed by a key the cached certs do not hold fetches them again (Cloudflare rotates its
keys), at most this often: made-up ``kid`` values cannot flood the team domain."""
ACCESS_TIMEOUT: Final[float] = 10.0
"""Seconds one fetch of the team's certs may take."""
MAX_ACCESS_CERTS_BYTES: Final[int] = 256 * 2**10
"""The team's certs above this size are refused unread to the end."""
MAX_ACCESS_TOKEN_LENGTH: Final[int] = 16 * 2**10
"""An assertion longer than this is refused without being parsed."""

GITHUB_MAX_TEAM_PAGES: Final[int] = 100
"""Maximum GitHub team pages per check; reaching an unfinished bound fails closed."""

OAUTH_CLIENT_BASIC: Final[str] = "client_secret_basic"
"""OAuth client authentication using the HTTP Basic header."""

OAUTH_CLIENT_POST: Final[str] = "client_secret_post"
"""OAuth client authentication using token form fields (GitHub OAuth Apps)."""
