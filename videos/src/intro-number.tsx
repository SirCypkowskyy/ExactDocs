// The first words of the promotional film, and the number they lead to: v1.3.0 as large as the frame,
// which rolls to v1.4.0 as the green ground comes up under it.
import { useCurrentFrame } from "remotion";
import { Frame, Glyph, Rolling } from "./intro-letters.tsx";
import { ease, mix, NUMBER, QUESTION, ROLL, SPLIT, WORDS_IN, within } from "./intro-time.ts";
import { blend, fitting, HUGE, high, inkOf, line, NARROW, SAID } from "./intro-type.ts";
import type { Box } from "./recording.ts";

const WORDS = ["One question.", "Two versions."];
const LAST = WORDS[0].length - 1;
const LEFT = 150;
const FEET = [488, 768];
/** The light writes the first sentence, and then the second. */
export const SECOND = WORDS_IN + 38;

const opened = () => {
  const size = fitting(WORDS[0], 1920 - 2 * LEFT, HUGE);
  return { size, lines: WORDS.map((text) => line(text, size, () => HUGE).letters) };
};
const middleOf = ({ x, y, width, height }: Box) => ({
  x: x + width / 2,
  y: y + height / 2,
  width,
  height,
});
const START = LEFT - 60;
/** Where the light is on each of the two lines. */
const writes = (frame: number, row: number) => {
  const { lines } = opened();
  const { x } = middleOf(inkOf(lines[row][LAST], LEFT + lines[row][LAST].x, FEET[row]));
  return mix(START, x, ease(frame, row ? SECOND : WORDS_IN - 4, 42));
};
/** The light while it writes: it is the full stop of the sentence it has written last. */
export function openingAt(frame: number) {
  const { lines } = opened();
  const down = ease(frame, SECOND - 14, 22);
  const [one, two] = lines.map((letters, i) =>
    middleOf(inkOf(letters[LAST], LEFT + letters[LAST].x, FEET[i])),
  );
  return {
    ...one,
    x: mix(writes(frame, 0), START, down) + writes(frame, 1) - START,
    y: mix(one.y, two.y, down),
  };
}

export const VERSIONS = ["v1.3.0", "v1.4.0"] as const;
const [POINT, DIGIT] = [2, 3];
function huge() {
  const size = fitting(VERSIONS[0], 1660, HUGE);
  return { size, left: 130, sets: VERSIONS.map((text) => line(text, size, () => HUGE).letters) };
}
const footAt = (middle: number, size: number) => middle + (high() * size) / 2;
/** The first point of the number, which the light becomes. */
export function pointAt() {
  const { size, left, sets } = huge();
  return middleOf(inkOf(sets[0][POINT], left + sets[0][POINT].x, footAt(540, size)));
}

const rolled = (frame: number) => ease(frame, ROLL, 40);
const halved = (frame: number) => ease(frame, SPLIT, 36);
/** Where the gold ground ends and the green one begins. */
export const seam = (frame: number) => 1080 * (1 - rolled(frame)) + 540 * halved(frame);

/** A line's left end, foot and size. */
export interface Place {
  left: number;
  foot: number;
  size: number;
}
/** How far a version is on its way into the question. */
export const settled = (frame: number, i: number) => ease(frame, QUESTION - 2 + 4 * i, 44);

function Sentences({ frame }: { frame: number }) {
  const { size, lines } = opened();
  return lines.map((letters, row) => {
    const foot = FEET[row];
    const light = writes(frame, row);
    return (
      <g key={WORDS[row]}>
        <clipPath id={`opening${row}`}>
          <rect x={0} y={foot - 0.86 * size} width={1920} height={1.1 * size} />
        </clipPath>
        <g clipPath={`url(#opening${row})`}>
          {letters.map(({ letter, x, d }, i) => {
            const at = LEFT + x;
            // A letter opens when the light has passed it, and rolls up when the light grows. The
            // first full stop is left behind as the light goes to the second line.
            const open =
              i === LAST
                ? Number(row === 0 && frame >= SECOND - 14)
                : within((light - at) / size) ** 0.8;
            if (letter === " " || open <= 0) return null;
            const up = ease(frame, NUMBER - 8 + 0.8 * i + 3 * row, 24);
            const own =
              open < 1 ? line(letter, size, () => blend(NARROW, HUGE, open)).letters[0].d : d;
            return <Glyph key={i} d={own} x={at} y={foot - 1.1 * up * size} />;
          })}
        </g>
      </g>
    );
  });
}

/** One number, of which one digit rolls. Only its point is missing: that is the light. */
function Counter({ frame }: { frame: number }) {
  const { size, left, sets } = huge();
  const foot = footAt(540, size);
  const roll = rolled(frame);
  const letters = sets[0].map(({ x, d }, i) => {
    if (i === POINT) return null;
    const below = 1.1 * size * (1 - ease(frame, NUMBER + 6 + 3 * Math.abs(i - POINT), 32));
    const at = left + mix(x, sets[1][i].x, roll);
    return i === DIGIT ? (
      <g key={i}>
        <Glyph d={d} x={at} y={foot + below - 1080 * roll} />
        {roll > 0 && <Glyph d={sets[1][i].d} x={at} y={foot + 1080 * (1 - roll)} />}
      </g>
    ) : (
      <Glyph key={i} d={d} x={at} y={foot + below} />
    );
  });
  return (
    <>
      <clipPath id="number">
        <rect x={0} y={foot - 0.86 * size} width={1920} height={1.1 * size} />
      </clipPath>
      <g clipPath={frame < ROLL ? "url(#number)" : undefined}>{letters}</g>
    </>
  );
}

/** `to` is where the two versions stand in the question. */
export function NumberScene({ to }: { to: Place[] }) {
  const frame = useCurrentFrame();
  const { size, left } = huge();
  const half = halved(frame);
  /** The older one has gone up with its ground, and comes back with it. */
  const middles = [810 * half - 540, 540 + 270 * half];
  return (
    <Frame>
      {frame < NUMBER + 40 && <Sentences frame={frame} />}
      {frame >= NUMBER - 2 && frame < SPLIT && <Counter frame={frame} />}
      {frame >= SPLIT &&
        VERSIONS.map((text, i) => {
          const go = settled(frame, i);
          return (
            <Rolling
              key={text}
              text={text}
              x={mix(left, to[i].left, go)}
              foot={mix(footAt(middles[i], size), to[i].foot, go)}
              size={mix(size, to[i].size, go)}
              look={blend(HUGE, SAID, go)}
              up={() => 0}
            />
          );
        })}
    </Frame>
  );
}
