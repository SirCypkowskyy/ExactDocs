"""Source discovery and Python convention checks."""

from archcheck._check import check
from archcheck._sources import parse, read_sources
from archcheck.diagnostic import Violation
from archcheck.module import Module

__all__ = ["Module", "Violation", "check", "parse", "read_sources"]
