"""What a cluster answers to one request, and the JSON it is made of."""

from dataclasses import dataclass
from typing import Any

type Json = dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """What the cluster answered to one request."""

    status: int
    """The HTTP status."""
    body: Json
    """The JSON answer (empty when it had none, as a ``HEAD``)."""
