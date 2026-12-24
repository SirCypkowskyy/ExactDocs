"""``ArticleResources``: the articles ``resources/list`` shows."""

import time
from collections.abc import Awaitable, Callable, Sequence
from functools import partial

from fastmcp.resources import Resource, ResourceResult
from fastmcp.server.providers import Provider

from exactdocs.catalog.adapters.driving.mcp._snapshot import Snapshot
from exactdocs.catalog.adapters.driving.mcp._uris import article_uri
from exactdocs.catalog.constants import (
    MAX_LISTED_RESOURCES,
    MAX_RESOURCE_SNAPSHOTS,
    RESOURCE_LIST_TTL,
)
from exactdocs.catalog.dtos import (
    ListArticlesQuery,
    ListLibrariesQuery,
)
from exactdocs.catalog.ports.driving import ListArticles, ListLibraries
from exactdocs_kernel import (
    MAX_LIMIT,
    DomainError,
)

Reader = Callable[[str, str, str, str | None], Awaitable[ResourceResult]]


class ArticleResources(Provider):
    """Lists the default version of each library's articles as resources, up to a cap.

    The cap is shared fairly: each round gives every library with more articles an equal share of
    what is left, so a big library cannot hide the others. The list is sorted by URI and built at
    most once per ``RESOURCE_LIST_TTL`` per caller (paging does not rebuild it); the libraries and
    articles listed depend on who asks, so one caller never gets another's list. ``truncated`` says
    whether the cap cut the current caller's list. The ``ARTICLE_TEMPLATE`` serves every read; a
    listed resource just makes an article browsable.
    """

    def __init__(
        self,
        *,
        list_libraries: ListLibraries,
        list_articles: ListArticles,
        read: Reader,
        caller: Callable[[], str | None],
    ) -> None:
        """Keep the ports; each caller's list is built on its first request.

        Args:
            list_libraries: Lists the libraries, a page at a time.
            list_articles: Lists a version's articles.
            read: Reads one article as a resource.
            caller: Names the account of the current request (``None``: no caller, as over stdio).
        """
        super().__init__()
        self._list_libraries = list_libraries
        self._list_articles = list_articles
        self._read = read
        self._caller = caller
        # ponytail: snapshots without a lock; two racing builds just both run.
        self._snapshots: dict[str | None, Snapshot] = {}

    @property
    def truncated(self) -> bool:
        """Whether the cap cut the current caller's list (``False`` before it is built)."""
        snapshot = self._snapshots.get(self._caller())
        return snapshot is not None and snapshot.truncated

    async def _list_resources(self) -> Sequence[Resource]:
        """List the resources, rebuilding the list once ``RESOURCE_LIST_TTL`` has passed.

        Returns:
            The listed articles, sorted by URI.
        """
        who = self._caller()
        now = time.monotonic()
        snapshot = self._snapshots.get(who)
        libraries, libraries_truncated = await self._visible_libraries()
        if snapshot is None or now >= snapshot.expires or snapshot.libraries != tuple(libraries):
            resources, truncated = await self._build(libraries, truncated=libraries_truncated)
            snapshot = Snapshot(
                expires=now + RESOURCE_LIST_TTL,
                libraries=tuple(libraries),
                resources=resources,
                truncated=truncated,
            )
            self._snapshots.pop(who, None)
            if len(self._snapshots) >= MAX_RESOURCE_SNAPSHOTS:
                for key in [k for k, v in self._snapshots.items() if now >= v.expires]:
                    del self._snapshots[key]
            while len(self._snapshots) >= MAX_RESOURCE_SNAPSHOTS:
                del self._snapshots[next(iter(self._snapshots))]  # the oldest built
            self._snapshots[who] = snapshot
        return snapshot.resources

    async def _visible_libraries(self) -> tuple[list[str], bool]:
        """Recheck live library visibility before serving cached resource metadata.

        Returns:
            The visible default libraries and whether their listing was capped.
        """
        libraries: list[str] = []
        cursor = None
        while True:
            page = await self._list_libraries(ListLibrariesQuery(limit=MAX_LIMIT, cursor=cursor))
            libraries += [lib.id for lib in page.libraries if lib.default_version]
            cursor = page.next_cursor
            if cursor is None or len(libraries) >= MAX_LISTED_RESOURCES:
                break
        return libraries, cursor is not None or len(libraries) > MAX_LISTED_RESOURCES

    async def _build(self, libraries: list[str], *, truncated: bool) -> tuple[list[Resource], bool]:
        """Share ``MAX_LISTED_RESOURCES`` fairly among the default versions of the libraries.

        Each round gives every library that has more articles an equal share of what is left; a
        library whose default version has no active manifest lists nothing.

        Args:
            libraries: The currently visible default libraries.
            truncated: Whether the library listing was capped.

        Returns:
            The listed articles, sorted by URI, and whether the cap cut them.
        """
        cursors: dict[str, str | None] = dict.fromkeys(libraries[:MAX_LISTED_RESOURCES])
        active = list(cursors)
        found: list[Resource] = []
        while active and len(found) < MAX_LISTED_RESOURCES:
            budget = MAX_LISTED_RESOURCES - len(found)
            share = max(1, budget // len(active))
            more: list[str] = []
            for library in active:
                take = min(share, MAX_LISTED_RESOURCES - len(found))
                if take < 1:
                    more.append(library)
                    continue
                try:
                    page = await self._list_articles(
                        ListArticlesQuery(library=library, limit=take, cursor=cursors[library])
                    )
                except DomainError:  # no active manifest yet: nothing to list
                    continue
                owner, repo = library.removeprefix("/").split("/", 1)
                found.extend(
                    Resource.from_function(
                        partial(self._read, owner, repo, article.path, page.ref),
                        uri=article_uri(library, page.ref, article.path),
                        name=f"{library}/{page.ref}/{article.path}",
                        title=article.title,
                        mime_type="text/markdown",
                    )
                    for article in page.articles
                )
                if page.next_cursor:
                    cursors[library] = page.next_cursor
                    more.append(library)
            active = more
        return sorted(found, key=lambda r: str(r.uri)), truncated or bool(active)

    async def _get_resource(self, uri: str, version: object = None) -> None:
        """Leave every read to the ``ARTICLE_TEMPLATE``: return ``None``.

        ``None`` makes FastMCP's ``read_resource`` fall through to the template, which serves every
        read without building the list first.

        Args:
            uri: The URI read.
            version: The resource version asked for; unused.
        """
