import type { RowData } from "@tanstack/react-table";
import { useState } from "react";
import { usePhoneLayout } from "@/shared/lib/use-media-query";
import { RefreshFailed, stateOf, type TableStates } from "../states/table-state";
import type { RowActions } from "./row-actions";
import { DesktopRows } from "./rows/desktop";
import { PhoneRows } from "./rows/phone";
import type { RowsProps } from "./rows/props";
import type { DataTableModel } from "./use-data-table";

/*
 * DataTable v2 (blocks-map §2.2), after the free shadcnblocks Data Table 1 (`data-table1`) for its
 * structure and Data Table 4 (`data-table4`) for the horizontal scroll, on the shadcn/ui table
 * primitives. The rows of one page in a hairline frame, its states in the same place; below `md`
 * each row is a card (title, two or three meta cells by `meta.priority`, the kebab on the right).
 *
 * Page changes swap rows at once; only rows that arrive while a page is shown (a polled list) fade
 * in (`row-in`). `aria-rowcount` and `aria-rowindex` place the page within the whole list.
 */

interface DataTableProps<T extends RowData> extends TableStates {
  model: DataTableModel<T>;
  /** The table's accessible name (usually the page title). */
  label: string;
  /** One list for the row's kebab and its context menu. */
  rowActions?: RowActions<T>;
  /** Names a row for its kebab ("More actions for …"); the row ID otherwise. */
  rowLabel?: (row: T) => string;
}

/** Rows that arrived while the same page was shown (a refresh), so they can fade in. */
function useFreshRows(viewKey: string, ids: readonly string[], busy: boolean): ReadonlySet<string> {
  const idsKey = ids.join("\n");
  const [seen, setSeen] = useState({
    viewKey,
    idsKey,
    fresh: new Set<string>() as ReadonlySet<string>,
  });
  if (!busy && (seen.viewKey !== viewKey || seen.idsKey !== idsKey)) {
    const before = new Set(seen.idsKey.split("\n"));
    const fresh =
      seen.viewKey === viewKey ? new Set(ids.filter((id) => !before.has(id))) : new Set<string>();
    setSeen({ viewKey, idsKey, fresh });
    return fresh;
  }
  return seen.fresh;
}

export function DataTable<T extends RowData>({
  model,
  label,
  rowActions,
  rowLabel,
  ...states
}: DataTableProps<T>) {
  const phone = usePhoneLayout();
  const fresh = useFreshRows(
    model.viewKey,
    model.rows.map((r) => r.id),
    model.busy || model.status !== "ready",
  );
  const rows: RowsProps<T> = {
    model,
    label,
    actions: Boolean(rowActions),
    actionsOf: (row) => rowActions?.(row.original) ?? [],
    nameOf: (row) => rowLabel?.(row.original) ?? row.id,
    fresh,
  };
  return (
    <div ref={model.frameRef} className="scroll-mt-20">
      <RefreshFailed model={model} />
      {stateOf(model, states) ?? (phone ? <PhoneRows {...rows} /> : <DesktopRows {...rows} />)}
    </div>
  );
}
