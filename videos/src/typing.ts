// How the text of a terminal is typed and folded.
import type { Line } from "./recording.ts";

/** One press of a hand on the keys: the letters it adds, and the frame they are there. */
export interface Press {
  at: number;
  letters: number;
  enter: boolean;
}
export const PROMPT = /^[$>] /; // the shell writes it

/** The command in `lines`, typed in `duration` frames: in short runs of letters, with a longer
 * breath where a word or a line ends. */
export function typing(lines: Line[], from: number, duration: number): Press[] {
  const presses: { letters: number; weight: number; enter: boolean }[] = [];
  for (const [row, { text }] of lines.entries()) {
    const typed = text.replace(PROMPT, "");
    for (const word of typed.match(/\s*\S+/g) ?? []) {
      let rest = word.length;
      for (let i = presses.length; rest > 0; i++) {
        const letters = rest <= 6 ? rest : 4 + ((i * 7) % 3);
        rest -= letters;
        presses.push({ letters, weight: rest ? 0.7 : 1.2, enter: false });
      }
    }
    if (row < lines.length - 1) presses.push({ letters: 0, weight: 0.8, enter: true });
  }
  const total = presses.reduce((sum, press) => sum + press.weight, 0);
  let passed = 0;
  return presses.map(({ letters, weight, enter }) => {
    const at = Math.round(from + (passed * duration) / total);
    passed += weight;
    return { at, letters, enter };
  });
}

/** A line folded at spaces into rows of `columns`; what is in brackets stays together. */
export function wrap(text: string, columns: number): Line[] {
  const rows: string[] = [""];
  for (const word of text.split(/ (?![^(]*\))/)) {
    const row = rows[rows.length - 1];
    if (row && row.length + 1 + word.length > columns) rows.push(word);
    else rows[rows.length - 1] = row ? `${row} ${word}` : word;
  }
  return rows.map((text, i) => (i ? { text, folded: true } : { text }));
}
