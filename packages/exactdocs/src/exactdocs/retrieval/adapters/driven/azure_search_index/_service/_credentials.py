"""An Entra ID credential the async client can use without aiohttp."""

import asyncio
import functools
from dataclasses import dataclass
from types import TracebackType
from typing import Self

from azure.core.credentials import AccessToken, AzureKeyCredential, TokenCredential
from azure.core.credentials_async import AsyncTokenCredential

type Credential = AzureKeyCredential | AsyncTokenCredential


@dataclass(frozen=True, slots=True)  # conventions: allow-positional -- wraps one credential
class ThreadedCredential:
    """An async Entra ID credential over a sync one (``azure.identity.aio`` would need aiohttp).

    A token is asked for about once an hour (the credentials cache it), in a worker thread.
    """

    credential: TokenCredential
    """The sync credential (``DefaultAzureCredential``, ``ManagedIdentityCredential``)."""

    async def get_token(
        self,
        *scopes: str,
        claims: str | None = None,
        tenant_id: str | None = None,
        enable_cae: bool = False,
        **kwargs: object,
    ) -> AccessToken:
        """Ask the sync credential for a token, in a thread.

        Args:
            *scopes: The scopes.
            claims: Extra claims, from a claims challenge.
            tenant_id: The tenant, if not the credential's.
            enable_cae: Whether to ask for a continuous access evaluation token.
            **kwargs: Passed on.

        Returns:
            The token.
        """
        ask = functools.partial(
            self.credential.get_token,
            *scopes,
            claims=claims,
            tenant_id=tenant_id,
            enable_cae=enable_cae,
            **kwargs,
        )
        return await asyncio.to_thread(ask)

    async def close(self) -> None:
        """Release the credential's own HTTP session."""
        close = getattr(self.credential, "close", None)
        if close is not None:
            await asyncio.to_thread(close)

    async def __aenter__(self) -> Self:
        """Enter: nothing to open.

        Returns:
            The credential.
        """
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: TracebackType | None = None,
    ) -> None:
        """Release the credential.

        Args:
            exc_type: The exception's type, if one is leaving the block.
            exc_value: The exception.
            traceback: Its traceback.
        """
        await self.close()
