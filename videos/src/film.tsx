// Plays a film of whole pages (e2e/film.ts) over the full frame, with a camera, the pointer and the
// voice. Every time is a frame of the scene, every place a CSS pixel of the page that was filmed.
import { AbsoluteFill, cancelRender, getRemotionEnvironment, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useFilm } from "./assets.ts";
import { type Cue, cutAt, type Look, pictureAt, pointerAt, type Spoken, type Stay, viewAt } from "./camera.ts";
import { STAGE } from "./recording.ts";
import { speaks, voiceFrame } from "./scenes.ts";
import { Sound, type SoundName, Voice } from "./sound.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
/** How much larger the page is in the frame. */
const SCALE = 1920 / STAGE.width;

export function Film(props: {
  name: string;
  cues: Cue[];
  looks: Look[];
  stays: Stay[];
  lines: Spoken[];
  /** Sounds other than the clicks. */
  sounds?: [name: SoundName, at: number][];
}) {
  const { name, cues, looks, stays, lines, sounds = [] } = props;
  const frame = useCurrentFrame();
  const film = useFilm(name);
  if (!film) return null;
  const [cut] = cutAt(film, cues, looks, frame).filter((thing) => thing.control);
  if (cut && getRemotionEnvironment().isRendering) {
    cancelRender(new Error(`frame ${frame}: the edge cuts "${cut.name}"`));
  }
  const { left, top, zoom } = viewAt(looks, frame);
  const pointer = pointerAt(stays, frame);
  const clicks = stays.flatMap(({ click }) => (click === undefined ? [] : [click]));
  const pressed = Math.min(...clicks.map((at) => interpolate(frame, [at - 4, at, at + 4, at + 12], [1, 0.86, 0.86, 1], clamp)));
  // 5 dB softer while she speaks, as in the scenes of one line.
  const quiet = (at: number) => (lines.some((l) => speaks(l.line, at - l.at + voiceFrame(l.line))) ? 5 : 0);
  return (
    <AbsoluteFill style={{ background: "#0e0e10" }}>
      <div
        data-role="object" // so guard.tsx stops at a caption that lies on it
        style={{ position: "absolute", width: 1920, height: STAGE.height * SCALE, overflow: "hidden" }}
      >
        <Img
          src={staticFile(pictureAt(film, cues, frame))}
          style={{
            position: "absolute",
            width: STAGE.width * SCALE,
            height: STAGE.height * SCALE,
            transformOrigin: "0 0",
            transform: `scale(${zoom}) translate(${-left * SCALE}px, ${-top * SCALE}px)`,
          }}
        />
        <svg
          viewBox="0 0 24 32"
          style={{
            position: "absolute",
            left: (pointer.x - left) * SCALE * zoom - 3.5, // its tip is in the drawing at 2, 2
            top: (pointer.y - top) * SCALE * zoom - 3.5,
            width: 42,
            height: 56,
            transformOrigin: "3.5px 3.5px",
            scale: pressed,
          }}
        >
          <title>Pointer</title>
          <path
            d="M2 2 V25 L8 19.5 L12 29 L16.5 27 L12.5 17.8 H21 Z"
            fill="#0e0e10"
            stroke="#f3f1ec"
            strokeWidth={2}
            strokeLinejoin="round"
          />
        </svg>
      </div>
      {[...clicks.map((at): [SoundName, number] => ["click", at]), ...sounds].map(([sound, at]) => (
        <Sound key={`${sound} ${at}`} name={sound} at={at} softer={quiet(at)} />
      ))}
      {lines.map(({ line, at }) => (
        <Sequence key={line} name={line} from={at - voiceFrame(line)} layout="none">
          <Voice line={line} top={STAGE.height * SCALE + 13} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
}
