"""What the wrapped ports need of the meter."""

from collections.abc import Iterable
from typing import Protocol

from exactdocs.usage.models import Operation


class Meter(Protocol):
    """What a wrapped port counts a request with (``UsageMeter``)."""

    async def count(self, operation: Operation, libraries: Iterable[str]) -> None:
        """Count one request; it never raises.

        Args:
            operation: What the request did.
            libraries: The libraries it was about.
        """
