"""pgvector's Python package, imported only when a vector is sent."""

import importlib
from typing import Any

from sqlalchemy.types import TypeEngine

from exactdocs.retrieval.constants._indexes._vectors import PGVECTOR_MODULE


def pgvector_type() -> TypeEngine[Any]:
    """Return pgvector's SQLAlchemy type, importing its package (``[ai]`` extra) only now.

    Returns:
        A ``VECTOR``: it sends a list of floats as pgvector's text form.
    """
    return importlib.import_module(PGVECTOR_MODULE).VECTOR()
