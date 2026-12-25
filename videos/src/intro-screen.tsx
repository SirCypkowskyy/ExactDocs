// The recorded terminal of an agent in the promotional film. Its cells are the ones xterm.js had
// (e2e/replay.ts): this only draws them, as large as the camera is near.
import { useLayoutEffect, useRef } from "react";
import { MONO } from "./assets.ts";
import { TALL } from "./intro-cells.ts";
import type { Box } from "./recording.ts";
import { type Run, type Screens, screenAt, textOf } from "./screens.ts";

/** Of the terminal the sessions were recorded in (e2e/terminal.ts). */
export const GLASS = "#141417";
const LETTERS = "#f3f1ec";
const FONT = `${MONO.split(",")[0]}, Menlo, monospace`;

let mono: { em: number; letters: Record<string, string[]> };
const curves = new Map<string, Path2D>();
export const setMono = (outlines: typeof mono) => {
  mono = outlines;
};
/** A letter as curves: a canvas puts text on quarters of a pixel, so it would tremble under the camera. */
function write(
  to: CanvasRenderingContext2D,
  letter: string,
  bold: boolean,
  x: number,
  foot: number,
  cell: number,
) {
  const outline = mono.letters[letter]?.[Number(bold)];
  if (outline === undefined) {
    // A sign that is not in the font.
    to.font = `${bold ? 700 : 400} ${cell / 0.6}px ${FONT}`;
    to.fillText(letter, x, foot);
    return;
  }
  const key = `${letter}${bold}`;
  const curve = curves.get(key) ?? new Path2D(outline);
  curves.set(key, curve);
  const size = cell / 0.6 / mono.em;
  to.save();
  to.translate(x, foot);
  to.scale(size, -size);
  to.fill(curve);
  to.restore();
}

type Rect = readonly [x: number, y: number, width: number, height: number];
/** The letters that are pieces of a cell, in parts of it. A terminal draws them itself, so that they
 * meet. */
const quarters: Record<string, number> = {
  "▘": 1,
  "▝": 2,
  "▖": 4,
  "▗": 8,
  "▛": 7,
  "▜": 11,
  "▙": 13,
  "▟": 14,
  "▚": 9,
  "▞": 6,
};
function blocks(letter: string): Rect[] | undefined {
  const code = letter.charCodeAt(0);
  if (letter === "▀") return [[0, 0, 1, 0.5]];
  if (letter === "▐") return [[0.5, 0, 0.5, 1]];
  if (code >= 0x2581 && code <= 0x2588) {
    const part = (code - 0x2580) / 8;
    return [[0, 1 - part, 1, part]];
  }
  if (code >= 0x2589 && code <= 0x258f) return [[0, 0, (0x2590 - code) / 8, 1]];
  if (letter === "─") return [[0, 0.48, 1, 0.035]];
  const four = quarters[letter];
  if (!four) return undefined;
  return ([1, 2, 4, 8] as const).flatMap((bit, i): Rect[] =>
    four & bit ? [[(i % 2) / 2, i < 2 ? 0 : 0.5, 0.5, 0.5]] : [],
  );
}

function paint(to: CanvasRenderingContext2D, runs: Run[], y: number, cell: number) {
  const row = cell * TALL;
  let x = 0;
  for (const { text, cells, color = LETTERS, back, bold = false, dim, underline } of runs) {
    if (back) {
      to.fillStyle = back;
      to.fillRect(x, y, cells * cell, row + 0.5);
    }
    to.fillStyle = color;
    to.globalAlpha = dim ? 0.5 : 1;
    const letters = cells === 1 ? [text] : [...text];
    for (const [i, letter] of letters.entries()) {
      const left = x + i * cell;
      const pieces = blocks(letter);
      if (pieces) {
        for (const [a, b, w, h] of pieces)
          to.fillRect(left + a * cell, y + b * row, w * cell + 0.3, h * row + 0.3);
      } else if (letter !== " ") write(to, letter, bold, left, y + 0.72 * row, cell);
    }
    if (underline) {
      to.strokeStyle = color;
      to.lineWidth = cell / 12;
      to.setLineDash([cell * 0.42, cell * 0.25]);
      to.beginPath();
      to.moveTo(x, y + 0.88 * row);
      to.lineTo(x + cells * cell, y + 0.88 * row);
      to.stroke();
    }
    to.globalAlpha = 1;
    x += cells * cell;
  }
}

/** What of the screen is in `view`, a box of the frame. Its first cell is at `x`, `y` of the frame, and
 * a cell is `cell` pixels wide there. */
export function Screen(props: {
  screens: Screens;
  at: number;
  x: number;
  y: number;
  cell: number;
  view: Box;
}) {
  const { screens, at, x, y, cell, view } = props;
  const canvas = useRef<HTMLCanvasElement>(null);
  const left = Math.floor(view.x);
  const top = Math.floor(view.y);
  const width = Math.max(1, Math.ceil(view.x + view.width) - left);
  const height = Math.max(1, Math.ceil(view.y + view.height) - top);
  useLayoutEffect(() => {
    const to = canvas.current?.getContext("2d");
    if (!to) return;
    to.setTransform(1, 0, 0, 1, 0, 0);
    to.clearRect(0, 0, width, height);
    to.textRendering = "geometricPrecision"; // letters between two pixels, or they tremble
    to.fontKerning = "none";
    to.translate(x - left, y - top);
    const { screen, cursor } = screenAt(screens, at);
    for (const [row, runs] of screen.entries()) paint(to, runs, row * cell * TALL, cell);
    if (cursor) {
      const [column, row] = cursor;
      const y = row * cell * TALL;
      to.fillStyle = LETTERS;
      to.fillRect(column * cell, y, cell, cell * TALL);
      // The letter under it has the colour of the glass.
      const letter = textOf(screen[row])[column];
      if (letter?.trim()) {
        to.fillStyle = GLASS;
        write(to, letter, false, column * cell, y + 0.72 * cell * TALL, cell);
      }
    }
  });
  return (
    <canvas
      ref={canvas}
      width={width}
      height={height}
      style={{ position: "absolute", left, top, width, height }}
    />
  );
}
