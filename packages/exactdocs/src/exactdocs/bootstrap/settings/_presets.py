"""What a sign-in preset (``discord``, ``google``, ``microsoft``) fills in for its provider."""

import re
from typing import Any, TypeIs

from exactdocs.bootstrap.constants import (
    MICROSOFT_CONSUMERS,
    MICROSOFT_CONSUMERS_TENANT_ID,
    MICROSOFT_LOGIN,
    MICROSOFT_MULTI_TENANTS,
    PRESET_FIXED_FIELDS,
    SIGN_IN_PRESETS,
    SignInPreset,
)
from exactdocs.identity.constants import TENANT_ID_PATTERN, TENANT_PLACEHOLDER


def is_preset(kind: object) -> TypeIs[SignInPreset]:
    """Tell whether a provider's raw ``kind`` names a preset.

    Args:
        kind: The ``kind`` of the raw provider settings, of any type.

    Returns:
        True for a preset's name, which narrows ``kind`` to it.
    """
    return isinstance(kind, str) and kind in SIGN_IN_PRESETS


def preset(kind: SignInPreset, data: dict[str, Any]) -> dict[str, Any]:
    """Fill in what a preset sets: its endpoints, scopes and claims, and its display name.

    Args:
        kind: The preset (`discord`, `google` or `microsoft`).
        data: The raw provider settings.

    Returns:
        The settings with the preset's values; explicit scopes, claims and a display name stay.

    Raises:
        ValueError: The settings set an endpoint the preset sets itself, or Microsoft's tenant
            is not a directory ID, `common`, `organizations` or `consumers`.
    """
    if fixed := sorted(PRESET_FIXED_FIELDS.intersection(k for k, v in data.items() if v)):
        message = f"kind = {kind} sets {', '.join(fixed)} itself: remove them"
        raise ValueError(message)
    preset: dict[str, Any] = {
        name: list(value) if isinstance(value, tuple) else value
        for name, value in SIGN_IN_PRESETS[kind].items()
    }
    if kind == "microsoft":
        tenant = data.get("tenant")
        if isinstance(tenant, str) and tenant.strip():
            data["tenant"] = tenant = tenant.strip().lower()
            preset["issuer"] = _microsoft_issuer(tenant)
    if not data.get("display_name"):
        data.pop("display_name", None)
    return {**preset, **data}


def _microsoft_issuer(tenant: str) -> str:
    """Return the issuer of a Microsoft tenant (the template of a multi-tenant one).

    Args:
        tenant: A directory ID, `common`, `organizations` or `consumers` (lower case).

    Returns:
        `https://login.microsoftonline.com/<directory ID>/v2.0`, with `{tenantid}` for `common`
        and `organizations`.

    Raises:
        ValueError: The tenant is none of those (a domain name's issuer names its ID instead).
    """
    if tenant in MICROSOFT_MULTI_TENANTS:
        directory = TENANT_PLACEHOLDER
    elif tenant == MICROSOFT_CONSUMERS:
        directory = MICROSOFT_CONSUMERS_TENANT_ID
    elif re.fullmatch(TENANT_ID_PATTERN, tenant):
        directory = tenant
    else:
        message = (
            "tenant must be the directory (tenant) ID, a GUID, or common, organizations or "
            "consumers"
        )
        raise ValueError(message)
    return f"{MICROSOFT_LOGIN}/{directory}/v2.0"
