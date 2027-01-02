import type { ComponentType, ReactNode } from "react";
import type { components } from "@/shared/lib/api-schema";
import { currentLanguage, type Language, messagesFor } from "@/shared/lib/i18n";
import type { Failure } from "@/shared/ui/states/failure";
import { MAX_DESCRIPTION, MAX_TITLE } from "../constants";
import { pageMessages } from "../messages/page";
import { sharedMessages } from "../messages/shared";

export type SettingsLibrary = components["schemas"]["LibraryDetail"];
export type SettingsVersion = components["schemas"]["VersionOut"];
/** A row of `GET .../versions`: the version and its sizes (#513). */
export type ListedVersion = components["schemas"]["ListedVersion"];
export type VersionList = components["schemas"]["VersionList"];
export type AddedVersion = components["schemas"]["AddedVersion"];
export type SyncedLibrary = components["schemas"]["SyncedLibrary"];
export type SyncedVersion = components["schemas"]["SyncedVersion"];
export type ReimportedVersion = components["schemas"]["ReimportedVersion"];
export type RemovalResult = components["schemas"]["RemovalResult"];
export type SavedSettings = components["schemas"]["UpdatedLibrarySettings"];
export type JobList = components["schemas"]["JobList"];
export type ReprocessJob = components["schemas"]["JobSummary"];
export type LibraryAccess = components["schemas"]["LibraryAccess"];

/** What went wrong, and where it belongs: next to a field, or in the section's alert. */
export interface Problem extends Failure {
  field?: "title" | "description" | "ref" | "paths" | "tags" | "credential" | "mode";
  /** A wait state, not a mistake: shown neutral instead of red. */
  tone?: "info";
  /** The way out is another part of this page (a refused version is a branch to re-sync). */
  jump?: { href: `#${string}`; label: string };
  link?: { href: "/sign-in" | "/setup"; label: string };
  /** Installing the GitHub App on the repository fixes it: link to the app's page on GitHub. */
  install?: boolean;
  /** Asking again would get the same answer (a moved tag moved back): offer no retry. */
  final?: boolean;
}

export interface DetailsDraft {
  title: string;
  description: string;
}

/** The checks that need no server. A title is one line, 1 to 200 characters; a description may be empty. */
export function validateDetails(
  { title, description }: DetailsDraft,
  language: Language = currentLanguage(),
) {
  const m = messagesFor(pageMessages, language).details;
  const t = title.trim();
  return {
    title: !t ? m.noTitle : t.length > MAX_TITLE ? m.titleTooLong(MAX_TITLE) : undefined,
    description:
      description.trim().length > MAX_DESCRIPTION
        ? m.descriptionTooLong(MAX_DESCRIPTION)
        : undefined,
  };
}

/** Only what changed is sent, so an untouched field keeps following the README. */
export function changedFields(saved: DetailsDraft, draft: DetailsDraft) {
  const patch: { title?: string; description?: string } = {};
  if (draft.title.trim() !== saved.title) patch.title = draft.title.trim();
  if (draft.description.trim() !== saved.description) patch.description = draft.description.trim();
  return patch;
}

export const shortSha = (sha: string) => sha.slice(0, 7);

/** The views of the libraries slice, handed in by the route (a feature never imports another). */
export interface JobViews {
  /** The full import view: heading, progress, skipped files; `finish` replaces its buttons. */
  Import: ComponentType<{ added: AddedVersion; finish: ReactNode }>;
  /** One job as a compact line with its bar. */
  Line: ComponentType<{ jobId: string; label: string }>;
  /** The Preview button and the files these paths take in one version of the repository. */
  Preview: ComponentType<{
    url: string;
    version: string | null;
    include: string;
    exclude: string;
  }>;
}

/** The last action a section started; the others clear their own notices when it is not theirs. */
export interface Activity {
  by: string;
  n: number;
}

/** The first `max` refs, comma-separated, and how many more there are. */
export const listed = (
  refs: readonly string[],
  language: Language = currentLanguage(),
  max = 5,
): string =>
  messagesFor(sharedMessages, language).andMore(
    refs.slice(0, max).join(", "),
    Math.max(0, refs.length - max),
  );
