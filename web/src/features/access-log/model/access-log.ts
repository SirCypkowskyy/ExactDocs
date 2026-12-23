import { WITHIN_MS } from "@/shared/config/time";
import type { components } from "@/shared/lib/api-schema";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language } from "@/shared/lib/i18n";
import { textParam } from "@/shared/lib/list-sort";
import { ruleText } from "@/shared/lib/role-rules";
import {
  parseFacet,
  parseTableSearch,
  type TableConfig,
  type TableSearch,
} from "@/shared/ui/data-table/table-search";
import { failureReason } from "@/shared/ui/states/failure";
import {
  ACCESS_LOG_TABLE,
  CHANGES,
  DAY_PATTERN,
  LIBRARY_ACCESS_LOG_TABLE,
  LIBRARY_ID,
  WHEN_PRESETS,
} from "../constants";
import { messages } from "../messages";

export type AccessEvent = components["schemas"]["AccessEventSummary"];
export type AccessLogPage = components["schemas"]["AccessLogPage"];
export type Change = AccessEvent["change"];

type WhenPreset = (typeof WHEN_PRESETS)[number];
/** A custom range of days, either end open: `2026-11-01..2026-11-20`, `2026-11-01..`, `..2026-11-20`. */
type DayRange = { from?: string | undefined; to?: string | undefined };

/** A calendar day `YYYY-MM-DD` that exists (no 31 November). */
function isDay(text: string): boolean {
  if (!DAY_PATTERN.test(text)) return false;
  const [y = 0, m = 0, d = 0] = text.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  return date.getFullYear() === y && date.getMonth() === m - 1 && date.getDate() === d;
}

/** A custom range from the URL's `when`: real days, at least one end, the start not after the end. */
export function parseRange(value: string): DayRange | undefined {
  const match = /^([^.]*)\.\.([^.]*)$/.exec(value);
  if (!match) return undefined;
  const [, from = "", to = ""] = match;
  if (!from && !to) return undefined;
  if ((from && !isDay(from)) || (to && !isDay(to))) return undefined;
  if (from && to && from > to) return undefined;
  return { ...(from && { from }), ...(to && { to }) };
}

type ListMessages = (typeof messages)["en"]["list"];

const dayFormats = new Map<Language, Intl.DateTimeFormat>();

/** "Nov 1, 2026" ("1 lis 2026"): a day of the range, as this browser's calendar names it. */
function formatDay(day: string, language: Language): string {
  let format = dayFormats.get(language);
  if (!format) {
    format = new Intl.DateTimeFormat(language, { dateStyle: "medium" });
    dayFormats.set(language, format);
  }
  const [y = 0, m = 0, d = 0] = day.split("-").map(Number);
  return format.format(new Date(y, m - 1, d));
}

/** A custom range in words: "Nov 1, 2026 – Nov 20, 2026", "From Nov 1, 2026", "Until …". */
export function rangeLabel({ from, to }: DayRange, t: ListMessages, language: Language): string {
  if (from && to) return t.range(formatDay(from, language), formatDay(to, language));
  if (from) return t.since(formatDay(from, language));
  return t.until(formatDay(to ?? "", language));
}

/** A range as the URL writes it. */
export const rangeParam = ({ from, to }: DayRange) => `${from ?? ""}..${to ?? ""}`;

/**
 * What the URL holds: the sort, the changes to show, who made them (`actor`), whom they were
 * about (`subject`), when (`when`: a preset or a custom range), (operators' log) one library,
 * the page and its size.
 */
export interface AccessLogView extends TableSearch {
  change?: Change[] | undefined;
  library?: string | undefined;
  actor?: string | undefined;
  subject?: string | undefined;
  when?: WhenPreset | string | undefined;
}

/** A name from the URL: a username, an account ID, a group (a bare number arrives parsed). */
const nameParam = (value: unknown) => textParam(typeof value === "number" ? String(value) : value);

/** A preset, or a custom range that holds. */
function parseWhen(value: unknown): string | undefined {
  if (typeof value !== "string") return undefined;
  const text = value.trim();
  if ((WHEN_PRESETS as readonly string[]).includes(text)) return text;
  const range = parseRange(text);
  return range && rangeParam(range);
}

/** What both logs read from the URL. */
function parseCommon(search: Record<string, unknown>, config: TableConfig): AccessLogView {
  // The log has no text filter: `q` is not kept.
  const { sort, page, size } = parseTableSearch(search, config);
  return {
    sort,
    page,
    size,
    change: parseFacet(search.change, CHANGES),
    actor: nameParam(search.actor),
    subject: nameParam(search.subject),
    when: parseWhen(search.when),
  };
}

/** Anything unknown in a shared or hand-edited URL is dropped, never sent to the API. */
export function parseAccessLogView(search: Record<string, unknown>): AccessLogView {
  const library = typeof search.library === "string" ? search.library.trim() : "";
  return {
    ...parseCommon(search, ACCESS_LOG_TABLE),
    library: LIBRARY_ID.test(library) ? library : undefined,
  };
}

/** A library's own log: no library filter, and no sort by library. */
export function parseLibraryAccessLogView(search: Record<string, unknown>): AccessLogView {
  return parseCommon(search, LIBRARY_ACCESS_LOG_TABLE);
}

/** Whether a library ID typed into the operators' filter is one the API accepts. */
export const isLibraryId = (text: string) => LIBRARY_ID.test(text.trim());

/** What `GET .../access-log` filters and sorts by: the view without its page and size. */
interface AccessLogFilters {
  sort?: string;
  change?: readonly string[];
  library?: string;
  actor?: string;
  subject?: string;
  /** The preset or range itself, so the key of a page stays the same while time passes. */
  when?: string;
}

/** The start of a day in this browser's time zone, as the API reads it (UTC). */
const startOf = (day: string, plusDays = 0) => {
  const [y = 0, m = 0, d = 0] = day.split("-").map(Number);
  return new Date(y, m - 1, d + plusDays).toISOString();
};

/**
 * The time bounds of `when`. A preset counts back from `now` rounded down to the minute; a custom
 * range runs from the start of its first day
 * (`at_after`, included) to the start of the day after its last (`at_before`, excluded), in this
 * browser's time zone.
 */
export function whenBounds(
  when: string | undefined,
  now: number,
): { at_after?: string; at_before?: string } {
  if (!when) return {};
  if (when in WITHIN_MS) {
    const minute = Math.floor(now / 60_000) * 60_000;
    return { at_after: new Date(minute - WITHIN_MS[when as WhenPreset]).toISOString() };
  }
  const range = parseRange(when);
  return {
    ...(range?.from && { at_after: startOf(range.from) }),
    ...(range?.to && { at_before: startOf(range.to, 1) }),
  };
}

export const accessLogFilters = (view: AccessLogView): AccessLogFilters => ({
  ...(view.sort && { sort: view.sort }),
  ...(view.change && { change: view.change }),
  ...(view.library && { library: view.library }),
  ...(view.actor && { actor: view.actor }),
  ...(view.subject && { subject: view.subject }),
  ...(view.when && { when: view.when }),
});

/** The query string of `GET .../access-log` for some filters and one request's page, as of now. */
export function accessLogParams(
  filters: AccessLogFilters,
  limit: number,
  cursor?: string | null,
  offset?: number,
): string {
  const p = new URLSearchParams({ limit: String(limit) });
  if (filters.sort) p.set("sort", filters.sort);
  for (const change of filters.change ?? []) p.append("change", change);
  if (filters.library) p.set("library", filters.library);
  if (filters.actor) p.set("actor", filters.actor);
  if (filters.subject) p.set("subject", filters.subject);
  const { at_after, at_before } = whenBounds(filters.when, Date.now());
  if (at_after) p.set("at_after", at_after);
  if (at_before) p.set("at_before", at_before);
  // A page by offset (0 to 10000) or after a cursor, never both (422 `cursor_with_offset`). A
  // cursor is made for one sort (another is 422 `invalid_cursor`): the sort is part of the
  // source's key, so a new sort starts again from the first page.
  if (offset !== undefined) p.set("offset", String(offset));
  else if (cursor) p.set("cursor", cursor);
  return p.toString();
}

/**
 * One part of an event's sentence: plain words, or a name set apart (a person, a group, a role).
 * `key` is unique within the sentence.
 */
type Part = { key: string; text: string; kind?: "person" | "group" | "role" };

/**
 * The event as a sentence, split so names and roles can be set apart:
 * "alice gave bob the viewer role", "alice changed bob from viewer to contributor".
 */
export function describeEvent(event: AccessEvent, language: Language = currentLanguage()): Part[] {
  const t = messages[language].sentence;
  // Words a language does without (English needs no "user" before a name) leave no part.
  const words = (key: string, text: string): Part[] => (text ? [{ key, text }] : []);
  const actor: Part[] = event.actor
    ? [...words("actor-before", t.actorBefore), { key: "actor", text: event.actor, kind: "person" }]
    : [{ key: "actor", text: t.instance }];
  const subject: Part[] =
    event.kind === "group"
      ? [
          ...words("the-group", t.theGroup),
          { key: "subject", text: event.subject ?? "", kind: "group" },
        ]
      : [
          ...words("the-user", t.theUser),
          { key: "subject", text: event.subject ?? "", kind: "person" },
        ];
  const roleName = (role: string) => t.roles[role] ?? role;
  const role: Part = { key: "role", text: roleName(event.role ?? ""), kind: "role" };
  switch (event.change) {
    case "rule_added":
    case "rule_removed":
      return [
        ...actor,
        ...words("verb", event.change === "rule_added" ? t.ruleAdded : t.ruleRemoved),
        { key: "rule", text: event.rule ? ruleText(event.rule, language) : "", kind: "role" },
      ];
    case "library_created":
      return [...actor, ...words("verb", t.created)];
    case "library_deleted":
      return [...actor, ...words("verb", t.deleted)];
    case "ownership_transferred":
      return [...actor, ...words("verb", t.transferred), ...subject];
    case "revoked":
      return [
        ...actor,
        ...words("verb", t.revoked),
        role,
        ...words("from", t.revokedFrom),
        ...subject,
      ];
    case "granted":
      if (event.previous_role) {
        return [
          ...actor,
          ...words("verb", t.changed),
          ...subject,
          ...words("from", t.changedFrom),
          { key: "previous", text: roleName(event.previous_role), kind: "role" },
          ...words("to", t.changedTo),
          role,
        ];
      }
      return [
        ...actor,
        ...words("verb", t.gave),
        ...subject,
        ...words("the", t.gaveThe),
        role,
        ...words("tail", t.gaveTail),
      ];
  }
}

/** One sentence a person can act on, for any failure of the access log API. */
export function explainAccessLogError(
  error: unknown,
  language: Language = currentLanguage(),
): string {
  const t = messages[language].errors;
  if (!(error instanceof HttpError)) return failureReason(error, language);
  if (error.status === 401) return t.sessionEnded;
  if (error.status === 403) return t.forbidden;
  if (error.status === 404) return t.notFound;
  if (error.code === "invalid_cursor") return t.invalidCursor;
  return failureReason(error, language);
}
