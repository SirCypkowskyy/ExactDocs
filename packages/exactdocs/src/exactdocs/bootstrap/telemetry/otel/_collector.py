"""Whether a signal has a collector, and how an exporter reaches it."""

import os
from typing import Any, Literal

import requests

from exactdocs.bootstrap.telemetry.constants import (
    CERTIFICATE_VARIABLE,
    EXPORTER_VARIABLE,
    OTLP_ENDPOINT_VARIABLE,
)
from exactdocs_kernel import OutboundNetwork


def collector_reach(
    signal: Literal["TRACES", "METRICS"], network: OutboundNetwork
) -> dict[str, Any]:
    """How one OTLP exporter reaches its collector: its session, and the CA bundle.

    Args:
        signal: The signal, for its own endpoint variable.
        network: The outbound settings.

    Returns:
        The exporter's ``session`` (no proxy variable read; the proxy for the collector, if
        any) and, unless an ``OTEL_EXPORTER_OTLP_*CERTIFICATE`` variable names one, the CA
        bundle as its ``certificate_file``.
    """
    endpoint = (
        os.environ.get(f"OTEL_EXPORTER_OTLP_{signal}_ENDPOINT")
        or os.environ.get(OTLP_ENDPOINT_VARIABLE)
        or ""
    )
    session = requests.Session()
    session.trust_env = False
    if (proxy := network.proxy_for(endpoint)) is not None:
        session.proxies = {"http": proxy, "https": proxy}
    reach: dict[str, Any] = {"session": session}
    named = os.environ.get(f"OTEL_EXPORTER_OTLP_{signal}_CERTIFICATE") or os.environ.get(
        CERTIFICATE_VARIABLE
    )
    if network.ca_bundle is not None and not named:
        reach["certificate_file"] = network.ca_bundle
    return reach


def exports(signal: Literal["TRACES", "METRICS"]) -> bool:
    """Tell whether a signal has somewhere to go: an OTLP endpoint and no ``none`` exporter.

    Args:
        signal: The signal, as its endpoint variable spells it.

    Returns:
        Whether that signal is exported.
    """
    endpoint = os.environ.get(OTLP_ENDPOINT_VARIABLE) or os.environ.get(
        f"{OTLP_ENDPOINT_VARIABLE.removesuffix('ENDPOINT')}{signal}_ENDPOINT"
    )
    return bool(endpoint) and os.environ.get(EXPORTER_VARIABLE.format(signal), "otlp") == "otlp"
