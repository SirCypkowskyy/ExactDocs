// What makes a run of screenshots.ts and videos.ts look like every other: a fixed clock, fixed
// token prefixes, no development version. Both get their variables from the Python script of the
// same name.
import type { BrowserContext, Route } from "@playwright/test";

export const env = (name: string) => {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set: run \`just screenshots\` or \`just videos\``);
  return value;
};
const SERVER = env("EXACTDOCS_URL");

// A fixed clock. The server stamps what it does with the real time, so every time the API
// returns from this run is moved to as if the seeding had started at SEEDED_AT, and the browser's
// clock stands three and a half hours later: "3 hours ago", "Nov 2, 2026", on every run.
// In a video (`live`) the clock runs on from there, and what happens during the recording
// happens now: a job started on screen is seconds old.
const STARTED_AT = Date.parse(env("SHOTS_STARTED_AT"));
const SEEDED_AT = Date.parse(env("SHOTS_SEEDED_AT"));
const NOW = SEEDED_AT + 3.5 * 3600_000;
const LIVE_SINCE = Date.now();
const ISO_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})$/;
// A token's prefix is the start of its random secret: each one gets a fixed one from its name.
const TOKEN_PREFIX = /^exd_[A-Za-z0-9_-]+$/;

function fixedPrefix(name: string): string {
  const letters = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
  let hash = 7;
  for (const c of name) hash = (hash * 31 + c.charCodeAt(0)) % 1_000_003;
  const picks = Array.from({ length: 4 }, (_, i) => letters[(hash >> (i * 5)) % letters.length]);
  return `exd_${picks.join("")}`;
}

export function stable(value: unknown, live: boolean): unknown {
  if (typeof value === "string" && ISO_TIME.test(value)) {
    const t = Date.parse(value);
    if (live && t >= LIVE_SINCE) return new Date(t - LIVE_SINCE + NOW).toISOString();
    return t >= STARTED_AT - 60_000 ? new Date(t - STARTED_AT + SEEDED_AT).toISOString() : value;
  }
  if (Array.isArray(value)) return value.map((item) => stable(item, live));
  if (value && typeof value === "object") {
    const entries = Object.entries(value).map(([k, v]) => [k, stable(v, live)] as const);
    const object = Object.fromEntries(entries);
    if (typeof object.prefix === "string" && TOKEN_PREFIX.test(object.prefix)) {
      object.prefix = fixedPrefix(String(object.name));
    }
    return object;
  }
  return value;
}

/** Where Node fetches a request: it knows nothing of the browser's mapping of localhost:3000. */
export const serverUrl = (route: Route) =>
  route.request().url().replace(/^http:\/\/localhost:3000/, SERVER);

export async function stableContext(context: BrowserContext, live = false) {
  if (live) await context.clock.install({ time: NOW + Date.now() - LIVE_SINCE });
  else await context.clock.setFixedTime(NOW);
  await context.route("**/api/v1/**", async (route) => {
    const response = await route.fetch({ url: serverUrl(route) });
    if (!(response.headers()["content-type"] ?? "").startsWith("application/json")) {
      return route.fulfill({ response });
    }
    return route.fulfill({ response, json: stable(await response.json(), live) });
  });
  // The footer shows the version the server reports, which a checkout derives from its commit
  // (0.0.0.post231.dev0+6964a35): without it the footer shows none, the same on every run.
  await context.route("**/api/health", async (route) => {
    const response = await route.fetch({ url: serverUrl(route) });
    if (!(response.headers()["content-type"] ?? "").startsWith("application/json")) {
      return route.fulfill({ response });
    }
    const health = await response.json();
    delete health.version;
    return route.fulfill({ response, json: health });
  });
}
