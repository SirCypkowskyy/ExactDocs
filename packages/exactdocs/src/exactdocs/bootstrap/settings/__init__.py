"""Load and validate ExactDocs configuration from the environment and files.

``Settings`` is a chain of four parts, each extending the one before: ``_instance``,
``_services``, ``_validation`` and ``_effective``. Its sections are the ``_ai`` and ``_auth``
packages and ``_usage``; ``_files`` reads the configuration file.
"""

from exactdocs.bootstrap.settings._ai import (
    AgenticCacheSettings,
    AgenticSettings,
    AiSettings,
    BudgetSettings,
    ChatRoleSettings,
    EmbeddingRoleSettings,
    HydeSettings,
    JudgeSettings,
    ModeRuleSettings,
    PriceSettings,
    ProviderSettings,
    RerankerSettings,
    RoleSettings,
)
from exactdocs.bootstrap.settings._auth import (
    AuthSettings,
    CloudflareAccessSettings,
    LibraryCreationSettings,
    RoleRuleSettings,
    SignInProviderSettings,
)
from exactdocs.bootstrap.settings._effective import Settings
from exactdocs.bootstrap.settings._files import read_config_file
from exactdocs.bootstrap.settings._usage import UsageSettings

__all__ = [
    "AgenticCacheSettings",
    "AgenticSettings",
    "AiSettings",
    "AuthSettings",
    "BudgetSettings",
    "ChatRoleSettings",
    "CloudflareAccessSettings",
    "EmbeddingRoleSettings",
    "HydeSettings",
    "JudgeSettings",
    "LibraryCreationSettings",
    "ModeRuleSettings",
    "PriceSettings",
    "ProviderSettings",
    "RerankerSettings",
    "RoleRuleSettings",
    "RoleSettings",
    "Settings",
    "SignInProviderSettings",
    "UsageSettings",
    "read_config_file",
]
