"""Names and patterns recognized by the convention checks."""

import ast
import json
import re
from pathlib import Path
from typing import Final

from archcheck.rules import Rule

PACKAGES: Final[Path] = Path(__file__).resolve().parents[4]
"""Root of the Python workspace."""
BUNDLED_WEB: Final[Path] = Path("exactdocs/src/exactdocs/_web")
"""Only the ignored bundle below packages, never a namesake in another domain."""
EXCLUDED_PARTS: Final[frozenset[str]] = frozenset({"migrations"})
"""Alembic revision conventions differ from those of the application."""
FIXTURES: Final[Path] = Path(__file__).resolve().parents[1] / "fixtures" / "conventions"
"""Sources used to pin convention diagnostics."""
FIXTURE_PATHS: Final[dict[str, str]] = {
    "constant_outside_constants.py": "constant_outside_constants.py",
    "constant_not_final.py": "pkg/constants.py",
    "constant_without_docstring.py": "pkg/constants/_limits.py",
    "function_without_docstring.py": "function_without_docstring.py",
    "docstring_missing_args.py": "docstring_missing_args.py",
    "docstring_missing_returns.py": "docstring_missing_returns.py",
    "field_without_docstring.py": "field_without_docstring.py",
    "model_without_attribute_docstrings.py": "model_without_attribute_docstrings.py",
    "dataclass_flags.py": "dataclass_flags.py",
    "marker_without_reason.py": "marker_without_reason.py",
    "good_module.py": "good_module.py",
    "good_constants.py": "pkg/constants/_limits.py",
}
"""Fixture names and virtual paths in diagnostic order."""
GENERIC_TYPES: Final[set[str]] = {
    "dict",
    "list",
    "tuple",
    "set",
    "frozenset",
    "Mapping",
    "Sequence",
    "Callable",
    "Literal",
    "Union",
    "Optional",
}
"""Subscripted types that can introduce an uppercase alias."""
KERNEL_VALUE_LAYERS: Final[set[str]] = {"listing", "network", "pagination"}
"""Kernel modules holding shared business values."""
TYPE_FACTORIES: Final[set[str]] = {"NewType", "TypeVar", "TypeVarTuple", "ParamSpec"}
"""Calls that bind types instead of constant values."""
ACCESSORS: Final[set[str]] = {"setter", "deleter"}
"""Property methods that do not document a separate result."""
PROPERTY_ACCESSORS: Final[set[str]] = ACCESSORS | {"getter"}
"""Accessors allowed to repeat the property's name."""
SCOPES: Final[tuple[type[ast.AST], ...]] = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
)
"""Syntax nodes whose contents belong to a nested scope."""
ARG_ENTRY: Final[re.Pattern[str]] = re.compile(r"\**(\w+)\s*(\([^)]*\))?\s*:")
"""A parameter entry under a Google-style argument heading."""

CONSTANT_NAME: Final[re.Pattern[str]] = re.compile(r"^_*[A-Z][A-Z0-9_]*$")
"""Uppercase binding, including private names."""
# `# conventions: allow-dict, allow-positional -- reason`; a later `# ...` comment ends the reason.
MARKER: Final[re.Pattern[str]] = re.compile(
    r"#\s*conventions:\s*(?P<names>[\w\s,-]+?)\s*(?:--\s*(?P<reason>[^#]*))?(?:#.*)?$"
)
"""Recognized dataclass exception markers and reasons."""
FLAG_MARKERS: Final[dict[str, str]] = {
    "frozen": "allow-mutable-dataclass",
    "slots": "allow-dict",
    "kw_only": "allow-positional",
}
"""Marker excusing each dataclass flag."""
DATACLASS_MODULES: Final[set[str]] = {"dataclasses", "pydantic.dataclasses"}
"""Modules exporting the dataclass decorator."""
MODEL_BASES: Final[set[str]] = {"BaseModel", "BaseSettings", "RootModel"}
"""Roots of the model inheritance walk."""
PROPERTY_DECORATORS: Final[set[str]] = {"property", "cached_property", "computed_field"}
"""Decorators that turn a method into an attribute."""
NO_VALUE: Final[set[str]] = {"None", "NoReturn", "Never"}
"""Return annotations that promise no value."""
SECTION: Final[re.Pattern[str]] = re.compile(r"^(?P<indent>\s*)(?P<name>[A-Z][A-Za-z ]*):\s*$")
"""A section header in a cleaned docstring."""
ARGS_SECTIONS: Final[set[str]] = {"Args", "Arguments"}
"""Headings that document parameters."""
RETURNS_SECTIONS: Final[set[str]] = {"Returns", "Return"}
"""Headings that document a return value."""
YIELDS_SECTIONS: Final[set[str]] = {"Yields", "Yield"}
"""Headings that document yielded values."""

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

DEBT: Final[Path] = Path("packages/exactdocs/tests/architecture/debt.tsv")
"""Flat ledger of every finding. Read only from a base that predates the shards."""
DEBT_SHARDS: Final[Path] = DEBT.with_suffix("")
"""Directory of committed findings, one sorted file per owner and one row per offending symbol."""
DEBT_OWNERS: Final[dict[str, str]] = {
    "bootstrap": "packages/exactdocs/src/exactdocs/bootstrap/",
    "catalog": "packages/exactdocs/src/exactdocs/catalog/",
    "identity": "packages/exactdocs/src/exactdocs/identity/",
    "ingestion": "packages/exactdocs/src/exactdocs/ingestion/",
    "retrieval": "packages/exactdocs/src/exactdocs/retrieval/",
    "usage": "packages/exactdocs/src/exactdocs/usage/",
    "kernel": "packages/exactdocs-kernel/",
    "web": "web/",
}
"""Source prefix behind each shard. A path outside all of them cannot carry debt."""
MAX_MODULES: Final[int] = 9
"""Python modules allowed side by side in one package directory, not counting ``__init__.py``."""
MAX_FAMILY: Final[int] = 2
"""Sibling modules that may share a name prefix before they belong in a subpackage of that name."""
FAMILY_EXEMPT: Final[frozenset[str]] = frozenset(
    {"no", "get", "list", "check", "save", "delete", "set", "find", "make", "build"}
)
"""First words that are a verb or a negation: one use case each, and none names a package."""
FILLER_WORDS: Final[tuple[str, ...]] = (
    "wiring",
    "utils",
    "util",
    "helpers",
    "helper",
    "misc",
    "common",
    "stuff",
    "impl",
)
"""Last words of a module name that say nothing about what it holds."""
DEBT_LIMITS: Final[dict[str, int]] = {
    Rule.MODULE_SIZE: MAX_LINES,
    Rule.PACKAGE_WIDTH: MAX_MODULES,
    Rule.MODULE_FAMILY: MAX_FAMILY,
    Rule.BUILDER_INPUTS: MAX_OUT,
    Rule.BUILDER_ORIGINS: MAX_OUT,
}
"""Numeric thresholds. Other violations count once per occurrence."""
PINNED_DEBT_LIMITS: Final[dict[str, int]] = {
    Rule.MODULE_SIZE: 300,
    Rule.PACKAGE_WIDTH: 9,
    Rule.MODULE_FAMILY: 2,
    Rule.BUILDER_INPUTS: 15,
    Rule.BUILDER_ORIGINS: 15,
}
"""Reviewed limits, independent of the thresholds loaded from web/scripts/constants.json."""
CANDIDATE: Final[Path] = Path("reports/debt")
"""Proposed shards for reviewing reductions after running the check."""
CHECKER: Final[Path] = DEBT.with_name("check_debt.py")
"""Presence in the base tree distinguishes an enforced comparison from initial adoption."""
ADOPTED: Final[Path] = DEBT.with_name("adopted")
"""One file per rule added after the ratchet, named after the rule, with the rows it found first."""
ADOPTABLE_RULES: Final[frozenset[str]] = frozenset(
    {
        Rule.BUILDER_TUPLE,
        Rule.BUILDER_ORIGINS,
        Rule.PACKAGE_WIDTH,
        Rule.MODULE_FAMILY,
        Rule.MODULE_NAME,
        Rule.SINGLE_IMPORTER,
        Rule.DUPLICATE_EXPORT,
    }
)
"""Rules added after the ratchet. Only these may have a list in ``adopted/``."""
ADOPTED_TUPLES: Final[Path] = ADOPTED / "builder-tuple.tsv"
"""Rows reviewed when the rule in the file name was added (#869). A base without it predates it."""
DICTATED_RESULTS: Final[frozenset[str]] = frozenset(
    {
        # SQLAlchemy calls it and unpacks the ``(args, kwargs)`` pair.
        "exactdocs.bootstrap.libsql_database.LibsqlDialect.create_connect_args",
        # ``except`` takes its exception classes as a tuple.
        "exactdocs.bootstrap.ai_sdk.call_errors",
    }
)
"""Builders exempt from builder-tuple: a caller they cannot change fixes the result's shape."""
ABSTRACT_COLLECTIONS: Final[frozenset[str]] = frozenset(
    {"Collection", "Container", "Iterable", "Reversible", "Sequence"}
)
"""Return annotations under which a tuple display is a collection, not a positional record."""
RESULT_WRAPPERS: Final[frozenset[str]] = frozenset(
    {"Annotated", "Awaitable", "Coroutine", "Optional"}
)
"""Generic annotations whose first (``Annotated``) or last argument is the result's type."""
TYPING_MODULES: Final[tuple[str, ...]] = ("typing.", "collections.abc.")
"""Prefixes of the standard modules that define the two sets above."""
BOUNDARY_LAYERS: Final[frozenset[str]] = frozenset({"dtos", "ports"})
"""Layers that driving adapters and other domains take a domain's types from (domains.md)."""
STORED_TYPES: Final[Path] = Path(__file__).resolve().parents[2] / "ingestion"
"""Directory of the lists of import paths that stored job steps name."""
STORED_TYPE_LISTS: Final[tuple[str, ...]] = ("jobs-*-types.txt", "jobs-*-errors.txt")
"""File names of those lists. Each line is one path that must stay importable."""
EXTERNAL_CONTRACTS: Final[frozenset[str]] = frozenset(
    {
        # The ``exactdocs`` console script in packages/exactdocs/pyproject.toml.
        "exactdocs.bootstrap.cli.main",
    }
)
"""Names a caller outside the source reaches by path, next to the stored step types."""
