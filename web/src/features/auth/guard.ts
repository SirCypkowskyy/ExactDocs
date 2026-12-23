import type { QueryClient } from "@tanstack/react-query";
import { NetworkError } from "@/shared/lib/async/network-error";
import { HttpError } from "@/shared/lib/http";
import { fetchSession, sessionQueryOptions } from "./api/session-query";
import { type Area, type GuardTarget, resolveGuard } from "./model/session";

/** The server gave no answer, or failed to work one out: it said nothing about the session. */
const saidNothing = (error: unknown) =>
  error instanceof NetworkError || (error instanceof HttpError && error.status >= 500);

/** For a route's `beforeLoad`: the redirect to throw, or `null` to let the page render. */
export async function guard(
  queryClient: QueryClient,
  area: Area,
  here: string,
): Promise<GuardTarget | null> {
  try {
    const { state } = await fetchSession(queryClient);
    return resolveGuard(state, area, here);
  } catch (error) {
    // Someone who was signed in keeps the shell; the page's own requests decide what it shows.
    const known = queryClient.getQueryData(sessionQueryOptions().queryKey);
    if (area === "app" && known?.state === "signed_in" && saidNothing(error)) return null;
    throw error;
  }
}
