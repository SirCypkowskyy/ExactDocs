/** Most tags the API accepts in one filter, and on one article path by hand (docs/rest-api/articles.md). */
export const MAX_TAGS = 20;

/** Longest value the API reads in a tag filter; anything longer matches nothing. */
export const MAX_TAG_INPUT = 100;

/** Longest tag the API stores (the kernel's `MAX_TAG_LENGTH`). */
export const MAX_TAG_LENGTH = 40;

export const TAG_SHAPE = /^[\p{L}\p{N}][\p{L}\p{N}\p{M}._+-]*$/u;
