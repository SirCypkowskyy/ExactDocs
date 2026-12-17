"""Mode rules: the modes the accounts of one role or the members of one group may use (#731)."""

from dataclasses import dataclass
from enum import StrEnum

from exactdocs.retrieval.constants import ACCOUNT_ROLES
from exactdocs.retrieval.errors import InvalidModeRuleError
from exactdocs.retrieval.models._search._modes._kinds import RetrievalMode


class ModeRuleKind(StrEnum):
    """Whom a mode rule is for (#731)."""

    ROLE = "role"
    """Every account with one account role: ``admin`` or ``user``."""
    GROUP = "group"
    """Every member of one group, named as ExactDocs stores it (``group_prefix`` included)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Searcher:
    """The account a search runs for, as mode rules see it: its role and its groups."""

    role: str
    """Its account role: ``admin`` or ``user``."""
    groups: frozenset[str] = frozenset()
    """Its groups, as ExactDocs stores them; none for a local account."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeRule:
    """The retrieval modes the accounts of one role, or the members of one group, may use (#731).

    An account that no rule matches may use every mode. One that rules match may use what they
    list, together (``allowed_modes``), and always ``bm25``.
    """

    kind: ModeRuleKind
    """Whether ``subject`` is an account role or a group."""
    subject: str
    """``admin`` or ``user``, or the group's name as ExactDocs stores it."""
    modes: frozenset[RetrievalMode]
    """The modes it allows."""
    configured: bool = False
    """Set by the configuration file (``[ai.mode_rules]``), so read-only."""

    def __post_init__(self) -> None:
        """Check that the rule names somebody and at least one mode.

        Raises:
            InvalidModeRuleError: The subject is blank, padded or not an account role, or no
                mode is listed.
        """
        if not self.subject or self.subject != self.subject.strip():
            msg = "a mode rule names a role or a group, not blank or padded"
            raise InvalidModeRuleError(msg)
        if self.kind is ModeRuleKind.ROLE and self.subject not in ACCOUNT_ROLES:
            msg = f"a mode rule's role is one of: {', '.join(ACCOUNT_ROLES)}"
            raise InvalidModeRuleError(msg)
        if not self.modes:
            msg = "a mode rule lists at least one mode; bm25 alone is the least"
            raise InvalidModeRuleError(msg)

    def matches(self, searcher: Searcher) -> bool:
        """Tell whether the rule applies to an account.

        Args:
            searcher: The account's role and groups.

        Returns:
            Whether its role or one of its groups is the rule's subject.
        """
        if self.kind is ModeRuleKind.ROLE:
            return self.subject == searcher.role
        return self.subject in searcher.groups
