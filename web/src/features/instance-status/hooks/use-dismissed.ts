import { useState } from "react";
import { DISMISSED_KEY } from "../constants";

/*
 * Dismissals last for the browser session (blocks-map §1: "Dismiss, for the session"): kept in
 * `sessionStorage`, so a reload keeps a notice away and a new session shows it again. A release
 * notice is dismissed for good (#736): its key goes to `localStorage`, and the next release has a
 * key of its own. Each key names the notice and the state that raised it, so a new state shows
 * again at once. Storage may be missing or refuse (private modes, a full quota): the notice then
 * stays away until a reload.
 */

const lasting = (key: string) => key.startsWith("release:");
const session = () => sessionStorage;
const local = () => localStorage;

function read(store: () => Storage): readonly string[] {
  try {
    const parsed: unknown = JSON.parse(store().getItem(DISMISSED_KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter((k): k is string => typeof k === "string") : [];
  } catch {
    return [];
  }
}

function write(store: () => Storage, keys: readonly string[]) {
  try {
    store().setItem(DISMISSED_KEY, JSON.stringify(keys));
  } catch {
    // Kept in memory for this page only.
  }
}

/** The dismissed keys and a way to add one. */
export function useDismissed() {
  const [dismissed, setDismissed] = useState<ReadonlySet<string>>(
    () => new Set([...read(session), ...read(local)]),
  );
  function dismiss(key: string) {
    if (dismissed.has(key)) return;
    const next = new Set(dismissed).add(key);
    write(
      session,
      [...next].filter((k) => !lasting(k)),
    );
    write(local, [...next].filter(lasting));
    setDismissed(next);
  }
  return { dismissed, dismiss };
}
