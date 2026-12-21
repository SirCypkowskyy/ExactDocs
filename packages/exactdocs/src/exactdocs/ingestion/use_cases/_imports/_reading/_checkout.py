"""The commit's files, fetched when an import step first needs them."""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- fetched lazily
class Checkout:
    """The commit's files, fetched when a step first needs them, removed with ``stack``."""

    fetch: Callable[[], AbstractAsyncContextManager[Path]]
    """Fetches the commit's files."""
    stack: AsyncExitStack
    """Removes the folder when the import is done."""
    fetched: Path | None = None
    """The folder, once fetched."""

    async def folder(self) -> Path:
        """Fetch the commit the first time; later calls return the same folder.

        Returns:
            The folder of the checked-out files.
        """
        if self.fetched is None:
            self.fetched = await self.stack.enter_async_context(self.fetch())
        return self.fetched
