"""Retrieval learns who is searching, through identity."""

from collections.abc import Callable
from dataclasses import dataclass

from exactdocs.identity.dtos import ExternalTokenIdentity, MembershipsQuery
from exactdocs.identity.ports.driving import GetMemberships
from exactdocs.retrieval.models import Searcher


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentitySearchers:
    """Implements retrieval's ``Searchers`` port with identity's accounts and groups (#731).

    Retrieval keeps the mode rules; identity only says which account role and groups the caller
    has, from the same trusted state the library roles use.
    """

    get_memberships: GetMemberships
    """Identity's role and groups of an account."""
    caller: Callable[[], str | None]
    """The account ID of the current request; ``None`` when no person made it."""
    external_identity: Callable[[], ExternalTokenIdentity | None] | None = None
    """The verified OAuth caller, when this request carries one."""

    async def current(self) -> Searcher | None:
        """Describe the account of the current request.

        Returns:
            Its role and groups; ``None`` for work no person started. An account identity does
            not know (it cannot have signed in) counts as a ``user`` with no group, so a rule
            for every user still limits it.
        """
        account = self.caller()
        if account is None:
            return None
        found = await self.get_memberships(
            MembershipsQuery(
                account_id=account,
                external_identity=None
                if self.external_identity is None
                else self.external_identity(),
            )
        )
        if found is None:
            return Searcher(role="user")
        # Retrieval's Searcher.role is a str until retrieval has its own enum (#873).
        return Searcher(role=found.role.value, groups=frozenset(found.groups))
