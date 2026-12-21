"""Report provider check failures without attempting an unsupported model call."""

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    ModelCheck,
    ModelRef,
    ProviderProfile,
    ThinkingLevel,
)
from exactdocs.retrieval.ports.driven import ModelFactory


async def check_model(
    factory: ModelFactory,
    profile: ProviderProfile | None,
    binding_role: ModelRole | None,
    ref: ModelRef,
    thinking: ThinkingLevel | None,
) -> ModelCheck:
    """Check a model once, using a chat call when no role was specified.

    Args:
        factory: The instance's model factory.
        profile: The current profile, or none if it was removed.
        binding_role: The configured role, if any.
        ref: The requested profile and model.
        thinking: The level a chat call would send.

    Returns:
        The result of the call or the reason the provider could not be called.
    """
    role = binding_role or ModelRole.LLM
    if profile is None:
        return ModelCheck(
            role=binding_role,
            profile=ref.profile,
            model=ref.model,
            ok=False,
            error=f"no AI provider {ref.profile!r}",
        )
    if (reason := factory.unsupported(profile)) is not None:
        return ModelCheck(
            role=binding_role, profile=ref.profile, model=ref.model, ok=False, error=reason
        )
    return await factory.check(profile, ref.model, role, thinking=thinking)
