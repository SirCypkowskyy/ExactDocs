"""Filling the SQL templates with a space's vector table."""

from exactdocs.retrieval.adapters.driven.vector_tables import vector_table
from exactdocs.retrieval.models import EmbeddingSpaceId


def for_space(sql: str, space_id: EmbeddingSpaceId, **values: object) -> str:
    """Fill an SQL template with the space's vector table and the template's other values.

    Args:
        sql: The template, with ``{table}``.
        space_id: The space.
        values: What else the template names.

    Returns:
        The SQL.
    """
    return sql.format(table=vector_table(space_id), **values)
