// The question of the promotional film in large type, and how its two versions become the menu of the app.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { DOT, RING } from "./intro-app.tsx";
import { DRAWN, LAMP, NEWER, type, wide } from "./intro-look.ts";
import { cameraAt, project } from "./intro-space.ts";
import { ease, fade, MENU, mix, QUESTION } from "./intro-time.ts";
import type { Box } from "./recording.ts";

const SIZE = 104;
/** The question of the recorded sessions, word for word. */
const LINES = [
  "How do I start the Acme Payments",
  "sandbox with Docker",
  "in v1.3.0, and in v1.4.0?",
];
const ROW = 1.24 * SIZE;
const TOP = 540 - 1.5 * ROW;
/** The versions are as wide as in the app, where a letter is 0.6 of its size. */
const CODE = 0.94 * SIZE;
const VERSION = 6 * 0.6 * CODE;
/** It comes phrase by phrase, as fast as it is read. */
const PHRASE = 40;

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
  1 + 0.025 * ease(frame, QUESTION - 10, 300) * (1 - ease(frame, MENU - 10, 60));

/** The middle of the question mark's dot: the light waits there. */
export function mark(frame: number) {
  const at = { x: last().c + 0.275 * SIZE, y: TOP + 2 * ROW + 0.778 * SIZE };
  return { x: 960 + (at.x - 960) * near(frame), y: 540 + (at.y - 540) * near(frame) };
}

/** The two versions fly to `rows`, their places in the menu, where they are 13 units high. */
export function Question({ rows }: { rows: Record<"older" | "newer", Box> }) {
  const frame = useCurrentFrame();
  const camera = cameraAt(frame);
  const out = 1 - fade(frame, MENU - 20, 18);
  const at = last();
  const words = { ...type(SIZE), top: TOP + 2 * ROW, opacity: out } as const;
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
        <div
          style={{
            position: "absolute",
            inset: "4px -24px",
            borderRadius: 36,
            background: name === "older" ? LAMP : NEWER,
            opacity: 0.42 * (1 - ease(frame, MENU - 10, 60)),
            transformOrigin: "0 50%",
            scale: `${ease(frame, QUESTION + 2 * PHRASE + (name === "older" ? 16 : 34), 50)} 1`,
          }}
        />
        <span style={{ position: "relative" }}>{name === "older" ? "v1.3.0" : "v1.4.0"}</span>
      </div>
    );
  };
  const line = (i: number) => ease(frame, QUESTION - 8 + PHRASE * i, 50);
  return (
    <AbsoluteFill style={{ scale: String(near(frame)) }}>
      {LINES.slice(0, 2).map((text, i) => (
        <div
          key={text}
          style={{
            ...type(SIZE),
            left: 960 - wide(text, SIZE) / 2,
            top: TOP + i * ROW,
            opacity: line(i) * out,
            translate: `0 ${30 * (1 - line(i))}px`,
          }}
        >
          {text}
        </div>
      ))}
      <AbsoluteFill style={{ opacity: line(2), translate: `0 ${30 * (1 - line(2))}px` }}>
        {fly("older")}
        {fly("newer")}
        <div style={{ ...words, left: at.a }}>in</div>
        <div style={{ ...words, left: at.b }}>, and in</div>
        {/* Without its dot: that is the light. */}
        <div style={{ ...words, left: at.c, clipPath: "inset(-20% -20% 34.5% -20%)" }}>?</div>
      </AbsoluteFill>
    </AbsoluteFill>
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
      viewBox="0 0 1920 1080"
      style={{ position: "absolute", inset: 0, opacity: 1 - fade(frame, MENU + 104, 20) }}
    >
      <title>The menu</title>
      <path
        d={`M ${ring.x} ${ring.y} V ${mix(ring.y, dot.y, go)}`}
        stroke={LAMP}
        strokeWidth={2 * size}
        opacity={go > 0.002 ? 1 : 0}
      />
      <g
        transform={`translate(${x} ${y})`}
        fill="none"
        stroke={LAMP}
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
