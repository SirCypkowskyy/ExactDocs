from dataclasses import dataclass
from typing import NoReturn

from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelCheck, ProviderProfile, ThinkingLevel
from exactdocs.retrieval.ports.driven import Reranker


@dataclass(frozen=True, slots=True, kw_only=True)
class NoModelFactory:
    """Implements ``ports.driven.ModelFactory`` for a build that calls no model."""

    def unsupported(self, profile: ProviderProfile) -> str | None:
        """Say that nothing can be called.

        Args:
            profile: The profile.

        Returns:
            A fixed text.
        """
        del profile
        return "this process calls no AI model"

    async def chat_model(
        self, profile: ProviderProfile, model: str, *, thinking: ThinkingLevel | None = None
    ) -> object:
        """Refuse.

        Args:
            profile: The profile.
            model: The model.
            thinking: The level (unused).

        Returns:
            Nothing: it raises ``ProviderUnsupportedError``.
        """
        del thinking
        return self._refuse(profile, model)

    async def thinking_unsupported(self, profile: ProviderProfile, model: str) -> str | None:
        """Know nothing about any model.

        Args:
            profile: The profile.
            model: The model.

        Returns:
            ``None``: that cannot be known here.
        """
        del profile, model
        return None

    async def embedder(self, profile: ProviderProfile, model: str) -> object:
        """Refuse.

        Args:
            profile: The profile.
            model: The model.

        Returns:
            Nothing: it raises ``ProviderUnsupportedError``.
        """
        return self._refuse(profile, model)

    async def reranker(self, profile: ProviderProfile, model: str) -> Reranker:
        """Refuse.

        Args:
            profile: The profile.
            model: The model.

        Returns:
            Nothing: it raises ``ProviderUnsupportedError``.
        """
        return self._refuse(profile, model)

    async def release(self, name: str) -> None:
        """Hold nothing, so release nothing.

        Args:
            name: The profile's name.
        """
        del name

    def _refuse(self, profile: ProviderProfile, model: str) -> NoReturn:
        """Refuse to build a model.

        Args:
            profile: The profile.
            model: The model.

        Raises:
            ProviderUnsupportedError: Always.
        """
        del model
        raise ProviderUnsupportedError(profile.name, "this process calls no AI model")

    async def check(
        self,
        profile: ProviderProfile,
        model: str,
        role: ModelRole,
        *,
        thinking: ThinkingLevel | None = None,
    ) -> ModelCheck:
        """Report that nothing can be called.

        Args:
            profile: The profile.
            model: The model.
            role: The role.
            thinking: The level (unused).

        Returns:
            A failed check.
        """
        del thinking
        return ModelCheck(
            role=role,
            profile=profile.name,
            model=model,
            ok=False,
            error=self.unsupported(profile),
        )
