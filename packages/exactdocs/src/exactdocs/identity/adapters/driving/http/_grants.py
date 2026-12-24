"""Who holds a role on a library, its access log and its transfer."""

from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from exactdocs.identity.adapters.driving.http._callers import CurrentCaller
from exactdocs.identity.dtos import (
    AccessLogPage,
    AccountSummary,
    GrantLibraryRoleCommand,
    GrantListQuery,
    LibraryAccessLogQuery,
    LibraryGrantList,
    LibraryGrantRequest,
    LibraryGrants,
    LibraryTransferRequest,
    ListLibraryAccessLogQuery,
    ListLibraryGrantsQuery,
    RevokeLibraryRoleCommand,
    TransferLibraryCommand,
)
from exactdocs.identity.ports.driving import (
    GrantLibraryRole,
    ListLibraryAccessLog,
    ListLibraryGrants,
    RevokeLibraryRole,
    TransferLibrary,
)


def build_grants_router(
    *,
    list_grants: ListLibraryGrants,
    grant_role: GrantLibraryRole,
    revoke_role: RevokeLibraryRole,
    list_access_log: ListLibraryAccessLog,
    transfer: TransferLibrary,
    caller: CurrentCaller,
    require_library: Callable[[str], Awaitable[None]],
) -> APIRouter:
    """Expose ``/libraries/{owner}/{repo}/grants``, ``.../transfer`` and ``.../access-log``.

    Who holds which role, handing the library over, and who changed its access and when.

    Every route needs the ``admin`` role on the library (an instance operator holds it on all of
    them). Giving or taking the ``admin`` role, and handing the library over, needs the
    ``creator`` role. A session or an API token may call them: a token acts as its account.

    Args:
        list_grants: The driving port that lists the grants.
        grant_role: The driving port that gives a role.
        revoke_role: The driving port that takes a role away.
        list_access_log: The driving port that reads the library's access log.
        transfer: The driving port that hands a library over to a new creator.
        caller: The dependency that names the calling account.
        require_library: Verifies live catalog presence and credential read access.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"], dependencies=[Depends(caller)])
    account = Annotated[AccountSummary, Depends(caller)]

    @router.get("/libraries/{owner}/{repo}/grants", name="list_library_grants")
    async def get_grants(
        owner: str, repo: str, who: account, query: Annotated[GrantListQuery, Query()]
    ) -> LibraryGrantList:
        """List who holds a role on the library: users first, then groups. Library admins only.

        A page at a time; filter with `q`, `kind` and `role`, order with `sort`; `total` counts
        every match.

        Args:
            owner: The library's owner segment.
            repo: The library's repository segment.
            who: The caller.
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page of grants, its next cursor and the total.
        """
        await require_library(f"/{owner}/{repo}")
        return await list_grants(
            ListLibraryGrantsQuery(
                caller_id=who.id,
                library=f"/{owner}/{repo}",
                **query.model_dump(exclude_unset=True),
            )
        )

    @router.put("/libraries/{owner}/{repo}/grants", name="grant_library_role")
    async def put_grant(
        owner: str, repo: str, request: LibraryGrantRequest, who: account
    ) -> LibraryGrants:
        """Give a user or a group a role on the library, replacing the role they had.

        Needs the `admin` role on the library, and `creator` to give or change `admin`. A
        group is named as stored (with the provider's prefix). The creator's role is never
        changed here.

        Args:
            owner: The library's owner segment.
            repo: The library's repository segment.
            request: Whom to give a role, and which.
            who: The caller.

        Returns:
            The library's grants now.
        """
        await require_library(f"/{owner}/{repo}")
        return await grant_role(
            GrantLibraryRoleCommand(
                caller_id=who.id, library=f"/{owner}/{repo}", **request.model_dump()
            )
        )

    @router.delete(
        "/libraries/{owner}/{repo}/grants/{kind}/{subject:path}", name="revoke_library_role"
    )
    async def delete_grant(
        owner: str, repo: str, kind: Literal["user", "group"], subject: str, who: account
    ) -> LibraryGrants:
        """Take a role away from a user or a group. Needs `admin`, and `creator` for an admin's.

        Args:
            owner: The library's owner segment.
            repo: The library's repository segment.
            kind: `user` or `group`.
            subject: The username or the group's name.
            who: The caller.

        Returns:
            The library's grants now.
        """
        await require_library(f"/{owner}/{repo}")
        return await revoke_role(
            RevokeLibraryRoleCommand(
                caller_id=who.id, library=f"/{owner}/{repo}", kind=kind, subject=subject
            )
        )

    @router.post("/libraries/{owner}/{repo}/transfer", name="transfer_library")
    async def post_transfer(
        owner: str, repo: str, request: LibraryTransferRequest, who: account
    ) -> LibraryGrants:
        """Hand the library over to another user: they become its creator.

        Only the library's `creator` (or an operator) may. The creator before stays an `admin`
        of the library. A user who is already the creator is a 422 `invalid_grant`.

        Args:
            owner: The library's owner segment.
            repo: The library's repository segment.
            request: The new creator.
            who: The caller.

        Returns:
            The library's grants now.
        """
        await require_library(f"/{owner}/{repo}")
        return await transfer(
            TransferLibraryCommand(
                caller_id=who.id, library=f"/{owner}/{repo}", **request.model_dump()
            )
        )

    @router.get("/libraries/{owner}/{repo}/access-log", name="list_library_access_log")
    async def get_access_log(
        owner: str, repo: str, who: account, query: Annotated[LibraryAccessLogQuery, Query()]
    ) -> AccessLogPage:
        """List who changed the library's access, how and when, newest first. Library admins only.

        Its creation, grants (a new role, or another one), revocations and ownership transfers,
        each with who made it and when. Operators see every event under the library's ID;
        anyone else only those since it was last removed. Filter with `change`, `actor`,
        `subject`, `at_after` and `at_before`, and order with `sort`; `total` counts every
        match.

        Args:
            owner: The library's owner segment.
            repo: The library's repository segment.
            who: The caller.
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page of events, its next cursor and the total.
        """
        await require_library(f"/{owner}/{repo}")
        return await list_access_log(
            ListLibraryAccessLogQuery(
                caller_id=who.id,
                library=f"/{owner}/{repo}",
                **query.model_dump(exclude_unset=True),
            )
        )

    return router
