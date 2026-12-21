"""Mode rules: the modes a role's accounts or a group's members may use."""

from typing import Self

from pydantic import ConfigDict, Field

from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.dtos._settings._modes import ModeStatusOut
from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import ModeRule, RetrievalMode
from exactdocs_kernel import MAX_NAME


class ModeRuleOut(Dto):
    """The retrieval modes the accounts of one role, or the members of one group, may use."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    kind: ModeRuleKind
    """`role`: every account with that account role. `group`: every member of that group."""
    subject: str
    """`admin` or `user`, or the group's name as ExactDocs stores it (with the provider's
    `group_prefix`)."""
    modes: list[RetrievalMode]
    """The modes it allows, in the modes' own order. `bm25` is allowed whether listed or not."""
    configured: bool
    """Set in the configuration file (`[ai.mode_rules]`), so read-only here."""

    @classmethod
    def from_model(cls, rule: ModeRule) -> Self:
        """Describe a rule.

        Args:
            rule: The rule.

        Returns:
            The DTO.
        """
        return cls(
            kind=rule.kind,
            subject=rule.subject,
            modes=[mode for mode in RetrievalMode if mode in rule.modes],
            configured=rule.configured,
        )


class ModeRulesOut(Dto):
    """Every mode rule, and what each mode needs to run on this instance."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    rules: list[ModeRuleOut]
    """The rules: the configuration file's first, then the stored ones; roles before groups."""
    instance_mode: RetrievalMode | None
    """The instance's setting (`EXACTDOCS_AI__MODE`); null: the best mode configured."""
    modes: list[ModeStatusOut]
    """Every mode: whether it can run now. `allowed` is always true here: a rule is written for
    other accounts, whatever the operator's own account may use."""


class ListModeRulesQuery(Dto):
    """List the mode rules (operators)."""


class SaveModeRuleCommand(Dto):
    """Set the modes a role's accounts or a group's members may use, replacing its rule."""

    kind: ModeRuleKind
    """`role` or `group`."""
    subject: str = Field(min_length=1, max_length=MAX_NAME)
    """`admin` or `user`, or the group's name as ExactDocs stores it (with the provider's
    `group_prefix`, as on a library's sharing page)."""
    modes: list[RetrievalMode] = Field(min_length=1, max_length=len(RetrievalMode))
    """The modes allowed; at least one. A mode this instance cannot run yet may be listed: it
    counts once its model is configured."""


class RemoveModeRuleCommand(Dto):
    """Remove the mode rule of a role or a group."""

    kind: ModeRuleKind
    """`role` or `group`."""
    subject: str = Field(min_length=1, max_length=MAX_NAME)
    """The role or the group whose rule goes."""
