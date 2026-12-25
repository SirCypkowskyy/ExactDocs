// The colours and the type of the promotional film.
import { WORDS } from "./assets.ts";

export const INK = "#17171a";
/** The light of the mole's lamp. On v1.3.0 it stays as it is, and on v1.4.0 it is green: each version
 * has one colour, in the question, in the app and in the answers of both agents. */
export const LAMP = "#f5c542";
/** The app marks the row under the pointer with it. */
export const HOVER = "#fcefc4";
/** What is drawn is grey, as the lines of the app are: gold is a version. */
export const DRAWS = "#aaa79f";
export const NEWER = "#93d6ab";
/** The line between two commits: the second line of the app's route map. */
export const RAIL = "#0859ac";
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

let context: CanvasRenderingContext2D | null = null;
/** How wide `text` is in the type of the film. */
export function wide(text: string, size: number): number {
  context ??= document.createElement("canvas").getContext("2d");
  if (!context) return 0;
  context.font = `600 ${size}px ${WORDS}`;
  context.letterSpacing = `${-0.03 * size}px`;
  return context.measureText(text).width;
}
