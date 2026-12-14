"""Follow the module-level names of one revision to where they are defined."""

import ast
import builtins
import symtable
from hashlib import sha256
from pathlib import PurePosixPath

from archcheck import Index, Module
from moveproof.constants import (
    BUILTIN,
    FUTURE,
    MODULE_FILES,
    MODULE_NAMES,
    NAMESPACE_BUILTINS,
    UNRESOLVED,
)


class Origins:
    """Resolve names through imports and re-exports, and admit what cannot be resolved."""

    def __init__(self, modules: list[Module]) -> None:
        """Index every module of one revision.

        Args:
            modules: All parsed sources.
        """
        self.index = Index(modules)
        self.modules = {module.name: module for module in modules}
        self._tables: dict[str, symtable.SymbolTable] = {}
        self._origins: dict[tuple[str, str], str] = {}
        self._plain: dict[str, frozenset[str]] = {}
        self._futures: dict[str, str] = {}

    def bound(self, module: str) -> dict[str, str]:
        """List the names a module binds through imports, definitions and assignments.

        Args:
            module: Dotted module name.

        Returns:
            Its bindings, or nothing for a module this revision does not have.
        """
        return self.index.bindings.get(module, {})

    def of(self, module: str, name: str) -> str:
        """Resolve a name read in a module.

        Args:
            module: Dotted name of the reading module.
            name: The name read.

        Returns:
            The dotted path of its definition, the module's own identity for names such as
            ``__file__``, or a placeholder for a builtin or a name that cannot be followed.
        """
        if (module, name) not in self._origins:
            self._origins[module, name] = self._resolve(module, name)
        return self._origins[module, name]

    def _resolve(self, module: str, name: str) -> str:
        """Resolve a name without the cache.

        Args:
            module: Dotted name of the reading module.
            name: The name read.

        Returns:
            The origin ``of`` remembers.
        """
        target = self.bound(module).get(name)
        if target is not None:
            return self.index.resolve(target or f"{module}.{name}")
        if name in MODULE_NAMES:
            return self._identity(module, name)
        if self._assigns(module, name):
            return f"{module}.{name}"
        if "*" in self.bound(module) or not hasattr(builtins, name):
            return UNRESOLVED
        return f"{name} in {module}" if name in NAMESPACE_BUILTINS else BUILTIN

    def _identity(self, module: str, name: str) -> str:
        """Describe what a module-identity name evaluates to.

        Args:
            module: Dotted module name.
            name: One of the names every module binds.

        Returns:
            The file's path, the module's or its package's name, or a digest of the docstring.
        """
        source = self.modules[module]
        if name in MODULE_FILES:
            return str(source.path)
        if name == "__name__":
            return module
        if name == "__package__":
            stem = PurePosixPath(source.path).stem
            return module if stem == "__init__" else module.rpartition(".")[0]
        text = ast.get_docstring(source.tree, clean=False) or ""
        return f"docstring {sha256(text.encode()).hexdigest()[:12]}"

    def _assigns(self, module: str, name: str) -> bool:
        """Ask the compiler whether a module binds a name the index does not record.

        Args:
            module: Dotted module name.
            name: A name read in it.

        Returns:
            True for a type alias, a loop or walrus target and any other module-level store.
        """
        if module not in self._tables:
            source = self.modules[module]
            self._tables[module] = symtable.symtable(source.source, str(source.path), "exec")
        try:
            symbol = self._tables[module].lookup(name)
        except KeyError:
            return False
        return symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace()

    def plain_imports(self, module: str) -> frozenset[str]:
        """List the modules imported as ``import a.b``, which loads ``a.b`` for readers of ``a``.

        Args:
            module: Dotted module name.

        Returns:
            Dotted names of its plain imports without an alias, wherever they stand.
        """
        if module not in self._plain:
            tree = self.modules[module].tree if module in self.modules else ast.Module()
            self._plain[module] = frozenset(
                alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.Import)
                for alias in node.names
                if not alias.asname
            )
        return self._plain[module]

    def futures(self, module: str) -> str:
        """Name the compiler features a module turns on.

        Args:
            module: Dotted module name.

        Returns:
            Its ``__future__`` imports in order, or a word for none.
        """
        if module not in self._futures:
            features = sorted(
                alias.name
                for node in self.modules[module].tree.body
                if isinstance(node, ast.ImportFrom) and node.module == FUTURE
                for alias in node.names
            )
            self._futures[module] = ", ".join(features) or "nothing"
        return self._futures[module]
