// What the promotional film says at its end: one line, and the command that starts ExactDocs.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import type { Words } from "./intro-line.tsx";
import { type } from "./intro-look.ts";
import { COMMAND, ease, HOME, mix, SAYS } from "./intro-time.ts";

export const CLOSING: Words = {
  first: "Your version",
  second: "Word for word",
  at: SAYS,
  next: SAYS + 48,
  until: COMMAND - 22,
};

export const COMMAND_LINE = "uvx exactdocs serve";
const SIZE = 104;
const LEFT = 960 - (COMMAND_LINE.length * 0.6 * SIZE) / 2;
/** Where the light is before letter `count` of the command. */
export const commandAt = (count: number) => ({
  x: LEFT + count * 0.6 * SIZE + (count ? 26 : -26),
  y: 548,
});

/** The light writes it too. */
export const WRITES = { at: COMMAND + 4, length: 84 };
export function Command() {
  const frame = useCurrentFrame();
  const go = ease(frame, WRITES.at, WRITES.length);
  const passed =
    frame < HOME - 16 ? mix(commandAt(0).x, commandAt(COMMAND_LINE.length).x, go) : 2000;
  return (
    <AbsoluteFill
      style={{
        scale: String(1 + 0.015 * ease(frame, COMMAND, 260)),
        maskImage: `linear-gradient(90deg, #000 ${passed - 60}px, transparent ${passed}px)`,
      }}
    >
      <div style={{ ...type(SIZE, MONO), left: LEFT, top: 540 - SIZE / 2 }}>{COMMAND_LINE}</div>
    </AbsoluteFill>
  );
}
