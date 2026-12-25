// When things happen in the promotional film (#1180), in frames, and how things move in it.
import { interpolate } from "remotion";

/** A bar of the music, "Night Owl" at 129 beats a minute. */
const BAR = (4 * 60 * 60) / 129;
/** The music comes back here, after half a second of silence. */
export const DROP = Math.round(6 * BAR);
/** Bar `count` after the drop. */
const bar = (count: number) => Math.round((6 + count) * BAR);

export const WORDS_IN = 150;
/** The light takes the first line back, and types the question. */
export const QUESTION = 292;
export const MENU = DROP - 130;
/** The light is on v1.3.0. */
export const PICK = DROP - 44;
/** The parts come out of the page. */
export const OUT = DROP + 160;
/** The control changes first, and that is seen before the answer follows, on a beat. */
export const ANSWER = bar(3.5);
export const TURN = ANSWER - 28;
/** The code block becomes the window of Claude Code. Its other side is Codex, which lands on a bar. */
export const DARK = ANSWER + 80;
export const FLIP = bar(8) - 92;
/** The light goes to the other command: to the older one in Claude Code, to the newer one in Codex. */
export const CLAUDE_NEXT = DARK + 168;
export const CODEX_NEXT = FLIP + 124;
/** The window closes around the light, which writes the last line, takes it back and types. */
export const CLOSE = bar(9);
export const SAYS = CLOSE + 56;
export const COMMAND = SAYS + 130;
/** The first of the four last notes. The light goes home. */
export const HOME = bar(12);
/** The mole turns his lamp off with the last note. */
export const LAST = bar(15);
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
