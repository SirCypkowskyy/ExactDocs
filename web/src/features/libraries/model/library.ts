import type { components } from "@/shared/lib/api-schema";
import { explainGitHubApp } from "@/shared/lib/github-app/refusals";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language } from "@/shared/lib/i18n";
import { explained, failureReason } from "@/shared/ui/states/failure";
import { listMessages } from "../messages/list";

export type Library = components["schemas"]["LibrarySummary"];
export type LibrariesResponse = components["schemas"]["LibraryList"];
export type Job = components["schemas"]["JobSummary"];
export type JobList = components["schemas"]["JobList"];
/** The newest job of one version, without its skipped files (see `/jobs/{id}`). */
export type LatestJob = components["schemas"]["LatestJob"];
export type LatestJobs = components["schemas"]["LatestJobs"];
export type ReimportedVersion = components["schemas"]["ReimportedVersion"];
export type SyncedLibrary = components["schemas"]["SyncedLibrary"];

/** Why confirming a moved tag queued nothing; `final` refusals will not change on a retry. */
export function explainReimport(
  error: unknown,
  language: Language = currentLanguage(),
): {
  message: string;
  cause?: unknown;
  tone?: "info";
  final?: boolean;
  install?: boolean;
} {
  const t = listMessages[language].reimport;
  const kept = (why: string) => `${why} ${t.kept}`;
  const failed = explained(t.failed, error, language);
  if (!(error instanceof HttpError)) return failed;
  if (error.status === 401) return { message: t.sessionEnded };
  if (error.status === 403) return { message: t.forbidden };
  const app = explainGitHubApp(error, language);
  if (app) return { ...app, message: kept(app.message) };
  switch (error.code) {
    case "not_found":
      return { message: t.notFound, final: true };
    case "tag_not_moved":
      return { tone: "info", final: true, message: t.tagNotMoved };
    case "ref_deleted":
      return { final: true, message: kept(t.refDeleted) };
    case "version_importing":
      return { tone: "info", message: t.importing };
    case "not_a_tag":
      return { final: true, message: t.notATag };
    case "host_key_changed":
      return { message: kept(t.hostKeyChanged) };
    case "credentials_required":
    case "repository_auth_required":
      return { message: kept(t.credentials) };
    default:
      return error.status === 422 ? { message: kept(t.unreadable) } : failed;
  }
}

/** What a sync did: queued an import, found nothing to do, or could not sync a version. */
export function syncOutcome(result: SyncedLibrary | null): "queued" | "upToDate" | "failed" {
  // A 202 may come without a body: something was queued.
  if (!result) return "queued";
  const statuses = result.versions.map((v) => v.status);
  if (statuses.some((s) => s === "queued" || s === "importing")) return "queued";
  return statuses.includes("failed") ? "failed" : "upToDate";
}

/** The session ended with the page open: thrown, its route's error screen leads to sign-in and back. */
export const sessionEnded = (table: { status: string; error: unknown }) =>
  table.status === "error" && table.error instanceof HttpError && table.error.status === 401;

/** Why syncing `library` queued nothing; an import that still runs is a wait, not a mistake. */
export function explainSync(
  error: unknown,
  library: string,
  language: Language = currentLanguage(),
): { message: string; tone: "error" | "info" } {
  const { actions: t, reimport } = listMessages[language];
  const why = (words: string) =>
    ({ message: t.syncRefused(library, words), tone: "error" }) as const;
  if (!(error instanceof HttpError)) return why(failureReason(error, language));
  switch (error.status) {
    case 401:
      return why(reimport.sessionEnded);
    case 403:
      return why(t.syncForbidden);
    case 404:
      return why(t.syncGone);
    case 409:
      return { message: t.syncImporting(library), tone: "info" };
    case 422:
      if (error.code === "auth_failed") return why(reimport.credentials);
      return why(error.code === "host_key_changed" ? reimport.hostKeyChanged : reimport.unreadable);
    default:
      return why(failureReason(error, language));
  }
}

/** What the newest job of every version of a library says about its sync. */
export type Sync =
  | { kind: "none" }
  | { kind: "running"; job: LatestJob }
  | { kind: "failed"; job: LatestJob; failures: number }
  | { kind: "cancelled"; job: LatestJob }
  | { kind: "no_access"; job: LatestJob }
  | { kind: "ok"; skipped: number; job: LatestJob };

const live = (job: LatestJob) => job.state === "queued" || job.state === "running";

/**
 * A failed version stays visible even when another version synced after it; failed beats
 * running beats ok. `jobs` are the newest job per version of one library. `lost`: it synced, but the
 * GitHub App that read it is not connected any more.
 */
export function syncOf(jobs: readonly LatestJob[], lost = false): Sync {
  const failed = jobs.filter((j) => j.state === "failed").sort((a, b) => b.id.localeCompare(a.id));
  const [newestFailure] = failed;
  if (newestFailure) return { kind: "failed", job: newestFailure, failures: failed.length };
  const running = jobs.find(live);
  if (running) return { kind: "running", job: running };
  const [last] = [...jobs].sort((a, b) => b.id.localeCompare(a.id));
  if (!last) return { kind: "none" };
  if (last.state === "cancelled") return { kind: "cancelled", job: last };
  if (lost) return { kind: "no_access", job: last };
  return { kind: "ok", job: last, skipped: jobs.reduce((n, j) => n + j.skipped, 0) };
}

export const shortSha = (sha: string) => sha.slice(0, 7);
