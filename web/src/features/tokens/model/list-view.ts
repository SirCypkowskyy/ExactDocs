import {
  parseFacet,
  parseTableSearch,
  type TableSearch,
} from "@/shared/ui/data-table/table-search";
import { RECENT, SOON, TOKEN_EXPIRIES, TOKEN_SCOPES, TOKEN_USES, TOKENS_TABLE } from "../constants";
import type { Token } from "./token";

/*
 * The token table's view state (blocks-map §2.3, API tokens): an account holds at most 50 tokens,
 * so they arrive in one request and are sorted, filtered and paged in the browser. The URL holds
 * the view all the same, so a reload or a shared link shows the same rows.
 */

type TokenScope = (typeof TOKEN_SCOPES)[number];
/** A token's expiry as the filter sorts it ("later": more than a week away). */
type TokenExpiry = (typeof TOKEN_EXPIRIES)[number] | "later";
/** A token's last use as the filter sorts it ("older": more than 30 days ago). */
type TokenUse = (typeof TOKEN_USES)[number] | "older";

interface TokensView extends TableSearch {
  libraries?: TokenScope[] | undefined;
  expires?: (typeof TOKEN_EXPIRIES)[number][] | undefined;
  used?: (typeof TOKEN_USES)[number][] | undefined;
}

/** Anything unknown in a shared or hand-edited URL is dropped. */
export function parseTokensView(search: Record<string, unknown>): TokensView {
  return {
    ...parseTableSearch(search, TOKENS_TABLE),
    libraries: parseFacet(search.libraries, TOKEN_SCOPES),
    expires: parseFacet(search.expires, TOKEN_EXPIRIES),
    used: parseFacet(search.used, TOKEN_USES),
  };
}

export const scopeOf = (token: Token): TokenScope =>
  token.library_ids == null ? "all" : token.library_ids.length > 0 ? "some" : "none";

export function expiryOf(token: Token, now: number): TokenExpiry {
  if (token.expires_at === null) return "never";
  const at = Date.parse(token.expires_at);
  return at <= now ? "expired" : at - now <= SOON ? "soon" : "later";
}

export function lastUseOf(token: Token, now: number): TokenUse {
  if (token.last_used_at === null) return "never";
  return now - Date.parse(token.last_used_at) <= RECENT ? "recent" : "older";
}

/**
 * A time to sort by: a token that never expires or was never used sorts first ascending, as the
 * API sorts them.
 */
export const sortTime = (iso: string | null): number =>
  iso === null ? Number.NEGATIVE_INFINITY : Date.parse(iso);
