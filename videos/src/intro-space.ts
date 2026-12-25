// The one space of the promotional film, and the camera in it. A unit is a pixel of the recorded
// window: the page of the app stands at depth 0 with its left top corner at 0, 0.
import { ANSWER, DARK, DROP, FLIP, MENU, OUT, path, type Step } from "./intro-time.ts";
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

/** The window of the two agents. It is the code block, grown: a letter of its is as large as one of the
 * page (8.4 units), and the last command is where it was. In its own units a letter is 16.6 wide. */
export const WINDOW = { width: 1500, height: 830, deep: 26, scale: 8.4005 / 16.6 };
/** The last command in the code block, from its corner: its first letter, and its middle. */
export const COMMAND_IN_CODE = { x: 20, y: 72.05 };
/** The same letter of Claude Code's last command, from the middle of the window. */
export const COMMAND_IN_WINDOW = { x: 64 + 2 * 16.6 - 750, y: 62 + 59 + 12.5 * 50 - 415 };
/** The browser puts the picture in the window half a pixel of the frame from where the part had it. */
const OFF = { x: 0.19, y: 0.23 };
export const HANGS: Point = {
  x: CODE_FRONT.x + COMMAND_IN_CODE.x - COMMAND_IN_WINDOW.x * WINDOW.scale - OFF.x,
  y: CODE_FRONT.y + COMMAND_IN_CODE.y - COMMAND_IN_WINDOW.y * WINDOW.scale - OFF.y,
  z: FRONT,
};
/** From here the window is as wide as the frame has room for. */
const WHOLE = (WINDOW.scale * PERSPECTIVE) / 1.05;

/** It looks at x, y, z from `far` away, `yaw` and `pitch` degrees from straight ahead. */
export interface Camera extends Point {
  far: number;
  yaw: number;
  pitch: number;
}
export function cameraAt(frame: number): Camera {
  const along = (first: number, ...steps: Step[]) => path(frame, first, ...steps);
  const z = along(0, [OUT, FRONT, 120]);
  /** How far it is from the page, whatever it turns around. */
  const back = along(
    790,
    [MENU, 774, 260],
    [DROP, 2340, 130],
    [OUT, PROOF, 150],
    [DARK + 10, FRONT + WHOLE + 30, 150],
    // It makes room for the window to turn.
    [FLIP - 10, FRONT + WHOLE + 270, 90],
    [FLIP + 44, FRONT + WHOLE, 110],
  );
  return {
    x: along(188, [DROP, 720, 130], [DARK + 10, HANGS.x, 150]),
    y: along(173.5, [DROP, 405, 130], [DARK + 10, HANGS.y, 150]),
    z,
    far: back - z,
    yaw: along(
      0,
      [DROP, -15, 150],
      [OUT, -5, 150],
      [ANSWER - 60, 5, 260],
      [DARK, -7, 130],
      [DARK + 80, 0, 260],
    ),
    pitch: along(0, [DROP, 6, 150], [OUT, 2, 150], [DARK, 3, 120], [DARK + 80, 0, 260]),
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

/** How the agents' window is turned: Claude Code, its edge, Codex. */
export const windowTurn = (frame: number) =>
  path(frame, 0, [FLIP, 186, 124], [FLIP + 60, 180, 300]);
/** From the window's own middle and units to the space. */
export function onWindow(frame: number, point: Point): Point {
  const { x, y, z } = turned(point, windowTurn(frame));
  const { scale } = WINDOW;
  return { x: x * scale + HANGS.x, y: y * scale + HANGS.y, z: z * scale + HANGS.z };
}
