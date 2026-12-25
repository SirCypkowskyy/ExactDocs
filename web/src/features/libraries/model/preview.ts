import { currentLanguage, type Language } from "@/shared/lib/i18n";
import { lines } from "@/shared/lib/path-selection";
import { addMessages } from "../messages/add";
import type { RepositoryPreview } from "./add-library";

/* A preview: what it was asked for, its files as a tree, and its headline. */

/** What a preview was asked for; a different one means the result on screen is out of date. */
export const previewKey = (form: {
  url: string;
  ref: string | null;
  include: string;
  exclude: string;
}) => JSON.stringify([form.url, form.ref, lines(form.include), lines(form.exclude)]);

/** A folder of the preview tree: its own files, its subfolders, and how many files sit below it. */
export interface PreviewFolder {
  /** Shown name; a chain of folders holding only one folder reads as one (`docs/guides`). */
  name: string;
  /** Repository-relative, unique: a React key. */
  path: string;
  folders: PreviewFolder[];
  files: string[];
  count: number;
}

interface Building {
  folders: Map<string, Building>;
  files: string[];
}

function finish(name: string, path: string, node: Building): PreviewFolder {
  const folders = [...node.folders.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([child, sub]) => finish(child, path ? `${path}/${child}` : child, sub));
  const count = node.files.length + folders.reduce((n, f) => n + f.count, 0);
  const only = folders[0];
  // A folder with nothing but one folder in it would be a row that says nothing: merge them.
  if (name && node.files.length === 0 && folders.length === 1 && only) {
    return { ...only, name: `${name}/${only.name}` };
  }
  return { name, path, folders, files: [...node.files].sort((a, b) => a.localeCompare(b)), count };
}

/** Repository paths as a folder tree (the root has an empty name); files keep only their name. */
export function buildFileTree(paths: readonly string[]): PreviewFolder {
  const root: Building = { folders: new Map(), files: [] };
  for (const path of paths) {
    const parts = path.split("/");
    const file = parts.pop() ?? path;
    let node = root;
    for (const part of parts) {
      let next = node.folders.get(part);
      if (!next) {
        next = { folders: new Map(), files: [] };
        node.folders.set(part, next);
      }
      node = next;
    }
    node.files.push(file);
  }
  // The root has no name, so it is never merged into its only folder.
  return finish("", "", root);
}

/** The headline of a preview: how many files an import would take, and whether all are listed. */
export function previewCountText(
  preview: Pick<RepositoryPreview, "total" | "truncated" | "files">,
  language: Language = currentLanguage(),
) {
  const t = addMessages[language].preview;
  if (preview.total === 0) return t.noneMatch;
  const match = t.filesMatch(preview.total);
  return preview.truncated ? `${match} ${t.firstListed(preview.files.length)}` : match;
}
