"""A role's or a group's row of the mode rules."""

import json

from sqlalchemy import Delete, delete

from exactdocs.retrieval.adapters.driven.sqlite._tables import mode_rules
from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import RetrievalMode


def stored_modes(text: str) -> frozenset[RetrievalMode]:
    """Read a rule's stored modes; one this build does not know is left out.

    Args:
        text: The JSON list of ``RetrievalMode`` values.

    Returns:
        The modes.
    """
    return frozenset(RetrievalMode(mode) for mode in json.loads(text) if mode in RetrievalMode)


def rule_of(kind: ModeRuleKind, subject: str) -> Delete:
    """Build the statement that deletes one role's or group's rule.

    Args:
        kind: ``role`` or ``group``.
        subject: The role or the group.

    Returns:
        The delete.
    """
    return delete(mode_rules).where(
        mode_rules.c.kind == kind.value, mode_rules.c.subject == subject
    )
