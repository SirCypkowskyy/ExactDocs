import { type QueryClient, queryOptions } from "@tanstack/react-query";
import { API_BASE_URL } from "@/shared/config/env";
import { getJson, HttpError, sendJson } from "@/shared/lib/http";
import { sessionKey } from "../constants";
import { AdminCreated } from "../model/errors";
import type { PasswordChange } from "../model/password";
import type { Account, Credentials, SessionState } from "../model/session";

export const sessionQueryOptions = () =>
  queryOptions({
    queryKey: sessionKey,
    queryFn: ({ signal }) =>
      getJson<SessionState>("/v1/session", { signal }).catch((error: unknown): SessionState => {
        // A 401 (from a proxy in front of the server) is an answer: it replaces a cached session.
        if (error instanceof HttpError && error.status === 401) return { state: "signed_out" };
        throw error;
      }),
    staleTime: 30_000,
  });

/** Asks the server on every navigation, but collapses a burst (link-hover preloads) into one call. */
export function fetchSession(queryClient: QueryClient) {
  return queryClient.fetchQuery({ ...sessionQueryOptions(), staleTime: 5_000 });
}

/** Nothing fetched for one account may outlive it: sign-in, sign-out and expiry all clear it. */
function forgetAccountData(queryClient: QueryClient) {
  queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== sessionKey[0] });
}

export async function signIn(queryClient: QueryClient, credentials: Credentials) {
  const state = await sendJson<SessionState>("POST", "/v1/session", credentials);
  forgetAccountData(queryClient);
  queryClient.setQueryData(sessionKey, state);
  return state;
}

/** Creates the first admin, then signs them in (setup itself sets no cookie). */
export async function setUp(queryClient: QueryClient, credentials: Credentials) {
  await sendJson<Account>("POST", "/v1/setup", credentials);
  try {
    return await signIn(queryClient, credentials);
  } catch {
    throw new AdminCreated();
  }
}

/**
 * Where the browser goes to sign in through an identity provider: a full navigation, not a fetch
 * (the provider sends the browser back to the server, which sets the session cookie).
 */
export function externalSignInHref(provider: string, next?: string) {
  const query = new URLSearchParams({ return_to: next ?? "/" });
  return `${API_BASE_URL}/v1/auth/${encodeURIComponent(provider)}/start?${query}`;
}

export async function signOut(queryClient: QueryClient) {
  await sendJson<void>("DELETE", "/v1/session");
  forgetAccountData(queryClient);
  queryClient.setQueryData<SessionState>(sessionKey, { state: "signed_out" });
}

/**
 * Changes the signed-in account's own password (`PUT /v1/account/password`, 204). Every other
 * session of the account ends; this one stays, so the cached session is still right.
 */
export function changePassword(change: PasswordChange) {
  return sendJson<void>("PUT", "/v1/account/password", change);
}
