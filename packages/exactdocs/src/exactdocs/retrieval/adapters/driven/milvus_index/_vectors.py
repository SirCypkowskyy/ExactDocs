"""The vector backend: rows written to a space's collection, and the search."""

import asyncio
from collections import Counter
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pymilvus import CollectionSchema, DataType, Function, FunctionType, MilvusClient
from pymilvus.milvus_client.index import IndexParams

from exactdocs.retrieval.adapters.driven.milvus_index._client import reason_for, release_lite
from exactdocs.retrieval.adapters.driven.milvus_index._queries import (
    cosine_distance,
    listed,
    literal,
    search_filter,
)
from exactdocs.retrieval.adapters.driven.milvus_index._rows import row_key, table_row
from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_BACKEND,
    MILVUS_DEFAULT_COLLECTION,
    MILVUS_DEFAULT_CONSISTENCY,
    MILVUS_DEFAULT_TIMEOUT_SECONDS,
    MILVUS_DELETE_BATCH,
    MILVUS_ID_LENGTH,
    MILVUS_QUERY_BATCH,
    MILVUS_RETURNED,
    MILVUS_SERVER_SCHEMES,
    MILVUS_SPACE_SUFFIX,
    MILVUS_SPARSE_FIELD,
    MILVUS_TAG_LENGTH,
    MILVUS_TAGS_CAPACITY,
    MILVUS_TEXT_FIELD,
    MILVUS_TEXT_LENGTH,
    MILVUS_TIE_MARGIN,
    MILVUS_TOP_K,
    MILVUS_UPSERT_BATCH,
    MILVUS_VECTOR_FIELD,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)
from exactdocs_kernel import OutboundNetwork


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MilvusVectorBackend:
    """Implements ``ports.driven.VectorBackend`` on Milvus (a server, Zilliz Cloud or Lite)."""

    uri: str
    """A server's URI (``http(s)://host:port``), or Milvus Lite's absolute ``.db`` path."""
    token: str | None = field(default=None, repr=False)
    """The server's token (``user:password`` or an API key); ``None`` for none."""
    db_name: str | None = None
    """The Milvus database the collections are in; ``None`` for the default one."""
    collection: str = MILVUS_DEFAULT_COLLECTION
    """The prefix of every collection's name."""
    timeout: float = MILVUS_DEFAULT_TIMEOUT_SECONDS
    """Seconds one call may take."""
    consistency_level: str = MILVUS_DEFAULT_CONSISTENCY
    """The consistency new collections are created with."""
    bm25: bool = False
    """New collections keep the words for BM25 (``MilvusHybridVectorBackend`` sets it)."""
    network: OutboundNetwork = field(default_factory=OutboundNetwork, repr=False)
    """The outbound proxy, NO_PROXY and CA bundle a server is reached with (#538)."""
    name: str = MILVUS_BACKEND
    """The registered name."""
    _client: MilvusClient | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _fields: dict[str, frozenset[str]] = field(default_factory=dict, init=False, repr=False)
    """The fields of each collection seen to exist and loaded, in this process."""
    _setting_up: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    """Lets one task create or load a collection at a time."""

    def channel_options(self) -> dict[str, Any]:
        """The gRPC channel's proxy and trust, from the outbound settings (#538).

        gRPC would otherwise read the proxy variables itself: the channel is told the proxy
        explicitly (``grpc.http_proxy``, credentials included), or to use none; a TLS server's
        certificate is checked against the CA bundle when one is set.

        Returns:
            ``MilvusClient`` keywords; none for Milvus Lite.
        """
        if self.local:
            return {}
        proxy = self.network.proxy_for(self.uri)
        options = {"grpc.http_proxy": proxy} if proxy else {"grpc.enable_http_proxy": 0}
        channel: dict[str, Any] = {"grpc_options": options}
        if self.network.ca_bundle is not None and self.uri.startswith("https"):
            channel["server_pem_path"] = self.network.ca_bundle
        return channel

    @property
    def local(self) -> bool:
        """Whether this is Milvus Lite (a local ``.db`` directory) rather than a server."""
        return not self.uri.startswith(MILVUS_SERVER_SCHEMES)

    async def open(self) -> None:
        """Connect and check that Milvus answers (and takes the token)."""
        await self.close()

        def connect() -> MilvusClient:
            """Make the client and ask the server's version (Milvus Lite starts here).

            Returns:
                The connected client.
            """
            if self.local:
                Path(self.uri).parent.mkdir(parents=True, exist_ok=True)
            client = MilvusClient(
                uri=self.uri,
                token=self.token or "",
                db_name=self.db_name or "",
                timeout=self.timeout,
                **self.channel_options(),
            )
            try:
                client.get_server_version(timeout=self.timeout)
            except BaseException:
                client.close()
                raise
            return client

        self._client = await self._call(connect)
        self._fields.clear()

    async def close(self) -> None:
        """Close the client, if open (and stop Milvus Lite's engine for the directory)."""
        client, self._client = self._client, None
        if client is None:
            return
        await asyncio.to_thread(client.close)
        if self.local:
            await asyncio.to_thread(release_lite, self.uri)

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' rows in the space's collection (created when missing).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        del manifest  # every entry names its manifest
        with_vectors = [e for e in entries if e.vector is not None]
        if not with_vectors:
            return
        collection = self._space(space.id)
        fields = await self._ensure(collection, space.spec.dimensions)
        hybrid = MILVUS_TEXT_FIELD in fields
        client = self._open()
        for start in range(0, len(with_vectors), MILVUS_UPSERT_BATCH):
            rows = [
                table_row(e, e.vector or (), hybrid=hybrid)
                for e in with_vectors[start : start + MILVUS_UPSERT_BATCH]
            ]
            await self._call(
                lambda rows=rows: client.upsert(collection, rows, timeout=self.timeout)
            )

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of one version in one space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        collection = self._space(space_id)
        if not chunk_ids or not await self._exists(collection):
            return
        client = self._open()
        keys = [row_key(manifest_id, c) for c in dict.fromkeys(chunk_ids)]
        for start in range(0, len(keys), MILVUS_DELETE_BATCH):
            batch = keys[start : start + MILVUS_DELETE_BATCH]
            await self._call(
                lambda batch=batch: client.delete(collection, ids=batch, timeout=self.timeout)
            )

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every entry of these versions, in every space's collection.

        Args:
            manifest_ids: The versions.
        """
        wanted = list(dict.fromkeys(manifest_ids))
        if not wanted:
            return
        client = self._open()
        for collection in await self._spaces():
            await self._ensure_loaded(collection)
            for start in range(0, len(wanted), MILVUS_DELETE_BATCH):
                where = f"manifest_id in {listed(wanted[start : start + MILVUS_DELETE_BATCH])}"
                await self._call(
                    lambda collection=collection, where=where: client.delete(
                        collection, filter=where, timeout=self.timeout
                    )
                )

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop a space's collection; nothing to do for an unknown space.

        Args:
            space_id: The space.
        """
        collection = self._space(space_id)
        client = self._open()
        async with self._setting_up:
            self._fields.pop(collection, None)
            if await self._call(lambda: client.has_collection(collection, timeout=self.timeout)):
                await self._call(lambda: client.drop_collection(collection, timeout=self.timeout))

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's entries per version (the drift check).

        A server counts them grouped by version in one query; Milvus Lite, which has no grouped
        count (or a server that refuses one), has them read a page at a time.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID; none for an unknown space.
        """
        collection = self._space(space_id)
        if not await self._exists(collection):
            return []
        where = 'manifest_id != ""' if library is None else f"library == {literal(library)}"
        try:
            counted = await self._grouped(collection, where)
        except IndexBackendUnavailableError:  # a server that refuses grouping: count row by row
            counted = None
        if counted is None:
            counted = await self._counted(collection, where)
        return [
            HeldVersion(manifest_id=m, library=lib, entries=n)
            for (m, lib), n in sorted(counted.items())
            if n
        ]

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Return the versions' entries nearest to the query, filtered in Milvus.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        collection = self._space(space.id)
        if not manifest_ids or limit <= 0 or not await self._exists(collection):
            return []
        client = self._open()
        where = search_filter(manifest_ids, tag_filter)
        depth = min(MILVUS_TOP_K, limit + MILVUS_TIE_MARGIN)
        found = await self._call(
            lambda: client.search(
                collection,
                data=[[float(v) for v in query]],
                anns_field=MILVUS_VECTOR_FIELD,
                filter=where,
                limit=depth,
                output_fields=list(MILVUS_RETURNED),
                search_params={"metric_type": "COSINE"},
                timeout=self.timeout,
            )
        )
        wanted = set(manifest_ids)
        hits = [
            BackendNeighbour(
                manifest_id=str(hit["entity"]["manifest_id"]),
                chunk_id=ChunkId(str(hit["entity"]["chunk_id"])),
                distance=cosine_distance(float(hit["distance"])),
            )
            for hit in (found[0] if found else [])
            if hit["entity"]["manifest_id"] in wanted
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    def _open(self) -> MilvusClient:
        """Return the open client.

        Returns:
            The client.

        Raises:
            IndexBackendUnavailableError: ``open()`` was not called, or ``close()`` was.
        """
        if self._client is None:
            raise IndexBackendUnavailableError(self.name, "not open")
        return self._client

    async def _call[T](self, work: Callable[[], T]) -> T:
        """Run one client call in a worker thread, turning any failure into the domain's error.

        Args:
            work: The call.

        Returns:
            What it returned.

        Raises:
            IndexBackendUnavailableError: Milvus did not answer, or answered with an error.
        """
        try:
            return await asyncio.to_thread(work)
        except IndexBackendUnavailableError:
            raise
        except Exception as error:  # the client raises gRPC and plain errors for transport
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error

    def _space(self, space_id: EmbeddingSpaceId) -> str:
        """Return a space's collection name.

        Args:
            space_id: The space.

        Returns:
            ``<collection>_space<id>``.
        """
        return f"{self.collection}{MILVUS_SPACE_SUFFIX}{int(space_id)}"

    async def _spaces(self) -> list[str]:
        """List this backend's collections (one per space).

        Returns:
            Their names.
        """
        client = self._open()
        prefix = f"{self.collection}{MILVUS_SPACE_SUFFIX}"
        names = await self._call(lambda: client.list_collections(timeout=self.timeout))
        return sorted(n for n in names if n.startswith(prefix) and n.removeprefix(prefix).isdigit())

    async def _exists(self, collection: str) -> bool:
        """Tell whether the collection exists; one that does is loaded for searches.

        Args:
            collection: Its name.

        Returns:
            True when it exists.
        """
        if collection in self._fields:
            return True
        return await self._ensure_loaded(collection) is not None

    async def _ensure_loaded(self, collection: str) -> frozenset[str] | None:
        """Load an existing collection (once per process) and learn its fields.

        Args:
            collection: Its name.

        Returns:
            Its fields; ``None`` when it does not exist.
        """
        if (known := self._fields.get(collection)) is not None:
            return known
        client = self._open()
        async with self._setting_up:
            if (known := self._fields.get(collection)) is not None:
                return known
            if not await self._call(
                lambda: client.has_collection(collection, timeout=self.timeout)
            ):
                return None
            described = await self._call(
                lambda: client.describe_collection(collection, timeout=self.timeout)
            )
            await self._call(lambda: client.load_collection(collection, timeout=self.timeout))
            fields = frozenset(str(f["name"]) for f in described["fields"])
            self._fields[collection] = fields
            return fields

    async def _ensure(self, collection: str, dimensions: int) -> frozenset[str]:
        """Return the collection's fields, creating (and loading) it when it does not exist.

        Args:
            collection: Its name.
            dimensions: The space's dimensions.

        Returns:
            Its fields.
        """
        if (fields := await self._ensure_loaded(collection)) is not None:
            return fields
        client = self._open()
        async with self._setting_up:
            if (known := self._fields.get(collection)) is not None:
                return known
            schema = self._schema(dimensions)
            indexes = self._indexes()
            await self._call(
                lambda: client.create_collection(
                    collection,
                    schema=schema,
                    index_params=indexes,
                    consistency_level=self.consistency_level,
                    timeout=self.timeout,
                )
            )
            fields = frozenset(f.name for f in schema.fields)
            self._fields[collection] = fields
            return fields

    def _schema(self, dimensions: int) -> CollectionSchema:
        """Return a new collection's schema.

        Args:
            dimensions: The space's dimensions.

        Returns:
            The schema: the keys, the dense vector and, for hybrid, the BM25 text and function.
        """
        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("pk", DataType.VARCHAR, is_primary=True, max_length=64)
        for name in ("manifest_id", "library", "version_id"):
            schema.add_field(name, DataType.VARCHAR, max_length=MILVUS_ID_LENGTH)
        for name in ("chunk_id", "article_path"):
            schema.add_field(name, DataType.VARCHAR, max_length=MILVUS_TEXT_LENGTH)
        schema.add_field(
            "tags",
            DataType.ARRAY,
            element_type=DataType.VARCHAR,
            max_capacity=MILVUS_TAGS_CAPACITY,
            max_length=MILVUS_TAG_LENGTH,
        )
        schema.add_field(MILVUS_VECTOR_FIELD, DataType.FLOAT_VECTOR, dim=dimensions)
        if self.bm25:
            schema.add_field(
                MILVUS_TEXT_FIELD,
                DataType.VARCHAR,
                max_length=MILVUS_TEXT_LENGTH,
                enable_analyzer=True,
                analyzer_params={"tokenizer": "standard", "filter": ["lowercase"]},
            )
            schema.add_field(MILVUS_SPARSE_FIELD, DataType.SPARSE_FLOAT_VECTOR)
            schema.add_function(
                Function(
                    name="bm25",
                    function_type=FunctionType.BM25,
                    input_field_names=[MILVUS_TEXT_FIELD],
                    output_field_names=[MILVUS_SPARSE_FIELD],
                )
            )
        return schema

    def _indexes(self) -> IndexParams:
        """Return a new collection's indexes.

        Returns:
            Cosine on the dense vector (``AUTOINDEX``: Milvus picks it), inverted indexes on the
            version and library keys (and the tags, on a server: Milvus Lite has no array
            index), and BM25's inverted index on the sparse vector for hybrid.
        """
        indexes = MilvusClient.prepare_index_params()
        indexes.add_index(MILVUS_VECTOR_FIELD, index_type="AUTOINDEX", metric_type="COSINE")
        for name in ("manifest_id", "library", "version_id"):
            indexes.add_index(name, index_type="INVERTED")
        if not self.local:
            indexes.add_index("tags", index_type="INVERTED")
        if self.bm25:
            indexes.add_index(
                MILVUS_SPARSE_FIELD, index_type="SPARSE_INVERTED_INDEX", metric_type="BM25"
            )
        return indexes

    async def _grouped(self, collection: str, where: str) -> Counter[tuple[str, str]] | None:
        """Count the matching rows per version with one grouped query (a server).

        Args:
            collection: The collection.
            where: Which rows.

        Returns:
            The counts by (manifest, library); ``None`` when Milvus did not group them (Milvus
            Lite), or there may be more versions than one query returns.
        """
        client = self._open()
        rows = await self._call(
            lambda: client.query(
                collection,
                filter=where,
                output_fields=["manifest_id", "library", "count(*)"],
                group_by_fields=["manifest_id", "library"],
                limit=MILVUS_TOP_K,
                timeout=self.timeout,
            )
        )
        if len(rows) >= MILVUS_TOP_K or any("manifest_id" not in r for r in rows):
            return None
        return Counter(
            {(str(r["manifest_id"]), str(r["library"])): int(r["count(*)"]) for r in rows}
        )

    async def _counted(self, collection: str, where: str) -> Counter[tuple[str, str]]:
        """Count the matching rows per version by reading them a page at a time.

        Args:
            collection: The collection.
            where: Which rows.

        Returns:
            The counts by (manifest, library).
        """
        client = self._open()

        def count() -> Counter[tuple[str, str]]:
            """Read the rows a page at a time, counting them by version.

            Returns:
                The counts by (manifest, library).
            """
            counted: Counter[tuple[str, str]] = Counter()
            pages = client.query_iterator(
                collection,
                batch_size=MILVUS_QUERY_BATCH,
                filter=where,
                output_fields=["manifest_id", "library"],
                timeout=self.timeout,
            )
            try:
                while page := pages.next():
                    counted.update((str(r["manifest_id"]), str(r["library"])) for r in page)
            finally:
                pages.close()
            return counted

        return await self._call(count)
