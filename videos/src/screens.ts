// What a terminal showed while a program ran in it (e2e/replay.ts): each picture has the rows that
// changed, with the colours the program gave its letters.

/** Letters of one look. `cells` is how many cells they take: a wide letter takes two. */
export interface Run {
  text: string;
  cells: number;
  /** CSS colours; none is the terminal's own. */
  color?: string;
  back?: string;
  bold?: true;
  dim?: true;
  italic?: true;
  underline?: true;
}
export interface Picture {
  /** In milliseconds from the start of the recording. */
  at: number;
  /** By the number of the line from the first one, also when that has left the screen. */
  rows: Record<number, Run[]>;
  /** Where the terminal's own cursor is, if the program shows it. */
  cursor?: [column: number, row: number];
}
export interface Screens {
  columns: number;
  rows: number;
  pictures: Picture[];
}

/** The letters of a row. */
export const textOf = (runs: Run[]) => runs.map(({ text }) => text).join("");

/** Every line the terminal has `at` milliseconds after the start, also what has left its screen. */
export function linesAt({ pictures }: Screens, at: number) {
  const lines: Record<number, Run[]> = {};
  let cursor: Picture["cursor"];
  for (const picture of pictures) {
    if (picture.at > at) break;
    Object.assign(lines, picture.rows);
    cursor = picture.cursor;
  }
  return { lines, cursor };
}
