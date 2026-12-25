// The light of the mole's lamp in the promotional film: one thing goes through all of it, from his
// head to the words, the menu, the answers, and back.
import { AbsoluteFill, interpolateColors, useCurrentFrame } from "remotion";
import { controlAt, DOT, digitsAt, RING } from "./intro-app.tsx";
import { CLOSING, commandAt, TAKES } from "./intro-end.tsx";
import { ERASE, lineAt, type Words } from "./intro-line.tsx";
import { LAMP, NEWER } from "./intro-look.ts";
import { askedAt, mark } from "./intro-open.tsx";
import { LIGHT, versionAt } from "./intro-rows.tsx";
import { cameraAt, onWindow, type Point, project, WINDOW, windowTurn } from "./intro-space.ts";
import {
  ANSWER,
  CLAUDE_NEXT,
  CLOSE,
  CODEX_NEXT,
  DARK,
  DROP,
  ease,
  FLIP,
  fade,
  HOME,
  MENU,
  mix,
  OUT,
  path,
  QUESTION,
  SAYS,
  TURN,
  WORDS_IN,
} from "./intro-time.ts";
import { ASKED } from "./intro-typed.ts";
import { MOLE, PEN, penAt } from "./intro-word.tsx";
import { headlamp } from "./logo.tsx";

export const OPENING: Words = {
  first: "One question",
  second: "Two versions",
  at: WORDS_IN,
  next: WORDS_IN + 48,
  until: QUESTION,
};
/** From here to there it is on the glass of the window, under the letters. */
const ON_GLASS = [
  [DARK - 1, FLIP + 12],
  [FLIP + 64, CLOSE - 2],
] as const;

interface Way {
  at: number;
  length: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Where the light is, how large, and how green. */
export function lightAt(frame: number) {
  const camera = cameraAt(frame);
  const round = (size: number) => ({ width: size, height: size });
  const on = (point: Point, units: number) => {
    const { x, y, size } = project(camera, point);
    return { x, y, ...round(units * size) };
  };
  const quiet = ease(frame, TURN - 24, 30) - ease(frame, ANSWER - 14, 36);
  const [older, newer] = [0, 1] as const;
  const row = (agent: "claude" | "codex", from: 0 | 1, next: number) => {
    const [a, b] = [versionAt(agent, from), versionAt(agent, from ? older : newer)];
    const place = onWindow(frame, { ...a, y: mix(a.y, b.y, ease(frame, next, 60)) });
    return on(place, LIGHT * WINDOW.scale);
  };
  const [opening, closing] = [lineAt(OPENING, frame), lineAt(CLOSING, frame)];
  const cursor = { width: 11, height: 116 };
  const ways: Way[] = [
    { at: 0, length: 1, ...headlamp(MOLE), ...round(44) },
    { at: WORDS_IN - 34, length: 44, ...opening.start, ...round(22) },
    { at: WORDS_IN - 6, length: 58, ...opening.stop, ...round(22) },
    { at: OPENING.until, length: ERASE, ...opening.start, ...cursor },
    { at: OPENING.until + 16, length: 26, ...askedAt(frame) },
    { at: ASKED + 2, length: 32, ...mark(frame), ...round(20) },
    { at: MENU - 8, length: 68, ...on(RING, 15) },
    { at: MENU + 46, length: 54, ...on(DOT, 22) },
    { at: DROP + 62, length: 60, ...on(controlAt(frame), 23) },
    {
      at: OUT + 40,
      length: 84,
      ...on(digitsAt(frame), LIGHT * WINDOW.scale * (1 - 0.35 * quiet)),
    },
    { at: DARK - 2, length: 1, ...row("claude", newer, CLAUDE_NEXT) },
    { at: FLIP + 16, length: 44, ...row("codex", older, CODEX_NEXT) },
    { at: CLOSE - 6, length: 50, ...onCursor(row("codex", older, CODEX_NEXT)), ...cursor },
    { at: SAYS - 18, length: 38, ...closing.start, ...round(22) },
    { at: SAYS - 2, length: 58, ...closing.stop, ...round(22) },
    { at: CLOSING.until, length: ERASE, ...closing.start, ...cursor },
    { at: CLOSING.until + 14, length: 26, ...commandAt(frame) },
    { at: TAKES.at, length: TAKES.length, x: TAKES.to, y: 540, ...round(24) },
    { at: PEN.at - 14, length: 30, ...penAt(ease(frame, PEN.at, PEN.length)), ...round(20) },
    { at: PEN.at + PEN.length - 26, length: 46, ...headlamp(MOLE), ...round(44) },
  ];
  const now = ways.reduce((from, to) => {
    const go = ease(frame, to.at, to.length);
    const part = (name: "x" | "y" | "width" | "height") => mix(from[name], to[name], go);
    return { ...to, x: part("x"), y: part("y"), width: part("width"), height: part("height") };
  });
  const green = path(
    frame,
    0,
    [ANSWER - 12, 1, 50],
    [CLAUDE_NEXT, 0, 60],
    [CODEX_NEXT, 1, 60],
    [CLOSE, 0, 80],
  );
  return {
    ...now,
    /** It lies on the glass, so it gets narrow when the window is seen from its side. */
    turned:
      frame > DARK ? Math.max(0.1, Math.abs(Math.cos((windowTurn(frame) * Math.PI) / 180))) : 1,
    color: interpolateColors(Math.min(1, Math.max(0, green)), [0, 1], [LAMP, NEWER]),
    /** How much of it is on the glass, and at which of the two commands. */
    glass: Math.max(
      ...ON_GLASS.map(([from, to]) => fade(frame, from, from < FLIP ? 1 : 10) - fade(frame, to, 8)),
    ),
    row: frame < FLIP + 50 ? 1 - ease(frame, CLAUDE_NEXT, 60) : ease(frame, CODEX_NEXT, 60),
  };
}
const onCursor = ({ x, y }: { x: number; y: number }) => ({ x, y });

const disc = (width: number, background: string) =>
  ({
    position: "absolute",
    left: -width / 2,
    top: -width / 2,
    width,
    height: width,
    borderRadius: width,
    background,
  }) as const;

/** The light, and what of it falls on the ground around it. */
export function Light() {
  const frame = useCurrentFrame();
  const { x, y, width, height, turned, color, glass } = lightAt(frame);
  /** On the app it is only light: what is under it stays readable. */
  const see = frame < DARK ? fade(frame, MENU + 58, 10) : 0;
  const pool =
    0.5 * fade(frame, WORDS_IN - 30, 30) * (1 - ease(frame, MENU + 40, 60)) +
    0.24 * (ease(frame, OUT + 60, 80) - ease(frame, DARK, 60)) +
    0.5 * (ease(frame, CLOSE + 30, 60) - ease(frame, HOME + 74, 40));
  const place = {
    position: "absolute",
    left: 0,
    top: 0,
    transform: `translate(${x}px, ${y}px)`,
  } as const;
  const dot = (
    <svg
      aria-hidden="true"
      viewBox="-100 -100 200 200"
      style={{ position: "absolute", left: -100, top: -100, width: 200, height: 200 }}
    >
      <rect
        x={(-width / 2) * turned}
        y={-height / 2}
        width={width * turned}
        height={height}
        rx={(width / 2) * turned}
        ry={width / 2}
        fill={color}
      />
    </svg>
  );
  return (
    <AbsoluteFill>
      <div style={{ ...place, mixBlendMode: "multiply", opacity: pool }}>
        <div
          style={disc(
            760,
            `radial-gradient(closest-side, color-mix(in srgb, ${color} 60%, transparent), color-mix(in srgb, ${color} 18%, transparent) 45%, transparent)`,
          )}
        />
      </div>
      {see > 0 && <div style={{ ...place, mixBlendMode: "multiply", opacity: 1 }}>{dot}</div>}
      <div
        style={{
          ...place,
          opacity:
            (1 - see) * (1 - glass) * (fade(frame, WORDS_IN - 58, 6) - fade(frame, HOME + 142, 16)),
        }}
      >
        {dot}
      </div>
    </AbsoluteFill>
  );
}
