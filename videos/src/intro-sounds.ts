// The sounds of the promotional film (#1180): when each one is heard, how loud it is, and which of
// its versions the film has. intro-mix.ts puts them under the picture.
import { frameOf } from "./intro-camera.ts";
import { at, DROP, fade, HOME, type Move } from "./intro-time.ts";
import { COMMAND_PRESSES, QUESTION_PRESSES } from "./intro-typed.ts";
import type { Screens } from "./screens.ts";
import type { Press } from "./typing.ts";

/** The version of each sound in the film: 1 is the file `<name>-1.wav`. */
export const SET = {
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
};

export type Name = keyof typeof SET;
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
  /** The lamp opens to the ground. */
  lamp: { at: [at("lamp") + 4], level: -6 },
  /** A line comes, and one is drawn. */
  line: { at: [at("one") + 2, at("two") + 2, at("under") + 4], level: -14 },
  /** The second chip lands, and the window as a full stop. */
  dot: { at: [at("chipTwo") + 20, at("closes") + 28], level: -9 },
  /** intro-mix.ts adds the ones of the recordings. */
  keys: { at: [...heard(QUESTION_PRESSES), ...heard(COMMAND_PRESSES)], level: -10 },
  /** A colour gets its place: on a version, on a line, beside an answer. */
  marker: {
    at: (
      [
        ...["chipOne", "mark", "url", "claudeOlder", "claudeNewer"],
        ...["refOlder", "refNewer", "codexOlder", "codexNewer"],
      ] as Move[]
    ).map((name) => at(name) + 6),
    level: -11,
  },
  /** The two versions land as the rows of the menu. */
  menu: { at: [at("rows") + 32], level: -8 },
  pick: { at: [at("pick")], level: -14 },
  app: { at: [DROP], level: -2 },
  lift: { at: [at("out") + 10], level: -8 },
  /** One version, or one thing, gives way to the next. */
  digit: {
    at: [at("chipTwo") + 8, at("control") + 12, at("config") + 12],
    level: -4,
  },
  dark: { at: [at("ground") + 16], level: -6 },
  /** The words of the last line, on their beats. */
  light: {
    at: (["yours", "word1", "word2", "word3"] as const).map((name) => at(name) + 12),
    level: -11,
  },
  /** The window has turned, on a beat. */
  turn: { at: [at("turns") + 70], level: -2 },
  close: { at: [at("closes") + 14, at("opens") + 16], level: -8 },
  draw: { at: [at("mole") + 2], level: -16 },
};

/** The music comes with the light. Its last notes are quieter than the rest of it. */
export const loudness = (frame: number) =>
  0.6 * fade(frame, 10, 100) * (1 + 0.9 * fade(frame, HOME - 14, 10));
