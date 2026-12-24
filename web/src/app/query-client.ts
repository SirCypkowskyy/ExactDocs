import { QueryCache, QueryClient } from "@tanstack/react-query";
import { expireSession } from "@/features/auth";
import { HttpError } from "@/shared/lib/http";
import { MAX_RETRIES } from "./constants";

export function createQueryClient() {
  const client = new QueryClient({
    queryCache: new QueryCache({
      // Whatever a page still shows, the server wants a new sign-in. A form's own 401 (a wrong
      // password) is no query and stays with the form.
      onError: (error) => {
        if (error instanceof HttpError && error.status === 401) void expireSession(client);
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // A server on this machine or network answers without internet: ask it, never wait paused.
        networkMode: "always",
        refetchOnReconnect: true,
        // Client errors (4xx) will not fix themselves; only retry network and server failures.
        retry: (failureCount, error) =>
          !(error instanceof HttpError && error.status < 500) && failureCount < MAX_RETRIES,
      },
      mutations: { networkMode: "always" },
    },
  });
  return client;
}
