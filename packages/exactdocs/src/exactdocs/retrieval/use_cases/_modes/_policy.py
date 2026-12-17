"""Which modes the account searching may use, and the default it chose for itself."""

from dataclasses import dataclass, field

from exactdocs.retrieval.models import ModeRule, RetrievalMode
from exactdocs.retrieval.ports.driven import ModeSettings, Searchers
from exactdocs.retrieval.use_cases._modes._allowed import allowed_modes
from exactdocs.retrieval.use_cases._modes._no_settings import NoModeSettings


@dataclass(frozen=True, slots=True, kw_only=True)
class ModePolicy:
    """Which modes the account searching may use, and the default it chose for itself (#731).

    The rules are the configuration file's (``[ai.mode_rules]``), then the stored ones; a stored
    rule for a role or group the configuration names is ignored. They are read at every search,
    so a change counts at the next one.
    """

    settings: ModeSettings = field(default_factory=NoModeSettings)
    """The stored rules and the accounts' own modes."""
    searchers: Searchers | None = None
    """Who is searching; without it nobody is known, so no rule limits anyone."""
    configured: tuple[ModeRule, ...] = ()
    """The configuration file's rules, read-only."""

    async def rules(self) -> list[ModeRule]:
        """List the rules in force.

        Returns:
            The configured rules, then the stored ones whose role or group no configured rule
            names.
        """
        named = {(rule.kind, rule.subject) for rule in self.configured}
        stored = [r for r in await self.settings.rules() if (r.kind, r.subject) not in named]
        return [*self.configured, *stored]

    async def allowed(self) -> frozenset[RetrievalMode] | None:
        """Work out the modes the account of the current request may use.

        Returns:
            The modes its role's and its groups' rules allow, together, with BM25; ``None``
            (every mode) when no rule matches it, when there is no rule, or when no person made
            the request.
        """
        rules = await self.rules()
        if not rules or self.searchers is None:  # nobody is asked about while nothing limits
            return None
        return allowed_modes(rules, await self.searchers.current())

    async def own(self, account: str | None) -> RetrievalMode | None:
        """Read the default mode an account chose for its own searches.

        Args:
            account: The account searching; ``None`` for a stdio MCP process.

        Returns:
            Its mode, or ``None``.
        """
        return None if account is None else await self.settings.account_mode(account)
