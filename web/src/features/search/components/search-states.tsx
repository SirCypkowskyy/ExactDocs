import { Link } from "@tanstack/react-router";
import { CircleAlert, LibraryBig } from "lucide-react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { EmptyState } from "@/shared/ui/page";
import { failureReason } from "@/shared/ui/states/failure";
import { RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";
import { messages } from "../messages";

/** A search that brought nothing back: what was searched, and why it failed. */
export function Failed({
  refName,
  error,
  onRetry,
}: {
  /** The version searched; the search of every library names none. */
  refName?: string;
  error: unknown;
  onRetry: () => unknown;
}) {
  const t = useMessages(messages).failed;
  const language = useLanguage();
  return (
    <EmptyState
      role="alert"
      icon={<CircleAlert aria-hidden="true" />}
      headingLevel={2}
      title={t.title}
      className="max-w-xl"
      action={<RetryButton onRetry={onRetry} />}
    >
      {refName && `${t.version(refName)} `}
      {failureReason(error, language)}
      <RequestId error={error} />
    </EmptyState>
  );
}

/** Nothing to search yet. The Libraries page says how to add one, to whoever may. */
export function NoLibraries() {
  const t = useMessages(messages).empty;
  return (
    <EmptyState
      icon={<LibraryBig aria-hidden="true" />}
      headingLevel={2}
      title={t.noLibraries}
      className="max-w-2xl"
      action={
        <Link to="/" className={buttonVariants({ variant: "outline" })}>
          <LibraryBig aria-hidden="true" data-icon-motion="pop" />
          {t.toLibraries}
        </Link>
      }
    >
      {t.noLibrariesHint}
    </EmptyState>
  );
}
