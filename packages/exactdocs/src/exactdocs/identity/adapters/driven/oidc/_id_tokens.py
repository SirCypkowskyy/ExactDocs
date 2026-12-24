"""``IdTokenChecks``: every check an ID token passes before its claims are believed."""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from joserfc import jwt
from joserfc.errors import InvalidKeyIdError, JoseError

from exactdocs.identity.adapters.driven.oidc._discovery import Discovery
from exactdocs.identity.adapters.driven.oidc._keys import verify
from exactdocs.identity.adapters.driven.oidc._metadata import IssuerMetadata
from exactdocs.identity.constants import (
    ID_TOKEN_LEEWAY,
    NUMERIC_DATE_CLAIMS,
    TENANT_ID_PATTERN,
    TENANT_PLACEHOLDER,
)
from exactdocs.identity.errors import ExternalSignInFailedError

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- per-process caches
class IdTokenChecks(IssuerMetadata):
    """The checks of one issuer's ID tokens."""

    async def _validate(
        self, token: str, discovery: Discovery, *, nonce: str | None
    ) -> dict[str, Any]:
        """Check the ID token's signature and claims (see the package docstring).

        Args:
            token: The compact JWT.
            discovery: The issuer's discovery document.
            nonce: The attempt's nonce; ``None`` on a refresh, where none is expected.

        Returns:
            The token's claims.

        Raises:
            ExternalSignInFailedError: Any check fails.
        """
        claims = await self._decode(token, sorted(discovery.algorithms))
        for name in NUMERIC_DATE_CLAIMS:
            # An integer only: joserfc 1.7.7 takes ``true`` as 1 and an ``exp`` of ``1e999``
            # (infinite) as a token that never expires; NaN compares false with everything.
            if name in claims and type(claims[name]) is not int:
                logger.info("OIDC %s: ID token refused (%s is not an integer)", self.issuer, name)
                raise ExternalSignInFailedError
        options: dict[str, Any] = {
            "iss": {"essential": True, "value": self._expected_issuer(claims)},
            "sub": {"essential": True},
            "aud": {"essential": True, "value": self.client_id},
            "exp": {"essential": True},
            "iat": {"essential": True},
        }
        if nonce is not None:
            options["nonce"] = {"essential": True, "value": nonce}
        registry = jwt.JWTClaimsRegistry(
            now=lambda: int(self.clock.now().timestamp()),
            leeway=int(ID_TOKEN_LEEWAY.total_seconds()),
            **options,
        )
        try:
            registry.validate(claims)
        except JoseError as error:
            # The error names the failed check, never the token's content.
            logger.info("OIDC %s: ID token refused (%s)", self.issuer, type(error).__name__)
            raise ExternalSignInFailedError from None
        audiences = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
        azp = claims.get("azp")
        if (len(audiences) > 1 or azp is not None) and azp != self.client_id:
            logger.info("OIDC %s: ID token refused (azp is not this client)", self.issuer)
            raise ExternalSignInFailedError
        return claims

    @property
    def _multi_tenant(self) -> bool:
        """Whether the issuer stands for every tenant (it holds ``{tenantid}``).

        Returns:
            ``True`` for a multi-tenant issuer.
        """
        return TENANT_PLACEHOLDER in self.issuer

    def _expected_issuer(self, claims: Mapping[str, Any]) -> str:
        """Return the ``iss`` a token must have: the issuer, its tenant put in when multi-tenant.

        Args:
            claims: The token's claims (its ``tid``).

        Returns:
            The issuer to compare ``iss`` with.

        Raises:
            ExternalSignInFailedError: A multi-tenant issuer's token has no GUID ``tid``.
        """
        if not self._multi_tenant:
            return self.issuer
        tenant = claims.get("tid")
        if not isinstance(tenant, str) or not re.fullmatch(TENANT_ID_PATTERN, tenant):
            logger.info("OIDC %s: ID token refused (no tenant ID)", self.issuer)
            raise ExternalSignInFailedError
        return self.issuer.replace(TENANT_PLACEHOLDER, tenant)

    async def _decode(self, token: str, algorithms: list[str]) -> dict[str, Any]:
        """Check the ID token's signature against the issuer's keys and return its claims.

        A token naming a key the cached JWKS does not hold fetches the JWKS again once (the
        issuer may have rotated its keys), within ``JWKS_REFETCH_INTERVAL``. A token naming no
        key is tried against each key that fits its algorithm (``verify``); when none verifies
        it, the JWKS is fetched again the same way.

        Args:
            token: The compact JWT.
            algorithms: The algorithms accepted (asymmetric, advertised by the issuer).

        Returns:
            The claims, not checked yet.

        Raises:
            ExternalSignInFailedError: The token is malformed, signed with another algorithm,
                by an unknown key, or not by the key it names.
        """
        keys = await self._keyset(refetch=False)
        try:
            try:
                decoded = verify(token, keys, algorithms)
            except InvalidKeyIdError:
                keys = await self._keyset(refetch=True)
                decoded = verify(token, keys, algorithms)
        except (JoseError, ValueError, TypeError) as error:
            logger.info("OIDC %s: ID token refused (%s)", self.issuer, type(error).__name__)
            raise ExternalSignInFailedError from None
        # JSON that is not an object is no claims set (``dict`` would even turn a list of pairs
        # into one); joserfc 1.7.7 does not refuse it.
        claims: object = decoded.claims
        if not isinstance(claims, dict):
            logger.info("OIDC %s: ID token refused (the payload is not an object)", self.issuer)
            raise ExternalSignInFailedError
        return claims
