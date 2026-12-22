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
import { useFilm, WORDS } from "./assets.ts";
import { Intro, Outro } from "./bookends.tsx";
import { BAR, barAt, cutAt, PICTURE, pictureAt, pointerAt, type Timeline, viewAt } from "./camera.ts";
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

/** The address of the page, as a browser shows it: what a click there selects. */
function Address({ children, selected, still }: { children: string; selected: boolean; still: boolean }) {
  const [path, section] = children.split("#");
  return (
    <div style={{ position: "absolute", top: -BAR, width: 1920, height: BAR, background: "#2b2b31", borderRadius: "14px 14px 0 0" }}>
      <svg viewBox="0 0 160 72" style={{ position: "absolute", width: 160, height: BAR }}>
        <title>Back, forward, reload</title>
        <path
          d="M42 26 L32 36 L42 46 M78 26 L88 36 L78 46 M136 30 A12 12 0 1 0 138 40 M138 24 V32 H130"
          fill="none"
          stroke="#8f8f98"
          strokeWidth={3}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <div
        data-role={still ? "text" : undefined} // it comes from outside the frame
        style={{
          position: "absolute",
          left: 172,
          right: 28,
          top: 9,
          height: 54,
          padding: "0 26px",
          borderRadius: 27,
          background: "#17171a",
          outline: selected ? "3px solid #f5c542" : undefined,
          font: `400 30px/54px ${WORDS}`,
          whiteSpace: "nowrap",
          color: "#a9a9b2",
        }}
      >
        <span style={{ background: selected ? "#4a4326" : undefined, color: selected ? "#f3f1ec" : undefined }}>
          {path}
          {section && <span style={{ color: "#f3f1ec" }}>#{section}</span>}
        </span>
      </div>
    </div>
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
  const back = barAt(timeline, frame);
  const far = 1 - 0.07 * back; // the bar and the whole page fit in the picture
  const [shot] = cues.findLast(([, at]) => at <= frame) ?? cues[0];
  return (
    <div
      style={{
        position: "absolute",
        ...PICTURE,
        transformOrigin: "50% 0",
        transform: `translateY(${back * (BAR * far + 2)}px) scale(${far})`,
      }}
    >
      {back > 0 && (
        <Address selected={frame >= (timeline.bar?.click ?? 0)} still={back === 1}>
          {film[shot].address}
        </Address>
      )}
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
    </div>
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
