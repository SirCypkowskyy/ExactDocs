// The promotional film (#1180): one question, two versions, each with its own answer. The small light
// of the mole's headlamp goes through all of it. This is the first half, the sample for its style.
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import {
  ANSWER,
  App,
  MENU_DOT,
  MENU_VIEW,
  menuView,
  onScreen,
  PICK,
  SPOT,
  TURN,
} from "./intro-app.tsx";
import { BRIGHT, HEADLAMP, LAMP, Mole, mark, Question, Sentence, sentence } from "./intro-open.tsx";
import { DROP, END, fade, glide, MENU, mix, QUESTION, WORDS_IN } from "./intro-time.ts";
import { Sound } from "./sound.tsx";

/** The light on its way from the headlamp to the menu. From there it is part of the app. */
function lightAt(frame: number) {
  const ways = [
    { at: 0, length: 1, size: 44, ...HEADLAMP },
    { at: WORDS_IN - 26, length: 30, size: 22, ...sentence(frame).start },
    { at: WORDS_IN - 2, length: 46, size: 22, ...sentence(frame).stop },
    { at: QUESTION - 22, length: 48, size: 20, ...mark(frame) },
    {
      at: PICK - 46,
      length: 50,
      size: SPOT * menuView(frame).size,
      ...onScreen(menuView(frame), MENU_DOT.x, MENU_DOT.y),
    },
  ];
  return ways.reduce((from, to) => {
    const go = glide(frame, to.at, to.length);
    return {
      ...to,
      x: mix(from.x, to.x, go),
      y: mix(from.y, to.y, go),
      size: mix(from.size, to.size, go),
    };
  });
}

function Light() {
  const frame = useCurrentFrame();
  const now = lightAt(frame);
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        top: 0,
        width: 44,
        height: 44,
        borderRadius: 22,
        background: LAMP,
        // On the app it is light: what is under it stays readable.
        mixBlendMode: frame > PICK - 46 ? "multiply" : undefined,
        opacity: fade(frame, WORDS_IN - 50, 6),
        transform: `translate(${now.x - 22}px, ${now.y - 22}px) scale(${now.size / 44})`,
      }}
    />
  );
}

/** The music comes with the light, holds its breath before the drop, and ends with the sample. */
function loudness(frame: number): number {
  const hush = fade(frame, DROP - 34, 12) - fade(frame, DROP - 3, 2);
  return 0.6 * fade(frame, 20, 90) * (1 - hush) * (1 - fade(frame, END - 40, 46));
}

/** `lift` is the frame of the music file that belongs on the drop. */
export function IntroSample({ music, lift }: { music: string; lift: number }) {
  const frame = useCurrentFrame();
  const lifts = useLifts("intro-light");
  if (!lifts) return null;
  const { older, newer } = lifts.menu;
  const row = (box: typeof older) => onScreen(MENU_VIEW, box.x, box.y + box.height / 2);
  return (
    <AbsoluteFill style={{ background: BRIGHT }}>
      <Sequence name="The mole and his light" durationInFrames={WORDS_IN + 8}>
        <Mole />
      </Sequence>
      <Sequence name="One question. Two versions." durationInFrames={QUESTION}>
        <Sentence
          light={lightAt(frame).x}
          speed={Math.abs(lightAt(frame).x - lightAt(frame - 1).x)}
        />
      </Sequence>
      <Sequence name="The app" from={0} durationInFrames={END + 60}>
        <Later from={MENU}>
          <App />
        </Later>
      </Sequence>
      <Sequence name="The question" durationInFrames={MENU + 60}>
        <Later from={QUESTION - 10}>
          <Question rows={{ older: row(older), newer: row(newer) }} size={MENU_VIEW.size} />
        </Later>
      </Sequence>
      <Sequence name="The light" durationInFrames={DROP}>
        <Light />
      </Sequence>
      <Sound name="lamp" at={27} softer={-4} />
      <Sound name="tick" at={PICK} softer={-6} />
      <Sound name="tick" at={TURN + 12} softer={-4} />
      <Sound name="arrive" at={ANSWER + 18} softer={-4} />
      {music && (
        <Audio
          name="Music"
          src={staticFile(music)}
          from={Math.max(0, DROP - lift)}
          trimBefore={Math.max(0, lift - DROP)}
          volume={(at) => loudness(at + Math.max(0, DROP - lift))}
        />
      )}
    </AbsoluteFill>
  );
}

function Later({ from, children }: { from: number; children: React.ReactNode }) {
  return useCurrentFrame() < from ? null : children;
}
