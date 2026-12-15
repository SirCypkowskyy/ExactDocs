"""The instance's secret key and the purposes of the keys derived from it.

Also the server's settings file, which may not hold secrets.
"""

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
SETTINGS_FILE_VARIABLE: Final[str] = "EXACTDOCS_CONFIG_FILE"
"""Names the server's optional TOML configuration file; the environment wins over it. The CLI
client's credentials file is another one (``CONFIG_FILE_VARIABLE``).
"""
SECRETS_REFUSED_IN_FILE: Final[frozenset[str]] = frozenset(
    {"secret_key", "secret_key_previous", "metrics_token"}
)
"""Top-level settings the configuration file may not hold: secrets come from the environment."""
