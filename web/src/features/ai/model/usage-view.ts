import { BUDGET_NEAR } from "@/shared/config/ai-queries";
import {
  parseFacet,
  parseTableSearch,
  type TableSearch,
} from "@/shared/ui/data-table/table-search";
import { BUDGET_STATES, SCOPE_KINDS, USAGE_TABLE } from "../constants";
import { budgetUsed, type ScopeUsage } from "./ai";

/*
 * The usage table's view (blocks-map §2.3, "AI usage"): one request brings every scope, so the
 * browser sorts, filters and pages it; the view still lives in the URL.
 */

export type ScopeKind = (typeof SCOPE_KINDS)[number];
type BudgetState = (typeof BUDGET_STATES)[number];

interface UsageView extends TableSearch {
  scope?: ScopeKind[] | undefined;
  budget?: BudgetState[] | undefined;
}

/** Anything unknown in a shared or hand-edited URL is dropped. */
export const parseUsageView = (search: Record<string, unknown>): UsageView => ({
  ...parseTableSearch(search, USAGE_TABLE),
  scope: parseFacet(search.scope, SCOPE_KINDS),
  budget: parseFacet(search.budget, BUDGET_STATES),
});

/** The largest share of a budget a scope has used, in whole percent; -1 without a budget. */
export const mostUsed = (s: ScopeUsage): number =>
  s.budgets.length ? Math.max(...s.budgets.map(budgetUsed)) : -1;

/** Used up, near its ceiling (from 80 %), within it, or without any budget. */
export function budgetState(s: ScopeUsage): BudgetState {
  if (s.budgets.length === 0) return "none";
  if (s.budgets.some((b) => b.reached)) return "reached";
  return mostUsed(s) >= BUDGET_NEAR ? "near" : "within";
}
