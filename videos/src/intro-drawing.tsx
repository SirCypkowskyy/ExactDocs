// How the recorded page and its menu draw themselves in the promotional film. The lines and the rows
// have the places they have in the picture. They uncover it as they grow, so the drawing ends as the
// picture itself.
import { useId } from "react";
import { DRAWS, HOVER, INK } from "./intro-look.ts";
import { PAPER, RASTER } from "./intro-parts.tsx";
import { PAGE } from "./intro-space.ts";
import { ease, ROWS_IN } from "./intro-time.ts";

type Rect = readonly [x: number, y: number, width: number, height: number];
export interface Plan {
  /** The part of the page it is of. */
  area: Rect;
  /** The area has an edge, which is there from the start. These pieces of it come to it in the film,
   * so they are not drawn: from that frame on they are the picture's. The marks open before that. */
  there?: { from: number; pieces: Rect[]; marks: (readonly [x: number, y: number])[] };
  /** What is in here is drawn so many frames later, when nothing is in front of it. */
  late?: { area: Rect; by: number };
  /** Boxes with an edge, and the radius of their corners. */
  frames: (readonly [...Rect, radius: number])[];
  lines: (readonly [x: number, y: number, toX: number, toY: number])[];
  /** Areas with a colour of their own. */
  fills: (readonly [...Rect, radius: number, color: string])[];
  /** Rows of text and signs. */
  rows: Rect[];
}

export const PAGE_PLAN: Plan = {
  area: [0, 0, PAGE.width, PAGE.height],
  late: { area: [0, 108, 365, 130], by: 84 },
  frames: [
    [41.5, 68.5, 319, 35, 6],
    [41.5, 116.5, 319, 43, 6],
    [830.5, 10.5, 319, 35, 6],
    [1158.5, 9.5, 169, 37, 8],
    [417.5, 113.5, 703, 155, 8],
  ],
  lines: [
    [8.5, 56, 8.5, 810],
    [1431.5, 56, 1431.5, 810],
    [141.5, 18, 141.5, 38],
    [170, 52, 249, 52],
    [418, 152.5, 1120, 152.5],
    [418, 190.5, 1120, 190.5],
    [418, 229.5, 1120, 229.5],
    [1169.5, 94, 1169.5, 178],
  ],
  fills: [
    [418, 114, 702, 38, 0, "#efeeeb"],
    [41, 406, 320, 44, 6, HOVER],
    [417, 390.2, 704.25, 100.2, 8, PAPER],
    [417, 719.4, 704.25, 100, 8, PAPER],
    [41.5, 198, 53, 32, 16, "#efeeeb"],
    [101.5, 198, 63, 32, 16, "#efeeeb"],
    [171, 198, 70, 32, 16, "#efeeeb"],
    [247, 198, 73, 32, 16, "#efeeeb"],
    [329, 128, 20, 20, 5, "#efeeeb"],
    [744, 574, 108, 21, 5, "#efeeeb"],
  ],
  rows: [
    [20, 16, 100, 26],
    [170, 19, 79, 18],
    [275, 19, 68, 18],
    [369, 18, 76, 20],
    [474, 18, 81, 20],
    [842, 20, 145, 17],
    [1168, 18, 150, 20],
    [1343, 13, 72, 30],
    [54, 79, 67, 14],
    [274, 78, 71, 16],
    [54, 130, 109, 17],
    [41, 175, 78, 16],
    [50, 206, 35, 17],
    [110, 206, 45, 17],
    [180, 206, 51, 17],
    [256, 206, 55, 17],
    [334, 130, 10, 16],
    [51, 255, 52, 14],
    [65, 287, 39, 16],
    [63, 319, 56, 16],
    [94, 350, 96, 14],
    [94, 382, 88, 16],
    [94, 412, 172, 32],
    [94, 458, 70, 14],
    [65, 491, 83, 14],
    [82, 520, 207, 30],
    [82, 566, 54, 16],
    [416, 71, 352, 20],
    [432, 125, 58, 14],
    [630, 125, 72, 16],
    [829, 125, 41, 14],
    [432, 164, 36, 14],
    [630, 166, 24, 14],
    [829, 164, 128, 14],
    [432, 202, 48, 14],
    [630, 204, 24, 14],
    [829, 202, 146, 16],
    [431, 241, 61, 14],
    [630, 241, 43, 16],
    [829, 241, 58, 14],
    [417, 305, 60, 16],
    [417, 348, 292, 20],
    [436, 403, 30, 13],
    [1012, 402, 54, 17],
    [436, 431, 388, 17],
    [436, 454, 531, 17],
    [416, 530, 135, 20],
    [416, 574, 324, 20],
    [746, 577, 112, 16],
    [417, 634, 100, 16],
    [416, 677, 402, 20],
    [436, 732, 30, 13],
    [1012, 731, 54, 17],
    [436, 760, 430, 17],
    [436, 783, 195, 17],
    [1168, 70, 73, 16],
    [1181, 101, 43, 14],
    [1194, 129, 49, 14],
    [1194, 158, 82, 13],
  ],
};

export const MENU_PLAN: Plan = {
  area: [12, 110, 352, 127],
  there: {
    from: ROWS_IN,
    pieces: [
      [48, 123, 50, 20],
      [48, 159, 50, 20],
      [296, 123, 55, 20],
      [296, 159, 55, 20],
    ],
    marks: [
      [33, 133],
      [33, 169],
    ],
  },
  frames: [],
  lines: [
    [33, 141, 33, 163],
    [13, 191.5, 363, 191.5],
  ],
  fills: [],
  rows: [
    [102, 123, 42, 20],
    [27, 204, 168, 22],
  ],
};

/** The speed at which it goes over the page, in units a frame. */
const PACE = 26;
/** The time between the bar of a row and its letters. */
const LETTERS = 16;

/** The drawing of `plan` from frame `at` on, which starts at `from`: the mask that uncovers the
 * picture, and what is seen before that. It is drawn `fast` times as fast as a hand would. */
export function useDrawing(
  plan: Plan,
  film: number,
  at: number,
  from: { x: number; y: number },
  fast: number,
) {
  const frame = at + (film - at) * fast;
  const id = `drawing${useId().replace(/\W/g, "")}`;
  const [left, top, width, height] = plan.area;
  const reached = (x: number, y: number) => {
    const way = Math.hypot(x - from.x, y - from.y) / PACE;
    const [lateX, lateY, w, h] = plan.late?.area ?? [0, 0, 0, 0];
    const within = x >= lateX && x < lateX + w && y >= lateY && y < lateY + h;
    return within ? way + (plan.late?.by ?? 0) : way;
  };
  const go = (x: number, y: number, length: number, after = 0) =>
    ease(frame, at + after + reached(x, y), length);
  const strokes = (pencil: boolean) => (
    <>
      {plan.frames.map(([x, y, w, h, r]) => (
        <rect
          key={`${x} ${y}`}
          {...{ x, y, width: w, height: h, rx: r }}
          {...pen(go(x, y, 56), pencil, go(x, y, 50, 30))}
        />
      ))}
      {plan.lines.map(([x1, y1, x2, y2]) => (
        <line
          key={`${x1} ${y1}`}
          {...{ x1, y1, x2, y2 }}
          {...pen(go(x1, y1, 50), pencil, go(x1, y1, 50, 30))}
        />
      ))}
    </>
  );
  const grown = ([x, y, w, h]: Rect, to: number, key: string, extra = {}) => (
    <rect key={key} x={x} y={y} width={w * to} height={h} {...extra} />
  );
  const last = Math.hypot(width, height) / PACE + 100;
  if (frame > at + last) return { mask: undefined, surface: null, drawing: null };
  const view = `${left} ${top} ${width} ${height}`;
  return {
    mask: `url(#${id})`,
    /** What has a colour is under the picture. */
    surface: (
      <svg
        aria-hidden="true"
        viewBox={view}
        style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
      >
        {plan.fills.map(([x, y, w, h, rx, fill]) => (
          <rect key={`${x} ${y}`} {...{ x, y, width: w * go(x, y, 44, 4), height: h, rx, fill }} />
        ))}
      </svg>
    ),
    drawing: (
      <svg
        aria-hidden="true"
        viewBox={view}
        style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
      >
        <defs>
          <mask
            id={id}
            maskUnits="userSpaceOnUse"
            x={0}
            y={0}
            width={width * RASTER}
            height={height * RASTER}
          >
            <g transform={`scale(${RASTER}) translate(${-left} ${-top})`} fill="#fff">
              {film >= (plan.there?.from ?? 0) &&
                plan.there?.pieces.map((row) => grown(row, 1, `${row}`))}
              {plan.there?.marks.map(([x, y]) => (
                <circle
                  key={y}
                  cx={x}
                  cy={y}
                  r={11 * ease(film, (plan.there?.from ?? 0) - 18, 24)}
                />
              ))}
              {plan.there && (
                <rect
                  {...{ x: left, y: top, width, height, rx: 8 }}
                  fill="none"
                  stroke="#fff"
                  strokeWidth={6}
                />
              )}
              <g fill="none">{strokes(false)}</g>
              {plan.rows.map((row) => grown(row, go(row[0], row[1], 40, LETTERS), `${row}`))}
            </g>
          </mask>
        </defs>
        <g fill="none">{strokes(true)}</g>
        {plan.rows.map((row) => {
          const [x, y, w, h] = row;
          const [bar, letters] = [go(x, y, 34), go(x, y, 40, LETTERS)];
          // The letters come out of the bar from its left, and it ends where they are all there.
          const begins = w * letters;
          return (
            <rect
              key={`${row}`}
              x={x + begins}
              y={y + h * 0.28}
              width={Math.max(0, w * bar - begins)}
              height={h * 0.44}
              rx={h * 0.22}
              fill={INK}
              opacity={0.13}
            />
          );
        })}
      </svg>
    ),
  };
}

/** A line that is drawn: darker first, and then as light as in the app. */
const pen = (go: number, pencil: boolean, cools: number) => ({
  pathLength: 1,
  strokeDasharray: "1 1.2",
  strokeDashoffset: 1 - go,
  strokeWidth: pencil ? 1.8 : 3,
  stroke: pencil ? DRAWS : "#fff",
  opacity: go < 0.002 ? 0 : pencil ? 1 - cools : 1,
});
