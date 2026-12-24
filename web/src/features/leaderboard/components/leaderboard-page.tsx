import { useQuery } from "@tanstack/react-query";
import { useSearch } from "@tanstack/react-router";
import { Trophy } from "lucide-react";
import { type Language, useLanguage, useMessages } from "@/shared/lib/i18n";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { cn } from "@/shared/lib/utils";
import { EmptyState, Page, PageHeader, Section } from "@/shared/ui/page";
import { Skeleton } from "@/shared/ui/skeleton";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import { leaderboardQueryOptions, statsSettingsQueryOptions } from "../api/leaderboard";
import { useChoose } from "../hooks/use-choose";
import { leaderboardMessages } from "../messages";
import { boardOf, type Leaderboard, parseLeaderboardView } from "../model/leaderboard";
import { BoardControls } from "./board-controls";
import { BoardProblem, PeopleNotes, PeopleUnknown } from "./board-states";
import { Podium, PodiumSkeleton } from "./podium";
import { RestTable } from "./rest-table";

/*
 * Tools → Leaderboard (blocks-map §5.3, #510): the top ten as columns, ranks 11 and up in a
 * client DataTable. Subject, metric and period are segmented controls whose choice lives in the
 * URL with the table's view. The people board shows only while the operator turned it on, and
 * only people who opted in (Account → Interface); the libraries board is always there.
 */

const dateFormats = new Map<Language, Intl.DateTimeFormat>();

/** "Nov 23, 2026" / "23 lis 2026": a UTC day. */
function formatDate(day: string, language: Language): string {
  let format = dateFormats.get(language);
  if (!format) {
    format = new Intl.DateTimeFormat(language, { dateStyle: "medium", timeZone: "UTC" });
    dateFormats.set(language, format);
  }
  return format.format(new Date(`${day}T00:00:00Z`));
}

/** The board's dates under the page title: "Week: Nov 23, 2026 – Nov 29, 2026". */
function PeriodLine({ shown, failed }: { shown: Leaderboard | undefined; failed: boolean }) {
  const t = useMessages(leaderboardMessages);
  const language = useLanguage();
  if (failed) return null;
  return (
    <p role="status" className="mt-1 text-small">
      {shown ? (
        <>
          {t.periods[shown.period]}:{" "}
          {t.range(formatDate(shown.start, language), formatDate(shown.end, language))}
        </>
      ) : (
        <Skeleton className="pending-in inline-block h-4 w-48 align-middle" />
      )}
    </p>
  );
}

/** The top ten: the columns, or the board's skeleton, its failure or "nothing yet". */
function TopTen({
  shown,
  busy,
  failed,
  error,
  onRetry,
}: {
  shown: Leaderboard | undefined;
  busy: boolean;
  failed: boolean;
  error: unknown;
  onRetry: () => unknown;
}) {
  const t = useMessages(leaderboardMessages);
  const choose = useChoose();
  const body = failed ? (
    <BoardProblem
      error={error}
      onRetry={onRetry}
      onLibraries={() => choose({ subject: "libraries" })}
    />
  ) : !shown ? (
    <div aria-busy="true" className="pending-in">
      <span className="sr-only">{t.loading}</span>
      <PodiumSkeleton />
    </div>
  ) : (
    // While the next board loads the last one stays, dimmed, under its own metric and period.
    <div
      aria-busy={busy || undefined}
      className={cn("transition-opacity duration-(--dur-fast)", busy && "refreshing delay-150")}
    >
      {shown.entries.length === 0 ? (
        <EmptyState
          icon={<Trophy aria-hidden="true" />}
          title={t.empty[shown.metric][shown.period]}
        >
          {t.emptyBody}
        </EmptyState>
      ) : (
        <Podium entries={shown.entries} subject={shown.subject} metric={shown.metric} />
      )}
    </div>
  );
  return (
    <Section id="top" title={t.top} icon={<Trophy />}>
      {body}
    </Section>
  );
}

/** Tools → Leaderboard. */
export function LeaderboardPage() {
  const t = useMessages(leaderboardMessages);
  const heading = usePageTitle(t.title);
  const view = parseLeaderboardView(useSearch({ strict: false }) as Record<string, unknown>);
  const settings = useQuery(statsSettingsQueryOptions());
  const peopleOn = settings.data?.people_leaderboard ?? false;
  const board = boardOf(view, peopleOn);
  // Settings that failed only hide the choice of people: libraries are ranked either way.
  const query = useQuery({ ...leaderboardQueryOptions(board), enabled: !settings.isPending });
  // A board of the other subject (kept while the next loads) is never shown under this one.
  const shown = query.data?.subject === board.subject ? query.data : undefined;
  const failed = query.isError && !shown;

  return (
    <Page>
      <PageHeader
        title={t.title}
        icon={<Trophy />}
        headingRef={heading}
        description={
          <>
            <p>{t.description}</p>
            <PeriodLine shown={shown} failed={failed} />
          </>
        }
      />
      <div className="flex flex-col gap-8">
        <BoardControls board={board} peopleOn={peopleOn} />
        {settings.isLoadingError && (
          <PeopleUnknown error={settings.error} onRetry={settings.refetch} />
        )}
        {settings.data && <PeopleNotes peopleOn={peopleOn} board={board} shown={shown} />}
        {shown && <OutOfDate query={query} />}
        <TopTen
          shown={shown}
          busy={query.isPlaceholderData}
          failed={failed}
          error={query.error}
          onRetry={query.refetch}
        />
        {shown && (
          <RestTable
            view={view}
            shown={shown}
            busy={query.isPlaceholderData}
            refetch={query.refetch}
          />
        )}
        {shown?.you && (
          <p className="num rounded-lg bg-route-soft px-4 py-3 text-body font-medium">
            {t.yourRank(shown.you.rank, t.value[shown.metric](shown.you.value))}
          </p>
        )}
      </div>
    </Page>
  );
}
