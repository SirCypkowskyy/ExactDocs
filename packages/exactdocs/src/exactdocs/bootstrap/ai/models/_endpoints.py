"""Loads the SDK side, and holds one endpoint per profile."""

import asyncio
import importlib
import logging
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import ModuleType

from exactdocs.bootstrap.ai.constants import AI_SDK_MODULE, ENTRA_URL
from exactdocs.bootstrap.ai.endpoint import Endpoint
from exactdocs.bootstrap.ai.models._packages import installed, required_modules
from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.models import AzureAuth, ProviderKind, ProviderProfile
from exactdocs.retrieval.ports.driven import SecretBox
from exactdocs_kernel import OutboundNetwork

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderEndpoints:
    """The endpoint of each profile called so far, and the SDK side that builds them."""

    keys: Mapping[str, str] = field(default_factory=dict, repr=False)
    """The keys of profiles configured with ``api_key`` in the environment, by profile name."""
    box: SecretBox | None = field(default=None, repr=False)
    """Opens keys stored over the REST API; ``None`` when this process has no secret key."""
    network: OutboundNetwork = field(default_factory=OutboundNetwork, repr=False)
    """The instance's outbound proxy, NO_PROXY and CA bundle (#538)."""
    use_instance_proxy: bool = False
    """``ai.use_instance_proxy``: a profile without a ``proxy`` of its own goes through the
    instance's outbound proxy (unless ``NO_PROXY`` lists its endpoint) instead of directly."""
    _endpoints: dict[str, Endpoint] = field(default_factory=dict, init=False, repr=False)
    """The current endpoint of each profile called so far, by name."""
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict, init=False, repr=False)
    """One build of an endpoint at a time, per profile name."""

    def unsupported(self, profile: ProviderProfile) -> str | None:
        """Say why this installation cannot call the profile, from the installed packages.

        Args:
            profile: The profile.

        Returns:
            What to install, or ``None``.
        """
        if profile.kind is ProviderKind.LOCAL:
            return "a local profile runs in this process (LocalModels), not through an SDK"
        return next(
            (why for module, why in required_modules(profile) if not installed(module)), None
        )

    async def warm(self) -> None:
        """Load the SDK side in a worker thread, so no request waits for it on the event loop.

        Called at start when a provider profile exists; a no-op once loaded or without the
        ``[ai]`` extra (a profile's call then says what to install). A load that fails (a partly
        installed extra) never stops the start: it is logged as a warning with the error's class
        only, and each later call to a model fails and falls back as usual.
        """
        if AI_SDK_MODULE in sys.modules or not installed("pydantic_ai"):
            return
        started = time.perf_counter()
        load = asyncio.ensure_future(asyncio.to_thread(importlib.import_module, AI_SDK_MODULE))
        await asyncio.wait({load})  # returns the outcome without raising it
        if (error := load.exception()) is not None:
            logger.warning(
                "AI provider SDKs could not be loaded (%s): calls to a model will fail and "
                "searches fall back to what needs none",
                type(error).__name__,
            )
            return
        logger.info("AI provider SDKs loaded in %.1fs", time.perf_counter() - started)

    async def _sdk(self, profile: ProviderProfile) -> ModuleType:
        """Load the SDK side, once the profile is known to be callable.

        The first load (seconds: pydantic-ai and the SDKs) runs in a worker thread, never on the
        event loop; ``warm`` does it at start when a role is configured.

        Args:
            profile: The profile.

        Returns:
            ``exactdocs.bootstrap.ai.models_sdk``.

        Raises:
            ProviderUnsupportedError: Something it needs is not installed.
        """
        if (reason := self.unsupported(profile)) is not None:
            raise ProviderUnsupportedError(profile.name, reason)
        loaded = sys.modules.get(AI_SDK_MODULE)
        if loaded is not None:
            return loaded
        return await asyncio.to_thread(importlib.import_module, AI_SDK_MODULE)

    async def endpoint(self, profile: ProviderProfile) -> Endpoint:
        """The profile's endpoint: its key, now, and its one client, rebuilt when it changed.

        One build at a time per profile, so two first calls never make two clients.

        Args:
            profile: The profile, as it is now.

        Returns:
            The endpoint.
        """
        sdk = await self._sdk(profile)
        key = sdk.read_key(
            profile, self.keys.get(profile.name), None if self.box is None else self.box.open
        )
        async with self._locks.setdefault(profile.name, asyncio.Lock()):
            current = self._endpoints.get(profile.name)
            if current is not None and current.profile == profile:
                if current.key == key:
                    return current
                endpoint = replace(current, key=key)
            else:
                endpoint = self._build(sdk, profile, key)
                if current is not None:
                    await current.client.aclose()
                    logger.info("AI provider %s changed: its HTTP client was rebuilt", profile.name)
            self._endpoints[profile.name] = endpoint
            return endpoint

    def _build(self, sdk: ModuleType, profile: ProviderProfile, key: str | None) -> Endpoint:
        """Build a profile's endpoint: its URL, its Entra ID token provider, its client.

        Args:
            sdk: ``exactdocs.bootstrap.ai.models_sdk``.
            profile: The profile.
            key: Its key, or ``None``.

        Returns:
            The endpoint.
        """
        url = sdk.base_url(profile)
        tokens = (
            sdk.entra_token_provider(profile, instance_proxy=self.instance_proxy(ENTRA_URL))
            if profile.auth is AzureAuth.ENTRA
            else None
        )
        # Claude on Foundry with Entra ID: the client signs each request with a fresh token.
        bearer = tokens if profile.kind is ProviderKind.ANTHROPIC else None
        client = sdk.http_client(
            profile,
            url,
            bearer=bearer,
            instance_proxy=self.instance_proxy(url),
            network=self.network,
        )
        return Endpoint(
            profile=profile, base_url=url, key=key, client=client, token_provider=tokens
        )

    def instance_proxy(self, url: str) -> str | None:
        """The instance's outbound proxy for a URL, when profiles use it.

        Args:
            url: The endpoint (or Entra ID's).

        Returns:
            The proxy, or ``None``: ``ai.use_instance_proxy`` is off, or the URL is reached
            directly (``NO_PROXY``, loopback).
        """
        return self.network.proxy_for(url) if self.use_instance_proxy else None

    async def release(self, name: str) -> None:
        """Close the client of a profile that was deleted (or will be rebuilt).

        Args:
            name: The profile's name.
        """
        async with self._locks.setdefault(name, asyncio.Lock()):
            endpoint = self._endpoints.pop(name, None)
            if endpoint is not None:
                await endpoint.client.aclose()
        self._locks.pop(name, None)
