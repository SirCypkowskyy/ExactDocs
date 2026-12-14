"""Open instance secrets and derive purpose-specific cache keys."""

from exactdocs.bootstrap.access.secret_box import FernetSecretBox, derived_key, read_key_file
from exactdocs.bootstrap.constants import AGENT_CACHE_PURPOSE, HYDE_CACHE_PURPOSE, KEY_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import StartupError


def secret_box(settings: Settings, purpose: bytes) -> FernetSecretBox:
    """Build the secret box of one purpose from ``EXACTDOCS_SECRET_KEY`` or the key file.

    Args:
        settings: The runtime configuration.
        purpose: The HKDF context of this use.

    Returns:
        The box; the key file is generated when there is none.

    Raises:
        StartupError: The key or the key file is unusable.
    """
    try:
        if settings.secret_key:
            previous = settings.secret_key_previous
            return FernetSecretBox.from_secrets(
                settings.secret_key.get_secret_value(),
                *([previous.get_secret_value()] if previous else []),
                purpose=purpose,
            )
        return FernetSecretBox.from_file(settings.data_dir / KEY_FILE, purpose=purpose)
    except ValueError as error:  # fixed texts: they never repeat a key
        raise StartupError(str(error)) from None


def hyde_cache_key(settings: Settings, *, create: bool) -> bytes | None:
    """Derive the HMAC key of HyDE's cache from the instance's secret key (its own purpose).

    Args:
        settings: The runtime configuration.
        create: Generate the key file when there is none (never in a read-only process).

    Returns:
        The key, or ``None`` when there is no secret key and none may be created.
    """
    return _cache_key(settings, HYDE_CACHE_PURPOSE, create=create)


def agent_cache_key(settings: Settings, *, create: bool) -> bytes | None:
    """Derive the HMAC key of the agentic answer cache (its own purpose), if the cache is on.

    Args:
        settings: The runtime configuration.
        create: Generate the key file when there is none (never in a read-only process).

    Returns:
        The key, or ``None`` when the cache is off, or there is no secret key and none may be
        created.
    """
    if not settings.ai.agentic_cache.enabled:
        return None
    return _cache_key(settings, AGENT_CACHE_PURPOSE, create=create)


def _cache_key(settings: Settings, purpose: bytes, *, create: bool) -> bytes | None:
    """Derive a cache's HMAC key from the instance's secret key, for its own purpose.

    Args:
        settings: The runtime configuration.
        purpose: The HKDF context of the cache.
        create: Generate the key file when there is none (never in a read-only process).

    Returns:
        The key, or ``None`` when there is no secret key and none may be created.

    Raises:
        StartupError: The key or the key file is unusable.
    """
    try:
        if settings.secret_key:
            return derived_key(settings.secret_key.get_secret_value(), purpose)
        path = settings.data_dir / KEY_FILE
        if not create and not path.is_file():
            return None
        return derived_key(read_key_file(path), purpose)
    except ValueError as error:  # fixed texts: they never repeat a key
        raise StartupError(str(error)) from None


def existing_secret_box(settings: Settings, purpose: bytes) -> FernetSecretBox | None:
    """Build the secret box only when a key exists (read-only processes never create one).

    Args:
        settings: The runtime configuration.
        purpose: The HKDF context of this use.

    Returns:
        The box, or ``None`` without ``EXACTDOCS_SECRET_KEY`` and without a key file.
    """
    if settings.secret_key or (settings.data_dir / KEY_FILE).is_file():
        return secret_box(settings, purpose)
    return None
