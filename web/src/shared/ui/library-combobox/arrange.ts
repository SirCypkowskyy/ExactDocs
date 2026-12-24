import { GROUP_LIBRARIES_FROM } from "@/shared/config/ui";
import type { LibraryOption } from "./options";
import type { Recent } from "./recent";
import type { Source } from "./source";

/* The order of the rows, and which one is highlighted. */

const ownerOf = (id: string) => id.split("/").filter(Boolean)[0] ?? id;

export interface Arranged {
  recents: LibraryOption[];
  /** Chosen libraries the list does not hold (a removed one, or past the first page). */
  extra: LibraryOption[];
  /** The typed text, offered as itself. */
  typedChoice: string | undefined;
  /** By owner (more than 20), else one group. */
  groups: [owner: string | undefined, items: LibraryOption[]][];
  /** Every row's key, top to bottom (cmdk's values). */
  keys: string[];
}

function byOwner(all: readonly LibraryOption[]): Arranged["groups"] {
  if (all.length === 0) return [];
  if (all.length <= GROUP_LIBRARIES_FROM) return [[undefined, [...all]]];
  const owners = new Map<string, LibraryOption[]>();
  for (const option of all) {
    const owner = ownerOf(option.id);
    owners.set(owner, [...(owners.get(owner) ?? []), option]);
  }
  return [...owners.entries()].sort(([a], [b]) => a.localeCompare(b));
}

/** The rows in the order they are shown: typed, Recent, chosen elsewhere, then the libraries. */
export function arrange(
  source: Source,
  recent: readonly Recent[],
  chosen: readonly string[],
  typed: string,
  custom: ((text: string) => boolean) | undefined,
): Arranged {
  const known = new Map(source.all.map((o) => [o.id, o]));
  // With every library in the list, a recent one missing from it is gone (or not offered here).
  const recents = typed
    ? []
    : recent
        .filter((r) => !source.complete || known.has(r.id))
        .map((r): LibraryOption => known.get(r.id) ?? r);
  const extra = typed
    ? []
    : chosen
        .filter((id) => !known.has(id) && !recents.some((r) => r.id === id))
        .map((id) => ({ id }));
  const typedChoice =
    custom && typed && custom(typed) && !known.has(typed) && !chosen.includes(typed)
      ? typed
      : undefined;
  const groups = byOwner(source.all);
  const keys = [
    ...(typedChoice ? [`custom ${typedChoice}`] : []),
    ...recents.map((o) => `recent ${o.id}`),
    ...extra.map((o) => `extra ${o.id}`),
    ...groups.flatMap(([, items]) => items.map((o) => o.id)),
  ];
  return { recents, extra, typedChoice, groups, keys };
}

/** The highlighted row: the one kept while it is listed, else the chosen one's, else the first. */
export function activeOf(
  keys: readonly string[],
  active: string,
  single: string | undefined,
): string {
  if (keys.includes(active)) return active;
  const chosen = single && keys.find((k) => k === single || k.endsWith(` ${single}`));
  return chosen || (keys[0] ?? "");
}
