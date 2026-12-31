import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { installationPageQueryOptions } from "@/shared/lib/github-app/queries";
import { accessQueryOptions } from "../api/settings";

/**
 * Whether the library is read with a GitHub App (`byApp`), whether none reads it now (`unread`),
 * whether none even could (`gone`), and whether the one that could was `suspended`. Asked now: the app may be gone or uninstalled although the
 * last sync went well.
 */
export function useAppAccess(owner: string, repo: string) {
  const access = useQuery(accessQueryOptions(owner, repo));
  const byApp = access.data?.credential === "github_app";
  const page = useQuery({ ...installationPageQueryOptions(`/${owner}/${repo}`), enabled: byApp });
  const gone = byApp && page.data?.url === null;
  const uninstalled = byApp && page.data?.url != null && !page.data.installed;
  const suspended = uninstalled && page.data?.url != null && page.data.suspended;
  return { access, byApp, gone, suspended, unread: gone || uninstalled };
}

/** What the syncs on this page said of the app: newer than any job. */
export function useSyncOutcome() {
  const [outcome, setOutcome] = useState<{ refused?: boolean; read: number }>({ read: 0 });
  return {
    /** The last one was refused because of the app; undefined before the first. */
    refused: outcome.refused,
    /** How many have read the repository. */
    read: outcome.read,
    onSynced: (refused: boolean) =>
      setOutcome(({ read }) => ({ refused, read: refused ? read : read + 1 })),
  };
}
