"""Adapter contract: every ``SearchIndex`` finds the same things, whatever engine runs it.

The shared guarantee is scoping to a manifest, escaping, tags, limits, highlights, the order of a
clear winner (a heading match beats body matches) and cleanup with the chunks. How good BM25
ranks otherwise (length normalisation, ties, scale) is the ranking suite's job (E5-04); the
memory reference only counts terms, so those cases run on SQLite alone.

External backends (#352) run the same suite through the domain's ``ExternalSearchIndex``
(``external:<name>``): an adapter PR adds its case to ``tests/fixtures/index_backends.py`` and
nothing here. Their entries are per version (version isolation), so the one case about a chunk
set shared by two versions counts two entries there.
"""

from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Collection
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial

import pytest
from sqlalchemy import text

from databases import SEARCH_BACKENDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.adapters.driven.memory import (
    InMemoryChunkRepository,
    InMemoryDefaultVersions,
    InMemoryLibraries,
    InMemoryLibraryModes,
    InMemorySearchIndex,
)
from exactdocs.retrieval.adapters.driven.pg_search import PgSearchIndex
from exactdocs.retrieval.adapters.driven.postgres_fts import PostgresSearchIndex
from exactdocs.retrieval.adapters.driven.sqlite import SqliteChunkRepository
from exactdocs.retrieval.adapters.driven.sqlite_fts import SqliteSearchIndex
from exactdocs.retrieval.adapters.driven.sqlite_fts._prepared import _statements
from exactdocs.retrieval.constants._indexes._sqlite import _SEARCH
from exactdocs.retrieval.dtos import (
    ArticleChunksIn,
    ChunkIn,
    CollectChunksCommand,
    IndexManifestCommand,
    RemoveChunksCommand,
)
from exactdocs.retrieval.models import (
    DocTarget,
    ManifestStatus,
    SearchableVersion,
    SearchHit,
    TagFilter,
    TagMatch,
)
from exactdocs.retrieval.module import CatalogReads, IndexStores, RetrievalModule, SearchPolicy
from exactdocs.retrieval.ports import ChunkRepository, SearchBackend, SearchIndex
from exactdocs.retrieval.use_cases import ExternalIndexes, ExternalSearchIndex
from index_backends import SEARCH_BACKEND_CASES, params

T0 = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
LIB = "/acme/payments"


@dataclass(slots=True)
class Gone:
    """A catalog that has dropped every manifest."""

    async def find(self, library: str, ref: str | None) -> SearchableVersion | None:
        del library, ref
        return None

    async def active_id(self, target: DocTarget) -> str | None:
        del target
        return None

    async def statuses(self, manifest_ids: Collection[str]) -> dict[str, ManifestStatus]:
        del manifest_ids
        return {}


@dataclass(slots=True)
class Clock:
    at: datetime = T0

    def now(self) -> datetime:
        return self.at


def section(heading: str, content: str) -> ChunkIn:
    return ChunkIn(
        heading_path=["Guide", heading],
        occurrence_index=0,
        content=content,
        content_hash=f"h-{heading}",
        anchor=heading.lower(),
    )


# Shaped like the fixture repository's v1.3.0 / v1.4.0: `retry_policy` is introduced in 1.4.0.
V13 = {"guide/retries.md": ("blob-13", [section("Retries", "Calls are retried three times.")])}
V14 = {
    "guide/retries.md": (
        "blob-14",
        [
            section("Retries", "Calls are retried. See also the retry_policy setting."),
            section("retry_policy", "`retry_policy` sets how often a failed call is retried."),
        ],
    ),
    "guide/auth.md": ("blob-auth", [section("Auth", "Tokens expire after an hour.")]),
}


FTS5_ENGINES = {"sqlite", "external:libsql", "external:libsql_file"}
"""The engines of the FTS5 index (`FTS_COLUMNS`): SQLite's own and libSQL's, ranked alike."""


@dataclass(frozen=True, slots=True)
class World:
    retrieval: RetrievalModule
    search: SearchIndex
    clock: Clock
    index_entries: Callable[[], Awaitable[int]]
    punch_gap: Callable[[], Awaitable[None]]  # lose one index entry, as a crash could
    engine: str
    age_index: Callable[[], Awaitable[None]]  # record an older format, as an older build left it
    counts_terms: bool = False  # the memory reference ranks: no BM25 length normalisation
    shares_entries: bool = True  # a chunk set of two versions is one entry (else one each)
    stale_statistics: bool = False  # deleted entries count in its term statistics for a while

    async def index(
        self,
        manifest_id: str,
        ref: str,
        articles: dict,
        *,
        tags: list[str] | None = None,
        tagged: dict[str, list[str]] | None = None,
        library: str = LIB,
    ) -> None:
        await self.retrieval.index_manifest(
            IndexManifestCommand(
                manifest_id=manifest_id,
                library=library,
                ref=ref,
                config_hash="cfg",
                articles=[
                    ArticleChunksIn(
                        path=path,
                        blob_sha=blob,
                        tags=(tagged or {}).get(path, tags or []),
                        chunks=chunks,
                    )
                    for path, (blob, chunks) in articles.items()
                ],
            )
        )

    async def find(
        self,
        manifest_id: str,
        query: str,
        tags: tuple[str, ...] = (),
        match: TagMatch = TagMatch.ANY,
    ) -> list[SearchHit]:
        return list(
            await self.search.search(manifest_id, query, TagFilter(tags=tags, match=match), 10)
        )


async def _sql_index(
    backend: str, container: Container
) -> SqliteSearchIndex | PostgresSearchIndex | PgSearchIndex:
    """The search adapter of a database backend, on the running container's database."""
    if backend == "sqlite":
        return SqliteSearchIndex(engine=container.engine)
    table = PostgresSearchIndex(engine=container.engine)
    if backend != "pg_search":
        return table
    index = PgSearchIndex(engine=container.engine, table=table)
    assert await index.prepare(create=True) is None
    return index


def _module(
    clock: Clock,
    chunks: ChunkRepository,
    search: InMemorySearchIndex | SqliteSearchIndex | PostgresSearchIndex | PgSearchIndex,
    backend: SearchBackend | None = None,
) -> RetrievalModule:
    return RetrievalModule.build(
        catalog=CatalogReads(
            defaults=InMemoryDefaultVersions(),
            libraries=InMemoryLibraries(),
            searchable=Gone(),
            manifests=Gone(),
        ),
        stores=IndexStores(
            chunks=chunks, search=search, maintenance=search, search_backend=backend
        ),
        policy=SearchPolicy(library_modes=InMemoryLibraryModes()),
        clock=clock,
    )


@asynccontextmanager
async def _external_world(
    param: str,
    clock: Clock,
    build: Callable[[ChunkRepository, InMemorySearchIndex, SearchBackend], RetrievalModule],
) -> AsyncGenerator[World]:
    """An external backend (#352) behind the domain, over in-memory chunks."""
    case = SEARCH_BACKEND_CASES[param.removeprefix("external:")]
    assert case.search is not None
    async with case.search() as backend:
        memory = InMemoryChunkRepository()
        local = InMemorySearchIndex(chunks=memory)

        async def held() -> int:
            return sum(h.entries for h in await backend.held(None))

        async def lose_one() -> None:  # a backend reset loses at least one entry
            first = min(h.manifest_id for h in await backend.held(None))
            await backend.delete([first])

        async def age_local() -> None:  # the database's own index still has its format
            local.stored_format = 0

        # What the module wires: the same backend, searched the way the use cases search it.
        searched = ExternalSearchIndex(
            backend=backend,
            chunks=memory,
            local=local,
            maintenance=local,
            mirror=ExternalIndexes(chunks=memory, search=backend),
        )
        yield World(
            build(memory, local, backend),
            searched,
            clock,
            held,
            lose_one,
            param,
            age_local,
            counts_terms=case.counts_terms,
            shares_entries=False,
            stale_statistics=case.stale_statistics,
        )


@pytest.fixture(params=["memory", *SEARCH_BACKENDS, *params(SEARCH_BACKEND_CASES, "external:")])
async def world(request: pytest.FixtureRequest) -> AsyncIterator[World]:
    clock = Clock()
    build = partial(_module, clock)
    if request.param.startswith("external:"):
        async with _external_world(request.param, clock, build) as external:
            yield external
        return
    if request.param == "memory":
        memory = InMemoryChunkRepository()
        memory_index = InMemorySearchIndex(chunks=memory)

        async def entries() -> int:
            return sum(
                len(memory.chunk_sets[k].chunks)
                for k in memory_index.indexed & set(memory.chunk_sets)
            )

        async def forget() -> None:
            memory_index.indexed.clear()

        async def age() -> None:
            memory_index.stored_format = 0

        yield World(
            build(memory, memory_index),
            memory_index,
            clock,
            entries,
            forget,
            "memory",
            age,
            counts_terms=True,
        )
        return
    postgres = request.param != "sqlite"
    if postgres:
        request.getfixturevalue("on_" + request.param)
    container = Container.build(Settings())
    async with container.running(jobs=False):
        index = await _sql_index(request.param, container)

        async def count() -> int:
            async with container.engine.connect() as connection:
                return (
                    await connection.execute(text("SELECT count(*) FROM retrieval_search"))
                ).scalar_one()

        async def lose_one() -> None:
            async with container.engine.begin() as connection:
                await connection.execute(
                    text(
                        "DELETE FROM retrieval_search WHERE chunk_id = "
                        "(SELECT min(id) FROM retrieval_chunks)"
                        if postgres
                        else "DELETE FROM retrieval_search WHERE rowid = "
                        "(SELECT min(id) FROM retrieval_chunks)"
                    )
                )

        async def age() -> None:
            async with container.engine.begin() as connection:
                await connection.execute(text("UPDATE retrieval_search_format SET format = 0"))

        yield World(
            build(SqliteChunkRepository(engine=container.engine), index),
            index,
            clock,
            count,
            lose_one,
            request.param,
            age,
        )


async def test_an_older_version_does_not_find_what_only_the_newer_one_has(world: World) -> None:
    await world.index("m13", "v1.3.0", V13)
    await world.index("m14", "v1.4.0", V14)

    assert await world.find("m13", "retry_policy") == []
    assert await world.find("m14", "retry_policy")


async def test_the_defining_section_comes_first_with_a_snippet_and_highlights(
    world: World,
) -> None:
    await world.index("m14", "v1.4.0", V14)

    first, second = await world.find("m14", "retry_policy")

    assert first.score > second.score
    assert first.snippet == "`retry_policy` sets how often a failed call is retried."
    assert [first.snippet[a:b] for a, b in first.highlights] == ["retry_policy"]


async def test_a_chunk_set_shared_by_two_manifests_is_indexed_once_and_found_from_both(
    world: World,
) -> None:
    await world.index("m13", "v1.3.0", V13)
    before = await world.index_entries()
    await world.index("m13b", "v1.3.1", V13)

    # One entry for both in the database; one per version in an external index.
    assert await world.index_entries() == (1 if world.shares_entries else 2)
    assert before == 1
    old_ids = {h.chunk_id for h in await world.find("m13", "retried")}
    new_ids = {h.chunk_id for h in await world.find("m13b", "retried")}
    assert len(old_ids) == len(new_ids) == 1
    assert old_ids.isdisjoint(new_ids)  # one stored chunk, two version-scoped IDs


@pytest.mark.parametrize(
    "query",
    [
        '"',
        'retry"policy',
        "NEAR(retry policy)",
        "retry*",
        "(retry",
        "retry AND",
        "text:retry",
        "-",
        "''",
    ],
)
async def test_a_query_is_text_and_never_a_syntax_error(world: World, query: str) -> None:
    await world.index("m14", "v1.4.0", V14)

    await world.find("m14", query)  # must not raise


async def test_special_characters_are_dropped_and_the_words_still_match(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)

    assert await world.find("m14", '"retry_policy" NEAR (*') != []
    assert await world.find("m14", "()*") == []


async def test_words_in_any_script_are_found_whatever_the_database_locale(
    world: World,
) -> None:
    # `postgres_c` is a database in the C locale, whose `[[:alnum:]]` only knows ASCII.
    await world.index(
        "m1",
        "main",
        {
            "fr.md": ("fr", [section("Desserts", "La crème brûlée se sert froide.")]),
            "el.md": ("el", [section("Αρχή", "ωμέγα σημαίνει μεγάλο.")]),
            "ja.md": ("ja", [section("概要", "日本語 の 説明 です")]),
            "en.md": ("en", [section("Other", "Nothing to see here.")]),
        },
    )

    for query, snippet in [
        ("brûlée", "La crème brûlée"),
        ("crème", "La crème brûlée"),
        ("ωμέγα", "ωμέγα σημαίνει"),
        ("日本語", "日本語"),
    ]:
        found = await world.find("m1", query)
        assert [hit.snippet[: len(snippet)] for hit in found] == [snippet], (query, found)
        start, end = found[0].highlights[0]
        assert found[0].snippet[start:end] == query


async def test_identifier_parts_match_prose_and_the_whole_matches_code(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)

    assert await world.find("m14", "retryPolicy") != []  # `retry` and `policy` in prose
    assert await world.find("m14", "RETRY_POLICY") != []


PHRASES = {
    "import.md": ("p1", [section("Import", "the file is too large to import")]),
    "skip.md": ("p2", [section("Skip", "large files are skipped, which is too bad")]),
    "column.md": ("p3", [section("Column", "a value too large for its column is cut")]),
    "end.md": ("p4", [section("End", "Uploads stop when the archive is TOO large.")]),
    "ids.md": ("p5", [section("Ids", "set retry_policy first, then the client")]),
}
"""Chunks for quoted phrases (#695)."""


async def _snippets(world: World, query: str) -> list[str]:
    return sorted(hit.snippet for hit in await world.find("m1", query))


async def test_a_quoted_phrase_matches_only_those_words_in_that_order(world: World) -> None:
    await world.index("m1", "main", PHRASES)

    found = await _snippets(world, '"too large"')

    assert found == sorted(
        [
            "the file is too large to import",
            "a value too large for its column is cut",
            "Uploads stop when the archive is TOO large.",
        ]
    )
    assert len(await world.find("m1", "too large")) == 4  # unquoted: either word


async def test_a_phrase_ignores_case_and_spacing_and_a_trailing_full_stop(world: World) -> None:
    await world.index("m1", "main", PHRASES)

    assert await _snippets(world, '"ARCHIVE is   too Large"') == [
        "Uploads stop when the archive is TOO large."
    ]
    assert await _snippets(world, '"large to import"') == ["the file is too large to import"]


async def test_every_phrase_must_match_and_free_words_only_rank(world: World) -> None:
    await world.index("m1", "main", PHRASES)

    assert await _snippets(world, '"too large" "to import"') == ["the file is too large to import"]
    assert await _snippets(world, '"too large" "is skipped"') == []
    ranked = await world.find("m1", 'import "too large"')
    words = await world.find("m1", "import too large")
    kept = {r.chunk_id for r in ranked}
    assert [h.chunk_id for h in ranked] == [h.chunk_id for h in words if h.chunk_id in kept]
    assert ranked[0].snippet == "the file is too large to import"
    assert [h.score for h in ranked] == [h.score for h in words if h.chunk_id in kept]


async def test_identifier_parts_never_make_a_phrase(world: World) -> None:
    await world.index("m1", "main", PHRASES)

    assert await world.find("m1", '"policy first"') == []
    assert await _snippets(world, '"retry_policy first"') == [
        "set retry_policy first, then the client"
    ]


async def test_an_unclosed_quote_or_a_one_word_phrase_is_an_unquoted_query(world: World) -> None:
    await world.index("m1", "main", PHRASES)

    assert await world.find("m1", '"too large') == await world.find("m1", "too large")
    assert await world.find("m1", '"retry_policy"') == await world.find("m1", "retry_policy")


async def test_a_phrase_counts_only_the_chunks_that_hold_it(world: World) -> None:
    await world.index("m1", "main", PHRASES)
    tags = TagFilter(tags=(), match=TagMatch.ANY)

    assert await world.search.count_many(["m1"], '"too large"', tags) == {"m1": 3}
    assert await world.search.count_many(["m1"], '"policy first"', tags) == {}


async def test_a_phrase_finds_its_chunks_however_low_their_words_rank(world: World) -> None:
    # #695 re-review: an external backend's 200 best by the words were all short chunks without
    # the phrase, so a search found nothing while the count said 5.
    filler = " ".join(f"word{i}" for i in range(300))
    articles = {
        f"short{i}.md": (f"s{i}", [section(f"Short {i}", "large is too much")]) for i in range(260)
    } | {
        f"long{i}.md": (f"l{i}", [section(f"Long {i}", f"{filler} too large {filler}")])
        for i in range(5)
    }
    await world.index("m1", "main", articles)
    tags = TagFilter(tags=(), match=TagMatch.ANY)

    found = await world.find("m1", '"too large"')
    counted = await world.search.count_many(["m1"], '"too large"', tags)

    assert (len(found), counted) == (5, {"m1": 5})


def _ignores_diacritics(engine: str) -> bool:
    return engine == "sqlite"  # FTS5's unicode61 folds them, for every word (docs/search)


def _folds_sharp_s_in_the_text(engine: str) -> bool:
    return engine == "memory" or engine.startswith("external:")  # Python's casefold()


def _swaps_underscore(engine: str) -> bool:
    # PostgreSQL's index writes an underscore inside a word as a hyphen (retrieval_search_words).
    return engine in {"postgres", "postgres_c", "pg_search"}


def _four_dots(engine: str) -> bool:
    return engine != "sqlite"  # FTS5 keeps dots in a token: up to three after the phrase are tried


def _folds_dotted_i(engine: str) -> bool:
    return engine != "postgres_c"  # lower() in the C locale leaves every non-ASCII letter as is


WORD_CUTTING = [
    pytest.param("too large", "The archive is too large...", lambda _: True, id="ellipsis"),
    pytest.param("env file", "Put the key in the .env file.", lambda _: True, id="leading-dot"),
    pytest.param("foo bar", "Then call foo_ bar on the client.", lambda _: False, id="underscore"),
    pytest.param("Straße groß", "STRASSE GROSS is the address.", lambda _: True, id="casefold"),
    pytest.param(
        "STRASSE GROSS", "Straße groß is the address.", _folds_sharp_s_in_the_text, id="sharp-s"
    ),
    pytest.param(
        "cafe creme", "Order a café crème at the bar.", _ignores_diacritics, id="diacritics"
    ),
    pytest.param(
        "“too large”", "Large files are too bad for the index.", lambda _: False, id="curly-quotes"
    ),
    pytest.param(
        "retry-policy first", "Set the retry_policy first.", _swaps_underscore, id="dash-underscore"
    ),
    pytest.param(
        "retry_policy first", "Set the retry-policy first.", _swaps_underscore, id="underscore-dash"
    ),
    pytest.param("retry.policy first", "Set the retry_policy first.", lambda _: False, id="dot"),
    pytest.param("retrypolicy first", "Set the retry_policy first.", lambda _: False, id="joined"),
    pytest.param("too large", "The archive is too large....", _four_dots, id="four-dots"),
    pytest.param("istanbul city", "İstanbul city is the address.", _folds_dotted_i, id="dotted-i"),
    pytest.param("İstanbul city", "istanbul city is the address.", lambda _: True, id="dotless-i"),
]
"""How a phrase cuts words, on every engine (#695): one rule, ``phrase_words``; the expected
answer is a function of the engine only where docs/search/index.md names a difference."""


@pytest.mark.parametrize(("phrase", "text", "expected"), WORD_CUTTING)
async def test_every_engine_cuts_a_phrase_into_words_the_same_way(
    world: World, phrase: str, text: str, expected: Callable[[str], bool]
) -> None:
    await world.index("m1", "main", {"one.md": ("w1", [section("One", text)])})
    # A phrase in curly quotes is quoted already; in a text without the phrase, "the" still
    # matches as a word: only the phrase can leave the chunk out.
    quoted = phrase if phrase.startswith("“") else f'"{phrase}"'
    query = f"the {quoted}"

    found = await world.find("m1", query)
    counted = await world.search.count_many(["m1"], query, TagFilter(tags=(), match=TagMatch.ANY))

    assert (len(found), counted.get("m1", 0)) == ((1, 1) if expected(world.engine) else (0, 0))


ANY_TAG = TagFilter(tags=(), match=TagMatch.ANY)


@dataclass(frozen=True, slots=True)
class Beside:
    """An external backend beside a database's own index (SQLite or PostgreSQL), as the module
    wires them; the ``world`` of the external cases puts the in-memory index there instead."""

    retrieval: RetrievalModule
    search: ExternalSearchIndex
    local: str  # the database's index: an engine of SEARCH_BACKENDS

    async def index(self, texts: dict[str, str]) -> None:
        """Index one section per text in ``m1``."""
        await self.retrieval.index_manifest(
            IndexManifestCommand(
                manifest_id="m1",
                library=LIB,
                ref="main",
                config_hash="cfg",
                articles=[
                    ArticleChunksIn(
                        path=f"{name}.md", blob_sha=name, tags=[], chunks=[section(name, text)]
                    )
                    for name, text in texts.items()
                ],
            )
        )

    async def found(self, query: str) -> tuple[list[str], int]:
        """The snippets a search finds, best first, and how many chunks it counts."""
        hits = await self.search.search("m1", query, ANY_TAG, 10)
        counted = await self.search.count_many(["m1"], query, ANY_TAG)
        return [h.snippet for h in hits], counted.get("m1", 0)


@pytest.fixture(params=params(SEARCH_BACKEND_CASES, "external:"))
def external_backend(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=SEARCH_BACKENDS)
async def beside(request: pytest.FixtureRequest, external_backend: str) -> AsyncIterator[Beside]:
    local = request.param
    if local != "sqlite":
        request.getfixturevalue("on_" + local)
    case = SEARCH_BACKEND_CASES[external_backend.removeprefix("external:")]
    assert case.search is not None
    container = Container.build(Settings())
    async with container.running(jobs=False), case.search() as backend:
        chunks = SqliteChunkRepository(engine=container.engine)
        index = await _sql_index(local, container)
        yield Beside(
            _module(Clock(), chunks, index, backend),
            ExternalSearchIndex(
                backend=backend,
                chunks=chunks,
                local=index,
                maintenance=index,
                mirror=ExternalIndexes(chunks=chunks, search=backend),
            ),
            local,
        )


PLAIN = "Order a cafe creme at the bar."
ACCENTED = "Ordered: café crème, twice."
FOUR_DOTS = "Too late for a cafe creme...."


async def test_a_phrase_the_backend_misses_is_found_by_the_database_index(beside: Beside) -> None:
    # #706: SQLite's index ignores accents, so it holds "cafe creme" in "café crème"; the
    # backend matches the words with their accents, or keeps only the chunks the phrase rule
    # holds it in. Its answer was not full, so the search found one chunk and the count said 2.
    await beside.index({"plain": PLAIN, "accented": ACCENTED})

    found, counted = await beside.found('"cafe creme"')

    both = _ignores_diacritics(beside.local)
    assert (sorted(found), counted) == ((sorted([PLAIN, ACCENTED]), 2) if both else ([PLAIN], 1))


async def test_a_phrase_the_database_index_misses_is_kept_from_the_backend(
    beside: Beside,
) -> None:
    # #706 review: FTS5 keeps the four dots in the word, so SQLite's index misses "cafe creme"
    # in "cafe creme....", which the backend's words and the phrase rule find: search keeps it,
    # the count is the database index's.
    await beside.index({"plain": PLAIN, "dots": FOUR_DOTS})

    found, counted = await beside.found('"cafe creme"')

    assert sorted(found) == sorted([PLAIN, FOUR_DOTS])
    assert counted == (2 if _four_dots(beside.local) else 1)


async def test_each_index_adds_the_holders_the_other_misses_after_the_backends(
    beside: Beside,
) -> None:
    await beside.index({"plain": PLAIN, "dots": FOUR_DOTS, "accented": ACCENTED})

    found, counted = await beside.found('"cafe creme"')
    scores = [h.score for h in await beside.search.search("m1", '"cafe creme"', ANY_TAG, 10)]

    accents = _ignores_diacritics(beside.local)
    assert sorted(found[:2]) == sorted([PLAIN, FOUR_DOTS])  # the backend's, in its order
    assert found[2:] == ([ACCENTED] if accents else [])  # then what only the database found
    assert counted == 1 + _four_dots(beside.local) + accents
    # The database index's scores are on another scale: sorting by score keeps the order.
    assert scores == sorted(scores, reverse=True)


async def test_the_tag_filter_keeps_chunks_with_any_of_the_tags(world: World) -> None:
    await world.index("m14", "v1.4.0", V14, tags=["guide"])

    assert await world.find("m14", "tokens", ("reference",)) == []
    assert len(await world.find("m14", "tokens", ("reference", "guide"))) == 1


async def test_the_all_filter_keeps_chunks_with_every_tag(world: World) -> None:
    await world.index("m14", "v1.4.0", V14, tags=["api", "auth"])

    both = await world.find("m14", "tokens", ("api", "auth"), TagMatch.ALL)
    assert len(both) == 1
    assert await world.find("m14", "tokens", ("api", "billing"), TagMatch.ALL) == []
    assert len(await world.find("m14", "tokens", ("api", "billing"), TagMatch.ANY)) == 1


async def test_the_top_k_is_computed_after_filtering(world: World) -> None:
    # Ten untagged chunks outrank the one tagged chunk. With limit 1 the tagged one must still
    # come back, which only happens when the filter runs before the cut.
    articles = {
        f"guide/loud{i}.md": (f"blob-loud{i}", [section(f"Retry {i}", "retry retry retry retry")])
        for i in range(10)
    } | {"guide/quiet.md": ("blob-quiet", [section("Quiet", "retry once")])}
    await world.index("m", "v1.4.0", articles, tagged={"guide/quiet.md": ["quiet"]})

    for match in TagMatch:
        found = await world.search.search("m", "retry", TagFilter(tags=("quiet",), match=match), 1)
        assert len(found) == 1
        assert found[0].snippet == "retry once"


async def test_a_limit_and_an_unknown_manifest(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)

    assert len(await world.search.search("m14", "retried", TagFilter(), 1)) == 1
    assert await world.find("nope", "retried") == []


async def test_one_search_over_several_manifests_names_the_manifest_of_each_hit(
    world: World,
) -> None:
    await world.index("m13", "v1.3.0", V13)
    await world.index("m14", "v1.4.0", V14)
    await world.index("other", "v2", {"x.md": ("blob-x", [section("X", "retried retried")])})

    found = await world.search.search_many(["m13", "m14"], "retried", TagFilter(), 10)

    assert {f.manifest_id for f in found} == {"m13", "m14"}  # "other" was not asked for
    assert [f.hit.score for f in found] == sorted((f.hit.score for f in found), reverse=True)
    assert await world.search.search_many([], "retried", TagFilter(), 10) == []
    assert len(await world.search.search_many(["m13", "m14"], "retried", TagFilter(), 1)) == 1


async def test_a_chunk_set_shared_by_two_manifests_is_a_hit_for_each_with_one_score(
    world: World,
) -> None:
    await world.index("a", "v1", V13)
    await world.index("b", "v1", V13)

    found = await world.search.search_many(["a", "b"], "retried", TagFilter(), 10)

    assert sorted(f.manifest_id for f in found) == ["a", "b"]
    assert found[0].hit.score == found[1].hit.score  # one set of statistics, not one per manifest


async def test_counts_per_manifest_are_not_capped_and_leave_out_zeros(world: World) -> None:
    many = {f"g/{i}.md": (f"blob-{i}", [section(f"Retry {i}", "retry")]) for i in range(12)}
    await world.index("big", "v1", many, tagged={"g/0.md": ["x"]})
    await world.index("m13", "v1.3.0", V13)

    ask = ["big", "m13", "nope"]
    assert await world.search.count_many(ask, "retry", TagFilter()) == {"big": 12}
    assert await world.search.count_many(ask, "retried", TagFilter()) == {"m13": 1}
    assert await world.search.count_many(ask, "retry", TagFilter(tags=("x",))) == {"big": 1}
    assert await world.search.count_many([], "retry", TagFilter()) == {}
    assert await world.search.count_many(ask, "()*", TagFilter()) == {}


async def test_the_all_tag_filter_across_manifests_keeps_chunks_with_every_tag(
    world: World,
) -> None:
    both = {"a.md": ("blob-a", [section("A", "token")])}
    one = {"b.md": ("blob-b", [section("B", "token")])}
    await world.index("m1", "v1", both, tags=["api", "auth"])
    await world.index("m2", "v1", one, tags=["api"])

    for tags, match, wanted in [
        (("api", "auth"), TagMatch.ALL, {"m1": 1}),
        (("api",), TagMatch.ALL, {"m1": 1, "m2": 1}),
        (("auth", "billing"), TagMatch.ALL, {}),
        (("auth", "billing"), TagMatch.ANY, {"m1": 1}),
    ]:
        tag_filter = TagFilter(tags=tags, match=match)
        found = await world.search.search_many(["m1", "m2"], "token", tag_filter, 10)
        assert {f.manifest_id: 1 for f in found} == wanted
        assert await world.search.count_many(["m1", "m2"], "token", tag_filter) == wanted


async def test_collecting_a_manifest_takes_its_index_entries_with_it(world: World) -> None:
    await world.index("m13", "v1.3.0", V13)
    await world.index("m14", "v1.4.0", V14)
    world.clock.at = T0 + timedelta(hours=1)  # the catalog dropped both long ago

    removed = await world.retrieval.collect_chunks(CollectChunksCommand(grace_seconds=0))

    assert removed.manifests == 2
    assert await world.index_entries() == 0
    assert await world.find("m14", "retry_policy") == []


async def test_removing_one_version_leaves_the_others_entries(world: World) -> None:
    await world.index("m13", "v1.3.0", V13)
    await world.index("m13b", "v1.3.1", V13)  # the same chunk set: shared or not, m13b keeps it
    await world.index("m14", "v1.4.0", V14)

    removed = await world.retrieval.remove_chunks(RemoveChunksCommand(manifest_ids=["m13"]))

    assert removed.manifests == 1
    assert await world.find("m13", "retried") == []
    assert len(await world.find("m13b", "retried")) == 1
    assert len(await world.find("m14", "retry_policy")) == 2


async def test_versions_of_another_library_are_not_searched(world: World) -> None:
    # The same blob, the same ref, in two libraries: a search scoped to one finds only its own.
    await world.index("a1", "v1", V13)
    await world.index("b1", "v1", V13, library="/other/lib")

    found = await world.search.search_many(["a1"], "retried", TagFilter(), 10)

    assert [f.manifest_id for f in found] == ["a1"]
    assert {
        f.manifest_id
        for f in await world.search.search_many(["a1", "b1"], "retried", TagFilter(), 10)
    } == {"a1", "b1"}
    assert await world.search.count_many(["b1"], "retried", TagFilter()) == {"b1": 1}


async def test_the_top_k_is_ordered_best_first_and_cut_at_k(world: World) -> None:
    articles = {
        f"g/{n}.md": (f"blob-{n}", [section(f"Part {n}", " ".join(["retry"] * n))])
        for n in range(1, 6)
    }
    await world.index("m", "v1", articles)

    found = await world.search.search("m", "retry", TagFilter(), 3)

    assert len(found) == 3
    assert [h.score for h in found] == sorted((h.score for h in found), reverse=True)
    assert found[0].snippet == "retry retry retry retry retry"


async def test_nothing_matching_gives_an_empty_result(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)

    assert await world.find("m14", "kubernetes") == []
    assert await world.search.search_many(["m14"], "kubernetes", TagFilter(), 10) == []
    assert await world.search.count_many(["m14"], "kubernetes", TagFilter()) == {}
    assert await world.find("m14", "tokens", ("nowhere",)) == []  # nothing passes the filter


async def test_an_unknown_version_gives_nothing_and_does_not_fail(world: World) -> None:
    assert await world.find("never-indexed", "retried") == []  # nothing indexed at all

    await world.index("m13", "v1.3.0", V13)

    assert await world.search.search_many(["nope"], "retried", TagFilter(), 10) == []
    assert await world.search.count_many(["nope"], "retried", TagFilter()) == {}


async def test_indexing_again_adds_nothing_twice(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)
    before = await world.index_entries()

    await world.index("m14", "v1.4.0", V14)

    assert await world.index_entries() == before == 3


async def test_indexing_again_fills_an_entry_lost_in_a_crash(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)
    await world.punch_gap()
    assert await world.index_entries() < 3

    await world.index("m14", "v1.4.0", V14)  # the replay of a manifest that is already stored

    assert await world.index_entries() == 3
    assert len(await world.find("m14", "retry_policy")) == 2
    assert len(await world.find("m14", "tokens")) == 1


async def test_a_rebuild_finds_the_same_and_fills_lost_entries(world: World) -> None:
    await world.index("m13", "v1.3.0", V13)
    await world.index("m14", "v1.4.0", V14)
    before = [await world.find(m, q) for m in ("m13", "m14") for q in ("retry_policy", "retried")]
    await world.punch_gap()

    rebuilt = await world.retrieval.rebuild_search_index()

    assert rebuilt.entries == await world.index_entries() == 4
    after = [await world.find(m, q) for m in ("m13", "m14") for q in ("retry_policy", "retried")]
    if world.stale_statistics:  # the lost entry's ghost still counts in the IDF: scores move
        before, after = (
            [[(h.chunk_id, h.snippet) for h in hits] for hits in r] for r in (before, after)
        )
    assert after == before
    assert await world.find("m13", "retry_policy") == []  # still version-exact


async def test_an_index_in_an_older_format_needs_a_rebuild_until_rebuilt(world: World) -> None:
    await world.index("m14", "v1.4.0", V14)
    assert not (await world.retrieval.get_search_index_state()).needs_rebuild
    await world.age_index()

    aged = await world.retrieval.get_search_index_state()
    assert aged.needs_rebuild
    assert aged.stored_format is not None
    assert aged.stored_format < aged.current_format
    assert len(await world.find("m14", "retry_policy")) == 2  # the old index still answers

    rebuilt = await world.retrieval.rebuild_search_index()

    state = await world.retrieval.get_search_index_state()
    assert (state.needs_rebuild, state.stored_format) == (False, rebuilt.format)
    assert rebuilt.format == state.current_format


async def test_a_word_inside_an_identifier_is_highlighted_where_it_stands(world: World) -> None:
    await world.index(
        "m1", "main", {"a.md": ("b", [section("Policies", "Set retryPolicy to tune calls.")])}
    )

    (hit,) = await world.find("m1", "retry")

    assert [hit.snippet[a:b] for a, b in hit.highlights] == ["retryPolicy"]


async def test_a_heading_match_outranks_many_body_matches(world: World) -> None:
    body = "retry_policy " * 5 + "is mentioned a lot."
    await world.index(
        "m1",
        "main",
        {
            "a.md": ("a", [section("Mentions", body)]),
            "b.md": ("b", [section("retry_policy", "Defined here.")]),
            # BM25 weighs a term by how rare it is, so the corpus needs chunks without it.
            **{f"f{i}.md": (f"f{i}", [section(f"Other {i}", f"unrelated {i}")]) for i in range(5)},
        },
    )

    first, second = await world.find("m1", "retry_policy")

    assert first.snippet == "Defined here."
    assert first.score > second.score


async def test_a_section_naming_a_term_outranks_the_sub_sections_under_it(world: World) -> None:
    if world.counts_terms:
        pytest.skip("the memory reference does not weigh a heading's ancestors")
    child = ChunkIn(
        heading_path=["Guide", "Docker", "Troubleshooting"],
        occurrence_index=0,
        content="If the port is taken, pick another one.",
        content_hash="h-child",
        anchor="troubleshooting",
    )
    await world.index(
        "m1",
        "main",
        {
            "a.md": ("a", [section("Docker", "Pull the image, then docker run it."), child]),
            **{f"f{i}.md": (f"f{i}", [section(f"Other {i}", f"unrelated {i}")]) for i in range(5)},
        },
    )

    defining, *_ = await world.find("m1", "docker")
    both, *_ = await world.find("m1", "docker troubleshooting")

    assert defining.snippet.startswith("Pull the image")
    assert both.snippet.startswith("If the port")  # the ancestors still count


async def test_a_word_finds_the_longer_words_it_begins_on_fts5(world: World) -> None:
    if world.engine not in FTS5_ENGINES:
        pytest.skip("prefix matches were measured and shipped for the FTS5 index (#732)")
    await world.index(
        "m1",
        "main",
        {
            "a.md": ("a", [section("Parsing", "Tokenizers cut the text into tokens.")]),
            "b.md": ("b", [section("Other", "unrelated words")]),
        },
    )

    assert [h.snippet for h in await world.find("m1", "tokenizer")] == [
        "Tokenizers cut the text into tokens."
    ]
    assert await world.find("m1", "tok") == []  # shorter than PREFIX_MIN: whole words only


async def test_an_identifier_s_parts_weigh_as_much_as_the_column_they_stand_in_on_fts5(
    world: World,
) -> None:
    if world.engine not in FTS5_ENGINES:
        pytest.skip("identifiers split in every column were measured for the FTS5 index (#732)")
    await world.index(
        "m1",
        "main",
        {
            "a.md": ("a", [section("Calls", "A retry policy decides when a retry policy waits.")]),
            "b.md": ("b", [section("retryPolicy", "Set it on the client.")]),
            **{f"f{i}.md": (f"f{i}", [section(f"Other {i}", f"unrelated {i}")]) for i in range(5)},
        },
    )

    first, second = await world.find("m1", "retry policy")

    assert first.snippet == "Set it on the client."  # the heading names it, in parts
    assert first.score > second.score


async def test_bm25_prefers_the_shorter_chunk_with_the_same_term(world: World) -> None:
    if world.counts_terms:
        pytest.skip("the memory reference only counts terms; the database engines normalise length")
    await world.index(
        "m1",
        "main",
        {
            "long.md": ("l", [section("Long", "timeout " + "filler " * 200)]),
            "short.md": ("s", [section("Short", "timeout is the limit.")]),
        },
    )

    first, _ = await world.find("m1", "timeout")

    assert first.snippet.startswith("timeout is")


async def test_the_search_plan_materializes_the_ranking_and_probes_manifests_by_chunk_set() -> None:
    """The join order is what keeps a search at milliseconds (a bad plan took seconds).

    Plan shape on SQLite 3.35+: rank first (MATERIALIZE), probe the manifest rows by
    (blob_sha, config_hash) through `ix_retrieval_manifest_chunks_set` (from the migrations), and
    only then fetch snippets for the survivors. A probe per searched manifest instead would cost
    O(hits x manifests); measured, an extra covering index made that plan win and was slower.
    """
    container = Container.build(Settings())
    async with container.running(jobs=False):
        statement = _statements("EXPLAIN QUERY PLAN " + _SEARCH)[None]
        params = {
            "heading_weight": 1.0,
            "path_weight": 1.0,
            "text_weight": 1.0,
            "identifiers_weight": 1.0,
            "match": '"x"',
            "manifests": ["a", "b"],
            "limit": 5,
        }
        async with container.engine.connect() as connection:
            plan = (await connection.execute(statement, params)).all()
    steps = [row.detail for row in plan]
    assert any(step.startswith("MATERIALIZE ranked") for step in steps), steps
    probe = [s for s in steps if s.startswith("SEARCH mc USING")]
    assert probe
    assert "ix_retrieval_manifest_chunks_set (blob_sha=? AND config_hash=?)" in probe[0], steps
    # The snippets are fetched for the ranked survivors: r outside, then a lookup by rowid.
    outer = [s for s in steps if s.startswith(("SCAN r", "SCAN retrieval_search"))]
    assert outer[-2:] == ["SCAN r", "SCAN retrieval_search VIRTUAL TABLE INDEX 0:=M7"], steps


async def test_a_quoted_phrase_narrows_the_scan_of_the_terms_instead_of_driving_it() -> None:
    """#695 review: ``rowid IN (... MATCH phrase)`` let the planner drive the ranking from the
    phrase, one FTS5 lookup (and `bm25()` statistics) per row: seconds for "in the" on 300k chunks.
    The phrases are read once (MATERIALIZE phrased) and the terms' matches are scanned as before."""
    container = Container.build(Settings())
    async with container.running(jobs=False):
        statement = _statements("EXPLAIN QUERY PLAN " + _SEARCH, phrased=True)[None]
        params = {
            "heading_weight": 1.0,
            "path_weight": 1.0,
            "text_weight": 1.0,
            "identifiers_weight": 1.0,
            "match": '"x" OR "y"',
            "phrased": '("x" OR "y") AND {heading path text} : ("x y")',
            "manifests": ["a", "b"],
            "limit": 5,
        }
        async with container.engine.connect() as connection:
            plan = (await connection.execute(statement, params)).all()
    steps = [row.detail for row in plan]
    assert any(step.startswith("MATERIALIZE phrased") for step in steps), steps
    lookups = [s for s in steps if s.startswith("SCAN retrieval_search") and "=M" in s]
    assert lookups == ["SCAN retrieval_search VIRTUAL TABLE INDEX 0:=M7"], steps  # snippets only
