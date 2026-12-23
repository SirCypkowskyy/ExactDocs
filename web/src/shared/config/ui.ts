import {
  Blocks,
  Boxes,
  Braces,
  Component,
  Layers,
  type LucideIcon,
  Package,
  Puzzle,
  SquareTerminal,
} from "lucide-react";
import type { LibraryChoicesQuery } from "@/shared/ui/library-combobox";

export const AVATAR_SIZES = {
  md: "size-6 text-small",
  lg: "size-8 text-small",
} as const;

export const BRAND_MARK_SIZES = { sm: "size-4", md: "size-5" } as const;

/** A deploy key file is a few kilobytes; anything far bigger is not one. */
export const MAX_KEY_FILE = 32 * 1024;

/** Above this many libraries the list is grouped by owner. */
export const GROUP_LIBRARIES_FROM = 20;

/** Libraries kept in "Recent". */
export const RECENT_LIBRARIES_MAX = 5;

export const RECENT_LIBRARIES_KEY = "exactdocs-recent-libraries";

/** How long typing rests before a `query` asks again. */
export const LIBRARY_SEARCH_DEBOUNCE_MS = 200;

/** Asks nothing: a stand-in while there is no `query` or the list has never opened. */
export const IDLE_LIBRARY_CHOICES: LibraryChoicesQuery = {
  queryKey: ["library-combobox", "idle"],
  queryFn: () => ({ options: [] }),
  enabled: false,
};

export const LIBRARY_MARK_ICONS: readonly LucideIcon[] = [
  Package,
  Boxes,
  Blocks,
  Braces,
  Puzzle,
  Layers,
  Component,
  SquareTerminal,
];

export const LINE_BG = [
  "bg-line-1",
  "bg-line-2",
  "bg-line-3",
  "bg-line-4",
  "bg-line-5",
  "bg-line-6",
  "bg-line-7",
  "bg-line-8",
] as const;

export const LIBRARY_MARK_SIZES = {
  sm: "size-6 [&_svg]:size-3.5",
  md: "size-7 [&_svg]:size-4",
  lg: "size-9 [&_svg]:size-5",
  xl: "size-12 [&_svg]:size-6",
} as const;

export const meterFill = {
  route: "bg-route",
  warning: "bg-warning",
  destructive: "bg-destructive",
} as const;

export const modeRow = "flex items-start gap-3 py-2.5";

export const modeBox = "mt-0.5 size-4 flex-none accent-primary";

/** The published documentation (zensical.toml `site_url`); guide paths resolve under it. */
export const DOCS_URL = "https://sircypkowskyy.github.io/ExactDocs/";

export const pathErrorText = "fade-in text-small font-medium text-destructive";

export const pathLabel = "mb-1 block text-body text-muted-foreground md:sr-only";

export const FILTER_REFS_FROM = 15;

export const ROUTE_LINE_COUNT = 8;

export const TAG_SKELETON_WIDTHS = ["w-14", "w-10", "w-16"];

export const tagBase =
  "inline-flex h-11 max-w-full min-w-0 shrink-0 items-center gap-1.5 rounded-full fine:h-8";

/** A toggle reads like a choice (body text); a removable chip like a note about the list (small). */
export const tagToggle =
  "cursor-pointer px-3 text-body outline-none transition-[background-color,scale] duration-(--dur-fast) ease-(--ease-out) focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background motion-safe:active:scale-[0.97] fine:px-2.5";

/** A spinner waits this long, so a fast request never flashes one. */
export const SPINNER_DELAY_MS = 500;
/** A spinner that has shown stays at least this long, so it never blinks. */
export const SPINNER_MIN_MS = 200;
