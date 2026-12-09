"""Steps for quoted phrases (#695): a version of one-chunk articles, searched in bm25 mode."""

import asyncio
import hashlib
from http import HTTPStatus

from behave import given, then, when
from behave.runner import Context

from exactdocs.bootstrap.container import Container
from exactdocs.catalog.adapters.driven.sqlite import SqliteLibraryRepository
from exactdocs.catalog.dtos import ActivateManifestCommand, ArticleIn, StoreManifestCommand
from exactdocs.catalog.models import HostKind, Library, LibraryId, RefKind, VersionRef
from exactdocs.retrieval.dtos import ArticleChunksIn, ChunkIn, IndexManifestCommand
from exactdocs.retrieval.models import QuotedPhrases
from steps.http_steps import step_running
from steps.mcp_steps import call_tool

LIBRARY = "/acme/phrases"
REF = "main"
SEARCH = f"/api/v1/libraries{LIBRARY}/search"
ORDINALS = ("first", "second", "third", "fourth")


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode(), usedforsecurity=False).hexdigest()


def _path(n: int) -> str:
    return f"notes/{n + 1}.md"


async def _import(context: Context) -> None:
    """Store and index the version: one article per chunk, its heading "Notes"."""
    texts: list[str] = context.phrase_chunks
    container = Container.build(context.settings)
    async with container.running(jobs=False):
        await SqliteLibraryRepository(engine=container.engine).save(
            Library(
                id=LibraryId(LIBRARY),
                title="Phrases",
                source_url="https://github.com/acme/phrases",
                host=HostKind.GITHUB,
                default_branch=VersionRef(REF),
            )
        )
        stored = await container.catalog.store_manifest(
            StoreManifestCommand(
                library=LIBRARY,
                ref=REF,
                kind=RefKind.BRANCH,
                commit_sha="a" * 40,
                articles=[
                    ArticleIn(
                        path=_path(n),
                        blob_sha=_sha(text),
                        content_version=1,
                        title="Notes",
                        tags=[],
                        content=f"# Notes\n\n{text}\n",
                    )
                    for n, text in enumerate(texts)
                ],
            )
        )
        await container.retrieval.index_manifest(
            IndexManifestCommand(
                manifest_id=stored.manifest_id,
                library=LIBRARY,
                ref=REF,
                config_hash="cfg",
                articles=[
                    ArticleChunksIn(
                        path=_path(n),
                        blob_sha=_sha(text),
                        tags=[],
                        chunks=[
                            ChunkIn(
                                heading_path=["Notes"],
                                occurrence_index=0,
                                content=text,
                                content_hash=_sha(text),
                                anchor="notes",
                            )
                        ],
                    )
                    for n, text in enumerate(texts)
                ],
            )
        )
        await container.catalog.activate_manifest(
            ActivateManifestCommand(manifest_id=stored.manifest_id)
        )


def _imported(context: Context) -> None:
    if not getattr(context, "phrase_imported", False):
        asyncio.run(_import(context))
        context.phrase_imported = True


def _unescaped(query: str) -> str:
    return query.replace('\\"', '"')


def _search(context: Context, query: str) -> list[dict]:
    _imported(context)
    response = context.client.get(
        SEARCH, params={"q": query, "ref": REF, "mode": "bm25", "limit": 10}
    )
    assert response.status_code == HTTPStatus.OK, response.text
    body = response.json()
    assert body["retrieval"]["mode"] == "bm25", body
    return body["results"]


def _found(context: Context) -> list[str]:
    return [r["article_path"] for r in context.phrase_results]


def _chunk(ordinal: str) -> str:
    return _path(ORDINALS.index(ordinal))


@given('a version with one chunk saying "{text}"')
def step_version(context: Context, text: str) -> None:
    step_running(context)
    context.phrase_chunks = [text]


@given('another chunk saying "{text}"')
def step_another(context: Context, text: str) -> None:
    assert not getattr(context, "phrase_imported", False)
    context.phrase_chunks.append(text)


@when('I search it in bm25 mode for "{query}"')
def step_search(context: Context, query: str) -> None:
    context.phrase_query = _unescaped(query)
    context.phrase_results = _search(context, context.phrase_query)


@then("the {ordinal} chunk is returned")
def step_returned(context: Context, ordinal: str) -> None:
    assert _chunk(ordinal) in _found(context), context.phrase_results


@then("the {ordinal} is not")
def step_not_returned(context: Context, ordinal: str) -> None:
    assert _chunk(ordinal) not in _found(context), context.phrase_results


@then("both chunks are returned")
def step_both(context: Context) -> None:
    assert sorted(_found(context)) == [_path(0), _path(1)], context.phrase_results


@then("no chunk is returned")
def step_none(context: Context) -> None:
    assert context.phrase_results == [], context.phrase_results


@then('every result contains "{phrase}"')
def step_every_contains(context: Context, phrase: str) -> None:
    texts = {_path(n): text for n, text in enumerate(context.phrase_chunks)}
    assert context.phrase_results, context.phrase_query
    for result in context.phrase_results:
        assert phrase in texts[result["article_path"]].casefold(), result


@then('the results are ranked as the words "{first}", "{second}" and "{third}" rank them')
def step_ranked_as_words(context: Context, first: str, second: str, third: str) -> None:
    words = _search(context, f"{first} {second} {third}")
    kept = set(_found(context))
    assert [r["article_path"] for r in words if r["article_path"] in kept] == _found(context)
    by_path = {r["article_path"]: r["score"] for r in words}
    assert [by_path[r["article_path"]] for r in context.phrase_results] == [
        r["score"] for r in context.phrase_results
    ], (words, context.phrase_results)


@then('the results are the same as for "{query}"')
def step_same_as(context: Context, query: str) -> None:
    plain = _search(context, query)
    assert context.phrase_results, context.phrase_query
    assert context.phrase_results == plain, (context.phrase_results, plain)


@when('an agent calls "{tool}" on it for "{query}"')
def step_tool(context: Context, tool: str, query: str) -> None:
    _imported(context)
    query = _unescaped(query)
    arguments = {
        "search_docs": {"library": LIBRARY, "ref": REF, "query": query, "mode": "bm25"},
        "search_all_docs": {"library": LIBRARY, "query": query},
        "query-docs": {"libraryId": LIBRARY, "query": query},
    }[tool]
    call_tool(context, tool, arguments)
    context.phrase_tool = tool


@then("the agent reads the {first} chunk and not the {second}")
def step_agent_reads(context: Context, first: str, second: str) -> None:
    texts = context.phrase_chunks
    wanted, unwanted = texts[ORDINALS.index(first)], texts[ORDINALS.index(second)]
    if context.phrase_tool == "query-docs":
        text = "\n".join(block.text for block in context.mcp_result.content)
        assert wanted in text, text
        assert unwanted not in text, text
        return
    paths = [r["article_path"] for r in context.mcp_data["results"]]
    assert paths == [_chunk(first)], context.mcp_data


@when('an agent searches for the quoted phrase "{phrase}"')
def step_agent_phrase(context: Context, phrase: str) -> None:
    # hybrid_search.feature: its Background pins the version (``search_ref``).
    context.query = f'"{phrase}"'
    context.response = context.client.get(
        "/api/v1/libraries/fixture/docs-repo/search",
        params={"q": context.query, "ref": context.search_ref, "limit": 10},
    )


@then('every result holds the words "{phrase}" next to each other')
def step_every_holds(context: Context, phrase: str) -> None:
    results = context.response.json()["results"]
    assert results, context.response.text
    for result in results:
        read = context.client.get(f"/api/v1/chunks/{result['chunk_id']}")
        assert read.status_code == HTTPStatus.OK, read.text
        chunk = read.json()
        phrases = QuotedPhrases.of(f'"{phrase}"')
        assert phrases.held_by(chunk["heading_path"], chunk["content"]), chunk
