"""Names and patterns recognized by the convention checks."""

import ast
import re
from pathlib import Path
from typing import Final

PACKAGES: Final[Path] = Path(__file__).resolve().parents[4]
"""Root of the Python workspace."""
GENERATED_PARTS: Final[frozenset[str]] = frozenset({"_web"})
"""Exclude bundled web code everywhere. Handwritten revisions still need duplicate checks."""
EXCLUDED_PARTS: Final[frozenset[str]] = GENERATED_PARTS | {"migrations"}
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
TYPE_FACTORIES: Final[set[str]] = {"NewType", "TypeVar"}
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

MAX_LINES: Final[int] = 300
"""Physical lines allowed in one module, including a final unterminated line."""
MAX_OUT: Final[int] = 15
"""Review threshold for outgoing dependencies and builder inputs."""
MAX_IN: Final[int] = 10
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
DATA_BASES: Final[set[str]] = {
    "BaseModel",
    "RootModel",
    "BaseSettings",
    "TypedDict",
    "NamedTuple",
    "Enum",
    "IntEnum",
    "StrEnum",
    "Flag",
    "IntFlag",
}
"""Data and enumeration bases recognized on declaration layers."""

BRIDGE_CLASSES: Final[set[str]] = {
    "CatalogActiveManifests",
    "CatalogArticleSuggestions",
    "CatalogArticleTitles",
    "CatalogCollector",
    "CatalogCreationIds",
    "CatalogDefaultVersions",
    "CatalogImportedTags",
    "CatalogInstructionFiles",
    "CatalogKnownLibraries",
    "CatalogLibraries",
    "CatalogLibraryIds",
    "CatalogLibraryLogos",
    "CatalogLibrarySettings",
    "CatalogLibrarySources",
    "CatalogLibraryVersions",
    "CatalogManualTags",
    "CatalogNewLibraries",
    "CatalogRemovals",
    "CatalogRenamedPaths",
    "CatalogSearchableVersions",
    "CatalogStoredArticles",
    "CatalogVersionArticles",
    "CatalogVersionCopier",
    "CatalogVersionPublisher",
    "IdentityAccessPolicy",
    "IdentityLeaderboardPeople",
    "IdentitySearchers",
    "RetrievalChunkIndex",
    "RetrievalCollector",
    "RetrievalGuidancePolicy",
    "RetrievalVersionEmbedder",
}
"""Registered bridge implementations. A move cannot silently drop one."""
