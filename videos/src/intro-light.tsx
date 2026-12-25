// The light of the mole's lamp in the promotional film: one thing goes through all of it, from his
// head to the words, the versions, the command and the terminal, and back.
import { AbsoluteFill, interpolateColors, useCurrentFrame } from "remotion";
import { cursorAt } from "./intro-agents.tsx";
import { controlAt, DOT, digitsAt } from "./intro-app.tsx";
import { viewOf } from "./intro-camera.ts";
import { TALL } from "./intro-cells.ts";
import { commandAt, TAKES } from "./intro-end.tsx";
import { INK, LAMP, NEWER } from "./intro-look.ts";
import { openingAt, pointAt } from "./intro-number.tsx";
import { askedAt, markAt } from "./intro-question.tsx";
import { cameraAt, type Point, project } from "./intro-space.ts";
import {
  ANSWER,
  CLOSE,
  COMMAND,
  CONFIG,
  DARK,
  DROP,
  ease,
  fade,
  HISTORY,
  HOME,
  MENU,
  mix,
  NUMBER,
  OUT,
  QUESTION,
  SPLIT,
  WORDS_IN,
} from "./intro-time.ts";
import { ASKED } from "./intro-typed.ts";
import { MOLE, PEN, penAt } from "./intro-word.tsx";
import { headlamp } from "./logo.tsx";

interface Way {
  at: number;
  length: number;
  x: number;
  y: number;
  width: number;
  height: number;
  /** How far below the straight way it goes, in the middle of it. */
  bow?: number;
}
/** Where the light is, and how large. */
export function lightAt(frame: number) {
  const camera = cameraAt(frame);
  const round = (size: number) => ({ width: size, height: size });
  const on = (point: Point, units: number) => {
    const { x, y, size } = project(camera, point);
    return { x, y, ...round(units * size) };
  };
  const { x, y, cell } = viewOf("claude", frame);
  /** The first cell the shell is waiting in. */
  const prompt = { x: x + 2.5 * cell, y: y + 0.5 * cell * TALL, width: cell, height: cell * TALL };
  const cursor = cursorAt(frame);
  const seam = { x: 960, y: 540 };
  const ways: Way[] = [
    { at: 0, length: 1, ...headlamp(MOLE), ...round(44) },
    { at: WORDS_IN - 22, length: 30, ...openingAt(frame) },
    { at: NUMBER - 4, length: 28, ...pointAt() },
    { at: QUESTION - 10, length: 26, ...askedAt(frame) },
    { at: ASKED + 2, length: 24, ...markAt(), ...round(20) },
    // Below the number that comes the other way.
    { at: HISTORY + 2, length: 44, x: 420, y: 742, ...round(44), bow: 200 },
    { at: MENU, length: 40, ...on(DOT, 11) },
    { at: DROP + 30, length: 44, ...on(controlAt(frame), 13) },
    { at: OUT + 34, length: 54, ...on(digitsAt(frame), 34) },
    { at: CONFIG - 4, length: 50, ...on({ ...digitsAt(frame), x: 712 }, 4) },
    { at: DARK - 4, length: 34, ...prompt },
    {
      at: CLOSE - 1,
      length: 1,
      ...{ ...cursor, x: cursor.x + cursor.width / 2, y: cursor.y + cursor.height / 2 },
    },
    { at: CLOSE + 26, length: 34, ...seam, ...round(10) },
    { at: COMMAND - 30, length: 1, ...seam, ...round(10) },
    { at: COMMAND - 20, length: 30, ...commandAt(frame) },
    { at: TAKES.at, length: TAKES.length, x: TAKES.to, y: 540, ...round(24) },
    { at: PEN.at - 14, length: 30, ...penAt(ease(frame, PEN.at, PEN.length)), ...round(20) },
    { at: PEN.at + PEN.length - 26, length: 46, ...headlamp(MOLE), ...round(44) },
  ];
  return ways.reduce((from, to) => {
    const go = ease(frame, to.at, to.length);
    const part = (name: "x" | "y" | "width" | "height") => mix(from[name], to[name], go);
    const y = part("y") + (to.bow ?? 0) * Math.sin(Math.PI * go);
    return { ...to, x: part("x"), y, width: part("width"), height: part("height") };
  });
}

/** When it is seen as itself, from and to. In between it is a letter, or the terminal's own cursor. */
const SEEN = [
  [WORDS_IN - 5, SPLIT], // the gold ground has reached its place by then
  [QUESTION + 20, HISTORY + 30],
  [MENU + 20, CONFIG + 24],
  [COMMAND - 26, HOME + 158],
] as const;

export function Light() {
  const frame = useCurrentFrame();
  const { x, y, width, height } = lightAt(frame);
  if (!SEEN.some(([from, to]) => frame >= from && frame < to)) return null;
  /** On the colours of the versions it is ink: a full stop, and a point. */
  const ink = frame < SPLIT;
  const color = ink
    ? INK
    : frame > DARK && frame < CLOSE
      ? interpolateColors(ease(frame, DARK + 4, 24), [0, 1], [LAMP, "#f3f1ec"])
      : interpolateColors(frame < DARK ? ease(frame, ANSWER, 36) : 0, [0, 1], [LAMP, NEWER]);
  /** On the page it lies under the letters. */
  const under = frame >= MENU && frame < DARK;
  const pool = 0.45 * (ease(frame, COMMAND - 10, 60) - ease(frame, HOME + 74, 40));
  const gone = fade(frame, HOME + 142, 16) + fade(frame, CONFIG + 8, 14) * Number(frame < DARK);
  const place = {
    position: "absolute",
    left: 0,
    top: 0,
    transform: `translate(${x}px, ${y}px)`,
  } as const;
  const square = ink ? 0 : 0.5;
  const terminal = frame >= DARK && frame < CLOSE;
  return (
    <AbsoluteFill style={{ mixBlendMode: under ? "multiply" : undefined }}>
      {pool > 0.01 && (
        <div style={{ ...place, mixBlendMode: "multiply", opacity: pool }}>
          <div
            style={{
              position: "absolute",
              left: -380,
              top: -380,
              width: 760,
              height: 760,
              borderRadius: 760,
              background: `radial-gradient(closest-side, color-mix(in srgb, ${LAMP} 60%, transparent), color-mix(in srgb, ${LAMP} 18%, transparent) 45%, transparent)`,
            }}
          />
        </div>
      )}
      <div style={{ ...place, opacity: 1 - Math.min(1, gone) }}>
        <svg
          aria-hidden="true"
          viewBox="-120 -120 240 240"
          style={{ position: "absolute", left: -120, top: -120, width: 240, height: 240 }}
        >
          <rect
            x={-width / 2}
            y={-height / 2}
            width={width}
            height={height}
            rx={
              terminal ? mix(width / 2, 0, ease(frame, DARK, 24)) : square * Math.min(width, height)
            }
            fill={color}
          />
        </svg>
      </div>
    </AbsoluteFill>
  );
}
