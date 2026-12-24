"""How a writer hands the elements inside its own back to ``BlockWriter``."""

from collections.abc import Callable, Sequence

from docutils import nodes

type RenderAll = Callable[[Sequence[nodes.Node], int], list[str]]
"""Writes body elements in order, at a section depth."""
type RenderOne = Callable[[nodes.Node, int], list[str]]
"""Writes one body element, at a section depth."""
