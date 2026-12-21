"""What an import reads at its checkout's root besides articles: README, context7.json, images."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.models import ReadmeSummary
from exactdocs.ingestion.use_cases._imports._context7 import Context7Read
from exactdocs.ingestion.use_cases._imports._images import ImageBudget
from exactdocs.ingestion.use_cases._imports._markup import MarkupReaders
from exactdocs.ingestion.use_cases._imports._reading._checkout import Checkout
from exactdocs.ingestion.use_cases._imports._reading._images import read_images
from exactdocs.ingestion.use_cases._imports._reading._root_files import (
    read_context7,
    summarize_readme,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckoutAssets:
    """Reads the root README, ``context7.json`` and the referenced images a checkout holds."""

    markup: MarkupReaders
    """Summarizes the README."""
    max_article_bytes: int
    """The most bytes the README may have."""
    max_image_bytes: int
    """The most bytes one image may have."""
    max_images_bytes: int
    """The most bytes the version's images may add up to."""

    async def read(
        self, checkout: Checkout, wanted: Sequence[str]
    ) -> tuple[ReadmeSummary, Context7Read, ImageBudget]:
        """Read the root README and ``context7.json``, and the wanted images the checkout holds.

        Args:
            checkout: The commit's checkout.
            wanted: The image paths the articles reference.

        Returns:
            The README's summary, ``context7.json``, and the images read with the budget.
        """
        folder = await checkout.folder()
        limit, parser = self.max_article_bytes, self.markup.readme
        readme = await asyncio.to_thread(summarize_readme, folder, limit, parser)
        context7 = await asyncio.to_thread(read_context7, folder)
        taken = ImageBudget(per_image=self.max_image_bytes, total=self.max_images_bytes)
        taken.absent = await asyncio.to_thread(read_images, folder, wanted, taken)
        return readme, context7, taken
