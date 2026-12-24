"""``Output``: what a finished git process printed."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Output:
    """What a finished git process printed, and its exit code."""

    stdout: bytearray
    """Standard output, at most the call's cap plus one byte; as read, never copied (a tree
    listing may be tens of MiB)."""
    stderr: str
    """Standard error, truncated and lower-cased: only classified, never shown."""
    code: int
    """The exit code; 0 is success."""
