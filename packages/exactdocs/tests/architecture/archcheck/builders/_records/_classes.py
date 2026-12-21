"""Read record classes and their annotated fields, resolved where each class is written."""

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from archcheck.source import Index, dotted, name_of


@dataclass(frozen=True, slots=True)
class Record:
    """A first-party class, by the module that defines it and its qualified name."""

    module: str
    """The module that defines the class."""
    name: str
    """Qualified name inside the module, ``Outer.Inner`` for a nested class."""


@dataclass(frozen=True, slots=True)
class Field:
    """What reading one annotated field brings."""

    modules: frozenset[str]
    """The first-party modules its annotation names."""
    record: Record | None
    """The one record the annotation names, if the read can continue through it."""


class Records:
    """Read record classes and their fields once for the whole workspace."""

    def __init__(self, index: Index) -> None:
        """Keep the index and start empty caches.

        Args:
            index: All modules and their bindings.
        """
        self.index = index
        self.classes: dict[str, dict[str, ast.ClassDef]] = {}
        self.fields: dict[Record, dict[str, Field]] = {}

    def _class(self, record: Record) -> ast.ClassDef | None:
        """Find a class node by its module and qualified name.

        Args:
            record: The class.

        Returns:
            Its definition, or None if the module does not define it.
        """
        if record.module not in self.classes:
            source = self.index.files.get(record.module)
            found: dict[str, ast.ClassDef] = {}
            if source is not None:
                pending: list[tuple[str, ast.ClassDef]] = [
                    (node.name, node) for node in source.tree.body if isinstance(node, ast.ClassDef)
                ]
                while pending:
                    name, node = pending.pop()
                    found[name] = node
                    pending.extend(
                        (f"{name}.{inner.name}", inner)
                        for inner in node.body
                        if isinstance(inner, ast.ClassDef)
                    )
            self.classes[record.module] = found
        return self.classes[record.module].get(record.name)

    def _path(self, module: str, expression: str) -> str:
        """Qualify a dotted name the way the module binds it.

        Args:
            module: Where the name is written.
            expression: A dotted name such as ``ports.SearchIndex``.

        Returns:
            The resolved path, or an empty string for a builtin or an unknown name.
        """
        root, _, rest = expression.partition(".")
        target = self.index.bindings.get(module, {}).get(root)
        if not target and self._class(Record(module, root)) is not None:
            target = f"{module}.{root}"
        if not target:
            return ""
        return self.index.resolve(".".join(filter(None, (target, rest))))

    def _record(self, path: str) -> Record | None:
        """Turn a resolved path into a first-party class.

        Args:
            path: A qualified name.

        Returns:
            The class it names, or None for a module, a function or an external name.
        """
        owner = self.index.owner(path)
        record = Record(owner, path[len(owner) + 1 :]) if owner and path != owner else None
        return record if record is not None and self._class(record) is not None else None

    def annotation(self, module: str, tree: ast.expr | None) -> Field:
        """Resolve an annotation written in a module.

        Args:
            module: Where the annotation is written.
            tree: The annotation, or None when there is none.

        Returns:
            The modules it names and the one record it stands for, if any.
        """
        if tree is None:
            return Field(frozenset(), None)
        paths = [path for name in _names(tree) if (path := self._path(module, name))]
        modules = frozenset(filter(None, map(self.index.owner, paths)))
        single = _single(tree)
        record = self._record(self._path(module, single)) if single else None
        return Field(modules, record)

    def of(self, record: Record) -> dict[str, Field]:
        """Read the annotated fields of a record and of its first-party bases.

        Args:
            record: The class.

        Returns:
            Each field name with what reading it brings; a subclass's own field wins.
        """
        if record in self.fields:
            return self.fields[record]
        self.fields[record] = {}  # a base cycle ends here
        node = self._class(record)
        found: dict[str, Field] = {}
        for base in node.bases if node is not None else []:
            parent = self.annotation(record.module, base).record
            if parent is not None:
                found.update(self.of(parent))
        for item in node.body if node is not None else []:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                found[item.target.id] = self.annotation(record.module, item.annotation)
        self.fields[record] = found
        return found


def _parsed(tree: ast.expr) -> ast.expr:
    """Read a string annotation as the expression it holds.

    Args:
        tree: Any annotation node.

    Returns:
        The parsed expression for a string constant, else the node itself.
    """
    if isinstance(tree, ast.Constant) and isinstance(tree.value, str):
        try:
            return ast.parse(tree.value, mode="eval").body
        except SyntaxError:
            return tree
    return tree


def _names(tree: ast.expr) -> Iterator[str]:
    """List the dotted names an annotation uses, strings included and ``Literal`` values not.

    Args:
        tree: An annotation.

    Yields:
        Each dotted name once per occurrence.
    """
    tree = _parsed(tree)
    if isinstance(tree, (ast.Name, ast.Attribute)) and (path := dotted(tree)):
        yield path
    elif isinstance(tree, ast.Subscript):
        yield from _names(tree.value)
        if name_of(tree.value) != "Literal":
            yield from _names(tree.slice)
    else:
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, ast.expr):
                yield from _names(child)


def _single(tree: ast.expr) -> str:
    """Name the one class an annotation stands for, looking through ``None``.

    Args:
        tree: An annotation.

    Returns:
        The dotted name for ``X``, ``X | None``, ``None | X`` and ``Optional[X]``; else empty.
    """
    tree = _parsed(tree)
    if isinstance(tree, ast.BinOp) and isinstance(tree.op, ast.BitOr):
        sides = [side for side in (tree.left, tree.right) if not _is_none(side)]
        return _single(sides[0]) if len(sides) == 1 else ""
    if isinstance(tree, ast.Subscript) and name_of(tree.value) == "Optional":
        return _single(tree.slice)
    if isinstance(tree, (ast.Name, ast.Attribute)):
        return dotted(tree)
    return ""


def _is_none(tree: ast.expr) -> bool:
    """Tell whether an annotation is ``None``.

    Args:
        tree: An annotation.

    Returns:
        True for the constant ``None``, written or as a string.
    """
    tree = _parsed(tree)
    return isinstance(tree, ast.Constant) and tree.value is None
