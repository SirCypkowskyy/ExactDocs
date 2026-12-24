"""The properties of a collection."""

from weaviate.classes.config import DataType, Property, Tokenization

from exactdocs.retrieval.constants._search_servers import WEAVIATE_TEXT_FIELDS


def collection_schema() -> list[Property]:
    """Return the properties every collection is created with.

    The identifiers are whole values (``field`` tokenization) for exact filters and grouping;
    the three text properties are split on whitespace only, as ``identifier_tokens`` already cut
    the words (``retry_policy`` stays one token next to ``retry`` and ``policy``).

    Returns:
        The properties.
    """
    keys = [
        Property(
            name=name,
            data_type=DataType.TEXT,
            tokenization=Tokenization.FIELD,
            index_searchable=False,
            index_filterable=True,
        )
        for name in ("manifest_id", "library", "version_id", "chunk_id", "held_key")
    ]
    words = [
        Property(
            name=name,
            data_type=DataType.TEXT,
            tokenization=Tokenization.WHITESPACE,
            index_searchable=True,
            index_filterable=True,
        )
        for name in WEAVIATE_TEXT_FIELDS
    ]
    return [
        *keys,
        Property(
            name="article_path",
            data_type=DataType.TEXT,
            tokenization=Tokenization.FIELD,
            index_searchable=False,
            index_filterable=False,
        ),
        Property(
            name="tags",
            data_type=DataType.TEXT_ARRAY,
            tokenization=Tokenization.FIELD,
            index_searchable=False,
            index_filterable=True,
        ),
        *words,
    ]
