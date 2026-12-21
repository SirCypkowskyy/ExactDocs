"""The secret a delivery is checked against when the library has none."""

import secrets

from exactdocs.ingestion.constants import WEBHOOK_SECRET_BYTES


def dummy_secret() -> str:
    """Make the key an unknown library's delivery is checked against, so it costs one HMAC.

    Returns:
        A random secret no library has.
    """
    return secrets.token_urlsafe(WEBHOOK_SECRET_BYTES)
