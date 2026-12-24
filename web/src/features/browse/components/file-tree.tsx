import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { messages } from "../messages";
import type { Row } from "../model/tree-rows";
import { type ScopeState, TreeRow } from "./tree/rows";

interface FileTreeProps {
  owner: string;
  repo: string;
  version: string;
  tags: string | undefined;
  /** The open article's path. */
  selected: string | undefined;
  rows: readonly Row[];
  /** Whether a listing is fetching its next page, or failed. */
  scopeState: (scope: string) => ScopeState;
  label: string;
  onToggle: (folder: string, open?: boolean) => void;
  onMore: (scope: string) => void;
  onOpen: () => void;
}

const treeItems = (tree: HTMLElement | null) => [
  ...(tree?.querySelectorAll<HTMLElement>("[role=treeitem][data-key]") ?? []),
];

const focusRow = (tree: HTMLElement | null, key: string | undefined) =>
  treeItems(tree)
    .find((e) => e.dataset.key === key)
    ?.focus();

const labelOf = (row: Row) =>
  row.kind === "folder" ? row.name : row.kind === "file" ? row.title : "";

/**
 * A file tree with the WAI-ARIA tree pattern: one tab stop, arrows move and open/close, Home and
 * End jump, Enter or Space opens, letters jump to the next name, `*` opens the siblings. Rows are a
 * flat list with `aria-level`, so closed folders cost no DOM and large versions stay cheap; they
 * only re-render when their own data changes.
 */
export function FileTree({
  owner,
  repo,
  version,
  tags,
  selected,
  rows,
  scopeState,
  label,
  onToggle,
  onMore,
  onOpen,
}: FileTreeProps) {
  const t = useMessages(messages).tree;
  const tree = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState<string | undefined>();
  const focusable = rows.filter((r) => r.kind !== "loading");
  // One tab stop: the row last focused, else the open article, else the first row.
  const stop =
    focusable.find((r) => r.key === active)?.key ??
    focusable.find((r) => r.kind === "file" && r.path === selected)?.key ??
    focusable[0]?.key;

  const items = () => treeItems(tree.current);
  const focusKey = (key: string | undefined) => focusRow(tree.current, key);

  // After "Show more" the row that was activated is gone: keep the reader's place by moving
  // focus to the first row the new page added.
  const pending = useRef<{
    keys: ReadonlySet<string>;
    more: string;
    anchor: string | undefined;
  } | null>(null);
  const latest = useRef(rows);
  useEffect(() => {
    latest.current = rows;
  }, [rows]);
  const more = useCallback(
    (scope: string) => {
      const all = latest.current;
      const at = all.findIndex((r) => r.kind !== "loading" && "scope" in r && r.scope === scope);
      pending.current = {
        keys: new Set(all.map((r) => r.key)),
        more: all[at]?.key ?? "",
        anchor: all[at - 1]?.key,
      };
      onMore(scope);
    },
    [onMore],
  );
  useEffect(() => {
    const wait = pending.current;
    if (!wait) return;
    const fresh = rows.find(
      (r) => (r.kind === "file" || r.kind === "folder") && !wait.keys.has(r.key),
    );
    const gone = !rows.some((r) => r.key === wait.more);
    // New rows get focus; when the page only added rows inside closed folders, the row above.
    if (fresh) focusRow(tree.current, fresh.key);
    else if (gone) focusRow(tree.current, wait.anchor);
    else return;
    pending.current = null;
  }, [rows]);

  // The open article scrolls into view once, when its row first exists.
  const scrolled = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!selected || scrolled.current === selected) return;
    const row = rows.find((r) => r.kind === "file" && r.path === selected);
    if (!row) return;
    scrolled.current = selected;
    treeItems(tree.current)
      .find((e) => e.dataset.key === row.key)
      ?.scrollIntoView({ block: "nearest" });
  }, [rows, selected]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const current = (event.target as HTMLElement).closest<HTMLElement>("[role=treeitem]");
    if (!current || event.altKey || event.ctrlKey || event.metaKey) return;
    const list = items();
    const index = list.indexOf(current);
    const row = rows.find((r) => r.key === current.dataset.key);
    const go = (i: number) => list[Math.max(0, Math.min(list.length - 1, i))]?.focus();
    switch (event.key) {
      case "ArrowDown":
        go(index + 1);
        break;
      case "ArrowUp":
        go(index - 1);
        break;
      case "Home":
        go(0);
        break;
      case "End":
        go(list.length - 1);
        break;
      case "ArrowRight": {
        if (row?.kind !== "folder") return;
        if (!row.open) onToggle(row.path, true);
        else {
          // Only into the folder's own rows; an empty or still loading folder has none yet.
          const next = focusable[focusable.findIndex((r) => r.key === row.key) + 1];
          if (next && next.depth === row.depth + 1) go(index + 1);
        }
        break;
      }
      case "ArrowLeft":
        if (row?.kind === "folder" && row.open) onToggle(row.path, false);
        else if (row && "parent" in row && row.parent) focusKey(`d:${row.parent}`);
        break;
      case "*":
        if (row?.kind !== "folder" && row?.kind !== "file") return;
        for (const r of rows) {
          if (r.kind === "folder" && r.parent === row.parent && !r.open) onToggle(r.path, true);
        }
        break;
      case " ":
      case "Enter":
        // A link already opens on Enter; Space is the one key it ignores.
        if (row?.kind === "file" && event.key === "Enter") return;
        current.click();
        break;
      default: {
        // Type-ahead: a letter jumps to the next name that starts with it.
        if (event.key.length !== 1 || !/[\p{L}\p{N}]/u.test(event.key)) return;
        const letter = event.key.toLowerCase();
        const named = focusable.filter((r) => labelOf(r) !== "");
        const from = named.findIndex((r) => r.key === current.dataset.key);
        const hit = [...named.slice(from + 1), ...named.slice(0, from + 1)].find((r) =>
          labelOf(r).toLowerCase().startsWith(letter),
        );
        if (!hit) return;
        focusKey(hit.key);
      }
    }
    event.preventDefault();
  }

  return (
    <div
      ref={tree}
      role="tree"
      aria-label={label}
      onKeyDown={onKeyDown}
      className="select-none py-1 [&_[role=treeitem]]:[content-visibility:auto] [&_[role=treeitem]]:[contain-intrinsic-size:auto_2.25rem]"
    >
      {rows.map((row) => (
        <TreeRow
          key={row.key}
          row={row}
          stop={row.key === stop}
          selected={row.kind === "file" && row.path === selected}
          state={row.kind === "more" || row.kind === "failed" ? scopeState(row.scope) : "idle"}
          owner={owner}
          repo={repo}
          version={version}
          tags={tags}
          t={t}
          onToggle={onToggle}
          onMore={more}
          onOpen={onOpen}
          onFocusRow={setActive}
        />
      ))}
    </div>
  );
}
