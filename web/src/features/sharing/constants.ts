import { Eye, type LucideIcon, Pencil, ShieldCheck, UserRound, Users } from "lucide-react";
import type { IconMotion } from "@/shared/ui/button";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import type { Role } from "./messages";
import type { GrantedRole } from "./model/grant";

export const KIND_ICONS = { user: UserRound, group: Users } as const;

/** A role offered in a row's menu, by its icon and reaction. */
export const ROLE_ICONS: Record<GrantedRole, { icon: LucideIcon; motion: IconMotion }> = {
  viewer: { icon: Eye, motion: "pop" },
  contributor: { icon: Pencil, motion: "tilt" },
  admin: { icon: ShieldCheck, motion: "pop" },
};

export const SKELETON_ROWS = [
  ["w-24", "w-14", "w-40"],
  ["w-20", "w-14", "w-40"],
  ["w-28", "w-14", "w-40"],
  ["w-32", "w-16", "w-20"],
] as const;

export const ROLE_LOWER: Record<Role, string> = {
  viewer: "viewer",
  contributor: "contributor",
  admin: "admin",
  creator: "creator",
};

/** Polish: "zmień rolę na: czytelnik" (nominative). */
export const ROLE_NOMINATIVE: Record<Role, string> = {
  viewer: "czytelnik",
  contributor: "współtwórca",
  admin: "administrator",
  creator: "twórca",
};

/** Polish: "jest teraz czytelnikiem" (instrumental), "traci rolę czytelnika" (genitive). */
export const ROLE_INSTRUMENTAL: Record<Role, string> = {
  viewer: "czytelnikiem",
  contributor: "współtwórcą",
  admin: "administratorem",
  creator: "twórcą",
};

export const ROLE_GENITIVE: Record<Role, string> = {
  viewer: "czytelnika",
  contributor: "współtwórcy",
  admin: "administratora",
  creator: "twórcy",
};

export const GRANT_KINDS = ["user", "group"] as const;

export const GRANT_ROLES = ["viewer", "contributor", "admin", "creator"] as const;

/** The grants table (DataTable v2): the API sorts by these, users then groups by default. */
export const GRANTS_TABLE: TableConfig = {
  id: "grants",
  sortFields: ["kind", "subject", "role"],
  defaultSort: "kind",
};
