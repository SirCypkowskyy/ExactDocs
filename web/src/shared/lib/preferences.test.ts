import { afterEach, describe, expect, it } from "vitest";
import { DEFAULT_PREFERENCES } from "@/shared/config/preferences";
import {
  normalizePreferences,
  readPreferences,
  resetPreferences,
  setPreferences,
} from "./preferences";

describe("interface preferences", () => {
  afterEach(() => resetPreferences());

  it("defaults the leaderboard opt-in to no (#510)", () => {
    expect(DEFAULT_PREFERENCES.leaderboard_opt_in).toBe(false);
    expect(normalizePreferences({}).leaderboard_opt_in).toBe(false);
  });

  it("takes only an explicit true as consent", () => {
    expect(normalizePreferences({ leaderboard_opt_in: true }).leaderboard_opt_in).toBe(true);
    for (const value of ["true", 1, "yes", null, undefined, {}]) {
      expect(normalizePreferences({ leaderboard_opt_in: value }).leaderboard_opt_in).toBe(false);
    }
  });

  it("keeps the opt-in with the other choices and drops it on reset", () => {
    setPreferences({ leaderboard_opt_in: true, theme: "dark" });
    expect(readPreferences()).toMatchObject({ leaderboard_opt_in: true, theme: "dark" });
    // The page itself does not change for it: it is not a look.
    expect(document.documentElement.dataset).not.toHaveProperty("leaderboard");
    resetPreferences();
    expect(readPreferences().leaderboard_opt_in).toBe(false);
  });

  it("reads choices stored before #510 with the opt-in off", () => {
    localStorage.setItem(
      "exactdocs-preferences",
      JSON.stringify({ ...DEFAULT_PREFERENCES, leaderboard_opt_in: undefined, theme: "dark" }),
    );
    expect(readPreferences()).toEqual({ ...DEFAULT_PREFERENCES, theme: "dark" });
  });

  it("keeps syntax colours on in choices stored before #1192, and off only when turned off", () => {
    const { code_colours: _, ...older } = { ...DEFAULT_PREFERENCES, theme: "dark" };
    localStorage.setItem("exactdocs-preferences", JSON.stringify(older));
    expect(readPreferences()).toEqual({ ...DEFAULT_PREFERENCES, theme: "dark" });
    expect(normalizePreferences({ code_colours: 0 }).code_colours).toBe(true);
    expect(normalizePreferences({ code_colours: false }).code_colours).toBe(false);
  });
});
