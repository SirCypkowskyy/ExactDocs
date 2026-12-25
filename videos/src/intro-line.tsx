// A line of two short sentences in the promotional film, which its light writes: what the light has
// passed is there, and the light is the last full stop.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { INK, type, wide } from "./intro-look.ts";
import { ease, mix } from "./intro-time.ts";

const BIG = 124;
/** The light is the full stop, so the words leave room for it. */
const STOP = 0.27 * BIG;
const GAP = 0.2 * BIG;
const BASE = 588;

export interface Words {
  first: string;
  second: string;
  /** The light starts to write it here, and goes on with the second sentence there. */
  at: number;
  next: number;
  /** The light goes back over it from here on, and takes it. */
  until: number;
}

/** Where the line and its light are, and how near it is. */
export function lineAt({ first, second, at, next, until }: Words, frame: number) {
  const one = wide(first, BIG) + STOP;
  const all = one + GAP + wide(second, BIG) + STOP;
  const go = ease(frame, next, 58);
  const left = 960 - mix(one, all, go) / 2;
  const near = 1 + 0.02 * ease(frame, at, 1.6 * (until - at));
  const high = BASE - 0.085 * BIG;
  return {
    left,
    second: left + one + GAP,
    near,
    start: { x: 960 + (left - 0.3 * BIG - 960) * near, y: 540 + (high - 540) * near },
    stop: {
      x: 960 + (left + mix(one, all, go) - 0.13 * BIG - 960) * near,
      y: 540 + (high - 540) * near,
    },
    firstStop: left + one - 0.13 * BIG,
  };
}

/** So long it takes to go back over a line. */
export const ERASE = 40;

/** The place of the light while it writes the line, and while it takes it back. */
const writtenTo = (words: Words, frame: number) => {
  const { start, stop } = lineAt(words, frame);
  return mix(start.x, stop.x, ease(frame, words.at - 2, 58) - ease(frame, words.until, ERASE));
};

export function Line({ words }: { words: Words }) {
  const frame = useCurrentFrame();
  const { left, second, firstStop, near } = lineAt(words, frame);
  const top = BASE - 0.86 * BIG;
  const light = writtenTo(words, frame);
  /** The letters behind the light are softer when it is fast. */
  const soft = Math.min(90, 5 * Math.abs(light - writtenTo(words, frame - 1)));
  const passed = frame > words.next + 70 && frame < words.until ? 2000 : 960 + (light - 960) / near;
  return (
    <AbsoluteFill
      style={{
        scale: String(near),
        maskImage: `linear-gradient(90deg, #000 ${passed - soft - 1}px, transparent ${passed}px)`,
      }}
    >
      {/* Moved as a whole: a `left` that changes goes from pixel to pixel. */}
      <AbsoluteFill style={{ translate: `${left}px 0` }}>
        <div style={{ ...type(BIG), left: 0, top }}>{words.first}</div>
        <div
          style={{
            position: "absolute",
            left: firstStop - left - 0.075 * BIG,
            top: BASE - 0.16 * BIG,
            width: 0.15 * BIG,
            height: 0.15 * BIG,
            borderRadius: BIG,
            background: INK,
          }}
        />
        <div style={{ ...type(BIG), left: second - left, top }}>{words.second}</div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}
