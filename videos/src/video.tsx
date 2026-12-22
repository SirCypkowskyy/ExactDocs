import { Audio } from "@remotion/media";
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { BESIDE, between, CALLOUT, FRAME, place, project, type View, viewOf } from "./layout.ts";
import { PAGE, type Recording } from "./recording.ts";
import { calloutSeconds, type Scene, sceneStart, type VideoData } from "./scenes.ts";

const PAN = 0.8; // seconds the camera takes to a new view
const MOVE = 0.6; // and the pointer to a new place (the recorder leaves it as long)
const INK = "#17171a";
const PAPER = "#f3f2ef";
const LAMP = "#f5c542";

/** A recorded scene, its times moved to the video's; no `recording` before it is recorded. */
export interface Track {
  start: number;
  recording?: Recording;
  voice?: { src: string; at: number };
}
export type VideoProps = { video: VideoData; tracks: Track[] };

const ease = (time: number, from: number, to: number) =>
  interpolate(time, [from, to], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.65, 0, 0.35, 1),
  });

/** Every event of `pick` up to the end of the video, in the video's time. */
const events = <T extends { at: number }>(tracks: Track[], pick: (r: Recording) => T[]) =>
  tracks.flatMap(({ start, recording }) =>
    recording ? pick(recording).map((event) => ({ ...event, at: start + event.at })) : [],
  );

function cameraAt(tracks: Track[], time: number): View {
  let view = viewOf();
  for (const key of events(tracks, (r) => r.camera)) {
    if (key.at > time) break;
    view = between(view, viewOf(key.box), key.cut ? 1 : ease(time, key.at, key.at + PAN));
  }
  return view;
}

function Pointer({ tracks, time, view }: { tracks: Track[]; time: number; view: View }) {
  const cut = events(tracks, (r) => r.camera).findLast((key) => key.cut && key.at <= time);
  const keys = events(tracks, (r) => r.pointer).filter((key) => key.at >= (cut?.at ?? 0));
  const next = keys.findIndex((key) => key.at > time);
  const last = keys[(next < 0 ? keys.length : next) - 1];
  if (!last) return null;
  const to = keys[next] ?? last;
  const progress = ease(time, to.at - MOVE, to.at);
  const at = project(
    view,
    last.x + (to.x - last.x) * progress,
    last.y + (to.y - last.y) * progress,
  );
  const click = keys.findLast((key) => key.click && key.at <= time);
  const ring = click ? interpolate(time - click.at, [0, 0.45], [0, 1]) : 1;
  return (
    <>
      {ring < 1 && (
        <div
          style={{
            position: "absolute",
            left: at.x - 40,
            top: at.y - 40,
            width: 80,
            height: 80,
            borderRadius: 40,
            border: `6px solid ${LAMP}`,
            scale: 0.3 + 0.7 * ring,
            opacity: 1 - ring,
          }}
        />
      )}
      <svg
        viewBox="0 0 24 24"
        width={54}
        height={54}
        style={{ position: "absolute", left: at.x - 7, top: at.y - 5 }}
      >
        <title>Pointer</title>
        <path
          d="M3 2 L3 19 L7.6 15 L10.6 21.6 L13.6 20.3 L10.7 13.8 L16.8 13.4 Z"
          fill={INK}
          stroke="white"
          strokeWidth={1.4}
          strokeLinejoin="round"
        />
      </svg>
    </>
  );
}

/** How far the callout's box is moved up from its placement point, and its tail on the box. */
const SIDES = {
  below: { box: "0", tail: { top: -13 } },
  above: { box: "-100%", tail: { bottom: -13 } },
  left: { box: "-50%", tail: { right: -13, top: "50%" } },
  right: { box: "-50%", tail: { left: -13, top: "50%" } },
  none: { box: "-100%", tail: undefined },
};

function Callout({ scene, view, recording }: { scene: Scene; view: View; recording?: Recording }) {
  const { fps } = useVideoConfig();
  const time = useCurrentFrame() / fps;
  const length = calloutSeconds(scene.callout);
  const { x, y, side, along } = place(view, recording?.target, recording?.side);
  const shown = Math.min(ease(time, 0, 0.25), 1 - ease(time, length - 0.2, length));
  const [background, color] = scene.label ? [LAMP, INK] : [INK, "white"];
  const beside = side === "left" || side === "right";
  const across = side === "left" ? 100 : side === "right" ? 0 : along * 100;
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        translate: `${-across}% ${SIDES[side].box}`,
        width: "max-content",
        maxWidth: beside ? BESIDE : CALLOUT.width,
        opacity: shown,
        padding: "26px 36px",
        borderRadius: scene.label ? 10 : 26,
        background,
        color,
        font: "500 42px/1.3 'Schibsted Grotesk Variable', sans-serif",
        textAlign: "center",
        textWrap: "balance",
        boxShadow: "0 18px 50px -12px rgb(23 23 26 / 0.45)",
      }}
    >
      {scene.callout}
      {SIDES[side].tail && (
        <div
          style={{
            position: "absolute",
            ...(!beside && { left: `clamp(50px, ${across}%, 100% - 50px)` }), // off the round corners
            ...SIDES[side].tail,
            translate: beside ? "0 -50%" : "-50% 0",
            width: 30,
            height: 30,
            rotate: "45deg",
            borderRadius: 5,
            background,
          }}
        />
      )}
    </div>
  );
}

export function Video({ video, tracks }: VideoProps) {
  const { fps } = useVideoConfig();
  const time = useCurrentFrame() / fps;
  const view = cameraAt(tracks, time);
  const current = tracks.findLast((track) => track.start <= time);
  const picture = current?.recording?.pictures.findLast((p) => current.start + p.at <= time);
  const origin = project(view, 0, 0);
  const corner = project(view, PAGE.width, PAGE.height);
  return (
    <AbsoluteFill style={{ background: PAPER }}>
      {picture ? (
        <>
          <Img
            src={staticFile(picture.file)}
            style={{
              position: "absolute",
              left: origin.x,
              top: origin.y,
              width: corner.x - origin.x,
              height: corner.y - origin.y,
            }}
          />
          <Pointer tracks={tracks} time={time} view={view} />
        </>
      ) : (
        <AbsoluteFill
          style={{ alignItems: "center", justifyContent: "center", font: "48px sans-serif" }}
        >
          Scene {tracks.indexOf(current as Track) + 1} is not recorded yet
        </AbsoluteFill>
      )}
      {video.scenes.map((scene, i) => {
        const start = Math.round(sceneStart(video, i) * fps);
        const length = Math.round(calloutSeconds(scene.callout) * fps);
        const duration = Math.round(scene.seconds * fps);
        const voice = tracks[i]?.voice;
        return (
          <Sequence key={scene.callout} name={`Scene ${i + 1}`} from={start} durationInFrames={duration}>
            {voice && <Audio src={voice.src} from={Math.round(voice.at * fps)} />}
            <Sequence name="Callout" from={duration - length} durationInFrames={length}>
              <Callout scene={scene} view={view} recording={tracks[i]?.recording} />
            </Sequence>
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
}
