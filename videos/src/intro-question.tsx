// The question of the promotional film, typed around its two versions, and the line of history they
// stand on: two commits, which become the rail in the menu of the app.
import { useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { DOT, RING } from "./intro-app.tsx";
import { Frame, Glyph, Rolling } from "./intro-letters.tsx";
import { HOVER, INK, LAMP, NEWER, RAIL } from "./intro-look.ts";
import { NumberScene, type Place, seam, settled, VERSIONS } from "./intro-number.tsx";
import { cameraAt, project } from "./intro-space.ts";
import { ease, fade, HISTORY, MENU, mix, ROWS_IN, within } from "./intro-time.ts";
import { blend, inkOf, type Letter, line, SAID, wide } from "./intro-type.ts";
import { QUESTION_LINES, QUESTION_PRESSES, type TypedLine, typed } from "./intro-typed.ts";
import type { Box } from "./recording.ts";

const SIZE = 94;
const ROW = 1.42 * SIZE;
const footOf = (row: number) => 440 + row * ROW;
/** The colour goes so far beside a version. */
const PAD = 0.22 * SIZE;
const TYPED = { wdth: 50, wght: 900 };

interface Piece {
  /** The first of its letters in its line. */
  from: number;
  x: number;
  letters: Letter[];
}
/** Where every letter of the question stands, and the two versions in it. */
function question() {
  const said = (text: string) => line(text, SIZE, () => SAID);
  const texts = ["in ", VERSIONS[0], ", and in ", VERSIONS[1], "?"];
  const pads = [0.1 * SIZE, 1.35 * PAD, 0.1 * SIZE, 1.35 * PAD, 0];
  const parts = texts.map(said);
  const all = parts.reduce((sum, { wide }, i) => sum + wide + pads[i] + 0.02 * SIZE, 0);
  let [x, from] = [960 - all / 2, 0];
  const last: Piece[] = parts.map(({ letters, wide }, i) => {
    const piece = { from, x, letters };
    x += wide + pads[i] + 0.02 * SIZE;
    from += texts[i].length;
    return piece;
  });
  const lines: Piece[][] = [
    ...QUESTION_LINES.slice(0, 2).map((text) => {
      const { letters, wide } = said(text);
      return [{ from: 0, x: 960 - wide / 2, letters }];
    }),
    last,
  ];
  const places: Place[] = [last[1], last[3]].map(({ x }) => ({
    left: x,
    foot: footOf(2),
    size: SIZE,
  }));
  const widths = [parts[1].wide, parts[3].wide];
  return { lines, places, widths, mark: last[4] };
}
/** Where the cursor stops after each letter. */
const typedLines = (): TypedLine[] =>
  question().lines.map((pieces, row) => ({
    y: footOf(row) - 0.33 * SIZE,
    stops: [
      pieces[0].x,
      ...pieces.flatMap(({ x, letters }) => letters.map((l) => x + l.x + l.wide)),
    ],
  }));
export function askedAt(frame: number) {
  const { x, y, tall } = typed(typedLines(), QUESTION_PRESSES, frame);
  return { x: x + 10, y, width: mix(20, 11, tall), height: mix(20, 0.98 * SIZE, tall) };
}
/** The dot of the question mark: the light waits there. */
export function markAt() {
  const { mark } = question();
  const { x, y, width, height } = inkOf(mark.letters[0], mark.x, footOf(2));
  return { x: x + 0.44 * width, y: y + height - 0.08 * SIZE };
}

/** The two commits: the newer one is above. */
const STATIONS = [
  { y: 742, commit: "4c950dc" },
  { y: 338, commit: "4d22cd3" },
];
const RAIL_X = 420;
const STATION = 58;
/** The rows of the menu, and the places of the two numbers in them, on the page. */
export const MARKED: Box = { x: 17.2, y: 151, width: 341.6, height: 36 };

/** The colours of the two versions, from the halves of the frame to the rows of the menu. */
export function Colours() {
  const frame = useCurrentFrame();
  const { places, widths } = question();
  const camera = cameraAt(frame);
  const on = (x: number, y: number) => project(camera, { x, y, z: DOT.z });
  const edge = seam(frame);
  const shapes = [0, 1].map((i) => {
    const go = settled(frame, i);
    const out = ease(frame, HISTORY + 3 * i, 38);
    const chip = {
      x: places[i].left - PAD,
      y: footOf(2) - 0.92 * SIZE,
      width: widths[i] + 2 * PAD,
      height: 1.22 * SIZE,
    };
    const half = { x: 0, y: i ? edge : 0, width: 1920, height: i ? 1080 - edge : edge };
    const station = {
      x: RAIL_X - STATION,
      y: STATIONS[i].y - STATION,
      width: 2 * STATION,
      height: 2 * STATION,
    };
    const row = on(MARKED.x, MARKED.y);
    const home = i
      ? { ...on(RING.x - 5.5, RING.y - 5.5), width: 11 * row.size, height: 11 * row.size }
      : { ...row, width: MARKED.width * row.size, height: MARKED.height * row.size };
    const back = ease(frame, MENU, 40);
    const at = (name: "x" | "y" | "width" | "height") =>
      mix(mix(mix(half[name], chip[name], go), station[name], out), home[name], back);
    const round = mix(mix(mix(0, 20, go), STATION, out), i ? 5.5 * row.size : 6 * row.size, back);
    return { x: at("x"), y: at("y"), width: at("width"), height: at("height"), rx: round };
  });
  const joins = ease(frame, HISTORY + 14, 44);
  const back = ease(frame, MENU, 40);
  const [ring, dot] = [on(RING.x, RING.y), on(DOT.x, DOT.y)];
  const x = mix(RAIL_X, dot.x, back);
  return (
    <Frame>
      {joins > 0.001 && (
        // The history goes on above and below, and the light draws it from the top.
        <line
          x1={x}
          x2={x}
          y1={mix(-40, ring.y, back)}
          y2={mix(mix(-40, 1120, joins), dot.y, back)}
          stroke={RAIL}
          strokeWidth={mix(22, 2 * dot.size, back)}
        />
      )}
      {shapes.map((shape, i) => (
        <rect
          key={VERSIONS[i]}
          {...shape}
          fill={i ? NEWER : LAMP}
          opacity={i ? 1 - fade(frame, MENU + 34, 10) : 1}
        />
      ))}
      {/* The app marks the row under the pointer with a lighter gold. */}
      <rect {...shapes[0]} fill={HOVER} opacity={ease(frame, MENU + 8, 34)} />
    </Frame>
  );
}

/** The words of the question, and the names of the two commits. */
export function Question({ rows }: { rows: Record<"older" | "newer", Box> }) {
  const frame = useCurrentFrame();
  const { lines, places } = question();
  if (frame < HISTORY) {
    const { reached } = typed(typedLines(), QUESTION_PRESSES, frame);
    return (
      <>
        <NumberScene to={places} />
        <Frame>
          {lines.flatMap((pieces, row) =>
            pieces.map(({ from, x, letters }, k) =>
              row === 2 && k % 2 === 1
                ? null
                : letters.map(({ letter, d, x: at, wide }, i) => {
                    // It opens as the light passes it, so the light is always at its right edge.
                    const open = within((reached[row] - x - at) / wide);
                    if (letter === " " || open <= 0) return null;
                    const look = blend(TYPED, SAID, 1 - (1 - open) ** 3);
                    const own = open < 1 ? line(letter, SIZE, () => look).letters[0].d : d;
                    return <Glyph key={`${row} ${from + i}`} d={own} x={x + at} y={footOf(row)} />;
                  }),
            ),
          )}
        </Frame>
      </>
    );
  }
  if (frame >= ROWS_IN) return null;
  const camera = cameraAt(frame);
  const back = ease(frame, MENU, 40);
  return (
    <Frame>
      {frame < HISTORY + 48 &&
        lines.flatMap((pieces, row) =>
          pieces.map(({ from, x, letters }, k) =>
            row === 2 && k % 2 === 1 ? null : (
              <Rolling
                key={`${row} ${from}`}
                text={letters.map(({ letter }) => letter).join("")}
                x={x}
                foot={footOf(row)}
                size={SIZE}
                look={SAID}
                up={(i) => ease(frame, HISTORY - 4 + 0.35 * (from + i), 24)}
              />
            ),
          ),
        )}
      {VERSIONS.map((text, i) => {
        const go = ease(frame, HISTORY + 3 * i, 38);
        const { x, y, size } = project(camera, { ...rows[i ? "newer" : "older"], z: DOT.z });
        const small = (13 * size) / 1.02;
        const [left, own] = [
          mix(mix(places[i].left, RAIL_X + 130, go), x, back),
          mix(mix(SIZE, 190, go), small, back),
        ];
        const foot = mix(mix(footOf(2), STATIONS[i].y + 0.34 * 190, go), y + 14.3 * size, back);
        // The commit comes out from behind the number, and goes where the menu has it.
        const comes = ease(frame, HISTORY + 22 + 4 * i, 34);
        const hash = project(camera, {
          x: 298.8,
          y: rows[i ? "newer" : "older"].y + 14.2,
          z: DOT.z,
        });
        const end = RAIL_X + 130 + wide(text, 190, SAID) + 70;
        const code = { fontFamily: MONO, textRendering: "geometricPrecision" } as const;
        return (
          <g key={text}>
            {back < 0.5 ? (
              <Rolling text={text} x={left} foot={foot} size={own} look={SAID} up={() => 0} />
            ) : (
              // At its fastest it changes to the letters the app has.
              <text x={left} y={foot} {...code} fontSize={own * 1.012} fontWeight={500} fill={INK}>
                {text}
              </text>
            )}
            <text
              x={mix(end - 90 * (1 - comes), hash.x, back)}
              y={mix(STATIONS[i].y + 34, hash.y, back)}
              opacity={within(3 * comes - 1.2)}
              {...code}
              fontSize={mix(96, 12 * hash.size, back)}
              fill="#5c5d63"
            >
              {STATIONS[i].commit}
            </text>
          </g>
        );
      })}
    </Frame>
  );
}
