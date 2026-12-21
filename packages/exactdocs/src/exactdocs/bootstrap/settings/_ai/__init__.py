"""The ``[ai]`` section: providers, model roles, retrieval modes and spending.

``_section`` holds ``AiSettings``, which gathers the rest.
"""

from exactdocs.bootstrap.settings._ai._modes import (
    AgenticCacheSettings,
    AgenticSettings,
    HydeSettings,
    ModeRuleSettings,
)
from exactdocs.bootstrap.settings._ai._providers import ProviderSettings
from exactdocs.bootstrap.settings._ai._roles import (
    ChatRoleSettings,
    EmbeddingRoleSettings,
    JudgeSettings,
    RerankerSettings,
    RoleSettings,
)
from exactdocs.bootstrap.settings._ai._section import AiSettings
from exactdocs.bootstrap.settings._ai._spending import BudgetSettings, PriceSettings

__all__ = [
    "AgenticCacheSettings",
    "AgenticSettings",
    "AiSettings",
    "BudgetSettings",
    "ChatRoleSettings",
    "EmbeddingRoleSettings",
    "HydeSettings",
    "JudgeSettings",
    "ModeRuleSettings",
    "PriceSettings",
    "ProviderSettings",
    "RerankerSettings",
    "RoleSettings",
]
