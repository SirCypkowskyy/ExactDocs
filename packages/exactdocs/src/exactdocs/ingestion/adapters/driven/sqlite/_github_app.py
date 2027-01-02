"""``SqliteGitHubAppStore``: the connected GitHub Apps, sealed, and the creations under way."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven.sqlite._rows import conflict_insert, stored_moment
from exactdocs.ingestion.adapters.driven.sqlite._tables import github_app_setups, github_apps
from exactdocs.ingestion.models import (
    GitHubAppRegistration,
    GitHubAppSetup,
    StoredGitHubApps,
)
from exactdocs.ingestion.ports.driven import SecretBox
from exactdocs_kernel import Clock, SealedTextUnreadableError


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteGitHubAppStore:
    """Implements ``ports.driven.GitHubAppStore`` (SQLite and PostgreSQL).

    In the database, not in a process's memory: every server process reads the apps on each use,
    and GitHub may send the browser back to another one.
    """

    engine: AsyncEngine
    """The database engine."""
    box: SecretBox
    """Seals the app before it is stored and opens it when it is read."""
    clock: Clock
    """The current time: the apps are listed in the order they were connected."""

    async def load(self) -> StoredGitHubApps:
        """Return every app; one the instance's key does not open is only named.

        Returns:
            The apps and their keys, in the order they were connected.
        """
        query = select(github_apps).order_by(github_apps.c.connected_at, github_apps.c.client_id)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        apps: list[GitHubAppRegistration] = []
        unreadable: list[str] = []
        for row in rows:
            try:
                apps.append(GitHubAppRegistration(**json.loads(self.box.open(row.sealed))))
            except SealedTextUnreadableError, ValueError, TypeError:
                unreadable.append(row.client_id)
        return StoredGitHubApps(apps=tuple(apps), unreadable=tuple(unreadable))

    async def save(self, registration: GitHubAppRegistration) -> None:
        """Store the app in the row of its client ID; a new key keeps its place in the order.

        Args:
            registration: The app and its key.
        """
        sealed = self.box.seal(json.dumps(asdict(registration)))
        statement = conflict_insert(self.engine, github_apps).values(
            client_id=registration.client_id,
            sealed=sealed,
            connected_at=stored_moment(self.clock.now()),
        )
        statement = statement.on_conflict_do_update(
            index_elements=[github_apps.c.client_id], set_={"sealed": sealed}
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def delete(self, client_id: str) -> None:
        """Forget an app.

        Args:
            client_id: The app's client ID.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(github_apps).where(github_apps.c.client_id == client_id)
            )

    async def add_setup(self, setup: GitHubAppSetup, *, expired_before: datetime) -> None:
        """Store a creation, pruning the expired ones in the same transaction.

        Args:
            setup: The creation.
            expired_before: Those started before this are deleted.
        """
        table = github_app_setups
        stale = delete(table).where(table.c.created_at < stored_moment(expired_before))
        added = insert(table).values(
            state_hash=setup.state_hash,
            owner=setup.owner,
            base_url=setup.base_url,
            created_at=stored_moment(setup.created_at),
        )
        async with self.engine.begin() as connection:
            await connection.execute(stale)
            await connection.execute(added)

    async def take_setup(self, state_hash: str) -> GitHubAppSetup | None:
        """Delete a creation and return it, in one statement (``DELETE ... RETURNING``).

        Args:
            state_hash: The hash of its ``state``.

        Returns:
            The creation, or ``None`` when no row was deleted.
        """
        table = github_app_setups
        statement = delete(table).where(table.c.state_hash == state_hash).returning(*table.c)
        async with self.engine.begin() as connection:
            row = (await connection.execute(statement)).first()
        if row is None:
            return None
        return GitHubAppSetup(
            state_hash=row.state_hash,
            owner=row.owner,
            base_url=row.base_url,
            created_at=datetime.fromisoformat(row.created_at),
        )
