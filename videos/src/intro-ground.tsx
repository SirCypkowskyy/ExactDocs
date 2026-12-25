// What everything in the promotional film stands on. Its colours are the ones of the versions: gold is
// v1.3.0 and the mole's lamp, green is v1.4.0. Each one grows out of a shape that is on screen.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { controlAt, DOT } from "./intro-app.tsx";
import { seamBehind } from "./intro-camera.ts";
import { Frame } from "./intro-letters.tsx";
import { BRIGHT, LAMP, NEWER } from "./intro-look.ts";
import { cameraAt, project } from "./intro-space.ts";
import { ANSWER, COMMAND, DARK, DROP, ease, FLOOD, HOME, mix } from "./intro-time.ts";
import { MOLE } from "./intro-word.tsx";
import { headlamp } from "./logo.tsx";
import type { Box } from "./recording.ts";

const WIDE = 2300;

/** The lamp's disc, until it is the ground. */
export function Flood() {
  const frame = useCurrentFrame();
  const { x, y } = headlamp(MOLE);
  return (
    <Frame>
      <circle cx={x} cy={y} r={WIDE * ease(frame, FLOOD, 54) ** 1.4} fill={LAMP} />
    </Frame>
  );
}

/** The ground of the question, of the app, and of the command at the end. */
export function Ground({ marked }: { marked: Box }) {
  const frame = useCurrentFrame();
  if (frame > HOME) return <AbsoluteFill style={{ background: BRIGHT }} />;
  if (frame >= DARK + 60) {
    // Two halves, and at the end the bright ground comes out from between them.
    const seam = seamBehind(frame);
    const opens = 541 * ease(frame, COMMAND - 26, 44);
    return (
      <>
        {opens > 0 && <AbsoluteFill style={{ background: BRIGHT }} />}
        <Frame>
          <rect width={1920} height={Math.max(0, seam - opens)} fill={LAMP} />
          <rect
            y={seam + opens}
            width={1920}
            height={Math.max(0, 1080 - seam - opens)}
            fill={NEWER}
          />
        </Frame>
      </>
    );
  }
  const camera = cameraAt(frame);
  const corner = project(camera, { x: marked.x, y: marked.y, z: DOT.z });
  /** The row of the menu that is chosen opens into the ground of the page. */
  const go = ease(frame, DROP - 3, 34);
  const control = project(camera, controlAt(frame));
  const radius = WIDE * ease(frame, ANSWER - 12, 62) ** 1.5;
  return (
    <>
      <AbsoluteFill style={{ background: BRIGHT }} />
      <Frame>
        {go > 0 && (
          <rect
            x={mix(corner.x, -20, go)}
            y={mix(corner.y, -20, go)}
            width={mix(marked.width * corner.size, 1960, go)}
            height={mix(marked.height * corner.size, 1120, go)}
            rx={18 * (1 - go)}
            fill={LAMP}
          />
        )}
        {radius > 1 && <circle cx={control.x} cy={control.y} r={radius} fill={NEWER} />}
      </Frame>
    </>
  );
}
