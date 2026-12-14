"""Syntax the convention checks recognise: types, bases, decorators and docstring sections."""

import ast
import re
from typing import Final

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
