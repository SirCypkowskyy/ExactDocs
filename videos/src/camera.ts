// Where a film of a page is at a frame: its picture, what the camera sees, and the pointer.
import { Easing, interpolate } from "remotion";
import { KEY, type Shot, STAGE, type Thing } from "./recording.ts";
import type { SoundName } from "./sound.tsx";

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
/** A stay on something: on the `target` of a piece, `x` and `y` of its width and height into it. */
type On = Stay & { on?: string };
/** The band under the picture has the captions. */
export const PICTURE = { width: 1920, height: (STAGE.height * 1920) / STAGE.width };
/** The height of the address bar over it. */
export const BAR = 72;

/** What happens in a film, and when. The pieces and the names are those of the recorder. */
export class Timeline {
  readonly cues: Cue[] = [];
  readonly looks: Look[] = [{ at: 0, left: 0, top: 0, zoom: 1 }];
  readonly sounds: [name: SoundName, at: number][] = [];
  /** When a terminal or a graphic lies over the film. */
  readonly covered: [from: number, to: number][] = [];
  /** When the browser's address bar is in the picture, and when someone clicks into it. */
  bar?: { from: number; to: number; click: number };
  private readonly rests: On[] = [];

  /** `piece` starts at `at`. */
  show(piece: string, at: number) {
    const last = this.cues.at(-1);
    if (last && last[1] > at) throw new Error(`${piece} at ${at} comes before ${last[0]} at ${last[1]}`);
    this.cues.push([piece, at]);
    return this;
  }
  /** The page scrolls, with the wheel's ticks. */
  scroll(piece: string, at: number, ticks = 4) {
    for (let i = 0; i < ticks; i++) this.sounds.push(["tick", at + 12 + i * 9]);
    return this.show(piece, at);
  }
  /** Typing `letters` letters; not every one of them is heard. */
  type = (piece: string, at: number, letters: number) => this.keys(at, letters).show(piece, at);
  /** The sound of typing `letters` letters. */
  keys(at: number, letters: number) {
    for (let i = 0; i < letters; i += 2) this.sounds.push([`key-${((i / 2) * 3) % 8}`, at + Math.round(i * KEY * 60)]);
    return this;
  }
  /** The pointer gets to the target of the piece `<name>` at `at`. */
  hover(piece: string, at: number, x = 0.6, y = 0.6) {
    this.rests.push({ at, x, y, on: piece });
    return this.show(piece, at - 4);
  }
  /** The pointer gets to the target of `<piece>-hover` and clicks at `at`. */
  click(piece: string, at: number, x = 0.6, y = 0.6) {
    this.rests.push({ at: at - 10, x, y, on: `${piece}-hover`, click: at });
    return this.show(`${piece}-hover`, at - 12).show(piece, at);
  }
  /** The pointer gets to a place on the page, with nothing under it that answers. */
  rest(at: number, x: number, y: number, cut?: boolean) {
    this.rests.push({ at, x, y, cut });
    return this;
  }
  look(at: number, left: number, top: number, zoom: number, cut?: boolean) {
    this.looks.push({ at, left, top, zoom, cut });
    return this;
  }
  /** The camera backs off until it sees the browser's address bar, and the address is selected at
   * `click`. It is back at `to`. */
  address(from: number, click: number, to: number) {
    this.bar = { from, to, click };
    this.rests.push({ at: click - 10, x: 640, y: BAR / -2 / (PICTURE.width / STAGE.width) + 4, click });
    return this;
  }
  /** Back to the whole page. */
  wide = (at: number, cut?: boolean) => this.look(at, 0, 0, 1, cut);
  cover(from: number, to: number) {
    this.covered.push([from, to]);
    return this;
  }
  /** Where the pointer stays on the recorded pages. */
  stays = (film: Record<string, Shot>): Stay[] =>
    this.rests.map(({ on, ...stay }) => {
      if (!on) return stay;
      const box = film[on]?.parts.target;
      if (!box) throw new Error(`the film has no target ${on}`);
      return { ...stay, x: box.x + box.width * stay.x, y: box.y + box.height * stay.y };
    });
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

/** How much of the way to the address bar the camera is at `frame`, from 0 to 1. */
export function barAt({ bar }: Timeline, frame: number): number {
  if (!bar) return 0;
  const easing = Easing.bezier(0.65, 0, 0.35, 1);
  return interpolate(frame, [bar.from, bar.from + 40, bar.to - 40, bar.to], [0, 1, 1, 0], { ...clamp, easing });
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
