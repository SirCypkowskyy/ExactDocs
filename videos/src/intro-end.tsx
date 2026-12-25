// What the promotional film says at its end: one line, word for word, and the command that starts
// ExactDocs, whose name goes to its place beside the mole.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { Frame, Rolling } from "./intro-letters.tsx";
import { DRAWN, INK, LAMP, PALE, type } from "./intro-look.ts";
import { go, goes, mix, over, within } from "./intro-time.ts";
import { fitting, inkOf, line } from "./intro-type.ts";
import { COMMAND_LINE, COMMAND_PRESSES, typed } from "./intro-typed.ts";
import { DrawnMole, LogoLetter, letterPlaces, NAME_SIZE } from "./intro-word.tsx";
import type { Box } from "./recording.ts";
import { PROGRAM } from "./syntax.ts";

const [YOURS, WORDS] = ["Your version.", "Word for word."];
/** Each word of the second sentence comes on a beat. */
const BEATS = ["word1", "word2", "word3"] as const;
const SAID = () => {
  const size = fitting(WORDS, 1440);
  return { size, left: 240, feet: [540 - 0.16 * size, 540 + 1.02 * size] };
};
/** The full stop of the first sentence. The window of the last answer becomes it. */
export function stopAt(): Box {
  const { size, left, feet } = SAID();
  const last = line(YOURS, size).letters[YOURS.length - 1];
  return inkOf(last, left + last.x, feet[0]);
}
/** The line under the last words. It opens to the ground of what comes next. */
export function underAt(frame: number): Box {
  const { size, left, feet } = SAID();
  return {
    x: left + 8,
    y: feet[1] + 0.27 * size,
    width: (line(WORDS, size).wide - 16) * go(frame, "under"),
    height: 20,
  };
}

export function Closing() {
  const frame = useCurrentFrame();
  const { size, left, feet } = SAID();
  const stop = stopAt();
  return (
    <Frame>
      {/* Its full stop is there before it. */}
      <Rolling
        text={YOURS.slice(0, -1)}
        x={left}
        foot={feet[0]}
        size={size}
        color={PALE}
        up={(i, n) => goes(frame, "yours", i, n) - 1}
      />
      {frame >= over("closes") && <rect {...stop} rx={stop.width / 2} fill={PALE} />}
      <Rolling
        text={WORDS}
        x={left}
        foot={feet[1]}
        size={size}
        color={PALE}
        up={(i) => go(frame, BEATS[i]) - 1}
      />
    </Frame>
  );
}

const SIZE = 104;
const LETTER = 0.6 * SIZE;
const LEFT = 960 - (COMMAND_LINE.length * LETTER) / 2;
const NAME = 4;
/** The cursor goes back over the command to here, and takes what is not the name. */
const BACK = LEFT - 40;
const LINE = {
  y: 540,
  stops: Array.from({ length: COMMAND_LINE.length + 1 }, (_, i) => LEFT + i * LETTER),
};

/** The foot of the letters. */
const FOOT = 540 + 0.36 * SIZE;

export function Command() {
  const frame = useCurrentFrame();
  const { x, y } = typed([LINE], COMMAND_PRESSES, frame);
  const takes = go(frame, "takes");
  const back = mix(x + 12, BACK, takes);
  // The name goes letter by letter, and on the way each one becomes the letter of the logo.
  const flies = letterPlaces.map((_, i) => goes(frame, "lands", i, letterPlaces.length));
  // The space between two letters grows with them, so they never touch.
  const across = [mix(LEFT + (NAME + 0.5) * LETTER, letterPlaces[0].x, flies[0])];
  for (const [i, { x: middle }] of letterPlaces.slice(1).entries()) {
    const part = (flies[i] + flies[i + 1]) / 2;
    across.push(across[i] + mix(LETTER, middle - letterPlaces[i].x, part));
  }
  const letters = [...COMMAND_LINE].map((letter, i) => {
    const at = LEFT + i * LETTER;
    const place = letterPlaces[i - NAME];
    const part = flies[i - NAME] ?? 0;
    const gone = place ? 0 : within((at + LETTER - back) / (0.6 * LETTER));
    return {
      letter,
      // The cursor has passed it.
      there: within(((x - at) / LETTER - 0.6) / 0.4) * (1 - gone),
      // The app's colour for a program, until it is a letter of the name.
      color: `color-mix(in oklab, ${INK} ${100 * within(part / 0.3)}%, ${PROGRAM})`,
      other: within((part - 0.3) / 0.06),
      size: mix(SIZE, NAME_SIZE, part),
      x: across[i - NAME] ?? at + LETTER / 2,
      y: mix(FOOT, place?.y ?? 0, part),
    };
  });
  /** The pool of the lamp's light around the cursor. */
  const pool = 0.45 * go(frame, "command") * (1 - takes);
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          left: -380,
          top: -380,
          width: 760,
          height: 760,
          transform: `translate(${back}px, ${y}px)`,
          opacity: pool,
          mixBlendMode: "multiply",
          background: `radial-gradient(closest-side, color-mix(in srgb, ${LAMP} 60%, transparent), color-mix(in srgb, ${LAMP} 18%, transparent) 45%, transparent)`,
        }}
      />
      {frame < over("takes") && (
        <Frame>
          <rect
            x={back - 5.5}
            y={y - 0.53 * SIZE * (1 - takes ** 4)}
            width={11}
            height={1.06 * SIZE * (1 - takes ** 4)}
            rx={5}
            fill={LAMP}
          />
        </Frame>
      )}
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
