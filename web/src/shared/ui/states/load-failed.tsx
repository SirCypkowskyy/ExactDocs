import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { HttpError } from "@/shared/lib/http";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { MonoCopy } from "../data-table/cells";
import { failureReason } from "./failure";
import { stateMessages } from "./messages";
import { RetryButton } from "./retry-button";

/**
 * Under a server error (5xx): the ID its entry in the server's log has, with a copy button.
 * Nothing for any other failure, or when the answer had no ID.
 */
export function RequestId({ error }: { error: unknown }) {
  const t = useMessages(stateMessages);
  if (!(error instanceof HttpError) || error.status < 500 || !error.requestId) return null;
  return (
    <span className="mt-1 block text-small font-normal">
      {t.requestId} <MonoCopy value={error.requestId} what={t.requestIdWhat} />
    </span>
  );
}

/** What failed to load, as a query gives it: a server error shows its request ID. */
export interface FailedQuery {
  error: unknown;
  refetch: () => unknown;
}

/** A part of a page that failed to load: an icon, what failed, and "Try again" beside it. */
export function LoadFailed({
  query,
  children,
}: {
  query: FailedQuery;
  /** What failed, and what it means for the person when that is not plain. */
  children: ReactNode;
}) {
  return (
    <div role="alert" className="fade-in flex flex-wrap items-center gap-x-3 gap-y-2 text-body">
      <p className="flex min-w-0 items-start gap-2">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-destructive" />
        <span className="min-w-0 [overflow-wrap:anywhere]">
          {children}
          <RequestId error={query.error} />
        </span>
      </p>
      <RetryButton onRetry={query.refetch} />
    </div>
  );
}

/** Over data that stayed on screen after a refresh failed: it may be out of date, and why. */
export function OutOfDate({ query }: { query: FailedQuery & { isRefetchError: boolean } }) {
  const t = useMessages(stateMessages);
  const language = useLanguage();
  if (!query.isRefetchError) return null;
  return (
    <div className="mb-3">
      <LoadFailed query={query}>
        {t.refreshFailed} {failureReason(query.error, language)}
      </LoadFailed>
    </div>
  );
}
