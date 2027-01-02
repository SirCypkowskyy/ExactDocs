import type { Activity, JobViews, SettingsLibrary } from "../../model/settings";

export interface Props {
  owner: string;
  repo: string;
  library: SettingsLibrary;
  Import: JobViews["Import"];
  /** An instance admin: only they list a repository's refs with the GitHub App. */
  operator: boolean;
  activity: Activity;
  onStart: () => void;
}
