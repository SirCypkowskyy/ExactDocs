"""Find public functions with one importer and names offered from a second module.

Both rules need every module at once, because an importer can sit anywhere in the workspace.
A reference counts wherever it resolves: through an alias, a module attribute or a package
facade. An import statement alone is no use, so a facade that only re-exports is no importer.

Limits:

- ``single-importer`` covers module-level functions. A class keeps a file of its own under
  ``extra-class`` and cannot move into its importer.
- Tests, evals and deploy scripts are not production importers. A name they need by contract
  is listed in ``EXTERNAL_CONTRACTS``.
- A name reached through ``getattr``, a string or a decorator registry has no importer here.
- A constants module that binds another constant under a new name defines a constant of its
  own, so ``duplicate-export`` skips constants modules.
"""

import ast
from collections import defaultdict
from collections.abc import Iterator

from archcheck._index import Index
from archcheck._statements import assignments, imports, statements
from archcheck._syntax import is_private
from archcheck.constants import EXTERNAL_CONTRACTS
from archcheck.diagnostic import Violation
from archcheck.module import Module


def exposure(modules: list[Module], index: Index) -> Iterator[Violation]:
    """Count importers per definition and collect the names each module passes on.

    Args:
        modules: Every production module.
        index: Workspace bindings.

    Yields:
        ``single-importer`` and ``duplicate-export`` findings.
    """
    importers: dict[str, set[str]] = defaultdict(set)
    borrowed: dict[str, set[str]] = defaultdict(set)
    for module in modules:
        used = [target for _, target in index.uses(module, module.tree)]
        for target in used:
            home, name = _member(index, index.resolve(target))
            if home and home != module.name:
                importers[f"{home}.{name}"].add(module.name)
        named = [
            target
            for node in ast.walk(module.tree)
            if isinstance(node, ast.ImportFrom)
            for _, target, _ in imports(module, node)
        ]
        for target in (*used, *named):
            via, name = _member(index, target)
            if via:
                borrowed[via].add(name)
    for module in modules:
        yield from _single_importers(module, index, importers)
        yield from _second_paths(module, index, borrowed[module.name])


def _member(index: Index, path: str) -> tuple[str, str]:
    """Split a reference into its module and the module-level name it reads.

    Args:
        index: Workspace bindings.
        path: Qualified reference, possibly to an attribute of a member.

    Returns:
        The most specific first-party module and its member, or empty strings.
    """
    owner = index.owner(path)
    return owner, path.removeprefix(owner).lstrip(".").partition(".")[0] if owner else ""


def _single_importers(
    module: Module, index: Index, importers: dict[str, set[str]]
) -> Iterator[Violation]:
    """Report a public function that exactly one module of its own domain uses.

    Args:
        module: Defining module.
        index: Workspace bindings.
        importers: Using modules by qualified definition.

    Yields:
        One finding per definition. An importer in another domain needs the public name.
    """
    if module.is_constants or module.path.stem == "__init__":
        return
    for node in statements(module.tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or is_private(node.name):
            continue
        qualified = f"{module.name}.{node.name}"
        users = importers.get(qualified, set())
        if len(users) != 1 or qualified in EXTERNAL_CONTRACTS:
            continue
        (user,) = users
        if index.files[user].domain == module.domain:
            yield module.violation(
                node.lineno,
                rule="single-importer",
                symbol=node.name,
                message=f"Only {user} imports `{node.name}`. It can be private there.",
            )


def _second_paths(module: Module, index: Index, borrowed: set[str]) -> Iterator[Violation]:
    """Report a name this module exports or lends although another module defines it.

    Args:
        module: Possible second home.
        index: Workspace bindings.
        borrowed: Names other modules read from this one.

    Yields:
        One finding per name, at the statement that binds it here.
    """
    if module.is_constants:
        return
    lines = {
        name: node.lineno
        for node in statements(module.tree)
        for name in (
            *(local for local, _, _ in imports(module, node)),
            *(local for local, _ in assignments(node)),
        )
    }
    for name in sorted(borrowed | set(module.exports or ())):
        if is_private(name):
            continue
        home = index.owner(index.resolve(f"{module.name}.{name}"))
        facade = module.path.stem == "__init__" and home.startswith(module.name + ".")
        contract = f"{module.name}.{name}" in EXTERNAL_CONTRACTS
        if home and home != module.name and not facade and not contract:
            yield module.violation(
                lines.get(name, 1),
                rule="duplicate-export",
                symbol=name,
                message=f"`{name}` comes from {home}. Import it from there.",
            )
