import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { BROWSE_KEY } from "@/shared/config/query-keys";
import { librariesKeys } from "../api/libraries-query";

/** The list and its sync badges must not show the old state once the import is over. */
export function useRefreshListsWhen(finished: boolean) {
  const queryClient = useQueryClient();
  useEffect(() => {
    if (!finished) return;
    void queryClient.invalidateQueries({ queryKey: librariesKeys.list() });
    void queryClient.invalidateQueries({ queryKey: librariesKeys.latestJobs() });
    void queryClient.invalidateQueries({ queryKey: BROWSE_KEY });
  }, [finished, queryClient]);
}
