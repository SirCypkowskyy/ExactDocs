import type { components } from "@/shared/lib/api-schema";
import { currentLanguage, type Language, messagesFor } from "@/shared/lib/i18n";
import {
  filledRules,
  lines,
  type TagRuleDraft,
  validatePatterns,
  validateRule,
} from "@/shared/lib/path-selection";
import { CHANGE_JOBS } from "../constants";
import { pathsMessages } from "../messages/paths";
import { listed, type ReprocessJob, type SavedSettings } from "./settings";

/* The paths and tag rules: the form, what changed in it, and what saving it runs. */

type SettingsIn = components["schemas"]["LibrarySettingsIn"];

/** A library's paths and tag rules as the settings form holds them. */
export interface SelectionDraft {
  include: string;
  exclude: string;
  rules: TagRuleDraft[];
}

type StoredSelection = Pick<SavedSettings, "include_paths" | "exclude_paths" | "tag_rules">;

/** The form for what is stored: one pattern per line, one row per rule. */
export const draftOf = (stored: StoredSelection): SelectionDraft => ({
  include: stored.include_paths.join("\n"),
  exclude: stored.exclude_paths.join("\n"),
  rules: stored.tag_rules.map((r, key) => ({ key, pattern: r.pattern, tag: r.tag })),
});

/**
 * The paths and tag rules as a whole set, as `PUT …/settings` takes them: what is left out is
 * cleared. `chunking` is left out on purpose: the server then keeps the stored one.
 */
export const settingsOf = (draft: SelectionDraft): Required<Omit<SettingsIn, "chunking">> => ({
  include_paths: lines(draft.include),
  exclude_paths: lines(draft.exclude),
  tag_rules: filledRules(draft.rules).map((r) => ({
    pattern: r.pattern.trim(),
    tag: r.tag.trim(),
  })),
});

const same = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && a.every((x, i) => x === b[i]);

/**
 * `API` and `api` are one tag, so letter case alone is no change. Only the server makes the tag
 * (case folding, spaces as `-`): a spelling this still takes for a change saves the rules again,
 * and the server finds nothing to re-tag.
 */
const ruleKey = (r: { pattern: string; tag: string }) =>
  `${r.pattern.trim()}\u0000${r.tag.trim().toLowerCase()}`;

/**
 * What saving the form would ask of every version: `paths` (fetched and imported again), `tags`
 * (only re-tagged from what is stored) or null (nothing changed, nothing to save).
 */
export function selectionChange(
  stored: StoredSelection,
  draft: SelectionDraft,
): "paths" | "tags" | null {
  const next = settingsOf(draft);
  if (!same(next.include_paths, stored.include_paths)) return "paths";
  if (!same(next.exclude_paths, stored.exclude_paths)) return "paths";
  return same(next.tag_rules.map(ruleKey), stored.tag_rules.map(ruleKey)) ? null : "tags";
}

/** The checks that need no server: a bad path line, and whether some rule is wrong. */
export function validateSelection(draft: SelectionDraft, language: Language = currentLanguage()) {
  const paths =
    validatePatterns(draft.include, language) ?? validatePatterns(draft.exclude, language);
  const badRule = filledRules(draft.rules).find((r) => {
    const p = validateRule(r, language);
    return Boolean(p.pattern || p.tag);
  });
  return { paths, badRule };
}

/** What the server runs for an edit: re-import (`paths`), re-chunk (`chunking`) or re-tag (`tags`). */
export type SettingsChange = "paths" | "chunking" | "tags";

/** The warning before saving: every version is re-processed, and what that means for this change. */
export function reprocessWarning(
  change: SettingsChange,
  refs: readonly string[],
  afterFailure = false,
  language: Language = currentLanguage(),
) {
  const m = messagesFor(pathsMessages, language).warning;
  const list = listed(refs, language);
  const which = refs.length === 1 ? m.one[change](list) : m.every[change](refs.length, list);
  const what =
    change === "tags"
      ? m.tags(which)
      : change === "chunking"
        ? m.chunking(which)
        : afterFailure
          ? m.pathsAfterFailure(which)
          : m.paths(which);
  return { title: m.title[change], what, safe: m.safe, confirm: m.confirm[change] };
}

const reachOf = (job: Pick<ReprocessJob, "kind"> | undefined) =>
  (job && CHANGE_JOBS[job.kind]?.reach) ?? 0;

type JobState = Pick<ReprocessJob, "kind" | "state">;

/**
 * The widest re-processing that failed and was not redone since, as the server finds it
 * (`UpdateLibrarySettings`): `jobs` newest first. A failed job is redone by a later job of the
 * same or a greater reach that did not fail (it succeeded, or is queued or running), so a failed
 * `reprocess` stays unhealed after a `retag` or a `rechunk`.
 */
export function unhealedJob<J extends JobState>(jobs: readonly J[] | null | undefined) {
  let covered = 0;
  let worst: J | undefined;
  for (const job of jobs ?? []) {
    const reach = reachOf(job);
    if (reach === 0) continue;
    if (job.state !== "failed") covered = Math.max(covered, reach);
    else if (reach > covered && reach > reachOf(worst)) worst = job;
  }
  return worst;
}

/**
 * What the server will run for this change: the change itself, or the widest failed
 * re-processing not redone since when that is wider (a smaller job would hide the failure). A
 * tag-only edit after a failed `reprocess` re-runs the full re-processing (it re-tags too), even
 * when a `retag` or a `rechunk` succeeded in between; after a failed `rechunk`, the re-chunking.
 */
export function effectiveChange(
  change: "paths" | "tags",
  jobs: readonly JobState[] | null | undefined,
): { change: SettingsChange; afterFailure: boolean } {
  const failed = unhealedJob(jobs);
  const pending = failed && CHANGE_JOBS[failed.kind];
  const own = reachOf({ kind: change === "paths" ? "reprocess" : "retag" });
  const runs = pending && pending.reach > own ? pending.change : change;
  return {
    change: runs,
    // Only when this save runs that same failed re-chunk or re-process again: a paths edit after a
    // failed re-chunk is a re-process of its own, and is not worded as a re-run.
    afterFailure: pending !== undefined && pending.reach > 1 && pending.change === runs,
  };
}

/** One sentence for what saving did, so it reads before the job's own line. */
export function savedHeadline(
  saved: SavedSettings,
  language: Language = currentLanguage(),
): string {
  const m = messagesFor(pathsMessages, language).headline;
  if (saved.job_id === null) return saved.versions.length === 0 ? m.noVersion : m.unchanged;
  if (saved.reprocess === "tags") return m.tags;
  if (saved.reprocess === "chunking") return m.chunking;
  return m.paths;
}

/** Next to Save: what pressing it would do. */
export function saveHint(
  change: SavedSettings["reprocess"],
  versions: number,
  language: Language = currentLanguage(),
): string {
  const m = messagesFor(pathsMessages, language).hint;
  if (change === null) return m.unchanged;
  return versions === 0 ? m.noVersion : m.confirm;
}
