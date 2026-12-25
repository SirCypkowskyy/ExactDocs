/** A block longer than this is shown plain: highlighting runs on the main thread. */
export const MAX_BLOCK = 50_000;

/** Total characters highlighted per article; blocks past it stay plain. */
export const MAX_TOTAL = 200_000;

export const ENTITIES: Record<string, string> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
  "&#x27;": "'",
};
