// Where a film of a page is at a frame: its picture, what the camera sees, and the pointer.
import { Easing, interpolate } from "remotion";
import type { Shot } from "./recording.ts";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
/** The page that was filmed (STAGE in e2e/film.ts). */
export const PAGE = { width: 1280, height: 720 };

/** A piece of the film starts at `at`, and its last picture stays until the next piece. */
export type Cue = [shot: string, at: number];
/** The camera looks at `x`, `y` from `at` on, `zoom` times closer than the whole page. It gets there in
 * the second before, or at once at a `cut`. */
export interface Look {
  at: number;
  x: number;
  y: number;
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
  const views = looks.map(({ at, x, y, zoom, cut }) => {
    const [width, height] = [PAGE.width / zoom, PAGE.height / zoom];
    const inside = (middle: number, size: number, all: number) =>
      Math.max(0, Math.min(all - size, middle - size / 2));
    return { at, cut, width, left: inside(x, width, PAGE.width), top: inside(y, height, PAGE.height) };
  });
  let { left, top, width } = views[0];
  for (const view of views.slice(1)) {
    const easing = Easing.bezier(0.65, 0, 0.35, 1);
    const go = view.cut ? Number(frame >= view.at) : interpolate(frame, [view.at - 60, view.at], [0, 1], { ...clamp, easing });
    left += (view.left - left) * go;
    top += (view.top - top) * go;
    width += (view.width - width) * go;
  }
  return { left, top, zoom: PAGE.width / width };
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
