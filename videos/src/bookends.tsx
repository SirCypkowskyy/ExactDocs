// The intro and the outro, the same in all five videos.
import { Easing, Interactive, interpolate, useCurrentFrame } from "remotion";
import { MONO, WORDS } from "./assets.ts";
import { Guard } from "./guard.tsx";
import { SeriesLine, STATIONS } from "./line.tsx";
import { ALL, between, CENTER, CORNER, DIMMED, headlamp, Lamp, Lockup, type Place } from "./logo.tsx";
import { videos } from "./scenes.ts";
import { Sound } from "./sound.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };

/** The headlamp clicks on and lights the mole, then the word. At frame 132 the lamp leaves for the
 * station of this video, and the lockup goes to its corner. */
function IntroScene({ station }: { station: number }) {
  const frame = useCurrentFrame();
  const place = between(CENTER, CORNER, frame, 132);
  // It leaves his head sideways and then goes down, so it never crosses his face or the word.
  const lamp = headlamp(place);
  const to = STATIONS[station];
  const x = interpolate(frame, [130, 168], [lamp.x, to.x], move);
  const y = interpolate(frame, [142, 184], [lamp.y, to.y], move);
  return (
    <Guard>
      <Lockup
        place={place}
        opacity={interpolate(frame, [132, 180], [1, DIMMED], move)}
        lit={{
          lamp: interpolate(frame, [12, 15], [0, 1], clamp),
          light: interpolate(frame, [24, 66], [0, 1], enter),
          eyes: interpolate(frame, [58, 70], [0, 1], clamp),
          word: interpolate(frame, [44, 88], [0, 1], move),
        }}
      />
      <SeriesLine station={station} at={140} out={1000} />
      {frame >= 132 && <Lamp x={x} y={y} />}
      <Sound name="lamp" at={12} />
    </Guard>
  );
}
export const Intro = Interactive.create({
  Component: IntroScene,
  componentName: "Intro",
  layout: "absolute-fill",
  schema: { station: { type: "number", hiddenFromList: false, default: 0, min: 0, max: 4, description: "Station" } },
});

const PLACE: Place = { x: 480, y: 210, width: 960 };

/** The lamp comes back from `x`, `y` to the mole. It lights the lockup and the way to the next
 * video, and goes out last. */
function OutroScene({ station, x, y }: { station: number; x: number; y: number }) {
  const frame = useCurrentFrame();
  const place = between(CORNER, PLACE, frame, 0);
  const lamp = headlamp(place);
  const next = videos[station + 1];
  const leave = interpolate(frame, [172, 186], [1, 0], clamp);
  return (
    <Guard>
      <Lockup
        place={place}
        opacity={interpolate(frame, [0, 48], [DIMMED, 1], move)}
        lit={
          frame < 172
            ? ALL
            : {
                word: interpolate(frame, [172, 204], [1, 0], move),
                eyes: interpolate(frame, [186, 196], [1, 0], clamp),
                light: interpolate(frame, [180, 216], [1, 0], move),
                lamp: interpolate(frame, [222, 225], [1, 0], clamp),
              }
        }
      />
      <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, opacity: leave }}>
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
          opacity: leave * interpolate(frame, [70, 102], [0, 1], enter),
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
          opacity: leave * interpolate(frame, [76, 108], [0, 1], enter),
          translate: interpolate(frame, [76, 108], ["0px 18px", "0px 0px"], enter),
        }}
      >
        sircypkowskyy.github.io/ExactDocs
      </div>
      {frame < 48 && (
        <Lamp
          x={interpolate(frame, [6, 48], [x, lamp.x], move)}
          y={interpolate(frame, [0, 32], [y, lamp.y], move)}
        />
      )}
      <Sound name="lamp" at={222} />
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
