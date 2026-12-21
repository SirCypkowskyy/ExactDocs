"""Refuse to change a mode rule the configuration file sets."""

from exactdocs.retrieval.errors import ConfiguredModeRuleError
from exactdocs.retrieval.models import ModeRuleKind
from exactdocs.retrieval.use_cases._modes._policy import ModePolicy


def refuse_configured(policy: ModePolicy, kind: ModeRuleKind, subject: str) -> None:
    """Refuse to change a rule the configuration file sets.

    Args:
        policy: The mode policy.
        kind: ``role`` or ``group``.
        subject: The role or the group.

    Raises:
        ConfiguredModeRuleError: The configuration file sets that rule.
    """
    if any(rule.kind is kind and rule.subject == subject for rule in policy.configured):
        raise ConfiguredModeRuleError(kind.value, subject)
