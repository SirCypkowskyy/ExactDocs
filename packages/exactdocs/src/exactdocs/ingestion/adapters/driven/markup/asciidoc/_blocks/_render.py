"""How the writers of nested blocks call back the block writer."""

from collections.abc import Callable

type Render = Callable[[list[str], int], list[str]]
"""Writes lines, at a nesting depth, as Markdown blocks."""
