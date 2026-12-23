// What the recorder writes (e2e/film.ts, e2e/capture.ts) and the videos play back.

/** The window a film is taken in (e2e/film.ts). It is small, so that the whole page is large in the
 * frame, and as wide as the forms need for their steps beside them. It fills the frame's width and
 * leaves a band of 75 pixels under it for the captions. */
export const STAGE = { width: 1152, height: 603 };

/** The seconds a typed letter takes. */
export const KEY = 0.06;

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** A control or a line of text on a page. `cut` if the window or the bar at its top cuts it off. */
export interface Thing extends Box {
  name: string;
  control: boolean;
  cut?: boolean;
}

/** A piece of a film of the whole page (e2e/film.ts): its pictures with their times in seconds, and
 * where some parts of the page, and all `things` on it, are at its end. Places are CSS pixels of the
 * window. */
export interface Shot {
  /** What a browser's address bar has at its end. */
  address: string;
  pictures: { at: number; file: string }[];
  parts: Record<string, Box>;
  things: Thing[];
}

/** A line of a terminal, as the program wrote it. */
export interface Line {
  text: string;
  /** A command, not the output of a program. */
  code?: boolean;
  /** It goes on with the row above: the line was longer than the terminal. */
  folded?: boolean;
}
