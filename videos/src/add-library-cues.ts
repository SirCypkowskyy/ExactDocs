// When and where things happen in the take of scenes 2 to 5 of `add-library`. Frames of the take, and
// CSS pixels of the window that was filmed.
import type { Cue, Look, Spoken, Stay } from "./camera.ts";
import { frames, said, voiceFrame } from "./scenes.ts";

export const LINES: Spoken[] = [
  { line: "add-library-2", at: frames(0.3) },
  { line: "add-library-3", at: frames(8.5) },
  { line: "add-library-4", at: frames(16.9) },
  { line: "add-library-5", at: frames(21.5) },
];
/** The frame of the take in which she starts to say `word` of scene `scene`. */
const at = (scene: number, word: string) => {
  const line = `add-library-${scene}`;
  return LINES[scene - 2].at + said(line, word) - voiceFrame(line);
};

const code = at(2, "Code");
const copy = code + 60;
const app = copy + 40; // the cut to ExactDocs
const add = app + 64;
const field = add + 50;
export const paste = field + 34;
const here = at(3, "here");
const tick = at(3, "works");
const untick = at(3, "token") + 45;
const check = untick + 44;
const found = check + 38;
export const down = found + 24;
const choose = at(4, "runs") + 6;
const preview = at(4, "have") + 10;
const paths = preview + 38;
export const note = at(5, "file"); // the page has got to it
export const back = at(5, "It") - 6;
export const TAKE = at(5, "yourself") + 75;

export const CUES: Cue[] = [
  ["hub", 0],
  ["hub-hover", code - 20],
  ["hub-open", code],
  ["hub-copy-hover", copy - 12],
  ["hub-copied", copy],
  ["libraries", app],
  ["libraries-hover", add - 10],
  ["add", add],
  ["field", field],
  ["pasted", paste],
  ["check-hover", here - 8],
  ["check-leave", tick - 58],
  ["private-hover", tick - 12],
  ["private", tick],
  ["public", untick],
  ["check-again", check - 10],
  ["checking", check],
  ["found", found],
  ["to-version", down],
  ["version-hover", choose - 8],
  ["version", choose + 4],
  ["preview-hover", preview - 10],
  ["previewing", preview],
  ["paths", paths],
  ["to-note", note - 60],
  ["to-paths", back],
];
/** Without the app's bar at the top, and as wide as the steps and the form. */
const form = { left: 24, top: 57, zoom: 1.2 };
const page = { left: 0, top: 0, zoom: 1 };
export const LOOKS: Look[] = [
  { at: 0, ...page },
  { at: at(2, "On") + 8, left: 255, top: 56, zoom: 1.284 },
  { at: app, ...page, cut: true },
  { at: check - 4, ...form },
  { at: preview - 6, ...page },
  { at: note + 40, ...form },
];
export const STAYS: Stay[] = [
  { at: 0, x: 420, y: 470 },
  { at: at(2, "repository's") + 16, x: 190, y: 146 },
  { at: code - 20, x: 756, y: 208, click: code },
  { at: copy - 12, x: 777, y: 332, click: copy },
  { at: app, x: 620, y: 470, cut: true },
  { at: add - 10, x: 140, y: 430, click: add },
  { at: field - 8, x: 780, y: 312, click: field },
  { at: here - 8, x: 890, y: 476 },
  { at: tick - 12, x: 306, y: 383, click: tick },
  { at: at(3, "access") + 6, x: 800, y: 456 },
  { at: untick - 10, x: 306, y: 383, click: untick },
  { at: check - 10, x: 890, y: 476, click: check },
  { at: choose - 8, x: 880, y: 347, click: choose },
  { at: at(4, "match"), x: 870, y: 396 },
  { at: preview - 10, x: 380, y: 503, click: preview },
  { at: paths + 40, x: 1040, y: 440 },
  { at: note + 34, x: 860, y: 385 },
  { at: at(5, "paths"), x: 460, y: 240 },
  { at: at(5, "yourself") + 34, x: 560, y: 380 },
];
