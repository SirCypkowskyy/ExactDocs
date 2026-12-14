"""Source discovery and Python convention checks."""

from archcheck._check import check
from archcheck._index import Index
from archcheck._sources import parse, read_sources
from archcheck._syntax import is_docstring
from archcheck.diagnostic import Violation
from archcheck.module import Module

__all__ = ["Index", "Module", "Violation", "check", "is_docstring", "parse", "read_sources"]
