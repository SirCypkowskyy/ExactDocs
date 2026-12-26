// The mole at both ends of the promotional film: his lamp opens to the bright ground, and at the end
// the bright ground goes back into his lamp.
import type { ReactNode } from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { Frame, Rolling } from "./intro-letters.tsx";
import { BRIGHT, LAMP, PALE } from "./intro-look.ts";
import { at, go, goes } from "./intro-time.ts";
import { line } from "./intro-type.ts";
import { MOLE } from "./intro-word.tsx";
import { ALL, headlamp, Lockup } from "./logo.tsx";
import { introPose, ON, outroPose } from "./mole.ts";

const DARK = "#0e0e10";
const WIDE = 2500;
/** The bright ground with what stands on it, as far as the light goes, with the light itself at its
 * edge. */
function Bright({ far, children }: { far: number; children?: ReactNode }) {
  const { x, y } = headlamp(MOLE);
  const radius = WIDE * far;
  if (radius < 4) return null;
  const circle = (r: number) => `circle(${r}px at ${x}px ${y}px)`;
  return (
    <>
      <AbsoluteFill
        style={{ background: LAMP, clipPath: circle(radius + 60 * Math.min(1, 8 * far)) }}
      />
      <AbsoluteFill
        style={{ background: BRIGHT, clipPath: far < 0.995 ? circle(radius) : undefined }}
      >
        {children}
      </AbsoluteFill>
    </>
  );
}

const PURPOSE = "The exact docs, for your coding agent.";

export function Opening() {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: DARK }}>
      {/* The film begins when he has just turned his lamp on. */}
      <Lockup
        place={MOLE}
        pose={introPose(Math.min(frame, 36) + ON)}
        lit={{ on: 1, mole: 1, word: go(frame, "name") }}
      />
      <Frame>
        <Rolling
          text={PURPOSE}
          x={960 - line(PURPOSE, 64, 500).wide / 2}
          foot={822}
          size={64}
          weight={500}
          color={PALE}
          up={(i, n) => goes(frame, "purpose", i, n) - 1}
        />
      </Frame>
      <Bright far={go(frame, "lamp") ** 1.5} />
    </AbsoluteFill>
  );
}

export function Ending({ children }: { children: ReactNode }) {
  const frame = useCurrentFrame();
  const comes = go(frame, "address");
  return (
    <>
      <AbsoluteFill style={{ background: DARK }}>
        {/* He waves, and his lamp stays on. */}
        <Lockup
          place={MOLE}
          pose={outroPose(Math.min(150, Math.max(0, frame - at("waves")) + 20))}
          lit={ALL}
        />
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: 764,
            textAlign: "center",
            font: `400 46px/60px ${MONO}`,
            color: "#c9c6bf",
            opacity: comes,
            translate: `0 ${16 * (1 - comes)}px`,
            willChange: "transform",
          }}
        >
          sircypkowskyy.github.io/ExactDocs
        </div>
      </AbsoluteFill>
      <Bright far={1 - go(frame, "night")}>{children}</Bright>
    </>
  );
}
