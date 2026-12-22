// The headlamp's light. What it rests on is at full contrast, always a whole line or a whole part of
// the UI, and a soft pool of light lies on the panel behind it. The rest is dim, but readable.
import type { ReactNode } from "react";
import { Easing, interpolate, useCurrentFrame } from "remotion";
import type { Box } from "./recording.ts";

/** A place the light reaches at frame `at`, after a move of 0.8 seconds. */
export type Stop = Box & { at: number };

const MOVE = 48;
/** How much is left of the text the light isn't on. Panels and their borders don't dim. */
export const DIM = 0.58;
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** Where the light is: on the first of `stops` from the start, on each other one from its `at`. */
export function lightAt(stops: Stop[], frame: number): Box {
  let box: Box = stops[0];
  for (const stop of stops.slice(1)) {
    const go = interpolate(frame, [stop.at - MOVE, stop.at], [0, 1], {
      ...clamp,
      easing: Easing.bezier(0.77, 0, 0.175, 1),
    });
    const mix = (key: keyof Box) => box[key] + (stop[key] - box[key]) * go;
    box = { x: mix("x"), y: mix("y"), width: mix("width"), height: mix("height") };
  }
  return box;
}

/** How far `thing` is lit, 0 to 1, as a whole: it is if the light rests where its middle is. */
export function litAt(stops: Stop[], frame: number, thing: Box): number {
  const arrived = (i: number) => {
    if (i >= stops.length) return 0;
    const { at } = stops[i];
    return interpolate(frame, i ? [at - 34, at - 6] : [at, at + 8], [0, 1], {
      ...clamp,
      easing: Easing.bezier(0.45, 0, 0.55, 1),
    });
  };
  const middle = thing.y + thing.height / 2;
  let dark = 1;
  for (const [i, { x, y, width, height }] of stops.entries()) {
    const on = x < thing.x + thing.width && x + width > thing.x && y <= middle && middle <= y + height;
    if (on) dark *= 1 - arrived(i) * (1 - arrived(i + 1));
  }
  return 1 - dark;
}

/** A round fall of light without an edge: `strength` in the middle, nothing at the rim. */
export const falloff = (strength: number) =>
  `radial-gradient(closest-side, ${Array.from({ length: 13 }, (_, i) => {
    const alpha = strength * Math.cos((Math.PI / 2) * (i / 12)) ** 2;
    return `rgb(255 236 196 / ${alpha.toFixed(4)}) ${((i / 12) * 100).toFixed(1)}%`;
  }).join(", ")})`;

/** A panel at `box` with the light of `stops` on its ground. Its children are placed in the frame. */
export function Surface(props: {
  box: Box;
  stops?: Stop[];
  round?: number;
  /** For a component that brings its own border. */
  bare?: boolean;
  children?: ReactNode;
}) {
  const { box, stops, round = 14, bare = false, children } = props;
  const frame = useCurrentFrame();
  const light = stops && lightAt(stops, frame);
  const on = stops ? interpolate(frame, [stops[0].at, stops[0].at + 24], [0, 1], clamp) : 0;
  // Wide around a line, and never tighter than its panel's padding.
  const [aside, above] = [300, 170];
  return (
    <div
      data-role="object"
      style={{
        position: "absolute",
        left: box.x,
        top: box.y,
        width: box.width,
        height: box.height,
        boxSizing: "border-box",
        borderRadius: round,
        background: "#17171a",
        overflow: "hidden",
      }}
    >
      {light && (
        <div
          style={{
            position: "absolute",
            left: light.x - box.x - aside,
            top: light.y - box.y - above,
            width: light.width + 2 * aside,
            height: light.height + 2 * above,
            background: falloff(0.1),
            opacity: on,
          }}
        />
      )}
      <div style={{ position: "absolute", left: -box.x, top: -box.y, width: 1920, height: 1080 }}>
        {children}
      </div>
      {!bare && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            borderRadius: round,
            boxShadow: "inset 0 0 0 2px #2a2a30",
          }}
        />
      )}
    </div>
  );
}
