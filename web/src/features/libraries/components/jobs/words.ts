import type { jobsMessages } from "../../messages/jobs";

export type JobsMessages = (typeof jobsMessages)["en"];

/** A state or kind the API sends, by its name; one this client does not know shows as sent. */
export const nameOf = (names: Readonly<Record<string, string>>, value: string) =>
  names[value] ?? value;

/** What a job's `done` / `total` count. */
export const unitOf = (kind: string) =>
  kind === "embed"
    ? "chunks"
    : kind === "reprocess" || kind === "retag" || kind === "rechunk"
      ? "versions"
      : kind === "collect"
        ? "steps"
        : "files";
