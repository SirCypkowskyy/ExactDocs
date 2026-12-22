// Where things go in a frame: the part of the page the camera shows, and the callout beside its
// target. Plain functions of the recording, so they can be tested without rendering.
import { type Box, PAGE, type Recording } from "./recording.ts";

export const FRAME = { width: 1920, height: 1080 };
/** Page to frame at no zoom. The page is recorded at 2 pixels per CSS pixel: sharp up to 1.5x. */
const FIT = FRAME.width / PAGE.width;
const MAX_ZOOM = 2 / FIT;
const MARGIN = 40; // CSS pixels kept around what the camera frames
/** Kept free of callouts: a player draws its captions there. */
const CAPTIONS = 150;
const GAP = 34; // from the target to the callout, room for its tail
export const CALLOUT = { width: 760, height: 190 }; // the most a callout takes: 12 words on two lines

/** The most it takes beside its target, over the end of a target as wide as the page. */
export const BESIDE = 520;

/** The page point in the middle of the frame, and the zoom. */
export interface View {
  zoom: number;
  x: number;
  y: number;
}

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

/** The view that frames `box` as large as stays sharp; the whole page without one. */
export function viewOf(box?: Box): View {
  if (!box) return { zoom: 1, x: PAGE.width / 2, y: PAGE.height / 2 };
  const zoom = clamp(
    Math.min(PAGE.width / (box.width + 2 * MARGIN), PAGE.height / (box.height + 2 * MARGIN)),
    1,
    MAX_ZOOM,
  );
  const halfWidth = PAGE.width / zoom / 2;
  const halfHeight = PAGE.height / zoom / 2;
  return {
    zoom,
    x: clamp(box.x + box.width / 2, halfWidth, PAGE.width - halfWidth),
    y: clamp(box.y + box.height / 2, halfHeight, PAGE.height - halfHeight),
  };
}

export const between = (from: View, to: View, progress: number): View => ({
  zoom: from.zoom + (to.zoom - from.zoom) * progress,
  x: from.x + (to.x - from.x) * progress,
  y: from.y + (to.y - from.y) * progress,
});

/** A page point in frame pixels. */
export const project = (view: View, x: number, y: number) => ({
  x: FRAME.width / 2 + (x - view.x) * view.zoom * FIT,
  y: FRAME.height / 2 + (y - view.y) * view.zoom * FIT,
});

export interface Placement {
  /** A point on the callout's edge that faces the target; without a tail, on its lower edge. */
  x: number;
  y: number;
  side: "below" | "above" | "left" | "right" | "none";
  /** How far along the callout's width that point is, 0 to 1: the callout may be narrower than
   * `CALLOUT`, and its tail stays on it. */
  along: number;
}

/** On `side` if given, else below the target, above it, or over the page without a tail. */
export function place(view: View, target?: Box, side?: Recording["side"]): Placement {
  const low = FRAME.height - CAPTIONS;
  const free: Placement = { x: FRAME.width / 2, y: low, side: "none", along: 0.5 };
  if (!target) return free;
  const from = project(view, target.x, target.y);
  const to = project(view, target.x + target.width, target.y + target.height);
  if (side === "left" || side === "right") {
    const y = clamp((from.y + to.y) / 2, 40 + CALLOUT.height / 2, low - CALLOUT.height / 2);
    const x = side === "left" ? Math.max(from.x - GAP, 40 + BESIDE) : Math.min(to.x + GAP, FRAME.width - 40 - BESIDE);
    return { x, y, side, along: 0.5 };
  }
  const x = clamp((from.x + to.x) / 2, 100, FRAME.width - 100);
  const [left, right] = [x - 40, FRAME.width - 40 - x]; // the room on both sides
  const half = CALLOUT.width / 2;
  const along = left < half ? left / CALLOUT.width : right < half ? 1 - right / CALLOUT.width : 0.5;
  const below = to.y + GAP + CALLOUT.height <= low;
  if (side !== "above" && below) return { x, y: to.y + GAP, side: "below", along };
  if (from.y - GAP - CALLOUT.height >= 40) return { x, y: from.y - GAP, side: "above", along };
  return free;
}
