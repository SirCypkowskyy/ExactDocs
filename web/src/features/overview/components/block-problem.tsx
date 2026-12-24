import { CircleAlert } from "lucide-react";
import { useLanguage } from "@/shared/lib/i18n";
import { failureReason } from "@/shared/ui/states/failure";
import { RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";

/** A block that failed to load: what failed and why, inside the block, with a way to retry. */
export function BlockProblem({
  message,
  error,
  onRetry,
}: {
  message: string;
  error: unknown;
  onRetry: () => unknown;
}) {
  const language = useLanguage();
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-lg bg-destructive-soft py-1.5 pr-1.5 pl-3"
    >
      <p className="flex min-w-0 flex-1 basis-56 items-start gap-2 text-body text-destructive-ink">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 flex-none" />
        <span className="min-w-0 [overflow-wrap:anywhere]">
          <span className="font-medium">{message}</span> {failureReason(error, language)}
          <RequestId error={error} />
        </span>
      </p>
      <RetryButton variant="ghost" onRetry={onRetry} />
    </div>
  );
}
