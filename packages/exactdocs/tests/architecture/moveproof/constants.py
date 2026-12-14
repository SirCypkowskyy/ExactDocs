"""Names, paths and finding kinds of the move proof."""

import ast
from pathlib import Path
from typing import Final

SOURCE_TREES: Final[str] = "packages/*/src/**"
"""Glob of everything below the source roots, where a symbolic link would hide a module."""
SOURCES: Final[str] = f"{SOURCE_TREES}/*.py"
"""Glob of the production Python the proof covers, matched against repository paths."""
VERDICT: Final[Path] = Path("reports/move-proof.json")
"""Machine-readable result of the last run."""
SYMLINK: Final[str] = "120000"
"""Git's file mode for a symbolic link, whose target the proof would not read."""
EXPORTS: Final[str] = "__all__"
"""Export list, compared as a set of names for each module."""
COMPUTED: Final[frozenset[str]] = frozenset({"*"})
"""Stands for an export list that is not one literal list of names."""
FUTURE: Final[str] = "__future__"
"""Module whose imports change how the statements below them compile."""
UNNAMED: Final[str] = "<statement>"
"""Printed for a module statement that binds no single name."""
MODULE_FILES: Final[frozenset[str]] = frozenset(
    {"__cached__", "__file__", "__loader__", "__path__", "__spec__"}
)
"""Names a module binds to where its file is, so they follow the file's path."""
MODULE_NAMES: Final[frozenset[str]] = MODULE_FILES | {"__doc__", "__name__", "__package__"}
"""Names every module binds to its own identity."""
COMPILER_SYMBOLS: Final[frozenset[str]] = frozenset({"__conditional_annotations__"})
"""Names the compiler adds to a symbol table that no source reads."""
NAMESPACE_BUILTINS: Final[frozenset[str]] = frozenset(
    {"dir", "eval", "exec", "globals", "locals", "vars"}
)
"""Builtins that read or write the namespace of the module they are called in."""
STAR: Final[str] = "*"
"""Stands in a module's table for the names of a star import, which cannot be listed."""
DEFINED: Final[str] = ""
"""Target of a name its own module defines, as opposed to one it imports."""
SEVERAL: Final[str] = " | "
"""Joins the origins of a name that is bound in more than one way."""
IMPORTABLE: Final[frozenset[str]] = frozenset({".pth", ".pyc", ".pyd", ".pyo", ".so"})
"""Suffixes of files Python can load in place of a source the proof reads."""
COOKIE: Final[str] = r"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)"
"""Encoding declaration on one of a file's first two lines (PEP 263)."""
DEFINITIONS: Final[tuple[type[ast.stmt], ...]] = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
)
"""Statements that define a function or a class."""
BINDINGS: Final[tuple[type[ast.stmt], ...]] = (
    *DEFINITIONS,
    ast.Assign,
    ast.AnnAssign,
    ast.TypeAlias,
)
"""Statements that exist to bind a name; any other statement is there for what it does."""
HOOKS: Final[frozenset[str]] = frozenset({"__init_subclass__", "__pydantic_init_subclass__"})
"""Methods a base class defines to run code whenever a subclass is defined."""
LOGGER: Final[str] = "logging.getLogger"
"""Callee of the one statement each module may repeat: its logger, named after the module."""
INERT: Final[frozenset[str]] = frozenset(
    {
        "abc.abstractmethod",
        "builtins.classmethod",
        "builtins.dict",
        "builtins.frozenset",
        "builtins.len",
        "builtins.list",
        "builtins.object",
        "builtins.property",
        "builtins.set",
        "builtins.staticmethod",
        "builtins.str",
        "builtins.tuple",
        "contextlib.asynccontextmanager",
        "contextlib.contextmanager",
        "contextvars.ContextVar",
        "dataclasses.dataclass",
        "dataclasses.field",
        "datetime.timedelta",
        "enum.Enum",
        "enum.StrEnum",
        "functools.cache",
        "functools.lru_cache",
        "logging.getLogger",
        "pathlib.Path",
        "pydantic.BaseModel",
        "pydantic.ConfigDict",
        "pydantic.Field",
        "pydantic.StringConstraints",
        "pydantic.computed_field",
        "pydantic.field_validator",
        "pydantic.model_validator",
        "re.compile",
        "threading.Lock",
        "types.MappingProxyType",
        "typing.NamedTuple",
        "typing.NewType",
        "typing.Protocol",
        "typing.TypeVar",
        "typing.TypedDict",
        "typing.final",
        "typing.overload",
        "typing.override",
        "typing.runtime_checkable",
        "uuid.UUID",
    }
)
"""Callees, decorators and base classes that register nothing when a module is imported.

Builtin exceptions and methods of literals count as well. Everything else is taken to act."""
BUILTIN: Final[str] = "builtin"
"""Origin of a name its module does not bind and the builtins provide."""
UNRESOLVED: Final[str] = "unresolved"
"""Origin the proof cannot follow, which is a discrepancy on either side."""
UNBOUND: Final[str] = "unbound"
"""Printed for a name a module no longer binds."""

MOVED: Final[str] = "moved"
"""The same statement, now in another module."""
CHANGED: Final[str] = "changed"
"""A statement of that name exists on both sides with a different syntax tree."""
VANISHED: Final[str] = "vanished"
"""A base statement or effect-only import with no counterpart at the head."""
APPEARED: Final[str] = "appeared"
"""A head statement with no counterpart at the base."""
DUPLICATED: Final[str] = "duplicated"
"""A head statement copying a base statement that already has its counterpart."""
REBOUND: Final[str] = "rebound"
"""A name that now comes from somewhere else, or from somewhere the proof cannot follow."""
UNLOADED: Final[str] = "unloaded"
"""A moved statement that acts on import, in a module nothing that loaded its old one imports."""
REORDERED: Final[str] = "reordered"
"""A statement that runs in another order than the ones it shares both modules with."""
EXPORTED: Final[str] = "exports"
"""A module whose export list names other things than before, or cannot be read."""
