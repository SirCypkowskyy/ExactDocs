import { useNavigate } from "@tanstack/react-router";
import { DEFAULTS } from "../constants";
import type { Board } from "../model/leaderboard";

/** Writes a choice of board to the URL (a default is left out) and goes back to page 1. */
export function useChoose() {
  const navigate = useNavigate();
  return (patch: Partial<Board>) =>
    void navigate({
      to: ".",
      search: (prev: Record<string, unknown>) => {
        const next: Record<string, unknown> = { ...prev, page: undefined };
        for (const [key, value] of Object.entries(patch)) {
          next[key] = value === DEFAULTS[key as keyof Board] ? undefined : value;
        }
        return next;
      },
      replace: true,
      resetScroll: false,
    } as never);
}
