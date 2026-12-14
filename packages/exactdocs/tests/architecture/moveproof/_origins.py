"""Follow the module-level names of one revision to where they are defined."""

import ast
import builtins
from hashlib import sha256
from pathlib import PurePosixPath

from archcheck import Module, parse
from moveproof._statements import package_of, tabulate
from moveproof.constants import (
    BUILTIN,
    DEFINED,
    MODULE_FILES,
    MODULE_NAMES,
    NAMESPACE_BUILTINS,
    SEVERAL,
    STAR,
    UNRESOLVED,
)
from moveproof.models import Table


class Origins:
    """Resolve names through imports and re-exports, and admit what cannot be resolved.

    A name a module defines or assigns is its own origin, whatever its value is: an alias
    ``Limit = Annotated[int, ...]`` leads to ``module.Limit`` and never to ``Annotated``.
    """

    def __init__(self, modules: list[Module]) -> None:
        """Remember every module of one revision.

        Args:
            modules: All parsed sources.

        Raises:
            ValueError: Two files claim one import path, such as ``a.py`` and ``a/__init__.py``.
        """
        self.modules = {module.name: module for module in modules}
        if twice := sorted(str(m.path) for m in modules if self.modules[m.name] is not m):
            message = f"{', '.join(twice)} share an import path with another file"
            raise ValueError(message)
        self._known = self.modules.keys() | {
            name.rsplit(".", cut)[0]
            for name in self.modules
            for cut in range(1, name.count(".") + 1)
        }
        self._tables: dict[str, Table] = {}
        self._origins: dict[tuple[str, str], str] = {}
        self._loads: dict[str, frozenset[str]] = {}

    def table(self, module: str) -> Table:
        """Give the table of a module.

        Args:
            module: Dotted module name.

        Returns:
            Its table, or an empty one for a module this revision does not have.
        """
        if module not in self._tables:
            source = self.modules.get(module) or parse(PurePosixPath(f"{module}.py"), "")
            self._tables[module] = tabulate(source)
        return self._tables[module]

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
            self._origins[module, name] = UNRESOLVED  # an import cycle leads nowhere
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
        names = self.table(module).names
        if name in MODULE_NAMES and name not in names:
            return self._identity(module, name)
        if STAR in names:  # it may rebind any name, whatever else binds it
            return UNRESOLVED
        if targets := names.get(name):
            own = f"{module}.{name}"
            found = {own if target == DEFINED else self.resolve(target) for target in targets}
            return UNRESOLVED if UNRESOLVED in found else SEVERAL.join(sorted(found))
        if not hasattr(builtins, name):
            return UNRESOLVED
        return f"{name} in {module}" if name in NAMESPACE_BUILTINS else BUILTIN

    def resolve(self, dotted: str) -> str:
        """Follow a dotted path through the modules of the tree.

        Args:
            dotted: An absolute path, such as an import target or an origin with attributes.

        Returns:
            Where it leads: a module or a package, a definition with any attributes left
            over, the path itself outside the tree, or the placeholder for a name its module
            does not have.
        """
        parts = dotted.split(".")
        if not all(part.isidentifier() for part in parts):
            return dotted
        ends = range(len(parts), 0, -1)
        start = next((end for end in ends if ".".join(parts[:end]) in self._known), 0)
        place = ".".join(parts[:start])
        for position in range(start, len(parts) if start else 0):
            name = parts[position]
            if name in self.table(place).names:
                origin = self.of(place, name)
                if origin not in self._known:
                    rest = parts[position + 1 :]
                    return origin if origin == UNRESOLVED else ".".join([origin, *rest])
                place = origin
            elif f"{place}.{name}" in self._known:
                place = f"{place}.{name}"
            else:
                return UNRESOLVED
        return place or dotted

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
            return package_of(source)
        text = ast.get_docstring(source.tree, clean=False) or ""
        return f"docstring {sha256(text.encode()).hexdigest()[:12]}"

    def loads(self, module: str) -> frozenset[str]:
        """List the modules of the tree that importing one module loads.

        Args:
            module: Dotted module name.

        Returns:
            The module, its parent packages and everything their bodies import, in turn.
        """
        if module not in self._loads:
            seen: set[str] = set()
            pending = [module]
            while pending:
                parts = pending.pop().split(".")
                for end in range(1, len(parts) + 1):
                    name = ".".join(parts[:end])
                    if name in self.modules and name not in seen:
                        seen.add(name)
                        pending += [item.loads for item in self.table(name).imports]
            self._loads[module] = frozenset(seen)
        return self._loads[module]
