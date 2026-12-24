import { Ban, KeyRound, LogIn, ShieldCheck, UserRound } from "lucide-react";
import { type Language, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { Chips, Count, Person, RelativeTime } from "@/shared/ui/data-table/cells";
import type { ColumnDef } from "@/shared/ui/data-table/features";
import { messages } from "../../messages";
import { type RoleRuleList, rulesOf } from "../../model/role-rule";
import type { User } from "../../model/user";
import { rulesMessages } from "../../rules-messages";
import { RulesCell } from "../rule-cells";

/* The columns of the users table. */

export type UsersMessages = (typeof messages)["en"];

/** A provider's name in words, when it is configured; else its name as the account shows it. */
export type ProviderNames = ReadonlyMap<string, string>;

function UserCell({ user, you }: { user: User; you: boolean }) {
  const t = useMessages(messages).row;
  return (
    <span className={cn("flex min-w-0", user.disabled && "text-muted-foreground")}>
      <Person name={user.username}>{you && <Badge tone="route">{t.you}</Badge>}</Person>
    </span>
  );
}

function SignInCell({ user, names }: { user: User; names: ProviderNames }) {
  const t = useMessages(messages).row;
  const Icon = user.provider ? LogIn : KeyRound;
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5 text-muted-foreground">
      <Icon aria-hidden="true" className="size-3.5 flex-none" />
      <span className="truncate">
        {user.provider ? (names.get(user.provider) ?? user.provider) : t.password}
      </span>
    </span>
  );
}

// Built once per language and operator: a cell is rendered as a component, so a new function
// would remount it.
export const columnsOf = (
  m: UsersMessages,
  me: string,
  names: ProviderNames,
  rules: RoleRuleList | undefined,
  language: Language,
): ColumnDef<User>[] => [
  {
    accessorKey: "username",
    header: m.list.columns.account,
    enableHiding: false,
    meta: { priority: 1, skeleton: "avatar" },
    cell: ({ row }) => <UserCell user={row.original} you={row.original.id === me} />,
  },
  {
    accessorKey: "role",
    header: m.list.columns.role,
    meta: { priority: 2, skeleton: "pill" },
    cell: ({ row }) => {
      const Icon = row.original.role === "admin" ? ShieldCheck : UserRound;
      // An admin through an instance_admin rule (admin_groups among them) says so.
      const fromRule =
        row.original.role === "admin" &&
        rulesOf(row.original.rules ?? [], rules).some((r) => r.grant === "instance_admin");
      return (
        <span className="inline-flex flex-wrap items-center gap-1.5">
          <Badge>
            <Icon aria-hidden="true" className="size-3" />
            {m.roles[row.original.role]}
          </Badge>
          {fromRule && (
            <span className="text-small text-muted-foreground">
              {rulesMessages[language].origin.fromRule}
            </span>
          )}
        </span>
      );
    },
  },
  {
    id: "sign_in",
    header: m.list.signIn,
    enableSorting: false,
    meta: { label: m.list.signIn, className: "max-md:hidden" },
    cell: ({ row }) => <SignInCell user={row.original} names={names} />,
  },
  {
    id: "groups",
    header: m.list.groups,
    enableSorting: false,
    meta: { label: m.list.groups, className: "max-lg:hidden" },
    cell: ({ row }) => (
      <Chips
        items={row.original.groups ?? []}
        more={(n) => m.list.moreGroups(n, row.original.username)}
        title={m.list.allGroups(row.original.username)}
      />
    ),
  },
  {
    id: "rules",
    header: rulesMessages[language].origin.rules,
    enableSorting: false,
    meta: { label: rulesMessages[language].origin.rules, className: "max-lg:hidden" },
    cell: ({ row }) => <RulesCell user={row.original} rules={rules} />,
  },
  {
    id: "status",
    header: m.list.columns.status,
    enableSorting: false,
    meta: { priority: 2, skeleton: "pill", label: m.list.columns.status },
    cell: ({ row }) =>
      row.original.disabled ? (
        <Badge>
          <Ban aria-hidden="true" className="size-3" />
          {m.row.disabled}
        </Badge>
      ) : (
        <span className="text-muted-foreground">{m.row.active}</span>
      ),
  },
  {
    accessorKey: "created_at",
    header: m.list.columns.created,
    sortDescFirst: true,
    meta: { priority: 3, className: "max-xl:hidden" },
    cell: ({ row }) => <RelativeTime iso={row.original.created_at} />,
  },
  {
    // Kept to the hour by the server: the tooltip's exact time says so.
    accessorKey: "last_active_at",
    header: m.list.columns.lastActive,
    sortDescFirst: true,
    meta: { priority: 3, label: m.list.columns.lastActive },
    cell: ({ row }) => <RelativeTime iso={row.original.last_active_at} empty={m.list.never} />,
  },
  {
    accessorKey: "token_count",
    header: m.list.columns.tokens,
    sortDescFirst: true,
    meta: { align: "end", skeleton: "number", className: "max-md:hidden" },
    cell: ({ row }) => (
      <Count value={row.original.token_count} muted={row.original.token_count === 0} />
    ),
  },
];
