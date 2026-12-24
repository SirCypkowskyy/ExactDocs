"""The routes that list a library's versions and pin the default one."""

from typing import Annotated

from fastapi import APIRouter, Query

from exactdocs.catalog.dtos import (
    DefaultVersionPin,
    LibraryDetail,
    ListVersionsQuery,
    PinDefaultVersionCommand,
    VersionList,
    VersionListQuery,
)
from exactdocs.catalog.ports.driving import (
    ListVersions,
    PinDefaultVersion,
)


def versions_router(list_versions: ListVersions) -> APIRouter:
    """Build the route that lists a library's versions.

    Args:
        list_versions: Lists a library's versions.

    Returns:
        The router.
    """
    router = APIRouter(tags=["catalog"])

    @router.get("/{owner}/{repo}/versions")
    async def list_all_versions(
        owner: str, repo: str, query: Annotated[VersionListQuery, Query()]
    ) -> VersionList:
        """List a library's versions, sorted by ref unless told, a page at a time.

        Filter with `q`, `kind`, `origin`, `imported_after` and `imported_before`; `total` counts
        every match.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page, its next cursor and the total.
        """
        return await list_versions(
            ListVersionsQuery(id=f"/{owner}/{repo}", **query.model_dump(exclude_unset=True))
        )

    return router


def default_router(pin_default_version: PinDefaultVersion) -> APIRouter:
    """Build the routes that pin and unpin a library's default version (LIB-10).

    Args:
        pin_default_version: Pins or unpins the default version.

    Returns:
        The router.
    """
    router = APIRouter(tags=["catalog"])

    @router.put("/{owner}/{repo}/default-version")
    async def pin_default(owner: str, repo: str, pin: DefaultVersionPin) -> LibraryDetail:
        """Pin the default version: `/owner/repo` keeps meaning `ref` when higher tags arrive.

        `ref` must be an imported version (404 otherwise). Removing that version unpins.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            pin: The version to pin.

        Returns:
            The library as it is now.
        """
        return await pin_default_version(
            PinDefaultVersionCommand(library=f"/{owner}/{repo}", ref=pin.ref)
        )

    @router.delete("/{owner}/{repo}/default-version")
    async def unpin_default(owner: str, repo: str) -> LibraryDetail:
        """Unpin the default version: it follows the default-version rule again.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.

        Returns:
            The library as it is now.
        """
        return await pin_default_version(PinDefaultVersionCommand(library=f"/{owner}/{repo}"))

    return router
