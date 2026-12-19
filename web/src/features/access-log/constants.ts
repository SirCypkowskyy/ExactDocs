import {
  ArrowRightLeft,
  ListMinus,
  ListPlus,
  Plus,
  Trash2,
  UserCheck,
  UserMinus,
  UserPen,
} from "lucide-react";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import type { ChangeLook } from "./components/access-log-list";
import type { Change, WhenPreset } from "./model/access-log";

export const accessLogKey = ["access-log"] as const;

/** Libraries offered by the operators' library filter per request: the API's largest page. */
export const PICKER_LIMIT = 200;

export const CHANGE_LOOKS: Record<Change | "changed", ChangeLook> = {
  granted: { icon: UserCheck, tone: "neutral" },
  changed: { icon: UserPen, tone: "neutral" },
  revoked: { icon: UserMinus, tone: "neutral" },
  ownership_transferred: { icon: ArrowRightLeft, tone: "neutral" },
  library_created: { icon: Plus, tone: "neutral" },
  library_deleted: { icon: Trash2, tone: "destructive" },
  rule_added: { icon: ListPlus, tone: "neutral" },
  rule_removed: { icon: ListMinus, tone: "neutral" },
};

/** Every change the log records, in the order the filter offers them. */
export const CHANGES = [
  "granted",
  "revoked",
  "ownership_transferred",
  "library_created",
  "library_deleted",
  "rule_added",
  "rule_removed",
] as const satisfies readonly Change[];

export const LIBRARY_ID = /^\/[^/\s]+\/[^/\s]+$/;

/** Every library's log (operators) and one library's (its admins): newest first unless sorted. */
export const ACCESS_LOG_TABLE: TableConfig = {
  id: "access-log",
  sortFields: ["at", "library", "change"],
  defaultSort: "-at",
};

export const LIBRARY_ACCESS_LOG_TABLE: TableConfig = {
  id: "library-access-log",
  sortFields: ["at", "change"],
  defaultSort: "-at",
};

/** "Within" presets of the date filter; a custom range is written `from..to` (days, both kept). */
export const WHEN_PRESETS = ["24h", "7d", "30d"] as const;

/** A day as the URL writes it: `YYYY-MM-DD`. */
export const DAY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

export const WITHIN_MS: Record<WhenPreset, number> = {
  "24h": 86_400_000,
  "7d": 7 * 86_400_000,
  "30d": 30 * 86_400_000,
};
