// The letters of the promotional film as curves (intro-type.py), at any weight. A letter that moves
// slowly would go in steps if the browser set it.
import type { Box } from "./recording.ts";

interface Outlines {
  em: number;
  high: number;
  weights: number[];
  letters: Record<string, { ops: string; at: number[][]; wide: number[] }>;
  kerns: Record<string, number[]>;
}
let font: Outlines;
/** The film sets it before it draws anything. */
export const setType = (outlines: Outlines) => {
  font = outlines;
};

/** The two weights of the font around `weight`, and how much each one counts. */
function around(weight: number): [number, number][] {
  const { weights } = font;
  const i = Math.max(
    0,
    weights.findLastIndex((stop, k) => k < weights.length - 1 && weight >= stop),
  );
  const part = Math.min(1, Math.max(0, (weight - weights[i]) / (weights[i + 1] - weights[i])));
  return [
    [i, 1 - part],
    [i + 1, part],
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
/** What the film says, in the app's own face as it is: only its place, its colour and when it comes
 * change. */
export const WEIGHT = 680;
/** The letters are so much closer than in the font, as a part of their size. */
const TIGHT = -0.02;
/** `text` letter by letter. */
export function line(text: string, size: number, weight = WEIGHT) {
  const scale = size / font.em;
  const places = around(weight);
  let x = 0;
  const letters: Letter[] = [...text].map((letter, i) => {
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
    x += own + (kern ? sum(kern, places) * scale : 0) + TIGHT * size;
    return placed;
  });
  return { letters, wide: x - TIGHT * size };
}

/** The size at which `text` is as wide as `room`. */
export const fitting = (text: string, room: number) => room / line(text, 1).wide;

/** The box of what is drawn of a letter with its left end and foot at x, y. */
export function inkOf({ d }: Letter, x: number, y: number): Box {
  const all = (d.match(/-?[\d.]+/g) ?? []).map(Number);
  const [xs, ys] = [0, 1].map((side) => all.filter((_, i) => i % 2 === side));
  const [left, top] = [Math.min(...xs), Math.min(...ys)];
  return { x: x + left, y: y + top, width: Math.max(...xs) - left, height: Math.max(...ys) - top };
}
