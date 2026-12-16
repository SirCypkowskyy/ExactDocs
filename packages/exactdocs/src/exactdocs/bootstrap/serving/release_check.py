"""The release check (#736): tell operators when a newer stable ExactDocs release exists.

Off by default: with it off, nothing is asked of anyone. ``update_check`` in the settings
(``EXACTDOCS_UPDATE_CHECK``, ``update_check`` in ``exactdocs.toml``) switches it on or off for
good; unset, an operator switches it in the web UI, and the choice is kept in the database so
every process of the instance follows it.

When on, a server asks PyPI's JSON API for the package's latest version at most once a day (the
time of the last request is kept in the database, so restarts and other processes do not ask
again), through the instance's outbound proxy and CA bundle (``routed_transport``, as every other
outbound client), with a 5-second timeout and no header but ``User-Agent: ExactDocs/<version>``.
A failure is logged at ``INFO`` and changes nothing. Versions are compared as PEP 440 versions:
a development or local build, and a build newer than the latest release, show nothing, and a
pre-release is never offered.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx2
from fastapi import APIRouter
from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Boolean, Column, Integer, MetaData, Table, Text, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs import __version__
from exactdocs.bootstrap.cancellation import being_cancelled
from exactdocs.bootstrap.serving.constants import (
    RELEASE_CHECK_EVERY,
    RELEASE_CHECK_POLL_SECONDS,
    RELEASE_CHECK_STOP_SECONDS,
    RELEASE_CHECK_TIMEOUT,
    RELEASE_NOTES,
    RELEASE_SOURCE,
)
from exactdocs_kernel import ConflictError

logger = logging.getLogger(__name__)

release_check_table = Table(
    "bootstrap_release_check",
    MetaData(),
    Column("id", Integer, primary_key=True),  # always 1: one row for the instance
    Column("enabled", Boolean),  # the web UI's switch; NULL: never switched
    Column("latest", Text),  # the latest stable release PyPI named
    Column("checked_at", Text),  # ISO 8601 with offset: the last request, answered or not
)


class ReleaseCheckConfiguredError(ConflictError):
    """``update_check`` is set in the configuration: the web UI cannot switch it."""

    code = "release_check_configured"

    def __init__(self) -> None:
        """Say where the switch is."""
        super().__init__(
            "the release check is switched by update_check in the configuration "
            "(EXACTDOCS_UPDATE_CHECK or exactdocs.toml); change it there"
        )


class ReleaseCheckIn(BaseModel):
    """Switch the release check on or off."""

    model_config = ConfigDict(use_attribute_docstrings=True, extra="forbid")

    enabled: bool
    """On: the server asks PyPI for the latest release, at most once a day."""


class ReleaseCheckOut(BaseModel):
    """The release check: whether it is on, and the release it knows of."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    enabled: bool
    """Whether the server asks PyPI for the latest release (at most once a day)."""
    configured: bool
    """`update_check` is set in the configuration, which the web UI cannot change."""
    running: str
    """The ExactDocs version serving."""
    latest: str | None
    """The latest stable release the check found; null while it is off or has not found one."""
    update_available: bool
    """`latest` is newer than the running version (never for a development build)."""
    release_notes: str | None
    """The release notes of `latest`, when it is newer."""
    checked_at: datetime | None
    """When the check last asked, answered or not."""


def newer(running: str, latest: str | None) -> bool:
    """Whether a release is worth offering to a server that runs ``running``.

    Args:
        running: The version serving.
        latest: The latest release known, if any.

    Returns:
        True when ``latest`` is a stable release newer than ``running``, and ``running`` is no
        development or local build.
    """
    if latest is None:
        return False
    try:
        here, there = Version(running), Version(latest)
    except InvalidVersion:
        return False
    if here.is_devrelease or here.local is not None or there.is_prerelease:
        return False
    return there > here


@dataclass(frozen=True, slots=True, kw_only=True)
class _State:
    """The stored row."""

    enabled: bool | None = None
    """The web UI's switch."""
    latest: str | None = None
    """The latest stable release found."""
    checked_at: datetime | None = None
    """The last request."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseCheck:
    """Asks for the latest release when due, and says what it found."""

    engine: AsyncEngine
    """The database that keeps the switch and the last answer."""
    configured: bool | None
    """``update_check`` from the settings; ``None``: the web UI's switch decides."""
    transport: Callable[[], httpx2.AsyncBaseTransport]
    """Makes the transport of a request: the instance's ``routed_transport``."""
    source: str = RELEASE_SOURCE
    """The URL asked (tests: a stand-in)."""
    running: str = __version__
    """The version serving."""
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    """The time."""

    async def _read(self) -> _State:
        """Read the stored row.

        Returns:
            It, or the defaults before the first write.
        """
        async with self.engine.connect() as connection:
            row = (await connection.execute(select(release_check_table))).first()
        if row is None:
            return _State()
        checked = None if row.checked_at is None else datetime.fromisoformat(row.checked_at)
        return _State(enabled=row.enabled, latest=row.latest, checked_at=checked)

    async def _write(self, **values: bool | str | None) -> None:
        """Write columns of the row, making it first when there is none.

        Args:
            **values: The columns to set.
        """
        async with self.engine.begin() as connection:
            updated = await connection.execute(
                release_check_table.update().where(release_check_table.c.id == 1).values(values)
            )
            if updated.rowcount == 0:
                await connection.execute(release_check_table.insert().values(id=1, **values))

    def _on(self, state: _State) -> bool:
        """Whether the check is on.

        Args:
            state: The stored row.

        Returns:
            The configuration's answer, else the web UI's, else off.
        """
        return self.configured if self.configured is not None else bool(state.enabled)

    async def report(self) -> ReleaseCheckOut:
        """Say whether the check is on and what it found.

        Returns:
            The report; no latest release while the check is off.
        """
        state = await self._read()
        enabled = self._on(state)
        latest = state.latest if enabled else None
        available = newer(self.running, latest)
        return ReleaseCheckOut(
            enabled=enabled,
            configured=self.configured is not None,
            running=self.running,
            latest=latest,
            update_available=available,
            release_notes=RELEASE_NOTES.format(version=latest) if available else None,
            checked_at=state.checked_at,
        )

    async def switch(self, *, enabled: bool) -> ReleaseCheckOut:
        """Switch the check from the web UI; switching it on asks at once when due.

        Args:
            enabled: On or off.

        Returns:
            The report after the switch.

        Raises:
            ReleaseCheckConfiguredError: ``update_check`` is set in the configuration.
        """
        if self.configured is not None:
            raise ReleaseCheckConfiguredError
        await self._write(enabled=enabled)
        await self.once()
        return await self.report()

    async def once(self) -> None:
        """Ask for the latest release if the check is on and the last request is a day old."""
        state = await self._read()
        now = self.now()
        due = state.checked_at is None or now - state.checked_at >= timedelta(
            seconds=RELEASE_CHECK_EVERY
        )
        if not (self._on(state) and due):
            return
        latest = await self._ask()
        await self._write(latest=latest or state.latest, checked_at=now.isoformat())

    async def _ask(self) -> str | None:
        """Ask the source for the latest stable release.

        Returns:
            Its version, or ``None`` when the source could not be asked, or named a
            pre-release or no valid version (logged once, at ``INFO``).
        """
        host = urlsplit(self.source).netloc
        try:
            async with httpx2.AsyncClient(
                transport=self.transport(),
                timeout=RELEASE_CHECK_TIMEOUT,
                headers={"User-Agent": f"ExactDocs/{self.running}"},
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.get(self.source)
                response.raise_for_status()
                version = str(response.json()["info"]["version"])
            if Version(version).is_prerelease:
                return None
        except (httpx2.HTTPError, ValueError, KeyError, TypeError) as error:
            logger.info(
                "the release check could not ask %s for the latest release: %s", host, error
            )
            return None
        return version

    async def run(self) -> None:
        """Ask when due, then look again every hour, until cancelled."""
        while True:
            try:
                await self.once()
            except Exception:
                if being_cancelled():  # the error replaced the server's stop: stop all the same
                    raise
                logger.warning("the release check failed; it tries again later", exc_info=True)
            await asyncio.sleep(RELEASE_CHECK_POLL_SECONDS)


@asynccontextmanager
async def checking(check: ReleaseCheck) -> AsyncGenerator[None]:
    """Run the release check in the background while the block runs.

    Args:
        check: The release check.

    Yields:
        Nothing: the block runs while the check goes on.
    """
    task = asyncio.create_task(check.run())
    try:
        yield
    finally:
        task.cancel()
        # Bounded: a request in flight must not hold the server's stop.
        done, _ = await asyncio.wait({task}, timeout=RELEASE_CHECK_STOP_SECONDS)
        if not done:
            logger.warning("the release check did not stop in time; the server stops without it")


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
