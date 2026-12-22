// The colours of the commands in a terminal, one per kind of word. The app highlights code with
// highlight.js, whose bash grammar finds nothing in these commands, so they are cut here.
import type { Line } from "./recording.ts";
import { PROMPT } from "./typing.ts";

/** The app's roles in the dark theme, --hl-* in web/src/app/styles.css; videos.test.ts compares them. */
export const SYNTAX = {
  comment: "oklch(0.72 0.01 250)",
  keyword: "oklch(0.79 0.1 255)",
  string: "oklch(0.8 0.11 155)",
  title: "oklch(0.8 0.1 330)",
  type: "oklch(0.79 0.11 30)",
};
export type Role = keyof typeof SYNTAX;
/** A piece of a row from column `from`; without a role it has the colour of the text. */
export interface Token {
  text: string;
  from: number;
  role?: Role;
}

const PIECE = /\s+|\\$|"[^"]*"|'[^']*'|\$\w+|[<>|&;]+|[^\s"'$<>|&;]+/g;
/** Flags that take no value. shortcut: the ones in the videos; add others with their command. */
const ALONE = new Set(["-d", "--rm", "--new-token"]);

/** The pieces of each row, also of a line that the terminal folded, even inside a word. Commands are programs and subcommands (keyword), flags (type), their
 * values and strings (string), an image (title), and the prompt, `>` and `\` (comment). */
export function colored(lines: Line[]): Token[][] {
  const whole: Line[] = [];
  const places = lines.map((line) => {
    if (!line.folded) whole.push({ ...line, text: "" });
    const row = whole[whole.length - 1];
    const start = row.text.length;
    row.text += line.text;
    return { row: whole.length - 1, start, end: row.text.length };
  });
  const tokens = tokensOf(whole);
  return places.map(({ row, start, end }) =>
    tokens[row]
      .filter(({ from, text }) => from < end && from + text.length > start)
      .map((token) => {
        const first = Math.max(token.from, start);
        return { ...token, text: token.text.slice(first - token.from, end - token.from), from: first - start };
      }),
  );
}

function tokensOf(lines: Line[]): Token[][] {
  let words = true; // still the program and its subcommands
  let value = false; // the next word belongs to a flag or to `>`
  return lines.map(({ text, code }, row) => {
    if (!code) return [{ text, from: 0 }];
    if (!lines[row - 1]?.text.endsWith("\\")) [words, value] = [true, false];
    const prompt = text.match(PROMPT)?.[0] ?? "";
    const tokens: Token[] = prompt ? [{ text: prompt, from: 0, role: "comment" }] : [];
    const roleOf = (piece: string): Role | undefined => {
      if (piece === "\\") return "comment";
      if (/^[<>|&;]/.test(piece)) {
        value = /[<>]$/.test(piece);
        words = !value;
        return "comment";
      }
      if (piece.startsWith("$")) return undefined;
      if (/^["']/.test(piece)) return "string";
      if (piece.startsWith("-")) {
        [words, value] = [false, !ALONE.has(piece)];
        return "type";
      }
      if (value) {
        value = false;
        return "string";
      }
      if (/[/:]/.test(piece)) {
        words = false;
        return "title";
      }
      return words ? "keyword" : undefined;
    };
    for (const { 0: piece, index } of text.slice(prompt.length).matchAll(PIECE)) {
      tokens.push({ text: piece, from: prompt.length + index, role: piece.trim() ? roleOf(piece) : undefined });
    }
    return tokens;
  });
}
