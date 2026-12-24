"""The columns of a table, and how its full-text index cuts words."""

import pyarrow as pa
from lancedb.index import FTS

from exactdocs.retrieval.constants._embedded import LANCEDB_WORD_COLUMNS


def table_schema(dimensions: int | None) -> pa.Schema:
    """Describe a table: the search table, or a space's (with its vectors).

    Args:
        dimensions: The space's dimensions; ``None`` for the search table.

    Returns:
        The Arrow schema.
    """
    fields = [
        pa.field("manifest_id", pa.string(), nullable=False),
        pa.field("library", pa.string(), nullable=False),
        pa.field("version_id", pa.string(), nullable=False),
        pa.field("chunk_id", pa.string(), nullable=False),
        pa.field("article_path", pa.string(), nullable=False),
        pa.field("tags", pa.list_(pa.string()), nullable=False),
        *(pa.field(column, pa.string(), nullable=False) for column in LANCEDB_WORD_COLUMNS),
    ]
    if dimensions is not None:
        fields.append(pa.field("vector", pa.list_(pa.float32(), dimensions), nullable=False))
    return pa.schema(fields)


def words_index() -> FTS:
    """Configure a full-text column: split on spaces only, the words as written.

    The columns hold ``identifier_tokens``' words (casefolded, ``retry_policy`` kept whole
    beside its parts); no stemming, stop words or folding is added.

    Returns:
        The index configuration.
    """
    return FTS(
        base_tokenizer="whitespace",
        lower_case=False,
        stem=False,
        remove_stop_words=False,
        ascii_folding=False,
        max_token_length=None,
    )
