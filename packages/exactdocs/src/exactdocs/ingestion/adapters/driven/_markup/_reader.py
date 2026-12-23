"""Read reStructuredText with docutils and the limit on substitutions."""

from docutils.readers import standalone
from docutils.transforms import Transform

from exactdocs.ingestion.adapters.driven._markup._substitutions import LimitSubstitutions


class LimitedReader(standalone.Reader):
    """docutils' reader with the limit on substitutions."""

    def get_transforms(self) -> list[type[Transform]]:
        """Add the limit to the transforms of docutils.

        Returns:
            The transforms.
        """
        return [*super().get_transforms(), LimitSubstitutions]
