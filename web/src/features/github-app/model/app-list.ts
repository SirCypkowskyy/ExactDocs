import type { AppRepositories, GitHubApp } from "../api/github-app";

/** Where an app is installed; or it was deleted on GitHub (`gone`), or its key is refused there. */
export type AppReach = ({ lost: null } & AppRepositories) | { lost: "gone" | "refused" };

/** Whose the apps are: a person's, an organization's, or nobody said. */
type AppGroupName = "personal" | "organizations" | "other";

interface AppGroup {
  name: AppGroupName;
  apps: GitHubApp[];
}

function groupOf({ organization, unreadable }: GitHubApp): AppGroupName {
  if (unreadable || organization == null) return "other";
  return organization ? "organizations" : "personal";
}

/** The apps by kind of account, those of one account next to each other; no empty group. */
export function groupApps(apps: readonly GitHubApp[]): AppGroup[] {
  const byAccount = apps.toSorted((a, b) => (a.owner ?? "").localeCompare(b.owner ?? ""));
  return (["personal", "organizations", "other"] as const)
    .map((name) => ({ name, apps: byAccount.filter((app) => groupOf(app) === name) }))
    .filter((group) => group.apps.length > 0);
}

/** An app ExactDocs forgot and GitHub still has. */
interface Leftover {
  owner: string;
  organization: boolean;
  /** The page of the app's settings with "Delete GitHub App". */
  page: string;
}

/** What stays on GitHub once an app is removed here; null when its settings can't be told. */
export function leftoverOf(app: GitHubApp): Leftover | null {
  const { base_url, page, owner, organization } = app;
  const slug = page?.split("/").at(-1);
  if (!base_url || !slug || !owner || organization == null) return null;
  const settings = organization ? `organizations/${owner}/settings` : "settings";
  return {
    owner,
    organization,
    page: `${base_url}/${settings}/apps/${slug}/advanced`,
  };
}

type Repository = AppRepositories["installations"][number]["repositories"][number];

/** An account, and what the apps on it read there. */
interface Account {
  name: string;
  /** The GitHub it is on. */
  host: string;
  repositories: Repository[];
}

/** Tells accounts apart: two GitHubs may each have one of the same name. */
export const accountKey = (host: string, name: string) => `${host}/${name}`.toLowerCase();

/** The repositories of all apps by account; one that two apps read is there once. */
export function accountsOf(reaches: readonly AppReach[]): Account[] {
  const accounts = new Map<string, Account & { known: Set<string> }>();
  for (const reach of reaches) {
    for (const { account: name, repositories } of reach.lost ? [] : reach.installations) {
      for (const repository of repositories) {
        const { host } = new URL(repository.url);
        const key = accountKey(host, name);
        const account = accounts.get(key) ?? { name, host, repositories: [], known: new Set() };
        if (!account.known.has(repository.url)) account.repositories.push(repository);
        account.known.add(repository.url);
        accounts.set(key, account);
      }
    }
  }
  return [...accounts.values()].toSorted(
    (a, b) => a.name.localeCompare(b.name) || a.host.localeCompare(b.host),
  );
}

/** Whether another app belongs to the same account of the same GitHub. */
export function hasTwin(app: GitHubApp, apps: readonly GitHubApp[]): boolean {
  const same = (other: GitHubApp) =>
    other.client_id !== app.client_id &&
    other.owner === app.owner &&
    other.base_url === app.base_url;
  return app.owner != null && apps.some(same);
}
