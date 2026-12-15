"""What one module or package directory holds: responsibilities, constants and width."""

from archcheck.shape._package_layout import package_layout
from archcheck.shape._shape import inspect_shape

__all__ = ["inspect_shape", "package_layout"]
