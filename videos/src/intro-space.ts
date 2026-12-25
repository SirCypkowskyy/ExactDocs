// The one space of the promotional film, and the camera in it. A unit is a pixel of the recorded
// window: the page of the app stands at depth 0 with its left top corner at 0, 0. Behind it is the
// window of the agents.
import { ANSWER, AWAY, BACK, CLOSE, DROP, FLIP, MENU, OUT, path, type Step } from "./intro-time.ts";
import type { Box } from "./recording.ts";

export interface Point {
  x: number;
  y: number;
  z: number;
}
export const PERSPECTIVE = 2400;
export const PAGE: Box = { x: 0, y: 0, width: 1440, height: 810 };

/** The two parts in front of the page: the letters of the command are this much larger there. */
const NEAR = 2.2;
const PROOF = 2300;
export const FRONT = PROOF - PERSPECTIVE / NEAR;
/** A place in front of the page that is seen at `x`, `y` of the frame, for a camera that looks
 * straight at the middle of the page. */
const seenAt = (x: number, y: number, z: number): Point => ({
  x: 720 + ((x - 960) * (PROOF - z)) / PERSPECTIVE,
  y: 405 + ((y - 540) * (PROOF - z)) / PERSPECTIVE,
  z,
});
export const CONTROL_FRONT = seenAt(186, 330, FRONT - 90);
export const CODE_FRONT = seenAt(186, 474, FRONT);

/** The middle of the agents' window, and how it is turned. */
export const WINDOW = { x: 720, y: 405, z: -1300, width: 1500, height: 830, deep: 26 };
const HANGS = WINDOW.z + PERSPECTIVE / 1.05;

/** It looks at x, y, z from `far` away, `yaw` and `pitch` degrees from straight ahead. */
export interface Camera extends Point {
  far: number;
  yaw: number;
  pitch: number;
}
export function cameraAt(frame: number): Camera {
  const along = (first: number, ...steps: Step[]) => path(frame, first, ...steps);
  const z = along(0, [OUT, FRONT, 120], [BACK, 0, 120], [AWAY, WINDOW.z, 150]);
  /** How far it is from the page, whatever it turns around. */
  const back = along(
    790,
    [MENU, 774, 260],
    [DROP, 2340, 130],
    [OUT, PROOF, 150],
    [BACK, 2270, 150],
    [AWAY, HANGS + 60, 150],
    // It makes room for the window to turn.
    [FLIP - 10, HANGS + 520, 90],
    [FLIP + 44, HANGS, 110],
  );
  return {
    x: along(188, [DROP, 720, 130]),
    y: along(173.5, [DROP, 405, 130]),
    z,
    far: back - z,
    yaw: along(
      0,
      [DROP, -15, 130],
      [OUT, -5, 150],
      [ANSWER - 60, 5, 300],
      [BACK, 11, 150],
      [AWAY, 0, 170],
    ),
    pitch: along(0, [DROP, 6, 130], [OUT, 2, 150], [BACK, 4, 130], [AWAY, 0, 170]),
  };
}

const RAD = Math.PI / 180;
/** A point turned around the upright axis as `rotateY` does. */
export const turned = ({ x, y, z }: Point, degrees: number): Point => {
  const [cos, sin] = [Math.cos(degrees * RAD), Math.sin(degrees * RAD)];
  return { x: x * cos + z * sin, y, z: z * cos - x * sin };
};

/** Where a point is in the frame, and how large a unit is there. */
export function project(camera: Camera, point: Point) {
  const side = turned(
    { x: point.x - camera.x, y: point.y - camera.y, z: point.z - camera.z },
    camera.yaw,
  );
  const [cos, sin] = [Math.cos(camera.pitch * RAD), Math.sin(camera.pitch * RAD)];
  const size = PERSPECTIVE / (camera.far - (side.y * sin + side.z * cos));
  return { x: 960 + side.x * size, y: 540 + (side.y * cos - side.z * sin) * size, size };
}

export const worldTransform = ({ x, y, z, far, yaw, pitch }: Camera) =>
  `translate(960px, 540px) translateZ(${PERSPECTIVE - far}px) rotateX(${pitch}deg) rotateY(${yaw}deg) translate3d(${-x}px, ${-y}px, ${-z}px)`;

/** How the app is turned and moved to the side when the camera goes past it. */
export const appAt = (frame: number) => ({
  turn: path(frame, 0, [AWAY, 38, 150]),
  aside: path(frame, 0, [AWAY, -2300, 150]),
});

/** How the agents' window is turned: Claude Code, Codex, and its edge. */
export const windowTurn = (frame: number) =>
  path(
    frame,
    24,
    [AWAY, 6, 160],
    [AWAY + 60, 1, 320],
    [FLIP, 186, 124],
    [FLIP + 60, 179, 340],
    [CLOSE, 300, 84],
  );
/** From the page, or from the window's own middle, to the space. */
export function onApp(frame: number, point: Point): Point {
  const { turn, aside } = appAt(frame);
  const { x, y, z } = turned(point, turn);
  return { x: x + aside, y, z };
}
export function onWindow(frame: number, point: Point): Point {
  const { x, y, z } = turned(point, windowTurn(frame));
  return { x: x + WINDOW.x, y: y + WINDOW.y, z: z + WINDOW.z };
}
