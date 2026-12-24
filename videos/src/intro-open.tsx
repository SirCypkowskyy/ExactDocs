// The first two chapters of the promotional film: the mole's light, and the question in large type.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO, WORDS } from "./assets.ts";
import { fade, glide, MENU, mix, QUESTION, settle, WORDS_IN } from "./intro-time.ts";
import { headlamp, Lockup, type Place } from "./logo.tsx";
import { introPose, ON } from "./mole.ts";

export const INK = "#17171a";
export const LAMP = "#f5c542";
/** The bright ground: the app's own, with a little more light in the middle. */
export const BRIGHT = "radial-gradient(ellipse at 50% 42%, #fbfaf8, #f3f2ef 55%, #e6e4df)";

const MOLE: Place = { x: 410, y: 389, width: 1100 };
export const HEADLAMP = headlamp(MOLE);
/** His light starts to open. */
const OPEN = WORDS_IN - 52;

export function Mole() {
  const frame = useCurrentFrame();
  const wide = 2500 * glide(frame, OPEN, 58);
  return (
    <>
      <AbsoluteFill
        style={{ background: "#0e0e10", scale: String(1 + 0.02 * fade(frame, 0, WORDS_IN)) }}
      >
        <Lockup
          place={MOLE}
          pose={introPose(frame)}
          lit={{
            on: fade(frame, ON - 1, 1),
            mole: glide(frame, ON + 4, 44),
            word: glide(frame, ON + 20, 50),
          }}
        />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          background: BRIGHT,
          maskImage: `radial-gradient(circle at ${HEADLAMP.x}px ${HEADLAMP.y}px, #000 ${wide * 0.8}px, transparent ${wide}px)`,
        }}
      />
    </>
  );
}

let context: CanvasRenderingContext2D | null = null;
/** How wide `text` is in the type of the film. */
function width(text: string, size: number): number {
  context ??= document.createElement("canvas").getContext("2d");
  if (!context) return 0;
  context.font = `600 ${size}px ${WORDS}`;
  context.letterSpacing = `${-0.03 * size}px`;
  return context.measureText(text).width;
}

const type = (size: number) =>
  ({
    position: "absolute",
    whiteSpace: "pre",
    font: `600 ${size}px/1 ${WORDS}`,
    letterSpacing: "-0.03em",
    color: INK,
  }) as const;

const BIG = 124;
const FIRST = "One question";
const SECOND = "Two versions";
/** The light is the full stop, so the words leave room for it. */
const STOP = 0.27 * BIG;
const BASE = 588;
const SECOND_AT = WORDS_IN + 46;

/** Where the line starts, and where its light is. */
export function sentence(frame: number) {
  const first = width(FIRST, BIG) + STOP;
  const all = first + 0.2 * BIG + width(SECOND, BIG) + STOP;
  const go = glide(frame, SECOND_AT, 50);
  const drift = 1 + 0.015 * fade(frame, WORDS_IN, 170);
  const left = 960 - mix(first, all, go) / 2;
  return {
    left,
    second: left + first + 0.2 * BIG,
    drift,
    start: { x: left - 0.3 * BIG, y: BASE - 0.085 * BIG },
    stop: {
      x: 960 + (left + mix(first, all, go) - 0.13 * BIG - 960) * drift,
      y: 540 + (BASE - 0.085 * BIG - 540) * drift,
    },
    firstStop: left + first - 0.13 * BIG,
  };
}

/** The light writes the line: what it has passed is there. `light` is where it is, and `speed` how
 * far it went in a frame: the letters behind it are softer when it is fast. */
export function Sentence({ light, speed }: { light: number; speed: number }) {
  const frame = useCurrentFrame();
  const { left, second, firstStop, drift } = sentence(frame);
  const top = BASE - 0.86 * BIG;
  const passed = 960 + (light - 960) / drift;
  return (
    <AbsoluteFill
      style={{
        opacity: 1 - fade(frame, QUESTION - 26, 16),
        scale: String(drift),
        maskImage: `linear-gradient(90deg, #000 ${passed - Math.min(90, 5 * speed) - 1}px, transparent ${passed}px)`,
      }}
    >
      <div style={{ ...type(BIG), left, top }}>{FIRST}</div>
      <div
        style={{
          position: "absolute",
          left: firstStop - 0.075 * BIG,
          top: BASE - 0.16 * BIG,
          width: 0.15 * BIG,
          height: 0.15 * BIG,
          borderRadius: BIG,
          background: INK,
        }}
      />
      <div style={{ ...type(BIG), left: second, top }}>{SECOND}</div>
    </AbsoluteFill>
  );
}

const SIZE = 104;
/** The question of the recorded session, word for word. */
const LINES = [
  "How do I start the Acme Payments",
  "sandbox with Docker",
  "in v1.3.0, and in v1.4.0?",
];
const ROW = 1.24 * SIZE;
const TOP = 540 - 1.5 * ROW;
/** The versions are as wide as in the app, where a letter is 0.6 of its size. */
const CODE = 0.94 * SIZE;
const version = 6 * 0.6 * CODE;

/** Where the last line has its pieces. */
function last() {
  const [a, b, c] = [width("in ", SIZE), width(", and in ", SIZE), width("?", SIZE)];
  const left = 960 - (a + version + b + version + c) / 2;
  return {
    a: left,
    older: left + a,
    b: left + a + version,
    newer: left + a + version + b,
    c: left + a + 2 * version + b,
  };
}

/** The question comes closer while it is read, and goes back as its numbers leave. */
const near = (frame: number) =>
  1 + 0.02 * fade(frame, QUESTION, MENU - QUESTION) * (1 - glide(frame, MENU - 8, 48));

/** The middle of the question mark's dot: the light waits there. */
export function mark(frame: number) {
  const at = { x: last().c + 0.275 * SIZE, y: TOP + 2 * ROW + 0.778 * SIZE };
  return { x: 960 + (at.x - 960) * near(frame), y: 540 + (at.y - 540) * near(frame) };
}

/** The question. Its two versions fly to `rows`, their places in the menu, and are 13 pixels of the
 * app high there, `size` times as large on the screen. */
export function Question({
  rows,
  size,
}: {
  rows: Record<"older" | "newer", { x: number; y: number }>;
  size: number;
}) {
  const frame = useCurrentFrame();
  const out = 1 - fade(frame, MENU - 20, 16);
  const at = last();
  const words = { ...type(SIZE), top: TOP + 2 * ROW, opacity: out } as const;
  const fly = (name: "older" | "newer") => {
    const go = glide(frame, MENU - 8, 48);
    const small = mix(1, (13 * size) / CODE, go);
    return (
      <div
        style={{
          ...type(CODE),
          fontFamily: MONO,
          letterSpacing: 0,
          left: 0,
          top: 0,
          height: SIZE,
          lineHeight: `${SIZE}px`,
          transformOrigin: "0 50%",
          transform: `translate(${mix(at[name], rows[name].x, go)}px, ${mix(TOP + 2 * ROW + 0.03 * SIZE, rows[name].y - SIZE / 2, go)}px) scale(${small})`,
          opacity: 1 - fade(frame, MENU + 60, 6),
        }}
      >
        {name === "older" ? "v1.3.0" : "v1.4.0"}
      </div>
    );
  };
  const line = (i: number) => settle(frame, QUESTION - 6 + 12 * i, 46);
  return (
    <AbsoluteFill style={{ scale: String(near(frame)) }}>
      {LINES.slice(0, 2).map((text, i) => (
        <div
          key={text}
          style={{
            ...type(SIZE),
            left: 960 - width(text, SIZE) / 2,
            top: TOP + i * ROW,
            opacity: line(i) * out,
            translate: `0 ${34 * (1 - line(i))}px`,
          }}
        >
          {text}
        </div>
      ))}
      <AbsoluteFill style={{ opacity: line(2), translate: `0 ${34 * (1 - line(2))}px` }}>
        <div style={{ ...words, left: at.a }}>in</div>
        <div style={{ ...words, left: at.b }}>, and in</div>
        {/* Without its dot: that is the light. */}
        <div style={{ ...words, left: at.c, clipPath: "inset(0 -10% 34.5% -10%)" }}>?</div>
        {fly("older")}
        {fly("newer")}
      </AbsoluteFill>
    </AbsoluteFill>
  );
}
