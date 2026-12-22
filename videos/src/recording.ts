// What the recorder (e2e/videos.ts) writes for each scene, and the timeline plays back:
// public/recordings/<video>/<scene>/recording.json, next to its pictures. Times are seconds from
// the scene's start, places are CSS pixels of the recorded page.
export const PAGE = { width: 1440, height: 810 };

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}
export interface Recording {
  /** A picture for each change on screen: when it shows, and its file. */
  pictures: { at: number; file: string }[];
  /** Where the pointer rests from `at` on; it arrives there then. */
  pointer: { at: number; x: number; y: number; click?: boolean }[];
  /** What the camera frames from `at` on; no box is the whole page, `cut` skips the move. */
  camera: { at: number; box?: Box; cut?: boolean }[];
  /** When what the line is about shows, if that is later than the line could start. */
  voiceAt?: number;
  /** What the callout points at, and the side it goes on; without one, wherever there is room. */
  target?: Box;
  side?: "above" | "left" | "right";
}

/** A piece of a film of the whole page (e2e/film.ts): its pictures with their times in seconds, and
 * where some parts of the page are at its end. Places are CSS pixels of the page. */
export interface Shot {
  pictures: { at: number; file: string }[];
  parts: Record<string, Box>;
}

/** A component of the product (e2e/capture.ts), 3 pixels per CSS pixel. Its places are CSS pixels
 * from its top left corner. */
export interface Component {
  file: string;
  width: number;
  height: number;
  parts: Record<string, Box>;
}

/** A line of a terminal, as the program wrote it; `bold` has a "b" under every bold letter. */
export interface Line {
  text: string;
  bold?: string;
  /** A command that someone reads, not output of a program; `folded` goes on with the row above. */
  code?: boolean;
  folded?: boolean;
}
