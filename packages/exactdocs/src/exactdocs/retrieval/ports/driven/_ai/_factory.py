"""The factory that turns a resolved profile and model into something that can be called."""

from typing import Protocol

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelCheck, ProviderProfile, ThinkingLevel
from exactdocs.retrieval.ports.driven._ai._reranking import Reranker


class ModelFactory(Protocol):
    """Turns a resolved profile and model into something that can be called.

    Bootstrap implements it with pydantic-ai and httpx2, importing the SDKs only when called.
    It always passes explicit endpoints, keys and projects, never an SDK's environment
    variables. The handles are opaque here: only AI adapters narrow them to pydantic-ai types.
    A profile changed over the REST API counts at the next call.
    """

    def unsupported(self, profile: ProviderProfile) -> str | None:
        """Say why this installation cannot call the profile, if it cannot (imports nothing).

        Args:
            profile: The profile.

        Returns:
            A fixed text naming what to install, or ``None`` when it can be called.
        """
        ...

    async def chat_model(
        self, profile: ProviderProfile, model: str, *, thinking: ThinkingLevel | None = None
    ) -> object:
        """Build a chat model (``llm`` and ``judge`` roles).

        Args:
            profile: The profile.
            model: The model name.
            thinking: Its thinking level, sent as the provider's own setting; left out when the
                model cannot take one. ``None``: the provider's default.

        Returns:
            An opaque handle (a pydantic-ai model).
        """
        ...

    async def thinking_unsupported(self, profile: ProviderProfile, model: str) -> str | None:
        """Say why a chat model cannot take a thinking level, when that is known without a call.

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            A fixed text, or ``None`` when it can, or when that cannot be known in advance.
        """
        ...

    async def embedder(self, profile: ProviderProfile, model: str) -> object:
        """Build an embedder (``embedding`` role).

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            An opaque handle (a pydantic-ai ``Embedder``).
        """
        ...

    async def reranker(self, profile: ProviderProfile, model: str) -> Reranker:
        """Build a reranker (``reranker`` role).

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            The reranker of the profile's kind.

        Raises:
            ProviderUnsupportedError: The profile's kind cannot rerank, or cannot be called here.
        """
        ...

    async def release(self, name: str) -> None:
        """Let go of what was built for a profile that was deleted (its HTTP client).

        Args:
            name: The profile's name.
        """
        ...

    async def check(
        self,
        profile: ProviderProfile,
        model: str,
        role: ModelRole,
        *,
        thinking: ThinkingLevel | None = None,
    ) -> ModelCheck:
        """Make one minimal call to the model as ``role`` uses it and time it.

        Args:
            profile: The profile.
            model: The model name.
            role: Which kind of call: a chat turn, an embedding or a rerank.
            thinking: A chat model's thinking level, as its role's calls send it.

        Returns:
            The outcome; a failed call is ``ok=False`` with an error text holding no key.
        """
        ...
