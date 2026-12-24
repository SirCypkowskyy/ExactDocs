"""The connection both backends of an engine keep."""

import json
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from http import HTTPMethod, HTTPStatus

from exactdocs.retrieval.adapters.driven.elastic_index._answer import Answer, Json
from exactdocs.retrieval.adapters.driven.elastic_index._engine import Engine
from exactdocs.retrieval.adapters.driven.elastic_index._options import ElasticOptions
from exactdocs.retrieval.adapters.driven.elastic_index._requests import (
    already_exists,
    error_reason,
    mappings,
    settings,
)
from exactdocs.retrieval.constants._search_servers import ELASTIC_PAGE
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.kinds import ELASTIC_MIN_MAJOR, ElasticFlavour
from exactdocs.retrieval.models import (
    BackendHit,
    ChunkId,
    HeldVersion,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class Cluster:
    """The connection both backends of an engine keep: opened at start, closed at stop."""

    name: ElasticFlavour
    """The backend's registered name."""
    flavour: ElasticFlavour
    """The engine."""
    options: ElasticOptions
    """The checked options."""
    connect: Callable[[ElasticOptions], Engine]
    """Builds the client (no connection is made until the first request)."""
    engine: Engine | None = field(default=None, init=False)
    """The client, once opened."""

    async def open(self) -> None:
        """Connect and check the cluster is the engine named, in a version that works.

        ``IndexBackendUnavailableError`` when it cannot be reached, or is another engine or too
        old; the client is closed then.
        """
        if self.engine is None:
            self.engine = self.connect(self.options)
        try:
            await self._check(self.engine)
        except BaseException:
            await self.close()  # a start that failed leaves no client open
            raise

    async def _check(self, engine: Engine) -> None:
        """Check the cluster is the engine named, in a version that works.

        Args:
            engine: The client.

        Raises:
            IndexBackendUnavailableError: It is another engine, or too old.
        """
        about = (await engine.request(HTTPMethod.GET, "/")).body
        version = about.get("version", {}) if isinstance(about.get("version"), dict) else {}
        is_opensearch = version.get("distribution") == "opensearch"
        if is_opensearch != (self.flavour == ElasticFlavour.OPENSEARCH):
            found = "OpenSearch" if is_opensearch else "Elasticsearch"
            reason = f"the cluster at the configured url is {found}, not {self.flavour}"
            raise IndexBackendUnavailableError(self.name, reason)
        number = str(version.get("number", "0"))
        first = number.partition(".")[0]
        major = int(first) if first.isdigit() else 0
        if major < ELASTIC_MIN_MAJOR[self.flavour]:
            reason = f"version {number} is too old (needs {ELASTIC_MIN_MAJOR[self.flavour]}.0+)"
            raise IndexBackendUnavailableError(self.name, reason)

    async def close(self) -> None:
        """Close the client, if opened."""
        if self.engine is not None:
            engine, self.engine = self.engine, None
            await engine.close()

    async def send(
        self,
        method: HTTPMethod,
        path: str,
        *,
        body: object = None,
        params: Mapping[str, str] | None = None,
        ndjson: bool = False,
        allow: Collection[int] = (),
    ) -> Answer:
        """Send a request on the opened client.

        Args:
            method: The method.
            path: The path.
            body: The body.
            params: The query string.
            ndjson: The body is ``_bulk`` text.
            allow: Error statuses answered instead of raised.

        Returns:
            The answer.

        Raises:
            IndexBackendUnavailableError: Not opened, unreachable, or an error status.
        """
        if self.engine is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        return await self.engine.request(
            method, path, body=body, params=params, ndjson=ndjson, allow=allow
        )

    async def create_index(self, index: str, dimensions: int | None) -> None:
        """Create an index with ExactDocs' settings and mappings; one that exists is kept.

        Args:
            index: Its name.
            dimensions: Its vector field's dimensions; ``None`` for the search index.

        Raises:
            IndexBackendUnavailableError: The cluster refused it.
        """
        if (
            await self.send(HTTPMethod.HEAD, f"/{index}", allow=(HTTPStatus.NOT_FOUND,))
        ).status != HTTPStatus.NOT_FOUND:
            return
        body = {
            "settings": settings(self.options, self.flavour),
            "mappings": mappings(self.flavour, dimensions),
        }
        answer = await self.send(
            HTTPMethod.PUT, f"/{index}", body=body, allow=(HTTPStatus.BAD_REQUEST,)
        )
        if answer.status == HTTPStatus.BAD_REQUEST and not already_exists(answer.body):
            raise IndexBackendUnavailableError(self.name, error_reason(answer.status, answer.body))

    async def bulk(self, index: str, actions: Sequence[tuple[Json, Json | None]]) -> None:
        """Write documents (index or delete actions) and wait until they are searchable.

        Args:
            index: The index.
            actions: Each action line and its document (``None`` for a delete).

        Raises:
            IndexBackendUnavailableError: The cluster refused one of them.
        """
        if not actions:
            return
        lines = []
        for action, document in actions:
            lines.append(json.dumps(action, ensure_ascii=False))
            if document is not None:
                lines.append(json.dumps(document, ensure_ascii=False))
        answer = await self.send(
            HTTPMethod.POST,
            f"/{index}/_bulk",
            body="\n".join(lines) + "\n",
            params={"refresh": self.options.refresh},
            ndjson=True,
        )
        if not answer.body.get("errors"):
            return
        for item in answer.body.get("items", []):
            result = next(iter(item.values()), {})
            error = result.get("error")
            if error:
                reason = error_reason(int(result.get("status", 500)), {"error": error})
                raise IndexBackendUnavailableError(self.name, f"bulk: {reason}")

    async def delete_where(self, index: str, query: Json) -> None:
        """Delete the documents matching a query; a missing index has nothing to delete.

        Args:
            index: The index, or a pattern of indexes.
            query: The query.
        """
        await self.send(
            HTTPMethod.POST,
            f"/{index}/_delete_by_query",
            body={"query": query},
            params={
                "refresh": "true",
                "conflicts": "proceed",
                "ignore_unavailable": "true",
                "allow_no_indices": "true",
            },
            allow=(HTTPStatus.NOT_FOUND,),
        )

    async def held(self, index: str, library: str | None) -> list[HeldVersion]:
        """List the versions an index holds documents of, and how many, page by page.

        Args:
            index: The index.
            library: Only this library's, if given.

        Returns:
            One per version, by manifest ID; none for a missing index.
        """
        query: Json = {"term": {"library": library}} if library is not None else {"match_all": {}}
        held: list[HeldVersion] = []
        after: Json | None = None
        while True:
            composite: Json = {
                "size": ELASTIC_PAGE,
                "sources": [
                    {"manifest_id": {"terms": {"field": "manifest_id"}}},
                    {"library": {"terms": {"field": "library"}}},
                ],
            }
            if after is not None:
                composite["after"] = after
            answer = await self.send(
                HTTPMethod.POST,
                f"/{index}/_search",
                body={"size": 0, "query": query, "aggs": {"held": {"composite": composite}}},
                allow=(HTTPStatus.NOT_FOUND,),
            )
            if answer.status == HTTPStatus.NOT_FOUND:
                return held
            found = answer.body.get("aggregations", {}).get("held", {})
            buckets = found.get("buckets", [])
            held.extend(
                HeldVersion(
                    manifest_id=b["key"]["manifest_id"],
                    library=b["key"]["library"],
                    entries=int(b["doc_count"]),
                )
                for b in buckets
            )
            after = found.get("after_key")
            if len(buckets) < ELASTIC_PAGE or after is None:
                return held

    async def ranked(self, index: str, body: Json) -> list[BackendHit]:
        """Run a BM25 search sorted best first, then by chunk ID and manifest ID.

        Args:
            index: The index.
            body: The search, without its sort.

        Returns:
            The hits; none for a missing index.
        """
        body = {
            **body,
            "_source": False,
            "track_scores": True,
            "sort": [{"_score": "desc"}, {"chunk_id": "asc"}, {"manifest_id": "asc"}],
        }
        answer = await self.send(
            HTTPMethod.POST, f"/{index}/_search", body=body, allow=(HTTPStatus.NOT_FOUND,)
        )
        return [
            BackendHit(manifest_id=h["sort"][2], chunk_id=ChunkId(h["sort"][1]), score=h["sort"][0])
            for h in answer.body.get("hits", {}).get("hits", [])
        ]
