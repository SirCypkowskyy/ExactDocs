// The question of the promotional film in large type, and how its two versions become the menu of the app.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { alone, DOT, RING } from "./intro-app.tsx";
import { DRAWN, DRAWS, HOVER, NEWER, type, wide } from "./intro-look.ts";
import { cameraAt, project } from "./intro-space.ts";
import { ease, fade, MENU, mix, PICK, QUESTION } from "./intro-time.ts";
import {
  ASKED,
  QUESTION_LINES,
  QUESTION_PRESSES,
  type TypedLine,
  typed,
  typedMask,
} from "./intro-typed.ts";
import type { Box } from "./recording.ts";

const SIZE = 104;
const ROW = 1.24 * SIZE;
const TOP = 540 - 1.5 * ROW;
/** The versions are as wide as in the app, where a letter is 0.6 of its size. */
const CODE = 0.94 * SIZE;
const VERSION = 6 * 0.6 * CODE;
/** Where the last line has its pieces. */
function last() {
  const [a, b, c] = [wide("in ", SIZE), wide(", and in ", SIZE), wide("?", SIZE)];
  const left = 960 - (a + VERSION + b + VERSION + c) / 2;
  return {
    a: left,
    older: left + a,
    b: left + a + VERSION,
    newer: left + a + VERSION + b,
    c: left + a + 2 * VERSION + b,
  };
}

/** The question comes closer while it is read, and stands still for its numbers to leave. */
const near = (frame: number) =>
  1 + 0.025 * ease(frame, QUESTION, 300) * (1 - ease(frame, MENU - 10, 60));

/** Where the cursor is after each letter of the lines. */
function typedLines(): TypedLine[] {
  const at = last();
  const middle = (i: number) => TOP + (i + 0.52) * ROW - 0.12 * SIZE;
  const words = (text: string, left: number) =>
    Array.from({ length: text.length + 1 }, (_, i) => left + wide(text.slice(0, i), SIZE));
  const version = (left: number) => Array.from({ length: 6 }, (_, i) => left + (i * VERSION) / 6);
  return QUESTION_LINES.map((text, i) => ({
    y: middle(i),
    stops:
      i < 2
        ? words(text, 960 - wide(text, SIZE) / 2)
        : [
            ...words("in", at.a),
            ...version(at.older),
            ...words(", and in", at.b),
            ...version(at.newer),
            ...words("?", at.c),
          ],
  }));
}
const written = (frame: number) => typed(typedLines(), QUESTION_PRESSES, frame);

const closer = (frame: number, x: number, y: number) => ({
  x: 960 + (x - 960) * near(frame),
  y: 540 + (y - 540) * near(frame),
});
/** The cursor of the question. */
export function askedAt(frame: number) {
  const { x, y, tall } = written(frame);
  return {
    ...closer(frame, x + 9, y),
    width: mix(20, 11, tall),
    height: mix(20, 1.06 * SIZE, tall),
  };
}
/** The middle of the question mark's dot: the light waits there. */
export const mark = (frame: number) =>
  closer(frame, last().c + 0.275 * SIZE, TOP + 2 * ROW + 0.778 * SIZE);

/** A version of the question is on a piece of its colour, which becomes the row of the menu. */
const CHIPS = {
  older: { at: ASKED - 35, row: { x: 17.2, y: 151, width: 341.6, height: 36 } },
  newer: { at: ASKED - 7, row: { x: 17.2, y: 115, width: 341.6, height: 36 } },
} as const;

/** The two versions fly to `rows`, their places in the menu, where they are 13 units high. */
export function Question({ rows }: { rows: Record<"older" | "newer", Box> }) {
  const frame = useCurrentFrame();
  const camera = cameraAt(frame);
  const at = last();
  const words = { ...type(SIZE), top: TOP + 2 * ROW } as const;
  const fly = (name: "older" | "newer") => {
    // The upper one leaves a little earlier, so they don't move as one.
    const go = ease(frame, MENU - (name === "newer" ? 14 : 4), 76);
    const to = project(camera, { ...rows[name], z: DOT.z });
    const small = mix(1, (13 * to.size) / CODE, go);
    const middle = to.y + (rows[name].height / 2) * to.size;
    return (
      <div
        style={{
          ...type(CODE, MONO),
          left: 0,
          top: 0,
          height: DRAWN * SIZE,
          lineHeight: `${DRAWN * SIZE}px`,
          translate: `${mix(at[name], to.x, go)}px ${mix(TOP + 2 * ROW + 0.53 * SIZE, middle, go) - (small * SIZE) / 2}px`,
          scale: String(small / DRAWN),
          opacity: 1 - fade(frame, MENU + 112, 6),
        }}
      >
        {name === "older" ? "v1.3.0" : "v1.4.0"}
      </div>
    );
  };
  const lines = typedLines();
  const { reached } = written(frame);
  /** The light goes from the question mark to the menu, and takes the words between the numbers. */
  const wiped = mix(1900, -240, ease(frame, MENU - 20, 54));
  const taken = `linear-gradient(90deg, #000 ${wiped}px, transparent ${wiped + 200}px)`;
  const line = (i: number) => (frame > ASKED ? taken : typedMask(reached[i], lines[i].stops[0]));
  return (
    <AbsoluteFill style={{ scale: String(near(frame)) }}>
      {QUESTION_LINES.slice(0, 2).map((text, i) => (
        <AbsoluteFill key={text} style={{ maskImage: line(i) }}>
          <div
            style={{
              ...type(SIZE),
              left: 960 - wide(text, SIZE) / 2,
              top: TOP + i * ROW,
            }}
          >
            {text}
          </div>
        </AbsoluteFill>
      ))}
      <AbsoluteFill style={{ maskImage: frame > ASKED ? undefined : line(2) }}>
        {fly("older")}
        {fly("newer")}
      </AbsoluteFill>
      <AbsoluteFill style={{ maskImage: line(2) }}>
        <div style={{ ...words, left: at.a }}>in</div>
        <div style={{ ...words, left: at.b }}>, and in</div>
        {/* Without its dot: that is the light. */}
        <div style={{ ...words, left: at.c, clipPath: "inset(-20% -20% 34.5% -20%)" }}>?</div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

/** The colours of the two versions: behind their numbers in the question, and then the two rows of the
 * menu. The app marks the row under the pointer with the first one. */
export function Chips() {
  const frame = useCurrentFrame();
  const camera = cameraAt(frame);
  const at = last();
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1920 1080"
      style={{
        position: "absolute",
        inset: 0,
        mixBlendMode: "multiply",
        scale: String(near(frame)),
      }}
    >
      {(["older", "newer"] as const).map((name) => {
        const { at: typedAt, row } = CHIPS[name];
        const go = ease(frame, MENU - (name === "newer" ? 14 : 4), 80);
        const to = project(camera, { x: row.x, y: row.y, z: DOT.z });
        const wipe = ease(frame, typedAt, 40);
        return (
          <rect
            key={name}
            x={mix(at[name] - 12, to.x, go)}
            y={mix(TOP + 2 * ROW + 2, to.y, go)}
            width={mix((VERSION + 24) * wipe, row.width * to.size, go)}
            height={mix(SIZE - 4, row.height * to.size, go)}
            rx={mix(18, 6 * to.size, go)}
            fill={name === "older" ? HOVER : NEWER}
            // The menu has marked the row itself when it is there.
            opacity={
              name === "older"
                ? 1 - alone(frame)
                : mix(0.42, 0.34, go) * (1 - ease(frame, PICK, 40))
            }
          />
        );
      })}
    </svg>
  );
}

/** What the light draws on its way: the line from the older version to the newer one, as the app has
 * it. The edge of the menu grows from there to both sides, and the menu is in it when they meet. */
export function Drawn({ menu }: { menu: Box }) {
  const frame = useCurrentFrame();
  const camera = cameraAt(frame);
  const on = (x: number, y: number) => project(camera, { x, y, z: DOT.z });
  const [ring, dot] = [on(RING.x, RING.y + 5.5), on(DOT.x, DOT.y)];
  const go = ease(frame, MENU + 46, 54);
  const { x, y, size } = on(menu.x, menu.y);
  const [width, height, r] = [menu.width * size, menu.height * size, 8 * size];
  const start = dot.y - y;
  const half = (up: 1 | -1) => {
    const corner = up === 1 ? 0 : height;
    const inward = r * up;
    return `M 0 ${start} V ${corner + inward} Q 0 ${corner} ${r} ${corner} H ${width - r} Q ${width} ${corner} ${width} ${corner + inward} V ${start}`;
  };
  const round = ease(frame, MENU + 50, 74);
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1920 1080"
      style={{ position: "absolute", inset: 0, opacity: 1 - fade(frame, MENU + 104, 20) }}
    >
      <title>The menu</title>
      <path
        d={`M ${ring.x} ${ring.y} V ${mix(ring.y, dot.y, go)}`}
        stroke={DRAWS}
        strokeWidth={2 * size}
        opacity={go > 0.002 ? 1 : 0}
      />
      <g
        transform={`translate(${x} ${y})`}
        fill="none"
        stroke={DRAWS}
        strokeWidth={4}
        strokeLinecap="round"
      >
        {([1, -1] as const).map((up) => (
          <path
            key={up}
            d={half(up)}
            pathLength={1}
            strokeDasharray="1 1"
            strokeDashoffset={1 - round}
            opacity={round > 0.002 ? 1 : 0}
          />
        ))}
      </g>
    </svg>
  );
}
