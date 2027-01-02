import { type QueryClient, queryOptions } from "@tanstack/react-query";
import { GITHUB_APP } from "@/shared/config/credentials";
import { BROWSE_KEY, GITHUB_APP_KEY, LIBRARIES_KEY } from "@/shared/config/query-keys";
import type { Credential } from "@/shared/lib/credentials";
import { getJson, sendJson } from "@/shared/lib/http";
import type { ServerSource } from "@/shared/ui/data-table/server-pages";
import { LIBRARY_JOBS, RECENT_JOBS } from "../constants";
import { appLostAccess } from "../model/access";
import type { SelectionDraft } from "../model/selection";
import { settingsOf } from "../model/selection";
import type {
  AddedVersion,
  JobList,
  LibraryAccess,
  ListedVersion,
  ReimportedVersion,
  RemovalResult,
  SavedSettings,
  SettingsLibrary,
  SyncedLibrary,
  VersionList,
} from "../model/settings";
import { type VersionsView, versionsFilters, versionsParams } from "../model/versions-view";

const seg = encodeURIComponent;
const lib = (owner: string, repo: string) => `/v1/libraries/${seg(owner)}/${seg(repo)}` as const;
/** A ref may hold slashes (`release/2`): the route takes the rest of the path, so keep them. */
const refPath = (ref: string) => ref.split("/").map(seg).join("/");

export const saveDetails = (
  owner: string,
  repo: string,
  patch: { title?: string; description?: string },
) => sendJson<SettingsLibrary>("PATCH", lib(owner, repo), patch);

/**
 * The library's newest jobs, newest first. Under the browse key, so every library refresh (and a
 * finished job line) reloads them.
 */
const recentJobsQueryOptions = (owner: string, repo: string) =>
  queryOptions({
    queryKey: [...BROWSE_KEY, owner, repo, "jobs"] as const,
    queryFn: async ({ signal }) => {
      const { jobs } = await getJson<JobList>(`${lib(owner, repo)}/jobs`, {
        signal,
        query: { limit: RECENT_JOBS },
      });
      return jobs;
    },
  });

/**
 * Its `reprocess`, `rechunk` and `retag` jobs: one that failed and was not redone since is offered
 * again, and decides what an edit queues (`unhealedJob`).
 */
export const reprocessJobsQueryOptions = (owner: string, repo: string) => ({
  ...recentJobsQueryOptions(owner, repo),
  select: (jobs: JobList["jobs"]) => jobs.filter((j) => LIBRARY_JOBS.has(j.kind)),
});

/** Whether the library's GitHub App could not read the repository the last time it was asked. */
export const lostAccessQueryOptions = (owner: string, repo: string) => ({
  ...recentJobsQueryOptions(owner, repo),
  select: appLostAccess,
});

/**
 * The library's versions a view asks for, as numbered pages by offset (DataTable v2's server mode); under the
 * browse key, so every change to the library reloads them.
 */
export function versionsSource(
  owner: string,
  repo: string,
  view: VersionsView,
  now: number = Date.now(),
): ServerSource<ListedVersion> {
  const filters = versionsFilters(view, now);
  return {
    key: [...BROWSE_KEY, owner, repo, "versions", filters],
    paging: "offset",
    fetchPage: ({ limit, cursor, offset, signal }) =>
      getJson<VersionList>(
        `${lib(owner, repo)}/versions?${versionsParams(filters, limit, cursor, offset)}`,
        { signal },
      ).then((list) => ({ rows: list.versions, total: list.total, nextCursor: list.next_cursor })),
  };
}

/** Whether the library has a stored credential (a preview cannot use it yet; an add-version can). */
export const accessQueryOptions = (owner: string, repo: string) =>
  queryOptions({
    queryKey: [...BROWSE_KEY, owner, repo, "access"] as const,
    queryFn: ({ signal }) => getJson<LibraryAccess>(`${lib(owner, repo)}/access`, { signal }),
    staleTime: 60_000,
  });

/**
 * From now on the instance's GitHub App reads the library's repository. The server tries it first:
 * without access nothing changes. Then the stored token or key is deleted.
 */
export const readWithGitHubApp = (owner: string, repo: string) =>
  sendJson<LibraryAccess>("PUT", `${lib(owner, repo)}/credential`, {
    credential: GITHUB_APP,
  });

/** Replace the paths and tag rules as a whole; a 202 carries the job re-processing every version. */
export const saveSelection = (owner: string, repo: string, draft: SelectionDraft) =>
  sendJson<SavedSettings>("PUT", `${lib(owner, repo)}/settings`, settingsOf(draft));

/** A `credential` replaces the library's stored one; it rides in the body and nothing keeps it. */
export const addVersion = (owner: string, repo: string, ref: string, credential?: Credential) =>
  sendJson<AddedVersion>("POST", `${lib(owner, repo)}/versions`, {
    ref,
    ...(credential && { credential }),
  });

/** The ref goes in the body: a ref may hold slashes, so nothing could follow it in the path. */
export const reimportVersion = (owner: string, repo: string, ref: string) =>
  sendJson<ReimportedVersion>("POST", `${lib(owner, repo)}/versions/reimport`, { ref });

export const syncLibrary = (owner: string, repo: string) =>
  sendJson<SyncedLibrary>("POST", `${lib(owner, repo)}/sync`);

export const removeVersion = (owner: string, repo: string, ref: string) =>
  sendJson<RemovalResult>("DELETE", `${lib(owner, repo)}/versions/${refPath(ref)}`);

export const removeLibrary = (owner: string, repo: string) =>
  sendJson<RemovalResult>("DELETE", lib(owner, repo));

/** Everything that shows a library's versions, text or sync state must reload after a change. */
export function refreshLibraries(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: LIBRARIES_KEY });
  void queryClient.invalidateQueries({ queryKey: BROWSE_KEY });
}

/**
 * After a library is removed: drop what was cached for it and reload the list. Call this after
 * leaving the library's pages, or the page still mounted would refetch a library that is gone.
 */
export function forgetLibrary(queryClient: QueryClient, owner: string, repo: string) {
  queryClient.removeQueries({ queryKey: [...BROWSE_KEY, owner, repo] });
  void queryClient.invalidateQueries({ queryKey: LIBRARIES_KEY });
  // An app's page counts the libraries read with it.
  void queryClient.invalidateQueries({ queryKey: GITHUB_APP_KEY });
}
