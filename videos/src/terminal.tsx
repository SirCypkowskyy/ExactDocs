// A terminal drawn as text: the lines a program wrote (e2e/capture.ts), in a panel of their size.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import type { Box, Line } from "./recording.ts";
import { Sound } from "./sound.tsx";
import { type Press, PROMPT } from "./typing.ts";

/** Where a terminal is, and how large its letters are. JetBrains Mono is 0.6 em wide. */
export interface Panel {
  x: number;
  y: number;
  width: number;
  size: number;
  leading: number;
  /** The space left and right of the text. */
  inset?: number;
}
const PADDING = 44; // above and below the text
const insetOf = ({ inset = 52 }: Panel) => inset;

/** Where letters `from` to `to` of line `row` are in the frame. */
export const cellsAt = (panel: Panel, row: number, from: number, to: number): Box => ({
  x: panel.x + insetOf(panel) + from * panel.size * 0.6,
  y: panel.y + PADDING + row * panel.leading,
  width: (to - from) * panel.size * 0.6,
  height: panel.leading,
});

/** The place of `text`, which has to be in one of `lines`. */
export function find(panel: Panel, lines: Line[], text: string): Box {
  const row = lines.findIndex((line) => line.text.includes(text));
  if (row < 0) throw new Error(`the terminal doesn't show ${text}`);
  const from = lines[row].text.indexOf(text);
  return cellsAt(panel, row, from, from + text.length);
}

export const panelBox = (panel: Panel, rows: number): Box => ({
  x: panel.x,
  y: panel.y,
  width: panel.width,
  height: rows * panel.leading + 2 * PADDING,
});

/** The sounds of `presses`: fewer and softer as a command goes on, so it doesn't rattle. */
export const Keys = ({ presses, line }: { presses: Press[]; line: string }) =>
  presses.map(({ at, enter }, i) =>
    enter || i < 8 || i % 2 === 0 ? (
      <Sound
        key={at}
        name={enter ? "enter" : `key-${(i * 3) % 8}`}
        at={at}
        line={line}
        softer={(enter ? 3 : 0) + Math.min(6, i / 4) + ((i * 5) % 4)}
      />
    ) : null,
  );

/** `lines` in a panel. With `presses` they are typed, and lines after the command (`typed` lines)
 * are there from frame `answered`. */
export function Terminal(props: {
  panel: Panel;
  lines: Line[];
  typed?: number;
  presses?: Press[];
  answered?: number;
  cursor?: boolean;
}) {
  const { panel, lines, typed = 0, presses, answered = 0, cursor = false } = props;
  const frame = useCurrentFrame();
  let left = presses
    ? presses.filter((press) => press.at <= frame).reduce((sum, press) => sum + press.letters, 0)
    : Number.POSITIVE_INFINITY;
  let enters = presses
    ? presses.filter((press) => press.enter && press.at <= frame).length
    : Number.POSITIVE_INFINITY;
  let end = { row: 0, column: 2 };
  const shown = lines.map(({ text }, row) => {
    if (row >= typed) {
      if (frame >= answered) end = { row, column: text.length };
      return frame >= answered ? text : "";
    }
    if (row > 0 && enters-- <= 0) return "";
    const prompt = text.match(PROMPT)?.[0] ?? "";
    const now = prompt + text.slice(prompt.length, prompt.length + left);
    left = Math.max(0, left - (text.length - prompt.length));
    end = { row, column: now.length };
    return now;
  });
  const box = panelBox(panel, lines.length);
  const at = cellsAt(panel, end.row, end.column, end.column + 1);
  return (
    <AbsoluteFill>
      <div
        data-role="object"
        style={{
          position: "absolute",
          left: box.x,
          top: box.y,
          width: box.width,
          height: box.height,
          boxSizing: "border-box",
          padding: `${PADDING}px ${insetOf(panel)}px`,
          borderRadius: 14,
          border: "1px solid #2a2a30",
          background: "#17171a",
          color: "#f3f1ec",
          font: `400 ${panel.size}px/${panel.leading}px ${MONO}`,
          fontVariantLigatures: "none",
          whiteSpace: "pre",
        }}
      >
        {shown.map((text, row) => (
          <div key={lines[row].text + String(row)} style={{ height: panel.leading }}>
            <span data-role="text">{text}</span>
          </div>
        ))}
      </div>
      {cursor && (
        <div
          style={{
            position: "absolute",
            left: at.x + 2,
            top: at.y + (panel.leading - panel.size * 1.24) / 2,
            width: panel.size * 0.54,
            height: panel.size * 1.24,
            borderRadius: 3,
            background: "#f5c542",
          }}
        />
      )}
    </AbsoluteFill>
  );
}
