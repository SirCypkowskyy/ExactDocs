import { ListOrdered } from "lucide-react";
import { useMemo } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { Badge } from "@/shared/ui/badge";
import { Count, LibraryCell, Person } from "@/shared/ui/data-table/cells";
import { DataTable } from "@/shared/ui/data-table/data-table";
import type { ColumnDef } from "@/shared/ui/data-table/features";
import { DataTablePagination } from "@/shared/ui/data-table/pagination";
import { DataTableToolbar } from "@/shared/ui/data-table/toolbar";
import { useDataTable } from "@/shared/ui/data-table/use-data-table";
import { Meter } from "@/shared/ui/meter";
import { Section } from "@/shared/ui/page";
import { LEADERBOARD_TABLE, TOP } from "../constants";
import { leaderboardMessages } from "../messages";
import {
  type Entry,
  keyOf,
  type Leaderboard,
  type LeaderboardView,
  type Metric,
  movementOf,
  nameOf,
  type Subject,
  shareOf,
} from "../model/leaderboard";
import { MovementMark } from "./movement";

type M = (typeof leaderboardMessages)["en"];

const columnsOf = (t: M, subject: Subject, metric: Metric, total: number): ColumnDef<Entry>[] => [
  {
    id: "rank",
    accessorKey: "rank",
    header: t.columns.rank,
    enableGlobalFilter: false,
    meta: { priority: 2, skeleton: "number", label: t.columns.rank },
    cell: ({ row }) => <span className="num font-semibold">#{row.original.rank}</span>,
  },
  {
    id: "name",
    accessorFn: nameOf,
    header: subject === "libraries" ? t.columns.library : t.columns.person,
    enableHiding: false,
    meta: { priority: 1, skeleton: "avatar" },
    cell: ({ row }) => {
      const e = row.original;
      return subject === "libraries" ? (
        <LibraryCell id={nameOf(e)} />
      ) : (
        <Person name={nameOf(e)}>
          {e.you && (
            <Badge tone="route" className="ml-1">
              {t.you}
            </Badge>
          )}
        </Person>
      );
    },
  },
  {
    id: "value",
    accessorKey: "value",
    header: t.metrics[metric],
    sortDescFirst: true,
    enableGlobalFilter: false,
    meta: { priority: 2, align: "end", skeleton: "number" },
    cell: ({ row }) => <Count value={row.original.value} />,
  },
  {
    id: "share",
    accessorFn: (e) => shareOf(e.value, total),
    header: t.columns.share,
    enableSorting: false,
    enableGlobalFilter: false,
    meta: { priority: 3, skeleton: "meter", className: "max-md:hidden", label: t.columns.share },
    cell: ({ row }) => {
      const share = shareOf(row.original.value, total);
      return (
        <span className="flex min-w-32 items-center gap-2">
          <Meter
            role="meter"
            value={share}
            label={t.shareOf(nameOf(row.original))}
            className="max-w-32"
          />
          <span className="num text-small text-muted-foreground">{share}%</span>
        </span>
      );
    },
  },
  {
    id: "change",
    accessorFn: (e) => e.previous_rank ?? -1,
    header: t.columns.change,
    enableSorting: false,
    enableGlobalFilter: false,
    meta: { priority: 3, label: t.columns.change },
    cell: ({ row }) => <MovementMark movement={movementOf(row.original)} words />,
  },
];

/** Ranks 11 and up: a client DataTable whose view (search, sort, page, size) is in the URL. */
export function RestTable({
  view,
  shown,
  busy,
  refetch,
}: {
  view: LeaderboardView;
  shown: Leaderboard;
  busy: boolean;
  refetch: () => unknown;
}) {
  const t = useMessages(leaderboardMessages);
  const { subject, metric, period, total } = shown;
  const rest = useMemo(() => shown.entries.slice(TOP), [shown]);
  const columns = useMemo(() => columnsOf(t, subject, metric, total), [t, subject, metric, total]);
  const model = useDataTable({
    config: LEADERBOARD_TABLE,
    search: view,
    columns,
    getRowId: keyOf,
    query: { data: rest, isPending: false, isError: false, isPlaceholderData: busy, refetch },
  });
  if (rest.length === 0) return null;
  return (
    <Section id="rest" title={t.rest} icon={<ListOrdered />}>
      <DataTableToolbar
        model={model}
        columns={false}
        search={{
          label: t.find,
          placeholder: subject === "libraries" ? t.findLibrary : t.findPerson,
        }}
      />
      <DataTable
        model={model}
        label={t.rest}
        rowLabel={nameOf}
        empty={{ icon: ListOrdered, title: t.empty[metric][period] }}
        noMatch={{ title: t.noMatch[subject] }}
      />
      <DataTablePagination model={model} />
    </Section>
  );
}
