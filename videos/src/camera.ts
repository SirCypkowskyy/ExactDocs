// Where a film of a page is at a frame: its picture, what the camera sees, and the pointer.
import { Easing, interpolate } from "remotion";
import { type Shot, STAGE, type Thing } from "./recording.ts";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** A piece of the film starts at `at`, and its last picture stays until the next piece. */
export type Cue = [shot: string, at: number];
/** From `at` on, the camera sees the page from `left` and `top`, `zoom` times closer than the whole
 * window. It gets there in the second before, or at once at a `cut`. */
export interface Look {
  at: number;
  left: number;
  top: number;
  zoom: number;
  cut?: boolean;
}
/** The pointer is at `x`, `y` from `at` on and clicks at `click`. */
export interface Stay {
  at: number;
  x: number;
  y: number;
  click?: number;
  cut?: boolean;
}
export interface Spoken {
  line: string;
  /** The first frame of her voice. */
  at: number;
}
/** The picture at `frame`. */
export function pictureAt(film: Record<string, Shot>, cues: Cue[], frame: number): string {
  for (const [shot, at] of cues.toReversed()) {
    if (at > frame) continue;
    if (!film[shot]) throw new Error(`the film has no piece ${shot}`);
    const picture = film[shot].pictures.findLast((p) => p.at * 60 <= frame - at + 1e-6);
    if (picture) return picture.file;
  }
  return film[cues[0][0]].pictures[0].file;
}

/** The part of the page the camera sees at `frame`: it never looks past the page's edges. */
export function viewAt(looks: Look[], frame: number) {
  const views = looks.map(({ at, cut, zoom, ...look }) => {
    const width = STAGE.width / zoom;
    const left = Math.min(look.left, STAGE.width - width);
    return { at, cut, width, left, top: Math.min(look.top, STAGE.height - STAGE.height / zoom) };
  });
  let { left, top, width } = views[0];
  for (const view of views.slice(1)) {
    const easing = Easing.bezier(0.65, 0, 0.35, 1);
    const go = view.cut ? Number(frame >= view.at) : interpolate(frame, [view.at - 60, view.at], [0, 1], { ...clamp, easing });
    left += (view.left - left) * go;
    top += (view.top - top) * go;
    width += (view.width - width) * go;
  }
  return { left, top, zoom: STAGE.width / width };
}

/** What the edge of the frame cuts at `frame`, if the camera and the page rest then. */
export function cutAt(film: Record<string, Shot>, cues: Cue[], looks: Look[], frame: number): Thing[] {
  const view = viewAt(looks, frame);
  const [shot, from] = cues.findLast(([, at]) => at <= frame) ?? cues[0];
  const moves = [frame - 1, frame + 1].some((other) => {
    const { left, top, zoom } = viewAt(looks, other);
    return left !== view.left || top !== view.top || zoom !== view.zoom;
  });
  if (moves || frame - from <= (film[shot].pictures.at(-1)?.at ?? 0) * 60) return [];
  const [right, bottom] = [view.left + STAGE.width / view.zoom, view.top + STAGE.height / view.zoom];
  return film[shot].things.filter(({ x, y, width, height, cut }) => {
    const seen = x < right - 1 && x + width > view.left + 1 && y < bottom - 1 && y + height > view.top + 1;
    const whole = x >= view.left - 1 && x + width <= right + 1 && y >= view.top - 1 && y + height <= bottom + 1;
    return seen && (cut || !whole);
  });
}

export function pointerAt(stays: Stay[], frame: number) {
  let { x, y } = stays[0];
  for (const stay of stays.slice(1)) {
    const far = Math.hypot(stay.x - x, stay.y - y);
    const time = Math.min(54, 26 + far / 16);
    const easing = Easing.bezier(0.5, 0, 0.15, 1);
    const go = stay.cut ? Number(frame >= stay.at) : interpolate(frame, [stay.at - time, stay.at], [0, 1], { ...clamp, easing });
    [x, y] = [x + (stay.x - x) * go, y + (stay.y - y) * go];
  }
  return { x, y };
}
