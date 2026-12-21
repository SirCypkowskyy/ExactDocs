"""Find the modules of the record fields a builder reads (#980).

A record is any first-party class, wherever it is defined: a dataclass of driven adapters, a
settings model, a group of stand-ins. Its fields are its annotated class attributes, its own
and those of its first-party bases. A name is typed with a record when its parameter
annotation names exactly one such class, with or without ``| None`` or ``Optional``, or when
it is a local annotated that way or bound to a field read. Reading
``catalog.searchable`` on such a name counts the modules the field's annotation names, the
same as a parameter annotated with them would. A field whose annotation is itself one record
continues the read: ``shared.backends.chunks`` counts the module of ``Backends`` and that of
the chunk repository.

Names are resolved in the module that defines the record, through re-exports. A string
annotation is read like the expression it holds. The strings inside ``Literal[...]`` are
values.

Known limits. The rule misses:

- a field read on the receiver (``self.stores.chunks``) and on any name typed only by
  inference: the result of a call or a loop variable;
- a field read through ``getattr``, a subscript of a container field, and a field of a record
  held in a container field (``Sequence[Record]``);
- a local rebound by a loop, ``with``, ``except`` or ``match``: it keeps the record's type.

Where it counts too much: a port behind a package facade counts as the private module that
defines it, as every name does for builder-origins. Splitting a module behind a facade
therefore raises every builder that reads one of its names through a field (#1004).
"""

import ast
from collections.abc import Callable, Iterator

from archcheck.builders._records._classes import Records
from archcheck.builders._records._record import Record
from archcheck.source import Module, statements

type Typed = dict[str, Record | None]
"""Names of one scope and the record each is typed with; None hides an outer name."""


class Reads:
    """Walk one builder and collect the modules of the record fields it reads."""

    def __init__(self, records: Records, module: Module) -> None:
        """Start with no reads.

        Args:
            records: The workspace's records.
            module: The builder's module, where its annotations are written.
        """
        self.records = records
        self.module = module
        self.found: set[str] = set()

    @classmethod
    def of(cls, records: Records, module: Module, tree: ast.AST) -> set[str]:
        """Collect the modules of the record fields read anywhere in a definition.

        Args:
            records: The workspace's records.
            module: The definition's module.
            tree: A function or class.

        Returns:
            The first-party modules of every field annotation read, nested records included.
        """
        reads = cls(records, module)
        reads.walk(tree, {})
        return reads.found

    def read(self, parts: list[str], typed: Typed, *, record: bool = True) -> Record | None:
        """Follow one chain of field reads.

        Args:
            parts: The name, then the attributes read on it.
            typed: Names visible here.
            record: Whether to note the modules each step brings.

        Returns:
            The record the whole chain stands for, if it is one.
        """
        current = typed.get(parts[0]) if parts else None
        for attribute in parts[1:]:
            step = self.records.of(current).get(attribute) if current is not None else None
            if step is None:
                return None
            if record:
                self.found |= step.modules
            current = step.record
        return current

    def _scope(
        self, tree: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, outer: Typed
    ) -> Typed:
        """Type the parameters and locals of a function.

        Args:
            tree: The function.
            outer: Names visible around it.

        Returns:
            The names visible in its body. A name bound to anything but one record is untyped.
        """
        bound: dict[str, list[ast.expr | list[str] | None]] = {}
        for arg in ast.walk(tree.args):
            if isinstance(arg, ast.arg):
                bound[arg.arg] = [arg.annotation]
        for node in statements(tree) if not isinstance(tree, ast.Lambda) else ():
            for name, kind in Reads._bindings(node):
                bound.setdefault(name, []).append(kind)
        typed = dict(outer)
        for _ in range(3):  # a local bound to a field of a local bound to a field
            kind = self._kind(typed)
            kinds = {name: {kind(binding) for binding in found} for name, found in bound.items()}
            typed = outer | {
                name: next(iter(k)) if len(k) == 1 else None for name, k in kinds.items()
            }
        return typed

    def _kind(self, typed: Typed) -> Callable[[ast.expr | list[str] | None], Record | None]:
        """Type one binding: an annotation, a chain of field reads, or anything else.

        Args:
            typed: Names visible so far.

        Returns:
            A function from a binding to its record, None when it is none.
        """

        def kind(binding: ast.expr | list[str] | None) -> Record | None:
            """Type one binding.

            Args:
                binding: An annotation, the parts of a field read, or None.

            Returns:
                The record it stands for, or None.
            """
            if isinstance(binding, list):
                return self.read(binding, typed, record=False)
            return self.records.annotation(self.module.name, binding).record if binding else None

        return kind

    def walk(self, tree: ast.AST, typed: Typed) -> None:
        """Visit every expression in the scope that owns it.

        Args:
            tree: Any node.
            typed: Names visible here.
        """
        if isinstance(tree, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            typed = self._scope(tree, typed)
        elif isinstance(tree, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            hidden = {
                name.id: None
                for generator in tree.generators
                for name in ast.walk(generator.target)
                if isinstance(name, ast.Name)
            }
            typed = {**typed, **hidden}
        if isinstance(tree, ast.Attribute) and (parts := Reads._chain(tree)):
            self.read(parts, typed)
            return
        for child in ast.iter_child_nodes(tree):
            self.walk(child, typed)

    @staticmethod
    def _chain(tree: ast.expr) -> list[str]:
        """Split a pure attribute chain.

        Args:
            tree: An expression.

        Returns:
            ``["r", "inner", "deep"]`` for ``r.inner.deep``, empty for anything else.
        """
        parts: list[str] = []
        while isinstance(tree, ast.Attribute):
            parts.append(tree.attr)
            tree = tree.value
        return [tree.id, *reversed(parts)] if isinstance(tree, ast.Name) else []

    @staticmethod
    def _bindings(node: ast.stmt) -> Iterator[tuple[str, ast.expr | list[str] | None]]:
        """Read what one statement binds, in the scope of its function.

        Args:
            node: A statement of the function's own body.

        Yields:
            Each name with its annotation, the field chain assigned to it, or None for anything
            else.
        """
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            yield node.target.id, node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node.name, None
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            alone = isinstance(node, ast.Assign) and len(targets) == 1
            for target in targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store):
                        chain = (
                            Reads._chain(node.value)
                            if alone and isinstance(target, ast.Name)
                            else []
                        )
                        yield name.id, chain or None
