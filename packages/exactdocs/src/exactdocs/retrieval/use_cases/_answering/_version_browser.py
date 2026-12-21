"""The explorer's read tools within one version and the caller's scope."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._agents import (
    AGENT_CHUNK_CHARS,
    AGENT_LIST_LIMIT,
    AGENT_READ_CHARS,
    AGENT_SEARCH_LIMIT,
    AGENT_STEP_ARGUMENT_CHARS,
    MAX_EXPLORED_STEPS,
)
from exactdocs.retrieval.constants._modes import SEARCH_DOCS
from exactdocs.retrieval.models import (
    AgentRead,
    ArticleEntry,
    ArticleText,
    ChunkId,
    Outline,
    SearchableVersion,
    SearchHit,
    StoredChunk,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import (
    AgentReads,
    ChunkRepository,
    SearchIndex,
    VersionArticles,
)
from exactdocs.retrieval.use_cases._agentic import model_text
from exactdocs.retrieval.use_cases._outline import outline
from exactdocs.retrieval.use_cases._tracing import UnrecordedAgentReads


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionBrowser:
    """Implements ``ports.driven.DocsBrowser``: the explorer's read tools within the caller's scope.

    The scope is what the caller may see: the pinned version (``version.manifest_id``) and the
    search's tag filter. Every read goes to that manifest (chunks, outlines, BM25) or to the
    catalog's articles, of which an answer served from another manifest is dropped, so nothing of
    another version reaches the agent; an article or chunk the tag filter excludes reads as not
    found. The browser is the agent's ``deps``: no tool argument can name a library, a version
    or a tag. ``admit`` is the output guardrail's check, by the same rules.

    A library-level access check (ACL-02/04) does not belong here: the browser is already bound to
    one version, so it goes where ``SearchDocs`` resolves the library and ref, before any pipeline
    runs. Only per-article visibility would be added here, to the reads and to ``admit``.

    Each call is recorded as a step of the explored path (its argument is model-written text:
    control characters are dropped and it is cut at ``AGENT_STEP_ARGUMENT_CHARS``), and the first
    step that reached each article is remembered, so each result can say how the agent got to it.
    Each is also a read of the run's trace (``reads``): the version and manifest it was bound to
    and those of what it served, never its argument or the text.
    """

    version: SearchableVersion
    """The exact version searched."""
    chunks: ChunkRepository
    """Its chunks and outlines."""
    search: SearchIndex
    """Its BM25 index."""
    articles: VersionArticles | None = None
    """Its articles' list and Markdown; without it the agent lists and reads none."""
    tag_filter: TagFilter = field(default_factory=TagFilter)
    """The search's tag filter."""
    reads: AgentReads = field(default_factory=UnrecordedAgentReads)
    """The run's trace."""
    searched_by: str = SEARCH_DOCS
    """The search the agent runs for, as its trace names it."""
    steps: list[str] = field(default_factory=list)
    """Every call made, in order (``read_chunk(<id>)``)."""
    reached: dict[str, int] = field(default_factory=dict)
    """The index in ``steps`` of the first call that reached each article path."""
    seen: set[ChunkId] = field(default_factory=set)
    """Every chunk a call returned or named."""

    @property
    def _pinned(self) -> str:
        """Name the version searched as a chunk names its own.

        Returns:
            ``<library>/<ref>``.
        """
        return f"{self.version.library}/{self.version.version}"

    def _step(self, tool: str, argument: str, paths: Sequence[str] = ()) -> None:
        """Record a call and the articles it reached.

        Args:
            tool: The read function, e.g. ``article_outline``.
            argument: Its argument as the model wrote it.
            paths: The article paths it returned or read.
        """
        self.steps.append(f"{tool}({model_text(argument, AGENT_STEP_ARGUMENT_CHARS)})")
        for path in paths:
            self.reached.setdefault(path, len(self.steps) - 1)

    def _trace(self, tool: str, served: Sequence[tuple[str, str]]) -> None:
        """Record a read in the run's trace.

        Args:
            tool: The read function.
            served: ``(<library>/<ref>, manifest)`` of each thing it returned to the agent.
        """
        self.reads.record(
            AgentRead(
                search=self.searched_by,
                tool=tool,
                pinned_version=self._pinned,
                pinned_manifest=self.version.manifest_id,
                served_versions=tuple(dict.fromkeys(v for v, _ in served)),
                served_manifests=tuple(dict.fromkeys(m for _, m in served)),
            )
        )

    def path_to(self, article_path: str) -> tuple[str, ...]:
        """Say how the agent reached an article: the calls up to the first that reached it.

        Args:
            article_path: The article of a picked chunk.

        Returns:
            The calls, in order, at most the last ``MAX_EXPLORED_STEPS`` up to the one that
            reached it; every call made (as many) when none reached it.
        """
        end = self.reached.get(article_path, len(self.steps) - 1) + 1
        return tuple(self.steps[max(0, end - MAX_EXPLORED_STEPS) : end])

    async def _kept(self, path: str) -> bool:
        """Say whether the search's tag filter keeps an article of the version.

        Args:
            path: The article's path.

        Returns:
            True when there is no filter, or the article's tags pass it.
        """
        if not self.tag_filter.tags:
            return True
        sections = await self.chunks.article(self.version.manifest_id, path)
        if not sections:
            return False
        first = await self.chunks.get(self.version.manifest_id, sections[0].chunk_id)
        return first is not None and self.tag_filter.keeps(first.row.tags)

    async def list_articles(self, prefix: str = "") -> Sequence[ArticleEntry]:
        """List the version's articles under a folder.

        Args:
            prefix: A folder; empty for every article.

        Returns:
            At most ``AGENT_LIST_LIMIT`` articles; none when the catalog answered from another
            manifest.
        """
        self._step("list_articles", prefix)
        page = None
        if self.articles is not None:
            page = await self.articles.list(self.version, prefix, AGENT_LIST_LIMIT, self.tag_filter)
        if page is None or page.manifest_id != self.version.manifest_id:
            self._trace("list_articles", ())
            return ()
        listed = page.articles[:AGENT_LIST_LIMIT]
        self._trace("list_articles", [(self._pinned, page.manifest_id)] if listed else ())
        return listed

    async def article_outline(self, path: str) -> Outline | None:
        """Read an article's heading tree from the version's chunk rows.

        Args:
            path: The article's path.

        Returns:
            The outline, or ``None`` when the version has no such article.
        """
        sections = await self.chunks.article(self.version.manifest_id, path)
        if sections and not await self._kept(path):
            sections = []
        self._step("article_outline", path, [path] if sections else [])
        served = [(self._pinned, self.version.manifest_id)] if sections else []
        self._trace("article_outline", served)  # rows of this manifest's chunk store only
        if not sections:
            return None
        self.seen.update(s.chunk_id for s in sections)
        return outline(sections)

    async def read_article(self, path: str) -> ArticleText | None:
        """Read an article's Markdown, cut at ``AGENT_READ_CHARS``.

        Args:
            path: The article's path.

        Returns:
            Its text, or ``None`` when the version has no such article (or the catalog answered
            from another manifest).
        """
        served = None
        if self.articles is not None and await self._kept(path):
            served = await self.articles.read(self.version, path)
        if served is not None and served.manifest_id != self.version.manifest_id:
            served = None  # a re-sync activated another manifest meanwhile
        self._step("read_article", path, [] if served is None else [path])
        self._trace("read_article", [] if served is None else [(self._pinned, served.manifest_id)])
        if served is None:
            return None
        return ArticleText(
            path=path,
            content=served.content[:AGENT_READ_CHARS],
            truncated=len(served.content) > AGENT_READ_CHARS,
        )

    async def read_chunk(self, chunk_id: str) -> StoredChunk | None:
        """Read one chunk of the version, cut at ``AGENT_CHUNK_CHARS``.

        Args:
            chunk_id: Its ID.

        Returns:
            The chunk, or ``None`` when the version has no such chunk.
        """
        stored = await self.chunks.get(self.version.manifest_id, ChunkId(chunk_id))
        if stored is not None and not self.tag_filter.keeps(stored.row.tags):
            stored = None
        self._step("read_chunk", chunk_id, [] if stored is None else [stored.row.article_path])
        self._trace(
            "read_chunk", [] if stored is None else [(stored.version_id, stored.manifest_id)]
        )
        if stored is None:
            return None
        self.seen.add(stored.row.chunk_id)
        content = stored.chunk.content[:AGENT_CHUNK_CHARS]
        return replace(stored, chunk=replace(stored.chunk, content=content))

    async def search_docs(self, query: str, limit: int) -> Sequence[tuple[SearchHit, StoredChunk]]:
        """Search the version with BM25, within the search's tag filter.

        Args:
            query: The words to look for.
            limit: How many hits at most (1 to ``AGENT_SEARCH_LIMIT``).

        Returns:
            The best hits with their chunks, best first; nothing for a blank query.
        """
        if not query.strip():
            self._step("search_docs", query)
            self._trace("search_docs", ())
            return ()
        wanted = min(max(limit, 1), AGENT_SEARCH_LIMIT)
        manifest = self.version.manifest_id
        found = await self.search.search(manifest, query, self.tag_filter, wanted)
        stored = await self.chunks.get_many(manifest, [h.chunk_id for h in found])
        pairs = [(h, stored[h.chunk_id]) for h in found if h.chunk_id in stored]
        self._step("search_docs", query, [c.row.article_path for _, c in pairs])
        self._trace("search_docs", [(c.version_id, c.manifest_id) for _, c in pairs])
        self.seen.update(h.chunk_id for h, _ in pairs)
        return pairs

    def searched(self, query: str, found: Sequence[StoredChunk]) -> None:
        """Record a BM25 search made over several versions, this one included (an answer's).

        Args:
            query: The words searched for.
            found: The chunks of this version it returned.
        """
        self._step("search_docs", query, [c.row.article_path for c in found])
        self._trace("search_docs", [(c.version_id, c.manifest_id) for c in found])
        self.seen.update(c.row.chunk_id for c in found)

    async def admit(self, chunk_ids: Sequence[str]) -> Sequence[str]:
        """Keep the chunk IDs the pinned version holds and the tag filter keeps.

        Args:
            chunk_ids: The agent's picks, as the model wrote them.

        Returns:
            The admitted IDs, in order, once each.
        """
        wanted = list(dict.fromkeys(ChunkId(c) for c in chunk_ids))
        stored = await self.chunks.get_many(self.version.manifest_id, wanted) if wanted else {}
        return [c for c in wanted if c in stored and self.tag_filter.keeps(stored[c].row.tags)]
