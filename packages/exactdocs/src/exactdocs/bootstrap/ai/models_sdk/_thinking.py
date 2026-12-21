"""How much a chat model thinks: the settings of each kind, and the room a level needs."""

from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModelSettings
from pydantic_ai.models.openrouter import OpenRouterModelSettings
from pydantic_ai.profiles.anthropic import ANTHROPIC_THINKING_BUDGET_MAP
from pydantic_ai.settings import ModelSettings

from exactdocs.bootstrap.ai.constants import NAMED_MODEL_KINDS
from exactdocs.retrieval.models import ProviderKind, ThinkingLevel


def thinking_settings(
    kind: ProviderKind, model: Model, level: ThinkingLevel
) -> ModelSettings | None:
    """Map a thinking level to the model settings that send the provider's own control.

    A model pydantic-ai knows to think takes the unified ``thinking`` setting, which pydantic-ai
    translates for its provider and model: Google's ``thinking_level`` (Gemini 3 and later) or
    ``thinking_budget`` (Gemini 2.5), Claude's adaptive thinking and effort or its
    ``budget_tokens``, OpenAI's and Azure's ``reasoning_effort``, OpenRouter's ``reasoning``.
    A model behind an OpenAI-compatible endpoint whose name pydantic-ai does not know (a
    gateway's alias, an Azure deployment) gets ``reasoning_effort`` itself, or OpenRouter's
    ``reasoning``: the endpoint takes it, and whether the model behind it does cannot be known
    before a call. Anthropic, Google and OpenAI's own API know their models.

    Args:
        kind: The profile's kind.
        model: The model built without settings (its profile is read).
        level: The level.

    Returns:
        The settings, or ``None`` when the model takes no thinking level.
    """
    profile = model.profile
    if profile.get("supports_thinking", False) or profile.get("thinking_always_enabled", False):
        return ModelSettings(thinking=level.value)
    if kind is ProviderKind.OPENROUTER:
        return OpenRouterModelSettings(openrouter_reasoning={"effort": level.value})
    if kind.value in NAMED_MODEL_KINDS:
        return None
    return OpenAIChatModelSettings(openai_reasoning_effort=level.value)


def thinking_unsupported(kind: ProviderKind, model: Model) -> str | None:
    """Say why a model takes no thinking level, from pydantic-ai's profile of it.

    Args:
        kind: The profile's kind.
        model: The model built without settings.

    Returns:
        A fixed text, or ``None`` when it takes one.
    """
    if thinking_settings(kind, model, ThinkingLevel.LOW) is not None:
        return None
    return f"{kind.value} serves it without a thinking or reasoning setting"


def thinking_room(model: Model, level: ThinkingLevel) -> int:
    """The output tokens a thinking level spends ahead of the answer and needs room for.

    Claude models without adaptive thinking think within ``budget_tokens``, which counts toward
    ``max_tokens`` and must stay below it: an answer capped below the budget (HyDE's, the
    judge's, a check's) would be refused. Other providers bound thinking by the level alone.

    Args:
        model: The model, built with its settings.
        level: The level.

    Returns:
        The budget to add to an explicit ``max_tokens``; 0 when none is needed.
    """
    if not isinstance(model, AnthropicModel):
        return 0
    if model.profile.get("anthropic_supports_adaptive_thinking", False):
        return 0
    return ANTHROPIC_THINKING_BUDGET_MAP[level.value]
