"""The instance's roles, the model each uses, and its thinking level."""

from pydantic import ConfigDict

from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import RoleSource, ThinkingLevel


class RoleOut(Dto):
    """One instance role and the model it uses."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    role: ModelRole
    """`embedding`, `reranker`, `llm` or `judge`."""
    model: str | None
    """`<profile>:<model>`; null when the role is not set."""
    source: RoleSource | None
    """`instance`, or `llm` for a judge that defaults to the LLM; null when not set."""
    profile_exists: bool
    """False when the role names a profile that does not exist (the role is then not usable)."""
    thinking: ThinkingLevel | None = None
    """`llm` and `judge` only: how much the model thinks before it answers (`minimal`, `low`,
    `medium`, `high`, `xhigh`); null: the provider's default. A judge that is the LLM thinks as
    the LLM does unless it has a level of its own."""
    own_thinking: ThinkingLevel | None = None
    """The level set for this role itself (the configuration's, else the REST API's); null: none of
    its own (the judge then thinks as the LLM when it is the LLM)."""
    thinking_configured: bool = False
    """True when the level is set in the environment or the configuration file
    (`EXACTDOCS_AI__<ROLE>__THINKING`): it cannot be changed over the REST API."""
    thinking_unsupported: str | None = None
    """Why the role's model cannot take its level, when that is known: the level is then left out
    of its calls (and a warning logged at start)."""


class SetRoleThinkingCommand(Dto):
    """Set (or clear) the thinking level of an instance role over the REST API (#421)."""

    role: ModelRole
    """`llm` or `judge`; the other roles take no level."""
    thinking: ThinkingLevel | None = None
    """`minimal`, `low`, `medium`, `high` or `xhigh`; null: the provider's default."""


class RoleListOut(Dto):
    """The instance's roles (set in the environment or the TOML file)."""

    roles: list[RoleOut]
    """One per role."""
