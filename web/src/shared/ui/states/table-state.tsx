import type { RowData } from "@tanstack/react-table";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { TableEmpty, TableError, TableNoMatch } from "../data-table/states";
import type { DataTableModel } from "../data-table/use-data-table";
import { failureReason } from "./failure";
import { LoadFailed } from "./load-failed";
import { stateMessages } from "./messages";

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
    return <TableError message={errorMessage} onRetry={model.retry} retryLabel={retryLabel} />;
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

/** Over rows that stayed on screen after a refresh failed: they may be out of date, and why. */
export function RefreshFailed<T extends RowData>({ model }: { model: DataTableModel<T> }) {
  const t = useMessages(stateMessages);
  const language = useLanguage();
  if (model.status !== "ready" || !model.error) return null;
  return (
    <div className="mb-3">
      <LoadFailed onRetry={model.retry}>
        {t.refreshFailed} {failureReason(model.error, language)}
      </LoadFailed>
    </div>
  );
}
