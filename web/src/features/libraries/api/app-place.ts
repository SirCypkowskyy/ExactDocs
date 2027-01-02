import { queryOptions } from "@tanstack/react-query";
import { GITHUB_APP_KEY } from "@/shared/config/query-keys";
import { sendJson } from "@/shared/lib/http";
import type { AppPlace } from "../model/add-library";

/**
 * Which app is, or can be, installed on a repository. Apps are installed, uninstalled and deleted
 * on GitHub, so an answer is never fresh: coming back from there asks again. For a `library`, about the
 * repository it is read from, whatever has its address now.
 */
export const appPlaceQueryOptions = (url: string, library?: string) =>
  queryOptions({
    queryKey: [...GITHUB_APP_KEY, "installation", url, library] as const,
    queryFn: () => sendJson<AppPlace>("POST", "/v1/github-apps/installation", { url, library }),
    staleTime: 0,
  });
