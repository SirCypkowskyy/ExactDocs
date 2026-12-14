"""Statements, and what the compiler says they and their module bind."""

import ast
from dataclasses import dataclass

from moveproof.models._leads import Origin


@dataclass(frozen=True, slots=True, kw_only=True)
class Statement:
    """One top-level statement of a module, with its attribute docstring."""

    name: str
    """The single name it binds, or an empty string."""
    binds: frozenset[str]
    """Every name it binds in its module, loop and walrus targets included."""
    path: str
    """Repository path of its module."""
    module: str
    """Dotted import name of its module."""
    position: int
    """Its place among the statements of its module."""
    nodes: tuple[ast.stmt, ...]
    """The statement, then the docstring that follows an assignment."""
    tree: str
    """Every syntax field of the nodes except source positions."""
    text: str
    """Its source lines, decorators included, for a diff a reviewer can read."""

    @property
    def line(self) -> int:
        """Line it starts on, below its decorators."""
        return self.nodes[0].lineno

    @property
    def where(self) -> str:
        """Location printed in the verdict, as ``path:line``."""
        return f"{self.path}:{self.line}"


type Pairs = list[tuple[Statement, Statement]]
"""Statements of the base, each with its counterpart at the head."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Names:
    """What the compiler's symbol table says one statement asks of its module and gives it."""

    read: frozenset[str]
    """Names it looks up in the module's namespace or the builtins."""
    maybe: frozenset[str]
    """Names it reads from the module only if the module has them: a class attribute read
    before the class body assigns it, and a name inside a quoted annotation."""
    written: frozenset[str]
    """Module names it assigns from inside a function, through ``global``."""
    defined: frozenset[str]
    """Module names it assigns or defines when it runs."""
    namespace: frozenset[str]
    """Builtins it uses in a way that reads or writes the names of its module."""
    imported: frozenset[str]
    """Module names it binds with an import."""
    chains: frozenset[str]
    """Every attribute access on a plain name, as ``name.attribute``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Imported:
    """One name of an import statement, resolved against the package it stands in."""

    text: str
    """The import reduced to this name, without its alias."""
    local: str
    """Name it binds where it stands."""
    target: str
    """Absolute dotted path the name is bound to, or the relative path as written when it
    climbs out of the tree."""
    loads: str
    """Absolute dotted path it asks the import system for, parents included."""
    module: str
    """The module the statement names: the one it imports from, or the one it imports."""
    line: int
    """Line of the statement."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Table:
    """The namespace of one module, as the proof follows it."""

    names: dict[str, tuple[Origin, ...]]
    """Every module-level name with what it may be bound to once the module has run: the
    last binding that stands directly in the body, then any under a branch below it. A path
    of the module itself is a definition; any other is an import still to be followed."""
    starred: bool
    """Whether a star import may rebind any name."""
    modules: frozenset[str]
    """Names bound by ``import a`` or ``import a.b as c``, which are modules in any tree."""
    imports: tuple[Imported, ...]
    """Imports that stand directly in the module body, in source order."""
    plain: frozenset[str]
    """Dotted modules loaded by ``import a.b`` without an alias, wherever it stands."""
    futures: str
    """Compiler features turned on, or a word for none."""
    coding: str
    """Declared source encoding, or a word for none."""
    documented: bool
    """Whether the module has a docstring."""
