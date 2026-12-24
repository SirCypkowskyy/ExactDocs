// What the shots of the promotional film (#1180) share: its easings, and the line that never moves.
import type { ReactNode } from "react";
import { AbsoluteFill, Easing } from "remotion";

export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const glide = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
export const land = { ...clamp, easing: Easing.bezier(0.5, 0, 0.1, 1) };
export const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };
export const GROUND = "#0e0e10";
export const LAMP = "#f5c542";

export const BEAT = 30;
/** The picture; under it is a band for the words. */
export const HEIGHT = 880;

/** The line that never moves: `docker run …` starts at x and has its middle at y. `SIZE` pixels are
 * one CSS pixel of the app when the camera is at the line. */
export const SIZE = 2.55;
export const LINE = { x: 149, y: 475 };
export const LETTER = 8.4 * SIZE;
export const LEADING = 23.09375 * SIZE;

/** Blur along the way something moves, `speed` in pixels a frame. */
export function Moving({
  speed,
  id,
  children,
}: {
  speed: number;
  id: string;
  children: ReactNode;
}) {
  const blur = Math.min(10, Math.abs(speed) * 0.22);
  return (
    <AbsoluteFill style={{ filter: blur > 0.6 ? `url(#${id})` : undefined }}>
      <svg width={0} height={0} style={{ position: "absolute" }}>
        <title>Motion blur</title>
        <filter id={id} x="0" y="-5%" width="100%" height="110%">
          <feGaussianBlur stdDeviation={`0 ${blur}`} />
        </filter>
      </svg>
      {children}
    </AbsoluteFill>
  );
}

/** The image on the line, `payments:1.3`, and the version in the agent's call, by their first letter
 * from the start of the line. */
export const IMAGE = {
  from: "docker run --rm -p 8080:8080 registry.acme.invalid/".length,
  letters: "payments:1.3".length,
};
export const VERSION = {
  from: '  "/sircypkowskyy/acme-payments/'.length - 5,
  letters: "v1.3.0".length,
};

/** The lamp's underline. */
export function Underline({
  from,
  letters,
  grow,
}: {
  from: number;
  letters: number;
  grow: number;
}) {
  return (
    <div
      style={{
        position: "absolute",
        left: LINE.x + from * LETTER,
        top: LINE.y + 26,
        width: letters * LETTER,
        height: 7,
        borderRadius: 4,
        background: LAMP,
        scale: `${grow} 1`,
      }}
    />
  );
}
