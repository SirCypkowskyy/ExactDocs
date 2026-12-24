import type { ArticleSummary } from "./browse";

/* The file tree as a flat list of rows. */

/** `size` is -1 (unknown) for the children of a folder that is only partly loaded. */
export type Row =
  | {
      kind: "folder";
      key: string;
      path: string;
      name: string;
      depth: number;
      open: boolean;
      parent: string;
      pos: number;
      size: number;
    }
  | {
      kind: "file";
      key: string;
      path: string;
      name: string;
      title: string;
      depth: number;
      parent: string;
      pos: number;
      size: number;
    }
  /** The end of a partly loaded folder (`scope` is its path, `""` for the root): an action, not an item. */
  | { kind: "more"; key: string; scope: string; depth: number }
  /** A folder whose first page failed to load. */
  | { kind: "failed"; key: string; scope: string; depth: number }
  | { kind: "loading"; key: string; depth: number };

interface Dir {
  folders: Map<string, Dir>;
  files: ArticleSummary[];
}

const natural = new Intl.Collator("en", { numeric: true, sensitivity: "base" });

const byName = (a: string, b: string) => natural.compare(a, b) || (a < b ? -1 : a > b ? 1 : 0);

/** `docs/guide/auth.md` -> [`docs`, `docs/guide`]. */
export function ancestorsOf(path: string): string[] {
  const parts = path.split("/").slice(0, -1);
  return parts.map((_, i) => parts.slice(0, i + 1).join("/"));
}

const baseName = (path: string) => path.slice(path.lastIndexOf("/") + 1);

/**
 * The visible rows of the tree: folders first, then files, each sorted naturally (`e2` before
 * `e10`). Only expanded folders are entered. `partial` names the folders (`""` is the root) whose
 * listing has more pages: they end with a "more" row. `loading` names folders being fetched for the
 * first time and `failed` those whose first page failed.
 */
export function buildRows(
  articles: Iterable<ArticleSummary>,
  expanded: ReadonlySet<string>,
  partial: ReadonlySet<string> = new Set(),
  loading: ReadonlySet<string> = new Set(),
  failed: ReadonlySet<string> = new Set(),
): Row[] {
  const root: Dir = { folders: new Map(), files: [] };
  for (const article of articles) {
    const parts = article.path.split("/");
    let dir = root;
    for (const part of parts.slice(0, -1)) {
      const next = dir.folders.get(part) ?? { folders: new Map(), files: [] };
      dir.folders.set(part, next);
      dir = next;
    }
    dir.files.push(article);
  }
  const rows: Row[] = [];
  const walk = (dir: Dir, path: string, depth: number) => {
    const folders = [...dir.folders.keys()].sort(byName);
    const files = [...dir.files].sort((a, b) => byName(baseName(a.path), baseName(b.path)));
    const size = partial.has(path) ? -1 : folders.length + files.length;
    let pos = 0;
    for (const name of folders) {
      const child = path ? `${path}/${name}` : name;
      const open = expanded.has(child);
      rows.push({
        kind: "folder",
        key: `d:${child}`,
        path: child,
        name,
        depth,
        open,
        parent: path,
        pos: ++pos,
        size,
      });
      const sub = dir.folders.get(name);
      if (open && sub) walk(sub, child, depth + 1);
    }
    for (const file of files) {
      rows.push({
        kind: "file",
        key: `f:${file.path}`,
        path: file.path,
        name: baseName(file.path),
        title: file.title,
        depth,
        parent: path,
        pos: ++pos,
        size,
      });
    }
    if (failed.has(path)) {
      rows.push({ kind: "failed", key: `x:${path}`, scope: path, depth });
    } else if (partial.has(path)) {
      rows.push({ kind: "more", key: `m:${path}`, scope: path, depth });
    }
    if (loading.has(path) && path !== "") rows.push({ kind: "loading", key: `l:${path}`, depth });
  };
  walk(root, "", 0);
  if (loading.has("") && rows.length === 0) rows.push({ kind: "loading", key: "l:", depth: 0 });
  return rows;
}
