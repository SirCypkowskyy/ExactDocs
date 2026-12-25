// The sounds of the promotional film (#1180): when each one is heard, how loud it is, and which of
// its versions the film has. intro-mix.ts puts them under the picture.
import { frameOf } from "./intro-camera.ts";
import {
  ANSWER,
  BACK,
  CLOSE,
  CODEX_BACK,
  COMMAND,
  CONFIG,
  DARK,
  DROP,
  FLIP,
  fade,
  HISTORY,
  HOME,
  LAST,
  MENU,
  NUMBER,
  OUT,
  PICK,
  QUESTION,
  ROLL,
  SAYS,
  SPLIT,
  WORDS_IN,
} from "./intro-time.ts";
import { COMMAND_PRESSES, QUESTION_PRESSES } from "./intro-typed.ts";
import { ON } from "./mole.ts";
import type { Screens } from "./screens.ts";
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

/** Two presses are never closer than this. */
const APART = 6;
const spaced = (frames: number[]) => {
  const kept: number[] = [];
  for (const frame of frames) if (frame - (kept.at(-1) ?? -APART) >= APART) kept.push(frame);
  return kept;
};
const heard = (presses: Press[]) => spaced(presses.map(({ at }) => at + 3));

/** The presses in the recording of an agent: every picture in which its input has got longer. */
export function pressesOf(agent: "claude" | "codex", { pictures }: Screens): number[] {
  const typed = pictures.filter(({ at }) => (at > 1490 && at < 1800) || (at > 4950 && at < 11_800));
  return spaced(typed.flatMap(({ at }) => frameOf(agent, at) ?? []));
}

export const MOMENTS: Record<Name, Moment> = {
  lamp: { at: [ON], level: -6 },
  /** The light writes a line, and draws one: the history, and the one under the last words. */
  line: { at: [WORDS_IN, HISTORY + 18, SAYS + 126], level: -14 },
  /** A full stop lands, and then as the point of the number. */
  dot: { at: [WORDS_IN + 26, WORDS_IN + 68, NUMBER + 16], level: -9 },
  /** intro-mix.ts adds the ones of the recordings. */
  keys: { at: [...heard(QUESTION_PRESSES), ...heard(COMMAND_PRESSES)], level: -10 },
  /** A colour gets its place under a version, and a line its place beside an answer. */
  marker: {
    at: [QUESTION + 22, QUESTION + 30, BACK + 50, BACK + 66, CODEX_BACK + 86, CODEX_BACK + 102],
    level: -11,
  },
  /** The two versions land as the rows of the menu. */
  menu: { at: [MENU + 22], level: -8 },
  pick: { at: [PICK], level: -14 },
  app: { at: [DROP], level: -2 },
  lift: { at: [OUT + 12], level: -8 },
  /** One version, file or word gives way to the next. */
  digit: { at: [ROLL + 14, SPLIT + 14, ANSWER - 10, ANSWER + 12, CONFIG + 16], level: -4 },
  dark: { at: [DARK + 18], level: -6 },
  /** The words of the last line, on their beats. */
  light: { at: [SAYS + 8, SAYS + 52, SAYS + 80, SAYS + 108], level: -11 },
  /** The window has turned, on the first beat of a bar. */
  turn: { at: [FLIP + 69], level: -2 },
  close: { at: [CLOSE + 20, COMMAND - 14], level: -8 },
  draw: { at: [HOME + 34], level: -16 },
  off: { at: [LAST], level: -8 },
};

/** The music comes with the light. Its last notes are quieter than the rest of it. */
export const loudness = (frame: number) =>
  0.6 * fade(frame, 10, 100) * (1 + 0.9 * fade(frame, HOME - 14, 10));
