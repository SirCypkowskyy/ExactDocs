"""What a search leaves out, and what it says when its results are doubtful (#1199, #1202)."""

from collections.abc import Sequence

import pytest

from exactdocs.retrieval.adapters.driven.memory import (
    InMemoryChunkRepository,
    InMemoryDefaultVersions,
    InMemoryLibraries,
    InMemoryLibraryModes,
    InMemorySearchIndex,
)
from exactdocs.retrieval.dtos import (
    ArticleChunksIn,
    ChunkIn,
    IndexManifestCommand,
    LibraryFacetOut,
    SearchAllResult,
    SearchAllToolResult,
    SearchDocsQuery,
)
from exactdocs.retrieval.models import (
    Access,
    CatalogLibrary,
    DocTarget,
    ManifestStatus,
    SearchableVersion,
    SourceHost,
)
from exactdocs.retrieval.module import CatalogReads, IndexStores, RetrievalModule, SearchPolicy
from exactdocs.retrieval.use_cases._searching._doubts import missing_words

LIB = "/acme/docs"
REPO = "https://github.com/acme/docs"


class OneVersion:
    async def find(self, library: str, ref: str | None) -> SearchableVersion | None:
        del ref
        return SearchableVersion(
            library=library,
            version="v1",
            manifest_id="m1",
            commit_sha="a" * 40,
            repository_url=REPO,
            host=SourceHost.GITHUB,
        )

    async def active_id(self, target: DocTarget) -> str | None:
        del target
        return None

    async def statuses(self, manifest_ids: object) -> dict[str, ManifestStatus]:
        del manifest_ids
        return {}


class AllBut:
    """Everything may be read but one library."""

    def __init__(self, hidden: str) -> None:
        self.hidden = hidden

    async def allows(self, library: str, access: Access) -> bool:
        del access
        return library != self.hidden

    async def readable(self, libraries: object) -> frozenset[str]:
        assert isinstance(libraries, list)
        return frozenset(i.lower() for i in libraries if i != self.hidden)


class Unlisted(InMemoryLibraries):
    """The paged catalog list, which counts every page's articles: too slow for a search."""

    async def all(self) -> Sequence[CatalogLibrary]:
        pytest.fail("a search read the whole catalog list")


def default(library: str, source: str) -> SearchableVersion:
    return SearchableVersion(
        library=library,
        version="v1",
        manifest_id=f"m{library}",
        commit_sha="a" * 40,
        repository_url=source,
        host=SourceHost.GITHUB,
    )


async def module(articles: dict[str, list[str]], headings: Sequence[str] = ()) -> RetrievalModule:
    """An index of the articles' chunks, each under a heading of its own unless told which."""
    chunks = InMemoryChunkRepository()
    index = InMemorySearchIndex(chunks=chunks)
    built = RetrievalModule.build(
        catalog=CatalogReads(
            defaults=InMemoryDefaultVersions(
                versions=[
                    default(LIB, REPO),
                    default("/acme/storage", f"{REPO}.git"),
                    default("/acme/secret", REPO),
                    default("/other/docs", "https://github.com/other/docs"),
                ]
            ),
            libraries=Unlisted(),
            searchable=OneVersion(),
            manifests=OneVersion(),
        ),
        stores=IndexStores(chunks=chunks, search=index, maintenance=index),
        policy=SearchPolicy(library_modes=InMemoryLibraryModes(), access=AllBut("/acme/secret")),
    )
    await built.index_manifest(
        IndexManifestCommand(
            manifest_id="m1",
            library=LIB,
            ref="v1",
            config_hash="c",
            articles=[
                ArticleChunksIn(
                    path=path,
                    blob_sha=path,
                    chunks=[
                        ChunkIn(
                            heading_path=[headings[i] if headings else f"Part {i}"],
                            occurrence_index=headings[:i].count(headings[i]) if headings else 0,
                            content=content,
                            content_hash=f"{path}-{i}",
                            anchor=f"part-{i}",
                        )
                        for i, content in enumerate(contents)
                    ],
                )
                for path, contents in articles.items()
            ],
        )
    )
    return built


async def test_a_bare_heading_is_not_a_result() -> None:
    retrieval = await module({"a.md": ["# Token\n", "## Use a token\n\nSend the token.\n"]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token"))

    assert [r.anchor for r in found.results] == ["part-1"]
    assert found.coverage.candidates == 2


async def test_bare_headings_stay_when_nothing_else_matches() -> None:
    retrieval = await module({"a.md": ["# Token\n"]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token"))

    assert len(found.results) == 1


async def test_a_repeated_text_is_one_result_and_takes_no_place_of_another() -> None:
    same = "Send the token in a header."
    retrieval = await module({"a.md": [same], "b.md": [same], "c.md": ["A token expires " * 9]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token", limit=2))

    assert len(found.results) == 2
    assert {r.article_path for r in found.results} > {"c.md"}
    assert found.coverage.complete


async def test_more_repeated_texts_than_spares_still_leave_the_limit_full() -> None:
    same = "token token token"
    copies = {f"copy-{i}.md": [same] for i in range(20)}
    others = {f"own-{i}.md": [f"Page {i} says one token among many other words."] for i in range(3)}
    retrieval = await module(copies | others)

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token", limit=3))

    assert len(found.results) == 3
    assert sum(r.article_path.startswith("copy-") for r in found.results) == 1


async def test_a_text_below_more_bare_headings_than_spares_is_found() -> None:
    headings = {f"bare-{i}.md": ["# Token token\n"] for i in range(20)}
    retrieval = await module(headings | {"own.md": ["One token among many other words here."]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token", limit=3))

    assert [r.article_path for r in found.results] == ["own.md"]


async def test_the_same_text_under_two_headings_of_one_article_is_two_results() -> None:
    retrieval = await module({"api.md": ["### Returns\n\nA token.", "### Returns\n\nA token."]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token"))

    assert {tuple(r.heading_path) for r in found.results} == {("Part 0",), ("Part 1",)}


async def test_a_text_repeated_under_its_second_heading_is_left_out_too() -> None:
    retrieval = await module({"api.md": ["A token."] * 4}, headings=["A", "B", "B", "A"])

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token"))

    assert sorted(r.heading_path[0] for r in found.results) == ["A", "B"]


@pytest.mark.parametrize(
    ("content", "shown"),
    [
        ("## Install\n\n    # apt install token\n", True),  # a root prompt in indented code
        ("#1234 token\n#1235 token\n", True),
        ("#define TOKEN 1\n", True),
        ("#\u00a0token configuration is required.\n", True),  # no heading in CommonMark
        ("#\tToken\n", False),
        ("Part 0\n======\n", False),
        ("# Token\n\n## Use a token\n", False),
    ],
)
async def test_only_a_chunk_of_headings_alone_is_left_out(content: str, *, shown: bool) -> None:
    retrieval = await module({"a.md": [content], "b.md": ["Send the token."]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="token Part"))

    assert ("a.md" in {r.article_path for r in found.results}) is shown


async def test_a_search_names_missing_words_and_readable_libraries_of_the_repository() -> None:
    retrieval = await module({"a.md": ["Send the token in a header."]})

    found = await retrieval.search_docs(
        SearchDocsQuery(library=LIB, query="How do I send tokens with lifecycle_policy?")
    )

    assert found.missing_words == ["lifecycle_policy"]
    assert found.related_libraries == ["/acme/storage"]
    assert found.retrieval.weak_match is None


async def test_a_search_that_holds_every_word_names_nothing() -> None:
    retrieval = await module({"a.md": ["Send the token in a header."]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="send token header"))

    dumped = found.model_dump(mode="json")
    assert "missing_words" not in dumped
    assert "related_libraries" not in dumped


async def test_an_empty_search_names_the_libraries_of_the_repository() -> None:
    retrieval = await module({"a.md": ["Send the token in a header."]})

    found = await retrieval.search_docs(SearchDocsQuery(library=LIB, query="blob"))

    assert found.results == []
    assert found.missing_words == []
    assert found.related_libraries == ["/acme/storage"]


@pytest.mark.parametrize(
    ("query", "text", "missing"),
    [
        ("retryPolicy", "the retry policy", ()),
        ("deploying apps", "We deploy an app.", ()),
        ("What is the CapEx?", "Pay as you go.", ("CapEx",)),
        ("capex CapEx", "Pay as you go.", ("capex",)),
        ("zażółć gęślą", "zażółć", ("gęślą",)),
        ("?!", "anything", ()),
        ("databases", "one database", ()),
        ("caching", "a cache", ()),
        ("retention policies", "a retention policy", ()),
        ("retrying", "it retries", ()),
        ("logging", "write a log", ()),
        ("processes", "a process", ()),
        ("Why doesn't it work? What's wrong, e.g. here", "wrong", ()),
        ("Why doesn\u2019t it work?", "anything", ()),
        ("如何配置重试策略", "重试策略可以这样配置。", ()),
        ("リトライの設定 capex", "リトライを設定する", ("capex",)),
    ],
)
def test_missing_words(query: str, text: str, missing: tuple[str, ...]) -> None:
    assert missing_words(query, [text]) == missing


def test_the_tool_lists_the_leading_counts_and_says_how_many_more_match() -> None:
    facets = [
        LibraryFacetOut(library=f"/o/l{i}", version="v1", commit_sha="a" * 40, matches=50 - i)
        for i in range(12)
    ]
    whole = SearchAllResult.model_validate(
        {
            "retrieval": {"mode": "bm25", "source": "default", "steps": [{"step": "full_text"}]},
            "coverage": {"candidates": 0, "reranked": 0, "complete": True},
            "libraries_searched": 12,
            "libraries_omitted": 0,
            "libraries": facets,
            "results": [],
        }
    )

    shown = SearchAllToolResult.leading(whole)

    assert [f.library for f in shown.libraries] == [f"/o/l{i}" for i in range(10)]
    assert shown.more_libraries == 2
    assert "more_without_vectors" not in shown.model_dump(mode="json")
