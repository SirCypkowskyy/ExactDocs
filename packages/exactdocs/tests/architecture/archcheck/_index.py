"""First-party modules, scope-local import bindings and package exports."""

import ast
from collections.abc import Iterator

from archcheck._statements import assignments, dotted, imports, statements
from archcheck._syntax import name_of
from archcheck.module import Module


class Index:
    """Resolve explicit re-exports, prioritizing package attributes over submodules."""

    def __init__(self, modules: list[Module]) -> None:
        """Index module globals once.

        Args:
            modules: All parsed files.
        """
        self.files = {m.name: m for m in modules}
        if len(self.files) != len(modules):
            message = "A module and a package share an import path"
            raise ValueError(message)
        self.bindings = {m.name: self.scope(m, m.tree) for m in modules}

        self.final_strings = {
            f"{m.name}.{node.target.id}": node.value.value
            for m in modules
            if m.is_constants
            for node in statements(m.tree)
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and isinstance(node.annotation, ast.Subscript)
            and name_of(node.annotation) == "Final"
            and name_of(node.annotation.slice) == "str"
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        }

    @staticmethod
    def scope(module: Module, tree: ast.AST) -> dict[str, str]:
        """Collect imports and direct aliases for a single scope.

        Args:
            module: The source of relative imports.
            tree: A module, class or function.

        Returns:
            Local names mapped to their targets. Empty strings denote shadows.
        """
        result: dict[str, str] = {}
        if isinstance(tree, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result.update({a.arg: "" for a in ast.walk(tree.args) if isinstance(a, ast.arg)})
        for node in statements(tree):
            result.update((name, binding) for name, binding, _ in imports(module, node))
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                result[node.name] = ""
            for name, value in assignments(node):
                root, _, suffix = dotted(value).partition(".")
                target = result.get(root)
                result[name] = ".".join(filter(None, (target, suffix))) if target else ""
        return result

    def owner(self, path: str) -> str:
        """Find the most specific known module.

        Args:
            path: Qualified module or attribute.

        Returns:
            The owning module or an empty string for external paths.
        """
        while path and path not in self.files:
            path = path.rpartition(".")[0]
        return path

    def resolve(self, path: str) -> str:
        """Follow re-exports and aliases without looping through a cycle.

        Args:
            path: Qualified member or module.

        Returns:
            Most specific resolved target.
        """
        seen = set()
        while True:
            parts = path.split(".")
            for end in range(1, len(parts)):
                parent = ".".join(parts[:end])
                destination = self.bindings.get(parent, {}).get(parts[end])
                if destination and destination != ".".join(parts[: end + 1]):
                    if destination in seen:
                        return path
                    seen.add(destination)
                    path = ".".join([destination, *parts[end + 1 :]])
                    break
            else:
                break
        return path

    def uses(
        self, module: Module, tree: ast.AST, scope: dict[str, str] | None = None
    ) -> Iterator[tuple[int, str]]:
        """Find references in the scope that owns them.

        Args:
            module: Parsed file.
            tree: Subtree to inspect.
            scope: Inherited bindings.

        Yields:
            Line and qualified binding for each imported reference.
        """
        if scope is None:
            scope = self.bindings[module.name]
        if isinstance(tree, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = {**scope, **self.scope(module, tree)}
        if isinstance(tree, (ast.Name, ast.Attribute)) and (path := dotted(tree)):
            name, _, suffix = path.partition(".")
            if target := scope.get(name):
                yield tree.lineno, ".".join(filter(None, (target, suffix)))
            return
        for child in ast.iter_child_nodes(tree):
            yield from self.uses(module, child, scope)
