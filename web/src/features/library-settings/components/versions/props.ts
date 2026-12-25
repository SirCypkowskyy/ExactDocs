import type { Activity, JobViews, SettingsLibrary } from "../../model/settings";

export interface Props {
  owner: string;
  repo: string;
  library: SettingsLibrary;
  Import: JobViews["Import"];
  activity: Activity;
  onStart: () => void;
}
