"""What the move proof compares and what it reports."""

import ast
from dataclasses import dataclass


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
    package: str
    """Package relative imports inside it start from."""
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
    """Absolute dotted path the name is bound to, or a placeholder when it leaves the tree."""
    loads: str
    """Absolute dotted path it asks the import system for, parents included."""
    line: int
    """Line of the statement."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Table:
    """The namespace of one module, as the proof follows it."""

    names: dict[str, frozenset[str]]
    """Every module-level name with what binds it: import targets, or an empty string for a
    definition in the module."""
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


@dataclass(frozen=True, slots=True, kw_only=True)
class Finding:
    """One statement, name or export list the proof paired or could not pair."""

    kind: str
    """One of the kinds in constants."""
    name: str
    """Bound name, ``module.name`` for a module's namespace, or a placeholder."""
    base: str = ""
    """Where it was, as ``path:line`` or a path; empty when it is new."""
    head: str = ""
    """Where it is, as ``path:line`` or a path; empty when it is gone."""
    detail: str = ""
    """A unified diff, one ``name: origin -> origin`` line per binding, or the first line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """The result of comparing two source trees."""

    compared: int
    """Statements of changed modules found unchanged on both sides, moved ones included."""
    moved: tuple[Finding, ...]
    """Unchanged statements that now live in another module."""
    discrepancies: tuple[Finding, ...]
    """Everything the proof found that a move would not do, or could not follow."""

    @property
    def passed(self) -> bool:
        """Whether the proof found nothing; it does not show that nothing is there."""
        return not self.discrepancies


@dataclass(frozen=True, slots=True, kw_only=True)
class Report:
    """A verdict for two commits, as written to the report file."""

    base: str
    """Commit the change started from."""
    head: str
    """Commit that was proved."""
    verdict: Verdict
    """What the comparison of the covered sources found."""
    unchecked: tuple[str, ...]
    """Changed files outside the covered sources, which the verdict says nothing about."""
