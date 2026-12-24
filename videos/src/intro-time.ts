// When things happen in the promotional film (#1180), in frames, and the two ways things move in it.
import { Easing, interpolate } from "remotion";

/** A bar of the music, "Night Owl" at 128.95 beats a minute. */
const BAR = (4 * 60 * 60) / 128.95;
export const bar = (count: number) => Math.round(count * BAR);

export const WORDS_IN = bar(2) - 30;
export const QUESTION = bar(3.5);
export const MENU = bar(6.5);
/** The music comes back, after half a second of silence. */
export const DROP = bar(8);
export const NEWER = bar(12);
export const END = bar(16);

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** 0 to 1 from frame `at`: a spring without a bounce, at rest after `length` frames. */
export function settle(frame: number, at: number, length: number): number {
  const far = (time: number) => 1 - (1 + 9 * time) * Math.exp(-9 * time);
  return far(Math.min(1, Math.max(0, (frame - at) / length))) / far(1);
}

/** 0 to 1 from frame `at` in `length` frames, for a camera: it starts as softly as it lands. */
export const glide = (frame: number, at: number, length: number) =>
  interpolate(frame, [at, at + length], [0, 1], {
    ...clamp,
    easing: Easing.bezier(0.6, 0, 0.15, 1),
  });

/** For what only appears or goes. */
export const fade = (frame: number, at: number, length: number) =>
  interpolate(frame, [at, at + length], [0, 1], clamp);

export const mix = (from: number, to: number, go: number) => from + (to - from) * go;
