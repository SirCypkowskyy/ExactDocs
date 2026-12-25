// What is on the glass of the agents' window in the promotional film: the rows Claude Code and Codex
// wrote (e2e/videos.ts), and the light on the version in a command.
import type { CSSProperties } from "react";
import { useCurrentFrame } from "remotion";
import { MONO, useTerminal, WORDS } from "./assets.ts";
import { INK } from "./intro-look.ts";
import { type Point, WINDOW } from "./intro-space.ts";
import { DARK, ease, mix } from "./intro-time.ts";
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
  /** Where its first row begins. In both windows the older command is at the same height, so it stays
   * there while the window turns. */
  top: number;
}
export const CLAUDE: Side = {
  name: "Claude Code",
  session: "agent-session",
  rows: [/^ {2}v1\.3\.0$/, 13],
  commands: [3, 12],
  colors: (lines) => chat([{ text: "⏺" }, ...lines]).slice(1),
  leading: 50,
  top: 121,
};
export const CODEX: Side = {
  name: "Codex",
  session: "codex-session",
  rows: [/^• ## v1\.3\.0$/, 16],
  commands: [3, 15],
  colors: codex,
  leading: 40,
  top: 156,
};
/** The letters of a command and its indent before the last one: `  docker run ... payments:1.` */
const BEFORE = 64;

const { width, height, deep } = WINDOW;

/** The middle of the version in a command, from the middle of the window. */
export function versionAt(agent: "claude" | "codex", command: 0 | 1): Point {
  const side = agent === "claude" ? CLAUDE : CODEX;
  const x = LEFT + (BEFORE - 0.5) * LETTER - width / 2;
  const y = side.top + (side.commands[command] + 0.5) * side.leading - height / 2;
  return agent === "claude" ? { x, y, z: 0 } : { x: -x, y, z: -deep };
}

export interface OnGlass {
  row: number;
  there: number;
  color: string;
}

/** How large the light is on the window. */
export const LIGHT = 72;
export const disc = ({ x, y }: { x: number; y: number }): CSSProperties => ({
  position: "absolute",
  left: x - LIGHT / 2,
  top: y - LIGHT / 2,
  width: LIGHT,
  height: LIGHT,
  borderRadius: LIGHT / 2,
});

/** The rows of Claude Code come from below, the nearest to the two commands first. Those stand still,
 * but for the space between them, which is smaller on the page. Each keeps its own layer, or its
 * letters would jump to the next pixels when it lands. */
function comes(frame: number, row: number): CSSProperties {
  const willChange = "transform";
  if (row > 10) {
    const above = row === 11 ? 5 * (1 - ease(frame, DARK + 10, 80)) : 0;
    return { translate: `0 ${above}px`, willChange };
  }
  const go = ease(frame, DARK + 12 + 5 * (10 - row), 60);
  return { translate: `0 ${46 * (1 - go)}px`, opacity: go, willChange };
}

export function Rows({ side, light }: { side: Side; light: OnGlass }) {
  const frame = useCurrentFrame();
  const lines = useTerminal(side.session);
  if (!lines) return null;
  const first = lines.findLastIndex(({ text }) => side.rows[0].test(text));
  const own = lines.slice(first, first + side.rows[1]);
  const colors = side.colors(own);
  const rowY = (row: number) => side.top + row * side.leading;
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
            ...disc({ x: LEFT + (BEFORE - 0.5) * LETTER, y: rowY(at) + side.leading / 2 }),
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
            ...(side === CLAUDE && comes(frame, row)),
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
