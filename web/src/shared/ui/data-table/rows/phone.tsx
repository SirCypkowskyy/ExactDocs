import { flexRender, type RowData } from "@tanstack/react-table";
import { cn } from "@/shared/lib/utils";
import { Skeleton } from "../../skeleton";
import { columnLabel } from "../columns";
import { RowActionsMenu, RowContextMenu } from "../row-actions";
import { type RowsProps, rowLinkColumn, titleColumn } from "./props";

/** Below `md`: cards once the rows are here, two-line placeholders until then. */
export function PhoneRows<T extends RowData>(props: RowsProps<T>) {
  if (props.model.status === "ready") return <Cards {...props} />;
  return (
    <ul
      aria-hidden="true"
      className="pending-in divide-y divide-rule rounded-lg border border-border"
    >
      {Array.from({ length: Math.min(props.model.size, 20) }, (_, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: placeholders have no identity
        <li key={i} className="flex flex-col gap-2 px-4 py-3">
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-3 w-1/2" />
        </li>
      ))}
    </ul>
  );
}

/** Below `md`: each row a card, its title cell first, its meta cells under it, the kebab on the right. */
function Cards<T extends RowData>({ model, label, actionsOf, nameOf, fresh }: RowsProps<T>) {
  const visible = model.table.getVisibleLeafColumns();
  const title = titleColumn(model);
  const link = rowLinkColumn(model);
  const meta = visible
    .filter((c) => c.columnDef.meta?.priority === 2 || c.columnDef.meta?.priority === 3)
    .sort((a, b) => (a.columnDef.meta?.priority ?? 0) - (b.columnDef.meta?.priority ?? 0))
    .map((c) => c.id);
  return (
    <ul
      aria-label={label}
      aria-busy={model.busy || undefined}
      className="divide-y divide-rule rounded-lg border border-border"
    >
      {model.rows.map((row) => {
        const actions = actionsOf(row);
        const cells = new Map(row.getVisibleCells().map((cell) => [cell.column.id, cell]));
        const head = title ? cells.get(title) : undefined;
        return (
          <RowContextMenu key={row.id} row={row.original} actions={actions}>
            <li
              tabIndex={-1}
              data-row-id={row.id}
              data-row-link={link ? "" : undefined}
              className={cn(
                "flex items-start gap-3 px-4 py-3 outline-none focus-visible:bg-raised",
                link &&
                  "relative transition-colors duration-(--dur-fast) first:rounded-t-lg last:rounded-b-lg can-hover:hover:bg-raised",
                fresh.has(row.id) && "row-in",
                model.busy && "refreshing",
              )}
            >
              <div className="min-w-0 flex-1">
                {head && (
                  <div
                    className="min-w-0 font-medium"
                    data-row-link-cell={head.column.id === link ? "" : undefined}
                  >
                    {flexRender(head.column.columnDef.cell, head.getContext())}
                  </div>
                )}
                {meta.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-small text-muted-foreground">
                    {meta.map((id) => {
                      const cell = cells.get(id);
                      if (!cell) return null;
                      return (
                        <span
                          key={id}
                          className="inline-flex min-w-0 items-center"
                          data-row-link-cell={id === link ? "" : undefined}
                        >
                          <span className="sr-only">{columnLabel(cell.column)}: </span>
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </span>
                      );
                    })}
                  </div>
                )}
              </div>
              <RowActionsMenu row={row.original} actions={actions} rowLabel={nameOf(row)} />
            </li>
          </RowContextMenu>
        );
      })}
    </ul>
  );
}
