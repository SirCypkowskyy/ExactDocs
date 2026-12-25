// Text that is typed in the promotional film. The light is its cursor: a bar while it types, and a dot
// on its way to the next line.
import { COMMAND, ease, mix, QUESTION } from "./intro-time.ts";
import { type Press, typing } from "./typing.ts";

export interface TypedLine {
  /** Where the cursor is after each letter, from none on, and the middle of the line. */
  stops: number[];
  y: number;
}

/** A press moves the cursor in this time, so at the pace of a hand it never stands still. */
const GLIDE = 11;

/** At the end of a line the hand waits for the cursor to land, and again on the next line. */
function withBreaths(presses: Press[]): Press[] {
  let late = 0;
  return presses.map((press) => {
    if (press.enter) late += 2 * BREATH;
    return { ...press, at: press.at + late - (press.enter ? BREATH : 0) };
  });
}
const BREATH = 6;

/** The question of the recorded sessions, word for word. */
export const QUESTION_LINES = [
  "How do I start the Acme Payments",
  "sandbox with Docker",
  "in v1.3.0, and in v1.4.0?",
];
/** It is typed as fast as it is read. */
export const QUESTION_PRESSES = withBreaths(
  typing(
    QUESTION_LINES.map((text) => ({ text })),
    QUESTION + 20,
    80,
    3,
  ),
);
/** The light has typed it all here. */
export const ASKED = QUESTION + 134;

export const COMMAND_LINE = "uvx exactdocs serve";
export const COMMAND_PRESSES = typing([{ text: COMMAND_LINE }], COMMAND, 58, 1);

/** The frame in which each letter of each line is typed. */
export function pressed(presses: Press[]): number[][] {
  const lines: number[][] = [[]];
  for (const { at, letters, enter } of presses) {
    if (enter) lines.push([]);
    else lines[lines.length - 1].push(...Array<number>(letters).fill(at));
  }
  return lines;
}

/** What of each of `lines` is there, as a place on it, and where the cursor is. `tall` is 1 for the
 * bar and 0 for the dot. */
export function typed(lines: TypedLine[], presses: Press[], frame: number) {
  const reached = lines.map(({ stops }) => stops[0]);
  const begins = lines.map(() => 0);
  let [line, letter] = [0, 0];
  for (const { at, letters, enter } of presses) {
    if (enter) {
      line += 1;
      letter = 0;
      begins[line] = at;
      continue;
    }
    const { stops } = lines[line];
    reached[line] += (stops[letter + letters] - stops[letter]) * ease(frame, at, GLIDE);
    letter += letters;
  }
  let [x, y, tall] = [reached[0], lines[0].y, 1];
  for (const [i, at] of begins.entries()) {
    if (!i) continue;
    const go = ease(frame, at - 5, 20);
    x = mix(x, reached[i], go);
    y = mix(y, lines[i].y, go);
    tall -= ease(frame, at - 6, 12) - ease(frame, at + 6, 12);
  }
  return { reached, x, y, tall };
}

/** The part of a line that is typed, as a mask: its edge is behind the cursor. */
export function typedMask(to: number, from: number): string {
  const behind = Math.min(10, to - from);
  return `linear-gradient(90deg, #000 ${to + behind - 9}px, transparent ${to + behind}px)`;
}
