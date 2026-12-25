"""A manifest as the reads return it."""

from dataclasses import replace

from exactdocs.catalog.models import Manifest


def light(manifest: Manifest) -> Manifest:
    """Return the manifest as ``get`` does: without entries, renames and images.

    Args:
        manifest: The manifest as stored.

    Returns:
        The manifest without entries, renames, images or instruction files.
    """
    return replace(manifest, entries=(), renames=(), images=(), instructions=())
