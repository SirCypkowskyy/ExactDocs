// How the mole moves in the intro and the outro. All numbers are in the units of the logo's file, or
// degrees, from where the file has each part: REST is the file. Times are frames, 60 a second.
import { Easing, interpolate, spring } from "remotion";

export interface Paw {
  x: number;
  y: number;
  /** Around the wrist. */
  turn: number;
}
export interface Pose {
  /** The body over its feet, to the right. */
  lean: number;
  /** The headlamp: 0.06 when it is pressed in by 6%. */
  press: number;
  /** 0 is as in the file, 1 is a blink. */
  blink: number;
  nose: number;
  /** The page turns around the paw that still holds it. */
  page: number;
  rightPaw: Paw;
  leftPaw: Paw;
}
const DOWN: Paw = { x: 0, y: 0, turn: 0 };
export const REST: Pose = {
  lean: 0,
  press: 0,
  blink: 0,
  nose: 0,
  page: 0,
  rightPaw: DOWN,
  leftPaw: DOWN,
};

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const FPS = 60;

/** 0 to 1 from frame `at`, in about `seconds`, with a small follow-through. */
function soft(frame: number, at: number, seconds: number, bounce = 0.14): number {
  // What is left by then is far under a pixel, and the still frame has to be the file exactly.
  if (frame - at > 1.4 * seconds * FPS) return 1;
  const speed = (2 * Math.PI) / seconds;
  const config = { mass: 1, stiffness: speed ** 2, damping: 2 * (1 - bounce) * speed };
  return spring({ frame: frame - at, fps: FPS, config });
}

/** 0 to 1 in `length` frames from `at`, for a paw on its way back: it lands a little too far, and settles. */
const settle = (frame: number, at: number, length = 24) =>
  interpolate(frame, [at, at + length], [0, 1], { ...clamp, easing: Easing.bezier(0.45, 0, 0.35, 1) }) +
  0.05 * pulse(frame, at + length - 7, 16);

/** Up and back to 0, once, in `length` frames. */
const pulse = (frame: number, at: number, length: number) =>
  frame <= at || frame >= at + length ? 0 : Math.sin((Math.PI * (frame - at)) / length) ** 2;

/** The right paw's way from the page (0) to just before the headlamp (1): along the edge of the body,
 * outside of the eye and the cheek. A little under 0 it presses the page, over 1 the lamp. */
function reach(way: number): Paw {
  const curve = (b: number, c: number, d: number) =>
    3 * (1 - way) ** 2 * way * b + 3 * (1 - way) * way ** 2 * c + way ** 3 * d;
  return {
    x: curve(-14, -24, 9),
    y: curve(-14, -70, -73),
    // The hand hangs behind the wrist on its way, and arrives last.
    turn: -30 * way + 26 * Math.sin(Math.PI * Math.min(1, Math.max(0, way))),
  };
}

/** He reaches up from frame `at` and taps the lamp 26 frames later; from `back` the paw returns in
 * `length` frames. */
function tap(frame: number, at: number, back: number, length = 24): Pose {
  const hit = at + 26;
  const up = interpolate(frame, [at, hit - 4], [0, 1], {
    ...clamp,
    easing: Easing.bezier(0.45, 0, 0.35, 1),
  });
  const down = settle(frame, back, length);
  const land = back + length - 10;
  // The last bit is the tap itself; then the paw rests beside the lamp and lets the light out.
  const push = interpolate(frame, [hit - 7, hit - 4, hit, hit + 3, hit + 12], [0, -0.6, 1, 1, -1.2], clamp) * Math.max(0, 1 - down);
  const paw = reach(up * (1 - down));
  const away = soft(frame, at + 3, 0.4) - soft(frame, land, 0.36);
  const page = -2.6 * away - 2 * pulse(frame, land - 3, 22);
  return {
    ...REST,
    // The weight goes over to the other foot before the paw leaves, and comes back after it.
    lean: 1.7 * (soft(frame, at - 4, 0.45, 0.05) - soft(frame, back + 3, 0.5, 0.05)) - 0.5 * pulse(frame, hit - 1, 12),
    press: 0.06 * interpolate(frame, [hit - 1, hit, hit + 3, hit + 8], [0, 1, 1, 0], clamp),
    page,
    rightPaw: { x: paw.x + 4 * push, y: paw.y - 2.4 * push, turn: paw.turn },
    leftPaw: { x: 0, y: -0.3 * page, turn: 0.8 * page },
  };
}

/** The lamp is on from this frame of the intro, and off from this one of the outro. */
export const ON = 27;
export const OFF = 228;

export function introPose(frame: number): Pose {
  // It is dark until the tap, so the light finds his paw on the lamp. It stays there for a moment.
  const pose = tap(frame, ON - 26, ON + 14, 32);
  return {
    ...pose,
    // He looks over to the word while his light moves along it.
    lean: pose.lean + 2.6 * (soft(frame, 64, 0.45, 0.05) - soft(frame, 86, 0.5, 0.05)),
    blink: pulse(frame, 47, 11),
    nose: pulse(frame, 62, 9) - 0.7 * pulse(frame, 70, 9),
  };
}

export function outroPose(frame: number): Pose {
  if (frame > 150) return tap(frame, OFF - 26, OFF + 5);
  const up = soft(frame, 24, 0.42) - settle(frame, 78);
  const swing = Math.sin((2 * Math.PI * (frame - 38)) / 21) * interpolate(frame, [34, 43, 70, 86], [0, 1, 1, 0], clamp);
  const page = -2.6 * (soft(frame, 27, 0.4) - soft(frame, 91, 0.3)) - 1.4 * pulse(frame, 93, 17);
  return {
    ...REST,
    // He leans away from the paw, and rocks a little with it.
    lean: 2.6 * (soft(frame, 20, 0.45, 0.05) - soft(frame, 81, 0.42, 0.05)) - 1.1 * swing,
    page,
    rightPaw: {
      x: -7 * up - 14 * Math.sin(Math.PI * Math.min(1, Math.max(0, up))) + 6 * swing,
      y: -52 * up,
      turn: -68 * up + 42 * swing,
    },
    leftPaw: { x: 0, y: -0.3 * page, turn: 0.8 * page },
  };
}
