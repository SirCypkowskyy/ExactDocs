"""A durable step whose result is fixed when the job first runs it."""


async def same[T](value: T) -> T:
    """Return ``value``: a step whose result is fixed when the job first runs it.

    Args:
        value: The value.

    Returns:
        ``value``.
    """
    return value
