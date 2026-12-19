import type { ThinkingLevel } from "@/shared/lib/ai-queries";

/** The thinking levels of the `llm` and `judge` roles, least first (#421). */
export const THINKING_LEVELS: readonly ThinkingLevel[] = [
  "minimal",
  "low",
  "medium",
  "high",
  "xhigh",
];

/** A budget counts as near its ceiling from this share of it on (the AI page and the overview). */
export const BUDGET_NEAR = 80;
