// The still art of the channel: a thumbnail per video, the banner and the avatar, in the look of the intro.
import type { ReactNode } from "react";
import { AbsoluteFill } from "remotion";
import { WORDS } from "./assets.ts";
import { STATIONS } from "./line.tsx";
import { ALL, falloff, headlamp, Lockup } from "./logo.tsx";
import { LOCKUP } from "./lockup.ts";

/** The titles as a thumbnail has room for them: readable at a quarter of its size. */
const TITLES = ["Setup", "Adding a\nlibrary and\nits versions", "Reading\nand\nsearching", "Connecting\nan agent", "Running it\nfor a team"];

const Dark = ({ children }: { children: ReactNode }) => (
  <AbsoluteFill style={{ background: "#0e0e10", overflow: "hidden" }}>{children}</AbsoluteFill>
);

/** The light of the headlamp at `x`, `y`. */
const Glow = ({ x, y, size, strength }: { x: number; y: number; size: number; strength: number }) => (
  <div
    style={{ position: "absolute", left: x - size / 2, top: y - size / 2, width: size, height: size, background: falloff(strength) }}
  />
);

const Word = ({ x, y, width }: { x: number; y: number; width: number }) => (
  <svg viewBox="212 90 568 120" style={{ position: "absolute", left: x, top: y, width }}>
    <title>ExactDocs</title>
    <g dangerouslySetInnerHTML={{ __html: LOCKUP.WORD }} />
  </svg>
);

/** The mole of the lockup without the word; the word only makes `width` so large. */
const mole = (x: number, y: number, width: number) => {
  const place = { x, y, width };
  return { lamp: headlamp(place), drawn: <Lockup place={place} lit={{ ...ALL, word: 0 }} /> };
};

export function Thumbnail({ station }: { station: number }) {
  const { lamp, drawn } = mole(800, 38, 2000);
  const lines = TITLES[station].split("\n");
  const size = lines.length === 1 ? 220 : lines.length === 2 ? 128 : 124;
  return (
    <Dark>
      <Glow {...lamp} size={1500} strength={0.2} />
      {drawn}
      <Word x={68} y={52} width={341} />
      <div
        style={{
          position: "absolute",
          left: 68,
          top: 170,
          height: 400,
          display: "flex",
          alignItems: "center",
          whiteSpace: "pre",
          font: `650 ${size}px/1.02 ${WORDS}`,
          letterSpacing: "-0.03em",
          color: "#f3f1ec",
        }}
      >
        {TITLES[station]}
      </div>
      <svg viewBox="0 0 1280 720" style={{ position: "absolute", inset: 0 }}>
        <title>The five videos</title>
        <path d="M 92 636 H 652" stroke="#4a4a52" strokeWidth={8} />
        {STATIONS.map(({ x }, i) => (
          <circle
            key={x}
            cx={92 + 140 * i}
            cy={636}
            r={i === station ? 24 : 16}
            fill={i === station ? "#f5c542" : "#0e0e10"}
            stroke={i === station ? "#f5c542" : "#a6a6ae"}
            strokeWidth={8}
          />
        ))}
      </svg>
    </Dark>
  );
}

/** YouTube shows only the middle 1546 x 423 pixels of it on every device. */
export function Banner() {
  const place = { x: 780, y: 528, width: 1000 };
  return (
    <Dark>
      <Glow {...headlamp(place)} size={2400} strength={0.16} />
      <Lockup place={place} />
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 826,
          textAlign: "center",
          font: `400 60px/72px ${WORDS}`,
          color: "#c9c9cf",
        }}
      >
        Documentation, word for word.
      </div>
    </Dark>
  );
}

/** YouTube cuts it to a circle. */
export function Avatar() {
  const { lamp, drawn } = mole(154, 23, 2470);
  return (
    <Dark>
      <Glow {...lamp} size={1100} strength={0.24} />
      {drawn}
    </Dark>
  );
}
