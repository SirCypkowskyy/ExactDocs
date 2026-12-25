// Where the terminals of the two agents are in the promotional film, and which moment of their
// recordings is on them. Waits are cut and typing runs faster; what is on screen is never changed.
import { interpolate } from "remotion";
import { TALL } from "./intro-cells.ts";
import { BACK, CLOSE, CODEX_BACK, DARK, ease, FLIP, mix, path, type Step } from "./intro-time.ts";
import type { Box } from "./recording.ts";
import type { Out } from "./screens.ts";

export const [COLUMNS, ROWS] = [84, 28];
export type Agent = "claude" | "codex";

type Key = readonly [frame: number, milliseconds: number];
const START = DARK + 28;
/** Claude Code: its start, the question, the calls, the answer. */
const CLAUDE: Key[] = [
  [START, 1480],
  [START + 18, 1984],
  [START + 24, 2070],
  [START + 56, 5140],
  [START + 152, 12430],
  [START + 158, 13186],
  [START + 184, 14000],
  [START + 185, 14720],
  [START + 208, 15700],
  [START + 209, 16900],
  [START + 230, 17500],
  [START + 231, 18700],
  [BACK - 1, 19900],
  [BACK, 21355],
];
const TURNED = FLIP + 66;
const CODEX: Key[] = [
  [TURNED, 4960],
  [TURNED + 92, 11750],
  [TURNED + 98, 12964],
  [TURNED + 112, 13700],
  [TURNED + 113, 15500],
  [TURNED + 132, 16100],
  [TURNED + 133, 22200],
  [CODEX_BACK + 22, 22900],
  [CODEX_BACK + 23, 24100],
  [CODEX_BACK + 118, 29979],
  [CLOSE - 34, 29979],
  [CLOSE - 4, 30925],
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

export interface View {
  /** The left top corner of the first cell in the frame, and how wide a cell is there. */
  x: number;
  y: number;
  cell: number;
}
/** The two windows on the ground, as large as there is room. */
const STANDS: Record<Agent, View> = {
  claude: { cell: 18.9, x: 296, y: 66 },
  codex: { cell: 15.6, x: 556, y: 60 },
};

/** The camera over a terminal: a cell is `cell` pixels wide, and `column` and `row` are at the left and
 * the top of the frame. */
export function viewOf(agent: Agent, frame: number): View {
  const along = (first: number, ...steps: Step[]) => path(frame, first, ...steps);
  if (agent === "claude") {
    // The first screen ends before the plan of the account. The camera goes down to the input, and
    // only then further away: the row with the plan is above the frame by then (intro.test.ts).
    const cell = along(84, [START + 66, 37, 56], [START + 124, 22.4, 40], [START + 160, 34, 50]);
    const row = along(-0.35, [START + 44, 4.9, 44], [START + 160, 5.3, 50]);
    const column = along(
      -1,
      [START + 66, -1.6, 50],
      [START + 86, 32.5, 70],
      [START + 122, -0.9, 42],
    );
    const near = { cell, x: -column * cell, y: -row * cell * TALL };
    const back = ease(frame, BACK, 64);
    const stand = STANDS.claude;
    const drift = 1 + 0.02 * ease(frame, BACK + 40, 420);
    return {
      cell: mix(near.cell, stand.cell * drift, back),
      x: mix(near.x, stand.x - (drift - 1) * 1300, back),
      y: mix(near.y, stand.y - (drift - 1) * 260, back),
    };
  }
  const back = ease(frame, CODEX_BACK, 60);
  const cell = 22.4;
  const drift = 1 + 0.015 * ease(frame, CODEX_BACK + 40, 420);
  const stand = STANDS.codex;
  return {
    cell: mix(cell, stand.cell * drift, back),
    x: mix(0.9 * cell, stand.x - (drift - 1) * 1200, back),
    y: mix(along(210, [TURNED + 108, 40, 70]), stand.y - (drift - 1) * 480, back),
  };
}

/** The window around the cells. While the camera is close its edge is out of the frame. */
export function plateOf(agent: Agent, frame: number): Box {
  const { x, y, cell } = viewOf(agent, frame);
  const pad = 1.15 * cell;
  const own: Box = {
    x: x - pad,
    y: y - pad,
    width: COLUMNS * cell + 2 * pad,
    height: ROWS * cell * TALL + 2 * pad,
  };
  const close = 1 - ease(frame, agent === "claude" ? BACK : CODEX_BACK, 60);
  const out = 90 * close;
  const left = mix(own.x, Math.min(own.x, -out), close);
  const top = mix(own.y, Math.min(own.y, -out), close);
  const right = mix(own.x + own.width, Math.max(own.x + own.width, 1920 + out), close);
  const bottom = mix(own.y + own.height, Math.max(own.y + own.height, 1080 + out), close);
  return { x: left, y: top, width: right - left, height: bottom - top };
}

/** The account's plan is there on the start screen of Claude Code. It isn't in the copy of the
 * recording, so the film must never show the place. */
export const PLAN: Out = { row: 3, column: 22, until: 21_355 };
export const showsPlan = (frame: number) => {
  const { row, column, until } = PLAN;
  const { x, y, cell } = viewOf("claude", frame);
  if (frame > FLIP || clockOf("claude", frame) >= until) return false;
  return x + column * cell < 1920 && y + (row + 1) * cell * TALL > 0;
};

/** How the window is turned: Claude Code, its edge, Codex. */
export const windowTurn = (frame: number) => 180 * ease(frame, FLIP, 100);
/** Which rows of the last picture belong to v1.3.0 and to v1.4.0. */
export const PARTS: Record<Agent, readonly [older: [number, number], newer: [number, number]]> = {
  claude: [
    [0, 5],
    [6, 14],
  ],
  codex: [
    [0, 8],
    [9, 20],
  ],
};
/** The height in the frame of a row's upper edge. */
export const rowAt = (agent: Agent, frame: number, row: number) => {
  const { y, cell } = viewOf(agent, frame);
  return y + row * cell * TALL;
};
/** Where the gold ground ends and the green one begins, behind the window. */
export const seamBehind = (frame: number) => {
  const at = (agent: Agent) => {
    const [[, end], [begin]] = PARTS[agent];
    return rowAt(
      agent,
      Math.max(frame, agent === "claude" ? BACK + 60 : CODEX_BACK + 60),
      (end + begin) / 2,
    );
  };
  return mix(
    mix(at("claude"), at("codex"), ease(frame, FLIP + 20, 70)),
    540,
    ease(frame, CLOSE, 44),
  );
};
