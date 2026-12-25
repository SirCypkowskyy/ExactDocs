// The one space of the promotional film, and the camera in it. A unit is a pixel of the recorded
// window: the page of the app stands at depth 0 with its left top corner at 0, 0.
import { go, mix } from "./intro-time.ts";
import type { Box } from "./recording.ts";

export interface Point {
  x: number;
  y: number;
  z: number;
}
export const PERSPECTIVE = 2400;
export const PAGE: Box = { x: 0, y: 0, width: 1440, height: 810 };

/** What comes in front of the page: a unit is so many pixels of the frame there. */
export const NEAR = 2.2;
const PROOF = 2300;
export const FRONT = PROOF - PERSPECTIVE / NEAR;
/** The place in front of the page that is seen at `x`, `y` of the frame, for a camera that looks
 * straight at the middle of the page. */
export const seenAt = (x: number, y: number): Point => ({
  x: 720 + (x - 960) / NEAR,
  y: 405 + (y - 540) / NEAR,
  z: FRONT,
});

/** It looks at x, y, z from `far` away, `yaw` and `pitch` degrees from straight ahead. */
export interface Camera extends Point {
  far: number;
  yaw: number;
  pitch: number;
}
export function cameraAt(frame: number): Camera {
  const [page, drift, out] = [go(frame, "page"), go(frame, "drift"), go(frame, "out")];
  const z = FRONT * out;
  /** How far it is from the page, whatever it turns around. */
  const back = mix(mix(774, 2340, page), PROOF, out);
  return {
    x: mix(188, 720, page),
    y: mix(173.5, 405, page),
    z,
    far: back - z,
    yaw: (-13 * page + 4 * drift) * (1 - out),
    pitch: (5 * page - 1.5 * drift) * (1 - out),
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
