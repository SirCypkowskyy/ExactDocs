import { Info, Lightbulb, OctagonAlert, TriangleAlert } from "lucide-react";
import type { Variant } from "../parse";

export const LANGUAGE_LABELS: Record<string, string> = {
  ts: "TypeScript",
  typescript: "TypeScript",
  tsx: "TSX",
  js: "JavaScript",
  javascript: "JavaScript",
  jsx: "JSX",
  py: "Python",
  python: "Python",
  sh: "Shell",
  bash: "Shell",
  shell: "Shell",
  zsh: "Shell",
  json: "JSON",
  yaml: "YAML",
  yml: "YAML",
  toml: "TOML",
  html: "HTML",
  css: "CSS",
  sql: "SQL",
  diff: "Diff",
  go: "Go",
  rust: "Rust",
  rs: "Rust",
  md: "Markdown",
  mdx: "MDX",
};

/** A block longer than this is shown plain: highlighting runs on the main thread. */
export const MAX_BLOCK = 50_000;

/** Total characters highlighted per article; blocks past it stay plain. */
export const MAX_TOTAL = 200_000;

export const CALLOUT_ICONS = {
  note: Info,
  tip: Lightbulb,
  warning: TriangleAlert,
  danger: OctagonAlert,
};

// Python's `\w` is every letter and number plus `_`; the chunker drops the rest but `-` and space.
export const DROP = /[^\p{L}\p{N}_\- ]/gu;

// A heading's trailing attribute list, `{ #id }` / `{#id}` / `{: #id .class key=value }`: the
// same patterns as `_ATTRIBUTE_LIST` and `_ATTRIBUTE_ID` in the chunker's constants. Each item
// ends at a blank or the `}`, so the items split one way only (no exponential backtracking).
export const ATTRIBUTE_LIST =
  /\s*\{:?[ \t]*(?:(?:#[\p{L}\p{N}_.:-]+|\.[\p{L}\p{N}_:-]+|[\p{L}\p{N}_-]+=(?:"[^"]*"|'[^']*'|[^\s{}"']+))(?=[ \t}])[ \t]*)+\}\s*$/u;

export const ATTRIBUTE_ID = /(?<![^\s{:])#([\p{L}\p{N}_.:-]+)/gu;

// `!!! note "Title"` (MkDocs, Material) and `??? tip` / `???+ tip` (collapsible) with an indented body.
export const MKDOCS = /^(!!!|\?\?\?\+?)[ \t]+([\w-]+)(?:[ \t]+"([^"]*)")?[ \t]*$/;

// GitHub alerts: a block quote that starts with `[!NOTE]` (TIP, IMPORTANT, WARNING, CAUTION).
export const ALERT = /^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*(?:\n|$)/i;

export const VARIANTS: Record<string, Variant> = {
  tip: "tip",
  hint: "tip",
  success: "tip",
  check: "tip",
  done: "tip",
  warning: "warning",
  important: "warning",
  caution: "danger",
  attention: "warning",
  danger: "danger",
  error: "danger",
  failure: "danger",
  fail: "danger",
  missing: "danger",
  bug: "danger",
};

/**
 * MDX is never run: a line that starts an `import`, an `export` or a component (`<Tabs>`,
 * `</Tab>`) is moved into a code block, so it shows as code. The Markdown around it still renders.
 */
export const MDX_BLOCK = /^ {0,3}(?:(?:import|export)\s|<\/?(?:[A-Z][\w.]*|)(?:\s|\/|>|$))/;

export const FENCE = /^ {0,3}(`{3,}|~{3,})/;

export const ENTITIES: Record<string, string> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
  "&#x27;": "'",
};
