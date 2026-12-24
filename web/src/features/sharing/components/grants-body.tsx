import type { UseQueryResult } from "@tanstack/react-query";
import { Lock, UserPlus } from "lucide-react";
import type { ReactNode } from "react";
import { HttpError } from "@/shared/lib/http";
import { useMessages } from "@/shared/lib/i18n";
import { TableError, TableMessage } from "@/shared/ui/data-table/states";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import { messages } from "../messages";
import { explainSharingError, type GrantList } from "../model/grant";
import { GrantsSkeleton } from "./sharing-skeleton";

/** The grants in each of their states: loading, refused, failed, never shared, or the table. */
export function GrantsBody({
  summary,
  shareAction,
  children,
}: {
  summary: UseQueryResult<GrantList>;
  shareAction: ReactNode;
  children: (caller: GrantList["caller_role"]) => ReactNode;
}) {
  const t = useMessages(messages);
  if (summary.isPending) return <GrantsSkeleton />;
  if (summary.error instanceof HttpError && summary.error.status === 403) {
    return (
      <TableMessage icon={Lock} title={t.page.adminsOnlyTitle}>
        {t.page.adminsOnly}
      </TableMessage>
    );
  }
  if (summary.isLoadingError) {
    return (
      <TableError
        message={`${t.table.loadFailed} ${explainSharingError(summary.error)}`}
        query={summary}
      />
    );
  }
  return (
    <>
      <OutOfDate query={summary} />
      {summary.data.total === 0 ? (
        <TableMessage icon={UserPlus} title={t.page.emptyTitle} action={shareAction}>
          {t.page.empty}
        </TableMessage>
      ) : (
        children(summary.data.caller_role)
      )}
    </>
  );
}
