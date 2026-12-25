"""Routes that remove a version or a library."""

from fastapi import APIRouter, HTTPException

from exactdocs.ingestion.dtos import RemovalResult, RemoveLibraryCommand, RemoveVersionCommand
from exactdocs.ingestion.ports.driving import RemoveLibrary, RemoveVersion


def removal_router(remove_version: RemoveVersion, remove_library: RemoveLibrary) -> APIRouter:
    """Build the DELETE routes for a version and for a whole library.

    Args:
        remove_version: Removes a version.
        remove_library: Removes a library.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])

    @router.delete("/libraries/{owner}/{repo}", name="remove_library")
    async def remove_whole_library(owner: str, repo: str) -> RemovalResult:
        """Remove a library and all its versions at once; a job frees the content.

        Refused with 409 `import_in_progress` while an import of the library is queued or running.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            What was removed and the job that frees the content.
        """
        return await remove_library(RemoveLibraryCommand(library=f"/{owner}/{repo}"))

    # The ref comes last because it may contain slashes (`release/1.4`), as in the catalog's GET.
    @router.delete("/libraries/{owner}/{repo}/versions/{ref:path}", name="remove_version")
    async def remove_one_version(owner: str, repo: str, ref: str) -> RemovalResult:
        """Remove one version everywhere at once; a job frees the content nothing else uses.

        Refused with 409 `import_in_progress` while an import of that version is queued or
        running. Removing the default version moves the default; removing the last leaves the
        library without versions.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            ref: The version's ref; it may hold slashes.

        Returns:
            What was removed, the default version now and the job that frees the content.

        Raises:
            HTTPException: 404 for a ref that ends with a slash: another URL.
        """
        if ref.endswith("/"):  # `/versions/v1.4.0/` is another URL, not a malformed ref
            raise HTTPException(status_code=404)
        return await remove_version(RemoveVersionCommand(library=f"/{owner}/{repo}", ref=ref))

    return router
