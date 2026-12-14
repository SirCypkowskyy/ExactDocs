"""Size thresholds, the layer order, bridge directions and the libraries each layer may use."""

import json
from typing import Final

from archcheck.constants._paths import PACKAGES

_LIMITS: Final[dict[str, int]] = json.loads(
    (PACKAGES.parent / "web/scripts/constants.json").read_text(encoding="utf-8")
)["limits"]
"""Thresholds shared with the web analyzer."""
MAX_LINES: Final[int] = _LIMITS["MAX_LINES"]
"""Physical lines allowed in one module, including a final unterminated line."""
MAX_OUT: Final[int] = _LIMITS["MAX_OUT"]
"""Review threshold for outgoing dependencies and builder inputs."""
MAX_IN: Final[int] = _LIMITS["MAX_IN"]
"""Review threshold for incoming dependencies."""
LAYERS: Final[tuple[str, ...]] = (
    "constants",
    "errors",
    "models",
    "dtos",
    "ports",
    "use_cases",
    "module",
)
"""Allowed dependency order, from innermost to outermost."""
LITERAL_CALLS: Final[set[str]] = {
    "re.compile",
    "types.MappingProxyType",
    "datetime.timedelta",
    "frozenset",
    "pathlib.Path",
    "pathlib.PurePath",
    "pathlib.PurePosixPath",
}
"""Known constructors for immutable bindings with fixed arguments."""
BRIDGE_ROOT: Final[str] = "exactdocs.bootstrap.bridges"
"""Flat module or package defining cross-domain adapters."""
BRIDGE_DIRECTIONS: Final[set[tuple[str, str]]] = {
    ("retrieval", "catalog"),
    ("ingestion", "catalog"),
    ("ingestion", "retrieval"),
    ("catalog", "identity"),
    ("retrieval", "identity"),
    ("ingestion", "identity"),
    ("usage", "identity"),
}
"""Runtime domain edges, from consumer to provider."""
ENUM_BASES: Final[set[str]] = {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}
"""Enumeration members are declarations, including error reasons."""
DATA_BASES: Final[set[str]] = ENUM_BASES | {
    "BaseModel",
    "RootModel",
    "BaseSettings",
    "TypedDict",
    "NamedTuple",
}
"""Data and enumeration bases recognized on declaration layers."""

DATABASE_LIBRARIES: Final[list[str]] = [
    "sqlalchemy*",
    "alembic*",
    "aiosqlite*",
    "turso_serverless*",
]
"""Database packages confined to driven adapters and bootstrap."""
FRAMEWORKS: Final[list[str]] = [
    "fastapi*",
    "fastmcp*",
    "starlette*",
    "uvicorn*",
    "httpx*",
    "dbos*",
    "argon2*",
    # MCP Apps UI (#115): built by the MCP adapters only.
    "prefab_ui*",
    *DATABASE_LIBRARIES,
    # The AI stack (the `[ai]` and `[local]` extras): adapters and bootstrap only, imported once
    # a model is configured (docs/decisions/ai-retrieval/delivery.md, "Where the code lives").
    "pydantic_ai*",
    "pydantic_monty*",
    "fastembed*",
    "onnxruntime*",
    "sqlite_vec*",
    "pgvector*",
]
"""Framework patterns shared by ArchUnit and the resolved dependency report."""
PYDANTIC_LAYERS: Final[tuple[str, ...]] = ("models", "errors")
"""Layers that cannot depend on Pydantic."""
