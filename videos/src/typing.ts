// How the text of a terminal is typed.
import type { Line } from "./recording.ts";

/** One press of a hand on the keys: the letters it adds, and the frame they are there. */
export interface Press {
  at: number;
  letters: number;
  enter: boolean;
}
export const PROMPT = /^[$>❯] /; // the program writes it

/** The command in `lines`, typed in `duration` frames: in short runs of letters, with a longer
 * breath where a word or a line ends. A run has up to `most` letters. */
export function typing(lines: Line[], from: number, duration: number, most = 6): Press[] {
  const presses: { letters: number; weight: number; enter: boolean }[] = [];
  for (const [row, { text }] of lines.entries()) {
    const typed = text.replace(PROMPT, "");
    for (const word of typed.match(/\s*\S+/g) ?? []) {
      let rest = word.length;
      for (let i = presses.length; rest > 0; i++) {
        const letters = rest <= most ? rest : Math.max(1, most - 2 + ((i * 7) % 3));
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
