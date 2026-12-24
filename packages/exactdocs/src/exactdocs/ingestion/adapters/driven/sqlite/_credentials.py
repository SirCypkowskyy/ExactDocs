"""``SqliteCredentialVault``: sealed credentials."""

from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven.sqlite._rows import conflict_insert
from exactdocs.ingestion.adapters.driven.sqlite._tables import credentials
from exactdocs.ingestion.errors import CredentialsRequiredError, InvalidCredentialError
from exactdocs.ingestion.models import Credential, dump_credential, load_credential
from exactdocs.ingestion.ports.driven import SecretBox
from exactdocs_kernel import SealedTextUnreadableError


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteCredentialVault:
    """Implements ``ports.driven.CredentialVault``: rows of encrypted credentials."""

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
        statement = conflict_insert(self.engine, credentials).values(library=library, sealed=sealed)
        statement = statement.on_conflict_do_update(
            index_elements=[credentials.c.library], set_={"sealed": sealed}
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
