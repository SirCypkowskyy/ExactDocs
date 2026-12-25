// The window of the two agents in the promotional film: Claude Code on one side, Codex on the other,
// each as it was recorded. Around it, on the ground, is which part of an answer is of which version.
import type { ReactNode } from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { useScreens } from "./assets.ts";
import {
  type Agent,
  clockOf,
  PARTS,
  PLAN,
  plateOf,
  rowAt,
  type View,
  viewOf,
  windowTurn,
} from "./intro-camera.ts";
import { TALL } from "./intro-cells.ts";
import { LANDED, stopAt } from "./intro-end.tsx";
import { Frame, Rolling } from "./intro-letters.tsx";
import { INK } from "./intro-look.ts";
import { Edge } from "./intro-parts.tsx";
import { GLASS, Screen } from "./intro-screen.tsx";
import { PERSPECTIVE } from "./intro-space.ts";
import { BACK, CLOSE, CODEX_BACK, DARK, ease, FLIP, mix, within } from "./intro-time.ts";
import { blend, HUGE, type Look, wide } from "./intro-type.ts";
import type { Box } from "./recording.ts";
import type { Screens } from "./screens.ts";

const DEEP = 26;
/** The cursor of Codex when it has answered: the window closes around it, and goes on to be the full
 * stop of the last line. */
const CURSOR = [2, 24];
export function cursorAt(frame: number): Box {
  const { x, y, cell } = viewOf("codex", frame);
  return {
    x: x + CURSOR[0] * cell,
    y: y + CURSOR[1] * cell * TALL,
    width: cell,
    height: cell * TALL,
  };
}
const closing = (frame: number) => ease(frame, CLOSE, 34);
const landing = (frame: number) => ease(frame, CLOSE + 16, 40);
const between = (from: Box, to: Box, go: number): Box => ({
  x: mix(from.x, to.x, go),
  y: mix(from.y, to.y, go),
  width: mix(from.width, to.width, go),
  height: mix(from.height, to.height, go),
});

interface Side {
  screens: Screens;
  box: Box;
  /** Where its cells are, if the window isn't where the camera has it. */
  view?: View;
  /** Also what is outside of the frame: it comes in when the window turns. */
  whole?: boolean;
}
/** The glass and what is on it, without the space around it. */
function Glass({ agent, screens, box, view, whole }: Side & { agent: Agent }) {
  const frame = useCurrentFrame();
  const { x, y, cell } = view ?? viewOf(agent, frame);
  const [left, top] = whole ? [box.x, box.y] : [Math.max(0, box.x), Math.max(0, box.y)];
  const seen = {
    x: left,
    y: top,
    width: (whole ? box.x + box.width : Math.min(1920, box.x + box.width)) - left,
    height: (whole ? box.y + box.height : Math.min(1080, box.y + box.height)) - top,
  };
  return (
    <div
      style={{
        position: "absolute",
        width: box.width,
        height: box.height,
        transform: `translate(${box.x}px, ${box.y}px)`,
        borderRadius: roundOf(box),
        overflow: "hidden",
        background: GLASS,
      }}
    >
      <div style={{ position: "absolute", transform: `translate(${-box.x}px, ${-box.y}px)` }}>
        <Screen screens={screens} at={clockOf(agent, frame)} {...{ x, y, cell }} view={seen} />
      </div>
    </div>
  );
}
/** A view that moves with its window from one box to another. */
const moved = ({ x, y, cell }: View, from: Box, to: Box): View => {
  const size = to.width / from.width;
  return { x: to.x + (x - from.x) * size, y: to.y + (y - from.y) * size, cell: cell * size };
};
const roundOf = (box: Box) => Math.min(box.x <= 0 && box.width >= 1920 ? 0 : 20, box.width / 2);

/** `block` is the box of the config in the frame: the terminal comes out of it. */
export function Agents({ block }: { block: Box }) {
  const frame = useCurrentFrame();
  const claude = useScreens("claude");
  const codex = useScreens("codex");
  if (!claude || !codex || frame < DARK || frame >= LANDED) return null;
  const { row, column, until } = claude.out ?? {};
  if (row !== PLAN.row || column !== PLAN.column || until !== PLAN.until)
    throw new Error(
      "The start screen of Claude Code has changed: look at what the film shows of it",
    );
  const turn = windowTurn(frame);
  const agent = turn < 90 ? "claude" : "codex";
  const [from, to] = [plateOf("claude", frame), plateOf("codex", frame)];
  const over = turn / 180;
  const plate = between(from, to, over);
  const go = closing(frame);
  const land = landing(frame);
  const box = go > 0 ? between(plate, between(cursorAt(frame), stopAt(frame), land), go) : plate;
  const middle = box.x + box.width / 2;
  if (frame < DARK + 70) {
    return (
      <Emerging block={block}>
        <Glass agent="claude" screens={claude} box={plate} />
      </Emerging>
    );
  }
  const cos = Math.abs(Math.cos((turn * Math.PI) / 180));
  const shade = (
    <div
      style={{
        position: "absolute",
        left: middle - (box.width * cos) / 2,
        top: box.y,
        width: box.width * cos,
        height: box.height,
        borderRadius: roundOf(box),
        translate: `0 ${34 * (1 - go)}px`,
        background: "rgb(40 34 14)",
        opacity: 0.42 * (1 - go),
        filter: "blur(38px)",
      }}
    />
  );
  if (turn < 0.05 || turn > 179.95) {
    return (
      <AbsoluteFill>
        {shade}
        {land < 0.5 && (
          <Glass agent={agent} screens={agent === "claude" ? claude : codex} box={box} />
        )}
        {land > 0 && (
          <Frame>
            <rect {...box} rx={mix(roundOf(box), 0, land)} fill={INK} opacity={within(5 * land)} />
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
            transform: `rotateY(${turn}deg)`,
          }}
        >
          <Edge box={box} deep={DEEP} radius={roundOf(box)} color="#33333a" side="#33333a" />
          <div style={{ position: "absolute", inset: 0, backfaceVisibility: "hidden" }}>
            <Glass
              agent="claude"
              screens={claude}
              box={box}
              view={moved(viewOf("claude", frame), from, box)}
              whole
            />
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
            <Glass
              agent="codex"
              screens={codex}
              box={box}
              view={moved(viewOf("codex", frame), to, box)}
              whole
            />
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

/** A dark strip goes over the config, from its left, and the terminal is on it. Then it is as large as
 * the frame. */
function Emerging({ block, children }: { block: Box; children: ReactNode }) {
  const frame = useCurrentFrame();
  const sweep = ease(frame, DARK, 30);
  const grown = ease(frame, DARK + 12, 44);
  const left = mix(block.x, -60, grown);
  const right = mix(block.x + block.width * sweep, 1980, grown);
  const top = mix(block.y, -60, grown);
  const bottom = mix(block.y + block.height, 1140, grown);
  return (
    <AbsoluteFill
      style={{
        clipPath: `inset(${top}px ${1920 - right}px ${1080 - bottom}px ${left}px round ${mix(17.6, 60, grown)}px)`,
      }}
    >
      {/* Its first line is in the corner of the config, and goes to the corner of the frame. */}
      <AbsoluteFill
        style={{ transform: `translate(${block.x * (1 - grown)}px, ${block.y * (1 - grown)}px)` }}
      >
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

const LABELS = ["1.3", "1.4"];
const QUIET: Look = { wdth: 72, wght: 420 };
/** On the ground beside the window: the two versions, and a line around the rows each one has. */
export function Beside() {
  const frame = useCurrentFrame();
  const agent: Agent = frame < FLIP + 40 ? "claude" : "codex";
  const at = agent === "claude" ? BACK : CODEX_BACK;
  if (frame < at || frame > CLOSE + 30) return null;
  const box = plateOf(agent, frame);
  const gone = ease(frame, agent === "claude" ? FLIP - 14 : CLOSE - 14, 30);
  const edge = box.x - 22;
  const size = agent === "claude" ? 104 : 200;
  return (
    <Frame>
      {PARTS[agent].map(([first, end], i) => {
        const starts = at + (agent === "claude" ? 30 : 66) + 16 * i;
        const [top, bottom] = [rowAt(agent, frame, first) + 4, rowAt(agent, frame, end) - 4];
        const middle = Math.max(top + 0.5 * size, (top + bottom) / 2);
        const drawn = within(ease(frame, starts, 40) - gone);
        const half = ((bottom - top) / 2) * drawn;
        const centre = (top + bottom) / 2;
        // The version that is read is heavy and wide, and the other one is not.
        const [turn, both] = [starts + 60 + (i ? 16 : 0), agent === "claude" ? 74 : 40];
        const read = i
          ? ease(frame, turn - 16 + both - 60, 40)
          : 1 - 0.9 * ease(frame, turn + both - 60, 40);
        const look = blend(QUIET, HUGE, read);
        const label = wide(LABELS[i], size, look);
        const x = Math.max(28, (edge - 24 - label) / 2);
        return (
          <g key={LABELS[i]}>
            {drawn > 0.002 && (
              <path
                d={`M ${edge + 14} ${centre - half} H ${edge} V ${centre + half} H ${edge + 14}`}
                fill="none"
                stroke={INK}
                strokeWidth={6}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            )}
            <Rolling
              text={LABELS[i]}
              x={x}
              foot={middle + 0.34 * size}
              size={size}
              look={look}
              up={(k) => ease(frame, starts + 6 + 3 * k, 34) - 1 + gone}
            />
          </g>
        );
      })}
    </Frame>
  );
}
