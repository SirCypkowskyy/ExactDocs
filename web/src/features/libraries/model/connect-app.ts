import { type AppPlace, ownerAndName } from "./add-library";

/** What connecting a GitHub App right where one is needed takes, and tells. */
export interface ConnectInPlace {
  /** Whose repository it is for: a private app reads only its own account's. */
  account: { name: string; organization: boolean | null } | undefined;
  /** The GitHub to connect it on. */
  baseUrl: string | undefined;
  /** The browser leaves for GitHub and comes back to this page. */
  onLeave: () => void;
  onConnected: () => void;
}

/** The account a new app has to belong to, and its GitHub, as far as the address says. */
export function connectFor(url: string, place: AppPlace | undefined) {
  const owner = ownerAndName(url)?.owner;
  return {
    account: owner ? { name: owner, organization: place?.organization ?? null } : undefined,
    baseUrl: URL.canParse(url.trim()) ? new URL(url.trim()).origin : undefined,
  };
}

/**
 * The address an app reads a repository at. It reads over https, also a library that was added
 * with an SSH address (`git@github.com:acme/docs.git`). Of `gitHubs`, those of the instance's apps,
 * the one on that host says the port, which an SSH address can't.
 */
export function appAddress(url: string, gitHubs: readonly string[] = []): string {
  const [, host, path] =
    /^(?:ssh:\/\/(?:[^@/]+@)?|[^@/]+@)([^:/]+)(?::\d+)?[:/]\/?(.+)$/.exec(url.trim()) ?? [];
  if (!host || !path) return url;
  const known = gitHubs.find((app) => new URL(app).hostname === host.toLowerCase());
  return `${known ? new URL(known).origin : `https://${host}`}/${path}`;
}
