// When things happen in the promotional film (#1180), in frames, and how things move in it.
import { interpolate } from "remotion";

/** A bar of the music, "Night Owl" at 129 beats a minute. */
const BAR = (4 * 60 * 60) / 129;
/** The music comes back here, after half a second of silence. */
export const DROP = Math.round(6 * BAR);
/** Bar `count` after the drop. */
const bar = (count: number) => Math.round((6 + count) * BAR);

/** The lamp opens into the gold ground, and the light writes the first line on it. */
export const FLOOD = 82;
export const WORDS_IN = 100;
/** Its full stop becomes the point of the number, which rolls from one version to the next. */
export const NUMBER = 200;
export const ROLL = 254;
/** Both versions, each on its own colour, and then in the question. */
export const SPLIT = 306;
export const QUESTION = 346;
/** The two versions become two stations of a line, and those the rail of the menu. */
export const HISTORY = 508;
export const MENU = 574;
/** The film's own letters are where the menu has them, and from here on they are the menu's. */
export const ROWS_IN = MENU + 41;
/** The light is on v1.3.0. */
export const PICK = DROP - 44;
/** The control and the command come out of the page. */
export const OUT = DROP + 98;
/** The version changes, on a bar. */
export const ANSWER = bar(2);
/** The command gives way to the config that connects an agent, and that to the terminal. */
export const CONFIG = bar(3) - 12;
export const DARK = bar(4) - 18;
/** The window stands on the two colours, and then turns round to the other agent. */
export const BACK = bar(6) + 52;
export const FLIP = bar(8) + 42;
export const CODEX_BACK = bar(10) + 60;
/** The window closes to a cursor between the two colours, which say the last line. */
export const CLOSE = bar(13) - 30;
export const SAYS = CLOSE + 22;
export const COMMAND = bar(15) - 12;
/** The first of the four last notes. The light goes home. */
export const HOME = bar(16);
/** The mole turns his lamp off with the last note. */
export const LAST = bar(19);
export const END = LAST + 54;

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** 0 to 1 from frame `at`: it starts and lands softly, and has 99.8% of the way after `length`
 * frames. It is the answer of two springs in a row, without a bounce, so its speed has no kinks, and
 * the sum of two of them has none either: a move that begins before the last one ends takes over its
 * speed. */
export function ease(frame: number, at: number, length: number): number {
  const time = Math.max(0, (12 * (frame - at)) / length);
  return 1 - (1 + time + time ** 2 / 2 + time ** 3 / 6) * Math.exp(-time);
}

export type Step = readonly [at: number, to: number, length: number];
/** A value on its way through `steps`. */
export const path = (frame: number, first: number, ...steps: Step[]) =>
  steps.reduce(
    (sum, [at, to, length], i) =>
      sum + (to - (i ? steps[i - 1][1] : first)) * ease(frame, at, length),
    first,
  );

/** For what only appears or goes. */
export const fade = (frame: number, at: number, length: number) =>
  interpolate(frame, [at, at + length], [0, 1], clamp);

export const mix = (from: number, to: number, go: number) => from + (to - from) * go;
export const within = (value: number) => Math.min(1, Math.max(0, value));
