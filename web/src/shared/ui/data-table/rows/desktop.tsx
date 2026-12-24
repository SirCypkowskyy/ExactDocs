import { flexRender, type RowData } from "@tanstack/react-table";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { messages } from "../../messages";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TableRowHeader,
} from "../../table";
import { SortHeader } from "../columns";
import type { Cell } from "../features";
import { RowActionsMenu, RowContextMenu } from "../row-actions";
import { SkeletonRows } from "../states";
import { type RowsProps, rowLinkColumn, titleColumn } from "./props";

function cellClass<T extends RowData>(cell: Cell<T>) {
  const meta = cell.column.columnDef.meta;
  // Figures at the end of a row line up (the cell kinds in ../cells mark theirs `.num` too).
  return cn(meta?.align === "end" && "num text-right", meta?.className);
}

/**
 * From `md` up: the rows of one page in a table, the header sorting on the server or here. The
 * title column's cells are row headers (`<th scope="row">`), so a screen reader names the row as
 * it moves along it.
 */
export function DesktopRows<T extends RowData>({
  model,
  label,
  actions,
  actionsOf,
  nameOf,
  fresh,
}: RowsProps<T>) {
  const t = useMessages(messages).dataTable;
  const { table, status, rows } = model;
  const title = titleColumn(model);
  const link = rowLinkColumn(model);
  return (
    <Table
      aria-label={label}
      aria-busy={model.busy || status === "pending" || undefined}
      aria-rowcount={model.total !== undefined ? model.total + 1 : -1}
      containerClassName="rounded-lg border border-border"
    >
      <TableHeader>
        {table.getHeaderGroups().map((group) => (
          <TableRow key={group.id} aria-rowindex={1} className="can-hover:hover:bg-transparent">
            {group.headers.map((header) => {
              const sorted = header.column.getIsSorted();
              const meta = header.column.columnDef.meta;
              return (
                <TableHead
                  key={header.id}
                  aria-sort={
                    sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined
                  }
                  className={cn(meta?.align === "end" && "text-right", meta?.className)}
                >
                  {header.isPlaceholder ? null : <SortHeader header={header} />}
                </TableHead>
              );
            })}
            {actions && (
              <TableHead className="w-0">
                <span className="sr-only">{t.actions}</span>
              </TableHead>
            )}
          </TableRow>
        ))}
      </TableHeader>
      <TableBody className={cn(status === "pending" && "pending-in")}>
        {status === "pending" ? (
          <SkeletonRows
            columns={table.getVisibleLeafColumns().map((c) => ({
              id: c.id,
              shape: c.columnDef.meta?.skeleton,
              className: c.columnDef.meta?.className,
            }))}
            rows={model.size}
            actions={actions}
          />
        ) : (
          rows.map((row, i) => {
            const rowActions = actionsOf(row);
            return (
              <RowContextMenu key={row.id} row={row.original} actions={rowActions}>
                <TableRow
                  tabIndex={-1}
                  data-row-id={row.id}
                  data-row-link={link ? "" : undefined}
                  aria-rowindex={model.offset + i + 2}
                  className={cn(
                    link && "relative",
                    fresh.has(row.id) && "row-in",
                    model.busy && "refreshing",
                  )}
                >
                  {row.getVisibleCells().map((cell) => {
                    const Cell = cell.column.id === title ? TableRowHeader : TableCell;
                    return (
                      <Cell
                        key={cell.id}
                        className={cellClass(cell)}
                        data-row-link-cell={cell.column.id === link ? "" : undefined}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </Cell>
                    );
                  })}
                  {actions && (
                    <TableCell className="w-0 text-right">
                      <RowActionsMenu
                        row={row.original}
                        actions={rowActions}
                        rowLabel={nameOf(row)}
                      />
                    </TableCell>
                  )}
                </TableRow>
              </RowContextMenu>
            );
          })
        )}
      </TableBody>
    </Table>
  );
}
