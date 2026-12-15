"""Convention checks applied to each parsed module on its own."""

from archcheck.conventions._bindings import constants_in
from archcheck.conventions._check import check

__all__ = ["check", "constants_in"]
