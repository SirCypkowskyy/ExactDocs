// The headlamp. Its children are there twice: dim, and at full contrast where the light is.
import type { ReactNode } from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from "remotion";
import type { Box } from "./recording.ts";

/** A place the light reaches at frame `at`, after a move of 0.8 seconds. */
export type Stop = Box & { at: number };

const MOVE = 48;
/** How much is left of what the light doesn't reach. */
export const DIM = 0.4;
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

/** The first stop is where the lamp is switched on, at its `at`. */
export function Lamplight({ stops, children }: { stops: Stop[]; children: ReactNode }) {
  const frame = useCurrentFrame();
  const { x, y, width, height } = lightAt(stops, frame);
  const on = interpolate(frame, [stops[0].at, stops[0].at + 8], [0, 1], clamp);
  // The light falls off in these pixels: in a few around a line of text, or the next line is lit too.
  const edge = height < 200 ? 12 : 64;
  const fade = (direction: string, from: number, to: number) =>
    `linear-gradient(to ${direction}, transparent ${from - edge}px, black ${from}px, black ${to}px, transparent ${to + edge}px)`;
  return (
    <>
      <AbsoluteFill style={{ opacity: DIM }}>{children}</AbsoluteFill>
      <AbsoluteFill
        style={{
          opacity: on,
          maskImage: `${fade("right", x, x + width)}, ${fade("bottom", y, y + height)}`,
          maskComposite: "intersect",
          filter: "sepia(0.14)",
        }}
      >
        {children}
      </AbsoluteFill>
    </>
  );
}
