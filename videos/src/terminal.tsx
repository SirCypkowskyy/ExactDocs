// A terminal drawn as text: the lines a program wrote (e2e/capture.ts), in a panel of their size.
import { Easing, interpolate, interpolateColors, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { DIM, litAt, type Stop, Surface } from "./light.tsx";
import type { Box, Line } from "./recording.ts";
import { Sound } from "./sound.tsx";
import { colored, SYNTAX } from "./syntax.ts";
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

/** `lines` in a panel. With `presses` they are typed, lines after the command (`typed` lines) are
 * there from frame `answered`, and the panel grows with them. Commands are in colour, output isn't. Without `stops` all of it is lit. */
export function Terminal(props: {
  panel: Panel;
  lines: Line[];
  typed?: number;
  presses?: Press[];
  answered?: number;
  cursor?: boolean;
  stops?: Stop[];
}) {
  const { panel, lines, typed = 0, presses, answered = 0, cursor = false, stops } = props;
  const frame = useCurrentFrame();
  let left = presses
    ? presses.filter((press) => press.at <= frame).reduce((sum, press) => sum + press.letters, 0)
    : Number.POSITIVE_INFINITY;
  let enters = presses
    ? presses.filter((press) => press.enter && press.at <= frame).length
    : Number.POSITIVE_INFINITY;
  let end = { row: 0, column: 2 };
  const commands = colored(lines.map((line, row) => ({ ...line, code: line.code || row < typed })));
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
  // A row is there when its Enter is pressed, and the panel makes room for it just before.
  const starts = presses
    ? [...presses.filter((press) => press.enter).map(({ at }) => at), ...lines.slice(typed).map(() => answered)]
    : [];
  const grown = starts.map((at) =>
    interpolate(frame, [at - 7, at + 5], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.bezier(0.23, 1, 0.32, 1),
    }),
  );
  const rows = presses ? 1 + grown.reduce((sum, row) => sum + row, 0) : lines.length;
  const lit = (row: number) =>
    stops ? litAt(stops, frame, { ...cellsAt(panel, row, 0, 1), x: panel.x, width: panel.width }) : 1;
  const at = cellsAt(panel, end.row, end.column, end.column + 1);
  return (
    <Surface box={panelBox(panel, rows)} stops={stops}>
      {shown.map((text, row) => (
        <div
          key={lines[row].text + String(row)}
          data-role="text"
          style={{
            position: "absolute",
            left: panel.x + insetOf(panel),
            top: panel.y + PADDING + row * panel.leading,
            font: `400 ${panel.size}px/${panel.leading}px ${MONO}`,
            fontWeight: 400 + 110 * lit(row),
            fontVariantLigatures: "none",
            whiteSpace: "pre",
            color: interpolateColors(lit(row), [0, 1], ["#f3f1ec", "#fff5dc"]),
            opacity: DIM + (1 - DIM) * lit(row),
          }}
        >
          {/* A letter has the colour of its whole word as soon as it is typed. */}
          {commands[row].map(({ role, from, text: word }) => (
            <span key={from} style={{ color: role && SYNTAX[role] }}>
              {text.slice(from, from + word.length)}
            </span>
          ))}
        </div>
      ))}
      {cursor && (
        <div
          style={{
            position: "absolute",
            left: at.x + 2,
            top: at.y + (panel.leading - panel.size * 1.24) / 2,
            width: panel.size * 0.54,
            height: panel.size * 1.24,
            borderRadius: 3,
            background: interpolateColors(lit(end.row), [0, 1], ["#6b6b73", "#f5c542"]),
          }}
        />
      )}
    </Surface>
  );
}
