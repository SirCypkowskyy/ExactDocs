"""Reading a checkout's images into the version's image budget."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from exactdocs.ingestion.constants import MAX_IMAGES
from exactdocs.ingestion.models import ImportedImage, ProblemCode, git_blob_sha, sniff_image
from exactdocs.ingestion.use_cases._imports._images import ImageBudget
from exactdocs.ingestion.use_cases._imports._reading._files import read_plain, through_a_link
from exactdocs.ingestion.use_cases._imports._skips import Skip


def read_images(folder: Path, paths: Sequence[str], budget: ImageBudget) -> list[str]:
    """Read the images that exist in ``folder`` into ``budget``; return the paths it lacks.

    A file that is not a plain file, too big, not an allowed image by its content, or over the
    version's budget is turned away (``budget.skipped``) and the rest goes on. Content is
    hashed with git's blob rule, like articles.

    Args:
        folder: The checkout's folder.
        paths: The image paths wanted.
        budget: What the images may still take; filled in place.

    Returns:
        The paths the folder lacks.
    """
    absent: list[str] = []
    for path in paths:
        try:
            if through_a_link(folder, path):
                budget.skipped.append(
                    Skip(code=ProblemCode.NOT_A_FILE, reason="not a regular file", path=path)
                )
                continue
            data = read_plain(folder / path, budget.per_image)
        except FileNotFoundError, NotADirectoryError:
            absent.append(path)
            continue
        except OSError:
            budget.skipped.append(Skip(code=ProblemCode.UNREADABLE, reason="unreadable", path=path))
            continue
        if isinstance(data, Skip):
            budget.skipped.append(replace(data, path=path))
        elif (kind := sniff_image(data)) is None:
            reason = "not a PNG, JPEG, GIF, WebP or SVG image"
            budget.skipped.append(Skip(code=ProblemCode.NOT_AN_IMAGE, reason=reason, path=path))
        elif budget.count >= MAX_IMAGES or budget.used + len(data) > budget.total:
            reason = "the version's image budget is used up"
            budget.skipped.append(Skip(code=ProblemCode.IMAGE_BUDGET, reason=reason, path=path))
        else:
            budget.count += 1
            budget.used += len(data)
            budget.images.append(
                ImportedImage(path=path, blob_sha=git_blob_sha(data), content_type=kind, data=data)
            )
    return absent
