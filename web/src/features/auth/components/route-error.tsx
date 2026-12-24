import { useQueryClient } from "@tanstack/react-query";
import { Navigate, useRouter } from "@tanstack/react-router";
import { CircleAlert, CloudOff, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { NetworkError } from "@/shared/lib/async/network-error";
import { HttpError } from "@/shared/lib/http";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { Button } from "@/shared/ui/button";
import { failureReason } from "@/shared/ui/states/failure";
import { RequestId } from "@/shared/ui/states/load-failed";
import { StatusScreen } from "@/shared/ui/status-screen";
import { expireSession } from "../api/session-query";
import { messages } from "../messages";
import { Pending } from "./pending";

/**
 * The session ended after the guard let the page through. Once the cache says so, the app layout
 * goes to sign-in with the address to come back to; going there first would bounce off the guard.
 */
function SessionEnded() {
  const queryClient = useQueryClient();
  useEffect(() => void expireSession(queryClient), [queryClient]);
  return <Pending />;
}

/**
 * Error screen for every route. A request refused for want of a session goes to sign-in and comes
 * back; anything else gets a retry.
 */
export function RouteError({
  error,
  wide: _wide = false,
  onRetry,
}: {
  error: unknown;
  /** The router passes it; a failed loader needs `invalidate`, which resets the boundary too. */
  reset?: () => void;
  /** Sit at the left edge of an app page instead of centred like the auth screens. */
  wide?: boolean;
  /** Asks again for what failed, when that is not a route's loader or guard. */
  onRetry?: () => Promise<unknown>;
}) {
  const t = useMessages(messages);
  const router = useRouter();
  const [retrying, setRetrying] = useState(false);
  const title = error instanceof NetworkError ? t.screens.cantReach : t.screens.cantLoad;
  const language = useLanguage();
  const heading = usePageTitle(title);
  if (error instanceof HttpError && error.status === 401) {
    return <SessionEnded />;
  }
  if (error instanceof HttpError && error.code === "setup_required") {
    return <Navigate to="/setup" replace />;
  }
  const retry = async () => {
    if (retrying) return;
    setRetrying(true);
    // Runs the loaders again and resets the error boundary; the boundary alone would throw the
    // same stored error.
    await (onRetry ? onRetry() : router.invalidate());
    setRetrying(false);
  };
  return (
    <StatusScreen
      icon={
        error instanceof NetworkError ? (
          <CloudOff aria-hidden="true" />
        ) : (
          <CircleAlert aria-hidden="true" />
        )
      }
      title={title}
      headingRef={heading}
      alert
      actions={
        <Button pending={retrying} onClick={() => void retry()}>
          <RotateCcw aria-hidden="true" data-icon-motion="refresh" />
          {t.screens.tryAgain}
        </Button>
      }
    >
      <p>{failureReason(error, language)}</p>
      <RequestId error={error} />
    </StatusScreen>
  );
}
