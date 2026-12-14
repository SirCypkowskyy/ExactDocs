"""Follow the module-level names of one revision to where they are defined."""

import ast
import builtins
from collections import defaultdict
from dataclasses import replace
from hashlib import sha256
from pathlib import PurePosixPath

from archcheck import Module, parse
from archcheck._sources import by_name
from moveproof._statements import tabulate
from moveproof.constants import MODULE_FILES, MODULE_NAMES
from moveproof.models import Lead, Origin, Table


class Origins:
    """Resolve names through imports and re-exports, and admit what cannot be resolved.

    A name a module defines or assigns is its own origin, whatever its value is: an alias
    ``Limit = Annotated[int, ...]`` leads to ``module.Limit`` and never to ``Annotated``.
    """

    def __init__(self, modules: list[Module]) -> None:
        """Remember every module of one revision.

        Args:
            modules: All parsed sources.
        """
        self.modules = by_name(modules)
        self._known = self.modules.keys() | {
            name.rsplit(".", cut)[0]
            for name in self.modules
            for cut in range(1, name.count(".") + 1)
        }
        self._tables: dict[str, Table] = {}
        self._origins: dict[tuple[str, str], Origin] = {}
        self._loads: dict[str, frozenset[str]] = {}
        self._direct: dict[str, frozenset[str]] = {}
        self._importers: defaultdict[str, set[str]] = defaultdict(set)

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

    def is_module(self, dotted: str) -> bool:
        """Tell a module of the tree from anything else a path may name.

        Args:
            dotted: An absolute dotted path.

        Returns:
            True for a module or a package of the tree, with or without an ``__init__.py``.
        """
        return dotted in self._known

    def of(self, module: str, name: str) -> Origin:
        """Resolve a name read in a module.

        Args:
            module: Dotted name of the reading module.
            name: The name read.

        Returns:
            Where the name leads once the module has run.
        """
        if (module, name) not in self._origins:
            self._origins[module, name] = Origin()  # an import cycle leads nowhere
            self._origins[module, name] = self._resolve(module, name)
        return self._origins[module, name]

    def _resolve(self, module: str, name: str) -> Origin:
        """Resolve a name without the cache.

        Args:
            module: Dotted name of the reading module.
            name: The name read.

        Returns:
            The origin ``of`` remembers.
        """
        table = self.table(module)
        if name in MODULE_NAMES and name not in table.names:
            return self._identity(module, name)
        if table.starred:  # it may rebind any name, whatever else binds it
            return Origin()
        if bound := table.names.get(name):
            own = f"{module}.{name}"
            found = tuple(dict.fromkeys(b if b.path == own else self._imported(b) for b in bound))
            if not all(origin.followed for origin in found):
                return Origin()
            return found[0] if len(found) == 1 else Origin(kind=Lead.SEVERAL, alternatives=found)
        if not hasattr(builtins, name):
            return Origin()
        return Origin(kind=Lead.BUILTIN, path=f"builtins.{name}")

    def _imported(self, binding: Origin) -> Origin:
        """Follow the target of an import.

        Args:
            binding: A binding of a module's table that is not a definition of the module.

        Returns:
            Where the target leads, marked when the import is there for a type checker alone.
        """
        found = self.resolve(binding.path) if binding.followed else binding
        typing = binding.kind is Lead.TYPING and found.kind is Lead.PATH
        return replace(found, kind=Lead.TYPING) if typing else found

    def resolve(self, dotted: str) -> Origin:
        """Follow an absolute dotted path through the modules of the tree.

        Args:
            dotted: An import target, or the path of an origin with attributes read from it.

        Returns:
            Where it leads: a module or a package, a definition with any attributes left
            over, the path itself outside the tree, or nowhere for a name its module does
            not have and for a relative import that climbs out of the tree.
        """
        parts = dotted.split(".")
        if not all(part.isidentifier() for part in parts):
            return Origin()
        ends = range(len(parts), 0, -1)
        start = next((end for end in ends if ".".join(parts[:end]) in self._known), 0)
        place = ".".join(parts[:start])
        for position in range(start, len(parts) if start else 0):
            name = parts[position]
            if name in self.table(place).names:
                origin = self.of(place, name)
                if origin.kind is not Lead.PATH or origin.path not in self._known:
                    return self.attribute(origin, ".".join(parts[position + 1 :]))
                place = origin.path
            elif f"{place}.{name}" in self._known:
                place = f"{place}.{name}"
            else:
                return Origin()
        return Origin(kind=Lead.PATH, path=place or dotted)

    def attribute(self, origin: Origin, rest: str) -> Origin:
        """Follow attributes read from an origin.

        Args:
            origin: Where a name leads.
            rest: Attributes read from it, dotted, or an empty string.

        Returns:
            Where they lead: through the module for a module of the tree, the longer path
            for a definition or a builtin, and the origin itself for a value or for nowhere.
        """
        if not rest:
            return origin
        if origin.alternatives:
            found = tuple(self.attribute(one, rest) for one in origin.alternatives)
            return replace(origin, alternatives=found)
        if origin.kind is Lead.PATH and origin.path in self._known:
            return self.resolve(f"{origin.path}.{rest}")
        if origin.kind in {Lead.PATH, Lead.TYPING, Lead.BUILTIN}:
            return replace(origin, path=f"{origin.path}.{rest}")
        return origin

    def _identity(self, module: str, name: str) -> Origin:
        """Describe what a module-identity name evaluates to.

        Args:
            module: Dotted module name.
            name: One of the names every module binds.

        Returns:
            The file's path, the module's or its package's name, or a digest of the docstring.
        """
        source = self.modules[module]
        text = ast.get_docstring(source.tree, clean=False) or ""
        values = {
            "__name__": module,
            "__package__": source.package,
            "__doc__": f"docstring {sha256(text.encode()).hexdigest()[:12]}",
        }
        path = str(source.path) if name in MODULE_FILES else values[name]
        return Origin(kind=Lead.VALUE, path=path)

    def _edges(self) -> dict[str, frozenset[str]]:
        """Read every body import of the tree once.

        Returns:
            Each module with the modules its own imports name, parent packages included.
        """
        if not self._direct:
            for name in self.modules:
                paths = [item.loads.split(".") for item in self.table(name).imports]
                named = {
                    ".".join(parts[:end]) for parts in paths for end in range(1, len(parts) + 1)
                }
                self._direct[name] = frozenset(named & self.modules.keys())
        return self._direct

    def loads(self, module: str) -> frozenset[str]:
        """List the modules of the tree that importing one module loads.

        Args:
            module: Dotted module name, or a longer path an import asks for.

        Returns:
            The module, its parent packages and everything their bodies import, in turn.
        """
        if module not in self._loads:
            parts = module.split(".")
            pending = [".".join(parts[:end]) for end in range(1, len(parts) + 1)]
            seen: set[str] = set()
            while pending:
                name = pending.pop()
                if name in self.modules and name not in seen:
                    seen.add(name)
                    pending += self._edges()[name]
            self._loads[module] = frozenset(seen)
        return self._loads[module]

    def importers(self, module: str) -> frozenset[str]:
        """List the modules whose bodies load a module.

        Args:
            module: Dotted module name.

        Returns:
            Every other module with a body import that loads it, directly or in turn.
        """
        if not self._importers:
            for name, named in self._edges().items():
                for target in named:
                    self._importers[target].add(name)
        pending, seen = [module], set()
        while pending:
            for name in self._importers.get(pending.pop(), ()):
                if name not in seen:
                    seen.add(name)
                    pending.append(name)
        return frozenset(seen - {module})
