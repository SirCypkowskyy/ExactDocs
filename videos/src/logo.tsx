// The lockup from docs/assets/logo, inlined so the lamp, the light, the eyes and the word can come
// one after another. With everything lit it is the file, pixel for pixel.
import { Easing, interpolate } from "remotion";
import { LOCKUP } from "./lockup.ts";

const VIEW = { x: 56, y: 50, width: 724, height: 200 };
const HEADLAMP = { x: 128, y: 92 };
export interface Place {
  x: number;
  y: number;
  width: number;
}
export const CORNER: Place = { x: 120, y: 56, width: 159.28 }; // 44 pixels high
export const CENTER: Place = { x: 460, y: 402, width: 1000 };
/** Slightly dimmed in the corner. */
export const DIMMED = 0.8;

/** The middle of the headlamp of a lockup at `place`. */
export const headlamp = ({ x, y, width }: Place) => ({
  x: x + ((HEADLAMP.x - VIEW.x) * width) / VIEW.width,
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

/** How far each part is lit, 0 to 1: the lens, the light on the mole, his eyes, the word. */
export interface Lit {
  lamp: number;
  light: number;
  eyes: number;
  word: number;
}
export const ALL: Lit = { lamp: 1, light: 1, eyes: 1, word: 1 };

export function Lockup({ place, lit = ALL, opacity = 1 }: { place: Place; lit?: Lit; opacity?: number }) {
  const radius = 20 + 210 * lit.light;
  const edge = VIEW.x + 150 + 640 * lit.word;
  const part = (markup: string) => ({ __html: markup });
  // The file's own markup: its one group is opened in BODY and closed in FACE.
  const body = LOCKUP.BODY.replace(/^<g>/, "");
  const face = LOCKUP.FACE.replace(/<\/g>\s*$/, "");
  const word = LOCKUP.WORD.replace(/<\/svg>\s*$/, "");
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
        opacity,
      }}
    >
      <title>ExactDocs</title>
      {lit.light < 1 && (
        <radialGradient
          id="light"
          gradientUnits="userSpaceOnUse"
          cx={HEADLAMP.x}
          cy={HEADLAMP.y}
          r={radius}
        >
          <stop offset="0.62" stopColor="white" />
          <stop offset="1" stopColor="black" />
        </radialGradient>
      )}
      {lit.light < 1 && (
        <mask id="lit" maskUnits="userSpaceOnUse" {...VIEW}>
          <rect {...VIEW} fill="url(#light)" />
        </mask>
      )}
      {lit.word < 1 && (
        <linearGradient
          id="wipe"
          gradientUnits="userSpaceOnUse"
          x1={edge - 90}
          x2={edge}
          y1={0}
          y2={0}
        >
          <stop offset="0" stopColor="white" />
          <stop offset="1" stopColor="black" />
        </linearGradient>
      )}
      {lit.word < 1 && (
        <mask id="worded" maskUnits="userSpaceOnUse" {...VIEW}>
          <rect {...VIEW} fill="url(#wipe)" />
        </mask>
      )}
      <g
        mask={lit.light < 1 ? "url(#lit)" : undefined}
        opacity={Math.min(1, lit.light * 4)}
        dangerouslySetInnerHTML={part(body)}
      />
      <g opacity={lit.lamp} dangerouslySetInnerHTML={part(LOCKUP.LAMP)} />
      <g opacity={lit.eyes} dangerouslySetInnerHTML={part(LOCKUP.EYES)} />
      <g
        mask={lit.light < 1 ? "url(#lit)" : undefined}
        opacity={Math.min(1, lit.light * 4)}
        dangerouslySetInnerHTML={part(face)}
      />
      <g
        mask={lit.word < 1 ? "url(#worded)" : undefined}
        opacity={Math.min(1, lit.word * 8)}
        dangerouslySetInnerHTML={part(word)}
      />
    </svg>
  );
}

/** The lockup in its corner, all through the scenes. */
export const Corner = () => <Lockup place={CORNER} opacity={DIMMED} />;

/** The light itself, when it is not on the mole's head: a lit station, or on its way. */
export function Lamp({ x, y, size = 40 }: { x: number; y: number; size?: number }) {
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
      }}
    />
  );
}
