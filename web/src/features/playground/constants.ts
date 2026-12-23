import { Combine, type LucideIcon, Waypoints, WholeWord } from "lucide-react";
import type { PlaygroundMode } from "./model/playground";

/** The code of the error thrown when the stream closes before its `answer` event. */
export const STREAM_ENDED = "stream_ended";

export const RESULT_LIMIT = 20;

/** Each mode by its icon: keywords, vectors, both. */
export const MODE_ICONS: Record<PlaygroundMode, LucideIcon> = {
  bm25: WholeWord,
  vector: Waypoints,
  hybrid: Combine,
};

/** A result in a ruled list (the rules come from the list, as in search): no card around each. */
export const resultCard = "py-4";

export const resultList = "divide-y divide-rule";

export const SKELETON_HITS = [
  ["w-32", "w-56", "w-64"],
  ["w-40", "w-48", "w-52"],
  ["w-28", "w-60", "w-44"],
] as const;

export const scoreFormat = { minimumFractionDigits: 4, maximumFractionDigits: 4 } as const;

/** The retrieval modes a search across libraries can run in. */
export const PLAYGROUND_MODES = ["bm25", "vector", "hybrid"] as const;

/** The agent writes an answer instead of ranking chunks; it is not a retrieval mode. */
export const AGENT = "agent" as const;

/** An empty result names the libraries it searched up to this many, then counts them. */
export const NAMED_LIBRARIES = 3;
