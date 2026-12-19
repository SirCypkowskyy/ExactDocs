/** A day, in milliseconds. */
export const DAY_MS = 86_400_000;

/** The "within" presets of the date filters (the last 24 hours, 7 or 30 days), in milliseconds. */
export const WITHIN_MS = { "24h": DAY_MS, "7d": 7 * DAY_MS, "30d": 30 * DAY_MS } as const;
