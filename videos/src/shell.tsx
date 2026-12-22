// A terminal that fills the picture: the lines a program wrote (e2e/capture.ts), drawn as text.
import { useCurrentFrame } from "remotion";
import { MONO, useTerminal } from "./assets.ts";
import { PICTURE } from "./camera.ts";
import type { Line } from "./recording.ts";
import { quiet } from "./scenes.ts";
import { Sound } from "./sound.tsx";
import { SYNTAX, type Token } from "./syntax.ts";
import { type Press, PROMPT, typing } from "./typing.ts";

/** What comes next in the terminal from frame `at` on: `rows` lines, at once, printed `over` so many
 * frames, or `typed` in them. An Enter after the last letter is heard, unless the line goes `on`. */
export interface Step {
  at: number;
  rows: number;
  typed?: number;
  over?: number;
  on?: boolean;
}
/** `text` in `row` is selected from frame `at` to `to`. */
export interface Mark {
  at: number;
  to: number;
  row: number;
  text: string;
}
const PADDING = { x: 72, y: 60 };

/** What the terminal shows at `frame`: its rows so far, and where the cursor is. */
function shownAt(lines: Line[], steps: Step[], frame: number) {
  const rows: string[] = [];
  let first = 0;
  for (const { at, rows: count, typed, over } of steps) {
    const part = lines.slice(first, first + count);
    if (frame < at) {
      const prompt = part[0].text.match(/^[$❯] /)?.[0]; // the program waits for a line
      if (prompt) rows.push(prompt);
      break;
    }
    let presses: Press[] = [];
    if (typed) presses = typing(part, at, typed).filter((press) => press.at <= frame);
    let letters = typed ? presses.reduce((sum, press) => sum + press.letters, 0) : Number.POSITIVE_INFINITY;
    const printed = over ? Math.min(count, Math.ceil(((frame - at + 1) * count) / over)) : count;
    const lastRow = typed ? presses.filter(({ enter }) => enter).length : printed - 1;
    for (const { text } of part.slice(0, lastRow + 1)) {
      const prompt = typed ? (text.match(PROMPT)?.[0].length ?? 0) : 0;
      rows.push(text.slice(0, prompt + letters));
      letters = Math.max(0, letters - (text.length - prompt));
    }
    first += count;
  }
  return rows;
}

/** The recorded terminal `name` in video `id`. Times are frames of the film, `from` is when the
 * terminal is there. `colors` finds the colours of its rows, `leading` is the height of one in letters. */
export function Shell(props: {
  id: string;
  name: string;
  from: number;
  steps: Step[];
  size: number;
  leading?: number;
  colors: (lines: Line[]) => Token[][];
  marks?: Mark[];
}) {
  const { id, name, from, steps, size, marks = [] } = props;
  const frame = useCurrentFrame() + from;
  const lines = useTerminal(name);
  if (!lines) return null;
  const rows = shownAt(lines, steps, frame);
  const leading = Math.round(size * (props.leading ?? 1.6));
  const room = Math.floor((PICTURE.height - 2 * PADDING.y) / leading);
  const above = Math.max(0, rows.length - room); // it scrolls when it is full
  const colors = props.colors(lines);
  const starts = steps.map((_, i) => steps.slice(0, i).reduce((sum, step) => sum + step.rows, 0));
  const sounds = steps.flatMap(({ at, rows: count, typed, on }, i) => {
    if (!typed || at < from) return [];
    const presses = typing(lines.slice(starts[i], starts[i] + count), at, typed);
    const keys = presses.map((press, n) => ({ ...press, n })).filter(({ enter, n }) => enter || n < 8 || n % 2 === 0);
    return [
      // Fewer and softer as a command goes on, so it doesn't rattle.
      ...keys.map(({ at, enter, n }) => (
        <Sound
          key={at}
          name={enter ? "enter" : `key-${(n * 3) % 8}`}
          at={at - from}
          softer={quiet(id, at) + (enter ? 3 : 0) + Math.min(6, n / 4) + ((n * 5) % 4)}
        />
      )),
      !on && <Sound key="enter" name="enter" at={at + typed + 8 - from} softer={quiet(id, at + typed + 8) + 2} />,
    ];
  });
  return (
    <>
      {rows.slice(above).map((text, i) => {
        const row = above + i;
        return (
          <div
            key={row}
            style={{
              position: "absolute",
              left: PADDING.x,
              top: PADDING.y + i * leading,
              font: `400 ${size}px/${leading}px ${MONO}`,
              fontVariantLigatures: "none",
              whiteSpace: "pre",
              color: "#f3f1ec",
            }}
          >
            {marks
              .filter((mark) => mark.row === row && mark.at <= frame && frame < mark.to)
              .map((mark) => (
                <span
                  key={mark.text}
                  style={{
                    position: "absolute",
                    left: lines[row].text.indexOf(mark.text) * size * 0.6 - 6,
                    top: 2,
                    width: mark.text.length * size * 0.6 * Math.min(1, (frame - mark.at + 1) / 14) + 12,
                    height: leading - 4,
                    borderRadius: 6,
                    background: "#5a4f22",
                  }}
                />
              ))}
            {colors[row].map(({ role, from, text: word }) => (
              <span
                key={from}
                style={{
                  position: "relative",
                  color: role && SYNTAX[role],
                  // Another font draws these signs, and not as wide as a letter of this one.
                  ...(/^[⏺⎿❯]$/.test(word) && { display: "inline-block", width: size * 0.6 }),
                }}
              >
                {text.slice(from, from + word.length)}
              </span>
            ))}
            {row === rows.length - 1 && (
              <span
                style={{
                  position: "absolute",
                  left: text.length * size * 0.6 + 2,
                  top: (leading - size * 1.24) / 2,
                  width: size * 0.54,
                  height: size * 1.24,
                  borderRadius: 3,
                  background: "#a6a6ae",
                }}
              />
            )}
          </div>
        );
      })}
      {sounds}
    </>
  );
}
