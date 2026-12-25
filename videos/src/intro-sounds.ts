// The sounds of the promotional film (#1180): when each one is heard, how loud it is, and which of
// its versions the film has. intro-mix.ts puts them under the picture.
import {
  ANSWER,
  CLAUDE_NEXT,
  CLOSE,
  CODEX_NEXT,
  DARK,
  DROP,
  FLIP,
  fade,
  HOME,
  LAST,
  MENU,
  OUT,
  PICK,
  SAYS,
  TURN,
  WORDS_IN,
} from "./intro-time.ts";
import { ASKED, COMMAND_PRESSES, QUESTION_PRESSES } from "./intro-typed.ts";
import { ON } from "./mole.ts";
import type { Press } from "./typing.ts";

/** The version of each sound: 2 is the file `<name>-2.wav`. `a` is the one of the film. */
export const SETS = {
  a: {
    lamp: 1,
    line: 1,
    dot: 1,
    keys: 1,
    marker: 1,
    menu: 1,
    pick: 1,
    app: 1,
    lift: 1,
    digit: 1,
    dark: 1,
    light: 1,
    turn: 1,
    close: 1,
    draw: 1,
    off: 1,
  },
  b: {
    lamp: 2,
    line: 2,
    dot: 2,
    keys: 2,
    marker: 2,
    menu: 2,
    pick: 2,
    app: 2,
    lift: 2,
    digit: 2,
    dark: 2,
    light: 2,
    turn: 2,
    close: 2,
    draw: 2,
    off: 2,
  },
  c: {
    lamp: 3,
    line: 3,
    dot: 3,
    keys: 3,
    marker: 3,
    menu: 3,
    pick: 3,
    app: 3,
    lift: 3,
    digit: 3,
    dark: 3,
    light: 3,
    turn: 3,
    close: 3,
    draw: 3,
    off: 3,
  },
} as const;

export type Name = keyof typeof SETS.a;
export type Choice = Record<Name, number>;

/** Every file has its hit, or the start of its stroke, here, in seconds. */
export const LEAD = 0.8;
/** A file of keys has so many presses, so many seconds apart. */
export const TAPS = { count: 8, apart: 0.5 };

interface Moment {
  /** The frames of its hits. */
  at: number[];
  /** In decibels, from the common loudness of the files. */
  level: number;
}

/** A hand is heard on every press that is not too close to the last one. */
function heard(presses: Press[]): number[] {
  const frames: number[] = [];
  for (const { at } of presses) if (at + 3 - (frames.at(-1) ?? -9) >= 6) frames.push(at + 3);
  return frames;
}

export const MOMENTS: Record<Name, Moment> = {
  lamp: { at: [ON], level: -6 },
  /** The light writes a line. */
  line: { at: [WORDS_IN, SAYS], level: -14 },
  /** It lands as its last full stop. */
  dot: { at: [WORDS_IN + 88, SAYS + 70], level: -9 },
  keys: { at: [...heard(QUESTION_PRESSES), ...heard(COMMAND_PRESSES)], level: -10 },
  /** The colour goes under a version. */
  marker: { at: [ASKED - 35, ASKED - 7], level: -11 },
  /** The two versions land as the rows of the menu. */
  menu: { at: [MENU + 32], level: -8 },
  pick: { at: [PICK], level: -14 },
  app: { at: [DROP], level: -2 },
  lift: { at: [OUT + 14], level: -8 },
  digit: { at: [TURN + 12, ANSWER + 4], level: -4 },
  dark: { at: [DARK + 22], level: -6 },
  /** The light goes from one command to the other. */
  light: { at: [CLAUDE_NEXT + 4, CODEX_NEXT + 4], level: -11 },
  /** The window has turned, on the first beat of a bar. */
  turn: { at: [FLIP + 92], level: -2 },
  close: { at: [CLOSE + 22], level: -8 },
  draw: { at: [HOME + 34], level: -16 },
  off: { at: [LAST], level: -8 },
};

/** The music comes with the light. Its last notes are quieter than the rest of it. */
export const loudness = (frame: number) =>
  0.6 * fade(frame, 10, 100) * (1 + 0.9 * fade(frame, HOME - 14, 10));
