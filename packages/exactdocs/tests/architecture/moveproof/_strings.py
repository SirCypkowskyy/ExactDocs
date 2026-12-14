"""Find strings that still name a definition or module by the path it left."""

import ast
import re
from collections.abc import Iterator

from moveproof._origins import Origins
from moveproof._pairing import Pairs
from moveproof.constants import REBOUND
from moveproof.models import Finding


def stale_strings(pairs: Pairs, before: Origins, after: Origins) -> Iterator[Finding]:
    """Search the head for dotted paths that no longer lead anywhere.

    A lazy import, an entry point or a stored type names its target in a string, which no
    binding connects to the definition.

    Args:
        pairs: Every pair of statements, changed ones included.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per string constant naming a removed module, or a moved definition its
        old module no longer offers.
    """
    gone = {re.escape(module) for module in before.modules.keys() - after.modules.keys()}
    gone |= {
        f"{re.escape(old.module)}[.:]{re.escape(name)}"
        for old, new in pairs
        if old.module != new.module
        for name in set(old.binds) & set(new.binds) - after.bound(old.module).keys()
    }
    if not gone:
        return
    names = "|".join(sorted(gone, key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w.])(?:{names})(?![\w])")
    for module in after.modules.values():
        for node in ast.walk(module.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and (match := pattern.search(node.value))
            ):
                yield Finding(
                    kind=REBOUND,
                    name=match[0],
                    head=f"{module.path}:{node.lineno}",
                    detail="still named in a string, which the proof cannot follow",
                )
