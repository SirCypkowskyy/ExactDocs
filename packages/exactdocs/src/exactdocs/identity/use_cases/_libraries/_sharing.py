"""Who holds a role on a library, and the access log of those changes."""

from collections.abc import Collection
from dataclasses import dataclass

from exactdocs.identity.constants import ACCESS_LOG_DEFAULT_SORT, ACCESS_LOG_SORT_FIELDS
from exactdocs.identity.dtos import (
    AccessEventSummary,
    AccessLogPage,
    LibraryAccessLogQuery,
    LibraryGrants,
    LibraryGrantSummary,
)
from exactdocs.identity.errors import (
    InvalidUsernameError,
    LibraryRoleRequiredError,
    UnknownAccountError,
)
from exactdocs.identity.models import (
    AccessChange,
    AccessLogFilter,
    AccountId,
    LibraryGrant,
    LibraryRole,
    SubjectKind,
    Username,
)
from exactdocs.identity.ports.driven import (
    AccessLog,
    AccountRepository,
    ExternalIdentityRepository,
    LibraryGrantRepository,
)
from exactdocs.identity.use_cases._libraries._events import _access_event
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._resolution import _library_roles
from exactdocs_kernel import (
    Clock,
    InvalidCursorError,
    Sort,
    decode_sort_cursor,
    encode_sort_cursor,
    page_offset,
    parse_sort,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Sharing:
    """What the three sharing use cases have in common: who may share, and how grants read."""

    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external accounts, for their groups."""
    grants: LibraryGrantRepository
    """Who holds which role on which library."""
    log: AccessLog
    """The access log."""
    clock: Clock
    """The current time."""
    rules: RoleRules | None = None
    """The role rules in force: a rule's ``admin`` shares too."""

    async def caller_role(self, caller_id: str, library: str) -> LibraryRole:
        """Return the caller's role on the library, if it may share it at all.

        Args:
            caller_id: The account that shares.
            library: The library ID, lower-case.

        Returns:
            The role (``admin`` or ``creator``).

        Raises:
            LibraryRoleRequiredError: The caller is not an ``admin`` of the library.
        """
        roles = await _library_roles(
            accounts=self.accounts,
            externals=self.externals,
            grants=self.grants,
            account_id=caller_id,
            libraries=[library],
            rules=self.rules,
        )
        role = roles.get(library)
        if role is None or not role.allows(LibraryRole.ADMIN):
            raise LibraryRoleRequiredError(LibraryRole.ADMIN.value)
        return role

    async def subject_id(self, kind: SubjectKind, subject: str) -> str:
        """Return what a grant stores for a username or a group name.

        Args:
            kind: Whether ``subject`` is a username or a group name.
            subject: The username or group name as the caller gave it.

        Returns:
            The account's ID, or the group name.

        Raises:
            UnknownAccountError: No account has the username.
        """
        if kind is SubjectKind.GROUP:
            return subject
        account = await self.accounts.get(Username(subject))
        if account is None:
            raise UnknownAccountError
        return account.id

    async def listing(self, library: str) -> LibraryGrants:
        """List the library's grants, users by their names.

        Args:
            library: The library ID, lower-case.

        Returns:
            The grants.
        """
        shown = []
        for grant in await self.grants.for_library(library):
            subject = grant.subject
            if grant.kind is SubjectKind.USER:
                account = await self.accounts.get_by_id(AccountId(subject))
                subject = account.username.value if account else subject
            shown.append(LibraryGrantSummary.from_model(grant, subject=subject))
        return LibraryGrants(grants=shown)

    async def record(
        self,
        caller_id: str,
        change: AccessChange,
        grant: LibraryGrant,
        previous_role: LibraryRole | None = None,
    ) -> None:
        """Log a change of the library's grants made by the caller.

        Args:
            caller_id: The account that made it.
            change: What happened.
            grant: The grant given or taken away.
            previous_role: The role the subject held before, if any.
        """
        await self.log.record(
            _access_event(self.clock, grant.library, caller_id, change, grant, previous_role)
        )

    async def account_id_of(self, shown: str) -> AccountId:
        """Return the account a person in the access log stands for, as the log shows them.

        The log shows an account by its username, and by its ID once it no longer exists.

        Args:
            shown: A username (any case), or an account ID.

        Returns:
            The ID of the account with that username; otherwise ``shown`` itself, as an ID.
        """
        try:
            username = Username(shown)
        except InvalidUsernameError:
            return AccountId(shown)
        account = await self.accounts.get(username)
        return AccountId(shown) if account is None else account.id

    async def log_filter(
        self, query: LibraryAccessLogQuery, *, library: str | None, newer_than: str | None = None
    ) -> AccessLogFilter:
        """Turn the filters of a request for the access log into the log's filter.

        ``actor`` and ``subject`` name people as the log shows them (``account_id_of``); a
        ``subject`` matches the user and the group of that name.

        Args:
            query: The request's filters.
            library: Only this library's events (lower-case); ``None`` for every library.
            newer_than: Only events recorded after the one with this ID.

        Returns:
            The filter.
        """
        subjects = None
        if query.subject is not None:
            user = await self.account_id_of(query.subject)
            subjects = frozenset({(SubjectKind.USER, user), (SubjectKind.GROUP, query.subject)})
        return AccessLogFilter(
            library=library,
            changes=_changes(query.change),
            newer_than=newer_than,
            actor=None if query.actor is None else await self.account_id_of(query.actor),
            subjects=subjects,
            at_after=query.at_after,
            at_before=query.at_before,
        )

    async def log_page(
        self,
        where: AccessLogFilter,
        *,
        sort: str | None,
        limit: int,
        cursor: str | None,
        offset: int | None = None,
    ) -> AccessLogPage:
        """Read a page of the access log in ``sort`` order, people by their names.

        Args:
            where: Which events.
            sort: The sort as sent (``field`` or ``-field``); ``None``: newest first.
            limit: Most events on the page.
            cursor: The ``next_cursor`` of the previous page; ``None`` for the first.
            offset: How many matching events to skip instead of a cursor; ``None``: none.

        Returns:
            The page, its next cursor and how many events match. A malformed cursor, or one
            made for another sort, is refused (``InvalidCursorError``).
        """
        order = parse_sort(sort, allowed=ACCESS_LOG_SORT_FIELDS, default=ACCESS_LOG_DEFAULT_SORT)
        skip = page_offset(cursor=cursor, offset=offset)
        after = None if cursor is None else _access_log_after(cursor, order)
        found = await self.log.search(where, sort=order, after=after, limit=limit + 1, offset=skip)
        events, more = found[:limit], len(found) > limit
        people = {e.actor for e in events if e.actor is not None} | {
            e.subject for e in events if e.kind is SubjectKind.USER and e.subject is not None
        }
        names: dict[str, str] = {}
        for account_id in people:
            account = await self.accounts.get_by_id(AccountId(account_id))
            names[account_id] = account.username.value if account else account_id
        shown = [
            AccessEventSummary.from_model(
                event,
                actor=None if event.actor is None else names[event.actor],
                subject=names[event.subject]
                if event.kind is SubjectKind.USER and event.subject is not None
                else event.subject,
            )
            for event in events
        ]
        last = events[-1] if more else None
        return AccessLogPage(
            events=shown,
            next_cursor=None
            if last is None
            else encode_sort_cursor(
                order, key_field="id", value=last.sort_value(order.field), key=last.id
            ),
            total=await self.log.count(where),
        )


def _access_log_after(cursor: str, sort: Sort) -> tuple[str, str]:
    """Return the sort value and ID of the last event before a cursor's page.

    Args:
        cursor: A ``next_cursor`` of the access log.
        sort: The sort of this request.

    Returns:
        The sort value and the event ID.

    Raises:
        InvalidCursorError: The cursor is malformed, was made for another sort, or holds
            something no event sorts by (every value of the log is text without NUL).
    """
    value, key = decode_sort_cursor(cursor, sort, key_field="id")
    if not isinstance(value, str) or "\x00" in value or "\x00" in key:
        raise InvalidCursorError
    return value, key


def _changes(wanted: Collection[str] | None) -> frozenset[AccessChange] | None:
    """Map a filter's change names to the domain's.

    Args:
        wanted: The names, or ``None`` for every change.

    Returns:
        The changes, or ``None`` for every change.
    """
    return None if wanted is None else frozenset(AccessChange(c) for c in wanted)
