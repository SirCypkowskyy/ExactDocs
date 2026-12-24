"""The embedding spaces: the registry, and a table with a vector index for each one."""

from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.libsql_index._engines import Engine, StatementError
from exactdocs.retrieval.constants._embedded import (
    LIBSQL_BACKEND,
    LIBSQL_DEFAULT_COMPRESSION,
    LIBSQL_DEFAULT_PREFIX,
    LIBSQL_SPACE_CREATE,
    LIBSQL_SPACE_DROP,
    LIBSQL_SPACES_TABLE,
    LIBSQL_VECTOR_CHECK,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import EmbeddingSpace, EmbeddingSpaceId


@dataclass(frozen=True, slots=True, kw_only=True)
class LibsqlSpaces:
    """The spaces of ``LibsqlVectorBackend``: made on the first write, checked, and dropped."""

    engine: Engine = field(repr=False)
    """The server or the local file."""
    prefix: str = LIBSQL_DEFAULT_PREFIX
    """What every table name starts with."""
    compress_neighbors: str = LIBSQL_DEFAULT_COMPRESSION
    """How the vector index stores a neighbour's vector (``float8``, ``float1bit``...)."""
    max_neighbors: int | None = None
    """The most neighbours of a node in the index; ``None``: libSQL's default."""
    name: str = LIBSQL_BACKEND
    """The registered name."""
    known: dict[EmbeddingSpaceId, int] = field(default_factory=dict, repr=False)
    """The spaces this process found or made in the registry, with their dimensions."""

    @property
    def _spaces(self) -> str:
        """The registry of spaces: their IDs and dimensions."""
        return f"{self.prefix}_spaces"

    def _table(self, space_id: EmbeddingSpaceId | int) -> str:
        """Name a space's table.

        Args:
            space_id: The space.

        Returns:
            ``<prefix>_space_<id>``.
        """
        return f"{self.prefix}_space_{int(space_id)}"

    async def open(self) -> None:
        """Connect, check that it has native vectors, and create the registry.

        Raises:
            IndexBackendUnavailableError: It is not libSQL (no ``vector32``).
        """
        await self.engine.open()
        try:
            await self.engine.run([(LIBSQL_VECTOR_CHECK, ())], atomic=False)
        except StatementError as error:
            reason = f"no native vectors here, is it libSQL? ({error.reason})"
            raise IndexBackendUnavailableError(self.name, reason) from None
        await self.engine.run([(LIBSQL_SPACES_TABLE.format(spaces=self._spaces), ())], atomic=True)

    async def close(self) -> None:
        """Release the connection."""
        await self.engine.close()

    async def _ensure(self, space: EmbeddingSpace) -> None:
        """Create the space's table and vector index unless they are there with its dimensions.

        Args:
            space: The space.

        Raises:
            IndexBackendUnavailableError: The registry holds the space with other dimensions
                (another ExactDocs instance with the same ``prefix``).
        """
        dimensions = space.spec.dimensions
        if self.known.get(space.id) == dimensions:
            return
        table = self._table(space.id)
        settings = ["'metric=cosine'", f"'compress_neighbors={self.compress_neighbors}'"]
        if self.max_neighbors is not None:
            settings.append(f"'max_neighbors={self.max_neighbors}'")
        names = {
            "spaces": self._spaces,
            "table": table,
            "dimensions": dimensions,
            "settings": ", ".join(settings),
        }
        register, *create, read = (sql.format(**names) for sql in LIBSQL_SPACE_CREATE)
        found = await self.engine.run(
            [
                (register, (int(space.id), dimensions)),
                *((sql, ()) for sql in create),
                (read, (int(space.id),)),
            ],
            atomic=True,
        )
        held = int(found[-1][0][0])
        if held != dimensions:
            reason = (
                f"the table {table} holds vectors of {held} dimensions, not {dimensions}: "
                "another instance uses this prefix"
            )
            raise IndexBackendUnavailableError(self.name, reason)
        self.known[space.id] = dimensions

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop the space's vector index and table, and forget it.

        Args:
            space_id: The space.
        """
        self.known.pop(space_id, None)
        names = {"spaces": self._spaces, "table": self._table(space_id)}
        *drops, forget = (sql.format(**names) for sql in LIBSQL_SPACE_DROP)
        await self.engine.run(
            [*((sql, ()) for sql in drops), (forget, (int(space_id),))], atomic=True
        )
