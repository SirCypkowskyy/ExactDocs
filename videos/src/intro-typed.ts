// Text that is typed in the promotional film, with a cursor in the colour of the lamp.
import { at, ease, MOVES } from "./intro-time.ts";
import { type Press, typing } from "./typing.ts";

export interface TypedLine {
  /** Where the cursor is after each letter, from none on, and the middle of the line. */
  stops: number[];
  y: number;
}
/** A press moves the cursor in this time, so at the pace of a hand it never stands still. */
const GLIDE = 11;

/** The question of the recorded sessions, word for word. */
export const QUESTION_LINES = [
  "How do I start the Acme Payments",
  "sandbox with Docker",
  "in v1.3.0, and in v1.4.0?",
];
const presses = (lines: string[], name: "asks" | "command", most: number) =>
  typing(
    lines.map((text) => ({ text })),
    at(name) + 4,
    MOVES[name][1] - GLIDE - 4,
    most,
  );
export const QUESTION_PRESSES = presses(QUESTION_LINES, "asks", 3);

export const COMMAND_LINE = "uvx exactdocs serve";
export const COMMAND_PRESSES = presses([COMMAND_LINE], "command", 1);

/** How far each of `lines` is there, and where the cursor is. */
export function typed(lines: TypedLine[], presses: Press[], frame: number) {
  const reached = lines.map(({ stops }) => stops[0]);
  let [line, letter, row] = [0, 0, 0];
  for (const { at, letters, enter } of presses) {
    if (enter) {
      line += 1;
      letter = 0;
      if (frame >= at) row = line;
      continue;
    }
    const { stops } = lines[line];
    reached[line] += (stops[letter + letters] - stops[letter]) * ease(frame, at, GLIDE);
    letter += letters;
  }
  return { reached, x: reached[row], y: lines[row].y };
}
