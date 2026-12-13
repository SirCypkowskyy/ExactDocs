"""What the move proof compares and what it reports."""

import ast
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Statement:
    """One top-level statement of a changed module, with its attribute docstring."""

    name: str
    """The single name it binds, or an empty string."""
    path: str
    """Repository path of its module."""
    module: str
    """Dotted import name of its module."""
    nodes: tuple[ast.stmt, ...]
    """The statement, then the docstring that follows an assignment."""
    tree: str
    """Every syntax field of the nodes except source positions."""
    text: str
    """Its source lines, decorators included, for a diff a reviewer can read."""

    @property
    def where(self) -> str:
        """Location printed in the verdict, as ``path:line``."""
        return f"{self.path}:{self.nodes[0].lineno}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Finding:
    """One statement the proof paired, or failed to pair."""

    kind: str
    """One of the kinds in constants."""
    name: str
    """Bound name, or a placeholder for an unnamed statement."""
    base: str = ""
    """Where it was, as ``path:line``; empty when it is new."""
    head: str = ""
    """Where it is, as ``path:line``; empty when it is gone."""
    detail: str = ""
    """A unified diff, the changed bindings, or the statement's first line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """The result of comparing two revisions."""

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
