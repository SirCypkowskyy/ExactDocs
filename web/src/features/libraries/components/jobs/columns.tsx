import { STATE_LOOKS } from "@/shared/config/data-table";
import { Badge } from "@/shared/ui/badge";
import { LibraryCell, RelativeTime, VersionCell } from "@/shared/ui/data-table/cells";
import type { ColumnDef } from "@/shared/ui/data-table/features";
import type { TableFilter, TableParam } from "@/shared/ui/data-table/use-data-table";
import { JOB_KINDS, JOB_ORIGINS, JOB_STATES, QUEUED_WITHIN } from "../../constants";
import type { Job } from "../../model/library";
import { ProgressCell, StartedBy, StateCell, Took } from "./cells";
import { type JobsMessages, nameOf } from "./words";

/* The jobs table's columns, filters and URL parameters, in one language. */

// Built once per language: a cell is rendered as a component, so a new function would remount it.
export const columnsOf = (t: JobsMessages): ColumnDef<Job>[] => [
  {
    accessorKey: "id",
    header: "#",
    sortDescFirst: true,
    meta: { label: t.columns.id, skeleton: "mono", className: "max-lg:hidden" },
    cell: ({ row }) => (
      <span className="font-mono text-mono text-muted-foreground">
        {/* The end of the ID: its start is a timestamp, the same for jobs queued together. */}
        {row.original.id.slice(-8)}
      </span>
    ),
  },
  {
    accessorKey: "library",
    header: t.columns.library,
    enableHiding: false,
    meta: { priority: 1, skeleton: "avatar" },
    cell: ({ row }) => <LibraryCell id={row.original.library} />,
  },
  {
    accessorKey: "version",
    header: t.columns.version,
    enableSorting: false,
    meta: { priority: 2, skeleton: "mono" },
    cell: ({ row }) => (
      <VersionCell
        version={row.original.version}
        sha={row.original.commit_sha}
        empty={t.allVersions}
      />
    ),
  },
  {
    accessorKey: "kind",
    header: t.columns.kind,
    meta: { priority: 3, skeleton: "pill" },
    cell: ({ row }) => <Badge>{nameOf(t.kinds, row.original.kind)}</Badge>,
  },
  {
    accessorKey: "state",
    header: t.columns.state,
    enableHiding: false,
    meta: { priority: 2, skeleton: "pill" },
    cell: ({ row }) => <StateCell job={row.original} />,
  },
  {
    id: "progress",
    header: t.columns.progress,
    enableSorting: false,
    meta: { skeleton: "meter", className: "max-md:hidden" },
    cell: ({ row }) => <ProgressCell job={row.original} />,
  },
  {
    accessorKey: "origin",
    header: t.columns.origin,
    enableSorting: false,
    meta: { className: "max-xl:hidden" },
    cell: ({ row }) => (
      <span className="text-muted-foreground">{nameOf(t.origins, row.original.origin)}</span>
    ),
  },
  {
    id: "created_by",
    header: t.columns.startedBy,
    enableSorting: false,
    meta: { skeleton: "avatar", className: "max-lg:hidden" },
    cell: ({ row }) => <StartedBy job={row.original} />,
  },
  {
    accessorKey: "created_at",
    header: t.columns.queued,
    sortDescFirst: true,
    meta: { priority: 3 },
    cell: ({ row }) => <RelativeTime iso={row.original.created_at} />,
  },
  {
    id: "took",
    header: t.columns.took,
    enableSorting: false,
    meta: { className: "max-md:hidden" },
    cell: ({ row }) => <Took job={row.original} />,
  },
];

export const filtersOf = (t: JobsMessages): TableFilter[] => [
  {
    id: "state",
    title: t.state,
    options: JOB_STATES.map((s) => ({
      value: s,
      label: t.states[s],
      ...(STATE_LOOKS[s] && { icon: STATE_LOOKS[s].icon }),
    })),
  },
  {
    id: "kind",
    title: t.kind,
    options: JOB_KINDS.map((k) => ({ value: k, label: t.kinds[k] })),
  },
  {
    id: "origin",
    title: t.columns.origin,
    options: JOB_ORIGINS.map((o) => ({ value: o, label: nameOf(t.origins, o) })),
  },
  {
    id: "created",
    title: t.columns.queued,
    single: true,
    options: QUEUED_WITHIN.map((w) => ({ value: w, label: t.within[w] })),
  },
];

export const paramsOf = (t: JobsMessages): TableParam[] => [
  { id: "library", title: t.columns.library, mono: true },
  { id: "version", title: t.columns.version, mono: true },
];
