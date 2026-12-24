// The recorded session of Claude Code, with one of its rows on the line of the film.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO, useTerminal } from "./assets.ts";
import { GROUND, HEIGHT, LEADING, LETTER, LINE, Moving } from "./intro-line.tsx";
import type { Line } from "./recording.ts";
import { chat, SYNTAX } from "./syntax.ts";
import { typing } from "./typing.ts";

/** The recorded session as one long sheet: `row` is the row at the height of the line, `shown` the
 * last one that is printed by then. `indent` is where the docker command starts in its row. */
export function Session(props: {
  row: (frame: number) => number;
  indent?: number;
  shown?: (frame: number) => number;
  typed?: [from: number, length: number];
}) {
  const { row, indent = 5, shown, typed } = props;
  const frame = useCurrentFrame();
  const lines = useTerminal("agent-session");
  if (!lines) return null;
  const colors = chat(lines);
  const now = row(frame);
  const letters = typed && lettersAt(lines, typed, frame);
  return (
    <>
      <Moving id="scrolling" speed={(now - row(frame - 1)) * LEADING}>
        {lines.map((line, i) => {
          const top = LINE.y + (i - now - 0.5) * LEADING;
          if ((shown && i > shown(frame)) || top < -LEADING || top > HEIGHT) return null;
          const seen = (i === 2 || i === 3) && letters ? letters[i - 2] : line.text.length;
          const cursor = letters && frame < 92 && (letters[1] ? i === 3 : i === 2);
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                left: LINE.x - indent * LETTER,
                top,
                font: `400 ${LETTER / 0.6}px/${LEADING}px ${MONO}`,
                fontVariantLigatures: "none",
                whiteSpace: "pre",
                color: "#f3f1ec",
              }}
            >
              {colors[i].map(({ role, from, text }) => (
                <span
                  key={from}
                  style={{
                    color: role && SYNTAX[role],
                    // Another font draws these signs, and not as wide as a letter of this one.
                    ...(/^[⏺⎿❯]$/.test(text) && { display: "inline-block", width: LETTER }),
                  }}
                >
                  {line.text.slice(from, Math.min(from + text.length, seen))}
                </span>
              ))}
              {cursor && (
                <span
                  style={{
                    display: "inline-block",
                    width: LETTER * 0.9,
                    height: LEADING * 0.72,
                    verticalAlign: "-20%",
                    background: "#a6a6ae",
                  }}
                />
              )}
            </div>
          );
        })}
      </Moving>
      <AbsoluteFill
        style={{
          background: `linear-gradient(${GROUND}, transparent 44px, transparent ${HEIGHT - 60}px, ${GROUND} ${HEIGHT}px)`,
        }}
      />
    </>
  );
}

/** How many letters of the question's two rows are there. */
function lettersAt(
  lines: Line[],
  [from, length]: [number, number],
  frame: number,
): [number, number] {
  const [first, second] = [lines[2].text.length, lines[3].text.length];
  const presses = typing(lines.slice(2, 4), from, length).filter(({ at }) => at <= frame);
  const count = 2 + presses.reduce((sum, { letters }) => sum + letters, 0);
  return [Math.min(first, count), Math.max(0, Math.min(second, count - first))];
}
