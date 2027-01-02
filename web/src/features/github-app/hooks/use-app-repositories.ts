import { queryOptions, useQueries, useQuery } from "@tanstack/react-query";
import { GITHUB_APP_KEY } from "@/shared/config/query-keys";
import { HttpError } from "@/shared/lib/http";
import { appRepositories } from "../api/github-app";
import { type AppReach, accountsOf } from "../model/app-list";

/** An app that stopped working on GitHub is an answer, so it stays on the screen while asked again. */
async function ask(clientId: string, signal: AbortSignal): Promise<AppReach> {
  try {
    return { lost: null, ...(await appRepositories(clientId, signal)) };
  } catch (error) {
    if (error instanceof HttpError && error.code === "github_app_gone") return { lost: "gone" };
    if (error instanceof HttpError && error.code === "github_app_refused") {
      return { lost: "refused" };
    }
    throw error;
  }
}

/**
 * What an app reads, as GitHub has it now. Only GitHub changes the list, so an answer is never
 * fresh: coming back from there asks again.
 */
const repositoriesQueryOptions = (clientId: string) =>
  queryOptions({
    queryKey: [...GITHUB_APP_KEY, "repositories", clientId],
    queryFn: ({ signal }) => ask(clientId, signal),
    staleTime: 0,
  });

export const useAppRepositories = (clientId: string) =>
  useQuery(repositoriesQueryOptions(clientId));

/**
 * What several apps read, by account, asked for only while `enabled`. An app that does not answer
 * is left out: whoever looks for its repositories finds out why on the apps' own page.
 */
export const useAccounts = (clientIds: readonly string[], enabled: boolean) =>
  useQueries({
    queries: clientIds.map((id) => ({ ...repositoriesQueryOptions(id), enabled })),
    combine: (answers) => ({
      loading: answers.some((answer) => answer.isPending),
      accounts: accountsOf(answers.flatMap((answer) => answer.data ?? [])),
    }),
  });

/** Whether GitHub already said that the app was deleted there; does not ask it. */
export const useKnownGone = (clientId: string) =>
  useQuery({ ...repositoriesQueryOptions(clientId), enabled: false }).data?.lost === "gone";
