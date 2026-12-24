import type { RowData } from "@tanstack/react-table";
import type { Row } from "../features";
import type { RowActions } from "../row-actions";
import type { DataTableModel } from "../use-data-table";

/* What both layouts of the rows are given, and the columns they treat apart. */

export interface RowsProps<T extends RowData> {
  model: DataTableModel<T>;
  label: string;
  /** The table has row actions (a column for the kebab). */
  actions: boolean;
  actionsOf: (row: Row<T>) => ReturnType<RowActions<T>>;
  nameOf: (row: Row<T>) => string;
  fresh: ReadonlySet<string>;
}

/** The column whose link opens the row (`meta.rowLink`), if the table has one. */
export function rowLinkColumn<T extends RowData>(model: DataTableModel<T>): string | undefined {
  return model.table.getVisibleLeafColumns().find((c) => c.columnDef.meta?.rowLink)?.id;
}

/** The column that names a row: its `priority: 1` column (a phone card's title), else the first. */
export function titleColumn<T extends RowData>(model: DataTableModel<T>): string | undefined {
  const visible = model.table.getVisibleLeafColumns();
  return visible.find((c) => c.columnDef.meta?.priority === 1)?.id ?? visible[0]?.id;
}
