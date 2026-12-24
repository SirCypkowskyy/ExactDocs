import { RECENT_LIBRARIES_KEY, RECENT_LIBRARIES_MAX } from "@/shared/config/ui";
import type { LibraryOption } from "./options";

/* The libraries picked last, kept in this browser. */

export type Recent = { id: string; title?: string; logo?: string | null };

export function readRecent(): Recent[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(RECENT_LIBRARIES_KEY) ?? "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (r): r is Recent =>
          typeof r === "object" && r !== null && typeof (r as Recent).id === "string",
      )
      .slice(0, RECENT_LIBRARIES_MAX);
  } catch {
    return [];
  }
}

/** The libraries last picked in this browser, newest first (a convenience: never required). */
export function recentLibraries(): readonly Recent[] {
  return readRecent();
}

export function rememberLibrary(option: LibraryOption): void {
  const entry: Recent = {
    id: option.id,
    ...(option.title && { title: option.title }),
    ...(option.logo !== undefined && { logo: option.logo }),
  };
  const next = [entry, ...readRecent().filter((r) => r.id !== option.id)].slice(
    0,
    RECENT_LIBRARIES_MAX,
  );
  try {
    localStorage.setItem(RECENT_LIBRARIES_KEY, JSON.stringify(next));
  } catch {
    // Storage is off or full: the picker works without its Recent group.
  }
}
