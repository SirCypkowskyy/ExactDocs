"""The layer order, kernel value layers, bridge directions and the libraries each layer may use."""

from typing import Final

KERNEL_VALUE_LAYERS: Final[set[str]] = {"listing", "network", "pagination"}
"""Kernel modules holding shared business values."""
LAYERS: Final[tuple[str, ...]] = (
    "constants",
    "kinds",
    "errors",
    "models",
    "dtos",
    "ports",
    "use_cases",
    "module",
)
"""Allowed dependency order, from innermost to outermost."""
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
BRIDGE_GROUPS: Final[frozenset[str]] = frozenset(consumer for consumer, _ in BRIDGE_DIRECTIONS)
"""Consumers a bridge group may be named after: ``bridges/_ingestion/`` serves ingestion."""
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
PYDANTIC_LAYERS: Final[tuple[str, ...]] = ("kinds", "models", "errors")
"""Layers that cannot depend on Pydantic."""
BOUNDARY_LAYERS: Final[frozenset[str]] = frozenset({"dtos", "ports"})
"""Layers that driving adapters and other domains take a domain's types from (domains.md)."""
