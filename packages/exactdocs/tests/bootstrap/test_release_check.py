"""The release check (#736): PEP 440 comparison, the daily cadence, pre-releases, the switch."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from exactdocs.bootstrap.serving.release_check import (
    ReleaseCheck,
    ReleaseCheckConfiguredError,
    newer,
    release_check_table,
)

START = datetime(2026, 12, 2, 9, tzinfo=UTC)


@pytest.fixture
async def engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'check.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(release_check_table.metadata.create_all)
    yield engine
    await engine.dispose()


class Source:
    """PyPI's JSON answer for the package, counting the requests."""

    def __init__(self, latest: str) -> None:
        self.latest = latest
        self.asked = 0
        self.now = START

    def transport(self) -> httpx2.AsyncBaseTransport:
        def answer(_: httpx2.Request) -> httpx2.Response:
            self.asked += 1
            return httpx2.Response(200, json={"info": {"version": self.latest}})

        return httpx2.MockTransport(answer)

    def check(self, engine: AsyncEngine, *, configured: bool | None = True) -> ReleaseCheck:
        return ReleaseCheck(
            engine=engine,
            configured=configured,
            transport=self.transport,
            source="https://pypi.test/pypi/exactdocs/json",
            running="0.11.0",
            now=lambda: self.now,
        )


@pytest.mark.parametrize(
    ("running", "latest", "offered"),
    [
        ("0.11.0", "0.12.0", True),
        ("0.12.0rc1", "0.12.0", True),
        ("0.12.0", "0.12.0", False),
        ("0.13.0", "0.12.0", False),  # a build newer than the latest release
        ("0.11.1.dev3+g1a2b3c4", "0.12.0", False),  # a development build
        ("0.11.0+local", "0.12.0", False),
        ("0.11.0", "0.13.0rc1", False),  # pre-releases are never offered
        ("0.11.0", None, False),
        ("0.11.0", "not a version", False),
    ],
)
def test_only_a_newer_stable_release_is_offered(
    running: str, latest: str | None, offered: bool
) -> None:
    assert newer(running, latest) is offered


async def test_asks_at_most_once_a_day(engine: AsyncEngine) -> None:
    source = Source("0.12.0")
    check = source.check(engine)
    await check.once()
    source.now += timedelta(hours=23)
    await check.once()
    assert source.asked == 1
    # A restart (a new check on the same database) does not ask again either.
    await source.check(engine).once()
    assert source.asked == 1
    source.now += timedelta(hours=1)
    await check.once()
    assert source.asked == 2
    report = await check.report()
    assert (report.latest, report.update_available) == ("0.12.0", True)


async def test_a_pre_release_answer_is_not_kept(engine: AsyncEngine) -> None:
    source = Source("0.13.0rc1")
    check = source.check(engine)
    await check.once()
    report = await check.report()
    assert source.asked == 1
    assert (report.latest, report.update_available) == (None, False)


async def test_off_asks_nothing_and_reports_nothing(engine: AsyncEngine) -> None:
    source = Source("0.12.0")
    check = source.check(engine, configured=None)
    await check.once()
    report = await check.report()
    assert source.asked == 0
    assert (report.enabled, report.configured, report.latest) == (False, False, None)


async def test_the_web_ui_switch_is_kept_and_asks_at_once(engine: AsyncEngine) -> None:
    source = Source("0.12.0")
    report = await source.check(engine, configured=None).switch(enabled=True)
    assert source.asked == 1
    assert report.enabled
    assert report.latest == "0.12.0"
    switched_off = await source.check(engine, configured=None).switch(enabled=False)
    assert (switched_off.enabled, switched_off.latest) == (False, None)


async def test_the_configuration_wins_over_the_web_ui(engine: AsyncEngine) -> None:
    source = Source("0.12.0")
    with pytest.raises(ReleaseCheckConfiguredError):
        await source.check(engine, configured=False).switch(enabled=True)
    assert source.asked == 0
