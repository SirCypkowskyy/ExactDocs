// The light of the mole's lamp in the promotional film: one thing goes through all of it, from his
// head to the words, the menu, the answers, and back.
import { AbsoluteFill, interpolateColors, useCurrentFrame } from "remotion";
import { controlAt, DOT, digitsAt, RING } from "./intro-app.tsx";
import { CLOSING, COMMAND_LINE, commandAt, WRITES } from "./intro-end.tsx";
import { lineAt, type Words } from "./intro-line.tsx";
import { LAMP, NEWER } from "./intro-look.ts";
import { MOLE } from "./intro-mole.tsx";
import { mark } from "./intro-open.tsx";
import { cameraAt, onApp, onWindow, type Point, project } from "./intro-space.ts";
import {
  ANSWER,
  AWAY,
  CLOSE,
  COMMAND,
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
import { versionAt } from "./intro-window.tsx";
import { headlamp } from "./logo.tsx";

export const OPENING: Words = {
  first: "One question",
  second: "Two versions",
  at: WORDS_IN,
  next: WORDS_IN + 48,
  until: QUESTION - 26,
};
/** In both windows it goes from the older command to the newer one. */
const CLAUDE_NEXT = AWAY + 218;
const CODEX_NEXT = FLIP + 140;
/** From here to there it is on the glass of the window, under the letters. */
const ON_GLASS = [
  [AWAY + 126, FLIP - 4],
  [FLIP + 98, CLOSE - 4],
] as const;

/** Where the light is, how large, and how green. */
export function lightAt(frame: number) {
  const camera = cameraAt(frame);
  const on = (point: Point, units: number) => {
    const { x, y, size } = project(camera, point);
    return { x, y, size: units * size };
  };
  const digits = digitsAt(frame);
  const quiet = ease(frame, TURN - 24, 30) - ease(frame, ANSWER - 14, 36);
  const row = (agent: "claude" | "codex", next: number) => {
    const [a, b] = [versionAt(agent, 0), versionAt(agent, 1)];
    return onWindow(frame, { ...a, y: mix(a.y, b.y, ease(frame, next, 56)) });
  };
  const opening = lineAt(OPENING, frame);
  const closing = lineAt(CLOSING, frame);
  const ways = [
    { at: 0, length: 1, size: 44, ...headlamp(MOLE) },
    { at: WORDS_IN - 34, length: 44, size: 22, ...opening.start },
    { at: WORDS_IN - 6, length: 58, size: 22, ...opening.stop },
    { at: QUESTION - 30, length: 120, size: 20, ...mark(frame) },
    { at: MENU - 8, length: 68, ...on(RING, 15) },
    { at: MENU + 46, length: 54, ...on(DOT, 22) },
    { at: DROP + 62, length: 60, ...on(controlAt(frame), 23) },
    { at: OUT + 48, length: 84, ...on(onApp(frame, digits), 38 * (1 - 0.35 * quiet)) },
    { at: AWAY + 22, length: 118, ...on(row("claude", CLAUDE_NEXT), 72) },
    { at: FLIP, length: 112, ...on(row("codex", CODEX_NEXT), 72) },
    { at: CLOSE, length: 46, ...on(onWindow(frame, { x: 0, y: 0, z: 0 }), 34) },
    { at: SAYS - 24, length: 40, size: 22, ...closing.start },
    { at: SAYS - 2, length: 58, size: 22, ...closing.stop },
    { at: COMMAND - 38, length: 64, size: 24, ...commandAt(0) },
    { ...WRITES, size: 24, ...commandAt(COMMAND_LINE.length) },
    { at: HOME - 14, length: 70, size: 44, ...headlamp(MOLE) },
  ];
  const now = ways.reduce((from, to) => {
    const go = ease(frame, to.at, to.length);
    return {
      ...to,
      x: mix(from.x, to.x, go),
      y: mix(from.y, to.y, go),
      size: mix(from.size, to.size, go),
    };
  });
  const green = path(
    frame,
    0,
    [ANSWER - 12, 1, 50],
    [AWAY + 26, 0, 110],
    [CLAUDE_NEXT, 1, 56],
    [FLIP, 0, 100],
    [CODEX_NEXT, 1, 56],
    [CLOSE, 0, 90],
  );
  return {
    ...now,
    color: interpolateColors(Math.min(1, Math.max(0, green)), [0, 1], [LAMP, NEWER]),
    /** How much of it is on the glass, and at which of the two commands. */
    glass: Math.max(...ON_GLASS.map(([from, to]) => fade(frame, from, 10) - fade(frame, to, 8))),
    row: frame < FLIP + 50 ? ease(frame, CLAUDE_NEXT, 56) : ease(frame, CODEX_NEXT, 56),
  };
}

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
  const { x, y, size, color, glass } = lightAt(frame);
  /** On the app it is only light: what is under it stays readable. */
  const see = fade(frame, MENU + 58, 10) - fade(frame, AWAY + 44, 14);
  const pool =
    0.5 * fade(frame, WORDS_IN - 30, 30) * (1 - ease(frame, MENU + 40, 60)) +
    0.24 * (ease(frame, OUT + 60, 80) - ease(frame, AWAY, 90)) +
    0.5 * (ease(frame, CLOSE + 30, 60) - ease(frame, HOME - 20, 40));
  const place = {
    position: "absolute",
    left: 0,
    top: 0,
    transform: `translate(${x}px, ${y}px)`,
  } as const;
  const dot = <div style={{ ...disc(120, color), scale: String(size / 120) }} />;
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
      {see > 0 && (
        <div style={{ ...place, mixBlendMode: "multiply", opacity: frame < AWAY ? 1 : see }}>
          {dot}
        </div>
      )}
      <div
        style={{
          ...place,
          opacity:
            (1 - see) * (1 - glass) * (fade(frame, WORDS_IN - 58, 6) - fade(frame, HOME + 42, 16)),
        }}
      >
        {dot}
      </div>
    </AbsoluteFill>
  );
}
