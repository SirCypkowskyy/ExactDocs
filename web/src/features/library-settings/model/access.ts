import { lostAccess } from "@/shared/lib/github-app/refusals";
import { READING_JOBS } from "../constants";
import type { JobList } from "./settings";

/**
 * Whether the GitHub App was refused the repository when it was last read: the newest job of any
 * version says so. A later sync that reads it again records a job of its own, which ends this.
 */
export function appLostAccess(newestFirst: JobList["jobs"]): boolean {
  const seen = new Set<string | null>();
  return newestFirst.some((job) => {
    if (!READING_JOBS.has(job.kind) || seen.has(job.version)) return false;
    seen.add(job.version);
    return lostAccess(job.error_code);
  });
}
