import { Link } from "@tanstack/react-router";
import { ChevronDown, ChevronRight, CircleAlert } from "lucide-react";
import { memo } from "react";
import { cn } from "@/shared/lib/utils";
import { INDENT, MAX_INDENT_LEVELS, treeRowBase, treeRowHover } from "../../constants";
import type { messages } from "../../messages";
import { showFileName } from "../../model/browse";
import type { Row } from "../../model/tree-rows";
import { BusyIcon } from "../states/busy-icon";
import { LoadingRow } from "../states/loading-row";

/* The rows of the file tree: a folder, a file, and the end of a listing. */

/** The tree's strings: passed down, so a row stays a cheap memoized function of its props. */
type Texts = (typeof messages)["en"]["tree"];

export type ScopeState = "idle" | "paging" | "error";

const indent = (depth: number) => ({
  paddingLeft: `${Math.min(depth, MAX_INDENT_LEVELS) * INDENT + 8}px`,
});

/** Rows are plain data of primitives: equal fields mean an equal row. */
function sameRow(a: Row, b: Row): boolean {
  const x = a as unknown as Record<string, unknown>;
  const y = b as unknown as Record<string, unknown>;
  const keys = Object.keys(x);
  return keys.length === Object.keys(y).length && keys.every((k) => x[k] === y[k]);
}

interface TreeRowProps {
  row: Row;
  stop: boolean;
  selected: boolean;
  state: ScopeState;
  owner: string;
  repo: string;
  version: string;
  tags: string | undefined;
  t: Texts;
  onToggle: (folder: string, open?: boolean) => void;
  onMore: (scope: string) => void;
  onOpen: () => void;
  onFocusRow: (key: string) => void;
}

type FolderRow = Extract<Row, { kind: "folder" }>;

type FileRow = Extract<Row, { kind: "file" }>;

type PagerRow = Extract<Row, { kind: "more" | "failed" }>;

/** What every focusable row shares: its key, depth, tab stop and focus tracking. */
function rowProps(row: Row, stop: boolean, onFocusRow: (key: string) => void) {
  return {
    "data-key": row.key,
    "aria-level": row.depth + 1,
    tabIndex: stop ? 0 : -1,
    onFocus: () => onFocusRow(row.key),
    style: indent(row.depth),
  };
}

function Folder({
  row,
  stop,
  onToggle,
  onFocusRow,
}: Pick<TreeRowProps, "stop" | "onToggle" | "onFocusRow"> & { row: FolderRow }) {
  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: keys are handled once, on the tree
    <div
      {...rowProps(row, stop, onFocusRow)}
      role="treeitem"
      tabIndex={stop ? 0 : -1}
      aria-posinset={row.pos}
      aria-setsize={row.size}
      aria-expanded={row.open}
      aria-selected="false"
      onClick={() => onToggle(row.path)}
      className={cn(treeRowBase, treeRowHover)}
      title={row.path}
    >
      <ChevronRight
        aria-hidden="true"
        className={cn(
          "size-4 shrink-0 text-muted-foreground transition-transform duration-(--dur) ease-(--ease-out) motion-reduce:transition-none",
          row.open && "rotate-90",
        )}
      />
      <span className="truncate font-medium">{row.name}</span>
    </div>
  );
}

function pagerText(row: PagerRow, state: ScopeState, bad: boolean, t: Texts): string {
  const where = (row.scope ? row.scope.split("/").pop() : "") ?? "";
  if (bad) return t.moreFailed(where);
  if (state === "paging") return t.loadingMore;
  return t.showMore(where);
}

function Pager({
  row,
  stop,
  state,
  t,
  onMore,
  onFocusRow,
}: Pick<TreeRowProps, "stop" | "state" | "t" | "onMore" | "onFocusRow"> & { row: PagerRow }) {
  const bad = row.kind === "failed" || state === "error";
  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: keys are handled once, on the tree
    <div
      {...rowProps(row, stop, onFocusRow)}
      role="treeitem"
      tabIndex={stop ? 0 : -1}
      aria-selected="false"
      aria-busy={state === "paging"}
      onClick={() => onMore(row.scope)}
      className={cn(
        treeRowBase,
        treeRowHover,
        "underline-offset-4 hover:underline focus-visible:underline",
        bad ? "text-destructive" : "text-foreground",
      )}
    >
      {bad ? (
        <CircleAlert aria-hidden="true" className="size-4 shrink-0" />
      ) : (
        <BusyIcon busy={state === "paging"}>
          <ChevronDown aria-hidden="true" className="size-4 shrink-0 text-route" />
        </BusyIcon>
      )}
      <span className="truncate">{pagerText(row, state, bad, t)}</span>
    </div>
  );
}

function File({
  row,
  stop,
  selected,
  owner,
  repo,
  version,
  tags,
  t,
  onOpen,
  onFocusRow,
}: Omit<TreeRowProps, "row" | "state" | "onToggle" | "onMore"> & { row: FileRow }) {
  return (
    <Link
      {...rowProps(row, stop, onFocusRow)}
      role="treeitem"
      tabIndex={stop ? 0 : -1}
      aria-posinset={row.pos}
      aria-setsize={row.size}
      to="/libraries/$owner/$repo"
      params={{ owner, repo }}
      search={{ version, path: row.path, tags }}
      aria-selected={selected}
      aria-current={selected ? "page" : undefined}
      onClick={onOpen}
      title={`${row.title}\n${row.path}`}
      className={cn(treeRowBase, "py-1", selected ? "bg-route-soft font-medium" : treeRowHover)}
    >
      <span aria-hidden="true" className="size-4 shrink-0" />
      <span className="min-w-0">
        <span className="block truncate leading-snug">{row.title}</span>
        {showFileName(row.title, row.name) && (
          <span className="block truncate font-mono text-small leading-snug text-muted-foreground">
            <span className="sr-only">{t.file} </span>
            {row.name}
          </span>
        )}
      </span>
    </Link>
  );
}

/** One row; it re-renders only when its own data, tab stop or selection changes. */
export const TreeRow = memo(
  function TreeRow(props: TreeRowProps) {
    const { row } = props;
    if (row.kind === "loading")
      return <LoadingRow level={row.depth + 1} style={indent(row.depth)} label={props.t.loading} />;
    if (row.kind === "folder") return <Folder {...props} row={row} />;
    if (row.kind === "file") return <File {...props} row={row} />;
    return <Pager {...props} row={row} />;
  },
  (a, b) =>
    sameRow(a.row, b.row) &&
    a.stop === b.stop &&
    a.selected === b.selected &&
    a.state === b.state &&
    a.version === b.version &&
    a.tags === b.tags &&
    a.t === b.t &&
    a.onToggle === b.onToggle &&
    a.onMore === b.onMore &&
    a.onOpen === b.onOpen,
);
