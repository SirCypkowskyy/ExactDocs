"""Read reStructuredText with docutils and the limits on substitutions and time."""

from docutils import nodes
from docutils.readers import standalone
from docutils.transforms import Transform

from exactdocs.ingestion.adapters.driven.markup._substitutions import LimitSubstitutions
from exactdocs.ingestion.adapters.driven.markup._timed import timed_lines


class LimitedReader(standalone.Reader):
    """docutils' reader with the limit on substitutions, stopping at the file's time limit."""

    def new_document(self) -> nodes.document:
        """Start the document.

        Returns:
            The document.
        """
        return timed_lines(super().new_document())

    def get_transforms(self) -> list[type[Transform]]:
        """Add the limit to the transforms of docutils.

        Returns:
            The transforms.
        """
        return [*super().get_transforms(), LimitSubstitutions]
