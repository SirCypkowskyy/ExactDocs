"""Typed inventory shared by reporting and policy tests."""

from dataclasses import dataclass

from archcheck.builders import BuilderMetrics
from archcheck.report._domain_metrics import DomainMetrics
from archcheck.report._module_metrics import ModuleMetrics
from archcheck.source import Violation


@dataclass(frozen=True, slots=True, kw_only=True)
class Report:
    """Complete measurements before applying any debt allowance."""

    modules: dict[str, ModuleMetrics]
    """Size and dependencies by qualified name."""
    bridges: dict[str, list[list[str]]]
    """Directions per registered or discovered bridge."""
    signals: list[Violation]
    """Advisory fan thresholds."""
    builders: dict[str, BuilderMetrics]
    """Builder widths and dependencies."""
    domains: dict[str, DomainMetrics]
    """Edges between domains."""
    diagnostics: list[Violation]
    """Individual rule violations."""
