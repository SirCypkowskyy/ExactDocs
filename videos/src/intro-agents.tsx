// The window of the two agents in the promotional film: Claude Code on one side, Codex on the other,
// each as it was recorded. Beside it, on the ground, is which part is about which version.
import { AbsoluteFill, interpolateColors, useCurrentFrame } from "remotion";
import { useScreens } from "./assets.ts";
import {
  type Agent,
  CELL,
  clockOf,
  INSIDE,
  ROW,
  SETS,
  STANDS,
  topOf,
  windowTurn,
} from "./intro-camera.ts";
import { stopAt } from "./intro-end.tsx";
import { Frame, Rolling } from "./intro-letters.tsx";
import { LAMP, NEWER, PALE } from "./intro-look.ts";
import { Edge } from "./intro-parts.tsx";
import { GLASS, Screen } from "./intro-screen.tsx";
import { PERSPECTIVE } from "./intro-space.ts";
import { at, go, mix, over } from "./intro-time.ts";
import { line } from "./intro-type.ts";
import type { Box } from "./recording.ts";
import type { Screens } from "./screens.ts";

const DEEP = 26;
const ROUND = 20;

/** The glass and what is on it, `box` large. The lines keep their places when it closes. */
function Glass(props: { agent: Agent; screens: Screens; box: Box; round?: number }) {
  const { agent, screens, box, round = ROUND } = props;
  const frame = useCurrentFrame();
  const [left, top] = [INSIDE.x - box.x, INSIDE.y - box.y];
  return (
    <div
      style={{
        position: "absolute",
        width: box.width,
        height: box.height,
        transform: `translate(${box.x}px, ${box.y}px)`,
        borderRadius: round,
        overflow: "hidden",
        background: GLASS,
      }}
    >
      <Screen
        screens={screens}
        at={clockOf(agent, frame)}
        top={topOf(agent, frame)}
        cell={CELL}
        view={{ x: left, y: top, width: INSIDE.width, height: INSIDE.height }}
      />
    </div>
  );
}

export function Agents() {
  const frame = useCurrentFrame();
  const claude = useScreens("claude");
  const codex = useScreens("codex");
  if (!claude || !codex) return null;
  const turn = windowTurn(frame);
  /** It comes from further away, whole from its first frame. */
  const near = go(frame, "window");
  const close = go(frame, "closes");
  const stop = stopAt();
  const part = (name: keyof Box) => mix(STANDS[name], stop[name], close);
  const box: Box = { x: part("x"), y: part("y"), width: part("width"), height: part("height") };
  const middle = box.x + box.width / 2;
  // The full stop is round.
  const round = mix(ROUND, stop.width / 2, close);
  // It steps back as it turns, so that its near edge stays in the picture.
  const back = (box.width / 2) * Math.sin((turn * Math.PI) / 180);
  const cos = Math.abs(Math.cos((turn * Math.PI) / 180));
  const shade = (
    <div
      style={{
        position: "absolute",
        left: middle - (box.width * cos) / 2,
        top: box.y,
        width: box.width * cos,
        height: box.height,
        borderRadius: ROUND,
        translate: "0 26px",
        scale: PERSPECTIVE / (PERSPECTIVE + back),
        background: "#101a2c",
        opacity: 0.38 * (1 - close),
        filter: "blur(30px)",
      }}
    />
  );
  if (turn < 0.05 || turn > 179.95) {
    const agent = turn < 90 ? "claude" : "codex";
    return (
      <AbsoluteFill style={{ scale: mix(0.6, 1, near), opacity: Math.min(1, 8 * near) }}>
        {shade}
        <Glass
          agent={agent}
          screens={agent === "claude" ? claude : codex}
          box={box}
          round={round}
        />
        {close > 0.5 && (
          // On its last way it is the full stop, in the colour of the words.
          <Frame>
            <rect
              {...box}
              rx={round}
              fill={interpolateColors(close, [0.6, 0.97], [GLASS, PALE])}
              opacity={Math.min(1, 6 * (close - 0.5))}
            />
          </Frame>
        )}
      </AbsoluteFill>
    );
  }
  // It turns around its own upright axis. Each side has its own terminal, drawn as large as it is.
  return (
    <AbsoluteFill>
      {shade}
      <AbsoluteFill style={{ perspective: PERSPECTIVE }}>
        <div
          style={{
            position: "absolute",
            width: 1920,
            height: 1080,
            transformStyle: "preserve-3d",
            transformOrigin: `${middle}px 540px ${-DEEP / 2}px`,
            transform: `translateZ(${-back}px) rotateY(${turn}deg)`,
          }}
        >
          <Edge box={box} deep={DEEP} radius={ROUND} color="#33333a" side="#33333a" />
          <div style={{ position: "absolute", inset: 0, backfaceVisibility: "hidden" }}>
            <Glass agent="claude" screens={claude} box={box} />
          </div>
          <div
            style={{
              position: "absolute",
              width: 1920,
              height: 1080,
              backfaceVisibility: "hidden",
              transformOrigin: `${middle}px 540px 0`,
              transform: `translateZ(${-DEEP}px) rotateY(180deg)`,
            }}
          >
            <Glass agent="codex" screens={codex} box={box} />
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

const LABELS = ["1.3", "1.4"];
const SIZE = 38;
const CHIP = { width: 78, height: 52 };
/** Both are there from the start and stay where they are: only the light goes from one to the other. */
const QUIET = "#5b90c8";

/** On the ground beside the window: a chip for each version, and a bracket around its lines. */
export function Beside() {
  const frame = useCurrentFrame();
  const set = SETS.find(({ comes, leaves }) => frame >= at(comes[0]) && frame < over(leaves));
  if (!set) return null;
  const edge = INSIDE.x - 40;
  const gone = go(frame, set.leaves);
  return (
    <Frame>
      {set.lines.map(([first, last], i) => {
        const comes = go(frame, set.comes[i]);
        const other = set.lit && go(frame, set.lit[1]);
        const lit = set.lit ? (i ? (other ?? 1) : go(frame, set.lit[0]) - (other ?? 0)) : 1;
        const colour = interpolateColors(lit, [0, 1], [QUIET, i ? NEWER : LAMP]);
        const [top, bottom] = [first, last + 1].map((row) => INSIDE.y + (row - set.top) * ROW);
        const middle = (top + bottom) / 2;
        const half = ((bottom - top) / 2 - 6) * comes;
        const x = (edge - 16 - CHIP.width) / 2;
        const { wide } = line(LABELS[i], SIZE);
        return (
          <g key={LABELS[i]} opacity={1 - gone} transform={`translate(${-60 * gone} 0)`}>
            <path
              d={`M ${edge + 12} ${middle - half} H ${edge} V ${middle + half} H ${edge + 12}`}
              fill="none"
              stroke={colour}
              strokeWidth={6}
              strokeLinejoin="round"
              strokeLinecap="round"
              opacity={Math.min(1, 8 * comes)}
            />
            <g transform={`translate(${-(x + CHIP.width + 20) * (1 - comes)} 0)`}>
              <rect x={x} y={middle - CHIP.height / 2} {...CHIP} rx={9} fill={colour} />
              <Rolling
                text={LABELS[i]}
                x={x + (CHIP.width - wide) / 2}
                foot={middle + 0.35 * SIZE}
                size={SIZE}
                up={() => 0}
              />
            </g>
          </g>
        );
      })}
    </Frame>
  );
}
