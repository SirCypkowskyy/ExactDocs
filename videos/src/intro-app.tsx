// The pages of the app and of GitHub, seen by a camera that knows where the line of the film is.
import { AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { useFilm } from "./assets.ts";
import { pictureAt, pointerAt, type Stay } from "./camera.ts";
import {
  BEAT,
  clamp,
  GROUND,
  glide,
  IMAGE,
  LETTER,
  LINE,
  Moving,
  Underline,
} from "./intro-line.tsx";
import { type Shot, STAGE } from "./recording.ts";

/** What the camera sees: the CSS pixel at the left and top edge, and how many times closer it is. */
interface View {
  left: number;
  top: number;
  size: number;
}
const FULL: View = { left: 0, top: 0, size: 1920 / STAGE.width };

function between(from: View, to: View, go: number): View {
  // The width of what is seen changes evenly, or the end of a move would feel slow.
  const wide = 1 / from.size + (1 / to.size - 1 / from.size) * go;
  return {
    left: from.left + (to.left - from.left) * go,
    top: from.top + (to.top - from.top) * go,
    size: 1 / wide,
  };
}

function Picture({ file, view }: { file: string; view: View }) {
  return (
    <Img
      src={staticFile(file)}
      style={{
        position: "absolute",
        width: STAGE.width,
        transformOrigin: "0 0",
        transform: `scale(${view.size}) translate(${-view.left}px, ${-view.top}px)`,
      }}
    />
  );
}

/** The view that puts the docker command of `shot` on the line. */
function atLine(shot: Shot): View {
  const command = shot.things.filter(({ name }) => name.startsWith("docker pull")).at(-1);
  if (!command) throw new Error("the piece doesn't show the command");
  const wide = shot.things.find(({ name }) => name.startsWith("docker pull"))?.width ?? 0;
  const size = (LETTER * "docker pull registry.acme.invalid/payments:1.3".length) / wide;
  return {
    size,
    left: command.x - LINE.x / size,
    top: command.y + command.height / 2 - LINE.y / size,
  };
}

const PICK = 6 * BEAT;
const SWITCH = 10 * BEAT;
const DOWN = 12 * BEAT;
/** How long the light needs to cross the page. For so long two versions are on the screen. */
const WAVE = 32;
/** The version picker and what changes with it, without cutting a control. */
const CLOSE: View = { left: 10, top: 126, size: FULL.size * 1.45 };

/** The app: from the line back to the whole page, to the version picker, through the light of the
 * other version, and down to the same line there. Frames count from its first one. */
export function App() {
  const frame = useCurrentFrame();
  const film = useFilm("intro");
  if (!film) return null;
  const [from, to] = [atLine(film.newer), atLine(film["older-down"])];
  const viewOf = (at: number) => {
    let view = between(from, FULL, interpolate(at, [BEAT - 4, 3 * BEAT + 4], [0, 1], glide));
    view = between(view, CLOSE, interpolate(at, [PICK + 6, PICK + 62], [0, 1], glide));
    return between(view, to, interpolate(at, [DOWN, 14 * BEAT], [0, 1], glide));
  };
  const view = viewOf(frame);
  const last = viewOf(frame - 1);
  const zooms = Math.log(view.size / last.size);
  const newer = pictureAt(
    film,
    [
      ["newer", 0],
      ["newer-up", 3 * BEAT + 8],
      ["picker-hover", PICK - 8],
      ["picker", PICK],
      ["older-hover", SWITCH - 30],
    ],
    frame,
  );
  const older = pictureAt(
    film,
    [
      ["older", 0],
      ["older-down", DOWN + 3],
    ],
    frame,
  );
  const item = film["older-hover"].parts.target;
  const lamp = { x: item.x - 16, y: item.y + 9 };
  const go = interpolate(frame, [SWITCH, SWITCH + WAVE], [0, 1], {
    ...clamp,
    easing: Easing.bezier(0.3, 0, 0.3, 1),
  });
  const radius = go * 1250;
  const center = { x: (lamp.x - view.left) * view.size, y: (lamp.y - view.top) * view.size };
  const wave = radius * (view.size / FULL.size) * 1.67;
  const stays: Stay[] = [
    { at: 0, x: 620, y: 620 },
    { at: PICK - 6, x: 226, y: 173, click: PICK },
    { at: SWITCH - 14, x: 118, y: 255, click: SWITCH },
    { at: SWITCH + 70, x: 262, y: 660 },
  ];
  const pointer = pointerAt(stays, frame);
  const pressed = Math.min(
    ...[PICK, SWITCH].map((at) =>
      interpolate(frame, [at - 5, at, at + 3, at + 12], [1, 0.8, 0.8, 1], clamp),
    ),
  );
  /** What is another in this version lights up when the light gets there. */
  const changed = [
    { x: 70, y: 157, width: 58, height: 25 },
    { x: 412, y: 148, width: 232, height: 27 },
    { x: 565, y: 230, width: 119, height: 28 },
  ];
  return (
    <div style={{ position: "absolute", inset: 0, perspective: 2600 }}>
      {/* The camera leans into its moves, and is straight when it rests. */}
      <AbsoluteFill
        style={{
          transform: `rotateX(${Math.max(-7, Math.min(7, zooms * 190))}deg) rotateY(${Math.max(-6, Math.min(6, zooms * -150))}deg)`,
        }}
      >
        <Moving id="page" speed={(view.top - last.top) * view.size * 0.7}>
          {frame < SWITCH + WAVE && <Picture file={newer} view={view} />}
          {frame >= SWITCH && (
            <AbsoluteFill
              style={
                go < 1
                  ? {
                      maskImage: `radial-gradient(circle at ${center.x}px ${center.y}px, #000 ${Math.max(0, wave - 24)}px, transparent ${wave}px)`,
                    }
                  : undefined
              }
            >
              <Picture file={older} view={view} />
              {changed.map(({ x, y, width, height }) => {
                const far = Math.hypot(x - lamp.x, y - lamp.y);
                return (
                  <div
                    key={x}
                    style={{
                      position: "absolute",
                      left: (x - view.left) * view.size,
                      top: (y - view.top) * view.size,
                      width: width * view.size,
                      height: height * view.size,
                      borderRadius: 5 * view.size,
                      background: "#4d4216",
                      mixBlendMode: "lighten",
                      opacity:
                        interpolate(radius, [far + width, far + width + 130], [0, 1], clamp) *
                        interpolate(frame, [DOWN - 8, DOWN + 4], [1, 0], clamp),
                    }}
                  />
                );
              })}
            </AbsoluteFill>
          )}
        </Moving>
        {go > 0 && go < 1 && (
          <AbsoluteFill
            style={{
              mixBlendMode: "screen",
              background: `radial-gradient(circle at ${center.x}px ${center.y}px, transparent ${Math.max(0, wave - 520)}px, rgb(245 197 66 / 0.1) ${Math.max(1, wave - 60)}px, rgb(255 226 150 / 0.26) ${Math.max(2, wave - 5)}px, transparent ${wave + 14}px)`,
            }}
          />
        )}
        {frame > 4 * BEAT && frame < DOWN && (
          <svg
            viewBox="0 0 24 32"
            style={{
              position: "absolute",
              left: (pointer.x - view.left) * view.size - 5,
              top: (pointer.y - view.top) * view.size - 5,
              width: 57,
              height: 76,
              transformOrigin: "5px 5px",
              scale: String(pressed),
            }}
          >
            <title>Pointer</title>
            <path
              d="M2 2 V25 L8 19.5 L12 29 L16.5 27 L12.5 17.8 H21 Z"
              fill={GROUND}
              stroke="#f3f1ec"
              strokeWidth={2}
              strokeLinejoin="round"
            />
          </svg>
        )}
      </AbsoluteFill>
    </div>
  );
}

/** The page of the same file on GitHub: first the line, then all of it, with its path and commit. */
export function Hub() {
  const frame = useCurrentFrame();
  const film = useFilm("connect-agent");
  if (!film) return null;
  const line = atLine(film["hub-docker"]);
  const view = between(line, FULL, interpolate(frame, [20, 50], [0, 1], glide));
  const [x, y] = [(line.left - view.left) * view.size, (line.top - view.top) * view.size];
  return (
    <AbsoluteFill style={{ background: "#0d1117" }}>
      <AbsoluteFill
        style={{
          transformOrigin: "0 0",
          transform: `translate(${x}px, ${y}px) scale(${view.size / line.size})`,
        }}
      >
        <Picture file={film["hub-docker"].pictures.at(-1)?.file ?? ""} view={line} />
        <Underline {...IMAGE} grow={1} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
}
