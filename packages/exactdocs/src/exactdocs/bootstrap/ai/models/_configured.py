"""The configured AI, and the model factory of every profile kind."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.bootstrap.ai.local import LocalModels
from exactdocs.bootstrap.ai.models._budgets import budgets
from exactdocs.bootstrap.ai.models._remote import PydanticAiModels
from exactdocs.bootstrap.settings import AiSettings
from exactdocs.retrieval.errors import InvalidProviderError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    Budgets,
    InstanceRoles,
    KeySource,
    ModelCheck,
    ModelPrice,
    ModelRef,
    ProfileOrigin,
    ProviderKind,
    ProviderProfile,
    ThinkingLevel,
)
from exactdocs.retrieval.ports.driven import Reranker


@dataclass(frozen=True, slots=True, kw_only=True)
class AiModels:
    """Implements ``retrieval.ports.driven.ModelFactory`` for every profile kind.

    ``local`` profiles run in this process (``LocalModels``, fastembed); every other kind goes
    through pydantic-ai (``PydanticAiModels``).
    """

    remote: PydanticAiModels = field(default_factory=PydanticAiModels)
    """The profiles behind an endpoint."""
    local: LocalModels
    """The ``local`` profiles."""

    def _of(self, profile: ProviderProfile) -> PydanticAiModels | LocalModels:
        """Pick the factory of a profile's kind.

        Args:
            profile: The profile.

        Returns:
            ``local`` for a local profile, else ``remote``.
        """
        return self.local if profile.kind is ProviderKind.LOCAL else self.remote

    def unsupported(self, profile: ProviderProfile) -> str | None:
        """Say why this installation cannot call the profile.

        Args:
            profile: The profile.

        Returns:
            What to install, or ``None``.
        """
        return self._of(profile).unsupported(profile)

    async def chat_model(
        self, profile: ProviderProfile, model: str, *, thinking: ThinkingLevel | None = None
    ) -> object:
        """Build a chat model.

        Args:
            profile: The profile.
            model: The model name.
            thinking: Its thinking level.

        Returns:
            The model.
        """
        return await self._of(profile).chat_model(profile, model, thinking=thinking)

    async def thinking_unsupported(self, profile: ProviderProfile, model: str) -> str | None:
        """Say why a chat model cannot take a thinking level, when that is known.

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            A fixed text, or ``None``.
        """
        return await self._of(profile).thinking_unsupported(profile, model)

    async def embedder(self, profile: ProviderProfile, model: str) -> object:
        """Build an embedder.

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            A pydantic-ai ``Embedder``, or a ``LocalEmbedder``.
        """
        return await self._of(profile).embedder(profile, model)

    async def reranker(self, profile: ProviderProfile, model: str) -> Reranker:
        """Build a reranker.

        Args:
            profile: The profile.
            model: The model name.

        Returns:
            The reranker.
        """
        return await self._of(profile).reranker(profile, model)

    async def release(self, name: str) -> None:
        """Close what was built for a deleted profile.

        Args:
            name: The profile's name.
        """
        await self.remote.release(name)
        await self.local.release(name)

    async def check(
        self,
        profile: ProviderProfile,
        model: str,
        role: ModelRole,
        *,
        thinking: ThinkingLevel | None = None,
    ) -> ModelCheck:
        """Make one minimal call as ``role`` uses the model.

        Args:
            profile: The profile.
            model: The model name.
            role: The role.
            thinking: A chat role's thinking level.

        Returns:
            The outcome.
        """
        return await self._of(profile).check(profile, model, role, thinking=thinking)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfiguredAi:
    """The AI configuration of the environment and the TOML file, in retrieval's terms."""

    profiles: tuple[ProviderProfile, ...] = ()
    """The configured profiles (read-only over the REST API)."""
    keys: Mapping[str, str] = field(default_factory=dict, repr=False)
    """The keys given in the environment, by profile name: they never leave bootstrap."""
    roles: InstanceRoles = field(default_factory=InstanceRoles)
    """The instance's roles."""
    budgets: Budgets = field(default_factory=Budgets)
    """The spend limits and the LLM search rate limit."""
    prices: Mapping[str, ModelPrice] = field(default_factory=dict)
    """The operator's prices, by ``<profile>:<model>``."""


def configured_ai(ai: AiSettings) -> ConfiguredAi:
    """Turn the ``ai`` settings into profiles, environment keys and roles.

    Args:
        ai: The settings.

    Returns:
        The configuration.

    Raises:
        InvalidProviderError: A profile is not valid for its kind, or its key file is missing.
    """
    profiles: list[ProviderProfile] = []
    keys: dict[str, str] = {}
    for name, entry in sorted(ai.providers.items()):
        if entry.api_key is not None and entry.api_key_file is not None:
            raise InvalidProviderError(name, "give api_key or api_key_file, not both")
        if entry.api_key is not None:
            key = KeySource.ENVIRONMENT
            keys[name] = entry.api_key.get_secret_value().strip()
        elif entry.api_key_file is not None:
            if not entry.api_key_file.is_file():
                raise InvalidProviderError(name, f"api_key_file {entry.api_key_file} is no file")
            key = KeySource.FILE
        else:
            key = KeySource.NONE
        profiles.append(
            ProviderProfile(
                name=name,
                kind=ProviderKind.parse(name, entry.kind),
                origin=ProfileOrigin.CONFIGURATION,
                base_url=entry.base_url,
                key=key,
                key_file=None if entry.api_key_file is None else str(entry.api_key_file),
                headers=tuple(entry.headers.items()),
                proxy=entry.proxy,
                request_timeout=entry.request_timeout,
                max_retries=entry.max_retries,
                api_version=entry.api_version,
                project=entry.project,
                location=entry.location,
                credentials_file=(
                    None if entry.credentials_file is None else str(entry.credentials_file)
                ),
                adc=entry.credentials == "adc",
                platform=entry.platform,
                auth=entry.auth,
                resource=entry.resource,
            )
        )
    return ConfiguredAi(
        profiles=tuple(profiles),
        keys=keys,
        roles=InstanceRoles(
            embedding=_role(ai.embedding.model),
            reranker=_role(ai.reranker.model),
            llm=_role(ai.llm.model),
            judge=_role(ai.judge.model),
            llm_thinking=ai.llm.thinking,
            judge_thinking=ai.judge.thinking,
        ),
        budgets=budgets(ai.budgets),
        prices={
            str(ModelRef.parse(ref)): ModelPrice(
                input_usd_per_million=price.input_usd_per_mtok,
                output_usd_per_million=price.output_usd_per_mtok,
            )
            for ref, price in ai.prices.items()
        },
    )


def _role(text: str | None) -> ModelRef | None:
    """Read a role's ``<profile>:<model>``; blank is unset.

    Args:
        text: The setting.

    Returns:
        The reference, or ``None``.
    """
    return ModelRef.parse(text) if text and text.strip() else None
