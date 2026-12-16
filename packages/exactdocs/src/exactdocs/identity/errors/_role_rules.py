"""Errors raised when library role rules cannot be read or changed."""

from exactdocs_kernel import ConflictError, NotFoundError, ValidationError


class InvalidRoleRuleError(ValidationError):
    """A role rule names its source or its libraries in a form that cannot match anyone."""

    code = "invalid_role_rule"

    def __init__(self, reason: str) -> None:
        """Create the error.

        Args:
            reason: What is wrong with the rule.
        """
        super().__init__(f"invalid role rule: {reason}")


class UnknownRoleRuleError(NotFoundError):
    """No stored role rule has this ID."""

    code = "unknown_role_rule"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("no role rule has this ID")


class ConfiguredRuleError(ConflictError):
    """The rule comes from the configuration file, which is the only place to change it."""

    code = "configured_rule"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("this rule is set by the configuration file: change it there")


class RulesConfiguredOnlyError(ConflictError):
    """The provider takes only the rules of the configuration file."""

    code = "rules_configured_only"

    def __init__(self, provider: str) -> None:
        """Create the error.

        Args:
            provider: The provider's name.
        """
        super().__init__(
            f"sign-in provider {provider!r} takes only the configuration file's rules "
            "(configured_rules_only)"
        )


class RoleRuleExistsError(ConflictError):
    """The same rule is stored already."""

    code = "role_rule_exists"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("this provider already has a rule with this source and grant")


for _error in (
    InvalidRoleRuleError,
    UnknownRoleRuleError,
    ConfiguredRuleError,
    RulesConfiguredOnlyError,
    RoleRuleExistsError,
):
    _error.__module__ = "exactdocs.identity.errors"
