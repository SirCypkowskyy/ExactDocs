import type { ColumnVisibilityState, RowData } from "@tanstack/react-table";
import type { LucideIcon } from "lucide-react";
import type { RefObject } from "react";
import type { ColumnDef, Row, Table } from "../features";
import type { ServerSource } from "../server-pages";
import type { PageSize, TableConfig, TableSearch } from "../table-search";

/* What a table is given (its filters, its query, its options) and the model it gets back. */

/** A faceted filter: a URL parameter whose values are picked from a list. */
export interface TableFilter {
  /** The URL (and API) parameter; in client mode also the column it filters. */
  id: string;
  title: string;
  options: readonly { value: string; label: string; icon?: LucideIcon }[];
  /** Set when the options failed to load: asks for them again. */
  onRetry?: (() => unknown) | undefined;
  /** One value at a time (a date preset) instead of several. */
  single?: boolean;
}

/** Another URL parameter that narrows the list (a library, a version): a chip and Clear all. */
export interface TableParam {
  id: string;
  title: string;
  /** Set the value in mono (an ID, a ref). */
  mono?: boolean;
  /** The value in words for its chip (an account's name for its ID); the value itself if left out. */
  format?: (value: string) => string;
}

/** What client mode needs of a query: a `useQuery` result whose data is the rows. */
export interface ClientQuery<T extends RowData> {
  data: readonly T[] | undefined;
  isPending: boolean;
  isError: boolean;
  /** Why it failed, for a page that explains it (`model.error`). */
  error?: unknown;
  isPlaceholderData?: boolean;
  refetch: () => unknown;
}

interface BaseOptions<T extends RowData> {
  config: TableConfig;
  /** The view as the route parsed it from the URL (`validateSearch`): its filters by name. */
  search: TableSearch;
  columns: ColumnDef<T>[];
  getRowId: (row: T) => string;
  filters?: readonly TableFilter[];
  params?: readonly TableParam[];
  /** Columns hidden until someone shows them in the Columns menu. */
  initialColumnVisibility?: ColumnVisibilityState;
  /**
   * The URL parameter the search box writes, when `q` already belongs to the page (the library
   * page's `q` is its search, so its articles table filters by `filter`). The route hands its
   * value to the table as `search.q`.
   */
  qParam?: string;
}

export type DataTableOptions<T extends RowData> = BaseOptions<T> &
  ({ source: ServerSource<T>; query?: never } | { query: ClientQuery<T>; source?: never });

/** A table inside another page whose URL is not its own: the view lives in the component. */
export type LocalDataTableOptions<T extends RowData> = Omit<BaseOptions<T>, "search" | "qParam"> & {
  /** The whole bounded list (client mode). */
  rows: readonly T[];
};

export interface DataTableModel<T extends RowData> {
  table: Table<T>;
  mode: "server" | "client";
  filters: readonly TableFilter[];
  params: readonly TableParam[];
  /** 1-based. */
  page: number;
  size: PageSize;
  sizes: readonly PageSize[];
  /** Rows that match across every page, once known. */
  total: number | undefined;
  /** At least 1. */
  pageCount: number;
  /** The rows of the shown page. */
  rows: Row<T>[];
  /** How many rows come before the shown page. */
  offset: number;
  status: "pending" | "error" | "ready";
  /** Why the rows failed to load (`status` is "error"), for a page that explains it. */
  error: unknown;
  /** Rows of the previous view stay on screen while the new ones load. */
  busy: boolean;
  /**
   * Pages can be reached in one step (client mode, or a source that pages by offset): numbered
   * jumps and Last are offered.
   */
  canJump: boolean;
  /**
   * The farthest page a jump reaches: `pageCount`, unless the list goes past the API's offset
   * bound (more than 10,000 rows); the pages after it are reached with Next.
   */
  lastJump: number;
  /** Any filter (the search box included) narrows the list. */
  filtered: boolean;
  /** Changes when what the rows answer changes (view, page or size), not on a refresh. */
  viewKey: string;
  q: string | undefined;
  selected: (filter: string) => readonly string[];
  param: (id: string) => string | undefined;
  /** Rows per value of a filter (client mode; the server does not count them). */
  counts: (filter: string) => ReadonlyMap<unknown, number> | undefined;
  setQ: (q: string | undefined) => void;
  setFilter: (filter: string, values: readonly string[]) => void;
  setParam: (id: string, value: string | undefined) => void;
  clearFilters: () => void;
  goTo: (page: number) => void;
  setSize: (size: PageSize) => void;
  retry: () => unknown;
  /** The table's frame: a page change scrolls its top into view. */
  frameRef: RefObject<HTMLDivElement | null>;
}
