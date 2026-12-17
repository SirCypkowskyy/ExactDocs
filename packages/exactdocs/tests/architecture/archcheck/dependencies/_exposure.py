"""Find public functions with one importer and names offered from a second module.

Both rules need every module at once, because an importer can sit anywhere in the workspace.
A reference counts wherever it resolves: through an alias, a module attribute or a package
facade. An import statement alone is no use, so a facade that only re-exports is no importer.

Limits:

- ``single-importer`` covers module-level functions and public aliases of them: a plain
  alias, a ``partial`` of a local function and a lambda. Any other call that takes a local
  function (``ROUTES = register(_handler)``) binds something else, and an instance of a
  callable class is not followed. A class keeps a file of its own under ``extra-class`` and
  cannot move into its importer.
- A second module that only binds the function (``_KEEP = tag_sources``) is a second importer.
  Uses are counted, calls are not told apart from other reads.
- Tests, evals and deploy scripts are not production importers. A name they need by contract
  is listed in ``EXTERNAL_CONTRACTS`` or in the stored step type lists.
- A name reached through ``getattr``, a string or a decorator registry has no importer here.
- A finding sits on the definition. Removing one of two callers reports the function in a
  file the change did not touch, because that file is where the ledger row lives.
"""

import ast
from collections import defaultdict
from collections.abc import Iterator

from archcheck.constants import (
    BOUNDARY_LAYERS,
    EXTERNAL_CONTRACTS,
    LAYERS,
    MAX_LINES,
    STORED_TYPE_LISTS,
    STORED_TYPES,
)
from archcheck.rules import Rule
from archcheck.source import (
    Index,
    Layout,
    Module,
    Violation,
    assignments,
    imports,
    is_private,
    name_of,
    statements,
)


def exposure(modules: list[Module], index: Index) -> Iterator[Violation]:
    """Count importers per definition and collect the names each module passes on.

    Args:
        modules: Every production module.
        index: Workspace bindings.

    Yields:
        ``single-importer`` and ``duplicate-export`` findings.
    """
    contracts = _contracts()
    importers: dict[str, set[str]] = defaultdict(set)
    readers: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for module in modules:
        used = [target for _, target in index.uses(module, module.tree)]
        for target in used:
            origin = _member(index, index.resolve(target))
            if origin and index.owner(origin) != module.name:
                importers[origin].add(module.name)
        named = [
            target
            for node in ast.walk(module.tree)
            if isinstance(node, ast.ImportFrom)
            for _, target, _ in imports(module, node)
        ]
        for target in (*used, *named):
            via, _, name = _member(index, target).rpartition(".")
            if via:
                readers[via][name].add(module.name)
    for module in modules:
        for name, node in _functions(module):
            users = importers.get(f"{module.name}.{name}", set())
            if len(users) == 1 and f"{module.name}.{name}" not in contracts:
                user = index.files[next(iter(users))]
                if not _kept_public(module, user, readers, name):
                    yield from _single_importer(module, name, node, user)
        yield from _second_paths(module, index, readers[module.name], contracts)


def _contracts() -> frozenset[str]:
    """Read the paths that callers outside the source name, once per report.

    Returns:
        The console script and every stored step type.

    Raises:
        ValueError: No list of stored types was found, so the exemption would be empty.
    """
    lists = [file for pattern in STORED_TYPE_LISTS for file in sorted(STORED_TYPES.glob(pattern))]
    if not lists:
        message = f"no {' or '.join(STORED_TYPE_LISTS)} in {STORED_TYPES}"
        raise ValueError(message)
    stored = {path for file in lists for path in file.read_text(encoding="utf-8").split()}
    return EXTERNAL_CONTRACTS | stored


def _member(index: Index, path: str) -> str:
    """Cut a reference down to the module-level name it reads.

    Args:
        index: Workspace bindings.
        path: Qualified reference, possibly to an attribute of a member.

    Returns:
        ``module.name`` for a member of a first-party module, otherwise an empty string.
    """
    owner = index.owner(path)
    name = path.removeprefix(owner).lstrip(".").partition(".")[0]
    return f"{owner}.{name}" if owner and name else ""


def _functions(module: Module) -> Iterator[tuple[str, ast.stmt]]:
    """List the public functions of a module, including public aliases of private ones.

    Args:
        module: Defining module. A package initializer counts like any other.

    Yields:
        Public name and the statement that binds it.
    """
    body = list(statements(module.tree))
    local = {n.name for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not is_private(node.name):
            yield node.name, node
        for name, value in assignments(node):
            bound = isinstance(value, ast.Call) and name_of(value.func) == "partial"
            parts = value.args if isinstance(value, ast.Call) and bound else [value]
            wraps = any(isinstance(part, ast.Name) and part.id in local for part in parts)
            if (wraps or isinstance(value, ast.Lambda)) and not is_private(name):
                yield name, node


def _kept_public(
    module: Module, user: Module, readers: dict[str, dict[str, set[str]]], name: str
) -> bool:
    """Tell whether a function in a private module has to stay public for its only importer.

    Args:
        module: Defining module.
        user: The only importer.
        readers: Modules that read each name from each module.
        name: Public name of the function.

    Returns:
        Whether the package that holds the outermost private part of the path either
        contains the importer or hands it the name from its ``__init__``. ``private-symbol``
        forbids a private name across modules, and a package is used through its interface.
        A domain layer split into a package, such as ``models/``, is still that layer: its
        ``__init__`` stands in for ``models.py`` and hides no importer (#932).
    """
    parts = module.name.split(".")
    hidden = [position for position, part in enumerate(parts) if is_private(part)]
    if not hidden:
        return False
    holder = ".".join(parts[: hidden[0]])
    if user.name == holder or user.name.startswith(holder + "."):
        return True
    layer = Layout.parse(holder).layer
    split = layer in LAYERS and holder.endswith(f".{layer}")
    return not split and user.name in readers[holder].get(name, ())


def _single_importer(
    module: Module, name: str, node: ast.stmt, user: Module
) -> Iterator[Violation]:
    """Report a public function that exactly one module of its own domain uses.

    Args:
        module: Defining module.
        name: Public name of the function.
        node: Statement that binds it.
        user: The only importer.

    Yields:
        A finding, unless the importer sits in another domain and needs the public name.
    """
    if user.domain != module.domain:
        return
    size = (node.end_lineno or node.lineno) - node.lineno + 1
    fits = (user.layer, user.side) == (module.layer, module.side) and user.lines + size <= MAX_LINES
    advice = " Move it next to its only importer, or make it private there." if fits else ""
    yield module.violation(
        node.lineno,
        rule=Rule.SINGLE_IMPORTER,
        symbol=name,
        message=f"Only {user.name} imports `{name}`.{advice}",
    )


def _boundary(module: Module, home: str, readers: list[Module]) -> bool:
    """Let a boundary layer hand on a lower layer's name to readers kept away from that layer.

    Args:
        module: Module that passes the name on.
        home: Module that defines it.
        readers: Modules that read the name here.

    Returns:
        Whether a ``dtos`` or ``ports`` module passes on a name of an inner layer of its own
        domain, and only driving adapters and other domains read it here.
    """
    origin = Layout.parse(home)
    if module.layer not in BOUNDARY_LAYERS or origin.layer not in LAYERS:
        return False
    inner = LAYERS.index(origin.layer) < LAYERS.index(module.layer)
    return (
        inner
        and origin.domain == module.domain
        and all(
            reader.domain != module.domain or (reader.layer, reader.side) == ("adapters", "driving")
            for reader in readers
        )
    )


def _second_paths(
    module: Module, index: Index, readers: dict[str, set[str]], contracts: frozenset[str]
) -> Iterator[Violation]:
    """Report a name this module exports or lends although another module defines it.

    Args:
        module: Possible second home.
        index: Workspace bindings.
        readers: Modules that read each name from this one.
        contracts: Paths that must stay importable.

    Yields:
        One finding per name, at the statement that binds it here. A constant bound under a
        new name in a constants module is a constant of its own.
    """
    body = list(statements(module.tree))
    assigned = {name for node in body for name, _ in assignments(node)}
    imported = {local: node.lineno for node in body for local, _, _ in imports(module, node)}
    for name in sorted(readers.keys() | set(module.exports or ())):
        if is_private(name) or (module.is_constants and name in assigned):
            continue
        home = index.owner(index.resolve(f"{module.name}.{name}"))
        facade = home.startswith(module.name + ".")
        if not home or home == module.name or facade or f"{module.name}.{name}" in contracts:
            continue
        users = [index.files[reader] for reader in readers.get(name, ())]
        if not _boundary(module, home, users):
            yield module.violation(
                imported.get(name, 1),
                rule=Rule.DUPLICATE_EXPORT,
                symbol=name,
                message=f"`{name}` is defined in {home}. This module passes it on.",
            )
