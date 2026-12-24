"""The router of ``/libraries``: a library's own routes, then those of what it holds."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from exactdocs.catalog.adapters.driving.http._articles import articles_router
from exactdocs.catalog.adapters.driving.http._files import asset_router, logo_router
from exactdocs.catalog.adapters.driving.http._versions import default_router, versions_router
from exactdocs.catalog.dtos import (
    GetLibraryQuery,
    LibraryDetail,
    LibraryList,
    LibraryPatch,
    ListLibrariesQuery,
    ResolvedVersion,
    ResolveVersionQuery,
    UpdateLibraryCommand,
)
from exactdocs.catalog.ports.driving import (
    GetArticle,
    GetAsset,
    GetLibrary,
    GetLogo,
    ListArticles,
    ListLibraries,
    ListTags,
    ListVersions,
    PinDefaultVersion,
    ResolveRenamedPath,
    ResolveVersion,
    UpdateLibrary,
)


def build_router(
    *,
    list_libraries: ListLibraries,
    get_library: GetLibrary,
    resolve_version: ResolveVersion,
    list_versions: ListVersions,
    list_articles: ListArticles,
    list_tags: ListTags,
    get_article: GetArticle,
    resolve_renamed_path: ResolveRenamedPath,
    get_asset: GetAsset,
    update_library: UpdateLibrary,
    pin_default_version: PinDefaultVersion,
    get_logo: GetLogo,
) -> APIRouter:
    """Expose the catalog's driving ports under ``/libraries``.

    Args:
        list_libraries: Lists the libraries, a page at a time.
        get_library: Reads one library.
        resolve_version: Resolves a library ID with a ref.
        list_versions: Lists a library's versions.
        list_articles: Lists a version's articles.
        list_tags: Lists a version's tags.
        get_article: Reads one article.
        resolve_renamed_path: Follows a path across a version's renames.
        get_asset: Reads one image.
        update_library: Sets a library's title or description.
        pin_default_version: Pins or unpins a library's default version.
        get_logo: Reads a library's logo.

    Returns:
        The router.
    """
    router = APIRouter(prefix="/libraries", tags=["catalog"])
    router.include_router(asset_router(get_asset))
    router.include_router(logo_router(get_logo))
    router.include_router(default_router(pin_default_version))
    router.include_router(versions_router(list_versions))

    @router.get("")
    async def list_all(query: Annotated[ListLibrariesQuery, Query()]) -> LibraryList:
        """List the libraries the caller may read, a page at a time; sort by ID unless told.

        Filter with `q`, `has_versions`, `ai_enabled`, `sync_state` (the state of the library's
        newest import job), `updated_after` and `updated_before`; `total` counts every match
        (never a library hidden from the caller).

        Args:
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page, with its next cursor and the total.
        """
        return await list_libraries(query)

    # Library IDs are `/owner/repo`; the ref comes last because it may contain slashes
    # (`release/1.4`) and the server decodes `%2F` before routing.
    @router.get("/{owner}/{repo}")
    async def get_one(owner: str, repo: str) -> LibraryDetail:
        """Read a library: its settings, every imported version and its default version.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.

        Returns:
            The library.
        """
        return await get_library(GetLibraryQuery(id=f"/{owner}/{repo}"))

    @router.patch("/{owner}/{repo}")
    async def update_one(owner: str, repo: str, patch: LibraryPatch) -> LibraryDetail:
        """Set the title and/or description; an edited field is no longer taken from the README.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            patch: The fields to change.

        Returns:
            The library as it is now.
        """
        return await update_library(
            UpdateLibraryCommand(id=f"/{owner}/{repo}", **patch.model_dump(exclude_unset=True))
        )

    @router.get("/{owner}/{repo}/versions/{ref:path}")
    async def get_version(owner: str, repo: str, ref: str) -> ResolvedVersion:
        """Resolve an exact ref (or a unique short commit SHA) of a library to its version.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            ref: The ref; it may contain `/`.

        Returns:
            The version.

        Raises:
            HTTPException: A 404 for a ref ending in `/`.
        """
        if ref.endswith("/"):  # `/versions/v1.4.0/` is another URL, not a malformed ref
            raise HTTPException(status_code=404)
        return await resolve_version(ResolveVersionQuery(id=f"/{owner}/{repo}/{ref}"))

    router.include_router(
        articles_router(
            list_articles=list_articles,
            list_tags=list_tags,
            get_article=get_article,
            resolve_renamed_path=resolve_renamed_path,
        )
    )
    return router
