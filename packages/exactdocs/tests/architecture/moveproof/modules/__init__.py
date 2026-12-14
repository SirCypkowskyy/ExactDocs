"""Compare what each module is as a whole, apart from the statements it holds."""

from moveproof.modules._exports import export_lists
from moveproof.modules._files import files
from moveproof.modules._imports import dropped_imports
from moveproof.modules._loads import Loads
from moveproof.modules._names import namespaces
from moveproof.modules._strings import stale_strings

__all__ = ["Loads", "dropped_imports", "export_lists", "files", "namespaces", "stale_strings"]
