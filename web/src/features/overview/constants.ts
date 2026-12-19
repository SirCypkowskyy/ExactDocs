import type { JobState, OverviewDays } from "./model/overview";

export const OVERVIEW_KEY = ["overview"] as const;

/** Stop walking after this many pages (40,000 libraries): the tile then counts what it read. */
export const MAX_LIBRARY_PAGES = 200;

/** How many libraries are listed under "needs attention" before "and N more". */
export const FAILING_SHOWN = 5;

export const AXIS = { fill: "var(--muted-foreground)", fontSize: 12 } as const;

export const attentionRow = "flex flex-wrap items-center gap-x-3 gap-y-2 py-3";

export const attentionLink =
  "inline-flex min-h-11 items-center gap-1 rounded-sm text-body font-medium underline-offset-4 outline-none fine:min-h-0 focus-visible:ring-2 focus-visible:ring-ring can-hover:hover:underline";

/** Job states in their own colours (DESIGN.md, Charts: state series use the state tokens). */
export const STATE_COLOURS: Record<JobState, string> = {
  succeeded: "var(--positive)",
  failed: "var(--destructive)",
  running: "var(--route)",
  queued: "var(--chart-series)",
  cancelled: "var(--border)",
};

export const tilesGrid = "grid gap-3 sm:grid-cols-2 xl:grid-cols-4";

/** The chart ranges the page offers, in days. */
export const OVERVIEW_DAYS = [7, 30, 90] as const;

/** The range shown when the URL names none (it is never written to the URL). */
export const DEFAULT_DAYS: OverviewDays = 30;

export const JOB_STATES = ["succeeded", "failed", "running", "queued", "cancelled"] as const;
