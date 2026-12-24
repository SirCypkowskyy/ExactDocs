"""OpenID Connect sign-in provider: discovery, authorization code with PKCE, ID token checks.

Implements ``ports.driven.SignInProvider`` for one configured issuer (ADFS 2016+ included). HTTP
goes through the ``httpx2`` client bootstrap hands in (never Authlib's own client, which needs
``httpx``); Authlib makes the PKCE challenge and joserfc checks the ID token against the
issuer's JWKS. Nothing here logs or raises with a token, a code or the client secret.

What an ID token must satisfy before its claims are believed:

- signed by a key of the issuer's JWKS, with an asymmetric algorithm the issuer advertises
  (``none`` and ``HS*`` never pass, whatever the token's header says);
- ``iss`` equal to the configured issuer (discovery's ``issuer`` must equal it too). A
  multi-tenant issuer (Microsoft's ``common`` and ``organizations``) holds ``{tenantid}``, which
  stands for the token's own ``tid`` (a GUID): ``iss`` must equal the issuer with it put in, and
  that tenant's issuer is the identity's (each tenant's people are told apart);
- ``aud`` holding the client ID, and ``azp`` equal to it when present or when ``aud`` names
  several audiences;
- ``exp`` not passed, ``iat`` not in the future and ``nbf`` reached, with ``ID_TOKEN_LEEWAY``,
  each an integer (no boolean, fraction, ``NaN`` or infinity), in a payload that is an object;
- ``nonce`` equal to the attempt's (at sign-in), and ``sub`` present.

The discovery document is cached per process for ``DISCOVERY_TTL``; the JWKS is fetched on the
first sign-in and again when a token names a key it does not hold (rotation), at most once per
``JWKS_REFETCH_INTERVAL``. A token naming no key (no ``kid``) is checked with each key of the
JWKS that fits its algorithm.
"""

from exactdocs.identity.adapters.driven.oidc._provider import OidcClaimNames, OidcProvider
from exactdocs.identity.adapters.driven.oidc._urls import secure_url

__all__ = ["OidcClaimNames", "OidcProvider", "secure_url"]
