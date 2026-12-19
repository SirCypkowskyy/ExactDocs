import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import { SEARCH_ALL_KEY } from "@/shared/config/query-keys";
import { getJson, type QueryOf } from "@/shared/lib/http";
import { normalizeQuery } from "@/shared/lib/search-query";
import { SEARCH_LIMIT } from "../constants";
import type { GlobalResults } from "../model/global";

interface GlobalArgs {
  q: string;
  /** `/owner/repo`: narrows the hits; the facet counts stay whole. */
  library: string | undefined;
}

/** Search across the default version of every library. */
export const globalSearchQueryOptions = ({ q, library }: GlobalArgs) => {
  const text = normalizeQuery(q) ?? "";
  return queryOptions({
    // Under BROWSE_KEY, so every import, refresh and delete that invalidates it drops these hits too
    // (that invalidation is the freshness contract).
    queryKey: [...SEARCH_ALL_KEY, text, library ?? ""] as const,
    queryFn: ({ signal }) => {
      const query: QueryOf<"/api/v1/search"> = {
        q: text,
        ...(library && { library: [library] }),
        limit: SEARCH_LIMIT,
      };
      return getJson<GlobalResults>("/v1/search", { signal, query });
    },
    placeholderData: keepPreviousData,
  });
};
