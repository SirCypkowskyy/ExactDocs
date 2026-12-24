"""The profiles behind an endpoint, called with pydantic-ai."""

import logging
import time
from dataclasses import dataclass
from types import ModuleType

from exactdocs.bootstrap.ai.constants import CHECK_TEXT
from exactdocs.bootstrap.ai.models._endpoints import ProviderEndpoints
from exactdocs.bootstrap.network.outbound import proxy_cause
from exactdocs.retrieval.constants import MASK, MAX_CHECK_ERROR
from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelCheck, ProviderProfile, ThinkingLevel
from exactdocs.retrieval.ports.driven import Reranker
from exactdocs_kernel import SealedTextUnreadableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PydanticAiModels(ProviderEndpoints):
    """Implements ``retrieval.ports.driven.ModelFactory`` with pydantic-ai (lazily) and httpx2."""

    async def chat_model(
        self, profile: ProviderProfile, model: str, *, thinking: ThinkingLevel | None = None
    ) -> object:
        """Build a pydantic-ai chat model, with its thinking level as the provider's setting.

        Args:
            profile: The profile.
            model: The model name.
            thinking: The role's level; left out when the model cannot take one.

        Returns:
            The model.
        """
        sdk = await self._sdk(profile)
        return await sdk.chat_model(await self.endpoint(profile), model, thinking)

    async def thinking_unsupported(self, profile: ProviderProfile, model: str) -> str | None:
        """Say why a chat model cannot take a thinking level, from pydantic-ai's model profile.

        The model is built (no call is made): its profile is the one its calls use. A model that
        cannot be built here (a missing SDK, a key file or credentials it cannot read now) is not
        refused: its calls say why they fail.

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            A fixed text, or ``None`` when it can or that cannot be known now.
        """
        try:
            sdk = await self._sdk(profile)
        except ProviderUnsupportedError:
            return None
        try:
            built = await sdk.bare_chat_model(await self.endpoint(profile), model)
        except (ProviderUnsupportedError, SealedTextUnreadableError, *sdk.call_errors()) as error:
            logger.debug(
                "thinking support of %s:%s unknown: %s", profile.name, model, type(error).__name__
            )
            return None
        return sdk.thinking_unsupported(profile.kind, built)

    async def embedder(self, profile: ProviderProfile, model: str) -> object:
        """Build a pydantic-ai embedder.

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            The embedder.
        """
        return await (await self._sdk(profile)).embedder(await self.endpoint(profile), model)

    async def reranker(self, profile: ProviderProfile, model: str) -> Reranker:
        """Build an HTTP reranker in the dialect of the profile's kind (Cohere-compatible, TEI).

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            The reranker.
        """
        sdk = await self._sdk(profile)
        built: Reranker = sdk.reranker(await self.endpoint(profile), model)
        return built

    async def check(
        self,
        profile: ProviderProfile,
        model: str,
        role: ModelRole,
        *,
        thinking: ThinkingLevel | None = None,
    ) -> ModelCheck:
        """Make one minimal call as ``role`` uses the model, and time it.

        Args:
            profile: The profile.
            model: The model name.
            role: A chat turn (``llm``, ``judge``), an embedding or a rerank.
            thinking: A chat role's thinking level, sent as its calls send it, so the latency
                reflects it.

        Returns:
            The outcome; a failure says why, with any key masked.
        """
        started = time.perf_counter()
        try:
            sdk = await self._sdk(profile)
        except ProviderUnsupportedError as error:
            return self._failed(profile, model, role, started, str(error))
        try:
            served, dimensions = await self._call(sdk, profile, model, role, thinking)
        except sdk.call_errors() as error:  # a check reports a failed call, it never raises
            # A failure on the way through a proxy names it and the host (#538): the SDK's own
            # error only says "Connection error."
            reason = f"{type(error).__name__}: {proxy_cause(error) or error}"
            return self._failed(profile, model, role, started, reason)
        except ProviderUnsupportedError as error:
            return self._failed(profile, model, role, started, str(error))
        return ModelCheck(
            role=role,
            profile=profile.name,
            model=model,
            ok=True,
            latency_ms=(time.perf_counter() - started) * 1000,
            served_model=served,
            dimensions=dimensions,
        )

    async def _call(
        self,
        sdk: ModuleType,
        profile: ProviderProfile,
        model: str,
        role: ModelRole,
        thinking: ThinkingLevel | None,
    ) -> tuple[str, int | None]:
        """Make the one call a role's check makes.

        Args:
            sdk: ``exactdocs.bootstrap.ai.models_sdk``.
            profile: The profile.
            model: The model name.
            role: The role.
            thinking: A chat role's thinking level.

        Returns:
            The model that answered, and an embedding's vector size.
        """
        match role:
            case ModelRole.EMBEDDING:
                embedder = await self.embedder(profile, model)
                return await sdk.check_embedding(embedder, CHECK_TEXT)
            case ModelRole.RERANKER:
                reranker = await self.reranker(profile, model)
                return await sdk.check_rerank(reranker, model, CHECK_TEXT), None
            case ModelRole.LLM | ModelRole.JUDGE:
                chat = await self.chat_model(profile, model, thinking=thinking)
                return await sdk.check_chat(chat, judge=role is ModelRole.JUDGE), None

    def _failed(
        self, profile: ProviderProfile, model: str, role: ModelRole, started: float, reason: str
    ) -> ModelCheck:
        """Report a failed check, with secrets masked, and log it.

        Args:
            profile: The profile.
            model: The model name.
            role: The role.
            started: When the check started (``perf_counter``).
            reason: Why it failed.

        Returns:
            The failed check.
        """
        reason = self._scrub(profile, reason)
        logger.warning("AI check of %s:%s failed: %s", profile.name, model, reason)
        return ModelCheck(
            role=role,
            profile=profile.name,
            model=model,
            ok=False,
            latency_ms=(time.perf_counter() - started) * 1000,
            error=reason,
        )

    def _scrub(self, profile: ProviderProfile, text: str) -> str:
        """Mask the profile's key and header values in an error text, and cut it short.

        Args:
            profile: The profile.
            text: The error text.

        Returns:
            The text without secrets, at most ``MAX_CHECK_ERROR`` characters.
        """
        endpoint = self._endpoints.get(profile.name)
        secrets = [value for _, value in profile.headers]
        if endpoint is not None and endpoint.key:
            secrets.append(endpoint.key)
        if profile.name in self.keys:
            secrets.append(self.keys[profile.name])
        for secret in sorted(filter(None, secrets), key=len, reverse=True):
            text = text.replace(secret, MASK)
        return text if len(text) <= MAX_CHECK_ERROR else text[:MAX_CHECK_ERROR] + "..."
