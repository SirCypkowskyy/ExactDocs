"""Errors raised for a search's text and mode, and for the mode rules that limit the modes."""

from exactdocs.retrieval.errors._quoting import data
from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs_kernel import ConflictError, ForbiddenError, NotFoundError, ValidationError


class EmptySearchTextError(ValidationError):
    """The search text is blank."""

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("search text must not be empty")


class UnavailableModeError(ValidationError):
    """The asked retrieval mode is unknown, or cannot run on this instance now.

    ``missing_roles`` names the model roles it needs that are not configured; it is empty for an
    unknown mode, or for one whose pipeline this build does not have yet. ``vector_store`` is
    False when the mode needs the vector store and it cannot be loaded here.
    """

    code = "mode_unavailable"

    def __init__(
        self,
        mode: str,
        available: list[str],
        missing_roles: list[str],
        *,
        vector_store: bool = True,
    ) -> None:
        """Name the mode, why it cannot run and the modes that can.

        Args:
            mode: The mode asked for, quoted as untrusted text.
            available: The modes that can run now.
            missing_roles: The model roles it needs that are not configured.
            vector_store: False when it needs the vector store and that cannot be loaded.
        """
        if missing_roles:
            plural = "s" if len(missing_roles) > 1 else ""
            why = f": it needs the {' and '.join(missing_roles)} role{plural}, not configured"
        elif not vector_store:
            why = (
                ": the vector store is unavailable (its database extension, sqlite-vec or"
                " pgvector, cannot be loaded here; /api/health names it)"
            )
        else:
            why = ""
        super().__init__(
            f"retrieval mode {data(mode)} is not available{why}; available modes: "
            f"{', '.join(available)}. Omit mode to use the default."
        )
        self.mode = mode
        self.available = available
        self.missing_roles = missing_roles
        self.vector_store = vector_store


class ModeNotAllowedError(ForbiddenError):
    """The asked retrieval mode is one the caller's account may not use (#731).

    An operator's mode rules for the account's role and groups leave it out. ``allowed`` names
    the modes the account may use that can run now.
    """

    code = "mode_not_allowed"

    def __init__(self, mode: str, allowed: list[str]) -> None:
        """Name the mode and the modes the account may use.

        Args:
            mode: The mode asked for, quoted as untrusted text.
            allowed: The modes the account may use that can run now.
        """
        super().__init__(
            f"retrieval mode {data(mode)} is not allowed for your account; allowed modes: "
            f"{', '.join(allowed)}. Omit mode to use the default."
        )
        self.mode = mode
        self.allowed = allowed


class InvalidModeRuleError(ValidationError):
    """A mode rule names nobody, no mode, or a mode or an account role that does not exist."""

    code = "invalid_mode_rule"


class UnknownModeRuleError(NotFoundError):
    """No stored mode rule is for that role or group."""

    code = "unknown_mode_rule"

    def __init__(self, kind: ModeRuleKind, subject: str) -> None:
        """Name the rule that is not there.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group asked about.
        """
        super().__init__(f"no mode rule is stored for the {kind} {data(subject)}")


class ConfiguredModeRuleError(ConflictError):
    """The mode rule comes from the configuration file, so it is read-only here."""

    code = "configured_mode_rule"

    def __init__(self, kind: ModeRuleKind, subject: str) -> None:
        """Name the rule and where to change it.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.
        """
        super().__init__(
            f"the mode rule of the {kind} {data(subject)} is set in the configuration "
            "([ai.mode_rules]); change it there"
        )
