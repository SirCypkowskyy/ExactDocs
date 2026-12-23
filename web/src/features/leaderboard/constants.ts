import type { TableConfig } from "@/shared/ui/data-table/table-search";

export const STATS_KEY = ["stats"] as const;

export const STAGGER_MS = 30;

export const podiumColumns = "grid min-w-[36rem] grid-cols-10 items-end gap-2 sm:gap-3";

/** A column is 50 px wide on a phone: from here on its count is shortened ("772K", "772 tys."). */
export const COMPACT_FROM = 100_000;

/** Never longer than eight characters, in either language: that is what a column holds. */
export const compact = { notation: "compact", maximumSignificantDigits: 3 } as const;

export const SUBJECTS = ["libraries", "people"] as const;

export const METRICS = ["reads", "searches", "answers"] as const;

export const PERIODS = ["day", "week", "month", "year"] as const;

/** What the page shows when the URL names nothing (never written to the URL). */
export const DEFAULTS = { subject: "libraries", metric: "reads", period: "week" } as const;

/** The columns show the first ten; the table the rest of what the API lists. */
export const TOP = 10;

/** How many entries the page asks for (the API's default; it allows up to 200). */
export const LIMIT = 100;

/** Ranks 11 to 100 in the browser: sorted by rank (the default), name or value. */
export const LEADERBOARD_TABLE: TableConfig = {
  id: "leaderboard",
  sortFields: ["rank", "name", "value"],
  defaultSort: "rank",
  maxRows: LIMIT - TOP,
};
