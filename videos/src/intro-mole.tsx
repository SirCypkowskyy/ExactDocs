// The mole at both ends of the promotional film: his lamp opens into the bright ground, and at the end
// the bright ground goes back into his lamp.
import type { ReactNode } from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { BRIGHT } from "./intro-look.ts";
import { ease, fade, HOME, LAST, WORDS_IN } from "./intro-time.ts";
import { ALL, headlamp, Lockup, type Place } from "./logo.tsx";
import { introPose, OFF, ON, outroPose } from "./mole.ts";

export const MOLE: Place = { x: 410, y: 389, width: 1100 };
const DARK = "#0e0e10";
/** The bright ground with what stands on it, as far as the light goes: `radius` pixels. */
function Bright({ radius, children }: { radius: number; children?: ReactNode }) {
  const { x, y } = headlamp(MOLE);
  if (radius < 6) return null;
  const mask = `radial-gradient(circle at ${x}px ${y}px, #000 ${radius * 0.8}px, transparent ${radius}px)`;
  return (
    <AbsoluteFill style={{ background: BRIGHT, maskImage: radius < 2400 ? mask : undefined }}>
      {children}
    </AbsoluteFill>
  );
}
const WIDE = 2500;

export function Opening() {
  const frame = useCurrentFrame();
  return (
    <>
      <AbsoluteFill
        style={{ background: DARK, scale: String(1 + 0.02 * ease(frame, 0, 2.2 * WORDS_IN)) }}
      >
        <Lockup
          place={MOLE}
          pose={introPose(frame)}
          lit={{
            on: fade(frame, ON - 1, 1),
            mole: ease(frame, ON + 2, 48),
            word: ease(frame, ON + 14, 62),
          }}
        />
      </AbsoluteFill>
      <Bright radius={WIDE * ease(frame, WORDS_IN - 58, 80)} />
    </>
  );
}

export function Ending({ children }: { children: ReactNode }) {
  const frame = useCurrentFrame();
  const on = 1 - fade(frame, LAST, 5);
  return (
    <>
      <AbsoluteFill style={{ background: DARK }}>
        <Lockup
          place={MOLE}
          pose={outroPose(frame - LAST + OFF)}
          lit={{ ...ALL, on, word: ease(frame, HOME + 22, 70) }}
        />
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: 764,
            textAlign: "center",
            font: `400 40px/56px ${MONO}`,
            color: "#c9c6bf",
            opacity: on * ease(frame, HOME + 62, 50),
            translate: `0 ${16 * (1 - ease(frame, HOME + 62, 50))}px`,
            willChange: "transform",
          }}
        >
          sircypkowskyy.github.io/ExactDocs
        </div>
      </AbsoluteFill>
      <Bright radius={WIDE * (1 - ease(frame, HOME - 26, 84))}>{children}</Bright>
    </>
  );
}
