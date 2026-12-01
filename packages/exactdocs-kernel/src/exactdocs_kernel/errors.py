"""Error vocabulary shared by all domains.

Driving adapters translate these into transport errors (HTTP status codes, MCP tool errors)
in one place, so domains never import a web framework to signal failure.
"""

from typing import Any


class DomainError(Exception):
    """Base class for expected, business-level failures.

    Subclasses may take what their message is made of (a limit, a path) and pass the message
    to ``Exception``. They still pickle (DBOS stores a failed job step's error that way and raises
    it again when the job resumes): ``__reduce__`` keeps the message and the attributes, and
    unpickling never calls the subclass's constructor.
    """

    code: str = "domain_error"

    def __reduce__(self) -> tuple[Any, ...]:
        """Pickle the error as its type, ``args`` (the message) and attributes (#704).

        ``Exception``'s own ``__reduce__`` calls ``type(self)(*self.args)`` to unpickle, which
        hands a subclass's constructor the message instead of its arguments.

        Returns:
            How to rebuild the error: ``_rebuild`` with the type and ``args``, then its
            attributes (``None`` when it has none).
        """
        return _rebuild, (type(self), self.args), self.__dict__ or None


# Do not rename or move: every pickled DomainError names `exactdocs_kernel.errors._rebuild`, and
# DBOS keeps those pickles (a failed step's error) in jobs.sqlite until the job ends.
def _rebuild[E: DomainError](error_type: type[E], args: tuple[object, ...]) -> E:
    """Create ``error_type`` with ``args`` as its ``args``, without calling its constructor.

    Args:
        error_type: The error's type.
        args: Its ``args``, as pickled.

    Returns:
        The error, before pickle restores its attributes.
    """
    return error_type.__new__(error_type, *args)


class NotFoundError(DomainError):
    """The requested thing does not exist (or is not visible to the caller)."""

    code = "not_found"


class ConflictError(DomainError):
    """The request conflicts with the current state."""

    code = "conflict"


class ValidationError(DomainError):
    """The request is well-formed but violates a business rule."""

    code = "validation_error"


class BusyError(DomainError):
    """Too many of this kind of request are running: try again shortly.

    ``retry_after`` is a hint in whole seconds (an HTTP adapter sends it as ``Retry-After``).
    """

    code = "busy"

    def __init__(self, detail: str, *, retry_after: int = 1) -> None:
        """Create the error.

        Args:
            detail: What is busy, for the caller.
            retry_after: Seconds to wait before trying again; raised to at least 1.
        """
        super().__init__(detail)
        self.retry_after = max(1, retry_after)


class UnauthenticatedError(DomainError):
    """The caller is not signed in, or the credentials they gave are wrong."""

    code = "unauthenticated"


class ForbiddenError(DomainError):
    """The caller is known, but may not do this."""

    code = "forbidden"


class RateLimitedError(DomainError):
    """The caller asked too often; it may try again after ``retry_after`` seconds."""

    code = "rate_limited"

    def __init__(self, message: str, retry_after: int) -> None:
        """Create the error.

        Args:
            message: What was refused, for the caller.
            retry_after: Seconds to wait before trying again; raised to at least 1.
        """
        super().__init__(message)
        self.retry_after = max(1, retry_after)


class SealedTextUnreadableError(Exception):
    """A sealed text does not open: another secret key or purpose sealed it, or it was altered.

    Raised by the instance's secret box, which every domain reaches through its own ``SecretBox``
    port. It is not a ``DomainError`` and never reaches a client: the adapter that opened the text
    translates it into its own domain's error (ingestion's vault: ``CredentialsRequiredError``).
    """
