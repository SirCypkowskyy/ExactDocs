"""Giving, taking away and listing library roles, and handing a library over."""

from dataclasses import dataclass, replace

from exactdocs.identity.constants import GRANT_SORT_FIELDS
from exactdocs.identity.dtos import (
    GrantLibraryRoleCommand,
    LibraryGrantList,
    LibraryGrants,
    ListLibraryGrantsQuery,
    RevokeLibraryRoleCommand,
    RoleRuleSummary,
    TransferLibraryCommand,
)
from exactdocs.identity.errors import InvalidGrantError, LibraryRoleRequiredError, UnknownGrantError
from exactdocs.identity.models import (
    AccessChange,
    AccountId,
    LibraryGrant,
    LibraryRole,
    SubjectKind,
)
from exactdocs.identity.use_cases._libraries._sharing import Sharing
from exactdocs.identity.use_cases._listing import contains
from exactdocs_kernel import parse_sort, sorted_page


@dataclass(frozen=True, slots=True, kw_only=True)
class GrantLibraryRoleUseCase:
    """Implements ``ports.driving.GrantLibraryRole``."""

    sharing: Sharing
    """Who may share, and how grants read."""

    async def __call__(self, command: GrantLibraryRoleCommand) -> LibraryGrants:
        """Give the user or group the role, if the caller may.

        Args:
            command: The caller, the library, whom to give a role and which.

        Returns:
            The library's grants now.

        Raises:
            LibraryRoleRequiredError: The caller is no ``admin`` of the library, or not its
                ``creator`` while the grant gives or changes an ``admin``'s role.
            InvalidGrantError: The subject is the library's creator.
        """
        library = command.library.casefold()
        caller = await self.sharing.caller_role(command.caller_id, library)
        kind = command.kind
        subject = await self.sharing.subject_id(kind, command.subject)
        held = await self.sharing.grants.get(library, kind, subject)
        if held is not None and held.role is LibraryRole.CREATOR:
            msg = "the creator's role is not changed here"
            raise InvalidGrantError(msg)
        wanted = LibraryRole(command.role)
        touches_admin = wanted is LibraryRole.ADMIN or (
            held is not None and held.role is LibraryRole.ADMIN
        )
        if touches_admin and not caller.allows(LibraryRole.CREATOR):
            raise LibraryRoleRequiredError(LibraryRole.CREATOR.value)
        grant = LibraryGrant(library=library, kind=kind, subject=subject, role=wanted)
        await self.sharing.grants.put(grant)
        if held is None or held.role is not wanted:  # the same role again changes nothing
            await self.sharing.record(
                command.caller_id,
                AccessChange.GRANTED,
                grant,
                previous_role=None if held is None else held.role,
            )
        return await self.sharing.listing(library)


@dataclass(frozen=True, slots=True, kw_only=True)
class RevokeLibraryRoleUseCase:
    """Implements ``ports.driving.RevokeLibraryRole``."""

    sharing: Sharing
    """Who may share, and how grants read."""

    async def __call__(self, command: RevokeLibraryRoleCommand) -> LibraryGrants:
        """Take the role away, if the caller may.

        Args:
            command: The caller, the library and whose role goes.

        Returns:
            The library's grants now.

        Raises:
            LibraryRoleRequiredError: The caller is no ``admin`` of the library, or not its
                ``creator`` while the role is an ``admin``'s.
            UnknownGrantError: There is no such grant.
            InvalidGrantError: The grant is the creator's.
        """
        library = command.library.casefold()
        caller = await self.sharing.caller_role(command.caller_id, library)
        kind = command.kind
        subject = await self.sharing.subject_id(kind, command.subject)
        held = await self.sharing.grants.get(library, kind, subject)
        if held is None:
            raise UnknownGrantError
        if held.role is LibraryRole.CREATOR:
            msg = "the creator's role is not taken away here"
            raise InvalidGrantError(msg)
        if held.role is LibraryRole.ADMIN and not caller.allows(LibraryRole.CREATOR):
            raise LibraryRoleRequiredError(LibraryRole.CREATOR.value)
        if await self.sharing.grants.remove(library, kind, subject):
            await self.sharing.record(command.caller_id, AccessChange.REVOKED, held)
        return await self.sharing.listing(library)


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibraryGrantsUseCase:
    """Implements ``ports.driving.ListLibraryGrants``."""

    sharing: Sharing
    """Who may share, and how grants read."""

    async def __call__(self, query: ListLibraryGrantsQuery) -> LibraryGrantList:
        """List a page of the library's grants, if the caller is an admin of it.

        The role is checked first: a caller who may not see the grants gets no page and no count.

        Args:
            query: The caller, the library, the filters, the sort and the page.

        Returns:
            The page, its next cursor and how many grants match.
        """
        sort = parse_sort(query.sort, allowed=GRANT_SORT_FIELDS, default="kind")
        library = query.library.casefold()
        caller = await self.sharing.caller_role(query.caller_id, library)
        everyone = (await self.sharing.listing(library)).grants
        grants = [
            g
            for g in everyone
            if contains(g.subject, query.q)
            and (query.kind is None or g.kind in query.kind)
            and (query.role is None or g.role in query.role)
        ]
        page = sorted_page(
            grants,
            sort=sort,
            key_field="",  # no sort field is unique on its own: every sort pages by its value
            values={
                "kind": lambda g: int(g.kind == SubjectKind.GROUP.value),  # users first
                "subject": lambda g: g.subject.casefold(),
                "role": lambda g: LibraryRole(g.role).rank,
            },
            key=lambda g: f"{g.kind}:{g.subject}",
            limit=query.limit,
            cursor=query.cursor,
            offset=query.offset,
        )
        creator = next((g.subject for g in everyone if g.role is LibraryRole.CREATOR), None)
        rules = [] if self.sharing.rules is None else await self.sharing.rules.reaching(library)
        return LibraryGrantList.from_page(
            page,
            caller_role=LibraryRole.CREATOR
            if caller.allows(LibraryRole.CREATOR)
            else LibraryRole.ADMIN,
            creator=creator,
            # A rule's other libraries are not this library's admins' to see.
            rules=[
                RoleRuleSummary.from_model(
                    rule
                    if rule.libraries is None
                    else replace(rule, libraries=frozenset({library}))
                )
                for rule in rules
            ],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TransferLibraryUseCase:
    """Implements ``ports.driving.TransferLibrary``."""

    sharing: Sharing
    """Who may share, and how grants read."""

    async def __call__(self, command: TransferLibraryCommand) -> LibraryGrants:
        """Make the user the library's creator, and the creator before an ``admin``; log both.

        The access log gets a ``granted`` event per creator before (``admin``, previous role
        ``creator``), then one ``ownership_transferred`` event naming the new creator.

        Args:
            command: The caller, the library and the new creator's username.

        Returns:
            The library's grants now.

        Raises:
            LibraryRoleRequiredError: The caller is not the library's ``creator`` (nor an
                operator).
            InvalidGrantError: The user is already the library's creator.
        """
        library = command.library.casefold()
        caller = await self.sharing.caller_role(command.caller_id, library)
        if not caller.allows(LibraryRole.CREATOR):
            raise LibraryRoleRequiredError(LibraryRole.CREATOR.value)
        new_creator = AccountId(await self.sharing.subject_id(SubjectKind.USER, command.username))
        held = await self.sharing.grants.get(library, SubjectKind.USER, new_creator)
        if held is not None and held.role is LibraryRole.CREATOR:
            msg = f"{command.username} is already the creator of {command.library}"
            raise InvalidGrantError(msg)
        before = await self.sharing.grants.transfer(library, new_creator)
        # One event per account whose role changed: each creator before is now an admin (a role
        # change, logged as one), and the transfer itself names the new creator, recorded last
        # so it reads first in the newest-first log.
        for previous in before:
            await self.sharing.record(
                command.caller_id,
                AccessChange.GRANTED,
                LibraryGrant(
                    library=library,
                    kind=SubjectKind.USER,
                    subject=previous,
                    role=LibraryRole.ADMIN,
                ),
                previous_role=LibraryRole.CREATOR,
            )
        await self.sharing.record(
            command.caller_id,
            AccessChange.OWNERSHIP_TRANSFERRED,
            LibraryGrant(
                library=library,
                kind=SubjectKind.USER,
                subject=new_creator,
                role=LibraryRole.CREATOR,
            ),
            previous_role=None if held is None else held.role,
        )
        return await self.sharing.listing(library)
