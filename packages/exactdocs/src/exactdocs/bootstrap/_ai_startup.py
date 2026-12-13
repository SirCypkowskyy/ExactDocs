"""Validate AI settings and warm the models used by this process."""

import logging
from dataclasses import replace

from exactdocs.bootstrap._keys import (
    agent_cache_key,
    existing_secret_box,
    hyde_cache_key,
    secret_box,
)
from exactdocs.bootstrap._network import outbound_network
from exactdocs.bootstrap.ai_models import (
    AiEmbeddingModels,
    AiModels,
    ConfiguredAi,
    PydanticAiModels,
    configured_ai,
)
from exactdocs.bootstrap.constants import AI_KEYS_PURPOSE, LOCAL_PROFILE, LOCAL_PROFILE_HINT
from exactdocs.bootstrap.database import StartupError
from exactdocs.bootstrap.local_models import LocalModels
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval import RetrievalModule
from exactdocs.retrieval.adapters.driven.genai_prices import GenaiPrices
from exactdocs.retrieval.models import ModelRole, ProviderKind, ProviderProfile, RerankLimits
from exactdocs.retrieval.ports.driven import EmbeddingModels, ModelFactory, SecretBox
from exactdocs.retrieval.use_cases import PriceBook
from exactdocs_kernel import DomainError

logger = logging.getLogger(__name__)


type LocalRoles = tuple[tuple[ProviderProfile, ModelRole, str], ...]
"""The instance roles on ``local`` profiles: ``(profile, role, model)``."""


def ai_configuration(
    settings: Settings, probe: ModelFactory | None = None
) -> tuple[LocalModels, ConfiguredAi]:
    """Read the AI profiles and roles of the environment and the TOML file, refusing bad ones.

    A role on a ``local`` profile whose model is not in the models directory is turned off, with
    an error naming ``exactdocs models pull``: it is never downloaded (#245).

    Args:
        settings: The runtime configuration.
        probe: The model factory the instance calls models with, which says what it cannot call;
            the instance's own by default (tests and the eval suite pass the one they build with).

    Returns:
        The local model runtime and the validated configuration.

    Raises:
        StartupError: A profile or a role is invalid, or this installation cannot call a profile
            (the ``[ai]`` extra is missing, ...).
    """
    local = LocalModels(models_dir=settings.effective_models_dir)
    try:
        configured = configured_ai(settings.ai)
    except DomainError as error:  # fixed texts and names: never a key
        raise StartupError(str(error)) from None
    probe = probe or AiModels(local=local)
    for profile in configured.profiles:
        if (reason := probe.unsupported(profile)) is not None:
            message = f"AI provider {profile.name!r}: {reason}"
            raise StartupError(message)
    _warn_undeclared_local(configured)
    roles = configured.roles
    for profile, role, model in local_roles(configured):
        if (reason := local.missing(model, role)) is not None:
            logger.error("AI role %s (%s:%s) is off: %s", role.value, profile.name, model, reason)
            roles = replace(roles, **{role.value: None})
    configured = replace(configured, roles=roles)
    if configured.budgets.limits_usd:
        _require_prices(configured)  # a local model is free: priced at 0, its tokens counted
    return local, configured


def _warn_undeclared_local(configured: ConfiguredAi) -> None:
    """Warn about roles that name a profile ``local`` the configuration does not declare.

    ``local:BAAI/bge-small-en-v1.5`` needs a profile named ``local`` of kind ``local``; without
    one the role resolves only to a profile of that name stored over the REST API, if any.

    Args:
        configured: The configuration.
    """
    if any(p.name == LOCAL_PROFILE for p in configured.profiles):
        return
    for role in ModelRole:
        ref = configured.roles.explicit(role)
        if ref is not None and ref.profile == LOCAL_PROFILE:
            logger.warning(
                "AI role %s names profile %r, which is not configured: set %s to run the model "
                "in this process (a profile of that name stored over the REST API is used "
                "otherwise, if there is one)",
                role.value,
                LOCAL_PROFILE,
                LOCAL_PROFILE_HINT,
            )


def rerank_limits(settings: Settings) -> RerankLimits:
    """Read the reranker's limits; an unset timeout is resolved per search by the reranker's kind.

    Retrieval gives a reranker on a ``local`` profile ``LOCAL_RERANK_TIMEOUT``, whether the
    instance's role or a library's override names it (#284).

    Args:
        settings: The runtime configuration.

    Returns:
        The limits.
    """
    return RerankLimits(
        top_n=settings.ai.reranker.top_n,
        timeout=settings.ai.reranker.timeout,
        judge_timeout=settings.ai.judge.timeout,
    )


def local_roles(configured: ConfiguredAi) -> LocalRoles:
    """List the instance roles set to a model of a configured ``local`` profile.

    Args:
        configured: The configuration.

    Returns:
        ``(profile, role, model)`` of each.
    """
    local = {p.name: p for p in configured.profiles if p.kind is ProviderKind.LOCAL}
    return tuple(
        (local[ref.profile], role, ref.model)
        for role in ModelRole
        if (ref := configured.roles.explicit(role)) is not None and ref.profile in local
    )


def _require_prices(configured: ConfiguredAi) -> None:
    """Refuse a US dollar budget while a configured model has no known price.

    Its spend could not be counted in dollars, so the budget would never stop it. Profiles
    stored over the REST API are not known before the database is read; their models count as
    unpriced (``unpriced`` in the usage) until a price is configured.

    Args:
        configured: The AI configuration.

    Raises:
        StartupError: A role's model is neither in the bundled price list nor in
            ``[ai.prices]``.
    """
    book = PriceBook(listed=GenaiPrices(), overrides=configured.prices)
    kinds = {profile.name: profile.kind.value for profile in configured.profiles}
    for role in ModelRole:
        ref = configured.roles.explicit(role)
        if ref is None or ref.profile not in kinds:
            continue
        if book.price(ref, kinds[ref.profile]) is None:
            message = (
                f"a US dollar budget is set, but the price of {ref} ({role.value}) is unknown: "
                f'set [ai.prices."{ref}"] input_usd_per_mtok and output_usd_per_mtok '
                "(EXACTDOCS_AI__PRICES__...), or use token budgets"
            )
            raise StartupError(message)


async def warm_ai(retrieval: RetrievalModule, local: LocalModels, local_roles: LocalRoles) -> None:
    """Load the provider SDKs and the local models in worker threads at start.

    That is when a provider profile other than ``local`` exists (configured, or stored over the
    REST API): every role, the instance's or a library's own, names an existing profile, and
    ``local`` models (#245) need none of these SDKs. The first search that calls a model would
    otherwise import them (seconds) inside its reranker timeout. With no such profile nothing is
    loaded (RUN-02). A failed load never stops the start (``PydanticAiModels.warm``). The models
    the instance roles name on ``local`` profiles are loaded too (fastembed, once per process);
    a role a library sets on a local profile loads its model at its first call. An instance
    role's thinking level its model cannot take is logged as a warning (#421): its calls leave
    it out.

    Args:
        retrieval: Lists the provider profiles (reading them imports no SDK), and the roles.
        local: Loads the local models.
        local_roles: The instance roles on local profiles whose model was pulled.
    """
    profiles = (await retrieval.list_providers()).providers
    if any(p.kind is not ProviderKind.LOCAL for p in profiles):
        await PydanticAiModels().warm()
    await local.warm(local_roles)
    for role in (await retrieval.list_roles()).roles:
        if role.thinking is not None and role.thinking_unsupported is not None:
            logger.warning(
                "AI role %s (%s) cannot take thinking level %s (%s): its calls leave it out",
                role.role.value,
                role.model,
                role.thinking.value,
                role.thinking_unsupported,
            )


def ai_keys(
    settings: Settings, *, read_only: bool
) -> tuple[SecretBox | None, bytes | None, bytes | None]:
    """Open provider and cache keys before initializing models and indexes.

    Args:
        settings: Instance secrets and cache configuration.
        read_only: Never create a key file in this mode.

    Returns:
        The provider key box, HyDE key and agent answer key, in that order.
    """
    ai_box = (
        existing_secret_box(settings, AI_KEYS_PURPOSE)
        if read_only
        else secret_box(settings, AI_KEYS_PURPOSE)
    )
    hyde_key = hyde_cache_key(settings, create=not read_only)
    answer_key = agent_cache_key(settings, create=not read_only)
    return ai_box, hyde_key, answer_key


def model_factories(
    settings: Settings,
    ai: ConfiguredAi,
    local: LocalModels,
    ai_box: SecretBox | None,
    *,
    models: ModelFactory | None,
    embeddings: EmbeddingModels | None,
) -> tuple[ModelFactory, EmbeddingModels]:
    """Connect local and remote profiles to the model factory and embedding adapter.

    Args:
        settings: Proxy settings for remote providers.
        ai: Validated provider configuration.
        local: The runtime checked during startup.
        ai_box: Opens keys of stored profiles.
        models: Optional replacement factory.
        embeddings: Optional replacement embedding adapter.

    Returns:
        The model and embedding adapters for retrieval.
    """
    factory = models or AiModels(
        remote=PydanticAiModels(
            keys=ai.keys,
            box=ai_box,
            network=outbound_network(settings),
            use_instance_proxy=settings.ai.use_instance_proxy,
        ),
        local=local,
    )
    return factory, embeddings or AiEmbeddingModels()
