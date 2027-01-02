import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import { toast } from "sonner";
import { gitHubAppsQueryOptions, refreshGitHubApps } from "@/shared/lib/github-app/queries";
import { useMessages } from "@/shared/lib/i18n";
import { finishSetup, type GitHubApps } from "../api/github-app";
import { messages } from "../messages";
import type { SetupReturn } from "../model/setup-return";

/** Shows a newly connected app everywhere at once, and says so. */
export function useConnected() {
  const t = useMessages(messages).app;
  const queryClient = useQueryClient();
  return useCallback(
    (apps: GitHubApps) => {
      queryClient.setQueryData(gitHubAppsQueryOptions().queryKey, apps);
      toast.success(t.connected, { description: t.connectedHint });
    },
    [queryClient, t],
  );
}

/**
 * Hands GitHub's answer (the address's `code` and `state`) to the server once, and takes it out of
 * the address first (`onTaken`): it works once, and is nobody's business afterwards.
 */
export function useSetupReturn(
  { code = "", state = "" }: Partial<SetupReturn>,
  onTaken: () => void,
) {
  const taken = useRef(false);
  const queryClient = useQueryClient();
  const finish = useMutation({
    mutationFn: finishSetup,
    onSuccess: useConnected(),
    onSettled: () => refreshGitHubApps(queryClient),
  });
  const { mutate } = finish;
  useEffect(() => {
    if ((!code && !state) || taken.current) return;
    taken.current = true;
    onTaken();
    mutate({ code, state });
  }, [code, state, onTaken, mutate]);
  return finish;
}

/** Where the finishing of an app created on GitHub stands. */
export type SetupFinish = ReturnType<typeof useSetupReturn>;
