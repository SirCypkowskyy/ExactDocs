"""Adapter contract: every ``GitHubAppStore`` behaves the same; the SQL one seals the app."""

import asyncio
import dataclasses
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from databases import SQL_BACKENDS
from exactdocs.bootstrap.secrets.box import FernetSecretBox
from exactdocs.bootstrap.secrets.constants import CREDENTIALS_KEY_PURPOSE, GITHUB_APP_PURPOSE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import migrate, open_database
from exactdocs.ingestion.adapters.driven.memory import InMemoryGitHubAppStore
from exactdocs.ingestion.adapters.driven.sqlite import SqliteGitHubAppStore
from exactdocs.ingestion.errors import (
    InvalidGitHubAppError,
)
from exactdocs.ingestion.kinds import GitHubAppProblem
from exactdocs.ingestion.models import (
    GitHubAppRegistration,
    GitHubAppSetup,
    StoredGitHubApps,
    github_address,
)
from exactdocs.ingestion.ports.driven import GitHubAppStore

T0 = datetime(2026, 12, 30, 9, 0, 0, 123456, tzinfo=UTC)
KEY = "k" * 40
APP = GitHubAppRegistration(
    base_url="https://github.com",
    client_id="Iv23li",
    private_key="-----BEGIN RSA PRIVATE KEY-----\nc2VjcmV0\n-----END RSA PRIVATE KEY-----\n",
    name="Docs reader",
    page="https://github.com/apps/docs-reader",
)
SETUP = GitHubAppSetup(
    state_hash="abc", owner="1:def", base_url="https://github.com", created_at=T0
)


@dataclasses.dataclass
class Ticking:
    """A clock that never says the same time twice."""

    at: datetime = T0

    def now(self) -> datetime:
        self.at += timedelta(seconds=1)
        return self.at


def box(purpose: bytes = GITHUB_APP_PURPOSE) -> FernetSecretBox:
    return FernetSecretBox.from_secret(KEY, purpose=purpose)


@pytest.fixture(params=["memory", *SQL_BACKENDS])
async def store(request: pytest.FixtureRequest) -> AsyncIterator[GitHubAppStore]:
    if request.param == "memory":
        yield InMemoryGitHubAppStore()
        return
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    engine = open_database(Settings())
    await migrate(engine)
    yield SqliteGitHubAppStore(engine=engine, box=box(), clock=Ticking())
    await engine.dispose()


async def test_every_app_is_kept_until_it_is_forgotten(store: GitHubAppStore) -> None:
    assert await store.load() == StoredGitHubApps()

    other = dataclasses.replace(APP, client_id="Iv23another", owner="umbrella")
    await store.save(APP)
    await store.save(other)
    assert await store.load() == StoredGitHubApps(apps=(APP, other))  # as they were connected
    renewed = dataclasses.replace(APP, private_key="another key")
    await store.save(renewed)
    assert await store.load() == StoredGitHubApps(apps=(renewed, other))

    await store.delete(APP.client_id)
    await store.delete(APP.client_id)
    assert await store.load() == StoredGitHubApps(apps=(other,))


async def test_a_creation_is_taken_once_also_at_the_same_time(store: GitHubAppStore) -> None:
    await store.add_setup(SETUP, expired_before=T0 - timedelta(hours=1))

    taken = await asyncio.gather(store.take_setup("abc"), store.take_setup("abc"))

    assert sorted(taken, key=bool) == [None, SETUP]
    assert await store.take_setup("unknown") is None


async def test_expired_creations_are_forgotten_when_another_starts(store: GitHubAppStore) -> None:
    await store.add_setup(SETUP, expired_before=T0 - timedelta(hours=1))
    later = dataclasses.replace(SETUP, state_hash="new", created_at=T0 + timedelta(hours=2))

    await store.add_setup(later, expired_before=T0 + timedelta(hours=1))

    assert await store.take_setup("abc") is None
    assert await store.take_setup("new") == later


async def test_the_app_is_sealed_under_its_own_purpose() -> None:
    engine = open_database(Settings())
    await migrate(engine)
    await SqliteGitHubAppStore(engine=engine, box=box(), clock=Ticking()).save(APP)
    async with engine.connect() as connection:
        row = str((await connection.execute(text("SELECT * FROM ingestion_github_apps"))).all())

    assert "PRIVATE KEY" not in row
    assert APP.name not in row
    another = SqliteGitHubAppStore(engine=engine, box=box(CREDENTIALS_KEY_PURPOSE), clock=Ticking())
    assert await another.load() == StoredGitHubApps(unreadable=(APP.client_id,))
    await engine.dispose()


def test_the_key_is_not_shown() -> None:
    assert "c2VjcmV0" not in repr(APP)


@pytest.mark.parametrize(
    ("typed", "address"),
    [
        ("https://github.com", "https://github.com"),
        (" https://GitHub.com/ ", "https://github.com"),
        ("https://github.corp.example:8443/", "https://github.corp.example:8443"),
        ("http://127.0.0.1:3000", "http://127.0.0.1:3000"),
        ("http://[::1]:3000", "http://[::1]:3000"),
    ],
)
def test_a_github_address_is_its_scheme_and_host(typed: str, address: str) -> None:
    assert github_address(typed) == address


@pytest.mark.parametrize(
    "typed",
    [
        "github.com",
        "http://github.com",
        "ftp://github.com",
        "https://",
        "https://github.com/acme",
        "https://github.com?x=1",
        "https://me@github.com",
        "https://github.com:port",
        "https://[github.com",
    ],
)
def test_any_other_address_is_refused_without_repeating_it(typed: str) -> None:
    with pytest.raises(InvalidGitHubAppError) as refused:
        github_address(typed)

    assert str(refused.value) == GitHubAppProblem.ADDRESS.value
