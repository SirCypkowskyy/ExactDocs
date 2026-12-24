import type { TableConfig } from "@/shared/ui/data-table/table-search";

/** How many articles one request lists. The API allows 200. */
export const PAGE_SIZE = 100;

/**
 * How long one rename lookup may take. The answer only refines the version switch (without it the
 * path is kept), so a slow or failing server is not waited for, and the lookup is not retried.
 */
export const RENAME_LOOKUP_TIMEOUT_MS = 1500;

/** Past this many characters an article opens as source: parsing it would stall the tab. */
export const LARGE_ARTICLE = 400_000;

/** A proof link: one underline under the whole label, so "Commit" and the SHA read as one. */
export const proofLink =
  "group inline-flex min-h-11 items-center gap-1 rounded-md px-1 text-body font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring lg:min-h-7";

export const proofUnderline =
  "underline decoration-route/40 underline-offset-4 transition-[text-decoration-color] duration-(--dur-fast) group-hover:decoration-route group-focus-visible:decoration-route";

export const viewToggle =
  "inline-flex h-11 min-w-20 items-center justify-center gap-1.5 rounded-[5px] px-3 text-body font-medium outline-none transition-[background-color,color,scale] duration-(--dur-fast) ease-(--ease-out) motion-safe:active:scale-[0.97] focus-visible:ring-2 focus-visible:ring-ring lg:h-7";

/** Tags shown in a row before "+N". */
export const SHOWN_TAGS = 3;

export const skeletonTree = [
  ["a", "w-28", 0],
  ["b", "w-40", 1],
  ["c", "w-32", 1],
  ["d", "w-36", 2],
  ["e", "w-24", 0],
  ["f", "w-44", 1],
] as const;

export const skeletonRows = ["a", "b", "c", "d", "e"];

export const HEADING_SELECTOR =
  ".doc > .doc-h2[id]:not([hidden]), .doc > .doc-h3[id]:not([hidden])";

export const PIN_ACTION =
  "flex min-h-11 w-full cursor-pointer items-center gap-2 rounded-md px-2.5 py-1 text-left text-body outline-none transition-[color,background-color,scale] duration-(--dur-fast) ease-(--ease-out) motion-safe:active:scale-[0.99] focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring aria-disabled:cursor-progress aria-disabled:opacity-60 lg:min-h-9 can-hover:hover:bg-accent";

export const INDENT = 12;

export const MAX_INDENT_LEVELS = 6;

export const treeRowBase =
  "flex min-h-11 w-full cursor-pointer items-center gap-1.5 rounded-md pr-2 text-left text-body outline-none transition-[color,background-color,scale] duration-(--dur-fast) ease-(--ease-out) motion-safe:active:scale-[0.99] focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring lg:min-h-8 lg:text-body";

export const treeRowHover = "can-hover:hover:bg-accent";

export const tagButton =
  "inline-flex h-11 cursor-pointer items-center gap-1 rounded-full px-3 text-small font-medium outline-none transition-[background-color,color,scale] duration-(--dur-fast) focus-visible:ring-2 focus-visible:ring-ring motion-safe:active:scale-[0.97] disabled:cursor-progress disabled:opacity-60 lg:h-6 lg:px-2.5";

export const quiet = `${tagButton} border border-dashed border-input text-muted-foreground can-hover:hover:bg-accent can-hover:hover:text-foreground`;

export const treeSkeletonBars = [
  ["a", "w-28"],
  ["b", "w-40"],
  ["c", "w-32"],
  ["d", "w-36"],
  ["e", "w-24"],
  ["f", "w-44"],
  ["g", "w-32"],
] as const;

export const FILTER_VERSIONS_FROM = 8;

/** The fields `GET .../articles` sorts by. */
export const ARTICLE_SORTS = ["path", "title", "size"] as const;

/** The articles table (DataTable v2): sorted by path unless the URL says otherwise. */
export const ARTICLES_TABLE: TableConfig = {
  id: "articles",
  sortFields: ARTICLE_SORTS,
  defaultSort: "path",
};

export const COMMIT_PATH: Record<string, string> = {
  github: "commit",
  gitlab: "-/commit",
  bitbucket: "commits",
  gitea: "commit",
};

export const HOST_NAMES: Record<string, string> = {
  github: "GitHub",
  gitlab: "GitLab",
  bitbucket: "Bitbucket",
  gitea: "Gitea",
};

// Where the host serves a file's bytes, and its page, at a commit.
export const RAW = {
  github: "raw",
  gitlab: "-/raw",
  bitbucket: "raw",
  gitea: "raw/commit",
} as const;

export const BLOB = {
  github: "blob",
  gitlab: "-/blob",
  bitbucket: "src",
  gitea: "src/commit",
} as const;
