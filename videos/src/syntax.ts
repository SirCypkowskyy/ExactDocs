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
/** A program and its subcommand in the light theme, for the promotional film. */
export const PROGRAM = "oklch(0.47 0.12 25)";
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
        return {
          ...token,
          text: token.text.slice(first - token.from, end - token.from),
          from: first - start,
        };
      }),
  );
}

/** The rows of a shell: its commands in colour, what they answer plain. */
export const shell = (lines: Line[]) =>
  colored(lines.map((line) => ({ ...line, code: /^[$>] /.test(line.text) })));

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
      tokens.push({
        text: piece,
        from: prompt.length + index,
        role: piece.trim() ? roleOf(piece) : undefined,
      });
    }
    return tokens;
  });
}

/** `text` in the colour `base`, what `pattern` finds in it in the colour `roleOf` it. */
function painted(
  text: string,
  pattern: RegExp,
  roleOf: (piece: string) => Role | undefined,
  base?: Role,
): Token[] {
  const tokens: Token[] = [];
  let end = 0;
  for (const { 0: piece, index } of text.matchAll(pattern)) {
    if (index > end) tokens.push({ text: text.slice(end, index), from: end, role: base });
    tokens.push({ text: piece, from: index, role: roleOf(piece) });
    end = index + piece.length;
  }
  return [...tokens, { text: text.slice(end), from: end, role: base }];
}

/** The rows of a session with Claude Code: a call of a tool has its names and strings in colour,
 * its result steps back, and the commands in both are coloured as in a shell. */
export function chat(lines: Line[]): Token[][] {
  let part: "question" | "call" | "result" | "answer" = "question";
  let open = false; // a string goes on in the next row
  return lines.map(({ text }) => {
    if (/^❯/.test(text)) part = "question";
    else if (/^⏺ exactdocs - /.test(text)) part = "call";
    else if (/^ +⎿/.test(text)) part = "result";
    else if (/^[⏺✻]/.test(text)) part = "answer";
    if (/^(\$| +docker) /.test(text)) return colored([{ text, code: true }])[0];
    if (part === "question") return painted(text, /^❯/g, () => "comment");
    if (part === "call") {
      const strings = open ? /^[^"]*("|$)|"[^"]*("|$)/g : /^⏺|exactdocs - [^(]+|\w+:|"[^"]*("|$)/g;
      if ((text.split('"').length - 1) % 2) open = !open;
      return painted(text, strings, (piece) =>
        piece === "⏺"
          ? "string"
          : /^exactdocs/.test(piece)
            ? "keyword"
            : /^\w+:$/.test(piece)
              ? "type"
              : "string",
      );
    }
    if (part === "result")
      return painted(
        text,
        /⎿|https:\S+|^ +[0-9a-f]+\/docs\S+|succeeded/g,
        (piece) => (piece === "⎿" ? "comment" : "string"),
        "comment",
      );
    return painted(
      text,
      /^⏺|^✻.*|^ {2}v[\d.]+$|(File|Commit):|https:\S+|^ +\/?[0-9a-f]+\/docs\S+/g,
      (piece) =>
        /^✻/.test(piece)
          ? "comment"
          : piece === "⏺"
            ? undefined
            : /^ +v/.test(piece)
              ? "title"
              : /:$/.test(piece)
                ? "type"
                : "string",
    );
  });
}

/** The rows of a JSON file. */
export const json = (lines: Line[]): Token[][] =>
  lines.map(({ text }) =>
    painted(
      text,
      /"[^"]*"(?=:)|"[^"]*"/g,
      (piece) => (text.includes(`${piece}:`) ? "keyword" : "string"),
      "comment",
    ),
  );
