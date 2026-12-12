"""Static dependency direction and ownership."""

import ast
import sys
from collections.abc import Iterator

from archcheck._finding import Finding
from archcheck._index import Index
from archcheck._statements import dotted, imports
from archcheck.constants import LAYERS
from archcheck.module import Module


def domain(name: str) -> str:
    """Group a package or module under its domain or workspace root.

    Args:
        name: First-party dotted path.

    Returns:
        The domain or kernel name.
    """
    parts = name.split(".")
    return (
        parts[1]
        if parts[0] == "exactdocs" and len(parts) > 1 and not parts[1].startswith("_")
        else parts[0]
    )


def _layer(name: str) -> str:
    """Identify a domain layer in either layout.

    Args:
        name: Qualified name.

    Returns:
        Layer name or an empty string.
    """
    return [*name.split("."), "", ""][2]


def _forbidden(source: str, target: str) -> str | None:
    """Decide whether an import crosses a layer or adapter boundary.

    Args:
        source: Importing module.
        target: Module or binding being accessed.

    Returns:
        The broken rule, if any.
    """
    root = target.partition(".")[0]
    if root in sys.stdlib_module_names or root == "__future__":
        return None
    if source.startswith("exactdocs_kernel") and root != "exactdocs_kernel":
        return "external-kernel"
    if (
        not source.startswith("exactdocs.")
        or domain(source) in {"bootstrap", "exactdocs"}
        or root == "exactdocs_kernel"
    ):
        return None
    layer = _layer(source)
    if root != "exactdocs":
        if layer in LAYERS and not (layer == "dtos" and root == "pydantic"):
            return "external-core"
        return None
    return _internal(source, target)


def _internal(source: str, target: str) -> str | None:
    """Check internal imports against layer and peer rules.

    Args:
        source: Importing module.
        target: Module being accessed.

    Returns:
        The broken rule, if any.
    """
    layer = _layer(source)
    if domain(source) != domain(target):
        return "domain-import"
    other = _layer(target)
    driven_to_transport = (
        layer == "ports"
        and source.split(".")[3:4] == ["driven"]
        and (other == "dtos" or (other == "ports" and target.split(".")[3:4] == ["driving"]))
    )
    if layer in LAYERS and (
        driven_to_transport
        or other == "adapters"
        or (other in LAYERS and LAYERS.index(other) > LAYERS.index(layer))
    ):
        return "outward-import"
    if layer == "adapters":
        if other in {"module", "use_cases"}:
            return "outward-import"
        if other == "adapters":
            a, b = source.split(".")[3:], target.split(".")[3:]
            if a and b and a[0] != b[0]:
                return "adapter-side"
            if len(b) > 1 and a[:2] != b[:2] and not b[1].startswith("_"):
                return "adapter-peer"
    return None


def _private(source: str, target: str, index: Index) -> str | None:
    """Allow private submodules within their package, but no private symbol imports.

    Args:
        source: Importing module.
        target: Qualified reference.
        index: Import index.

    Returns:
        A privacy violation or None.
    """
    parts = target.split(".")
    owner = index.owner(target)
    for pos, part in enumerate(parts):
        if not part.startswith("_") or part.endswith("__"):
            continue
        parent = ".".join(parts[:pos])
        if owner and pos < len(owner.split(".")):
            if source != parent and not source.startswith(parent + "."):
                return "private-module"
        elif parent in index.files and parent != source:
            return "private-symbol"
    return None


def edges(module: Module, index: Index) -> tuple[set[str], set[str], list[Finding]]:
    """Record the direct graph and expand bindings through re-exports.

    Args:
        module: Importer.
        index: Indexed workspace.

    Returns:
        Direct imports, resolved imports and violations.
    """
    direct: set[str] = set()
    resolved: set[str] = set()
    findings: list[Finding] = []
    source = module.name
    path = str(module.path)

    def inspect(line: int, target: str, named: str) -> None:
        """Check both the named import and the defining module.

        Args:
            line: Location.
            target: Qualified binding.
            named: Direct import statement target or empty for an attribute.
        """
        origin = index.resolve(target)
        if named:
            destination = (
                target
                if target in index.files and target == origin and target.startswith(named + ".")
                else named
            )
            if destination in index.files and destination != source:
                direct.add(destination)
            if _deep(module, named):
                findings.append(Finding(path=path, line=line, rule="deep-reexport", symbol=named))
        if (owner := index.owner(origin)) and owner != source:
            resolved.add(owner)
        if reason := _private(source, target, index):
            findings.append(Finding(path=path, line=line, rule=reason, symbol=target))
        findings.extend(
            {
                Finding(
                    path=path,
                    line=line,
                    rule=issue,
                    symbol=index.owner(candidate) or candidate.partition(".")[0],
                )
                for candidate in {named or target, origin}
                if (issue := _forbidden(source, candidate))
            }
        )

    for line, target, named in _imports_and_uses(module, index):
        if not target or target.endswith(".*"):
            issue = "wildcard-import" if target else "dynamic-import"
            findings.append(Finding(path=path, line=line, rule=issue, symbol=named))
        if target:
            inspect(line, target, named)
    return direct, resolved, findings


def _references(module: Module) -> Iterator[tuple[int, str, str]]:
    """Collect import statements and supported dynamic forms.

    Args:
        module: Parsed module.

    Yields:
        Line, target or empty string for dynamic, and direct import.
    """
    for node in ast.walk(module.tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for _, target, named in imports(module, node):
                yield node.lineno, named if isinstance(node, ast.Import) else target, named
        if isinstance(node, ast.Call) and dotted(node.func) in {
            "__import__",
            "importlib.import_module",
            "import_module",
        }:
            if (
                node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                yield node.lineno, node.args[0].value, node.args[0].value
            else:
                yield node.lineno, "", dotted(node.func)


def _deep(module: Module, named: str) -> bool:
    """Detect re-exports skipping the direct child interface.

    Args:
        module: Importer.
        named: Imported module.

    Returns:
        Whether an initializer reaches past a direct child.
    """
    return (
        module.path.stem == "__init__"
        and named.startswith(module.name + ".")
        and "." in named[len(module.name) + 1 :]
    )


def _imports_and_uses(module: Module, index: Index) -> Iterator[tuple[int, str, str]]:
    """Include explicit imports and paths reached via module attributes.

    Args:
        module: Importer.
        index: All registered modules.

    Yields:
        Line, target and direct module for each occurrence.
    """
    visited = set()
    for line, target, named in _references(module):
        visited.add(target)
        yield line, target, named
    for line, target in index.uses(module, module.tree):
        if target not in visited and index.owner(target):
            visited.add(target)
            yield line, target, ""
