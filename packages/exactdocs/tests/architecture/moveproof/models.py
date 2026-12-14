"""What the move proof compares and what it reports."""

import ast
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Statement:
    """One top-level statement of a module, with its attribute docstring."""

    name: str
    """The single name it binds, or an empty string."""
    binds: tuple[str, ...]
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
    later_imports: tuple[str, ...]
    """Syntax of the top-level imports that run after it."""

    @property
    def where(self) -> str:
        """Location printed in the verdict, as ``path:line``."""
        return f"{self.path}:{self.nodes[0].lineno}"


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
    """Everything that refutes a pure move."""

    @property
    def mechanical(self) -> bool:
        """Whether the change only moved statements."""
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
