// The voice, its captions and the effects. The files are in public/voice and public/sounds.
import type { Caption } from "@remotion/captions";
import { Audio } from "@remotion/media";
import { staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { WORDS } from "./assets.ts";
import { ON } from "./mole.ts";
import { captionsOf, pagesOf, speaks, voiceFrame } from "./scenes.ts";

const gain = (decibels: number) => 10 ** (decibels / 20);
/** The voice plays as it is, and render.ts lifts the whole mix by this: louder here, its peaks
 * would be cut before the limiter sees them. */
export const LIFT = 6.5;

/** A line of Helen's and its captions, in the scene of the line. Over a page they get a `ground`. */
export function Voice({ line, ground = false }: { line: string; ground?: boolean }) {
  return (
    <>
      <Audio
        name="Helen"
        src={staticFile(`voice/${line}.mp3`)}
        from={voiceFrame(line)}
      />
      <Captions name={line} pages={pagesOf(captionsOf(line))} from={voiceFrame(line)} ground={ground} />
    </>
  );
}

/** The sentence she says, and the word she is at. */
function Captions(props: { name: string; pages: Caption[][]; from: number; ground: boolean }) {
  const { pages, from, ground } = props;
  const { fps } = useVideoConfig();
  const now = ((useCurrentFrame() - from) / fps) * 1000;
  const page = pages.findLast((words) => words[0].startMs - 120 <= now);
  const last = page?.at(-1);
  if (!page || !last || now > last.endMs + 700) return null;
  return (
    <div
      data-role="caption"
      style={{
        position: "absolute",
        left: "50%",
        top: 954,
        padding: "8px 22px",
        borderRadius: 12,
        background: ground ? "#000" : undefined,
        boxShadow: ground ? "0 0 0 2px #3a3a42" : undefined,
        translate: "-50% 0",
        whiteSpace: "pre",
        font: `400 36px/48px ${WORDS}`,
        color: "#a6a6ae",
      }}
    >
      {page.map(({ text, startMs, endMs }, i) => (
        <span key={`${i} ${text}`} style={{ color: startMs <= now && now < endMs ? "#f3f1ec" : undefined }}>
          {text}
        </span>
      ))}
    </div>
  );
}

export type SoundName = "click" | "tick" | "arrive" | "lamp" | "enter" | `key-${number}`;

/** An effect at frame `at`. The files peak at -12 dBFS and the voice, lifted, near -1.5: these peak 15 dB
 * under it, and 20 while she speaks. `softer` is in decibels. */
export function Sound(props: { name: SoundName; at: number; line?: string; softer?: number }) {
  const { name, at, line, softer = 0 } = props;
  const level = (line && speaks(line, at) ? -9.5 : -4.5) - softer;
  const src = staticFile(`sounds/${name}.wav`);
  return <Audio name={`Sound: ${name}`} src={src} from={at} volume={gain(level - LIFT)} />;
}

/** The music bed: 22 dB under the voice, 27 while she speaks. It comes with the light of the intro and
 * ends with the lamp. The file is longer than any of the videos, so it never starts again. */
export function Music({ spoken, end }: { spoken: [from: number, to: number][]; end: number }) {
  const level = (frame: number) => {
    const near = Math.min(
      ...spoken.map(([from, to]) => Math.max(from - frame, frame - to, 0)),
      Number.POSITIVE_INFINITY,
    );
    const under = 22 + 5 * Math.max(0, 1 - near / 30);
    const fade = Math.max(0, Math.min(1, (frame - ON) / 90, (end - frame) / 120));
    return gain(2.3 - under - LIFT) * fade; // the file is at -18.3 LUFS, the voice at -16
  };
  return <Audio name="Music" src={staticFile("sounds/music.mp3")} volume={level} />;
}
