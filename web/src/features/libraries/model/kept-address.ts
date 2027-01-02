import { KEPT_ADDRESS } from "../constants";

/*
 * The address the add form starts with: the one typed before the browser went to GitHub to create
 * the app, or a repository chosen in the list of an app. Kept in `sessionStorage`, for this tab
 * only, and never one that holds a user name or password. Without storage it is typed again.
 */

/** An address to start with, and whether "This repository is private" is ticked. */
interface KeptAddress {
  url: string;
  isPrivate: boolean;
}

export function keepAddress(url: string, isPrivate: boolean) {
  const typed = url.trim();
  if (!URL.canParse(typed)) return;
  const { username, password } = new URL(typed);
  if (username || password) return;
  try {
    sessionStorage.setItem(KEPT_ADDRESS, JSON.stringify({ url: typed, isPrivate }));
  } catch {
    // Typed again after the return.
  }
}

export function keptAddress(): KeptAddress | undefined {
  try {
    const kept: Partial<KeptAddress> = JSON.parse(sessionStorage.getItem(KEPT_ADDRESS) ?? "{}");
    return kept.url ? { url: kept.url, isPrivate: Boolean(kept.isPrivate) } : undefined;
  } catch {
    return undefined;
  }
}

export function forgetAddress() {
  try {
    sessionStorage.removeItem(KEPT_ADDRESS);
  } catch {
    // Nothing was kept.
  }
}
