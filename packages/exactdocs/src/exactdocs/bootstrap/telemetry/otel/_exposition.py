"""The metrics as Prometheus reads them."""

from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest


def exposition() -> tuple[bytes, str]:
    """Render the metrics for a Prometheus scrape: what the Prometheus reader collects now.

    The registry is ``prometheus_client``'s default one, where the reader registered itself. Chosen
    over a dedicated ``CollectorRegistry`` because it also holds the process and Python runtime
    collectors (memory, CPU, open files, garbage collection); the price is that a dependency
    registering its own collectors there would show up too (none does today).

    Returns:
        The text exposition and its content type.
    """
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
