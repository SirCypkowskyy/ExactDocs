// The letters of the promotional film as curves (intro-type.py), at any width and weight. A letter
// that changes in every frame, or moves slowly, would go in steps if the browser set it.
import type { Box } from "./recording.ts";

interface Outlines {
  em: number;
  high: number;
  widths: number[];
  weights: number[];
  letters: Record<string, { ops: string; at: number[][]; wide: number[] }>;
  kerns: Record<string, number[]>;
}
export interface Look {
  wdth: number;
  wght: number;
}
let font: Outlines;
/** The film sets it before it draws anything. */
export const setType = (outlines: Outlines) => {
  font = outlines;
};
/** How high a capital is, for letters of size 1. */
export const high = () => font.high / font.em;

/** How far `value` is between two of `stops`: the first of them, and the part of the way. */
function between(stops: number[], value: number): [number, number] {
  const last = stops.length - 2;
  const found = stops.findIndex((stop, i) => i <= last && value < stops[i + 1]);
  const i = found < 0 ? last : found;
  const part = (value - stops[i]) / (stops[i + 1] - stops[i]);
  return [i, Math.min(1, Math.max(0, part))];
}

/** The four places of the grid around a look, and how much each one counts. */
function corners({ wdth, wght }: Look): [number, number][] {
  const [w, across] = between(font.widths, wdth);
  const [g, along] = between(font.weights, wght);
  const spot = (i: number, k: number) => i * font.weights.length + k;
  return [
    [spot(w, g), (1 - across) * (1 - along)],
    [spot(w, g + 1), (1 - across) * along],
    [spot(w + 1, g), across * (1 - along)],
    [spot(w + 1, g + 1), across * along],
  ];
}
const sum = (values: number[], places: [number, number][]) =>
  places.reduce((total, [i, much]) => total + values[i] * much, 0);

const POINTS: Record<string, number> = { M: 1, L: 1, Q: 2, C: 3, Z: 0 };

export interface Letter {
  letter: string;
  /** Its left edge and its width, from the start of the line. */
  x: number;
  wide: number;
  /** Its curve, from its own left edge and the foot of the line. */
  d: string;
}
/** `text` as wide and heavy as `look` says, letter by letter. `tight` is a part of the size. */
export function line(text: string, size: number, look: (i: number) => Look, tight = -0.015) {
  const scale = size / font.em;
  let x = 0;
  const letters: Letter[] = [...text].map((letter, i) => {
    const places = corners(look(i));
    const { ops, at, wide } = font.letters[letter];
    let k = 0;
    const value = () => at.length && places.reduce((all, [j, much]) => all + at[j][k] * much, 0);
    const next = (sign: 1 | -1) => {
      const result = (sign * scale * value()).toFixed(2);
      k += 1;
      return result;
    };
    const curve = [...ops].map(
      (op) => op + Array.from({ length: POINTS[op] }, () => `${next(1)} ${next(-1)}`).join(" "),
    );
    const own = sum(wide, places) * scale;
    const kern = font.kerns[letter + text[i + 1]];
    const placed = { letter, x, wide: own, d: curve.join("") };
    x += own + (kern ? sum(kern, places) * scale : 0) + tight * size;
    return placed;
  });
  return { letters, wide: x - tight * size };
}

export const wide = (text: string, size: number, look: Look) => line(text, size, () => look).wide;

/** The size at which `text` is as wide as `room`. */
export const fitting = (text: string, room: number, look: Look) => room / wide(text, 1, look);

/** The film's own looks: what is said, and what is as large as the frame. */
export const SAID: Look = { wdth: 100, wght: 720 };
export const HUGE: Look = { wdth: 128, wght: 860 };
/** Where letters come from: as narrow as the font goes. */
export const NARROW: Look = { wdth: 50, wght: 500 };

export const blend = (from: Look, to: Look, go: number): Look => ({
  wdth: from.wdth + (to.wdth - from.wdth) * go,
  wght: from.wght + (to.wght - from.wght) * go,
});

/** The box of what is drawn of a letter with its left end and foot at x, y. */
export function inkOf({ d }: Letter, x: number, y: number): Box {
  const all = (d.match(/-?[\d.]+/g) ?? []).map(Number);
  const [xs, ys] = [0, 1].map((side) => all.filter((_, i) => i % 2 === side));
  const [left, top] = [Math.min(...xs), Math.min(...ys)];
  return { x: x + left, y: y + top, width: Math.max(...xs) - left, height: Math.max(...ys) - top };
}
