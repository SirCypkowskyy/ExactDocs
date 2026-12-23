import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { Skeleton } from "@/shared/ui/skeleton";
import { LoadFailed } from "@/shared/ui/states/load-failed";
import { sharedMessages } from "../../messages/shared";
import type { LibraryAccess } from "../../model/settings";

/**
 * Controls that differ for a private repository: held back until the library's access is known.
 * When it can't be read they show as for a public one, under a sentence that says so.
 */
export function AccessGate({
  access,
  children,
}: {
  access: UseQueryResult<LibraryAccess>;
  children: ReactNode;
}) {
  const t = useMessages(sharedMessages);
  if (access.isPending) {
    return (
      <span className="pending-in flex flex-col gap-1.5">
        <Skeleton className="h-5 w-24" />
        <Skeleton className="h-11 w-full fine:h-9" />
      </span>
    );
  }
  return (
    <>
      {access.isLoadingError && <LoadFailed onRetry={access.refetch}>{t.accessFailed}</LoadFailed>}
      {children}
    </>
  );
}
