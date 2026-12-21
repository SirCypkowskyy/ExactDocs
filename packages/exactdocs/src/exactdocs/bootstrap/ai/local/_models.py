"""Builds the models of ``local`` profiles for the ``ModelFactory`` port."""

import asyncio
import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NoReturn, cast

from exactdocs.bootstrap.ai.constants import CHECK_TEXT
from exactdocs.bootstrap.ai.local._loader import LocalModelLoader
from exactdocs.bootstrap.ai.local._markers import model_folder, read_marker
from exactdocs.retrieval.adapters.driven.local_models import (
    CrossEncoderModel,
    LocalEmbedder,
    LocalEmbeddingModels,
    LocalReranker,
    TextEmbeddingModel,
)
from exactdocs.retrieval.errors import EmbeddingFailedError, ProviderUnsupportedError, RerankerError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelCheck, ProviderProfile, ThinkingLevel

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalModels(LocalModelLoader):
    """Implements ``retrieval.ports.driven.ModelFactory`` for ``local`` profiles (fastembed)."""

    async def chat_model(
        self, profile: ProviderProfile, model: str, *, thinking: ThinkingLevel | None = None
    ) -> NoReturn:
        """Refuse: a local profile runs no chat model (``ProviderUnsupportedError``).

        Args:
            profile: The profile.
            model: The model.
            thinking: The level (unused).
        """
        del model, thinking
        self._refuse(profile, "a local profile runs no chat model: use the ollama kind for one")

    async def thinking_unsupported(self, profile: ProviderProfile, model: str) -> str | None:
        """Say nothing: a local profile runs no chat model, which its calls say themselves.

        Args:
            profile: The profile.
            model: The model.

        Returns:
            ``None``.
        """
        del profile, model
        return None

    async def embedder(self, profile: ProviderProfile, model: str) -> object:
        """Load an embedding model (once) and hand it over with its thread pool.

        Args:
            profile: The profile.
            model: The model's name.

        Returns:
            A ``LocalEmbedder``.
        """
        loaded = await asyncio.to_thread(self._load, profile, ModelRole.EMBEDDING, model)
        pulled = read_marker(model_folder(self.models_dir, model))
        dimensions = pulled.dimensions if pulled is not None else None
        if dimensions is None:
            self._refuse(profile, f"the marker of {model} records no dimensions: pull it again")
        return LocalEmbedder(
            model=cast("TextEmbeddingModel", loaded),
            dimensions=dimensions,
            executor=self._pool("documents"),
            query_executor=self._pool("queries"),
            errors=self._sdk().errors(),
        )

    async def reranker(self, profile: ProviderProfile, model: str) -> LocalReranker:
        """Load a cross-encoder (once).

        Args:
            profile: The profile.
            model: The model's name.

        Returns:
            The reranker.
        """
        loaded = await asyncio.to_thread(self._load, profile, ModelRole.RERANKER, model)
        return LocalReranker(
            model=cast("CrossEncoderModel", loaded),
            executor=self._pool("queries"),
            errors=self._sdk().errors(),
        )

    async def release(self, name: str) -> None:
        """Keep the models: they belong to no endpoint and serve any profile that names them.

        Args:
            name: The profile's name.
        """
        del name

    async def warm(self, roles: Iterable[tuple[ProviderProfile, ModelRole, str]]) -> None:
        """Load the instance's local models at start, so no search waits for a load.

        A model that cannot be loaded is logged and left for its first call to report; the start
        goes on.

        Args:
            roles: The ``(profile, role, model)`` of each instance role on a ``local`` profile.
        """
        for profile, role, model in roles:
            try:
                await asyncio.to_thread(self._load, profile, role, model)
            except ProviderUnsupportedError as error:
                logger.warning("Local %s model %s not loaded: %s", role.value, model, error)

    async def check(
        self,
        profile: ProviderProfile,
        model: str,
        role: ModelRole,
        *,
        thinking: ThinkingLevel | None = None,
    ) -> ModelCheck:
        """Load the model and make one call as ``role`` uses it, and time it.

        Args:
            profile: The profile.
            model: The model's name.
            role: ``embedding`` or ``reranker`` (a chat role fails).
            thinking: A chat role's level (unused: no chat model runs here).

        Returns:
            The outcome.
        """
        del thinking
        started = time.perf_counter()
        try:
            dimensions = await self._call_once(profile, model, role)
        except (ProviderUnsupportedError, EmbeddingFailedError, RerankerError) as error:
            return ModelCheck(
                role=role,
                profile=profile.name,
                model=model,
                ok=False,
                latency_ms=(time.perf_counter() - started) * 1000,
                error=str(error),
            )
        return ModelCheck(
            role=role,
            profile=profile.name,
            model=model,
            ok=True,
            latency_ms=(time.perf_counter() - started) * 1000,
            served_model=model,
            dimensions=dimensions,
        )

    async def _call_once(self, profile: ProviderProfile, model: str, role: ModelRole) -> int | None:
        """Make the one call a role's check makes.

        Args:
            profile: The profile.
            model: The model's name.
            role: The role.

        Returns:
            An embedding's vector size.
        """
        match role:
            case ModelRole.EMBEDDING:
                handle = await self.embedder(profile, model)
                embeddings = LocalEmbeddingModels().bind(
                    handle, name=f"{profile.name}:{model}", dimensions=None, batch_size=1
                )
                return len((await embeddings.embed_query(CHECK_TEXT)).vectors[0])
            case ModelRole.RERANKER:
                await (await self.reranker(profile, model)).rerank(CHECK_TEXT, [CHECK_TEXT])
                return None
            case ModelRole.LLM | ModelRole.JUDGE:
                return await self.chat_model(profile, model)
