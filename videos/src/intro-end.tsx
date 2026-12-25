// What the promotional film says at its end: one line, a half of it on each colour, and the command
// that starts ExactDocs, whose name goes to its place beside the mole.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { Frame, Glyph, Rolling } from "./intro-letters.tsx";
import { DRAWN, INK, RAIL, type } from "./intro-look.ts";
import { CLOSE, COMMAND, ease, HOME, mix, SAYS, within } from "./intro-time.ts";
import { blend, fitting, HUGE, inkOf, line, NARROW } from "./intro-type.ts";
import { COMMAND_LINE, COMMAND_PRESSES, typed } from "./intro-typed.ts";
import { DrawnMole, LogoLetter, letterPlaces, NAME_SIZE } from "./intro-word.tsx";
import type { Box } from "./recording.ts";
import { PROGRAM } from "./syntax.ts";

const [YOURS, WORDS] = ["Your version.", "Word for word."];
/** Each word of the second sentence comes on a beat. */
const BEATS = [0, 5, 9].map((first, i) => ({ first, at: SAYS + 44 + 28 * i }));
const beatOf = (i: number) => BEATS.findLast(({ first }) => i >= first)?.at ?? 0;
const UNDER = SAYS + 124;

const SIZED = () => fitting(WORDS, 1500, HUGE);
const MARGIN = 210;
const STOP = YOURS.length - 1;
const yours = (frame: number) => blend(NARROW, HUGE, ease(frame, SAYS, 40));
const FIRST = () => 270 + 0.38 * SIZED();
/** The full stop of the first sentence. The window of the last answer becomes it. */
export function stopAt(frame: number): Box {
  const size = SIZED();
  const last = line(YOURS, size, () => yours(frame)).letters[STOP];
  return inkOf(last, MARGIN + last.x, FIRST());
}
/** From here on it is a letter. */
export const LANDED = CLOSE + 56;

/** One sentence on each of the two colours. The line between the commits is under the last one. */
export function Closing() {
  const frame = useCurrentFrame();
  const size = SIZED();
  const left = MARGIN;
  const away = (i: number) => ease(frame, COMMAND - 34 + 0.6 * i, 24);
  const drawn = ease(frame, UNDER, 40) - ease(frame, COMMAND - 34, 26);
  const foot = 810 + 0.3 * size;
  const { letters, wide } = line(WORDS, size, (i) => {
    // The word that comes is heavy and wide, and the ones before it stay.
    const go = ease(frame, beatOf(i), 30);
    return blend(NARROW, HUGE, go);
  });
  return (
    <Frame>
      <Rolling
        text={YOURS}
        x={left}
        foot={FIRST()}
        size={size}
        look={yours(frame)}
        skip={frame < LANDED ? STOP : undefined}
        up={(i) => ease(frame, SAYS + 1.2 * i, 30) - 1 + away(i)}
      />
      <clipPath id="closing">
        <rect x={0} y={foot - 0.86 * size} width={1920} height={1.1 * size} />
      </clipPath>
      <g clipPath="url(#closing)">
        {letters.map(({ letter, d, x }, i) => {
          const comes = ease(frame, beatOf(i), 26);
          if (letter === " " || comes < 0.002) return null;
          return <Glyph key={i} d={d} x={left + x} y={foot + 1.1 * size * (1 - comes - away(i))} />;
        })}
      </g>
      {drawn > 0.002 && (
        <line
          x1={left + 8}
          x2={left + 8 + (wide - 16) * drawn}
          y1={foot + 0.3 * size}
          y2={foot + 0.3 * size}
          stroke={RAIL}
          strokeWidth={22}
          strokeLinecap="round"
        />
      )}
    </Frame>
  );
}

const SIZE = 104;
const LETTER = 0.6 * SIZE;
const LEFT = 960 - (COMMAND_LINE.length * LETTER) / 2;
const NAME = 4;
/** The light goes back over the command here, and takes what is not the name. */
export const TAKES = { at: HOME - 10, length: 48, to: LEFT - 40 };
const LINE = {
  y: 540,
  stops: Array.from({ length: COMMAND_LINE.length + 1 }, (_, i) => LEFT + i * LETTER),
};

/** The foot of the letters. */
const FOOT = 540 + 0.36 * SIZE;

/** The cursor of the command. */
export function commandAt(frame: number) {
  const { x, y } = typed([LINE], COMMAND_PRESSES, frame);
  return { x: x + 12, y, width: 11, height: 1.06 * SIZE };
}
export const COMMAND_START = { x: LEFT, y: 540 };

export function Command() {
  const frame = useCurrentFrame();
  const { x } = commandAt(frame);
  const back = mix(x, TAKES.to, ease(frame, TAKES.at, TAKES.length));
  // The name goes letter by letter, and on the way each one becomes the letter of the logo.
  const goes = letterPlaces.map((_, i) => ease(frame, HOME + 4 + 2 * i, 72));
  // The space between two letters grows with them, so they never touch.
  const across = [mix(LEFT + (NAME + 0.5) * LETTER, letterPlaces[0].x, goes[0])];
  for (const [i, { x: middle }] of letterPlaces.slice(1).entries()) {
    const go = (goes[i] + goes[i + 1]) / 2;
    across.push(across[i] + mix(LETTER, middle - letterPlaces[i].x, go));
  }
  const letters = [...COMMAND_LINE].map((letter, i) => {
    const at = LEFT + i * LETTER;
    const place = letterPlaces[i - NAME];
    const go = goes[i - NAME] ?? 0;
    const gone = place ? 0 : within((at + LETTER - back) / (0.6 * LETTER));
    return {
      letter,
      // The cursor has passed it.
      there: within(((x - at) / LETTER - 0.6) / 0.4) * (1 - gone),
      // The app's colour for a program, until it is a letter of the name.
      color: `color-mix(in oklab, ${INK} ${100 * within(go / 0.3)}%, ${PROGRAM})`,
      other: within((go - 0.3) / 0.06),
      size: mix(SIZE, NAME_SIZE, go),
      x: across[i - NAME] ?? at + LETTER / 2,
      y: mix(FOOT, place?.y ?? 0, go),
    };
  });
  return (
    <AbsoluteFill>
      {letters.map(({ letter, there, color, other, size, x, y }, i) => (
        <div
          key={`${i} ${letter}`}
          style={{
            ...type(SIZE, MONO),
            color,
            left: 0,
            top: 0,
            translate: `${x - 0.3 * size}px ${y - 0.86 * size}px`,
            scale: String(size / SIZE / DRAWN),
            opacity: there * (1 - within(2 * other - 1)),
          }}
        >
          {letter}
        </div>
      ))}
      <svg aria-hidden="true" viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
        {letters.slice(NAME, NAME + letterPlaces.length).map(({ x, y, size, other }, i) => (
          <LogoLetter key={x} {...{ i, x, y, size }} opacity={within(2 * other)} />
        ))}
      </svg>
      <DrawnMole />
    </AbsoluteFill>
  );
}
