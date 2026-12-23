import { RefreshCw } from "lucide-react";
import { type ReactNode, useState } from "react";
import { common, useMessages } from "@/shared/lib/i18n";
import { Button } from "../button";

/**
 * "Try again" beside a failed block. Give it the query's `refetch`: the button is busy until that
 * answers, so a second failure does not look like a dead button.
 */
export function RetryButton({
  onRetry,
  variant = "outline",
  children,
}: {
  onRetry: () => unknown;
  variant?: "outline" | "ghost";
  /** Another label, when a second "Try again" sits on the page. */
  children?: ReactNode;
}) {
  const c = useMessages(common);
  const [pending, setPending] = useState(false);
  const retry = async () => {
    if (pending) return;
    setPending(true);
    try {
      await onRetry();
    } finally {
      setPending(false);
    }
  };
  return (
    <Button variant={variant} size="sm" pending={pending} onClick={() => void retry()}>
      <RefreshCw aria-hidden="true" data-icon-motion="refresh" />
      {children ?? c.retry}
    </Button>
  );
}
