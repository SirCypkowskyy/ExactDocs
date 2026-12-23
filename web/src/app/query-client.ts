import { QueryClient } from "@tanstack/react-query";
import { HttpError } from "@/shared/lib/http";
import { MAX_RETRIES } from "./constants";

export function createQueryClient() {
  return new QueryClient({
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
}
