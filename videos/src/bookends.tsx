// The intro and the outro, the same in all five videos.
import { Easing, Interactive, interpolate, useCurrentFrame } from "remotion";
import { MONO, WORDS } from "./assets.ts";
import { Guard } from "./guard.tsx";
import { SeriesLine, STATIONS } from "./line.tsx";
import { ALL, between, CENTER, CORNER, DIMMED, headlamp, Lamp, Lockup, type Place } from "./logo.tsx";
import { introPose, OFF, ON, outroPose } from "./mole.ts";
import { videos } from "./scenes.ts";
import { Sound } from "./sound.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
/** The light opening from the lamp: it has to be seen on its way. */
const open = { ...clamp, easing: Easing.bezier(0.45, 0, 0.4, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };

const LEAVE = 150;

/** The mole taps his headlamp on, and its light uncovers him and the word. Then the light leaves for
 * the station of this video, and the lockup goes to its corner. */
function IntroScene({ station }: { station: number }) {
  const frame = useCurrentFrame();
  const place = between(CENTER, CORNER, frame, LEAVE);
  // The first station is under him, so it goes around his side; to the others it goes over the word.
  const lamp = headlamp(place);
  const to = STATIONS[station];
  const around = Math.sin(Math.PI * interpolate(frame, [LEAVE + 4, LEAVE + 54], [0, 1], clamp));
  const x = interpolate(frame, [LEAVE - 2, LEAVE + 30], [lamp.x, to.x], move) - (station ? 0 : 140 * around);
  const y = interpolate(frame, [LEAVE + 16, LEAVE + 58], [lamp.y, to.y], move) - (station ? 90 * around : 0);
  return (
    <Guard>
      <Lockup
        place={place}
        pose={introPose(frame)}
        opacity={interpolate(frame, [LEAVE, LEAVE + 48], [1, DIMMED], move)}
        lit={{
          outline: interpolate(frame, [ON + 30, ON + 48], [0.15, 0], clamp),
          // One flicker, and it stays on.
          on: interpolate(frame, [ON - 1, ON, ON + 2, ON + 3, ON + 5, ON + 6], [0, 1, 1, 0.2, 0.2, 1], clamp),
          mole: interpolate(frame, [ON + 6, ON + 42], [0, 1], open),
          word: interpolate(frame, [66, 104], [0, 1], move),
        }}
      />
      <SeriesLine station={station} at={LEAVE + 8} out={1000} />
      {frame > LEAVE && (
        <Lamp x={x} y={y} opacity={interpolate(frame, [LEAVE, LEAVE + 8], [0, 1], clamp)} />
      )}
      <Sound name="lamp" at={ON} />
    </Guard>
  );
}
export const Intro = Interactive.create({
  Component: IntroScene,
  componentName: "Intro",
  layout: "absolute-fill",
  schema: { station: { type: "number", hiddenFromList: false, default: 0, min: 0, max: 4, description: "Station" } },
});

const PLACE: Place = { x: 400, y: 190, width: 1120 };

/** The lamp comes back from `x`, `y` to the mole. He waves, shows the way to the next video, and taps
 * his lamp off. */
function OutroScene({ station, x, y }: { station: number; x: number; y: number }) {
  const frame = useCurrentFrame();
  const place = between(CORNER, PLACE, frame, 0);
  const pose = outroPose(frame);
  const lamp = headlamp(place, pose.lean);
  const next = videos[station + 1];
  const on = interpolate(frame, [OFF, OFF + 5], [1, 0], clamp);
  return (
    <Guard>
      <Lockup
        place={place}
        pose={pose}
        opacity={interpolate(frame, [0, 40], [DIMMED, 1], move)}
        lit={{
          ...ALL,
          on,
          outline: interpolate(frame, [OFF - 1, OFF, OFF + 12, OFF + 23], [0, 0.15, 0.15, 0], clamp),
        }}
      />
      <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, opacity: on }}>
        <title>The next video</title>
        <path
          d="M 640 610 H 1280"
          stroke="#4a4a52"
          strokeWidth={6}
          opacity={interpolate(frame, [40, 60], [0, 1], clamp)}
        />
        {next && (
          <path
            d={`M ${640 + 160 * station} 610 h 160`}
            pathLength={1}
            stroke="#f5c542"
            strokeWidth={6}
            strokeDasharray="1 1"
            strokeDashoffset={interpolate(frame, [56, 104], [1, 0], move)}
          />
        )}
        {STATIONS.map((_, i) => (
          <circle
            key={STATIONS[i].x}
            cx={640 + 160 * i}
            cy={610}
            r={13}
            fill={i === station + 1 && frame >= 100 ? "#f5c542" : "#0e0e10"}
            stroke={i === station + 1 && frame >= 100 ? "#f5c542" : "#a6a6ae"}
            strokeWidth={6}
            opacity={interpolate(frame, [40 + i * 4, 50 + i * 4], [0, 1], clamp)}
          />
        ))}
      </svg>
      <div
        data-role="headline"
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 672,
          textAlign: "center",
          font: `600 56px/72px ${WORDS}`,
          letterSpacing: "-0.02em",
          color: "#f3f1ec",
          opacity: on * interpolate(frame, [70, 102], [0, 1], enter),
          translate: interpolate(frame, [70, 102], ["0px 18px", "0px 0px"], enter),
        }}
      >
        {next ? `Next: ${next.title}` : "ExactDocs is open source"}
      </div>
      <div
        data-role="text"
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 772,
          textAlign: "center",
          font: `400 34px/48px ${MONO}`,
          color: "#a6a6ae",
          opacity: on * interpolate(frame, [76, 108], [0, 1], enter),
          translate: interpolate(frame, [76, 108], ["0px 18px", "0px 0px"], enter),
        }}
      >
        sircypkowskyy.github.io/ExactDocs
      </div>
      {frame < 54 && (
        <Lamp
          x={interpolate(frame, [6, 48], [x, lamp.x], move)}
          // Over the word, not across it.
          y={interpolate(frame, [0, 32], [y, lamp.y], move) - 70 * Math.sin(Math.PI * interpolate(frame, [4, 46], [0, 1], clamp))}
          opacity={interpolate(frame, [44, 54], [1, 0], clamp)}
        />
      )}
      <Sound name="lamp" at={OFF} />
    </Guard>
  );
}
export const Outro = Interactive.create({
  Component: OutroScene,
  componentName: "Outro",
  layout: "absolute-fill",
  schema: {
    station: { type: "number", hiddenFromList: false, default: 0, min: 0, max: 4, description: "Station" },
    x: { type: "number", hiddenFromList: false, default: 960, description: "Where the lamp comes from, x" },
    y: { type: "number", hiddenFromList: false, default: 540, description: "Where the lamp comes from, y" },
  },
});
