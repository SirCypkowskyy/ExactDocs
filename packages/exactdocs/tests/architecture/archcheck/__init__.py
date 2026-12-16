"""The architecture checker: source discovery, convention checks and the structural report.

Modules here: ``rules`` names every rule, ``debt`` keeps the ledger, ``docstrings`` compares
docstrings between two revisions. Subpackages, one topic each:

- ``source``: reading modules without importing them, their syntax, bindings and diagnostics.
- ``conventions``: the checks run on each module on its own (``check``).
- ``dependencies``: the import graph, layers, privacy, bridges and exposure.
- ``builders``: builder inputs and positional results.
- ``closed_sets``: text whose documentation lists its values (``documented-enum``).
- ``shape``: what one module or package directory holds.
- ``report``: ``analyze`` and the inventory it returns.
- ``constants``: thresholds, paths and the lists the rules read.
"""

from archcheck.conventions import check
from archcheck.source import Index, Module, Violation, is_docstring, parse, read_sources

__all__ = ["Index", "Module", "Violation", "check", "is_docstring", "parse", "read_sources"]
