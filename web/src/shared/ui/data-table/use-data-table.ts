import {
  type ColumnFiltersState,
  type ColumnVisibilityState,
  type RowData,
  useTable,
} from "@tanstack/react-table";
import { useMemo, useRef, useState } from "react";
import { READY_QUERY } from "@/shared/config/data-table";
import { type ColumnDef, features } from "./features";
import { clientFeed, usePrefetchNeighbours, useServerFeed } from "./model/feed";
import type {
  DataTableModel,
  DataTableOptions,
  LocalDataTableOptions,
  TableFilter,
} from "./model/types";
import {
  isFiltered,
  paramOf,
  patched,
  sizeParam,
  sortWriter,
  useClampPage,
  useWriteSearch,
  viewSetters,
  type Write,
} from "./model/view";
import { lastJumpPage } from "./server-pages";
import { pageOf, parseTableSearch, sizesFor, sortingOf, valuesOf } from "./table-search";

/*
 * DataTable v2's state (blocks-map §2.2): one hook for both modes.
 *
 * - Server mode (`source`): the API sorts, filters and pages; the hook shows one numbered page
 *   (server-pages.ts: by offset, a page is one request) and fetches the pages on either side
 *   ahead, so Previous and Next are instant.
 * - Client mode (`query`): a bounded list arrives in one request; TanStack sorts, filters, pages
 *   and counts the facets in the browser.
 *
 * Either way the view lives in the URL (table-search.ts): `q`, the filters, `sort`, `page`,
 * `size`. A new filter, sort or size goes back to page 1; the URL wins over the size remembered in
 * this browser. A filterable column is one the server filters (no client filter over one server
 * page: it would hide rows silently), a sortable one one the API sorts.
 */

export type {
  ClientQuery,
  DataTableModel,
  DataTableOptions,
  LocalDataTableOptions,
  TableFilter,
  TableParam,
} from "./model/types";

const columnId = <T extends RowData>(c: ColumnDef<T>): string | undefined =>
  c.id ?? ("accessorKey" in c && typeof c.accessorKey === "string" ? c.accessorKey : undefined);

const NONE: readonly never[] = [];

/** Client mode: a facet column filters by "any of these values" unless it says otherwise. */
function useTableColumns<T extends RowData>(
  mode: "server" | "client",
  columns: ColumnDef<T>[],
  filters: readonly TableFilter[],
) {
  const filterIds = useMemo(() => new Set(filters.map((f) => f.id)), [filters]);
  const shaped = useMemo(() => {
    if (mode === "server") return columns;
    return columns.map((c) => {
      const id = columnId(c);
      return id && filterIds.has(id) && !c.filterFn
        ? ({ ...c, filterFn: "arrHas" } as ColumnDef<T>)
        : c;
    });
  }, [mode, columns, filterIds]);
  const ids = useMemo(() => new Set(shaped.map(columnId)), [shaped]);
  return { columns: shaped, columnIds: ids };
}

/**
 * Client mode sorts, filters, pages and counts facets in the browser (the row models in
 * `features`); server mode leaves all of it to the API and only says how many rows there are.
 */
const rowCountOf = (server: boolean, total: number | undefined) =>
  server ? { rowCount: total ?? -1 } : {};

export function useDataTable<T extends RowData>(options: DataTableOptions<T>): DataTableModel<T> {
  return useTableModel(options, useWriteSearch());
}

/**
 * A client-mode table shown inside another page (a job's problems on the add page or in a
 * library's settings), where the URL already belongs to that page and its own table: the view
 * (`q`, filters, sort, page, size) lives in the component. Everything else is the kit's: the same
 * toolbar, faceted filters, pagination and states.
 */
export function useLocalDataTable<T extends RowData>({
  rows,
  ...options
}: LocalDataTableOptions<T>): DataTableModel<T> {
  const [raw, setRaw] = useState<Record<string, unknown>>({});
  const search = { ...raw, ...parseTableSearch(raw, options.config) };
  return useTableModel(
    { ...options, search, query: { data: rows, ...READY_QUERY } },
    (patch, keep) => setRaw((prev) => patched(prev, patch, keep)),
  );
}

function useTableModel<T extends RowData>(
  options: DataTableOptions<T>,
  write: Write,
): DataTableModel<T> {
  const { config, search, getRowId, source } = options;
  const values = search as Readonly<Record<string, unknown>>;
  const filters = options.filters ?? NONE;
  const params = options.params ?? NONE;
  const server = source !== undefined;
  const mode = server ? "server" : "client";
  const { page, size } = pageOf(search, config);
  const frameRef = useRef<HTMLDivElement | null>(null);
  const [columnVisibility, setColumnVisibility] = useState<ColumnVisibilityState>(
    options.initialColumnVisibility ?? {},
  );

  const selected = (id: string) => valuesOf(values[id]);
  const sorting = sortingOf(search.sort ?? config.defaultSort);
  const filterKey = JSON.stringify(filters.map((f) => [f.id, selected(f.id)]));

  // Server mode: one numbered page, its neighbours fetched ahead. Client mode: the whole list.
  const serverFeed = useServerFeed(source, page, size);
  const feed = server ? serverFeed : clientFeed(options.query);

  const { columns, columnIds } = useTableColumns(mode, options.columns, filters);
  const columnFilters: ColumnFiltersState = useMemo(
    () =>
      (JSON.parse(filterKey) as [string, string[]][])
        .filter(([id, values]) => values.length > 0 && columnIds.has(id))
        .map(([id, value]) => ({ id, value })),
    [filterKey, columnIds],
  );

  const rows = feed.rows;
  const data = useMemo(() => (rows ?? []) as T[], [rows]);

  // The view lives in the URL: never let the table reset it on its own (a reset on new data would
  // be a state update per render, and a URL write).
  const table = useTable({
    features,
    data,
    columns,
    getRowId,
    ...rowCountOf(server, serverFeed.total),
    manualSorting: server,
    manualFiltering: server,
    manualPagination: server,
    autoResetAll: false,
    enableSortingRemoval: true,
    state: {
      sorting,
      columnVisibility,
      columnFilters,
      globalFilter: search.q ?? "",
      pagination: { pageIndex: page - 1, pageSize: size },
    },
    onSortingChange: sortWriter(write, sorting, config.defaultSort),
    onColumnVisibilityChange: setColumnVisibility,
  });

  // The client knows its total once the rows are in: the rows left after its filters.
  const total = server ? serverFeed.total : rows && table.getFilteredRowModel().rows.length;
  const pageCount = Math.max(1, Math.ceil((total ?? 0) / size));

  const goTo = (next: number) => {
    const target = Math.min(Math.max(1, Math.round(next)), pageCount);
    write({ page: target > 1 ? target : undefined, size: sizeParam(size) }, true);
  };
  useClampPage(feed.status === "ready" && total !== undefined, page, pageCount, goTo);
  usePrefetchNeighbours(source, serverFeed.loaded, page, pageCount, size);

  return {
    table,
    mode,
    filters,
    params,
    page,
    size,
    sizes: sizesFor(config),
    total,
    pageCount,
    rows: table.getRowModel().rows,
    offset: (page - 1) * size,
    status: feed.status,
    error: feed.error,
    busy: feed.busy,
    canJump: !server || source.paging === "offset",
    lastJump: server ? Math.min(pageCount, lastJumpPage(source, size)) : pageCount,
    filtered: isFiltered(values, filters, params),
    viewKey: JSON.stringify([source?.key, search.q, filterKey, search.sort, page, size]),
    q: search.q,
    selected,
    param: (id) => paramOf(values, id),
    counts: (id) =>
      columnIds.has(id) && !server ? table.getColumn(id)?.getFacetedUniqueValues() : undefined,
    ...viewSetters(write, config, size, filters, params, options.qParam),
    goTo,
    retry: feed.retry,
    frameRef,
  };
}
