import { Layers, LibraryBig, type LucideIcon, Server, UserRound } from "lucide-react";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import type { Draft } from "./components/mode-settings";
import type { ScopeKind } from "./model/usage-view";

/** The roles the AI page lists, in the server's order, before it has answered. */
export const SKELETON_ROLES = ["embedding", "reranker", "llm", "judge"] as const;

/** A mode picker's rows: "no mode of its own" and the five modes. */
export const SKELETON_MODES = [0, 1, 2, 3, 4, 5] as const;

/** How often the embedding progress is asked for while something is being embedded. */
export const EMBEDDING_POLL_MS = 5_000;

export const NEW_RULE: Draft = { kind: "group", subject: "", modes: ["bm25"] };

export const SCOPE_ICONS: Record<ScopeKind, LucideIcon> = {
  instance: Server,
  embedding: Layers,
  library: LibraryBig,
  user: UserRound,
};

export const HIDDEN_USAGE_COLUMNS = { scope: false, budget: false };

export const money = {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
} as const;

/** What a scope is: the instance, embedding runs, a library or an account. */
export const SCOPE_KINDS = ["instance", "embedding", "library", "user"] as const;

/** Where a scope stands against its budgets: the tightest one decides. */
export const BUDGET_STATES = ["reached", "near", "within", "none"] as const;

/** Sorted by name, by what was spent today or this month, or by the share of a budget used. */
export const USAGE_TABLE: TableConfig = {
  id: "ai-usage",
  sortFields: ["name", "day", "month", "used"],
};
