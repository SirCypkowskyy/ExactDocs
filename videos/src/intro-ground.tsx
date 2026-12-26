// What everything in the promotional film stands on. It is the app's own bright ground. Green fills it
// once, for v1.4.0, and the terminals stand on the blue of the route map. Each colour grows out of a
// thing that is on screen, and the bright ground comes back out of one.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { ADDRESSED, controlAt, LIT } from "./intro-app.tsx";
import { underAt } from "./intro-end.tsx";
import { Frame } from "./intro-letters.tsx";
import { BRIGHT, NEWER, STAGE } from "./intro-look.ts";
import { cameraAt, project } from "./intro-space.ts";
import { at, go, mix } from "./intro-time.ts";
import type { Box } from "./recording.ts";

const FULL: Box = { x: -30, y: -30, width: 1980, height: 1140 };
/** `from`, on its way to the whole frame. */
const growing = (from: Box, part: number) => ({
  x: mix(from.x, FULL.x, part),
  y: mix(from.y, FULL.y, part),
  width: mix(from.width, FULL.width, part),
  height: mix(from.height, FULL.height, part),
  rx: 11 * (1 - part),
});

/** Behind the parts of the app. */
export function Green() {
  const frame = useCurrentFrame();
  const { x, y } = project(cameraAt(frame), controlAt(frame));
  const radius = 2200 * go(frame, "green") ** 1.5 * (1 - go(frame, "controlOut")) ** 1.5;
  if (radius < 1) return null;
  return (
    <Frame>
      <circle cx={x} cy={y} r={radius} fill={NEWER} />
    </Frame>
  );
}

/** Over the config: the light on its address becomes the ground of the terminals. */
export function Stage() {
  const frame = useCurrentFrame();
  const { x, y, size } = project(cameraAt(frame), ADDRESSED);
  const line = { x, y, width: ADDRESSED.width * size, height: ADDRESSED.height * size };
  const part = go(frame, "ground");
  const colour = `color-mix(in oklab, ${STAGE} ${100 * Math.min(1, 3 * part)}%, ${LIT})`;
  return (
    <Frame>
      <rect {...growing(line, part)} fill={colour} opacity={Math.min(1, 12 * part)} />
    </Frame>
  );
}

/** The line under the last words, which opens to the bright ground. */
export function Under() {
  const frame = useCurrentFrame();
  if (frame < at("under")) return null;
  const { x, y, width, height, rx } = growing(underAt(frame), go(frame, "opens"));
  const edges = [y, 1920 - x - width, 1080 - y - height, x].map((edge) => `${edge}px`).join(" ");
  return <AbsoluteFill style={{ background: BRIGHT, clipPath: `inset(${edges} round ${rx}px)` }} />;
}
