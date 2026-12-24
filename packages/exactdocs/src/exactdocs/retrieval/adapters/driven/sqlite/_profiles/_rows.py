"""Reading a stored profile, or logging that it is no longer valid."""

import json
import logging
from typing import Any

from sqlalchemy import Row

from exactdocs.retrieval.constants._ai import STORED_PROFILE_FIELDS
from exactdocs.retrieval.errors import InvalidProviderError
from exactdocs.retrieval.models import (
    AnthropicPlatform,
    AzureAuth,
    KeySource,
    ProfileOrigin,
    ProviderKind,
    ProviderProfile,
)

logger = logging.getLogger(__name__)


def stored_profile(row: Row[Any]) -> ProviderProfile | None:
    """Rebuild a stored profile.

    Args:
        row: Its row.

    Returns:
        The profile, or ``None`` (logged) when it no longer validates.
    """
    settings = json.loads(row.settings)
    try:
        return ProviderProfile(
            name=row.name,
            kind=ProviderKind(row.kind),
            origin=ProfileOrigin.API,
            key=KeySource.NONE if row.sealed_key is None else KeySource.SEALED,
            sealed_key=row.sealed_key,
            headers=tuple((str(k), str(v)) for k, v in settings.pop("headers", [])),
            **{
                name: settings[name]
                for name in STORED_PROFILE_FIELDS
                if name in settings and name not in {"platform", "auth"}
            },
            platform=AnthropicPlatform(p) if (p := settings.get("platform")) else None,
            auth=AzureAuth(a) if (a := settings.get("auth")) else None,
        )
    except InvalidProviderError, ValueError, TypeError:
        logger.warning(
            "stored AI provider %r is no longer valid; fix it over the REST API", row.name
        )
        return None
