"""The operators' routes of the release check."""

from fastapi import APIRouter

from exactdocs.bootstrap.serving.release_check._check import ReleaseCheck
from exactdocs.bootstrap.serving.release_check._command import ReleaseCheckIn
from exactdocs.bootstrap.serving.release_check._report import ReleaseCheckOut


def build_release_router(*, check: ReleaseCheck) -> APIRouter:
    """The operators' routes of the release check (the caller adds the operator check).

    Args:
        check: The release check.

    Returns:
        ``GET`` and ``PUT /instance/release-check``.
    """
    router = APIRouter(prefix="/instance", tags=["instance"])

    @router.get("/release-check", name="get_release_check")
    async def get_release_check() -> ReleaseCheckOut:
        """Say whether the release check is on, and the latest release it found. Operators only.

        Returns:
            The running version, the latest stable release, and whether it is newer.
        """
        return await check.report()

    @router.put("/release-check", name="set_release_check")
    async def set_release_check(command: ReleaseCheckIn) -> ReleaseCheckOut:
        """Switch the release check on or off. Operators only.

        Refused (409 `release_check_configured`) when `update_check` is set in the configuration.
        Switching it on asks PyPI at once when the last request is a day old.

        Args:
            command: On or off.

        Returns:
            The release check after the switch.
        """
        return await check.switch(enabled=command.enabled)

    return router
