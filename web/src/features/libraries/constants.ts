import { DAY_MS, WITHIN_MS } from "@/shared/config/time";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import type { AddPhase } from "./components/add-steps";
import type { AddField, ProblemCode } from "./model/add-library";
import type { ImportedWithin } from "./model/list-view";

export const ADD_ALERT_ID = "add-alert";

/** Where `sessionStorage` keeps the address while the browser is on GitHub creating the app. */
export const KEPT_ADDRESS = "exactdocs-add-address";

/** How long typing of the address rests before GitHub is asked about the app there. */
export const PLACE_DEBOUNCE_MS = 400;

export const FIELD_FOCUS: Record<AddField, string> = {
  url: "url",
  credential: "credential",
  id: "library-id",
  ref: "ref",
  paths: "include",
  tags: "add-rule",
};

export const ADD_STEPS = ["check", "choose", "files", "import"] as const;

/** The step the phase is on (0-based); past the last one means everything is done. */
export const CURRENT_STEP: Record<AddPhase, number> = {
  check: 0,
  choose: 1,
  import: 3,
  done: 4,
  failed: 3,
  cancelled: 3,
};

/** A link inside a sentence: underlined, with the focus ring on its own text. */
export const inlineLink =
  "rounded-sm underline underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring";

export const fileCount = "font-normal text-muted-foreground tabular-nums";

export const LIBRARY_SORTS = [
  "title",
  "-title",
  "-last_imported_at",
  "last_imported_at",
  "-version_count",
  "version_count",
  "-article_count",
  "article_count",
] as const;

export const ADD_COMMAND =
  "exactdocs add https://github.com/SirCypkowskyy/acme-payments --path docs/";

export const SKIPPED_RESULTS = ["skipped", "noted"] as const;

export const PROBLEMS_TABLE: TableConfig = {
  id: "job-problems",
  sortFields: ["path", "code"],
  maxRows: 1200,
};

export const SKIPPED_SHOWN = 5;

export const mutedInk = "text-muted-foreground";

/** `https://github.com/acme/payments` or `git@host:org/repo.git`, no credentials. */
export const MAX_URL_LENGTH = 2048;

/** The groups of skipped files we have words for; unknown codes fall back to the server's sentence. */
export const SKIP_CODES: ReadonlySet<string> = new Set<ProblemCode>([
  "binary",
  "too_large",
  "undecodable",
  "not_a_file",
  "unreadable",
  "bad_file_name",
  "unparsable",
]);

export const JOB_STATES = ["queued", "running", "succeeded", "failed", "cancelled"] as const;

export const JOB_KINDS = [
  "import",
  "refresh",
  "reprocess",
  "retag",
  "rechunk",
  "collect",
  "embed",
  "push",
] as const;

/** Who queued a job: the instance on its own (`auto`) or a request (`manual`). */
export const JOB_ORIGINS = ["manual", "auto"] as const;

/** "Queued within" presets of the date filter. */
export const QUEUED_WITHIN = ["24h", "7d", "30d"] as const;

/** The jobs table (DataTable v2): sortable by the API's fields, newest first by default. */
export const JOBS_TABLE: TableConfig = {
  id: "jobs",
  sortFields: ["id", "created_at", "state", "kind", "library"],
  defaultSort: "-id",
};

/** How often jobs are asked for again while one of them is unfinished. */
export const JOBS_POLL_MS = 2000;

/** How often the jobs page asks again while every job it shows is finished. */
export const JOBS_IDLE_POLL_MS = 10_000;

/** AI allowed or turned off (`ai_enabled`). */
export const AI_CHOICES = ["on", "off"] as const;

/** With an imported version or without one (`has_versions`). */
export const VERSION_CHOICES = ["some", "none"] as const;

/** Last imported within a period (`updated_after`), or longer ago than 30 days (`updated_before`). */
export const IMPORTED_WITHIN = ["24h", "7d", "30d", "older"] as const;

/** The state of a library's latest sync (its newest import or refresh job), `sync_state`. */
export const SYNC_STATES = [
  "queued",
  "running",
  "succeeded",
  "no_access",
  "failed",
  "cancelled",
] as const;

/** The libraries table (DataTable v2): sortable by the API's fields; the API sorts by ID unless told. */
export const LIBRARIES_TABLE: TableConfig = {
  id: "libraries",
  sortFields: ["id", "title", "last_imported_at", "version_count", "article_count"],
};

export const IMPORTED_WITHIN_MS: Record<ImportedWithin, number> = {
  ...WITHIN_MS,
  older: 30 * DAY_MS,
};
