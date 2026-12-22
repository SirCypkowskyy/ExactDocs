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

/** What the lamp lights: 0 to 1 each, and `outline` for what is left of the mole in the dark. */
export interface Lit {
  on: number;
  mole: number;
  word: number;
  outline: number;
}
export const ALL: Lit = { on: 1, mole: 1, word: 1, outline: 0 };

/** The mole, or in the dark only the outline of his body, paws and page. */
function Mole({ pose, id, dark = false }: { pose: Pose; id: string; dark?: boolean }) {
  const { lean, breath, press, blink, nose, page, rightPaw, leftPaw } = pose;
  // Every copy of the logo on the page needs its own clip paths.
  const part = (name: keyof typeof LOCKUP) => ({
    __html: LOCKUP[name].replace(/(id="|url\(#)c/g, `$1${id}`),
  });
  const about = (x: number, y: number, change: string) => `translate(${x} ${y}) ${change} translate(${-x} ${-y})`;
  const paw = ({ x, y, turn }: Paw, wrist: number) => `translate(${x} ${y}) rotate(${turn} ${wrist} 178)`;
  return (
    <>
      <g dangerouslySetInnerHTML={part("FEET")} />
      <g transform={about(128, FEET, `rotate(${lean}) scale(1 ${1 + breath})`)}>
        <g dangerouslySetInnerHTML={part("BODY")} />
        <g transform={about(HEADLAMP.x, HEADLAMP.y, `scale(${1 - press})`)} dangerouslySetInnerHTML={part("LAMP")} />
        {!dark && (
          <>
            <g transform={about(128, 118, `scale(1 ${1 - 0.85 * blink})`)} dangerouslySetInnerHTML={part("EYES")} />
            <g dangerouslySetInnerHTML={part("CHEEKS")} />
            <g
              transform={`translate(0 ${-1.6 * Math.abs(nose)}) rotate(${4 * nose} 128 146)`}
              dangerouslySetInnerHTML={part("NOSE")}
            />
            <g dangerouslySetInnerHTML={part("MOUTH")} />
          </>
        )}
        <g transform={`rotate(${page} 158 178)`} dangerouslySetInnerHTML={part("PAGE")} />
        <g transform={paw(rightPaw, 88)} dangerouslySetInnerHTML={part("RIGHT_PAW")} />
        <g transform={paw(leftPaw, 168)} dangerouslySetInnerHTML={part("LEFT_PAW")} />
      </g>
    </>
  );
}

/** The light around the headlamp: full up to `radius`, and gone `edge` further out. */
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
        <stop offset={radius / (radius + edge)} stopColor="white" />
        <stop offset="1" stopColor="black" />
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
      {lit.outline > 0 && (
        <g className="mole-in-the-dark" opacity={lit.outline}>
          <style>{`
            .mole-in-the-dark [fill]:not([fill="none"]) { fill: #0e0e10 }
            .mole-in-the-dark [stroke]:not([stroke="#F6EFE4"]) { stroke: none }
          `}</style>
          <Mole pose={pose} id={`${id}d`} dark />
        </g>
      )}
      {lit.mole < 1 && <LightMask id={`${id}m`} radius={18 + 150 * lit.mole} edge={14 + 50 * lit.mole} />}
      {lit.word < 1 && <LightMask id={`${id}w`} radius={660 * lit.word} edge={90} />}
      {lit.on > 0 && (
        <g opacity={lit.on} mask={lit.mole < 1 ? `url(#${id}m)` : undefined}>
          <Mole pose={pose} id={`${id}c`} />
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

/** The lockup in its corner, all through the scenes. */
export const Corner = () => <Lockup place={CORNER} opacity={DIMMED} />;

/** The light itself, when it is not on the mole's head: a lit station, or on its way. */
export function Lamp(props: { x: number; y: number; size?: number; opacity?: number }) {
  const { x, y, size = 40, opacity } = props;
  return (
    <div
      style={{
        position: "absolute",
        left: x - size / 2,
        top: y - size / 2,
        width: size,
        height: size,
        borderRadius: size / 2,
        background: "#f5c542",
        opacity,
      }}
    />
  );
}
