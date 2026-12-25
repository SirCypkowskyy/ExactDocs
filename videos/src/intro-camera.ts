// The window of the two agents in the promotional film: where it is, which lines are in it, and which
// moment of the recordings. Waits are cut and typing runs faster; the cells are never changed.
import { interpolate } from "remotion";
import { TALL } from "./intro-cells.ts";
import { at, go, mix, over } from "./intro-time.ts";
import type { Box } from "./recording.ts";

const COLUMNS = 84;
/** So many lines are in the window: the answers fit it from the first heading to the last commit. */
export const LINES = 23;
/** A cell is so many pixels wide. */
export const CELL = 19;
export const ROW = CELL * TALL;
/** Between the edge of the window and its cells. */
const PAD = 22;
/** The window doesn't move while it is read. */
const [WIDE, HIGH] = [COLUMNS * CELL + 2 * PAD, LINES * ROW + 2 * PAD];
export const STANDS: Box = {
  x: (1920 - WIDE) / 2,
  y: Math.round((1080 - HIGH) / 2),
  width: WIDE,
  height: HIGH,
};
/** What of the window has cells. */
export const INSIDE: Box = {
  x: STANDS.x + PAD,
  y: STANDS.y + PAD,
  width: COLUMNS * CELL,
  height: LINES * ROW,
};

export type Agent = "claude" | "codex";
type Key = readonly [frame: number, milliseconds: number];
/** Claude Code: its start, the question, three calls, the answer. */
const CLAUDE: Key[] = [
  [at("claude"), 1480],
  [over("claude") - 1, 1984],
  [over("claude"), 2073],
  [at("claudeAsks"), 5140],
  [over("claudeAsks"), 12_430],
  [at("claudeCalls"), 13_100],
  [at("claudeCalls") + 1, 13_186],
  [at("claudeCalls") + 20, 13_850],
  [at("claudeCalls") + 21, 14_723],
  [at("claudeCalls") + 58, 16_100],
  [at("claudeCalls") + 59, 16_177],
  [at("claudeCalls") + 80, 17_000],
  [at("claudeCalls") + 81, 17_264],
  [over("claudeCalls"), 18_900],
  [over("claudeCalls") + 1, 21_355],
];
/** Codex: the question, one call for each version, the answer. */
const CODEX: Key[] = [
  [at("codexAsks"), 4960],
  [over("codexAsks"), 12_400],
  [at("codexCalls"), 12_900],
  [at("codexCalls") + 1, 12_964],
  [at("codexCalls") + 8, 13_300],
  [at("codexCalls") + 9, 15_530],
  [at("codexCalls") + 16, 16_092],
  [at("codexCalls") + 17, 22_227],
  [at("codexCalls") + 22, 22_271],
  [at("codexScroll") - 1, 23_900],
  [at("codexScroll"), 24_156],
  [over("codexScroll") - 10, 29_879],
  [over("codexScroll"), 30_925],
];
export const clockOf = (agent: Agent, frame: number) => {
  const keys = agent === "claude" ? CLAUDE : CODEX;
  return interpolate(
    frame,
    keys.map(([at]) => at),
    keys.map(([, time]) => time),
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
};
/** The frame in which a moment of the recording is on screen. */
export function frameOf(agent: Agent, time: number): number | undefined {
  const keys = agent === "claude" ? CLAUDE : CODEX;
  for (const [i, [at, from]] of keys.slice(0, -1).entries()) {
    const [next, to] = keys[i + 1];
    // Between two frames that touch is a cut: what was there is not in the film.
    if (time >= from && time <= to && to > from && next - at > 1)
      return Math.round(at + ((next - at) * (time - from)) / (to - from));
  }
  return undefined;
}

/** The line at the top of the window. It goes down to the answer, and ends with the second commit. */
export const topOf = (agent: Agent, frame: number) =>
  agent === "claude"
    ? 8 * go(frame, "claudeScroll")
    : mix(9 * go(frame, "codexCalls"), 29, go(frame, "codexScroll"));

/** How the window is turned: Claude Code, its edge, Codex. */
export const windowTurn = (frame: number) => 180 * go(frame, "turns");

/** The two versions beside the window: the lines that each one is about, from and to. */
export const SETS = [
  {
    agent: "claude",
    top: 8,
    lines: [
      [14, 21],
      [23, 30],
    ],
    comes: ["claudeLabels", "claudeLabels"],
    lit: ["claudeOlder", "claudeNewer"],
    leaves: "claudeLabelsOut",
  },
  // The two calls, by the line that has the ref.
  {
    agent: "codex",
    top: 9,
    lines: [
      [14, 15],
      [22, 23],
    ],
    comes: ["refOlder", "refNewer"],
    lit: undefined,
    leaves: "refsOut",
  },
  {
    agent: "codex",
    top: 29,
    lines: [
      [29, 39],
      [41, 51],
    ],
    comes: ["codexLabels", "codexLabels"],
    lit: ["codexOlder", "codexNewer"],
    leaves: "codexLabelsOut",
  },
] as const;
