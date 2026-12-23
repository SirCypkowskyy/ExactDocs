// The five videos as five stations on one line, as the product draws the versions of a library.
import { Easing, interpolate, interpolateColors, useCurrentFrame } from "remotion";
import { WORDS } from "./assets.ts";
import { videos } from "./scenes.ts";

export const STATIONS = [
  { x: 240, y: 760, label: "Setup" },
  { x: 600, y: 760, label: "Adding a library\nand its versions" },
  { x: 960, y: 640, label: "Reading\nand searching" },
  { x: 1320, y: 640, label: "Connecting\nan agent" },
  { x: 1680, y: 760, label: "Running it\nfor a team" },
];
const PATH = "M -20 760 H 710 L 830 640 H 1440 L 1560 760 H 1940";

/** The line is drawn from frame `at`, in 0.8 seconds, and leaves at `out`. `station` is lit, and what
 * the travelling `lamp` comes near is brighter. */
export function SeriesLine(props: {
  station: number;
  at: number;
  out: number;
  lamp: { x: number; y: number };
}) {
  const { station, at, out, lamp } = props;
  const frame = useCurrentFrame();
  const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
  const here = STATIONS[station];
  const near = (x: number, y: number) =>
    interpolate(Math.hypot(x - lamp.x, y - lamp.y), [60, 340], [1, 0], clamp);
  // The title starts at its station, is centred on the middle one, and ends at the last two.
  const side =
    station < 2
      ? { left: here.x - 15 }
      : station === 2
        ? { left: here.x - 550, textAlign: "center" as const }
        : { right: 1920 - here.x - 15, textAlign: "right" as const };
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        opacity: interpolate(frame, [out, out + 14], [1, 0], clamp),
      }}
    >
      <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
        <title>The five videos</title>
        <radialGradient id="near" gradientUnits="userSpaceOnUse" cx={lamp.x} cy={lamp.y} r={340}>
          <stop offset="0.1" stopColor="#f3f1ec" />
          <stop offset="1" stopColor="#4a4a52" />
        </radialGradient>
        <path
          d={PATH}
          pathLength={1}
          fill="none"
          stroke="url(#near)"
          strokeWidth={6}
          strokeDasharray="1 1"
          strokeDashoffset={interpolate(frame, [at, at + 48], [1, 0], {
            ...clamp,
            easing: Easing.bezier(0.77, 0, 0.175, 1),
          })}
        />
        {STATIONS.map(({ x, y }, i) => (
          <circle
            key={x}
            cx={x}
            cy={y}
            r={15}
            fill="#0e0e10"
            stroke={interpolateColors(near(x, y), [0, 1], ["#a6a6ae", "#fff5dc"])}
            strokeWidth={6}
            opacity={interpolate(frame, [at + 14 + i * 7, at + 20 + i * 7], [0, 1], clamp)}
          />
        ))}
      </svg>
      {STATIONS.map(({ x, y, label }, i) => (
        <div
          key={x}
          data-role="text"
          style={{
            position: "absolute",
            left: x - 15,
            top: y + 44,
            font: `400 30px/40px ${WORDS}`,
            whiteSpace: "pre",
            color: interpolateColors(near(x + 70, y + 80), [0, 1], ["#a6a6ae", "#fff5dc"]),
            opacity:
              i === station
                ? 0
                : interpolate(frame, [at + 22 + i * 7, at + 46 + i * 7], [0, 1], clamp),
          }}
        >
          {label}
        </div>
      ))}
      <div
        data-role="headline"
        style={{
          position: "absolute",
          ...side,
          bottom: 1080 - (station ? 640 : here.y) + 64, // over the upper part of the line
          width: 1100,
          font: `600 104px/120px ${WORDS}`,
          letterSpacing: "-0.02em",
          color: "#f3f1ec",
          opacity: interpolate(frame, [at + 40, at + 72], [0, 1], {
            ...clamp,
            easing: Easing.bezier(0.23, 1, 0.32, 1),
          }),
          translate: interpolate(frame, [at + 40, at + 72], ["0px 20px", "0px 0px"], {
            ...clamp,
            easing: Easing.bezier(0.23, 1, 0.32, 1),
          }),
        }}
      >
        {videos[station].title}
      </div>
    </div>
  );
}
