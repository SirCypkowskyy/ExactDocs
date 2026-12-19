"""Create, list and revoke API tokens."""

import sys
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    printable,
)
from exactdocs.bootstrap.cli.library._output import dump, say, say_table


async def create_token(
    api: ApiClient, name: str, days: int | None, *, library_ids: list[str] | None = None
) -> dict[str, Any]:
    """``POST /tokens`` (a session is needed) and return the grant; ``days=None`` never expires.

    Args:
        api: The API client, signed in with a session.
        name: The token's name.
        days: Days until the token expires, or ``None`` for never.
        library_ids: Selected libraries; ``None`` leaves user access unrestricted.

    Returns:
        The decoded ``TokenGrant``, with the secret.
    """
    body: dict[str, Any] = {"name": name}
    if library_ids is not None:
        body["library_ids"] = library_ids
    if days is not None:
        body["expires_at"] = (datetime.now(UTC) + timedelta(days=days)).isoformat()
    return await api.request("POST", "/tokens", json=body)


async def token_create(
    api: ApiClient,
    name: str,
    days: int | None,
    *,
    as_json: bool,
    library_ids: list[str] | None = None,
) -> None:
    """Create a token; the secret is shown this once.

    Args:
        api: The API client, signed in with a session.
        name: The token's name.
        days: Days until the token expires, or ``None`` for never.
        library_ids: Selected libraries; ``None`` leaves user access unrestricted.
        as_json: Print JSON for scripts instead of text.
    """
    grant = await create_token(api, name, days, library_ids=library_ids)
    if as_json:
        dump(grant)
        return
    say(f"Created token {grant['name']!r} ({grant['id']}); copy it now, it is not shown again:")
    sys.stdout.write(printable(grant["token"]) + "\n")


async def token_list(api: ApiClient, *, as_json: bool) -> None:
    """``GET /tokens``.

    Args:
        api: The API client, signed in with a session.
        as_json: Print JSON for scripts instead of a table.
    """
    tokens = (await api.request("GET", "/tokens"))["tokens"]
    if as_json:
        dump({"tokens": tokens})
        return
    rows = [
        [t["id"], t["name"], t["prefix"] + "...", (t["expires_at"] or "never")[:10],
         (t["last_used_at"] or "never")[:10]]
        for t in tokens
    ]  # fmt: skip
    say_table(["ID", "NAME", "PREFIX", "EXPIRES", "LAST USED"], rows)


async def token_revoke(api: ApiClient, token_id: str) -> None:
    """``DELETE /tokens/{id}``.

    Args:
        api: The API client, signed in with a session.
        token_id: The token's ID.
    """
    await api.request("DELETE", f"/tokens/{quote(token_id, safe='')}")
    say(f"Revoked token {token_id}.")
