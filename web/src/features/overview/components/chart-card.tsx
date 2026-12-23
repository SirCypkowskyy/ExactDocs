import type { UseQueryResult } from "@tanstack/react-query";
import { BarChart3, Table2 } from "lucide-react";
import { lazy, type ReactNode, Suspense, useId, useState } from "react";
import { card } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Skeleton } from "@/shared/ui/skeleton";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TableRowHeader,
} from "@/shared/ui/table";
import { overviewMessages } from "../messages";
import type { ChartRow } from "../model/overview";
import type { BarChartProps, ChartSeries } from "./bar-chart";
import { BlockProblem } from "./block-problem";

// Recharts lives only in this lazily loaded chunk (owner's decision; blocks-map §5.2).
const OverviewBarChart = lazy(() => import("./bar-chart"));

/** The chart's frame while its data or its chunk loads: the final size, no pulse. */
export function ChartSkeleton() {
  return <Skeleton className="h-48 w-full" />;
}

/** What the card needs of its query. Loaded numbers stay when a refresh fails. */
type ChartQuery = Pick<
  UseQueryResult,
  "data" | "isError" | "isRefetchError" | "error" | "isPlaceholderData" | "refetch"
>;

interface ChartData {
  rows: readonly ChartRow[];
  series: readonly ChartSeries[];
  formatDay: BarChartProps["formatDay"];
  formatValue: BarChartProps["formatValue"];
  formatTick?: BarChartProps["formatTick"];
}

/** The same numbers as the chart, one row per day. */
function ChartTable({
  rows,
  series,
  formatDay,
  formatValue,
  titleId,
}: ChartData & { titleId: string }) {
  const t = useMessages(overviewMessages).charts;
  return (
    <Table containerClassName="max-h-72 overflow-y-auto" aria-labelledby={titleId}>
      <TableHeader>
        <TableRow>
          <TableHead scope="col">{t.day}</TableHead>
          {series.map((s) => (
            <TableHead key={s.key} scope="col" className="text-right">
              {s.label}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.day}>
            <TableRowHeader>{formatDay(row.day)}</TableRowHeader>
            {series.map((s) => (
              <TableCell key={s.key} className="num text-right">
                {formatValue(Number(row[s.key] ?? 0))}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** What each colour of a stacked chart stands for. */
function Legend({ series }: { series: readonly ChartSeries[] }) {
  return (
    <ul aria-hidden="true" className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-small">
      {series.map((s) => (
        <li key={s.key} className="flex items-center gap-1.5 text-muted-foreground">
          <span className="size-2.5 flex-none rounded-[2px]" style={{ background: s.color }} />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

/** The chart as a picture named by the card's title and described by its summary, and a legend. */
function ChartPicture({
  titleId,
  summaryId,
  stacked,
  ...data
}: ChartData & { titleId: string; summaryId: string; stacked: boolean }) {
  return (
    <div className="fade-in">
      <div role="img" aria-labelledby={titleId} aria-describedby={summaryId}>
        <Suspense fallback={<ChartSkeleton />}>
          <OverviewBarChart {...data} stacked={stacked} />
        </Suspense>
      </div>
      {stacked && <Legend series={data.series} />}
    </div>
  );
}

/** The card's body: a skeleton, the failure, nothing counted, the chart or table. */
function ChartBody({
  query,
  rows,
  asTable,
  ...rest
}: Omit<ChartData, "rows"> & {
  query: ChartQuery;
  rows: readonly ChartRow[] | undefined;
  asTable: boolean;
  titleId: string;
  summaryId: string;
  stacked: boolean;
}) {
  const t = useMessages(overviewMessages).charts;
  if (!rows && query.isError)
    return <BlockProblem message={t.failed} error={query.error} onRetry={query.refetch} />;
  if (!rows)
    return (
      <>
        <ChartSkeleton />
        {rest.stacked && <Legend series={rest.series} />}
      </>
    );
  if (rows.length === 0) return <p className="text-body text-muted-foreground">{t.empty}</p>;
  return asTable ? <ChartTable rows={rows} {...rest} /> : <ChartPicture rows={rows} {...rest} />;
}

/** The title and the headline figure (a bar while it loads). */
function ChartHeading({
  titleId,
  title,
  figure,
  query,
}: {
  titleId: string;
  title: string;
  figure: ReactNode;
  query: ChartQuery;
}) {
  return (
    <div className="min-w-0">
      <h3 id={titleId} className="text-section font-semibold">
        {title}
      </h3>
      {query.data !== undefined ? (
        <p className="mt-1 text-figure">{figure}</p>
      ) : (
        !query.isError && <Skeleton className="mt-1 h-[2.125rem] w-28" />
      )}
    </div>
  );
}

/**
 * One chart card (after the free shadcnblocks chart-card1 / chart-card3): a title, the headline
 * figure, the chart, and "Show as table" for the same numbers. The chart is an image named by the
 * title and described by a one-sentence summary; the table is the accessible twin for everyone.
 */
export function ChartCard({
  title,
  figure,
  summary,
  rows,
  stacked = false,
  query,
  ...data
}: Omit<ChartData, "rows"> & {
  title: string;
  figure: ReactNode;
  summary: string;
  rows: readonly ChartRow[] | undefined;
  stacked?: boolean;
  query: ChartQuery;
}) {
  const t = useMessages(overviewMessages).charts;
  const [asTable, setAsTable] = useState(false);
  const id = useId();
  const titleId = `${id}-title`;
  const summaryId = `${id}-summary`;
  const ready = rows !== undefined && rows.length > 0;
  const busy = query.isPlaceholderData;
  return (
    <section
      aria-labelledby={titleId}
      aria-busy={busy || undefined}
      className={cn(card, "flex min-w-0 flex-col p-4")}
    >
      <div
        className={cn(
          "flex flex-wrap items-start justify-between gap-x-4 gap-y-2",
          busy && "refreshing",
        )}
      >
        <ChartHeading titleId={titleId} title={title} figure={figure} query={query} />
        {ready && (
          <Button
            variant="ghost"
            size="sm"
            aria-pressed={asTable}
            onClick={() => setAsTable((v) => !v)}
          >
            {asTable ? (
              <BarChart3 aria-hidden="true" data-icon-motion="pop" />
            ) : (
              <Table2 aria-hidden="true" data-icon-motion="pop" />
            )}
            {t.showTable}
          </Button>
        )}
      </div>
      <div className={cn("mt-4 min-w-0", busy && "refreshing")}>
        <OutOfDate query={query} />
        <ChartBody
          {...data}
          query={query}
          rows={rows}
          asTable={asTable}
          titleId={titleId}
          summaryId={summaryId}
          stacked={stacked}
        />
        {/* The sentence names the range, so it waits for the range's own numbers. */}
        {rows && !busy ? (
          <p id={summaryId} className="mt-2 text-small text-muted-foreground">
            {summary}
          </p>
        ) : (
          (rows || !query.isError) && <Skeleton className="mt-2 h-4.5 w-3/4" />
        )}
      </div>
    </section>
  );
}
