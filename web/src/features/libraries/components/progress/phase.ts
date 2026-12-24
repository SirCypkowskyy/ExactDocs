import type { JobKindKey, progressMessages } from "../../messages/progress";

/* What a job is called and what it says as it goes from phase to phase. */

/** What a job counts and what it is called: an import counts files; re-processing a library counts versions. */
export type JobWords = (typeof progressMessages)["en"]["kinds"][JobKindKey];

/** A `reprocess`, `rechunk` or `retag` job (a library's settings were edited) counts versions. */
export function kindOf(kind: string | undefined): JobKindKey {
  return kind === "reprocess" || kind === "rechunk" || kind === "retag" ? kind : "import";
}

/** One sentence per phase, so a screen reader hears the import start and end, never every file. */
export function phaseText(
  w: JobWords,
  state: string | undefined,
  done: number,
  skipped: string,
  error: string | null,
) {
  switch (state) {
    case "queued":
      return w.queued;
    case "running":
      return w.running;
    case "succeeded":
      return w.finished(done, skipped);
    case "failed":
      return w.failed(error);
    case "cancelled":
      return w.cancelled;
    default:
      return "";
  }
}
