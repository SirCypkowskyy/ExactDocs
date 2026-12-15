"""Source discovery and Python convention checks."""

from archcheck.conventions import check
from archcheck.source import Index, Module, Violation, is_docstring, parse, read_sources

__all__ = ["Index", "Module", "Violation", "check", "is_docstring", "parse", "read_sources"]
