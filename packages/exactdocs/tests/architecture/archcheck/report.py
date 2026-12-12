"""Non-blocking structural inventory for the architecture baseline."""

from dataclasses import asdict
from typing import Any

from archcheck._bridges import bridges
from archcheck._builders import builders
from archcheck._finding import Finding
from archcheck._index import Index
from archcheck._layers import domain, edges
from archcheck._shape import inspect_shape
from archcheck.constants import MAX_IN, MAX_LINES, MAX_OUT
from archcheck.module import Module


def analyze(modules: list[Module]) -> dict[str, Any]:
    """Collect measurements and diagnostics before applying any debt allowance.

    Args:
        modules: All source modules included in the report.

    Returns:
        JSON-compatible inventory.
    """
    index = Index(modules)
    findings = []
    rows: dict[str, dict[str, Any]] = {}
    factories = {}
    links = {}
    domains = {domain(module.name): set() for module in modules}
    for module in modules:
        size = module.source.count("\n") + int(
            bool(module.source) and not module.source.endswith("\n")
        )
        direct, resolved, violations = edges(module, index)
        findings.extend(violations)
        findings.extend(inspect_shape(module, index))
        for bridge, directions, issues in bridges(module, index):
            if bridge in links:
                findings.append(
                    Finding(path=str(module.path), line=1, rule="duplicate-bridge", symbol=bridge)
                )
            links[bridge] = directions
            findings.extend(issues)
        for name, metrics, issues in builders(module, index):
            factories[name] = metrics
            findings.extend(issues)
        rows[module.name] = {
            "path": str(module.path),
            "lines": size,
            "direct": sorted(direct),
            "resolved": sorted(resolved),
        }
        owner = domain(module.name)
        domains[owner].update(domain(other) for other in direct if domain(other) != owner)
        if size > MAX_LINES:
            findings.append(
                Finding(
                    path=str(module.path),
                    line=MAX_LINES + 1,
                    rule="module-size",
                    symbol="lines",
                    value=size,
                )
            )
    signals = _fan(rows)
    return {
        "modules": rows,
        "bridges": links,
        "signals": [asdict(item) for item in sorted(signals)],
        "builders": factories,
        "domains": {
            name: {
                "imports": sorted(targets),
                "in": sum(name in others for others in domains.values()),
                "out": len(targets),
            }
            for name, targets in domains.items()
        },
        "diagnostics": [asdict(item) for item in sorted(findings)],
    }


def _fan(rows: dict[str, dict[str, Any]]) -> list[Finding]:
    """Record exact inbound and outbound counts for both graphs.

    Args:
        rows: Metrics indexed by module.

    Returns:
        Advisory thresholds crossed by each module.
    """
    signals = []
    for graph in ("direct", "resolved"):
        reverse = {name: set() for name in rows}
        for name, row in rows.items():
            for target in row[graph]:
                reverse[target].add(name)
        for name, row in rows.items():
            row[graph + "_in"] = len(reverse[name])
            row[graph + "_out"] = len(row[graph])
            for side, limit in (("in", MAX_IN), ("out", MAX_OUT)):
                value = row[graph + "_" + side]
                if value > limit:
                    signals.append(
                        Finding(
                            path=row["path"], line=1, rule="fan-" + side, symbol=graph, value=value
                        )
                    )
    return signals
