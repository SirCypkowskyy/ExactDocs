// Plays the film of a video (e2e/film.ts) over the frame, with a camera, the pointer, the voice and
// a band for the captions under it. Every time is a frame of the film, which starts after the intro,
// every place a CSS pixel of the window that was filmed.
import type { ReactNode } from "react";
import {
  AbsoluteFill,
  cancelRender,
  getRemotionEnvironment,
  Img,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { useFilm } from "./assets.ts";
import { Intro, Outro } from "./bookends.tsx";
import { cutAt, PICTURE, pictureAt, pointerAt, type Timeline, viewAt } from "./camera.ts";
import { Guard } from "./guard.tsx";
import { OFF } from "./mole.ts";
import { STAGE } from "./recording.ts";
import { frames, INTRO, linesOf, OUTRO, quiet, sceneStart, spokenAt, videoOf, videos, voiceFrame } from "./scenes.ts";
import { Music, Sound, Voice } from "./sound.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
/** How much larger the page is in the frame. */
const SCALE = PICTURE.width / STAGE.width;

/** What lies over the film from frame `from` to `to`: a terminal, a graphic. */
export function Over({ from, to, name, children }: { from: number; to: number; name: string; children: ReactNode }) {
  return (
    <Sequence name={name} from={from} durationInFrames={to - from}>
      <div style={{ position: "absolute", ...PICTURE, overflow: "hidden", background: "#0e0e10" }}>{children}</div>
    </Sequence>
  );
}

function Page({ id, timeline }: { id: string; timeline: Timeline }) {
  const frame = useCurrentFrame();
  const film = useFilm(id);
  if (!film) return null;
  const { cues, looks, covered } = timeline;
  if (covered.some(([from, to]) => from <= frame && frame < to)) return null;
  const [cut] = cutAt(film, cues, looks, frame).filter((thing) => thing.control);
  if (cut && getRemotionEnvironment().isRendering) {
    cancelRender(new Error(`frame ${frame}: the edge cuts "${cut.name}"`));
  }
  const { left, top, zoom } = viewAt(looks, frame);
  const stays = timeline.stays(film);
  const pointer = pointerAt(stays, frame);
  const clicks = stays.flatMap(({ click }) => (click === undefined ? [] : [click]));
  const pressed = Math.min(1, ...clicks.map((at) => interpolate(frame, [at - 4, at, at + 4, at + 12], [1, 0.86, 0.86, 1], clamp)));
  return (
    <>
      <Img
        src={staticFile(pictureAt(film, cues, frame))}
        style={{
          position: "absolute",
          ...PICTURE,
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
          scale: String(pressed),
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
    </>
  );
}

function Sounds({ id, timeline }: { id: string; timeline: Timeline }) {
  const film = useFilm(id);
  if (!film) return null;
  const clicks = timeline.stays(film).flatMap(({ click }) => (click === undefined ? [] : [["click", click] as const]));
  return [...clicks, ...timeline.sounds].map(([name, at]) => (
    <Sound key={`${name} ${at}`} name={name} at={at} softer={quiet(id, at)} />
  ));
}

/** A whole video: the intro, its film with what lies over it (`children`), and the outro, whose lamp
 * comes from `lamp`, a place in the frame. */
export function Film(props: {
  id: string;
  timeline: Timeline;
  music: boolean;
  lamp: { x: number; y: number };
  children?: ReactNode;
}) {
  const { id, timeline, music, lamp, children } = props;
  const video = videoOf(id);
  const station = videos.indexOf(video);
  const end = frames(sceneStart(video, video.scenes.length));
  return (
    <>
      <Intro name="Intro" durationInFrames={frames(INTRO)} station={station} />
      <Sequence name="Film" from={frames(INTRO)} durationInFrames={end - frames(INTRO)}>
        <Guard>
          {/* So guard.tsx stops at a caption that lies on it. */}
          <div data-role="object" style={{ position: "absolute", ...PICTURE, overflow: "hidden" }}>
            <Page id={id} timeline={timeline} />
            {children}
          </div>
          {linesOf(video).map(({ line, at }) => (
            <Sequence key={line} name={line} from={at - voiceFrame(line)} layout="none">
              <Voice line={line} top={PICTURE.height + 13} />
            </Sequence>
          ))}
          <Sounds id={id} timeline={timeline} />
        </Guard>
      </Sequence>
      <Outro name="Outro" from={end} durationInFrames={frames(OUTRO)} station={station} {...lamp} />
      {music && <Music spoken={spokenAt(video)} end={end + OFF + 5} />}
    </>
  );
}
