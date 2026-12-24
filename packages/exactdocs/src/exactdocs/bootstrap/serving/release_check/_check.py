"""The release check, and running it in the background."""

import asyncio
import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx2
from packaging.version import Version
from sqlalchemy import select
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
from exactdocs.bootstrap.serving.release_check._errors import ReleaseCheckConfiguredError
from exactdocs.bootstrap.serving.release_check._report import ReleaseCheckOut
from exactdocs.bootstrap.serving.release_check._state import State
from exactdocs.bootstrap.serving.release_check._table import release_check_table
from exactdocs.bootstrap.serving.release_check._versions import newer

logger = logging.getLogger(__name__)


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

    async def _read(self) -> State:
        """Read the stored row.

        Returns:
            It, or the defaults before the first write.
        """
        async with self.engine.connect() as connection:
            row = (await connection.execute(select(release_check_table))).first()
        if row is None:
            return State()
        checked = None if row.checked_at is None else datetime.fromisoformat(row.checked_at)
        return State(enabled=row.enabled, latest=row.latest, checked_at=checked)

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

    def _on(self, state: State) -> bool:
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
