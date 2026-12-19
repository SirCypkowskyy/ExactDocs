/** One screen of hits; the API allows 50. */
export const SEARCH_LIMIT = 20;

export const GLOBAL_INPUT_ID = "global-search-input";

export const GLOBAL_RESULTS_ID = "global-search-results";

export const DEBOUNCE_MS = 300;

/** Chips shown before "+N more"; the selected library always stays visible. */
export const VISIBLE_FACETS = 8;

export const facetChip =
  "inline-flex h-11 max-w-full min-w-0 cursor-pointer items-center gap-2 rounded-md px-3 text-body outline-none transition-[background-color,scale] duration-(--dur-fast) focus-visible:ring-2 focus-visible:ring-ring motion-safe:active:scale-[0.97] lg:h-9 lg:w-full lg:justify-between";

export const inlineCode = "rounded-[3px] bg-code px-0.5 font-mono text-mono";

export const INPUT_ID = "search-input";

export const RESULTS_ID = "search-results";

export const matchModeButton =
  "h-11 cursor-pointer px-3 text-small font-medium outline-none transition-[color,background-color,scale] duration-(--dur-fast) ease-(--ease-out) motion-safe:active:scale-[0.97] focus-visible:z-10 focus-visible:ring-2 focus-visible:ring-ring lg:h-7";

export const CALLOUT = /^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION|DANGER)\]\s*/i;

export const TABLE_RULE = /^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
