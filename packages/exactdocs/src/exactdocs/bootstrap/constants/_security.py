"""Who may reach the server, and the secret key that seals what it stores.

Allowed hosts, sign-in provider presets, MCP OAuth, the instance's secret key, the purposes of
the keys derived from it, and the settings file, which may not hold secrets.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

KEY_FILE: Final[str] = "secret.key"
"""File in the data directory that holds the generated secret key."""
MIN_SECRET_KEY_LENGTH: Final[int] = 32
"""Shortest ``EXACTDOCS_SECRET_KEY`` accepted, in characters."""
CREDENTIALS_KEY_PURPOSE: Final[bytes] = b"exactdocs credentials v1"
"""HKDF context (``purpose``) of the key that seals ingestion's repository credentials.

Each use of the secret box has its own context, so its key serves nothing else; never change this
one: every stored credential is sealed with the key derived from it.
"""
AI_KEYS_PURPOSE: Final[bytes] = b"exactdocs ai provider keys v1"
"""HKDF context (``purpose``) of the key that seals the AI provider keys stored over the REST API.

Its own context: a provider key never opens with the credentials' key, nor the reverse. Never
change it: every stored provider key is sealed with the key derived from it.
"""
SIGN_IN_TOKENS_PURPOSE: Final[bytes] = b"exactdocs sign-in tokens v1"
"""HKDF context (``purpose``) of the key that seals the refresh tokens of external identities.

Its own context: a refresh token never opens with another use's key, nor the reverse. Never change
it: every stored refresh token is sealed with the key derived from it (changing it ends the access
of every external account at its next revalidation, until it signs in again).
"""
SIGN_IN_STOP_SECONDS: Final[float] = 5.0
"""How long stopping the server waits for a revalidation pass to stop once cancelled."""
WEBHOOK_SECRETS_PURPOSE: Final[bytes] = b"exactdocs webhook secrets v1"
"""HKDF context (``purpose``) of the key that seals the libraries' push webhook secrets.

Its own context: a webhook secret never opens with the credentials' key, nor the reverse. Never
change it: every stored webhook secret is sealed with the key derived from it.
"""
AGENT_CACHE_PURPOSE: Final[bytes] = b"exactdocs agentic cache v1"
"""HKDF context of the key of the HMACs that hash the questions in the agentic answer cache.

Its own context, as HyDE's: changing it (or the secret key) only makes every cached answer a miss.
"""
HYDE_CACHE_PURPOSE: Final[bytes] = b"exactdocs hyde cache v1"
"""HKDF context (``purpose``) of the key of the HMAC that hashes the queries in HyDE's cache.

Its own context: the hashes cannot be checked against a list of likely queries without the
instance's secret key. Changing it (or the secret key) only makes every cached answer a miss.
"""
_OWNER_ONLY: Final[int] = 0o600
"""File mode of the secret key file: readable by its owner only."""
LOCAL_HOSTS: Final[tuple[str, ...]] = ("localhost", "127.0.0.1", "::1")
"""Hosts every instance accepts; anything else must be listed in EXACTDOCS_ALLOWED_HOSTS."""
SIGN_IN_PRESETS: Final[Mapping[str, Mapping[str, object]]] = MappingProxyType(
    {
        "discord": MappingProxyType(
            {
                "display_name": "Discord",
                "issuer": "https://discord.com",
                "authorization_url": "https://discord.com/oauth2/authorize",
                "token_url": "https://discord.com/api/oauth2/token",
                "userinfo_url": "https://discord.com/api/users/@me",
                "subject_claim": "id",
                "username_claim": "username",
                "scopes": ("identify", "email"),
            }
        ),
        "google": MappingProxyType(
            {
                "display_name": "Google",
                "issuer": "https://accounts.google.com",
                "scopes": ("openid", "email", "profile"),
            }
        ),
        "microsoft": MappingProxyType({"display_name": "Microsoft"}),
    }
)
"""What the provider presets (``kind = "discord"``, ``"google"``, ``"microsoft"``) set: an
operator gives only the client ID and secret (and Microsoft's ``tenant``). Discord is OAuth2
(its user ID is the subject); Google and Microsoft are OpenID Connect."""
PRESET_FIXED_FIELDS: Final[frozenset[str]] = frozenset(
    {"issuer", "authorization_url", "token_url", "userinfo_url", "base_url", "api_url"}
)
"""Fields a preset sets itself: a provider of a preset kind that sets one is refused."""
MICROSOFT_LOGIN: Final[str] = "https://login.microsoftonline.com"
"""Microsoft Entra ID's sign-in host: tenants' issuers are ``<this>/<tenant ID>/v2.0``."""
MICROSOFT_MULTI_TENANTS: Final[frozenset[str]] = frozenset({"common", "organizations"})
"""Microsoft tenants that stand for many directories: tokens come from each person's own one,
whose ID (``tid``) is in the issuer."""
MICROSOFT_CONSUMERS: Final[str] = "consumers"
"""Microsoft's tenant of personal accounts (Outlook.com, Xbox)."""
MICROSOFT_CONSUMERS_TENANT_ID: Final[str] = "9188040d-6c67-4c5b-b112-36a304b66dad"
"""The directory ID of Microsoft's personal accounts: the ``consumers`` issuer names it."""
GOOGLE_AUTHORIZATION_PARAMS: Final[Mapping[str, str]] = MappingProxyType({"access_type": "offline"})
"""Google sends a refresh token only when asked this way (OIDC's ``offline_access`` scope is
refused there), and only at the person's first consent."""
SETTINGS_FILE_VARIABLE: Final[str] = "EXACTDOCS_CONFIG_FILE"
"""Names the server's optional TOML configuration file; the environment wins over it. The CLI
client's credentials file is another one (``CONFIG_FILE_VARIABLE``).
"""
SECRETS_REFUSED_IN_FILE: Final[frozenset[str]] = frozenset(
    {"secret_key", "secret_key_previous", "metrics_token"}
)
"""Top-level settings the configuration file may not hold: secrets come from the environment."""
MCP_OAUTH_SUBDIR: Final[str] = "mcp-oauth"
"""Under the data directory: the MCP OAuth proxy's encrypted registrations and tokens."""
