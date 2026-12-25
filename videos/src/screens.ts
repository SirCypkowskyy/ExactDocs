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
  rows: Record<number, Run[]>;
  /** Where the terminal's own cursor is, if the program shows it. */
  cursor?: [column: number, row: number];
}
export interface Out {
  row: number;
  column: number;
  until: number;
}
export interface Screens {
  columns: number;
  rows: number;
  /** Not in this copy: what is right of `column` in `row` until then. The film's frame may not show
   * that place (intro.test.ts). */
  out?: Out;
  pictures: Picture[];
}

/** The letters of a row. */
export const textOf = (runs: Run[]) => runs.map(({ text }) => text).join("");

/** The rows on screen `at` milliseconds after the start. */
export function screenAt({ rows, pictures }: Screens, at: number) {
  const screen: Run[][] = Array.from({ length: rows }, () => []);
  let cursor: Picture["cursor"];
  for (const picture of pictures) {
    if (picture.at > at) break;
    for (const [row, runs] of Object.entries(picture.rows)) screen[Number(row)] = runs;
    cursor = picture.cursor;
  }
  return { screen, cursor };
}
