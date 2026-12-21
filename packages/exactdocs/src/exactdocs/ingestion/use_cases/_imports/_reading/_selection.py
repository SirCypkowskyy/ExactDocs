"""The checked-out files a library's paths select, with the ones the checkout left out."""

import asyncio
import os
from pathlib import Path

from exactdocs.ingestion.errors import CheckoutUnreadableError
from exactdocs.ingestion.models import ImportSource, PathSelection
from exactdocs.ingestion.ports.driven import GitGateway
from exactdocs.ingestion.use_cases._imports._reading._checkout import Checkout


async def list_selected(gateway: GitGateway, checkout: Checkout, source: ImportSource) -> list[str]:
    """List the selected files of the checkout, with the ones it left out (``_read`` skips them).

    Args:
        gateway: Says which files the checkout left out.
        checkout: The commit's checkout.
        source: The library's settings.

    Returns:
        The selected files, sorted.

    Raises:
        CheckoutUnreadableError: A folder of the checkout could not be listed.
    """
    # Only the walk of the checkout is `checkout_unreadable`; a fetch that fails on the disk
    # (full, out of file handles) fails as itself.
    folder = await checkout.folder()
    left = [path for path in gateway.left_out(folder) if source.selection.selects(path)]
    try:
        return sorted([*await asyncio.to_thread(_selected_files, folder, source.selection), *left])
    except OSError as error:
        raise CheckoutUnreadableError from error


def _selected_files(folder: Path, selection: PathSelection) -> list[str]:
    """List the checked-out files the library takes, repository-relative, sorted.

    A folder that cannot be listed raises, so that a version is never published without it.

    Args:
        folder: The checkout's folder.
        selection: The library's paths.

    Returns:
        The selected files.
    """

    def fail(error: OSError) -> None:
        """Raise a listing error (``error`` itself) instead of letting ``os.walk`` skip the folder.

        Args:
            error: Why a folder could not be listed.
        """
        raise error

    found = []
    # symlinked folders are listed in `dirs`, not entered
    for root, dirs, files in os.walk(folder, onerror=fail):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            path = (Path(root) / name).relative_to(folder).as_posix()
            if selection.selects(path):
                found.append(path)
    return sorted(found)
