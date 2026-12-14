"""Build the one table the proof keeps for each module."""

import ast
import re
from collections import defaultdict
from pathlib import PurePosixPath

from archcheck import Module
from moveproof._scan import imports, scan
from moveproof.constants import COOKIE, DEFINED, FUTURE, STAR, UNRESOLVED
from moveproof.models import Imported, Table


def package_of(module: Module) -> str:
    """Name the package a module's relative imports start from.

    Args:
        module: A parsed module.

    Returns:
        The module itself for a package, its parent otherwise.
    """
    own = PurePosixPath(module.path).stem == "__init__"
    return module.name if own else module.name.rpartition(".")[0]


def tabulate(module: Module) -> Table:
    """List what a module binds and imports, from the symbol table of each statement.

    A name counts as bound however it is bound: by an import, a definition, an assignment,
    a loop or walrus target, or a ``global`` write inside a function.

    Args:
        module: A parsed module.

    Returns:
        Its table.
    """
    names: defaultdict[str, set[str]] = defaultdict(set)
    body: list[Imported] = []
    plain: set[str] = set()
    for node in module.tree.body:
        found = list(imports(node, package_of(module)))
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            body += found
        plain |= {item.loads for item in found if item.loads != item.target}
        symbols = scan(node)
        for name in symbols.defined | symbols.written:
            names[name].add(DEFINED)
        for name in symbols.imported:
            names[name] |= {item.target for item in found if item.local == name} or {UNRESOLVED}
        names[STAR] |= {item.target for item in found if item.local == STAR}
    cookie = re.search(COOKIE, "\n".join(module.source.splitlines()[:2]), re.MULTILINE)
    return Table(
        names={name: frozenset(targets) for name, targets in names.items() if targets},
        imports=tuple(body),
        plain=frozenset(plain),
        futures=", ".join(sorted(i.local for i in body if i.loads.startswith(f"{FUTURE}.")))
        or "nothing",
        coding=cookie[1].lower() if cookie else "none",
        documented=ast.get_docstring(module.tree) is not None,
    )
