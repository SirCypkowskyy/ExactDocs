"""How libSQL is reached: a server over HTTP, or a local file in this process."""

from exactdocs.retrieval.adapters.driven.libsql_index._engines._errors import StatementError
from exactdocs.retrieval.adapters.driven.libsql_index._engines._file import FileEngine
from exactdocs.retrieval.adapters.driven.libsql_index._engines._http import HttpEngine
from exactdocs.retrieval.adapters.driven.libsql_index._engines._protocol import (
    Engine,
    Row,
    Statement,
)

__all__ = [
    "Engine",
    "FileEngine",
    "HttpEngine",
    "Row",
    "Statement",
    "StatementError",
]
