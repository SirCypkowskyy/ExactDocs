"""``SqliteCredentialVault``: sealed credentials."""

import contextlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven.sqlite._rows import conflict_insert
from exactdocs.ingestion.adapters.driven.sqlite._tables import credentials
from exactdocs.ingestion.errors import CredentialsRequiredError, InvalidCredentialError
from exactdocs.ingestion.kinds import CredentialKind
from exactdocs.ingestion.models import (
    AppLibrary,
    Credential,
    GitHubAppAccess,
    dump_credential,
    kind_of,
    load_credential,
)
from exactdocs.ingestion.ports.driven import SecretBox
from exactdocs_kernel import SealedTextUnreadableError


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteCredentialVault:
    """Implements ``ports.driven.CredentialVault`` and ``AppTakeovers``: encrypted rows."""

    engine: AsyncEngine
    """The database the credentials table lives in."""
    box: SecretBox
    """Seals credentials before they are stored and opens them when they are read."""

    async def save(self, library: str, scope: str, credential: Credential) -> None:
        """Store the library's credential, replacing the one it had.

        Args:
            library: The library ID.
            scope: Where the credential may be offered (``RepositoryUrl.credential_scope``).
            credential: The token or deploy key.
        """
        sealed = self.box.seal(dump_credential(library, scope, credential))
        row = {"sealed": sealed, "kind": kind_of(credential)}
        statement = conflict_insert(self.engine, credentials).values(library=library, **row)
        statement = statement.on_conflict_do_update(
            index_elements=[credentials.c.library], set_=row
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def load(self, library: str, scope: str) -> Credential | None:
        """Return the credential, ``None`` if there is none; unreadable ones raise.

        Args:
            library: The library ID.
            scope: The library's ``credential_scope`` now.

        Returns:
            The credential, or ``None``.

        Raises:
            CredentialsRequiredError: The stored credential cannot be opened with the secret
                key, cannot be parsed, or was stored for another scope.
        """
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    select(credentials).where(credentials.c.library == library)
                )
            ).first()
        if row is None:
            return None
        try:
            return load_credential(library, scope, self.box.open(row.sealed))
        except (
            SealedTextUnreadableError,
            ValueError,
            KeyError,
            TypeError,
            InvalidCredentialError,
        ):
            raise CredentialsRequiredError from None

    async def delete(self, library: str) -> None:
        """Forget the library's credential.

        Args:
            library: The library ID.
        """
        async with self.engine.begin() as connection:
            await connection.execute(delete(credentials).where(credentials.c.library == library))

    async def has(self, library: str) -> bool:
        """Whether a credential row exists; it is not opened.

        Args:
            library: The library ID.

        Returns:
            True when the library has a row.
        """
        async with self.engine.connect() as connection:
            row = await connection.execute(
                select(credentials.c.library).where(credentials.c.library == library)
            )
            return row.first() is not None

    async def read_by_apps(self) -> Sequence[AppLibrary]:
        """Open the GitHub Apps' rows, and no other credential.

        Returns:
            The libraries they read, by ID, as far as the rows can be opened.
        """
        return [read for read, _ in await self._opened()]

    async def take_over(self, access: GitHubAppAccess, client_id: str) -> None:
        """Store another app in the rows that hold ``access``, unless they changed meanwhile.

        Args:
            access: What those libraries store.
            client_id: The app that reads their repository now.
        """
        now = replace(access, client_id=client_id)
        for read, sealed in await self._opened():
            if read.access != access:
                continue
            same = (credentials.c.library == read.library) & (credentials.c.sealed == sealed)
            text = self.box.seal(dump_credential(read.library, read.scope, now))
            async with self.engine.begin() as connection:
                await connection.execute(update(credentials).where(same).values(sealed=text))

    async def _opened(self) -> list[tuple[AppLibrary, str]]:
        """Open the GitHub Apps' rows.

        Returns:
            Those that can be opened, by library ID, each with its sealed text.
        """
        by_app = credentials.c.kind == CredentialKind.GITHUB_APP
        query = select(credentials).where(by_app).order_by(credentials.c.library)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        found: list[tuple[AppLibrary, str]] = []
        for row in rows:
            with contextlib.suppress(
                SealedTextUnreadableError, ValueError, KeyError, TypeError, InvalidCredentialError
            ):
                text = self.box.open(row.sealed)
                scope = json.loads(text)["scope"]  # as ``dump_credential`` wrote it
                access = load_credential(row.library, scope, text)
                if isinstance(access, GitHubAppAccess):
                    read = AppLibrary(library=row.library, scope=scope, access=access)
                    found.append((read, row.sealed))
        return found
