/** A block longer than this is shown plain. */
export const MAX_BLOCK = 50_000;

/** Milliseconds one block may take, without loading its grammar; ordinary code takes a few. */
export const TIME_LIMIT = 2000;

/** Total characters highlighted per article; blocks past it stay plain. */
export const MAX_TOTAL = 200_000;

export const ENTITIES: Record<string, string> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
  "&#x27;": "'",
};
