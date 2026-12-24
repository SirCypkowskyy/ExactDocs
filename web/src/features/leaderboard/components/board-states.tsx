import { Link } from "@tanstack/react-router";
import { CircleAlert, LibraryBig, UsersRound } from "lucide-react";
import { HttpError } from "@/shared/lib/http";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { EmptyState } from "@/shared/ui/page";
import { failureReason } from "@/shared/ui/states/failure";
import { RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";
import { leaderboardMessages } from "../messages";
import type { Board, Leaderboard } from "../model/leaderboard";

/** The board failed: say why, and offer the way on (the libraries board, or another try). */
export function BoardProblem({
  error,
  onRetry,
  onLibraries,
}: {
  error: unknown;
  onRetry: () => unknown;
  onLibraries: () => void;
}) {
  const t = useMessages(leaderboardMessages);
  const language = useLanguage();
  const off = error instanceof HttpError && error.code === "people_leaderboard_off";
  return (
    <EmptyState
      role="alert"
      icon={<CircleAlert aria-hidden="true" />}
      title={off ? t.people.gone : t.failed}
      action={
        off ? (
          <Button variant="outline" size="sm" onClick={onLibraries}>
            <LibraryBig aria-hidden="true" data-icon-motion="pop" />
            {t.subjects.libraries}
          </Button>
        ) : (
          <RetryButton onRetry={onRetry} />
        )
      }
    >
      {!off && failureReason(error, language)}
      <RequestId error={error} />
    </EmptyState>
  );
}

/** Whether people are ranked is not known: the libraries board shows without that choice. */
export function PeopleUnknown({ error, onRetry }: { error: unknown; onRetry: () => unknown }) {
  const t = useMessages(leaderboardMessages);
  const language = useLanguage();
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-lg border border-border px-4 py-3"
    >
      <p className="flex min-w-0 flex-1 basis-64 items-start gap-3 text-body">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 flex-none text-destructive" />
        <span className="min-w-0 [overflow-wrap:anywhere]">
          <span className="font-medium">{t.people.unknown}</span>{" "}
          <span className="text-muted-foreground">{failureReason(error, language)}</span>
          <RequestId error={error} />
        </span>
      </p>
      <RetryButton onRetry={onRetry} />
    </div>
  );
}

type M = (typeof leaderboardMessages)["en"];

function InterfaceLink({ t }: { t: M }) {
  return (
    <Link
      to="/account"
      search={{ tab: "interface" }}
      className="font-medium text-foreground underline underline-offset-4 outline-none focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring"
    >
      {t.people.interfaceLink}
    </Link>
  );
}

/** A short note under the controls: how the people board works, and how to be on it. */
function PeopleNote({
  t,
  tone,
  title,
  body,
}: {
  t: M;
  tone: "muted" | "notice";
  title: string;
  body: string;
}) {
  return (
    <div
      role="note"
      className={
        tone === "notice"
          ? "flex items-start gap-3 rounded-lg bg-route-soft px-4 py-3"
          : "flex items-start gap-3 rounded-lg border border-border px-4 py-3"
      }
    >
      <UsersRound aria-hidden="true" className="mt-0.5 size-4 flex-none text-muted-foreground" />
      <p className="text-body">
        <span className="font-medium">{title}</span>{" "}
        <span className="text-muted-foreground">
          {body} <InterfaceLink t={t} />.
        </span>
      </p>
    </div>
  );
}

/** How the people board works, and how to be on it: under the controls when it matters. */
export function PeopleNotes({
  peopleOn,
  board,
  shown,
}: {
  peopleOn: boolean;
  board: Board;
  shown: Leaderboard | undefined;
}) {
  const t = useMessages(leaderboardMessages);
  if (!peopleOn) {
    return <PeopleNote t={t} tone="muted" title={t.people.off} body={t.people.offBody} />;
  }
  const onBoard = shown?.entries.some((e) => e.you) || Boolean(shown?.you);
  if (board.subject !== "people" || !shown || onBoard) return null;
  return <PeopleNote t={t} tone="notice" title={t.people.notOn} body={t.people.notOnBody} />;
}
