"""Reading the access log of one library or of all of them."""

from dataclasses import dataclass

from exactdocs.identity.constants import ACCESS_LOG_ACTION
from exactdocs.identity.dtos import AccessLogPage, ListAccessLogQuery, ListLibraryAccessLogQuery
from exactdocs.identity.errors import NotAnOperatorError
from exactdocs.identity.models import AccessChange, AccessLogFilter, AccountId
from exactdocs.identity.use_cases._libraries._sharing import Sharing
from exactdocs_kernel import Sort


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibraryAccessLogUseCase:
    """Implements ``ports.driving.ListLibraryAccessLog``."""

    sharing: Sharing
    """Who may read a library's access, and how the log reads."""

    async def __call__(self, query: ListLibraryAccessLogQuery) -> AccessLogPage:
        """Read a page of the library's access log, if the caller is an admin of it.

        The role is checked first: a caller who may not read the log gets no page and no count.

        Args:
            query: The caller, the library, the filters and the page.

        Returns:
            The page, its next cursor and how many events match.
        """
        library = query.library.casefold()
        await self.sharing.caller_role(query.caller_id, library)
        caller = await self.sharing.accounts.get_by_id(AccountId(query.caller_id))
        since = None
        if caller is None or not caller.is_operator:
            deleted = AccessLogFilter(
                library=library, changes=frozenset({AccessChange.LIBRARY_DELETED})
            )
            newest = Sort(field="at", descending=True)
            last = await self.sharing.log.search(deleted, sort=newest, after=None, limit=1)
            since = last[0].id if last else None
        where = await self.sharing.log_filter(query, library=library, newer_than=since)
        return await self.sharing.log_page(
            where, sort=query.sort, limit=query.limit, cursor=query.cursor, offset=query.offset
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ListAccessLogUseCase:
    """Implements ``ports.driving.ListAccessLog``."""

    sharing: Sharing
    """How the log reads, people by their names."""

    async def __call__(self, query: ListAccessLogQuery) -> AccessLogPage:
        """Read a page of the access log of every library, if the caller is an operator.

        Args:
            query: The caller, the filters and the page.

        Returns:
            The page, its next cursor and how many events match.

        Raises:
            NotAnOperatorError: The caller is not an enabled instance operator.
        """
        caller = await self.sharing.accounts.get_by_id(AccountId(query.caller_id))
        if caller is None or caller.is_disabled or not caller.is_operator:
            raise NotAnOperatorError(ACCESS_LOG_ACTION)
        library = None if query.library is None else query.library.casefold()
        where = await self.sharing.log_filter(query, library=library)
        return await self.sharing.log_page(
            where, sort=query.sort, limit=query.limit, cursor=query.cursor, offset=query.offset
        )
