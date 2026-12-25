import { ArrowRight, type LucideIcon, Users } from "lucide-react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Badge, type BadgeTone } from "@/shared/ui/badge";
import { LibraryCell, Person, RelativeTime } from "@/shared/ui/data-table/cells";
import type { ColumnDef } from "@/shared/ui/data-table/features";
import { CHANGE_LOOKS } from "../../constants";
import { messages } from "../../messages";
import { type AccessEvent, describeEvent } from "../../model/access-log";

/* The columns of the access log. */

export type Messages = (typeof messages)["en"];

export type ChangeLook = { icon: LucideIcon; tone: BadgeTone };

/** A grant that replaced a role reads as a change, not as a new role. */
const lookOf = (event: AccessEvent) =>
  event.change === "granted" && event.previous_role ? "changed" : event.change;

export const sentenceOf = (event: AccessEvent, language: ReturnType<typeof useLanguage>) =>
  describeEvent(event, language)
    .map((p) => p.text)
    .join("");

function EventSentence({ event }: { event: AccessEvent }) {
  const language = useLanguage();
  return (
    <span className="block [overflow-wrap:anywhere]">
      {describeEvent(event, language).map((part) => (
        <span
          key={part.key}
          className={cn(
            part.kind === "person" && "font-medium",
            part.kind === "group" && "font-mono text-small font-medium",
            part.kind === "role" && "rounded-sm bg-accent px-1.5 py-0.5 text-small",
          )}
        >
          {part.text}
        </span>
      ))}
    </span>
  );
}

function ChangeBadge({ event }: { event: AccessEvent }) {
  const t = useMessages(messages).list;
  const look = lookOf(event);
  const { icon: Icon, tone } = CHANGE_LOOKS[look];
  return (
    <Badge tone={tone}>
      <Icon aria-hidden="true" className="size-3" />
      {t.change[look]}
    </Badge>
  );
}

function Subject({ event }: { event: AccessEvent }) {
  if (!event.subject) return <span className="text-muted-foreground">–</span>;
  if (event.kind !== "group") return <Person name={event.subject} />;
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span className="inline-flex size-6 flex-none items-center justify-center rounded-full bg-secondary text-muted-foreground">
        <Users aria-hidden="true" className="size-3.5" />
      </span>
      <span className="font-mono text-mono [overflow-wrap:anywhere]">{event.subject}</span>
    </span>
  );
}

/** "viewer → admin" on screen, "from viewer to admin" for a screen reader. */
function RoleChange({ event }: { event: AccessEvent }) {
  const t = useMessages(messages);
  if (!event.role) return <span className="text-muted-foreground">–</span>;
  const name = (role: string) => t.sentence.roles[role] ?? role;
  if (!event.previous_role) return <span>{name(event.role)}</span>;
  const from = name(event.previous_role);
  const to = name(event.role);
  return (
    <span className="whitespace-nowrap">
      <span aria-hidden="true" className="inline-flex items-center gap-1">
        <span className="text-muted-foreground">{from}</span>
        <ArrowRight className="size-3.5 text-muted-foreground" />
        {to}
      </span>
      <span className="sr-only">{t.list.fromTo(from, to)}</span>
    </span>
  );
}

function Actor({ event }: { event: AccessEvent }) {
  const t = useMessages(messages).sentence;
  if (event.actor) return <Person name={event.actor} />;
  return <span className="text-muted-foreground">{t.instance}</span>;
}

// Built once per language (and log): a cell is rendered as a component, so a new function would
// remount it. The API sorts by when, library and change.
export const columnsOf = (t: Messages, everyLibrary: boolean): ColumnDef<AccessEvent>[] => [
  {
    // The sentence titles a phone's card; on a wider screen the columns below say the same.
    id: "event",
    header: t.list.columns.event,
    enableSorting: false,
    enableHiding: false,
    meta: { priority: 1, className: "hidden" },
    cell: ({ row }) => <EventSentence event={row.original} />,
  },
  {
    accessorKey: "at",
    header: t.list.columns.when,
    sortDescFirst: true,
    enableHiding: false,
    meta: { priority: 2 },
    cell: ({ row }) => <RelativeTime iso={row.original.at} />,
  },
  ...(everyLibrary
    ? [
        {
          accessorKey: "library",
          header: t.list.columns.library,
          meta: { priority: 3, skeleton: "avatar" },
          // A role rule's change names no library.
          cell: ({ row }) =>
            row.original.library ? (
              <LibraryCell id={row.original.library} />
            ) : (
              <span className="text-muted-foreground">–</span>
            ),
        } satisfies ColumnDef<AccessEvent>,
      ]
    : []),
  {
    accessorKey: "change",
    header: t.list.columns.change,
    meta: { skeleton: "pill" },
    cell: ({ row }) => <ChangeBadge event={row.original} />,
  },
  {
    accessorKey: "subject",
    header: t.list.columns.subject,
    enableSorting: false,
    meta: { skeleton: "avatar" },
    cell: ({ row }) => <Subject event={row.original} />,
  },
  {
    accessorKey: "role",
    header: t.list.columns.role,
    enableSorting: false,
    meta: { className: "max-lg:hidden" },
    cell: ({ row }) => <RoleChange event={row.original} />,
  },
  {
    accessorKey: "actor",
    header: t.list.columns.by,
    enableSorting: false,
    meta: { skeleton: "avatar", className: "max-lg:hidden" },
    cell: ({ row }) => <Actor event={row.original} />,
  },
];
