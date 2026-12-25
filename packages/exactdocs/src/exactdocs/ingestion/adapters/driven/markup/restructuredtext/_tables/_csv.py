"""``csv-table``."""

from docutils.parsers.rst.directives.tables import CSVTable
from docutils.utils import SystemMessagePropagation

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import code_node
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import context_of
from exactdocs.ingestion.constants._restructuredtext import _EMPTY_CELL_COST


class CsvTable(CSVTable):
    """``csv-table``, kept as text when filling its short rows would pass the article's budget."""

    def extend_short_rows_with_empty_cells(
        self, columns: int, parts: tuple[list[list[object]], list[list[object]]]
    ) -> None:
        """Take the cells the short rows lack off the budget, then let docutils add them.

        Args:
            columns: How many columns the table has.
            parts: The rows of its head and of its body.

        Raises:
            SystemMessagePropagation: With the directive as text, which docutils shows instead.
        """
        empty = sum(columns - len(row) for part in parts for row in part)
        context = context_of(self.state.document)
        if not context.spend(empty * _EMPTY_CELL_COST, "empty table cells"):
            raise SystemMessagePropagation(*code_node(self.block_text, "rst"))
        super().extend_short_rows_with_empty_cells(columns, parts)
