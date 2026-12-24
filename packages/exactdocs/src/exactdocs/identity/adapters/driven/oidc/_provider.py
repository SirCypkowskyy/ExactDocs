"""``OidcProvider``: the sign-in flow of one OpenID Connect issuer."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode, urlsplit

from authlib.oauth2.rfc7636 import create_s256_code_challenge

from exactdocs.identity.adapters.driven.oauth2 import claim_strings
from exactdocs.identity.adapters.driven.oidc._answers import claim, error_code, text
from exactdocs.identity.adapters.driven.oidc._discovery import Discovery
from exactdocs.identity.adapters.driven.oidc._id_tokens import IdTokenChecks
from exactdocs.identity.constants._providers import _BAD_REQUEST, _SUCCESS, _UNAUTHORIZED
from exactdocs.identity.errors import (
    ExternalSignInFailedError,
    ProviderAccessRevokedError,
    ProviderUnavailableError,
)
from exactdocs.identity.models import ExternalClaims, ExternalGrant

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class OidcClaimNames:
    """Where the person's username, email and groups are among the claims (dotted paths)."""

    username: str = "preferred_username"
    """The username claim (ADFS: ``upn`` or ``unique_name``)."""
    email: str = "email"
    """The email claim; its local part names an account when there is no username."""
    groups: str = "groups"
    """The groups claim, a dotted path (Keycloak: ``realm_access.roles``; ADFS: ``group``)."""
    roles: str | None = None
    """The role claim, a dotted path (Entra ID: ``roles``; Keycloak:
    ``resource_access.<client>.roles``); ``None`` reads none."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- per-process caches
class OidcProvider(IdTokenChecks):
    """Implements ``ports.driven.SignInProvider`` for one OpenID Connect issuer."""

    redirect_uri: str
    """``<public URL>/api/v1/auth/<name>/callback``, as registered at the issuer."""
    scopes: tuple[str, ...]
    """The scopes asked for (``openid`` always among them)."""
    claims: OidcClaimNames = field(default_factory=OidcClaimNames)
    """Where the username, email and groups are."""
    authorization_params: Mapping[str, str] = field(default_factory=dict)
    """Added to the authorization URL (Google: ``access_type=offline``, for a refresh token)."""

    async def authorization_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        """Return the issuer's authorization URL for a code flow with PKCE S256.

        Args:
            state: Comes back unchanged with the code.
            nonce: Must come back in the ID token.
            code_verifier: The attempt's PKCE verifier (only its S256 challenge is sent).

        Returns:
            The URL, with ``response_mode=query`` so the callback is a top-level GET.
        """
        discovery = await self._discover()
        params = {
            "response_type": "code",
            "response_mode": "query",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(self.scopes),
            "state": state,
            "nonce": nonce,
            "code_challenge": create_s256_code_challenge(code_verifier),
            "code_challenge_method": "S256",
        }
        params = {**self.authorization_params, **params}  # never in place of the flow's own
        separator = "&" if urlsplit(discovery.authorization_endpoint).query else "?"
        return f"{discovery.authorization_endpoint}{separator}{urlencode(params)}"

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalGrant:
        """Trade the code for tokens, validate the ID token and read the claims.

        Args:
            code: The authorization code.
            code_verifier: The attempt's PKCE verifier.
            nonce: The attempt's nonce.

        Returns:
            The validated claims and the refresh token, if the issuer sent one.

        Raises:
            ExternalSignInFailedError: The issuer refused the code, or sent no ID token.
        """
        discovery = await self._discover()
        status, body = await self._token_request(
            discovery,
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
                "code_verifier": code_verifier,
            },
        )
        if status in {_BAD_REQUEST, _UNAUTHORIZED}:
            logger.info(
                "OIDC %s refused the authorization code (%s)", self.issuer, error_code(body)
            )
            raise ExternalSignInFailedError
        id_token = body.get("id_token")
        if not isinstance(id_token, str):
            logger.info("OIDC %s sent no ID token", self.issuer)
            raise ExternalSignInFailedError
        claims = await self._validate(id_token, discovery, nonce=nonce)
        claims = await self._with_userinfo(claims, discovery, body.get("access_token"))
        return ExternalGrant(
            claims=self._external(claims), refresh_token=text(body, "refresh_token")
        )

    async def verify_id_token(self, id_token: str) -> ExternalClaims:
        """Validate an ID token of this issuer (no nonce) and read its claims.

        Args:
            id_token: The ID token.

        Returns:
            The validated claims: subject, username, email and groups (from the token only).
        """
        return self._external(await self._validate(id_token, await self._discover(), nonce=None))

    async def refresh(self, refresh_token: str, *, subject: str) -> ExternalGrant:
        """Refresh the tokens and read the person's claims again.

        A new ID token, when the issuer sends one, is validated like the first (without the
        nonce); the claims it lacks (often the groups) come from userinfo.

        Args:
            refresh_token: The stored refresh token.
            subject: Whom it belongs to.

        Returns:
            The current claims, and the refresh token to keep (a rotated one, or the same).

        Raises:
            ProviderAccessRevokedError: The issuer refused the refresh token (``invalid_grant``).
            ProviderUnavailableError: The issuer refused the client, or offers no way to read
                the claims again.
            ExternalSignInFailedError: The new claims belong to someone else.
        """
        discovery = await self._discover()
        status, body = await self._token_request(
            discovery, {"grant_type": "refresh_token", "refresh_token": refresh_token}
        )
        if status in {_BAD_REQUEST, _UNAUTHORIZED}:
            error = error_code(body)
            logger.info("OIDC %s refused a refresh token (%s)", self.issuer, error)
            if error == "invalid_grant":
                raise ProviderAccessRevokedError
            raise ProviderUnavailableError  # the client's own setup: not the person's fault
        claims: dict[str, Any] = {}
        if isinstance(id_token := body.get("id_token"), str):
            claims = await self._validate(id_token, discovery, nonce=None)
        elif discovery.userinfo_endpoint is None or self._multi_tenant:
            # Userinfo names no tenant: a multi-tenant issuer's claims need the ID token.
            logger.warning("OIDC %s sent no ID token on refresh to read again", self.issuer)
            raise ProviderUnavailableError
        claims = await self._with_userinfo(
            claims or {"sub": subject}, discovery, body.get("access_token"), force=not claims
        )
        if claims.get("sub") != subject:
            logger.warning("OIDC %s refreshed the claims of another subject", self.issuer)
            raise ExternalSignInFailedError
        return ExternalGrant(
            claims=self._external(claims),
            refresh_token=text(body, "refresh_token") or refresh_token,
        )

    def _external(self, claims: Mapping[str, Any]) -> ExternalClaims:
        """Map validated claims to the domain's terms.

        Args:
            claims: The validated claims.

        Returns:
            The issuer, subject, username, email and groups.
        """
        username = claim(claims, self.claims.username)
        email = claim(claims, self.claims.email)
        return ExternalClaims(
            issuer=str(claims["iss"]) if self._multi_tenant else self.issuer,
            subject=str(claims["sub"]),
            username=username if isinstance(username, str) and username.strip() else None,
            email=email if isinstance(email, str) and email.strip() else None,
            groups=claim_strings(claim(claims, self.claims.groups)),
            roles=frozenset()
            if self.claims.roles is None
            else claim_strings(claim(claims, self.claims.roles)),
        )

    async def _with_userinfo(
        self,
        claims: dict[str, Any],
        discovery: Discovery,
        access_token: object,
        *,
        force: bool = False,
    ) -> dict[str, Any]:
        """Fill in the claims the ID token lacks from the userinfo endpoint.

        Asked only when the groups or the username are missing (or ``force``), when the issuer
        has the endpoint and sent an access token. Userinfo's ``sub`` must be the ID token's
        (OIDC Core 5.3.2); the ID token's own claims win.

        Args:
            claims: The ID token's validated claims.
            discovery: The issuer's discovery document.
            access_token: The access token from the token response.
            force: Ask even when nothing seems missing (a refresh without an ID token).

        Returns:
            The claims, completed.

        Raises:
            ExternalSignInFailedError: Userinfo describes another subject.
            ProviderUnavailableError: Userinfo was needed and could not be read.
        """
        missing = force or any(
            claim(claims, path) is None
            for path in (self.claims.groups, self.claims.username, self.claims.roles)
            if path is not None
        )
        if not missing or discovery.userinfo_endpoint is None:
            return claims
        if not isinstance(access_token, str):
            if force:
                raise ProviderUnavailableError
            return claims
        status, info = await self._request(
            "GET",
            discovery.userinfo_endpoint,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        if status not in _SUCCESS:
            logger.warning("OIDC %s userinfo answered %s", self.issuer, status)
            raise ProviderUnavailableError
        if info.get("sub") != claims.get("sub"):
            logger.warning("OIDC %s userinfo describes another subject", self.issuer)
            raise ExternalSignInFailedError
        return {**info, **claims}
