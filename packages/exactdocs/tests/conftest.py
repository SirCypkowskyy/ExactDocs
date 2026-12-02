import os
from collections.abc import Generator, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

import full_collections
import integration
import library_caches
from databases import (
    LIBSQL_DATABASE_URL,
    SECRET_KEY,
    PostgresDatabase,
    empty_libsql_database,
    libsql_database_url,
    postgres_database,
)
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.catalog.adapters.driven.sqlite import SqliteLibraryRepository
from exactdocs.catalog.models import (
    HostKind,
    Library,
    LibraryId,
    RefKind,
    Version,
    VersionRef,
)
from exactdocs.identity.adapters.driven.sqlite import (
    SqliteAccountRepository,
    SqliteSessionRepository,
)
from exactdocs.identity.constants import SESSION_COOKIE
from exactdocs.identity.models import Account, AccountId, Role, Session, Username, hash_token
from fixture_repo import DocsRepo, served
from psycopg_guard import no_psycopg_connection_left_open
from sqlite_guard import no_connection_left_open

collect_ignore_glob = ["fixtures/coding_tasks/*"]
"""The stand-in coding tasks' workspace and hidden tests run in a sandbox, never in this suite."""

IMPORTED = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)


def _version(ref: str, kind: RefKind, sha: str) -> Version:
    return Version(
        ref=VersionRef(ref), kind=kind, commit_sha=sha.ljust(40, "0"), imported_at=IMPORTED
    )


# Shaped like the fixture docs repository (two tags and a branch); ExactDocs itself starts empty.
DEMO_LIBRARIES = [
    Library(
        id=LibraryId("/acme/payments"),
        title="Payments",
        description="Payment processing SDK",
        source_url="https://github.com/acme/payments",
        host=HostKind.GITHUB,
        default_branch=VersionRef("main"),
        versions=frozenset(
            {
                _version("v1.3.0", RefKind.TAG, "1a"),
                _version("v1.4.0", RefKind.TAG, "1b"),
                _version("main", RefKind.BRANCH, "1c"),
                _version("next", RefKind.BRANCH, "1d"),
            }
        ),
    ),
    Library(
        id=LibraryId("/acme/ledger"),
        title="Ledger",
        source_url="https://git.example.com/acme/ledger.git",
        host=HostKind.GIT,
        default_branch=VersionRef("main"),
        versions=frozenset({_version("main", RefKind.BRANCH, "2a")}),
    ),
]


DESELECTED = pytest.StashKey[int]()
"""How many integration tests this run left out (#507)."""


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        integration.OPTION,
        action="store_true",
        help="also run the integration tests: they need PostgreSQL or another service, or the "
        "network (or set EXACTDOCS_INTEGRATION=1; tests/fixtures/integration.py)",
    )


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption(integration.OPTION):
        os.environ[integration.VARIABLE] = "1"  # helpers and subprocesses see it too
    full_collections.defer()


def pytest_runtest_logfinish() -> None:
    full_collections.between_tests()  # after the test's teardown, before the next one starts


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    config.stash[DESELECTED] = integration.select(config, items)


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    if deselected := config.stash.get(DESELECTED, 0):
        terminalreporter.write_sep("=", integration.summary(deselected), yellow=True)


# An admin that can never sign in (the "hash" is not a hash): it only ends the setup state, so
# the `/api/v1` guard lets the tests through.
NOT_A_HASH = "not-a-hash"
PLACEHOLDER_ADMIN = Account(
    id=AccountId("00000000000000000000000000000001"),
    username=Username("admin"),
    password_hash=NOT_A_HASH,
    role=Role.ADMIN,
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)


# The admin is signed in with this session, planted directly (signing in would cost a hash).
DEMO_COOKIE = "demo-session-token"


@pytest.fixture
def on_postgres(monkeypatch: pytest.MonkeyPatch) -> Iterator[PostgresDatabase]:
    """Point ``Settings()`` at a new, empty PostgreSQL database for this test.

    Yields:
        The database; it is dropped afterwards.
    """
    with postgres_database() as database:
        monkeypatch.setenv("EXACTDOCS_DATABASE_URL", database.url)
        monkeypatch.setenv("EXACTDOCS_SECRET_KEY", SECRET_KEY)
        yield database


@pytest.fixture
def on_postgres_c(monkeypatch: pytest.MonkeyPatch) -> Iterator[PostgresDatabase]:
    """As ``on_postgres``, on a database created with ``LC_CTYPE`` and ``LC_COLLATE`` ``C``.

    Yields:
        The database; it is dropped afterwards.
    """
    with postgres_database(c_locale=True) as database:
        monkeypatch.setenv("EXACTDOCS_DATABASE_URL", database.url)
        monkeypatch.setenv("EXACTDOCS_SECRET_KEY", SECRET_KEY)
        yield database


@pytest.fixture
def on_pg_search(monkeypatch: pytest.MonkeyPatch) -> Iterator[PostgresDatabase]:
    """As ``on_postgres``, on a database with ParadeDB's ``pg_search`` installed.

    Yields:
        The database; it is dropped afterwards.
    """
    with postgres_database(pg_search=True) as database:
        monkeypatch.setenv("EXACTDOCS_DATABASE_URL", database.url)
        monkeypatch.setenv("EXACTDOCS_SECRET_KEY", SECRET_KEY)
        yield database


@pytest.fixture(autouse=True)
def frees_its_apps() -> Iterator[None]:
    """Drop the fastapi, fastmcp and uncalled_for caches of this test's apps (#672)."""
    yield
    library_caches.clear()


@pytest.fixture(autouse=True)
def closes_its_sqlite_connections() -> Iterator[None]:
    """Fail the test that leaves a SQLite connection open, not a later one (#300)."""
    with no_connection_left_open():
        yield


@pytest.fixture(autouse=True)
def closes_its_psycopg_connections() -> Iterator[None]:
    """Fail the test that leaves a PostgreSQL connection open, not a later one (#333)."""
    with no_psycopg_connection_left_open():
        yield


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Never touch the real data directory: every test starts on an empty one."""
    data_dir = tmp_path / "data"
    monkeypatch.setenv("EXACTDOCS_DATA_DIR", str(data_dir))
    monkeypatch.setenv("EXACTDOCS_JOB_POLL_SECONDS", "0.02")  # jobs start at once in tests
    monkeypatch.delenv("EXACTDOCS_DATABASE_URL", raising=False)
    return data_dir


@pytest.fixture(autouse=True)
def sqlite_cases_on_libsql(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, isolated_data_dir: Path
) -> None:
    """With ``EXACTDOCS_TEST_LIBSQL_DATABASE_URL``, run the SQLite cases on that libSQL server.

    A test whose parameters include ``"sqlite"`` (the persistence contract tests, parametrized on
    ``SQL_BACKENDS``) then gets an empty libSQL server as ``EXACTDOCS_DATABASE_URL`` (#474).
    Every other test is left as it is. Only in a run with the integration tests (#507): by
    default the SQLite cases stay on a file, whatever the variable says.

    Args:
        request: The test, for its parameters.
        monkeypatch: Sets the database URL for this test only.
        isolated_data_dir: Runs first: it clears ``EXACTDOCS_DATABASE_URL``.
    """
    del isolated_data_dir
    callspec = getattr(request.node, "callspec", None)
    if LIBSQL_DATABASE_URL is None or callspec is None or not integration.enabled():
        return
    if not any(value == "sqlite" for value in callspec.params.values()):
        return
    empty_libsql_database()
    monkeypatch.setenv("EXACTDOCS_DATABASE_URL", libsql_database_url())


@pytest.fixture
async def demo_catalog() -> dict[str, str]:
    """Set the instance up and store the demo libraries, as earlier runs of the app would have.

    Returns:
        The cookies of the admin's signed-in session, for the test's HTTP client.
    """
    container = Container.build(Settings())
    async with container.running():
        await SqliteAccountRepository(engine=container.engine).add_first(PLACEHOLDER_ADMIN)
        now = datetime.now(UTC)
        await SqliteSessionRepository(engine=container.engine).add(
            Session(
                token_hash=hash_token(DEMO_COOKIE),
                account_id=PLACEHOLDER_ADMIN.id,
                created_at=now,
                last_used_at=now,
            )
        )
        repository = SqliteLibraryRepository(engine=container.engine)
        for library in DEMO_LIBRARIES:
            await repository.save(library)
    return {SESSION_COOKIE: DEMO_COOKIE}


@pytest.fixture(scope="session")
def docs_repo(tmp_path_factory: pytest.TempPathFactory) -> Generator[DocsRepo]:
    """The fixture docs repository, built once per run.

    Yields:
        The repository path and its ``file://`` and HTTP URLs.
    """
    with served(tmp_path_factory.mktemp("fixtures")) as repo:
        yield repo
