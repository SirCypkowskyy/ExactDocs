"""Whether a release is worth offering."""

from packaging.version import InvalidVersion, Version


def newer(running: str, latest: str | None) -> bool:
    """Whether a release is worth offering to a server that runs ``running``.

    Args:
        running: The version serving.
        latest: The latest release known, if any.

    Returns:
        True when ``latest`` is a stable release newer than ``running``, and ``running`` is no
        development or local build.
    """
    if latest is None:
        return False
    try:
        here, there = Version(running), Version(latest)
    except InvalidVersion:
        return False
    if here.is_devrelease or here.local is not None or there.is_prerelease:
        return False
    return there > here
