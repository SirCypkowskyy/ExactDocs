import { useQueries } from "@tanstack/react-query";
import { type ComponentProps, createContext, type ReactNode, use, useState } from "react";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import {
  aiUsageQueryOptions,
  failingLibrariesQueryOptions,
  jobStatsQueryOptions,
  libraryCountsQueryOptions,
  spendHistoryQueryOptions,
  usageQueryOptions,
  weekUsageQueryOptions,
} from "../api/overview";

/** Whether the page already says, for every block at once, that it could not be refreshed. */
const SaidByPage = createContext(false);

/** A block's own notice over old data, unless the page says it for all of them. */
export function BlockOutOfDate(props: ComponentProps<typeof OutOfDate>) {
  return use(SaidByPage) ? null : <OutOfDate {...props} />;
}

/** One notice over the blocks when none of them could be refreshed, instead of one in each. */
export function RefreshNotice({
  from,
  days,
  children,
}: {
  from: string;
  days: number;
  children: ReactNode;
}) {
  const queries = useQueries({
    queries: [
      libraryCountsQueryOptions(),
      jobStatsQueryOptions(from),
      aiUsageQueryOptions(),
      weekUsageQueryOptions(),
      spendHistoryQueryOptions(from),
      usageQueryOptions(days),
      failingLibrariesQueryOptions(),
    ],
  });
  // The notice stays until its retry has every answer, so the blocks do not each flash their own.
  const [retrying, setRetrying] = useState(false);
  const all = retrying || queries.every((q) => q.isRefetchError);
  const refetch = async () => {
    setRetrying(true);
    await Promise.all(queries.map((q) => q.refetch()));
    setRetrying(false);
  };
  const error = queries.find((q) => q.error)?.error;
  return (
    <SaidByPage value={all}>
      <OutOfDate query={{ isRefetchError: all, error, refetch }} />
      {children}
    </SaidByPage>
  );
}
