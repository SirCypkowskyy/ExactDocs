// The window of the two agents in the promotional film: Claude Code on one side, Codex on the other.
import type { CSSProperties, ReactNode } from "react";
import { useCurrentFrame } from "remotion";
import {
  Cut,
  Edge,
  Hairline,
  PAPER,
  Picture,
  RASTER,
  Shadow,
  Stand,
  World,
} from "./intro-parts.tsx";
import { CLAUDE, CODEX, disc, LIGHT, type OnGlass, Rows, versionAt } from "./intro-rows.tsx";
import { COMMAND_IN_CODE, COMMAND_IN_WINDOW, HANGS, WINDOW, windowTurn } from "./intro-space.ts";
import { CLOSE, DARK, ease, fade, mix } from "./intro-time.ts";
import type { Box } from "./recording.ts";

const { width, height, deep, scale } = WINDOW;

/** The code block of the page, in the window: the last command of both is in the same place. */
const CODE: Box = {
  x: COMMAND_IN_WINDOW.x - COMMAND_IN_CODE.x / scale,
  y: COMMAND_IN_WINDOW.y - COMMAND_IN_CODE.y / scale,
  width: 704.25 / scale,
  height: 100.1875 / scale,
};
const WHOLE: Box = { x: -width / 2, y: -height / 2, width, height };
const LAST = versionAt("codex", 1);
/** At the end it closes around the light, as large as the cursor. */
const CURSOR: Box = { x: LAST.x - 3, y: LAST.y - 48, width: 6, height: 96 };

const between = (from: Box, to: Box, go: number): Box => ({
  x: mix(from.x, to.x, go),
  y: mix(from.y, to.y, go),
  width: mix(from.width, to.width, go),
  height: mix(from.height, to.height, go),
});

export function AgentsWindow({ light, code }: { light: OnGlass; code: Box }) {
  const frame = useCurrentFrame();
  if (frame < DARK || frame > CLOSE + 40) return null;
  const turn = windowTurn(frame);
  const grown = ease(frame, DARK + 4, 104);
  const box = between(between(CODE, WHOLE, grown), CURSOR, ease(frame, CLOSE - 4, 38));
  const thick = deep * (1 - ease(frame, CLOSE - 4, 30));
  const radius = Math.min(mix(8 / scale, 20, grown), box.width / 2);
  /** On the wall behind it is a shadow, as wide as the window is from there. */
  const cos = Math.cos((turn * Math.PI) / 180);
  const across = box.width * Math.abs(cos);
  const thrown = { ...box, x: (box.x + box.width / 2) * cos - across / 2, width: across };
  return (
    <>
      {/* In a space of its own, or half of the window goes behind its shadow while it turns. */}
      <Hung>
        <Shadow
          box={thrown}
          high={mix(430, 360, grown)}
          dark={mix(0.15, 0.34, grown) * (1 - ease(frame, CLOSE + 10, 40))}
        />
      </Hung>
      <Hung>
        <div style={{ transformStyle: "preserve-3d", transform: `rotateY(${turn}deg)` }}>
          {/* It gets thin as it closes: seen from here, its body is beside the light. */}
          {grown > 0.02 && (
            <div
              style={{
                transformStyle: "preserve-3d",
                transform: `translateZ(${thick - deep}px)`,
              }}
            >
              <Edge
                box={box}
                deep={thick}
                radius={radius}
                color={`color-mix(in srgb, #2b2b31 ${100 * fade(frame, DARK + 6, 26)}%, #d9d6cd)`}
                side="linear-gradient(#2b2b31, #3a3a41 12%, #6b5a2a 50%, #3a3a41 88%, #2b2b31)"
              />
            </div>
          )}
          {turn < 100 ? (
            <Cut box={box} radius={radius} finer={2.5} style={FACE}>
              <Side>
                <Turning code={code} color={light.color}>
                  <Rows side={CLAUDE} light={light} />
                  <Sheen turn={turn} />
                </Turning>
              </Side>
            </Cut>
          ) : (
            // The other side is seen from behind.
            <Cut
              box={{ ...box, x: -box.x - box.width }}
              radius={radius}
              finer={2.5}
              turned={`translateZ(${-deep}px) rotateY(180deg)`}
              style={FACE}
            >
              <Side>
                <Rows side={CODEX} light={light} />
                <Sheen turn={turn - 180} />
              </Side>
            </Cut>
          )}
        </div>
      </Hung>
    </>
  );
}

/** Where the window hangs, and how large it is there. */
const Hung = ({ children }: { children: ReactNode }) => (
  <World>
    <Stand at={HANGS}>
      <div
        style={{
          transformStyle: "preserve-3d",
          transform: `scale3d(${scale}, ${scale}, ${scale})`,
        }}
      >
        {children}
      </div>
    </Stand>
  </World>
);

const DARK_GLASS = "#141417";
const FACE: CSSProperties = { backfaceVisibility: "hidden", background: DARK_GLASS };
const Side = ({ children }: { children: ReactNode }) => (
  <div style={{ position: "absolute", left: -width / 2, top: -height / 2, width, height }}>
    {children}
  </div>
);

/** The code block turns dark around the light that is on its last command. The command is the same on
 * both, letter for letter. */
function Turning(props: { code: Box; color: string; children: ReactNode }) {
  const { code, color, children } = props;
  const frame = useCurrentFrame();
  const go = ease(frame, DARK, 96);
  if (go > 0.995) return children;
  const { x, y } = versionAt("claude", 1);
  const at = { x: x + width / 2, y: y + height / 2 };
  return (
    <>
      <div style={{ position: "absolute", inset: 0, background: PAPER }} />
      <div
        style={{
          position: "absolute",
          left: CODE.x + width / 2,
          top: CODE.y + height / 2,
          width: code.width * RASTER,
          height: code.height * RASTER,
          borderRadius: 8 * RASTER,
          overflow: "hidden",
          transformOrigin: "0 0",
          transform: `scale(${1 / RASTER / scale})`,
        }}
      >
        <Picture file="v1.4.0" box={code} />
        <Hairline />
      </div>
      <div style={{ ...disc(at), background: color, mixBlendMode: "multiply" }} />
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: DARK_GLASS,
          clipPath: `circle(${mix(LIGHT / 2 - 2, 1500, go)}px at ${at.x}px ${at.y}px)`,
        }}
      >
        {children}
      </div>
    </>
  );
}

/** A window of light that goes over the glass while it turns. */
const Sheen = ({ turn }: { turn: number }) => (
  <div
    style={{
      position: "absolute",
      inset: 0,
      background: `linear-gradient(100deg, transparent ${30 + 1.6 * turn}%, rgb(255 246 222 / ${Math.min(0.13, 0.004 * Math.abs(turn))}) ${50 + 1.6 * turn}%, transparent ${70 + 1.6 * turn}%)`,
    }}
  />
);
