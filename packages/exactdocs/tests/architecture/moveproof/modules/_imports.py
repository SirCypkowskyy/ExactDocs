"""Find the imports a module lost that nothing in it read."""

import ast
from collections.abc import Iterator

from archcheck._statements import dotted
from moveproof._origins import Origins
from moveproof._statements import scan, spelled
from moveproof.constants import CAST, FUTURE
from moveproof.kinds import Kind
from moveproof.models import Finding, Statement


def _noted(node: ast.stmt) -> Iterator[str]:
    """Find the names a statement only writes down for a type checker.

    Args:
        node: A statement.

    Yields:
        Every name in the annotation of a variable and in the type given to ``cast``,
        quoted or not. No statement evaluates these, and they still need their imports.
    """
    for child in ast.walk(node):
        notes = [child.annotation] if isinstance(child, ast.AnnAssign) else []
        if isinstance(child, ast.Call) and dotted(child.func).rpartition(".")[2] == CAST:
            notes += child.args[:1]
        for note in notes:
            for part in [*ast.walk(note), *spelled(note)]:
                if isinstance(part, ast.Name):
                    yield part.id


def dropped_imports(
    changed: dict[str, list[Statement]], before: Origins, after: Origins
) -> Iterator[Finding]:
    """Find imports nothing in their module read and the head no longer has.

    Such an import ran for its effect or to offer its name, and neither can be followed.

    Args:
        changed: Base statements of each changed module, by dotted name.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per such import of a module body.
    """
    for module, statements in changed.items():
        read = {
            name
            for statement in statements
            for names in [scan(statement.nodes[0])]
            for name in [*names.read, *names.maybe, *_noted(statement.nodes[0])]
        }
        now = after.table(module)
        for item in before.table(module).imports:
            kept = item.local in now.names and item.loads in now.plain | {item.target}
            if item.local not in read and not kept and not item.loads.startswith(f"{FUTURE}."):
                yield Finding(
                    kind=Kind.VANISHED,
                    name=item.text,
                    base=f"{before.modules[module].path}:{item.line}",
                    detail="nothing in its module read it, so it ran for its effect or its name",
                )
