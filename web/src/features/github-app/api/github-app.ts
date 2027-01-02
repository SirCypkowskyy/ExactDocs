import type { components } from "@/shared/lib/api-schema";
import { getJson, sendJson } from "@/shared/lib/http";
import type { SetupReturn } from "../model/setup-return";

type Schemas = components["schemas"];
export type GitHubApp = Schemas["GitHubAppOut"];
export type GitHubApps = Schemas["GitHubAppsOut"];
export type AppRepositories = Schemas["AppRepositoriesOut"];
export type AppSetup = Schemas["GitHubAppSetupOut"];

/** Connect an app that exists on GitHub; the server tries the key there before it stores it. */
export const connectApp = (body: Schemas["ConnectGitHubAppCommand"]) =>
  sendJson<GitHubApps>("PUT", "/v1/github-apps", body);

/** Forget an app and its key; it stays on GitHub. */
export const removeApp = (clientId: string) =>
  sendJson<void>("DELETE", `/v1/github-apps/${encodeURIComponent(clientId)}`);

/** Begin creating an app: what the browser then posts to GitHub. */
export const startSetup = (body: Schemas["StartGitHubAppSetupCommand"]) =>
  sendJson<AppSetup>("POST", "/v1/github-apps/setups", body);

/** Connect the app GitHub just created. */
export const finishSetup = (returned: SetupReturn) =>
  sendJson<GitHubApps>("POST", "/v1/github-apps/setups/finish", returned);

/** Where an app is installed and what it reads there; the server asks GitHub each time. */
export const appRepositories = (clientId: string, signal: AbortSignal) =>
  getJson<AppRepositories>(`/v1/github-apps/${encodeURIComponent(clientId)}/repositories`, {
    signal,
  });
