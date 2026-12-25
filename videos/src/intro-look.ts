// The colours and the type of the promotional film.
import { WORDS } from "./assets.ts";

export const INK = "#17171a";
/** The light of the mole's lamp, and v1.3.0. v1.4.0 is green: each version has one colour, in the
 * question, in the app and beside the answers of both agents. */
export const LAMP = "#f5c542";
/** The app marks the row under the pointer with it. */
export const HOVER = "#fcefc4";
/** What is drawn is grey, as the lines of the app are. */
export const DRAWS = "#aaa79f";
export const NEWER = "#93d6ab";
/** The second line of the app's route map: the rail of the menu, and the ground of the terminals. */
export const RAIL = "#0859ac";
/** The ground of the terminals, and what is said on it. */
export const STAGE = RAIL;
/** The app's own ground, as a letter on a dark one. */
export const PALE = "#f3f2ef";
/** The bright ground: the app's own, with a little more light in the middle. */
export const BRIGHT = "radial-gradient(ellipse at 50% 42%, #fbfaf8, #f3f2ef 55%, #e6e4df)";

/** The letters are drawn twice as large, once, and that picture is moved. Chrome puts letters it draws
 * itself on whole pixels, so a line that moves slowly would go in steps. */
export const DRAWN = 2;

export const type = (size: number, family = WORDS) =>
  ({
    position: "absolute",
    whiteSpace: "pre",
    font: `600 ${DRAWN * size}px/1 ${family}`,
    fontVariantLigatures: "none",
    letterSpacing: family === WORDS ? "-0.03em" : 0,
    color: INK,
    transformOrigin: "0 0",
    scale: String(1 / DRAWN),
    willChange: "transform",
  }) as const;
