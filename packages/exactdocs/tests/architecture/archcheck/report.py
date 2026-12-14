"""Structural inventory for the architecture baseline."""

from collections import Counter

from archcheck._bridges import bridges
from archcheck._builders import builders
from archcheck._documented_enums import documented_enums
from archcheck._domain_metrics import DomainMetrics
from archcheck._exposure import exposure
from archcheck._graph import edges
from archcheck._index import Index
from archcheck._module_metrics import ModuleMetrics
from archcheck._package_layout import package_layout
from archcheck._report import Report
from archcheck._shape import inspect_shape
from archcheck._text_aliases import text_aliases
from archcheck.constants import MAX_IN, MAX_LINES, MAX_OUT
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def analyze(modules: list[Module]) -> Report:
    """Collect measurements and diagnostics before applying any debt allowance.

    Args:
        modules: All source modules included in the report.

    Returns:
        Typed inventory.
    """
    index = Index(modules)
    aliases = text_aliases(modules)
    findings = list(exposure(modules, index))
    dependencies = {}
    factories = {}
    links = {}
    domains: dict[str, set[str]] = {module.domain: set() for module in modules}
    callers: Counter[str] = Counter()
    consumers: Counter[str] = Counter()
    for module in modules:
        direct, resolved, violations = edges(module, index)
        findings.extend(violations)
        findings.extend(inspect_shape(module, index))
        findings.extend(documented_enums(module, aliases))
        for bridge, directions, issues in bridges(module, index):
            if bridge in links:
                findings.append(
                    Violation(
                        path=str(module.path), line=1, rule=Rule.DUPLICATE_BRIDGE, symbol=bridge
                    )
                )
            links[bridge] = directions
            findings.extend(issues)
        for name, metrics, issues in builders(module, index):
            factories[name] = metrics
            findings.extend(issues)
        dependencies[module.name] = (direct, resolved)
        callers.update(direct)
        consumers.update(resolved)
        domains[module.domain].update(
            index.files[name].domain for name in direct if index.files[name].domain != module.domain
        )
        if module.lines > MAX_LINES:
            findings.append(
                Violation(
                    path=str(module.path),
                    line=MAX_LINES + 1,
                    rule=Rule.MODULE_SIZE,
                    symbol="lines",
                    value=module.lines,
                )
            )
    findings.extend(package_layout(modules))
    rows = {}
    signals = []
    for module in modules:
        direct, resolved = dependencies[module.name]
        row = ModuleMetrics(
            path=str(module.path),
            lines=module.lines,
            direct=sorted(direct),
            resolved=sorted(resolved),
            direct_in=callers[module.name],
            direct_out=len(direct),
            resolved_in=consumers[module.name],
            resolved_out=len(resolved),
        )
        rows[module.name] = row
        signals.extend(_fan(row))
    return Report(
        modules=rows,
        bridges=links,
        signals=sorted(signals),
        builders=factories,
        domains={
            name: DomainMetrics(
                imports=sorted(targets),
                incoming=sum(name in others for others in domains.values()),
                outgoing=len(targets),
            )
            for name, targets in domains.items()
        },
        diagnostics=sorted(findings),
    )


def _fan(row: ModuleMetrics) -> list[Violation]:
    """Report fan thresholds without modifying the measured row.

    Args:
        row: Completed statistics.

    Returns:
        Advisory thresholds crossed on either graph.
    """
    return [
        Violation(path=row.path, line=1, rule=Rule(f"fan-{side}"), symbol=graph, value=value)
        for graph, incoming, outgoing in (
            ("direct", row.direct_in, row.direct_out),
            ("resolved", row.resolved_in, row.resolved_out),
        )
        for side, value, limit in (("in", incoming, MAX_IN), ("out", outgoing, MAX_OUT))
        if value > limit
    ]
