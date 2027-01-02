import { buttonVariants } from "@/shared/ui/button";

/** Where most apps live; the forms start with it. */
export const GITHUB_DOT_COM = "https://github.com/";

/** This page's own address: GitHub sends the browser back to it. */
export const RETURN_PATH = "/github-app";

/** The login of a person or an organization, as the server checks it. */
export const ACCOUNT = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$/;

/** How many repositories of an app are listed before the rest is asked for. */
export const REPOSITORIES_SHOWN = 8;

/** The field of GitHub's form that holds what the app may do. */
export const MANIFEST_FIELD = "manifest";

/** The form of an existing app before anything is typed. */
export const EMPTY_APP = { clientId: "", key: "", address: GITHUB_DOT_COM };

/** That form's boxes in the order they are shown, each with the ID of its input. */
export const APP_INPUTS = [
  ["clientId", "app-client-id"],
  ["key", "app-key"],
  ["address", "app-address"],
] as const;

/** An account's heading stays in sight while its repositories scroll, and looks like none of them. */
export const accountGroup =
  "overflow-visible not-first:mt-2 [&_[cmdk-group-heading]]:sticky [&_[cmdk-group-heading]]:-top-1 [&_[cmdk-group-heading]]:z-10 [&_[cmdk-group-heading]]:rounded-md [&_[cmdk-group-heading]]:bg-secondary [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-body [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-secondary-foreground";

/** A link or button beside the main way, underlined and otherwise as its text. */
export const quietLink =
  "rounded-sm underline underline-offset-2 outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring";

/** A small button that leads to GitHub. */
export const gitHubButton = buttonVariants({ variant: "outline", size: "sm" });
