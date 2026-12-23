import { type UseQueryResult, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { BUDGET_NEAR } from "@/shared/config/ai-queries";
import { card } from "@/shared/config/recipes";
import { formatMoney } from "@/shared/lib/format";
import { formatNumber, useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Meter } from "@/shared/ui/meter";
import { Skeleton } from "@/shared/ui/skeleton";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import {
  aiUsageQueryOptions,
  jobStatsQueryOptions,
  libraryCountsQueryOptions,
  weekUsageQueryOptions,
} from "../api/overview";
import { tilesGrid } from "../constants";
import { overviewMessages } from "../messages";
import { monthSpendOf, todayOf } from "../model/overview";
import { BlockProblem } from "./block-problem";

/**
 * One stat tile: a label, the figure (`text-figure`, no colour unless something is wrong), a line.
 * The figure stands alone, so its figures are proportional: tabular ones widen this face's full stop.
 */
function Tile({
  label,
  query,
  figure,
  children,
}: {
  label: string;
  /** The figure's query; none in the page's skeleton. */
  query?: Pick<UseQueryResult, "data" | "isError" | "isRefetchError" | "error" | "refetch">;
  figure?: ReactNode;
  children?: ReactNode;
}) {
  const t = useMessages(overviewMessages).tiles;
  return (
    <li className={cn(card, "flex min-w-0 flex-col gap-1 p-4")}>
      <p className="text-small text-muted-foreground">{label}</p>
      {query?.data === undefined && !query?.isError && (
        <>
          <Skeleton className="h-[2.125rem] w-20" />
          <Skeleton className="h-4.5 w-32" />
        </>
      )}
      {query?.data === undefined && query?.isError && (
        <BlockProblem message={t.failed} error={query.error} onRetry={query.refetch} />
      )}
      {query?.data !== undefined && (
        <>
          <p className="text-figure">{figure}</p>
          <div className="text-small text-muted-foreground">{children}</div>
          <OutOfDate query={query} />
        </>
      )}
    </li>
  );
}

/** The tiles' frame before anything is known: the same grid, bars where the values go. */
export function StatTilesSkeleton() {
  const t = useMessages(overviewMessages).tiles;
  return (
    <ul aria-label={t.label} className={tilesGrid}>
      {[t.libraries, t.jobsToday, t.spend, t.reads].map((label) => (
        <Tile key={label} label={label} />
      ))}
    </ul>
  );
}

function LibrariesTile() {
  const t = useMessages(overviewMessages).tiles;
  const language = useLanguage();
  const query = useQuery(libraryCountsQueryOptions());
  const { data } = query;
  return (
    <Tile label={t.libraries} query={query} figure={data && formatNumber(data.libraries, language)}>
      {data && t.holding(data.versions, data.articles)}
    </Tile>
  );
}

function JobsTile({ from }: { from: string }) {
  const t = useMessages(overviewMessages).tiles;
  const language = useLanguage();
  const query = useQuery(jobStatsQueryOptions(from));
  const { data } = query;
  const today = data && todayOf(data);
  return (
    <Tile label={t.jobsToday} query={query} figure={today && formatNumber(today.total, language)}>
      {today && today.failed > 0 && (
        <Link
          to="/jobs"
          search={{ state: ["failed"], created: "24h" }}
          aria-label={`${t.failedToday(today.failed)}. ${t.showFailed}`}
          className="font-medium text-destructive-ink underline-offset-4 outline-none focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring can-hover:hover:underline"
        >
          {t.failedToday(today.failed)}
        </Link>
      )}
      {today && today.failed === 0 && t.failedToday(0)}
    </Tile>
  );
}

function SpendTile() {
  const t = useMessages(overviewMessages).tiles;
  const language = useLanguage();
  const query = useQuery(aiUsageQueryOptions());
  const { data } = query;
  const spend = data && monthSpendOf(data);
  const used = spend?.limit ? Math.round((spend.usd / spend.limit) * 100) : null;
  const tone =
    used === null
      ? "route"
      : used >= 100
        ? "destructive"
        : used >= BUDGET_NEAR
          ? "warning"
          : "route";
  return (
    <Tile label={t.spend} query={query} figure={spend && formatMoney(spend.usd, language)}>
      {spend && (spend.limit === null || used === null) && t.noBudget}
      {spend && spend.limit !== null && used !== null && (
        <span className="flex flex-col gap-1.5">
          <span>{t.budget(formatMoney(spend.limit, language))}</span>
          <Meter role="meter" value={used} label={t.budgetUsed} tone={tone} />
        </span>
      )}
    </Tile>
  );
}

function ReadsTile() {
  const t = useMessages(overviewMessages).tiles;
  const language = useLanguage();
  const query = useQuery(weekUsageQueryOptions());
  const { data } = query;
  return (
    <Tile label={t.reads} query={query} figure={data && formatNumber(data.total.reads, language)}>
      {data && t.readsBreakdown(data.total.searches, data.total.answers)}
    </Tile>
  );
}

/** Libraries, today's jobs, this month's AI spend and this week's reads, each loading on its own. */
export function StatTiles({ jobsFrom }: { jobsFrom: string }) {
  const t = useMessages(overviewMessages).tiles;
  return (
    <ul aria-label={t.label} className={tilesGrid}>
      <LibrariesTile />
      <JobsTile from={jobsFrom} />
      <SpendTile />
      <ReadsTile />
    </ul>
  );
}
