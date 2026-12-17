"""The source and syntax of one Python module."""

import ast
from dataclasses import dataclass
from pathlib import PurePosixPath

from archcheck.constants import KERNEL_VALUE_LAYERS
from archcheck.source._diagnostic import Violation
from archcheck.source._layout import Layout


@dataclass(frozen=True, slots=True, kw_only=True)
class Module:
    """A parsed source file."""

    path: PurePosixPath
    """Path printed in violations."""
    source: str
    """The file's text."""
    tree: ast.Module
    """The parsed file."""

    @property
    def name(self) -> str:
        """Dotted import name below src, with __init__.py naming its package."""
        parts = list(self.path.with_suffix("").parts)
        if "src" in parts:
            parts = parts[parts.index("src") + 1 :]
        if parts[-1] == "__init__":
            parts.pop()
        return ".".join(parts)

    @property
    def package(self) -> str:
        """Package its relative imports start from: itself for ``__init__.py``, else its parent."""
        return self.name if self.path.stem == "__init__" else self.name.rpartition(".")[0]

    @property
    def layout(self) -> Layout:
        """Shared interpretation of this module's import path."""
        return Layout.parse(self.name)

    @property
    def domain(self) -> str:
        """Owning domain."""
        return self.layout.domain

    @property
    def layer(self) -> str:
        """Domain layer."""
        return self.layout.layer

    @property
    def declaration_layer(self) -> str:
        """Declaration conventions for configuration and shared value modules."""
        if self.domain == "bootstrap" and self.layer == "settings":
            return "dtos"
        if self.domain == "exactdocs_kernel" and self.layer in KERNEL_VALUE_LAYERS:
            return "models"
        return self.layer

    @property
    def side(self) -> str:
        """Port or adapter direction."""
        return self.layout.side

    @property
    def lines(self) -> int:
        """Count LF separators and a nonempty unterminated tail."""
        return self.source.count("\n") + int(bool(self.source) and not self.source.endswith("\n"))

    @property
    def is_constants(self) -> bool:
        """Constants module or a member of its package."""
        return "constants" in self.name.split(".")

    @property
    def is_kinds(self) -> bool:
        """A domain's ``kinds`` module or package: closed value sets and ``Final`` sets of them."""
        return self.layer == "kinds"

    @property
    def exports(self) -> tuple[str, ...] | None:
        """Names explicitly listed in a literal package interface."""
        for node in self.tree.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if not any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                    continue
                if isinstance(node.value, (ast.List, ast.Tuple)):
                    return tuple(
                        item.value
                        for item in node.value.elts
                        if isinstance(item, ast.Constant) and isinstance(item.value, str)
                    )
        return None

    def violation(self, line: int, *, rule: str, message: str, symbol: str = "") -> Violation:
        """Attach this module's repository path to a diagnostic.

        Args:
            line: The offending line.
            rule: The rule name.
            message: Guidance for the author.
            symbol: Binding for debt comparisons.

        Returns:
            A diagnostic at this location.
        """
        return Violation(path=str(self.path), line=line, rule=rule, message=message, symbol=symbol)
