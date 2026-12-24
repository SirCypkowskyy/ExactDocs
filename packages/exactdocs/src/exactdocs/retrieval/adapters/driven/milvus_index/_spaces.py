"""The spaces' collections: made when missing, loaded, listed and dropped."""

from dataclasses import dataclass

from pymilvus import CollectionSchema, DataType, Function, FunctionType, MilvusClient
from pymilvus.milvus_client.index import IndexParams

from exactdocs.retrieval.adapters.driven.milvus_index._connection import MilvusConnection
from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_ID_LENGTH,
    MILVUS_SPACE_SUFFIX,
    MILVUS_SPARSE_FIELD,
    MILVUS_TAG_LENGTH,
    MILVUS_TAGS_CAPACITY,
    MILVUS_TEXT_FIELD,
    MILVUS_TEXT_LENGTH,
    MILVUS_VECTOR_FIELD,
)
from exactdocs.retrieval.models import EmbeddingSpaceId


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MilvusSpaces(MilvusConnection):
    """The collection of each space of ``MilvusVectorBackend``."""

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
