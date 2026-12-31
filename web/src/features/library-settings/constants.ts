import {
  Cpu,
  FolderTree,
  GitBranch,
  KeyRound,
  type LucideIcon,
  RefreshCw,
  Settings2,
  Share2,
  ShieldAlert,
} from "lucide-react";
import type { RetrievalMode } from "@/shared/lib/retrieval-modes";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import type { FallbackReason, ModelRole, RepoGuidance, RerankWith, Step } from "./model/retrieval";
import type { SectionId } from "./model/sections";
import type { SettingsChange } from "./model/selection";

/** Jobs that re-process every version of a library after its settings were edited. */
export const LIBRARY_JOBS = new Set(["reprocess", "rechunk", "retag"]);

/** Jobs that read the library's repository. */
export const READING_JOBS = new Set(["import", "refresh"]);

/** How many of the library's newest jobs are read to find its re-processings and its last sync. */
export const RECENT_JOBS = 50;

export const DANGER_LISTED = 5;

/** Each section's icon (icons-motion.md): small and muted before its heading; it only labels. */
export const SECTION_ICONS = {
  details: Settings2,
  paths: FolderTree,
  versions: GitBranch,
  access: KeyRound,
  ai: Cpu,
  sync: RefreshCw,
  sharing: Share2,
  danger: ShieldAlert,
} as const satisfies Record<SectionId, LucideIcon>;

/** The ways a library's searches may be reranked; their labels are in `messages/retrieval`. */
export const RERANK_WITH: readonly RerankWith[] = ["cross_encoder", "judge"];

/** What the repository's AGENTS.md / CLAUDE.md do for the agent, in the order of trust. */
export const REPO_GUIDANCE: readonly RepoGuidance[] = ["off", "notes", "trusted"];

/** The roles a library may override. Never the embedding model: one per instance. */
export const OVERRIDABLE = ["llm", "judge", "reranker"] as const;

/** What each mode does, in the order a search runs it; the words are in `messages/retrieval`. */
export const MODE_STEPS: Record<RetrievalMode, readonly Step[]> = {
  bm25: ["keyword"],
  vector: ["vector"],
  hybrid: ["keyword", "vector", "merged"],
  hybrid_hyde: ["hyde", "keyword", "vector", "merged"],
  agentic: ["agentBrowses", "agentChecked"],
};

/** The model roles each mode's pipeline calls; the reranker is a stage of its own. */
export const MODE_ROLES: Record<RetrievalMode, readonly ModelRole[]> = {
  bm25: [],
  vector: ["embedding"],
  hybrid: ["embedding"],
  hybrid_hyde: ["embedding", "llm"],
  agentic: ["llm"],
};

/** The fallbacks said in words of their own; any other is named by its code. */
export const FALLBACKS: readonly FallbackReason[] = [
  "agent_limit_reached",
  "agent_failed",
  "agent_loop_detected",
  "mode_unavailable",
  "vector_store_unavailable",
];

/** The most candidates a library may have its reranker reorder (`rerank_top_n`, 1 to 200). */
export const MAX_TOP_N = 200;

/** The role that reranks the library's searches now, if one does. */
export const RERANK_ROLE: Record<RerankWith, ModelRole> = {
  cross_encoder: "reranker",
  judge: "judge",
};

/** The roles whose model takes a thinking level, and their draft field (#421). */
export const THINKING_ROLES = [
  ["llm", "llmThinking"],
  ["judge", "judgeThinking"],
] as const;

export const BUDGET_FIELDS = [
  ["dailyUsd", "daily_usd", "USD", false],
  ["monthlyUsd", "monthly_usd", "USD", false],
  ["dailyTokens", "daily_tokens", "tokens", true],
  ["monthlyTokens", "monthly_tokens", "tokens", true],
] as const;

/**
 * The settings page's sections, in order: [heading id, the id its form reports unsaved edits
 * under, which is also its label's key].
 */
export const SECTIONS = [
  ["details-heading", "details"],
  ["paths-heading", "paths"],
  ["versions-heading", "versions"],
  ["access-heading", "access"],
  ["ai-heading", "ai"],
  ["sync-heading", "sync"],
  ["sharing-heading", "sharing"],
  ["danger-heading", "danger"],
] as const;

/** Where another section sends whoever should re-sync next. */
export const SYNC_SECTION = "#sync-heading";
export const ACCESS_SECTION = "#access-heading";

export const MAX_TITLE = 200;

export const MAX_DESCRIPTION = 1000;

/** The job each change queues, by how much it redoes: a wider one does all a narrower one does. */
export const CHANGE_JOBS: Partial<Record<string, { change: SettingsChange; reach: number }>> = {
  retag: { change: "tags", reach: 1 },
  rechunk: { change: "chunking", reach: 2 },
  reprocess: { change: "paths", reach: 3 },
};

export const REF_KINDS = ["tag", "branch", "commit"] as const;

export const VERSION_ORIGINS = ["manual", "auto"] as const;

/** "Imported within" presets of the date filter. */
export const IMPORTED_WITHIN = ["24h", "7d", "30d"] as const;

/** The versions table (DataTable v2): sortable by the API's fields, by ref unless told. */
export const VERSIONS_TABLE: TableConfig = {
  id: "versions",
  sortFields: ["ref", "kind", "imported_at", "origin"],
  defaultSort: "ref",
};
