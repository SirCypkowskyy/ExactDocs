"""``IssuerMetadata``: the cached discovery document and signing keys."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime

from joserfc.jwk import KeySet

from exactdocs.identity.adapters.driven.oidc._discovery import Discovery
from exactdocs.identity.adapters.driven.oidc._http import IssuerHttp
from exactdocs.identity.adapters.driven.oidc._keys import signing_keys
from exactdocs.identity.adapters.driven.oidc._urls import secure_url
from exactdocs.identity.constants import ASYMMETRIC_ALGORITHMS, DISCOVERY_TTL, JWKS_REFETCH_INTERVAL
from exactdocs.identity.constants._providers import _SUCCESS
from exactdocs.identity.errors import ProviderUnavailableError
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- per-process caches
class IssuerMetadata(IssuerHttp):
    """One issuer's discovery document and JWKS, fetched when needed and cached."""

    clock: Clock
    """The current time: cache ages and the ID token's times."""
    discovery_url: str | None = None
    """Where the discovery document is; default ``<issuer>/.well-known/openid-configuration``
    (a multi-tenant issuer has none of its own: Microsoft's ``common`` names it)."""
    _discovery: Discovery | None = field(default=None, init=False, repr=False)
    """The cached discovery document."""
    _keys: KeySet | None = field(default=None, init=False, repr=False)
    """The cached JWKS."""
    _keys_fetched_at: datetime | None = field(default=None, init=False, repr=False)
    """When the JWKS was last fetched."""
    _fetching: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    """One fetch of the discovery document or the JWKS at a time."""

    async def _keyset(self, *, refetch: bool) -> KeySet:
        """Return the issuer's keys, fetching them first when there are none yet.

        ``refetch`` (a token named an unknown key) fetches them again, unless they were fetched
        within ``JWKS_REFETCH_INTERVAL``; then the cached keys are returned and the token fails.

        Args:
            refetch: Fetch again (key rotation), within the rate limit.

        Returns:
            The keys.

        Raises:
            ProviderUnavailableError: The JWKS cannot be fetched.
        """
        async with self._fetching:
            now = self.clock.now()
            recent = (
                self._keys_fetched_at is not None
                and now - self._keys_fetched_at < JWKS_REFETCH_INTERVAL
            )
            if self._keys is not None and (not refetch or recent):
                return self._keys
            discovery = await self._discover(locked=True)
            status, body = await self._request("GET", discovery.jwks_uri)
            self._keys_fetched_at = now  # a failed fetch counts too: no storm on a broken issuer
            if status not in _SUCCESS:
                logger.warning("OIDC %s: JWKS answered %s", self.issuer, status)
                raise ProviderUnavailableError
            self._keys = signing_keys(body, self.issuer)
            return self._keys

    async def _discover(self, *, locked: bool = False) -> Discovery:
        """Return the issuer's discovery document, fetched at most once per ``DISCOVERY_TTL``.

        Args:
            locked: The caller holds ``_fetching`` already.

        Returns:
            The parts of the document this adapter uses.
        """
        cached = self._discovery
        if cached is not None and self.clock.now() - cached.fetched_at < DISCOVERY_TTL:
            return cached
        if locked:
            return await self._fetch_discovery()
        async with self._fetching:
            cached = self._discovery
            if cached is not None and self.clock.now() - cached.fetched_at < DISCOVERY_TTL:
                return cached
            return await self._fetch_discovery()

    async def _fetch_discovery(self) -> Discovery:
        """Fetch and check the discovery document (the caller holds ``_fetching``).

        Returns:
            The parts of the document this adapter uses.

        Raises:
            ProviderUnavailableError: The document cannot be read, names another issuer, lacks
                an endpoint, points to an endpoint that is not HTTPS, or advertises no
                asymmetric ID token algorithm.
        """
        url = self.discovery_url or f"{self.issuer.rstrip('/')}/.well-known/openid-configuration"
        status, body = await self._request("GET", url)
        if status not in _SUCCESS:
            logger.warning("OIDC %s: discovery answered %s", self.issuer, status)
            raise ProviderUnavailableError
        if body.get("issuer") != self.issuer:
            logger.warning("OIDC %s: discovery names another issuer", self.issuer)
            raise ProviderUnavailableError
        endpoints = {
            name: body.get(name)
            for name in ("authorization_endpoint", "token_endpoint", "jwks_uri")
        }
        userinfo = body.get("userinfo_endpoint")
        urls = [*endpoints.values(), *([userinfo] if userinfo is not None else [])]
        if not all(isinstance(u, str) and secure_url(u) for u in urls):
            logger.warning("OIDC %s: discovery lacks an endpoint, or one is not HTTPS", self.issuer)
            raise ProviderUnavailableError
        advertised = body.get("id_token_signing_alg_values_supported") or ["RS256"]
        algorithms = ASYMMETRIC_ALGORITHMS.intersection(a for a in advertised if isinstance(a, str))
        if not algorithms:
            logger.warning("OIDC %s: no asymmetric ID token algorithm advertised", self.issuer)
            raise ProviderUnavailableError
        methods = body.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
        self._discovery = Discovery(
            authorization_endpoint=str(endpoints["authorization_endpoint"]),
            token_endpoint=str(endpoints["token_endpoint"]),
            jwks_uri=str(endpoints["jwks_uri"]),
            userinfo_endpoint=userinfo,
            algorithms=frozenset(algorithms),
            basic_auth="client_secret_basic" in methods,
            fetched_at=self.clock.now(),
        )
        return self._discovery
