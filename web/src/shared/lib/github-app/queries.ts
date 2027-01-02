import { type QueryClient, queryOptions, useQuery } from "@tanstack/react-query";
import { GITHUB_APP_KEY, LIBRARIES_KEY } from "@/shared/config/query-keys";
import type { components } from "../api-schema";
import { type ApiPath, getJson, HttpError } from "../http";

/*
 * The instance's GitHub Apps: whether one can be chosen for a repository, and where it is
 * installed. The apps' keys stay on the server; nothing here is secret.
 */

/** The instance's apps, and the GitHub each is on. Only instance admins may ask. */
export const gitHubAppsQueryOptions = () =>
  queryOptions({
    queryKey: [...GITHUB_APP_KEY, "list"] as const,
    queryFn: ({ signal }) =>
      getJson<components["schemas"]["GitHubAppsOut"]>("/v1/github-apps", { signal }),
    // Without an app, coming back from the tab where one was connected asks again.
    staleTime: (query) => (query.state.data?.apps.length ? 60_000 : 0),
  });

/**
 * Asks everything about the apps again, after they changed. A question still on its way may be
 * answered as things were, and a refetch would settle for that answer: it is dropped first. The
 * libraries list says which libraries nothing reads any more.
 */
export async function refreshGitHubApps(queryClient: QueryClient): Promise<void> {
  await queryClient.cancelQueries({ queryKey: GITHUB_APP_KEY });
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: GITHUB_APP_KEY }),
    queryClient.invalidateQueries({ queryKey: LIBRARIES_KEY }),
  ]);
}

/**
 * The page, and whether the app is installed on the repository now or only can be; without a page,
 * whether the app was deleted on GitHub or no app fits the library.
 */
type InstallationPage =
  components["schemas"]["GitHubAppInstallationPage"] | { url: null; why: "gone" | "none" };

const seg = encodeURIComponent;

function pagePath(library: string): ApiPath {
  const [, owner = "", repo = ""] = library.split("/");
  return `/v1/libraries/${seg(owner)}/${seg(repo)}/access/installation-page`;
}

async function installationPage(library: string, signal: AbortSignal): Promise<InstallationPage> {
  try {
    return await getJson<components["schemas"]["GitHubAppInstallationPage"]>(pagePath(library), {
      signal,
    });
  } catch (error) {
    const code = error instanceof HttpError ? error.code : undefined;
    if (code === "github_app_gone") return { url: null, why: "gone" };
    if (code === "github_app_no_access") return { url: null, why: "none" };
    throw error;
  }
}

/**
 * The page on GitHub where an app is installed; the server asks GitHub for it, which also tells
 * whether the app still exists. Coming back from GitHub, where it may have been deleted, asks again.
 */
export const installationPageQueryOptions = (library: string) =>
  queryOptions({
    queryKey: [...GITHUB_APP_KEY, "installation-page", library] as const,
    queryFn: ({ signal }) => installationPage(library, signal),
    staleTime: 0,
  });

/**
 * The GitHubs whose repositories this person may read with an app (`https://github.com`). Nothing
 * for anyone but an instance admin, and until or unless the server says so: the forms are then
 * what they are without an app.
 */
export function useGitHubApps(operator: boolean): readonly string[] | undefined {
  const { data } = useQuery({ ...gitHubAppsQueryOptions(), enabled: operator });
  if (!operator || !data) return undefined;
  return data.apps.flatMap((app) => app.base_url ?? []);
}

/** Whether an app reads an address: one on its own GitHub, over the same scheme. */
export function appReads(gitHubs: readonly string[] | undefined, rawUrl: string): boolean {
  const url = rawUrl.trim();
  if (!gitHubs || !URL.canParse(url)) return false;
  const { origin } = new URL(url);
  return gitHubs.some((app) => new URL(app).origin === origin);
}

/**
 * Whether a library can be switched to an app: as `appReads`, and an SSH address of the same host
 * will do, because the app reads that repository over https.
 */
export function appCanTakeOver(gitHubs: readonly string[] | undefined, url: string): boolean {
  if (!gitHubs || appReads(gitHubs, url)) return Boolean(gitHubs);
  const host = /^(?:ssh:\/\/)?(?:[^@/]+@)?([^:/]+)/i.exec(url.trim())?.[1]?.toLowerCase();
  const ssh = /^ssh:\/\//i.test(url) || !url.includes("://");
  return ssh && gitHubs.some((app) => host === new URL(app).hostname);
}
