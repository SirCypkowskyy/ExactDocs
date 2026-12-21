"""Answer from one version with whole chunks that fit a budget (``query-docs``)."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._modes import QUERY_DOCS
from exactdocs.retrieval.constants._queries import (
    CHARS_PER_TOKEN,
    FOOTER_CHARS,
    QUERY_DOCS_CANDIDATES,
    RULE_FRAMING_CHARS,
    RULES_FRAMING_CHARS,
    RULES_SHARE,
)
from exactdocs.retrieval.dtos import DocSectionOut, QueryDocsQuery, QueryDocsResult
from exactdocs.retrieval.models import (
    Access,
    ChunkId,
    ModeChoice,
    Packed,
    RerankWith,
    StoredChunk,
    TagFilter,
    TagMatch,
    default_token_budget,
    pack,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    ChunkRepository,
    LibraryVersions,
    SearchableVersions,
    SearchSpan,
    SearchTracer,
)
from exactdocs.retrieval.use_cases._access import require
from exactdocs.retrieval.use_cases._languages import language_first
from exactdocs.retrieval.use_cases._modes import RetrievalModes
from exactdocs.retrieval.use_cases._response_size import section_cost
from exactdocs.retrieval.use_cases._results import chunks_of
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._searching._rules import fit_rules
from exactdocs.retrieval.use_cases._searching._versions import asked_version
from exactdocs.retrieval.use_cases._tracing import UntracedSearches
from exactdocs_kernel import NOTICE


@dataclass(frozen=True, slots=True, kw_only=True)
class QueryDocsUseCase:
    """Implements ``ports.driving.QueryDocs``."""

    versions: SearchableVersions
    """Resolves the library ID to the version's active manifest."""
    modes: RetrievalModes
    """Picks the mode (the library's, else the instance's) and runs its pipeline."""
    chunks: ChunkRepository
    """Reads the hits' chunks."""
    known: LibraryVersions | None = None
    """The library's imported versions: a ref with or without a leading ``v`` finds its version,
    and a ref that names none is told them (#605); only the exact ref without it."""
    token_budget: int | None = None
    """Size budget of an answer, in estimated tokens; ``None``: ``RERANKED_QUERY_DOCS_TOKEN_BUDGET``
    when a reranker reordered the chunks, else ``DEFAULT_QUERY_DOCS_TOKEN_BUDGET`` (#734)."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Observes the search and its stages (traces); records nothing by default."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(
        self, query: QueryDocsQuery, *, caller: str | None = None
    ) -> QueryDocsResult:
        """Answer from exactly one version, with whole chunks that fit the budget, best first.

        The budget covers the whole payload: the notice, the sections and the closing line. A
        chunk that could never fit is listed as a pointer (no text, ``too_large``) so the agent
        can fetch it; one that merely found no room left is counted in ``omitted``. The
        library's rules (from its ``context7.json``) come first and are counted too; they take
        at most a ``RULES_SHARE``-th of the room: whole rules, a prefix of the list.

        Args:
            query: The library ID and the question.
            caller: The account asking; ``None`` for a stdio MCP process.

        Returns:
            The packed sections of the one version.
        """
        text = SearchText(value=query.query)
        # `/owner/repo` or `/owner/repo/<ref>`; a ref may itself contain slashes.
        _, owner, repo, *rest = query.library_id.split("/", 3)
        ref = rest[0] if rest else None
        library = f"/{owner}/{repo}"
        await require(self.access, library, Access.READ)
        # context7's tool has no mode argument: the account's own mode, else the library's,
        # else the instance's (C7-02).
        choice = await self.modes.choose(asked=None, library=library, caller=caller)
        with self.tracer.span(
            QUERY_DOCS, mode=choice.mode.value, query=text.value, library=library, ref=ref
        ) as whole:
            return await self._answer(query, text, library, ref, choice, whole, caller)

    async def _answer(
        self,
        query: QueryDocsQuery,
        text: SearchText,
        library: str,
        ref: str | None,
        choice: ModeChoice,
        whole: SearchSpan,
        caller: str | None,
    ) -> QueryDocsResult:
        """Resolve the version, rank, load the chunks and pack them, one span per stage.

        Args:
            query: The request as asked.
            text: Its validated query text.
            library: The library ID it names.
            ref: The version it names; ``None`` for the default version.
            choice: The retrieval mode it runs in.
            whole: The search's span, told which mode answered.
            caller: The account asking.

        Returns:
            The packed sections of the one version searched; a ref that names no version raises
            ``asked_version``'s error.
        """
        mode = choice.mode.value
        with self.tracer.span(f"{QUERY_DOCS}.version", mode=mode):
            version, notes = await asked_version(self.versions, self.known, library, ref)
        # Only a request that will run counts against the caller's limits.
        everything = TagFilter(tags=(), match=TagMatch.ANY)
        choice = await self.modes.budgets.within_budget(
            choice,
            library=version.library,
            caller=caller,
            version=version,
            query=text.value,
            tag_filter=everything,
            limit=QUERY_DOCS_CANDIDATES,
        )
        mode = choice.mode.value
        with self.tracer.span(f"{QUERY_DOCS}.rank", mode=mode) as rank:
            answer = await self.modes.run(
                choice, version, text.value, everything, QUERY_DOCS_CANDIDATES, search=QUERY_DOCS
            )
            rank.answered_by(answer.mode.value)
        whole.answered_by(answer.mode.value)
        read: Mapping[ChunkId, StoredChunk] = {}
        if choice.rerank:  # a stage of its own; it records neither the query nor any text
            stage = "judge" if choice.reranker is RerankWith.JUDGE else "rerank"
            with self.tracer.span(f"{QUERY_DOCS}.{stage}", mode=answer.mode.value):
                answer, read = await self.modes.reranks.rerank(choice, version, text.value, answer)
        answer = answer.cut(QUERY_DOCS_CANDIDATES)
        if answer.fallback_reason is not None:
            self.tracer.fallback(mode=answer.mode.value, reason=answer.fallback_reason.value)
        with self.tracer.span(f"{QUERY_DOCS}.chunks", mode=answer.mode.value):
            stored = await chunks_of(self.chunks, version, answer, read)
        sections = [
            DocSectionOut.from_stored(version, stored[hit.chunk_id])
            for hit in answer.hits
            if hit.chunk_id in stored
        ]
        if query.language:
            sections = language_first(sections, lambda s: s.code_languages, query.language)
        budget = CHARS_PER_TOKEN * (
            self.token_budget or default_token_budget(reranked=answer.reranked > 0)
        )
        room = budget - len(NOTICE) - FOOTER_CHARS - sum(len(n) + 1 for n in notes)
        rules = fit_rules(version.rules, room // RULES_SHARE)
        if rules:
            room -= RULES_FRAMING_CHARS + sum(RULE_FRAMING_CHARS + len(r) for r in rules)
        # A default budget is the measured one (#734), up to the answer size before it; an
        # operator's budget stays a hard cap.
        packed = pack(
            [(section_cost(s), section_cost(s.as_pointer())) for s in sections],
            budget,
            overhead=budget - room,
            whole_first=not self.token_budget,
        )
        kept = [
            section if what is Packed.WHOLE else section.as_pointer()
            for section, what in zip(sections, packed, strict=True)
            if what is not Packed.LEFT_OUT
        ]
        return QueryDocsResult(
            library=version.library,
            version=version.version,
            commit_sha=version.commit_sha,
            retrieval_mode=answer.mode,
            reranked=answer.reranked > 0,
            fallback_reason=answer.fallback_reason,
            cache_hit=answer.cache_hit,
            sections=kept,
            omitted=len(sections) - len(kept),
            budget_chars=budget,
            rules=rules,
            notes=notes,
        )
