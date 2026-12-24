import { KeyRound, ListChecks, type LucideIcon, Users } from "lucide-react";
import type { SkeletonCell } from "@/shared/ui/data-table/states";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import type { UsersViewName } from "./components/users-views";
import type { RuleGrant } from "./model/role-rule";
import type { Role } from "./model/user";

export const roleRulesKey = ["role-rules"] as const;

/**
 * What a rule change makes stale: the rules, the accounts' rules, every library's sharing page
 * ("From role rules") and the access log. The other slices' keys are named by prefix only.
 */
export const RULE_CHANGE_KEYS = [roleRulesKey, ["users"], ["sharing"], ["access-log"]] as const;

/** The rules table's columns while it loads. */
export const RULE_SKELETON: readonly SkeletonCell[] = [
  { id: "source", shape: "mono" },
  { id: "grant" },
  { id: "provider", className: "max-md:hidden" },
  { id: "by", shape: "avatar", className: "max-md:hidden" },
];

export const usersKey = ["users"] as const;

export const USERS_VIEWS: readonly {
  name: UsersViewName;
  to: "/users" | "/users/tokens" | "/users/rules";
  icon: LucideIcon;
}[] = [
  { name: "accounts", to: "/users", icon: Users },
  { name: "tokens", to: "/users/tokens", icon: KeyRound },
  { name: "rules", to: "/users/rules", icon: ListChecks },
];

/** Expired (`expired=true`) or still valid (`expired=false`). */
export const TOKEN_EXPIRIES = ["expired", "valid"] as const;

/** Never used (`unused=true`) or used at least once (`unused=false`). */
export const TOKEN_USES = ["unused", "used"] as const;

/** The tokens table (DataTable v2): newest first unless sorted by another of the API's fields. */
export const ALL_TOKENS_TABLE: TableConfig = {
  id: "all-tokens",
  sortFields: ["created_at", "name", "expires_at", "last_used_at", "owner"],
  defaultSort: "-created_at",
};

/** An account ID: letters, digits, `-` and `_` (the server's are 32 hex digits). */
export const ACCOUNT_ID = /^[\w-]{1,64}$/;

export const USER_ROLES = ["admin", "user"] as const;

export const USER_STATUSES = ["active", "disabled"] as const;

/** The `provider` filter's value for an account that signs in with a password. */
export const PASSWORD_PROVIDER = "password";

/** A sign-in provider's name, as the server allows it (`password` is never one). */
export const PROVIDER_NAME = /^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$/;

/** The users table (DataTable v2): sorted by the API's fields, oldest first as the API does. */
export const USERS_TABLE: TableConfig = {
  id: "users",
  sortFields: ["username", "role", "created_at", "last_active_at", "token_count"],
  defaultSort: "created_at",
};

/** The grants the form offers, in its order. */
export const RULE_GRANTS: readonly RuleGrant[] = [
  "viewer",
  "contributor",
  "admin",
  "create_libraries",
  "instance_admin",
];

/** The sign-in throttle keeps its own keys under `<username>@address:`, so no account may. */
export const RESERVED_IN_USERNAME = "@address:";

/** The roles the create form offers, in its order; their names are in the catalogue. */
export const ROLES: readonly Role[] = ["user", "admin"];
