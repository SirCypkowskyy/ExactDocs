import { Ban, CircleCheck, KeyRound, LogIn, ShieldCheck, UserRound } from "lucide-react";
import type { TableFilter } from "@/shared/ui/data-table/use-data-table";
import { PASSWORD_PROVIDER, USER_ROLES, USER_STATUSES } from "../../constants";
import type { ProviderNames, UsersMessages } from "./columns";

/* The filters of the users table. */

/**
 * The sign-in filter's choices: a password, each configured provider, and any other the URL names
 * (an account can come from a provider that is no longer configured).
 */
function providerOptions(m: UsersMessages, names: ProviderNames, picked: readonly string[]) {
  const others = picked.filter((p) => p !== PASSWORD_PROVIDER && !names.has(p));
  return [
    { value: PASSWORD_PROVIDER, label: m.row.password, icon: KeyRound },
    ...[...names].map(([name, label]) => ({ value: name, label, icon: LogIn })),
    ...others.map((name) => ({ value: name, label: name, icon: LogIn })),
  ];
}

export const filtersOf = (
  m: UsersMessages,
  names: ProviderNames,
  picked: readonly string[],
): TableFilter[] => [
  {
    id: "role",
    title: m.list.role,
    options: USER_ROLES.map((r) => ({
      value: r,
      label: m.roles[r],
      icon: r === "admin" ? ShieldCheck : UserRound,
    })),
  },
  {
    id: "status",
    title: m.list.status,
    options: USER_STATUSES.map((s) => ({
      value: s,
      label: m.list[s],
      icon: s === "active" ? CircleCheck : Ban,
    })),
  },
  { id: "provider", title: m.list.signIn, options: providerOptions(m, names, picked) },
];
