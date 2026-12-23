// The lockup from docs/assets/logo, inlined so the mole can move and his lamp can light him and the
// word. At REST with everything lit it is the file, pixel for pixel.
import { useId } from "react";
import { Easing, interpolate } from "remotion";
import { LOCKUP } from "./lockup.ts";
import { type Paw, type Pose, REST } from "./mole.ts";

const VIEW = { x: 56, y: 50, width: 724, height: 200 };
const HEADLAMP = { x: 128, y: 92 };
export interface Place {
  x: number;
  y: number;
  width: number;
}
export const CORNER: Place = { x: 120, y: 56, width: 159.28 }; // 44 pixels high
export const CENTER: Place = { x: 260, y: 346, width: 1400 };
/** Slightly dimmed in the corner. */
export const DIMMED = 0.8;

const FEET = 228;

/** The middle of the headlamp of a lockup at `place`, when he leans by `lean` degrees. */
export const headlamp = ({ x, y, width }: Place, lean = 0) => ({
  x: x + ((HEADLAMP.x - VIEW.x + (FEET - HEADLAMP.y) * Math.sin((lean * Math.PI) / 180)) * width) / VIEW.width,
  y: y + ((HEADLAMP.y - VIEW.y) * width) / VIEW.width,
});

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };

/** The place between two others, 0.8 seconds from frame `at`. */
export function between(from: Place, to: Place, frame: number, at: number): Place {
  const go = interpolate(frame, [at, at + 48], [0, 1], move);
  return {
    x: from.x + (to.x - from.x) * go,
    y: from.y + (to.y - from.y) * go,
    width: from.width + (to.width - from.width) * go,
  };
}

/** What the lamp lights: 0 to 1 each. With `on` at 0 nothing is there. */
export interface Lit {
  on: number;
  mole: number;
  word: number;
  /** His own lamp, while its light is on its way somewhere else. */
  lamp?: number;
}
export const ALL: Lit = { on: 1, mole: 1, word: 1 };

function Mole({ pose, id, lamp }: { pose: Pose; id: string; lamp: number }) {
  const { lean, press, blink, nose, page, rightPaw, leftPaw } = pose;
  // Every copy of the logo on the page needs its own clip paths.
  const part = (name: keyof typeof LOCKUP) => ({
    __html: LOCKUP[name].replace(/(id="|url\(#)c/g, `$1${id}`),
  });
  const about = (x: number, y: number, change: string) => `translate(${x} ${y}) ${change} translate(${-x} ${-y})`;
  const paw = ({ x, y, turn }: Paw, wrist: number) => `translate(${x} ${y}) rotate(${turn} ${wrist} 178)`;
  return (
    <>
      <g dangerouslySetInnerHTML={part("FEET")} />
      <g transform={about(128, FEET, `rotate(${lean})`)}>
        <g dangerouslySetInnerHTML={part("BODY")} />
        <g
          transform={about(HEADLAMP.x, HEADLAMP.y, `scale(${1 - press})`)}
          style={lamp < 1 ? { filter: `grayscale(${1 - lamp}) brightness(${0.45 + 0.55 * lamp})` } : undefined}
          dangerouslySetInnerHTML={part("LAMP")}
        />
        <g transform={about(128, 118, `scale(1 ${1 - 0.85 * blink})`)} dangerouslySetInnerHTML={part("EYES")} />
        <g dangerouslySetInnerHTML={part("CHEEKS")} />
        <g
          transform={`translate(0 ${-1.6 * Math.abs(nose)}) rotate(${4 * nose} 128 146)`}
          dangerouslySetInnerHTML={part("NOSE")}
        />
        <g dangerouslySetInnerHTML={part("MOUTH")} />
        <g transform={`rotate(${page} 158 178)`} dangerouslySetInnerHTML={part("PAGE")} />
        <g transform={paw(rightPaw, 88)} dangerouslySetInnerHTML={part("RIGHT_PAW")} />
        <g transform={paw(leftPaw, 168)} dangerouslySetInnerHTML={part("LEFT_PAW")} />
      </g>
    </>
  );
}

const FALL = Array.from({ length: 9 }, (_, i) => Math.cos((Math.PI / 2) * (i / 8)) ** 2);
/** Light that has come `far` from the headlamp. Its front is as wide as two letters of the word, so
 * they come out of the dark instead of being cut from it. */
const front = (far: number) => ({ radius: Math.max(0, far - 210), edge: Math.min(far, 210) });
/** The light around the headlamp: full up to `radius`, and softly gone `edge` further out. */
function LightMask({ id, radius, edge }: { id: string; radius: number; edge: number }) {
  const area = { x: 0, y: 0, width: 840, height: 300 };
  return (
    <mask id={id} maskUnits="userSpaceOnUse" {...area}>
      <radialGradient
        id={`${id}-light`}
        gradientUnits="userSpaceOnUse"
        cx={HEADLAMP.x}
        cy={HEADLAMP.y}
        r={radius + edge}
      >
        {FALL.map((light, i) => (
          <stop
            key={light}
            offset={(radius + (edge * i) / (FALL.length - 1)) / (radius + edge)}
            stopColor="white"
            stopOpacity={light}
          />
        ))}
      </radialGradient>
      <rect {...area} fill={`url(#${id}-light)`} />
    </mask>
  );
}

export function Lockup(props: { place: Place; pose?: Pose; lit?: Lit; opacity?: number }) {
  const { place, pose = REST, lit = ALL, opacity = 1 } = props;
  const id = `logo${useId().replace(/\W/g, "")}`;
  return (
    <svg
      data-role="lockup"
      viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.width} ${VIEW.height}`}
      style={{
        position: "absolute",
        left: place.x,
        top: place.y,
        width: place.width,
        height: (place.width * VIEW.height) / VIEW.width,
        overflow: "visible",
        opacity,
      }}
    >
      <title>ExactDocs</title>
      {lit.mole < 1 && <LightMask id={`${id}m`} radius={14 + 154 * lit.mole} edge={70} />}
      {lit.word < 1 && <LightMask id={`${id}w`} {...front(80 + 860 * lit.word)} />}
      {lit.on > 0 && (
        <g opacity={lit.on} mask={lit.mole < 1 ? `url(#${id}m)` : undefined}>
          <Mole pose={pose} id={`${id}c`} lamp={lit.lamp ?? 1} />
        </g>
      )}
      {lit.on > 0 && lit.word > 0 && (
        <g
          opacity={lit.on}
          mask={lit.word < 1 ? `url(#${id}w)` : undefined}
          dangerouslySetInnerHTML={{ __html: LOCKUP.WORD }}
        />
      )}
    </svg>
  );
}

/** A round fall of light without an edge: `strength` in the middle, nothing at the rim. */
export const falloff = (strength: number) =>
  `radial-gradient(closest-side, ${Array.from({ length: 13 }, (_, i) => {
    const alpha = strength * Math.cos((Math.PI / 2) * (i / 12)) ** 2;
    return `rgb(255 236 196 / ${alpha.toFixed(4)}) ${((i / 12) * 100).toFixed(1)}%`;
  }).join(", ")})`;

/** The light itself, when it is not on the mole's head: a lit station, or on its way. Around it is a
 * small pool of its light. */
export function Lamp(props: { x: number; y: number; size?: number; opacity?: number }) {
  const { x, y, size = 40, opacity } = props;
  const round = (width: number, background: string) => (
    <div
      style={{
        position: "absolute",
        left: x - width / 2,
        top: y - width / 2,
        width,
        height: width,
        borderRadius: width / 2,
        background,
        opacity,
      }}
    />
  );
  return (
    <>
      <div style={{ mixBlendMode: "screen" }}>{round(size * 13, falloff(0.2))}</div>
      {round(size, "#f5c542")}
    </>
  );
}
