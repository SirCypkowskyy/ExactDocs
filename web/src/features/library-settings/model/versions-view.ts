import { WITHIN_MS } from "@/shared/config/time";
import {
  parseChoice,
  parseFacet,
  parseTableSearch,
  type TableSearch,
} from "@/shared/ui/data-table/table-search";
import { IMPORTED_WITHIN, REF_KINDS, VERSION_ORIGINS, VERSIONS_TABLE } from "../constants";

/* The versions table's view: what the settings URL holds and what `GET .../versions` is asked for. */

type RefKind = (typeof REF_KINDS)[number];
type VersionOrigin = (typeof VERSION_ORIGINS)[number];
type ImportedWithin = (typeof IMPORTED_WITHIN)[number];

export interface VersionsView extends TableSearch {
  kind?: RefKind[] | undefined;
  origin?: VersionOrigin[] | undefined;
  imported?: ImportedWithin | undefined;
}

/** Anything unknown in a shared or hand-edited URL is dropped, never sent to the API. */
export const parseVersionsView = (search: Record<string, unknown>): VersionsView => ({
  ...parseTableSearch(search, VERSIONS_TABLE),
  kind: parseFacet(search.kind, REF_KINDS),
  origin: parseFacet(search.origin, VERSION_ORIGINS),
  imported: parseChoice(search.imported, IMPORTED_WITHIN),
});

/** What `GET .../versions` filters and sorts by: the view without its page and size. */
interface VersionsFilters {
  q?: string;
  kind?: readonly string[];
  origin?: readonly string[];
  imported_after?: string;
  sort?: string;
}

/**
 * The view's filters for the API. An "imported within" preset counts back from `now` rounded down
 * to the minute, so every render within a minute asks for the same thing.
 */
export function versionsFilters(view: VersionsView, now: number): VersionsFilters {
  const minute = Math.floor(now / 60_000) * 60_000;
  return {
    ...(view.q && { q: view.q }),
    ...(view.kind && { kind: view.kind }),
    ...(view.origin && { origin: view.origin }),
    ...(view.imported && {
      imported_after: new Date(minute - WITHIN_MS[view.imported]).toISOString(),
    }),
    ...(view.sort && { sort: view.sort }),
  };
}

/** The query string of `GET /v1/libraries/{owner}/{repo}/versions` for some filters and one request. */
export function versionsParams(
  filters: VersionsFilters,
  limit: number,
  cursor?: string | null,
  offset?: number,
): string {
  const p = new URLSearchParams({ limit: String(limit) });
  if (filters.q) p.set("q", filters.q);
  for (const kind of filters.kind ?? []) p.append("kind", kind);
  for (const origin of filters.origin ?? []) p.append("origin", origin);
  if (filters.imported_after) p.set("imported_after", filters.imported_after);
  if (filters.sort) p.set("sort", filters.sort);
  // A page by offset (0 to 10000) or after a cursor, never both (422 `cursor_with_offset`).
  if (offset !== undefined) p.set("offset", String(offset));
  else if (cursor) p.set("cursor", cursor);
  return p.toString();
}
