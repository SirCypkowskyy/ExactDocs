// What the promotional film says at its end: one line, and the command that starts ExactDocs, whose
// name goes to its place beside the mole.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import type { Words } from "./intro-line.tsx";
import { DRAWN, type } from "./intro-look.ts";
import { COMMAND, ease, HOME, mix, SAYS } from "./intro-time.ts";
import { COMMAND_LINE, COMMAND_PRESSES, typed } from "./intro-typed.ts";
import { DrawnMole, LogoLetter, letterPlaces, NAME_SIZE } from "./intro-word.tsx";

export const CLOSING: Words = {
  first: "Your version",
  second: "Word for word",
  at: SAYS,
  next: SAYS + 30,
  until: COMMAND - 26,
};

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
const within = (value: number) => Math.min(1, Math.max(0, value));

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
      other: within((go - 0.3) / 0.12),
      size: mix(SIZE, NAME_SIZE, go),
      x: across[i - NAME] ?? at + LETTER / 2,
      y: mix(FOOT, place?.y ?? 0, go),
    };
  });
  return (
    <AbsoluteFill>
      {letters.map(({ letter, there, other, size, x, y }, i) => (
        <div
          key={`${i} ${letter}`}
          style={{
            ...type(SIZE, MONO),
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
