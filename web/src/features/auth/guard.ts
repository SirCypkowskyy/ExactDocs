import type { QueryClient } from "@tanstack/react-query";
import { fetchSession, sessionQueryOptions } from "./api/session-query";
import { type Area, type GuardTarget, resolveGuard } from "./model/session";

/** For a route's `beforeLoad`: the redirect to throw, or `null` to let the page render. */
export async function guard(
  queryClient: QueryClient,
  area: Area,
  here: string,
): Promise<GuardTarget | null> {
  const check = fetchSession(queryClient);
  const known = queryClient.getQueryData(sessionQueryOptions().queryKey);
  if (area === "app" && known?.state === "signed_in") {
    // Someone signed in does not wait for the check. Its answer lands in the cache, where the app
    // layout sees it and leaves; without an answer the page's own requests decide what it shows.
    check.catch(() => undefined);
    return null;
  }
  const { state } = await check;
  return resolveGuard(state, area, here);
}
