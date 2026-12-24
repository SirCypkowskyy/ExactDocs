import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RowData } from "@tanstack/react-table";
import { useEffect, useEffectEvent } from "react";
import { NO_SOURCE } from "@/shared/config/data-table";
import { pageQueryOptions, type ServerSource } from "../server-pages";
import type { PageSize } from "../table-search";
import type { ClientQuery, DataTableModel } from "./types";

/* Where a table's rows come from: a page of the API, or a whole list from one query. */

type Status = DataTableModel<RowData>["status"];

/** Loaded, failed, or still on its way (no rows yet). */
const statusOf = (data: unknown, isError: boolean | undefined): Status =>
  data ? "ready" : isError ? "error" : "pending";

/** Server mode: the pages on either side, fetched while the reader looks at this one. */
export function usePrefetchNeighbours<T extends RowData>(
  source: ServerSource<T> | undefined,
  loaded: boolean,
  page: number,
  pageCount: number,
  size: PageSize,
) {
  const client = useQueryClient();
  const neighbours =
    source && loaded
      ? [page + 1, page - 1]
          .filter((n) => n >= 1 && n <= pageCount)
          .map((n) => pageQueryOptions(source, n, size))
      : [];
  const neighboursKey = JSON.stringify(neighbours.map((n) => n.queryKey));
  const prefetch = useEffectEvent(() => {
    for (const neighbour of neighbours) {
      if (client.getQueryData(neighbour.queryKey) === undefined) {
        void client.prefetchQuery(neighbour);
      }
    }
  });
  useEffect(() => {
    if (neighboursKey !== "[]") prefetch();
  }, [neighboursKey]);
}

/** Where the rows come from, the same shape in both modes. */
interface Feed<T extends RowData> {
  rows: readonly T[] | undefined;
  status: Status;
  error: unknown;
  /** Rows of the previous view are shown while the new ones load. */
  busy: boolean;
  retry: () => unknown;
}

/** Server mode: one numbered page of the source (idle without one). */
export function useServerFeed<T extends RowData>(
  source: ServerSource<T> | undefined,
  page: number,
  size: PageSize,
) {
  const query = useQuery({
    ...pageQueryOptions((source ?? NO_SOURCE) as ServerSource<T>, page, size),
    enabled: Boolean(source),
  });
  const feed: Feed<T> & { total: number | undefined; loaded: boolean } = {
    rows: query.data?.rows,
    total: query.data?.total,
    status: statusOf(query.data, query.isError),
    error: query.error ?? undefined,
    busy: Boolean(query.isPlaceholderData),
    retry: () => query.refetch(),
    loaded: Boolean(query.data) && !query.isPlaceholderData,
  };
  return feed;
}

/** Client mode: the whole bounded list from one query. */
export const clientFeed = <T extends RowData>(query: ClientQuery<T> | undefined): Feed<T> => ({
  rows: query?.data,
  status: statusOf(query?.data, query?.isError),
  error: query?.isError ? query.error : undefined,
  busy: Boolean(query?.isPlaceholderData),
  retry: () => query?.refetch(),
});
