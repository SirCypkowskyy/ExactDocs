import type {
  Font,
  Language,
  Motion,
  Preferences,
  Snapshot,
  Theme,
} from "@/shared/lib/preferences";

export const THEMES: readonly Theme[] = ["light", "dark", "system"];

export const TEXT_SCALES = [90, 100, 110, 125, 150] as const;

export const MOTIONS: readonly Motion[] = ["system", "reduced", "full"];

export const FONTS: readonly Font[] = ["default", "hyperlegible", "dyslexic", "system"];

export const DEFAULT_PREFERENCES: Preferences = {
  theme: "system",
  contrast: "standard",
  text_scale: 100,
  text_spacing: "standard",
  motion: "system",
  font: "default",
  underline_links: false,
  large_targets: false,
  language: "system",
  library_logos: true,
  leaderboard_opt_in: false,
  code_colours: true,
};

/** localStorage key; index.html reads the same key before first paint. Kept across sign-outs. */
export const PREFERENCES_STORAGE_KEY = "exactdocs-preferences";

/** The key the theme lived under before #486; read once so nobody loses their choice. */
export const LEGACY_THEME_KEY = "exactdocs-theme";

export const DARK_QUERY = "(prefers-color-scheme: dark)";

export const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";

export const SERVER_SNAPSHOT: Snapshot = {
  prefs: DEFAULT_PREFERENCES,
  resolved: "light",
  language: "en",
};

/** Each language's name in itself: the switcher never translates them. */
export const LANGUAGE_NAMES: Readonly<Record<Language, string>> = {
  en: "English",
  pl: "Polski",
};

export const LANGUAGES: readonly Language[] = ["en", "pl"];
