import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { failureReason } from "./failure";
import { stateMessages } from "./messages";
import { RetryButton } from "./retry-button";

/** A part of a page that failed to load: an icon, what failed, and "Try again" beside it. */
export function LoadFailed({
  onRetry,
  children,
}: {
  onRetry: () => unknown;
  /** What failed, and what it means for the person when that is not plain. */
  children: ReactNode;
}) {
  return (
    <div role="alert" className="fade-in flex flex-wrap items-center gap-x-3 gap-y-2 text-body">
      <p className="flex min-w-0 items-start gap-2">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-destructive" />
        <span className="min-w-0 [overflow-wrap:anywhere]">{children}</span>
      </p>
      <RetryButton onRetry={onRetry} />
    </div>
  );
}

/** Over data that stayed on screen after a refresh failed: it may be out of date, and why. */
export function OutOfDate({
  query,
}: {
  query: { isRefetchError: boolean; error: unknown; refetch: () => unknown };
}) {
  const t = useMessages(stateMessages);
  const language = useLanguage();
  if (!query.isRefetchError) return null;
  return (
    <div className="mb-3">
      <LoadFailed onRetry={query.refetch}>
        {t.refreshFailed} {failureReason(query.error, language)}
      </LoadFailed>
    </div>
  );
}
