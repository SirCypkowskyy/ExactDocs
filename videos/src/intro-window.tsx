// The window of the two agents in the promotional film: Claude Code on one side, Codex on the other.
// The rows are the ones their programs wrote (e2e/videos.ts).
import type { CSSProperties } from "react";
import { useCurrentFrame } from "remotion";
import { MONO, useTerminal, WORDS } from "./assets.ts";
import { INK } from "./intro-look.ts";
import { Edge, Shadow, Stand } from "./intro-parts.tsx";
import { type Point, WINDOW, windowTurn } from "./intro-space.ts";
import { AWAY, CLOSE, ease, mix } from "./intro-time.ts";
import type { Line } from "./recording.ts";
import { chat, codex, SYNTAX, type Token } from "./syntax.ts";

const LETTER = 16.6;
const LEFT = 64;
const HEAD = 62;

interface Side {
  name: string;
  session: string;
  /** The first row of the answer, and how many of its rows there is room for. */
  rows: [first: RegExp, count: number];
  /** The rows with the two commands, from the first row on. */
  commands: [older: number, newer: number];
  colors: (lines: Line[]) => Token[][];
  leading: number;
}
const CLAUDE: Side = {
  name: "Claude Code",
  session: "agent-session",
  rows: [/^ {2}v1\.3\.0$/, 13],
  commands: [3, 12],
  colors: (lines) => chat([{ text: "⏺" }, ...lines]).slice(1),
  leading: 50,
};
const CODEX: Side = {
  name: "Codex",
  session: "codex-session",
  rows: [/^• ## v1\.3\.0$/, 16],
  commands: [3, 15],
  colors: codex,
  leading: 42,
};
/** The letters of a command and its indent before the last one: `  docker run ... payments:1.` */
const BEFORE = 64;

const { width, height, deep } = WINDOW;
const top = (side: Side) => HEAD + (height - HEAD - side.rows[1] * side.leading) / 2;

/** The middle of the version in a command, from the middle of the window. */
export function versionAt(agent: "claude" | "codex", command: 0 | 1): Point {
  const side = agent === "claude" ? CLAUDE : CODEX;
  const x = LEFT + (BEFORE - 0.5) * LETTER - width / 2;
  const y = top(side) + (side.commands[command] + 0.5) * side.leading - height / 2;
  return agent === "claude" ? { x, y, z: 0 } : { x: -x, y, z: -deep };
}

export function AgentsWindow({ light }: { light: { row: number; there: number; color: string } }) {
  const frame = useCurrentFrame();
  /** At the end it closes into the light, and is gone when it is as small as that. */
  const away = 1 - ease(frame, CLOSE, 54);
  if (frame < AWAY || away < 0.05) return null;
  const turn = windowTurn(frame);
  const face: CSSProperties = {
    position: "absolute",
    left: -width / 2,
    top: -height / 2,
    width,
    height,
    borderRadius: 20,
    backfaceVisibility: "hidden",
    overflow: "hidden",
    background: "#141417",
    boxShadow: "inset 0 0 0 1.5px rgb(255 255 255 / 0.09)",
  };
  const box = { x: -width / 2, y: -height / 2, width, height };
  /** On the wall behind it is a shadow, as wide as the window is from there. */
  const across = Math.abs(Math.cos((turn * Math.PI) / 180)) * width * away;
  const shadow = { x: -across / 2, y: (-height / 2) * away, width: across, height: height * away };
  return (
    <>
      <Stand at={WINDOW}>
        <Shadow box={shadow} high={360} dark={0.34 * away * ease(frame, AWAY, 50)} />
      </Stand>
      <Stand at={WINDOW} turn={turn}>
        <div
          style={{ transformStyle: "preserve-3d", transform: `scale3d(${away}, ${away}, ${away})` }}
        >
          <Edge
            box={box}
            deep={deep}
            radius={20}
            color="#2b2b31"
            side="linear-gradient(#3a3a41, #6b5a2a 50%, #3a3a41)"
          />
          {turn < 100 ? (
            <div style={face}>
              <Rows side={CLAUDE} light={light} />
              <Sheen turn={turn} />
            </div>
          ) : (
            <div style={{ ...face, transform: `translateZ(${-deep}px) rotateY(180deg)` }}>
              <Rows side={CODEX} light={light} />
              <Sheen turn={turn - 180} />
            </div>
          )}
        </div>
      </Stand>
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

function Rows({
  side,
  light,
}: {
  side: Side;
  light: { row: number; there: number; color: string };
}) {
  const lines = useTerminal(side.session);
  if (!lines) return null;
  const first = lines.findLastIndex(({ text }) => side.rows[0].test(text));
  const own = lines.slice(first, first + side.rows[1]);
  const colors = side.colors(own);
  const rowY = (row: number) => top(side) + row * side.leading;
  const at = mix(side.commands[0], side.commands[1], light.row);
  const near = (row: number) =>
    side.commands.includes(row) ? light.there * Math.max(0, 1 - Math.abs(row - at)) : 0;
  return (
    <>
      <div
        style={{
          position: "absolute",
          inset: `0 0 auto 0`,
          height: HEAD,
          textAlign: "center",
          font: `600 27px/${HEAD}px ${WORDS}`,
          color: "#d9d6cf",
          background: "#1f1f24",
        }}
      >
        {side.name}
      </div>
      {light.there > 0 && (
        <div
          style={{
            position: "absolute",
            left: LEFT + (BEFORE - 0.5) * LETTER - 450,
            top: rowY(at) + side.leading / 2 - 450,
            width: 900,
            height: 900,
            background: `radial-gradient(closest-side, color-mix(in srgb, ${light.color} 20%, transparent), transparent)`,
            opacity: light.there,
          }}
        />
      )}
      {light.there > 0 && (
        <div
          style={{
            position: "absolute",
            left: LEFT + (BEFORE - 0.5) * LETTER - 36,
            top: rowY(at) + side.leading / 2 - 36,
            width: 72,
            height: 72,
            borderRadius: 36,
            background: light.color,
          }}
        />
      )}
      {own.map((_, row) => (
        <div
          key={row}
          style={{
            position: "absolute",
            left: LEFT,
            top: rowY(row),
            font: `400 ${LETTER / 0.6}px/${side.leading}px ${MONO}`,
            fontVariantLigatures: "none",
            whiteSpace: "pre",
            color: "#f3f1ec",
          }}
        >
          {colors[row].flatMap(({ role, from, text: word }) =>
            // The version is dark on the light, as print is.
            [
              word.slice(0, Math.max(0, BEFORE - 2 - from)),
              word.slice(Math.max(0, BEFORE - 2 - from)),
            ].map(
              (piece, i) =>
                piece && (
                  <span
                    key={`${from} ${i}`}
                    style={{
                      color:
                        i && near(row) > 0
                          ? `color-mix(in srgb, ${INK} ${100 * near(row)}%, ${role ? SYNTAX[role] : "#f3f1ec"})`
                          : role && SYNTAX[role],
                    }}
                  >
                    {piece}
                  </span>
                ),
            ),
          )}
        </div>
      ))}
    </>
  );
}
