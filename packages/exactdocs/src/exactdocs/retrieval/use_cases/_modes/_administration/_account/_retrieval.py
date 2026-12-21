"""Describe an account's own mode and what its searches may use now."""

from exactdocs.retrieval.dtos import AccountRetrievalOut, ModeStatusOut
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


async def account_retrieval(modes: RetrievalModes, account: str) -> AccountRetrievalOut:
    """Describe an account's own mode and what its searches may use now.

    Args:
        modes: The instance's modes and the mode policy.
        account: The account: the caller's.

    Returns:
        Its own mode, the mode a search without one runs in on a library with no mode of its
        own, and each mode's state for the instance's own roles.
    """
    registry = await modes.for_caller(None)
    own = await modes.policy.own(account)
    choice = registry.choose(asked=None, account=own, library=None, instance=modes.instance_mode)
    return AccountRetrievalOut(
        mode=own,
        instance_mode=modes.instance_mode,
        effective_mode=choice.mode,
        fallback_reason=choice.fallback_reason,
        limited=registry.allowed is not None,
        modes=ModeStatusOut.all_of(registry),
    )
