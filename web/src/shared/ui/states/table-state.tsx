import type { RowData } from "@tanstack/react-table";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { TableEmpty, TableError, TableNoMatch } from "../data-table/states";
import type { DataTableModel } from "../data-table/use-data-table";
import { OutOfDate } from "./load-failed";

/** What a table says instead of rows. */
export interface TableStates {
  /** Nothing to list yet (no filter): what the list is for and how to fill it. */
  empty?: { icon?: LucideIcon; title: ReactNode; body?: ReactNode; action?: ReactNode };
  /** Filters that match nothing (default: "Nothing matches these filters."). */
  noMatch?: { title: ReactNode; body?: ReactNode };
  /** The sentence when the list fails to load. */
  errorMessage?: ReactNode;
  /** The retry button's label when the default "Try again" would be ambiguous on the page. */
  retryLabel?: ReactNode;
}

/** The filters that narrow the list, in the words of the toolbar's chips. */
function narrowedBy<T extends RowData>(model: DataTableModel<T>): string[] {
  const filters = model.filters.map((filter) => ({
    title: filter.title,
    value: model
      .selected(filter.id)
      .map((v) => filter.options.find((o) => o.value === v)?.label ?? v)
      .join(", "),
  }));
  const params = model.params.map((param) => {
    const value = model.param(param.id);
    return { title: param.title, value: value && (param.format?.(value) ?? value) };
  });
  return [...filters, ...params].filter((f) => f.value).map((f) => `${f.title}: ${f.value}`);
}

/** The frame's message instead of rows: the list failed, is empty, or nothing matches. */
export function stateOf<T extends RowData>(
  model: DataTableModel<T>,
  { empty, noMatch, errorMessage, retryLabel }: TableStates,
): ReactNode {
  if (model.status === "error") {
    return (
      <TableError
        message={errorMessage}
        query={{ error: model.error, refetch: model.retry }}
        retryLabel={retryLabel}
      />
    );
  }
  if (model.status !== "ready" || model.rows.length > 0 || model.busy) return null;
  if (model.filtered) {
    return (
      <TableNoMatch
        title={noMatch?.title}
        q={model.q}
        filters={narrowedBy(model)}
        onClear={model.clearFilters}
      >
        {noMatch?.body}
      </TableNoMatch>
    );
  }
  return (
    <TableEmpty
      {...(empty?.icon && { icon: empty.icon })}
      title={empty?.title}
      action={empty?.action}
    >
      {empty?.body}
    </TableEmpty>
  );
}

/** The table's own `OutOfDate`: its rows stayed after a refresh failed. */
export function RefreshFailed<T extends RowData>({ model }: { model: DataTableModel<T> }) {
  const isRefetchError = model.status === "ready" && Boolean(model.error);
  return <OutOfDate query={{ isRefetchError, error: model.error, refetch: model.retry }} />;
}
