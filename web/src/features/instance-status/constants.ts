/** How often the banner asks again. */
export const POLL_MS = 60_000;

export const REPO = "https://github.com/SirCypkowskyy/ExactDocs";

/** A footer link: muted ink that turns to ink and underlines, a line high with a mouse, 44px on touch. */
export const footerLink =
  "inline-flex min-h-11 items-center gap-1 rounded-sm underline-offset-4 outline-none transition-colors duration-(--dur-fast) ease-(--ease-out) fine:min-h-7 focus-visible:ring-2 focus-visible:ring-ring can-hover:hover:text-foreground can-hover:hover:underline [&_svg]:size-3";

export const bannerAction =
  "inline-flex items-center gap-1 font-medium whitespace-nowrap underline underline-offset-2 outline-none focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring [&_svg]:size-3.5";

/** What the banner tells operators to run where the server runs. */
export const REINDEX = "exactdocs reindex";

/** The storage key that holds the dismissed notices (in both session and local storage). */
export const DISMISSED_KEY = "exactdocs-dismissed-notices";
