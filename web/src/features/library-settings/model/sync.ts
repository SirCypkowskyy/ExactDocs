import { currentLanguage, type Language, messagesFor } from "@/shared/lib/i18n";
import { syncMessages } from "../messages/sync";
import type { ReimportedVersion, SyncedLibrary, SyncedVersion } from "./settings";

/* What a sync did to each version, in words. */

/** The row a confirmed re-import turns a `tag_moved` failure into: its import is queued. */
export const reimportedRow = (v: SyncedVersion, r: ReimportedVersion): SyncedVersion => ({
  ...v,
  status: "queued",
  previous_commit_sha: r.previous_commit_sha,
  commit_sha: r.commit_sha,
  job_id: r.job_id,
  error_code: null,
  error: null,
});

export const statusWords = (
  s: SyncedVersion["status"],
  language: Language = currentLanguage(),
): string => messagesFor(syncMessages, language).status[s];

/** Why a `failed` version could not be synced, by its stable `error_code`. */
export function failureWords(v: SyncedVersion, language: Language = currentLanguage()): string {
  const m = messagesFor(syncMessages, language).failure;
  switch (v.error_code) {
    case "ref_deleted":
      return v.ref_kind === "tag" ? m.tagDeleted : m.branchDeleted;
    case "tag_moved":
      return m.tagMoved;
    case "unexpected":
      return m.unexpected;
    default:
      return m.other;
  }
}

/** One sentence for the whole re-sync, so the outcome reads before the per-version rows. */
export function syncHeadline(
  result: SyncedLibrary,
  language: Language = currentLanguage(),
): string {
  const m = messagesFor(syncMessages, language).headline;
  const count = (s: SyncedVersion["status"]) =>
    result.versions.filter((v) => v.status === s).length;
  const queued = count("queued");
  const failed = count("failed");
  if (queued > 0 || failed > 0) return m.changes(queued, failed);
  if (count("importing") > 0) return m.importing;
  if (result.versions.length > 0 && count("pinned") === result.versions.length) {
    return m.allPinned;
  }
  return m.upToDate;
}
