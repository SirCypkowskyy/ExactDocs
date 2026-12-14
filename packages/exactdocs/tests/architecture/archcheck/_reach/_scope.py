"""The names visible at one point of a module."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Scope:
    """Where the walk stands in a module and what the names there stand for."""

    names: dict[str, str]
    """Visible names and the definition of this module each stands for.

    An empty string hides a name. A trailing dot marks the receiver of a method of that class.
    """
    prefix: str = ""
    """Qualified name of the enclosing definition with a trailing dot, empty for the module."""
    owner: str = ""
    """The class whose body is being read, empty inside a function."""
    inside: tuple[str, ...] = ()
    """Definitions that enclose this point, outermost first."""
