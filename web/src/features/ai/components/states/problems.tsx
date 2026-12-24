import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/shared/lib/utils";
import { RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";

/** An error in a line of text: an icon and a sentence, so colour never says it alone. */
export function ErrorLine({
  cause,
  className,
  children,
}: {
  /** The failure behind it: a server error shows its request ID. */
  cause?: unknown;
  className?: string;
  children: ReactNode;
}) {
  return (
    <p className={cn("flex items-start gap-2 text-body font-medium text-destructive", className)}>
      <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {children}
        <RequestId error={cause} />
      </span>
    </p>
  );
}

/** A block that failed to load: what failed and why, inside the block, with a way to retry. */
export function Problem({
  cause,
  children,
  onRetry,
}: {
  cause: unknown;
  children: ReactNode;
  onRetry: () => unknown;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-lg bg-destructive-soft px-4 py-2.5"
    >
      <ErrorLine className="min-w-0 flex-1 basis-64 text-destructive-ink" cause={cause}>
        {children}
      </ErrorLine>
      <RetryButton onRetry={onRetry} />
    </div>
  );
}
